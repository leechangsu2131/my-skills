// web/day_cleanup.js 의 순수 함수 시험 (T118). node tests/test_day_cleanup.test.js
const assert = require('assert');
const { cleanDuration, cleanLine, cleanTotals, cleanConfirmText } = require('../web/day_cleanup.js');

let n = 0;
const t = (name, fn) => { fn(); n += 1; console.log('ok', name); };

t('길이 글', () => {
  assert.strictEqual(cleanDuration(30), '30초');
  assert.strictEqual(cleanDuration(600), '10분');
  assert.strictEqual(cleanDuration(3900), '1시간 5분');
  assert.strictEqual(cleanDuration(3600), '1시간');
  assert.strictEqual(cleanDuration('x'), '0초');
});

t('후보 한 줄', () => {
  const c = { 날짜: '2026-11-20', 종류: '쉬는 시간', 시작: '09:40:00', 끝: '09:50:00', 길이초: 600, 지울파일: ['a.webm'], 표시만: [], 요약: '학생A 가 말함' };
  assert.strictEqual(cleanLine(c), '11-20 쉬는 시간 09:40~09:50 (10분) · 파일 지움 1 · 표시만 0 — 학생A 가 말함');
  assert.ok(!cleanLine({ ...c, 요약: '' }).includes('—'));
});

t('합계: 같은 파일은 한 번만 센다', () => {
  const a = { key: 'k1', 날짜: '2026-11-20', 지울파일: ['a.webm', 'b.webm'] };
  const b = { key: 'k2', 날짜: '2026-11-20', 지울파일: ['a.webm'] };
  const c = { key: 'k3', 날짜: '2026-11-21', 지울파일: ['a.webm'] };
  assert.deepStrictEqual(cleanTotals([a, b, c]), { keys: ['k1', 'k2', 'k3'], files: 3, marks: 3 });
  assert.deepStrictEqual(cleanTotals([]), { keys: [], files: 0, marks: 0 });
  assert.deepStrictEqual(cleanTotals(null), { keys: [], files: 0, marks: 0 });
});

t('확인창 글에 개수와 되돌릴 수 없음이 들어 있다', () => {
  const text = cleanConfirmText([{ key: 'k', 날짜: '2026-11-20', 지울파일: ['a.webm'] }]);
  assert.ok(text.includes('파일 1개') && text.includes('구간 1개') && text.includes('되돌릴 수 없어요'));
});

t('추정 구간이 있으면 확인창이 경고한다', () => {
  const text = cleanConfirmText([{ key: 'k', 날짜: '2026-11-20', 근거: '추정', 지울파일: [] }, { key: 'j', 날짜: '2026-11-20', 근거: '기록', 지울파일: [] }]);
  assert.ok(text.includes('1개는 시각을 \'추정\''));
  assert.ok(!cleanConfirmText([{ key: 'j', 날짜: '2026-11-20', 근거: '기록', 지울파일: [] }]).includes('추정'));
  assert.ok(cleanLine({ 날짜: '2026-11-20', 종류: '점심', 근거: '추정', 시작: '12:00:00', 끝: '13:00:00', 길이초: 3600 }).includes('점심(추정)'));
});

console.log(`${n} passed`);
