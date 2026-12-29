// teacherlesson-from-neis extension/submit-check.js 시험
//
// 가짜 이름('학생A')과 지어낸 보기 글만 쓰며 NEIS·크롬·네트워크는 쓰지 않는다.
// 실행: skills/teacherlesson-from-neis 폴더에서  node --test tests/submit_check.test.js
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const { checkBeforeSubmit, buildParentMessage, PARENT_NAME_PLACEHOLDER } = require('../extension/submit-check.js');

const codes = (item) => checkBeforeSubmit(item).map((found) => `${found.level}:${found.code}`);
const absence = (reason, extra = {}) => ({ kind: '결석신고', reason, teacher_reason: '', absence_category_code: '01', absence_category: '질병결석', ...extra });
const experience = (content, kind = '체험학습신청서') => ({ kind, content, reason: '장소A' });
const VISIT = ['fix:absence_reason_visit_only', 'look:absence_evidence'];

test('규칙 1: 체험학습 신청서·보고서 내용이 비면 고칠 것', () => {
    for (const kind of ['체험학습신청서', '체험학습보고서']) {
        for (const content of ['', '   ', '\n\n \t', undefined, null]) {
            assert.deepEqual(codes(experience(content, kind)), ['fix:experience_content_empty'], `${kind} ${JSON.stringify(content)}`);
        }
    }
    const [found] = checkBeforeSubmit(experience(''));
    assert.match(found.action, /학교 서식을 붙였으면 괜찮아요/);
    // 붙임이 있다·없다고 단정하지 않는다(fileRefrnId 를 보지 않음).
    assert.deepEqual(codes({ ...experience(''), fileRefrnId: 'x' }), ['fix:experience_content_empty']);
});

test('규칙 2: 50자가 안 되면 확인할 것, 50자부터는 조용함', () => {
    assert.deepEqual(codes(experience('가')), ['look:experience_content_short']);
    assert.deepEqual(codes(experience('가'.repeat(49))), ['look:experience_content_short']);
    assert.deepEqual(codes(experience('가'.repeat(50))), []);
    assert.deepEqual(codes(experience('가'.repeat(369))), []);
    // 빈 줄·공백을 늘려도 글자 수가 늘지 않는다.
    assert.deepEqual(codes(experience(`가${' \n'.repeat(60)}나`)), ['look:experience_content_short']);
    assert.match(checkBeforeSubmit(experience('짧음'))[0].action, /학습계획/);
    assert.match(checkBeforeSubmit(experience('짧음', '체험학습보고서'))[0].action, /학습결과/);
});

test('규칙 3: 병원에 간다는 말뿐이면 고칠 것', () => {
    for (const reason of ['병원', '병원 진료', '병원진료로 인한 결석', '병원에 다녀옴', '대학병원 정기 검진', '진료 예약', '병원 진료를 받기 위해', '병원 다녀와서 등교', '12월 3일 오전 병원 방문',
        '몸이 안 좋아 병원 갑니다.', '아파서\n병원에 다녀오겠습니다']) {
        assert.deepEqual(codes(absence(reason)), VISIT, reason);
    }
});

test('규칙 3: 증상·병명·진료과가 있으면 걸지 않음', () => {
    for (const reason of ['결막염으로 안과 진료', '치과 치료', '감기로 병원', '장염 병원 진료', '간염 검진', '복통으로 병원 다녀옴', '배가 아파서 병원',
        '열이 나서 병원', '이비인후과 진료', '소아과 방문', '알레르기 검사']) {
        assert.deepEqual(codes(absence(reason)), [], reason);
    }
    // 병원 얘기가 아닌 사유, 병명 두 글자뿐인 사유는 짧아도 조용함.
    assert.deepEqual(codes(absence('감기')), []);
    assert.deepEqual(codes(absence('가족 행사')), []);
});

test('규칙 3: 담임의견을 적으면 사라지고, 지우면 다시 걸림', () => {
    assert.deepEqual(codes(absence('병원 진료', { teacher_reason: '결막염' })), []);
    assert.deepEqual(codes(absence('병원 진료', { selected_teacher_reason: '결막염' })), []);
    assert.deepEqual(codes(absence('병원 진료', { teacher_reason: '  \n ' })), VISIT);
    // 팝업에서 지운 값('')이 나이스의 옛 담임의견보다 먼저다.
    assert.deepEqual(codes(absence('병원 진료', { teacher_reason: '결막염', selected_teacher_reason: '' })), VISIT);
});

