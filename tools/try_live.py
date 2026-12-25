"""Play a recording to the running server in real time, tap, and time it.
python tools/try_live.py web/demo.mp3 --start 20 --tap 32 --back 30 --lang hi"""
import argparse
import asyncio
import base64
import json
import subprocess
import sys
import time

import websockets
from imageio_ffmpeg import get_ffmpeg_exe

sys.stdout.reconfigure(encoding="utf-8")


async def main(a):
    pcm = subprocess.run([get_ffmpeg_exe(), "-loglevel", "error", "-ss", str(a.start), "-i", a.file, "-f", "s16le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, check=True).stdout
    async with websockets.connect(a.url, max_size=2**24) as ws:
        t0 = tap = None

        async def feed():
            nonlocal t0, tap
            t0 = time.perf_counter()
            for i in range(0, len(pcm), 3200):
                at = i / 32000
                if tap is None and at >= a.tap:
                    tap = time.perf_counter()
                    await ws.send(json.dumps({"type": "lost", "seconds": a.back}))
                await ws.send(pcm[i:i + 3200])
                await asyncio.sleep(max(0, t0 + at + .1 - time.perf_counter()))

        await ws.send(json.dumps({"type": "lang", "lang": a.lang}))
        job, heard_until = None, 0
        async for raw in ws:
            m = json.loads(raw)
            clock = f"{time.perf_counter() - t0:6.1f}" if t0 else "      "
            kind = m.pop("type")
            if kind == "ready":
                job = asyncio.create_task(feed())
            elif kind == "speech":
                now = time.perf_counter()
                seconds = len(base64.b64decode(m["audio"])) * 8 / a.bitrate
                if m["round"] == 1 and not heard_until:
                    print(f"{clock} FIRST SOUND {1000 * (now - tap):.0f} ms after the tap")
                heard_until = max(now, heard_until) + seconds
                print(f"{clock} whisper {m['round']} ({seconds:.1f} s): {m['text']}")
            elif kind == "whisper_end":
                wait = max(0, heard_until - time.perf_counter() - 2)
                asyncio.get_running_loop().call_later(
                    wait, lambda: asyncio.create_task(ws.send('{"type":"nearly_done"}')))
            elif kind != "partial":
                print(clock, kind, {k: v for k, v in m.items() if k != "audio"})
                if kind in ("caught_up", "whisper_failed", "error"):
                    break
        job and job.cancel()


p = argparse.ArgumentParser()
p.add_argument("file"), p.add_argument("--start", type=float, default=0), p.add_argument("--tap", type=float, default=32)
p.add_argument("--back", type=float, default=30), p.add_argument("--lang", default="hi")
p.add_argument("--url", default="ws://localhost:8000/ws"), p.add_argument("--bitrate", type=int, default=128000)
asyncio.run(main(p.parse_args()))
