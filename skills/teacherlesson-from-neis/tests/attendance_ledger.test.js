// teacherlesson-from-neis 출결부 읽기 시험 (T284)
//
// 가짜 출결관리 화면과 가짜 학생('학생A' 등)만 쓴다. NEIS·크롬·네트워크는 쓰지 않는다.
// 실행: skills/teacherlesson-from-neis 폴더에서  node --test tests/attendance_ledger.test.js
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const EXTENSION = path.join(__dirname, '..', 'extension');
const source = (name) => fs.readFileSync(path.join(EXTENSION, name), 'utf8');
const { readAttendanceLedgerOnNeis, buildAttendanceLedger, linkAttendanceLedger } = require('../extension/attendance-ledger.js');
const { compareAttendance } = require('../extension/attendance-compare.js');

const APP_ID = 'edu/sw/els/srg/aa/els_srgaa01_m02';
const plain = (value) => JSON.parse(JSON.stringify(value));

const ROWS = [
  { chgClsNo: '1', stuFlnm: '학생A', chulgyul2: '♡', chulgyul3: ' ＠ ', residentNo: '읽으면 안 됨' },
  { chgClsNo: '2', stuFlnm: '학생B', chulgyul5: '△' },
];
const EVENTS = [
  { shfYmd: '20261009', ddcDdScCd: '1' },
  { shfYmd: '20261012', ddcDdScCd: '2' },
  { shfYmd: '20261001', ddcDdScCd: '0' },
];

// 화면에서 불린 것을 calls 에 모두 적는 가짜 출결관리.
function fakeNeis(options = {}) {
  const calls = [];
  const readColumns = new Set();
  const state = { apps: [], opened: 0 };
  const rowsAfter = options.rows ?? ROWS;
  const eventsAfter = options.events ?? EVENTS;

  function dataset(name, initial) {
    let rows = initial;
    return {
      set(value) { rows = value; },
      getRowCount: () => rows.length,
      getValue: (row, column) => { readColumns.add(column); return rows[row]?.[column]; },
      clear() { calls.push(`${name}.clear`); if (!options.clearFails) rows = []; },
      isModified: () => Boolean(options.unsaved),
    };
  }

  function makeAttendanceApp() {
    state.opened += 1;
    const generation = state.opened;
    const students = dataset('students', [{ chgClsNo: '9', stuFlnm: '앞달학생', chulgyul1: '♥' }]);
    const events = dataset('events', []);
    const fin = { atteFinYn: 'Y' };
    const search = { ayr: '2026', grd: '3', clsCd: '02', ocrnMm: '09', ...options.search };
    const combo = { value: '09', selectItemByValue(value) { calls.push(`combo.select:${value}`); this.value = value; search.ocrnMm = options.ocrnMm ?? value; } };
    const controls = {
      cmbMm: combo,
      btnSelect: {
        click() {
          calls.push('btnSelect.click');
          if (options.alert && (options.alertTimes ?? 99) >= generation) {
            state.apps.push(alertApp(options.alert));
            return;
          }
          if (options.noResponse) return;
          students.set(rowsAfter);
          events.set(eventsAfter);
          fin.atteFinYn = options.fin ?? 'N';
          if (options.classChanges) search.clsCd = '03';
        },
      },
      dsSelectMonthAtted: students,
      dsSelectmonthEventd: events,
      dmFinInfo: { getValue: (key) => fin[key], setValue(key, value) { calls.push(`fin.set:${key}=${value}`); fin[key] = value; } },
      dmSearch: { getValue: (key) => search[key] },
    };
    return {
      app: { id: APP_ID },
      lookup: (id) => controls[id] ?? { click() { calls.push(`${id}.click`); } },
      getAllDataControls: () => [students, events],
    };
  }

  function alertApp(message) {
    const instance = {
      app: { id: 'app/cmn/alert' },
      getContainer: () => ({
        getAllRecursiveChildren: () => [
          { type: 'output', value: message },
          { type: 'button', id: 'btnConfirm', click() { calls.push('alert.confirm'); state.apps = state.apps.filter((a) => a !== instance); } },
        ],
      }),
    };
    return instance;
  }

  const index = {
    app: { id: 'app/com/main/Index' },
    callAppMethod(method, [menu]) { calls.push(`${method}:${menu}`); state.apps.push(makeAttendanceApp()); },
    lookup: () => ({
      getTabItems: () => [{ text: '출결관리' }, { text: '결석신고서관리' }],
      removeTabItem(item) {
        calls.push(`removeTab:${item.text}`);
        state.apps = state.apps.filter((a) => a.app.id !== APP_ID);
      },
    }),
  };
  state.apps.push(index);
  if (options.alreadyOpen) state.apps.push(makeAttendanceApp());
  const window = { cpr: { core: { Platform: { INSTANCE: { getAllRunningAppInstances: () => state.apps } } } } };
  return { window, calls, readColumns, state };
}

