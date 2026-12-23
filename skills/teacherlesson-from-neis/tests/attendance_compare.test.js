// teacherlesson-from-neis extension/attendance-compare.js 및 viewer.js 맞춤 구역 시험
//
// 가짜 학생 이름('학생A' 등)만 쓰며 NEIS·크롬·네트워크는 쓰지 않는다.
// 실행: skills/teacherlesson-from-neis 폴더에서  node --test tests/attendance_compare.test.js
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const { compareAttendance } = require('../extension/attendance-compare.js');

const COMPARE_SOURCE = fs.readFileSync(path.join(__dirname, '..', 'extension', 'attendance-compare.js'), 'utf8');
const VIEWER_SOURCE = fs.readFileSync(path.join(__dirname, '..', 'extension', 'viewer.js'), 'utf8');
const VIEWER_HTML = fs.readFileSync(path.join(__dirname, '..', 'extension', 'viewer.html'), 'utf8');

function makeApp(overrides = {}) {
    return {
        student: '학생A',
        class_name: '1반',
        date: '2026-11-02',
        end_date: '2026-11-02',
        kind: '질병결석',
        application_type: '결석 신고',
        status: '접수',
        approval_status: '완결',
        ...overrides,
    };
}

function makeLedger(overrides = {}) {
    return {
        student: '학생A',
        class_name: '1반',
        days: {},
        ...overrides,
    };
}

test('네 가지 결석 기호와 체험학습이 맞으면 rows 에 넣지 않고 matched 수만 센다', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', kind: '질병', application_type: '결석 신고' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', kind: '미인정결석', application_type: '결석 신고' }),
            makeApp({ date: '2026-11-04', end_date: '2026-11-04', kind: '기타 사유', application_type: '결석 신고' }),
            makeApp({ date: '2026-11-05', end_date: '2026-11-05', kind: '출석인정', application_type: '결석 신고' }),
            makeApp({ date: '2026-11-06', end_date: '2026-11-06', kind: '국내체험학습', application_type: '체험학습' }),
        ],
        ledger: [
            makeLedger({
                days: {
                    '2026-11-02': '♡',
                    '2026-11-03': '♥',
                    '2026-11-04': '▲',
                    '2026-11-05': '△',
                    '2026-11-06': '△',
                },
            }),
        ],
    });
    assert.equal(res.matched, 5);
    assert.deepEqual(res.rows, []);
    assert.equal(res.closed, false);
});

test('출결부에 없음: 결재 완료·열린 달·결석 신고/체험학습일 때만 can_register 가 true', () => {
    const res = compareAttendance({
        month: '2026-11',
        closed: false,
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', approval_status: '완결' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', application_type: '체험학습', kind: '교외', approval_status: '결재완료' }),
            makeApp({ date: '2026-11-04', end_date: '2026-11-04', approval_status: '상신(진행)' }),
            makeApp({ date: '2026-11-05', end_date: '2026-11-05', approval_status: '결재 완료' }),
            makeApp({ date: '2026-11-06', end_date: '2026-11-06', approval_status: '미완결' }),
        ],
        ledger: [makeLedger({ days: { '2026-11-02': '', '2026-11-03': '   ' } })],
    });
    assert.equal(res.matched, 0);
    assert.equal(res.rows.length, 5);
    assert.deepEqual(
        res.rows.map((r) => [r.date, r.result, r.expected, r.approved, r.can_register]),
        [
            ['2026-11-02', '출결부에 없음', '질병결석', true, true],
            ['2026-11-03', '출결부에 없음', '출석인정결석', true, true],
            ['2026-11-04', '출결부에 없음', '질병결석', false, false],
            ['2026-11-05', '출결부에 없음', '질병결석', true, true],
            ['2026-11-06', '출결부에 없음', '질병결석', false, false],
        ],
    );
});

