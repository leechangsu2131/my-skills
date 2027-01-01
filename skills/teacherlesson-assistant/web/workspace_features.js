// 개인정보가 있는 기능의 화면 연결. API 는 127.0.0.1 의 로컬 데이터 폴더만 쓴다.
(function () {
  let photoPollTimer = null;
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

  function renderPhotoList(card, items) {
    const count = card.querySelector('.workspace-count');
    if (count) count.textContent = `${items.length}장`;
    const list = card.querySelector('.photo-grid, .workspace-empty');
    const html = items.length
      ? `<div class="photo-grid">${items.map(item => `<a class="photo-item" href="${escapeHtml(item.url)}" target="_blank" rel="noopener"><span class="photo-preview">${String(item.name).toLowerCase().endsWith('.heic') ? 'HEIC 사진' : `<img src="${escapeHtml(item.url)}?v=${encodeURIComponent(item.modified || '')}" loading="lazy" alt="받은 사진">`}</span><span class="photo-meta">${escapeHtml(item.modified)} · ${(item.size / 1048576).toFixed(1)}MB</span></a>`).join('')}</div>`
      : '<p class="workspace-empty">이 날짜에 받은 사진이 없어요.</p>';
    if (list) list.outerHTML = html;
  }

  // 서버에 못 닿아 생기는 영어 오류는 우리말로
  const say = error => /[가-힣]/.test(error?.message || '') ? error.message : '수업 비서에 연결하지 못했어요';

  // 못 했을 때: 까닭 + 다시 시도 + 돌아가기(속성 글자로 어느 단추처럼 움직일지 정한다)
  const failCard = (title, error, retry, back = 'data-photo-refresh') => `<section class="workspace-card workspace-error"><h1>${title}</h1><p>${escapeHtml(say(error))}</p><button type="button" class="workspace-primary" ${retry}>다시 시도</button><button type="button" class="workspace-secondary" ${back}>돌아가기</button></section>`;
  const readFail = error => failCard('휴대폰 사진', error, 'data-photo-refresh', 'data-workspace-tab="today"');

  function watchPhotos(panel, day) {
    if (photoPollTimer) window.clearInterval(photoPollTimer);
    let failures = 0;
    photoPollTimer = window.setInterval(async () => {
      const card = panel.querySelector('.photo-list-card');
      if (!card || panel.hidden) {
        window.clearInterval(photoPollTimer);
        photoPollTimer = null;
        return;
      }
      try {
        const response = await fetch(`/api/phone-photos?date=${encodeURIComponent(day)}`, { cache: 'no-store' });
        const photos = await response.json();
        if (!response.ok || photos.status === 'error') throw new Error('read');
        failures = 0;
        card.querySelector('.photo-watch-error')?.remove();
        if (panel.contains(card)) renderPhotoList(card, photos.items || []);
      } catch (_) {   // 다음 주기 때 다시 확인하되, 세 번 연달아 안 되면 알린다
        if (++failures >= 3 && !card.querySelector('.photo-watch-error')) {
          card.insertAdjacentHTML('beforeend', '<div class="photo-watch-error" role="status">사진을 새로 확인하지 못했어요 — <button type="button" class="workspace-secondary" data-photo-refresh>다시 읽기</button></div>');
        }
      }
    }, 3000);
  }

  async function renderAttendance(panel, day) {
    panel.innerHTML = '<section class="workspace-card workspace-loading">출결 기록을 읽고 있어요…</section>';
    let data = null;
    let readError = '';
    try { data = await attendanceData(day); }
    catch (error) { readError = error.message || '출결 기록을 읽지 못했어요. 잠시 뒤 다시 해 주세요.'; }
    const roster = Object.entries(data?.roster || {});
    const studentField = roster.length
      ? `<label class="attendance-field"><span>학생</span><select name="student_no"><option value="">번호·이름 선택</option>${roster.map(([no, name]) => `<option value="${escapeHtml(no)}">${escapeHtml(no)}번 · ${escapeHtml(name)}</option>`).join('')}</select></label><label class="attendance-field"><span>직접 입력</span><input name="student_name" maxlength="80" placeholder="명단에 없는 경우 이름 입력"></label>`
      : `<label class="attendance-field"><span>번호</span><input type="number" name="student_no" min="1" max="60" placeholder="번호"></label><label class="attendance-field"><span>이름</span><input name="student_name" maxlength="80" placeholder="학생 이름"></label>`;
    const records = data?.entries || [];
    panel.innerHTML = `<div class="workspace-heading"><div><h1>학생 출결</h1><p>${escapeHtml(day)} · 임시 기록이며 이 PC의 데이터 폴더에만 저장돼요. 공식 출결 시스템에는 보내지 않아요.</p></div><button type="button" class="workspace-secondary" data-attendance-reload>새로 읽기</button></div>
      <section class="workspace-card attendance-card"><div class="workspace-card-head"><div><h2>출결 메모 추가</h2><span class="attendance-note">이름은 이 PC 밖으로 보내지 않습니다.</span></div><span class="workspace-count">${records.length}건</span></div>
        <form id="attendanceForm" class="attendance-form"><input type="hidden" name="date" value="${escapeHtml(day)}">${studentField}
          <label class="attendance-field"><span>교시</span><select name="period"><option value="">하루</option>${Array.from({ length: 8 }, (_, i) => `<option value="${i + 1}">${i + 1}교시</option>`).join('')}</select></label>
          <label class="attendance-field"><span>출결 종류</span><select name="kind"><option value="출석">출석</option><option value="질병결석">질병결석</option><option value="미인정결석">미인정결석</option><option value="출석인정">출석인정</option><option value="지각">지각</option><option value="조퇴">조퇴</option><option value="결과">결과</option></select></label>
          <label class="attendance-field attendance-note-field"><span>메모</span><input name="note" maxlength="500" placeholder="필요한 메모 (선택)"></label>
          <button type="submit" class="workspace-primary attendance-submit">기록 추가</button><div id="attendanceMessage" class="attendance-message" role="status"></div>
        </form></section>
      <section class="workspace-card attendance-records"><div class="workspace-card-head"><div><span class="workspace-eyebrow">${escapeHtml(day)}</span><h2>출결 기록</h2></div></div>
        ${readError ? `<p class="workspace-error" role="alert">${escapeHtml(readError)}</p><button type="button" data-attendance-reload class="workspace-primary">다시 읽기</button>` : records.length ? `<div class="attendance-list">${records.map(item => `<article class="attendance-row"><div><b>${escapeHtml(item.student_name || (item.student_no ? `${item.student_no}번` : '이름 없음'))}</b><span>${item.student_no ? `${escapeHtml(item.student_no)}번 · ` : ''}${escapeHtml(item.period ? `${item.period}교시` : '하루')} · ${escapeHtml(item.created_at || '')}</span></div><strong class="attendance-kind kind-${escapeHtml(item.kind)}">${escapeHtml(item.kind)}</strong>${item.note ? `<p>${escapeHtml(item.note)}</p>` : ''}</article>`).join('')}</div>` : '<p class="workspace-empty">아직 출결 기록이 없어요.</p>'}</section>`;
  }

  async function renderPhotos(panel, day) {
    panel.innerHTML = '<section class="workspace-card workspace-loading">사진 받기 상태를 확인하고 있어요…</section>';
    let share, photos;
    try { ({ share, photos } = await photoData(day)); }
    catch (error) { panel.innerHTML = readFail(error); return; }
    const items = photos.items || [];
    const shareControl = share.active
      ? `<div class="photo-share-active"><div class="photo-qr-card"><img class="photo-qr" src="${escapeHtml(share.qr_data_url)}" alt="휴대폰으로 스캔할 사진 업로드 QR 코드"><strong>휴대폰 카메라로 스캔</strong><span>스캔 후 바로 사진을 고르면 돼요</span></div>${share.mode === 'onedrive'
        ? `<a class="workspace-secondary photo-open-upload" href="${escapeHtml(share.url)}" target="_blank" rel="noopener">업로드 페이지 열기</a><p class="photo-help">QR이나 링크를 가진 사람은 업로드할 수 있어요. 사진 받기를 끝내려면 OneDrive에서 파일 요청 링크를 삭제하세요. 올린 사진은 OneDrive 폴더에 남습니다.</p>`
        : `<details class="photo-manual"><summary>QR을 쓸 수 없나요? 주소·코드 보기</summary><div class="photo-code-block"><span>휴대폰에 입력할 주소</span><strong>${escapeHtml(share.url)}</strong></div><div class="photo-code-block"><span>임시 코드 · 15분 뒤 자동 종료</span><strong class="photo-share-code">${escapeHtml(share.code)}</strong></div><button type="button" class="workspace-secondary" data-photo-copy>주소 복사</button></details><button type="button" class="workspace-secondary photo-stop" data-photo-stop>사진 받기 끄기</button><p class="photo-help">휴대폰과 PC를 같은 Wi-Fi에 연결해 주세요. 주소와 사진 받기는 15분 뒤 자동으로 끝나요.</p>`}</div>`
      : '<p class="photo-help">서로 다른 네트워크라면 OneDrive 파일 요청을 설정하세요. 같은 Wi-Fi라면 근거리 사진 받기를 켤 수 있어요.</p><button type="button" class="workspace-primary" data-photo-cloud-setup>OneDrive 사진 받기 설정</button><button type="button" class="workspace-secondary" data-photo-start>같은 Wi-Fi에서 사진 받기</button>';
    const photoList = items.length
      ? `<div class="photo-grid">${items.map(item => `<a class="photo-item" href="${escapeHtml(item.url)}" target="_blank" rel="noopener"><span class="photo-preview">${String(item.name).toLowerCase().endsWith('.heic') ? 'HEIC 사진' : `<img src="${escapeHtml(item.url)}" loading="lazy" alt="받은 사진">`}</span><span class="photo-meta">${escapeHtml(item.modified)} · ${(item.size / 1048576).toFixed(1)}MB</span></a>`).join('')}</div>`
      : '<p class="workspace-empty">이 날짜에 받은 사진이 없어요.</p>';
    panel.innerHTML = `<div class="workspace-heading"><div><h1>휴대폰 사진 보내기</h1><p>${escapeHtml(day)} · ${share.mode === 'onedrive' ? '사진은 OneDrive 요청 폴더에 보관됩니다.' : '받은 사진은 이 PC의 데이터 폴더에 저장됩니다.'}</p></div><button type="button" class="workspace-secondary" data-photo-refresh>새로 읽기</button></div>
      <section class="workspace-card photo-share-card"><div class="workspace-card-head"><div><h2>휴대폰 연결</h2><span class="attendance-note">${share.mode === 'onedrive' ? 'OneDrive 사진 요청' : '근거리 수신은 요청할 때만 잠시 열립니다.'}</span></div><span class="workspace-count">${share.active ? (share.mode === 'onedrive' ? 'OneDrive 연결' : '연결 켜짐') : '꺼짐'}</span></div>${shareControl}</section>
      <section class="workspace-card photo-list-card"><div class="workspace-card-head"><div><span class="workspace-eyebrow">${escapeHtml(day)}</span><h2>받은 사진</h2><span class="attendance-note">휴대폰에서 보낸 사진을 자동으로 확인해요.</span></div><span class="workspace-count">${items.length}장</span></div>${photoList}</section>`;
    watchPhotos(panel, day);
  }

  async function postPhotoAction(action) {
    const response = await fetch(`/api/phone-share/${action}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    const result = await response.json();
    if (!response.ok || result.status === 'error') throw new Error(result.message || '사진 받기 설정을 바꾸지 못했어요.');
    return result;
  }

  async function renderCloudSetup(panel) {
    const response = await fetch('/api/phone-share/config', { cache: 'no-store' });
    const config = await response.json();
    if (!response.ok || config.status === 'error') throw new Error(config.message || 'OneDrive 설정을 읽지 못했어요.');
    panel.innerHTML = `<div class="workspace-heading"><div><h1>다른 네트워크에서 사진 받기</h1><p>OneDrive 업로드 요청 링크를 한 번 등록하면 QR로 편하게 열 수 있어요.</p></div><button type="button" class="workspace-secondary" data-photo-refresh>돌아가기</button></div>
      <section class="workspace-card"><div class="photo-web-links"><a class="workspace-secondary" href="https://www.office.com/launch/onedrive" target="_blank" rel="noopener">OneDrive 웹 열기</a><a href="https://support.microsoft.com/en-gb/onedrive/create-a-file-request" target="_blank" rel="noopener">파일 요청 만드는 방법</a></div><p class="photo-help">OneDrive 웹에서 아래 폴더를 찾아 선택한 뒤 <b>파일 요청</b>을 만드세요. 만든 링크를 아래에 붙여 넣으면 됩니다.</p><form id="photoCloudForm" class="attendance-form"><label class="attendance-field attendance-note-field"><span>OneDrive 파일 요청 링크</span><input name="request_url" type="url" value="${escapeHtml(config.request_url)}" placeholder="https://..." required></label><label class="attendance-field attendance-note-field"><span>요청 폴더 위치 (이 PC)</span><input name="inbox" value="${escapeHtml(config.inbox)}" placeholder="%OneDriveCommercial%\\95. 개인\\my-skills-data\\teacherlesson-assistant\\phone_photos_inbox" required></label><p class="photo-help">지금 폴더: <code>${escapeHtml(config.inbox || 'OneDrive 폴더 위치를 적어 주세요')}</code>. 링크를 가진 사람은 업로드할 수 있고 사진은 OneDrive에 남습니다. 휴대폰은 폴더 내용을 볼 수 없어요.</p><button type="submit" class="workspace-primary">링크 저장하고 QR 보기</button><div id="photoCloudMessage" class="attendance-message" role="status"></div></form></section>`;
  }

  async function saveCloudSetup(event, panel, day) {
    if (event.target.id !== 'photoCloudForm') return false;
    event.preventDefault();
    const form = event.target;
    const button = form.querySelector('[type="submit"]');
    const message = form.querySelector('#photoCloudMessage');
    button.disabled = true;
    message.textContent = '설정을 저장하고 있어요…';
    try {
      const response = await fetch('/api/phone-share/config', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(new FormData(form).entries())),
      });
      const result = await response.json();
      if (!response.ok || result.status === 'error') throw new Error(result.message || '설정을 저장하지 못했어요.');
      await renderPhotos(panel, day);
    } catch (error) {
      message.textContent = error.message || '설정을 저장하지 못했어요.';
      button.disabled = false;
    }
    return true;
  }

  window.WorkspaceFeatures = {
    async render(tab, panel, day) {
      if (tab !== 'photos' && photoPollTimer) {
        window.clearInterval(photoPollTimer);
        photoPollTimer = null;
      }
      if (tab === 'attendance') return renderAttendance(panel, day);
      if (tab === 'photos') return renderPhotos(panel, day);
      if (tab === 'lounge' && window.WorkspaceLounge) return window.WorkspaceLounge.render(panel);
    },
    async handleClick(event, panel, day) {
      if (window.WorkspaceLounge && await window.WorkspaceLounge.handleClick(event, panel)) return true;
      if (event.target.closest('[data-photo-start]')) {
        event.target.closest('[data-photo-start]').disabled = true;
        try { await postPhotoAction('start'); await renderPhotos(panel, day); }
        catch (error) { panel.innerHTML = failCard('사진 받기', error, 'data-photo-start'); }
        return true;
      }
      if (event.target.closest('[data-photo-cloud-setup]')) {
        try { await renderCloudSetup(panel); }
        catch (error) { panel.innerHTML = failCard('OneDrive 설정', error, 'data-photo-cloud-setup'); }
        return true;
      }
      if (event.target.closest('[data-photo-stop]')) {
        try { await postPhotoAction('stop'); await renderPhotos(panel, day); }
        catch (error) { panel.innerHTML = failCard('사진 받기 끄기', error, 'data-photo-stop'); }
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
        catch (error) { panel.innerHTML = readFail(error); }
        return true;
      }
      if (!event.target.closest('[data-attendance-reload]')) return false;
      try { await renderAttendance(panel, day); }
      catch (error) { panel.innerHTML = `<section class="workspace-card workspace-error"><h1>학생 출결</h1><p>${escapeHtml(error.message)}</p><button type="button" data-attendance-reload class="workspace-primary">다시 읽기</button></section>`; }
      return true;
    },
    async handleSubmit(event, panel, day) {
      if (await saveCloudSetup(event, panel, day)) return true;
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