// 실제 주입처럼 함수 글만 새 곳에 옮겨 돌린다(바깥 이름을 쓰면 여기서 실패한다). 기다림은 바로 지나간다.
async function read(neis, month = '2026-10') {
  const context = vm.createContext({ window: neis.window, setTimeout: (done) => { done(); } });
  const injected = vm.runInContext(`(${readAttendanceLedgerOnNeis.toString()})`, context);
  return plain(await injected({ month }));
}

test('고른 달을 읽어 번호·이름·기호·쉬는 날·마감 여부를 담고, 모르는 기호는 그대로 넘긴다', async () => {
  const neis = fakeNeis();
  const result = await read(neis);
  assert.deepEqual(result, {
    ok: true,
    ledger: {
      month: '2026-10',
      students: [
        { number: '1', student: '학생A', days: { '2026-10-02': '♡', '2026-10-03': '＠' } },
        { number: '2', student: '학생B', days: { '2026-10-05': '△' } },
      ],
      holidays: ['2026-10-09', '2026-10-12'],
      closed: false,
    },
  });
  assert.ok(!JSON.stringify(result).includes('앞달학생'));
  assert.ok(!neis.readColumns.has('residentNo'), '필요 없는 칸은 읽지 않는다');
});

test('마감된 달이면 closed 로 담는다', async () => {
  assert.equal((await read(fakeNeis({ fin: 'Y' }))).ledger.closed, true);
});

test('나이스에 쓰는 호출이 없다: 열기·달 고르기·화면 값 비우기·조회뿐', async () => {
  const neis = fakeNeis({ alreadyOpen: true });
  await read(neis);
  assert.deepEqual(neis.calls, [
    'removeTab:출결관리',
    'doOpenMenuToMdi:AMELS40057',
    'combo.select:10',
    'students.clear',
    'events.clear',
    'fin.set:atteFinYn=',
    'btnSelect.click',
  ]);
  const code = source('attendance-ledger.js');
  for (const word of ['btnSave', 'rdbAtteScCd', 'rdbAllChk', 'cell-click', 'btnSubmit', 'btnAtteFin', '.send(', '.setCheckRowIndex']) {
    assert.ok(!code.includes(word), word);
  }
});

test('앞 달 자료가 남으면 저장할 것을 돌려주지 않는다', async () => {
  const stuck = await read(fakeNeis({ clearFails: true }));
  assert.equal(stuck.ok, false);
  assert.match(stuck.error, /비우지 못해/);
  const silent = await read(fakeNeis({ noResponse: true }));
  assert.equal(silent.ok, false);
  assert.match(silent.error, /끝나지 않았/);
  assert.equal(silent.ledger, undefined);
});

