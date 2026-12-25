const assert = require('assert');
const { workspaceDateKey, workspaceMonthGrid, workspaceWeek } = require('../web/workspace.js');

function t(name, fn) { fn(); console.log('ok -', name); }

t('월간 달력은 일요일부터 시작하고 날짜를 빠뜨리지 않음', () => {
  const grid = workspaceMonthGrid('2026-11-12');
  assert.strictEqual(grid[0].date, '2026-11-01');
  assert.strictEqual(grid.length, 35);
  assert.strictEqual(grid.filter(day => day.inMonth).length, 30);
  assert.strictEqual(grid.at(-1).date, '2026-12-05');
});

t('여섯 주가 필요한 달은 42칸', () => {
  const grid = workspaceMonthGrid('2026-08-20');
  assert.strictEqual(grid.length, 42);
  assert.strictEqual(grid[0].date, '2026-07-26');
  assert.strictEqual(grid.at(-1).date, '2026-09-05');
});

t('주간 시간표는 선택한 날이 속한 월요일부터 금요일', () => {
  assert.deepStrictEqual(workspaceWeek('2026-11-29'), [
    '2026-11-23', '2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27',
  ]);
});

t('날짜 문자열 왕복은 현지 날짜를 유지', () => {
  assert.strictEqual(workspaceDateKey('2026-03-01'), '2026-03-01');
});

console.log('4 passed');

// 화면: 오늘이 아니면 "이날", 영어 머리글 없음, 달 단추 낱말, 못 찾은 교시·전체 화면 알림
const { element, load, settle } = require('./fake_dom.js');
async function screen(day) {
  const toasts = [], made = [];
  const main = element('main'), header = element('header'), datePick = element('date');
  datePick.value = day;
  const ids = { datePick };
  let ready;
  const document = {
    getElementById: id => ids[id] || (ids[id] = element(id)), querySelector: s => (s === 'header' ? header : main),
    createElement: tag => { const e = element(tag); made.push(e); return e; }, addEventListener: (n, f) => { if (n === 'DOMContentLoaded') ready = f; },
    body: element('body'), documentElement: { requestFullscreen: async () => { throw new Error('denied'); } },
  };
  load('workspace.js', {
    document, window: {}, toast: m => toasts.push(m), MutationObserver: class { observe() {} disconnect() {} }, setTimeout: f => f(),
    fetch: async () => ({ ok: true, json: async () => ({ days: { [day]: [] }, periods: [{ no: 1, start: '00:00', end: '23:59' }] }) }),
  });
  ready(); await settle();
  const [nav, panel] = made;
  const click = async (where, selector, dataset) => { await where.listeners.click({ target: { closest: s => (s === selector ? { dataset } : null) } }); await settle(); };
  return { nav, panel, toasts, click };
}
(async () => {
  const today = await screen(workspaceDateKey(new Date()));
  assert.ok(today.panel.innerHTML.includes('오늘 시간표') && today.panel.innerHTML.includes('지금 1교시'));
  const other = await screen('2026-01-05');
  assert.ok(other.panel.innerHTML.includes('이날 시간표'));
  assert.ok(!/지금 1교시|TODAY|SCHEDULE|오늘 시간표/.test(other.panel.innerHTML));
  await other.click(other.nav, '[data-workspace-tab]', { workspaceTab: 'month' });
  assert.ok(other.panel.innerHTML.includes('‹ 지난달') && other.panel.innerHTML.includes('다음 달 ›') && !other.panel.innerHTML.includes('CALENDAR'));
  await other.click(other.nav, '[data-workspace-tab]', { workspaceTab: 'week' });
  assert.ok(!other.panel.innerHTML.includes('WEEKLY'));
  await other.click(other.panel, '[data-pick-date]', { pickDate: '2026-01-05', pickPeriod: '4' });
  assert.strictEqual(other.toasts.at(-1), '그 교시 수업을 못 찾았어요 — 위에서 골라 주세요');
  await other.click(other.nav, '#workspaceFullscreen', {});
  assert.strictEqual(other.toasts.at(-1), '전체 화면으로 못 바꿨어요 — F11 을 눌러 주세요');
  console.log('ok - 작업공간 화면 문구·알림');
})().catch(e => { console.error(e); process.exitCode = 1; });
