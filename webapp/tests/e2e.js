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
    await page.waitForSelector("#setline button");
    const nParas = await page.locator("#paras .para").count();
    ok((await page.textContent("#setline")).includes("39 of 39 kinds of visual on, paragraph lock off") && (await page.locator("#paras").isHidden()), "new storyboard shows the settings: all kinds on, lock off, paragraphs hidden");
    await page.click("#gear");
    await page.waitForSelector("#vtypes input[data-t]");
    const nTypes = await page.locator("#vtypes input[data-t]").count();
    ok(nTypes === 39 && (await page.locator("#vtypes input[data-t]:checked").count()) === nTypes, "the gear opens settings listing all 39 kinds, all on");
    ok((await page.locator("#vtypes input[data-g]").count()) === 6, "each category has its own select-all tick");
    await page.click("#uselock");
    await page.click("#closesettings");
    ok(await page.locator("#paras").isVisible(), "turning the lock on shows the paragraphs to lock");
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
    await page.waitForSelector(".paper .fig");
    const sbUrl = page.url();
    const sid = sbUrl.match(/#\/sb\/(\w+)/)[1];
    ok(await page.locator(".controls [data-v]").count() === 3, "three versions offered");
    ok(await page.locator(".controls [data-mode]").count() === 3, "changes, proposed and original views");
    ok(await page.locator(".paper .ap").count() >= 9, "the article reads as one column of paragraphs");
    ok(await page.locator(".paper .fig svg").count() >= 3, "visuals sit inline with sketches");
    ok((await page.textContent(".counts")).includes("No changes to your text"), "A says it changes no text");
    ok(await page.locator(".paper .ins, .paper .del").count() === 0, "A has no added or cut text");
    ok((await page.textContent("body")).includes("On hand: portrait of Aminah"), "the asset on hand is matched to a visual");
    // Options: switching swaps the sketch.
    const fig1 = page.locator(".fig").first();
    ok((await fig1.locator(".chip").count()) >= 2, "a visual offers other kinds that fit");
    const before = await fig1.locator(".sk svg").innerHTML();
    await fig1.locator(".chip").nth(1).click();
    await page.waitForFunction(() => document.querySelector(".fig .chip.on") && [...document.querySelectorAll(".fig")][0].querySelectorAll(".chip")[1].classList.contains("on"));
    ok((await page.locator(".fig").first().locator(".sk svg").innerHTML()) !== before, "choosing another option redraws the sketch");
    // Wide window: examples sit beside the article and follow the reader.
    await page.waitForSelector(".side .ex");
    const sideFor = () => page.getAttribute(".side", "data-for");
    const figKey = (i) => page.locator(".fig").nth(i).getAttribute("data-key");
    ok((await sideFor()) === (await figKey(0)), "examples of the visual being read sit beside the article");
    ok(await page.evaluate(() => document.querySelector(".side").getBoundingClientRect().left >= document.querySelector(".paper").getBoundingClientRect().right), "they are to the right of the article");
    const nFigs = await page.locator(".fig").count();
    for (let i = 0; i < nFigs; i++) {
      await page.locator(".fig").nth(i).evaluate((e) => scrollTo(0, e.getBoundingClientRect().top + scrollY - innerHeight * 0.3));
      const key = await figKey(i);
      await page.waitForFunction((k) => document.querySelector(".side").dataset.for === k, key, { timeout: 5000 });
    }
    const level = () => page.evaluate(() => Math.abs(document.querySelector(".side .num").getBoundingClientRect().top - document.querySelector(".fig.current .num").getBoundingClientRect().top));
    ok((await level()) < 0.5, "the examples' number is on the same line as the visual's number");
    ok(nFigs > 1, "scrolling to each visual brings up its examples");
    await page.evaluate(() => scrollTo(0, 0));
    await page.locator(".fig").first().locator("[data-det]").click();
    ok((await page.locator(".figdet").count()) === 1 && (await page.locator(".figdet .ex").count()) === 0, "the details don't repeat the examples");
    await page.locator(".fig").first().locator("[data-det]").click();
    // The column can be hidden and shown; the choice is remembered.
    const paperX = () => page.evaluate(() => document.querySelector(".paper").getBoundingClientRect().left);
    const paperAt = await paperX();
    ok((await page.locator(".fig .sidetoggle").count()) === nFigs, "every suggested visual has the hide/show button");
    await page.click(".side .sidetoggle");
    ok((await page.locator(".side .ex").count()) === 0 && (await paperX()) === paperAt, "hiding the examples leaves the article where it is");
    ok((await page.textContent(".side .exmenu .sidetoggle")) === "Show examples", "a drop-down stays to the right of the article, with a button to expand it");
    // Level while the visual's title is on screen; once it scrolls off, the bar stays under the nav.
    await page.evaluate(() => scrollTo(0, 0));
    await page.waitForTimeout(100);
    ok(await page.evaluate(() => Math.abs(document.querySelector(".exmenu .num").getBoundingClientRect().top - document.querySelector(".fig.current .num").getBoundingClientRect().top)) < 0.5, "the folded drop-down's number is on that line too");
    await page.waitForFunction(() => !document.querySelector(".exfly"));
    ok((await page.locator(".side .exmenu .exthumb").count()) >= 1, "the pictures are folded into the drop-down");
    await page.locator(".exthumb").first().click();
    await page.waitForSelector(".lightbox");
    await page.keyboard.press("Escape");
    await page.waitForSelector(".lightbox", { state: "detached" });
    ok(true, "a folded picture still opens full size");
    await page.reload();
    await page.waitForSelector(".paper .fig");
    ok((await page.locator(".fig .sidetoggle").first().textContent()) === "Show examples" && (await page.locator(".side .ex").count()) === 0, "the choice survives a reload");
    const last = page.locator(".fig").last();
    await last.locator(".sidetoggle").click();
    await page.waitForSelector(".side .ex");
    ok((await sideFor()) === (await last.getAttribute("data-key")) && (await page.textContent(".side .sidetoggle")) === "Hide examples", "a visual's button brings back its own examples");
    await last.locator(".sidetoggle").click();
    ok((await page.locator(".side .ex").count()) === 0, "a visual's button hides them too");
    await last.locator(".sidetoggle").click();
    await page.waitForSelector(".side .ex");
    ok((await page.locator(".exthumb").count()) === 0, "the drop-down's thumbnails move back out when shown");
    await page.waitForFunction(() => !document.querySelector(".exfly"));
    // Narrow window: they stay under the figure.
    await page.setViewportSize({ width: 1100, height: 950 });
    await page.waitForSelector('.fig [data-det]:has-text("Why and examples")');
    ok((await page.locator(".ex").count()) === 0 && !(await page.locator(".side").isVisible()), "a narrow window has no side column");
    await page.locator(".fig").first().locator("[data-det]").click();
    await page.waitForSelector(".fig .exgrid .ex");
    ok((await page.locator(".fig .exgrid .ex").count()) >= 1, "why and examples opens the library examples under the figure");
    await page.setViewportSize({ width: 1400, height: 950 });
    await page.waitForSelector(".side .ex");
    // Examples open in a lightbox.
    await page.locator(".side .ex").first().click();
    await page.waitForSelector(".lightbox");
    ok((await page.textContent(".lightbox")).includes("Open the article"), "an example opens in a lightbox with its article link");
    if (MEDIA) ok((await page.locator(".lightbox img, .lightbox video").count()) === 1, "the lightbox shows the screenshot or clip");
    await page.keyboard.press("Escape");
    await page.waitForSelector(".lightbox", { state: "detached" });
    ok(true, "Esc closes the lightbox");
    await shot(page, "02-storyboard-A");

    // ---- Accept and reject suggestions; look at B and C; choose C.
    await page.locator('.fig [data-s="accepted"]').first().click();
    await page.waitForSelector(".fig.accepted");
    ok(await page.locator(".fig.accepted").count() === 1, "accepting a visual marks it");
    await page.locator('.fig [data-s="rejected"]').nth(1).click();
    await page.waitForSelector(".figrej select.why");
    ok(await page.locator(".figrej").count() === 1, "rejecting a visual folds it and asks why");
    await page.selectOption(".figrej select.why", "not needed here");
    await page.waitForFunction(() => document.querySelector(".figrej")?.textContent.includes("not needed here"));
    await page.click('[data-mode="proposed"]');
    ok(await page.locator(".figrej").count() === 0, "the proposed view leaves out a rejected visual");
    await page.click('[data-mode="changes"]');
    await page.click('.controls [data-v="B"]');
    await page.waitForSelector('.version[data-var="B"]');
    ok((await page.textContent(".counts")).match(/move|No changes/), "B says what it does to the text");
    await page.click('.controls [data-v="C"]');
    await page.waitForSelector('.version[data-var="C"] .fig.central');
    ok(await page.locator(".fig.central").count() === 1 && (await page.locator(".paper .mk").count()) >= 2, "C leads with one summary visual and marks the sections that flow from it");
    ok(await page.evaluate(() => { const ps = [...document.querySelectorAll(".paper > p.ap, .paper > figure.fig")]; const i = ps.findIndex((x) => x.matches(".fig.central")); return i > 0 && i <= 3; }), "the summary visual sits straight after the opening");
    ok(await page.locator(".leadcap .ins").count() === 1 && (await page.locator("p.ap .ins").count()) >= 2 && (await page.locator(".paper .del").count()) === 0, "C adds a summary line and signposts and cuts none of the writer's text");
    await shot(page, "03-storyboard-C");
    await page.click('[data-mode="original"]');
    ok(await page.locator(".step, .fig").count() === 0, "my original shows the text alone");
    await page.click('[data-mode="changes"]');
    await page.click("#choose");
    await page.waitForSelector(".chosen");
    ok((await page.textContent(".controls")).includes("chosen"), "C chosen as the plan");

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
    await reader.waitForSelector(".paper");
    ok((await reader.textContent(".atitle")) === "The last ferry to Pulau Kecil", "share link opens the storyboard");
    ok(await reader.locator("[data-dec]").count() === 0, "shared view is read only");
    ok((await reader.textContent(".controls")).includes("chosen") && (await reader.locator('.version[data-var="C"]').count()) === 1, "shared view opens on the chosen plan");
    await shot(reader, "04-shared");

    // ---- Exports.
    const j = await (await page.request.get(`${BASE}/api/storyboards/${sid}/export.json`)).json();
    ok(j.variations && j.decisions && j.decisions.choice.note === "C", "JSON export carries the storyboards and decisions");
    ok(Object.values(j.decisions).some((d) => d.state === "rejected"), "JSON export carries rejections");
    const h = await (await page.request.get(`${BASE}/api/storyboards/${sid}/export.html`)).text();
    ok(h.includes("<svg") && h.includes("C: lead with one summary visual"), "HTML export is a standalone strip");
    const cr = await page.request.get(`${BASE}/api/storyboards/${sid}/export.node-cms.json`);
    const cms = await cr.json();
    const rejected = Object.entries(j.decisions).filter(([k, d]) => d.state === "rejected" && /^[ABC]:v:/.test(k)).map(([k]) => k);
    const placed = cms.graph.nodes.filter((n) => n.type === "snippet").map((n) => n.config.params.suggestion);
    ok(cms.format === "node-cms-project" && cms.files.length === 1 && cms.library["sb-summary"] && cms.graph.nodes.filter((n) => n.type === "output").length === 3 && /node-cms\.json/.test(cr.headers()["content-disposition"]),
      "Node CMS export is a project with the article, the kit library and a page for A, B and C");
    ok(placed.length > 0 && rejected.every((k) => !placed.includes(k)), "Node CMS export leaves out rejected suggestions");
    // Read back what was built in Node CMS: one suggestion taken out there becomes a reject here.
    const out = cms.graph.nodes.find((n) => n.type === "snippet" && /^A:v:/.test(n.config.params.suggestion) && j.decisions[n.config.params.suggestion]?.state !== "rejected");
    cms.graph.nodes = cms.graph.nodes.filter((n) => n !== out);
    const built = path.join(os.tmpdir(), "sb-built.node-cms.json");
    fs.writeFileSync(built, JSON.stringify(cms));
    await page.goto(`${BASE}/#/sb/${sid}/A`);
    await page.waitForSelector("#cmsback");
    await page.setInputFiles("#cmsfile", built);
    await page.waitForSelector("#toast.show:has-text('From Node CMS')");
    const said = await page.textContent("#toast");
    ok(said.includes("1 taken out"), `reading back a Node CMS project says what was taken out (${said})`);
    await shot(page, "05-cms-read-back");
    const after = await (await page.request.get(`${BASE}/api/storyboards/${sid}`)).json();
    ok(after.decisions[out.config.params.suggestion].note === "Taken out in Node CMS", "a suggestion taken out in Node CMS is rejected in the storyboard");
    const pp = await ctx.newPage();
    await pp.addInitScript(() => (window.print = () => (window.__printed = true)));
    await pp.goto(`${BASE}/#/sb/${sid}/print`);
    await pp.waitForSelector('.version[data-var="C"]');
    await pp.waitForFunction(() => window.__printed === true);
    ok(await pp.locator(".version").count() === 3 && (await pp.locator(".ins, .del").count()) === 0, "print view stacks the proposed text of each version and opens the print dialog");
    await pp.emulateMedia({ media: "print" });
    const pdf = await pp.pdf({ format: "A4", landscape: true, printBackground: true });
    const pages = (pdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
    ok(pdf.length > 10000 && pages >= 2, `print view makes a ${pages}-page PDF`);
    if (SHOTS) fs.writeFileSync(path.join(SHOTS, "05-storyboard.pdf"), pdf);

    // ---- Editor: build the style from past graphics and a style guide.
    // Settings: switch off charts and the storyboards suggest none.
    await page.goto(`${BASE}/#/new`);
    await page.fill("#text", fs.readFileSync(path.join(ROOT, "examples", "sample-article.txt"), "utf8"));
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    await page.click("#opensettings");
    await page.click('#vtypes input[data-g="Charts"]');
    await page.waitForFunction(() => document.querySelector("#tcount").textContent.startsWith("30 of 39"));
    ok((await page.locator('#vtypes input[data-t="bar-chart"]:checked').count()) === 0, "the Charts tick clears every chart kind at once");
    await page.click('#vtypes input[data-t="bar-chart"]');
    await page.waitForFunction(() => document.querySelector('#vtypes input[data-g="Charts"]').indeterminate);
    ok(true, "a part-selected category shows a part-ticked box");
    await page.click('#vtypes input[data-t="bar-chart"]');
    await page.waitForFunction(() => document.querySelector("#tcount").textContent.startsWith("30 of 39"));
    await page.keyboard.press("Escape");
    ok(await page.locator("#settingsPanel").isHidden(), "Escape closes the settings");
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/);
    await page.waitForSelector(".paper");
    const kinds = await page.$$eval(".fig .fighead b", (els) => els.map((e) => e.textContent.toLowerCase()));
    ok(kinds.length > 0 && !kinds.some((k) => /chart|icon grid|scale ladder|strip plot/.test(k)), `no switched-off kinds suggested (${kinds.join(", ")})`);
    await page.goto(`${BASE}/#/new`);
    await page.goto(`${BASE}/#/new`);
    await page.fill("#text", "One paragraph about a ferry.");
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    ok((await page.textContent("#setline")).includes("30 of 39 kinds of visual on, paragraph lock on"), "settings are remembered in this browser");
    await page.goto(`${BASE}/#/feedback`);
    await page.click("#gear");
    await page.waitForSelector("#tall");
    ok(true, "the gear works on other pages too");
    await page.click("#tall");
    await page.waitForFunction(() => document.querySelector("#tcount").textContent.startsWith("39 of 39"));
    await page.click("#uselock");
    await page.click("#closesettings");
    // Delete from the list: two clicks, no pop-up.
    await page.goto(`${BASE}/#/`);
    await page.waitForSelector(".itemrow");
    const nList = await page.locator(".itemrow").count();
    await page.locator(".delsb").first().click();
    ok((await page.locator(".delsb").first().textContent()).includes("Click again"), "first click on Delete asks to confirm");
    await page.locator(".delsb").first().click();
    await page.waitForFunction((n) => document.querySelectorAll(".itemrow").length === n - 1, nList);
    ok(true, "second click deletes the storyboard from the list");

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
    await page.goto(sbUrl + "/A");
    await page.waitForSelector(".fig svg");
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
