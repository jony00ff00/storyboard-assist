// Browser test of the single-visual app on the built site, with the Anthropic
// API faked, so it needs no key. It needs the Pyodide CDN.
//
//   node scripts/test_visual_app.js [--shots FOLDER]
const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const PORT = 8800 + Math.floor(Math.random() * 100);
const BASE = `http://127.0.0.1:${PORT}/visual/`;
const SHOTS = process.argv[2] === "--shots" ? process.argv[3] : null;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "visual-app-"));
const ARTICLE = fs.readFileSync(path.join(ROOT, "examples/long-way-round.txt"), "utf8");
const GOOD = JSON.parse(fs.readFileSync(path.join(ROOT, "docs/single-visual/two-routes/description.json"), "utf8"));

let count = 0;
function ok(cond, msg) {
  count++;
  if (!cond) throw new Error(`check ${count} failed: ${msg}`);
  console.log(`  ok ${count} - ${msg}`);
}

function sse(text) {
  const ev = (type, data) => `event: ${type}\ndata: ${JSON.stringify({ type, ...data })}\n\n`;
  return ev("message_start", { message: { id: "msg_test", type: "message", role: "assistant", model: "claude-opus-5-6", content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 10, output_tokens: 1 } } })
    + ev("content_block_start", { index: 0, content_block: { type: "text", text: "" } })
    + ev("content_block_delta", { index: 0, delta: { type: "text_delta", text } })
    + ev("content_block_stop", { index: 0 })
    + ev("message_delta", { delta: { stop_reason: "end_turn", stop_sequence: null }, usage: { output_tokens: 50 } })
    + ev("message_stop", {});
}

