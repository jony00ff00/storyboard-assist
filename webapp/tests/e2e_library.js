// End-to-end test for phase 4: an editor adds a reference article by its
// link, reviews the drafted record and saves it; adds a vocabulary value; a
// writer rejects a suggestion with a reason and the feedback page shows it.
//
//   node webapp/tests/e2e_library.js [--shots dir]
//
// Serves an invented article (fixtures/ref-article) on a local port, runs the
// app against a temporary copy of schema/ and library/ so the repo's files
// never change, and exits non-zero on the first failure.
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const FIX = path.join(__dirname, "fixtures");
const shotsArg = process.argv.indexOf("--shots");
const SHOTS = shotsArg > 0 ? process.argv[shotsArg + 1] : null;
const PORT = 8900 + Math.floor(Math.random() * 50);
const FPORT = PORT + 50;
const BASE = `http://127.0.0.1:${PORT}`;

let step = 0;
function ok(cond, msg) {
  step++;
  if (!cond) throw new Error(`step ${step} failed: ${msg}`);
  console.log(`  ok ${step} - ${msg}`);
}
async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + ".png"), fullPage: false });
}
function started(proc, text) {
  return new Promise((res, rej) => {
    const on = (d) => String(d).includes(text) && res();
    proc.stdout.on("data", on);
    if (proc.stderr) proc.stderr.on("data", on);
    setTimeout(() => rej(new Error(`${text}: did not start`)), 15000);
  });
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sblib-"));
  const lib = path.join(tmp, "lib");
  for (const d of ["schema", "library"]) fs.cpSync(path.join(ROOT, d), path.join(lib, d), { recursive: true });
  const schemaBefore = fs.readFileSync(path.join(ROOT, "schema/reference-record.schema.json"), "utf8");
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const fsrv = spawn("python3", ["-u", "-m", "http.server", String(FPORT), "--bind", "127.0.0.1"], { cwd: path.join(FIX, "ref-article"), stdio: ["ignore", "pipe", "pipe"] });
  const srv = spawn("python3", ["-m", "webapp", "--port", String(PORT), "--data", path.join(tmp, "data"), "--library", lib, "--media", path.join(tmp, "media"), "--capture-pause", "150", "--quiet"], { cwd: ROOT, stdio: ["ignore", "pipe", "inherit"] });
  await Promise.all([started(srv, "storyboard-assist on"), started(fsrv, "Serving HTTP")]);
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 950 } })).newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  try {
    console.log("add by link");
    await page.goto(`${BASE}/#/library`);
    await page.waitForSelector("button[data-open]");
    const n0 = await page.locator("button[data-open]").count();
    ok(n0 >= 17, `library lists ${n0} records`);
    await page.fill("#curl", `http://127.0.0.1:${FPORT}/index.html`);
    await page.check("#house");
    await page.click("#cgo");
    await page.waitForSelector("text=Capturing", { timeout: 5000 }).catch(() => {});
    await page.waitForSelector("#dsave", { timeout: 90000 });
    await shot(page, "draft-review");
    const vis = page.locator(".vis[data-vid]");
    ok((await vis.count()) === 4, `the capture found ${await vis.count()} visuals (photo, chart, diagram, map)`);
    const types = await page.$$eval('.vis [data-vf="type"]', (s) => s.map((x) => x.value));
    ok(types.includes("line-chart") && types.includes("step-diagram") && types.includes("map"), `visual types guessed: ${types.join(", ")}`);
    ok((await page.locator(".vis img").count()) >= 4, "each visual shows its crop");
    ok((await page.$eval('[data-f="house_example"]', (c) => c.checked)), "house-example box carried over");

    console.log("review and save");
    await page.selectOption('[data-f="status"]', "reviewed");
    await page.click("#dsave");
    await page.waitForSelector("#probs li");
    ok(/placeholder/.test(await page.textContent("#probs")), "a reviewed record can't keep the (draft) placeholders");
    await page.fill('[data-f="id"]', "test-flood-wall");
    await page.fill('[data-f="reader_question"]', "Will the new wall keep the town dry?");
    await page.fill('[data-f="lesson"]', "Lead with the person, prove the trend, then explain the fix.");
    // Fix the map: it shows place, so it stays a map but belongs to the far-bank beat.
    const mapRole = page.locator('.vis:has(select[data-vf="type"] option[value="map"]:checked) select[data-vf="role"]');
    await mapRole.selectOption("scene");
    await page.click("#dsave");
    await page.waitForURL(/#\/library$/, { timeout: 10000 });
    await page.waitForSelector("button[data-open]");
    ok((await page.locator("button[data-open]").count()) === n0 + 1, "the saved record is in the library");
    const rec = JSON.parse(fs.readFileSync(path.join(lib, "library/records/test-flood-wall.json"), "utf8"));
    ok(rec.status === "reviewed" && rec.house_example === true, "record file written as reviewed, house example");
    ok(rec.visuals.some((v) => v.type === "map" && v.role === "scene"), "the reviewer's change to the map was kept");
    ok(rec.visuals.every((v) => fs.existsSync(path.join(tmp, "media", v.screenshot.replace(/^project-files\//, "")))), "crops copied into reference-media/<record>/");
    ok((await page.locator("tr:has-text('The river that rose twice') .pill").count()) === 1, "marked as ours in the table");
    await shot(page, "library");

    console.log("vocabulary");
    await page.selectOption("#vlist", "visual_type");
    await page.fill("#vval", "cross-section");
    await page.fill("#vnote", "for cutaways of buildings and ships");
    await page.click("#vadd");
    await page.waitForSelector("[data-rc]", { state: "attached" });
    await page.locator("details:has([data-rc]) summary").first().click();
    ok((await page.locator("[data-rc]").count()) > 10, "adding a value lists the records to re-check");
    await page.locator("[data-rc]").first().check();
    const schemaCopy = JSON.parse(fs.readFileSync(path.join(lib, "schema/reference-record.schema.json"), "utf8"));
    ok(schemaCopy.$defs.visual_type.enum.includes("cross-section"), "the value was added to the schema");
    ok(fs.readFileSync(path.join(ROOT, "schema/reference-record.schema.json"), "utf8") === schemaBefore, "the repo's own schema did not change");
    await page.reload();
    await page.waitForSelector("[data-rc]", { state: "attached" });
    ok(await page.locator("[data-rc]").first().isChecked(), "re-check ticks are kept");

    console.log("feedback");
    const text = fs.readFileSync(path.join(ROOT, "examples/sample-article.txt"), "utf8");
    const sb = await (await page.request.post(`${BASE}/api/storyboards`, { data: { kind: "text", text } })).json();
    await page.goto(`${BASE}/#/sb/${sb.id}`);
    await page.waitForSelector(".dec button[data-s]", { timeout: 30000 });
    const vcard = page.locator(".dec:has(button.rej[data-key*=':v:'])").first();
    await vcard.locator("button.rej").click();
    await page.waitForSelector("select.why");
    await page.selectOption("select.why >> nth=0", "wrong kind of visual");
    await page.waitForTimeout(400);
    await page.goto(`${BASE}/#/feedback`);
    await page.waitForSelector("text=Writers' feedback");
    ok(/1 rejected/.test(await page.textContent("main")), "feedback page counts the reject");
    ok(/wrong kind of visual/.test(await page.textContent("main")), "and the reason");
    ok((await page.locator("text=What the engine has learned").count()) === 1 && /-1/.test(await page.textContent("main")), "the reject becomes a learned nudge");
    const jl = await (await page.request.get(`${BASE}/api/feedback/export.jsonl`)).text();
    ok(jl.trim().split("\n").every((l) => JSON.parse(l)) && /wrong kind of visual/.test(jl), "JSONL log downloads");
    await shot(page, "feedback");
    ok(errors.length === 0, `no console errors${errors.length ? ": " + errors.join(" | ") : ""}`);
    console.log(`all ${step} checks passed`);
  } catch (e) {
    console.error(e.message);
    await shot(page, "failure");
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
    fsrv.kill();
  }
})();
