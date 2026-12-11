// script coach v2: write → read the sentence → score → fix the red words one by one → done.
// Contract: POST /api/assess {text, audio} → {score, words[], practice[]}
//           POST /api/practice {text, audio, focus, extra} → {passed, perfect, message, word, focus_status[]}
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (n) => `<svg class="sc-icon"><use href="#i-${n}"/></svg>`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const calm = (s) => String(s ?? "").replace(/!/g, ".").replace(/^./, (c) => c.toLowerCase()); // brand voice: lowercase, no "!"

const state = { screen: "write", text: "", situation: null, result: null, queue: [], k: 0, outcome: [], fails: 0, take: null };
let audioCtx = null;
const ctx = () => (audioCtx ||= new AudioContext());

// ---------- screens ----------
const BACK = { read: "write", score: "read", practice: "score", done: "score" };

function go(name) {
  stopEverything();
  $$(".screen").forEach((s) => s.classList.toggle("active", s.dataset.screen === name));
  state.screen = name;
  $("#back").classList.toggle("hidden", name === "write");
  if (name !== "practice") { hideFeedback(); window.ScriptCoachArticulation?.close?.(); }
  window.scrollTo({ top: 0 });
}

let toastTimer = null;
function toast(msg) {
  const t = $("#toast");
  t.textContent = calm(msg);
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
}

function shake(el) {
  el.classList.remove("shake");
  void el.offsetWidth;
  el.classList.add("shake");
}

// ---------- recording ----------
class Recorder {
  async start(onLevel) {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    await ctx().resume();
    this.chunks = [];
    this.rec = new MediaRecorder(this.stream);
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.rec.start();
    this.t0 = Date.now();
    this.active = true;
    if (onLevel) {
      // live mic level drives the orb (--lvl 0..1)
      this.src = ctx().createMediaStreamSource(this.stream);
      const an = ctx().createAnalyser();
      an.fftSize = 1024;
      this.src.connect(an);
      const buf = new Float32Array(an.fftSize);
      let smooth = 0;
      const tick = () => {
        if (!this.active) return onLevel(0);
        an.getFloatTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        smooth = smooth * 0.75 + Math.min(1, Math.sqrt(sum / buf.length) * 7) * 0.25;
        onLevel(smooth);
        this.raf = requestAnimationFrame(tick);
      };
      tick();
    }
  }
  async stop() {
    this.active = false;
    cancelAnimationFrame(this.raf);
    const done = new Promise((res) => (this.rec.onstop = res));
    this.rec.stop();
    await done;
    this.release();
    const blob = new Blob(this.chunks, { type: this.rec.mimeType });
    const decoded = await ctx().decodeAudioData(await blob.arrayBuffer());
    if (decoded.duration < 0.2) throw new Error("that was too short. try again");
    return { wav: await toWav16k(decoded), decoded };
  }
  cancel() {
    if (!this.active) return;
    this.active = false;
    cancelAnimationFrame(this.raf);
    try { this.rec.stop(); } catch { /* already stopped */ }
    this.release();
  }
  release() {
    this.stream?.getTracks().forEach((t) => t.stop());
    this.src?.disconnect();
    this.src = null;
  }
}

// at most 30 s are sent (16 kHz · 16-bit ≈ 0.96 MB), so the server always keeps the upload in memory
const MAX_SECONDS = 30;
async function toWav16k(buffer) {
  const rate = 16000;
  const off = new OfflineAudioContext(1, Math.ceil(Math.min(buffer.duration, MAX_SECONDS) * rate), rate);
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

// privacy copy must match where the page runs: on-device locally, a server on the public link
if (!["localhost", "127.0.0.1", "[::1]", "::1"].includes(location.hostname)) {
  $("#privacy-pill").textContent = "demo server";
  $("#privacy-title").textContent = "never saved";
  $("#privacy-text").textContent = "your voice goes to our server, is checked in memory, and is never stored.";
}

// the browser only opens the mic on https or localhost
function micProblem() {
  return window.isSecureContext && navigator.mediaDevices ? "allow the microphone to practice" : "the mic needs https · open the secure link";
}

async function post(url, fields) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) {
    if (v instanceof Blob) form.append(k, v, "take.wav");
    else form.append(k, v);
  }
  const r = await fetch(url, { method: "POST", body: form });
  let body = {};
  try { body = await r.json(); } catch { /* not json */ }
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "something went wrong. try again");
  return body;
}

