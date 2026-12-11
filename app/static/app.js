// script coach · front end
// 1 write your script → 2 read it (the orb listens) → 3 your score → 4 fix each red word on its own → 5 done.
// Audio is recorded in the browser, encoded as 16 kHz WAV and sent only to this laptop's server.
"use strict";

const $ = (sel) => document.querySelector(sel);
const MIC = '<svg class="sc-icon" viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
const STOP = '<svg class="sc-icon" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2.5" fill="currentColor" stroke="none"/></svg>';
const MAX_TRIES_BEFORE_SKIP = 3;

const state = {
  script: "",
  sentenceAudio: null, // AudioBuffer of the full read
  result: null, // /api/assess response
  queue: [], // result.practice
  pos: 0, // index in queue
  tries: 0,
  lastTry: null, // AudioBuffer of the last single-word attempt
  fixed: 0,
  skipped: 0,
};

let audioCtx = null;
const ctx = () => (audioCtx ||= new AudioContext());

// ---------------------------------------------------------------- screens
function show(id) {
  document.querySelectorAll("main.sc-screen").forEach((m) => m.classList.add("hidden"));
  const el = $(id);
  el.classList.remove("hidden", "sc-enter");
  void el.offsetWidth; // restart the entrance animation
  el.classList.add("sc-enter");
}

let toastTimer = null;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), 3500);
}

// ---------------------------------------------------------------- recording
class Recorder {
  async start(onLevel) {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    this.chunks = [];
    this.rec = new MediaRecorder(this.stream);
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.rec.start();
    if (onLevel) this.meter(onLevel);
  }
  meter(onLevel) {
    const src = ctx().createMediaStreamSource(this.stream);
    const an = ctx().createAnalyser();
    an.fftSize = 1024;
    src.connect(an);
    const buf = new Float32Array(an.fftSize);
    const tick = () => {
      if (!this.rec || this.rec.state !== "recording") return onLevel(0);
      an.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((s, v) => s + v * v, 0) / buf.length);
      onLevel(Math.min(1, rms * 6));
      requestAnimationFrame(tick);
    };
    tick();
  }
  get recording() {
    return !!this.rec && this.rec.state === "recording";
  }
  async stop() {
    const done = new Promise((res) => (this.rec.onstop = res));
    this.rec.stop();
    await done;
    this.stream.getTracks().forEach((t) => t.stop());
    const blob = new Blob(this.chunks, { type: this.rec.mimeType });
    const decoded = await ctx().decodeAudioData(await blob.arrayBuffer());
    return { wav: await toWav16k(decoded), decoded };
  }
}

async function toWav16k(buffer) {
  const rate = 16000;
  const off = new OfflineAudioContext(1, Math.ceil(buffer.duration * rate), rate);
  const src = off.createBufferSource();
  src.buffer = buffer;
  src.connect(off.destination);
  src.start();
  const pcm = (await off.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const str = (o, s) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); view.setUint32(4, 36 + pcm.length * 2, true); str(8, "WAVE");
  str(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true);
  view.setUint16(34, 16, true); str(36, "data"); view.setUint32(40, pcm.length * 2, true);
  pcm.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

async function post(url, fields) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) {
    if (v instanceof Blob) form.append(k, v, "take.wav");
    else form.append(k, v);
  }
  const r = await fetch(url, { method: "POST", body: form });
  const body = await r.json();
  if (!r.ok) throw new Error(String(body.detail || "something went wrong").toLowerCase());
  return body;
}

// ---------------------------------------------------------------- playback
function speak(text) {
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = 0.75;
  const voices = speechSynthesis.getVoices().filter((v) => v.lang === "en-US");
  u.voice = voices.find((v) => /Samantha|Google US English|Ava|Allison/.test(v.name)) || voices[0] || null;
  speechSynthesis.speak(u);
}

function play(buffer, start = 0, end = null) {
  if (!buffer) return;
  const src = ctx().createBufferSource();
  src.buffer = buffer;
  src.connect(ctx().destination);
  const s = Math.max(0, start - 0.12);
  const dur = end == null ? buffer.duration - s : Math.max(0.3, end - s + 0.15);
  src.start(0, s, dur);
}

// ---------------------------------------------------------------- 1 · write
document.querySelectorAll(".sc-chip").forEach((chip) =>
  chip.addEventListener("click", () => {
    document.querySelectorAll(".sc-chip").forEach((c) => c.classList.remove("is-on"));
    chip.classList.add("is-on");
    $("#script").value = chip.dataset.text;
  })
);

