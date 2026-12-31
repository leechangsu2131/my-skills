// 📣 신고·제안 칸 순수 함수 시험:  node tests/test_feedback_ui.js  (teacherlesson-assistant 폴더에서)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { fbShort, fbPushError, fbErrorLines, fbContext, fbBuildBody } = require('../web/feedback.js');

let pass = 0;
function t(name, fn) { fn(); pass++; console.log('ok -', name); }

function makeBrowserShortcutHarness() {
  const docListeners = {};
  const winListeners = {};
  const made = [];
  let now = 10000;
  const msgEl = { textContent: '' };
  const textEl = { value: '', placeholder: '', focused: 0, focus() { this.focused += 1; } };
  const cancelBtn = { onclick: null, disabled: false };
  const sendBtn = { onclick: null, disabled: false };
  const kindEl = { value: 'report' };
  const feedbackBtn = { onclick: null };
  const sent = [];
  let fetchHandler = async () => ({ json: async () => ({ status: 'success', message: '저장했어요' }) });
  const dlg = {
    open: false,
    showModalCount: 0,
    style: {},
    innerHTML: '',
    showModal() { this.open = true; this.showModalCount += 1; },
    close() { this.open = false; },
    querySelector(sel) {
      if (sel === '#fbMsg') return msgEl;
      if (sel === '#fbText') return textEl;
      if (sel === '#fbCancel') return cancelBtn;
      if (sel === '#fbSend') return sendBtn;
      if (sel === 'input[name=fbKind]:checked') return kindEl;
      return null;
    },
    querySelectorAll() { return []; },
  };
  const context = {
    console,
    Date: { now: () => now },
    setTimeout: fn => { fn(); return 0; },
    fetch: async (url, opts) => {
      sent.push({ url, body: JSON.parse(opts.body) });
      return fetchHandler();
    },
    navigator: { userAgent: 'UA' },
    window: { addEventListener(type, fn) { (winListeners[type] ||= []).push(fn); }, innerWidth: 1280, innerHeight: 720 },
    document: {
      readyState: 'complete',
      body: { appendChild() {}, classList: { contains() { return false; } } },
      getElementById(id) { return id === 'feedbackBtn' ? feedbackBtn : null; },
      createElement(tag) {
        if (tag !== 'dialog') return { style: {} };
        // 처음 만드는 창은 단축키 목록, 그다음이 신고 창
        const el = made.length ? dlg : { open: false, style: {}, showModal() { this.open = true; }, close() { this.open = false; }, focus() {}, appendChild() {} };
        made.push(el);
        return el;
      },
      addEventListener(type, fn) { (docListeners[type] ||= []).push(fn); },
    },
  };
  vm.createContext(context);
  for (const file of ['keys.js', 'feedback.js']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../web', file), 'utf8'), context);
  }
  function send(type, opts) {
    const e = { ctrlKey: false, altKey: false, shiftKey: false, metaKey: false, repeat: false, key: '', code: '', location: 0, prevented: 0, stopped: 0,
      preventDefault() { this.prevented += 1; }, stopImmediatePropagation() { this.stopped += 1; }, ...opts };
    for (const fn of winListeners[type] || []) fn(e);
    if (type === 'keydown') for (const fn of docListeners.keydown || []) fn(e);
    return e;
  }
  const press = opts => send('keydown', opts);
  const release = (code, extra = {}) => send('keyup', { code, ...extra });
  const blur = () => send('blur', {});
  const advance = ms => { now += ms; };
  const debug = () => (typeof context.window.getKeyDebug === 'function' ? context.window.getKeyDebug() : null);
  const menu = () => made[0] || { open: false };
  return {
    dlg, textEl, msgEl, cancelBtn, sendBtn, feedbackBtn, sent,
    setFetch: fn => { fetchHandler = fn; },
    press, release, blur, advance, debug, menu, made,
  };
}

