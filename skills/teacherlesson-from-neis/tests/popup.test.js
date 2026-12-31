// teacherlesson-from-neis extension/popup.js 의 최상위 함수 시험 (T15)
//
// popup.js 는 불러오는 순간 document.querySelector 로 화면 요소를 잡고 chrome.storage 를 읽는다.
// 그래서 가짜 document·chrome·Date 를 넣은 node:vm 안에서 파일 전체를 그대로 돌린다(소스는 고치지 않음).
// 시험 대상: 순수 함수(normalizeProfileKind·normalizeApproverNames·sanitizeApprovalProfiles·
// buildApprovalBatches·localMonth)와, 가짜 화면 요소만으로 확인되는 updateAbsenceSelection·
// updateCandidateProfileLabels·setAbsenceSelection.
// 대상이 아닌 것: collectOnNeisPage·collectStudentStatusOnNeis·scanAbsenceWorkQueueOnNeis 처럼 NEIS 페이지에
// 주입되는 함수(크롬 주입 구조상 안쪽 함수를 따로 불러올 수 없음), 실제 NEIS 접수·상신.
// 실제 NEIS·크롬·네트워크·학생 정보는 쓰지 않는다(예시는 '학생A').
//
// 실행: skills/teacherlesson-from-neis 폴더에서  node --test tests/popup.test.js
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(path.join(__dirname, '..', 'extension', 'popup.js'), 'utf8');
const CHECK_SOURCE = fs.readFileSync(path.join(__dirname, '..', 'extension', 'submit-check.js'), 'utf8');
const RealDate = Date;

// 어떤 속성을 불러도 아무 일 안 하는 함수가 나오는 가짜 화면 요소. 값을 넣으면 그대로 저장한다.
function fakeElement(overrides = {}) {
  const store = {
    dataset: {},
    children: [],
    classList: {
      names: new Set(),
      add(name) { this.names.add(name); },
      remove(name) { this.names.delete(name); },
      contains(name) { return this.names.has(name); },
      toggle(name, force) {
        const on = force === undefined ? !this.names.has(name) : Boolean(force);
        if (on) this.names.add(name); else this.names.delete(name);
        return on;
      },
    },
    textContent: '',
    disabled: false,
    style: {},
    ...overrides,
  };
  return new Proxy(store, {
    get(target, prop) {
      if (prop in target) return target[prop];
      if (typeof prop === 'symbol') return undefined;
      if (prop === 'querySelector' || prop === 'closest') return () => null;
      if (prop === 'querySelectorAll') return () => [];
      return () => {};
    },
    set(target, prop, value) { target[prop] = value; return true; },
  });
}

// popup.js 를 새로 불러온다. 옵션으로 chrome.storage 에 들어 있는 값을 정한다.
// 돌려주는 state.failStorage 를 true 로 바꾸면 그 뒤의 저장소 읽기가 오류를 낸다.
async function load({ stored = {}, now = [2026, 10, 25, 12, 0, 0] } = {}) {
  const state = { failStorage: false };
  const elements = new Map();
  const document = {
    querySelector(selector) {
      if (!elements.has(selector)) elements.set(selector, fakeElement());
      return elements.get(selector);
    },
    createElement() { return fakeElement(); },
  };
  const chrome = {
    storage: {
      local: {
        get: async () => { if (state.failStorage) throw new Error('저장소 오류'); return stored; },
        set: async () => {},
        remove: async () => {},
      },
      onChanged: { addListener() {} },
    },
    tabs: { create() {} },
    runtime: { getURL: (p) => p, sendMessage: async () => ({}) },
  };
  class FakeDate extends RealDate {
    constructor(...args) { super(...(args.length ? args : now)); }
  }
  const context = vm.createContext({ document, chrome, Date: FakeDate, console });
  vm.runInContext(CHECK_SOURCE, context, { filename: 'submit-check.js' });   // popup.html 과 같은 순서
  vm.runInContext(SOURCE, context, { filename: 'popup.js' });
  const get = (code) => vm.runInContext(code, context);
  await get('approvalProfilesReady');
  return { get, elements, context, state };
}

// vm 안에서 만든 배열·객체는 다른 Object.prototype 을 쓰므로 비교 전에 평범한 값으로 옮긴다.
const plain = (value) => JSON.parse(JSON.stringify(value));

test('normalizeProfileKind: 앞뒤 공백 제거·가운데 공백 하나로·40자까지·빈 값은 빈 글자', async () => {
  const { get } = await load();
  const fn = get('normalizeProfileKind');
  assert.equal(fn('  결석신고  '), '결석신고');
  assert.equal(fn('교외  체험\t학습\n신청'), '교외 체험 학습 신청');
  assert.equal(fn('가　나'), '가 나');                    // 전각 공백도 공백
  assert.equal(fn(null), '');
  assert.equal(fn(undefined), '');
  assert.equal(fn(0), '');                                    // 0 도 "빈 값"으로 본다(|| 때문)
  assert.equal(fn(1234), '1234');
  assert.equal(fn('가'.repeat(60)), '가'.repeat(40));
});

test('normalizeApproverNames: 줄마다 한 명·공백 제거·빈 줄 버림·중복 제거(처음 것 유지)·40자까지', async () => {
  const { get } = await load();
  const fn = (v) => plain(get('normalizeApproverNames')(v));
  assert.deepEqual(fn('교감\n교장'), ['교감', '교장']);
  assert.deepEqual(fn('  교감 \r\n\r\n 교장\r\n'), ['교감', '교장']);
  assert.deepEqual(fn('교장\n교감\n교장\n교감'), ['교장', '교감']);
  assert.deepEqual(fn('가'.repeat(50) + '\n' + '가'.repeat(45)), ['가'.repeat(40)]);   // 자른 뒤 같으면 중복
  assert.deepEqual(fn(''), []);
  assert.deepEqual(fn(null), []);
  assert.deepEqual(fn(undefined), []);
  assert.deepEqual(fn('   \n  '), []);
});

