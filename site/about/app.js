// script coach · public page.
// "try a sample" shows REAL responses of the app's POST /api/assess, saved as JSON in data/
// (recorded on a laptop running the app). Same colors as the app's v2:
// red = wrong sound (fix), amber = accent but understandable (polish), green = clear.

const SAMPLES = [
  {
    id: "speechocean_340",
    chip: "real recording 1",
    text: "Just set hook and put the pressure.",
    label: "Real analysis of a sample recording (speechocean762, Apache-2.0)",
    note: "a non-native English speaker from the speechocean762 test set, read against the sentence below.",
  },
  {
    id: "speechocean_342",
    chip: "real recording 2",
    text: "But the streets were relatively calm Saturday morning.",
    label: "Real analysis of a sample recording (speechocean762, Apache-2.0)",
    note: "a non-native English speaker from the speechocean762 test set, read against the sentence below.",
  },
  {
    id: "synthetic_accent",
    chip: "synthetic accent",
    text: "I think three students can thrive with this very simple app.",
    label: "Real analysis of a synthetic recording (macOS text-to-speech)",
    note: "the computer voice was told to read “I tink tree estudents can trive wit dis berry simple app.” and was checked against the sentence below.",
  },
];

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const audio = $("#audio");
const cache = {};
let cur = null; // {sample, r}
let sel = -1;
let stopTimer = null;

// ---------- chips ----------
$("#sample-chips").innerHTML = SAMPLES.map(
  (s, i) => `<button class="sc-chip ${i === 0 ? "is-on" : ""}" role="tab" data-i="${i}">${esc(s.chip)}</button>`
).join("");
$("#sample-chips").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-i]");
  if (!b) return;
  document.querySelectorAll("#sample-chips .sc-chip").forEach((c) => c.classList.toggle("is-on", c === b));
  load(+b.dataset.i);
});

let loading = 0;
async function load(i) {
  const s = SAMPLES[i];
  const ticket = ++loading;
  stopAudio();
  if (!cache[s.id]) {
    const res = await fetch(`/about/data/${s.id}.json`);
    cache[s.id] = await res.json();
  }
  if (ticket !== loading) return; // a newer click won
  cur = { sample: s, r: cache[s.id] };
  audio.src = `/about/audio/${s.id}.wav`;
  render();
}

// ---------- render one sample ----------
const wordClass = (w) => (w.level === "error" ? "is-fix" : w.level === "accent" ? "is-polish" : "");
const phClass = (p) => (p.status === "ok" ? "is-clear" : p.status === "accent" ? "is-polish" : "is-fix");

function render() {
  const { sample: s, r } = cur;
  $("#sample-label").textContent = s.label;
  $("#sample-note").textContent = s.note;

  const n = Array.isArray(r.practice) ? r.practice.length : 0;
  $("#score").classList.toggle("is-clear", !n);
  countUp($("#score-num"), r.score);
  $("#verdict").textContent = n ? `${plural(n, "word")} to practice` : "every sound was clear";
  $("#sounds-line").textContent = `${r.phones_ok} of ${r.phones_total} sounds clear · ${r.duration.toFixed(1)} s of audio`;

  // the sentence, words tinted by level (only red/amber get a pill, like the app)
  let html = "";
  let pos = 0;
  r.words.forEach((w, i) => {
    if (w.char_start < pos) return;
    html += esc(s.text.slice(pos, w.char_start));
    html += `<span class="sc-word ${wordClass(w)}" data-w="${i}" role="button" tabindex="0">${esc(s.text.slice(w.char_start, w.char_end))}</span>`;
    pos = w.char_end;
  });
  $("#sentence").innerHTML = html + esc(s.text.slice(pos));

  // accent patterns
  const acc = Array.isArray(r.accent) ? r.accent : [];
  $("#pattern").classList.toggle("hidden", !acc.length);
  $("#pattern-list").innerHTML = acc
    .map((a) => `<li>${esc(a.pattern)}<span class="sc-hint"> · ${plural(a.count, "time")}, e.g. “${esc(a.example)}”</span></li>`)
    .join("");

  // practice next
  const next = Array.isArray(r.next) ? r.next : [];
  $("#next").classList.toggle("hidden", !next.length);
  $("#next-list").innerHTML = next
    .map((x) => `<div class="next-card"><div class="t">${esc(x.text)}</div><div class="why">${esc(x.why || "")}</div></div>`)
    .join("");

  $("#credit").textContent =
    `model: ${r.model}. response of POST /api/assess, saved unedited to about/data/${s.id}.json.`;

  // open the first word to fix
  const first = r.words.findIndex((w) => w.level === "error");
  select(first >= 0 ? first : 0);
}