test('다른 달·다른 학년도·다른 반이면 멈춘다', async () => {
  const cases = [
    [{ ocrnMm: '09' }, /조회된 달이 달라/],
    [{ events: [{ shfYmd: '20260925', ddcDdScCd: '1' }] }, /다른 달/],
    [{ search: { ayr: '2025' } }, /학년도/],
    [{ classChanges: true }, /반이 바뀌/],
  ];
  for (const [options, message] of cases) {
    const result = await read(fakeNeis(options));
    assert.equal(result.ok, false, JSON.stringify(options));
    assert.match(result.error, message);
  }
  // 1·2월은 앞 해 학년도
  const january = await read(fakeNeis({ events: [], search: { ayr: '2026' } }), '2027-01');
  assert.equal(january.ok, true, january.error);
});

test('자료권한(CM000) 알림이면 출결관리 탭만 닫고 한 번 다시 연다', async () => {
  const once = fakeNeis({ alert: '자료권한이 존재하지 않습니다.[CM000]', alertTimes: 1 });
  assert.equal((await read(once)).ok, true);
  assert.deepEqual(once.calls.filter((c) => /removeTab|doOpenMenu|alert/.test(c)),
    ['doOpenMenuToMdi:AMELS40057', 'alert.confirm', 'removeTab:출결관리', 'doOpenMenuToMdi:AMELS40057']);

  const always = fakeNeis({ alert: '자료권한이 존재하지 않습니다.[CM000]' });
  const result = await read(always);
  assert.equal(result.ok, false);
  assert.match(result.error, /다시 로그인/);
  assert.equal(always.state.opened, 2);

  const other = await read(fakeNeis({ alert: '조회할 수 없습니다.' }));
  assert.match(other.error, /조회할 수 없습니다/);
});

test('저장하지 않은 것이 있으면 탭을 닫지 않고 멈춘다', async () => {
  const neis = fakeNeis({ alreadyOpen: true, unsaved: true });
  const result = await read(neis);
  assert.equal(result.ok, false);
  assert.match(result.error, /저장하지 않은/);
  assert.deepEqual(neis.calls, []);
});

test('이름 칸을 못 찾거나 표시가 있는 줄의 번호가 비면 멈춘다', async () => {
  assert.match((await read(fakeNeis({ rows: [{ chgClsNo: '1', chulgyul1: '♡' }] }))).error, /이름 칸/);
  assert.match((await read(fakeNeis({ rows: [ROWS[0], { stuFlnm: '학생B', chulgyul1: '♡' }] }))).error, /번호나 이름/);
  assert.equal((await read(fakeNeis({ rows: [...ROWS, {}] }))).ledger.students.length, 2);
});

test('buildAttendanceLedger: 비교에 필요한 칸만 남기고 이상한 값은 버린다', () => {
  const ledger = buildAttendanceLedger({
    month: '2026-10', closed: 'Y', extra: 1,
    holidays: ['2026-10-09', '2026-11-01', 3],
    students: [
      { number: '01', student: '학생A', phone: '000-0000', days: { '2026-10-02': '♡', '2026-09-02': '♥', '2026-10-03': '' } },
      { number: 'x', student: '학생B', days: {} },
    ],
  });
  assert.deepEqual(ledger, {
    month: '2026-10', closed: false, holidays: ['2026-10-09'],
    students: [{ number: '1', student: '학생A', class_name: '', days: { '2026-10-02': '♡' } }],
  });
  assert.equal(buildAttendanceLedger({ month: '2026-13', students: [] }), null);
  assert.equal(buildAttendanceLedger({ month: '2026-10', students: [] }), null);
});

const app = (number, student, extra = {}) => ({
  number, student, class_name: '3-2', date: '2026-10-02', end_date: '2026-10-02', kind: '질병결석', status: '접수', approval_status: '완결', ...extra,
});
const ledgerOf = (...students) => buildAttendanceLedger({ month: '2026-10', students });
const compare = (ledger, applications) => compareAttendance({
  month: ledger.month, ledger: ledger.students, holidays: ledger.holidays,
  applications: applications.map((row) => ({ ...row, application_type: '결석 신고' })),
});

