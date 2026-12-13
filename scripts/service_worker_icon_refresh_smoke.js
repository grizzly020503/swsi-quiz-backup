// App icons keep their file names when the artwork changes. The service worker
// must not pin an old icon forever: online it serves the new file, offline it
// still serves the last cached copy.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const ICONS = ['apple-touch-icon.png', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/favicon-32.png', 'og-image.jpg'];

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'swsi-icon-'));
  fs.mkdirSync(path.join(dir, 'icons'));
  fs.mkdirSync(path.join(dir, 'auto'));
  fs.writeFileSync(path.join(dir, 'index.html'), '<!doctype html><title>t</title><script>navigator.serviceWorker.register("sw.js")</script>');
  for (const f of ['monthly_patch.js', 'essay_guides.js', 'manifest.json']) fs.writeFileSync(path.join(dir, f), '{}');
  for (const f of ['questions_auto.json', 'essays_auto.json', 'sync_state.json']) fs.writeFileSync(path.join(dir, 'auto', f), '{}');
  fs.copyFileSync(path.join(ROOT, 'cdn', 'sw.js'), path.join(dir, 'sw.js'));
  const write = tag => ICONS.forEach(f => fs.writeFileSync(path.join(dir, f), tag));
  write('OLD-ICON');

  const server = http.createServer((req, res) => {
    let p = decodeURIComponent(req.url.split('?')[0]);
    if (p.endsWith('/')) p += 'index.html';
    const f = path.join(dir, p);
    if (!f.startsWith(dir) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': p.endsWith('.js') ? 'text/javascript' : p.endsWith('.html') ? 'text/html' : 'application/octet-stream' });
    fs.createReadStream(f).pipe(res);
  }).listen(0);
  const base = 'http://127.0.0.1:' + server.address().port + '/';

  const browser = await chromium.launch();
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.goto(base);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  const read = () => page.evaluate(async files => {
    const out = {};
    for (const f of files) out[f] = await fetch(f).then(r => r.text()).catch(e => 'ERR ' + e.message);
    return out;
  }, ICONS);
  assert(await page.evaluate(() => !!navigator.serviceWorker.controller), 'page must be controlled by the SW');
  const first = await read();
  ICONS.forEach(f => assert.strictEqual(first[f], 'OLD-ICON', f));

  write('NEW-ICON'); // artwork replaced, sw.js unchanged
  await page.reload();
  const online = await read();
  ICONS.forEach(f => assert.strictEqual(online[f], 'NEW-ICON', 'online must get the new ' + f));

  await ctx.setOffline(true);
  const offline = await read();
  ICONS.forEach(f => assert.strictEqual(offline[f], 'NEW-ICON', 'offline must serve the last cached ' + f));

  await browser.close();
  server.close();
  console.log('SERVICE WORKER ICON REFRESH SMOKE OK');
})().catch(err => { console.error(err); process.exit(1); });
