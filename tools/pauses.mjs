/* Runs web/pauses.js for tools/evaluate.py. One JSON message a line in, one reply a line out:
   {"hear": base64 PCM16 at 16 kHz} or {"say": base64 PCM16, "id": n} -> what to play now, and how things stand. */
import readline from "node:readline";
import { Ear, Timing, phrases, RATE } from "../web/pauses.js";

const ear = new Ear(), timing = new Timing(ear);
const pcm = b64 => { const b = Buffer.from(b64, "base64"); return new Int16Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)); };

for await (const line of readline.createInterface({ input: process.stdin })) {
  const m = JSON.parse(line);
  if (m.hear) ear.hear(pcm(m.hear));
  if (m.say) timing.add(...phrases(pcm(m.say), RATE).map(([a, b], i) => ({ id: m.id, from: a, seconds: b - a, first: !i })));
  console.log(JSON.stringify({ play: timing.next(ear.now), left: timing.queue.length, endAt: timing.endAt, waited: timing.waited, share: ear.share }));
}