// ---------- playback ----------
// natural voice from the server (GET /api/tts?text= → audio); the browser voice is the fallback
let ttsOK = true;
let ttsAudio = null;
function speak(text, rate = 0.8) {
  speechSynthesis.cancel();
  ttsAudio?.pause();
  if (!ttsOK) return speakBrowser(text, rate);
  const a = new Audio(ttsUrl(text, rate < 0.85));
  ttsAudio = a;
  let fellBack = false;
  const fallback = () => {
    if (fellBack || ttsAudio !== a) return;
    fellBack = true;
    ttsOK = false; // don't retry on every tap; a reload checks again
    speakBrowser(text, rate);
  };
  a.addEventListener("error", fallback);
  a.play().catch(fallback);
}

// single words ask the server for its slow read; sentences play at normal speed
function ttsUrl(text, slow) {
  return `/api/tts?text=${encodeURIComponent(text)}${slow ? "&slow=1" : ""}`;
}
// warm the server cache for a word that's about to be practiced
function preloadVoice(text) {
  if (ttsOK && text) fetch(ttsUrl(text, true)).catch(() => {});
}

function speakBrowser(text, rate) {
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = rate;
  const voices = speechSynthesis.getVoices().filter((v) => v.lang === "en-US");
  u.voice = voices.find((v) => /Samantha|Google US English|Ava|Allison/.test(v.name)) || voices[0] || null;
  speechSynthesis.speak(u);
}

function playBuffer(buffer, start, end) {
  if (!buffer) return;
  const src = ctx().createBufferSource();
  src.buffer = buffer;
  src.connect(ctx().destination);
  if (start == null || end == null) return src.start();
  const s = Math.max(0, start - 0.12);
  src.start(0, s, Math.max(0.25, end - s + 0.15));
}

// ---------- 1 · write: situation chips from the phrase catalog (GET /api/phrases) ----------
const SHORT = { class: "class", interview: "interview", networking: "networking", office_hours: "office hours", group: "group project", daily: "new york", pitch: "pitch" };
const catalog = { bySit: null, idx: {} };

function syncChips() {
  const v = $("#script").value.trim();
  $$("#situations .sc-chip").forEach((c) =>
    c.classList.toggle("is-on", catalog.bySit ? c.dataset.sit === state.situation : c.dataset.text === v));
}

// tap a situation: first phrase; tap it again (or "another one"): the next phrase
function pickSituation(id) {
  const list = catalog.bySit?.[id] || [];
  if (!list.length) return;
  const i = state.situation === id ? ((catalog.idx[id] ?? -1) + 1) % list.length : (catalog.idx[id] ?? 0);
  catalog.idx[id] = i;
  state.situation = id;
  $("#script").value = list[i].text;
  $("#another").classList.toggle("hidden", list.length < 2);
  syncChips();
}

$("#situations").addEventListener("click", (e) => {
  const c = e.target.closest(".sc-chip");
  if (!c) return;
  if (c.dataset.sit) return pickSituation(c.dataset.sit);
  $("#script").value = c.dataset.text; // fallback chips when the catalog is unavailable
  syncChips();
});
$("#script").addEventListener("input", syncChips);
$("#another").addEventListener("click", () => state.situation && pickSituation(state.situation));

fetch("/api/phrases").then((r) => (r.ok ? r.json() : null)).then((d) => {
  if (!d?.situations?.length || !d.phrases?.length) return;
  catalog.bySit = {};
  for (const p of d.phrases) (catalog.bySit[p.situation] ||= []).push(p);
  $("#situations").innerHTML = d.situations
    .filter((s) => catalog.bySit[s.id]?.length)
    .map((s) => `<button class="sc-chip" data-sit="${esc(s.id)}" title="${esc(s.label)}">${esc(SHORT[s.id] || s.label)}</button>`)
    .join("");
  syncChips();
}).catch(() => {});

