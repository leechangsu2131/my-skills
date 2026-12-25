// 녹음: 조용한 틈에서 20~35초씩 잘라 폰 안(IndexedDB)에 넣고 차례로 보낸다. 원본은 따로 통째로 남긴다.
// 인터넷이 끊기거나 화면을 새로 고쳐도 못 보낸 조각은 폰에 남아 있다가 이어서 간다.
const MTRecorder = (() => {
  const MIN_MS = 20000, MAX_MS = 35000, QUIET_MS = 450;
  const DB = new Promise((ok, no) => {
    const r = indexedDB.open('meeting-board', 1);
    r.onupgradeneeded = () => { r.result.createObjectStore('queue', { keyPath: ['m', 'seq'] }); r.result.createObjectStore('orig', { keyPath: ['m', 'part', 'n'] }); };
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
  });
  const run = async (store, mode, fn) => {
    const db = await DB;
    return new Promise((ok, no) => { const t = db.transaction(store, mode), q = fn(t.objectStore(store)); t.oncomplete = () => ok(q.result); t.onerror = t.onabort = () => no(t.error); });
  };
  const range = (m) => IDBKeyRange.bound([m], [m, []]);
  const pickMime = () => ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find((t) => MediaRecorder.isTypeSupported(t)) || '';
  const toB64 = (blob) => new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(String(f.result).split(',')[1]); f.onerror = () => no(f.error); f.readAsDataURL(blob); });

  // send(chunk) → 'ok' | 'retry' | 'drop' | 'stop'
  function create({ meeting, getAgenda, nextSeq, send, onStatus, onSound = () => {} }) {
    let stream = null, ctx = null, analyser = null, seg = null, orig = null, timer = null, lock = null, wanted = false;
    let quietSince = 0, floor = 0.01, level = 0, part = Date.now(), pieces = 0, started = 0, before = 0, pumping = false, wait = 0, waiting = 0, problem = '';
    const saves = new Set();
    const track = (p) => { saves.add(p); p.catch(() => { problem = 'save'; }).finally(() => saves.delete(p)); return p; };
    const live = () => !!stream && stream.getAudioTracks().some((t) => t.readyState === 'live') && !!seg && seg.rec.state === 'recording';
    const status = () => onStatus({ on: wanted, live: live(), level, waiting, problem, ms: before + (started ? Date.now() - started : 0) });

    function openSegment() {
      const rec = new MediaRecorder(stream, { mimeType: pickMime(), audioBitsPerSecond: 32000 });
      const s = { rec, at: Date.now(), agenda: getAgenda(), parts: [], loud: 0 };
      rec.ondataavailable = (e) => { if (e.data.size) s.parts.push(e.data); };
      s.closed = new Promise((ok) => { rec.onstop = () => {
        const ms = Date.now() - s.at;
        // 1초도 안 되거나 소리가 아예 없던(마이크가 막힌) 조각은 보내지 않는다. 작은 말소리는 AI 가 판단하게 그대로 보낸다.
        if (ms < 1000 || s.loud < 0.002) { ok(); return; }
        const blob = new Blob(s.parts, { type: rec.mimeType });
        track(run('queue', 'readwrite', (o) => o.put({ m: meeting, seq: nextSeq(), agenda: s.agenda, mime: rec.mimeType, blob }))).then(pump, () => {}).finally(ok);
      }; });
      rec.start(); return s;
    }
    function cut() { // 새 조각을 먼저 열고 앞 조각을 닫아 사이가 비지 않게 한다
      if (!seg || seg.rec.state !== 'recording') return;
      const old = seg; seg = openSegment(); old.rec.stop(); quietSince = 0;
    }
    function watch() {
      const buf = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(buf);
      let sum = 0; for (const v of buf) sum += v * v;
      level = Math.sqrt(sum / buf.length);
      floor = level < floor ? level * 0.3 + floor * 0.7 : floor * 1.01 + 0.00001; // 방의 잔잔한 소음 크기
      if (seg) seg.loud = Math.max(seg.loud, level);
      const quiet = level < Math.max(0.004, floor * 2.5), now = Date.now();
      quietSince = quiet ? (quietSince || now) : 0;
      const age = seg ? now - seg.at : 0;
      if (age > MAX_MS || (age > MIN_MS && quietSince && now - quietSince > QUIET_MS)) cut();
      if (wanted && !live()) broken('mic');
      status();
    }
    async function keepAwake() { try { lock = await navigator.wakeLock?.request('screen'); } catch { lock = null; } }
    function release() {
      onSound(null); clearInterval(timer); timer = null; if (started) { before += Date.now() - started; started = 0; }
      const closing = [seg?.closed];
      if (seg?.rec.state === 'recording') seg.rec.stop();
      if (orig?.state === 'recording') { closing.push(new Promise((ok) => orig.addEventListener('stop', ok, { once: true }))); orig.stop(); }
      stream?.getTracks().forEach((t) => { t.onended = null; t.stop(); }); ctx?.close().catch(() => {}); lock?.release().catch(() => {});
      stream = ctx = seg = orig = lock = null; level = 0;
      return Promise.all(closing);
    }
    function broken(why) { if (!wanted) return; wanted = false; problem = why; release(); navigator.vibrate?.([400, 150, 400, 150, 400]); status(); }

    async function start() {
      if (wanted) return;
      problem = '';
      try {
        // 소음 줄이기는 멀리 앉은 사람 말까지 지워서 끄고, 작은 소리 키우기는 켠다
        stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, autoGainControl: true, noiseSuppression: false, echoCancellation: false } });
      } catch (e) { problem = e.name === 'NotAllowedError' ? 'denied' : 'nomic'; status(); return; }
      wanted = true;
      ctx = new AudioContext(); analyser = ctx.createAnalyser(); analyser.fftSize = 2048; const source = ctx.createMediaStreamSource(stream); source.connect(analyser);
      if (ctx.state === 'suspended') ctx.resume().catch(() => {});
      stream.getAudioTracks()[0].onended = () => broken('mic');
      part = Date.now(); pieces = 0; const p = part, mime = pickMime();
      orig = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 48000 });
      orig.ondataavailable = (e) => { if (e.data.size) track(run('orig', 'readwrite', (o) => o.put({ m: meeting, part: p, n: pieces++, blob: e.data }))).catch(() => {}); };
      orig.start(5000);
      onSound(ctx, source); // 같은 소리를 실시간 자막도 듣는다
      seg = openSegment(); started = Date.now(); timer = setInterval(watch, 100); keepAwake(); status(); pump();
      navigator.storage?.persist?.().catch(() => {});
    }
    async function stop() { wanted = false; await release(); await Promise.allSettled([...saves]); status(); }

    async function pump() {
      if (pumping) return; pumping = true;
      try {
        for (;;) {
          const c = (await run('queue', 'readonly', (o) => o.getAll(range(meeting), 1)))[0];
          waiting = await run('queue', 'readonly', (o) => o.count(range(meeting))); status();
          if (!c) break;
          const result = await send({ seq: c.seq, agenda: c.agenda, mime: c.mime, audio: await toB64(c.blob) });
          if (result === 'stop') break;
          if (result === 'retry') { wait = Math.min(wait ? wait * 2 : 3000, 30000); if (!problem) problem = 'send'; status(); await new Promise((ok) => setTimeout(ok, wait)); continue; }
          wait = 0; if (problem === 'send') problem = '';
          await run('queue', 'readwrite', (o) => o.delete([c.m, c.seq]));
        }
      } finally { pumping = false; }
    }
    // 다른 앱을 보는 동안에는 폰이 녹음을 멈출 수 있다(ISSUE-005). 돌아오면 알리고 새 조각으로 다시 듣는다
    let hiddenAt = 0;
    document.addEventListener('visibilitychange', () => {
      if (!wanted) return;
      if (document.visibilityState !== 'visible') { hiddenAt = Date.now(); return; }
      if (!live()) { broken('mic'); return; }
      keepAwake(); ctx?.resume().catch(() => {});
      if (hiddenAt && Date.now() - hiddenAt > 5000) { problem = 'away'; cut(); navigator.vibrate?.(300); }
      hiddenAt = 0; status();
    });
    async function originals() { // 녹음을 멈췄다 켠 만큼 파일이 나뉜다
      const all = await run('orig', 'readonly', (o) => o.getAll(range(meeting))), by = new Map();
      for (const r of all) by.set(r.part, [...(by.get(r.part) || []), r]);
      return [...by].sort((a, b) => a[0] - b[0]).map(([at, rows]) => ({ at, blob: new Blob(rows.sort((a, b) => a.n - b.n).map((r) => r.blob), { type: rows[0].blob.type }) }));
    }
    return { start, stop, cut, pump, originals, clearProblem: () => { problem = ''; status(); }, waiting: () => waiting };
  }
  return { create };
})();
