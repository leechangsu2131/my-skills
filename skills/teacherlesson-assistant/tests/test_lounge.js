const assert = require('node:assert/strict');
const { loungeEscape, loungeMessageText, loungeOAuthUrl, loungeMessageMarkup } = require('../web/workspace_lounge.js');

assert.equal(loungeEscape('<script>&"\''), '&lt;script&gt;&amp;&quot;&#39;');
assert.equal(loungeMessageText('  안녕하세요  '), '안녕하세요');
assert.throws(() => loungeMessageText('  '), /1~500자/);
assert.throws(() => loungeMessageText('가'.repeat(501)), /1~500자/);

const loginUrl = new URL(loungeOAuthUrl(
  { supabase_url: 'https://project.supabase.co/' },
  'http://127.0.0.1:5180/',
  'challenge-value',
));
assert.equal(loginUrl.searchParams.get('provider'), 'google');
assert.equal(loginUrl.searchParams.get('redirect_to'), 'http://127.0.0.1:5180/');
assert.equal(loginUrl.searchParams.get('code_challenge'), 'challenge-value');
assert.equal(loginUrl.searchParams.get('code_challenge_method'), 's256');
assert.equal(loginUrl.searchParams.has('SUPABASE_SERVICE_ROLE_KEY'), false);

const message = loungeMessageMarkup([{
  id: 1, user_id: 'user-1', display_name: '<교사>', body: '<img src=x onerror=alert(1)>',
  created_at: '2026-11-30T00:00:00Z',
}], 'user-1');
assert.match(message, /class="lounge-message own"/);
assert.match(message, /&lt;교사&gt;/);
assert.match(message, /&lt;img src=x onerror=alert\(1\)&gt;/);
assert.doesNotMatch(message, /<img /);

console.log('lounge: 12개 확인 통과');

// 모르는 오류는 우리말 한 줄, 원문은 메일·토큰을 빼고 콘솔에만
const { loungeRedact, loungeFriendly } = require('../web/workspace_lounge.js');
const { element, load, settle } = require('./fake_dom.js');

const secret = 'bad a.b@school.kr Bearer abc.def access_token=zzz eyJhbGciOi.eyJzdWIi.sig';
assert.doesNotMatch(loungeRedact(secret), /school\.kr|abc\.def|zzz|eyJ/);
const warned = [], warn = console.warn;
console.warn = (...a) => warned.push(a.join(' '));
assert.equal(loungeFriendly(new Error(secret)), '라운지에 연결하지 못했어요 — 잠시 뒤 다시 확인해 주세요');
assert.equal(loungeFriendly(new Error('Google 로그인이 필요해요.')), 'Google 로그인이 필요해요.');
console.warn = warn;
assert.equal(warned.length, 1);
assert.doesNotMatch(warned[0], /school\.kr|eyJ/);

// 쓰던 글은 탭을 갔다 와도 남고, 보내면 지워진다. 저장소에는 안 남는다
(async () => {
  const stored = new Map([['lessonAssistantLoungeSession', JSON.stringify({ access_token: 'a', refresh_token: 'r', expires_at: Date.now() + 3600e3 })]]);
  const sessionStorage = { getItem: k => stored.get(k) ?? null, setItem: (k, v) => stored.set(k, v), removeItem: k => stored.delete(k) };
  const window = { location: { search: '', pathname: '/' }, history: { replaceState() {} }, setInterval: () => 1, clearInterval() {} };
  const fetch = async url => ({ ok: true, json: async () => (url === '/api/lounge-config' ? { configured: true, supabase_url: 'http://s', anon_key: 'k', capacity: 30 }
    : url.endsWith('/user') ? { id: 'u', app_metadata: { provider: 'google' } }
      : url.includes('send_teacher') ? [{ id: 1, body: 'x' }] : []) });
  load('workspace_lounge.js', { window, document: { visibilityState: 'visible' }, sessionStorage, fetch });
  const L = window.WorkspaceLounge, panel = element('panel');
  await L.render(panel);
  let box = panel.querySelector('[data-lounge-input]');
  assert.ok(!L.hasDraft());
  box.value = '쓰던 글'; box.listeners.input({ target: box });
  L.stop(); panel.innerHTML = '다른 탭';
  assert.ok(L.hasDraft(), '다른 탭에 있어도 새 판이 저절로 바뀌지 않게');
  await L.render(panel);
  box = panel.querySelector('[data-lounge-input]');
  assert.equal(box.value, '쓰던 글');
  assert.ok(![...stored.values()].some(v => v.includes('쓰던 글')));
  panel.querySelector('[data-lounge-form]').listeners.submit({ preventDefault() {} });
  await settle();
  assert.equal(box.value, '');
  assert.ok(!L.hasDraft());
  await L.render(panel);
  assert.equal(panel.querySelector('[data-lounge-input]').value, '');
  console.log('lounge: 오류 문구·쓰던 글 통과');
})().catch(e => { console.error(e); process.exitCode = 1; });