test('번호+이름으로 이어 맞춰 보기에 그대로 쓰인다', () => {
  const applications = [app('1', '학생A')];
  const { ledger } = linkAttendanceLedger(ledgerOf({ number: '1', student: '학생A', days: { '2026-10-02': '♡' } }), [applications]);
  assert.equal(ledger.students[0].class_name, '3-2');
  const result = compare(ledger, applications);
  assert.equal(result.matched, 1);
  assert.deepEqual(result.rows, []);
});

test('같은 이름이 둘이면 번호로 가른다. 번호가 다른 신청은 이름만으로 맞추지 않는다', () => {
  const twins = [app('1', '학생A'), app('2', '학생A')];
  const { ledger } = linkAttendanceLedger(ledgerOf(
    { number: '1', student: '학생A', days: { '2026-10-02': '♡' } },
    { number: '2', student: '학생A', days: {} },
  ), [twins]);
  const result = compare(ledger, twins);
  assert.equal(result.matched, 1);
  assert.deepEqual(result.rows.map((row) => [row.class_name, row.result]), [['3-2 2번', '출결부에 없음']]);

  const stranger = [app('7', '학생B'), app('1', '학생A')];
  const linked = linkAttendanceLedger(ledgerOf(
    { number: '1', student: '학생A', days: {} }, { number: '3', student: '학생B', days: {} },
  ), [stranger]).ledger;
  assert.equal(compare(linked, [stranger[0]]).rows[0].result, '학생을 못 찾음');
});

test('신청서와 번호·이름이 하나도 안 맞으면 다른 반으로 보고 멈춘다', () => {
  const result = linkAttendanceLedger(ledgerOf({ number: '1', student: '학생Z', days: {} }), [[app('1', '학생A')]]);
  assert.match(result.error, /다른 반/);
  assert.equal(result.ledger, undefined);
});

// ---- background 저장 ----

function anything() {
  const target = function stub() {};
  return new Proxy(target, {
    get: (object, key) => (key === 'then' ? undefined : key in object && key !== 'name' && key !== 'length' ? object[key] : (object[key] = anything())),
    apply: () => undefined,
  });
}

function loadBackground() {
  const store = {};
  const chrome = anything();
  chrome.runtime.connectNative = () => anything();   // 지비톡 빠른 저장 연결(이 시험과 무관)
  chrome.storage.local = {
    get: async (key) => ({ [key]: store[key] }),
    set: async (value) => { Object.assign(store, plain(value)); },
    remove: async () => {},
  };
  const context = vm.createContext({ chrome, console, setTimeout: () => 0, clearTimeout: () => {} });
  context.importScripts = (name) => vm.runInContext(source(name), context, { filename: name });
  vm.runInContext(source('background.js'), context, { filename: 'background.js' });
  return { save: async (payload) => plain(await context.storeStudentStatus(payload)), status: () => store.teacherlessonNeisStudentStatus };
}

const payload = (extra = {}) => ({
  as_of: '2026-10-20', attendance: [], experiential_applications: [], late_early_applications: [],
  absence_applications: [{ student: '학생A', number: '1', class_name: '3-2', start_date: '2026-10-02', end_date: '2026-10-02', kind: '질병결석', stuInvlNo: '비밀' }],
  ...extra,
});
const raw = (month, student = '학생A') => ({ month, students: [{ number: '1', student, days: { [`${month}-02`]: '♡' } }], holidays: [], closed: true });

test('저장: 출결부를 담고, 다음에 못 읽거나 다른 반이면 앞의 것을 덮지 않는다', async () => {
  const background = loadBackground();
  const first = await background.save(payload({ attendance_ledger: raw('2026-10') }));
  assert.equal(first.ledger_month, '2026-10');
  assert.equal(first.ledger_closed, true);
  assert.equal(background.status().attendanceLedger.students[0].class_name, '3-2');
  assert.equal(background.status().absenceApplications[0].number, '1');
  assert.ok(!JSON.stringify(background.status()).includes('비밀'));

  const failed = await background.save(payload({ errors: ['출결부: 조회 실패'] }));
  assert.equal(failed.ledger_month, '');
  assert.equal(background.status().attendanceLedger.month, '2026-10');

  const other = await background.save(payload({ attendance_ledger: raw('2026-11', '학생Z') }));
  assert.match(other.ledger_error, /다른 반/);
  assert.equal(other.ledger_month, '');
  assert.equal(background.status().attendanceLedger.month, '2026-10');
  assert.ok(background.status().errors.some((error) => /다른 반/.test(error)));
});

