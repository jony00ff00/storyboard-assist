// Capture a reference article for the library (plan: "How reference articles
// get into the library", steps 1 and 2).
//
//   node webapp/capture.js <url> <out-dir>
//
// Opens the page in headless Chromium, scrolls in half-screen steps with a
// pause (CAPTURE_PAUSE ms, default 2000) so scroll-driven graphics run, and
// saves: text.txt (the page text), page.html, shots/sNNN.jpg (one per step),
// visuals.json (every image, video, canvas, SVG, iframe and audio element
// with its position, caption and nearby text) and crops/vN.jpg (each visual
// cropped from the page). Same method as article-reads/read.js.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

(async () => {
  const [url, out] = process.argv.slice(2);
  if (!url || !out) {
    console.error("usage: node capture.js <url> <out-dir>");
    process.exit(2);
  }
  const pause = parseInt(process.env.CAPTURE_PAUSE || "2000", 10);
  const maxShots = parseInt(process.env.CAPTURE_MAX_SHOTS || "80", 10);
  fs.mkdirSync(path.join(out, "shots"), { recursive: true });
  fs.mkdirSync(path.join(out, "crops"), { recursive: true });
  const launch = process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {};
  const browser = await chromium.launch(launch);
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const result = { url, status: null, error: null };
  try {
    const resp = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 90000 });
    result.status = resp && resp.status();
  } catch (e) {
    result.error = e.message.split("\n")[0];
  }
  if (result.status && result.status >= 400) {
    result.error = `The site answered ${result.status}${result.status === 403 ? " (it blocks automated browsers; upload a PDF, screenshots or the text instead)" : ""}.`;
  }
  await page.waitForTimeout(Math.min(4000, pause * 2));
  // Remove consent overlays that lock scrolling; find the element that scrolls.
  await page.evaluate(() => {
    document.querySelectorAll('[id^="sp_message_container"], #onetrust-consent-sdk, .fc-consent-root').forEach((e) => e.remove());
    // Only unlock a page a consent overlay left locked, and use "visible":
    // any other overflow value on html/body breaks position:sticky graphics.
    for (const el of [document.documentElement, document.body]) if (el && getComputedStyle(el).overflowY === "hidden") el.style.setProperty("overflow", "visible", "important");
    let best = document.scrollingElement, bh = best.scrollHeight;
    if (bh <= innerHeight + 50) {
      for (const el of document.querySelectorAll("*")) {
        const cs = getComputedStyle(el);
        if (/(auto|scroll)/.test(cs.overflowY) && el.scrollHeight > bh && el.clientHeight > 300) { best = el; bh = el.scrollHeight; }
      }
    }
    window.__sc = best;
  });
  let i = 0, last = -1;
  while (i < maxShots && !result.error) {
    await page.screenshot({ path: path.join(out, "shots", `s${String(i).padStart(3, "0")}.jpg`), type: "jpeg", quality: 55 });
    i++;
    await page.evaluate(() => { const e = window.__sc; if (e === document.scrollingElement) window.scrollBy(0, innerHeight / 2); else e.scrollTop += innerHeight / 2; });
    await page.waitForTimeout(pause);
    const y = await page.evaluate(() => { const e = window.__sc; return (e === document.scrollingElement ? scrollY : e.scrollTop) + innerHeight; });
    const h = await page.evaluate(() => window.__sc.scrollHeight);
    if (y >= h - 5 && y === last) break;
    last = y;
  }
  result.shots = i;
  fs.writeFileSync(path.join(out, "page.html"), await page.content());
  const text = await page.evaluate(() => (document.body ? document.body.innerText : ""));
  fs.writeFileSync(path.join(out, "text.txt"), text);
  result.title = await page.title();

  // Find the visuals and where they sit.
  await page.evaluate(() => { const e = window.__sc; if (e === document.scrollingElement) scrollTo(0, 0); else e.scrollTop = 0; });
  const found = await page.evaluate(() => {
    const H = Math.max(document.documentElement.scrollHeight, (window.__sc || document.documentElement).scrollHeight, 1);
    const sel = "img, video, canvas, svg, iframe, audio, picture";
    const out = [];
    const seen = new Set();
    for (const el of document.querySelectorAll(sel)) {
      if (el.closest("nav, header, footer, aside, [role=navigation], [aria-hidden=true]")) continue;
      if (el.tagName === "svg" && el.closest("svg") !== el) continue; // nested svg
      if (el.tagName === "IMG" && el.closest("picture") && el.closest("picture") !== el) continue;
      const r = el.getBoundingClientRect();
      const audio = el.tagName === "AUDIO";
      if (!audio && (r.width < 120 || r.height < 80)) continue; // icons and logos
      const top = r.top + (window.__sc === document.scrollingElement ? scrollY : window.__sc.scrollTop);
      const key = Math.round(top / 40) + ":" + Math.round(r.left / 40);
      if (seen.has(key)) continue;
      seen.add(key);
      const fig = el.closest("figure");
      const cap = fig?.querySelector("figcaption")?.innerText || el.getAttribute("aria-label") || el.getAttribute("title") || "";
      // Nearest paragraph before and after, for the anchor sentence.
      const ps = [...document.querySelectorAll("p")];
      let before = "", after = "";
      for (const p of ps) {
        const pr = p.getBoundingClientRect();
        const pt = pr.top + (window.__sc === document.scrollingElement ? scrollY : window.__sc.scrollTop);
        if (pt < top && p.innerText.split(" ").length > 6) before = p.innerText;
        if (pt > top && !after && p.innerText.split(" ").length > 6) after = p.innerText;
      }
      el.setAttribute("data-sb-visual", String(out.length + 1));
      out.push({
        n: out.length + 1,
        tag: el.tagName.toLowerCase(),
        src: (el.currentSrc || el.src || el.getAttribute("data-src") || "").slice(0, 300),
        alt: (el.getAttribute("alt") || "").slice(0, 300),
        label: (el.getAttribute("aria-label") || el.getAttribute("title") || el.querySelector?.("title")?.textContent || "").slice(0, 300),
        caption: cap.trim().slice(0, 400),
        position_pct: Math.round((1000 * top) / H) / 10,
        width: Math.round(r.width),
        height: Math.round(r.height),
        before: before.slice(0, 400),
        after: after.slice(0, 400),
        sticky: getComputedStyle(el.closest("[class]") || el).position === "sticky",
      });
    }
    return out.slice(0, 60);
  });
  for (const v of found) {
    try {
      const loc = page.locator(`[data-sb-visual="${v.n}"]`);
      await loc.scrollIntoViewIfNeeded({ timeout: 3000 });
      await page.waitForTimeout(Math.min(pause, 600));
      await loc.screenshot({ path: path.join(out, "crops", `v${v.n}.jpg`), type: "jpeg", quality: 70, timeout: 5000 });
      v.crop = `crops/v${v.n}.jpg`;
    } catch (_) {
      v.crop = null;
    }
  }
  result.visuals = found.length;
  fs.writeFileSync(path.join(out, "visuals.json"), JSON.stringify(found, null, 1));
  fs.writeFileSync(path.join(out, "capture.json"), JSON.stringify(result, null, 1));
  console.log(JSON.stringify(result));
  await browser.close();
})();