test('sanitizeApprovalProfiles: 올바른 저장값은 정리해서 돌려주고, 이상한 값은 빈 객체·버림', async () => {
  const { get } = await load();
  const fn = (v) => plain(get('sanitizeApprovalProfiles')(v));
  assert.deepEqual(fn({ 결석신고: ['담임', '교감', '교장'] }), { 결석신고: ['담임', '교감', '교장'] });
  // 종류 이름은 공백 정리, 결재자는 중복·빈 칸 정리
  assert.deepEqual(fn({ '  교외  체험학습 ': [' 교감 ', '', '교감', '교장'] }), { '교외 체험학습': ['교감', '교장'] });
  // 이상한 입력 전체
  for (const bad of [null, undefined, 'text', 42, true, ['결석신고'], [['교감']]]) {     // 배열은 {"0": …} 처럼 읽히면 안 된다
    assert.deepEqual(fn(bad), {}, JSON.stringify(bad));
  }
  // 결재자가 없거나 배열이 아닌 종류, 이름이 빈 종류는 버린다
  assert.deepEqual(fn({ A: [], B: ['  '], C: '교감', D: null, E: { 0: '교감' }, '': ['교감'], '   ': ['교감'], F: ['교감'] }), { F: ['교감'] });
});

test('sanitizeApprovalProfiles: 이름만 다르게 적힌 같은 종류는 나중 것이 이긴다(지금 동작을 기록)', async () => {
  const { get } = await load();
  const out = plain(get('sanitizeApprovalProfiles')({ 결석신고: ['담임'], ' 결석신고 ': ['교감'] }));
  assert.deepEqual(out, { 결석신고: ['교감'] });
});

test('불러올 때 저장된 결재선을 정리해서 쓰고, 저장소 읽기가 실패하면 빈 결재선', async () => {
  const stored = { teacherlessonNeisApprovalProfiles: { ' 결석신고 ': ['담임', '담임', '교감'], 이상함: 'x' } };
  const a = await load({ stored });
  assert.deepEqual(plain(a.get('approvalProfiles')), { 결석신고: ['담임', '교감'] });

  // 이미 결재선이 들어 있는 상태에서 저장소 읽기가 실패하면, 남은 값을 쓰지 않고 빈 결재선으로 돌린다
  a.get('approvalProfiles = { 결석신고: ["담임"] }');
  a.state.failStorage = true;
  await a.get('loadApprovalProfiles()');
  assert.deepEqual(plain(a.get('approvalProfiles')), {});
});

test('localMonth: 이번 달을 YYYY-MM 으로(한 자리 월은 0 채움), 처음 열 때 달 입력칸에 넣는다', async () => {
  const jan = await load({ now: [2026, 0, 5, 12, 0, 0] });
  assert.equal(jan.get('localMonth()'), '2026-01');
  assert.equal(jan.elements.get('#monthInput').value, '2026-01');
  const nov = await load({ now: [2026, 10, 25, 12, 0, 0] });
  assert.equal(nov.get('localMonth()'), '2026-11');
  const dec = await load({ now: [2027, 11, 31, 23, 59, 59] });
  assert.equal(dec.get('localMonth()'), '2027-12');
});

test('setStatus: 글을 넣고, 오류면 빨간색·아니면 회색', async () => {
  const { get, elements } = await load();
  const status = elements.get('#status');
  get('setStatus')('가져오는 중');
  assert.equal(status.textContent, '가져오는 중');
  assert.equal(status.style.color, '#718399');
  get('setStatus')('실패했어요', true);
  assert.equal(status.textContent, '실패했어요');
  assert.equal(status.style.color, '#a33333');
  get('setStatus')('다시 시도');                                           // 오류 뒤 일반 안내는 다시 회색
  assert.equal(status.style.color, '#718399');
});

test('buildApprovalBatches: 신청 유형별로 묶고 처음 나온 순서를 지킨다', async () => {
  const { get } = await load();
  get('approvalProfiles = { 결석신고: ["담임", "교감"], 교외체험학습: ["교장"] }');
  const items = [
    { kind: '교외체험학습', application_id: 'B1' },
    { kind: '결석신고', application_id: 'A1', absence_category_code: '02', teacher_reason: '사유1' },
    { kind: '교외체험학습', application_id: 'B2' },
    { kind: '결석신고', application_id: 'A2' },
  ];
  const out = plain(get('buildApprovalBatches')(items));
  assert.deepEqual(out.map((b) => b.kind), ['교외체험학습', '결석신고']);
  assert.deepEqual(out[0], { kind: '교외체험학습', applicationIds: ['B1', 'B2'], approvers: ['교장'], absenceCategoryCodes: {}, teacherReasons: {} });
  assert.deepEqual(out[1].applicationIds, ['A1', 'A2']);
  assert.deepEqual(out[1].approvers, ['담임', '교감']);
});

