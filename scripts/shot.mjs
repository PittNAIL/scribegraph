// Exact-size screenshot of a page through Chrome's DevTools protocol (headless --screenshot lays the page out at a
// smaller height and stretches it at capture time, which leaves the graph canvas short).
// Usage: node scripts/shot.mjs <url> <out.png|out.pdf> [width=1300] [height=640] [scale=2.5] [waitMs=6000]
import { spawn } from "node:child_process";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [url, out, W = "1300", H = "640", SCALE = "2.5", WAIT = "6000"] = process.argv.slice(2);
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--remote-debugging-port=${port}`,
  `--user-data-dir=${mkdtempSync(join(tmpdir(), "shot-"))}`, "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));

let target;
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"); } catch { }
  if (!target) await sleep(200);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pending = new Map();
ws.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });

await send("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: +SCALE, mobile: false });
await send("Page.enable");
await send("Page.navigate", { url });
await sleep(+WAIT);
if (out.endsWith(".pdf")) {
  // Vector PDF of the same view: text and panels stay sharp at any zoom; the graph (a canvas) is embedded as an image
  // at the device scale. Page size = the viewport, so the layout does not change.
  await send("Emulation.setEmulatedMedia", { media: "screen" });
  const pdf = await send("Page.printToPDF", { printBackground: true, paperWidth: +W / 96, paperHeight: +H / 96,
    marginTop: 0, marginBottom: 0, marginLeft: 0, marginRight: 0, preferCSSPageSize: false, pageRanges: "1" });
  writeFileSync(out, Buffer.from(pdf.result.data, "base64"));
} else {
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(out, Buffer.from(shot.result.data, "base64"));
}
ws.close(); chrome.kill();
console.log("saved", out);