function toRead() {
  const t = $("#script").value.trim().replace(/\s+/g, " ");
  if (!/[A-Za-z]/.test(t)) { shake($(".field")); return toast("type what you'll say first"); }
  state.text = t;
  $("#script-view").textContent = t;
  $("#script-view").classList.toggle("long", t.length > 180);
  go("read");
}
$("#to-read").addEventListener("click", toRead);

// ---------- 2 · read ----------
const main = new Recorder();
let readState = "idle"; // idle | rec | busy
let timer = null;
const setLevel = (l) => $("#orb").style.setProperty("--lvl", l.toFixed(3));

async function toggleRead() {
  if (readState === "busy") return;
  if (readState === "idle") {
    speechSynthesis.cancel();
    try { await main.start(setLevel); } catch { return toast(micProblem()); }
    readState = "rec";
    $("#orb").classList.add("is-live");
    $("#rec").classList.add("is-on");
    $("#rec").innerHTML = icon("stop");
    $("#read-status").textContent = "listening…";
    $("#read-hint").textContent = "tap again when you're done";
    timer = setInterval(() => ($("#timer").textContent = ((Date.now() - main.t0) / 1000).toFixed(1) + "s"), 100);
    return;
  }
  readState = "busy";
  clearInterval(timer);
  $("#orb").classList.remove("is-live");
  $("#orb").classList.add("is-thinking");
  $("#rec").classList.remove("is-on");
  $("#rec").innerHTML = icon("mic");
  $("#rec").disabled = true;
  $("#read-status").textContent = "checking each sound…";
  $("#read-hint").textContent = "";
  $("#timer").textContent = "…";
  try {
    const { wav } = await main.stop();
    const fields = { text: state.text, audio: wav };
    if (state.situation) fields.situation = state.situation;
    state.result = await post("/api/assess", fields);
    resetRead();
    showScore();
  } catch (e) {
    resetRead();
    toast(e.message);
  }
}

function resetRead() {
  readState = "idle";
  clearInterval(timer);
  $("#orb").classList.remove("is-live", "is-thinking");
  setLevel(0);
  const b = $("#rec");
  b.disabled = false;
  b.classList.remove("is-on");
  b.innerHTML = icon("mic");
  $("#read-status").textContent = "step 2 of 3 · your turn";
  $("#read-hint").textContent = "tap the circle and read it out loud";
  $("#timer").textContent = "record";
}

// ---------- 3 · score ----------
function showScore() {
  const r = state.result;
  state.queue = Array.isArray(r.practice) ? r.practice : [];
  const n = state.queue.length;
  $("#score").classList.toggle("is-clear", !n);
  $("#verdict").textContent = n ? `${plural(n, "word")} to practice` : "every sound was clear";
  $("#sentence").innerHTML = sentenceHtml(r);
  const btn = $("#to-practice");
  const hasNext = Array.isArray(r.next) && r.next.length > 0;
  btn.textContent = n ? `let's fix ${n === 1 ? "it" : "them"}` : hasNext ? "practice next" : "try another sentence";
  btn.onclick = n ? startPractice : hasNext ? showDone : () => go("write");
  go("score");
  countUp($("#score-num"), r.score);
}

// the user's own sentence, with only the red words tinted
function sentenceHtml(r) {
  const t = state.text;
  let html = "";
  let pos = 0;
  for (const w of r.words) {
    if (w.char_start < pos) continue;
    html += esc(t.slice(pos, w.char_start));
    html += `<span class="sc-word ${w.level === "error" ? "is-fix" : ""}">${esc(t.slice(w.char_start, w.char_end))}</span>`;
    pos = w.char_end;
  }
  return html + esc(t.slice(pos));
}

function countUp(el, to) {
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / 800);
    el.textContent = Math.round(to * (1 - (1 - k) ** 3));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------- 4 · practice, one word at a time ----------
const drill = new Recorder();
let tryState = "idle"; // idle | rec | busy
const current = () => state.queue[state.k];

function startPractice() {
  state.k = 0;
  state.outcome = state.queue.map(() => null);
  $("#progress").innerHTML = state.queue.map(() => "<i></i>").join("");
  go("practice");
  showWord();
}