test('마감된 달이면 출결부에 없음이어도 can_register 는 false', () => {
    const res = compareAttendance({
        month: '2026-11',
        closed: true,
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', approval_status: '완결' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', application_type: '체험학습', kind: '체험', approval_status: '결재완료' }),
        ],
        ledger: [makeLedger()],
    });
    assert.equal(res.closed, true);
    assert.equal(res.rows.length, 2);
    assert.ok(res.rows.every((r) => r.result === '출결부에 없음' && r.approved === true && r.can_register === false));
});

test('종류가 다름: 신청과 다른 결석 기호가 적혀 있으면 알리고 can_register 는 false', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [makeApp({ date: '2026-11-02', end_date: '2026-11-02', kind: '질병결석' })],
        ledger: [makeLedger({ days: { '2026-11-02': '▲' } })],
    });
    assert.equal(res.matched, 0);
    assert.deepEqual(res.rows, [{
        date: '2026-11-02',
        student: '학생A',
        class_name: '1반',
        result: '종류가 다름',
        expected: '질병결석',
        symbol: '▲',
        application_type: '결석 신고',
        approved: true,
        can_register: false,
    }]);
});

test('신청서 없음: 출결부에 네 기호 중 하나가 있는데 신청이 없으면 신청서 없음', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [],
        ledger: [makeLedger({ days: { '2026-11-02': '♥' } })],
    });
    assert.deepEqual(res.rows, [{
        date: '2026-11-02',
        student: '학생A',
        class_name: '1반',
        result: '신청서 없음',
        expected: '',
        symbol: '♥',
        application_type: '',
        approved: false,
        can_register: false,
    }]);
});

test('모르는 기호: 네 기호 외의 모든 표시는 짐작하지 않고 모르는 기호로 알린다', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', kind: '질병결석' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', application_type: '지각·조퇴', kind: '지각' }),
        ],
        ledger: [
            makeLedger({
                days: {
                    '2026-11-02': '＃',
                    '2026-11-03': '＠',
                    '2026-11-04': 'X',
                    '2026-11-05': '?',
                },
            }),
        ],
    });
    assert.equal(res.matched, 0);
    assert.deepEqual(
        res.rows.map((r) => [r.date, r.result, r.symbol, r.can_register]),
        [
            ['2026-11-02', '모르는 기호', '＃', false],
            ['2026-11-03', '모르는 기호', '＠', false],
            ['2026-11-04', '모르는 기호', 'X', false],
            ['2026-11-05', '모르는 기호', '?', false],
        ],
    );
});

test('지각·조퇴: 비어 있으면 출결부에 없음(등록 불가), 어떤 표시든 있으면 모르는 기호', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', application_type: '지각·조퇴', kind: '지각', approval_status: '완결' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', application_type: '지각·조퇴', kind: '조퇴', approval_status: '결재완료' }),
            makeApp({ date: '2026-11-04', end_date: '2026-11-04', application_type: '지각·조퇴', kind: '지각', approval_status: '결재완료' }),
        ],
        ledger: [makeLedger({ days: { '2026-11-03': '♡', '2026-11-04': '☆' } })],
    });
    assert.equal(res.matched, 0);
    assert.deepEqual(
        res.rows.map((r) => [r.date, r.result, r.expected, r.symbol, r.can_register]),
        [
            ['2026-11-02', '출결부에 없음', '', '', false],
            ['2026-11-03', '모르는 기호', '', '♡', false],
            ['2026-11-04', '모르는 기호', '', '☆', false],
        ],
    );
});

test('종류를 모름: 결석 신고 kind 에 질병/미인정/기타/출석인정이 없거나 겹치면 종류를 모름', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', kind: '개인사정' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', kind: '인정결석' }),
            makeApp({ date: '2026-11-04', end_date: '2026-11-04', kind: '질병 또는 기타' }),
            makeApp({ date: '2026-11-05', end_date: '2026-11-05', kind: '' }),
        ],
        ledger: [makeLedger({ days: { '2026-11-02': '♡' } })],
    });
    assert.equal(res.matched, 0);
    assert.equal(res.rows.length, 4);
    assert.ok(res.rows.every((r) => r.result === '종류를 모름' && r.expected === '' && r.can_register === false));
});

