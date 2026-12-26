// 🪟 첫 화면은 하나만(ISSUE-064) — 창끼리 BroadcastChannel 로 알리고 (태어난 때, id) 가 가장 새것만 남는다.
// 옛 창은 잃을 것이 없을 때만 저장하고 닫는다. 앞쪽은 순수 함수(Node 시험), 뒤쪽은 화면.

const sgNewer = (a, b) => a.born > b.born || (a.born === b.born && a.id > b.id);

// suBusyReason 의 까닭 → 안내줄에 넣을 말
function sgLabel(reason) {
  const names = [[/녹음 중/, '녹음 중인 수업'], [/복기 녹음/, '보내지 않은 복기 녹음'], [/고치던 수업 흐름|흐름을 고치는/, '고치던 수업 흐름'],
    [/못 보낸 녹음/, '못 보낸 녹음'], [/저장하지 못한/, '저장하지 못한 수업 기록'], [/창이 열려/, '열어 둔 창'], [/저장 안 된 글/, '저장 안 된 글'],
    [/저장하는 중/, '저장 중인 기록'], [/타이머/, '도는 타이머'], [/소리를 듣는/, '듣고 있는 마이크'], [/재생/, '재생 중인 소리'],
    [/수업 진행 화면/, '수업 진행 화면'], [/수업 단계/, '진행 중인 수업 단계']];
  const found = names.find(([re]) => re.test(reason));
  return found ? found[1] : reason;
}

const sgNote = label => `먼저 열린 창에 ${label} — 끝나면 그 창은 저절로 닫혀요`;

// io: post(msg) · busy() → 까닭 또는 '' · flush() · close() · cover() · note(글) · wait(ms)
function sgCreate(me, io) {
  const others = new Map();   // 바빠서 아직 안 닫힌 옛 창 id → 까닭
  let lost = false, alive = false, stepping = false, covered = false;
  const showNote = () => io.note(others.size ? sgNote([...others.values()][0]) : '');
  return {
    get covered() { return covered; },
    hello() { io.post({ type: 'hello', from: me }); },
    bye() { io.post({ type: 'gone', from: me }); },
    receive(m) {
      if (!m || !m.from || m.from.id === me.id || covered) return;   // 덮인 창은 '살아 있는 새 창'이 아니다
      if (m.type === 'gone') { if (others.delete(m.from.id)) showNote(); return; }
      if (sgNewer(m.from, me)) { if (m.type === 'hello') { lost = true; alive = true; } return; }
      if (m.type === 'busy') { others.set(m.from.id, m.why); showNote(); }
      else if (m.type === 'hello' && !m.reply) io.post({ type: 'hello', from: me, reply: true });
    },
    // 1초마다: 새 창이 있으면 이 창을 닫아 본다
    async step() {
      if (!lost || covered || stepping) return;
      stepping = true;
      try {
        const why = io.busy();
        if (why) { io.post({ type: 'busy', from: me, why: sgLabel(why) }); return; }
        alive = false;
        this.hello();                 // 그 새 창이 아직 있나 — 없으면 닫지 않는다(하나는 남아야 한다)
        await io.wait(700);
        if (!alive) { lost = false; return; }
        await io.flush();
        if (io.busy()) return;
        this.bye();
        io.close();
        await io.wait(500);           // 여기까지 왔으면 닫기가 안 먹은 것(일반 탭)
        covered = true;
        io.cover();
      } finally { stepping = false; }
    },
  };
}

if (typeof module !== 'undefined' && module.exports) module.exports = { sgNewer, sgLabel, sgNote, sgCreate };

// ──────── 화면 (브라우저에서만, 첫 화면에만) ────────
if (typeof document !== 'undefined' && window.suKeepReason && 'BroadcastChannel' in window) (function () {
  const KEY = 'singleBorn';   // 새로고침해도 태어난 때는 그대로(이 창에만)
  let born = 0;
  try { born = Number(sessionStorage.getItem(KEY)) || 0; } catch (e) { /* 없으면 지금 */ }
  const remember = t => { try { sessionStorage.setItem(KEY, String(t)); } catch (e) { /* 저장 못 해도 동작 */ } };
  if (!born) { born = Date.now(); remember(born); }
  const me = { born, id: Math.random().toString(36).slice(2) };
  const channel = new BroadcastChannel('teacherlesson-single-v1');

  const line = (id, css) => {
    let el = document.getElementById(id);
    if (!el) {
      el = document.createElement('div');
      el.id = id;
      el.setAttribute('role', 'status');
      el.style.cssText = css;
      document.body.appendChild(el);
    }
    return el;
  };
  const note = text => {
    if (!text && !document.getElementById('singleNote')) return;
    const el = line('singleNote', 'position:fixed;left:12px;bottom:56px;z-index:9999;padding:8px 12px;border-radius:10px;border:1px solid var(--line,#ccd);background:var(--card,#fff);color:var(--ink,#222);font-size:13px');
    el.textContent = text;
    el.hidden = !text;
  };
  const cover = () => {
    window.sgCovered = true;
    const el = line('singleCover', 'position:fixed;inset:0;z-index:100000;display:flex;flex-direction:column;gap:16px;align-items:center;justify-content:center;padding:20px;text-align:center;background:var(--bg,#f5f5f7);color:var(--ink,#1d1d1f);font-size:18px');
    el.textContent = '다른 창에서 열려 있어요 — 이 창은 닫으셔도 돼요';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'pri';
    button.textContent = '이 창에서 계속 쓰기';
    // 그사이 다른 창에서 적은 것을 덮어쓰지 않게 새로 읽으면서 가장 새 창이 된다
    button.onclick = () => { remember(Date.now()); location.reload(); };
    el.appendChild(button);
    button.focus();
  };

  // 덮인 동안에는 저장하지 않고 단축키도 안 먹는다
  const save = window.scheduleSave;
  if (save) window.scheduleSave = quiet => { if (!window.sgCovered) save(quiet); };
  window.addEventListener('keydown', e => {
    if (window.sgCovered && !['Tab', 'Enter', ' '].includes(e.key)) { e.stopImmediatePropagation(); e.preventDefault(); }
  }, true);

  const single = sgCreate(me, {
    post: m => channel.postMessage(m),
    busy: () => window.suKeepReason(),
    flush: () => window.flushSave(),
    close: () => window.close(),
    cover, note,
    wait: ms => new Promise(r => setTimeout(r, ms)),
  });
  channel.onmessage = e => { single.receive(e.data); single.step(); };
  window.addEventListener('pagehide', () => single.bye());
  setInterval(() => single.step(), 1000);
  single.hello();
})();
