#!/usr/bin/env node
'use strict';

// Executes the actual learning-loop part in an isolated Node VM.
// No production calls, real student records, network, DOM packages or browser installs.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'monthly_patch_parts/70.learning-loop.part'), 'utf8');

function decodeAttr(value) {
  const entities = { '&quot;': '"', '&#39;': "'", '&amp;': '&', '&lt;': '<', '&gt;': '>' };
  return value.replace(/&(?:quot|amp|lt|gt|#39);/g, m => entities[m]);
}

function actions(html, name) {
  // The exact onclick attribute becomes JS AFTER a browser decodes HTML entities.
  const candidates = [...html.matchAll(/\bonclick="([^"]*)"/g)]
    .map(m => decodeAttr(m[1]));
  return candidates.filter(s => s.startsWith(name + '('));
}

function runFixture(topic, subject) {
  const calls = [];
  const now = Date.now();
  // Six different questions in one weak area (2/6 latest correct), one strong
  // area (5/5) that must not be listed, and one thin area (3 questions) that
  // must not be ranked. Question W-0 is re-drilled: wrong first, right last.
  const weakQs = [0, 1, 2, 3, 4, 5].map(i => ({ id: 'W-' + i, subject, major: topic }));
  const strongQs = [0, 1, 2, 3, 4].map(i => ({ id: 'S-' + i, subject, major: '強項考點' }));
  const thinQs = [0, 1, 2].map(i => ({ id: 'T-' + i, subject, major: '樣本不足考點' }));
  const rec = (q, correct, dt) => ({ id: q.id, subject: q.subject, major: q.major, answered: true, correct, ts: now - dt });
  const history = [
    rec(weakQs[0], false, 5000), rec(weakQs[0], false, 4000), rec(weakQs[0], true, 10),
    rec(weakQs[1], true, 100), ...weakQs.slice(2).map(q => rec(q, false, 100)),
    ...strongQs.map(q => rec(q, true, 100)),
    ...thinQs.map(q => rec(q, false, 100))
  ];
  const other = { id: 'OTHER', subject: 'another', major: topic };
  const sameMajorOtherSubject = { id: 'OTHER-2', subject: subject + '（他科）', major: topic };
  const sandbox = {
    app: { innerHTML: '' },
    ALL: [...weakQs, ...strongQs, ...thinQs],
    loadHist: () => history,
    reviewSummary: () => ({ dueCount: 0, activeCount: 0, masteredCount: 0 }),
    localStorage: { length: 0, getItem: () => null, key: () => null },
    document: { getElementById: () => ({}), querySelector: () => null },
    renderProgress() {},
    renderReview() {},
    view: 'nothing',
    startQuiz: (predicate, count) => calls.push({ type: 'practice', count, matched: predicate(weakQs[0]), strong: predicate(strongQs[0]), rejectsOther: !predicate(other) && !predicate(sameMajorOtherSubject) }),
    swsiKnowledgeSearch: name => calls.push({ type: 'material', name }),
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(source, sandbox, { timeout: 1000 });
  sandbox.renderProgress();

  const html = sandbox.app.innerHTML;
  assert(html.includes('最弱的考點：'), 'weak area should generate a next-step recommendation');
  assert(html.includes('做過 6 題，答對 2 題（33%）'), 'weak area must use the latest answer per question');
  assert(html.includes('>練 10 題</button>'), 'bounded retest action missing');
  assert(!html.includes('強項考點'), 'an area at 100% must not be listed as weak');
  assert(!html.includes('樣本不足考點'), 'an area with fewer than 5 questions must not be ranked');
  assert(html.includes('另有 1 個考點做不到 5 題'), 'thin areas should be counted in a note');

  for (const [fn, callbackName] of [
    ['swsiKnowledgeSearch', 'material'],
    ['swsiPracticeTopic', 'practice'],
    ['swsiPracticeSubject', 'practice']
  ]) {
    const handlers = actions(html, fn);
    assert(handlers.length, 'missing action: ' + fn);
    for (const handler of handlers) {
      vm.runInContext(handler, sandbox, { timeout: 1000 });
    }
    if (fn === 'swsiKnowledgeSearch') {
      assert(calls.some(c => c.type === callbackName && c.name === topic), 'material lookup received a changed topic: ' + topic);
    }
    if (fn === 'swsiPracticeTopic') {
      assert(calls.some(c => c.type === callbackName && c.count === 10 && c.matched && !c.strong && c.rejectsOther), 'topic retest failed for: ' + topic);
    }
    if (fn === 'swsiPracticeSubject') {
      assert(calls.some(c => c.type === callbackName && c.count === 20 && c.matched && c.strong), 'subject practice failed for: ' + subject);
    }
  }

  assert(!sandbox.__swsiLearningInjected, 'untrusted topic escaped the JS handler');
  assert(!/\bonclick="[^"]*"\s+on(?:error|load)=/i.test(html), 'topic escaped onclick into an extra event handler');
  return actions(html, 'swsiPracticeTopic').length;
}

const fixtures = [
  ['家庭系統', '社會工作'],
  ["O'Brien & 抗壓", "社會'工作"],
  ['社區"培力"與合作', '科目"雙引號"'],
  ["');window.__swsiLearningInjected=true;//", '引用資料'],
  ['<img src=x onerror=window.__swsiLearningInjected=true>', '測驗'],
  ['換行\\n與\\t標籤', '研究']
];

let checked = 0;
for (const [topic, subject] of fixtures) checked += runFixture(topic, subject);
console.log('LEARNING LOOP ACTION SMOKE OK: ' + fixtures.length + ' isolated weak areas / ' + checked + ' correctly bound area-retake handlers');


// Regression: the wrong-answer self-reflection chips also embed a dynamic ID
// in inline event-handler JavaScript. HTML-escaped quotes alone are unsafe
// after the browser decodes entities; verify round-trip against actual part.
function runCauseButtonActionFixture(id) {
  const section = { dataset: {}, innerHTML: '' };
  const exp = {
    querySelector: () => null,
    appendChild(node) { this.section = node; }
  };
  const doc = {
    querySelector: selector => selector === '#app .qcard .exp' ? exp : null,
    getElementById: () => ({}),
    createElement: tag => tag === 'section' ? section : {},
    head: { appendChild() {} },
    body: {}
  };
  const sandbox = {
    document: doc,
    window: null,
    app: { innerHTML: '' },
    queue: [{ id, answer: 'A' }],
    idx: 0,
    selected: 'B',
    answered: true,
    localStorage: { getItem: () => null, setItem() {}, length: 0, key: () => null },
    renderProgress() {},
    renderReview() {},
    view: 'nothing'
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(source, sandbox, { timeout: 1000 });
  const handlers = actions(section.innerHTML, 'swsiSetWrongCause');
  assert.strictEqual(handlers.length, 5, 'wrong-cause buttons were not generated');
  const called = [];
  sandbox.swsiSetWrongCause = (receivedId, receivedCause) => called.push({ receivedId, receivedCause });
  vm.runInContext(handlers[0], sandbox, { timeout: 1000 });
  assert.strictEqual(called.length, 1, 'wrong-cause button did not call its safe action once');
  assert.strictEqual(called[0].receivedId, id, 'question ID was modified by decoded event handler');
  assert.strictEqual(called[0].receivedCause, '概念不熟', 'wrong-cause choice was modified');
  assert(!sandbox.__swsiLearningInjected, 'untrusted question ID executed inline JavaScript');
}
for (const id of [
  'TEST-Q-001',
  "Q-O'Brien & school",
  'Q-"double quote"',
  '");window.__swsiLearningInjected=true;//',
  '<img src=x onerror=window.__swsiLearningInjected=true>'
]) runCauseButtonActionFixture(id);
console.log('WRONG-CAUSE ACTION SMOKE OK: 5 isolated escaped question-ID cases');
