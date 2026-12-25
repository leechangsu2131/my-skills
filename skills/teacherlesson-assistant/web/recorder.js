/* 별도 녹음 창. 조각은 IndexedDB에 먼저 보관하고 서버 확인 뒤에만 임시 조각을 지운다. */
(function (root) {
  'use strict';
  const DB_NAME = 'teacherlesson-recorder-v1';
  const STORE = 'items';
  const CHANNEL = 'teacherlesson-recorder-v1';

  function sortChunks(items) {
    return (Array.isArray(items) ? items : []).slice().sort((a, b) => a.seq - b.seq);
  }
  function makeLabel(c) {
    if (!c) return '수업 비서에서 녹음 창을 열어 주세요.';
    return `${c.date || ''} · ${c.period || '-'}교시 · ${c.subject || ''}${c.title ? ` · ${c.title}` : ''}`;
  }
  function makeFileName(c, now) {
    const stamp = now.toTimeString().slice(0, 8).replace(/:/g, '');
    const subject = String(c.subject || '수업').replace(/[\\/:*?"<>|\s]+/g, '_').slice(0, 32);
    return `${c.period || 0}교시_${subject}_${stamp}`;
  }

  if (typeof module !== 'undefined') module.exports = {sortChunks, makeLabel, makeFileName};
  if (!root.document) return;
  if (!root.indexedDB || !root.BroadcastChannel || !root.MediaRecorder || !root.navigator?.mediaDevices?.getUserMedia) {
    const line = root.document.getElementById('status');
    if (line) { line.textContent = '이 브라우저에서는 녹음할 수 없어요 — 크롬으로 열어 주세요'; line.classList.add('warn'); }
    return;
  }

  const $ = id => document.getElementById(id);
  const channel = new BroadcastChannel(CHANNEL);
  const state = {context: null, session: null, recorder: null, stream: null, audioContext: null,
    seq: 0, chain: Promise.resolve(), active: false, wakeLock: null, ticker: null, retryTimer: null};

  function openDb() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE, {keyPath: 'key'});
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error('임시 저장소를 열지 못했어요.'));
    });
  }
  async function dbAction(mode, action) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, mode), store = tx.objectStore(STORE);
      let result;
      try { result = action(store); } catch (e) { reject(e); db.close(); return; }
      tx.oncomplete = () => { db.close(); resolve(result); };
      tx.onerror = tx.onabort = () => { db.close(); reject(tx.error || new Error('임시 저장을 마치지 못했어요.')); };
    });
  }
  const put = item => dbAction('readwrite', store => store.put(item));
  const remove = key => dbAction('readwrite', store => store.delete(key));
  async function allItems() {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly'), req = tx.objectStore(STORE).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error || new Error('임시 저장을 읽지 못했어요.'));
      tx.oncomplete = () => db.close();
      tx.onerror = tx.onabort = () => { db.close(); reject(tx.error || new Error('임시 저장을 읽지 못했어요.')); };
    });
  }
  function setStatus(message, warn=false) {
    $('status').textContent = message;
    $('status').classList.toggle('warn', warn);
    channel.postMessage({type:'status', active:state.active, busy:!!state.session, message,
      file:state.session && state.session.file, context:state.context});
  }
  function updateContext(context) {
    if (!context || !context.date || !context.subject) return;
    if (state.active || state.session) {
      channel.postMessage({type:'context-rejected', message:'녹음 중이거나 저장 대기 중에는 교시를 바꿀 수 없어요.'});
      return;
    }
    state.context = context;
    $('lesson').textContent = makeLabel(context);
    $('start').disabled = false;
    setStatus('현재 교시를 확인하고 녹음을 시작하세요.');
  }
  channel.onmessage = event => {
    const msg = event.data || {};
    if (msg.type === 'context') updateContext(msg.context);
    if (msg.type === 'status-request') channel.postMessage({type:'status', active:state.active, busy:!!state.session,
      message:state.active ? '별도 창에서 녹음 중이에요.' : '', file:state.session && state.session.file,
      context:state.context});
  };
  channel.postMessage({type:'hello'});

  async function persistChunk(blob, seq) {
    const item = {key:`chunk:${state.session.id}:${seq}`, kind:'chunk', id:state.session.id, seq, blob};
    await put(item);
  }
  async function pendingChunks(id) {
    return sortChunks((await allItems()).filter(item => item.kind === 'chunk' && item.id === id));
  }
  async function attachSession(action) {
    const session = state.session;
    if (!session) return false;
    const body = {...session.context, action, file:`${session.file}.${session.ext}`,
      at: action === 'start' ? session.startedAt : (session.endedAt || new Date().toISOString())};
    try {
      const response = await fetch('/api/recording-session', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
      const result = await response.json();
      if (!response.ok || result.status !== 'success') throw new Error(result.message || '수업 기록 연결 실패');
      return true;
    } catch (error) { return false; }
  }
  async function flushQueue() {
    if (!state.session) return false;
    const chunks = await pendingChunks(state.session.id);
    for (const chunk of chunks) {
      let response, result;
      try {
        const url = `/api/rec?date=${encodeURIComponent(state.session.context.date)}&name=${encodeURIComponent(state.session.file)}&seq=${chunk.seq}&ext=${state.session.ext}`;
        response = await fetch(url, {method:'POST', body:chunk.blob});
        result = await response.json();
      } catch (error) { setStatus(`서버 연결을 기다리는 중 · 대기 조각 ${chunks.length}개`, true); return false; }
      if (!response.ok || result.status !== 'success') {
        setStatus(result.message || `녹음 조각 ${chunk.seq} 저장을 기다리는 중`, true); return false;
      }
      await remove(chunk.key);
      setStatus(`녹음 저장 중 · ${(result.bytes / 1048576).toFixed(1)}MB`);
    }
    return true;
  }
  async function finalizeIfReady() {
    if (!state.session || state.active || !state.session.endedAt) return;
    const flushed = await flushQueue();
    if (!flushed) return;
    if (!(await attachSession('stop'))) { setStatus('녹음 파일은 전송됐어요. 수업 기록 연결을 다시 시도합니다.', true); return; }
    const id = state.session.id;
    await remove(`session:${id}`);
    state.session = null;
    $('retry').hidden = true;
    $('start').disabled = !state.context;
    $('stop').disabled = true;
    $('dot').classList.remove('on'); $('clock').textContent = '00:00'; $('meterFill').style.width = '0';
    setStatus('수업 녹음을 저장했어요.');
    channel.postMessage({type:'finished', context:state.context});
  }
  async function retryPending() {
    if (!state.session || state.active) return;
    const pending = await pendingChunks(state.session.id);
    $('retry').hidden = pending.length === 0;
    if (pending.length) await flushQueue();
    await finalizeIfReady();
  }
  function beginRetryLoop() {
    clearInterval(state.retryTimer);
    state.retryTimer = setInterval(() => retryPending().catch(() => {}), 4000);
  }
  async function start() {
    if (!state.context || state.active || state.session) return;
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false, noiseSuppression:false}}); }
    catch (error) { setStatus('마이크를 사용할 수 없어요. 브라우저의 마이크 허용을 확인해 주세요.', true); return; }
    const mime = ['audio/webm;codecs=opus','audio/webm','audio/mp4'].find(type =>
      typeof MediaRecorder.isTypeSupported !== 'function' || MediaRecorder.isTypeSupported(type)) || '';
    const ext = mime.includes('mp4') ? 'mp4' : 'webm';
    let recorder;
    try { recorder = new MediaRecorder(stream, mime ? {mimeType:mime, audioBitsPerSecond:48000} : {}); }
    catch (error) { stream.getTracks().forEach(track => track.stop()); setStatus('이 브라우저는 수업 녹음을 지원하지 않아요.', true); return; }
    const newId = root.crypto && typeof root.crypto.randomUUID === 'function' ? root.crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
    const session = {id:newId,
      context:state.context, file:makeFileName(state.context, new Date()), ext, startedAt:new Date().toISOString(), endedAt:'', nextSeq:0};
    state.session = session; state.seq = 0; state.stream = stream; state.active = true;
    try {
      await put({key:`session:${session.id}`, kind:'session', session});
      await attachSession('start');
    } catch (error) {
      state.session = null; state.stream = null; state.active = false;
      stream.getTracks().forEach(track => track.stop());
      setStatus('이 브라우저에 전송 대기 녹음을 보관할 수 없어요. 저장 공간을 확인해 주세요.', true);
      return;
    }
    state.recorder = recorder;
    recorder.ondataavailable = event => {
      if (!event.data || !event.data.size) return;
      const seq = state.seq++;
      session.nextSeq = state.seq;
      state.chain = state.chain.then(async () => {
        await persistChunk(event.data, seq);
        await put({key:`session:${session.id}`, kind:'session', session});
        await flushQueue();
      }).catch(() => setStatus('이 PC에 녹음 조각을 임시 저장하지 못했어요. 녹음을 마치고 확인해 주세요.', true));
    };
    recorder.start(5000);
    state.active = true;
    $('start').disabled = true; $('stop').disabled = false; $('dot').classList.add('on');
    try {
      state.audioContext = new AudioContext();
      const analyser = state.audioContext.createAnalyser();
      state.audioContext.createMediaStreamSource(stream).connect(analyser);
      const buffer = new Uint8Array(analyser.fftSize);
      const draw = () => {
        if (!state.active) return;
        analyser.getByteTimeDomainData(buffer);
        let peak = 0; for (const value of buffer) peak = Math.max(peak, Math.abs(value - 128));
        $('meterFill').style.width = `${Math.min(100, peak * 1.6)}%`;
        requestAnimationFrame(draw);
      };
      draw();
    } catch (error) { state.audioContext = null; }
    if ('wakeLock' in navigator) navigator.wakeLock.request('screen').then(lock => { state.wakeLock = lock; }).catch(() => {});
    state.ticker = setInterval(() => { $('clock').textContent = `${String(Math.floor((Date.now()-Date.parse(session.startedAt))/60000)).padStart(2,'0')}:${String(Math.floor((Date.now()-Date.parse(session.startedAt))/1000)%60).padStart(2,'0')}`; }, 500);
    beginRetryLoop();
    setStatus('녹음 중 · 이 창을 닫거나 새로고침하지 마세요.');
    channel.postMessage({type:'started', context:state.context, file:`${session.file}.${session.ext}`});
  }
  async function stop() {
    if (!state.active || !state.recorder) return;
    $('stop').disabled = true;
    setStatus('마지막 녹음 조각을 저장하고 있어요.');
    const recorder = state.recorder;
    await new Promise(resolve => { recorder.addEventListener('stop', resolve, {once:true}); recorder.stop(); });
    await state.chain;
    state.active = false; state.recorder = null;
    if (state.stream) state.stream.getTracks().forEach(track => track.stop());
    if (state.audioContext) state.audioContext.close();
    if (state.wakeLock) state.wakeLock.release().catch(() => {});
    clearInterval(state.ticker); state.stream = state.audioContext = state.wakeLock = null;
    state.session.endedAt = new Date().toISOString();
    await put({key:`session:${state.session.id}`, kind:'session', session:state.session});
    $('dot').classList.remove('on');
    $('start').disabled = true;
    setStatus('녹음 종료 · 서버 저장을 확인하고 있어요.');
    channel.postMessage({type:'stopped', context:state.context});
    await finalizeIfReady();
    beginRetryLoop();
  }
  async function restore() {
    const items = await allItems();
    const saved = items.filter(item => item.kind === 'session').map(item => item.session).filter(Boolean).at(-1);
    if (!saved) return;
    state.session = saved; state.context = saved.context; state.seq = saved.nextSeq || 0;
    $('lesson').textContent = makeLabel(saved.context);
    $('start').disabled = true;
    $('retry').hidden = false;
    setStatus('녹음 창이 새로고침되어 마이크는 멈췄어요. 저장된 조각을 전송하고 있습니다.', true);
    state.session.endedAt = new Date().toISOString();
    await put({key:`session:${state.session.id}`, kind:'session', session:state.session});
    beginRetryLoop();
    await finalizeIfReady();
  }

  $('start').onclick = () => start().catch(() => setStatus('녹음을 시작하지 못했어요. 마이크와 저장 공간을 확인해 주세요.', true));
  $('stop').onclick = () => stop().catch(() => setStatus('녹음을 마무리하지 못했어요. 전송 대기 조각을 보관하고 재시도합니다.', true));
  $('retry').onclick = () => retryPending().catch(() => setStatus('대기 조각을 읽지 못했어요.', true));
  root.addEventListener('beforeunload', event => {
    if (state.active) { event.preventDefault(); event.returnValue = ''; }
  });
  restore().catch(() => setStatus('이 브라우저에서 임시 녹음 저장소를 열지 못했어요.', true));
})(typeof window !== 'undefined' ? window : globalThis);
