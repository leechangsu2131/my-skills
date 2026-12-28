// extension/session-keeper.js 를 가짜 화면에 올려 15초 확인(tick)까지 돌리는 시험 (ISSUE-009 후속)
//
// 가짜 document·chrome·시계를 쓰며 실제 나이스·크롬·네트워크는 쓰지 않는다.
// 실행: skills/teacherlesson-from-neis 폴더에서  node --test tests/session_keeper_screen.test.js
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(path.join(__dirname, '..', 'extension', 'session-keeper.js'), 'utf8');

function screen(hostname = 'gbe.neis.go.kr') {
  const page = { texts: [], timers: [], clicks: 0, events: [], now: new Date(2026, 10, 28, 4, 0).getTime(), button: true };
  let badge = null;
  let tick = null;
  let stopped = false;
  const listeners = [];
  const button = {
    tagName: hostname === 'klef.gbe.kr' ? 'DIV' : 'BUTTON',
    textContent: hostname === 'klef.gbe.kr' ? '연장' : '세션시간',
    offsetParent: {},
    getAttribute: () => null,
    getBoundingClientRect: () => ({ left: 254, top: 41, width: 26, height: 16 }),
    dispatchEvent: evt => { page.events.push(evt); return true; },
    click: () => { page.clicks++; },
  };
  const document = {
    createElement: () => ({ style: {}, textContent: '', getAttribute: () => null, addEventListener(_, fn) { this.press = fn; } }),
    documentElement: { appendChild: el => { badge = el; } },
    // 나이스는 aria-label, K-에듀파인은 .sta_TF_TimeCount / .btn_TF_Continue 설정을 사용한다.
    querySelectorAll: selector => {
      if (selector.includes('세션 종료 시간')) return page.texts.map(t => (typeof t === 'string' ? { textContent: t, offsetParent: {} } : t));
      if (selector === '.sta_TF_TimeCount') return page.timers;
      if (selector === '.btn_TF_Continue') return page.button ? [button] : [];
      if (selector.includes('세션시간')) return page.button ? [button] : [];
      return [];
    },
  };
  const chrome = {
    runtime: { id: 'fake' },
    storage: {
      local: { get: (_, cb) => cb({}), set: () => {} },
      onChanged: { addListener: fn => listeners.push(fn) },
    },
  };
  const window = {};
  window.top = window;
  class FakeDate extends Date {
    static now() { return page.now; }
  }
  class FakeMouseEvent {
    constructor(type, init = {}) { Object.assign(this, { type }, init); }
  }
  vm.runInNewContext(SOURCE, {
    document, chrome, window, Date: FakeDate, MouseEvent: FakeMouseEvent,
    location: { hostname },
    getComputedStyle: element => element.computedStyle || { display: 'block', visibility: 'visible', opacity: '1' },
    setInterval: fn => { tick = fn; return 1; },
    clearInterval: () => { stopped = true; },
  });
  return {
    page, chrome,
    badge: () => badge.textContent,
    change: (changes, area = 'local') => listeners.forEach(fn => fn(changes, area)),
    stopped: () => stopped,
    // 시간을 흘려보낸 뒤 한 번 확인. 멈춘 뒤에는 브라우저처럼 아무것도 안 돈다
    after(seconds, texts) {
      page.now += seconds * 1000;
      page.texts = texts;
      if (!stopped) tick();
    },
  };
}

test('"남은 시간 4분 10초" 모양이면 연장 단추를 한 번 누름', () => {
  const s = screen();
  s.after(15, ['남은 시간 4분 10초']);
  s.after(15, ['남은 시간 3분 55초']);
  assert.equal(s.page.clicks, 1);
  s.after(15, ['남은 시간 59분 59초']);
  assert.match(s.badge(), /^🟢 지켜보는 중 · 마지막 연장 \d\d:\d\d$/);
});

test('우리 표시의 "마지막 연장 04:00"을 남은 시간으로 읽지 않음', () => {
  const s = screen();                                      // 시각 04:00 → 표시의 시각이 5분 이하처럼 보이는 때
  s.after(15, ['남은 시간 4분']);
  s.after(15, ['남은 시간 1시간']);                          // 연장됨 → 표시에 '마지막 연장 04:00'
  assert.match(s.badge(), /마지막 연장 04:00/);
  s.after(15, []);                                         // 시간 글이 사라짐 → '못 읽음 · 마지막 연장 04:00'
  s.after(120, []);
  s.after(15, []);
  assert.equal(s.page.clicks, 1);
  assert.match(s.badge(), /남은 시간을 못 읽음/);
});

test('남은 시간이 팝업에서만 보여도 네 번째부터 계속 누름', () => {
  const s = screen();
  for (let round = 0; round < 6; round++) {
    s.after(3600, ['로그아웃까지 4분 남음']);
    s.after(15, []);                                       // 누른 뒤 팝업이 닫힘
    for (let i = 0; i < 24; i++) s.after(15, []);          // 실제처럼 15초마다 확인: 6분 동안 시간이 안 보임
  }
  assert.equal(s.page.clicks, 6);
});

