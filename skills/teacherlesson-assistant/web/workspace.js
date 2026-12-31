// 전체 화면 작업공간: 오늘·월간·주간 일정은 읽기 전용 API를 사용한다.
const WORKSPACE_KEY = 'lessonAssistantWorkspaceTab';
const WORKSPACE_TABS = [
  { id: 'today', label: '오늘' },
  { id: 'month', label: '월별 보기' },
  { id: 'week', label: '주간 시간표' },
  { id: 'attendance', label: '출결' },
  { id: 'photos', label: '휴대폰 사진' },
  { id: 'lounge', label: '라운지' },
  { id: 'analysis', label: '수업 분석' },
  { id: 'lesson', label: '수업' },
];

function workspaceDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || ''));
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), 12) : new Date();
}

function workspaceDateKey(value) {
  const date = value instanceof Date ? value : workspaceDate(value);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

function workspaceMonthGrid(value) {
  const month = value instanceof Date ? value : workspaceDate(value);
  const first = new Date(month.getFullYear(), month.getMonth(), 1, 12);
  const start = new Date(first);
  start.setDate(first.getDate() - first.getDay());
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const count = Math.ceil((first.getDay() + days) / 7) * 7;
  return Array.from({ length: count }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    return { date: workspaceDateKey(date), inMonth: date.getMonth() === month.getMonth() };
  });
}

function workspaceWeek(value) {
  const selected = value instanceof Date ? new Date(value) : workspaceDate(value);
  const monday = new Date(selected);
  monday.setDate(selected.getDate() - ((selected.getDay() + 6) % 7));
  return Array.from({ length: 5 }, (_, index) => {
    const date = new Date(monday);
    date.setDate(monday.getDate() + index);
    return workspaceDateKey(date);
  });
}

function workspaceEscape(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
}

function workspaceShortSubject(value) {
  const name = String(value ?? '').trim();
  return ({ '자율·자치활동': '자율', '자율자치활동': '자율', '동아리활동': '동아리', '진로활동': '진로' })[name] || name;
}

function workspaceNeisDiff(item) {
  return item && item.neis_subject ? `<small class="workspace-neis-diff">나이스 ${workspaceEscape(item.neis_subject)}</small>` : '';
}

function workspaceNeisNote(data) {
  const label = data && data.neis && data.neis.updated_label;
  return label ? `<p class="workspace-source-note">나이스 시간표 ${workspaceEscape(label)} 기준</p>` : '';
}

function workspaceMonthSummary(items) {
  if (!items.length) return '<span class="workspace-day-label muted">일정 없음</span>';
  const sorted = [...items].sort((a, b) => (Number(a.period) || 99) - (Number(b.period) || 99));
  const chips = sorted.map((item, idx) => {
    const label = `${item.period ?? ''}\u00A0${workspaceShortSubject(item.subject || '')}`;
    const sep = idx < sorted.length - 1 ? '<span class="workspace-day-sep" aria-hidden="true">·</span>' : '';
    return `<span class="workspace-day-item">${workspaceEscape(label)}</span>${sep}`;
  }).join('');
  return `<span class="workspace-day-periods">${chips}</span>`;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { workspaceDate, workspaceDateKey, workspaceMonthGrid, workspaceWeek, workspaceShortSubject, workspaceMonthSummary, workspaceNeisNote };
}

