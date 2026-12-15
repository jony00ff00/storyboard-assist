// End-to-end test: a writer goes from upload to a shareable storyboard with
// no help, and an editor sets up the house style.
//
//   node webapp/tests/e2e.js [--shots dir]
//
// Starts the app on a free port with an empty data folder, drives it in
// headless Chromium (Playwright), and exits non-zero on the first failure.
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const FIX = path.join(__dirname, "fixtures");
const shotsArg = process.argv.indexOf("--shots");
const SHOTS = shotsArg > 0 ? process.argv[shotsArg + 1] : null;
const PORT = 8800 + Math.floor(Math.random() * 100);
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

(async () => {
  const data = fs.mkdtempSync(path.join(os.tmpdir(), "sbweb-"));
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const MEDIA = process.env.SB_MEDIA; // e.g. /mnt/project-files, for reference screenshots and clips
  const srv = spawn("python3", ["-m", "webapp", "--port", String(PORT), "--data", data, "--quiet", ...(MEDIA ? ["--media", MEDIA] : [])], { cwd: ROOT, stdio: ["ignore", "pipe", "inherit"] });
  await new Promise((res, rej) => {
    srv.stdout.on("data", (d) => String(d).includes("storyboard-assist on") && res());
    setTimeout(() => rej(new Error("server did not start")), 15000);
  });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 950 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  try {
    // ---- Writer: upload a Word file, lock the opening, add an asset.
    console.log("writer flow");
    await page.goto(`${BASE}/#/new`);
    await page.click("text=Upload a file");
    await page.setInputFiles("#file", path.join(FIX, "sample-article.docx"));
    await page.click("#parse");
    await page.waitForSelector("#paras .para");
    const nParas = await page.locator("#paras .para").count();
    ok(nParas === 12, `the .docx gave ${nParas} numbered paragraphs`);
    ok((await page.inputValue("#title")) === "The last ferry to Pulau Kecil", "headline taken from the first line");
    await page.click('#paras .para[data-n="2"]');
    ok(await page.locator('#paras .para.locked[data-n="2"]').count() === 1, "clicking a paragraph locks it");
    await page.fill("#adesc", "portrait of Aminah Rahman at the jetty");
    await page.click("#aadd");
    await page.selectOption("#platform", "mobile");
    await shot(page, "01-upload");
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/);
    await page.waitForSelector(".frame");
    const sbUrl = page.url();
    const sid = sbUrl.match(/#\/sb\/(\w+)/)[1];
    ok(await page.locator(".vartabs [data-v]").count() === 3, "three variations offered");
    ok(await page.locator(".frame svg").count() >= 3, "frames show sketches");
    ok((await page.textContent("body")).includes("On hand: portrait of Aminah"), "the asset on hand is matched to a frame");
    // Reference examples: a dropdown of up to three per suggested visual.
    const sel = page.locator(".exsel").first();
    const nOpts = (await sel.locator("option").count()) - 1;
    ok(nOpts >= 1 && nOpts <= 3, `a visual offers ${nOpts} reference examples in a dropdown`);
    ok((await page.locator(".expanel:visible").count()) === 0, "examples stay closed until picked");
    await sel.selectOption("0");
    const panel = page.locator(".examples").first().locator('.expanel[data-ex="0"]');
    await panel.waitFor({ state: "visible" });
    ok((await panel.textContent()).includes("Why this one"), "picking an example shows it and why it was chosen");
    if (MEDIA) {
      const withImg = page.locator(".expanel:has(img)").first();
      const box = withImg.locator("xpath=..");
      await box.locator(".exsel").selectOption(await withImg.getAttribute("data-ex"));
      await withImg.waitFor({ state: "visible" });
      await page.waitForFunction(() => [...document.querySelectorAll(".expanel:not([hidden]) img")].some((i) => i.complete && i.naturalWidth > 0));
      ok(true, "an example shows its screenshot from the reference media");
      ok((await page.locator(".expanel video").count()) > 0, "examples of moving visuals carry their clip");
    }
    await shot(page, "02-storyboard-A");

    // ---- Accept and reject suggestions; look at B's diff; choose C.
    const acc = page.locator(".vis .dec .acc").first();
    await acc.click();
    await page.waitForSelector(".vis.accepted");
    ok(await page.locator(".vis.accepted").count() === 1, "accepting a visual marks it");
    await page.locator(".vis .dec .rej").nth(1).click();
    await page.waitForSelector(".vis.rejected");
    ok(await page.locator(".vis.rejected").count() === 1, "rejecting a visual marks it");
    await page.locator(".guide + .dec .acc").first().click();
    await page.waitForSelector(".guide.accepted");
    ok(true, "a text change can be accepted");
    await page.click('.vartabs [data-v="B"]');
    await page.waitForSelector('.varblock[data-var="B"]');
    ok(await page.locator(".varblock table").count() >= 1 || (await page.textContent(".varblock")).includes("No text moves"), "B shows its text-order diff");
    await page.click('.vartabs [data-v="C"]');
    await page.waitForSelector('.varblock[data-var="C"]');
    ok((await page.textContent(".varblock")).includes("central visual"), "C is built around a central visual");
    await shot(page, "03-storyboard-C");
    await page.click("#choose");
    await page.waitForSelector(".chosen");
    ok((await page.textContent(".vartabs")).includes("chosen"), "C chosen as the plan");

    // ---- Style feedback from a sketch goes to the queue.
    await page.locator(".fb").first().click();
    await page.selectOption("dialog select[name=token]", "color.highlight");
    await page.fill("dialog textarea", "This orange clashes with our red; use the house red.");
    await page.click("dialog button[value=send]");
    await page.waitForSelector("dialog", { state: "detached" });
    ok(true, "style feedback sent from a sketch");

    // ---- Share link opens read-only in a fresh browser.
    await page.click("#share");
    await page.waitForSelector("#sharebox a");
    const shareUrl = await page.getAttribute("#sharebox a", "href");
    ok(/#\/s\/[\w-]+/.test(shareUrl), "share link created");
    const reader = await (await browser.newContext({ viewport: { width: 1400, height: 950 } })).newPage();
    await reader.goto(shareUrl);
    await reader.waitForSelector(".frame");
    ok((await reader.textContent("h1")) === "The last ferry to Pulau Kecil", "share link opens the storyboard");
    ok(await reader.locator(".dec button").count() === 0, "shared view is read only");
    ok((await reader.textContent(".vartabs")).includes("chosen") && (await reader.locator('.varblock[data-var="C"]').count()) === 1, "shared view opens on the chosen plan");
    await shot(reader, "04-shared");

    // ---- Exports.
    const j = await (await page.request.get(`${BASE}/api/storyboards/${sid}/export.json`)).json();
    ok(j.variations && j.decisions && j.decisions.choice.note === "C", "JSON export carries the storyboards and decisions");
    ok(Object.values(j.decisions).some((d) => d.state === "rejected"), "JSON export carries rejections");
    const h = await (await page.request.get(`${BASE}/api/storyboards/${sid}/export.html`)).text();
    ok(h.includes("<svg") && h.includes("C: rebuild around one central visual"), "HTML export is a standalone strip");
    const pp = await ctx.newPage();
    await pp.addInitScript(() => (window.print = () => (window.__printed = true)));
    await pp.goto(`${BASE}/#/sb/${sid}/print`);
    await pp.waitForSelector('.varblock[data-var="C"]');
    await pp.waitForFunction(() => window.__printed === true);
    ok(await pp.locator(".varblock").count() === 3, "print view stacks all three variations and opens the print dialog");
    await pp.emulateMedia({ media: "print" });
    const pdf = await pp.pdf({ format: "A4", landscape: true, printBackground: true });
    const pages = (pdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
    ok(pdf.length > 10000 && pages >= 2, `print view makes a ${pages}-page PDF`);
    if (SHOTS) fs.writeFileSync(path.join(SHOTS, "05-storyboard.pdf"), pdf);

    // ---- Editor: build the style from past graphics and a style guide.
    console.log("style flow");
    await page.goto(`${BASE}/#/style`);
    await page.waitForSelector("#drop");
    ok((await page.textContent(".board")).includes("Nothing proposed yet"), "style starts empty");
    await page.setInputFiles("#ufiles", ["house-chart-1.svg", "house-chart-2.svg", "house-chart-3.svg", "house-chart-1.png", "special-project.svg"].map((f) => path.join(FIX, f)));
    await page.waitForSelector(".tok");
    await page.click('#ukind button[data-k="guide"]');
    await page.setInputFiles("#ufiles", [path.join(FIX, "style-guide.pdf")]);
    await page.waitForFunction(() => document.querySelectorAll(".up").length === 6);
    ok(await page.locator(".up").count() === 6, "six uploads listed");
    ok((await page.textContent(".uploads")).includes("approximate"), "PNG colours are marked approximate");
    ok((await page.locator(".up", { hasText: "style-guide.pdf" }).textContent()).includes("style guide"), "the PDF is filed as a style guide");
    const hiCard = page.locator(".tok", { hasText: "color.highlight" });
    ok((await hiCard.textContent()).includes("#C8102E"), "highlight proposed from the house red");
    // The special project is a one-off: mark it as an outlier.
    await page.locator(".up", { hasText: "special-project.svg" }).locator("button", { hasText: "Mark outlier" }).click();
    await page.waitForSelector(".up.outlier");
    const hi2 = page.locator(".tok", { hasText: "color.highlight" });
    ok((await hi2.locator(".st").textContent()) === "proposed", "with the outlier out, the highlight is a clear proposal");
    await page.waitForSelector("#preview svg");
    ok(await page.locator("#preview svg").count() >= 3, "preview redraws the sample with the proposed style");
    ok((await page.innerHTML("#preview")).includes("#C8102E"), "preview uses the proposed highlight");
    await shot(page, "06-style-board");
    await hi2.locator("button", { hasText: "Confirm" }).click();
    await page.waitForSelector(".tok:has-text('color.highlight') .st.decided");
    ok(true, "highlight confirmed");
    const cat = page.locator(".tok", { hasText: "color.categorical" });
    await cat.locator("button", { hasText: "Confirm" }).click();
    await page.waitForSelector(".tok:has-text('color.categorical') .st.decided");
    ok((await page.textContent("table")).includes("decided"), "token table shows decided tokens");
    const tokens = await (await page.request.get(`${BASE}/api/tokens/export`)).json();
    ok(tokens.tokens.color.highlight.status === "decided" && tokens.tokens.color.highlight.value === "#C8102E" && tokens.tokens.color.highlight.evidence.length >= 3, "token file has the decided value and its evidence");
    ok(tokens.changelog.some((c) => c.token === "color.highlight"), "change logged in the token file");

    // A later graphic drifts from the decided highlight.
    await page.click('#ukind button[data-k="artifact"]');
    await page.setInputFiles("#ufiles", [path.join(FIX, "drift-chart.svg")]);
    await page.waitForFunction(() => document.querySelectorAll(".up").length === 7);

    // ---- Queue: missing tokens, feedback and drift; settle some.
    console.log("queue flow");
    await page.goto(`${BASE}/#/queue`);
    await page.waitForSelector(".q");
    const qtext = await page.textContent("main");
    ok(qtext.includes("Missing token") && qtext.includes("color.role.prove"), "queue lists the missing role colours");
    ok(qtext.includes("Feedback") && qtext.includes("clashes with our red"), "queue lists the sketch feedback");
    ok(qtext.includes("Drift") && qtext.includes("#FF7F00"), "queue lists the drift from the decided highlight");
    await shot(page, "07-queue");
    const q = page.locator(".q", { hasText: "color.role.prove" });
    await q.locator("input[name=value]").fill("#1B3A5C");
    await q.locator("button", { hasText: "Decide" }).click();
    await page.waitForFunction(() => !document.querySelector("main").textContent.includes("color.role.prove"));
    ok(true, "a missing token settled from the queue");
    await page.locator(".q", { hasText: "clashes" }).locator("button", { hasText: "Dismiss" }).click();
    await page.waitForFunction(() => !document.querySelector("main").textContent.includes("clashes with our red"));
    ok(true, "feedback dismissed");

    // ---- The storyboard redraws in the new style.
    await page.goto(sbUrl);
    await page.waitForSelector(".frame svg");
    const html = await page.innerHTML("#vars");
    ok(html.includes("#C8102E") && /background:\s*(#1B3A5C|rgb\(27, 58, 92\))/i.test(html), "storyboard redraws with the decided highlight and role colour");
    await shot(page, "08-restyled");

    ok(errors.length === 0, `no browser errors${errors.length ? ": " + errors.join(" | ") : ""}`);
    console.log(`\nall ${step} checks passed`);
  } catch (e) {
    console.error(e.message);
    await shot(page, "failure");
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
  }
})();
