/**
 * tests/test_taste_ui.js — 선생님 취향에 맞춘 화면 동작. web/index.html 안의 스크립트를 가짜 화면·가짜 응답으로 실제로 돌린다.
 * 실행: node tests/test_taste_ui.js   (Node 내장만 사용)
 */
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const WEB = path.join(__dirname, '..', 'web');
const HTML = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
const SCRIPTS = [...HTML.matchAll(/<script>\r?\n([\s\S]*?)<\/script>/g)].map(m => m[1]);

const lesson = (period, subject, extra) => ({ period, subject, record_key: `k${period}`, slot_id: `s${period}`, status: 'planned', title: `${subject} 차시`,
  cautions: [], recent_memos: [], flow: null, saved: null, ...(extra || {}) });
const stateOf = date => ({ date, source: '시험', periods: [], phones: [], links: [], ai_sites: [{ name: 'AI', url: 'http://ai' }], hiclass_url: 'http://hi',
  lessons: [lesson(1, '국어'), lesson(2, '수학', { flow: { steps: [] } })], overdue: [] });

async function screen(opts = {}) {
  const els = new Map(), timers = [], calls = [], toasts = [], docListeners = {}, winListeners = {};
  let timerId = 0;
  const element = id => {
    const el = { id, value: '', innerHTML: '', hidden: false, disabled: false, open: false, placeholder: '', title: '', style: { setProperty() {} }, dataset: {},
      _text: '', selected: false, focused: false,
      get textContent() { return this._text; },
      set textContent(v) { this._text = String(v); if (id === 'toast') toasts.push(this._text); },
      classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
      addEventListener(n, f) { if (n === 'click') this.click2 = f; }, querySelector: () => null, querySelectorAll: () => [], closest: () => null, scrollIntoView() {},
      focus() { this.focused = true; }, select() { this.selected = true; }, click() { return this.onclick && this.onclick({ target: this }); }, dispatchEvent() {} };
    return el;
  };
  const $ = id => { if (!els.has(id)) els.set(id, element(id)); return els.get(id); };
  ['resendBox', 'undoBar', 'loadError', 'saveMsg', 'aiCopy'].forEach(id => { $(id).hidden = true; });
  const net = { state: null, session: () => ({ ok: true }), rec: () => ({ status: 'success', bytes: 1 }), recordings: () => ({ items: [] }),
    progress: () => ({ status: 'success', message: '수업 완료를 기록했어요.' }), clipboard: () => Promise.resolve(), confirm: [], ...opts };
  const reply = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });
  const fetch = async (url, init) => {
    calls.push({ url, body: init && typeof init.body === 'string' && init.body[0] === '{' ? JSON.parse(init.body) : init && init.body });
    if (url.startsWith('/api/state')) {
      const date = url.split('date=')[1];
      return net.state ? net.state(date, reply) : reply(stateOf(date));
    }
    if (net.down && net.down(url)) throw new TypeError('Failed to fetch');
    if (url === '/api/session') { const r = net.session(); if (!r) throw new Error('offline'); return reply({}, r.ok ? 200 : 500); }
    if (url.startsWith('/api/rec?')) return reply(net.rec());
    if (url.startsWith('/api/recordings')) { const r = net.recordings(); if (!r) throw new Error('offline'); return reply(r); }
    if (url.startsWith('/api/progress/')) return reply(net.progress(url.split('/').pop()));
    if (url === '/api/ask-prepare') return reply({ status: 'success', prompt: '질문 글', message: '질문을 복사했어요', url: 'http://ai' });
    return reply({});
  };
  const document = { getElementById: $, querySelector: s => $('q:' + s), querySelectorAll: () => [], createElement: element,
    addEventListener: (n, f) => { (docListeners[n] = docListeners[n] || []).push(f); }, body: element('body') };
  const window = { addEventListener: (n, f) => { (winListeners[n] = winListeners[n] || []).push(f); }, open() {} };
  const context = vm.createContext({ document, window, fetch, console, URLSearchParams, Blob, Date, Math, JSON,
    location: { search: '', pathname: '/' }, history: { replaceState() {} },
    navigator: { clipboard: { writeText: t => net.clipboard(t) }, mediaDevices: { getUserMedia: async () => { throw new Error('NotAllowedError: Permission denied'); } } },
    setTimeout: (fn, ms) => { timers.push({ id: ++timerId, fn, ms: ms || 0 }); return timerId; },
    clearTimeout: id => { const i = timers.findIndex(t => t.id === id); if (i >= 0) timers.splice(i, 1); },
    setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0, cancelAnimationFrame() {},
    confirm: msg => { net.confirm.push(msg); return true; }, prompt: () => null,
    alert: () => { throw new Error('alert 를 부르면 안 됨'); },
    MutationObserver: class { observe() {} }, Event: class {} });
  for (const file of ['tools.js', 'overdue.js']) vm.runInContext(fs.readFileSync(path.join(WEB, file), 'utf8'), context, { filename: file });
  SCRIPTS.forEach((code, i) => vm.runInContext(code, context, { filename: `index.html#${i}` }));
  const run = code => vm.runInContext(code, context);
  const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(setImmediate); };
  const fire = async ms => { const due = timers.filter(t => t.ms === ms); due.forEach(t => timers.splice(timers.indexOf(t), 1)); due.forEach(t => t.fn()); await settle(); };
  await settle();
  const enter = async (id, text) => { $(id).value = text; $(id).onkeydown({ key: 'Enter', isComposing: false, target: $(id) }); await settle(); };
  const progress = async p => {
    const button = { dataset: { p } };
    await $('q:main').click2({ target: { closest: () => button } }); await settle();
  };
  return { $, run, settle, fire, timers, calls, toasts, net, enter, progress, docListeners, winListeners };
}