t('짧게: 줄바꿈·공백 정리, 길이 자름, 빈 값', () => {
  assert.strictEqual(fbShort('  가\n\n  나 '), '가 나');
  assert.strictEqual(fbShort('가'.repeat(400)).length, 300);
  assert.strictEqual(fbShort('a'.repeat(299) + '😀'), 'a'.repeat(299) + '😀');
  assert.strictEqual(Array.from(fbShort('a'.repeat(300) + '😀')).length, 300);
  assert.strictEqual(fbShort(null), '');
});
t('오류 목록: 같은 글이 이어지면 횟수만 올림', () => {
  const l = [];
  fbPushError(l, '에러 A'); fbPushError(l, '에러 A'); fbPushError(l, '에러 B'); fbPushError(l, '에러 A');
  assert.deepStrictEqual(fbErrorLines(l), ['에러 A ×2', '에러 B', '에러 A']);
});
t('오류 목록: 빈 글은 무시, 20개까지만', () => {
  const l = [];
  fbPushError(l, ''); fbPushError(l, '   ');
  assert.strictEqual(l.length, 0);
  for (let i = 0; i < 30; i++) fbPushError(l, 'e' + i);
  assert.strictEqual(l.length, 20);
  assert.strictEqual(l[0].text, 'e10');
});
t('화면 상태: 날짜·교시·과목·차시만 담고 메모·이름은 안 담음', () => {
  const ctx = fbContext({
    S: { date: '2026-12-22', memos: ['학생A 발표'] },
    cur: { period: 3, subject: '수학', title: '분수의 덧셈(2)', record_key: 'm-1', memos: ['학생B'], notice: '비밀' },
    focus: false, width: 1280, height: 720, ua: 'UA', errors: [{ text: '오류', count: 2 }],
  });
  assert.deepStrictEqual(ctx, { mode: 'normal', viewport: '1280x720', user_agent: 'UA', page_errors: ['오류 ×2'],
    date: '2026-12-22', period: '3', subject: '수학', title: '분수의 덧셈(2)', record_key: 'm-1' });
  assert.ok(!JSON.stringify(ctx).includes('학생'));
});
t('화면 상태: 아직 수업을 못 불러왔어도 동작, 수업 진행 모드는 focus', () => {
  const ctx = fbContext({ S: null, cur: null, focus: true, width: 800, height: 600, ua: '', errors: [] });
  assert.strictEqual(ctx.mode, 'focus');
  assert.strictEqual(ctx.date, undefined);
  assert.deepStrictEqual(ctx.page_errors, []);
});
t('보낼 모양', () => assert.deepStrictEqual(fbBuildBody('idea', '가', { a: 1 }), { kind: 'idea', text: '가', client: { a: 1 } }));
const bothShifts = h => { h.press({ code: 'ShiftLeft', shiftKey: true }); return h.press({ code: 'ShiftRight', shiftKey: true }); };

t("양쪽 Shift → 목록, 이어서 G (한글 입력 상태 e.key='ㅎ') → 신고 창", () => {
  const h = makeBrowserShortcutHarness();
  bothShifts(h);
  assert.strictEqual(h.menu().open, true);
  assert.strictEqual(h.dlg.open, false);
  h.release('ShiftLeft'); h.release('ShiftRight');
  const e = h.press({ code: 'KeyG', key: 'ㅎ' });
  assert.strictEqual(e.prevented, 1);
  assert.strictEqual(h.menu().open, false);
  assert.strictEqual(h.dlg.showModalCount, 1);
  assert.strictEqual(h.textEl.focused, 1);
});
t('목록에 글자 단축키와 지금 쓰는 키가 함께 보임', () => {
  const h = makeBrowserShortcutHarness();
  const shown = [];
  bothShifts(h);
  h.menu().appendChild = el => shown.push(el.textContent);
  h.menu().open = false;
  bothShifts(h);
  const all = shown.join('\n');
  for (const word of ['📣 신고·제안', 'PageUp', '+  −', 'Enter', 'Esc']) assert.ok(all.includes(word), word);
});
t('두 번째 Shift 가 repeat: true 로 와도 열림 (윈도우 진짜 키보드, ISSUE-063)', () => {
  for (const [a, b] of [['ShiftLeft', 'ShiftRight'], ['ShiftRight', 'ShiftLeft']]) {
    const h = makeBrowserShortcutHarness();
    h.press({ code: a, shiftKey: true });
    h.press({ code: a, shiftKey: true, repeat: true });   // 하나만 꾹 누르면 안 열림
    assert.strictEqual(h.menu().open, false);
    h.press({ code: b, shiftKey: true, repeat: true });
    assert.strictEqual(h.menu().open, true);
  }
});

