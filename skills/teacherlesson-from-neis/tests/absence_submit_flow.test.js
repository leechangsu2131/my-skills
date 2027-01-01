// 나이스에 넣는 함수 하나만 떼어, 가짜 나이스에서 저장 → 접수 → 승인요청 → 상신을 끝까지 돌린다.
// 창의 글과 순서는 2026-12-30 실제 나이스 한 건에서 본 것(ISSUE-019). 이름·내용은 모두 지어낸 것.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const file = path.join(__dirname, '..', 'extension', 'absence-workflow.js');
const loaded = vm.createContext({});
vm.runInContext(fs.readFileSync(file, 'utf8'), loaded);
// executeScript 처럼 함수 글자만 가져간다. 함수 밖의 이름은 하나도 따라가지 않는다.
const injected = vm.runInContext('processSelectedAbsenceWorkOnNeis.toString()', loaded);

const KINDS = {
  결석신고: { app: 'eds_eaaae03', list: 'dsStdntListForAbe', detail: 'dsStdntListForAbe', id: 'abeDclrId', start: 'abeBgngDt', end: 'abeEndDt', url: 'eds_eaa_ae03_002.do' },
  체험학습신청서: { app: 'eds_eaaae01', list: 'dsStdntListForAply', detail: 'dsStdntDtlForAply', id: 'ousExperLrnAplyId', start: 'experLrnBgngDt', end: 'experLrnEndDt', url: 'eds_eaa_ae01_002.do' },
  체험학습보고서: { app: 'eds_eaaae02', list: 'dsStdntListForRlt', detail: 'dsStdntDtlForRlt', id: 'ousExperLrnRltId', start: 'experLrnBgngDt', end: 'experLrnEndDt', url: 'eds_eaa_ae02_002.do' },
};

