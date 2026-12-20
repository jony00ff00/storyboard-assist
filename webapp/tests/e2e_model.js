// End-to-end test of the optional Claude pass (stage 6), with the Anthropic
// API faked in the browser, so it needs no key and costs nothing.
//
//   node webapp/tests/e2e_model.js
//
// Checks: the key field and "remember" setting, the request the browser sends
// (model, adaptive thinking, effort, JSON schema, server-side fallbacks, the
// browser header), that the hints change the storyboard (story type and a
// Claude-suggested visual), and that a refusal or a bad key falls back to the
// rules with a note.
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const PORT = 8900 + Math.floor(Math.random() * 100);
const BASE = `http://127.0.0.1:${PORT}`;
const shotsArg = process.argv.indexOf("--shots");
const SHOTS = shotsArg > 0 ? process.argv[shotsArg + 1] : null;
const ARTICLE = fs.readFileSync(path.join(ROOT, "examples", "sample-article.txt"), "utf8");

let step = 0;
function ok(cond, msg) {
  step++;
  if (!cond) throw new Error(`step ${step} failed: ${msg}`);
  console.log(`  ok ${step} - ${msg}`);
}

function sse(json, stopReason = "end_turn") {
  const ev = (type, data) => `event: ${type}\ndata: ${JSON.stringify(Object.assign({ type }, data))}\n\n`;
  const text = JSON.stringify(json);
  return (
    ev("message_start", { message: { id: "msg_test", type: "message", role: "assistant", model: "claude-opus-5-5", content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 10, output_tokens: 1 } } }) +
    (stopReason === "refusal" ? "" :
      ev("content_block_start", { index: 0, content_block: { type: "text", text: "" } }) +
      ev("content_block_delta", { index: 0, delta: { type: "text_delta", text: text.slice(0, 20) } }) +
      ev("content_block_delta", { index: 0, delta: { type: "text_delta", text: text.slice(20) } }) +
      ev("content_block_stop", { index: 0 })) +
    ev("message_delta", { delta: { stop_reason: stopReason, stop_sequence: null }, usage: { output_tokens: 50 } }) +
    ev("message_stop", {})
  );
}

