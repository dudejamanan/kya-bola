"""Whole server against the stand-in: audio in, whispers out."""
import asyncio
import base64
import os
import threading
import time

import pytest
import uvicorn

os.environ["SARVAM_BASE"] = "http://127.0.0.1:8098"
from fastapi.testclient import TestClient  # noqa: E402

from app import server  # noqa: E402
from tests import fake_sarvam as fake  # noqa: E402

SECOND = bytes(32_000)


@pytest.fixture(scope="module", autouse=True)
def stand_in():
    s = uvicorn.Server(uvicorn.Config(fake.app, port=8098, log_level="error"))
    threading.Thread(target=s.run, daemon=True).start()
    while not s.started:
        time.sleep(.02)
    yield
    s.should_exit = True


@pytest.fixture
def lecture(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    fake.seen.update(chat=[], tts=[], prism=0)
    with TestClient(server.app) as c, c.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        yield ws


def play(ws, seconds):
    for _ in range(seconds):
        ws.send_bytes(SECOND)


def until(ws, kind, bag=None):
    while True:
        m = ws.receive_json()
        if bag is not None:
            bag.append(m)
        if m["type"] == kind:
            return m
        assert m["type"] != "error", m


def hear(ws, n):
    for _ in range(n):
        until(ws, "line")


def test_catch_up_closes_the_gap(lecture):
    lecture.send_json({"type": "lang", "lang": "ta"})
    play(lecture, 50)
    hear(lecture, 10)
    lecture.send_json({"type": "lost", "seconds": 45})
    bag, gaps = [], []
    while True:
        m = until(lecture, "whisper_end", bag)
        gaps.append(next(x["gap"] for x in bag if x["type"] == "whisper" and x["round"] == m["round"]))
        play(lecture, 11 if m["round"] == 1 else 4)     # lecture goes on meanwhile
        hear(lecture, 2 if m["round"] == 1 else 1)
        lecture.send_json({"type": "nearly_done"})
        m = lecture.receive_json()
        while m["type"] not in ("whisper", "caught_up"):
            m = lecture.receive_json()
        if m["type"] == "caught_up":
            break
        bag.append(m)
    assert gaps == [45, 11] and m["rounds"] == 2 and m["missed"] == 45
    speech = [x for x in bag if x["type"] == "speech"]
    assert base64.b64decode(speech[0]["audio"])[:4] == b"RIFF"
    assert {t["language_code"] for t in fake.seen["tts"]} == {"ta-IN"}
    second = fake.seen["chat"][1]["messages"][1]["content"]
    assert "Suno" in second                              # told not to repeat itself


@pytest.mark.parametrize("waited,rounds", [(0, 2), (6, 1)])
def test_waiting_for_a_pause_does_not_buy_more_whispering(lecture, waited, rounds):
    play(lecture, 50)
    hear(lecture, 10)
    lecture.send_json({"type": "lost", "seconds": 45})
    until(lecture, "whisper_end")
    play(lecture, 14)                                    # 6 of these seconds went on waiting
    hear(lecture, 2)
    lecture.send_json({"type": "nearly_done", "waited": waited})
    if rounds == 2:
        until(lecture, "whisper_end")
        lecture.send_json({"type": "nearly_done"})
    assert until(lecture, "caught_up")["rounds"] == rounds


def test_exam_hint_gives_a_nudge(lecture):
    play(lecture, 40)
    assert "exam" in until(lecture, "nudge")["text"]


def test_tap_before_anyone_speaks(lecture):
    lecture.send_json({"type": "lost", "seconds": 45})
    assert until(lecture, "caught_up")["rounds"] == 0


def test_overload_is_explained_and_you_can_retry(lecture, monkeypatch):
    monkeypatch.setattr(fake, "LECTURE", ["overload the server"])
    play(lecture, 10)
    hear(lecture, 2)
    lecture.send_json({"type": "lost", "seconds": 45})
    assert "overloaded" in until(lecture, "whisper_failed")["text"]
    monkeypatch.setattr(fake, "LECTURE", ["hash tables"])
    play(lecture, 60)
    hear(lecture, 12)
    lecture.send_json({"type": "lost", "seconds": 20})
    assert until(lecture, "whisper")["round"] == 1


@pytest.mark.parametrize("key,words", [("", "No Sarvam API key"), ("wrong", "rejected the API key")])
def test_key_problems_are_explained(monkeypatch, key, words):
    monkeypatch.setattr(server, "api_key", lambda: key)
    with TestClient(server.app) as c, c.websocket_connect("/ws") as ws:
        assert words in ws.receive_json()["text"]
    assert server.active == 0


def test_daily_limit_stops_the_session_and_the_next_one(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(server, "budget", server.DailyBudget())
    monkeypatch.setattr(server, "MAX_DAILY_MINUTES", 0.05)
    with TestClient(server.app) as c:
        with c.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "ready"
            play(ws, 4)
            m = ws.receive_json()
            while m["type"] != "error":
                m = ws.receive_json()
            assert "tomorrow" in m["text"]
        with c.websocket_connect("/ws") as ws:
            assert "tomorrow" in ws.receive_json()["text"]


def test_other_sites_cannot_use_our_credits(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    with TestClient(server.app) as c, c.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws:
        assert "own page" in ws.receive_json()["text"]


def test_a_rambling_whisper_is_cut_short():
    class Rambler:
        async def write(self, msgs, max_tokens):
            for i in range(9):
                yield f"Point {i}. "

        async def speak(self, text, lang):
            return b"mp3"

    class Browser:
        async def send_text(self, m):
            pass

    async def go():
        session = server.Session(Browser(), Rambler())
        return await session.whisper(1, 0.0, 12.0, "a lecture", "", 12.0)

    assert asyncio.run(go()) == "Point 0. Point 1."


def test_whisper_in_the_wrong_language_is_written_again(lecture, monkeypatch):
    from app.sarvam import Sarvam
    asked = []

    async def write(self, messages, max_tokens, model=""):
        asked.append(messages[-1]["content"])
        yield "ఇది hash table గురించి. " if len(asked) == 1 else "यह hash table के बारे में है। "

    monkeypatch.setattr(Sarvam, "write", write)
    play(lecture, 20)
    hear(lecture, 3)
    lecture.send_json({"type": "lost", "seconds": 15})
    assert until(lecture, "speech")["text"].startswith("यह") and "Translate" in asked[1]
