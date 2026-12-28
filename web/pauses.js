/* Whispering in the teacher's pauses. Pure logic with no browser calls, so that
   tools/pauses.mjs and the tests run exactly what the page runs. */
export const RATE = 16000, FRAME = 320;                    // 20 ms

export const RULES = {
  wait: 3,            // longest wait for a pause before a sentence, in seconds
  hold: .6,           // longest wait in the middle of one, when the teacher starts again
  share: .6,          // all waiting in one catch-up, as a share of what has been whispered so far...
  allowance: 3,       // ...plus this many seconds
  fit: 0,             // start only if this share of the next phrase should fit in the pause. 0: any pause will do,
                      // since most are too short for a sentence and holding out for a long one costs more than it saves
  barely: .1,         // a teacher who pauses less than this share of the time is not waited for
};

const at = (sorted, p) => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];

/** Hears the lecture 20 ms at a time: is the teacher speaking, and how long do their pauses last? */
export class Ear {
  constructor() {
    this.now = 0; this.speaking = true; this.quietSince = null; this.loud = 0;
    this.levels = []; this.cut = null; this.pauses = []; this.rest = new Float32Array(0);
  }
  hear(pcm) {
    const all = new Float32Array(this.rest.length + pcm.length);
    all.set(this.rest); all.set(pcm, this.rest.length);
    let i = 0;
    for (; i + FRAME <= all.length; i += FRAME) {
      let sum = 0;
      for (let k = i; k < i + FRAME; k++) sum += all[k] * all[k];
      this.frame(10 * Math.log10(sum / FRAME + 1));
    }
    this.rest = all.slice(i);
  }
  frame(db) {
    this.levels.push(db);
    if (this.levels.length > 1500) this.levels.shift();     // the last 30 s, so it follows the room
    const n = Math.round(this.now / .02);
    if (n % 50 === 49) {
      const s = [...this.levels].sort((a, b) => a - b), top = at(s, .9), floor = Math.max(at(s, .05), top - 45);
      this.cut = top - floor < 6 ? null : floor + .4 * (top - floor);   // too even to tell speech from noise
    }
    this.now = (n + 1) * .02;
    if (this.cut === null) return;
    if (db < this.cut) { this.loud = 0; this.quietSince ??= this.now - .02; }
    else if (++this.loud >= 3) {                            // 60 ms of sound: a click is not speech
      const long = this.quietSince === null ? 0 : this.now - .06 - this.quietSince;
      if (long >= .3) this.pauses.push([this.quietSince, long]);
      this.quietSince = null;
    }
    this.speaking = this.paused < .2;
  }
  /** Seconds since the teacher stopped, 0 while they speak. */
  get paused() { return this.quietSince === null ? 0 : this.now - this.quietSince; }
  /** Share of the last minute spent in pauses. */
  get share() {
    const from = Math.max(0, this.now - 60);
    return this.pauses.reduce((sum, [start, long]) => sum + (start > from ? long : 0), 0) / Math.max(1, this.now - from);
  }
  /** Seconds this pause should still last: what this teacher's pauses of at least this length went on to do. */
  get left() {
    const longer = this.pauses.slice(-60).map(p => p[1] - this.paused).filter(x => x > 0).sort((a, b) => a - b);
    return longer.length < 3 ? .3 : at(longer, .5);
  }
}

/** Decides when each phrase of a catch-up is spoken. `now` is any clock in seconds, the same one each time. */
export class Timing {
  constructor(ear, rules = RULES) {
    this.ear = ear; this.rules = rules; this.queue = [];
    this.waited = this.spoken = this.endAt = 0; this.since = null;
  }
  add(...phrases) { this.queue.push(...phrases); }
  /** The phrases to start now, each with the time to start it. Call on every bit of lecture. */
  next(now) {
    const go = [];
    while (this.queue.length && now >= this.endAt - .12 && this.ready(this.queue[0])) {
      const at = Math.max(now + .03, this.endAt), p = this.queue.shift();
      this.endAt = at + p.seconds;
      go.push({ ...p, at });
    }
    return go;
  }
  get waiting() { return this.since !== null; }
  ready(phrase) {
    const { ear, rules } = this;
    this.since ??= ear.now;
    const waiting = ear.now - this.since;
    const patience = Math.min(phrase.first ? rules.wait : rules.hold,
                              rules.allowance + rules.share * this.spoken - this.waited);
    const pause = !ear.speaking && ear.left >= Math.min(1, rules.fit * phrase.seconds);
    if (!pause && ear.cut !== null && ear.share >= rules.barely && waiting < patience) return false;
    this.waited += waiting; this.spoken += phrase.seconds; this.since = null;
    return true;
  }
}

/** Cuts a spoken sentence at its own silences, so it can wait there. Returns [[start, end], ...] in seconds. */
export function phrases(samples, rate, gap = .12, least = .6) {
  const n = Math.round(rate * .01), loud = [];
  let top = 0;
  for (let i = 0; i + n <= samples.length; i += n) {
    let sum = 0;
    for (let k = i; k < i + n; k++) sum += samples[k] * samples[k];
    loud.push(Math.sqrt(sum / n)); top = Math.max(top, loud.at(-1));
  }
  const parts = [];
  loud.forEach((v, i) => {
    if (v < top * .03) return;
    const t = i * .01, last = parts.at(-1);
    if (last && t - last[1] < gap) last[1] = t + .01; else parts.push([t, t + .01]);
  });
  for (let i = parts.length - 1; i > 0; i--)                // no single words on their own
    if (parts[i][1] - parts[i][0] < least || parts[i - 1][1] - parts[i - 1][0] < least) {
      parts[i - 1][1] = parts[i][1]; parts.splice(i, 1);
    }
  const end = samples.length / rate;
  return parts.length ? parts.map(([a, b]) => [Math.max(0, a - .03), Math.min(end, b + .05)]) : [[0, end]];
}
