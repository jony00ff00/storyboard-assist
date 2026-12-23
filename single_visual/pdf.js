// Print a local HTML page to PDF: node pdf.js <page.html> <out.pdf>
const { chromium } = require("playwright");
const { pathToFileURL } = require("url");

(async () => {
  const [page, out] = process.argv.slice(2);
  const browser = await chromium.launch();
  const tab = await browser.newPage();
  await tab.goto(pathToFileURL(page).href);
  await tab.pdf({ path: out, preferCSSPageSize: true, printBackground: true });
  await browser.close();
})().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
