// Report submission must only claim success when the server confirms a stored
// report (ok:true + positive report_no). Portal pages, network loss and
// server errors must keep the form open with a retry message.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const SHARDS = path.resolve(process.cwd(), 'cdn/question-shards');

const base = process.argv[2] || 'http://127.0.0.1:4173';
const FEEDBACK_URL = 'https://yumjtrdctaxyczpspuyo.supabase.co/functions/v1/swsi-feedback';

const CASES = [
  { name: 'captive-portal-200-html', reply: r => r.fulfill({ status: 200, contentType: 'text/html', body: '<html>Wi-Fi login</html>' }), expect: /沒有確認收到/ },
  { name: 'ok-without-report-no', reply: r => r.fulfill({ status: 201, contentType: 'application/json', body: '{"ok":true}' }), expect: /沒有確認收到/ },
  { name: 'network-down', reply: r => r.abort('internetdisconnected'), expect: /網路/ },
  { name: 'server-503', reply: r => r.fulfill({ status: 503, contentType: 'application/json', body: '{"error":{"message":"回報暫時無法送出，請稍後再試。"}}' }), expect: /暫時無法送出/ },
  { name: 'rate-limited', reply: r => r.fulfill({ status: 429, contentType: 'application/json', body: '{"error":{"message":"回報太快了，請一分鐘後再試。"}}' }), expect: /一分鐘後/ },
  { name: 'stored', reply: r => r.fulfill({ status: 201, contentType: 'application/json', body: '{"ok":true,"report_no":321,"message":"收到，我們會核對這個問題。你可以繼續作答。"}' }), receipt: /回報編號 #321/ }
];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const origin = new URL(base).origin;
  for (const c of CASES) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const errors = [];
    let posts = 0;
    page.on('pageerror', e => errors.push(String(e && e.message || e)));
    await page.route('**/*', r => {
      const url = r.request().url();
      if (url === FEEDBACK_URL && r.request().method() === 'POST') { posts++; return c.reply(r); }
      const u = new URL(url);
      if (u.hostname === 'wandering-wave-4418.c022050333.workers.dev' && u.pathname.startsWith('/question-shards/')) {
        const rel = decodeURIComponent(u.pathname.slice('/question-shards/'.length));
        const file = path.join(SHARDS, rel);
        if (!rel || rel !== path.basename(rel) || !fs.existsSync(file)) return r.fulfill({ status: 404, body: 'not found' });
        return r.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: fs.readFileSync(file) });
      }
      return u.origin === origin ? r.continue() : r.abort();
    });
    await page.goto(base, { waitUntil: 'commit', timeout: 15000 });
    await page.waitForSelector('.swsi-focus-primary', { timeout: 30000 });
    await page.waitForSelector('#app .swsi-report-home button', { timeout: 30000 });
    await page.locator('#app .swsi-report-home button').click();
    await page.waitForSelector('#swsi-report-message');
    await page.fill('#swsi-report-message', '[SWSI-TEST] 自動測試，不是真的回報');
    await page.locator('#swsi-report-submit').click();
    if (c.receipt) {
      await page.waitForSelector('.swsi-report-receipt', { timeout: 10000 });
      assert(c.receipt.test(await page.locator('.swsi-report-receipt').innerText()), c.name);
    } else {
      await page.waitForFunction(() => /err/.test(document.getElementById('swsi-report-status').className), null, { timeout: 25000 });
      const msg = await page.locator('#swsi-report-status').innerText();
      assert(c.expect.test(msg), c.name + ': ' + msg);
      assert.strictEqual(await page.locator('.swsi-report-receipt').count(), 0, c.name + ' must not show a receipt');
      assert.strictEqual(await page.locator('#swsi-report-submit').isEnabled(), true, c.name + ' must allow retry');
      assert.strictEqual(await page.inputValue('#swsi-report-message'), '[SWSI-TEST] 自動測試，不是真的回報', c.name + ' must keep the typed text');
    }
    assert.strictEqual(posts, 1, c.name + ' should post exactly once');
    assert.deepStrictEqual(errors, [], c.name);
    await page.close();
    console.log('  ok', c.name);
  }
  await browser.close();
  console.log('FEEDBACK FAILURE SMOKE OK');
})().catch(err => { console.error(err); process.exit(1); });
