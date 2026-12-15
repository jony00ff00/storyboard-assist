// usage: node survey.js <id> <url> <outdir>
// Pass 1: scroll the whole page (to trigger lazy loading), take a labelled viewport
// screenshot every 800 px, then map every media element and text block to its page position.
// The output (survey.json + shots/y<pos>.jpg) is used to write the capture plan for capture.js.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { CHROME, VIEW, prepare } = require('./common');
(async () => {
  const [id, url, out] = process.argv.slice(2);
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ executablePath: CHROME, headless: true });
  const ctx = await browser.newContext({ viewport: VIEW });
  fs.mkdirSync(path.join(out, 'shots'), { recursive: true });
  const page = await ctx.newPage();
  const t0 = Date.now();
  try { await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 }); } catch (e) { console.log('GOTO', e.message); }
  await prepare(page);
  const log = [];
  const maxShots = parseInt(process.env.MAXSHOTS || '120');
  let lastY = -1, n = 0;
  for (let y = 0; n < maxShots; y += 400) {
    await page.evaluate(v => window.__setY(v), y);
    await page.waitForTimeout(700);
    const cy = await page.evaluate(() => window.__getY());
    if (y % 800 === 0) { await page.screenshot({ path: path.join(out, 'shots', `y${String(Math.round(cy)).padStart(6, '0')}.jpg`), type: 'jpeg', quality: 40 }); n++; }
    log.push([Date.now() - t0, Math.round(cy)]);
    if (cy === lastY) break;
    lastY = cy;
  }
  const map = await page.evaluate(() => {
    const sc = window.__sc, base = window.__getY();
    const abs = r => ({ y: Math.round(r.top + base), h: Math.round(r.height), x: Math.round(r.left), w: Math.round(r.width) });
    const media = [];
    const sel = 'figure, svg, canvas, video, img, iframe, picture, audio, [class*=sticky], [class*=scrolly], [class*=graphic], [class*=chart], [class*=map]';
    document.querySelectorAll(sel).forEach((el, i) => {
      const r = Element.prototype.getBoundingClientRect.call(el);
      if (!r || r.width < 180 || r.height < 120) { if (el.tagName !== 'AUDIO') return; }
      if (el.closest('header, nav, footer')) return;
      let stickyParent = null;
      for (let p = el; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).position === 'sticky') { stickyParent = p.parentElement; break; }
      const cap = (el.closest('figure') && el.closest('figure').querySelector('figcaption')) ? el.closest('figure').querySelector('figcaption').innerText : '';
      el.setAttribute('data-cap-idx', media.length);
      media.push({ idx: media.length, tag: el.tagName.toLowerCase(), cls: (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className || '').toString().slice(0, 60),
        ...abs(r), sticky: stickyParent ? abs(stickyParent.getBoundingClientRect()) : null,
        alt: (el.getAttribute('alt') || el.getAttribute('aria-label') || '').slice(0, 80), src: (el.currentSrc || el.src || '').toString().slice(-60), cap: cap.slice(0, 100) });
    });
    const text = [];
    document.querySelectorAll('h1,h2,h3,h4,p,figcaption,blockquote,li,button,label').forEach(el => {
      const t = el.innerText.trim(); if (!t || t.length < 3) return;
      const r = el.getBoundingClientRect(); if (r.height === 0) return;
      text.push({ y: Math.round(r.top + base), tag: el.tagName.toLowerCase(), t: t.replace(/\s+/g, ' ').slice(0, 90) });
    });
    return { height: window.__H(), media, text, fullText: document.body.innerText };
  });
  map.log = log; map.url = url; map.finalUrl = page.url();
  await browser.close();
  fs.writeFileSync(path.join(out, 'survey.json'), JSON.stringify(map));
  fs.writeFileSync(path.join(out, 'text.txt'), map.fullText || '');
  console.log(id, 'height', map.height, 'media', map.media.length, 'shots', n);
})();
