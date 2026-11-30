// 개인정보가 있는 기능의 화면 연결. API 는 127.0.0.1 의 로컬 데이터 폴더만 쓴다.
(function () {
  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[ch]);

  async function attendanceData(day) {
    const response = await fetch(`/api/attendance?date=${encodeURIComponent(day)}`);
    const data = await response.json();
    if (!response.ok || data.status === 'error') throw new Error(data.message || '출결 기록을 읽지 못했어요.');
    return data;
  }

  async function renderAttendance(panel, day) {
    panel.innerHTML = '<section class="workspace-card workspace-loading">출결 기록을 읽고 있어요…</section>';
    const data = await attendanceData(day);
    const roster = Object.entries(data.roster || {});
    const studentField = roster.length
      ? `<label class="attendance-field"><span>학생</span><select name="student_no"><option value="">번호·이름 선택</option>${roster.map(([no, name]) => `<option value="${escapeHtml(no)}">${escapeHtml(no)}번 · ${escapeHtml(name)}</option>`).join('')}</select></label><label class="attendance-field"><span>직접 입력</span><input name="student_name" maxlength="80" placeholder="명단에 없는 경우 이름 입력"></label>`
      : `<label class="attendance-field"><span>번호</span><input type="number" name="student_no" min="1" max="60" placeholder="번호"></label><label class="attendance-field"><span>이름</span><input name="student_name" maxlength="80" placeholder="학생 이름"></label>`;
    const records = data.entries || [];
    panel.innerHTML = `<div class="workspace-heading"><div><span class="workspace-eyebrow">ATTENDANCE</span><h1>학생 출결</h1><p>${escapeHtml(day)} · 임시 기록이며 이 PC의 데이터 폴더에만 저장돼요. 공식 출결 시스템에는 보내지 않아요.</p></div><button type="button" class="workspace-secondary" data-attendance-reload>새로 읽기</button></div>
      <section class="workspace-card attendance-card"><div class="workspace-card-head"><div><h2>출결 메모 추가</h2><span class="attendance-note">이름은 이 PC 밖으로 보내지 않습니다.</span></div><span class="workspace-count">${records.length}건</span></div>
        <form id="attendanceForm" class="attendance-form"><input type="hidden" name="date" value="${escapeHtml(day)}">${studentField}
          <label class="attendance-field"><span>교시</span><select name="period"><option value="">하루</option>${Array.from({ length: 8 }, (_, i) => `<option value="${i + 1}">${i + 1}교시</option>`).join('')}</select></label>
          <label class="attendance-field"><span>출결 종류</span><select name="kind"><option value="출석">출석</option><option value="질병결석">질병결석</option><option value="미인정결석">미인정결석</option><option value="출석인정">출석인정</option><option value="지각">지각</option><option value="조퇴">조퇴</option><option value="결과">결과</option></select></label>
          <label class="attendance-field attendance-note-field"><span>메모</span><input name="note" maxlength="500" placeholder="필요한 메모 (선택)"></label>
          <button type="submit" class="workspace-primary attendance-submit">기록 추가</button><div id="attendanceMessage" class="attendance-message" role="status"></div>
        </form></section>
      <section class="workspace-card attendance-records"><div class="workspace-card-head"><div><span class="workspace-eyebrow">${escapeHtml(day)}</span><h2>출결 기록</h2></div></div>
        ${records.length ? `<div class="attendance-list">${records.map(item => `<article class="attendance-row"><div><b>${escapeHtml(item.student_name || (item.student_no ? `${item.student_no}번` : '이름 없음'))}</b><span>${item.student_no ? `${escapeHtml(item.student_no)}번 · ` : ''}${escapeHtml(item.period ? `${item.period}교시` : '하루')} · ${escapeHtml(item.created_at || '')}</span></div><strong class="attendance-kind kind-${escapeHtml(item.kind)}">${escapeHtml(item.kind)}</strong>${item.note ? `<p>${escapeHtml(item.note)}</p>` : ''}</article>`).join('')}</div>` : '<p class="workspace-empty">아직 출결 기록이 없어요.</p>'}</section>`;
  }

  window.WorkspaceFeatures = {
    async render(tab, panel, day) {
      if (tab === 'attendance') return renderAttendance(panel, day);
    },
    async handleClick(event, panel, day) {
      if (!event.target.closest('[data-attendance-reload]')) return false;
      try { await renderAttendance(panel, day); }
      catch (error) { panel.innerHTML = `<section class="workspace-card workspace-error"><h1>학생 출결</h1><p>${escapeHtml(error.message)}</p><button type="button" data-attendance-reload class="workspace-primary">다시 읽기</button></section>`; }
      return true;
    },
    async handleSubmit(event, panel, day) {
      const form = event.target;
      if (form.id !== 'attendanceForm') return false;
      event.preventDefault();
      const msg = panel.querySelector('#attendanceMessage');
      const data = new FormData(form);
      const body = Object.fromEntries(data.entries());
      body.date = day;
      msg.textContent = '저장하고 있어요…';
      try {
        const response = await fetch('/api/attendance', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
        const result = await response.json();
        if (!response.ok || result.status === 'error') throw new Error(result.message || '저장하지 못했어요.');
        await renderAttendance(panel, day);
      } catch (error) {
        if (msg) msg.textContent = error.message || '저장하지 못했어요.';
      }
      return true;
    },
  };
})();
