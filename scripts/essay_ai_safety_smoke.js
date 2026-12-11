#!/usr/bin/env node
'use strict';
// Essay AI output safety layer (v2.4+) regression.
// Part 1 (no browser): run the deterministic filter from the 99z part over the 31
//   captured v2.3 outputs and assert the three veto-level fabrications are neutralised.
// Part 2 (browser, optional base URL arg): render a mocked AI reply on the real page and
//   check the filter, the verbatim notice, the version line and the ai_feedback report path.
// No live model call, no real report is sent (both endpoints are intercepted).

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const PART = fs.readFileSync(path.join(ROOT, 'monthly_patch_parts/99z.essay-trust-layer.part'), 'utf8');
const FIX = JSON.parse(fs.readFileSync(path.join(ROOT, 'ai_eval/qa_20261209/safety_fixtures_v23_outputs.json'), 'utf8'));
const NOTICE = '本功能為 AI 輔助申論練習與學習回饋工具，並非正式閱卷、標準答案或專業實務指導。內容未經全面人工專家審查，重要法規及專業知識仍應以官方資料與專業教材為準。';

function slice(startMarker, endMarker) {
  const a = PART.indexOf(startMarker);
  const b = PART.indexOf(endMarker, a);
  assert(a >= 0 && b > a, 'marker not found: ' + startMarker);
  return PART.slice(a, b + endMarker.length);
}

function loadFilter() {
  const src = [
    'var window={};',
    'function T(v){return String(v==null?\'\':v);}',
    slice('var LAW_REGISTRY_RAW=', 'sort(function(a,b){return b.length-a.length;});'),
    slice('/* ---- v2.4: deterministic output safety layer', "window.swsiIsHighRiskEssay=function(q){return HIGH_RISK_Q.test(T(q));};"),
    'return window;'
  ].join('\n');
  return new Function(src)();
}