function select(i) {
  sel = i;
  document.querySelectorAll("#sentence .sc-word").forEach((el) => el.classList.toggle("is-sel", +el.dataset.w === i));
  const w = cur.r.words[i];
  if (!w) return;
  const wc = $("#wc-word");
  wc.textContent = w.text;
  wc.className = "wc-word " + (w.level === "error" ? "bad" : w.level === "accent" ? "amber" : "good");

  let ipa = (w.extra || []).length ? `<span class="sc-ph is-fix">+${esc(w.extra.join(""))}</span>` : "";
  ipa += w.phones.map((p) => `<span class="sc-ph ${phClass(p)}">${esc(p.ipa)}</span>`).join("");
  $("#wc-ipa").innerHTML = ipa;

  const s = (x) => `<span class="sc-ipa">/${esc(x)}/</span>`;
  const lines = [];
  for (const p of w.phones) {
    if (p.status === "wrong") lines.push(["fix", p.heard_ipa ? `you said ${s(p.heard_ipa)}, not ${s(p.ipa)}` : `the ${s(p.ipa)} wasn't clear`]);
    else if (p.status === "missing") lines.push(["fix", `the ${s(p.ipa)} got dropped`]);
    else if (p.status === "unclear") lines.push(["fix", `the ${s(p.ipa)} wasn't clear`]);
    else if (p.status === "accent") lines.push(["polish", `close: ${s(p.heard_ipa || "?")} → ${s(p.ipa)}, understandable`]);
  }
  if ((w.extra || []).length) lines.push(["fix", `you added an extra ${s(w.extra.join(""))}`]);
  if (!lines.length) lines.push(["ok", "every sound clear"]);
  $("#wc-lines").innerHTML = lines.map(([c, t]) => `<li class="${c}">${t}</li>`).join("");

  const bad = w.phones.find((p) => p.status !== "ok" && p.tip);
  $("#wc-tip").textContent = bad ? `tip for ${"/" + bad.ipa + "/"}: ${bad.tip.toLowerCase().replace(/\.$/, "")}${bad.example ? ` (as in “${bad.example}”)` : ""}` : "";
}

$("#sentence").addEventListener("click", (e) => {
  const el = e.target.closest(".sc-word");
  if (el) select(+el.dataset.w);
});
$("#sentence").addEventListener("keydown", (e) => {
  const el = e.target.closest(".sc-word");
  if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(+el.dataset.w); }
});

// ---------- audio ----------
function stopAudio() {
  clearTimeout(stopTimer);
  audio.pause();
  $("#play-all").classList.remove("is-on");
}
$("#play-all").addEventListener("click", () => {
  if (!audio.paused) return stopAudio();
  clearTimeout(stopTimer);
  audio.currentTime = 0;
  audio.play();
  $("#play-all").classList.add("is-on");
});
audio.addEventListener("ended", () => $("#play-all").classList.remove("is-on"));
audio.addEventListener("pause", () => $("#play-all").classList.remove("is-on"));

// play just the selected word, cut by the timestamps the server returned
$("#play-word").addEventListener("click", () => {
  const w = cur?.r.words[sel];
  if (!w || w.start == null) return;
  stopAudio();
  const from = Math.max(0, w.start - 0.25);
  const to = w.end + 0.3;
  audio.currentTime = from;
  audio.play();
  stopTimer = setTimeout(() => audio.pause(), (to - from) * 1000);
});

function countUp(el, to) {
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / 800);
    el.textContent = Math.round(to * (1 - (1 - k) ** 3));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------- launch video + deck: shown only once the files are on the site ----------
async function exists(url) {
  try { return (await fetch(url, { method: "HEAD" })).ok; } catch { return false; }
}
(async () => {
  const [video, deck] = await Promise.all([exists("/about/ScriptCoach_launch.mp4"), exists("/about/ScriptCoach_deck.pdf")]);
  if (video) {
    const v = $("#launch-video");
    v.src = "/about/ScriptCoach_launch.mp4";
    v.poster = "/about/video_poster.jpg";
    v.classList.remove("hidden");
  }
  if (deck) $("#deck-link").classList.remove("hidden");
  if (video || deck) $("#media").classList.remove("hidden");
})();

load(0);
