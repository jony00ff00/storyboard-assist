// Open storyboard-made Node CMS projects in the real Node CMS app (a production build of CMS-test) in headless
// Chromium, and check they load with every node, no problems and the expected figures in the preview.
//
//   node webapp/tests/e2e_cms.js <cms dist folder> <project.node-cms.json> [...] [--shots dir]
//
// Build the CMS first: (cd CMS-test && npm ci && npx vite build). For each Output, it clicks the node and counts
// the kit's figures and lines (`[data-sb-suggestion]`) in the preview: one per Snippet node in that Output's row
// (node ids share the row's prefix, e.g. a-add-3 and a-output).
const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const args = process.argv.slice(2);
const shotsAt = args.indexOf("--shots");
const shots = shotsAt >= 0 ? args.splice(shotsAt, 2)[1] : null;
const [dist, ...projects] = args;
if (!dist || !projects.length) {
  console.error("usage: node e2e_cms.js <cms dist> <project.json> [...] [--shots dir]");
  process.exit(2);
}
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".json": "application/json", ".wasm": "application/wasm" };
const server = http.createServer((req, res) => {
  const rel = decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html";
  const file = path.join(dist, rel);
  if (!file.startsWith(path.resolve(dist)) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    res.writeHead(404).end();
    return;
  }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});

let n = 0;
let failed = 0;
const ok = (cond, msg) => {
  n += 1;
  if (cond) console.log(`  ok ${n} - ${msg}`);
  else {
    failed += 1;
    console.log(`  not ok ${n} - ${msg}`);
  }
};

(async () => {
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  try {
    for (const file of projects) {
      const proj = JSON.parse(fs.readFileSync(file, "utf8"));
      const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
      page.on("dialog", (d) => d.accept());
      await page.goto(base);
      await page.getByLabel("Project file").setInputFiles(file);
      await page.getByText("Project opened.").waitFor({ timeout: 15000 });
      const name = path.basename(file);
      const nodes = page.locator(".react-flow__node:not([data-id^='note:'])");
      await page.waitForTimeout(500);
      ok((await nodes.count()) === proj.graph.nodes.length, `${name}: all ${proj.graph.nodes.length} nodes are on the canvas`);
      ok((await page.locator(".react-flow__node.has-problems").count()) === 0, `${name}: no node has problems`);
      for (const out of proj.graph.nodes.filter((x) => x.type === "output")) {
        const prefix = out.id.slice(0, out.id.length - "output".length);
        const want = proj.graph.nodes.filter((x) => x.type === "snippet" && x.id.startsWith(prefix)).length;
        await page.locator(`.react-flow__node[data-id="${out.id}"]`).click();
        const frame = page.frameLocator('iframe[title="Output preview"]');
        const figs = frame.locator("[data-sb-suggestion]");
        let got = -1;
        for (let t = 0; t < 30 && got !== want; t++) {
          await page.waitForTimeout(250);
          got = await figs.count();
        }
        ok(got === want, `${name}, ${out.name}: preview shows its ${want} storyboard figures and lines (got ${got})`);
        if (shots) {
          fs.mkdirSync(shots, { recursive: true });
          await page.screenshot({ path: path.join(shots, `${name.replace(/\.node-cms\.json$/, "")}-${out.id}.png`) });
        }
      }
      ok(errors.length === 0, `${name}: no browser errors${errors.length ? ": " + errors.slice(0, 3).join(" | ") : ""}`);
      await page.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log(failed ? `${failed} of ${n} checks failed` : `all ${n} checks passed`);
  process.exit(failed ? 1 : 0);
})();
