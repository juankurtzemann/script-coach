// Script Coach front end: record -> 16 kHz WAV in the browser -> /api/assess -> colour every sound.
"use strict";

const $ = (sel) => document.querySelector(sel);
const state = { audioBuffer: null, result: null, selected: null };
let audioCtx = null;
const ctx = () => (audioCtx ||= new AudioContext());

// ---------- recording ----------
class Recorder {
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    this.chunks = [];
    this.rec = new MediaRecorder(this.stream);
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.rec.start();
    this.t0 = Date.now();
  }
  async stop() {
    const done = new Promise((res) => (this.rec.onstop = res));
    this.rec.stop();
    await done;
    this.stream.getTracks().forEach((t) => t.stop());
    const blob = new Blob(this.chunks, { type: this.rec.mimeType });
    const decoded = await ctx().decodeAudioData(await blob.arrayBuffer());
    const wav = await toWav16k(decoded);
    return { wav, decoded };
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

async function assess(text, wav) {
  const form = new FormData();
  form.append("text", text);
  form.append("audio", wav, "take.wav");
  const r = await fetch("/api/assess", { method: "POST", body: form });
  const body = await r.json();
  if (!r.ok) throw new Error(body.detail || "Something went wrong");
  return body;
}

// ---------- audio playback ----------
function speak(text) {
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = 0.75;
  const voices = speechSynthesis.getVoices().filter((v) => v.lang === "en-US");
  u.voice = voices.find((v) => /Samantha|Google US English|Ava|Allison/.test(v.name)) || voices[0] || null;
  speechSynthesis.speak(u);
}

function playSegment(buffer, start, end) {
  if (!buffer) return;
  const src = ctx().createBufferSource();
  src.buffer = buffer;
  src.connect(ctx().destination);
  const s = Math.max(0, start - 0.12);
  src.start(0, s, Math.max(0.25, end - s + 0.15));
}

// ---------- main record button ----------
const recorder = new Recorder();
let recording = false;
let timer = null;

$("#record").addEventListener("click", async () => {
  const btn = $("#record");
  if (!recording) {
    try {
      await recorder.start();
    } catch {
      $("#status").textContent = "Allow microphone access to practice.";
      return;
    }
    recording = true;
    btn.classList.add("on");
    $("#record-label").textContent = "Stop";
    $("#status").textContent = "Read your script out loud…";
    timer = setInterval(() => {
      $("#timer").textContent = ((Date.now() - recorder.t0) / 1000).toFixed(1) + "s";
    }, 100);
    return;
  }
  recording = false;
  clearInterval(timer);
  btn.classList.remove("on");
  btn.disabled = true;
  $("#record-label").textContent = "Checking every sound…";
  $("#status").textContent = "";
  try {
    const { wav, decoded } = await recorder.stop();
    state.audioBuffer = decoded;
    state.result = await assess($("#script").value, wav);
    render();
  } catch (e) {
    $("#status").textContent = e.message;
  } finally {
    btn.disabled = false;
    $("#record-label").textContent = "Record again";
  }
});

document.querySelectorAll(".chip").forEach((c) =>
  c.addEventListener("click", () => ($("#script").value = c.dataset.text))
);

// ---------- rendering ----------
function phonesHtml(word) {
  const extra = word.extra.map((x) => `<span class="ph extra" title="extra sound">+${x}</span>`).join("");
  return extra + word.phones.map((p) => `<span class="ph ${p.status}">${p.ipa}</span>`).join("");
}

function render() {
  const r = state.result;
  $("#result-card").classList.remove("hidden");
  $("#score-num").textContent = r.score;
  $("#score").className = "score " + (r.score >= 92 ? "" : r.score >= 70 ? "mid" : "low");
  const bad = r.words.filter((w) => !w.ok);
  const red = r.words.filter((w) => w.level === "error");
  $("#result-title").textContent = !bad.length
    ? "Every sound was clear. 🎉"
    : red.length
      ? `${red.length} word${red.length > 1 ? "s" : ""} to fix: ${red.map((w) => w.text).join(", ")}`
      : `Clear! ${bad.length} sound${bad.length > 1 ? "s" : ""} to polish.`;
  const cls = { ok: "ok", accent: "accent", error: "bad" };
  $("#sentence").innerHTML = `<div class="legend" style="width:100%"><span><i style="background:var(--bad)"></i>wrong sound</span>
      <span><i style="background:#ffc14d"></i>accent, still understandable</span><span><i style="background:var(--ok)"></i>clear</span></div>` +
    r.words
    .map((w, i) => `<div class="word ${cls[w.level] || "bad"}" data-i="${i}">
        <div class="w">${w.text}</div><div class="phones">${phonesHtml(w)}</div></div>`)
    .join("");
  document.querySelectorAll(".word").forEach((el) =>
    el.addEventListener("click", () => showDetail(+el.dataset.i))
  );
  $("#detail").classList.add("hidden");
  renderAccent(r.accent || []);
  if (bad.length) showDetail(r.words.indexOf(red[0] || bad[0]));
}

function renderAccent(patterns) {
  const el = $("#accent");
  el.classList.toggle("hidden", !patterns.length);
  el.innerHTML = `<h4>Your accent fingerprint</h4>
    <div class="muted small">Patterns in your errors, and who usually has them. Fix the top one first.</div>` +
    patterns.map((p) => `<div class="pattern"><div><b>${p.count}×</b> ${p.pattern}
      <span class="muted">· e.g. “${p.example}”</span></div><div class="c">common in ${p.common_in}</div></div>`).join("");
}

function issuesHtml(word) {
  const items = [];
  if (word.extra.length)
    items.push(`<div class="issue">You added an extra sound <b class="ipa">${word.extra.join(" ")}</b>.
      <div class="tip">Start the word directly on its first sound, no vowel before it.</div></div>`);
  for (const p of word.phones) {
    if (p.status === "ok") continue;
    const target = `<b class="ipa">/${p.ipa}/</b>`;
    const what = {
      missing: `The ${target} sound (as in “${p.example}”) was missing.`,
      unclear: `The ${target} sound (as in “${p.example}”) was not clear.`,
      wrong: `You said <b class="ipa">/${p.heard_ipa}/</b> instead of ${target} (as in “${p.example}”).`,
      accent: `Accent: <b class="ipa">/${p.heard_ipa || "–"}/</b> instead of ${target} (as in “${p.example}”). Understandable, but polishing it makes you sound clearer.`,
    }[p.status];
    items.push(`<div class="issue ${p.status === "accent" ? "amber" : ""}">${what}<div class="tip">${p.tip}</div></div>`);
  }
  return items.join("") || `<div class="muted">This word sounded right.</div>`;
}

function showDetail(i) {
  const w = state.result.words[i];
  state.selected = i;
  document.querySelectorAll(".word").forEach((el) => el.classList.toggle("sel", +el.dataset.i === i));
  const d = $("#detail");
  d.classList.remove("hidden");
  d.innerHTML = `
    <h3>${w.text} <span class="muted">/${w.phones.map((p) => p.ipa).join("")}/</span></h3>
    ${issuesHtml(w)}
    <div class="actions">
      <button class="btn" id="hear">🔊 Hear it right</button>
      ${w.start != null ? `<button class="btn" id="mine">▶ Hear my version</button>` : ""}
      <button class="btn primary" id="drill">🎙 Practice this word</button>
    </div>
    <div class="muted small" style="margin-top:10px">Practice says: “<b>${drillPhrase(i).text}</b>”, judged on “${w.text}”.</div>
    <div class="attempts" id="attempts"></div>
    <div id="drill-out"></div>`;
  $("#hear").onclick = () => speak(w.text);
  if ($("#mine")) $("#mine").onclick = () => playSegment(state.audioBuffer, w.start, w.end);
  $("#drill").onclick = () => drill(w);
}

// ---------- single-word drill: repeat until it turns green ----------
const drillRec = new Recorder();
let drilling = false;

function drillPhrase(i) {
  const words = state.result.words;
  const from = Math.max(0, i - 1);
  const to = Math.min(words.length, i + 2);
  return { text: words.slice(from, to).map((w) => w.text).join(" "), target: i - from };
}

async function drill(word) {
  const btn = $("#drill");
  if (!drilling) {
    try { await drillRec.start(); } catch { return; }
    drilling = true;
    btn.classList.add("on");
    btn.textContent = "■ Stop";
    return;
  }
  drilling = false;
  btn.classList.remove("on");
  btn.textContent = "Checking…";
  btn.disabled = true;
  try {
    const { wav } = await drillRec.stop();
    // Judge the word inside its short phrase: the recognizer needs a little context.
    const ctxWords = drillPhrase(state.selected);
    const r = await assess(ctxWords.text, wav);
    const w = r.words[ctxWords.target];
    const chip = document.createElement("span");
    chip.className = "attempt " + (w.ok ? "ok" : "bad");  // the drill only ends on green
    chip.innerHTML = w.ok ? "✓ clear" : "✗ " + w.phones.filter((p) => p.status !== "ok").map((p) => "/" + p.ipa + "/").join(" ");
    $("#attempts").appendChild(chip);
    if (w.ok) {
      $("#drill-out").innerHTML = `<div class="win">✅ Nailed it. “${word.text}” is green.</div>`;
      const el = document.querySelector(`.word[data-i="${state.selected}"]`);
      el.classList.remove("bad", "accent");
      el.classList.add("ok");
      el.querySelectorAll(".ph").forEach((p) => p.classList.remove("wrong", "missing", "unclear", "extra", "accent"));
    } else {
      $("#drill-out").innerHTML = `<div class="issue">${issuesHtml(w)}</div>`;
    }
  } catch (e) {
    $("#drill-out").textContent = e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "🎙 Try again";
  }
}

// ---------- benchmark card ----------
fetch("/api/benchmark").then((r) => r.json()).then((b) => {
  if (!b.available) return $("#bench").classList.add("hidden");
  const d = b.red_flags_vs_experts_wrong;
  const pct = (x) => Math.round(x * 100) + "%";
  $("#bench").innerHTML = `
    <h4>Checked against human experts</h4>
    <div class="muted small">${b.sentences} sentences (${b.phonemes.toLocaleString()} sounds) from speechocean762,
      each sound scored by 5 pronunciation experts.</div>
    <div class="stats" style="margin-top:12px">
      <div class="stat"><div class="n">${pct(d.recall)}</div><div class="l">of the sounds experts marked wrong, we flag red</div></div>
      <div class="stat"><div class="n">${pct(d.precision)}</div><div class="l">of our red flags, experts agree (${(d.precision / d.base_rate).toFixed(1)}× chance)</div></div>
      <div class="stat"><div class="n">${b.auc_mean_below_1.toFixed(2)}</div><div class="l">AUC ranking wrong vs right sounds</div></div>
      <div class="stat"><div class="n">${b.pearson_sentence_score.toFixed(2)}</div><div class="l">correlation with experts' sentence score</div></div>
    </div>`;
});
