"""Print real whispers for fixed lecture stretches and flag obvious faults."""
import asyncio
import re
import subprocess
import sys
import time
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.engine import room_for_more, split_sentences, whisper_sentences, whisper_seconds  # noqa: E402
from app.sarvam import Sarvam  # noqa: E402
from app.server import api_key, prompt  # noqa: E402

# name, seconds, before, missed, exam hint
STRETCHES = [
    ("intro", 31, "", "Today we are starting hash tables. Think about your phone contacts. You type a name and the number comes instantly. In an array, finding a name means checking one by one. For a million names, that is very slow. A hash table does it differently. It takes your key, passes it through a hash function, and gets a slot number directly. So the hash function converts a key into an index.", ""),
    ("exam", 30, "The second method is open addressing.", "Load factor is the number of keys divided by the number of slots. If you have 70 keys and 100 slots, the load factor is 0.7. This definition will definitely come in the exam, so please write it down. When the load factor becomes too high, collisions increase, and searching becomes slow again. So we resize. We make a bigger table, usually double the size, and insert every key again. This is called rehashing.", "This definition will definitely come in the exam, so please write it down."),
    ("short", 11, "A good hash function spreads the keys evenly.", "Now, what is the problem? 2 different keys can give the same slot. This is called a collision.", ""),
]
MODELS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["sarvam-105b"]


def seconds(mp3):
    pcm = subprocess.run([get_ffmpeg_exe(), "-loglevel", "error", "-i", "-", "-f", "s16le", "-ac", "1",
                          "-ar", "16000", "-"], input=mp3, capture_output=True, check=True).stdout
    return len(pcm) / 32000


async def main(langs):
    api, few = Sarvam(api_key()), asyncio.Semaphore(6)

    async def one(model, lang, name, secs, before, missed, exam):
        want, goal = whisper_sentences(secs), whisper_seconds(secs)
        async with few:
            t, first, out = time.perf_counter(), 0, ""
            async for p in api.write(prompt(lang, missed, before, "", want, exam), want * 120 + 60, model):
                first = first or time.perf_counter() - t
                out += p
            done, rest = split_sentences(out)
            parts = done + ([rest.strip()] if rest.strip() else [])
            wrote, said, spoken = len(parts), [], 0.0
            for s in parts:                        # stop where the app would
                if not room_for_more(len(said), spoken, secs):
                    break
                said.append(s)
                spoken += seconds(await api.speak(s, lang))
            out = " ".join(said)
        faults = []
        if spoken > goal * 1.4:
            faults.append("TOO LONG")
        if bool(exam) != bool(re.search("exam|এক্সাম|পরীক্ষা|एग्जाम|परीक्षा|பரீட்சை|தேர்வு", out, re.I)):
            faults.append("EXAM WRONG")
        if lang == "en" and re.search(r"[^\x00-\x7f‘’“”–—]|(unnu|enkil|adu|undi|kku|thu|aam)\b", out):
            faults.append("NOT ENGLISH")
        if re.search(r"[A-Z]+_[A-Z]+|[*#:\[\]]", out):
            faults.append("LABEL")
        return f"{model[-13:]:>13} {lang} {name:5} {first * 1000:4.0f} ms {len(said)}/{want} sentences, wrote {wrote}, {spoken:4.1f}/{goal:.0f} s {' '.join(faults) or 'ok'}\n    {out.strip()}"

    for text in await asyncio.gather(*(one(m, l, *s) for l in langs for s in STRETCHES for m in MODELS)):
        print(text)
    await api.close()


asyncio.run(main(sys.argv[1].split(",") if len(sys.argv) > 1 else ["hi", "ta", "en"]))