$("#to-read").addEventListener("click", () => {
  const text = $("#script").value.trim();
  if (!/[a-z]/i.test(text)) return toast("type what you'll say first");
  state.script = text;
  goRead();
});

// ---------------------------------------------------------------- 2 · read
function goRead() {
  $("#read-text").textContent = state.script;
  $("#read-status").textContent = "step 2 of 3 · your turn";
  $("#read-hint").textContent = "tap the circle, then read it out loud";
  $("#orb").className = "sc-orb orb-gap";
  show("#s-read");
}

const sentenceRec = new Recorder();
const orb = $("#orb");
let busy = false;

orb.addEventListener("click", async () => {
  if (busy) return;
  if (!sentenceRec.recording) {
    try {
      await sentenceRec.start((lvl) => orb.style.setProperty("--lvl", lvl.toFixed(3)));
    } catch {
      return toast("allow the microphone to practice");
    }
    orb.classList.add("is-live");
    $("#read-status").textContent = "step 2 of 3 · listening";
    $("#read-hint").textContent = "tap again when you finish";
    return;
  }
  busy = true;
  orb.classList.replace("is-live", "is-thinking");
  orb.style.setProperty("--lvl", 0);
  $("#read-status").textContent = "step 2 of 3 · checking";
  $("#read-hint").textContent = "checking each sound";
  try {
    const { wav, decoded } = await sentenceRec.stop();
    state.sentenceAudio = decoded;
    state.result = await post("/api/assess", { text: state.script, audio: wav });
    goScore();
  } catch (e) {
    toast(e.message);
    goRead();
  } finally {
    busy = false;
  }
});

$("#edit").addEventListener("click", () => show("#s-write"));

// ---------------------------------------------------------------- 3 · score
function goScore() {
  const r = state.result;
  state.queue = r.practice || [];
  state.pos = 0;
  state.fixed = 0;
  state.skipped = 0;

  const score = $("#score");
  score.textContent = r.score;
  score.classList.toggle("is-clear", r.score >= 92 && !state.queue.length);

  // the user's sentence: fine words stay plain ink, only words with something to do get a pill
  const sentence = $("#sentence");
  sentence.innerHTML = "";
  let cursor = 0;
  r.words.forEach((w) => {
    sentence.append(state.script.slice(cursor, w.char_start));
    const span = document.createElement("span");
    span.className = "sc-word" + (w.level === "error" ? " is-fix" : w.level === "accent" ? " is-polish" : "");
    span.textContent = state.script.slice(w.char_start, w.char_end);
    if (w.start != null) span.addEventListener("click", () => play(state.sentenceAudio, w.start, w.end));
    sentence.append(span);
    cursor = w.char_end;
  });
  sentence.append(state.script.slice(cursor));

  const n = state.queue.length;
  $("#score-lead").textContent = n ? `${n} word${n > 1 ? "s" : ""} to fix` : "every sound was clear";
  $("#start-drill").classList.toggle("hidden", !n);
  $("#read-again").classList.toggle("sc-ghost", !!n);
  show("#s-score");
}

$("#start-drill").addEventListener("click", () => goDrill());
$("#read-again").addEventListener("click", () => goRead());

// ---------------------------------------------------------------- 4 · fix one word
const wordRec = new Recorder();

function current() {
  return state.queue[state.pos];
}

function phoneChips(item, wordResult, passedFocus) {
  const word = state.result.words[item.word_index];
  const phones = (wordResult || word).phones;
  return phones
    .map((p, k) => {
      let cls = "";
      if (item.focus.includes(k)) {
        if (passedFocus) cls = p.status === "ok" ? " is-clear" : " is-polish";
        else cls = wordResult && p.status === "ok" ? " is-clear" : " is-fix";
      }
      return `<span class="sc-ph${cls}">${p.ipa}</span>`;
    })
    .join("");
}

function goDrill() {
  const item = current();
  if (!item) return goDone();
  state.tries = 0;
  state.lastTry = null;
  $("#drill-status").textContent = `word ${state.pos + 1} of ${state.queue.length} · fix it`;
  $("#drill-word").textContent = item.text.toLowerCase();
  $("#drill-phones").innerHTML = phoneChips(item);
  const first = item.problems[0];
  $("#drill-lead").innerHTML = ipaHtml(first.text);
  $("#drill-tip").textContent = first.tip;
  $("#dots").innerHTML = "";
  $("#try").innerHTML = MIC;
  $("#try").classList.remove("is-on", "is-done");
  $("#try-label").textContent = "try it";
  $("#next-word").classList.add("hidden");
  $("#skip").classList.add("hidden");
  show("#s-drill");
}

