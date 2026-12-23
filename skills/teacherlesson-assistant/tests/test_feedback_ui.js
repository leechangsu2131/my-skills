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
    window: { addEventListener() {}, innerWidth: 1280, innerHeight: 720 },
    document: {
      readyState: 'complete',
      body: { appendChild() {}, classList: { contains() { return false; } } },
      getElementById() { return null; },
      createElement() { return dlg; },
      addEventListener(type, fn) { (docListeners[type] ||= []).push(fn); },
    },
  };
  const src = fs.readFileSync(path.join(__dirname, '../web/feedback.js'), 'utf8');
  vm.runInNewContext(src, context);
  function press(opts) {
    const e = { ctrlKey: false, altKey: false, shiftKey: false, repeat: false, key: '', code: '', prevented: 0, preventDefault() { this.prevented += 1; }, ...opts };
    for (const fn of docListeners.keydown || []) fn(e);
    return e;
  }
  return { dlg, textEl, press };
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
t("Ctrl+Alt+G 가 한글 입력 상태(e.key='ㅎ', e.code='KeyG')에서도 열림", () => {
  const h = makeBrowserShortcutHarness();
  const e = h.press({ ctrlKey: true, altKey: true, key: 'ㅎ', code: 'KeyG' });
  assert.strictEqual(e.prevented, 1);
  assert.strictEqual(h.dlg.open, true);
  assert.strictEqual(h.dlg.showModalCount, 1);
  assert.strictEqual(h.textEl.focused, 1);
});
t('Ctrl+Alt+Q 로는 안 열림', () => {
  const h = makeBrowserShortcutHarness();
  const e = h.press({ ctrlKey: true, altKey: true, key: 'q', code: 'KeyQ' });
  assert.strictEqual(e.prevented, 0);
  assert.strictEqual(h.dlg.open, false);
  assert.strictEqual(h.dlg.showModalCount, 0);
});
t('누르고 있어도 한 번만', () => {
  const h = makeBrowserShortcutHarness();
  const first = h.press({ ctrlKey: true, altKey: true, key: 'g', code: 'KeyG', repeat: false });
  h.dlg.open = false;
  const repeat1 = h.press({ ctrlKey: true, altKey: true, key: 'g', code: 'KeyG', repeat: true });
  const repeat2 = h.press({ ctrlKey: true, altKey: true, key: 'g', code: 'KeyG', repeat: true });
  assert.strictEqual(first.prevented, 1);
  assert.strictEqual(repeat1.prevented, 0);
  assert.strictEqual(repeat2.prevented, 0);
  assert.strictEqual(h.dlg.showModalCount, 1);
});

console.log(`${pass} passed`);
