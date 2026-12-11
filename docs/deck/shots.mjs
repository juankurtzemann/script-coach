// Needs the app running on :8765 and test clips at /static/_t/{pitch,tink,think}.wav (removed from the repo before the push).
// Drive the v2 app in headless Chrome over CDP and save screenshots of each screen.
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
const OUT = process.argv[2];
const W = +(process.argv[3] || 820), H = +(process.argv[4] || 700);
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 9333;
const ch = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${port}`, "--user-data-dir=/private/tmp/claude-501/s/241263637200/scratchpad/chprof", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ver; for (let i = 0; i < 50; i++) { try { ver = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (ver.length) break; } catch {} await sleep(200); }
const ws = new WebSocket(ver.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pend = {};
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${expr}})()`, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) console.log("ERR", JSON.stringify(r.result.exceptionDetails).slice(0, 400)); return r.result?.result?.value; };
const shot = async (name) => { const r = await send("Page.captureScreenshot", { format: "png" }); writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64")); console.log("shot", name); };
await send("Page.enable"); await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 2, mobile: false });
await send("Page.navigate", { url: "http://localhost:8765/" });
await sleep(2500);
await ev(`document.querySelectorAll('*').forEach(e=>{}); return 1`);
await shot("v2_write");
// pick another situation to show the catalog
await ev(`const b=[...document.querySelectorAll('#situations .sc-chip')]; const i=b.find(x=>/interview/.test(x.textContent)); if(i) i.click(); return b.map(x=>x.textContent).join('|')`).then((v) => console.log("chips", v));
await sleep(900);
await shot("v2_catalog");
// back to the demo sentence
await ev(`const b=[...document.querySelectorAll('#situations .sc-chip')]; const i=b.find(x=>/pitch/.test(x.textContent)); if(i) i.click(); document.querySelector('#script').value="I think this app can help three thousand students speak with confidence."; return 1`);
await sleep(400);
await ev(`toRead(); return 1`);
await sleep(900);
await ev(`const o=document.querySelector('#orb'); o.classList.add('is-live'); o.style.setProperty('--lvl','0.55'); document.querySelector('#rec').classList.add('is-on'); document.querySelector('#rec').innerHTML=icon('stop'); document.querySelector('#read-status').textContent='listening…'; document.querySelector('#read-hint').textContent="tap again when you're done"; document.querySelector('#timer').textContent='3.4s'; return 1`);
await sleep(700);
await shot("v2_read");
await ev(`resetRead(); const blob=await (await fetch('/static/_t/pitch.wav')).blob(); state.result=await post('/api/assess',{text:state.text, audio:blob, situation:'pitch'}); showScore(); return state.result.score`).then((v) => console.log("score", v));
await sleep(2200);
await shot("v2_score");
await ev(`startPractice(); return 1`);
await sleep(1000);
await shot("v2_word");
await ev(`window.__tink=await (await fetch('/static/_t/tink.wav')).blob(); window.__think=await (await fetch('/static/_t/think.wav')).blob(); drill.start=async()=>{}; drill.stop=async()=>({wav:window.__tink, decoded:null}); await tryWord(); await tryWord(); return document.querySelector('#fb-title').textContent`).then((v) => console.log("fb1", v));
await sleep(1200);
await shot("v2_fail");
await ev(`drill.stop=async()=>({wav:window.__think, decoded:null}); await tryWord(); await tryWord(); return document.querySelector('#fb-title').textContent`).then((v) => console.log("fb2", v));
await sleep(1200);
await shot("v2_pass");
await ev(`hideFeedback(); showDone(); return document.querySelector('#done-title').textContent`).then((v) => console.log("done", v));
await sleep(1200);
await send("Emulation.setDeviceMetricsOverride", { width: W, height: 980, deviceScaleFactor: 2, mobile: false });
await sleep(500);
await shot("v2_done");
await ev(`document.querySelector('#open-trust').click(); return 1`);
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 2, mobile: false });
await sleep(1000);
await shot("v2_trust");
ws.close(); ch.kill();