test('팝업이 지워지지 않고 숨겨지기만 해도 다음 번에 다시 누름', () => {
  const s = screen();
  const popup = text => ({ textContent: text, offsetParent: {} });
  const gone = text => ({ textContent: text, offsetParent: null, getClientRects: () => [] });
  for (let round = 0; round < 6; round++) {
    s.after(3600, [popup('로그아웃까지 4분 남음')]);
    for (let i = 0; i < 24; i++) s.after(15, [gone('로그아웃까지 4분 남음')]);
  }
  assert.equal(s.page.clicks, 6);
});

test('시간이 계속 낮게 보이면 지금처럼 3번까지만', () => {
  const s = screen();
  for (let i = 0; i < 12; i++) s.after(60, ['남은 시간 4분']);
  assert.equal(s.page.clicks, 3);
  assert.match(s.badge(), /눌렀는데 안 늘어남/);
});

test('잠깐(5분 안) 못 읽은 것으로는 누른 횟수를 되돌리지 않음', () => {
  const s = screen();
  for (let i = 0; i < 3; i++) s.after(60, ['남은 시간 4분']);
  s.after(60, []);
  s.after(15, ['남은 시간 2분']);
  assert.equal(s.page.clicks, 3);
});

test('다른 탭에서 멈추면 이 탭도 누르지 않고, 다시 켜면 누름', () => {
  const s = screen();
  s.change({ sessionKeeperEnabled: { newValue: false } });
  assert.equal(s.badge(), '🔒 연장 멈춤');
  s.after(15, ['남은 시간 4분']);
  assert.equal(s.page.clicks, 0);
  s.change({ sessionKeeperEnabled: { newValue: true } });
  assert.equal(s.page.clicks, 1);
});

test('다른 저장 칸이 바뀐 것은 켜짐/멈춤에 영향 없음', () => {
  const s = screen();
  s.change({ sessionKeeperEnabled: { newValue: false } });
  s.change({ otherKey: { newValue: 1 } });
  s.change({ sessionKeeperEnabled: { newValue: true } }, 'sync');
  s.after(15, ['남은 시간 4분']);
  assert.equal(s.page.clicks, 0);
});

test('확장을 끄거나 다시 불러오면 옛 탭은 멈추고 새로 고침을 알림', () => {
  const s = screen();
  s.chrome.runtime.id = undefined;
  s.after(15, ['남은 시간 4분']);
  assert.equal(s.page.clicks, 0);
  assert.equal(s.stopped(), true);
  assert.match(s.badge(), /새로 고침/);
});

test('확장이 사라져 chrome.runtime 을 읽다 오류가 나도 누르지 않음', () => {
  const s = screen();
  Object.defineProperty(s.chrome, 'runtime', { get() { throw new Error('Extension context invalidated.'); } });
  s.after(15, ['남은 시간 4분']);
  assert.equal(s.page.clicks, 0);
  assert.equal(s.stopped(), true);
});

test('K-에듀파인 숨은 빈 타이머 요소를 제외하고 보이는 남은 시간을 읽음', () => {
  const s = screen('klef.gbe.kr');
  s.page.timers = [
    { textContent: '38:32', offsetParent: {}, getClientRects: () => [{}] },
    { textContent: '', offsetParent: {}, getClientRects: () => [{}], computedStyle: { display: 'block', visibility: 'hidden', opacity: '1' } },
  ];
  s.after(15, []);
  assert.match(s.badge(), /^🟢 K-에듀파인 지켜보는 중/);
  assert.equal(s.page.clicks, 0);
  assert.equal(s.page.events.length, 0);
});

test('K-에듀파인 연장 단추는 Nexacro 용 mousedown+mouseup 으로 누르고 el.click() 은 쓰지 않음', () => {
  const s = screen('klef.gbe.kr');
  s.page.timers = [{ textContent: '4:50', offsetParent: {}, getClientRects: () => [{}] }];
  s.after(15, []);
  assert.equal(s.page.clicks, 0);
  assert.equal(s.page.events.length, 2);
  assert.equal(s.page.events[0].type, 'mousedown');
  assert.equal(s.page.events[0].button, 0);
  assert.equal(s.page.events[0].buttons, 1);
  assert.equal(s.page.events[0].bubbles, true);
  assert.equal(s.page.events[0].clientX, 267);
  assert.equal(s.page.events[0].clientY, 49);
  assert.equal(s.page.events[1].type, 'mouseup');
  assert.equal(s.page.events[1].button, 0);
  assert.equal(s.page.events[1].buttons, 0);
  assert.equal(s.page.events[1].bubbles, true);
  assert.match(s.badge(), /연장 눌렀어요/);
  s.page.timers = [{ textContent: '30:00', offsetParent: {}, getClientRects: () => [{}] }];
  s.after(15, []);
  assert.match(s.badge(), /^🟢 K-에듀파인 지켜보는 중 · 마지막 연장 \d\d:\d\d$/);
  assert.equal(s.page.events.length, 2);
});