function fakeNeis(kind, { status, approval, code, afterSubmit = { atrzStsNm: '상신(진행)', atrzStsCd: '1' } }) {
  const K = KINDS[kind];
  const log = [];
  const apps = [];
  const entries = [];
  let clock = 1000;
  const table = (rows) => ({
    rows,
    getRowCount: () => rows.length,
    getValue: (row, column) => rows[row]?.[column],
    setValue: (row, column, value) => { rows[row][column] = value; },
    getRowData: (row) => rows[row],
  });
  const open = (id, controls) => {
    const app = { app: { id }, lookup: (name) => controls[name] ?? null, controls };
    apps.push(app);
    return app;
  };
  const close = (app) => apps.splice(apps.indexOf(app), 1);
  const dialog = (type, message, onOk = () => {}) => {
    const app = open(`app/cmn/${type}`, {});
    app.getContainer = () => ({ getAllRecursiveChildren: () => [
      { type: 'output', value: message },
      { type: 'button', id: 'btnConfirm', value: '확인', click() { log.push(`확인: ${message}`); close(app); onOk(); } },
    ] });
  };
  const button = (name, click) => ({ click() { log.push(name); click(); }, value: name, visible: true, enabled: true });

  const make = (id, extra) => ({
    [K.id]: id, stuFlnm: `학생${id}`, clsNm: '1학년 1반', [K.start]: '20270104', [K.end]: '20270104',
    experLrnPlaceNm: '장소', experLrnScNm: '현장체험학습', abeRsnCn: '감기', abeDclrScCd: '01', shlOpiCn: '',
    eduActPrcsStsNm: status, atrzStsNm: approval, atrzStsCd: code, chk: '0', ...extra,
  });
  // 둘째 줄은 고르지 않은 다른 신청이다. 끝까지 그대로여야 한다.
  const server = [make('A', {}), make('B', { eduActPrcsStsNm: '접수', atrzStsNm: '미상신', atrzStsCd: '00' })];
  const listData = table([]);
  let checked = [];
  const periods = table([{ experBgngYmd: '20270104', halfScCd: '1', ousExperLrnBgngPir: '', ousExperLrnEndPir: '' }]);

  const openDetail = (row) => {
    const target = server[row];
    let saved = false;
    const receive = () => dialog('confirm', '접수 하시겠습니까?', () => { target.eduActPrcsStsNm = '접수'; dialog('alert', '접수 하였습니다.'); });
    const detail = open(`edu/sa/eds/eaa/ae/${K.app}_p01`, {
      [K.detail]: table([target]),
      dsReqsDtl: periods,
      cmbEduActPrcsStsCd: { value: '01' },
      cmbAbeDclrScCd: { value: '01' },
      btnUpdateSave: button('접수 저장', receive),
      btnSave: button('저장', () => dialog('confirm', '저장 하시겠습니까?', () => { saved = periods.rows[0].ousExperLrnBgngPir === '99'; dialog('alert', '저장 하였습니다.'); })),
      btnUpdate: button('접수', () => (saved ? receive() : dialog('alert', '저장 후 접수 하시기 바랍니다.'))),
      btnCancel: { click: () => close(detail) },
    });
    if (kind !== '결석신고') dialog('alert', "상세조회 시 조회되는 '신청일수/누적일수'가 상이할 수 있습니다.");
  };

  const openDraft = () => {
    const line = table([{ userNm: '기안자', atrzScNm: '기안', atrzScCd: '1', atrzSeqSn: '0' }]);
    const draft = open('edu/cm/wam/woa/pm/wam_woapm07_p00', {
      ipbDoctNm: { value: '문서' },
      dsSancr: line,
      btnSelectSancr: button('결재자 지정', () => {
        const people = [{ userNm: '검토자' }, { userNm: '결재자' }];
        const found = table([]);
        const chosen = table([{ ...line.rows[0] }]);
        const role = { value: '2' };
        const name = { value: '' };
        let picked = -1;
        const picker = open('edu/cm/wam/woa/pm/wam_woapm07_p04', {
          dsMain: found, dsParam: chosen, rdbCn: role, userNm: name,
          grdUserListFrom: { uuid: 'from', selectRows: ([row]) => { picked = row; } },
          grdUserListTo: { setCheckRowIndex() {}, getCheckRowIndices: () => [] },
          btnSearch: { click: () => { found.rows.splice(0, found.rows.length, ...people.filter((one) => one.userNm === name.value)); } },
          btn1: { click: () => chosen.rows.push({ userNm: found.rows[picked].userNm, atrzScCd: role.value, atrzScNm: { 2: '결재', 7: '검토' }[role.value], atrzSeqSn: String(chosen.rows.length) }) },
          btn15: { click() {} },
          btn4: button('결재선 저장', () => { line.rows.splice(0, line.rows.length, ...chosen.rows); close(picker); }),
        });
      }),
      btnDrft: button('상신', () => dialog('confirm', '상신하겠습니까?', () => {
        for (const row of checked) Object.assign(server[row], afterSubmit);
        close(draft);
        dialog('alert', '상신을 완료하였습니다.');
      })),
    });
  };

  open(`edu/sa/eds/eaa/ae/${K.app}_m01`, {
    [K.list]: listData,
    dtAbeBgngYmd: { value: '' }, dtAbeEndYmd: { value: '' },
    grdMain: {
      uuid: 'list', selectRows() {}, redraw() {},
      clearAllCheck: () => { checked = []; },
      setCheckRowIndex: (row, on) => { checked = on ? [...new Set([...checked, row])] : checked.filter((one) => one !== row); },
      getCheckRowIndices: () => checked,
      dispatchEvent: (event) => openDetail(event.rowIndex),
    },
    btnSearch: { click: () => {
      listData.rows.splice(0, listData.rows.length, ...server.map((row) => ({ ...row })));
      entries.push({ startTime: clock, responseEnd: clock + 1, name: `https://x/${K.url}` });
    } },
    btnUpdateCancel3: button('승인요청', () => dialog('confirm', '승인요청 하시겠습니까?', openDraft)),
  });

  const box = { getBoundingClientRect: () => ({ width: 10, height: 10 }) };
  const cpr = { core: { Platform: { INSTANCE: { getAllRunningAppInstances: () => [...apps] } } }, events: {
    CValueChangeEvent: class {},
    CGridMouseEvent: class { constructor(_type, detail) { Object.assign(this, detail); } },
  } };
  const context = vm.createContext({
    window: { cpr, confirm: () => false }, cpr, URL, location: { href: 'https://x/' },
    document: { visibilityState: 'visible', querySelectorAll: () => [], getElementById: () => box },
    getComputedStyle: () => ({ visibility: 'visible', display: 'block' }),
    performance: { now: () => clock, setResourceTimingBufferSize() {}, clearResourceTimings() { entries.length = 0; }, getEntriesByType: () => entries },
    Date: { now: () => clock },
    setTimeout: (done, ms) => { clock += ms; done(); },
  });
  const run = async () => JSON.parse(JSON.stringify(await vm.runInContext(`(${injected})`, context)({
    monthStart: '2027-01-01', monthEnd: '2027-01-31',
    batches: [{ kind, applicationIds: ['A'], approvers: ['검토자', '결재자'], absenceCategoryCodes: { A: '01' }, teacherReasons: { A: '' } }],
  })));
  const pressed = () => log.filter((line) => !line.startsWith('확인: '));
  return { run, pressed, server, periods, apps };
}

