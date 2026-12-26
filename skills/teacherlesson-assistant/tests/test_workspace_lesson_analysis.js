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

// 화면: 안 보낸 녹음이 있으면 차시를 못 바꾸고, 지우기는 8초 되돌리기
const { element, clickOn, load, settle } = require('./fake_dom.js');
(async () => {
  const timers = [];
  let made = null;
  class Recorder {
    constructor() { this.state = 'inactive'; made = this; }
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.ondataavailable?.({ data: new Blob(['a']) }); this.onstop?.(); }
  }
  class Audio { async decodeAudioData() { return { duration: 2, numberOfChannels: 1, sampleRate: 16000, getChannelData: () => new Float32Array(32000) }; } async close() {} }
  const window = { AudioContext: Audio, setInterval: () => 1, clearInterval() {}, setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout() {} };
  const sent = [];
  load('workspace_lesson_analysis.js', {
    window, document: {}, MediaRecorder: Recorder, URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
    navigator: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [] }) } },
    FileReader: class { readAsDataURL() { this.result = 'data:audio/wav;base64,QQ=='; this.onload(); } },
    fetch: async (url, o) => {
      if (url === '/api/lesson-analysis') { sent.push(JSON.parse(o.body).record_key); return { ok: true, json: async () => ({ analysis: '결과' }) }; }
      const day = /start=([^&]+)/.exec(url)[1];
      return { ok: true, json: async () => ({ days: { d: [{ record_key: 'k1' }, { record_key: 'k2' }], e: [{ record_key: 'other' }] } }), day };
    },
  });
  const A = window.WorkspaceAnalysis, panel = element('panel');
  await A.render(panel, 'd');
  assert.ok(panel.innerHTML.includes('수업 돌아보기') && !panel.innerHTML.includes('GEMINI LESSON REVIEW'));
  const select = { value: '1', matches: s => s === '[data-analysis-lesson]' };
  const note = () => panel.querySelector('[data-analysis-status]').textContent;
  const undo = panel.querySelector('[data-analysis-undo]'), preview = panel.querySelector('[data-analysis-preview]');

  await A.handleClick(clickOn('data-analysis-record'), panel, 'd');
  A.handleChange({ target: select }, panel);
  assert.strictEqual(select.value, '0');
  assert.strictEqual(note(), '녹음을 먼저 보내거나 지워 주세요');
  assert.strictEqual(made.state, 'recording', '녹음은 그대로');
  made.stop(); await settle();
  select.value = '1'; A.handleChange({ target: select }, panel);
  assert.strictEqual(select.value, '0');

  await A.handleClick(clickOn('data-analysis-clear'), panel, 'd');
  assert.ok(!undo.hidden && preview.hidden);
  assert.strictEqual(timers.at(-1).ms, 8000);
  await A.handleClick(clickOn('data-analysis-undo'), panel, 'd');
  assert.ok(undo.hidden && !preview.hidden);

  await A.handleClick(clickOn('data-analysis-clear'), panel, 'd');
  timers.at(-1).fn();
  assert.ok(undo.hidden);
  select.value = '1'; A.handleChange({ target: select }, panel);
  assert.strictEqual(select.value, '1');

  // 녹음 중에 지워도 되돌릴 수 있다
  await A.handleClick(clickOn('data-analysis-record'), panel, 'd');
  await A.handleClick(clickOn('data-analysis-clear'), panel, 'd'); await settle();
  assert.ok(!undo.hidden && preview.hidden);
  console.log('ok - 복기 녹음: 차시 바꾸기 막기·지우기 되돌리기');

  // 녹음 중에는 못 떠나고, 녹음은 탭·날짜를 갔다 와도 그 차시에 묶인 채 남는다
  await A.render(panel, 'd');
  select.value = '1'; A.handleChange({ target: select }, panel);
  await A.handleClick(clickOn('data-analysis-record'), panel, 'd');
  if (made.state !== 'recording') await A.handleClick(clickOn('data-analysis-record'), panel, 'd');
  assert.ok(A.blockLeave() && A.pending());
  assert.strictEqual(note(), '녹음을 먼저 보내거나 지워 주세요');
  made.stop(); await settle();
  assert.ok(!A.blockLeave() && A.pending());
  panel.querySelector('[data-analysis-confirm]').checked = true;
  A.handleChange({ target: { checked: true, matches: s => s === '[data-analysis-confirm]' } }, panel);
  A.stop(); panel.innerHTML = '다른 탭';
  assert.ok(A.pending(), '안 보여도 남아 있음');
  await A.render(panel, 'e');   // 다른 날
  assert.ok(/data-record-key="k2" selected>[^<]*\(d 녹음\)/.test(panel.innerHTML), panel.innerHTML);
  assert.strictEqual(panel.querySelector('[data-analysis-preview]').hidden, false);
  assert.strictEqual(panel.querySelector('[data-analysis-confirm]').checked, true);
  await A.handleClick(clickOn('data-analysis-send'), panel, 'e'); await settle();
  assert.deepStrictEqual(sent, ['k2']);
  assert.ok(!A.pending(), '보내면 비움');
  console.log('ok - 복기 녹음: 탭·날짜를 갔다 와도 남음·녹음 중 막기·그 차시로만 보냄');
})().catch(e => { console.error(e); process.exitCode = 1; });
