"""Make web/demo.mp3, an original sample lecture read by Bulbul. Needs `pip install imageio-ffmpeg`."""
import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from app.sarvam import Sarvam  # noqa: E402
from app.server import api_key  # noqa: E402

LECTURE = """Okay, good morning everyone. Please settle down. Last bench, please stop talking.
Today we are starting hash tables. Think about your phone contacts. You type a name, and the number comes instantly.
In an array, finding a name means checking one by one. For a million names, that is very slow.
A hash table does it differently. It takes your key, passes it through a hash function, and gets a slot number directly.
So the hash function converts a key into an index. A good hash function spreads the keys evenly across all the slots.
Now, what is the problem? Two different keys can give the same slot. This is called a collision.
Collisions will always happen, because there are far more possible keys than slots. So we need a way to handle them.
The first method is chaining. Every slot holds a linked list. If two keys land in the same slot, both go into that list.
The second method is open addressing. If the slot is full, we simply look for the next free slot. This is called probing.
Someone's phone is ringing. Please keep it on silent. Yes, attendance will be taken at the end.
Now listen carefully. Load factor is the number of keys divided by the number of slots.
If you have seventy keys and one hundred slots, the load factor is zero point seven.
This definition will definitely come in the exam, so please write it down.
When the load factor becomes too high, collisions increase, and searching becomes slow again.
So we resize. We make a bigger table, usually double the size, and insert every key again. This is called rehashing.
Rehashing one time is costly. But it happens rarely, so on average, inserting is still constant time.
But remember, the worst case is still linear. If every key lands in the same slot, you are back to searching a list.
That is why the choice of hash function matters so much. In the next class, we will write one in Python.""".splitlines()


async def main():
    api = Sarvam(api_key())
    with tempfile.TemporaryDirectory() as tmp:
        few = asyncio.Semaphore(6)

        async def read(i, text):
            async with few:
                r = await api.http.post("/text-to-speech/stream", json={
                    "text": text, "model": "bulbul:v4-flash", "speaker": "shubh_enhi_ads",
                    "language_code": "en-IN", "pace": 0.95, "output_audio_codec": "mp3"})
                r.raise_for_status()
                Path(tmp, f"{i}.mp3").write_bytes(r.content)
                return f"{i}.mp3"

        names = await asyncio.gather(*(read(i, t) for i, t in enumerate(LECTURE)))
        inputs = [x for n in names for x in ("-i", str(Path(tmp, n)))]
        pads = "".join(f"[{i}:a]aresample=24000,apad=pad_dur=0.8[a{i}];" for i in range(len(names)))
        joined = "".join(f"[a{i}]" for i in range(len(names)))
        subprocess.run([get_ffmpeg_exe(), "-y", "-loglevel", "error", *inputs, "-filter_complex",
                        f"{pads}{joined}concat=n={len(names)}:v=0:a=1", "-b:a", "64k",
                        str(ROOT / "web" / "demo.mp3")], check=True)
    await api.close()


asyncio.run(main())