const SUBMIT = ['승인요청', '결재자 지정', '결재선 저장', '상신'];

for (const [name, kind, state, before, receipts] of [
  ['다시 온 신청서', '체험학습신청서', { status: '접수취소', approval: '상신취소', code: '2' }, ['저장', '접수'], 1],
  ['접수대기 신청서', '체험학습신청서', { status: '접수대기', approval: '미상신', code: '00' }, ['저장', '접수'], 1],
  ['접수대기 결석신고서', '결석신고', { status: '접수대기', approval: '미상신', code: '00' }, ['접수 저장'], 1],
  ['접수대기 보고서', '체험학습보고서', { status: '접수대기', approval: '미상신', code: '00' }, ['저장', '접수'], 1],
  ['접수·미상신 신청서', '체험학습신청서', { status: '접수', approval: '미상신', code: '00' }, [], 0],
  ['접수·미상신 결석신고서', '결석신고', { status: '접수', approval: '미상신', code: '00' }, [], 0],
  ['회수한 신청서', '체험학습신청서', { status: '접수', approval: '상신취소', code: '2' }, [], 0],
]) {
  test(`끝까지: ${name} — 단추를 한 번씩, 고른 건만 상신`, async () => {
    const neis = fakeNeis(kind, state);
    const other = { ...neis.server[1] };
    const report = await neis.run();
    assert.deepEqual(report.errors, []);
    assert.deepEqual(neis.pressed(), [...before, ...SUBMIT]);
    assert.equal(report.receiptIds.length, receipts);
    assert.deepEqual(report.submittedIds, [`${kind}:A`]);
    assert.equal(neis.server[0].atrzStsCd, '1');
    assert.deepEqual(neis.server[1], other);
    assert.equal(neis.apps.length, 1, '목록 말고 남은 창이 없어야 한다');
    if (before.includes('저장')) assert.equal(neis.periods.rows[0].ousExperLrnBgngPir, '99');
  });
}

test('상신 완료 알림이 떠도 다시 읽은 결재상태가 상신취소 그대로면 성공이라 하지 않는다', async () => {
  const neis = fakeNeis('체험학습신청서', { status: '접수취소', approval: '상신취소', code: '2', afterSubmit: {} });
  const report = await neis.run();
  assert.deepEqual(report.submittedIds, []);
  assert.match(report.errors.join(), /승인요청 상태를 NEIS 목록에서 확인하지 못했습니다/);
  assert.equal(neis.pressed().filter((name) => name === '상신').length, 1);
});

for (const [kind, status, approval] of [
  ['결석신고', '접수취소', '상신취소'], ['결석신고', '접수', '상신취소'],
  ['체험학습보고서', '접수취소', '미상신'], ['체험학습보고서', '접수', '상신취소'],
  ['체험학습신청서', '접수', '완결'], ['체험학습신청서', '접수', '상신(진행)'],
]) {
  test(`막기: ${kind} ${status}/${approval} 은 아무 단추도 누르지 않는다`, async () => {
    const neis = fakeNeis(kind, { status, approval, code: '2' });
    const report = await neis.run();
    assert.deepEqual(neis.pressed(), []);
    assert.match(report.errors.join(), /처리 상태가 바뀌었습니다/);
  });
}
