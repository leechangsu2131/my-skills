// 로그인 직후 공지 팝업의 '1주일 보지 않기'만 선택한다.
// 일반 확인·상신·제출·저장 대화상자는 건드리지 않는다.
(function () {
  'use strict';

  const CONTROL_SELECTOR = 'button,a,input[type=button],input[type=submit],[role=button],[class*=Button],[class*=button]';
  const NOTICE_MARKER = /popup|notice|noti|alert|dialog|modal|layer|공지|알림|안내/i;
  const WEEK_LABELS = new Set([
    '1주일보지않기', '1주일동안보지않기', '1주일간보지않기',
    '일주일보지않기', '일주일동안보지않기', '일주일간보지않기',
  ]);
  const STOP_AFTER_MS = 5 * 60 * 1000;
  const OBSERVER_DEBOUNCE_MS = 150;
  const MAX_ANCESTORS = 10;

  function normalizeLabel(value) {
    return String(value == null ? '' : value).replace(/[\s\u200b-\u200d\ufeff.,·:!?()[\]{}]/g, '');
  }

  function isOneWeekLabel(value) {
    return WEEK_LABELS.has(normalizeLabel(value));
  }

  function pickOneWeekNoticeButtons(candidates) {
    const byContainer = new Map();
    for (const candidate of candidates || []) {
      if (!candidate || !candidate.container || candidate.visible === false || candidate.disabled || !isOneWeekLabel(candidate.text)) continue;
      const list = byContainer.get(candidate.container) || [];
      list.push(candidate);
      byContainer.set(candidate.container, list);
    }
    // 팝업 한 개 안에 같은 이름의 선택이 둘 이상이면 어느 것을 눌러야 할지 결정하지 않는다.
    return [...byContainer.values()].filter(items => items.length === 1).map(items => items[0]);
  }

  function realVisible(el) {
    if (!el) return false;
    let style;
    try { style = getComputedStyle(el); } catch (e) { return false; }
    if (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse' || Number(style.opacity) === 0) return false;
    const rect = el.getBoundingClientRect?.();
    return Boolean(rect && rect.width > 0 && rect.height > 0);
  }

  function noticeContainer(el) {
    let node = el && el.parentElement;
    for (let depth = 0; node && depth < MAX_ANCESTORS; depth++, node = node.parentElement) {
      const role = String(node.getAttribute?.('role') || '').toLowerCase();
      const marker = [node.id, node.className, node.getAttribute?.('aria-label'), node.getAttribute?.('title')]
        .map(value => String(value || '')).join(' ');
      if (node.tagName === 'DIALOG' || role === 'dialog' || role === 'alertdialog'
        || node.getAttribute?.('aria-modal') === 'true' || NOTICE_MARKER.test(marker)) return node;
    }
    return null;
  }

  function candidates(doc, isVisible = realVisible) {
    return Array.from(doc.querySelectorAll(CONTROL_SELECTOR)).map(el => ({
      el,
      text: el.tagName === 'INPUT' ? (el.value || '') : ((el.textContent || '').trim() || el.getAttribute?.('aria-label') || el.title || ''),
      disabled: Boolean(el.disabled) || el.getAttribute?.('aria-disabled') === 'true',
      visible: isVisible(el),
      container: noticeContainer(el),
    }));
  }

  function dismissOneWeekNotices(doc, seen = new WeakSet(), isVisible = realVisible) {
    const selected = pickOneWeekNoticeButtons(candidates(doc, isVisible));
    let clicked = 0;
    for (const candidate of selected) {
      if (seen.has(candidate.container) || candidate.el.isConnected === false) continue;
      // 먼저 표시해 클릭이 DOM 변화를 일으켜도 같은 팝업을 반복해서 누르지 않게 한다.
      seen.add(candidate.container);
      candidate.el.click();
      clicked++;
    }
    return clicked;
  }

  function start(doc = document, win = window) {
    const root = doc.documentElement;
    if (!root || typeof MutationObserver !== 'function') return null;
    const seen = new WeakSet();
    let debounce = null;
    let observer;
    const run = () => dismissOneWeekNotices(doc, seen);
    const schedule = () => {
      if (debounce !== null) clearTimeout(debounce);
      debounce = setTimeout(run, OBSERVER_DEBOUNCE_MS);
    };
    run();
    observer = new MutationObserver(schedule);
    observer.observe(root, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'style', 'hidden', 'aria-hidden'] });
    win.setTimeout(() => observer.disconnect(), STOP_AFTER_MS);
    return observer;
  }

  const api = { normalizeLabel, isOneWeekLabel, pickOneWeekNoticeButtons, noticeContainer, candidates, dismissOneWeekNotices, start };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else if (typeof document !== 'undefined') start();
})();
