// 🔄 다시 켜기 화면 쪽 순수 함수 시험:  node tests/test_update_ui.js  (teacherlesson-assistant 폴더에서)
const assert = require('assert');
const su = require('../web/update.js');

let pass = 0;
async function t(name, fn) { await fn(); pass++; console.log('ok -', name); }

const idle = { idleMs: 70000, idleNeed: 60000 };
const info = (o = {}) => Object.assign({ boot: 'a', page_rev: '1', ready: true, problem: '', blocker: '', supervised: true, changed: { server: ['x.py'], page: [] } }, o);
const base = { boot: 'a', page_rev: '1' };

(async () => {
  await t('한가하면 빈 글', () => assert.strictEqual(su.suBusyReason(idle), ''));
  for (const key of ['rec', 'recorderActive', 'recorderBusy', 'analysisAudio', 'editDirty', 'editing', 'dialogOpen', 'unsavedText', 'savePending', 'timerRunning', 'listening', 'playing', 'focus', 'stepRunning']) {
    await t('바쁨: ' + key, () => assert.ok(su.suBusyReason({ ...idle, [key]: true })));
  }
  await t('바쁨: 60초가 안 됨', () => assert.ok(su.suBusyReason({ idleMs: 59000, idleNeed: 60000 })));
  await t('눌러도 안 됨은 녹음·안 남은 글뿐', () => {
    assert.ok(su.suHardReason({ rec: true }).includes('녹음 중'));
    assert.ok(su.suHardReason({ recorderActive: true }) && su.suHardReason({ editDirty: true }));
    assert.strictEqual(su.suHardReason({ focus: true, unsavedText: true, timerRunning: true }), '');
  });
  await t('저절로 할 일', () => {
    assert.strictEqual(su.suDecide(info(), '', base), 'restart');
    assert.strictEqual(su.suDecide(info(), '바쁨', base), '');
    for (const o of [{ ready: false }, { blocker: '녹음 중' }, { problem: '문법 오류' }, { supervised: false }]) assert.strictEqual(su.suDecide(info(o), '', base), '');
    const page = { changed: { server: [], page: ['web/a.js'] }, page_rev: '2' };
    assert.strictEqual(su.suDecide(info(page), '', base), 'reload');
    assert.strictEqual(su.suDecide(info({ ...page, supervised: false }), '', base), 'reload');
    assert.strictEqual(su.suDecide(info({ ...page, page_rev: '1' }), '', base), '');   // 이미 읽은 화면은 다시 안 읽음
    assert.strictEqual(su.suDecide(info({ boot: 'b' }), '', base), 'reload');
  });
  await t('단추 글', () => {
    assert.strictEqual(su.suButton(info({ changed: { server: [], page: [] } }), base).title, '다시 켜기 — 보던 자리로 돌아와요');
    const b = su.suButton(info({ blocker: '녹음 중', problem: '문법 오류 a.py' }), base);
    assert.strictEqual(b.label, '🔄 새 판');
    for (const s of ['저절로 바뀝니다', '녹음 중', '문법 오류 a.py']) assert.ok(b.title.includes(s));
  });
  await t('옛 서버 404 · 연결 안 됨', async () => {
    assert.deepStrictEqual(await su.suReadVersion(async () => ({ status: 404, ok: false })), { old: true });
    assert.strictEqual(await su.suReadVersion(async () => { throw new Error('x'); }), null);
    assert.strictEqual((await su.suReadVersion(async () => ({ status: 200, ok: true, json: async () => info() }))).info.boot, 'a');
  });
  await t('저장 안 된 글', () => {
    assert.ok(su.suUnsaved([{ id: 'memoIn', type: 'text', value: '가' }]));
    assert.ok(!su.suUnsaved([{ id: 'memoIn', type: 'text', value: ' ' }, { id: 'notice', type: 'textarea', value: '가' },
      { id: 's', type: 'search', value: '가' }, { id: 'gone', type: 'text', value: '가', isConnected: false }]));
  });
  await t('글칸 담기·되돌리기', () => {
    const texts = su.suTexts([{ id: 'memoIn', type: 'text', value: '가' }, { name: 'note', type: 'text', value: '나' }, { id: 'e', type: 'text', value: '' }, null]);
    assert.deepStrictEqual(texts, { '#memoIn': '가', '[name="note"]': '나' });
    const el = { value: '' };
    const left = su.suRestoreTexts({ querySelector: s => (s === '#memoIn' ? el : null) }, texts);
    assert.strictEqual(el.value, '가');
    assert.deepStrictEqual(left, { '[name="note"]': '나' });
  });
  await t('보던 자리 되돌리기', async () => {
    const log = [];
    let current = 0;
    const api = {
      waitFor: async test => test(), date: () => '2026-12-21', lessons: () => [{ period: 1 }, { period: 3, record_key: 'k' }],
      isCurrent: i => i === current, select: i => { current = i; log.push('select' + i); }, setStep: s => log.push('step' + s.stepIdx),
      setMemoKind: k => log.push(k), setTab: k => log.push(k), setFocus: () => log.push('focus'),
      setTexts: x => { log.push('texts' + x['#memoIn']); return {}; }, scroll: y => log.push('y' + y), done: () => log.push('done'),
    };
    const snap = { date: '2026-12-21', period: 3, recordKey: 'k', stepIdx: 2, memoKind: 'good', tab: 'lesson', focus: false, scrollY: 50, texts: { '#memoIn': '가' } };
    assert.strictEqual(await su.suRestore(api, snap), true);
    assert.deepStrictEqual(log, ['select1', 'step2', 'good', 'lesson', 'texts가', 'y50', 'done']);
    assert.strictEqual(await su.suRestore(api, { ...snap, date: '2026-12-22' }), false);
  });
  console.log(`${pass} passed`);
})().catch(e => { console.error(e); process.exit(1); });