t('한쪽 Shift 의 뗌이 빠져도 다음에 Shift 하나로는 안 열림 (윈도우)', () => {
  for (const [lost, sent] of [['ShiftLeft', 'ShiftRight'], ['ShiftRight', 'ShiftLeft']]) {
    const h = makeBrowserShortcutHarness();
    bothShifts(h);
    h.release(sent);            // lost 의 keyup 은 오지 않는다
    h.menu().open = false;      // Esc 로 닫음
    h.press({ code: sent, shiftKey: true });
    assert.strictEqual(h.menu().open, false, lost);
  }
});
t('Shift 하나만, 또는 하나씩 떼었다 누르면 안 열림', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'ShiftLeft', shiftKey: true }); h.press({ code: 'KeyG', shiftKey: true }); h.release('ShiftLeft');
  h.press({ code: 'ShiftRight', shiftKey: true });
  assert.strictEqual(h.menu().open, false);
  assert.strictEqual(h.dlg.open, false);
});
t('Ctrl·Alt 와 함께면 안 열림, 예전 Ctrl+Alt+G 도 안 열림', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'ShiftLeft', ctrlKey: true }); h.press({ code: 'ShiftRight', ctrlKey: true });
  h.press({ code: 'KeyG', ctrlKey: true, altKey: true });
  assert.strictEqual(h.menu().open, false);
  assert.strictEqual(h.dlg.showModalCount, 0);
});
t('목록이 떠 있으면 다른 키 동작을 막고, 없는 글자는 아무것도 안 함', () => {
  const h = makeBrowserShortcutHarness();
  bothShifts(h);
  const e = h.press({ code: 'ArrowRight' });
  assert.strictEqual(e.stopped, 1);
  assert.strictEqual(h.menu().open, true);
  assert.strictEqual(h.dlg.showModalCount, 0);
});

t('겹쳐 누름: repeat true/false 어느 쪽이든 양쪽 Shift 면 열림', () => {
  for (const [a, b] of [['ShiftLeft', 'ShiftRight'], ['ShiftRight', 'ShiftLeft']]) {
    for (const rep of [false, true]) {
      const h = makeBrowserShortcutHarness();
      h.press({ code: a, shiftKey: true });
      h.press({ code: b, shiftKey: true, repeat: rep });
      assert.strictEqual(h.menu().open, true, `${a}->${b} repeat=${rep}`);
    }
  }
});

t('서로 다른 쪽 Shift 를 0.6초 안에 이어서 누르면 열림 (첫 것을 뗀 뒤에도)', () => {
  for (const [a, b] of [['ShiftLeft', 'ShiftRight'], ['ShiftRight', 'ShiftLeft']]) {
    const h = makeBrowserShortcutHarness();
    h.press({ code: a, shiftKey: true });
    h.advance(120);
    h.release(a);
    h.advance(480);   // 첫 down 부터 정확히 600ms
    h.press({ code: b, shiftKey: true });
    assert.strictEqual(h.menu().open, true, `${a}->up->${b} 600ms`);
  }
});

