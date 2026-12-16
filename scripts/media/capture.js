// usage: node capture.js <plan.json> <outdir>
// Pass 2: capture each visual named in a plan (written from survey.js output).
//   still    : viewport screenshot with the page scrolled to y  -> <id>.jpg
//   scroll   : step from y0 to y1 in small steps, one JPEG per step -> <id>.mp4 (scroll-driven graphics)
//   live     : hold at y for secs in real time (video, animation, audio player; optional clicks,
//              optional stops: jump to each y and hold) -> <id>.mp4
//   interact : hold at y, sweep the mouse across an element and click its controls -> <id>.mp4
// live and interact clips are cut from the session's screen recording; scroll clips are built
// from stepped frames so scroll-scrubbed video and canvas graphics have time to draw.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { CHROME, VIEW, prepare } = require('./common');

const STEP = parseInt(process.env.STEP || '24');      // px per frame in scroll clips
const FPS = 20;                                         // playback rate of scroll clips
const ENC = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an'];

// "frame=<iframe selector>|<selector>" reaches into an iframe; otherwise a page selector.
function loc(page, s) {
  if (s.startsWith('frame=')) { const [f, inner] = s.slice(6).split('|'); return page.frameLocator(f).first().locator(inner).first(); }
  return page.locator(s).first();
}

// Remove fixed overlays (paywall bars, newsletter boxes) whose text matches.
async function hideOverlays(page, texts) {
  if (!texts || !texts.length) return;
  await page.evaluate(ts => {
    for (const el of document.querySelectorAll('body *')) {
      const cs = getComputedStyle(el);
      if ((cs.position === 'fixed' || cs.position === 'sticky') && ts.some(t => el.innerText && el.innerText.includes(t)) && el.innerText.length < 600) el.remove();
    }
  }, texts);
}

async function settle(page, ms) {
  await page.waitForTimeout(ms);
  // wait (briefly) for scroll-scrubbed videos to finish seeking
  for (let i = 0; i < 10; i++) {
    const busy = await page.evaluate(() => Array.from(document.querySelectorAll('video')).some(v => v.seeking));
    if (!busy) break;
    await page.waitForTimeout(60);
  }
}

