// 🪟 창은 하나만(web/single.js):  node tests/test_single_ui.js  (teacherlesson-assistant 폴더에서)
const assert = require('assert');
const { sgNewer, sgLabel, sgNote, sgCreate } = require('../web/single.js');

let pass = 0;
async function t(name, fn) { await fn(); pass++; console.log('ok -', name); }
const tick = async () => { for (let i = 0; i < 20; i++) await new Promise(setImmediate); };

// 가짜 방송: 열려 있는 다른 창 모두에게
function room() {
  const wins = [];
  return {
    wins,
    open(id, born, o = {}) {
      const w = { id, closed: false, covered: false, why: o.why || '', note: '', flushed: 0 };
      w.single = sgCreate({ id, born }, {
        post: m => wins.filter(x => x !== w && !x.closed).forEach(x => { x.single.receive(m); }),
        busy: () => w.why, flush: async () => { w.flushed++; if (o.onFlush) o.onFlush(w); },
        close: () => { if (!o.stuck) w.closed = true; }, cover: () => { w.covered = true; },
        note: text => { w.note = text; }, wait: async () => { await tick(); },
      });
      wins.push(w);
      w.single.hello();
      return w;
    },
    async run() { for (let i = 0; i < 3; i++) await Promise.all(wins.filter(w => !w.closed).map(w => w.single.step())); },
  };
}

(async () => {
  await t('새것 고르기: 태어난 때, 같으면 id', () => {
    assert.ok(sgNewer({ born: 2, id: 'a' }, { born: 1, id: 'z' }));
    assert.ok(sgNewer({ born: 1, id: 'b' }, { born: 1, id: 'a' }) && !sgNewer({ born: 1, id: 'a' }, { born: 1, id: 'b' }));
  });
  await t('가장 새것 하나만 남음', async () => {
    const r = room(), a = r.open('a', 1), b = r.open('b', 2), c = r.open('c', 3);
    await r.run();
    assert.deepStrictEqual([a.closed, b.closed, c.closed], [true, true, false]);
    assert.ok(a.flushed && b.flushed, '저장하고 닫음');
  });
  await t('새 창이 먼저 알려도(늦게 온 옛 창) 옛 창이 닫힘', async () => {
    const r = room(), b = r.open('b', 2), a = r.open('a', 1);
    await r.run();
    assert.deepStrictEqual([a.closed, b.closed], [true, false]);
  });
  await t('동시에 새로고침(태어난 때 같음)해도 하나는 남음', async () => {
    const r = room(), a = r.open('a', 5), b = r.open('b', 5);
    a.single.hello(); b.single.hello();
    await r.run();
    assert.deepStrictEqual([a.closed, b.closed], [true, false]);
  });
  await t('바쁘면 안 닫고 새 창에 알림 → 한가해지면 닫힘', async () => {
    const r = room(), a = r.open('a', 1, { why: '저장 안 된 글이 있음' }), b = r.open('b', 2);
    await r.run();
    assert.ok(!a.closed);
    assert.strictEqual(b.note, '먼저 열린 창에 저장 안 된 글 — 끝나면 그 창은 저절로 닫혀요');
    a.why = '';
    await r.run();
    assert.ok(a.closed);
    assert.strictEqual(b.note, '');
  });
  await t('저장하다 바빠지면 안 닫음', async () => {
    const r = room(), a = r.open('a', 1, { onFlush: w => { w.why = '저장하지 못한 수업 기록이 있어요'; } }), b = r.open('b', 2);
    await r.run();
    assert.ok(!a.closed && !b.closed);
  });
  await t('새 창이 그사이 닫혔으면 옛 창은 남음', async () => {
    const r = room(), a = r.open('a', 1, { why: '녹음 중' }), b = r.open('b', 2);
    await r.run();
    b.closed = true; a.why = '';
    await r.run();
    assert.ok(!a.closed);
  });
  await t('닫기가 안 먹으면 덮고, 덮인 창은 다른 창을 닫게 하지 않음', async () => {
    const r = room(), a = r.open('a', 1), b = r.open('b', 2, { stuck: true }), c = r.open('c', 3);
    await r.run();
    assert.ok(a.closed && b.covered && !b.closed && !c.covered);
    c.closed = true;
    const d = r.open('d', 0);
    await r.run();
    assert.ok(!d.closed && !d.covered);
  });
  await t('안내줄 말', () => {
    assert.strictEqual(sgLabel('녹음 중이라 다시 켜지 않았어요. 수업을 마친 뒤 눌러 주세요'), '녹음 중인 수업');
    assert.strictEqual(sgLabel('복기 녹음이 남아 있어요. 보내거나 지운 뒤 눌러 주세요'), '보내지 않은 복기 녹음');
    assert.strictEqual(sgLabel('타이머가 도는 중'), '도는 타이머');
    assert.ok(sgNote('저장 안 된 글').startsWith('먼저 열린 창에 '));
  });
  console.log(`${pass} passed`);
})().catch(e => { console.error(e); process.exit(1); });