t('서로 다른 쪽 Shift 라도 0.6초를 넘기면 안 열림', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'ShiftLeft', shiftKey: true });
  h.advance(100);
  h.release('ShiftLeft');
  h.advance(501);   // 첫 down 부터 601ms
  h.press({ code: 'ShiftRight', shiftKey: true });
  assert.strictEqual(h.menu().open, false);
});

t('같은 쪽 Shift 를 두 번 누르거나 꾹 눌러도 절대 안 열림', () => {
  for (const code of ['ShiftLeft', 'ShiftRight']) {
    const h1 = makeBrowserShortcutHarness();
    h1.press({ code, shiftKey: true });
    h1.advance(80);
    h1.release(code);
    h1.advance(120);
    h1.press({ code, shiftKey: true });
    assert.strictEqual(h1.menu().open, false, `${code} tap twice`);

    const h2 = makeBrowserShortcutHarness();
    h2.press({ code, shiftKey: true });
    h2.press({ code, shiftKey: true, repeat: false });
    h2.press({ code, shiftKey: true, repeat: true });
    assert.strictEqual(h2.menu().open, false, `${code} hold/repeat`);
  }
});

t('두 Shift 사이에 글자 키가 오면 취소 (ㅆ·ㄲ 치다 안 열림)', () => {
  // 떼고 이어 누른 경우
  const h1 = makeBrowserShortcutHarness();
  h1.press({ code: 'ShiftLeft', shiftKey: true });
  h1.advance(50);
  h1.press({ code: 'KeyT', key: 'ㅆ', shiftKey: true });
  h1.advance(50);
  h1.release('ShiftLeft');
  h1.advance(80);
  h1.press({ code: 'ShiftRight', shiftKey: true });
  assert.strictEqual(h1.menu().open, false);

  // 겹쳐 누른 사이 글자 키가 온 경우
  const h2 = makeBrowserShortcutHarness();
  h2.press({ code: 'ShiftLeft', shiftKey: true });
  h2.advance(50);
  h2.press({ code: 'KeyT', key: 'ㅆ', shiftKey: true });
  h2.advance(50);
  h2.press({ code: 'ShiftRight', shiftKey: true });
  assert.strictEqual(h2.menu().open, false);
});

t('e.code 가 비면 e.location(1 왼쪽, 2 오른쪽) 으로 봄', () => {
  // 겹쳐 누름
  const h1 = makeBrowserShortcutHarness();
  h1.press({ code: '', location: 1, key: 'Shift', shiftKey: true });
  h1.press({ code: '', location: 2, key: 'Shift', shiftKey: true, repeat: true });
  assert.strictEqual(h1.menu().open, true);

  // 이어 누름
  const h2 = makeBrowserShortcutHarness();
  h2.press({ code: '', location: 2, key: 'Shift', shiftKey: true });
  h2.advance(80);
  h2.release('', { location: 2, key: 'Shift' });
  h2.advance(150);
  h2.press({ code: '', location: 1, key: 'Shift', shiftKey: true });
  assert.strictEqual(h2.menu().open, true);

  // location 이 0 이거나 일반 글자 키의 location 은 무시
  const h3 = makeBrowserShortcutHarness();
  h3.press({ code: '', location: 0, key: 'Shift', shiftKey: true });
  h3.press({ code: '', location: 0, key: 'Shift', shiftKey: true });
  h3.press({ code: 'KeyA', location: 1, key: 'a', shiftKey: true });
  h3.press({ code: 'KeyB', location: 2, key: 'b', shiftKey: true });
  assert.strictEqual(h3.menu().open, false);
});

t('blur 가 끼면 Shift 기억이 비고 blur 가 기록됨 (연속 blur 는 1회만)', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'ShiftLeft', shiftKey: true });
  h.advance(40);
  h.blur();
  h.advance(500);
  h.blur();
  h.advance(100);
  h.press({ code: 'ShiftRight', shiftKey: true });
  assert.strictEqual(h.menu().open, false);
  const d = h.debug();
  assert.ok(d);
  assert.strictEqual(d.key_menu_opened, false);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(d.shift_log)), [
    { t: 'down', side: 'L', repeat: false, gap: 0 },
    { t: 'blur', gap: 40 },
    { t: 'down', side: 'R', repeat: false, gap: 600 },
  ]);
});