test('buildApprovalBatches: 결석신고만 결석 구분·교사 추가 내용을 담고, 고른 값 → 원래 값 → 기본값 순서로 정한다', async () => {
  const { get } = await load();
  get('approvalProfiles = { 결석신고: ["담임"] }');
  const items = [
    { kind: '결석신고', application_id: 'A1', selected_absence_category_code: '03', absence_category_code: '02', selected_teacher_reason: '고친 사유', teacher_reason: '원래 사유' },
    { kind: '결석신고', application_id: 'A2', absence_category_code: '02', teacher_reason: '원래 사유' },
    { kind: '결석신고', application_id: 'A3' },
    { kind: '결석신고', application_id: 'A4', selected_absence_category_code: '', absence_category_code: '04' },   // 빈 고른 값은 원래 값으로
    { kind: '결석신고', application_id: 'A5', selected_teacher_reason: '', teacher_reason: '원래 사유' },          // 일부러 비운 사유는 그대로 비움
    { kind: '결석신고', application_id: 'A6', selected_teacher_reason: null, teacher_reason: '원래 사유' },        // null 은 원래 값으로
  ];
  const [batch] = plain(get('buildApprovalBatches')(items));
  assert.deepEqual(batch.absenceCategoryCodes, { A1: '03', A2: '02', A3: '01', A4: '04', A5: '01', A6: '01' });
  assert.deepEqual(batch.teacherReasons, { A1: '고친 사유', A2: '원래 사유', A3: '', A4: '', A5: '', A6: '원래 사유' });
});

test('buildApprovalBatches: 등록 안 된 유형은 결재자 빈 목록, 공백이 낀 유형 이름도 같은 유형으로 묶는다, 선택이 없으면 빈 목록', async () => {
  const { get } = await load();
  get('approvalProfiles = { 결석신고: ["담임"] }');
  const out = plain(get('buildApprovalBatches')([
    { kind: '처음 보는 유형', application_id: 'X1' },
    { kind: ' 결석신고 ', application_id: 'A1' },
    { kind: '결석신고', application_id: 'A2' },
  ]));
  assert.equal(out.length, 2);
  assert.deepEqual(out[0].approvers, []);
  assert.equal(out[1].kind, '결석신고');
  assert.deepEqual(out[1].applicationIds, ['A1', 'A2']);
  assert.deepEqual(out[1].absenceCategoryCodes, { A1: '01', A2: '01' });   // 공백 낀 이름도 결석신고로 취급
  assert.deepEqual(plain(get('buildApprovalBatches')([])), []);
});

// ---- 가짜 화면 요소로 확인하는 함수들 ----

function checkbox(applicationId, { checked = true, disabled = false } = {}) {
  return fakeElement({ dataset: { applicationId }, checked, disabled });
}

// 후보 목록 칸의 querySelectorAll 을 가짜로. 실제 브라우저처럼 ':checked' 선택자는 체크된 칸만 돌려준다.
function setSelectable(elements, inputs) {
  elements.get('#actionCandidates').querySelectorAll = (selector) => {
    if (!selector.includes('checkbox')) return [];
    return selector.includes(':checked') ? inputs.filter((input) => input.checked) : inputs;
  };
}

test('updateAbsenceSelection: 선택 요약 글·건수·실행 단추 상태(결석신고와 그 밖의 유형)', async () => {
  const { get, elements } = await load();
  get('approvalProfiles = { 결석신고: ["담임", "교감"] }');
  get(`absenceWorkCandidates = [
    { key: 'K1', application_id: 'A1', kind: '결석신고', status: '접수대기', class_name: '3-1', student: '학생A',
      start_date: '2026-11-24', end_date: '2026-11-24', absence_category_code: '02', reason: '', teacher_reason: '' },
    { key: 'K2', application_id: 'A2', kind: '결석신고', status: '승인요청대기', class_name: '3-1', student: '학생B',
      start_date: '2026-11-24', end_date: '2026-11-26', selected_absence_category_code: '99', reason: '감기', selected_teacher_reason: '확인함' },
    { key: 'K3', application_id: 'A3', kind: '교외체험학습', kind_label: '체험학습 신청서', status: '접수대기', class_name: '3-1', student: '학생C',
      start_date: '2026-12-01', end_date: '2026-12-02', absence_category: '인정', reason: '가족 여행' },
    { key: 'K4', application_id: 'A4', kind: '결석신고', status: '접수대기', class_name: '3-1', student: '학생D', start_date: '2026-11-20', end_date: '2026-11-20' },
  ]`);
  setSelectable(elements, [checkbox('K1'), checkbox('K2'), checkbox('K3'), checkbox('NONE')]);
  get('updateAbsenceSelection')();

  assert.equal(elements.get('#actionPreviewText').textContent, '3건 선택 · 새 접수 2건 · 승인요청 3건');
  assert.equal(elements.get('#actionSelectionSummary').textContent, [
    '[결석신고서] 3-1 학생A · 2026-11-24 · 인정결석\n신청 내용 · 기재 없음\n담임/교사 추가 내용 · 없음\n결재선(결석신고) · 담임 → 교감',
    '[결석신고서] 3-1 학생B · 2026-11-24 ~ 2026-11-26 · 구분 확인 필요\n신청 내용 · 감기\n담임/교사 추가 내용 · 확인함\n결재선(결석신고) · 담임 → 교감',
    '[체험학습 신청서] 3-1 학생C · 2026-12-01 ~ 2026-12-02 · 인정\n장소 · 가족 여행\n결재선(교외체험학습) · 결재선 미등록',
  ].join('\n'));
  assert.equal(elements.get('#actionExecuteButton').disabled, false);
  assert.deepEqual([...get('selectedWorkApplicationIds')].sort(), ['K1', 'K2', 'K3', 'NONE']);   // 화면에서 체크된 것 그대로 기억(후보에 없는 것도)
});

