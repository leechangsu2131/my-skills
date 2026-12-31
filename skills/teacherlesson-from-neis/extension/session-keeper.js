// 로그인 자동 연장 (T122, ISSUE-009)
// 나이스 화면의 "남은 시간"이 5분 이하가 되면 '연장' 단추**만** 누르고, 화면 구석 작은 표시로 상태를 보여 준다.
// - 누르는 것은 글자가 '연장'(예: '로그인 연장')인 단추 딱 하나뿐이다. 못 찾거나 둘 이상이면 누르지 않고 표시만 한다.
// - 아이디·비밀번호·쿠키·화면 내용은 읽거나 저장하지 않는다(읽는 것은 남은 시간 글자뿐). 저장하는 것은 켜짐/멈춤 한 가지(chrome.storage.local).
// - 한 탭에서 멈추거나 켜면 다른 NEIS 탭에도 바로 적용한다. 확장을 끄거나 다시 불러오면 옛 탭은 누르기를 그만둔다.
// - content.js 와 같은 격리 공간을 쓰므로 전체를 함수로 감싸 이름이 겹치지 않게 한다.
// - 순수 함수는 Node 로 시험한다(tests/session_keeper.test.js).
(function () {
  'use strict';

  const THRESHOLD_SECONDS = 300;      // 5분 이하가 되면 누른다
  const CHECK_INTERVAL_MS = 15000;    // 15초마다 본다
  const RETRY_GAP_MS = 60000;         // 눌렀는데도 시간이 안 늘면 1분 뒤에 다시
  const MAX_ATTEMPTS = 3;             // 한 번 낮아진 동안 최대 3번까지만
  const NEIS_CONFIG = {
    storageKey: 'sessionKeeperEnabled', badgeId: 'neis-session-keeper', labelPrefix: '',
    timerSelector: '[aria-label="세션 종료 시간"]', buttonSelector: '[aria-label="세션시간"]', buttonText: '세션시간',
  };
  const BUSINESS_PORTAL_CONFIG = {
    storageKey: 'businessPortalSessionKeeperEnabled', badgeId: 'business-portal-session-keeper', labelPrefix: '업무포털 ',
    timerSelector: '.session-info', buttonSelector: '.session-info button.btn-refresh', buttonText: '세션 시간 초기화',
  };
  const K_EDUFINE_CONFIG = {
    storageKey: 'kEdufineSessionKeeperEnabled', badgeId: 'k-edufine-session-keeper', labelPrefix: 'K-에듀파인 ',
    timerSelector: '.sta_TF_TimeCount', buttonSelector: '.btn_TF_Continue', buttonText: '연장',
    clickMode: 'mouse',
  };
  // 지난 시각·날짜가 든 글, 휴가·근무의 '남은 시간'은 로그인 타이머가 아니다
  const NOT_A_TIMER = /마지막|최근|연가|연차|휴가|병가|근무|출장|연수|수업|\d{4}\s*[-./년]\s*\d{1,2}\s*[-./월]/;
  const KEYWORDS = /남은|잔여|로그아웃|세션|로그인\s*시간|접속\s*시간/;
  // '5분 전에 알려 드립니다', '설정: 60분', '잔여 인원 3분' 같은 안내 글. '남은 시간'이라고 쓴 글은 타이머로 본다
  const GUIDANCE = /설정|인원|전에|알려|마다|이상|이내|동안|않으면|없으면/;
  const TIMER_LABEL = /(남은|잔여)\s*시간/;
  const BUTTON_TEXT = /^(로그인|세션|시간|자동)?연장(하기)?$/;

  // "47:12" · "1:02:03" · "12분 30초" · "5분" · "45초" → 초. 못 읽으면 null.
  function parseRemainingSeconds(text) {
    const s = String(text == null ? '' : text);
    let m = s.match(/(?<!\d)(\d{1,2}):(\d{2}):(\d{2})(?!\d)/);
    if (m) return Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]);
    m = s.match(/(?<!\d)(\d{1,3}):(\d{2})(?!\d)/);
    if (m && Number(m[2]) < 60) return Number(m[1]) * 60 + Number(m[2]);
    // 시간·분·초 가운데 처음 나오는 것부터. 셋 다 '없어도 됨'으로 쓰면 글 맨 앞의 빈 글자와 맞아 "남은 시간 5분"을 못 읽는다.
    // 숫자는 처음부터 읽는다('3000초'를 '000초'로, '3,000초'를 '000초'로 읽으면 곧 끝난다고 착각해 누른다)
    m = s.match(/(?<![\d,])(?:(\d{1,5})\s*시간(?:\s*(\d{1,5})\s*분)?(?:\s*(\d{1,5})\s*초)?|(\d{1,5})\s*분(?:\s*(\d{1,5})\s*초)?|(\d{1,5})\s*초)/);
    if (m) return Number(m[1] || 0) * 3600 + Number(m[2] || m[4] || 0) * 60 + Number(m[3] || m[5] || m[6] || 0);
    return null;
  }

  // 글자 조각들(화면의 짧은 글)에서 남은 시간을 고른다. "남은 시간" 같은 말이 든 조각만 보고,
  // 서로 다른 값이 둘 이상이면(어느 것이 맞는지 모르므로) null.
  function findRemainingSeconds(texts) {
    const values = new Set();
    for (const raw of texts || []) {
      const t = String(raw == null ? '' : raw).replace(/\s+/g, ' ').trim();
      if (!t || t.length > 40 || !KEYWORDS.test(t) || NOT_A_TIMER.test(t)) continue;
      if (GUIDANCE.test(t) && !TIMER_LABEL.test(t)) continue;
      const v = parseRemainingSeconds(t);
      if (v !== null) values.add(v);
    }
    return values.size === 1 ? [...values][0] : null;
  }

  // 단추 후보 [{text, disabled, visible}] 에서 연장 단추를 고른다. 딱 하나일 때만 {index}.
  function pickExtendButton(candidates) {
    const hits = [];
    (candidates || []).forEach((c, i) => {
      if (!c || c.disabled || c.visible === false) return;
      if (BUTTON_TEXT.test(String(c.text || '').replace(/\s+/g, ''))) hits.push(i);
    });
    if (hits.length === 1) return { index: hits[0] };
    return { index: -1, reason: hits.length ? 'many' : 'none' };
  }

  function pickConfiguredButton(candidates, exactText) {
    const target = String(exactText || '').replace(/\s+/g, '');
    const hits = [];
    (candidates || []).forEach((candidate, index) => {
      if (!candidate || candidate.disabled || candidate.visible === false) return;
      if (String(candidate.text || '').replace(/\s+/g, '') === target) hits.push(index);
    });
    if (hits.length === 1) return { index: hits[0] };
    return { index: -1, reason: hits.length ? 'many' : 'none' };
  }

  // 한 번 살펴본 뒤 할 일. state = {attempts, lastClickAt, lastExtendedAt}. 돌려줌: {action:'click'|'none', status, state}
  // status: unknown(시간 못 읽음) · waiting(5분 넘게 남음) · no-button · many-buttons · clicked · stuck(눌러도 안 늘어남)
  function nextStep(state, now, remaining, pick) {
    const st = { attempts: 0, lastClickAt: 0, lastExtendedAt: 0, ...state };
    if (remaining === null || remaining === undefined) {
      // 시간이 팝업에서만 보이면 연장 뒤에 '다시 늘어난 값'을 못 본다. 마지막으로 누른 지 5분이 지나도록 못 읽으면
      // 그 번은 끝난 것으로 보고 횟수를 되돌린다(안 그러면 3번 뒤로는 새로 고칠 때까지 안 누름).
      const over = st.lastClickAt && now - st.lastClickAt >= THRESHOLD_SECONDS * 1000;
      return { action: 'none', status: 'unknown', state: over ? { ...st, attempts: 0, lastClickAt: 0 } : st };
    }
    if (remaining > THRESHOLD_SECONDS) {
      // 눌렀던 뒤 시간이 다시 늘었으면 연장이 된 것: 그때 누른 시각을 '마지막 연장'으로 남기고 다음 번을 위해 되돌린다
      return { action: 'none', status: 'waiting', state: { attempts: 0, lastClickAt: 0, lastExtendedAt: st.lastClickAt || st.lastExtendedAt } };
    }
    if (!pick || pick.index < 0) {
      return { action: 'none', status: pick && pick.reason === 'many' ? 'many-buttons' : 'no-button', state: st };
    }
    if (st.attempts >= MAX_ATTEMPTS) return { action: 'none', status: 'stuck', state: st };
    if (st.lastClickAt && now - st.lastClickAt < RETRY_GAP_MS) return { action: 'none', status: 'clicked', state: st };
    return { action: 'click', status: 'clicked', state: { ...st, attempts: st.attempts + 1, lastClickAt: now } };
  }

  const STATUS_TEXT = {
    off: '연장 멈춤',
    unknown: '남은 시간을 못 읽음',
    waiting: '지켜보는 중',
    'no-button': '연장 단추를 못 찾음',
    'many-buttons': '연장 단추가 여러 개라 안 누름',
    clicked: '연장 눌렀어요',
    stuck: '눌렀는데 안 늘어남',
  };

  function pad(n) { return String(n).padStart(2, '0'); }
  function clock(ms) { const d = new Date(ms); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; }
  function badgeText(enabled, status, lastExtendedAt, config = NEIS_CONFIG) {
    if (!enabled) return '🔒 ' + config.labelPrefix + STATUS_TEXT.off;
    const base = (status === 'waiting' ? '🟢 ' : '🟡 ') + config.labelPrefix + (STATUS_TEXT[status] || STATUS_TEXT.waiting);
    return lastExtendedAt ? `${base} · 마지막 연장 ${clock(lastExtendedAt)}` : base;
  }

  function hostConfig(hostname) {
    const host = String(hostname || '').toLowerCase();
    if (host === 'gbe.eduptl.kr') return BUSINESS_PORTAL_CONFIG;
    if (host === 'klef.gbe.kr') return K_EDUFINE_CONFIG;
    if (host.endsWith('.neis.go.kr')) return NEIS_CONFIG;
    return null;
  }

  // ──────── 화면(브라우저에서만) ────────
  function realVisible(el) {
    if (!el) return false;
    let style = null;
    try { if (typeof getComputedStyle === 'function') style = getComputedStyle(el); } catch (e) { return false; }
    if (style && (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse' || Number(style.opacity) === 0)) return false;
    return Boolean(el.offsetParent !== null || (el.getClientRects && el.getClientRects().length));
  }

  function shortTexts(doc, isVisible = realVisible) {
    return Array.from(doc.querySelectorAll('span,div,strong,em,b,p,label,li,td,th,a'))
      .filter(el => el.id !== NEIS_CONFIG.badgeId && el.id !== BUSINESS_PORTAL_CONFIG.badgeId && isVisible(el))   // 우리 표시와 숨은 글(닫힌 팝업 등)은 읽지 않는다
      .map(el => el.textContent || '').filter(t => t.length > 0 && t.length <= 40);
  }

  function buttonCandidates(doc, isVisible = realVisible, selector = '') {
    const els = Array.from(doc.querySelectorAll(selector || 'button,a,input[type=button],input[type=submit],[role=button]'));
    return {
      els,
      list: els.map(el => ({
        text: el.tagName === 'INPUT' ? (el.value || '') : ((el.textContent || '').trim() || el.getAttribute?.('aria-label') || el.title || ''),
        disabled: Boolean(el.disabled) || (el.getAttribute && el.getAttribute('aria-disabled') === 'true')
          || /(^|\s)(disabled|cl-disabled|btn_disabled)(\s|$)/i.test(String(el.className || '')),
        visible: isVisible(el),
      })),
    };
  }

  function clickExtendButton(el, config) {
    if (!el) return false;
    // K-에듀파인(Nexacro)은 DOM click 리스너가 없고 body mousedown → window mouseup 으로만 버튼을 처리한다.
    if (config && config.clickMode === 'mouse' && typeof el.dispatchEvent === 'function' && typeof MouseEvent === 'function') {
      const rect = typeof el.getBoundingClientRect === 'function' ? el.getBoundingClientRect() : null;
      const clientX = rect ? rect.left + rect.width / 2 : 0;
      const clientY = rect ? rect.top + rect.height / 2 : 0;
      const baseX = typeof window !== 'undefined' && typeof window.screenX === 'number' ? window.screenX : 0;
      const baseY = typeof window !== 'undefined' && typeof window.screenY === 'number' ? window.screenY : 0;
      const base = { bubbles: true, cancelable: true, button: 0, clientX, clientY, screenX: clientX + baseX, screenY: clientY + baseY };
      el.dispatchEvent(new MouseEvent('mousedown', { ...base, buttons: 1 }));
      el.dispatchEvent(new MouseEvent('mouseup', { ...base, buttons: 0 }));
      return true;
    }
    el.click();
    return true;
  }

  function scopedRemainingSeconds(doc, config, isVisible = realVisible) {
    const elements = Array.from(doc.querySelectorAll(config.timerSelector || '')).filter(isVisible);
    if (elements.length !== 1) return null;
    return parseRemainingSeconds(elements[0].textContent || '');
  }

  function start(config) {
    let enabled = true;
    let state = { attempts: 0, lastClickAt: 0, lastExtendedAt: 0 };
    let status = 'waiting';
    const badge = document.createElement('div');
    badge.id = config.badgeId;
    badge.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:2147483000;padding:3px 8px;border-radius:10px;background:rgba(0,0,0,.65);color:#fff;font:12px/1.4 sans-serif;cursor:pointer;user-select:none';
    badge.title = '누르면 자동 연장을 끄고 켭니다';
    const paint = () => { badge.textContent = badgeText(enabled, status, state.lastExtendedAt, config); };
    let timer = null;
    const attached = () => {   // 확장을 끄거나 다시 불러오면 옛 탭에서는 chrome.runtime.id 가 없어진다
      try { return Boolean(chrome.runtime && chrome.runtime.id); } catch (e) { return false; }
    };
    const tick = () => {
      if (!attached()) {
        if (timer !== null) clearInterval(timer);
        badge.textContent = '🔒 확장이 바뀌어 멈춤 · 새로 고침해 주세요';
        return;
      }
      if (!enabled) { status = 'off'; paint(); return; }
      const remaining = scopedRemainingSeconds(document, config);
      const { els, list } = buttonCandidates(document, realVisible, config.buttonSelector);
      const pick = remaining !== null && remaining <= THRESHOLD_SECONDS
        ? pickConfiguredButton(list, config.buttonText)
        : null;
      const step = nextStep(state, Date.now(), remaining, pick);
      state = step.state;
      status = step.status;
      if (step.action === 'click') clickExtendButton(els[pick.index], config);   // 연장 단추 말고는 아무것도 누르지 않는다
      paint();
    };
    badge.addEventListener('click', () => {
      enabled = !enabled;
      try { chrome.storage.local.set({ [config.storageKey]: enabled }); } catch (e) { /* 저장 못 해도 이번 화면은 바뀜 */ }
      tick();
    });
    try {
      chrome.storage.local.get(config.storageKey, v => { if (v && v[config.storageKey] === false) enabled = false; tick(); });
    } catch (e) { /* 저장소가 없으면 기본(켜짐) */ }
    try {
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area !== 'local' || !changes[config.storageKey]) return;
        const next = changes[config.storageKey].newValue !== false;
        if (next === enabled) return;   // 이 탭에서 누른 것은 이미 반영함
        enabled = next;
        tick();
      });
    } catch (e) { /* 다른 탭 변화를 못 들어도 이 탭의 단추는 동작 */ }
    document.documentElement.appendChild(badge);
    paint();
    timer = setInterval(tick, CHECK_INTERVAL_MS);
  }

  const api = { parseRemainingSeconds, findRemainingSeconds, pickExtendButton, pickConfiguredButton, nextStep, badgeText, hostConfig, shortTexts, buttonCandidates, clickExtendButton, scopedRemainingSeconds, THRESHOLD_SECONDS, RETRY_GAP_MS, MAX_ATTEMPTS };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else if (typeof document !== 'undefined' && window.top === window) {
    const config = hostConfig(location.hostname);
    if (config) start(config);   // 허용한 NEIS·업무포털의 맨 위 화면에서만(안쪽 틀은 확인 필요)
  }
})();
