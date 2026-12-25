// 실시간 자막: 마이크 소리를 구글 실시간 받아쓰기에 바로 보내고, 말하는 도중의 글을 onText 로 준다.
// 자막은 덤이다. 안 되면 조용히 꺼지고, 정리는 recorder.js 의 조각이 그대로 맡는다.
// 구글 열쇠는 폰에 오지 않는다. 서버가 한 번만 쓰는 짧은 열쇠를 만들어 준다. 한 번 연결은 10분까지라 그 전에 바꿔 잇는다.
const MTLive = (() => {
  const MAX_MS = window.MT_LIVE_MAX_MS || 510000, KEEP = 60; // 이어 붙이는 동안 6초까지 모아 둔다
  const tail = (t, n = 160) => t.length <= n ? t : t.slice(-n).replace(/^\S*\s/, '');
  const b64 = (pcm) => { const u = new Uint8Array(pcm.buffer); let s = ''; for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); };

  // getKey() → { url, setup } | null(이 회의에서는 자막을 쓸 수 없음). 잠깐 안 되면 throw
  function create({ getKey, onText }) {
    let node = null, mute = null, ws = null, ready = false, on = false, opened = 0, wait = 0, timer = null, said = '', saying = '', turn = 0;
    const buf = [];
    const show = () => onText(tail(`${said} ${saying}`.trim()));
    function push(pcm) {
      buf.push(pcm); if (buf.length > KEEP) buf.shift();
      if (!ready) return;
      const age = Date.now() - opened;
      if (age > MAX_MS + 60000 || (age > MAX_MS && !saying)) { swap(); return; } // 말 사이에서 바꾼다. 말이 안 끊기면 1분만 더 기다린다
      while (buf.length) ws.send(JSON.stringify({ realtimeInput: { audio: { data: b64(buf.shift()), mimeType: 'audio/pcm;rate=16000' } } }));
    }
    function swap() { const old = ws; ws = null; ready = false; setTimeout(() => old?.close(), 2000); connect(); }
    function again() { if (!on) return; wait = Math.min(wait ? wait * 2 : 1000, 30000); clearTimeout(timer); timer = setTimeout(connect, wait); }
    async function connect() {
      const t = ++turn; let key;
      try { key = await getKey(); } catch { if (t === turn) again(); return; }
      if (!on || t !== turn) return;
      if (!key) { stop(); return; }
      const s = new WebSocket(key.url); ws = s;
      s.onopen = () => s.send(JSON.stringify({ setup: key.setup }));
      s.onmessage = async (e) => {
        const m = JSON.parse(typeof e.data === 'string' ? e.data : await e.data.text()), c = m.serverContent || {};
        if (m.setupComplete && s === ws) { ready = true; opened = Date.now(); }
        if (c.interimInputTranscription && s === ws) { saying = c.interimInputTranscription.text || ''; show(); }
        if (c.inputTranscription?.text) { said = tail(`${said} ${c.inputTranscription.text.trim()}`); if (s === ws) saying = ''; show(); }
        if (m.goAway && s === ws) swap();
      };
      s.onclose = () => { if (s !== ws) return; if (ready && Date.now() - opened > 20000) wait = 0; ws = null; ready = false; saying = ''; again(); };
    }
    async function start(ctx, source) {
      stop(); if (!ctx.audioWorklet || ctx.sampleRate < 16000) return;
      on = true; said = saying = ''; wait = 0; const t = turn;
      try { await ctx.audioWorklet.addModule('pcm-worklet.js'); if (!on || t !== turn) return; node = new AudioWorkletNode(ctx, 'mt-pcm'); } catch { on = false; return; }
      node.port.onmessage = (e) => { if (on) push(e.data); };
      mute = ctx.createGain(); mute.gain.value = 0; source.connect(node); node.connect(mute); mute.connect(ctx.destination); // 이어 두지 않으면 소리를 안 주는 폰이 있다
      connect();
    }
    function stop() {
      const was = on; on = false; turn++; clearTimeout(timer); ready = false; buf.length = 0;
      node?.disconnect(); mute?.disconnect(); node = mute = null; const old = ws; ws = null; old?.close();
      if (was) onText('');
    }
    return { start, stop };
  }
  return { create };
})();
