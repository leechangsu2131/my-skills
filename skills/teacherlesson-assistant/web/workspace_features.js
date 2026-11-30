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

  async function photoData(day) {
    const [shareResponse, photoResponse] = await Promise.all([
      fetch('/api/phone-share'), fetch(`/api/phone-photos?date=${encodeURIComponent(day)}`),
    ]);
    const [share, photos] = await Promise.all([shareResponse.json(), photoResponse.json()]);
    if (!shareResponse.ok || share.status === 'error') throw new Error(share.message || '사진 받기 상태를 읽지 못했어요.');
    if (!photoResponse.ok || photos.status === 'error') throw new Error(photos.message || '받은 사진을 읽지 못했어요.');
    return { share, photos };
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

  async function renderPhotos(panel, day) {
    panel.innerHTML = '<section class="workspace-card workspace-loading">사진 받기 상태를 확인하고 있어요…</section>';
    const { share, photos } = await photoData(day);
    const items = photos.items || [];
    const shareControl = share.active
      ? `<div class="photo-share-active"><div class="photo-code-block"><span>휴대폰에 입력할 주소</span><strong>${escapeHtml(share.url)}</strong></div><div class="photo-code-block"><span>임시 코드 · 15분 뒤 자동 종료</span><strong class="photo-share-code">${escapeHtml(share.code)}</strong></div><div class="photo-share-actions"><button type="button" class="workspace-secondary" data-photo-copy>주소 복사</button><button type="button" class="workspace-secondary photo-stop" data-photo-stop>사진 받기 끄기</button></div><p class="photo-help">휴대폰과 PC를 같은 Wi-Fi에 연결한 뒤 주소를 열고 코드를 입력하세요. Windows 방화벽 창이 뜨면 교실의 개인 네트워크에서만 허용하세요.</p></div>`
      : '<p class="photo-help">사진 받기는 기본으로 꺼져 있어요. 켜면 15분 동안 별도 사진 수신 주소가 열리고, 기존 수업·학생 기록 API는 계속 이 PC 안에서만 열립니다.</p><button type="button" class="workspace-primary" data-photo-start>휴대폰 사진 받기 켜기</button>';
    const photoList = items.length
      ? `<div class="photo-grid">${items.map(item => `<a class="photo-item" href="${escapeHtml(item.url)}" target="_blank" rel="noopener"><span class="photo-preview">${String(item.name).toLowerCase().endsWith('.heic') ? 'HEIC 사진' : `<img src="${escapeHtml(item.url)}" loading="lazy" alt="받은 사진">`}</span><span class="photo-meta">${escapeHtml(item.modified)} · ${(item.size / 1048576).toFixed(1)}MB</span></a>`).join('')}</div>`
      : '<p class="workspace-empty">이 날짜에 받은 사진이 없어요.</p>';
    panel.innerHTML = `<div class="workspace-heading"><div><span class="workspace-eyebrow">PHONE PHOTOS</span><h1>휴대폰 사진 보내기</h1><p>${escapeHtml(day)} · 받은 사진은 이 PC의 데이터 폴더에만 저장됩니다.</p></div><button type="button" class="workspace-secondary" data-photo-refresh>새로 읽기</button></div>
      <section class="workspace-card photo-share-card"><div class="workspace-card-head"><div><h2>휴대폰 연결</h2><span class="attendance-note">사진 수신 서버는 요청할 때만 잠시 열립니다.</span></div><span class="workspace-count">${share.active ? '연결 켜짐' : '꺼짐'}</span></div>${shareControl}</section>
      <section class="workspace-card photo-list-card"><div class="workspace-card-head"><div><span class="workspace-eyebrow">${escapeHtml(day)}</span><h2>받은 사진</h2></div><span class="workspace-count">${items.length}장</span></div>${photoList}</section>`;
  }

  async function postPhotoAction(action) {
    const response = await fetch(`/api/phone-share/${action}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    const result = await response.json();
    if (!response.ok || result.status === 'error') throw new Error(result.message || '사진 받기 설정을 바꾸지 못했어요.');
    return result;
  }

  window.WorkspaceFeatures = {
    async render(tab, panel, day) {
      if (tab === 'attendance') return renderAttendance(panel, day);
      if (tab === 'photos') return renderPhotos(panel, day);
      if (tab === 'lounge' && window.WorkspaceLounge) return window.WorkspaceLounge.render(panel);
    },
    async handleClick(event, panel, day) {
      if (window.WorkspaceLounge && await window.WorkspaceLounge.handleClick(event, panel)) return true;
      if (event.target.closest('[data-photo-start]')) {
        event.target.closest('[data-photo-start]').disabled = true;
        try { await postPhotoAction('start'); await renderPhotos(panel, day); }
        catch (error) { panel.innerHTML = `<section class="workspace-card workspace-error"><h1>사진 받기</h1><p>${escapeHtml(error.message)}</p><button type="button" class="workspace-primary" data-photo-refresh>다시 읽기</button></section>`; }
        return true;
      }
      if (event.target.closest('[data-photo-stop]')) {
        try { await postPhotoAction('stop'); await renderPhotos(panel, day); }
        catch (error) { panel.innerHTML = `<section class="workspace-card workspace-error"><h1>사진 받기</h1><p>${escapeHtml(error.message)}</p></section>`; }
        return true;
      }
      if (event.target.closest('[data-photo-copy]')) {
        const address = panel.querySelector('.photo-code-block strong')?.textContent || '';
        try { await navigator.clipboard.writeText(address); event.target.closest('[data-photo-copy]').textContent = '복사했어요'; }
        catch (_) { panel.querySelector('.photo-help').textContent = '주소를 길게 눌러 복사하세요: ' + address; }
        return true;
      }
      if (event.target.closest('[data-photo-refresh]')) {
        try { await renderPhotos(panel, day); }
        catch (error) { panel.innerHTML = `<section class="workspace-card workspace-error"><h1>휴대폰 사진</h1><p>${escapeHtml(error.message)}</p></section>`; }
        return true;
      }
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
