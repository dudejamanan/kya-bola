"""Thin clients for the four Sarvam APIs this app uses."""
import base64
import json
import os
from urllib.parse import urlencode

import httpx
import websockets

BASE = os.environ.get("SARVAM_BASE", "https://api.sarvam.ai")

# language -> (code, name used in the prompt, Bulbul v4 flash speaker)
LANGUAGES = {
    "hi": ("hi-IN", "Hindi", "shalini_hi_companion"),
    "en": ("en-IN", "English", "shalini_en_companion"),
    "ta": ("ta-IN", "Tamil", "nila_ta_customer"),
    "te": ("te-IN", "Telugu", "sravani_te_companion"),
    "kn": ("kn-IN", "Kannada", "chaitra_kn_conversation"),
    "ml": ("ml-IN", "Malayalam", "anagha_ml_companion"),
    "bn": ("bn-IN", "Bengali", "roopa_bn_conversational"),
    "mr": ("mr-IN", "Marathi", "ishita_mr_conversational"),
    "gu": ("gu-IN", "Gujarati", "pooja_gu_conversational"),
    "pa": ("pa-IN", "Punjabi", "anand_pa_conversation"),
    "od": ("od-IN", "Odia", "snigdha_or_customer"),
}


class SarvamError(Exception):
    """Carries a message that is safe to show to the user."""


def _explain(status):
    return {
        401: "Sarvam rejected the API key. Check SARVAM_API_KEY.",
        403: "Sarvam rejected the API key. Check SARVAM_API_KEY.",
        402: "The Sarvam account is out of credits.",
        429: "Sarvam is rate limiting us. Wait a few seconds and try again.",
        503: "Sarvam is overloaded. Try again in a few seconds.",
    }.get(status, f"Sarvam returned an error ({status}).")


class Sarvam:
    def __init__(self, key):
        self.key = key
        self.http = httpx.AsyncClient(
            base_url=BASE, timeout=20, headers={"api-subscription-key": key},
            limits=httpx.Limits(keepalive_expiry=120))     # reconnecting at a tap costs most of a second

    async def close(self):
        await self.http.aclose()

    def listen(self):
        """Saaras v4 realtime socket for lecture audio in any mix of languages."""
        query = urlencode({
            "language_code": "auto", "model": "saaras:v4", "mode": "codemix",
            "stream_type": "balanced", "endpointing": "vad", "encoding": "linear16",
            "sample_rate": 16000, "return_timestamps": "true", "silence_duration_ms": 500,
        })
        url = BASE.replace("http", "ws", 1) + "/speech-to-text-realtime/ws?" + query
        return websockets.connect(
            url, additional_headers={"API-SUBSCRIPTION-KEY": self.key}, max_size=2**22)

    @staticmethod
    def audio_event(pcm):
        return json.dumps({"event": "audio_input", "audio": base64.b64encode(pcm).decode()})

    async def write(self, messages, max_tokens, model="sarvam-105b"):
        """Stream text from Sarvam 105B."""
        body = {"model": model, "stream": True, "messages": messages,
                "max_tokens": max_tokens, "temperature": 0.3}
        if model == "sarvam-105b":
            body["reasoning_effort"] = "none"      # thinking first would delay the whisper
        async with self.http.stream("POST", "/v2/chat/completions", json=body) as r:
            if r.status_code != 200:
                raise SarvamError(_explain(r.status_code))
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                choices = json.loads(data).get("choices") or []
                if choices and (text := (choices[0].get("delta") or {}).get("content")):
                    yield text

    async def speak(self, text, lang, pace=1.1):
        """One sentence of Bulbul speech as MP3 bytes."""
        code, _, speaker = LANGUAGES[lang]
        r = await self.http.post("/text-to-speech/stream", json={
            "text": text, "model": "bulbul:v4-flash", "speaker": speaker,
            "language_code": code, "pace": pace, "output_audio_codec": "mp3"})
        if r.status_code != 200:
            raise SarvamError(_explain(r.status_code))
        return r.content

    async def judge(self, latest):
        """Prism: is this only about running the room, and is it flagged as important?"""
        r = await self.http.post("/v2/systemone", json={
            "model": "sarvam-prism",
            "state": {"teacher_said": latest},
            "questions": {
                # Asking "is this subject matter?" dropped half of real teaching, which comes in fragments.
                "room": {"type": "noul", "instructions":
                    "Is the teacher only running the room here, such as attendance, seating, lights, "
                    "curtains, the microphone, asking for quiet or breaks? Answer no for subject matter, "
                    "examples, stories, questions to the class, and unfinished phrases."},
                "exam": {"type": "noul", "instructions":
                    "Is the teacher warning students that this is likely to be asked in an exam, "
                    "test or quiz, carries marks, or must be memorised? Answer no when the teacher "
                    "is only writing or naming something on the board, recalling an earlier class, "
                    "explaining a property, or announcing a timetable."},
            }})
        if r.status_code != 200:
            raise SarvamError(_explain(r.status_code))
        a = r.json()["answers"]
        return a["room"]["noul"], a["exam"]["noul"]