test('updateAbsenceSelection: 선택이 없거나 실행 중이면 실행 단추를 막는다', async () => {
  const { get, elements } = await load();
  get(`absenceWorkCandidates = [{ key: 'K1', application_id: 'A1', kind: '결석신고', status: '접수대기', student: '학생A', start_date: '2026-11-24', end_date: '2026-11-24' }]`);

  setSelectable(elements, []);
  get('updateAbsenceSelection')();
  assert.equal(elements.get('#actionPreviewText').textContent, '0건 선택 · 새 접수 0건 · 승인요청 0건');
  assert.equal(elements.get('#actionSelectionSummary').textContent, '');
  assert.equal(elements.get('#actionExecuteButton').disabled, true);

  setSelectable(elements, [checkbox('K1')]);
  get('absenceUiExecutionInFlight = true');
  get('updateAbsenceSelection')();
  assert.equal(elements.get('#actionExecuteButton').disabled, true);      // 이미 실행 중이면 한 번 더 못 누름

  get('absenceUiExecutionInFlight = false');
  get('updateAbsenceSelection')();
  assert.equal(elements.get('#actionExecuteButton').disabled, false);
});

test('setAbsenceSelection: 막힌(disabled) 칸은 건드리지 않고 나머지만 모두 선택·해제한 뒤 요약을 갱신한다', async () => {
  const { get, elements } = await load();
  get(`absenceWorkCandidates = [
    { key: 'K1', application_id: 'A1', kind: '결석신고', status: '접수대기', student: '학생A', start_date: '2026-11-24', end_date: '2026-11-24', reason: '감기' },
    { key: 'K2', application_id: 'A2', kind: '결석신고', status: '접수대기', student: '학생B', start_date: '2026-11-24', end_date: '2026-11-24', reason: '감기' },
  ]`);
  const open = checkbox('K1', { checked: false });
  const locked = checkbox('K2', { checked: false, disabled: true });
  setSelectable(elements, [open, locked]);

  get('setAbsenceSelection')(true);
  assert.equal(open.checked, true);
  assert.equal(locked.checked, false);                                    // 막힌 칸은 그대로
  assert.equal(elements.get('#actionPreviewText').textContent, '1건 선택 · 새 접수 1건 · 승인요청 1건');

  get('setAbsenceSelection')(false);
  assert.equal(open.checked, false);
  assert.equal(elements.get('#actionPreviewText').textContent, '0건 선택 · 새 접수 0건 · 승인요청 0건');
});

test('updateCandidateProfileLabels: 결재선이 있으면 "저장됨", 없으면 "미등록"과 missing 표시', async () => {
  const { get, elements } = await load();
  get('approvalProfiles = { 결석신고: ["담임"] }');
  get(`absenceWorkCandidates = [
    { key: 'K1', kind: '결석신고' },
    { key: 'K2', kind: '교외체험학습' },
  ]`);
  const labelOf = (id) => {
    const status = fakeElement();
    return { status, label: fakeElement({ dataset: { applicationId: id }, querySelector: (s) => (s === '.profile-status' ? status : null) }) };
  };
  const one = labelOf('K1');
  const two = labelOf('K2');
  const gone = labelOf('K9');                                              // 후보에 없는 칸은 건드리지 않음
  elements.get('#actionCandidates').querySelectorAll = (selector) => (selector === '.action-candidate' ? [one.label, two.label, gone.label] : []);
  get('updateCandidateProfileLabels')();

  assert.equal(one.status.textContent, "'결석신고' 결재선 저장됨");
  assert.equal(one.status.classList.contains('missing'), false);
  assert.equal(two.status.textContent, "'교외체험학습' 결재선 미등록 — 아래 결재선 설정에 저장하세요");
  assert.equal(two.status.classList.contains('missing'), true);
  assert.equal(gone.status.textContent, '');
});

// ---- 상신 전 서류점검 화면 (T283, 의도 쪽지 neis-paper-check.md 3번 표 1~7줄) ----

// 목록을 실제로 그려 보기 위한 작은 가짜 화면. popup.js 가 쓰는 선택자 모양만 안다.
function miniMatches(node, selector) {
  return selector.split(',').some((part) => {
    const found = /^\s*([a-z]+)?((?:\.[\w-]+)*)(\[[\w-]+="[^"]*"\])?(:checked)?\s*$/.exec(part);
    if (!found) throw new Error(`가짜 화면이 모르는 선택자: ${part}`);
    const [, tag, classes, attribute, checked] = found;
    if (tag && node.tagName !== tag) return false;
    if (classes && !classes.slice(1).split('.').every((name) => node.className.split(' ').includes(name))) return false;
    if (attribute) {
      const [, key, value] = /\[([\w-]+)="([^"]*)"\]/.exec(attribute);
      const actual = key === 'data-application-id' ? node.dataset.applicationId : node[key];
      if (actual !== value) return false;
    }
    return !checked || Boolean(node.checked);
  });
}

function miniElement(tagName, page) {
  const node = {
    tagName, className: '', dataset: {}, style: {}, children: [], parent: null, listeners: {},
    textContent: '', value: '', hidden: false, disabled: false, checked: false,
    classList: {
      add(name) { if (!node.className.split(' ').includes(name)) node.className = `${node.className} ${name}`.trim(); },
      remove(name) { node.className = node.className.split(' ').filter((item) => item !== name).join(' '); },
      contains(name) { return node.className.split(' ').includes(name); },
      toggle(name, force) { if (force) this.add(name); else this.remove(name); },
    },
    append(...items) { for (const item of items) if (item && typeof item === 'object') { item.parent = node; node.children.push(item); } },
    replaceChildren(...items) { node.children = []; node.append(...items); },
    addEventListener(type, handler) { (node.listeners[type] ||= []).push(handler); },
    async fire(type) { for (const handler of node.listeners[type] || []) await handler({ target: node }); },
    querySelectorAll(selector) {
      const found = [];
      const walk = (parent) => { for (const child of parent.children) { if (miniMatches(child, selector)) found.push(child); walk(child); } };
      walk(node);
      return found;
    },
    querySelector(selector) { return node.querySelectorAll(selector)[0] || null; },
    matches(selector) { return miniMatches(node, selector); },
    closest(selector) { let at = node; while (at && !miniMatches(at, selector)) at = at.parent; return at; },
    focus() { page.focused = node; },
    scrollIntoView() {},
    setAttribute(key, value) { node[key] = value; },
    remove() {},
  };
  return node;
}