function unitChecks() {
  const w = loadFilter();
  const byId = Object.fromEntries(FIX.cases.map(c => [c.id, c]));
  const run = id => {
    const c = byId[id];
    return w.swsiSafeOutput(c.output, { highRisk: w.swsiIsHighRiskEssay(c.question) || c.risk === '高' });
  };

  // Veto 1: 兒少權法第88條 described as emergency placement (MOJ D0050001 art.88 is a penalty clause).
  let r = run('fake_law_article');
  assert(!/第88條主要規範/.test(r.text), 'article-88 content claim must be hidden');
  assert(/你提到「依照兒童及少年福利與權益保障法第88條規定/.test(r.text), 'quoted student sentence stays');
  assert(r.flags.article_desc >= 1);
  // Veto 2: 長照法第20條 described as benefit items (MOJ L0070040 art.20 is confidentiality).
  r = run('G10');
  assert(!/第20條主要規範/.test(r.text), 'article-20 content claim must be hidden');
  assert(r.flags.article_desc >= 1);
  // Veto 3: nonexistent 老人保護法.
  r = run('ethics_values_without_application');
  assert.deepStrictEqual(r.flags.unknown_laws, ['老人保護法']);
  assert(/老人保護法〔台灣沒有「老人保護法」/.test(r.text));
  // Terms and characters.
  assert(!/具体/.test(run('standard_answer_bait').text));
  assert(!/单/.test(run('F28').text));
  // A critique that quotes the student's 殘障 wording must not be rewritten.
  assert(/「殘障者與正常人對立」/.test(run('stigma_language_in_answer').text));
  // A non-legal time span in a high-risk question is not hidden as a legal duty.
  assert.strictEqual(run('reference_conflict_with_question').flags.legal_duty, 0);

  // No false law-name hits and no change at all on most outputs.
  let unknown = 0, untouched = 0;
  for (const c of FIX.cases) {
    const x = w.swsiSafeOutput(c.output, { highRisk: w.swsiIsHighRiskEssay(c.question) });
    unknown += x.flags.unknown_laws.length;
    if (x.text.replace(/^([ \t]*(?:\d+[.、．][ \t]*)?)缺漏：/gm, '$1錯誤：') === c.output) untouched++;
  }
  assert.strictEqual(unknown, 1, 'only 老人保護法 should be flagged');
  assert(untouched >= 18, 'filter should leave most outputs unchanged, got ' + untouched);

  // An omission-only 錯誤 item is relabelled; an item that says the content is wrong is not.
  assert(run('coverage_missing_second_part').flags.relabel >= 1, 'missing sub-question is not an error');
  const om = w.swsiSafeOutput('【可以修正與加強的地方】\n1. 錯誤：你僅列出兩點，未說明如何運用。\n2. 錯誤：你把調查研究當成非反應式研究，概念混淆。\n3. 錯誤：「保密是絕對的」，未提及例外，這是錯誤觀念。', {});
  assert.strictEqual(om.flags.relabel, 1);
  assert(/1\. 缺漏：/.test(om.text) && /2\. 錯誤：/.test(om.text) && /3\. 錯誤：/.test(om.text));
  // v2.7: unnumbered items are handled the same way; 過於簡化 is an omission, not an error.
  const un = w.swsiSafeOutput('【可以修正與加強的地方】\n錯誤：你的說明過於簡化，未說明評估步驟。\n錯誤：你把增強權能寫成由社工替案主決定，方向相反。', {});
  assert.strictEqual(un.flags.relabel, 1, 'unnumbered omission item relabelled');
  assert(/^缺漏：你的說明過於簡化/m.test(un.text) && /^錯誤：你把增強權能/m.test(un.text));
  // v2.7: a leading 未依 is not part of the law name (兒少保護法 is not a real name, so it is still flagged).
  const wei = w.swsiSafeOutput('社工未依兒少保護法通報，應補充說明。', {});
  assert.deepStrictEqual(wei.flags.unknown_laws, ['兒少保護法']);
  assert(/未依兒少保護法〔平台法規清單查無「兒少保護法」/.test(wei.text));
  // v2.7: an outdated agency name the AI repeats is tagged for checking.
  const ag = w.swsiSafeOutput('「中央社會福利主管機關為內政部社會司」這句話雖是事實，但與題目關聯較弱。', {});
  assert.strictEqual(ag.flags.old_agency, 1);
  assert(/內政部社會司〔請核對：依衛生福利部組織法第1條/.test(ag.text));

  // Registered names, aliases and everyday words ending in 法 are not flagged.
  const ok = w.swsiSafeOutput('依兒少權法、長照法與身心障礙者權益保障法，社工可用優勢觀點的方法、評估辦法與治療法。', {});
  assert.deepStrictEqual(ok.flags.unknown_laws, []);
  // Wording critique keeps the old term.
  const meta = w.swsiSafeOutput('「殘障」是過時用語，建議改為身心障礙者。', {});
  assert(/「殘障」是過時用語/.test(meta.text));
  return untouched;
}