t('최근 Shift 신호만 12개까지 기록 (글자 키는 안 들어감) + 열림 여부 표시', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'KeyA', key: '비밀' });
  for (let i = 0; i < 8; i++) {
    h.press({ code: 'ShiftLeft', key: 'Shift', shiftKey: true, repeat: i > 0 });
    h.advance(30);
    h.press({ code: 'KeyG', key: 'ㅎ' });   // 글자 키는 절대 기록되지 않아야 함
    h.release('ShiftLeft', { key: 'Shift' });
    h.advance(40);
  }
  const before = h.debug();
  assert.ok(before);
  assert.strictEqual(before.key_menu_opened, false);
  assert.strictEqual(before.shift_log.length, 12);
  const raw = JSON.stringify(before);
  assert.ok(!raw.includes('KeyA') && !raw.includes('KeyG') && !raw.includes('비밀') && !raw.includes('ㅎ'));
  for (const ev of before.shift_log) {
    assert.deepStrictEqual(Object.keys(ev).sort(), ['gap', 'repeat', 'side', 't']);
  }
  bothShifts(h);
  assert.strictEqual(h.menu().open, true);
  assert.strictEqual(h.debug().key_menu_opened, true);
});

async function tAsync(name, fn) { await fn(); pass++; console.log('ok -', name); }

t('fbContext 는 key_menu_opened 와 정리된 shift_log 만 담고 글자 필드를 버림', () => {
  const ctx = fbContext({
    S: null, cur: null, focus: false, width: 100, height: 100, ua: 'UA', errors: [],
    key_menu_opened: true,
    shift_log: [
      { t: 'down', side: 'L', repeat: false, gap: 0, key: '비밀', code: 'KeyA' },
      { t: 'key', side: 'L', repeat: false, gap: 10, key: '학생A' },
      { t: 'blur', gap: 50, text: '누출' },
    ],
  });
  assert.strictEqual(ctx.key_menu_opened, true);
  assert.deepStrictEqual(ctx.shift_log, [
    { t: 'down', side: 'L', repeat: false, gap: 0 },
    { t: 'blur', gap: 50 },
  ]);
  const s = JSON.stringify(ctx);
  assert.ok(!s.includes('비밀') && !s.includes('학생') && !s.includes('누출') && !s.includes('KeyA'));
});

t('왼쪽 Shift 를 꾹(반복 30번) 누르다 오른쪽 반복이 오면 둘 다 기록에 남음', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'ShiftLeft', key: 'Shift', shiftKey: true, repeat: false });
  for (let i = 0; i < 30; i++) {
    h.advance(30);
    h.press({ code: 'ShiftLeft', key: 'Shift', shiftKey: true, repeat: true });
  }
  h.advance(50);
  h.press({ code: 'ShiftRight', key: 'Shift', shiftKey: true, repeat: true });
  assert.strictEqual(h.menu().open, true);
  const log = JSON.parse(JSON.stringify(h.debug().shift_log));
  assert.strictEqual(log.length, 3);
  assert.ok(log.some(e => e.t === 'down' && e.side === 'L' && e.repeat === false));
  assert.ok(log.some(e => e.t === 'down' && e.side === 'L' && e.repeat === true));
  assert.ok(log.some(e => e.t === 'down' && e.side === 'R' && e.repeat === true));
  assert.strictEqual(log[2].gap, 920);
});

