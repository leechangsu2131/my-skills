const assert = require('node:assert/strict');
const { lessonAnalysisLabel, lessonAnalysisWav } = require('../web/workspace_lesson_analysis.js');

async function main() {
  assert.equal(lessonAnalysisLabel({ period: 2, subject: '사회', lesson: 3, title: '우리 지역' }), '2교시 · 사회 · 3차시 · 우리 지역');
  assert.equal(lessonAnalysisLabel({}), '수업 정보');

  const wav = lessonAnalysisWav(new Int16Array([0, -32768, 32767]));
  assert.equal(wav.type, 'audio/wav');
  const bytes = new Uint8Array(await wav.arrayBuffer());
  const view = new DataView(bytes.buffer);
  assert.equal(new TextDecoder().decode(bytes.slice(0, 4)), 'RIFF');
  assert.equal(new TextDecoder().decode(bytes.slice(8, 12)), 'WAVE');
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getUint16(22, true), 1);
  assert.equal(view.getUint16(34, true), 16);
  assert.equal(view.getUint32(40, true), 6);
  assert.equal(view.getInt16(46, true), -32768);
  assert.equal(view.getInt16(48, true), 32767);
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
