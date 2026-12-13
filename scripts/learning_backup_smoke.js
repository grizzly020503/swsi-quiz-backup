// Learning backup/restore: export on one browser profile, import on another
// (e.g. iPhone Safari -> Home Screen app). Restore must merge, never delete.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const base = process.argv[2] || 'http://127.0.0.1:4173';
const QUESTION_CDN_HOST = 'wandering-wave-4418.c022050333.workers.dev';
const LOCAL_SHARD_DIR = path.resolve(process.cwd(), 'cdn/question-shards');

async function route(page) {
  const localOrigin = new URL(base).origin;
  await page.route('**/*', r => {
    if (r.request().url().startsWith('blob:')) return r.continue();
    const u = new URL(r.request().url());
    if (u.hostname === QUESTION_CDN_HOST && u.pathname.startsWith('/question-shards/')) {
      const rel = decodeURIComponent(u.pathname.slice('/question-shards/'.length));
      const file = path.join(LOCAL_SHARD_DIR, rel);
      if (!rel || rel !== path.basename(rel) || !fs.existsSync(file)) return r.fulfill({ status: 404, body: 'not found' });
      return r.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: fs.readFileSync(file) });
    }
    if (u.origin !== localOrigin) return r.abort();
    return r.continue();
  });
}

async function openMy(ctx, seed) {
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e && e.message || e)));
  page.on('dialog', d => { errors.push('dialog: ' + d.message()); d.dismiss(); });
  await route(page);
  if (seed) await page.addInitScript(s => { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); } }, seed);
  await page.goto(base, { waitUntil: 'commit', timeout: 15000 });
  await page.waitForSelector('.swsi-focus-primary', { timeout: 30000 });
  await page.locator('#t-review').click();
  await page.waitForSelector('.swsi-myhub .swsi-backup', { timeout: 10000 });
  return { page, errors };
}

const now = Date.now();
const review = items => JSON.stringify({ version: 2, migratedFromHistory: true, items });
const SRC = {
  swsi_v2_history: JSON.stringify([{ id: 'Q-A', correct: false, ts: now - 3000 }, { id: 'Q-B', correct: true, ts: now - 2000 }]),
  swsi_review_v2: review({ 'Q-A': { id: 'Q-A', wrongCount: 1, lastAt: now - 3000, lastResult: 'wrong', dueAt: now } }),
  swsi_wrong_cause_v1: JSON.stringify({ 'Q-A': 'concept' }),
  swsi_target_exam_date_v1: '2027-07-10',
  essay_draft_E1: 'Safari 草稿',
  essay_draft_E2: '同一題不同內容（來源）'
};
const DST = {
  swsi_v2_history: JSON.stringify([{ id: 'Q-B', correct: true, ts: now - 2000 }, { id: 'Q-C', correct: false, ts: now - 1000 }]),
  swsi_review_v2: review({ 'Q-C': { id: 'Q-C', wrongCount: 1, lastAt: now - 1000, lastResult: 'wrong', dueAt: now } }),
  essay_draft_E2: '這台已有的內容'
};

(async () => {
  const browser = await chromium.launch({ headless: true });
  const dir = fs.mkdtempSync('/tmp/swsi-backup-');

  // 1) Export from the "Safari" profile.
  const a = await browser.newContext({ viewport: { width: 390, height: 844 }, acceptDownloads: true });
  const A = await openMy(a, SRC);
  assert.strictEqual(await A.page.locator('#app .swsi-backup').count(), 1, 'exactly one backup card on 我的');
  await A.page.evaluate(() => { try { delete navigator.share; delete navigator.canShare; } catch (_e) {} navigator.canShare = undefined; });
  const [dl] = await Promise.all([A.page.waitForEvent('download'), A.page.locator('[data-swsi-backup-export]').click()]);
  const file = path.join(dir, dl.suggestedFilename());
  await dl.saveAs(file);
  const backup = JSON.parse(fs.readFileSync(file, 'utf8'));
  assert.strictEqual(backup.format, 'swsi-learning-backup');
  assert.strictEqual(backup.data.history.length, 2);
  assert.strictEqual(Object.keys(backup.data.drafts).length, 2);
  assert(!JSON.stringify(backup).includes('swsi_ai_client_id_v1'), 'anonymous client id must not be exported');
  assert(/作答 2 筆/.test(await A.page.locator('[data-swsi-backup-status]').innerText()));
  assert.deepStrictEqual(A.errors, []);

  // 2) Import into the "Home Screen app" profile that already has its own records.
  const b = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const B = await openMy(b, DST);
  const bad = path.join(dir, 'bad.json');
  fs.writeFileSync(bad, '{"hello":1}');
  const before = await B.page.evaluate(() => localStorage.getItem('swsi_v2_history'));
  await B.page.locator('[data-swsi-backup-file]').setInputFiles(bad);
  await B.page.waitForFunction(() => /不是 SWSI/.test(document.querySelector('[data-swsi-backup-status]').textContent));
  assert.strictEqual(await B.page.evaluate(() => localStorage.getItem('swsi_v2_history')), before, 'bad file must not touch records');

  await B.page.locator('[data-swsi-backup-file]').setInputFiles(file);
  await B.page.waitForFunction(() => /已合併/.test(document.querySelector('[data-swsi-backup-status]').textContent));
  const status = await B.page.locator('[data-swsi-backup-status]').innerText();
  assert(/新增作答 1 筆/.test(status) && /複習 1 題/.test(status) && /申論草稿 1 份/.test(status) && /1 份草稿/.test(status), status);
  const after = await B.page.evaluate(() => ({
    h: JSON.parse(localStorage.getItem('swsi_v2_history')).map(r => r.id).join(','),
    r: Object.keys(JSON.parse(localStorage.getItem('swsi_review_v2')).items).sort().join(','),
    e1: localStorage.getItem('essay_draft_E1'), e2: localStorage.getItem('essay_draft_E2'),
    exam: localStorage.getItem('swsi_target_exam_date_v1'), cause: JSON.parse(localStorage.getItem('swsi_wrong_cause_v1') || '{}')['Q-A']
  }));
  assert.deepStrictEqual(after, { h: 'Q-A,Q-B,Q-C', r: 'Q-A,Q-C', e1: 'Safari 草稿', e2: '這台已有的內容', exam: '2027-07-10', cause: 'concept' });

  // 3) Importing the same file again is a no-op (no duplicates). Use the real
  // button path, which clears the previous selection first.
  const [chooser] = await Promise.all([B.page.waitForEvent('filechooser'), B.page.locator('[data-swsi-backup-import]').click()]);
  await chooser.setFiles(file);
  await B.page.waitForFunction(() => /新增作答 0 筆/.test(document.querySelector('[data-swsi-backup-status]').textContent));
  assert.strictEqual(await B.page.evaluate(() => JSON.parse(localStorage.getItem('swsi_v2_history')).length), 3);

  // 4) After reload the durable loaders accept the merged data (no quarantine).
  await B.page.reload({ waitUntil: 'commit' });
  await B.page.waitForSelector('.swsi-focus-primary', { timeout: 30000 });
  const keys = await B.page.evaluate(() => Object.keys(localStorage).filter(k => /corrupt_backup/.test(k)));
  assert.deepStrictEqual(keys, [], 'merged data must pass the durable schema guard');
  assert.deepStrictEqual(B.errors, []);

  await browser.close();
  console.log('LEARNING BACKUP SMOKE OK: export, bad-file reject, merge without overwrite, idempotent re-import, schema-safe reload');
})().catch(err => { console.error(err); process.exit(1); });
