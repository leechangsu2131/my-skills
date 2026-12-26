// Supabase Google Auth + row-level protected, text-only lounge.
function loungeEscape(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
}

function loungeMessageText(value) {
  const text = String(value ?? '').trim();
  if (!text || text.length > 500) throw new Error('메시지는 1~500자로 입력해 주세요.');
  return text;
}

function loungeOAuthUrl(config, redirectTo, challenge) {
  const url = new URL(`${String(config.supabase_url).replace(/\/$/, '')}/auth/v1/authorize`);
  url.searchParams.set('provider', 'google');
  url.searchParams.set('redirect_to', redirectTo);
  url.searchParams.set('code_challenge', challenge);
  url.searchParams.set('code_challenge_method', 's256');
  return url.toString();
}

function loungeMessageMarkup(items, currentUserId) {
  if (!items.length) return '<p class="lounge-empty">첫 인사를 남겨 보세요.</p>';
  return items.map(item => {
    const own = item.user_id === currentUserId;
    const timestamp = new Date(item.created_at);
    const time = Number.isNaN(timestamp.getTime()) ? '' : timestamp.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });
    return `<article class="lounge-message${own ? ' own' : ''}"><div class="lounge-message-head"><b>${loungeEscape(item.display_name || '선생님')}</b><time datetime="${loungeEscape(item.created_at || '')}">${loungeEscape(time)}</time></div><p>${loungeEscape(item.body || '')}</p></article>`;
  }).join('');
}

const LOUNGE_UNKNOWN = '라운지에 연결하지 못했어요 — 잠시 뒤 다시 확인해 주세요';

