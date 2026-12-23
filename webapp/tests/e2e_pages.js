// End-to-end test for the GitHub Pages build (the writer's app running in the
// browser through Pyodide): build the site, serve it as static files, make a
// storyboard, check the examples and their media, decide, reload (data kept
// in the browser), and download the feedback file.
//
//   node webapp/tests/e2e_pages.js [--shots dir]
//
// Needs network access to the Pyodide CDN (cdn.jsdelivr.net).
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const shotsArg = process.argv.indexOf("--shots");
const SHOTS = shotsArg > 0 ? process.argv[shotsArg + 1] : null;
const PORT = 8700 + Math.floor(Math.random() * 100);
const BASE = process.env.SITE_URL || `http://127.0.0.1:${PORT}/`;

let step = 0;
function ok(cond, msg) {
  step++;
  if (!cond) throw new Error(`step ${step} failed: ${msg}`);
  console.log(`  ok ${step} - ${msg}`);
}
async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + ".png"), fullPage: false });
}

(async () => {
  const site = fs.mkdtempSync(path.join(os.tmpdir(), "sbsite-"));
  execFileSync("python3", [path.join(ROOT, "scripts/build_site.py"), site], { stdio: "inherit" });
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const srv = spawn("python3", ["-u", "-m", "http.server", String(PORT), "--bind", "127.0.0.1"], { cwd: site, stdio: ["ignore", "pipe", "pipe"] });
  await new Promise((res) => srv.stdout.on("data", (d) => String(d).includes("Serving") && res()));
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 950 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/favicon/.test(m.text()) && errors.push(m.text()));
  try {
    await page.goto(BASE);
    await page.waitForFunction(() => !document.getElementById("boot"), null, { timeout: 180000 });
    ok((await page.textContent("#view")).includes("Storyboards"), "the app boots in the browser");
    ok((await page.request.get(await page.locator("nav >> text=One visual").evaluate((a) => a.href))).ok(), "the One visual tab leads to the other app");
    ok((await page.locator('nav a[data-nav="library"], nav a[data-nav="style"]').count()) === 0, "writer's nav only (no library, style or queue)");
    await page.goto(BASE + "#/new");
    await page.waitForSelector("#text");
    ok((await page.locator('#src button[data-k="url"]').count()) === 0, "no 'from a link' source (no server to fetch it)");
    await page.fill("#text", fs.readFileSync(path.join(ROOT, "examples/sample-article.txt"), "utf8"));
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    // The Claude pass works on Pages too: the browser loads the bundled SDK
    // and calls Anthropic itself (faked here, so no key or cost).
    const hints = { story_type: "character-place-feature", visuals: [{ paragraph: 8, role: "explain", type: "map", why: "The crossing." }] };
    const ev = (t, d) => `event: ${t}\ndata: ${JSON.stringify(Object.assign({ type: t }, d))}\n\n`;
    const sse = ev("message_start", { message: { id: "m", type: "message", role: "assistant", model: "claude-opus-5-5", content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 1, output_tokens: 1 } } }) +
      ev("content_block_start", { index: 0, content_block: { type: "text", text: "" } }) + ev("content_block_delta", { index: 0, delta: { type: "text_delta", text: JSON.stringify(hints) } }) +
      ev("content_block_stop", { index: 0 }) + ev("message_delta", { delta: { stop_reason: "end_turn", stop_sequence: null }, usage: { output_tokens: 5 } }) + ev("message_stop", {});
    let calls = 0;
    await page.route("https://api.anthropic.com/**", (r) => { calls++; return r.fulfill({ status: 200, headers: { "content-type": "text/event-stream", "access-control-allow-origin": "*" }, body: sse }); });
    await page.fill("#apikey", "sk-ant-test");
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/, { timeout: 60000 });
    await page.waitForSelector(".fig svg");
    ok(calls >= 1 && (await page.locator(".fig .pill.claude").count()) >= 1 && (await page.textContent("body")).includes("chosen by Claude"), "Claude pass runs on Pages with the writer's key (API faked)");
    ok((await page.locator(".controls [data-v]").count()) === 3, "three storyboards with sketches inline");
    ok((await page.locator("#share").count()) === 0, "no share link (data stays in this browser)");
    await page.waitForSelector(".side .ex");
    const withMedia = page.locator(".ex:has(img), .ex:has(video)");
    ok((await withMedia.count()) > 0, "reference examples carry screenshots or clips");
    const src = await withMedia.first().locator("img, video").first().getAttribute("src");
    await withMedia.first().click();
    await page.waitForSelector(".lightbox img, .lightbox video");
    ok(true, "an example opens full size in a lightbox");
    await page.keyboard.press("Escape");
    const res = await page.request.get(BASE + src);
    ok(src.startsWith("media/") && res.ok(), `example media is served by the site (${src})`);
    await shot(page, "pages-storyboard");
    await page.locator(".fig [data-s=rejected]").first().click();
    await page.waitForSelector("select.why");
    await page.selectOption("select.why >> nth=0", "not needed here");
    await page.waitForTimeout(800);
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("boot"), null, { timeout: 180000 });
    await page.waitForSelector(".figrej", { timeout: 30000 });
    ok(true, "the decision is still there after a reload");
    await page.goto(BASE + "#/feedback");
    await page.waitForSelector("text=Download my feedback");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("text=Download my feedback")]);
    const lines = fs.readFileSync(await dl.path(), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    ok(dl.suggestedFilename() === "storyboard-feedback.jsonl" && lines.some((l) => l.state === "rejected" && l.note === "not needed here" && l.context.kind === "visual"), "feedback downloads as JSONL with the reason and context");
    await shot(page, "pages-feedback");
    const [exp] = await Promise.all([page.waitForEvent("download"), page.goto(BASE + "#/").then(() => page.click(".list a.item")).then(() => page.waitForSelector("a.btn:has-text('JSON')")).then(() => page.click("a.btn:has-text('JSON')"))]);
    ok(JSON.parse(fs.readFileSync(await exp.path(), "utf8")).variations, "JSON export works without a server");
    const [cmsDl] = await Promise.all([page.waitForEvent("download"), page.click("a.btn:has-text('Node CMS')")]);
    const proj = JSON.parse(fs.readFileSync(await cmsDl.path(), "utf8"));
    ok(cmsDl.suggestedFilename().endsWith(".node-cms.json") && proj.format === "node-cms-project" && proj.graph.nodes.some((n) => n.type === "snippet"), "Node CMS export works without a server");
    proj.graph.nodes = proj.graph.nodes.filter((n) => n !== proj.graph.nodes.find((x) => x.type === "snippet" && /^A:v:/.test(x.config.params.suggestion)));
    const built = path.join(os.tmpdir(), "sb-pages-built.node-cms.json");
    fs.writeFileSync(built, JSON.stringify(proj));
    await page.setInputFiles("#cmsfile", built);
    await page.waitForSelector("#toast.show:has-text('From Node CMS')");
    ok((await page.textContent("#toast")).includes("taken out"), "reading back a Node CMS project works without a server");
    ok(errors.length === 0, `no console errors${errors.length ? ": " + errors.join(" | ") : ""}`);
    console.log(`all ${step} checks passed`);
  } catch (e) {
    console.error(e.message);
    await shot(page, "pages-failure");
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
  }
})();
