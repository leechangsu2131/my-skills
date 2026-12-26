const assert = require('assert');
const {sortChunks, makeLabel, makeFileName} = require('../web/recorder.js');

const chunks = [{seq:2},{seq:0},{seq:1}];
assert.deepStrictEqual(sortChunks(chunks).map(x=>x.seq), [0,1,2]);
assert.deepStrictEqual(chunks.map(x=>x.seq), [2,0,1]);
assert.strictEqual(makeLabel({date:'2026-11-30',period:2,subject:'국어',title:'높임 표현'}),
  '2026-11-30 · 2교시 · 국어 · 높임 표현');
assert.strictEqual(makeLabel(null), '수업 비서에서 녹음 창을 열어 주세요.');
assert.strictEqual(makeFileName({period:2,subject:'국어/활동'}, new Date('2026-11-30T09:10:11')),
  '2교시_국어_활동_091011');
console.log('recorder helpers: 5 assertions passed');

// 필요한 기능이 없는 브라우저면 까닭을 말한다
const { element, load } = require('./fake_dom.js');
const line = element('status');
load('recorder.js', { window: { document: { getElementById: () => line }, navigator: {} } });
assert.strictEqual(line.textContent, '이 브라우저에서는 녹음할 수 없어요 — 크롬으로 열어 주세요');
console.log('recorder: 지원 안 되는 브라우저 안내 통과');