// 콘솔에 남길 원문에서 메일·토큰·열쇠를 지운다
function loungeRedact(value) {
  return String(value ?? '')
    .replace(/[^\s@"'<>=]+@[^\s@"'<>]+/g, '[메일]')
    .replace(/(Bearer\s+|(?:token|code|apikey|key|verifier)["']?\s*[=:]\s*["']?)[^\s&"',}]+/gi, '$1[토큰]')
    .replace(/eyJ[\w.-]+|[\w-]{32,}/g, '[토큰]');
}

// 모르는 오류는 원문 대신 우리말 한 줄. 우리가 쓴 우리말 까닭은 그대로.
function loungeFriendly(error) {
  const text = String(error?.message ?? error ?? '');
  if (/[가-힣]/.test(text)) return text;
  console.warn('[라운지]', loungeRedact(text));
  return LOUNGE_UNKNOWN;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { loungeEscape, loungeMessageText, loungeOAuthUrl, loungeMessageMarkup, loungeRedact, loungeFriendly };
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  (() => {
    const SESSION_KEY = 'lessonAssistantLoungeSession';
    const PKCE_KEY = 'lessonAssistantLoungeVerifier';
    let config = null;
    let session = null;
    let membership = null;
    let currentPanel = null;
    let pollTimer = null;
    let pollBusy = false;
    let sendBusy = false;
    let messagesCache = [];
    let draft = '';   // 쓰던 글 — 이 창 안에서만 들고 있다(저장소·서버에 안 남김)

    function setSession(value) {
      session = value;
      try {
        if (value) sessionStorage.setItem(SESSION_KEY, JSON.stringify(value));
        else sessionStorage.removeItem(SESSION_KEY);
      } catch (_) { /* Private browsing may disable session storage; the current tab still works. */ }
    }

    function readSession() {
      if (session) return session;
      try {
        const saved = JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null');
        if (saved?.access_token && saved?.refresh_token && Number(saved.expires_at) > Date.now()) session = saved;
      } catch (_) { session = null; }
      return session;
    }

    function sessionFrom(payload) {
      const expiresIn = Math.max(60, Number(payload.expires_in) || 3600);
      setSession({
        access_token: payload.access_token,
        refresh_token: payload.refresh_token,
        expires_at: Date.now() + expiresIn * 1000,
      });
    }

    async function readJson(response) {
      let data = {};
      try { data = await response.json(); } catch (_) { /* Keep the generic response message. */ }
      if (!response.ok) throw new Error(loungeErrorMessage(data));
      return data;
    }

    function loungeErrorMessage(data) {
      const raw = String(data?.message || data?.msg || data?.error_description || data?.error || '');
      if (raw.includes('lounge_full')) return '라운지 정원 30명이 모두 찼어요.';
      if (raw.includes('google_login_required')) return 'Google 계정으로 로그인해 주세요.';
      if (raw.includes('lounge_membership_required')) return '라운지 참여 자격을 확인하지 못했어요. 다시 로그인해 주세요.';
      if (raw.includes('message_rate_limited')) return '메시지는 2초에 한 번 보낼 수 있어요.';
      if (raw.includes('message_length_invalid')) return '메시지는 1~500자로 입력해 주세요.';
      return loungeFriendly(raw);
    }

    async function loadConfig() {
      if (config) return config;
      const response = await fetch('/api/lounge-config', { cache: 'no-store' });
      config = await readJson(response);
      return config;
    }

    async function authRequest(path, { method = 'GET', body, token } = {}) {
      const headers = { apikey: config.anon_key };
      if (body !== undefined) headers['Content-Type'] = 'application/json';
      if (token) headers.Authorization = `Bearer ${token}`;
      const response = await fetch(`${config.supabase_url}/auth/v1${path}`, {
        method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store',
      });
      return readJson(response);
    }

    async function refreshSession() {
      const old = readSession();
      if (!old) throw new Error('Google 로그인이 필요해요.');
      if (old.expires_at > Date.now() + 60_000) return old;
      const payload = await authRequest('/token?grant_type=refresh_token', {
        method: 'POST', body: { refresh_token: old.refresh_token },
      });
      sessionFrom(payload);
      return readSession();
    }

    async function apiRequest(path, { method = 'GET', body } = {}) {
      const active = await refreshSession();
      const headers = { apikey: config.anon_key, Authorization: `Bearer ${active.access_token}` };
      if (body !== undefined) headers['Content-Type'] = 'application/json';
      const response = await fetch(`${config.supabase_url}${path}`, {
        method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store',
      });
      return readJson(response);
    }

    function base64Url(bytes) {
      let binary = '';
      for (const byte of bytes) binary += String.fromCharCode(byte);
      return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }

    async function startGoogleLogin() {
      const values = crypto.getRandomValues(new Uint8Array(48));
      const verifier = base64Url(values);
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
      const challenge = base64Url(new Uint8Array(digest));
      sessionStorage.setItem(PKCE_KEY, verifier);
      const redirectTo = `${window.location.origin}${window.location.pathname}`;
      window.location.assign(loungeOAuthUrl(config, redirectTo, challenge));
    }

    function cleanCallbackUrl() {
      window.history.replaceState(null, '', window.location.pathname);
    }

    async function finishGoogleLogin() {
      const params = new URLSearchParams(window.location.search);
      const providerError = params.get('error_description') || params.get('error');
      const code = params.get('code');
      if (providerError) {
        cleanCallbackUrl();
        console.warn('[라운지]', loungeRedact(providerError));
        return 'Google 로그인을 마치지 못했어요 — 다시 눌러 주세요';
      }
      if (!code) return '';
      let verifier = '';
      try { verifier = sessionStorage.getItem(PKCE_KEY) || ''; } catch (_) { /* Show the recovery message below. */ }
      if (!verifier) {
        cleanCallbackUrl();
        return '로그인 확인값이 이 창에 없어요. Google 로그인을 다시 눌러 주세요.';
      }
      try {
        const payload = await authRequest('/token?grant_type=pkce', {
          method: 'POST', body: { auth_code: code, code_verifier: verifier },
        });
        sessionFrom(payload);
        sessionStorage.removeItem(PKCE_KEY);
        cleanCallbackUrl();
        return '';
      } catch (error) {
        cleanCallbackUrl();
        return loungeFriendly(error);
      }
    }

    async function currentUser() {
      const active = await refreshSession();
      const user = await authRequest('/user', { token: active.access_token });
      const providers = user?.app_metadata?.providers || [];
      if (user?.app_metadata?.provider !== 'google' && !providers.includes('google')) {
        setSession(null);
        throw new Error('이 라운지는 Google 로그인만 사용할 수 있어요.');
      }
      const metadata = user.user_metadata || {};
      const name = String(metadata.full_name || metadata.name || metadata.given_name || '선생님').trim().slice(0, 40) || '선생님';
      return { id: user.id, display_name: name };
    }

    async function joinLounge() {
      const result = await apiRequest('/rest/v1/rpc/join_teacher_lounge', { method: 'POST', body: {} });
      membership = Array.isArray(result) ? result[0] : result;
      return membership;
    }

    function renderSetup(panel) {
      panel.innerHTML = `<div class="workspace-heading"><div><h1>라운지</h1><p>교사끼리 나누는 짧은 대화 공간이에요.</p></div></div>
        <section class="workspace-card lounge-setup"><h2>연결 설정이 필요해요</h2><p>${loungeEscape(config?.message || "총괄(Claude)에게 '라운지 연결'이라고 말해 주세요.")}</p><a class="workspace-secondary lounge-setup-link" href="/lounge-setup" target="_blank" rel="noopener">설정 안내</a></section>`;
    }

    function renderLogin(panel, message = '') {
      stopPolling();
      panel.innerHTML = `<div class="workspace-heading"><div><h1>라운지</h1><p>Google 계정으로 로그인한 선생님 중 먼저 들어온 30명이 함께해요.</p></div></div>
        <section class="workspace-card lounge-login"><div class="lounge-login-icon" aria-hidden="true">☕</div><h2>선생님들과 이야기 나누기</h2><p>메시지는 최대 7일 보관되고, 이후 자동으로 정리돼요. 채팅에 학생 개인정보를 적지 마세요.</p><button type="button" class="workspace-primary" data-lounge-login>Google 계정으로 로그인</button><p class="lounge-status" role="status">${loungeEscape(message)}</p></section>`;
    }

    function renderConnectionError(panel, message) {
      stopPolling();
      panel.innerHTML = `<div class="workspace-heading"><div><h1>라운지 연결</h1><p>로그인과 채팅 표 설정을 확인해 주세요.</p></div></div>
        <section class="workspace-card lounge-setup"><h2>연결을 마치지 못했어요</h2><p class="lounge-status is-error">${loungeEscape(message)}</p><div class="lounge-error-actions"><button type="button" class="workspace-primary" data-lounge-retry>다시 확인</button>${readSession() ? '<button type="button" class="workspace-secondary" data-lounge-logout>로그아웃</button>' : ''}</div><a class="lounge-setup-link" href="/lounge-setup" target="_blank" rel="noopener">설정 안내</a></section>`;
    }

    function renderMessages(items, userId) {
      const list = currentPanel?.querySelector('[data-lounge-messages]');
      if (!list) return;
      const stayAtBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 90;
      const ordered = [...items].reverse();
      list.innerHTML = loungeMessageMarkup(ordered, userId);
      if (stayAtBottom) list.scrollTop = list.scrollHeight;
    }

    function showStatus(message, error = false) {
      const status = currentPanel?.querySelector('[data-lounge-status]');
      if (!status) return;
      status.textContent = message;
      status.classList.toggle('is-error', error);
    }

    async function refreshMessages() {
      if (pollBusy || sendBusy || !currentPanel || document.visibilityState !== 'visible') return;
      pollBusy = true;
      try {
        const query = new URLSearchParams({
          select: 'id,user_id,display_name,body,created_at',
          created_at: `gte.${new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString()}`,
          order: 'id.desc', limit: '50',
        });
        const messages = await apiRequest(`/rest/v1/teacher_lounge_messages?${query.toString()}`);
        if (!currentPanel) return;
        messagesCache = Array.isArray(messages) ? messages : [];
        renderMessages(messagesCache, session?.user_id);
        showStatus('연결됨 · 15초마다 새 글을 확인해요.');
      } catch (error) {
        showStatus(loungeFriendly(error), true);
      } finally {
        pollBusy = false;
      }
    }

    function startPolling() {
      if (pollTimer !== null) window.clearInterval(pollTimer);
      pollTimer = window.setInterval(refreshMessages, (config.poll_seconds || 15) * 1000);
    }

    function stopPolling() {
      if (pollTimer !== null) window.clearInterval(pollTimer);
      pollTimer = null;
      currentPanel = null;
    }

    async function sendMessage(panel) {
      const input = panel.querySelector('[data-lounge-input]');
      const button = panel.querySelector('[data-lounge-send]');
      if (!input || !button) return;
      let message;
      try { message = loungeMessageText(input.value); }
      catch (error) { showStatus(error.message, true); return; }
      if (sendBusy) return;
      sendBusy = true;
      button.disabled = true;
      try {
        const inserted = await apiRequest('/rest/v1/rpc/send_teacher_lounge_message', { method: 'POST', body: { message_text: message } });
        // 보낸 글만 지운다 — 다른 탭에 갔다 와 새로 그려진 칸도
        if (draft.trim() === message) draft = '';
        for (const box of [input, panel.querySelector('[data-lounge-input]')]) {
          if (box && box.value.trim() === message) box.value = '';
        }
        const counter = panel.querySelector('[data-lounge-count]');
        if (counter) counter.textContent = `${draft.length} / 500`;
        const sent = Array.isArray(inserted) ? inserted[0] : inserted;
        if (sent?.id) {
          messagesCache = [sent, ...messagesCache].slice(0, 50);
          renderMessages(messagesCache, session?.user_id);
        }
        sendBusy = false;
        showStatus('메시지를 보냈어요.');
      } catch (error) {
        showStatus(loungeFriendly(error), true);
      } finally {
        sendBusy = false;
        if (button.isConnected) button.disabled = false;
      }
    }

    async function render(panel) {
      stopPolling();
      currentPanel = panel;
      panel.innerHTML = '<section class="workspace-card workspace-loading">라운지 연결을 확인하고 있어요…</section>';
      try {
        await loadConfig();
        if (!config.configured) return renderSetup(panel);
        const callbackMessage = await finishGoogleLogin();
        if (callbackMessage) return renderLogin(panel, callbackMessage);
        let user = null;
        if (readSession()) user = await currentUser();
        if (!user) return renderLogin(panel);
        session.user_id = user.id;
        session.display_name = user.display_name;
        setSession(session);
        const joined = await joinLounge();
        const count = Number(joined?.member_count) || 0;
        panel.innerHTML = `<div class="workspace-heading"><div><h1>라운지</h1><p>안녕하세요, ${loungeEscape(user.display_name)} 선생님.</p></div><div class="lounge-heading-actions"><span class="workspace-count">${count} / ${config.capacity}명</span><button type="button" class="workspace-secondary" data-lounge-logout>로그아웃</button></div></div>
          <section class="workspace-card lounge-chat-card"><div class="workspace-card-head"><div><h2>선생님 라운지</h2><span class="lounge-retention">메시지는 7일 후 자동 정리 · 학생 개인정보를 쓰지 마세요</span></div><button type="button" class="workspace-secondary" data-lounge-refresh>새로 읽기</button></div>
            <div class="lounge-messages" data-lounge-messages aria-live="polite"><p class="workspace-loading">최근 대화를 불러오고 있어요…</p></div>
            <form class="lounge-compose" data-lounge-form><label class="sr-only" for="loungeMessageInput">메시지</label><textarea id="loungeMessageInput" data-lounge-input maxlength="500" rows="2" placeholder="선생님들과 나눌 말을 적어 주세요" required></textarea><div class="lounge-compose-footer"><span data-lounge-status class="lounge-status" role="status">연결 중…</span><span data-lounge-count>0 / 500</span><button type="submit" class="workspace-primary" data-lounge-send>보내기</button></div></form>
          </section>`;
        currentPanel = panel;
        panel.querySelector('[data-lounge-form]')?.addEventListener('submit', event => {
          event.preventDefault();
          sendMessage(panel);
        });
        panel.querySelector('[data-lounge-input]')?.addEventListener('input', event => {
          draft = event.target.value;
          panel.querySelector('[data-lounge-count]').textContent = `${draft.length} / 500`;
        });
        const box = panel.querySelector('[data-lounge-input]');
        if (box && draft) {
          box.value = draft;
          panel.querySelector('[data-lounge-count]').textContent = `${draft.length} / 500`;
        }
        startPolling();
        await refreshMessages();
      } catch (error) {
        if (config?.configured) renderConnectionError(panel, loungeFriendly(error));
        else renderSetup(panel);
      }
    }

    async function logout(panel) {
      const active = readSession();
      if (active && config?.configured) {
        try { await authRequest('/logout?scope=local', { method: 'POST', token: active.access_token }); }
        catch (_) { /* Local sign-out still clears this tab's session. */ }
      }
      setSession(null);
      membership = null;
      draft = '';   // 함께 쓰는 PC — 다음 사람에게 안 보이게
      await renderLogin(panel);
    }

    async function handleClick(event, panel) {
      if (event.target.closest('[data-lounge-login]')) {
        try { await startGoogleLogin(); }
        catch (error) { renderLogin(panel, loungeFriendly(error)); }
        return true;
      }
      if (event.target.closest('[data-lounge-logout]')) {
        await logout(panel);
        return true;
      }
      if (event.target.closest('[data-lounge-refresh]')) {
        await refreshMessages();
        return true;
      }
      if (event.target.closest('[data-lounge-retry]')) {
        config = null;
        await render(panel);
        return true;
      }
      return false;
    }

    window.WorkspaceLounge = { render, handleClick, stop: stopPolling, hasDraft: () => draft.trim() !== '' };   // 새 판이 저절로 바뀌며 잃지 않게
  })();
}
