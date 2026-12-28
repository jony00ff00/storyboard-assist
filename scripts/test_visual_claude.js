// Browser test of the single-visual app built to open inside Claude
// (scripts/build_site.py --claude-visual): no API key, Claude and downloads
// faked, and every request to another site refused, as on the real page.
//
//   node scripts/test_visual_claude.js
//
// Building needs the Pyodide CDN.
const { chromium } = require("playwright");
const { execFileSync, spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const PORT = 8900 + Math.floor(Math.random() * 90);
const BASE = `http://127.0.0.1:${PORT}/`;
const ARTICLE = fs.readFileSync(path.join(ROOT, "examples/long-way-round.txt"), "utf8");
const GOOD = JSON.parse(fs.readFileSync(path.join(ROOT, "docs/single-visual/two-routes/description.json"), "utf8"));

let count = 0;
function ok(cond, msg) {
  count++;
  if (!cond) throw new Error(`check ${count} failed: ${msg}`);
  console.log(`  ok ${count} - ${msg}`);
}

function fakeClaude() {
  Object.assign(window, { sent: [], answers: [], saved: [] });
  const sample = async (turns, { signal, onText, ...opts }) => {
    window.sent.push({ turns: structuredClone(turns), opts });
    const next = window.answers.shift();
    if (next === "wait") return new Promise((_, no) => signal.addEventListener("abort", () => no({ code: "cancelled" })));
    if (next.code) throw next;
    const text = "Here it is:\n```json\n" + JSON.stringify(next) + "\n```";
    onText({ text, delta: text });
    return { text, truncated: false };
  };
  const downloads = { save: async ({ filename, data }) => void window.saved.push({ filename, start: [...new Uint8Array(await data.slice(0, 2).arrayBuffer())], size: data.size }) };
  window.claude = { use: async (name) => ({ sample, downloads }[name] || null) };
}

(async () => {
  const site = fs.mkdtempSync(path.join(os.tmpdir(), "visual-claude-"));
  execFileSync("python3", ["scripts/build_site.py", "--claude-visual", site], { cwd: ROOT });
  const srv = spawn("python3", ["-u", "-m", "http.server", String(PORT), "--bind", "127.0.0.1"], { cwd: site, stdio: ["ignore", "pipe", "ignore"] });
  await new Promise((res) => srv.stdout.on("data", (d) => String(d).includes("Serving") && res()));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
  const errors = [], outside = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));
  await page.route((u) => u.protocol.startsWith("http") && !u.href.startsWith(BASE), (r) => { if (!r.request().url().includes("fonts.googleapis.com")) outside.push(r.request().url()); return r.abort(); });
  await page.addInitScript(fakeClaude);
  const answer = (...list) => page.evaluate((a) => window.answers.push(...a), list);
  const status = (re) => page.waitForFunction((r) => new RegExp(r).test(document.querySelector("#status")?.textContent), re);
  try {
    await page.goto(BASE);
    await page.waitForSelector("#article", { timeout: 60000 });
    ok(!outside.length, "the app starts without fetching from another site");
    ok(!fs.readdirSync(site, { recursive: true }).some((f) => /\.(zip|whl)$/.test(f)), "the build holds no archives");
    for (const id of ["ferry", "suez-ships", "two-routes", "gatun-locks"]) {
      await page.goto(`${BASE}#/example/${id}`);
      await page.waitForFunction((i) => location.hash.endsWith(i) && document.querySelector(".work"), id);
      ok(await page.locator("#art .wide .layer.on").count() > 0 && await page.locator(".warn").count() === 0 && await page.locator("#key, #print").count() === 0, `${id} opens, with no key field or print button`);
    }
    await page.goto(`${BASE}#/`);
    await page.fill("#article", ARTICLE);
    await page.click("#next");
    await page.waitForSelector(".paras");
    ok(await page.locator("#key").count() === 0, "no key is asked for");
    const n = await page.evaluate((t) => [...document.querySelectorAll(".paras label")].findIndex((l) => l.textContent.startsWith(t)), "Take one ship");
    await page.locator(".paras label").nth(n).click();
    await answer({ code: "not_granted" });
    await page.click("#suggest");
    await status("Permission to use Claude was not given");
    ok(await page.locator("#suggest").isEnabled(), "a declined permission is explained");
    await answer("wait");
    await page.click("#suggest");
    await page.click("#stop");
    await status("Stopped");
    ok(true, "Claude can be stopped");
    const idea = { title: GOOD.title, point: GOOD.point, kind: "map", scroll: true, study: GOOD.references[0].study, lends: GOOD.references[0].lends };
    await answer({ note: "The routes are places.", treatments: [idea] });
    await page.click("#suggest");
    await page.waitForSelector(".idea");
    const first = (await page.evaluate(() => window.sent.at(-1))).turns;
    ok(first.every((t) => t.role === "user" && typeof t.content === "string") && first[0].content.includes('"treatments"') && first[1].content.includes("Take one ship"), "Claude gets the rules, the answer format and the article");
    const bad = structuredClone(GOOD);
    bad.facts[0].source = "9,999 ships";
    await answer(bad, GOOD);
    await page.locator(".idea .main").first().click();
    await page.waitForSelector(".work");
    const last = (await page.evaluate(() => window.sent.at(-1))).turns;
    ok(last.length === 4 && last[2].role === "assistant" && /checks found/.test(last[3].content), "a draft with a mistake goes back to Claude, then opens");
    ok(new TextEncoder().encode(last.map((t) => t.content).join("")).length < 262144, "the longest request fits what a page may send");
    await answer({ ...GOOD, title: "A changed title" });
    await page.fill("#wish", "Change the title");
    await page.click("#send");
    await page.waitForFunction(() => document.querySelector("h1").textContent === "A changed title");
    ok(true, "Claude can change a draft");
    await page.click("#read");
    await page.frameLocator("#reader iframe").locator("svg").first().waitFor();
    await page.click("#reader-close");
    await page.click("#pack");
    await page.waitForFunction(() => window.saved.length === 1, null, { timeout: 30000 });
    const saved = await page.evaluate(() => window.saved[0]);
    ok(saved.filename.endsWith("-pack.zip") && saved.start.join() === "80,75" && saved.size > 50000, "the pack is saved through Claude");
    ok(!errors.length, `no page errors ${errors.join("; ")}`);
    console.log(`all ${count} checks passed`);
  } catch (e) {
    console.error(e.message, errors, await page.locator("body").innerText().then((t) => t.slice(0, 600)));
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
    fs.rmSync(site, { recursive: true, force: true });
  }
})();
