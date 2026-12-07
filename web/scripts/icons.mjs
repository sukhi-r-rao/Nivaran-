// Draws the share image (1200x630) and the favicon set from public/favicon.svg with a local Chrome.
// The ranking is the real one from the gcd app run (scores 0.0328, 0.0161, 0.0159, 0.0156).
// Run by hand when the logo or the headline changes: node scripts/icons.mjs. The files are committed.
import { chromium } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const pub = (f) => fileURLToPath(new URL(`../public/${f}`, import.meta.url));
const svg = readFileSync(pub("favicon.svg"), "utf-8");
const logo = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;

const og = `<!doctype html><html><head><style>
  @import url("https://fonts.googleapis.com/css2?family=Host+Grotesk:wght@400;500&family=JetBrains+Mono:wght@400;500&display=block");
  *{box-sizing:border-box;margin:0}
  body{width:1200px;height:630px;background:#f5f1e9;color:#242320;font-family:"Host Grotesk",system-ui,sans-serif;display:grid;grid-template-columns:600px 1fr;gap:56px;padding:72px 72px 64px}
  .brand{display:flex;align-items:center;gap:14px;font-size:30px;font-weight:500}
  .brand img{width:48px;height:48px}
  h1{margin-top:72px;font-size:68px;line-height:1.04;font-weight:500;letter-spacing:-.035em}
  p{margin-top:28px;font-size:24px;line-height:1.4;color:#635e57}
  .card{align-self:center;border:1px solid #d9d1c4;border-radius:10px;background:#e9e3d9;padding:22px;font:500 19px/1 "JetBrains Mono",monospace}
  .lbl{font:500 16px/1 "Host Grotesk",sans-serif;color:#635e57;margin:0 0 14px}
  ol{list-style:none;padding:0;display:grid;gap:8px}
  li{overflow:hidden;white-space:nowrap;display:grid;grid-template-columns:22px minmax(0,1fr) 80px;gap:12px;align-items:center;height:42px;padding:0 14px;border-radius:6px;background:#f5f1e9}
  li em{font-style:normal;overflow:hidden;text-overflow:ellipsis}
  li span{color:#635e57;font-size:15px}
  li i{height:7px;border-radius:4px;background:#b9b1a4}
  li.bad{background:#f6dfdc;color:#8a2a24;box-shadow:inset 4px 0 0 #c0504a}
  li.bad i{background:#c0504a}
  .tests{display:flex;gap:8px;margin-top:20px}.tests b{width:26px;height:26px;border-radius:4px;background:#5e8a64}
</style></head><body>
  <div><div class="brand"><img src="${logo}" alt="">Nivaran</div>
  <h1>Python bug repair, kept when your tests pass</h1>
  <p>A local model rewrites the faulty function. Your pytest suite decides whether the patch stays.</p></div>
  <div class="card"><p class="lbl">Functions ranked</p><ol>
    <li class="bad"><span>1</span><em>gcd()</em><i style="width:100%"></i></li>
    <li><span>2</span><em>detect_cycle()</em><i style="width:49%"></i></li>
    <li><span>3</span><em>levenshtein()</em><i style="width:48%"></i></li>
    <li><span>4</span><em>longest_common_subsequence()</em><i style="width:48%"></i></li>
  </ol><div class="tests"><b></b><b></b><b></b><b></b><b></b><b></b></div></div>
</body></html>`;

const icon = (size) =>
  `<!doctype html><html><body style="margin:0;background:transparent"><img src="${logo}" width="${size}" height="${size}" style="display:block"></body></html>`;

// an .ico that holds one 32px PNG
function ico(png) {
  const head = Buffer.alloc(22);
  head.writeUInt16LE(0, 0);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(1, 4);
  head.writeUInt8(32, 6);
  head.writeUInt8(32, 7);
  head.writeUInt16LE(1, 10);
  head.writeUInt16LE(32, 12);
  head.writeUInt32LE(png.length, 14);
  head.writeUInt32LE(22, 18);
  return Buffer.concat([head, png]);
}

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  await page.setContent(og, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  writeFileSync(pub("og.png"), await page.screenshot({ type: "png" }));
  for (const [name, size] of [["favicon-32.png", 32], ["apple-touch-icon.png", 180], ["icon-192.png", 192], ["icon-512.png", 512]]) {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(icon(size));
    const png = await page.screenshot({ type: "png", omitBackground: true });
    writeFileSync(pub(name), png);
    if (size === 32) writeFileSync(pub("favicon.ico"), ico(png));
  }
  console.log("wrote og.png, favicon.ico and the PNG icons in public/");
} finally {
  await browser.close();
}