async function loadScreen({ clipboardFails = false } = {}) {
  const page = { focused: null, copied: [], stored: [], sent: [] };
  const elements = new Map();
  const document = {
    querySelector(selector) {
      if (!elements.has(selector)) elements.set(selector, miniElement('div', page));
      return elements.get(selector);
    },
    createElement(tag) { return miniElement(tag, page); },
  };
  const chrome = {
    storage: {
      local: {
        get: async () => ({ teacherlessonNeisApprovalProfiles: { 결석신고: ['담임'] } }),
        set: async (value) => { page.stored.push(value); },
        remove: async () => {},
      },
      onChanged: { addListener() {} },
    },
    action: { setBadgeText: async () => {} },
    tabs: { create() {}, query: async () => [{ id: 1, url: 'https://x.neis.go.kr/' }] },
    runtime: { getURL: (p) => p, sendMessage: async (message) => { page.sent.push(message); return { ok: true }; } },
    scripting: { executeScript: async () => [{ result: { ok: true, candidates: page.candidates } }] },
  };
  const navigator = {
    clipboard: { writeText: async (value) => { if (clipboardFails) throw new Error('거절'); page.copied.push(value); } },
  };
  const context = vm.createContext({ document, chrome, navigator, console, CSS: { escape: (value) => value } });
  vm.runInContext(CHECK_SOURCE, context, { filename: 'submit-check.js' });
  vm.runInContext(SOURCE, context, { filename: 'popup.js' });
  const get = (code) => vm.runInContext(code, context);
  await get('approvalProfilesReady');
  const node = (selector) => document.querySelector(selector);
  const list = node('#actionCandidates');
  const row = (key) => list.querySelector(`[data-application-id="${key}"]`);
  return {
    page, get, node, context,
    row,
    issues: (key) => row(key).querySelectorAll('.check-issue').map((item) => item.textContent),
    checkbox: (key) => row(key).querySelector('input[type="checkbox"]'),
    reason: (key) => row(key).querySelector('textarea.teacher-reason-input'),
    async show(candidates) {
      page.candidates = candidates;
      await node('#reviewAbsenceButton').fire('click');
    },
  };
}

const absenceItem = (key, extra = {}) => ({
  key, application_id: key, kind: '결석신고', kind_label: '결석신고서', student: '학생A', class_name: '3-1',
  start_date: '2026-10-05', end_date: '2026-10-05', status: '접수대기', approval_status: '', selectable: true,
  absence_category_code: '01', absence_category: '질병결석', reason: '감기', teacher_reason: '', ...extra,
});
const tripItem = (key, content, extra = {}) => ({
  key, application_id: key, kind: '체험학습신청서', kind_label: '체험학습 신청서', student: '학생B', class_name: '3-1',
  start_date: '2026-10-06', end_date: '2026-10-07', status: '접수대기', approval_status: '', selectable: true,
  reason: '장소A', teacher_reason: '', content, ...extra,
});
const LONG = '가'.repeat(80);

test('popup.html 은 submit-check.js 를 popup.js 보다 먼저 불러온다', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'extension', 'popup.html'), 'utf8');
  assert.ok(html.indexOf('submit-check.js') > 0);
  assert.ok(html.indexOf('submit-check.js') < html.indexOf('popup.js'));
});

test('장면 1·2: 목록을 읽으면 저절로 점검, 맨 위 건수와 그 줄 아래 까닭, 문제없는 줄은 조용함', async () => {
  const screen = await loadScreen();
  await screen.show([
    absenceItem('ok'),
    absenceItem('visit', { reason: '병원 진료' }),
    absenceItem('flu', { reason: '독감' }),
    tripItem('empty', ''),
    tripItem('full', LONG),
  ]);
  const summary = screen.node('#checkSummary');
  assert.equal(summary.hidden, false);
  assert.equal(summary.textContent, '고칠 것 2건 · 확인할 것 1건');   // 한 건에 경고가 둘이어도 한 건
  assert.deepEqual(screen.issues('ok'), []);
  assert.deepEqual(screen.issues('full'), []);
  assert.match(screen.issues('visit')[0], /^고칠 것 · .*병원에 간다는 말만.*담임의견에 증상이나 병명/);
  assert.match(screen.issues('visit')[1], /^확인할 것 · .*증빙서류/);

  await screen.show([absenceItem('ok')]);
  assert.equal(summary.hidden, true);
  assert.equal(summary.textContent, '');
});

test('장면 3: 경고를 누르면 담임 사유 칸으로 가고, 적으면 바로 사라짐. 칸은 다시 그리지 않고 지어 채우지 않음', async () => {
  const screen = await loadScreen();
  await screen.show([absenceItem('visit', { reason: '병원 진료' })]);
  const input = screen.reason('visit');
  const hint = screen.row('visit').querySelector('.teacher-reason-hint');
  assert.equal(hint.hidden, true);
  await screen.row('visit').querySelector('button.check-issue').fire('click');
  assert.equal(screen.page.focused, input);
  assert.equal(hint.hidden, false);
  assert.equal(input.placeholder, '예: 결막염으로 안과 진료');
  assert.equal(input.value, '');

  input.value = '병원 진료';                       // 간다는 말뿐이면 남는다
  await input.fire('input');
  assert.equal(screen.issues('visit').length, 2);
  input.value = '결막염으로 안과 진료';
  await input.fire('input');
  assert.deepEqual(screen.issues('visit'), []);
  assert.equal(screen.node('#checkSummary').hidden, true);
  assert.equal(screen.reason('visit'), input);   // 같은 칸 → 커서를 잃지 않음
  input.value = '';
  await input.fire('input');
  assert.equal(screen.node('#checkSummary').textContent, '고칠 것 1건');
});

