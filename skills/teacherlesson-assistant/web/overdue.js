/**
 * overdue.js — 지난 미완료 차시 알림 (ISSUE-043)
 *
 * `/api/state` 의 `overdue` 목록(과목·차시·원래 날짜·교시)을 오늘 교시 위에 알림으로 보여 준다.
 * 위쪽 함수는 순수 함수(브라우저·Node 공용, DOM 에 의존하지 않음, Node 시험: tests/test_overdue.js),
 * 아래 renderOverdue 만 화면(DOM)을 쓴다. [이 교시로 가져오기]는 index.html 의 bringOverdue 가 처리한다
 * (기존 확인 창을 그대로 띄우며, 자동으로 DB 를 바꾸지 않는다).
 */

/** 'YYYY-MM-DD' 두 날짜 사이 일수(앞 날짜 → 뒤 날짜). 형식이 틀리면 null. */
function daysBetween(fromIso, toIso) {
  const re = /^(\d{4})-(\d{2})-(\d{2})/;
  const a = re.exec(String(fromIso || '')), b = re.exec(String(toIso || ''));
  if (!a || !b) return null;
  const ms = (m) => Date.UTC(+m[1], +m[2] - 1, +m[3]);
  return Math.round((ms(b) - ms(a)) / 86400000);
}

/** 한 항목을 한 줄 글로. 예) "11/24 3교시 · 국어 5차시 실천하기 (1일 전)" */
function overdueLine(item, todayIso) {
  const m = /^\d{4}-(\d{2})-(\d{2})/.exec(String((item && item.original_date) || ''));
  const when = m ? `${m[1]}/${m[2]}` : '날짜 없음';
  const period = item && item.original_period ? ` ${item.original_period}교시` : '';
  const ago = daysBetween(item && item.original_date, todayIso);
  const agoText = ago !== null && ago > 0 ? ` (${ago}일 전)` : '';
  const lesson = item && item.lesson ? ` ${item.lesson}차시` : '';
  const title = item && item.title && item.title !== `${item.lesson}차시` ? ` ${item.title}` : '';
  return `${when}${period} · ${(item && item.subject) || ''}${lesson}${title}${agoText}`;
}

/** 알림 제목. 없으면 ''. */
function overdueSummary(items) {
  const n = Array.isArray(items) ? items.length : 0;
  return n ? `지난 미완료 ${n}개` : '';
}

/** 오래된 날짜가 위로 오게 정렬한 새 배열(원본은 건드리지 않음). */
function sortOverdue(items) {
  return (Array.isArray(items) ? items : []).slice().sort((a, b) =>
    String(a.original_date || '').localeCompare(String(b.original_date || '')) || (a.original_period || 99) - (b.original_period || 99));
}

/**
 * 가져오기 방식 고르기: 지금 보는 교시(cur)와 같은 과목이면 'catch-up'(같은 과목 차시 고르기),
 * 다른 과목이면 'replace'(과목·차시 바꾸기). 지금 교시가 없거나 예정(planned)이 아니면 null.
 */
function bringMode(item, cur) {
  if (!item || !cur || !cur.record_key || !cur.slot_id || cur.status !== 'planned') return null;
  return item.subject === cur.subject ? 'catch-up' : 'replace';
}

function renderOverdue(rawItems) {
  const box = document.getElementById('overdue');
  if (!box) return;
  const items = sortOverdue(rawItems);
  box.hidden = !items.length;
  if (!items.length) {
    box.innerHTML = '';
    return;
  }
  const today = typeof S !== 'undefined' && S ? S.date : '';
  box.innerHTML = `<details class="overdue-banner" open><summary>⏰ ${esc(overdueSummary(items))}</summary>${items.map((item, index) => {
    const lesson = item.lesson ? `${esc(item.lesson)}차시 · ` : '';
    const ago = daysBetween(item.original_date, today);
    const when = `${esc(item.original_date)} · ${item.original_period ? esc(item.original_period) + '교시' : '교시 없음'}${ago !== null && ago > 0 ? ` (${ago}일 전)` : ''}`;
    return `<div class="overdue-item"><span><b>${esc(item.subject)} ${lesson}${esc(item.title)}</b><br>${when}</span><button type="button" data-overdue="${index}">이 교시로 가져오기</button></div>`;
  }).join('')}</details>`;
  box.onclick = event => {
    const button = event.target.closest('button[data-overdue]');
    if (!button) return;
    const item = items[Number(button.dataset.overdue)];
    if (item) bringOverdue(item);
  };
}

if (typeof module !== 'undefined') {
  module.exports = { daysBetween, overdueLine, overdueSummary, sortOverdue, bringMode };
}
