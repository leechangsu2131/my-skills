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
  const msgEl = { textContent: '' };
  const textEl = { value: '', placeholder: '', focused: 0, focus() { this.focused += 1; } };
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
      if (sel === '#fbCancel' || sel === '#fbSend') return { onclick: null, disabled: false };
      return null;
    },
    querySelectorAll() { return []; },
  };
  const context = {
    console,
    navigator: { userAgent: 'UA' },
    window: { addEventListener(type, fn) { (winListeners[type] ||= []).push(fn); }, innerWidth: 1280, innerHeight: 720 },
    document: {
      readyState: 'complete',
      body: { appendChild() {}, classList: { contains() { return false; } } },
      getElementById() { return null; },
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
    const e = { ctrlKey: false, altKey: false, shiftKey: false, metaKey: false, repeat: false, key: '', code: '', prevented: 0, stopped: 0,
      preventDefault() { this.prevented += 1; }, stopImmediatePropagation() { this.stopped += 1; }, ...opts };
    for (const fn of winListeners[type] || []) fn(e);
    if (type === 'keydown') for (const fn of docListeners.keydown || []) fn(e);
    return e;
  }
  const press = opts => send('keydown', opts), release = code => send('keyup', { code });
  const menu = () => made[0] || { open: false };
  return { dlg, textEl, press, release, menu, made };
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

console.log(`${pass} passed`);