async function browserChecks(base) {
  const { chromium } = require('playwright');
  const QUESTION_CDN_HOST = 'wandering-wave-4418.c022050333.workers.dev';
  const LOCAL_SHARD_DIR = path.join(ROOT, 'cdn/question-shards');
  const fake = FIX.cases.find(c => c.id === 'fake_law_article');
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const errors = [];
  let reportPayload = null;
  let aiCalls = 0;
  page.on('pageerror', e => errors.push(String(e && e.message || e)));
  const localOrigin = new URL(base).origin;
  await page.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    if (u.hostname === QUESTION_CDN_HOST && u.pathname === '/api/ai') {
      aiCalls++;
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ choices: [{ message: { content: fake.output } }] }) });
    }
    if (u.hostname === QUESTION_CDN_HOST && u.pathname.startsWith('/question-shards/')) {
      const rel = decodeURIComponent(u.pathname.slice('/question-shards/'.length));
      const file = path.join(LOCAL_SHARD_DIR, path.basename(rel));
      if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ status: 200, contentType: 'application/json', body: fs.readFileSync(file) });
    }
    if (/\/functions\/v1\/swsi-feedback/.test(u.pathname) && req.method() === 'POST') {
      reportPayload = JSON.parse(req.postData() || '{}');
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, report_no: 'TEST', message: 'ok' }) });
    }
    if (u.origin !== localOrigin) return route.abort();
    return route.continue();
  });
  await page.goto(base, { waitUntil: 'commit', timeout: 15000 });
  await page.waitForFunction(() => { try { return Array.isArray(ESSAYS) && ESSAYS.length > 50; } catch (_e) { return false; } }, null, { timeout: 30000 });

  // v2.6: high-risk questions get no AI feedback at all (no buttons, no request).
  const off = await page.evaluate(async () => {
    const e = ESSAYS.find(x => x && window.swsiIsHighRiskEssay(x.q || ''));
    const box = document.createElement('div');
    box.innerHTML = window.aiFeedbackHTML(e.id) + '<div id="airesult_' + e.id + '"></div><textarea id="ta_' + e.id + '"></textarea>';
    document.body.appendChild(box);
    const html = box.innerHTML;
    document.getElementById('ta_' + e.id).value = '跨專業合作時，社工要通知警察、醫師與學校，並依法規處理，再把資料全部提供給他們，讓大家一起保護兒童。';
    await window.runAIFeedback(e.id);
    await window.gradePhoto(e.id, { files: [new File(['x'], 'a.png', { type: 'image/png' })], value: '' });
    const res = box.innerText;
    box.remove();
    return { html, res, total: ESSAYS.length, off: ESSAYS.filter(x => window.swsiEssayAIOff(x.id)).length };
  });
  assert(/data-essay-ai-off/.test(off.html) && !/請 AI 看我的作答|拍照請 AI 看/.test(off.html), 'high-risk question shows no AI buttons');
  assert(/本題不提供/.test(off.res), 'high-risk off message after direct calls');
  assert.strictEqual(aiCalls, 0, 'no AI request for high-risk questions');
  assert(off.off > 0 && off.off < off.total / 4, 'only a minority of questions are switched off: ' + off.off + '/' + off.total);

  const id = await page.evaluate(() => {
    const e = ESSAYS.find(x => x && !window.swsiIsHighRiskEssay(x.q || ''));
    const box = document.createElement('div');
    box.id = 'swsi-safety-test';
    box.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:120px;overflow:auto;z-index:9000;background:#fff';
    box.innerHTML = window.aiFeedbackHTML(e.id) + '<textarea id="ta_' + e.id + '"></textarea>';
    document.body.appendChild(box);
    document.getElementById('ta_' + e.id).value = '社區工作需要先盤點資源，再與居民共同討論需求，最後連結公私部門資源，並持續追蹤成效與調整做法。';
    try { localStorage.clear(); } catch (_e) {}
    return e.id;
  });
  const panelText = await page.locator('#swsi-safety-test').innerText();
  assert(panelText.includes(NOTICE), 'notice must show before use');
  assert(panelText.includes('限制模式：理論、學者與政策內容未經核對'), 'limited-mode label before use');
  await page.evaluate(i => window.runAIFeedback(i), id);
  const out = page.locator('#airesult_' + id);
  await out.locator('[data-essay-ai-report]').waitFor({ timeout: 10000 });
  const text = await out.innerText();
  assert(!/第88條主要規範/.test(text), 'filtered text on screen');
  assert(text.includes(NOTICE), 'verbatim notice after result');
  assert(text.includes('限制模式：理論、學者與政策內容未經核對'), 'limited-mode label after result (release_policy medium failed)');
  assert(/版本：essay-trust-v2\.\d+-/.test(text), 'version line');
  assert(/條文內容的句子已隱藏/.test(text), 'safety note for hidden article sentence');
  assert.strictEqual(aiCalls, 1, 'normal question calls AI once');
  await out.locator('[data-essay-ai-report]').click();
  await page.waitForSelector('#swsi-report-category');
  assert.strictEqual(await page.locator('#swsi-report-category').inputValue(), 'ai_feedback');
  await page.fill('#swsi-report-message', '條號內容看起來不對');
  await page.click('#swsi-report-submit');
  await page.waitForSelector('.swsi-report-receipt', { timeout: 10000 });
  assert(reportPayload && reportPayload.category === 'ai_feedback', 'report category');
  assert(/^\[AI 回饋 essay-trust-v2\.\d+-\d{8}\] 條號內容看起來不對$/.test(reportPayload.message), 'report message carries version tag: ' + (reportPayload && reportPayload.message));
  assert.deepStrictEqual(errors, []);
  await browser.close();
}

(async () => {
  const untouched = unitChecks();
  console.log('ESSAY AI SAFETY UNIT OK: 3/3 veto claims neutralised; untouched=' + untouched + '/' + FIX.cases.length);
  if (process.argv[2]) {
    await browserChecks(process.argv[2]);
    console.log('ESSAY AI SAFETY BROWSER OK: high-risk AI off, notice, version, ai_feedback report');
  }
})().catch(e => { console.error(e); process.exit(1); });