function showWord() {
  hideFeedback();
  window.ScriptCoachArticulation?.close?.();
  const item = current();
  state.fails = 0;
  state.take = null;
  $$("#progress i").forEach((el, j) => (el.className = state.outcome[j] || (j === state.k ? "now" : "")));
  $("#p-count").textContent = `${state.k + 1} of ${state.queue.length} · say just this word`;
  $("#p-word").textContent = item.text;
  $("#p-word").classList.remove("good");
  preloadVoice(item.text);
  preloadVoice(state.queue[state.k + 1]?.text);
  renderPhones(item, null);
  const p = item.problems?.[0];
  $("#p-what").innerHTML = p ? problemLine(p) : "";
  $("#p-tip").textContent = p?.tip || "";
  $("#tries").innerHTML = "";
  $("#mine-col").classList.add("hidden");
  resetTry();
}

// the word's sounds; the ones to fix in red, green once they pass
function renderPhones(item, attempt) {
  const sw = state.result.words[item.word_index];
  const phones = sw?.phones || [];
  if (!phones.length) return ($("#p-ipa").innerHTML = `<span class="sc-ph">${esc(item.ipa)}</span>`);
  const focus = new Set(item.focus || []);
  const fs = new Map((attempt?.focus_status || []).map((f) => [f.index, f]));
  const extraLeft = attempt ? (attempt.word?.extra?.length > 0 && !attempt.passed) : item.extra;
  let html = extraLeft ? `<span class="sc-ph is-fix">+${esc((attempt?.word?.extra || sw.extra || []).join("") || "ə")}</span>` : "";
  html += phones.map((ph, i) => {
    let c = "";
    if (attempt?.passed) c = "is-clear";
    else if (fs.has(i)) c = { ok: "is-clear", accent: "is-polish" }[fs.get(i).status] || "is-fix";
    else if (focus.has(i)) c = "is-fix";
    return `<span class="sc-ph ${c}" data-k="${i}">${esc(ph.ipa)}</span>`;
  }).join("");
  $("#p-ipa").innerHTML = html;
  // "how to say it" mouth + tongue panel (app/static/articulation/), only if that component is loaded
  const canExplain = !!window.ScriptCoachArticulation;
  $("#p-ipa").classList.toggle("tappable", canExplain);
  $("#how").classList.toggle("hidden", !canExplain || attempt?.passed);
}

function openArticulation(k) {
  const A = window.ScriptCoachArticulation;
  const item = current();
  const ph = item && state.result.words[item.word_index]?.phones?.[k];
  if (!A || !ph) return;
  try { A.open({ arpabet: ph.phone, word: item.text }); } catch (err) { console.warn("articulation panel:", err); }
}
$("#p-ipa").addEventListener("click", (e) => {
  const el = e.target.closest(".sc-ph[data-k]");
  if (el && window.ScriptCoachArticulation) openArticulation(+el.dataset.k);
});
$("#how").addEventListener("click", () => { const f = current()?.focus || []; openArticulation(f.length ? f[0] : 0); });

function problemLine(p) {
  const s = (x) => `<span class="sc-ipa">/${esc(x)}/</span>`;
  switch (p.status) {
    case "wrong": return p.heard_ipa ? `you said ${s(p.heard_ipa)}, not ${s(p.ipa)}` : `the ${s(p.ipa)} wasn't clear`;
    case "missing": return `the ${s(p.ipa)} got dropped`;
    case "unclear": return `the ${s(p.ipa)} wasn't clear`;
    case "extra": return `drop the extra ${s(p.ipa || p.heard_ipa || "ə")}`;
    case "accent": return `close. ${s(p.heard_ipa || "?")} → ${s(p.ipa)}`;
    default: return esc(calm(p.text));
  }
}