let passed = 0, failed = 0;
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('1. 교시를 바꿨다 돌아오면 쓰던 메모가 그대로, 다른 수업에는 안 들어간다', async () => {
  const s = await screen();
  s.$('memoIn').value = '국어 쓰던 글'; s.$('focusMemoIn').value = '진행 화면 글';
  s.run('select(1)');
  assert.strictEqual(s.$('memoIn').value, ''); assert.strictEqual(s.$('focusMemoIn').value, '');
  s.$('memoIn').value = '수학 글';
  s.run('select(0)');
  assert.strictEqual(s.$('memoIn').value, '국어 쓰던 글'); assert.strictEqual(s.$('focusMemoIn').value, '진행 화면 글');
  s.run('select(1)');
  assert.strictEqual(s.$('memoIn').value, '수학 글');
});
test('1. 날짜가 다르면 안 나오고, Enter 로 저장하면 임시 글이 지워진다', async () => {
  const s = await screen();
  const today = s.run('S.date');
  s.$('memoIn').value = '오늘 1교시 글';
  s.run('day.setDate(day.getDate()+1); load()'); await s.settle();
  assert.strictEqual(s.$('memoIn').value, '');
  s.run('day.setDate(day.getDate()-1); load()'); await s.settle();
  assert.strictEqual(s.run('S.date'), today);
  assert.strictEqual(s.$('memoIn').value, '오늘 1교시 글');
  await s.enter('memoIn', '오늘 1교시 글');
  s.run('select(1)'); s.run('select(0)');
  assert.strictEqual(s.$('memoIn').value, '');
});

test('2. 녹음 목록: 실패와 0건을 나눈다', async () => {
  const s = await screen();
  assert.strictEqual(s.$('recordingCount').textContent, '아직 저장된 녹음이 없어요');
  s.net.recordings = () => null;
  s.run('refreshRecordings(true)'); await s.settle();
  assert.strictEqual(s.$('loadRecordings').textContent, '녹음 목록을 못 불러왔어요 — 눌러서 다시');
  assert.strictEqual(s.$('recordingCount').textContent, '');
  s.net.recordings = () => ({ items: [] });
  s.$('loadRecordings').onclick(); await s.settle();
  assert.strictEqual(s.$('recordingCount').textContent, '아직 저장된 녹음이 없어요');
});

test('3. 알림장: 복사가 막히면 글칸을 골라 두고, Ctrl+C 뒤에 하이클래스를 연다', async () => {
  const s = await screen({ clipboard: () => Promise.reject(new Error('blocked')) });
  s.$('notice').value = '준비물 안내';
  await s.$('noticeBtn').onclick(); await s.settle();
  assert.strictEqual(s.$('toast').textContent, '복사가 막혔어요. Ctrl+C 를 눌러 주세요');
  assert.ok(s.$('notice').selected && s.$('notice').focused);
  assert.ok(!s.toasts.some(t => t.includes('복사했어요')));
  assert.ok(!s.calls.some(c => c.url === '/api/open-site'));
  s.docListeners.copy.forEach(f => f({ target: s.$('notice') })); await s.fire(0);
  assert.ok(s.calls.some(c => c.url === '/api/open-site'));
});
test('3. AI 질문: 막히면 질문 칸을 골라 두고 "복사했어요"라 하지 않는다 / 되면 말한다', async () => {
  const s = await screen({ clipboard: () => Promise.reject(new Error('blocked')) });
  const click = () => { const b = { dataset: { ai: '0' } }; return s.$('aiBtns').onclick({ target: { closest: () => b } }); };
  await click(); await s.settle();
  assert.strictEqual(s.$('aiCopy').value, '질문 글');
  assert.ok(!s.$('aiCopy').hidden && s.$('aiCopy').selected);
  assert.ok(!s.toasts.some(t => t.includes('복사했어요')));
  s.net.clipboard = () => Promise.resolve();
  await click(); await s.settle();
  assert.ok(s.$('aiCopy').hidden);
  assert.strictEqual(s.$('toast').textContent, '질문을 복사했어요');
});