if (typeof document !== 'undefined') {
  document.addEventListener('DOMContentLoaded', () => {
    const header = document.querySelector('header');
    const main = document.querySelector('main');
    const datePick = document.getElementById('datePick');
    if (!header || !main || !datePick) return;

    const nav = document.createElement('nav');
    nav.id = 'workspaceNav';
    nav.setAttribute('aria-label', '수업 비서 기능');
    nav.innerHTML = WORKSPACE_TABS.map(tab =>
      `<button type="button" data-workspace-tab="${tab.id}" aria-pressed="false">${tab.label}</button>`
    ).join('') + '<span class="workspace-nav-spacer"></span><button type="button" id="workspaceFullscreen" aria-pressed="false" title="전체 화면으로 보기">⛶ 전체 화면</button>';
    header.insertBefore(nav, document.getElementById('overdue'));

    const panel = document.createElement('section');
    panel.id = 'workspacePanel';
    panel.hidden = true;
    main.appendChild(panel);

    let activeTab = readTab();
    let selectedDate = datePick.value || workspaceDateKey(new Date());
    let monthCursor = workspaceDate(selectedDate);
    let renderSerial = 0;
    let cachedRange = null;
    let swapMode = false;
    let swapFirst = null;
    let changeState = null;   // { day, period, subject, slot_id, subjects, selectedKey, pendingBody }

    function readTab() {
      try {
        const saved = localStorage.getItem(WORKSPACE_KEY);
        return WORKSPACE_TABS.some(tab => tab.id === saved) ? saved : 'today';
      } catch (_) { return 'today'; }
    }

    function saveTab() {
      try { localStorage.setItem(WORKSPACE_KEY, activeTab); } catch (_) { /* 화면은 저장 없이도 동작 */ }
    }

    function setTab(tab) {
      if (!WORKSPACE_TABS.some(item => item.id === tab)) return;
      if (activeTab === 'analysis' && window.WorkspaceAnalysis?.blockLeave()) return;   // 복기 녹음 중
      if (activeTab === 'lounge' && tab !== 'lounge') window.WorkspaceLounge?.stop();
      if (activeTab === 'analysis' && tab !== 'analysis') window.WorkspaceAnalysis?.stop();
      if (activeTab === 'lesson' && tab !== 'lesson') cachedRange = null;
      activeTab = tab;
      saveTab();
      nav.querySelectorAll('[data-workspace-tab]').forEach(button => {
        const on = button.dataset.workspaceTab === activeTab;
        button.classList.toggle('on', on);
        button.setAttribute('aria-pressed', String(on));
      });
      const dashboard = activeTab !== 'lesson' && !document.body.classList.contains('focus-mode');
      main.classList.toggle('workspace-mode', dashboard);
      panel.hidden = !dashboard;
      document.getElementById('tabs').hidden = dashboard;
      if (dashboard) renderWorkspace();
    }

    async function loadRange(start, end) {
      if (cachedRange && cachedRange.start === start && cachedRange.end === end) return cachedRange;
      const response = await fetch(`/api/workspace-schedule?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`);
      const result = await response.json();
      if (!response.ok || result.status === 'error') throw new Error(result.message || '시간표를 불러오지 못했어요.');
      cachedRange = result;
      return result;
    }

    function lessonLabel(item) {
      const number = item.lesson ? `${item.lesson}차시` : '';
      return [item.subject, number, item.title].filter(Boolean).join(' · ') || '수업 정보';
    }

    function lessonButton(item, day) {
      const sub = [item.lesson ? `${item.lesson}차시` : '', item.title].filter(Boolean).join(' · ') || '제목 없음';
      const meta = [item.from === '나이스' ? '나이스' : '', item.from === '변경' ? '과목 바꿈' : '', item.neis_subject ? `나이스 ${item.neis_subject}` : ''].filter(Boolean).join(' · ');
      return `<button type="button" class="workspace-lesson" data-pick-date="${workspaceEscape(day)}" data-pick-period="${workspaceEscape(item.period ?? '')}">
        <span class="workspace-period">${workspaceEscape(item.period ?? '—')}교시</span><span><b>${workspaceEscape(item.subject || '수업')}</b><small>${workspaceEscape(sub)}</small>${meta ? `<small class="workspace-neis-diff">${workspaceEscape(meta)}</small>` : ''}</span><span class="workspace-arrow">›</span>
      </button>`;
    }

    function dayList(items, day) {
      return items.length ? items.map(item => lessonButton(item, day)).join('') : '<p class="workspace-empty">등록된 수업이 없어요.</p>';
    }

    function dateTitle(day) {
      const date = workspaceDate(day);
      return `${date.getFullYear()}년 ${date.getMonth() + 1}월 ${date.getDate()}일 ${'일월화수목금토'[date.getDay()]}요일`;
    }

    function renderError(error, title) {
      panel.innerHTML = `<section class="workspace-card workspace-error"><span class="workspace-eyebrow">수업 비서</span><h1>${workspaceEscape(title)}</h1><p>${workspaceEscape(error.message || '시간표를 불러오지 못했어요.')}</p><button type="button" data-action="retry" class="workspace-primary">다시 읽기</button></section>`;
    }

    async function renderToday(serial) {
      const day = selectedDate;
      const data = await loadRange(day, day);
      if (serial !== renderSerial) return;
      const lessons = data.days[day] || [];
      const current = (data.periods || []).find(period => {
        const now = new Date();
        const hm = now.getHours() * 60 + now.getMinutes();
        const start = String(period.start || '').split(':').map(Number);
        const end = String(period.end || '').split(':').map(Number);
        return start.length === 2 && end.length === 2 && hm >= start[0] * 60 + start[1] && hm < end[0] * 60 + end[1];
      });
      const isToday = day === workspaceDateKey(new Date());
      panel.innerHTML = `<div class="workspace-heading"><div><h1>${isToday ? '오늘의 수업' : '선택한 날의 수업'}</h1><p>${workspaceEscape(dateTitle(day))} · 수업 일정을 한눈에 보고 교시를 선택하세요.</p></div><button type="button" class="workspace-primary" data-workspace-tab="lesson">수업 화면 열기</button></div>
        <div class="workspace-home-grid">
          <section class="workspace-card workspace-schedule-card"><div class="workspace-card-head"><div><h2>${isToday ? '오늘 시간표' : '이날 시간표'}</h2></div><span class="workspace-count">${lessons.length}개</span></div><div class="workspace-list">${dayList(lessons, day)}</div></section>
          <section class="workspace-card workspace-feature-card"><span class="workspace-feature-icon">▦</span><span class="workspace-eyebrow">달력</span><h2>한 달 일정을 살펴보세요</h2><p>날짜마다 예정된 수업을 확인하고 해당 수업 화면으로 이동할 수 있어요.</p><button type="button" data-workspace-tab="month" class="workspace-link">월별 보기 열기 <span>→</span></button></section>
          <section class="workspace-card workspace-feature-card"><span class="workspace-feature-icon">▤</span><span class="workspace-eyebrow">시간표</span><h2>이번 주 수업을 한눈에</h2><p>요일과 교시를 표로 보고, 필요한 수업을 바로 선택하세요.</p><button type="button" data-workspace-tab="week" class="workspace-link">주간 시간표 열기 <span>→</span></button>${isToday && current ? `<div class="workspace-now">지금 ${workspaceEscape(current.no)}교시 수업 시간</div>` : ''}</section>
        </div>`;
    }

    async function renderMonth(serial) {
      const grid = workspaceMonthGrid(monthCursor);
      const start = grid[0].date;
      const end = grid[grid.length - 1].date;
      const data = await loadRange(start, end);
      if (serial !== renderSerial) return;
      const selectedItems = data.days[selectedDate] || [];
      const monthName = `${monthCursor.getFullYear()}년 ${monthCursor.getMonth() + 1}월`;
      const weekdays = ['일', '월', '화', '수', '목', '금', '토'];
      panel.innerHTML = `<div class="workspace-heading"><div><h1>월별 보기</h1><p>날짜를 고르면 그날 시간표가 오른쪽에 보여요.</p></div><button type="button" class="workspace-secondary" data-workspace-tab="week">주간 시간표 보기</button></div>
        <div class="workspace-month-layout"><section class="workspace-card workspace-calendar-card"><div class="workspace-calendar-head"><button type="button" data-action="month-prev">‹ 지난달</button><h2>${monthName}</h2><button type="button" data-action="month-next">다음 달 ›</button></div><div class="workspace-calendar-grid workspace-weekdays">${weekdays.map(day => `<span>${day}</span>`).join('')}</div><div class="workspace-calendar-grid">${grid.map(day => {
          const items = data.days[day.date] || [];
          const classes = ['workspace-day', day.inMonth ? '' : 'outside', day.date === selectedDate ? 'selected' : '', day.date === workspaceDateKey(new Date()) ? 'today' : ''].filter(Boolean).join(' ');
          return `<button type="button" class="${classes}" data-select-date="${day.date}"><span class="workspace-day-num">${Number(day.date.slice(-2))}</span>${workspaceMonthSummary(items)}</button>`;
        }).join('')}</div>${workspaceNeisNote(data)}</section><aside class="workspace-card workspace-day-detail"><span class="workspace-eyebrow">선택한 날짜</span><h2>${workspaceEscape(dateTitle(selectedDate))}</h2><div class="workspace-list">${dayList(selectedItems, selectedDate)}</div></aside></div>`;
    }

    async function renderWeek(serial) {
      const days = workspaceWeek(selectedDate);
      const data = await loadRange(days[0], days[days.length - 1]);
      if (serial !== renderSerial) return;
      const periodNos = (data.periods || []).map(item => Number(item.no)).filter(Number.isFinite);
      const periods = periodNos.length ? [...new Set(periodNos)].sort((a, b) => a - b) : Array.from({ length: 8 }, (_, index) => index + 1);
      const dayHeads = days.map(day => `<th class="${day === selectedDate ? 'selected' : ''}"><button type="button" data-select-date="${day}">${workspaceEscape(workspaceDate(day).getMonth() + 1)}/${workspaceEscape(workspaceDate(day).getDate())}<small>${'월화수목금'[workspaceDate(day).getDay() - 1]}</small></button></th>`).join('');
      const rows = periods.map(period => `<tr><th scope="row">${period}<small>교시</small></th>${days.map(day => {
        const item = (data.days[day] || []).find(lesson => Number(lesson.period) === period);
        const isFirst = swapFirst && swapFirst.day === day && swapFirst.period === period;
        const canEdit = !item || item.status !== 'done';
        const swapLocked = swapMode && item && item.status === 'done';
        const cellCls = ['workspace-week-cell', isFirst ? 'swap-picked' : '', swapLocked ? 'swap-disabled' : ''].filter(Boolean).join(' ');
        const changeBtn = canEdit && !swapMode
          ? `<button type="button" class="workspace-cell-edit" data-change-date="${day}" data-change-period="${period}" title="이 교시 과목 바꾸기" aria-label="${day} ${period}교시 과목 바꾸기">바꾸기</button>`
          : '';
        if (item) {
          return `<td class="workspace-week-td"><button type="button" class="${cellCls}" data-pick-date="${day}" data-pick-period="${period}" data-pick-subject="${workspaceEscape(item.subject || '')}" data-pick-title="${workspaceEscape(item.title || '')}" data-pick-slot="${workspaceEscape(item.slot_id || '')}" data-pick-status="${workspaceEscape(item.status || '')}"${swapLocked ? ' disabled aria-disabled="true" title="이미 완료한 수업은 맞바꿀 수 없어요"' : ''}><b>${workspaceEscape(item.subject || '수업')}</b><span>${workspaceEscape(item.title || (item.lesson ? `${item.lesson}차시` : ''))}</span>${workspaceNeisDiff(item)}</button>${changeBtn}</td>`;
        }
        return `<td class="workspace-week-td">${swapMode ? `<button type="button" class="workspace-week-cell workspace-week-empty-btn" data-pick-date="${day}" data-pick-period="${period}" data-pick-subject="" data-pick-title="" data-pick-slot="" data-pick-status=""><span>·</span></button>` : `<span class="workspace-week-empty">·</span>${changeBtn}`}</td>`;
      }).join('')}</tr>`).join('');
      const swapHint = swapMode
        ? `<div class="workspace-swap-banner" role="status">${swapFirst ? `첫 칸: <b>${workspaceEscape(swapFirst.day.slice(5).replace('-', '/'))} ${swapFirst.period}교시 ${workspaceEscape(swapFirst.subject || '빈 칸')}</b> — 맞바꿀 둘째 칸을 눌러 주세요.` : '맞바꿀 두 교시를 차례로 눌러 주세요.'} <button type="button" class="workspace-inline-btn" data-action="swap-cancel">취소</button></div>`
        : '';
      const editorHtml = renderChangeEditor();
      panel.innerHTML = `<div class="workspace-heading"><div><h1>주간 시간표</h1><p>${workspaceEscape(dateTitle(days[0]))}부터 금요일까지 예정된 수업이에요.</p></div><div class="workspace-heading-actions"><button type="button" class="workspace-secondary${swapMode ? ' on' : ''}" data-action="swap-toggle">${swapMode ? '⇄ 맞바꾸기 취소' : '⇄ 교시 맞바꾸기'}</button><button type="button" class="workspace-secondary" data-workspace-tab="month">월별 보기</button></div></div>${swapHint}${editorHtml}<section class="workspace-card workspace-timetable-card"><div class="workspace-table-scroll"><table class="workspace-timetable"><thead><tr><th>교시</th>${dayHeads}</tr></thead><tbody>${rows}</tbody></table></div>${workspaceNeisNote(data)}</section>`;
    }

    function renderChangeEditor() {
      if (!changeState) return '';
      const st = changeState;
      if (st.mode === 'swap') {
        return `<section class="workspace-card workspace-change-card" aria-label="교시 맞바꾸기 확인">
          <div class="workspace-change-head"><b>교시 맞바꾸기 미리보기</b><button type="button" class="workspace-inline-btn" data-action="change-close">닫기</button></div>
          <p class="workspace-change-preview">${workspaceEscape(st.preview || '미리보기를 불러오고 있어요…')}</p>
          ${st.error ? `<p class="workspace-change-error">${workspaceEscape(st.error)}</p>` : ''}
          <div class="workspace-change-actions"><button type="button" class="workspace-primary" data-action="change-apply"${st.pendingBody ? '' : ' disabled'}>이대로 맞바꾸기</button><button type="button" class="workspace-secondary" data-action="change-close">취소</button></div>
        </section>`;
      }
      const options = (st.subjects || []).map(s => `<option value="${workspaceEscape(s.name)}"${s.name === st.newSubject ? ' selected' : ''}>${workspaceEscape(s.name)}${s.has_lessons ? (s.first_planned ? '' : ' (남은 차시 없음)') : ' (차시 없음)'}</option>`).join('');
      const meta = (st.subjects || []).find(s => s.name === st.newSubject);
      const showTitleInput = Boolean(meta && (!meta.has_lessons || (!meta.first_planned && !st.selectedKey)));
      const autoText = !st.subjects ? '과목을 불러오는 중…'
        : meta && meta.has_lessons
          ? (st.pickedLabel ? `선택한 차시: ${st.pickedLabel}` : (meta.first_planned && meta.first_planned.title ? `자동 선택 차시: ${meta.first_planned.lesson_number ? meta.first_planned.lesson_number + '차시 · ' : ''}${meta.first_planned.title}` : (meta.auto_message || '이 과목은 남은 차시가 없어요. 차시를 고르거나 과목만 바꿀 수 있어요.')))
          : (meta?.auto_message || '차시가 없는 과목이에요. 이 교시 과목만 바꾸고 원래 차시는 다음 시간으로 밀려요.');
      const lessonPicker = meta && meta.has_lessons && st.showLessons
        ? `<div class="workspace-lesson-picker">${(st.lessonItems || []).filter(i => !i.done && i.record_key).map(i => `<button type="button" class="workspace-pick-item${i.record_key === st.selectedKey ? ' on' : ''}" data-pick-lesson="${workspaceEscape(i.record_key)}">${workspaceEscape((i.lesson ? i.lesson + '차시 · ' : '') + (i.title || ''))}<small>${workspaceEscape(i.planned_date ? i.planned_date.slice(5).replace('-', '/') + ' ' + (i.planned_period || '') + '교시' : '날짜 없음')}</small></button>`).join('') || '<span class="muted">선택할 미완료 차시가 없어요.</span>'}</div>`
        : '';
      return `<section class="workspace-card workspace-change-card" aria-label="교시 과목 바꾸기">
        <div class="workspace-change-head"><b>${workspaceEscape(st.day.slice(5).replace('-', '/'))} ${st.period}교시 (${workspaceEscape(st.subject || '빈 칸')}) 과목 바꾸기</b><button type="button" class="workspace-inline-btn" data-action="change-close">닫기</button></div>
        <div class="workspace-change-form">
          <label>바꿀 과목 <select id="wsChangeSubject">${options}</select></label>
          <p class="workspace-change-info">${workspaceEscape(autoText)}</p>
          ${showTitleInput ? `<input id="wsChangeTitle" type="text" placeholder="수업 내용(선택)" value="${workspaceEscape(st.newTitle || '')}">` : ''}
          ${meta && meta.has_lessons ? `<button type="button" class="workspace-inline-btn" data-action="change-other-lesson">${st.showLessons ? '차시 목록 접기' : '다른 차시 고르기'}</button>${lessonPicker}` : ''}
        </div>
        ${st.preview ? `<p class="workspace-change-preview">${workspaceEscape(st.preview)}</p>` : ''}
        ${st.error ? `<p class="workspace-change-error">${workspaceEscape(st.error)}</p>` : ''}
        <div class="workspace-change-actions">
          <button type="button" class="workspace-secondary" data-action="change-preview">미리보기</button>
          <button type="button" class="workspace-primary" data-action="change-apply"${st.pendingBody ? '' : ' disabled'}>이대로 바꾸기</button>
          <button type="button" class="workspace-secondary" data-action="change-close">취소</button>
        </div>
      </section>`;
    }

    async function wsPost(url, body) {
      const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const data = await response.json().catch(() => ({ status: 'error', message: '서버 응답을 읽지 못했어요.' }));
      return data;
    }

    function notifyUndo(message, backupId) {
      if (typeof window.showUndo === 'function') window.showUndo(message, { backup_id: backupId }, '/api/timetable/undo');
      else if (typeof toast === 'function') toast(message, 8000);
    }

    async function openChangeEditor(day, period) {
      const item = (cachedRange && cachedRange.days && cachedRange.days[day] || []).find(l => Number(l.period) === Number(period)) || {};
      if (item.status === 'done') { toast('이미 완료한 수업은 바꿀 수 없어요.'); return; }
      swapMode = false; swapFirst = null;
      changeState = { mode: 'replace', day, period: Number(period), subject: item.subject || '', slot_id: item.slot_id || '', subjects: null, newSubject: '', selectedKey: '', pickedLabel: '', newTitle: '', showLessons: false, lessonItems: [], preview: '', error: '', pendingBody: null };
      renderWorkspace();
      try {
        const res = await fetch(`/api/timetable/subjects?date=${encodeURIComponent(day)}&period=${encodeURIComponent(period)}`);
        const data = await res.json();
        const items = (data.items || []).filter(s => s && s.name && s.name !== (item.subject || ''));
        if (!changeState || changeState.day !== day || changeState.period !== Number(period)) return;
        changeState.subjects = items;
        if (items.length) {
          changeState.newSubject = items[0].name;
          changeState.selectedKey = items[0].first_planned?.record_key || '';
        } else {
          changeState.error = data.message || '과목 목록을 불러오지 못했어요.';
        }
      } catch (_) {
        if (changeState) changeState.error = '과목 목록을 불러오지 못했어요.';
      }
      renderWorkspace();
    }

    function buildReplaceBody() {
      const st = changeState;
      const meta = (st.subjects || []).find(s => s.name === st.newSubject) || { name: st.newSubject, has_lessons: false };
      return {
        mode: 'replace',
        subject: st.subject,
        new_subject: st.newSubject,
        slot_id: st.slot_id,
        target_record_key: meta.has_lessons ? st.selectedKey : '',
        target_date: st.day,
        target_period: st.period,
        new_title: (meta.has_lessons && st.selectedKey) ? '' : (st.newTitle || '').trim(),
      };
    }

    async function previewSwapPair(first, second) {
      changeState = { mode: 'swap', preview: '', error: '', pendingBody: null };
      renderWorkspace();
      const body = {
        mode: 'swap',
        date_a: first.day, period_a: first.period, subject_a: first.subject, title_a: first.title,
        date_b: second.day, period_b: second.period, subject_b: second.subject, title_b: second.title,
      };
      const res = await wsPost('/api/timetable/preview', body);
      if (!changeState || changeState.mode !== 'swap') return;
      if (res.status === 'success') {
        changeState.preview = res.summary || res.message;
        changeState.pendingBody = { ...body, plan_hash: res.plan_hash };
      } else {
        changeState.error = res.message || '맞바꾸기 미리보기에 실패했어요.';
      }
      renderWorkspace();
    }

    async function renderWorkspace() {
      if (activeTab === 'analysis' && window.WorkspaceAnalysis?.blockLeave()) return;   // 녹음 중인 화면은 다시 그리지 않는다
      const serial = ++renderSerial;
      selectedDate = datePick.value || selectedDate || workspaceDateKey(new Date());
      if (activeTab === 'month' && (monthCursor.getFullYear() !== workspaceDate(selectedDate).getFullYear() || monthCursor.getMonth() !== workspaceDate(selectedDate).getMonth())) {
        monthCursor = workspaceDate(selectedDate);
      }
      panel.innerHTML = '<section class="workspace-card workspace-loading">시간표를 불러오고 있어요…</section>';
      try {
        if (activeTab === 'today') await renderToday(serial);
        else if (activeTab === 'month') await renderMonth(serial);
        else if (activeTab === 'week') await renderWeek(serial);
        else if (activeTab === 'analysis' && window.WorkspaceAnalysis) await window.WorkspaceAnalysis.render(panel, selectedDate);
        else if ((activeTab === 'attendance' || activeTab === 'photos' || activeTab === 'lounge') && window.WorkspaceFeatures) await window.WorkspaceFeatures.render(activeTab, panel, selectedDate);
      } catch (error) {
        if (serial === renderSerial) renderError(error, activeTab === 'month' ? '월별 보기' : activeTab === 'week' ? '주간 시간표' : activeTab === 'lounge' ? '라운지' : activeTab === 'analysis' ? '수업 분석' : '오늘의 수업');
      }
    }

    function setDate(day) {
      selectedDate = day;
      if (datePick.value !== day) {
        datePick.value = day;
        datePick.dispatchEvent(new Event('change', { bubbles: true }));
      }
    }

    async function openLesson(day, period) {
      setTab('lesson');
      const tabs = document.getElementById('tabs');
      if (datePick.value !== day) {
        const changed = new Promise(resolve => {
          const observer = new MutationObserver(() => { observer.disconnect(); resolve(); });
          observer.observe(tabs, { childList: true, subtree: true });
          setTimeout(() => { observer.disconnect(); resolve(); }, 7000);
        });
        setDate(day);
        await changed;
      }
      const button = [...tabs.querySelectorAll('button[data-i]')].find(item => item.textContent.trim().startsWith(`${period}교시`));
      if (button) button.click();
      else toast('그 교시 수업을 못 찾았어요 — 위에서 골라 주세요', 7000);
    }

    nav.addEventListener('click', async event => {
      const tabButton = event.target.closest('[data-workspace-tab]');
      if (tabButton) return setTab(tabButton.dataset.workspaceTab);
      if (event.target.closest('#workspaceFullscreen')) {
        try {
          if (document.fullscreenElement) await document.exitFullscreen();
          else await document.documentElement.requestFullscreen();
        } catch (_) { toast('전체 화면으로 못 바꿨어요 — F11 을 눌러 주세요', 7000); }
      }
    });

    panel.addEventListener('click', async event => {
      if (window.WorkspaceAnalysis && await window.WorkspaceAnalysis.handleClick(event, panel, selectedDate)) return;
      if (window.WorkspaceFeatures && await window.WorkspaceFeatures.handleClick(event, panel, selectedDate)) return;
      const tabButton = event.target.closest('[data-workspace-tab]');
      if (tabButton) return setTab(tabButton.dataset.workspaceTab);
      const action = event.target.closest('[data-action]')?.dataset.action;
      if (action === 'retry') { cachedRange = null; return renderWorkspace(); }
      if (action === 'swap-toggle') {
        swapMode = !swapMode; swapFirst = null; changeState = null;
        return renderWeek(renderSerial);
      }
      if (action === 'swap-cancel') {
        swapMode = false; swapFirst = null; changeState = null;
        return renderWeek(renderSerial);
      }
      if (action === 'change-close') {
        changeState = null; swapFirst = null;
        return renderWeek(renderSerial);
      }
      if (action === 'change-other-lesson' && changeState) {
        changeState.showLessons = !changeState.showLessons;
        if (changeState.showLessons && !changeState.lessonItems.length) {
          const j = await (await fetch('/api/upcoming?subject=' + encodeURIComponent(changeState.newSubject))).json().catch(() => ({ items: [] }));
          changeState.lessonItems = j.items || [];
        }
        return renderWeek(renderSerial);
      }
      if (action === 'change-preview' && changeState) {
        const body = buildReplaceBody();
        const res = await wsPost('/api/timetable/preview', body);
        if (res.status === 'success') {
          changeState.preview = res.summary || res.message;
          changeState.error = '';
          changeState.pendingBody = { ...body, plan_hash: res.plan_hash };
        } else {
          changeState.error = res.message || '미리보기에 실패했어요.';
          changeState.pendingBody = null;
        }
        return renderWeek(renderSerial);
      }
      if (action === 'change-apply' && changeState?.pendingBody) {
        const res = await wsPost('/api/timetable/apply', changeState.pendingBody);
        if (res.status === 'success') {
          const msg = res.summary || res.message;
          const backupId = res.backup_id;
          changeState = null; swapMode = false; swapFirst = null; cachedRange = null;
          await renderWorkspace();
          if (backupId) notifyUndo(msg, backupId);
        } else {
          changeState.error = res.message || '시간표를 바꾸지 못했어요.';
          if (/미리보기를 다시/.test(changeState.error)) changeState.pendingBody = null;
          renderWeek(renderSerial);
        }
        return;
      }
      const changeBtn = event.target.closest('[data-change-date]');
      if (changeBtn) {
        return openChangeEditor(changeBtn.dataset.changeDate, changeBtn.dataset.changePeriod);
      }
      const pickLesson = event.target.closest('[data-pick-lesson]');
      if (pickLesson && changeState) {
        const it = (changeState.lessonItems || []).find(i => i.record_key === pickLesson.dataset.pickLesson);
        if (it) {
          changeState.selectedKey = it.record_key;
          changeState.pickedLabel = `${it.lesson ? it.lesson + '차시 · ' : ''}${it.title || ''}`;
          changeState.pendingBody = null;
          changeState.preview = '';
          changeState.error = '';
        }
        return renderWeek(renderSerial);
      }
      if (action === 'month-prev' || action === 'month-next') {
        const step = action === 'month-prev' ? -1 : 1;
        monthCursor = new Date(monthCursor.getFullYear(), monthCursor.getMonth() + step, 1, 12);
        selectedDate = workspaceDateKey(monthCursor);
        if (datePick.value !== selectedDate) setDate(selectedDate);
        else renderWorkspace();
        return;
      }
      const day = event.target.closest('[data-select-date]')?.dataset.selectDate;
      if (day) {
        selectedDate = day;
        if (datePick.value !== day) setDate(day);
        else renderWorkspace();
        return;
      }
      const lesson = event.target.closest('[data-pick-date]');
      if (lesson) {
        if (swapMode && activeTab === 'week') {
          if (lesson.dataset.pickStatus === 'done') {
            if (typeof toast === 'function') toast('이미 완료한 수업은 맞바꿀 수 없어요.');
            return;
          }
          const picked = {
            day: lesson.dataset.pickDate,
            period: Number(lesson.dataset.pickPeriod),
            subject: lesson.dataset.pickSubject || '',
            title: lesson.dataset.pickTitle || '',
          };
          if (!swapFirst) {
            swapFirst = picked;
            return renderWeek(renderSerial);
          }
          if (swapFirst.day === picked.day && swapFirst.period === picked.period) {
            swapFirst = null;
            return renderWeek(renderSerial);
          }
          const first = swapFirst; swapFirst = null;
          return previewSwapPair(first, picked);
        }
        return openLesson(lesson.dataset.pickDate, lesson.dataset.pickPeriod);
      }
    });
    panel.addEventListener('submit', async event => {
      if (window.WorkspaceFeatures && await window.WorkspaceFeatures.handleSubmit(event, panel, selectedDate)) return;
    });
    panel.addEventListener('change', event => {
      if (event.target.id === 'wsChangeSubject' && changeState) {
        changeState.newSubject = event.target.value;
        const meta = (changeState.subjects || []).find(s => s.name === changeState.newSubject);
        changeState.selectedKey = meta?.first_planned?.record_key || '';
        changeState.pickedLabel = '';
        changeState.showLessons = false;
        changeState.lessonItems = [];
        changeState.pendingBody = null;
        changeState.preview = '';
        changeState.error = '';
        renderWeek(renderSerial);
        return;
      }
      window.WorkspaceAnalysis?.handleChange(event, panel, selectedDate);
    });
    panel.addEventListener('input', event => {
      if (event.target.id === 'wsChangeTitle' && changeState) {
        changeState.newTitle = event.target.value;
        changeState.pendingBody = null;
        changeState.preview = '';
      }
    });
    if (typeof window.addEventListener === 'function') {
      window.addEventListener('timetable-changed', () => {
        cachedRange = null;
        if (activeTab === 'week' || activeTab === 'month' || activeTab === 'today') renderWorkspace();
      });
    }

    datePick.addEventListener('change', () => {
      selectedDate = datePick.value || selectedDate;
      if (activeTab !== 'lesson') renderWorkspace();
    });
    for (const id of ['prevDay', 'nextDay', 'todayBtn']) {
      document.getElementById(id)?.addEventListener('click', () => setTimeout(() => {
        selectedDate = datePick.value || selectedDate;
        if (activeTab !== 'lesson') renderWorkspace();
      }, 250));
    }
    document.addEventListener('fullscreenchange', () => {
      const button = document.getElementById('workspaceFullscreen');
      const active = Boolean(document.fullscreenElement);
      button?.classList.toggle('on', active);
      button?.setAttribute('aria-pressed', String(active));
      if (button) button.textContent = active ? '⛶ 창으로 돌아가기' : '⛶ 전체 화면';
    });
    const focusObserver = new MutationObserver(() => {
      if (document.body.classList.contains('focus-mode')) {
        main.classList.remove('workspace-mode');
        panel.hidden = true;
        document.getElementById('tabs').hidden = false;
      } else if (activeTab !== 'lesson') setTab(activeTab);
    });
    focusObserver.observe(document.body, { attributes: true, attributeFilter: ['class'] });
    setTab(activeTab);
  });
}
