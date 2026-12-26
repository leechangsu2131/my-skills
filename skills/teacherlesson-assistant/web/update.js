// 🔄 새 판이면 스스로 다시 켜기 — 서버(self_update.py)가 알려 주는 /api/version 을 보고, 손을 안 쓰실 때 바꾼 뒤
// 보던 자리(날짜·교시·단계·탭·스크롤·쓰던 글)로 돌아온다. 묻는 창·소리는 없다. 앞쪽은 순수 함수(Node 시험).

const SU_KEY = 'selfUpdateSnap';
const SU_OLD_TITLE = '다시 켜기 — 창을 닫고 다시 켜 주세요';
const SU_TITLE = '다시 켜기 — 보던 자리로 돌아와요';

// 눌러서도 다시 켜면 안 되는 까닭(녹음·글을 잃는 것). 없으면 ''
function suHardReason(env) {
  if (env.rec || env.recorderActive || env.recorderBusy) return '녹음 중이라 다시 켜지 않았어요. 수업을 마친 뒤 눌러 주세요';
  if (env.analysisAudio) return '복기 녹음이 남아 있어요. 보내거나 지운 뒤 눌러 주세요';
  if (env.editDirty) return '고치던 수업 흐름을 먼저 저장해 주세요';
  if (env.unsentAudio) return '못 보낸 녹음 조각이 있어요. [다시 보내기]를 누른 뒤 눌러 주세요';
  if (env.saveFailed) return '저장하지 못한 수업 기록이 있어요. 저장된 뒤에 눌러 주세요';
  return '';
}

// 저절로 바꾸기에는 바쁜 까닭. 한가하면 ''
function suBusyReason(env) {
  if (suHardReason(env)) return suHardReason(env);
  if (env.editing) return '수업 흐름을 고치는 중';
  if (env.dialogOpen) return '창이 열려 있음';
  if (env.unsavedText) return '저장 안 된 글이 있음';
  if (env.savePending) return '저장하는 중';
  if (env.timerRunning) return '타이머가 도는 중';
  if (env.listening) return '소리를 듣는 중';
  if (env.playing) return '재생 중';
  if (env.focus) return '수업 진행 화면';
  if (env.stepRunning) return '수업 단계가 도는 중';
  if (env.idleMs < env.idleNeed) return '화면을 쓰는 중';
  return '';
}

const suServerNew = info => !!(info && info.changed && info.changed.server.length);
const suPageNew = (info, base) => !!(info && base && info.page_rev !== base.page_rev);

// 저절로 할 일: 'restart' | 'reload' | ''
function suDecide(info, busyReason, base) {
  if (!info || !base || busyReason) return '';
  if (info.boot !== base.boot) return 'reload';   // 서버가 이미 새로 켜짐
  if (info.blocker || info.problem || !info.ready) return '';
  if (suServerNew(info)) return info.supervised ? 'restart' : '';
  return suPageNew(info, base) ? 'reload' : '';
}

function suButton(info, base) {
  const fresh = suServerNew(info) || suPageNew(info, base) || !!(info && base && info.boot !== base.boot);
  const lines = [SU_TITLE];
  if (fresh) lines.push('손을 안 쓰실 때 저절로 바뀝니다 · 지금 바꾸려면 누르세요');
  if (info.blocker) lines.push('지금은: ' + info.blocker);
  if (info.problem) lines.push(info.problem);
  if (suServerNew(info) && !info.supervised) lines.push('창을 닫고 다시 켜 주세요');
  return { fresh, label: fresh ? '🔄 새 판' : '🔄', title: lines.join('\n') };
}

// /api/version 읽기: {info} | {old:true}(옛 서버) | null(연결 안 됨)
async function suReadVersion(fetchFn) {
  try {
    const r = await fetchFn('/api/version', { cache: 'no-store' });
    if (r.status === 404) return { old: true };
    if (!r.ok) return null;
    const info = await r.json();
    return info && info.boot && info.changed ? { info } : null;
  } catch (e) { return null; }
}

// 사람이 쓴 글 중 아직 안 남은 것이 있나
function suUnsaved(fields) {
  return [...fields].some(el => el.isConnected !== false
    && !['search', 'checkbox', 'radio', 'date', 'number', 'file', 'hidden'].includes(el.type)
    && !['timerInput', 'notice'].includes(el.id) && String(el.value || '').trim() !== '');
}

const suFieldKey = el => (el.id ? '#' + el.id : el.name ? `[name="${el.name}"]` : '');

function suTexts(fields) {
  const out = {};
  for (const el of fields) {
    const key = el && suFieldKey(el);
    if (key && el.isConnected !== false && !['checkbox', 'radio', 'file', 'hidden', 'date'].includes(el.type) && el.value) out[key] = el.value;
  }
  return out;
}

