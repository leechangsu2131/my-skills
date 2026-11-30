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
