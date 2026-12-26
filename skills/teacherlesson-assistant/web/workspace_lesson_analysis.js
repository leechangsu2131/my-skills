// A teacher-only reflection recording is analyzed with the matching lesson guide.
function lessonAnalysisLabel(item) {
  return [item?.period ? `${item.period}교시` : '', item?.subject || '', item?.lesson ? `${item.lesson}차시` : '', item?.title || '']
    .filter(Boolean).join(' · ') || '수업 정보';
}

function lessonAnalysisWav(samples, sampleRate = 16000) {
  const data = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(data);
  const write = (offset, text) => { for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i)); };
  write(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); write(8, 'WAVE');
  write(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); write(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) view.setInt16(44 + i * 2, samples[i], true);
  return new Blob([data], { type: 'audio/wav' });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { lessonAnalysisLabel, lessonAnalysisWav };
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  (() => {
    const MAX_SECONDS = 180;
    const MAX_BYTES = 6 * 1024 * 1024;
    let activePanel = null;
    let recorder = null;
    let stream = null;
    let chunks = [];
    let timer = null;
    let startedAt = 0;
    let audioBlob = null;
    let audioUrl = '';
    let preparing = false;          // 녹음을 마치고 음성 파일로 바꾸는 중
    let discardAfterStop = false;   // 녹음 중에 '지우기'를 눌렀음
    let take = 0;                   // 지우면 올라감 — 늦게 끝난 변환이 되살아나지 않게
    let trash = null;               // 방금 지운 녹음(8초 되돌리기)
    let trashTimer = null;
    let lessonValue = '0';
    let options = [];               // 차시 목록(고른 번호 = lessonValue)
    let bound = null;               // 지금 녹음이 묶인 차시 — 다른 차시로는 안 보낸다
    let confirmed = false;          // 전송 동의 체크(탭을 갔다 와도)
    let sending = false;
    let renderDay = '';
    // 녹음은 이 창의 메모리에만 — 탭·날짜를 바꿨다 와도 남고, 보내거나 지우면 비운다
    const recording = () => Boolean((recorder && recorder.state !== 'inactive') || preparing || sending);
    const pending = () => Boolean(recording() || audioBlob);
    const view = () => (activePanel && activePanel.isConnected ? activePanel : null);

    const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[ch]);

    function status(panel, message, error = false) {
      const node = panel?.querySelector('[data-analysis-status]');
      if (node) {
        node.textContent = message;
        node.classList.toggle('is-error', error);
      }
    }

    function updateSendButton(panel) {
      const checkbox = panel?.querySelector('[data-analysis-confirm]');
      const button = panel?.querySelector('[data-analysis-send]');
      if (button) button.disabled = !audioBlob || !checkbox?.checked;
    }

    function releaseTracks() {
      if (timer !== null) window.clearInterval(timer);
      timer = null;
      if (stream) stream.getTracks().forEach(track => track.stop());
      stream = null;
    }

    function dropTrash(panel = activePanel) {
      if (trashTimer !== null) window.clearTimeout(trashTimer);
      trashTimer = null;
      trash = null;
      const undo = panel?.querySelector('[data-analysis-undo]');
      if (undo) undo.hidden = true;
    }

    function showPreview(panel, blob) {
      audioBlob = blob;
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      audioUrl = URL.createObjectURL(blob);
      const preview = panel.querySelector('[data-analysis-preview]');
      preview.src = audioUrl;
      preview.hidden = false;
    }

    // 묻지 않고 지우되 8초 동안 되돌릴 수 있다
    function discard(panel) {
      const blob = audioBlob;
      const checked = Boolean(panel?.querySelector('[data-analysis-confirm]')?.checked);
      const trashLesson = bound;
      clearRecording(panel);
      if (!blob) { status(panel, '녹음을 지웠어요. 필요하면 다시 녹음해 주세요.'); return; }
      trash = { blob, checked, lesson: trashLesson };
      const undo = panel.querySelector('[data-analysis-undo]');
      if (undo) undo.hidden = false;
      trashTimer = window.setTimeout(() => dropTrash(panel), 8000);
      status(panel, '녹음을 지웠어요. 8초 안에는 되돌릴 수 있어요.');
    }

    function restore(panel) {
      if (!trash) return;
      const { blob, checked, lesson } = trash;
      dropTrash(panel);
      bound = lesson;
      confirmed = checked;
      showPreview(panel, blob);
      const confirm = panel.querySelector('[data-analysis-confirm]');
      if (confirm) confirm.checked = checked;
      updateSendButton(panel);
      status(panel, '녹음을 되돌렸어요.');
    }

    function clearRecording(panel = activePanel) {
      take++;
      preparing = false;
      discardAfterStop = false;
      bound = null;
      confirmed = false;
      dropTrash(panel);
      if (recorder && recorder.state !== 'inactive') {
        recorder.ondataavailable = null;
        recorder.onstop = null;
        try { recorder.stop(); } catch (_) { /* the recorder may already have stopped */ }
      }
      recorder = null;
      chunks = [];
      releaseTracks();
      audioBlob = null;
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      audioUrl = '';
      const preview = panel?.querySelector('[data-analysis-preview]');
      if (preview) { preview.pause(); preview.removeAttribute('src'); preview.hidden = true; }
      const confirm = panel?.querySelector('[data-analysis-confirm]');
      if (confirm) confirm.checked = false;
      const clock = panel?.querySelector('[data-analysis-clock]');
      if (clock) clock.textContent = '00:00 / 03:00';
      const recordButton = panel?.querySelector('[data-analysis-record]');
      if (recordButton) {
        recordButton.textContent = '● 복기 녹음 시작';
        recordButton.classList.remove('is-recording');
      }
      updateSendButton(panel);
    }

    // 화면을 떠남: 녹음은 버리지 않는다
    function stop() {
      if (recorder?.state === 'recording') recorder.stop();   // 막지 못한 길로 떠나도 마저 담아 둔다
      dropTrash(activePanel);
      activePanel = null;
    }

    // 녹음 중에 탭·날짜를 바꾸려 하면 차시 바꾸기처럼 막고 알린다
    function blockLeave() {
      if (!recording()) return false;
      status(view(), sending ? '보내는 중이에요 — 분석이 끝나면 옮겨 주세요' : '녹음을 먼저 보내거나 지워 주세요', true);
      return true;
    }

    function formatClock(seconds) {
      const value = Math.max(0, Math.floor(seconds));
      return `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
    }

    async function toWav(blob) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) throw new Error('이 브라우저에서 음성을 WAV로 바꾸지 못해요.');
      const context = new AudioContextClass();
      let buffer;
      try { buffer = await context.decodeAudioData(await blob.arrayBuffer()); }
      finally { await context.close().catch(() => {}); }
      if (!Number.isFinite(buffer.duration) || buffer.duration < 1 || buffer.duration > MAX_SECONDS) {
        throw new Error('복기 음성은 1초 이상 3분 이내로 녹음해 주세요.');
      }
      const rate = 16000;
      const count = Math.floor(buffer.duration * rate);
      const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
      const pcm = new Int16Array(count);
      const step = buffer.sampleRate / rate;
      for (let i = 0; i < count; i++) {
        const source = i * step;
        const left = Math.floor(source);
        const right = Math.min(left + 1, channels[0].length - 1);
        const mix = channels.reduce((sum, channel) => sum + channel[left] + (channel[right] - channel[left]) * (source - left), 0) / channels.length;
        const clipped = Math.max(-1, Math.min(1, mix));
        pcm[i] = clipped < 0 ? Math.round(clipped * 0x8000) : Math.round(clipped * 0x7fff);
      }
      const wav = lessonAnalysisWav(pcm, rate);
      if (wav.size > MAX_BYTES) throw new Error('복기 음성이 커요. 3분 이내로 다시 녹음해 주세요.');
      return wav;
    }

    async function beginRecording(panel) {
      clearRecording(panel);
      const lesson = options[Number(lessonValue)];
      if (!lesson?.record_key) { status(panel, '지도서가 연결된 차시를 선택해 주세요.', true); return; }
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
        status(panel, '이 브라우저에서 복기 음성을 녹음할 수 없어요.', true);
        return;
      }
      const button = panel.querySelector('[data-analysis-record]');
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (activePanel !== panel || !panel.isConnected) { releaseTracks(); return; }
        const choices = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
        const mimeType = choices.find(type => MediaRecorder.isTypeSupported?.(type));
        recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        chunks = [];
        startedAt = Date.now();
        recorder.ondataavailable = event => { if (event.data?.size) chunks.push(event.data); };
        recorder.onerror = () => status(panel, '녹음을 이어 가지 못했어요. 다시 녹음해 주세요.', true);
        recorder.onstop = async () => {
          const activeRecorder = recorder;
          const raw = new Blob(chunks, { type: activeRecorder?.mimeType || mimeType || 'audio/webm' });
          recorder = null;
          chunks = [];
          releaseTracks();
          const mine = take;
          const recordButton = view()?.querySelector('[data-analysis-record]');
          if (recordButton) {
            recordButton.textContent = '● 복기 녹음 시작';
            recordButton.classList.remove('is-recording');
          }
          if (!raw.size) { discardAfterStop = false; status(view(), '녹음된 음성이 없어요.', true); return; }
          status(view(), '분석용 음성을 준비하고 있어요…');
          preparing = true;
          try {
            const wav = await toWav(raw);
            if (mine !== take) return;
            preparing = false;
            const now = view();
            if (now) showPreview(now, wav); else audioBlob = wav;
            if (discardAfterStop) { discard(now || panel); return; }
            status(now, '교사 혼자 남긴 복기 음성인지 듣고 확인해 주세요.');
            updateSendButton(now);
          } catch (error) {
            if (mine !== take) return;
            preparing = false;
            discardAfterStop = false;
            audioBlob = null;
            status(view(), error.message || '녹음 음성을 준비하지 못했어요.', true);
          }
        };
        recorder.start(1000);
        bound = { ...lesson, day: lesson.day || renderDay };
        button.textContent = '■ 녹음 마치기';
        button.classList.add('is-recording');
        status(panel, '녹음 중이에요. 수업이 끝나고 학생이 없는 상태에서만 녹음해 주세요.');
        timer = window.setInterval(() => {
          const seconds = (Date.now() - startedAt) / 1000;
          const clock = panel.querySelector('[data-analysis-clock]');
          if (clock) clock.textContent = `${formatClock(seconds)} / 03:00`;
          if (seconds >= MAX_SECONDS && recorder?.state === 'recording') recorder.stop();
        }, 250);
      } catch (_) {
        releaseTracks();
        status(panel, '마이크를 열지 못했어요. 브라우저 마이크 권한과 장치를 확인해 주세요.', true);
      }
    }

    function blobBase64(blob) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('복기 음성을 읽지 못했어요.'));
        reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '');
        reader.readAsDataURL(blob);
      });
    }

    async function sendForAnalysis(panel) {
      const selected = panel.querySelector('[data-analysis-lesson]')?.selectedOptions?.[0];
      const confirmed = panel.querySelector('[data-analysis-confirm]')?.checked;
      if (!bound?.record_key) { status(panel, '지도서가 연결된 차시를 선택해 주세요.', true); return; }
      if (selected?.dataset.recordKey && selected.dataset.recordKey !== bound.record_key) { status(panel, '녹음한 차시를 선택해 주세요.', true); return; }
      if (sending) return;
      if (!audioBlob || !confirmed) { status(panel, '교사 전용 음성 확인과 전송 동의가 필요해요.', true); return; }
      const button = panel.querySelector('[data-analysis-send]');
      button.disabled = true;
      status(panel, '선택한 지도서 쪽과 교사 복기 음성을 Gemini로 보내 분석하고 있어요…');
      sending = true;
      const recordKey = bound.record_key;
      try {
        const encoded = await blobBase64(audioBlob);
        const response = await fetch('/api/lesson-analysis', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            record_key: recordKey,
            audio_mime: 'audio/wav',
            audio_base64: encoded,
            teacher_only_confirmed: true,
          }),
        });
        const result = await response.json();
        if (!response.ok || result.status === 'error') throw new Error(result.message || '분석을 마치지 못했어요.');
        const output = panel.querySelector('[data-analysis-result]');
        output.textContent = result.analysis || '';
        panel.querySelector('[data-analysis-result-card]').hidden = false;
        clearRecording(panel);
        status(panel, `분석을 마쳤어요 · ${result.model || 'Gemini'}`);
      } catch (error) {
        status(panel, error.message || '분석을 마치지 못했어요. 녹음은 이 화면에만 남아 있어요.', true);
        updateSendButton(panel);
      } finally { sending = false; }
    }

    function render(panel, day) {
      stop();
      activePanel = panel;
      renderDay = day;
      lessonValue = '0';
      options = [];
      panel.innerHTML = '<section class="workspace-card workspace-loading">해당 날짜의 수업을 읽고 있어요…</section>';
      return fetch(`/api/workspace-schedule?start=${encodeURIComponent(day)}&end=${encodeURIComponent(day)}`)
        .then(async response => {
          const data = await response.json();
          if (!response.ok || data.status === 'error') throw new Error(data.message || '시간표를 읽지 못했어요.');
          return (data.days?.[day] || []).filter(item => item.record_key);
        })
        .then(items => {
          if (activePanel !== panel || !panel.isConnected) return;
          if (audioBlob && bound) {   // 녹음해 둔 차시를 골라 둔다. 다른 날 것이면 목록 앞에 더한다
            let index = items.findIndex(item => item.record_key === bound.record_key);
            if (index < 0) { items = [bound, ...items]; index = 0; }
            lessonValue = String(index);
          }
          options = items;
          if (!items.length) {
            panel.innerHTML = `<div class="workspace-heading"><div><span class="workspace-eyebrow">수업 돌아보기</span><h1>수업 분석</h1><p>${escapeHtml(day)} · 지도서가 연결된 차시가 없어요.</p></div></div><section class="workspace-card lesson-analysis-empty">선택한 날의 진도표에 차시 지도서가 연결되면 분석할 수 있어요.</section>`;
            return;
          }
          panel.innerHTML = `<div class="workspace-heading"><div><span class="workspace-eyebrow">수업 돌아보기</span><h1>수업 분석</h1><p>${escapeHtml(day)} · 지도서 쪽과 교사 복기 음성을 바탕으로 다음 수업을 정리해요.</p></div></div>
            <section class="workspace-card lesson-analysis-card"><label class="lesson-analysis-field"><span>수업 차시</span><select data-analysis-lesson>${items.map((item, index) => `<option value="${index}" data-record-key="${escapeHtml(item.record_key)}"${String(index) === lessonValue ? ' selected' : ''}>${escapeHtml(lessonAnalysisLabel(item) + (item.day && item.day !== day ? ` (${item.day} 녹음)` : ''))}</option>`).join('')}</select></label>
              <div class="lesson-analysis-boundary"><b>보내는 자료</b><span>해당 차시 지도서 쪽 + 지금 녹음하는 교사 복기 음성</span><small>기존 수업 녹음과 학생 말·이름·개인정보는 보내지 않아요. 녹음과 분석 결과는 수업 비서에 저장하지 않습니다.</small></div>
              <div class="lesson-analysis-recorder"><div><b>교사 복기 음성</b><span data-analysis-clock>00:00 / 03:00</span></div><button type="button" class="workspace-primary" data-analysis-record>● 복기 녹음 시작</button></div>
              <audio data-analysis-preview controls preload="none" hidden></audio>
              <label class="lesson-analysis-confirm"><input type="checkbox" data-analysis-confirm><span>이 음성은 학생이 없는 때 교사 혼자 남긴 복기 메모이며, 학생 목소리·이름·개인정보가 없습니다. 선택한 지도서 쪽과 함께 Google Gemini로 전송하는 데 동의합니다.</span></label>
              <div class="lesson-analysis-actions"><span data-analysis-status role="status">최대 3분까지 녹음할 수 있어요. 녹음은 이 화면의 메모리에만 잠시 보관됩니다.</span><button type="button" class="workspace-primary" data-analysis-send disabled>Gemini 분석</button><button type="button" class="workspace-secondary" data-analysis-clear>녹음 지우기</button><button type="button" class="workspace-secondary" data-analysis-undo hidden>되돌리기</button></div>
            </section>
            <section class="workspace-card lesson-analysis-result" data-analysis-result-card hidden><h2>분석 결과</h2><pre data-analysis-result></pre></section>`;
          if (audioBlob) {
            showPreview(panel, audioBlob);
            const box = panel.querySelector('[data-analysis-confirm]');
            if (box) box.checked = confirmed;
            updateSendButton(panel);
            status(panel, '녹음해 둔 복기 음성이 그대로 있어요.');
          }
        })
        .catch(error => {
          if (activePanel === panel && panel.isConnected) {
            panel.innerHTML = `<section class="workspace-card workspace-error"><h1>수업 분석</h1><p>${escapeHtml(error.message || '시간표를 읽지 못했어요.')}</p><button type="button" class="workspace-primary" data-analysis-retry>다시 읽기</button></section>`;
          }
        });
    }

    async function handleClick(event, panel, day) {
      if (event.target.closest('[data-analysis-record]')) {
        if (recorder?.state === 'recording') {
          recorder.stop();
          const button = panel.querySelector('[data-analysis-record]');
          if (button) { button.textContent = '● 복기 녹음 시작'; button.classList.remove('is-recording'); }
        } else await beginRecording(panel);
        return true;
      }
      if (event.target.closest('[data-analysis-send]')) { await sendForAnalysis(panel); return true; }
      if (event.target.closest('[data-analysis-clear]')) {
        if (recorder?.state === 'recording') { discardAfterStop = true; recorder.stop(); }
        else if (preparing) discardAfterStop = true;
        else if (!trash) discard(panel);   // 두 번 눌러도 되돌리기는 남는다
        return true;
      }
      if (event.target.closest('[data-analysis-undo]')) { restore(panel); return true; }
      if (event.target.closest('[data-analysis-retry]')) { await render(panel, day); return true; }
      return false;
    }

    function handleChange(event, panel) {
      if (event.target.matches('[data-analysis-confirm]')) { confirmed = Boolean(event.target.checked); updateSendButton(panel); }
      if (event.target.matches('[data-analysis-lesson]')) {
        if ((recorder && recorder.state !== 'inactive') || preparing || audioBlob) {
          event.target.value = lessonValue;
          status(panel, '녹음을 먼저 보내거나 지워 주세요', true);
          return;
        }
        lessonValue = event.target.value;
        clearRecording(panel);
        const resultCard = panel.querySelector('[data-analysis-result-card]');
        if (resultCard) resultCard.hidden = true;
        status(panel, '차시를 바꿨어요. 이 차시 전용 복기 음성을 녹음해 주세요.');
      }
    }

    window.WorkspaceAnalysis = { render, handleClick, handleChange, stop, pending, blockLeave };
  })();
}
