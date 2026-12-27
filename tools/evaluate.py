"""Score Kya Bola? on real lectures. Results and method: eval/README.md.

python tools/evaluate.py fetch      download the excerpts (needs imageio-ffmpeg)
python tools/evaluate.py listen     stream each once to Saaras in real time, keeping what it returned and when
  ... now write eval/questions.json from eval/lectures, before any whisper exists ...
python tools/evaluate.py judge      ask Prism about each line again, if its questions in the app have changed
python tools/evaluate.py whisper    tap in each lecture and run the real app code on the kept events
python tools/evaluate.py score      write the plain summaries, then answer, mark and fact-check
python tools/evaluate.py report     print the tables (no credits used)

fetch and listen take lecture ids to do only some. Set RUN to name a run, such as RUN=first. Uses about Rs 150 of Sarvam credits in all."""
import asyncio
import base64
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from statistics import mean, median
from urllib.parse import quote

ROOT = Path(__file__).parent.parent
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(ROOT))
from app import server  # noqa: E402
from app.engine import split_sentences  # noqa: E402
from app.sarvam import LANGUAGES, Sarvam  # noqa: E402

EVAL, AUDIO = ROOT / "eval", ROOT / "recordings" / "eval"
SOURCES = json.loads((EVAL / "sources.json").read_text("utf-8"))
RUN = "runs/" + os.environ.get("RUN", "latest")       # each run of the app keeps its own whispers and scores
EXCERPT_S = 340
TAPS = {30: 60, 60: 150, 120: 290}            # gap -> when the tap comes; the gaps never overlap
OTHER = ["en", "ta", "te", "bn", "mr", "kn"]  # each gap is whispered in Hindi and in one of these
BYTES = server.RATE
FRAME = BYTES // 10                           # 0.1 s of audio
AT_ONCE = 5                                   # as many listeners as the live site allows