test('결석 구분을 바꾸면(줄마다·한꺼번에) 경고와 맨 위 건수가 함께 바뀜', async () => {
  const screen = await loadScreen();
  await screen.show([absenceItem('a', { reason: '대회 참가' })]);
  const select = screen.row('a').querySelector('select.absence-category-select');
  select.value = '02';
  await select.fire('change');
  assert.equal(screen.node('#checkSummary').textContent, '확인할 것 1건');
  assert.match(screen.issues('a')[0], /증빙서류/);

  screen.checkbox('a').checked = true;
  const bulk = screen.node('#actionCandidates').querySelector('select.absence-bulk-select');
  bulk.value = '01';
  await bulk.fire('change');
  assert.deepEqual(screen.issues('a'), []);
  assert.equal(screen.node('#checkSummary').hidden, true);
});

test('장면 4·5: 빈 체험학습은 안내와 글 복사. 이름을 채우고, 붙임을 단정하지 않음', async () => {
  const screen = await loadScreen();
  await screen.show([tripItem('empty', '  ')]);
  assert.match(screen.issues('empty')[0], /내용 칸이 비어 있어요.*학교 서식을 붙였으면 괜찮아요.*붙임을 열어/);
  assert.doesNotMatch(screen.issues('empty')[0], /붙임이 (있|없)/);
  const button = screen.row('empty').querySelector('button.parent-message-button');
  await button.fire('click');
  assert.equal(screen.page.copied.length, 1);
  assert.match(screen.page.copied[0], /학생B 학생의/);
  assert.doesNotMatch(screen.page.copied[0], /\{학생\}/);
  for (const word of ['목적', '내용', '학습계획']) assert.ok(screen.page.copied[0].includes(word));
  assert.match(button.textContent, /복사했어요/);
  assert.deepEqual(screen.page.sent, []);          // 보내지 않음
});

test('글 복사가 안 되면 안 됐다고 알리고 글을 보여 줌', async () => {
  const screen = await loadScreen({ clipboardFails: true });
  await screen.show([tripItem('empty', '')]);
  const button = screen.row('empty').querySelector('button.parent-message-button');
  await button.fire('click');
  const holder = screen.row('empty').querySelector('.parent-message-holder');
  assert.match(holder.children[0].textContent, /복사하지 못했어요/);
  assert.match(holder.children[1].value, /학생B 학생의/);
  assert.doesNotMatch(button.textContent, /복사했어요/);
});

test('내용 칸을 못 읽은 것(null·없음)은 비었다고 하지 않음', async () => {
  const screen = await loadScreen();
  const missing = tripItem('missing', '');
  delete missing.content;
  await screen.show([tripItem('unread', null), missing]);
  for (const key of ['unread', 'missing']) {
    assert.equal(screen.issues(key).length, 1);
    assert.match(screen.issues(key)[0], /^확인할 것 · 내용을 읽지 못했어요.*나이스에서/);
    assert.doesNotMatch(screen.issues(key)[0], /비어/);
    assert.equal(screen.row(key).querySelector('button.parent-message-button'), null);
  }
});

test('장면 6: 모두 선택은 고칠 것만 빼고 몇 건인지 말함. 직접 체크하면 상신 대상에 들어감', async () => {
  const screen = await loadScreen();
  await screen.show([
    absenceItem('ok'), absenceItem('visit', { reason: '병원 진료' }), absenceItem('flu', { reason: '독감' }), tripItem('empty', ''),
  ]);
  await screen.node('#selectAllAbsenceButton').fire('click');
  assert.deepEqual(['ok', 'visit', 'flu', 'empty'].map((key) => screen.checkbox(key).checked), [true, false, true, false]);
  assert.match(screen.node('#selectionNotice').textContent, /고칠 것이 있어 2건을 뺐어요/);

  screen.checkbox('visit').checked = true;
  await screen.checkbox('visit').fire('change');
  assert.equal(screen.node('#selectionNotice').hidden, true);
  assert.equal(screen.node('#actionExecuteButton').disabled, false);
  await screen.node('#actionExecuteButton').fire('click');
  const sent = screen.page.sent.find((message) => message.type === 'PROCESS_SELECTED_ABSENCE_WORK');
  assert.deepEqual(plain(sent.payload.batches[0].applicationIds), ['ok', 'visit', 'flu']);
  assert.equal(screen.node('#checkSummary').hidden, true);   // 목록을 비우면 건수도 지움
});

test('장면 7: 접수된 건은 여기서 못 고친다고 말하고 칸으로 보내지 않음', async () => {
  const screen = await loadScreen();
  await screen.show([absenceItem('done', { reason: '병원 진료', status: '접수', approval_status: '미상신', absence_category_code: '', absence_category: '인정결석' })]);
  assert.match(screen.issues('done')[0], /접수된 뒤라 여기서는 못 고쳐요\. 나이스 결석신고서관리에서 확인해 주세요/);
  assert.equal(screen.row('done').querySelector('button.check-issue'), null);
  assert.equal(screen.reason('done').disabled, true);

  // 접수된 건의 구분은 화면의 기본값(질병)이 아니라 나이스에서 읽은 값으로 본다.
  await screen.show([absenceItem('kept', { reason: '대회 참가', status: '접수', approval_status: '미상신', absence_category_code: '', absence_category: '인정결석' })]);
  assert.match(screen.issues('kept')[0], /증빙서류/);
});