test('반려·취소·회수된 신청은 맞춰 보기에서 뺀다', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-02', approval_status: '반려' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-03', status: '접수취소', approval_status: '미상신' }),
            makeApp({ date: '2026-11-04', end_date: '2026-11-04', approval_status: '기결문서취소' }),
            makeApp({ date: '2026-11-05', end_date: '2026-11-05', approval_status: '회수' }),
            makeApp({ date: '2026-11-06', end_date: '2026-11-06', status: '취소', approval_status: '완결' }),
            // 같은 날의 정상 신청과 겹쳐도 취소된 건이 빠져 겹침이 되지 않는다.
            makeApp({ date: '2026-11-06', end_date: '2026-11-06', status: '접수', approval_status: '완결' }),
        ],
        ledger: [makeLedger({ days: { '2026-11-06': '♡' } })],
    });
    assert.equal(res.matched, 1);
    assert.deepEqual(res.rows, []);
});

test('기간 신청·달 경계·주말·휴일 제외 및 윤년 2월 29일 처리', () => {
    // 2026-10-31(토), 2026-11-01(일), 2026-11-02(월), 2026-11-03(화, 휴일), 2026-11-04(수)
    const nov = compareAttendance({
        month: '2026-11',
        holidays: ['2026-11-03'],
        applications: [
            makeApp({ date: '2026-10-30', end_date: '2026-11-04', application_type: '체험학습', kind: '가족여행' }),
        ],
        ledger: [
            makeLedger({
                days: {
                    '2026-10-30': '♡', // 다른 달 제외
                    '2026-11-01': '♡', // 일요일 제외
                    '2026-11-02': '△', // 맞음
                    '2026-11-03': '♡', // 휴일 제외
                    '2026-11-04': '',  // 출결부에 없음
                    '2026-11-07': '♡', // 토요일 제외
                    '2026-12-01': '♡', // 다른 달 제외
                },
            }),
        ],
    });
    assert.equal(nov.matched, 1);
    assert.deepEqual(nov.rows.map((r) => [r.date, r.result]), [['2026-11-04', '출결부에 없음']]);

    // 2028-02-29(화, 윤년) 포함
    const leap = compareAttendance({
        month: '2028-02',
        applications: [makeApp({ date: '2028-02-28', end_date: '2028-03-01', kind: '질병결석' })],
        ledger: [makeLedger({ days: { '2028-02-28': '♡', '2028-02-29': '' } })],
    });
    assert.equal(leap.matched, 1);
    assert.deepEqual(leap.rows.map((r) => [r.date, r.result]), [['2028-02-29', '출결부에 없음']]);
});

test('겹친 신청: 같은 학생·날짜에 신청이 둘 이상이면 신청이 겹침이고 신청서 없음은 중복 생성하지 않는다', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ date: '2026-11-02', end_date: '2026-11-04', kind: '질병결석', approval_status: '완결' }),
            makeApp({ date: '2026-11-03', end_date: '2026-11-05', application_type: '체험학습', kind: '교외', approval_status: '완결' }),
        ],
        ledger: [
            makeLedger({
                days: {
                    '2026-11-02': '♡',
                    '2026-11-03': '♡',
                    '2026-11-04': '',
                    '2026-11-05': '△',
                },
            }),
        ],
    });
    assert.equal(res.matched, 2);
    assert.deepEqual(
        res.rows.map((r) => [r.date, r.result, r.application_type, r.can_register]),
        [
            ['2026-11-03', '신청이 겹침', '결석 신고 · 체험학습', false],
            ['2026-11-04', '신청이 겹침', '결석 신고 · 체험학습', false],
        ],
    );
});

