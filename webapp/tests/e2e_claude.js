// End-to-end test for the build that opens inside Claude (scripts/build_site.py
// --claude): no API key, Claude asked through the page's `sample` capability and
// files saved through `downloads`. Both are faked here, and every request to
// another site fails, as it does on the real page.
//
//   node webapp/tests/e2e_claude.js [--shots dir]
//
// Building needs network access to the Pyodide CDN (cdn.jsdelivr.net).
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const shotsArg = process.argv.indexOf("--shots");
const SHOTS = shotsArg > 0 ? process.argv[shotsArg + 1] : null;
const PORT = 8800 + Math.floor(Math.random() * 100);
const BASE = `http://127.0.0.1:${PORT}/`;

let step = 0;
function ok(cond, msg) {
  step++;
  if (!cond) throw new Error(`step ${step} failed: ${msg}`);
  console.log(`  ok ${step} - ${msg}`);
}

function fakeClaude() {
  window.asked = [];
  window.saved = [];
  const sample = async () => { throw { code: "invalid_request" }; };
  sample.json = async (prompt, opts) => {
    window.asked.push({ prompt, opts });
    if (window.failWith) throw { code: window.failWith };
    if (prompt.includes('"story_type"')) return { story_type: "character-place-feature", visuals: [{ paragraph: 8, role: "explain", type: "map", why: "The crossing." }] };
    const markers = [...prompt.matchAll(/^Marker (\d+)/gm)].map((m) => +m[1]);
    return { summary: "Claude wrote this summary line.", signposts: markers.map((marker) => ({ marker, text: `Claude signpost ${marker}.` })), bridges: [] };
  };
  const downloads = { save: async ({ filename, data }) => void window.saved.push({ filename, size: data.size }) };
  window.claude = { use: async (name) => ({ sample, downloads }[name] || null) };
}

(async () => {
  const site = fs.mkdtempSync(path.join(os.tmpdir(), "sbclaude-"));
  execFileSync("python3", [path.join(ROOT, "scripts/build_site.py"), "--claude", site], { stdio: "inherit" });
  const srv = spawn("python3", ["-u", "-m", "http.server", String(PORT), "--bind", "127.0.0.1"], { cwd: site, stdio: ["ignore", "pipe", "ignore"] });
  await new Promise((res) => srv.stdout.on("data", (d) => String(d).includes("Serving") && res()));
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 950 } })).newPage();
  const errors = [];
  const outside = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route((u) => !u.href.startsWith(BASE) && u.protocol.startsWith("http"), (r) => { outside.push(r.request().url()); return r.abort(); });
  await page.addInitScript(fakeClaude);
  const make = async () => {
    await page.goto(BASE + "#/new");
    await page.waitForSelector("#text", { timeout: 60000 });
    await page.fill("#text", fs.readFileSync(path.join(ROOT, "examples/sample-article.txt"), "utf8"));
    await page.click("#parse");
    await page.waitForSelector("#setline button");
  };
  try {
    await make();
    ok(outside.length === 0, "the app starts without fetching from another site");
    ok(!fs.readdirSync(site, { recursive: true }).some((f) => /\.(zip|whl)$/.test(f)), "the build holds no archives");
    ok((await page.locator("#apikey").count()) === 0 && (await page.isChecked("#usemodel")), "no key field; Claude is on");
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/, { timeout: 30000 });
    await page.waitForSelector(".fig svg");
    const asked = await page.evaluate(() => window.asked);
    ok(asked.length === 2 && asked[0].prompt.includes("Aminah") && asked[0].prompt.includes('"story_type"'), "Claude gets the article and the answer format, then the drafts");
    ok((await page.locator(".fig .pill.claude").count()) >= 1, "Claude's visual is in the storyboard");
    if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, "claude-storyboard.png") }); }
    await page.click('.controls [data-v="C"]');
    ok((await page.textContent("#vars")).includes("Claude wrote this summary line."), "Claude's wording replaces the rule drafts in C");
    ok((await page.locator("#pdf").count()) === 0, "no PDF button (printing is blocked inside Claude)");
    await page.click('.actions a:has-text("HTML")');
    await page.waitForFunction(() => window.saved.length === 1);
    ok((await page.evaluate(() => window.saved[0])).filename.endsWith(".html"), "the export is saved through Claude");
    await page.reload();
    await page.waitForSelector(".fig svg", { timeout: 60000 });
    ok(true, "the storyboard is still there after a reload");
    await page.click("#del");
    ok((await page.textContent("#del")).includes("again"), "deleting asks for a second click, not a dialog");
    await page.click("#del");
    await page.waitForFunction(() => location.hash === "#/");
    await make();
    await page.evaluate(() => { window.failWith = "not_granted"; });
    await page.click("#make");
    await page.waitForSelector(".fig svg", { timeout: 30000 });
    ok((await page.textContent("#toast")).includes("permission to use Claude was not given"), "declined: the rules make the storyboards and the app says why");
    ok(errors.length === 0, "no page errors" + (errors.length ? ": " + errors.join(" | ") : ""));
    console.log("all passed");
  } catch (e) {
    console.error(e.message, errors);
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
    fs.rmSync(site, { recursive: true, force: true });
  }
})();
