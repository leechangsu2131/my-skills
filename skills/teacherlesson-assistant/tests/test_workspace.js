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
