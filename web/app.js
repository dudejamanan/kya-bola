import { Ear, Timing, phrases } from "./pauses.js";

const PAUSES = new URLSearchParams(location.search).get("pauses") === "1";   // off: see "Waiting for pauses" in the README
const $ = id => document.getElementById(id);
const S = { ws: null, ctx: null, stops: [], bytes: 0, behind: null, whisper: null, lost: 0 };
const now = () => S.bytes / 32000;                       // lecture seconds, same clock as the server
const mmss = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

const status = await (await fetch("api/status")).json();
for (const [code, name] of Object.entries(status.languages))
  $("lang").add(new Option(code === "en" ? "English" : name, code));
$("lang").value = localStorage.lang || "hi";
$("lang").onchange = () => { localStorage.lang = $("lang").value; tell({ type: "lang", lang: $("lang").value }); };
fetch("demo.mp3", { method: "HEAD" }).then(r => { $("src-demo").hidden = !r.ok; });

const tell = m => S.ws?.readyState === 1 && S.ws.send(typeof m === "object" && !(m instanceof ArrayBuffer) ? JSON.stringify(m) : m);

/* --- where the lecture comes from --- */
$("src-demo").onclick = () => begin(() => fromFile("demo.mp3"));
$("src-file").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) begin(() => fromFile(URL.createObjectURL(f))); };
$("src-mic").onclick = () => begin(async () => {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true } });
  return fromStream(stream);
});
$("src-tab").hidden = !navigator.mediaDevices?.getDisplayMedia;            // phones cannot share a tab
$("src-tab").onclick = () => begin(async () => {
  const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
  if (!stream.getAudioTracks().length) {
    stream.getTracks().forEach(t => t.stop());
    throw new Error("That tab was shared without sound. Try again and turn on “Also share tab audio”.");
  }
  return fromStream(stream);
});

function fromStream(stream) {
  S.stops.push(() => stream.getTracks().forEach(t => t.stop()));
  stream.getAudioTracks()[0].onended = () => end();
  return { node: S.ctx.createMediaStreamSource(new MediaStream(stream.getAudioTracks())) };
}
function fromFile(url) {
  const a = new Audio(url);
  S.stops.push(() => { a.pause(); if (url.startsWith("blob:")) URL.revokeObjectURL(url); });
  a.onerror = () => end("This file can't be played. Try an MP3, M4A or WAV.");
  const node = S.ctx.createMediaElementSource(a);
  S.room = S.ctx.createGain();                            // the lecture you hear; dips under a whisper
  node.connect(S.room).connect(S.ctx.destination);
  return { node, play: () => a.play() };
}

// Averages the browser's sample rate down to the 16 kHz Saaras expects.
const TAP = `registerProcessor("tap", class extends AudioWorkletProcessor {
  constructor(){super();this.out=new Int16Array(1600);this.n=0;this.pos=0;this.sum=0;this.c=0}
  process(i){const x=i[0][0];const len=x?x.length:128;
    for(let k=0;k<len;k++){this.sum+=x?x[k]:0;this.c++;this.pos+=16000;
      if(this.pos>=sampleRate){this.pos-=sampleRate;
        this.out[this.n++]=Math.max(-1,Math.min(1,this.sum/this.c))*32767;this.sum=this.c=0;
        if(this.n===1600){this.port.postMessage(this.out.slice().buffer);this.n=0}}}
    return true}})`;

let starting = false;
async function begin(open) {
  if (starting || S.ws) return;
  starting = true; $("error").textContent = "";
  try {
    S.ctx = new AudioContext(); await S.ctx.resume();
    const src = await open();
    const url = URL.createObjectURL(new Blob([TAP], { type: "text/javascript" }));
    await S.ctx.audioWorklet.addModule(url); URL.revokeObjectURL(url);
    const tap = new AudioWorkletNode(S.ctx, "tap", { channelCount: 1, channelCountMode: "explicit", numberOfOutputs: 0 });
    const low = new BiquadFilterNode(S.ctx, { type: "lowpass", frequency: 7000 });
    const ws = S.ws = new WebSocket(new URL("ws", location.href).href.replace(/^http/, "ws"));
    ws.onmessage = e => receive(JSON.parse(e.data), { tap, low, src });
    ws.onclose = () => { if (S.ws === ws) end($("error").textContent || "The connection dropped. Start again."); };
  } catch (e) {
    end({ NotAllowedError: "Permission was not given. Allow it, then try again.",
          NotFoundError: "No microphone found. Plug one in, then try again." }[e.name] || e.message);
  } finally { starting = false; }
}