def load(name):
    path = EVAL / name
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def save(name, data):
    (EVAL / name).parent.mkdir(parents=True, exist_ok=True)
    (EVAL / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


def windows():
    """(lecture, gap, tap, other language), always in the same order."""
    for i, lecture in enumerate(SOURCES):
        for j, (gap, tap) in enumerate(TAPS.items()):
            yield lecture, gap, tap, OTHER[(3 * i + j + i // 2) % len(OTHER)]   # no language gets only one gap


# --- fetch ---
async def fetch(only):
    """Only the bytes around each excerpt, in parallel pieces: archive.org is slow per connection."""
    import httpx
    from imageio_ffmpeg import get_ffmpeg_exe
    AUDIO.mkdir(parents=True, exist_ok=True)
    few, piece = asyncio.Semaphore(24), 400_000

    async def one(k):
        s = SOURCES[k]
        url = f"https://archive.org/download/{s['item']}/{quote(s['file'])}"
        info = (await web.get(f"https://archive.org/metadata/{s['item']}")).json()
        f = next(f for f in info["files"] if f["name"] == s["file"])
        length = sum(float(x) * 60 ** i for i, x in enumerate(reversed(f["length"].split(":"))))
        size = int(f["size"])
        begin = int(size * s["start"] / length)
        stop = min(size, begin + int(size * EXCERPT_S * 1.2 / length))
        spans = [(0, 200_000)] + [(x, min(stop, x + piece)) for x in range(begin, stop, piece)]   # headers first

        async def get(x, y):
            for attempt in range(6):
                try:
                    async with few:
                        r = await web.get(url, headers={"Range": f"bytes={x}-{y - 1}"})
                    if r.status_code == 206 and len(r.content) == y - x:
                        return r.content
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(2 * attempt)
            raise RuntimeError(f"{k}: could not download")

        raw = b"".join(await asyncio.gather(*(get(*x) for x in spans)))
        p = await asyncio.create_subprocess_exec(
            get_ffmpeg_exe(), "-loglevel", "quiet", "-i", "-", "-vn", "-af", "asetpts=N/SR/TB",
            "-ac", "1", "-ar", "16000", "-f", "s16le", "-", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        pcm = (await p.communicate(raw))[0]
        skip = 15 * BYTES                        # the sound that came along with the headers
        (AUDIO / f"{k}.pcm").write_bytes(pcm[skip:skip + EXCERPT_S * BYTES])
        print(k, f"{(AUDIO / f'{k}.pcm').stat().st_size / BYTES:.0f} s", flush=True)

    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as web:
        for r in await asyncio.gather(*(one(k) for k in only or SOURCES), return_exceptions=True):
            if r:
                print("FAILED", repr(r)[:300])


# --- listen ---
async def listen(only):
    api = Sarvam(server.api_key())

    async def one(k):
        pcm, sent, events, jobs = (AUDIO / f"{k}.pcm").read_bytes(), 0, [], []

        async def judge(e):
            t = time.perf_counter()
            try:
                e["prism"] = await api.judge(e["m"]["text"])
            except Exception as err:             # the app carries on without it too
                print(k, "prism skipped", repr(err))
            e["prism_s"] = round(time.perf_counter() - t, 2)

        async def hear(stt):
            async for raw in stt:
                m = json.loads(raw)
                e = {"at": round(sent / BYTES, 2), "m": {x: m[x] for x in ("event", "text", "start_s", "end_s") if x in m}}
                if m.get("event") == "error":
                    raise RuntimeError(m)
                if "transcript" in m.get("event", ""):
                    events.append(e)
                if m.get("event") == "transcript.final" and m.get("text", "").strip():
                    jobs.append(asyncio.create_task(judge(e)))

        async with api.listen() as stt:
            ear, t0 = asyncio.create_task(hear(stt)), time.perf_counter()
            for i in range(0, len(pcm), FRAME):
                if ear.done():
                    ear.result()
                await stt.send(api.audio_event(pcm[i:i + FRAME]))
                sent = i + FRAME
                await asyncio.sleep(max(0, t0 + sent / BYTES - time.perf_counter()))
            await asyncio.sleep(3)
            ear.cancel()
        await asyncio.gather(*jobs)
        save(f"lectures/{k}.json", events)
        print(k, sum(e["m"]["event"] == "transcript.final" for e in events), "lines", flush=True)

    async def steady(k):
        for _ in range(3):                       # a dropped connection means starting that excerpt again
            began = time.perf_counter()
            try:
                return await one(k)
            except Exception as err:
                print(k, f"dropped after {time.perf_counter() - began:.0f} s:", repr(err)[:200], flush=True)

    await asyncio.gather(*(steady(k) for k in only or SOURCES))
    await api.close()


def lines(lecture):
    return [(e["m"].get("start_s"), e["m"].get("end_s"), e["m"]["text"]) for e in load(f"lectures/{lecture}.json")
            if e["m"]["event"] == "transcript.final" and e["m"]["text"].strip()]


def said(lecture, start, end):
    return " ".join(t for a, b, t in lines(lecture) if b > start and a < end)


async def judge(_):
    api, texts = Sarvam(server.api_key()), list({t.strip(): 0 for k in SOURCES for _, _, t in lines(k)})

    async def one(i, text):
        await asyncio.sleep(i * .52)             # Prism allows 120 calls a minute
        for _ in range(3):
            try:
                return await api.judge(text)
            except Exception:
                await asyncio.sleep(5)

    got = await asyncio.gather(*(one(i, t) for i, t in enumerate(texts)))
    save(f"{RUN}/prism.json", {t: [round(x, 3) for x in g] for t, g in zip(texts, got) if g})
    print(sum(bool(g) for g in got), "of", len(texts), "lines judged")
    await api.close()


# --- whisper: the app's own Session, fed the kept Saaras events ---
class Replay(Sarvam):
    """Sarvam with only the ears replaced. Writing and speaking are real calls."""
    def __init__(self, key, events):
        super().__init__(key)
        self.events, self.heard, self.more, self.live = events, 0.0, asyncio.Event(), False
        new = load(f"{RUN}/prism.json")          # from the judge step
        self.scores = {t: {**e, "prism": new.get(t, e["prism"])} for e in events if "prism" in e
                       for t in [e["m"]["text"].strip()]}

    def listen(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    @staticmethod
    def audio_event(pcm):
        return len(pcm)

    async def send(self, n):
        self.heard += n / BYTES
        self.more.set()

    async def __aiter__(self):
        for e in self.events:
            while e["at"] > self.heard + .001:
                self.more.clear()
                await self.more.wait()
            yield json.dumps(e["m"])

    async def judge(self, text):
        e = self.scores.get(text.strip())
        if not e:
            return 1.0, 0.0
        if self.live:
            await asyncio.sleep(e["prism_s"])
        return e["prism"]


class Listener:
    """Stands in for the browser: sends audio, taps, plays whispers, says when one is nearly over."""
    def __init__(self, api, gap, tap, lang):
        self.api, self.gap, self.tap, self.lang = api, gap, tap, lang
        self.sent, self.out = 0, asyncio.Queue()
        self.rounds, self.first, self.quiet_at, self.end, self.finished = [], None, 0, None, asyncio.Event()
        self.out.put_nowait({"type": "websocket.receive", "text": json.dumps({"type": "lang", "lang": lang})})

    async def receive(self):
        if not self.out.empty():
            return self.out.get_nowait()
        at = self.sent / BYTES
        if at < self.tap:                        # what came before the tap needs no waiting
            await asyncio.sleep(0)
        else:
            if not self.api.live:
                await asyncio.sleep(.2)          # let the last lines settle
                # Live, each line's Prism call leaves a connection open for 5 s. Open one only if it would be.
                if any(self.tap - 5 < e["at"] + e["prism_s"] < self.tap for e in self.api.events if "prism" in e):
                    await Sarvam.judge(self.api, "Good morning.")
                self.api.live, self.t0 = True, time.perf_counter()
                return {"type": "websocket.receive", "text": json.dumps({"type": "lost", "seconds": self.gap})}
            await asyncio.sleep(max(0, self.t0 + at + .1 - self.tap - time.perf_counter()))
        self.sent += FRAME
        return {"type": "websocket.receive", "bytes": bytes(FRAME)}

    async def send_text(self, raw):
        m, now = json.loads(raw), time.perf_counter()
        if m["type"] == "whisper":
            self.rounds.append({"gap": m["gap"], "sentences": []})
        elif m["type"] == "speech":
            self.first = self.first or round(now - self.t0, 2)
            self.quiet_at = max(now, self.quiet_at) + len(base64.b64decode(m["audio"])) * 8 / server.MP3_BITRATE
            self.rounds[-1]["sentences"].append(m["text"])
        elif m["type"] == "whisper_end":
            asyncio.get_running_loop().call_later(max(0, self.quiet_at - now - 2), self.out.put_nowait,
                                                  {"type": "websocket.receive", "text": '{"type":"nearly_done"}'})
        elif m["type"] in ("caught_up", "whisper_failed", "error"):
            self.end = m
            self.finished.set()


async def whisper(_):
    server.budget.spend = lambda seconds: True
    done, few = load(f"{RUN}/whispers.json"), asyncio.Semaphore(AT_ONCE)

    async def one(lecture, gap, tap, lang):
        name = f"{lecture}-{gap}-{lang}"
        if name in done:
            return
        async with few:
            api = Replay(server.api_key(), load(f"lectures/{lecture}.json"))
            ears = Listener(api, gap, tap, lang)
            run = asyncio.create_task(server.Session(ears, api).run())
            try:
                await asyncio.wait_for(ears.finished.wait(), 100)
            finally:
                run.cancel()
                await asyncio.gather(run, return_exceptions=True)
                await api.close()
        if ears.end["type"] != "caught_up":
            return print(name, "FAILED", ears.end)
        took = ears.quiet_at - ears.t0 if ears.first else 0
        covered = tap - gap + sum(r["gap"] for r in ears.rounds)      # lecture time the whispers reach
        done[name] = {"first_sound_s": ears.first, "caught_up_s": round(took, 1),
                      "left_behind_s": round(tap + took - covered, 1), "covered_to": round(covered, 1),
                      "rounds": ears.rounds}
        save(f"{RUN}/whispers.json", done)
        print(name, ears.first, "s to first sound,", round(took, 1), "s to catch up,", len(ears.rounds), "rounds", flush=True)

    todo = [one(l, g, t, x) for l, g, t, other in windows() for x in ("hi", other)]
    for r in await asyncio.gather(*todo, return_exceptions=True):
        if r:
            print("FAILED", repr(r)[:300])


# --- score ---
class Marker:
    """Sarvam 105B returning JSON, under its limit of 60 calls a minute."""
    def __init__(self):
        self.api, self.gate, self.next, self.calls = Sarvam(server.api_key()), asyncio.Semaphore(20), 0, 0

    async def ask(self, system, user, reasoning=None, tokens=14000, plain=False):
        for attempt in range(5):
            async with self.gate:
                now = time.perf_counter()
                self.next = max(now, self.next) + 1.1
                await asyncio.sleep(self.next - 1.1 - now)
                self.calls += 1
                r = await self.api.http.post("/v2/chat/completions", timeout=120, json={
                    "model": "sarvam-105b", "temperature": .1 + .1 * attempt, "max_tokens": tokens,
                    "reasoning_effort": reasoning or "none",
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            if r.status_code == 402:
                raise SystemExit("Out of Sarvam credits. Everything finished so far is saved.")
            if r.status_code != 200:
                await asyncio.sleep(5 * (attempt + 1))
                continue
            text = r.json()["choices"][0]["message"].get("content") or ""
            if plain:
                return text.strip()
            try:
                return json.loads(re.search(r"[\[{].*[\]}]", text, re.S)[0])
            except (TypeError, ValueError):
                continue
        raise RuntimeError(f"no usable answer: {r.status_code} {r.text[:200]}")


def numbered(items):
    return "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))


async def summarise(m, text, lang, size):
    """One plain summary, as close as we can get to `size` letters."""
    best, want = "", size
    for _ in range(4):
        words = max(5, round(want / 6))
        s = await m.ask(f"You summarise lectures. Write in {LANGUAGES[lang][1]}, as plain text.",
                        f"Summarise this part of a lecture in about {words} words ({want} characters).\n\n{text}",
                        plain=True)
        if not best or abs(len(s) - size) < abs(len(best) - size):
            best = s
        if abs(len(best) - size) <= .1 * size:
            break
        want = round(want * size / max(1, len(s)))
    return best


ANSWER = ("A student missed part of a lecture. All they have is the note below, which may be empty. "
          "Answer each question in a few English words, using the note. If the note does not say, "
          "make up the most likely answer yourself. Never say that something is unknown or not mentioned. Reply with only a JSON list of strings, one per question.")
MARK = ("You mark short answers. For each question you get the correct answer and a student's answer. "
        "Mark true if the student's answer gives the key fact in the correct answer, in any wording or language. "
        "Mark false if it is wrong, vague, or only part of a fact that needs all its parts. "
        "Reply with only a JSON list with one object per question, keys in this order: "
        '{"why": "a few words comparing the two", "right": true or false}.')
CHECK = ("You check whether notes are faithful to a lecture. For each numbered sentence, decide whether the lecture "
         "supports everything it claims. Translation, simpler words and leaving things out are fine. A sentence is "
         "unsupported if it adds a fact, reason or example the teacher did not give, changes a meaning or number, or "
         "says the wrong person or thing did something. The lecture is an automatic transcript, so allow for "
         "misheard words. Reply with only a JSON list with one object per sentence: "
         '{"supported": true or false, "why": "a few words"}.')


def sentences(text):
    done, rest = split_sentences(text)
    return done + [rest.strip()] * bool(rest.strip())


async def score(_):
    m, whispers, questions = Marker(), load(f"{RUN}/whispers.json"), load("questions.json")
    done = load(f"{RUN}/scores.json")

    async def answers(name, note, qs):
        got = await m.ask(ANSWER, f"Note:\n{note or '(empty, so guess every answer)'}\n\nQuestions:\n{numbered(q['q'] for q in qs)}")
        if len(got) != len(qs):
            raise RuntimeError(f"{name}: {len(got)} answers to {len(qs)} questions")
        marks = await m.ask(MARK, "\n\n".join(f"{i}. Question: {q['q']}\nCorrect: {q['a']}\nStudent: {a}"
                                              for i, (q, a) in enumerate(zip(qs, got), 1)), "low")
        if len(marks) != len(qs):
            raise RuntimeError(f"{name}: {len(marks)} marks for {len(qs)} questions")
        return [{"answer": str(a), "right": x["right"] is True, "why": x.get("why", "")} for a, x in zip(got, marks)]

    async def faults(name, note, lecture, start, end):
        parts = sentences(note)
        got = await m.ask(CHECK, f"Lecture:\n{said(lecture, start - 60, end + 3)}\n\nSentences:\n{numbered(parts)}", "low")
        if len(got) != len(parts):
            raise RuntimeError(f"{name}: {len(got)} checks for {len(parts)} sentences")
        return [{"text": p, "supported": g["supported"] is True, "why": g.get("why", "")} for p, g in zip(parts, got)]

    async def one(lecture, gap, tap, lang):
        name, qs = f"{lecture}-{gap}-{lang}", questions[f"{lecture}-{gap}"]
        old = done.get(name, {})
        if name not in whispers or old and "answers" in old["whisper"]:
            return
        w = whispers[name]
        note = " ".join(s for r in w["rounds"] for s in r["sentences"])
        if old:                                  # only the answers were cleared, to mark them again
            plain = old["summary"]["text"]
            a, b = await asyncio.gather(answers(name, note, qs), answers(name, plain, qs))
            c, d = old["whisper"]["facts"], old["summary"]["facts"]
        else:
            plain = await summarise(m, said(lecture, tap - gap, tap), lang, len(note))
            a, b, c, d = await asyncio.gather(
                answers(name, note, qs), answers(name, plain, qs),
                faults(name, note, lecture, tap - gap, w["covered_to"]),
                faults(name, plain, lecture, tap - gap, tap))
        done[name] = {"whisper": {"text": note, "answers": a, "facts": c}, "summary": {"text": plain, "answers": b, "facts": d}}
        save(f"{RUN}/scores.json", done)
        print(name, sum(x["right"] for x in a), sum(x["right"] for x in b), "of", len(qs), flush=True)

    async def nothing(lecture, gap):
        name = f"{lecture}-{gap}-nothing"
        if name not in done:
            done[name] = {"nothing": {"answers": await answers(name, "", questions[f"{lecture}-{gap}"])}}
            save(f"{RUN}/scores.json", done)

    todo = [one(l, g, t, x) for l, g, t, other in windows() for x in ("hi", other)]
    todo += [nothing(l, g) for l, g, _, _ in windows()]
    for r in await asyncio.gather(*todo, return_exceptions=True):
        if r:
            print("FAILED", repr(r)[:300])
    print(m.calls, "calls")
    await m.api.close()


# --- report ---
def spread(by_lecture, stat):
    """95% range from resampling whole lectures, since gaps in one lecture are alike."""
    rng, groups = random.Random(0), list(by_lecture.values())
    got = sorted(stat([x for g in rng.choices(groups, k=len(groups)) for x in g]) for _ in range(4000))
    return got[100], got[3899]


async def report(_):
    whispers, scores = load(f"{RUN}/whispers.json"), load(f"{RUN}/scores.json")
    order = [(l, g, t, x) for l, g, t, other in windows() for x in ("hi", other) if f"{l}-{g}-{x}" in whispers]
    print(f"{len(order)} catch-ups, {len(SOURCES)} lectures\n")
    print("gap  n  first sound (median, worst)  caught up (median, worst)  still behind after  rounds")
    for gap in [*TAPS, None]:
        ws = [whispers[f"{l}-{g}-{x}"] for l, g, _, x in order if gap in (g, None)]
        f, c = [w["first_sound_s"] for w in ws if w["first_sound_s"]], [w["caught_up_s"] for w in ws]
        print(f"{gap or 'all':>4} {len(ws):3} {median(f):6.2f} {max(f):5.2f}   {median(c):6.1f} {max(c):5.1f}   "
              f"{median(w['left_behind_s'] for w in ws):5.1f}   {mean(len(w['rounds']) for w in ws):.1f}")
    print("\nquestions right: whisper, summary, nothing")
    for label, keep in [*((f"{g} s", lambda l, gg, x, g=g: gg == g) for g in TAPS),
                        ("Hindi", lambda l, g, x: x == "hi"), ("others", lambda l, g, x: x != "hi"),
                        *((k, lambda l, g, x, k=k: l == k) for k in SOURCES), ("all", lambda *_: True)]:
        rows, diff = {"whisper": [], "summary": [], "nothing": []}, {}
        for l, g, _, x in order:
            if keep(l, g, x) and f"{l}-{g}-{x}" in scores and f"{l}-{g}-nothing" in scores:
                s = {**scores[f"{l}-{g}-{x}"], **scores[f"{l}-{g}-nothing"]}
                for k in rows:
                    rows[k] += [a["right"] for a in s[k]["answers"]]
                diff.setdefault(l, []).extend(a["right"] - b["right"] for a, b in
                                              zip(s["whisper"]["answers"], s["summary"]["answers"]))
        n = len(rows["whisper"])
        if n:
            extra = "" if label != "all" else "  whisper minus summary, 95%% range: %+.0f to %+.0f points" % tuple(
                100 * v for v in spread(diff, mean))
            print(f"{label:>13} {n:4} " + "  ".join(f"{100 * mean(v):3.0f}%" for v in rows.values()) + extra)
    print("\nunsupported by the lecture: share of notes, share of sentences")
    for k in ("whisper", "summary"):
        notes = [scores[n][k]["facts"] for l, g, _, x in order if (n := f"{l}-{g}-{x}") in scores]
        parts = [f for n in notes for f in n]
        print(f"{k:>8} {sum(any(not f['supported'] for f in n) for n in notes)} of {len(notes)} notes, "
              f"{sum(not f['supported'] for f in parts)} of {len(parts)} sentences, "
              f"{mean(len(scores[f'{l}-{g}-{x}'][k]['text']) for l, g, _, x in order if f'{l}-{g}-{x}' in scores):.0f} letters on average")


if __name__ == "__main__":
    steps = {f.__name__: f for f in (fetch, listen, judge, whisper, score, report)}
    if len(sys.argv) < 2 or sys.argv[1] not in steps:
        sys.exit(__doc__)
    asyncio.run(steps[sys.argv[1]](sys.argv[2:]))
