// 휴대폰 사진 화면: 자동 확인 실패 알림, 설정·끄기·읽기 실패의 다시 시도/돌아가기.  node tests/test_workspace_features.js
'use strict';
const assert = require('assert');
const { element, clickOn, load, settle } = require('./fake_dom.js');

function screen() {
  const net = { down: false }, intervals = [];
  const window = { setInterval: f => { intervals.push(f); return intervals.length; }, clearInterval() {} };
  const fetch = async url => {
    if (net.down) throw new TypeError('Failed to fetch');
    const body = url === '/api/phone-share' ? { active: false } : { items: [] };
    return { ok: true, json: async () => body };
  };
  load('workspace_features.js', { window, fetch, document: {} });
  return { net, intervals, F: window.WorkspaceFeatures, panel: element('panel') };
}

(async () => {
  {
    const s = screen();
    await s.F.render('photos', s.panel, '2026-11-20');
    assert.ok(!s.panel.innerHTML.includes('PHONE PHOTOS'));
    let notice = null, added = 0;
    const card = s.panel.querySelector('.photo-list-card');
    card.querySelector = sel => (sel === '.photo-watch-error' ? notice : null);
    card.insertAdjacentHTML = (_, html) => {
      added++;
      assert.ok(html.includes('사진을 새로 확인하지 못했어요') && html.includes('data-photo-refresh'));
      notice = { remove: () => { notice = null; } };
    };
    s.panel.contains = () => true;
    const tick = s.intervals.at(-1);
    s.net.down = true;
    await tick(); await tick();
    assert.strictEqual(added, 0, '두 번까지는 조용히');
    await tick(); await tick();
    assert.strictEqual(added, 1);
    s.net.down = false; await tick();
    assert.strictEqual(notice, null, '되면 스스로 사라짐');
    console.log('ok - 사진 자동 확인 세 번 실패 알림');
  }
  for (const [attr, back] of [['data-photo-cloud-setup', 'data-photo-refresh'], ['data-photo-stop', 'data-photo-refresh'], ['data-photo-refresh', 'data-workspace-tab="today"']]) {
    const s = screen();
    s.net.down = true;
    await s.F.handleClick(clickOn(attr), s.panel, '2026-11-20');
    await settle();
    const html = s.panel.innerHTML;
    assert.ok(html.includes('다시 시도') && html.includes('돌아가기') && html.includes(back), attr);
    assert.ok(html.includes('수업 비서에 연결하지 못했어요') && !html.includes('Failed'), attr);
    console.log(`ok - ${attr} 실패하면 다시 시도·돌아가기`);
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