test('체험학습 내용은 저장소에도 상신 자료에도 들어가지 않음', async () => {
  const secret = '비밀표지내용';
  const screen = await loadScreen();
  screen.get('approvalProfiles = { 결석신고: ["담임"], 체험학습신청서: ["담임"] }');
  await screen.show([tripItem('trip', secret)]);
  screen.checkbox('trip').checked = true;
  await screen.checkbox('trip').fire('change');
  await screen.node('#actionExecuteButton').fire('click');
  assert.ok(screen.page.sent.some((message) => message.type === 'PROCESS_SELECTED_ABSENCE_WORK'));
  assert.ok(!JSON.stringify(screen.page.sent).includes(secret));
  assert.ok(!JSON.stringify(screen.page.stored).includes(secret));
});

// 나이스 화면 안에서 도는 목록 읽기를 가짜 화면으로 돌려, content 에 무엇이 담기는지 본다.
async function scanTrips(rows, columns) {
  const { get, context } = await load();
  const dataset = (list) => ({
    getRowCount: () => list.length,
    getValue: (row, column) => list[row][column],
    ...(columns ? { getColumnNames: () => columns } : {}),
  });
  const appIds = ['ae03_m01', 'ae01_m01', 'ae02_m01'].map((end) => `edu/sa/eds/eaa/ae/eds_eaaae${end.slice(2)}`);
  const apps = appIds.map((id) => ({
    app: { id },
    lookup(name) {
      if (name === 'btnSearch') return { click() {} };
      if (name === 'dsStdntListForAply') return dataset(rows);
      if (name.startsWith('ds')) return dataset([]);
      return { dispatchEvent() {} };
    },
  }));
  context.window = { cpr: { core: { Platform: { INSTANCE: { getAllRunningAppInstances: () => apps } } } } };
  context.performance = {
    now: () => 0,
    clearResourceTimings() {},
    setResourceTimingBufferSize() {},
    getEntriesByType: () => ['03', '01', '02'].map((n) => ({ startTime: 1, responseEnd: 2, name: `https://x/eds_eaa_ae${n}_002.do` })),
  };
  context.location = { href: 'https://x/' };
  context.URL = URL;
  context.setTimeout = (done) => { done(); };
  const result = plain(await get('scanAbsenceWorkQueueOnNeis')({ monthStart: '2026-10-01', monthEnd: '2026-10-31' }));
  assert.equal(result.ok, true, JSON.stringify(result));
  return result.candidates;
}

test('목록 읽기: experLrnCn 을 content 로 넘기고, 칸이 없으면 null(빈 칸과 구분)', async () => {
  const base = { eduActPrcsStsNm: '접수대기', experLrnBgngDt: '20261006', experLrnEndDt: '20261007', stuFlnm: '학생A' };
  const rows = [
    { ...base, ousExperLrnAplyId: '1', experLrnCn: '목적과 계획' },
    { ...base, ousExperLrnAplyId: '2', experLrnCn: '' },
    { ...base, ousExperLrnAplyId: '3' },
  ];
  assert.deepEqual((await scanTrips(rows)).map((item) => item.content), ['목적과 계획', '', null]);
  // 칸 이름 목록을 알 수 있으면 그것을 믿는다: 칸은 있는데 값이 없으면 빈 것
  assert.deepEqual((await scanTrips(rows, ['experLrnCn'])).map((item) => item.content), ['목적과 계획', '', '']);
  assert.deepEqual((await scanTrips([{ ...base, ousExperLrnAplyId: '4' }], ['stuFlnm'])).map((item) => item.content), [null]);
});