test('4. 수업을 못 불러오면 까닭과 다시 불러오기', async () => {
  const s = await screen({ state: () => { throw new Error('offline'); } });
  assert.ok(!s.$('loadError').hidden);
  assert.ok(s.$('loadWhy').textContent.includes('연결하지 못했어요'));
  assert.strictEqual(s.$('lTitle').textContent, '');
  s.net.state = null;
  s.$('loadRetry').onclick(); await s.settle();
  assert.ok(s.$('loadError').hidden);
  assert.strictEqual(s.run('S.lessons.length'), 2);
});
test('4. 날짜를 바꾸다 실패하면 화면의 수업과 날짜를 맞춰 둔다', async () => {
  const s = await screen();
  const today = s.run('S.date');
  s.net.state = (date, reply) => reply({ status: 'error', message: '서버 탈' }, 500);
  s.run('day.setDate(day.getDate()+1); load()'); await s.settle();
  assert.strictEqual(s.$('datePick').value, today);
  assert.ok(s.$('loadWhy').textContent.includes('서버 탈'));
});

test('5. 저장 실패: 5·15·30초 뒤 다시, 교시를 바꿔도 남고, 되면 "저장했어요"', async () => {
  const s = await screen({ session: () => null });
  await s.enter('memoIn', '남아야 하는 글');
  await s.fire(800);
  assert.strictEqual(s.$('saveMsg').textContent, '저장하지 못했어요. 글은 남아 있고 곧 다시 저장합니다');
  assert.ok(!s.run('S.lessons[0].saved'), '실패했는데 saved 를 바꿈');
  s.run('select(1)'); s.run('select(0)');
  assert.ok(s.run('sess.memos.some(m => m.text === "남아야 하는 글")'));
  for (const wait of [5000, 15000, 30000, 30000]) {
    assert.deepStrictEqual(s.timers.filter(t => String(t.fn).includes('doSave(entry')).map(t => t.ms), [wait]);
    await s.fire(wait);
  }
  const unload = { prevented: false, preventDefault() { this.prevented = true; } };
  s.winListeners.beforeunload.forEach(f => f(unload));
  assert.ok(unload.prevented);
  s.net.session = () => ({ ok: true });
  await s.fire(30000);
  assert.strictEqual(s.$('saveMsg').textContent, '저장했어요');
  assert.strictEqual(s.$('toast').textContent, '저장했어요');
  assert.strictEqual(s.run('S.lessons[0].saved.memos.length'), 1);
  assert.strictEqual(s.run('unsavedSess.size'), 0);
});

test('6. 못 보낸 녹음 조각은 들고 있다가 "다시 보내기"로 이어 보낸다', async () => {
  const s = await screen({ rec: () => ({ status: 'error', message: '디스크' }) });
  s.run(`rec = {seq:2, chain:Promise.resolve(), ack:0, upload:{date:S.date, name:'n', ext:'webm'}, unsent:new Map([[0,'a'],[1,'b']])}; stopRec();`);
  await s.settle(); await s.fire(1500); await s.fire(1500); await s.fire(1500);
  assert.ok(!s.$('resendBox').hidden && !s.$('resendBtn').hidden);
  assert.ok(s.$('resendMsg').textContent.includes('2개'));
  assert.strictEqual(s.run('leftRecs[0].unsent.size'), 2);
  const unload = { prevented: false, preventDefault() { this.prevented = true; } };
  s.winListeners.beforeunload.forEach(f => f(unload));
  assert.ok(unload.prevented);
  s.net.rec = () => ({ status: 'success', bytes: 10 });
  s.calls.length = 0;
  await s.$('resendBtn').onclick(); await s.settle();
  assert.deepStrictEqual(s.calls.filter(c => c.url.startsWith('/api/rec?')).map(c => c.body), ['a', 'b']);
  assert.strictEqual(s.$('resendMsg').textContent, '모두 보냈어요');
  assert.ok(s.$('resendBtn').hidden);
  assert.strictEqual(s.run('leftRecs.length'), 0);
});