test('규칙 3: 실제로 되돌아온 표현', () => {
    for (const reason of ['병원 다녀올게요', '병원을 다녀오겠습니다.', '검진과 진료', '진료와 검사']) {
        assert.deepEqual(codes(absence(reason)), VISIT, reason);
    }
    assert.deepEqual(codes(absence('눈병 의심')), []);
    for (const reason of ['안과 진료', '내과 진료', '외과 진료', '치과 진료', '안과 검진과 진료']) {
        assert.deepEqual(codes(absence(reason)), [], reason);
    }
});

test('규칙 3: 담임의견도 간다는 말뿐이면 경고가 남음', () => {
    for (const opinion of ['병원 진료', '병원 다녀올게요', '검진과 진료', '-']) {
        assert.deepEqual(codes(absence('병원 진료', { teacher_reason: opinion })), VISIT, opinion);
        assert.deepEqual(codes(absence('병원 진료', { selected_teacher_reason: opinion })), VISIT, opinion);
    }
    assert.deepEqual(codes(absence('병원 진료', { selected_teacher_reason: '결막염으로 안과 진료' })), []);
});

test('규칙 4: 사유와 담임의견이 모두 비면 고칠 것', () => {
    for (const reason of ['', '  ', '\n', undefined]) {
        assert.deepEqual(codes(absence(reason)), ['fix:absence_reason_empty'], JSON.stringify(reason));
    }
    assert.deepEqual(codes(absence('', { teacher_reason: '복통' })), []);
});

test('규칙 5: 인정결석·감염병은 증빙서류 확인', () => {
    const look = ['look:absence_evidence'];
    assert.deepEqual(codes(absence('대회 참가', { absence_category_code: '02', absence_category: '인정결석' })), look);
    assert.deepEqual(codes(absence('대회 참가', { absence_category_code: '', absence_category: '출석인정결석' })), look);
    assert.deepEqual(codes(absence('늦잠', { absence_category_code: '03', absence_category: '미인정결석' })), []);
    assert.deepEqual(codes(absence('늦잠', { absence_category_code: '', absence_category: '미인정결석' })), []);
    // 팝업에서 바꾼 구분을 따른다.
    assert.deepEqual(codes(absence('대회 참가', { selected_absence_category_code: '02' })), look);
    assert.deepEqual(codes(absence('대회 참가', { absence_category_code: '02', selected_absence_category_code: '01' })), []);
    for (const reason of ['독감', 'A형 인플루엔자', '수두', '유행성 결막염']) {
        assert.deepEqual(codes(absence(reason)), look, reason);
    }
    // 며칠부터 어떤 서류라는 규정은 적지 않는다.
    assert.doesNotMatch(JSON.stringify(checkBeforeSubmit(absence('독감'))), /\d+일/);
});

test('빈 항목·없는 칸·모르는 종류에서 오류 없음', () => {
    assert.deepEqual(checkBeforeSubmit(undefined), []);
    assert.deepEqual(checkBeforeSubmit(null), []);
    assert.deepEqual(checkBeforeSubmit({}), []);
    assert.deepEqual(checkBeforeSubmit({ kind: '지각' }), []);
    assert.deepEqual(codes({ kind: '결석신고' }), ['fix:absence_reason_empty']);
    for (const found of checkBeforeSubmit(absence('병원'))) {
        assert.ok(found.message && found.action);
    }
});

test('학부모께 보낼 글: 이름 자리, 세 가지, 학교 서식', () => {
    const request = buildParentMessage(experience(''));
    assert.ok(request.includes(PARENT_NAME_PLACEHOLDER));
    for (const word of ['목적', '내용', '학습계획', '학교 서식']) assert.ok(request.includes(word), word);
    assert.ok(buildParentMessage(experience('', '체험학습보고서')).includes('학습결과'));
    assert.equal(buildParentMessage(absence('병원')), '');
    assert.equal(buildParentMessage(undefined), '');
});

test('브라우저에서는 두 함수만 전역에 내놓음', () => {
    const context = vm.createContext({});
    vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'extension', 'submit-check.js'), 'utf8'), context);
    assert.deepEqual(Object.keys(context).sort(), ['buildParentMessage', 'checkBeforeSubmit']);
    assert.equal(context.checkBeforeSubmit({ kind: '결석신고', reason: '' }).length, 1);
});