async function tryWord() {
  if (tryState === "busy") return;
  const btn = $("#try");
  if (tryState === "idle") {
    hideFeedback();
    speechSynthesis.cancel();
    try { await drill.start(); } catch { return toast(micProblem()); }
    tryState = "rec";
    btn.classList.add("is-on");
    btn.innerHTML = icon("stop");
    $("#try-label").textContent = "stop";
    return;
  }
  tryState = "busy";
  btn.classList.remove("is-on");
  btn.innerHTML = icon("mic");
  btn.disabled = true;
  $("#try-label").textContent = "checking…";
  const k = state.k;
  const item = current();
  try {
    const { wav, decoded } = await drill.stop();
    const a = await post("/api/practice", {
      text: item.text,
      audio: wav,
      focus: JSON.stringify(item.focus || []),
      extra: String(!!item.extra),
    });
    if (state.screen !== "practice" || state.k !== k) return;
    state.take = { buffer: decoded, start: a.word?.start, end: a.word?.end };
    $("#mine-col").classList.remove("hidden");
    renderPhones(item, a);
    addDot(a.passed);
    if (a.passed) {
      state.outcome[k] = "pass";
      $$("#progress i")[k].className = "pass";
      $("#p-word").classList.add("good");
      $("#p-what").textContent = "";
      $("#p-tip").textContent = "";
      showFeedback(true, a);
    } else {
      state.fails += 1;
      const fsl = a.focus_status || [];
      const bad = fsl.find((f) => f.status !== "ok" && f.status !== "accent") || fsl.find((f) => f.status !== "ok");
      const prob = bad && (item.problems || []).find((p) => p.index === bad.index);
      $("#p-what").innerHTML = bad ? problemLine({ ...prob, ...bad }) : esc(calm(a.message));
      $("#p-tip").textContent = prob?.tip || calm(a.tip);
      shake($("#p-word"));
      showFeedback(false, a);
    }
  } catch (e) {
    toast(e.message);
  } finally {
    resetTry();
  }
}

function resetTry() {
  tryState = "idle";
  const btn = $("#try");
  btn.disabled = false;
  btn.classList.remove("is-on");
  btn.innerHTML = icon("mic");
  $("#try-label").textContent = state.take ? "again" : "say it";
}

function addDot(ok) {
  const d = document.createElement("i");
  d.className = "sc-dot" + (ok ? " is-clear" : "");
  $("#tries").appendChild(d);
}

// bottom bar, duolingo-style: green "continue" or red "try again"
function showFeedback(ok, a) {
  $("#fb").className = "fb show " + (ok ? "good" : "bad");
  $("#fb-mark").innerHTML = icon(ok ? "check" : "x");
  if (ok) {
    $("#fb-title").textContent = a.perfect ? "nailed it" : "clear enough";
    $("#fb-sub").textContent = state.k + 1 < state.queue.length ? "on to the next word" : "that was the last one";
    $("#fb-next").textContent = "continue";
    $("#fb-skip").classList.add("hidden");
  } else {
    $("#fb-title").textContent = state.fails >= 3 ? "tricky one" : "almost";
    $("#fb-sub").textContent = "hear it once, then try again";
    $("#fb-next").textContent = "try again";
    $("#fb-skip").classList.toggle("hidden", state.fails < 3);
  }
}
function hideFeedback() { $("#fb").className = "fb"; }

function fbPrimary() {
  if ($("#fb").classList.contains("good")) return nextWord();
  hideFeedback();
  tryWord(); // one tap: straight back to recording
}

function nextWord() {
  hideFeedback();
  if (state.k + 1 >= state.queue.length) return showDone();
  state.k += 1;
  showWord();
}

$("#fb-next").addEventListener("click", fbPrimary);
$("#fb-skip").addEventListener("click", () => { state.outcome[state.k] = "skip"; nextWord(); });

// ---------- 5 · done ----------
function showDone() {
  const n = state.queue.length;
  if (!n) state.outcome = [];
  const fixed = state.outcome.filter((x) => x === "pass").length;
  $("#done-title").textContent = !n ? "every sound was clear"
    : fixed === n ? (n === 1 ? "fixed it" : `all ${n} fixed`) : `${fixed} of ${n} fixed`;
  $("#done-words").innerHTML = state.queue
    .map((it, j) => `<span class="sc-word ${state.outcome[j] === "pass" ? "is-clear" : "skipped"}">${esc(it.text)}</span>`)
    .join(" ");
  const top = (state.result.accent || [])[0];
  $("#pattern").classList.toggle("hidden", !top);
  if (top) {
    const m = String(top.pattern).match(/^(.*?)\s*\((.*)\)\s*$/); // "'th' said as t/d (think → tink, this → dis)"
    $("#pat-name").textContent = m ? m[1] : top.pattern;
    $("#pat-where").textContent = `${m ? m[2] + " · " : ""}common for ${String(top.common_in).toLowerCase()} speakers`;
  }
  renderNext();
  go("done");
}