(async () => {
  const [planFile, out] = process.argv.slice(2);
  const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
  const only = process.env.ONLY ? process.env.ONLY.split(',') : null;
  fs.mkdirSync(out, { recursive: true });
  const tmp = fs.mkdtempSync('/tmp/capture-');
  const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--autoplay-policy=no-user-gesture-required'] });
  const ctx = await browser.newContext({ viewport: VIEW, recordVideo: { dir: tmp, size: VIEW } });
  const page = await ctx.newPage();
  const t0 = Date.now();
  await page.goto(plan.url, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(e => console.log('GOTO', e.message));
  await prepare(page);
  // one pass down the page so lazy content loads (plan.noPrepass skips it, for pages whose
  // scroll story changes state when the reader reaches the end, e.g. ABC's tax-cuts piece)
  if (!plan.noPrepass) {
    const H = await page.evaluate(() => window.__H());
    for (let y = 0; y < H; y += 700) { await page.evaluate(v => window.__setY(v), y); await page.waitForTimeout(250); }
  }
  await hideOverlays(page, plan.hideText);
  const cuts = [];
  const results = [];
  for (const v of plan.visuals) {
    if (only && !only.includes(v.id)) continue;
    try {
      await hideOverlays(page, plan.hideText);
      if (v.mode === 'still') {
        await page.evaluate(y => window.__setY(y), v.y); await settle(page, 2500);
        const f = path.join(out, `${v.id}.jpg`);
        await page.screenshot({ path: f, type: 'jpeg', quality: 72 });
        results.push({ id: v.id, file: `${v.id}.jpg` });
      } else if (v.mode === 'scroll') {
        const fd = fs.mkdtempSync(path.join(tmp, v.id));
        await page.evaluate(y => window.__setY(y), v.y0); await settle(page, 1500);
        let k = 0;
        for (let y = v.y0; y <= v.y1; y += (v.step || STEP)) {
          await page.evaluate(yy => window.__setY(yy), y);
          await settle(page, v.wait || 90);
          await page.screenshot({ path: path.join(fd, `f${String(k++).padStart(5, '0')}.jpg`), type: 'jpeg', quality: 80 });
        }
        execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', path.join(fd, 'f%05d.jpg'), ...ENC, path.join(out, `${v.id}.mp4`)]);
        fs.rmSync(fd, { recursive: true });
        results.push({ id: v.id, file: `${v.id}.mp4`, frames: k });
      } else if (v.mode === 'live' || v.mode === 'interact') {
        await page.evaluate(y => window.__setY(y), v.y); await page.waitForTimeout(1500);
        const a = (Date.now() - t0) / 1000;
        for (const c of [].concat(v.click || [], v.clicks || [])) {
          try { await loc(page, c).click({ timeout: 4000 }); } catch (e) { console.log(v.id, 'click failed', c); }
          await page.waitForTimeout(v.gap || 1800);
        }
        for (const [tx, ty] of v.taps || []) { await page.mouse.click(tx, ty); await page.waitForTimeout(v.gap || 1800); }
        for (const [ax, ay, bx, by] of v.drags || []) {
          await page.mouse.move(ax, ay); await page.mouse.down();
          for (let i = 1; i <= 25; i++) { await page.mouse.move(ax + (bx - ax) * i / 25, ay + (by - ay) * i / 25); await page.waitForTimeout(30); }
          await page.mouse.up(); await page.waitForTimeout(v.gap || 1800);
        }
        if (v.mode === 'interact') {
          const box = v.el ? await page.locator(v.el).first().boundingBox().catch(() => null) : null;
          const b = box || { x: 100, y: 100, width: VIEW.width - 200, height: VIEW.height - 200 };
          const x0 = Math.max(b.x, 0), y0 = Math.max(b.y, 0), x1 = Math.min(b.x + b.width, VIEW.width), y1 = Math.min(b.y + b.height, VIEW.height);
          for (const fy of [0.35, 0.65]) for (let i = 0; i <= 20; i++) { await page.mouse.move(x0 + (x1 - x0) * (fy > 0.5 ? 1 - i / 20 : i / 20), y0 + (y1 - y0) * fy); await page.waitForTimeout(120); }
        }
        for (const sy of v.stops || []) { await page.evaluate(yy => window.__setY(yy), sy); await page.waitForTimeout((v.hold || 3) * 1000); }
        await page.waitForTimeout((v.secs || 4) * 1000);
        const b = (Date.now() - t0) / 1000;
        cuts.push({ id: v.id, a: a - 0.3, b });
        results.push({ id: v.id, file: `${v.id}.mp4` });
      }
      console.log(plan.url.slice(8, 40), v.id, v.mode, 'ok');
    } catch (e) { console.log(v.id, 'FAILED', e.message.split('\n')[0]); results.push({ id: v.id, error: e.message.split('\n')[0] }); }
  }
  await page.close();
  const rec = await page.video().path();
  await ctx.close(); await browser.close();
  for (const c of cuts) {
    execFileSync('ffmpeg', ['-v', 'error', '-y', '-ss', c.a.toFixed(2), '-to', c.b.toFixed(2), '-i', rec, ...ENC, path.join(out, `${c.id}.mp4`)]);
  }
  fs.rmSync(tmp, { recursive: true });
  const prev = fs.existsSync(path.join(out, 'capture.json')) ? JSON.parse(fs.readFileSync(path.join(out, 'capture.json'))) : { results: [] };
  const merged = prev.results.filter(r => !results.find(x => x.id === r.id)).concat(results).sort((p, q) => parseInt(p.id.slice(1)) - parseInt(q.id.slice(1)));
  fs.writeFileSync(path.join(out, 'capture.json'), JSON.stringify({ url: plan.url, captured: new Date().toISOString().slice(0, 10), results: merged }, null, 1));
})();