function end(message = "") {
  const ws = S.ws; S.ws = null;
  if (ws) ws.close();
  S.stops.forEach(f => f()); S.ctx?.close();
  Object.assign(S, { ctx: null, stops: [], bytes: 0, room: null, whisper: null, behind: null, ear: null, timing: null, lost: 0, result: "" });
  $("error").textContent = message;
  $("intro").hidden = false; $("live").hidden = $("controls").hidden = $("nudge").hidden = true;
  for (const c of document.querySelectorAll(".chit.old")) c.classList.remove("old");  // your notes to keep
}
$("stop").onclick = () => end();

/* --- messages from the server --- */
function receive(m, audio) {
  if (m.type === "ready") {
    tell({ type: "lang", lang: $("lang").value });
    S.ear = PAUSES ? new Ear() : null;
    audio.tap.port.onmessage = e => { S.bytes += e.data.byteLength; S.ear?.hear(new Int16Array(e.data)); tell(e.data); speakUp(); };
    audio.src.node.connect(audio.low).connect(audio.tap);
    audio.src.play?.();
    $("chalk").innerHTML = '<p class="now">Listening for the teacher. Let the class run for half a minute, then tap the red button.</p>'; $("chits").textContent = "";
    $("intro").hidden = true; $("live").hidden = $("controls").hidden = false; free();
  } else if (m.type === "partial" || m.type === "line") {
    chalk(m);
  } else if (m.type === "nudge") {
    $("nudge").textContent = `Note this down: “${m.text}”`;
    $("nudge").hidden = false; navigator.vibrate?.([80, 60, 80]);
    clearTimeout(S.nudgeTimer); S.nudgeTimer = setTimeout(() => { $("nudge").hidden = true; }, 9000);
  } else if (m.type === "whisper") {
    S.whisper = { round: m.round, gap: m.gap, until: now(), startAt: null, endAt: 0, budget: Math.min(16, Math.max(4, m.gap * .35)), ended: false, chain: Promise.resolve() };
    if (m.round === 1) S.timing = S.ear && new Timing(S.ear);
    S.whisper.waited = S.timing?.waited ?? 0;               // before this round
    if (m.round === 1) newChit(m.gap); else S.chit.append(" ");
  } else if (m.type === "speech") {
    const w = S.whisper;
    w.chain = w.chain.then(() => play(m, w)).catch(() => { S.chit.append(m.text + " "); });
  } else if (m.type === "whisper_end") {
    const w = S.whisper;
    w.chain.then(() => { w.ended = true; if (!S.timing?.queue.length) nearlyDone(w); });
  } else if (m.type === "caught_up") {
    const left = S.whisper && S.ctx ? Math.max(0, S.whisper.endAt - S.ctx.currentTime) : 0;
    setTimeout(() => {
      if (!S.ws) return;
      if (m.text) { newChit(); S.chit.append(m.text); }
      else S.result = S.label.textContent = `You missed ${mmss(m.missed)}. Caught up in ${mmss(m.took + left)}.`;
      free();
    }, left * 1000);
  } else if (m.type === "whisper_failed") {
    if (!S.chit || !S.whisper) newChit();
    const b = document.createElement("span"); b.className = "bad"; b.textContent = m.text; S.chit.append(b); free();
  } else if (m.type === "error") end(m.text);
}

function nearlyDone(w) {
  if (!S.ctx || w.told) return;
  w.told = true;
  const waited = S.timing ? S.timing.waited - w.waited : 0;
  setTimeout(() => tell({ type: "nearly_done", waited }), Math.max(0, (w.endAt - S.ctx.currentTime - 2) * 1000));
}

async function play(m, w) {
  const bytes = Uint8Array.from(atob(m.audio), c => c.charCodeAt(0));
  const buf = await S.ctx.decodeAudioData(bytes.buffer);
  if (S.timing) {
    S.timing.add(...phrases(buf.getChannelData(0), buf.sampleRate).map(([from, to], i) =>
      ({ buf, from, seconds: to - from, first: !i, text: i ? "" : m.text })));
    return speakUp();
  }
  say({ buf, from: 0, seconds: buf.duration, text: m.text, at: Math.max(S.ctx.currentTime + .03, w.endAt) }, w);
}