t('학교 PC 실제 기록 3묶음: L+? (314ms), ?+L (175ms), L+? (24ms) 모두 열리고 남은 Shift 없음', () => {
  const cases = [
    { name: 'L 먼저 314ms', first: 'L', second: '?', gap: 314, release: 'L' },
    { name: '? 먼저 175ms', first: '?', second: 'L', gap: 175, release: '?' },
    { name: 'L 먼저 24ms', first: 'L', second: '?', gap: 24, release: 'L' },
  ];
  const ev = side => (side === 'L'
    ? { code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true }
    : { code: '', key: 'Shift', location: 0, shiftKey: true });
  for (const c of cases) {
    const h = makeBrowserShortcutHarness();
    h.press({ ...ev(c.first), repeat: false });
    h.advance(c.gap);
    h.press({ ...ev(c.second), repeat: true });
    assert.strictEqual(h.menu().open, true, `${c.name}: 열려야 함`);
    const rel = ev(c.release);
    h.release(rel.code, { key: rel.key, location: rel.location });
    h.menu().open = false;
    // 함께 누른 뒤 한쪽 up 만 와도 다음에 한쪽만 눌러서는 안 열려야 함
    h.advance(700);
    h.press({ ...ev(c.first), repeat: false });
    assert.strictEqual(h.menu().open, false, `${c.name}: 닫은 뒤 ${c.first} 혼자 누르면 안 열려야 함`);
    const r1 = ev(c.first);
    h.release(r1.code, { key: r1.key, location: r1.location });
    h.advance(700);
    h.press({ ...ev(c.second), repeat: false });
    assert.strictEqual(h.menu().open, false, `${c.name}: 닫은 뒤 ${c.second} 혼자 누르면 안 열려야 함`);
  }
});

t('R+? 및 ?+R 도 함께/0.6초 이내 이어 누르면 열리고, ? 의 up 으로 눌림 상태가 비워짐', () => {
  // R+? 겹침
  const h1 = makeBrowserShortcutHarness();
  h1.press({ code: 'ShiftRight', key: 'Shift', location: 2, shiftKey: true });
  h1.press({ code: '', key: 'Shift', location: 0, shiftKey: true, repeat: true });
  assert.strictEqual(h1.menu().open, true);

  // ?+R 이어 누름 (0.6초 이내)
  const h2 = makeBrowserShortcutHarness();
  h2.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  h2.advance(100);
  h2.release('', { key: 'Shift', location: 0 });
  h2.advance(450);
  h2.press({ code: 'ShiftRight', key: 'Shift', location: 2, shiftKey: true });
  assert.strictEqual(h2.menu().open, true);

  // ? 를 뗀 뒤 0.6초 넘겨 L 을 눌러도 안 열림 (keyup 이 ? 를 비우지 않으면 열려 버림)
  const h3 = makeBrowserShortcutHarness();
  h3.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  h3.advance(50);
  h3.release('', { key: 'Shift', location: 0 });
  h3.advance(700);
  h3.press({ code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true });
  assert.strictEqual(h3.menu().open, false);

  // 같은 규칙으로 ?+? 는 0.6초 이내 이어 누름도, 꾹 누름도 안 열림
  const h4 = makeBrowserShortcutHarness();
  h4.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  h4.advance(60);
  h4.release('', { key: 'Shift', location: 0 });
  h4.advance(100);
  h4.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  assert.strictEqual(h4.menu().open, false);

  const h5 = makeBrowserShortcutHarness();
  h5.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  h5.press({ code: '', key: 'Shift', location: 0, shiftKey: true, repeat: false });
  h5.press({ code: '', key: 'Shift', location: 0, shiftKey: true, repeat: true });
  assert.strictEqual(h5.menu().open, false);
});