// ---- 팝업 연결 ----

async function runStudentImport({ month, ledgerResult }) {
  const scripts = [];
  const messages = [];
  const elements = new Map();
  const element = () => new Proxy({ value: '', textContent: '', style: {}, dataset: {} }, {
    get: (target, key) => (key in target ? target[key] : () => (key === 'querySelectorAll' ? [] : null)),
  });
  const document = {
    querySelector(selector) { if (!elements.has(selector)) elements.set(selector, element()); return elements.get(selector); },
    createElement: element,
  };
  const chrome = {
    storage: { local: { get: async () => ({}), set: async () => {}, remove: async () => {} }, onChanged: { addListener() {} } },
    action: { setBadgeText: async () => {} },
    tabs: { query: async () => [{ id: 1, url: 'https://x.neis.go.kr/' }], create() {} },
    runtime: { getURL: (p) => p, sendMessage: async (message) => { messages.push(plain(message)); return { ok: true, ledger_month: message.payload.attendance_ledger?.month || '' }; } },
    scripting: {
      executeScript: async ({ func, args }) => {
        scripts.push({ name: func.name, args: plain(args[0]) });
        if (func.name === 'collectStudentStatusOnNeis') return [{ result: { ok: true, errors: [], payload: { as_of: '2026-10-20' } } }];
        return [{ result: ledgerResult }];
      },
    },
  };
  class FakeDate extends Date { constructor(...args) { super(...(args.length ? args : [2026, 9, 20, 12])); } }
  const context = vm.createContext({ document, chrome, console, Date: FakeDate });
  vm.runInContext(source('attendance-ledger.js'), context);
  vm.runInContext(source('popup.js'), context);
  elements.get('#monthInput').value = month;
  await vm.runInContext('runStudentImport()', context);
  return { scripts, messages, status: elements.get('#status').textContent };
}

test('학생 현황 조회 한 번에 신청서 다음으로 고른 달 출결부를 읽는다', async () => {
  const run = await runStudentImport({ month: '2026-09', ledgerResult: { ok: true, ledger: raw('2026-09') } });
  assert.deepEqual(run.scripts.map((s) => s.name), ['collectStudentStatusOnNeis', 'readAttendanceLedgerOnNeis']);
  // 결석신고 조회는 고른 달부터 이번 달까지
  assert.equal(run.scripts[0].args.monthStart, '2026-09-01');
  assert.equal(run.scripts[0].args.monthEnd, '2026-10-31');
  assert.deepEqual(run.scripts[1].args, { month: '2026-09' });
  assert.equal(run.messages[0].payload.attendance_ledger.month, '2026-09');
  assert.match(run.status, /9월 출결부 읽음/);
});

test('출결부를 못 읽어도 학생 현황은 저장하고 까닭을 말한다', async () => {
  const run = await runStudentImport({ month: '2026-10', ledgerResult: { ok: false, error: '고른 달과 조회된 달이 달라요.' } });
  assert.equal(run.messages.length, 1);
  assert.equal(run.messages[0].payload.attendance_ledger, undefined);
  assert.match(run.messages[0].payload.errors.join(), /출결부: 고른 달/);
  assert.match(run.status, /출결부: 고른 달과 조회된 달이 달라요/);
  assert.doesNotMatch(run.status, /출결부 읽음/);
});

test('popup.html 은 attendance-ledger.js 를 popup.js 보다 먼저 불러온다', () => {
  const html = source('popup.html');
  assert.ok(html.indexOf('attendance-ledger.js') > 0 && html.indexOf('attendance-ledger.js') < html.indexOf('popup.js'));
});
