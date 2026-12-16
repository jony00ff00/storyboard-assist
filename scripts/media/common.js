// Shared page setup for the media capture scripts (headless Chrome via Playwright).
const CHROME = process.env.CHROME || '/usr/bin/google-chrome';
const VIEW = { width: 1280, height: 800 };

// Remove consent overlays that lock scrolling, click obvious "accept" buttons,
// and pick the element that actually scrolls (some pages scroll an inner element).
async function prepare(page) {
  await page.waitForTimeout(5000);
  // Some pages have frames that never answer; give each frame a few seconds at most.
  const withTimeout = (pr, ms) => Promise.race([pr, new Promise(r => setTimeout(r, ms))]);
  for (const frame of page.frames()) {
    await withTimeout((async () => {
      try {
        const btn = frame.locator('button, a[role=button]').filter({ hasText: /^\s*(accept( all)?|i agree|agree|allow all|ok|got it|yes, i.?m happy)\s*$/i }).first();
        if (await btn.count()) await btn.click({ timeout: 2000 });
      } catch (e) {}
    })(), 4000);
  }
  await page.waitForTimeout(1000);
  await page.evaluate(() => {
    document.querySelectorAll('[id^="sp_message_container"], #onetrust-consent-sdk, .fc-consent-root, #didomi-host').forEach(e => e.remove());
    // Unlock scrolling only where an overlay locked it: forcing overflow on html/body
    // would turn body into a scroll container and break position: sticky graphics.
    for (const el of [document.documentElement, document.body]) {
      el.classList.remove('sp-message-open');
      if (getComputedStyle(el).overflowY === 'hidden') el.style.setProperty('overflow', 'visible', 'important');
    }
    let best = document.scrollingElement, bh = best.scrollHeight;
    if (bh <= innerHeight + 50) {
      for (const el of document.querySelectorAll('*')) {
        const cs = getComputedStyle(el);
        if (/(auto|scroll)/.test(cs.overflowY) && el.scrollHeight > bh && el.clientHeight > 300) { best = el; bh = el.scrollHeight; }
      }
    }
    window.__sc = best;
    window.__getY = () => best === document.scrollingElement ? window.scrollY : best.scrollTop;
    window.__setY = y => { if (best === document.scrollingElement) window.scrollTo(0, y); else best.scrollTop = y; };
    window.__H = () => best.scrollHeight;
  });
}

module.exports = { CHROME, VIEW, prepare };
