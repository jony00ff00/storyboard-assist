// End-to-end test for developing a visual, on the build for the website or, with
// --claude, the one that opens inside Claude: check the facts, draft with a faked
// Claude that breaks some parts, lose the connection, reload and carry on, put the
// result in the storyboard, scroll it, export it, download the desk pack.
//
//   node webapp/tests/e2e_develop.js [--claude] [--shots dir]
//
// Needs network access to the Pyodide CDN (cdn.jsdelivr.net).
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const CLAUDE = process.argv.includes("--claude");
const at = process.argv.indexOf("--shots");
const SHOTS = at > 0 ? process.argv[at + 1] : null;
const PORT = (CLAUDE ? 8950 : 8900) + Math.floor(Math.random() * 40);
const BASE = `http://127.0.0.1:${PORT}/`;

let step = 0;
function ok(cond, msg) {
  step++;
  if (!cond) throw new Error(`step ${step} failed: ${msg}`);
  console.log(`  ok ${step} - ${msg}`);
}

// What Claude answers, by what the request asks for. window.break names the parts to spoil.
function fake() {
  window.breaks = {};
  window.asked = [];
  window.saved = [];
  window.answerFor = (text) => {
    const part = text.includes("missed: facts the article") ? "facts" : text.includes("Write the words on") ? "words" : text.includes("write a label of two") ? "steps" : text.includes("notes that go to the graphics desk") ? "desk" : text.includes("Propose changes to the text") ? "fit" : text.includes("asks for a change") ? "wish" : "routes";
    window.asked.push(part);
    const id = (label) => (new RegExp(`^(\\S+): ${label} = `, "m").exec(text) || [])[1];
    const words = { title: "Half the ships gone in a year", point: "The count grew, then halved.", caption: "Ships through the canal each year.", source: "Source: Suez Canal Authority", highlight: [id("2024")], notes: [{ fact: id("2024"), text: "Ships came under attack" }] };
    const good = {
      facts: { use: ["2020", "2021", "2022", "2023", "2024", "2025"].map(id), labels: [], missed: [] },
      words: { ...words, fits: { suits: true, why: "", better: "" } },
      steps: { steps: [{ n: 1, label: "The record years" }, { n: 2, label: "The fall" }, { n: 3, label: "Still falling" }] },
      desk: { desk: [{ target: "Line", must_stay: "Zero is on the axis.", open: "Its weight." }], questions: [], phone: "The same line, narrower." },
      fit: { changes: [{ p: 1, old: "In 2025 it slipped again, to 12,758.", new: "In 2025 it slipped again.", why: "The line shows the figure." }] },
      wish: { said: "The title now leads with the record.", ...words, title: "A record, then a collapse" },
      routes: { routes: [] },
    }[part];
    const how = window.breaks[part];
    if (how) delete window.breaks[part];
    return { how, text: how === "garbled" ? '{"title": "Half the' : JSON.stringify(how === "wrong" ? { something: "else" } : good) };
  };
  const sample = async () => { throw { code: "invalid_request" }; };
  sample.json = async (prompt) => {
    const { how, text } = window.answerFor(prompt);
    if (how === "limit") throw { code: "rate_limited" };
    try { return JSON.parse(text); } catch { throw { code: "invalid_json" }; }
  };
  const downloads = { save: async ({ filename, data }) => void window.saved.push({ filename, size: data.size }) };
  window.claude = { use: async (name) => ({ sample, downloads }[name] || null) };
}

