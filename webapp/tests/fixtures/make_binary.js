// Makes the PNG and PDF fixtures from the SVG/HTML ones with headless Chromium.
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 400, height: 260 } });
  await p.goto('file://' + path.resolve(__dirname, 'house-chart-1.svg'));
  await p.screenshot({ path: path.resolve(__dirname, 'house-chart-1.png') });
  await p.goto('file://' + path.resolve(__dirname, 'style-guide.html'));
  await p.pdf({ path: path.resolve(__dirname, 'style-guide.pdf'), format: 'A4', printBackground: true });
  await b.close();
})();