// 3 phrases picked for the speaker's weak sounds (assess → next[]); tap one to read it
function renderNext() {
  const nx = Array.isArray(state.result.next) ? state.result.next : [];
  $("#next").classList.toggle("hidden", !nx.length);
  $("#next-list").innerHTML = nx
    .map((p, j) => `<button class="next-card" data-j="${j}"><span class="t">${esc(p.text)}</span>${p.why ? `<span class="why">${esc(calm(p.why))}</span>` : ""}</button>`)
    .join("");
  $$("#next-list .next-card").forEach((b) => b.addEventListener("click", () => loadPhrase(nx[+b.dataset.j])));
  $("#done-again").classList.toggle("sc-ghost", nx.length > 0);
}

function loadPhrase(p) {
  if (p.situation) state.situation = p.situation;
  $("#script").value = p.text;
  syncChips();
  toRead();
}

// ---------- wiring ----------
function stopEverything() {
  if (readState === "rec") { main.cancel(); resetRead(); }
  if (tryState === "rec") { drill.cancel(); resetTry(); }
  speechSynthesis.cancel();
  ttsAudio?.pause();
}

$("#home").addEventListener("click", () => go("write"));
$("#back").addEventListener("click", () => go(BACK[state.screen] || "write"));
$("#orb").addEventListener("click", toggleRead);
$("#rec").addEventListener("click", toggleRead);
$("#edit").addEventListener("click", () => go("write"));
$("#hear-all").addEventListener("click", () => speak(state.text, 0.9));
$("#again").addEventListener("click", () => go("read"));
$("#hear").addEventListener("click", () => speak(current().text, 0.7));
$("#try").addEventListener("click", tryWord);
$("#mine").addEventListener("click", () => { const t = state.take; if (t) playBuffer(t.buffer, t.start, t.end); });
$("#done-again").addEventListener("click", () => go("read"));
$("#done-new").addEventListener("click", () => go("write"));

// keyboard: space = mic, enter = continue, cmd+enter = next from the script, esc = close sheet
document.addEventListener("click", (e) => e.target.closest?.("button")?.blur());
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") return closeTrust();
  if (!$("#trust").classList.contains("hidden")) return;
  if (e.target.matches("textarea")) {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); toRead(); }
    return;
  }
  if (e.repeat || (e.code !== "Space" && e.key !== "Enter")) return;
  const fbOpen = $("#fb").classList.contains("show");
  if (state.screen === "read" && e.code === "Space") { e.preventDefault(); toggleRead(); }
  else if (state.screen === "practice") {
    e.preventDefault();
    if (fbOpen) fbPrimary();
    else if (e.code === "Space") tryWord();
  }
});

// ---------- privacy + accuracy sheet ----------
function closeTrust() { $("#trust").classList.add("hidden"); }
$("#open-trust").addEventListener("click", () => $("#trust").classList.remove("hidden"));
$("#close-trust").addEventListener("click", closeTrust);
$("#trust").addEventListener("click", (e) => { if (e.target.id === "trust") closeTrust(); });

fetch("/api/benchmark").then((r) => r.json()).then((b) => {
  if (!b.available) return;
  const d = b.red_flags_vs_experts_wrong;
  const pct = (x) => Math.round(x * 100) + "%";
  $("#stats").innerHTML = `
    <div class="stat"><div class="n">${pct(d.recall)}</div><div class="l">of real mistakes caught</div></div>
    <div class="stat"><div class="n">${(d.precision / d.base_rate).toFixed(1)}×</div><div class="l">better than chance at flagging</div></div>`;
  $("#stats-src").textContent = `speechocean762 · ${b.sentences} sentences · ${b.phonemes.toLocaleString()} sounds, each scored by 5 experts`;
}).catch(() => {});