(async () => {
  const data = fs.mkdtempSync(path.join(os.tmpdir(), "sbmodel-"));
  const srv = spawn("python3", ["-m", "webapp", "--port", String(PORT), "--data", data, "--quiet"], { cwd: ROOT, stdio: ["ignore", "pipe", "inherit"] });
  await new Promise((res, rej) => {
    srv.stdout.on("data", (d) => String(d).includes("storyboard-assist on") && res());
    setTimeout(() => rej(new Error("server did not start")), 15000);
  });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 950 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  let mode = "ok";
  const sent = [];
  const HINTS = {
    story_type: "character-place-feature",
    visuals: [
      { paragraph: 8, role: "explain", type: "map", why: "Shows the crossing from the jetty to the mainland." },
      { paragraph: 4, role: "prove", type: "bar-chart", why: "Compares the fares across the years named." },
    ],
  };
  await page.route("https://api.anthropic.com/**", async (route) => {
    const req = route.request();
    sent.push({ url: req.url(), headers: req.headers(), body: JSON.parse(req.postData() || "{}") });
    if (mode === "badkey") return route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ type: "error", error: { type: "authentication_error", message: "invalid x-api-key" } }) });
    const wording = (sent[sent.length - 1].body.system || "").startsWith("You edit drafts");
    const answer = wording ? { summary: "CLAUDE SUMMARY LINE", signposts: [{ marker: 1, text: "CLAUDE SIGNPOST ONE" }], bridges: [] } : HINTS;
    return route.fulfill({ status: 200, headers: { "content-type": "text/event-stream", "access-control-allow-origin": "*" }, body: sse(answer, mode === "refusal" ? "refusal" : "end_turn") });
  });

  async function make(key, opts = {}) {
    await page.goto(`${BASE}/#/new`);
    await page.fill("#text", ARTICLE);
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    if (key !== undefined) await page.fill("#apikey", key);
    if (opts.keep !== undefined) await page.setChecked("#keepkey", opts.keep);
    if (opts.use !== undefined) await page.setChecked("#usemodel", opts.use);
    if (SHOTS && opts.shot) {
      fs.mkdirSync(SHOTS, { recursive: true });
      await page.locator("#apikey").scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(SHOTS, "key-field.png") });
    }
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/);
    await page.waitForSelector(".paper .fig");
  }

  try {
    console.log("no key: rules only");
    await make();
    ok(sent.length === 0, "without a key nothing is sent to Anthropic");
    ok(!(await page.textContent("body")).includes("chosen by Claude"), "story type comes from the rules");

    console.log("with a key");
    await make("sk-ant-test-key", { keep: true, shot: true });
    ok(sent.length === 2, "two requests: hints before the engine, wording after");
    ok(sent[1].body.messages[0].content.includes("SIGNPOSTS"), "the wording call sends C's drafted summary line and signposts");
    const r = sent[0];
    ok(r.url.startsWith("https://api.anthropic.com/v1/messages"), "goes straight to api.anthropic.com");
    ok(r.headers["x-api-key"] === "sk-ant-test-key" || r.headers.authorization === "Bearer sk-ant-test-key", "uses the writer's key");
    ok(r.headers["anthropic-dangerous-direct-browser-access"] === "true", "browser access header set by the SDK");
    ok((r.headers["anthropic-beta"] || "").includes("server-side-fallback-2026-07-01"), "fallback beta header");
    ok(r.body.model === "claude-opus-5-5", "model claude-opus-5-5");
    ok(r.body.thinking && r.body.thinking.type === "adaptive", "adaptive thinking");
    ok(r.body.output_config.effort === "medium" && r.body.output_config.format.type === "json_schema", "effort set and JSON schema output");
    ok(r.body.fallbacks === "default", "server-side fallbacks on");
    ok(r.body.stream === true, "streamed");
    ok(r.body.messages[0].content.includes("[8] "), "paragraphs numbered as the app numbers them");
    const body = await page.textContent("body");
    ok(body.includes("chosen by Claude"), "story type from Claude shown, with the rules' pick");
    ok(await page.locator(".fig .pill.claude").count() >= 1, "Claude-suggested visual marked");
    await page.locator("figure.fig:has(.pill.claude) [data-det]").first().click();
    ok((await page.textContent("body")).includes("Claude suggested it."), "Claude's reason shown in the visual's details");
    if (SHOTS) {
      await page.locator("figure.fig:has(.pill.claude)").first().screenshot({ path: path.join(SHOTS, "claude-visual.png") });
      await page.locator("text=chosen by Claude").first().scrollIntoViewIfNeeded();
    }
    ok(await page.evaluate(() => localStorage.getItem("sb.anthropicKey")) === "sk-ant-test-key", "key remembered in this browser when asked");
    await page.click('.controls [data-v="C"]');
    await page.waitForSelector(".leadcap");
    const paper = await page.textContent(".paper");
    ok(paper.includes("CLAUDE SUMMARY LINE") && paper.includes("CLAUDE SIGNPOST ONE"), "C shows Claude's rewritten summary line and signpost, marked as Claude's wording");

    console.log("remembered key, refusal");
    mode = "refusal";
    await page.goto(`${BASE}/#/new`);
    await page.fill("#text", ARTICLE);
    await page.click("#parse");
    await page.waitForSelector("#setline button");
    ok((await page.inputValue("#apikey")) === "sk-ant-test-key" && (await page.isChecked("#usemodel")), "remembered key fills in and turns the pass on");
    await page.click("#make");
    await page.waitForURL(/#\/sb\/\w+/);
    await page.waitForSelector(".paper .fig");
    ok((await page.textContent("#toast")).includes("Claude declined"), "a refusal falls back to the rules, with a note");
    ok(!(await page.textContent("body")).includes("chosen by Claude"), "refused run has no Claude story type");

    console.log("bad key, forget");
    mode = "badkey";
    await make("sk-ant-wrong", { keep: false });
    ok((await page.textContent("#toast")).includes("not accepted"), "a rejected key falls back with a note");
    ok(await page.evaluate(() => localStorage.getItem("sb.anthropicKey")) === null, "key not kept when 'remember' is off");

    ok(errors.length === 0, `no page errors (${errors.join("; ")})`);
    console.log(`all ${step} checks passed`);
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  } finally {
    await browser.close();
    srv.kill();
  }
})();
