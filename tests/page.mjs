/* Runs web/app.js in Node with a pretend browser: argv[2] is the page's query string.
   Plays one catch-up of two sentences over a lecture of 3 s hums and 1 s pauses, and prints what happened. */
const RATE = 16000, page = new URL("../web/app.js", import.meta.url);
let clock = 0;
const timers = [], sent = [], played = [], gains = [], nodes = {};
const element = () => new Proxy({ dataset: {}, style: {}, text: "", classList: { add() {}, remove() {}, toggle() {} } }, {
  get: (o, k) => k in o ? o[k] : k === "append" ? (...x) => { for (const y of x) if (typeof y === "string") o.text += y; } :
    k === "querySelectorAll" ? () => [] : k === "querySelector" ? () => null : () => {} });
const node = () => ({ connect: x => x });
const param = () => ({ setTargetAtTime: v => gains.push(v) });
let tap, socket;
const made = [];
Object.assign(globalThis, {
  location: { search: process.argv[2] || "", href: "http://localhost/" }, localStorage: {},
  document: { getElementById: id => nodes[id] ??= element(), createElement: () => { const e = element(); made.push(e); return e; },
              querySelectorAll: () => [], querySelector: () => ({ value: "30" }) },
  fetch: async () => ({ ok: true, json: async () => ({ languages: { hi: "Hindi" } }) }),
  Option: class {}, ResizeObserver: class { observe() {} }, Blob: class {}, setInterval() {},
  setTimeout: (f, ms = 0) => { timers.push([clock + ms / 1000, f]); return timers.length; }, clearTimeout() {},
  Audio: class { play() {} pause() {} },
  AudioContext: class { audioWorklet = { addModule: async () => {} }; destination = {}; get currentTime() { return clock; }
    async resume() {} close() {} createGain() { return { ...node(), gain: param() }; } createMediaElementSource() { return node(); }
    async decodeAudioData() { const x = Float32Array.from({ length: 2.5 * RATE }, (_, i) => i > RATE && i < 1.4 * RATE ? 0 : Math.sin(i * .06));
      return { duration: 2.5, sampleRate: RATE, getChannelData: () => x }; } },
  AudioWorkletNode: class { port = {}; constructor() { tap = this; } }, BiquadFilterNode: class { connect = x => x; },
  StereoPannerNode: class { connect = x => x; },
  AudioBufferSourceNode: class { connect = x => x; start(at, from, seconds) { played.push([+at.toFixed(2), +from.toFixed(2), +seconds.toFixed(2)]); } },
  WebSocket: class { readyState = 1; constructor() { socket = this; } send(m) { if (typeof m === "string") sent.push({ at: +clock.toFixed(1), ...JSON.parse(m) }); } close() {} },
});
URL.createObjectURL = () => "blob:x"; URL.revokeObjectURL = () => {};
const settle = async () => { for (let i = 0; i < 20; i++) await null; await new Promise(setImmediate); };
const server = async m => { socket.onmessage({ data: JSON.stringify(m) }); await settle(); };
const lecture = async seconds => {
  for (const end = clock + seconds; clock < end - .01;) {
    const x = Int16Array.from({ length: 1600 }, (_, i) => ((clock + i / RATE) % 4 < 3 ? 6000 : 20) * Math.sin(i * .06));
    clock += .1; tap.port.onmessage({ data: x.buffer });
    for (const t of timers.splice(0)) if (t[0] <= clock) t[1](); else timers.push(t);
    await settle();
  }
};
await import(page);
nodes["src-demo"].onclick(); await settle();
await server({ type: "ready" }); await lecture(40.5);
nodes.lost.onclick();
await server({ type: "whisper", round: 1, gap: 30 });
for (const text of ["One.", "Two."]) await server({ type: "speech", round: 1, text, audio: "AAAA" });
await server({ type: "whisper_end", round: 1 });
await lecture(14);
await server({ type: "caught_up", rounds: 1, missed: 30, took: 9, text: "" }); await lecture(1);
console.log(JSON.stringify({ played, sent, gains, texts: made.map(e => e.text + (e.textContent ?? "")), button: nodes.lost.textContent, error: nodes.error.textContent }));