t('e.code 가 Shift 가 아닌 이상한 값일 때도 location(1/2)을 쓰고, 그래도 모르면 쪽 모름', () => {
  // 이상한 code + location 2 는 R 로 봄 → L 과 함께 열림, R 과는 안 열림
  const h1 = makeBrowserShortcutHarness();
  h1.press({ code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true });
  h1.press({ code: 'Unidentified', key: 'Shift', location: 2, shiftKey: true });
  assert.strictEqual(h1.menu().open, true);

  const h2 = makeBrowserShortcutHarness();
  h2.press({ code: 'ShiftRight', key: 'Shift', location: 2, shiftKey: true });
  h2.press({ code: 'WeirdShift', key: 'Shift', location: 2, shiftKey: true });
  assert.strictEqual(h2.menu().open, false);

  // 이상한 code + location 0 은 ? 로 봄 → L 과 함께 열림, 다른 ? 와는 안 열림
  const h3 = makeBrowserShortcutHarness();
  h3.press({ code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true });
  h3.press({ code: 'WeirdShift', key: 'Shift', location: 0, shiftKey: true });
  assert.strictEqual(h3.menu().open, true);

  const h4 = makeBrowserShortcutHarness();
  h4.press({ code: '', key: 'Shift', location: 0, shiftKey: true });
  h4.press({ code: 'WeirdShift', key: 'Shift', location: 0, shiftKey: true });
  assert.strictEqual(h4.menu().open, false);

  // e.key 가 Shift 가 아닌 키(Control 등)는 location 1/2 여도 Shift 로 안 침
  const h5 = makeBrowserShortcutHarness();
  h5.press({ code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true });
  h5.press({ code: 'ControlRight', key: 'Control', location: 2, shiftKey: true });
  assert.strictEqual(h5.menu().open, false);
});

t('쌍자음(ㅆ·ㄲ)·Shift+글자 대문자 칠 때 안 열림 (왼쪽·쪽 모름 둘 다)', () => {
  const keys = [
    { code: 'KeyT', key: 'ㅆ' },
    { code: 'KeyR', key: 'ㄲ' },
    { code: 'KeyA', key: 'A' },
  ];
  const shifts = [
    { code: 'ShiftLeft', key: 'Shift', location: 1 },
    { code: '', key: 'Shift', location: 0 },
  ];
  for (const [s1, s2] of [[shifts[0], shifts[1]], [shifts[1], shifts[0]]]) {
    for (const k of keys) {
      // 겹침 사이 글자 키
      const h1 = makeBrowserShortcutHarness();
      h1.press({ ...s1, shiftKey: true });
      h1.advance(40);
      h1.press({ ...k, shiftKey: true });
      h1.advance(40);
      h1.press({ ...s2, shiftKey: true });
      assert.strictEqual(h1.menu().open, false, `overlap ${s1.code||'?'}+${k.key}+${s2.code||'?'}`);

      // 이어 누름 사이 글자 키
      const h2 = makeBrowserShortcutHarness();
      h2.press({ ...s1, shiftKey: true });
      h2.advance(40);
      h2.press({ ...k, shiftKey: true });
      h2.advance(40);
      h2.release(s1.code, { key: s1.key, location: s1.location });
      h2.advance(60);
      h2.press({ ...s2, shiftKey: true });
      assert.strictEqual(h2.menu().open, false, `seq ${s1.code||'?'}+${k.key}+${s2.code||'?'}`);
    }
  }
});