async function main(browser) {
  const page = await browser.newPage({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: SHOTS ? 2 : 1 });
  const errors = [], sent = [], answers = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("https://api.anthropic.com/**", (route) => {
    sent.push(JSON.parse(route.request().postData()));
    const next = answers.shift();
    if (next === 401) return route.fulfill({ status: 401, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: '{"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}' });
    return route.fulfill({ status: 200, headers: { "content-type": "text/event-stream", "access-control-allow-origin": "*" }, body: sse(JSON.stringify(next)) });
  });
  const shot = async (name, opts) => SHOTS && (await page.waitForTimeout(900), await page.screenshot({ path: path.join(SHOTS, `${name}.png`), ...opts }));
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

  // The examples open without a key.
  await page.goto(BASE);
  await page.waitForSelector("#article", { timeout: 120000 });
  ok(await page.locator(".list a").count() === 4, "four examples are listed");
  await shot("home");
  for (const id of ["ferry", "suez-ships", "two-routes", "gatun-locks"]) {
    await page.goto(`${BASE}#/example/${id}`);
    await page.waitForFunction((i) => location.hash.endsWith(i) && document.querySelector(".work"), id);
    ok(await page.locator("#art .wide .layer.on").count() > 0 && await page.locator(".warn").count() === 0 && await fits(), `${id} opens, draws and fits`);
    await shot(id);
  }

  // Linked highlights, steps and references.
  const steps = page.locator("[data-step]");
  await page.locator(".sentence").nth(2).locator(".say").click();
  ok(await steps.nth(1).getAttribute("aria-pressed") === "false" && await page.locator("#art.lit").count() === 1, "a picked sentence lights up its parts");
  await steps.last().click();
  ok(await page.locator("#art.lit").count() === 0 && await page.locator(".stage .notes dt").count() > 0, "a step shows what stays and what changes");
  ok(await page.locator(".stage .ref .clip").count() === 1 && await page.locator(".work section:first-child .ref").count() === 0, "the reference is in the side column only");
  await page.waitForFunction(() => document.querySelector(".stage .ref video")?.currentTime > 0, null, { timeout: 20000 });
  ok(true, "the reference clip plays");
  const last = await page.evaluate(() => [...document.querySelectorAll("main h2")].pop().textContent);
  ok(last === "Original and proposed text, in full", "the full texts come at the end");
  await page.click(".fold-ref");
  ok(!await page.locator(".stage .ref .clip").isVisible(), "the reference can be hidden");
  await page.click(".fold-ref");

  // From a pasted article to a draft.
  await page.goto(`${BASE}#/`);
  await page.waitForSelector("#article");
  await page.click("#next");
  ok(await page.locator("#msg").textContent() !== "", "an empty article is explained");
  await page.fill("#article", ARTICLE);
  await page.click("#next");
  await page.waitForSelector(".paras");
  await page.click("#suggest");
  ok(/API key/.test(await page.locator("#status").textContent()), "a missing key is explained");
  await page.fill("#key", "sk-ant-test");
  await page.click("#suggest");
  ok(/at least one paragraph/.test(await page.locator("#status").textContent()), "a missing passage is explained");
  const n = await page.evaluate((t) => [...document.querySelectorAll(".paras label")].findIndex((l) => l.textContent.startsWith(t)), "Take one ship");
  await page.locator(".paras label").nth(n).click();
  answers.push(401);
  await page.click("#suggest");
  await page.waitForFunction(() => /did not accept/.test(document.querySelector("#status").textContent));
  ok(await page.locator("#suggest").isEnabled(), "a refused key is explained and can be corrected");
  const idea = { title: GOOD.title, point: GOOD.point, kind: "map", scroll: true, study: GOOD.references[0].study, lends: GOOD.references[0].lends };
  answers.push({ note: "The routes are places.", treatments: [idea, { ...idea, title: "One look", scroll: false }] });
  await page.click("#suggest");
  await page.waitForSelector(".idea");
  ok(await page.locator(".idea").count() === 2 && await page.locator(".idea .clip").count() === 2, "ideas are offered with their references");
  await shot("ideas", { fullPage: true });
  const bad = structuredClone(GOOD);
  bad.facts[0].source = "9,999 ships";
  answers.push(bad, GOOD);
  await page.locator(".idea .main").first().click();
  await page.waitForSelector(".work");
  const [, , first, second] = sent;
  ok(first.model === "claude-opus-5-6" && first.thinking.type === "adaptive" && first.fallbacks === "default", "the request has the model, thinking and fallbacks");
  ok(second.messages.length === 3 && /checks found/.test(second.messages[2].content) && !answers.length, "a draft with a mistake goes back to Claude");

  // Accept, reject, reword, and the state survives a reload.
  const row = (i) => page.locator(".sentence").nth(i);
  await row(1).locator("text=Accept").click();
  ok(await row(1).locator(".yes").getAttribute("aria-pressed") === "true", "a sentence can be accepted");
  await row(0).locator(".no").click();
  ok(await page.locator(".sentence.rejected").count() === 1, "a sentence can be rejected");
  await row(2).locator("[data-edit]").click();
  await page.fill(".sentence textarea", "Going round Africa makes it 99,999 nautical miles.");
  await page.click("[data-save]");
  ok(/no longer agree/.test(await page.locator(".warn").textContent()), "new words that break a fact are flagged");
  await shot("flagged");
  await page.reload();
  await page.waitForSelector(".work", { timeout: 120000 });
  ok(/99,999/.test(await row(2).textContent()) && await page.locator(".sentence.rejected").count() === 1, "the work is still there after a reload");

  // Ask Claude, undo, and another depth.
  await page.evaluate(() => document.querySelector("details:has(#key)").open = true);
  await page.fill("#key", "sk-ant-test");
  answers.push(GOOD);
  await page.click("#redraw");
  await page.waitForFunction(() => !document.querySelector(".warn"));
  ok(/99,999/.test(sent.at(-1).messages[0].content), "Claude is sent the writer’s own words");
  await page.click("#undo");
  ok(await page.locator(".warn").count() === 1, "Claude’s change can be undone");
  await page.evaluate(() => document.querySelector("details:has(#key)").open = true);
  await page.fill("#key", "sk-ant-test");
  answers.push({ ...GOOD, depth: "visual-led" });
  await page.click("[data-depth=visual-led]");
  await page.waitForFunction(() => document.querySelector("[data-depth=visual-led]").getAttribute("aria-pressed") === "true");
  await page.click("[data-depth=stepped]");
  ok(await page.locator(".warn").count() === 1, "each depth keeps its own draft");
  await page.click("[data-depth=visual-led]");

  // The mock-up and the pack.
  await page.click("#read");
  const frame = page.frameLocator("#reader iframe");
  await frame.locator("svg").first().waitFor();
  ok(true, "the working mock-up opens");
  await shot("reader");
  await page.click("#reader-close");
  const [download] = await Promise.all([page.waitForEvent("download", { timeout: 60000 }), page.click("#pack")]);
  const zip = path.join(TMP, "pack.zip");
  await download.saveAs(zip);
  const names = execFileSync("python3", ["-c", "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; print('\\n'.join(i.filename for i in z.infolist() if i.file_size)); z.extractall(sys.argv[2])", zip, path.join(TMP, "pack")]).toString().trim().split("\n");
  ok(["index.html", "print.html", "passage.md", "data.csv", "README.md", "description.json", "step-1.svg", "step-1-phone.svg"].every((f) => names.includes(f)) && names.some((f) => /^refs\/.*mp4$/.test(f)) && names.some((f) => /^refs\/.*jpg$/.test(f)), "the pack has every file");
  const opened = await browser.newPage({ viewport: { width: 1360, height: 900 } });
  opened.on("pageerror", (e) => errors.push(`pack: ${e.message}`));
  opened.on("requestfailed", (r) => r.url().startsWith("file:") && errors.push(`pack: ${r.url()}`));
  await opened.goto(`file://${TMP}/pack/index.html`);
  await opened.waitForTimeout(500);
  await opened.close();

  // On a phone.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${BASE}#/example/two-routes`);
  await page.waitForSelector(".work");
  await page.locator(".sentence .say").nth(2).click();
  ok(await fits() && await page.locator("#art .small svg").isVisible() && !await page.locator("#art .wide svg").isVisible(), "a phone gets the phone drawing and no sideways scroll");
  const box = await page.locator(".stage").boundingBox();
  const [art, strip] = [await page.locator("#art .small svg").boundingBox(), await page.locator(".strip").boundingBox()];
  ok(art.y + art.height <= strip.y, "the phone drawing does not run under the steps");
  ok(box.y >= -1 && box.y < 20 && box.height < 844 * 0.6, "the drawing stays in view above the text");
  await page.click(".in-text button");
  ok(await page.locator("#big").isVisible(), "the reference opens from the picked sentence");
  await page.click("#big-close");
  await shot("phone");
  ok(!errors.length, `no page errors ${errors.join("; ")}`);
}