test('동명이인·반 누락 매칭: 반까지 같을 때 맞추고 한쪽 반만 비면 유일할 때만 맞춘다', () => {
    // 1) 출결부에 같은 이름 두 반 → 반 있는 신청은 정확히 맞고, 반 없는 신청은 학생을 못 찾음(섞지 않음)
    const twoClasses = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ student: '학생A', class_name: '1반', date: '2026-11-02', end_date: '2026-11-02' }),
            makeApp({ student: '학생A', class_name: '', date: '2026-11-03', end_date: '2026-11-03' }),
        ],
        ledger: [
            makeLedger({ student: '학생A', class_name: '1반', days: { '2026-11-02': '♡', '2026-11-03': '♡' } }),
            makeLedger({ student: '학생A', class_name: '2반', days: {} }),
        ],
    });
    assert.equal(twoClasses.matched, 1);
    assert.deepEqual(
        twoClasses.rows.map((r) => [r.date, r.class_name, r.result]),
        [
            ['2026-11-03', '', '학생을 못 찾음'],
            ['2026-11-03', '1반', '신청서 없음'],
        ],
    );

    // 2) 신청서 쪽 반이 비었지만 출결부에 하나뿐이면 맞춘다
    const appBlankClass = compareAttendance({
        month: '2026-11',
        applications: [makeApp({ student: '학생B', class_name: '', date: '2026-11-02', end_date: '2026-11-02' })],
        ledger: [makeLedger({ student: '학생B', class_name: '3반', days: { '2026-11-02': '♡' } })],
    });
    assert.equal(appBlankClass.matched, 1);
    assert.deepEqual(appBlankClass.rows, []);

    // 3) 출결부 쪽 반이 비었지만 양쪽에서 이름이 하나뿐이면 맞춘다
    const ledgerBlankClass = compareAttendance({
        month: '2026-11',
        applications: [makeApp({ student: '학생C', class_name: '2반', date: '2026-11-02', end_date: '2026-11-02' })],
        ledger: [makeLedger({ student: '학생C', class_name: '', days: { '2026-11-02': '♡' } })],
    });
    assert.equal(ledgerBlankClass.matched, 1);
    assert.deepEqual(ledgerBlankClass.rows, []);

    // 4) 출결부 쪽 반이 비었고 신청서 쪽에 같은 이름 두 반이 있으면 둘 다 학생을 못 찾음
    const ledgerBlankAmbiguous = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ student: '학생D', class_name: '1반', date: '2026-11-02', end_date: '2026-11-02' }),
            makeApp({ student: '학생D', class_name: '2반', date: '2026-11-02', end_date: '2026-11-02' }),
        ],
        ledger: [makeLedger({ student: '학생D', class_name: '', days: { '2026-11-02': '♡' } })],
    });
    assert.equal(ledgerBlankAmbiguous.matched, 0);
    assert.deepEqual(
        ledgerBlankAmbiguous.rows.map((r) => [r.class_name, r.result]),
        [
            ['', '신청서 없음'],
            ['1반', '학생을 못 찾음'],
            ['2반', '학생을 못 찾음'],
        ],
    );

    // 5) 양쪽 다 반이 있는데 서로 다르면 학생을 못 찾음
    const diffClass = compareAttendance({
        month: '2026-11',
        applications: [makeApp({ student: '학생E', class_name: '1반', date: '2026-11-02', end_date: '2026-11-02' })],
        ledger: [makeLedger({ student: '학생E', class_name: '2반', days: {} })],
    });
    assert.equal(diffClass.matched, 0);
    assert.deepEqual(diffClass.rows.map((r) => r.result), ['학생을 못 찾음']);

    // 6) 출결부에 같은 이름·빈 반이 둘이면 학생을 못 찾음
    const dupBlankLedger = compareAttendance({
        month: '2026-11',
        applications: [makeApp({ student: '학생F', class_name: '', date: '2026-11-02', end_date: '2026-11-02' })],
        ledger: [
            makeLedger({ student: '학생F', class_name: '', days: {} }),
            makeLedger({ student: '학생F', class_name: '', days: {} }),
        ],
    });
    assert.equal(dupBlankLedger.matched, 0);
    assert.deepEqual(dupBlankLedger.rows.map((r) => r.result), ['학생을 못 찾음']);
});

