"""Stand-in for Sarvam, following its documented message shapes. For tests and
offline UI work only: `python -m tests.fake_sarvam` then set SARVAM_BASE."""
import asyncio
import base64
import io
import json
import math
import struct
import wave

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse

LECTURE = [
    "Good morning, please settle down, attendance will be taken later.",
    "Today we look at hash tables, which map a key to a slot in an array.",
    "The hash function decides the slot, so a good one spreads keys evenly.",
    "Two keys landing in the same slot is called a collision.",
    "With chaining, each slot holds a linked list of the colliding keys.",
    "With open addressing, we probe for the next free slot instead.",
    "Load factor is the number of keys divided by the number of slots.",
    "This will definitely come in the exam, so write it down.",
    "When the load factor gets high, we resize the table and rehash every key.",
    "Rehashing is expensive once, but the average insert is still constant time.",
]
EVERY_S = 5
app = FastAPI()
seen = {"chat": [], "tts": [], "prism": 0}


def allowed(headers):
    return headers.get("api-subscription-key") == "test-key"


@app.websocket("/speech-to-text-realtime/ws")
async def stt(ws: WebSocket):
    if not allowed(ws.headers):
        return await ws.close(4001)
    await ws.accept()
    heard, sent = 0, 0
    try:
        while True:
            m = json.loads(await ws.receive_text())
            assert m["event"] == "audio_input"
            heard += len(base64.b64decode(m["audio"])) / 32_000
            line = LECTURE[sent % len(LECTURE)]
            into = heard - sent * EVERY_S
            if into >= EVERY_S:
                await ws.send_json({"event": "transcript.final", "utterance_idx": sent, "text": line,
                                    "start_s": sent * EVERY_S, "end_s": (sent + 1) * EVERY_S - .3,
                                    "language": "en-IN", "language_confidence": "0.9"})
                sent += 1
            elif into > 1:
                words = line.split()
                await ws.send_json({"event": "transcript.partial", "utterance_idx": sent,
                                    "text": " ".join(words[: int(len(words) * into / EVERY_S)])})
    except WebSocketDisconnect:
        pass


@app.post("/v2/chat/completions")
async def chat(req: Request):
    if not allowed(req.headers):
        return JSONResponse({}, 401)
    body = await req.json()
    seen["chat"].append(body)
    missed = body["messages"][1]["content"].split("not listening:\n")[1].split("\n\n")[0]
    if "overload" in missed:
        return JSONResponse({}, 503)
    limit = 10 * int(body["messages"][0]["content"].split("exactly ")[1].split()[0])
    text = "Suno. " + " ".join(missed.split()[: limit - 1])

    async def stream():
        for w in text.split(" "):
            await asyncio.sleep(.02)
            yield "data: " + json.dumps({"choices": [{"delta": {"content": w + " "}}]}) + "\n\n"
        yield 'data: {"choices": [], "usage": {}}\n\ndata: [DONE]\n\n'
    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/text-to-speech/stream")
async def tts(req: Request):
    if not allowed(req.headers):
        return JSONResponse({}, 401)
    body = await req.json()
    seen["tts"].append(body)
    # Hum whose length matches the words, so timing in the page is realistic.
    n = int(16_000 * max(.5, len(body["text"].split()) / 2.4))
    pcm = b"".join(struct.pack("<h", int(2500 * math.sin(i * .08) * abs(math.sin(i * .0012)))) for i in range(n))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16_000)
        w.writeframes(pcm)
    return Response(out.getvalue(), media_type="audio/wav")


@app.post("/v2/systemone")
async def prism(req: Request):
    if not allowed(req.headers):
        return JSONResponse({}, 401)
    said = (await req.json())["state"]["teacher_said"]
    seen["prism"] += 1
    return {"model": "sarvam-prism", "answers": {
        "content": {"type": "noul", "noul": .05 if "attendance" in said else .95},
        "exam": {"type": "noul", "noul": .97 if "exam" in said else .04}}, "usage": {}}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, port=8099, log_level="warning")