test('7. 흐름이 없을 때와 준비물이 없을 때를 나눈다', async () => {
  const s = await screen();
  s.run('select(0); renderFocusSupport()');
  assert.strictEqual(s.$('focusMaterials').textContent, '수업 흐름을 준비하면 준비물이 여기에 보여요.');
  s.run('select(1); renderFocusSupport()');
  assert.strictEqual(s.$('focusMaterials').textContent, '준비물이 따로 없어요.');
});

test('8. 완료는 묻지 않고 하고 8초 되돌리기, 되돌리면 undone 을 보낸다', async () => {
  const s = await screen();
  await s.progress('done');
  assert.strictEqual(s.net.confirm.length, 0);
  assert.ok(!s.$('undoBar').hidden);
  assert.ok(s.timers.some(t => t.ms === 8000));
  await s.$('undoBtn').onclick(); await s.settle();
  const undo = s.calls.find(c => c.url === '/api/progress/undone');
  assert.strictEqual(undo.body.slot_id, 's1');
  assert.ok(s.$('undoBar').hidden);
});
test('8. 8초가 지나면 사라지고, 한 차시 더는 지금처럼 묻는다', async () => {
  const s = await screen();
  await s.progress('done');
  await s.fire(8000);
  assert.ok(s.$('undoBar').hidden);
  await s.progress('extend');
  assert.strictEqual(s.net.confirm.length, 1);
});

test('9. 교실 도구는 alert 없이 그 칸 아래 한 줄', async () => {
  const s = await screen();
  s.$('timerInput').value = 'abc'; s.$('timerStart').onclick.call(s.$('timerStart'));
  assert.strictEqual(s.$('timerNote').textContent, '분:초로 적어 주세요 (예: 5:00)');
  s.$('pickStart').value = '9'; s.$('pickEnd').value = '3'; s.$('pickBtn').onclick();
  assert.strictEqual(s.$('pickNote').textContent, '시작 번호가 끝 번호보다 클 수 없어요');
  await s.$('noiseStart').onclick(); await s.settle();
  assert.strictEqual(s.$('noiseNote').textContent, '마이크를 켤 수 없어요 — 주소창 왼쪽에서 마이크를 허용한 뒤 다시 눌러 주세요');
  assert.ok(!/alert\(/.test(SCRIPTS.join('')));
});

test('10. 화면에 속말이 없다', () => {
  assert.ok(!HTML.includes('<code>transcribe.py</code>'));
  assert.ok(HTML.includes('(진도표에 바로 반영)') && !HTML.includes('Supabase에 바로 반영'));
});

const OFF = '수업 비서에 연결하지 못했어요 — 켜져 있는지 보고 다시 눌러 주세요';
const offToasts = s => s.toasts.filter(t => t === OFF).length;
test('11. 서버에 못 닿으면 post() 가 예외 없이 한 번 알린다(답을 못 읽어도)', async () => {
  const s = await screen();
  s.net.down = url => url.startsWith('/api/progress/') || url === '/api/ask-prepare';
  await s.progress('done');
  assert.strictEqual(offToasts(s), 1); assert.strictEqual(s.$('toast').textContent, OFF);
  assert.strictEqual(s.run('progressBusy'), false);
  assert.ok(s.$('undoBar').hidden);
  s.toasts.length = 0;
  await s.$('aiBtns').onclick({ target: { closest: () => ({ dataset: { ai: '0' } }) } }); await s.settle();
  assert.strictEqual(offToasts(s), 1);
  s.run("fetch = async () => ({ json: async () => { throw new SyntaxError('x'); } })");
  assert.strictEqual((await s.run("post('/api/x', {})")).message, OFF);
});
test('11. 되돌리기가 못 닿으면 되돌리기 단추가 남는다', async () => {
  const s = await screen();
  await s.progress('done');
  s.net.down = url => url === '/api/progress/undone';
  await s.$('undoBtn').onclick(); await s.settle();
  assert.ok(!s.$('undoBar').hidden);
  assert.strictEqual(offToasts(s), 1);
});

(async () => {
  for (const [name, fn] of tests) {
    try { await fn(); passed++; console.log(`  ✓ ${name}`); }
    catch (e) { failed++; console.log(`  ✗ ${name}\n      ${e.stack}`); }
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