// 글칸 되돌리기. 아직 화면에 없는 칸은 남겨 돌려준다
function suRestoreTexts(doc, texts, onSet) {
  const left = {};
  for (const [key, value] of Object.entries(texts || {})) {
    const el = doc.querySelector(key);
    if (!el) { left[key] = value; continue; }
    el.value = value;
    if (onSet) onSet(el);
  }
  return left;
}

// 보던 자리 되돌리기. api 는 화면 함수 묶음(시험 때는 가짜)
async function suRestore(api, snap) {
  if (!await api.waitFor(() => api.date() === snap.date)) return false;
  const i = api.lessons().findIndex(l => l.period === snap.period && (l.record_key || '') === (snap.recordKey || ''));
  if (snap.drafts && api.setDrafts) api.setDrafts(snap.drafts);   // 다른 교시에 쓰던 메모 — 교시를 고르기 전에 넣는다
  if (i >= 0) {
    if (!api.isCurrent(i)) api.select(i);
    if (snap.stepIdx >= 0) api.setStep(snap);
  }
  if (snap.memoKind) api.setMemoKind(snap.memoKind);
  if (snap.tab) api.setTab(snap.tab);
  if (snap.focus) api.setFocus(true);
  let left = snap.texts || {};
  await api.waitFor(() => !Object.keys(left = api.setTexts(left)).length);
  api.scroll(snap.scrollY || 0);
  api.done();
  return true;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { suHardReason, suBusyReason, suDecide, suButton, suReadVersion, suUnsaved, suTexts, suRestoreTexts, suRestore };
}

