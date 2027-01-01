const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'extension', 'absence-workflow.js'), 'utf8');
const functionSource = source.match(/async function processSelectedAbsenceWorkOnNeis\([\s\S]*?\n}\n/)[0];

function makeListContext(row) {
  const listAppId = 'edu/sa/eds/eaa/ae/eds_eaaae02_m01';
  const values = {
    ousExperLrnRltId: 'application-1', experLrnBgngDt: '20261230', experLrnEndDt: '20261230',
    eduActPrcsStsNm: row.status, atrzStsNm: row.approval_status, atrzStsCd: row.approval_status_code || '',
    stuFlnm: '학생', clsNm: '1학년 1반', experLrnPlaceNm: '장소', experLrnScNm: '',
  };
  const dataset = { getRowCount: () => 1, getValue: (_row, column) => values[column] ?? '' };
  const grid = { uuid: 'list-grid' };
  const list = {
    app: { id: listAppId },
    lookup(id) {
      if (id === 'grdMain') return grid;
      if (id === 'dsStdntListForRlt') return dataset;
      if (id === 'btnSearch') return { click() {} };
      return null;
    },
  };
  let clock = 0;
  const entries = [];
  const context = vm.createContext({
    window: { cpr: { core: { Platform: { INSTANCE: { getAllRunningAppInstances: () => [list] } } } } },
    document: { visibilityState: 'visible', querySelectorAll: () => [], getElementById: () => ({ getBoundingClientRect: () => ({ width: 10, height: 10 }) }) },
    getComputedStyle: () => ({ visibility: 'visible', display: 'block' }),
    performance: {
      now: () => clock,
      setResourceTimingBufferSize() {},
      clearResourceTimings() { entries.length = 0; },
      getEntriesByType: () => entries,
    },
    location: { href: 'https://school.neis.go.kr/' },
    URL,
    Date: class extends Date { static now() { return clock; } },
    setTimeout: (callback, ms) => { clock += ms; callback(); return 1; },
    clearTimeout() {},
    cpr: { events: { CValueChangeEvent: class {} } },
  });
  context.performance.now = () => clock;
  // The fake list produces the same completed read-only lookup signal as NEIS.
  list.lookup = new Proxy(list.lookup, {
    apply(target, thisArg, args) {
      if (args[0] === 'btnSearch') return { click() { entries.push({ startTime: clock, responseEnd: 1, name: 'https://school.neis.go.kr/eds_eaa_ae02_002.do' }); } };
      return Reflect.apply(target, thisArg, args);
    },
  });
  return context;
}

test('실행 함수만 새 VM에 넣어도 접수취소 보고서 상태를 안전하게 거절한다', async () => {
  const context = makeListContext({ status: '접수취소', approval_status: '상신취소' });
  const isolatedProcess = vm.runInContext(`(${functionSource})`, context);
  const result = await isolatedProcess({
    monthStart: '2026-12-01', monthEnd: '2026-12-31',
    batches: [{ kind: '체험학습보고서', applicationIds: ['application-1'], approvers: ['결재자'] }],
  });
  assert.match(result.errors[0], /선택한 신청의 처리 상태가 바뀌었습니다/);

  // Recreating the old out-of-scope helper arrangement makes the exact isolated invocation fail.
  const brokenSource = functionSource.replace(/    function isEligibleAbsenceWorkRow\([\s\S]*?\n    }\n    function hasSubmittedApprovalCode\([\s\S]*?\n    }\n/, '');
  const broken = vm.runInContext(`(${brokenSource})`, context);
  const reverted = await broken({
    monthStart: '2026-12-01', monthEnd: '2026-12-31',
    batches: [{ kind: '체험학습보고서', applicationIds: ['application-1'], approvers: ['결재자'] }],
  });
  assert.match(reverted.errors[0], /isEligibleAbsenceWorkRow is not defined/);
});

test('상신 완료 판정은 코드 1·4만 인정한다', () => {
  assert.match(functionSource, /\["1", "4"\]\.includes\(row\.approval_status_code\)/);
});