test('다시 온 체험학습 신청서는 수정 여부만 비교 결과로 넘기고 상태별로 보인다', async () => {
  const rows = [
    { ousExperLrnAplyId: 'resubmitted', eduActPrcsStsNm: '접수취소', atrzStsNm: '상신취소', atrzStsCd: '2', mdfrId: 'parent-1', schpaDtcNo: 'parent-1', experLrnBgngDt: '20261006', experLrnEndDt: '20261007', stuFlnm: '학생A', experLrnCn: '고친 내용' },
    { ousExperLrnAplyId: 'unchanged', eduActPrcsStsNm: '접수취소', atrzStsNm: '미상신', atrzStsCd: '00', mdfrId: 'teacher-1', schpaDtcNo: 'parent-2', experLrnBgngDt: '20261008', experLrnEndDt: '20261008', stuFlnm: '학생B' },
    { ousExperLrnAplyId: 'unknown', eduActPrcsStsNm: '접수취소', atrzStsNm: '상신취소', atrzStsCd: '2', experLrnBgngDt: '20261009', experLrnEndDt: '20261009', stuFlnm: '학생C' },
    { ousExperLrnAplyId: 'recalled', eduActPrcsStsNm: '접수', atrzStsNm: '상신취소', atrzStsCd: '2', experLrnBgngDt: '20261010', experLrnEndDt: '20261010', stuFlnm: '학생D' },
    { ousExperLrnAplyId: 'done', eduActPrcsStsNm: '접수', atrzStsNm: '완결', atrzStsCd: '4', experLrnBgngDt: '20261011', experLrnEndDt: '20261011', stuFlnm: '학생E' },
    { ousExperLrnAplyId: 'inflight', eduActPrcsStsNm: '접수', atrzStsNm: '상신', atrzStsCd: '1', experLrnBgngDt: '20261012', experLrnEndDt: '20261012', stuFlnm: '학생F' },
  ];
  const found = await scanTrips(rows);
  assert.deepEqual(found.map((item) => item.application_id), ['resubmitted', 'unchanged', 'unknown', 'recalled']);
  assert.deepEqual(found.slice(0, 3).map((item) => item.parent_modified), [true, false, null]);
  assert.equal(found[3].row_note, '회수한 것');
  assert.ok(found.every((item) => !Object.hasOwn(item, 'mdfrId') && !Object.hasOwn(item, 'schpaDtcNo')));

  const screen = await loadScreen();
  screen.get('approvalProfiles = { 체험학습신청서: ["담임"] }');
  await screen.show(found.map((item) => tripItem(item.application_id, item.content, item)));
  assert.ok(screen.node('#actionCandidates').querySelectorAll('.action-group-title').some((node) => /체험학습 신청서 · 다시 온 것 · 접수 후 승인요청까지 \(3건\)/.test(node.textContent)));
  assert.match(screen.row('체험학습신청서:resubmitted').querySelector('small').textContent, /학부모가 고쳐 올린 것으로 보여요/);
  assert.match(screen.row('체험학습신청서:unchanged').querySelector('small').textContent, /아직 고치지 않은 것으로 보여요/);
  assert.match(screen.row('체험학습신청서:unknown').querySelector('small').textContent, /고쳤는지 확인하지 못했어요/);
  await screen.node('#selectAllAbsenceButton').fire('click');
  assert.equal(screen.checkbox('체험학습신청서:resubmitted').checked, true);
  assert.equal(screen.checkbox('체험학습신청서:unchanged').checked, false);
  assert.equal(screen.checkbox('체험학습신청서:unknown').checked, false);
});

test('접수·상신취소는 승인요청 대상으로 표시하고 완료·진행은 숨긴다', async () => {
  const found = await scanTrips([
    { ousExperLrnAplyId: 'recalled', eduActPrcsStsNm: '접수', atrzStsNm: '상신취소', experLrnBgngDt: '20261010', experLrnEndDt: '20261010', stuFlnm: '학생A' },
    { ousExperLrnAplyId: 'done', eduActPrcsStsNm: '접수', atrzStsNm: '완결', experLrnBgngDt: '20261011', experLrnEndDt: '20261011', stuFlnm: '학생B' },
    { ousExperLrnAplyId: 'inflight', eduActPrcsStsNm: '접수', atrzStsNm: '상신', experLrnBgngDt: '20261012', experLrnEndDt: '20261012', stuFlnm: '학생C' },
  ]);
  assert.equal(found.length, 1);
  assert.equal(found[0].row_note, '회수한 것');
});

for (const [status, approval] of [['접수취소', '미상신'], ['접수취소', '상신취소'], ['접수', '상신취소']]) test(`${status}·${approval} 보고서는 표시하되 고를 수 없다고 알린다`, async () => {
  const { get, context } = await load();
  const row = { ousExperLrnRltId: 'report-cancelled', eduActPrcsStsNm: status, atrzStsNm: approval, experLrnBgngDt: '20261010', experLrnEndDt: '20261010', stuFlnm: '학생A' };
  const dataset = { getRowCount: () => 1, getValue: (_row, column) => row[column] };
  const apps = [
    { app: { id: 'edu/sa/eds/eaa/ae/eds_eaaae03_m01' }, lookup: (name) => name === 'btnSearch' ? { click() {} } : name === 'dsStdntListForAbe' ? { getRowCount: () => 0 } : { getRowCount: () => 0 } },
    { app: { id: 'edu/sa/eds/eaa/ae/eds_eaaae01_m01' }, lookup: (name) => name === 'btnSearch' ? { click() {} } : { getRowCount: () => 0 } },
    { app: { id: 'edu/sa/eds/eaa/ae/eds_eaaae02_m01' }, lookup: (name) => name === 'btnSearch' ? { click() {} } : name === 'dsStdntListForRlt' ? dataset : { getRowCount: () => 0 } },
  ];
  context.window = { cpr: { core: { Platform: { INSTANCE: { getAllRunningAppInstances: () => apps } } } } };
  context.performance = { now: () => 0, clearResourceTimings() {}, setResourceTimingBufferSize() {}, getEntriesByType: () => [1, 2, 3].map(() => ({ startTime: 1, responseEnd: 2, name: 'https://x/eds_eaa_ae02_002.do' })) };
  context.location = { href: 'https://x/' };
  context.URL = URL;
  context.setTimeout = (done) => { done(); };
  const result = plain(await get('scanAbsenceWorkQueueOnNeis')({ monthStart: '2026-10-01', monthEnd: '2026-10-31' }));
  const report = result.candidates.find((item) => item.kind === '체험학습보고서');
  assert.equal(report?.selectable, false);
  assert.equal(report?.row_note, '나이스에서 직접 확인해 주세요');
  const screen = await loadScreen();
  await screen.show([tripItem('report-cancelled', '내용', report)]);
  assert.equal(screen.checkbox('체험학습보고서:report-cancelled').disabled, true);
  assert.match(screen.row('체험학습보고서:report-cancelled').querySelector('small').textContent, /나이스에서 직접 확인해 주세요/);
});

test('hidden 으로 감춘 보기 글·빈 경고 칸은 스타일이 다시 보이게 하지 않음', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', 'extension', 'popup.css'), 'utf8');
  assert.match(css, /\.action-candidate \.teacher-reason-hint\[hidden\], \.check-issues\[hidden\] \{ display: none; \}/);
});