(async () => {
  const site = path.join(TMP, "site");
  execFileSync("python3", ["scripts/build_site.py", site], { cwd: ROOT });
  // Python's own server has no byte ranges, which seeking in a clip needs.
  const server = require("http").createServer((req, res) => {
    let file = path.join(site, decodeURIComponent(new URL(req.url, BASE).pathname));
    if (file.endsWith("/")) file += "index.html";
    if (!file.startsWith(site) || !fs.existsSync(file)) return res.writeHead(404).end();
    const type = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".mp4": "video/mp4", ".jpg": "image/jpeg" }[path.extname(file)] || "application/octet-stream";
    const size = fs.statSync(file).size, range = /bytes=(\d+)-(\d*)/.exec(req.headers.range || "");
    const start = range ? +range[1] : 0, end = range && range[2] ? +range[2] : size - 1;
    res.writeHead(range ? 206 : 200, { "content-type": type, "accept-ranges": "bytes", "content-length": end - start + 1, ...(range && { "content-range": `bytes ${start}-${end}/${size}` }) });
    fs.createReadStream(file, { start, end }).pipe(res);
  }).listen(PORT);
  const browser = await chromium.launch();
  try {
    await main(browser);
    console.log(`visual app: all ${count} checks passed`);
  } catch (e) {
    console.error(e);
    process.exitCode = 1;
  }
  await browser.close();
  server.close();
})();