function say({ buf, from, seconds, text, at }, w) {
  const src = new AudioBufferSourceNode(S.ctx, { buffer: buf });
  src.connect(new StereoPannerNode(S.ctx, { pan: -.7 })).connect(S.ctx.destination);  // your friend sits on the left
  src.start(at, from, seconds); w.startAt ??= at; w.endAt = at + seconds;
  S.room?.gain.setTargetAtTime(.25, S.ctx.currentTime, .1);
  const chit = S.chit;
  if (text) setTimeout(() => { chit.append(text + " "); $("chits").scrollTop = $("chits").scrollHeight; }, (at - S.ctx.currentTime) * 1000);
}

// With ?pauses=1: on every bit of lecture, start whatever phrase fits the teacher's pause.
function speakUp() {
  const w = S.whisper, now = S.ctx?.currentTime;
  if (!S.timing || !w || !S.ctx) return;
  for (const p of S.timing.next(now)) say(p, w);
  if (S.timing.waiting && now > w.endAt) S.room?.gain.setTargetAtTime(1, now, .1);    // hear the teacher meanwhile
  if (w.ended && !S.timing.queue.length) nearlyDone(w);
}

// Stay on the newest line, even when a chit shrinks the board, unless the reader scrolled up.
let following = true;
const follow = () => { if (following) $("chalk").scrollTop = $("chalk").scrollHeight; };
for (const e of ["wheel", "touchmove", "keyup", "pointerup"]) $("chalk").addEventListener(e, () => setTimeout(() => {
  const b = $("chalk"); following = b.scrollHeight - b.scrollTop - b.clientHeight < 40; }, 150));
new ResizeObserver(follow).observe($("chalk"));

function chalk(m) {
  const box = $("chalk");
  box.querySelector(".now")?.remove();
  const p = document.createElement("p"); p.textContent = m.text;
  if (m.type === "partial") p.className = "now";
  else { p.dataset.end = m.end; if (S.whisper && m.end > S.lost - S.back && m.end <= S.lost) p.classList.add("missed"); }
  box.append(p); follow();
}

function newChit(gap) {
  for (const c of document.querySelectorAll(".chit")) c.classList.add("old");
  const chit = document.createElement("div"), label = document.createElement("small"), body = document.createElement("span");
  chit.className = "chit"; label.textContent = gap ? `At ${mmss(now())}, you'd missed ${mmss(gap)}` : `At ${mmss(now())}`;
  chit.append(label, body); $("chits").append(chit); S.chit = body; S.label = label;
}

$("lost").onclick = () => {
  const back = +document.querySelector("[name=s]:checked").value;
  S.lost = now(); S.back = back; S.result = "";
  for (const p of $("chalk").querySelectorAll("p[data-end]")) p.classList.toggle("missed", +p.dataset.end > S.lost - back);
  $("lost").disabled = true; $("lost").textContent = "Ek second…";
  tell({ type: "lost", seconds: back });
};
function free() {
  S.whisper = S.timing = null; $("lost").disabled = false; $("lost").textContent = "Kya bola?";
  S.room?.gain.setTargetAtTime(1, S.ctx.currentTime, .2);
}

/* --- how far behind the teacher you are --- */
setInterval(() => {
  if (!S.ws) return;
  const w = S.whisper; let behind = 0, top = 60;
  if (w) {
    const total = w.ended ? w.endAt - w.startAt : Math.max(w.budget, w.startAt ? w.endAt - w.startAt : 0);
    const f = w.startAt ? Math.min(1, Math.max(0, (S.ctx.currentTime - w.startAt) / total)) : 0;
    behind = now() - w.until + w.gap * (1 - f); top = Math.max(S.back || 60, 1);
    if (w.startAt) $("lost").textContent = "Listen…";
  }
  $("gap-text").textContent = behind > 1 ? `About ${Math.round(behind)} seconds behind the teacher`
    : S.result || (S.lost ? "You're with the teacher" : "You're with the teacher. Tap when you lose track.");
  $("gap-bar").style.width = Math.min(100, behind / top * 100) + "%";
}, 200);