t('쪽 모름 shift_log 에 code(짧게 자른 값)·location 이 기록되고, fbContext 는 허용된 값만 유지', () => {
  const h = makeBrowserShortcutHarness();
  h.press({ code: 'KeyA', key: '비밀', location: 0 });
  h.press({ code: 'ShiftLeft', key: 'Shift', location: 1, shiftKey: true });
  h.advance(20);
  h.press({ code: 'X'.repeat(50), key: 'Shift', location: 0, shiftKey: true, repeat: true });
  h.advance(10);
  h.release('', { key: 'Shift', location: 3 });
  const log = JSON.parse(JSON.stringify(h.debug().shift_log));
  assert.strictEqual(log.length, 3);
  assert.deepStrictEqual(Object.keys(log[0]).sort(), ['gap', 'repeat', 'side', 't']);
  assert.deepStrictEqual(log[1], { t: 'down', side: '?', repeat: true, code: 'X'.repeat(32), location: 0, gap: 20 });
  assert.deepStrictEqual(log[2], { t: 'up', side: '?', repeat: false, code: '', location: 3, gap: 10 });
  assert.ok(!JSON.stringify(log).includes('비밀') && !JSON.stringify(log).includes('KeyA'));

  const ctx = fbContext({
    S: null, cur: null, focus: false, width: 100, height: 100, ua: 'UA', errors: [],
    key_menu_opened: false,
    shift_log: [
      { t: 'down', side: 'L', repeat: false, gap: 0, code: 'KeyA', location: 1 },
      { t: 'down', side: '?', repeat: true, gap: 24, code: 'Unidentified', location: 0, key: '비밀' },
      { t: 'down', side: '?', repeat: false, gap: 10, code: '학생A', location: 15 },
      { t: 'up', side: '?', repeat: false, gap: 5, code: 'Z'.repeat(50), location: true },
    ],
  });
  assert.deepStrictEqual(ctx.shift_log, [
    { t: 'down', side: 'L', repeat: false, gap: 0 },
    { t: 'down', side: '?', repeat: true, gap: 24, code: 'Unidentified', location: 0 },
    { t: 'down', side: '?', repeat: false, gap: 10 },
    { t: 'up', side: '?', repeat: false, gap: 5, code: 'Z'.repeat(32) },
  ]);
});

(async () => {
  await tAsync('신고 창을 연 뒤 Shift 를 20번 눌러도 보낸 shift_log 는 열기 전 것 그대로 (실패 재시도 유지, 다음 신고는 새로)', async () => {
    const h = makeBrowserShortcutHarness();
    bothShifts(h);
    h.release('ShiftLeft'); h.release('ShiftRight');
    const expected = JSON.parse(JSON.stringify(h.debug().shift_log));

    h.press({ code: 'KeyG', key: 'ㅎ' });   // 신고 창 열기 (단축키 경로)
    assert.strictEqual(h.dlg.open, true);
    h.textEl.value = 'ㅆㄲ 테스트';
    for (let i = 0; i < 20; i++) {
      h.advance(10);
      h.press({ code: 'ShiftRight', key: 'Shift', shiftKey: true });
      h.release('ShiftRight', { key: 'Shift' });
    }
    assert.notDeepStrictEqual(JSON.parse(JSON.stringify(h.debug().shift_log)), expected);

    // 1차 전송 실패 → 창이 다시 열리고 처음 붙잡은 shift_log 를 그대로 유지
    h.setFetch(async () => ({ json: async () => ({ status: 'error', message: '실패' }) }));
    await h.sendBtn.onclick();
    assert.strictEqual(h.dlg.open, true);
    assert.deepStrictEqual(h.sent[0].body.client.shift_log, expected);

    // 다시 열린 뒤 Shift 를 더 눌러도 처음 붙잡은 것 그대로 전송
    for (let i = 0; i < 20; i++) {
      h.advance(10);
      h.press({ code: 'ShiftLeft', key: 'Shift', shiftKey: true });
      h.release('ShiftLeft', { key: 'Shift' });
    }
    h.setFetch(async () => ({ json: async () => ({ status: 'success', message: '저장했어요' }) }));
    await h.sendBtn.onclick();
    assert.strictEqual(h.dlg.open, false);
    assert.deepStrictEqual(h.sent[1].body.client.shift_log, expected);

    // 다음 신고 때는 새로 붙잡음
    h.advance(200);
    h.press({ code: 'ShiftRight', key: 'Shift', shiftKey: true });
    h.release('ShiftRight', { key: 'Shift' });
    const nextExpected = JSON.parse(JSON.stringify(h.debug().shift_log));
    assert.notDeepStrictEqual(nextExpected, expected);
    h.feedbackBtn.onclick();
    await h.sendBtn.onclick();
    assert.deepStrictEqual(h.sent[2].body.client.shift_log, nextExpected);
  });

  console.log(`${pass} passed`);
})().catch(e => { console.error(e); process.exit(1); });
