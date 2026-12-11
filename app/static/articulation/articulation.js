/* script coach · "how to say it" side panel (self-contained).
   window.ScriptCoachArticulation.open({ arpabet: "TH", word: "think" }) / .close()
   Mouth + tongue diagrams: Wright & McCloy, CC0. Tips: coach/phonemes.py via map.json. */
(() => {
  if (window.ScriptCoachArticulation) return;
  const BASE = (document.currentScript?.src || location.href).replace(/[^/]*$/, "");
  let map = null;
  const ready = fetch(BASE + "map.json").then((r) => r.json()).then((m) => (map = m)).catch(() => (map = {}));

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const calm = (t) => String(t ?? "").replace(/!/g, ".").replace(/^./, (c) => c.toLowerCase()); // brand voice: lowercase
  // where the key happens, as % of the cropped diagram (single-frame sounds only)
  const KEYS = { TH: [77, 48, "tongue here"], DH: [77, 48, "tongue here"], V: [84, 42, "teeth on lip"], F: [84, 42, "teeth on lip"] };
  let root, panel, back, openedAt = 0, audio = null;

  function build() {
    root = document.createElement("div");
    root.className = "scart";
    root.innerHTML = `
      <aside class="scart-panel" role="dialog" aria-modal="false" aria-labelledby="scart-title" tabindex="-1">
        <button class="scart-x" type="button" aria-label="close">×</button>
        <p class="scart-status" id="scart-title">how to say it</p>
        <div class="scart-body"></div>
        <p class="scart-credit">Diagrams: Wright &amp; McCloy, CC0</p>
      </aside>`;
    document.body.appendChild(root);
    panel = root.querySelector(".scart-panel");
    root.querySelector(".scart-x").addEventListener("click", close);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && isOpen()) close(); });
    // tap outside closes, without swallowing the tap (the record button keeps working)
    document.addEventListener("pointerdown", (e) => {
      if (!isOpen() || panel.contains(e.target) || Date.now() - openedAt < 150) return;
      if (e.target.closest?.("[data-scart-keep], .sc-ph[data-k], #how")) return; // another sound: open() swaps it
      close();
    }, true);
  }

  const isOpen = () => !!root && root.classList.contains("is-open");

  function say(text) {
    try { audio?.pause(); speechSynthesis.cancel(); } catch {}
    const browser = () => {
      try {
        const u = new SpeechSynthesisUtterance(text);
        u.lang = "en-US"; u.rate = 0.8;
        speechSynthesis.speak(u);
      } catch {}
    };
    const a = new Audio(`/api/tts?text=${encodeURIComponent(text)}`);
    audio = a;
    let fell = false;
    const fall = () => { if (!fell && audio === a) { fell = true; browser(); } };
    a.addEventListener("error", fall);
    a.play().catch(fall);
  }

  function frames(s) {
    if (!s.frames?.length) return "";
    const imgs = s.frames.map((f) =>
      `<figure class="scart-fig"><img src="${esc(BASE + f.svg)}" alt="mouth and tongue for /${esc(f.label)}/" draggable="false">` +
      (s.key && s.frames.length === 1 ? `<span class="scart-key" style="left:${s.key[0]}%;top:${s.key[1]}%"><i></i><b>${esc(s.key[2])}</b></span>` : "") +
      (s.frames.length > 1 ? `<figcaption>${esc(f.label)}</figcaption>` : "") + `</figure>`);
    return `<div class="scart-figs n${s.frames.length}">${imgs.join('<span class="scart-arrow" aria-hidden="true">→</span>')}</div>`;
  }

  async function open({ arpabet, word } = {}) {
    const key = String(arpabet || "").toUpperCase().replace(/[0-9]/g, "");
    if (!map) await ready;
    const s = map[key] && { ...map[key], key: KEYS[key] };
    if (!s) return false;
    if (!root) build();
    const userWord = word && String(word).toLowerCase() !== s.example ? String(word) : "";
    root.querySelector(".scart-body").innerHTML = `
      <div class="scart-ipa">/${esc(s.ipa)}/</div>
      ${frames(s)}
      <p class="scart-tip">${esc(calm(s.tip))}</p>
      <button class="scart-hear" type="button" data-say="${esc(s.example)}">
        <span class="scart-spk" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M4 9v6h4l5 4V5L8 9H4z" fill="currentColor"/><path d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg></span>
        <span>as in <b>${esc(s.example)}</b></span>
      </button>
      ${userWord ? `<button class="scart-word" type="button" data-say="${esc(userWord)}">hear <b>${esc(userWord)}</b></button>` : ""}`;
    root.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => say(b.dataset.say)));
    openedAt = Date.now();
    if (!isOpen()) {
      back = document.activeElement;
      root.classList.remove("is-open");
      void root.offsetWidth; // restart the slide-in
      root.classList.add("is-open");
    }
    panel.focus({ preventScroll: true });
    return true;
  }

  function close() {
    if (!isOpen()) return;
    root.classList.remove("is-open");
    try { audio?.pause(); } catch {}
    if (back && document.contains(back)) back.focus?.({ preventScroll: true });
    back = null;
  }

  window.ScriptCoachArticulation = { open, close, isOpen, ready };
})();