const ipaHtml = (text) => text.replace(/\/[^/]+\//g, (m) => `<span class="sc-ipa">${m}</span>`);

$("#hear").addEventListener("click", () => current() && speak(current().text));

$("#yours").addEventListener("click", () => {
  if (state.lastTry) return play(state.lastTry);
  const w = state.result.words[current().word_index];
  if (w.start != null) play(state.sentenceAudio, w.start, w.end);
});

$("#try").addEventListener("click", async () => {
  const btn = $("#try");
  if (busy) return;
  if (!wordRec.recording) {
    try {
      await wordRec.start();
    } catch {
      return toast("allow the microphone to practice");
    }
    btn.classList.add("is-on");
    btn.innerHTML = STOP;
    $("#try-label").textContent = "stop";
    return;
  }
  busy = true;
  btn.classList.remove("is-on");
  btn.innerHTML = MIC;
  btn.disabled = true;
  $("#try-label").textContent = "checking";
  const item = current();
  try {
    const { wav, decoded } = await wordRec.stop();
    state.lastTry = decoded;
    const r = await post("/api/practice", {
      text: item.text,
      audio: wav,
      focus: JSON.stringify(item.focus),
      extra: String(item.extra),
    });
    state.tries += 1;
    const dot = document.createElement("span");
    dot.className = "sc-dot" + (r.perfect ? " is-clear" : r.passed ? " is-polish" : "");
    $("#dots").appendChild(dot);
    $("#drill-phones").innerHTML = phoneChips(item, r.word, r.passed);
    $("#drill-lead").innerHTML = ipaHtml(r.message);
    $("#drill-tip").textContent = r.tip;
    btn.classList.toggle("is-done", r.passed);
    if (r.passed) {
      state.fixed += 1;
      $("#next-word").textContent = state.pos + 1 < state.queue.length ? "next word" : "finish";
      $("#next-word").classList.remove("hidden");
      $("#skip").classList.add("hidden");
    } else if (state.tries >= MAX_TRIES_BEFORE_SKIP) {
      $("#skip").classList.remove("hidden");
    }
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
    btn.disabled = false;
    $("#try-label").textContent = "try again";
  }
});

$("#next-word").addEventListener("click", () => {
  state.pos += 1;
  goDrill();
});

$("#skip").addEventListener("click", () => {
  state.skipped += 1;
  state.pos += 1;
  goDrill();
});

// ---------------------------------------------------------------- 5 · done
function goDone() {
  const { fixed, skipped } = state;
  $("#done-title").textContent = skipped ? "good work" : "all fixed";
  $("#done-hint").textContent =
    `${fixed} word${fixed === 1 ? "" : "s"} fixed` + (skipped ? ` · ${skipped} to try later` : "");
  // accent fingerprint: the pattern behind the mistakes (names the pattern, never guesses where you're from)
  const top = (state.result.accent || [])[0];
  $("#pattern").classList.toggle("hidden", !top);
  if (top) {
    $("#pattern-name").textContent = top.pattern.toLowerCase();
    $("#pattern-where").textContent = "common in " + top.common_in.toLowerCase();
  }
  show("#s-done");
}

$("#read-final").addEventListener("click", () => goRead());
$("#new-script").addEventListener("click", () => show("#s-write"));

// ---------------------------------------------------------------- privacy + accuracy sheet
$("#privacy-pill").addEventListener("click", () => $("#sheet").classList.remove("hidden"));
$("#close-sheet").addEventListener("click", () => $("#sheet").classList.add("hidden"));
$("#sheet").addEventListener("click", (e) => e.target.id === "sheet" && $("#sheet").classList.add("hidden"));

fetch("/api/benchmark")
  .then((r) => r.json())
  .then((b) => {
    if (!b.available) return;
    const d = b.red_flags_vs_experts_wrong;
    const strict = b.red_flags_vs_all_5_experts_said_0;
    const pct = (x) => Math.round(x * 100) + "%";
    const row = (label, value) => `<div class="stat"><span>${label}</span><b>${value}</b></div>`;
    $("#bench").innerHTML =
      `<p class="sc-hint">checked against 5 experts on ${b.sentences} sentences</p>` +
      row("real mistakes caught", pct(d.recall)) +
      row("when all 5 experts agree", pct(strict.recall)) +
      row("red marks experts agree with", `${pct(d.precision)} · ${(d.precision / d.base_rate).toFixed(1)}× chance`);
  })
  .catch(() => {});