(async () => {
  const site = fs.mkdtempSync(path.join(os.tmpdir(), "sbdev-"));
  execFileSync("python3", [path.join(ROOT, "scripts/build_site.py"), ...(CLAUDE ? ["--claude"] : []), site], { stdio: "inherit" });
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const srv = spawn("python3", ["-u", "-m", "http.server", String(PORT), "--bind", "127.0.0.1"], { cwd: site, stdio: ["ignore", "pipe", "ignore"] });
  await new Promise((res) => srv.stdout.on("data", (d) => String(d).includes("Serving") && res()));
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true, deviceScaleFactor: SHOTS ? 2 : 1 });
  const page = await ctx.newPage();
  page.setDefaultTimeout(20000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shot = async (name) => { if (SHOTS) { await page.waitForTimeout(900); await page.screenshot({ path: path.join(SHOTS, name + ".png") }); } };
  if (CLAUDE) await page.route((u) => !u.href.startsWith(BASE) && u.protocol.startsWith("http"), (r) => r.abort());
  else
    await page.route("https://api.anthropic.com/**", async (r) => {
      const body = r.request().postDataJSON();
      const { how, text } = await page.evaluate((t) => window.answerFor(t), `${body.system}\n${body.messages[0].content}`);
      const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
      if (how === "limit") return r.fulfill({ status: 401, headers, contentType: "application/json", body: '{"type":"error","error":{"type":"authentication_error","message":"x"}}' });
      const ev = (t, d) => `event: ${t}\ndata: ${JSON.stringify({ type: t, ...d })}\n\n`;
      return r.fulfill({ status: 200, headers: { ...headers, "content-type": "text/event-stream" }, body:
        ev("message_start", { message: { id: "m", type: "message", role: "assistant", model: body.model, content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 1, output_tokens: 1 } } }) +
        ev("content_block_start", { index: 0, content_block: { type: "text", text: "" } }) + ev("content_block_delta", { index: 0, delta: { type: "text_delta", text } }) + ev("content_block_stop", { index: 0 }) +
        ev("message_delta", { delta: { stop_reason: "end_turn", stop_sequence: null }, usage: { output_tokens: 5 } }) + ev("message_stop", {}) });
    });
  await page.addInitScript(fake);
  const frame = () => page.frameLocator("#dvpage");
  const state = (part) => page.locator(`.dvparts [data-part=${part}]`).getAttribute("class");
  const idle = () => page.waitForFunction(() => !document.querySelector(".dvparts .now, #dvstop"));
  try {
    await page.goto(BASE + "#/new");
    await page.waitForSelector("#text", { timeout: 120000 });
    await page.fill("#text", fs.readFileSync(path.join(ROOT, "examples/long-way-round.txt"), "utf8"));
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    await page.uncheck("#usemodel");
    await page.click("#make");
    await page.waitForSelector(".fig svg", { timeout: 60000 });
    const fig = page.locator('.fig[data-key="A:v:v2@2"]');
    await page.waitForTimeout(300);
    ok((await page.locator(".fig a:has-text('Develop this visual')").count()) >= 3 && (await page.locator("text=can’t be developed in detail yet").count()) === 1, "each suggestion has the button, or says that its kind is not ready");
    await fig.locator("a:has-text('Develop this visual')").click();
    await frame().locator(".scrolly").waitFor();
    const on = await page.locator(".fact.on").evaluateAll((els) => els.map((e) => [e.querySelector("[data-f=label]").value, e.querySelector("[data-f=value]").value].join(" ")));
    ok(on.join() === "2020 18830,2021 20694,2022 23851,2023 26434,2024 13213,2025 12758", "all six years are gathered from two paragraphs, without picking any");
    ok((await page.locator(".fact.on mark").count()) === 6, "each figure stands beside its sentence");
    ok((await frame().locator(".stage .wide .layer").count()) > 3, "a drawing is there before Claude is asked");
    ok(await frame().locator(".stage aside.ref").isVisible(), "references stand in a side column");
    await shot("1-facts");
    await page.locator(".fact.on [data-f=value]").nth(1).fill("20,000");
    await page.locator(".fact.on [data-f=value]").nth(1).press("Tab");
    await frame().locator("text=Figures you gave").waitFor({ state: "attached" });
    ok(true, "a corrected figure is drawn at once and noted for the desk");
    await page.click("#dvagain");
    await page.waitForFunction(() => document.querySelectorAll(".fact.on [data-f=value]")[1].value === "20694");

    if (!CLAUDE) await page.fill("#dvkey", "sk-ant-test");
    await page.evaluate(() => { window.breaks = { words: "garbled", steps: "wrong", desk: "limit" }; });
    await page.click("#dvgo");
    await page.waitForSelector(".dvparts [data-part=desk].failed");
    await idle();
    ok((await state("facts")) === "done" && (await state("words")) === "failed" && (await state("steps")) === "failed", "broken answers fail on their own and the other parts go on");
    ok((await frame().locator(".stage .wide .layer").count()) > 3 && (await page.locator("[data-try=words]").count()) === 1, "the drawing is still there, with a button to try the part again");
    ok(/cut short|could not be read/.test(await page.textContent("[data-part=words] .why")) && /key was not accepted|usage limit/.test(await page.textContent("[data-part=desk] .why")), "the reason is in plain words");
    await shot("2-failed");
    await page.click("[data-try=words]");
    await page.waitForSelector(".dvparts [data-part=words].done");
    ok((await frame().locator(".stage h3").first().textContent()) === "Half the ships gone in a year", "trying again fills in just that part");
    await page.evaluate(() => window.breaks.steps = undefined);
    await page.waitForTimeout(700);
    await page.reload();
    await page.waitForSelector("#dvpage", { timeout: 120000 });
    ok((await state("words")) === "done" && (await state("desk")) === "failed" && (await frame().locator(".stage h3").first().textContent()) === "Half the ships gone in a year", "after a reload the finished parts are still there");
    if (!CLAUDE) await page.fill("#dvkey", "sk-ant-test");
    for (const part of ["steps", "desk"]) { await page.click(`[data-try=${part}]`); await page.waitForSelector(`.dvparts [data-part=${part}].done`); }
    await page.fill("#dvwish", "Lead with the record");
    await page.click("#dvask");
    await page.waitForSelector("text=The title now leads with the record.");
    ok((await frame().locator(".stage h3").first().textContent()) === "A record, then a collapse", "the writer can ask for a change in words");
    ok((await page.locator("#dvfitgo").count()) === 0, "version A offers no text changes");
    await shot("3-drafted");

    if (CLAUDE) {
      await page.click("#dvpack");
      await page.waitForFunction(() => window.saved.length === 1);
      ok((await page.evaluate(() => window.saved[0])).filename.endsWith("-pack.zip"), "the desk pack is saved through Claude");
    } else {
      const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dvpack")]);
      const list = execFileSync("python3", ["-m", "zipfile", "-l", await dl.path()], { encoding: "utf8" });
      ok(["index.html", "step-3.svg", "passage.md", "refs/example-1"].every((n) => list.includes(n)), "the desk pack holds the page, the steps, the text and the references");
    }
    await page.click("#dvuse");
    await page.waitForSelector(".devscroll");
    ok((await page.locator("#vars").textContent()).split("In 2024 the count fell by half").length === 2, "in the storyboard the scroll stands in place of the paragraphs it reads out");
    const layers = () => page.locator(".devscroll .devart svg.wide .layer.on").count();
    const before = await layers();
    await page.locator(".devstep[data-step='3'] p").evaluate((p) => scrollTo({ top: scrollY + p.getBoundingClientRect().top - innerHeight * 0.6, behavior: "instant" }));
    await page.waitForFunction(() => document.querySelector(".devscroll").dataset.now === "3");
    ok((await layers()) > before, "scrolling the article brings the drawing on step by step");
    await shot("4-storyboard");
    await fig.locator("[data-devsk]:has-text('Rough sketch')").click();
    ok((await fig.locator(".sk svg").count()) === 1 && (await page.locator(".devscroll").count()) === 0, "the rough sketch is a click away");
    await fig.locator("[data-devsk]:has-text('Developed')").click();
    await page.click('.controls [data-mode="original"]');
    ok((await page.locator(".dev").count()) === 0, "My original shows the article alone");
    await page.click('.controls [data-mode="changes"]');

    await page.click('.controls [data-v="C"]');
    const c = page.locator('.fig[data-key="C:v:c1@1"]');
    await c.locator("a:has-text('Develop this visual')").click();
    await frame().locator(".still").waitFor();
    ok((await page.locator(".fact.on").count()) >= 8 && (await frame().locator(".still svg.wide [data-part='Cape of Good Hope']").count()) === 1, "the map holds the places of the whole article");
    await shot("5-map");
    await page.goto(page.url().replace(/#.*/, "") + (await page.evaluate(() => location.hash.replace(/C%3Av%3Ac1%401\/0/, "C%3Av%3Ac2%402/1"))));
    await frame().locator(".scrolly").waitFor();
    if (!CLAUDE) await page.fill("#dvkey", "sk-ant-test");
    await page.click("#dvfitgo");
    await page.waitForSelector(".fits li");
    ok((await page.locator(".fits del").count()) >= 1, "in C Claude proposes text changes when asked");
    await page.click("#dvuse");
    await page.waitForSelector(".devscroll");
    ok((await page.locator(".devscroll .del").count()) >= 1, "the change is marked in the storyboard");
    if (CLAUDE) {
      await page.click('.actions a:has-text("HTML")');
      await page.waitForFunction(() => window.saved.length === 2);
    } else {
      const [ex] = await Promise.all([page.waitForEvent("download"), page.click('.actions a:has-text("HTML")')]);
      const file = path.join(site, "export.html");
      await ex.saveAs(file);
      const p2 = await ctx.newPage();
      await p2.goto(BASE + "export.html");
      ok((await p2.locator(".devscroll").count()) === 2, "the export carries both developed scrolls");
      await p2.close();
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.click('.controls [data-v="A"]');
    await page.waitForSelector(".devscroll svg.phone");
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "nothing is wider than a phone");
    await page.locator(".devstep[data-step='2'] p").evaluate((p) => scrollTo({ top: scrollY + p.getBoundingClientRect().top - innerHeight * 0.75, behavior: "instant" }));
    await shot("6-phone");
    await fig.locator("a:has-text('Edit the developed visual')").click();
    await page.waitForSelector("#dvpage");
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "the detailed view fits a phone");
    await shot("7-phone-develop");
    ok(errors.length === 0, "no page errors" + (errors.length ? ": " + errors.join(" | ") : ""));
    console.log(`all ${step} checks passed`);
  } catch (e) {
    console.error(e.message, errors);
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "failure.png") });
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
  }
})();