// ──────── 화면 (브라우저에서만) ────────
if (typeof document !== 'undefined' && document.getElementById('updateBtn')) (function () {
  const T = Object.assign({ poll: 20000, hidden: 60000, idle: 60000, give: 40000 }, window.__suTiming || {});
  const btn = document.getElementById('updateBtn');
  const typed = new Set();
  let base = null, latest = null, active = Date.now(), restarting = false;

  ['mousemove', 'mousedown', 'keydown', 'wheel', 'touchstart', 'input'].forEach(n => window.addEventListener(n, () => { active = Date.now(); }, true));
  window.addEventListener('input', e => { if (e.target.matches && e.target.matches('input,textarea')) typed.add(e.target); }, true);

  const q = s => document.querySelector(s);
  const env = () => ({
    rec: !!rec, unsentAudio: leftRecs.length > 0, saveFailed: saveFailed(), recorderActive, recorderBusy, editing: !!editing, editDirty, savePending: !!pendingSave,
    analysisAudio: !!(window.WorkspaceAnalysis && window.WorkspaceAnalysis.pending()),   // 다른 탭이라 안 보여도
    dialogOpen: !!q('dialog[open]') || ['catchBox', 'replaceBox'].some(id => $(id).style.display && $(id).style.display !== 'none'),
    unsavedText: suUnsaved(typed) || !!(window.WorkspaceLounge && window.WorkspaceLounge.hasDraft()),
    timerRunning: $('timerStart').textContent === '일시정지' && !/^0{1,2}:00$/.test($('timerDisplay').textContent.trim()),
    listening: !$('noiseStop').disabled || $('voiceCmdBtn').classList.contains('on'),
    playing: [...document.querySelectorAll('audio,video')].some(m => !m.paused),
    stepRunning: stepIdx >= 0 && !stepEnded,
    focus: document.body.classList.contains('focus-mode'), idleMs: Date.now() - active, idleNeed: T.idle,
  });

  const note = text => {
    let el = $('updateNote');
    if (!el) {
      el = document.createElement('div');
      el.id = 'updateNote';
      el.setAttribute('role', 'status');
      el.style.cssText = 'position:fixed;left:12px;bottom:12px;z-index:9999;padding:8px 12px;border-radius:10px;border:1px solid var(--line,#ccd);background:var(--card,#fff);color:var(--ink,#222);font-size:13px';
      document.body.appendChild(el);
    }
    el.textContent = text;
  };

  const snapshot = () => ({
    at: Date.now(), date: S && S.date, period: cur && cur.period, recordKey: cur && cur.record_key,
    stepIdx, stepAt, stepEnded, stepAdj, memoKind, drafts: [...memoDrafts],
    tab: (q('#workspaceNav button.on') || { dataset: {} }).dataset.workspaceTab || '',
    focus: document.body.classList.contains('focus-mode'), scrollY: window.scrollY,
    texts: suTexts(new Set([...typed, $('memoIn'), $('focusMemoIn'), $('cautionIn')])),
  });

  async function reload() {
    await flushSave();
    try { sessionStorage.setItem(SU_KEY, JSON.stringify(snapshot())); } catch (e) { /* 저장 못 해도 바꾸기는 한다 */ }
    if (S && S.date) history.replaceState(null, '', '?date=' + S.date);
    location.reload();
  }

  const sleep = ms => new Promise(r => setTimeout(r, ms));

  async function restart(force) {
    if (restarting) return;
    restarting = true;
    try {
      await flushSave();
      const boot = latest.boot;
      let out = null;
      try {
        out = await (await fetch('/api/restart', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force }) })).json();
      } catch (e) { out = { status: 'error', message: '수업 비서에 연결하지 못했어요. 창을 닫고 다시 켜 주세요' }; }
      if (out.status !== 'success') { if (force) toast(out.message, 6000); return; }
      note('🔄 새 판으로 바꾸는 중…');
      for (const end = Date.now() + T.give; Date.now() < end;) {
        await sleep(700);
        const v = await suReadVersion(window.fetch.bind(window));
        if (v && v.info && v.info.boot !== boot) { await reload(); return; }
      }
      note("다시 켜지 못했어요 — 바탕화면 '수업 준비 비서'를 다시 눌러 주세요");
    } finally { restarting = false; }
  }

  async function check() {
    const v = await suReadVersion(window.fetch.bind(window));
    if (!v) return false;
    if (v.old) { latest = null; btn.title = '창을 닫고 다시 켜 주세요'; return false; }
    latest = v.info;
    base = base || { boot: latest.boot, page_rev: latest.page_rev };
    const b = suButton(latest, base);
    btn.textContent = b.label; btn.title = b.title;
    btn.classList.toggle('icon', !b.fresh);
    btn.style.cssText = b.fresh ? 'background:var(--warn,#b26a00);color:#fff;font-weight:700' : '';
    return true;
  }

  // 창 하나만(single.js): 이 창을 닫으면 잃는 것. 없으면 ''
  window.suKeepReason = () => suBusyReason({ ...env(), idleMs: 1, idleNeed: 0 })
    || (memoDrafts.size || ($('mentInput') && $('mentInput').value.trim()) ? '저장 안 된 글이 있음' : '');

  // 켜 둔 창을 다시 꺼냄(두 번째 켜기는 이 창을 다시 쓴다, ISSUE-064): 밤새 켜 둔 창이면 오늘로, 서버가 새로 켜졌으면 60초 안 기다리고 새 판으로
  let shownToday = iso(new Date());
  async function onFocus() {
    if (restarting || window.sgCovered || !S || window.suKeepReason()) return;
    const today = iso(new Date());
    if (shownToday !== today) {
      const wasToday = S.date === shownToday;
      shownToday = today;
      if (wasToday) $('todayBtn').click();   // 다른 날을 보고 계셨으면 그대로
    }
    if (await check() && latest.boot !== base.boot && !window.suKeepReason()) await reload();
  }
  window.addEventListener('focus', onFocus);

  async function tick() {
    try {
      if (!restarting && !window.sgCovered && await check()) {
        const act = suDecide(latest, suBusyReason(env()), base);
        if (act === 'restart') await restart(false);
        else if (act === 'reload') await reload();
      }
    } finally { setTimeout(tick, document.hidden ? T.hidden : T.poll); }
  }

  async function press() {
    const why = suHardReason(env());
    if (why) { toast(why, 5000); return; }
    if (!await check()) { toast('창을 닫고 다시 켜 주세요', 5000); return; }
    if (!latest.supervised && !suServerNew(latest)) { await reload(); return; }   // 화면만이면 새로고침
    await restart(true);
  }
  btn.onclick = press;
  if (window.addShortcut) window.addShortcut('KeyR', '🔄 다시 켜기', press);

  const waitFor = async test => { for (let i = 0; i < 100; i++) { if (test()) return true; await sleep(100); } return false; };
  let snap = null;
  try { snap = JSON.parse(sessionStorage.getItem(SU_KEY) || 'null'); sessionStorage.removeItem(SU_KEY); } catch (e) { /* 없으면 그만 */ }
  if (snap && snap.date && Date.now() - snap.at < 120000) window.addEventListener('load', () => {
    if (snap.tab && snap.tab !== 'lesson' && snap.date !== iso(new Date())) {   // 기능 탭도 보던 날짜를 따라가게
      day = new Date(snap.date + 'T09:00:00'); $('datePick').value = snap.date; $('datePick').dispatchEvent(new Event('change'));
    }
    suRestore({
      waitFor, date: () => S && S.date, lessons: () => S.lessons, isCurrent: i => cur === S.lessons[i], select,
      setStep: s => { stepIdx = s.stepIdx; stepAt = s.stepAt; stepEnded = s.stepEnded; stepAdj = s.stepAdj || {}; renderFlow(); },
      setMemoKind, setFocus: setFocusMode, setDrafts: list => list.forEach(([k, d]) => memoDrafts.set(k, d)),
      setTab: tab => { const b = q(`#workspaceNav [data-workspace-tab="${tab}"]`); if (b && !b.classList.contains('on')) b.click(); },
      setTexts: texts => suRestoreTexts(document, texts, el => typed.add(el)),
      scroll: y => window.scrollTo(0, y),
      done: () => toast('새 판으로 바꿨어요', 3000),
    }, snap);
  });
  tick();
})();
