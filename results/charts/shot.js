// Screenshot an HTML chart page to PNG: node shot.js in.html out.png
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const [inp, out] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({ deviceScaleFactor: 2, viewport: { width: 1400, height: 800 } });
  await p.goto('file://' + path.resolve(inp));
  await p.locator('body').screenshot({ path: out });
  await b.close();
})();