test('정렬 순서: 날짜 → 이름 순으로 돌려준다', () => {
    const res = compareAttendance({
        month: '2026-11',
        applications: [
            makeApp({ student: '학생C', date: '2026-11-04', end_date: '2026-11-04' }),
            makeApp({ student: '학생B', date: '2026-11-02', end_date: '2026-11-02' }),
            makeApp({ student: '학생A', date: '2026-11-04', end_date: '2026-11-04' }),
            makeApp({ student: '학생A', date: '2026-11-02', end_date: '2026-11-02' }),
        ],
        ledger: [
            makeLedger({ student: '학생A' }),
            makeLedger({ student: '학생B' }),
            makeLedger({ student: '학생C' }),
        ],
    });
    assert.deepEqual(
        res.rows.map((r) => `${r.date}|${r.student}`),
        ['2026-11-02|학생A', '2026-11-02|학생B', '2026-11-04|학생A', '2026-11-04|학생C'],
    );
});

test('viewer 화면: attendanceLedger 가 있을 때·달이 같을 때만 구역을 보이고 innerHTML 을 쓰지 않는다', () => {
    assert.ok(!/innerHTML/i.test(VIEWER_SOURCE), 'viewer.js 에 innerHTML 을 쓰지 않아야 한다');
    const compareScriptPos = VIEWER_HTML.indexOf('attendance-compare.js');
    const viewerScriptPos = VIEWER_HTML.indexOf('viewer.js');
    assert.ok(compareScriptPos !== -1 && compareScriptPos < viewerScriptPos, 'viewer.html 에서 attendance-compare.js 를 viewer.js 보다 먼저 불러온다');

    function createFakeNode(tag = 'div') {
        const node = {
            tagName: tag.toUpperCase(),
            className: '',
            textContent: '',
            value: '',
            checked: false,
            hidden: false,
            dataset: {},
            style: { setProperty() {} },
            children: [],
            classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
            setAttribute() {},
            addEventListener() {},
            querySelector() { return createFakeNode(); },
            querySelectorAll() { return []; },
            replaceChildren(...items) { node.children = [...items]; },
            append(...items) { node.children.push(...items); },
        };
        return node;
    }

    function loadViewer() {
        const elements = new Map();
        const document = {
            querySelector(selector) {
                if (!elements.has(selector)) elements.set(selector, createFakeNode());
                return elements.get(selector);
            },
            querySelectorAll() { return []; },
            createElement(tag) { return createFakeNode(tag); },
        };
        const chrome = {
            storage: {
                local: { get: async () => ({}), set: async () => {}, remove: async () => {} },
                onChanged: { addListener() {} },
            },
        };
        const context = vm.createContext({
            document,
            chrome,
            Date,
            console,
            Intl,
            window: { setInterval() {} },
            localStorage: { getItem: () => null, setItem() {} },
        });
        vm.runInContext(COMPARE_SOURCE, context, { filename: 'attendance-compare.js' });
        vm.runInContext(VIEWER_SOURCE, context, { filename: 'viewer.js' });
        return {
            render: (status, selected) => vm.runInContext('renderStudentView', context)(status, selected),
            studentView: elements.get('#studentView'),
        };
    }

    function allText(node) {
        return [node.textContent || '', ...(node.children || []).map(allText)].join(' ');
    }

    function sectionTitles(studentView) {
        return studentView.children
            .filter((el) => el.tagName === 'SECTION')
            .map((sec) => sec.children[0]?.children[0]?.textContent || '');
    }

    const baseStatus = {
        updatedAt: '2026-11-02T09:00:00Z',
        attendance: [],
        absenceApplications: [
            { date: '2026-11-02', end_date: '2026-11-02', student: '학생A', class_name: '1반', kind: '질병결석', status: '접수', approval_status: '완결' },
        ],
        experientialApplications: [],
        lateEarlyApplications: [],
        failedSections: [],
        errors: [],
    };

    // 1) attendanceLedger 없음 → 기존과 동일(맞춰 보기 구역 없음)
    const v1 = loadViewer();
    v1.render(baseStatus, '2026-11-02');
    assert.deepEqual(sectionTitles(v1.studentView), [
        '선택 날짜 출결 현황 · 신청서 기준',
        '출결부 기록 · 나중에 입력한 특이사항',
        '결석 신고서 · 조회 기간 전체',
        '체험학습 신청서 · 조회 결과 전체',
    ]);

    // 2) attendanceLedger 는 있지만 선택 날짜의 달과 다름 → 숨김
    const v2 = loadViewer();
    v2.render({ ...baseStatus, attendanceLedger: { month: '2026-10', students: [], holidays: [], closed: false } }, '2026-11-02');
    assert.ok(!sectionTitles(v2.studentView).includes('출결부와 맞춰 보기'));

    // 3) 같은 달이고 모두 맞음 → 신청 구역 바로 다음, "모두 맞습니다"
    const v3 = loadViewer();
    v3.render({
        ...baseStatus,
        attendanceLedger: {
            month: '2026-11',
            students: [{ student: '학생A', class_name: '1반', days: { '2026-11-02': '♡' } }],
            holidays: [],
            closed: false,
        },
    }, '2026-11-02');
    const titles3 = sectionTitles(v3.studentView);
    assert.equal(titles3[0], '선택 날짜 출결 현황 · 신청서 기준');
    assert.equal(titles3[1], '출결부와 맞춰 보기');
    const compareSec3 = v3.studentView.children.filter((el) => el.tagName === 'SECTION')[1];
    assert.match(allText(compareSec3), /모두 맞습니다/);

    // 3-1) 신청서를 못 읽었거나 맞춘 것이 하나도 없으면 "모두 맞습니다"라고 하지 않는다
    const matchedLedger = {
        month: '2026-11',
        students: [{ student: '학생A', class_name: '1반', days: { '2026-11-02': '♡' } }],
        holidays: [],
        closed: false,
    };
    const v31 = loadViewer();
    v31.render({ ...baseStatus, failedSections: ['experiential_applications'], attendanceLedger: matchedLedger }, '2026-11-02');
    const text31 = allText(v31.studentView.children.filter((el) => el.tagName === 'SECTION')[1]);
    assert.match(text31, /못 읽었습니다/);
    assert.doesNotMatch(text31, /모두 맞습니다/);
    const v32 = loadViewer();
    v32.render({ ...baseStatus, absenceApplications: [], attendanceLedger: { ...matchedLedger, students: [] } }, '2026-11-02');
    assert.doesNotMatch(allText(v32.studentView.children.filter((el) => el.tagName === 'SECTION')[1]), /모두 맞습니다/);

    // 4) 어긋남이 있고 글자에 태그 모양이 섞여도 글자(textContent)로만 들어감
    const v4 = loadViewer();
    v4.render({
        ...baseStatus,
        absenceApplications: [
            { date: '2026-11-02', end_date: '2026-11-02', student: '<b>학생X</b>', class_name: '1반', kind: '질병결석', status: '접수', approval_status: '완결' },
        ],
        attendanceLedger: {
            month: '2026-11',
            students: [{ student: '<b>학생X</b>', class_name: '1반', days: {} }],
            holidays: [],
            closed: false,
        },
    }, '2026-11-02');
    const compareSec4 = v4.studentView.children.filter((el) => el.tagName === 'SECTION')[1];
    const text4 = allText(compareSec4);
    assert.ok(text4.includes('<b>학생X</b>'));
    assert.ok(text4.includes('출결부에 없음'));
    assert.ok(text4.includes('등록 가능'));
});
