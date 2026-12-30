const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'extension', 'absence-workflow.js'), 'utf8');
const context = vm.createContext({});
vm.runInContext(source, context, { filename: 'absence-workflow.js' });
const eligible = (row) => vm.runInContext(`isEligibleAbsenceWorkRow(${JSON.stringify(row)})`, context);
const submitted = (row) => vm.runInContext(`hasSubmittedApprovalCode(${JSON.stringify(row)})`, context);

test('실행 재확인은 접수대기·다시 온 신청서·미상신·상신취소만 허용', () => {
  assert.equal(eligible({ status: '접수대기', kind: '결석신고', approval_status: '' }), true);
  assert.equal(eligible({ status: '접수취소', kind: '체험학습신청서', approval_status: '상신취소' }), true);
  assert.equal(eligible({ status: '접수', kind: '체험학습신청서', approval_status: '미상신' }), true);
  assert.equal(eligible({ status: '접수', kind: '체험학습신청서', approval_status: '상신취소' }), true);
  assert.equal(eligible({ status: '접수취소', kind: '체험학습보고서', approval_status: '상신취소' }), false);
  assert.equal(eligible({ status: '접수', kind: '체험학습신청서', approval_status: '상신' }), false);
  assert.equal(eligible({ status: '접수', kind: '체험학습신청서', approval_status: '완결' }), false);
});

test('승인요청 성공은 코드 1·4만 인정하고 상신취소·코드 누락은 실패', () => {
  assert.equal(submitted({ approval_status_code: '1', approval_status: '상신' }), true);
  assert.equal(submitted({ approval_status_code: '4', approval_status: '완결' }), true);
  assert.equal(submitted({ approval_status_code: '2', approval_status: '상신취소' }), false);
  assert.equal(submitted({ approval_status: '상신', approval_status_code: '' }), false);
  assert.equal(submitted({ approval_status: '완결' }), false);
});

test('접수대기·다시 온 건은 저장 → 접수 → 승인요청 흐름을 유지', () => {
  const save = source.indexOf('saveFirst.click();');
  const receipt = source.indexOf('receiptButton.click();', save);
  const approval = source.indexOf('submitButton.click();', receipt);
  assert.ok(save >= 0 && receipt > save && approval > receipt);
});
