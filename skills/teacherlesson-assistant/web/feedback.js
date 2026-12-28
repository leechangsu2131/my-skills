// 📣 신고·제안 — 위쪽 📣 단추(또는 양쪽 Shift → G)로 작은 창을 열어 문제 신고·제안을 남긴다. 서버(feedback.py)가 이 PC 데이터 폴더에 저장한다.
// 순수 함수(Node 시험)와 화면 코드. 수업 메모·녹음·학생 이름은 보내지 않는다 — 날짜·교시·과목·차시 이름만. 화면 사진은 서버가 찍는다.

const FB_MAX_ERRORS = 20;
const FB_MAX_ERR_LEN = 300;
const FB_MAX_SHIFT_LOG = 12;
const FB_MAX_SHIFT_GAP_MS = 3600000;
const FB_MAX_SHIFT_CODE_LEN = 32;
const FB_SHIFT_CODE_RE = /^[A-Za-z0-9_:-]*$/;

// Shift 기록에서 허용된 값만 골라 담는다(글자 키·추가 칸은 버림, code·location 은 쪽 모름만)
function fbCleanShiftLog(list) {
  if (!Array.isArray(list)) return null;
  const out = [];
  for (const ev of list.slice(-FB_MAX_SHIFT_LOG)) {
    if (!ev || typeof ev !== 'object') continue;
    const gap = ev.gap;
    if (!Number.isInteger(gap) || gap < 0 || gap > FB_MAX_SHIFT_GAP_MS) continue;
    if (ev.t === 'blur') out.push({ t: 'blur', gap });
    else if ((ev.t === 'down' || ev.t === 'up') && (ev.side === 'L' || ev.side === 'R' || ev.side === '?') && typeof ev.repeat === 'boolean') {
      const cleaned = { t: ev.t, side: ev.side, repeat: ev.repeat, gap };
      if (ev.side === '?') {
        if (typeof ev.code === 'string') {
          const code = Array.from(ev.code.replace(/[\x00-\x1f\x7f]/g, '').trim()).slice(0, FB_MAX_SHIFT_CODE_LEN).join('');
          if (FB_SHIFT_CODE_RE.test(code)) cleaned.code = code;
        }
        if (Number.isInteger(ev.location) && ev.location >= 0 && ev.location <= 9) cleaned.location = ev.location;
      }
      out.push(cleaned);
    }
  }
  return out;
}

// 화면 오류 글 한 줄로(여러 줄·긴 글 자름)
function fbShort(x, n = FB_MAX_ERR_LEN) { return Array.from(String(x == null ? '' : x).replace(/\s+/g, ' ').trim()).slice(0, n).join(''); }

// 오류 목록에 한 줄 더하기: 같은 글이 바로 이어지면 횟수만 올리고, 최근 FB_MAX_ERRORS 개만 둔다
function fbPushError(list, msg) {
  const text = fbShort(msg);
  if (!text) return list;
  const last = list[list.length - 1];
  if (last && last.text === text) last.count += 1;
  else list.push({ text, count: 1 });
  while (list.length > FB_MAX_ERRORS) list.shift();
  return list;
}

// 서버로 보낼 글 목록("글 ×3")
function fbErrorLines(list) { return list.map(e => (e.count > 1 ? `${e.text} ×${e.count}` : e.text)); }

/** 지금 화면 상태에서 보낼 값만 골라 담는다(허용 낱말뿐 — 메모·이름 없음). env 는 시험 때 가짜로 넣는다. */
function fbContext(env) {
  const S = env.S || null, cur = env.cur || null;
  const out = { mode: env.focus ? 'focus' : 'normal', viewport: `${env.width || 0}x${env.height || 0}`, user_agent: env.ua || '', page_errors: fbErrorLines(env.errors || []) };
  if (S && S.date) out.date = S.date;
  if (cur) {
    if (cur.period != null) out.period = String(cur.period);
    for (const k of ['subject', 'title', 'record_key']) if (cur[k]) out[k] = String(cur[k]);
  }
  if (typeof env.key_menu_opened === 'boolean') out.key_menu_opened = env.key_menu_opened;
  const slog = fbCleanShiftLog(env.shift_log);
  if (slog !== null) out.shift_log = slog;
  return out;
}

function fbBuildBody(kind, text, context) { return { kind, text: String(text || ''), client: context }; }

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { fbShort, fbPushError, fbErrorLines, fbContext, fbBuildBody };
}

// ──────── 화면 (브라우저에서만) ────────
if (typeof document !== 'undefined') {
  const fbErrors = [];   // 이 창을 연 뒤 생긴 화면 오류(맨 처음 줄에서 켜 둬서 다른 스크립트 오류도 잡힘)
  window.addEventListener('error', e => fbPushError(fbErrors, `${e.message || '오류'} (${(e.filename || '').split('/').pop()}:${e.lineno || 0})`));
  window.addEventListener('unhandledrejection', e => fbPushError(fbErrors, `처리 안 된 약속 오류: ${e.reason && e.reason.message ? e.reason.message : e.reason}`));

  const fbCurrentContext = kd => fbContext({
    S: typeof S !== 'undefined' ? S : null, cur: typeof cur !== 'undefined' ? cur : null,   // index.html 의 전역 let
    focus: document.body.classList.contains('focus-mode'), width: window.innerWidth, height: window.innerHeight,
    ua: navigator.userAgent, errors: fbErrors,
    key_menu_opened: kd ? kd.key_menu_opened : undefined,
    shift_log: kd ? kd.shift_log : undefined,
  });

  let dlg = null;
  let fbKeyDebug = null;   // 신고 창을 여는 순간 붙잡아 둔 Shift 기록(쓰는 동안 치는 ㅆ·ㄲ 에 밀려나지 않게)
  const fbBuild = () => {
    dlg = document.createElement('dialog');
    dlg.id = 'fbDialog';
    dlg.style.cssText = 'max-width:520px;width:92vw;border:1px solid var(--line,#ccd);border-radius:12px;padding:16px;background:var(--card,#fff);color:var(--ink,#222)';
    dlg.innerHTML = `
      <form method="dialog" id="fbForm">
        <h3 style="margin:0 0 8px">📣 신고·제안</h3>
        <div class="row" style="gap:14px;margin-bottom:8px">
          <label><input type="radio" name="fbKind" value="report" checked> 🐞 문제 신고</label>
          <label><input type="radio" name="fbKind" value="idea"> 💡 제안·바라는 기능</label>
        </div>
        <textarea id="fbText" rows="5" maxlength="2000" style="width:100%" placeholder="무엇이 이상했나요? (문제 신고는 비워도 돼요)"></textarea>
        <p class="muted" id="fbNote" style="margin:6px 0">문제 신고에는 지금 보는 날짜·교시·차시와 최근 오류 기록이 같이 저장돼요. <b>보내기를 누르면 지금 PC 화면도 사진으로 넣어요.</b> 이 PC 에만 저장돼요.</p>
        <div class="row" style="gap:8px;justify-content:flex-end;align-items:center">
          <span id="fbMsg" class="muted"></span>
          <button type="button" class="ghost" id="fbCancel">닫기</button>
          <button type="button" id="fbSend">보내기</button>
        </div>
      </form>`;
    document.body.appendChild(dlg);
    const kind = () => dlg.querySelector('input[name=fbKind]:checked').value;
    dlg.querySelectorAll('input[name=fbKind]').forEach(r => r.addEventListener('change', () => {
      dlg.querySelector('#fbText').placeholder = kind() === 'idea' ? '이런 기능이 있으면 좋겠어요 (한 줄이라도)' : '무엇이 이상했나요? (문제 신고는 비워도 돼요)';
    }));
    dlg.querySelector('#fbCancel').onclick = () => { fbKeyDebug = null; dlg.close(); };
    dlg.querySelector('#fbSend').onclick = async () => {
      const text = dlg.querySelector('#fbText').value, k = kind(), msg = dlg.querySelector('#fbMsg');
      if (k === 'idea' && !text.trim()) { msg.textContent = '제안 내용을 한 줄이라도 적어 주세요.'; return; }
      dlg.querySelector('#fbSend').disabled = true;
      msg.textContent = '';
      dlg.close();                                   // 이 창이 화면 사진을 가리지 않게 먼저 닫고, 닫힌 화면이 그려진 뒤 보낸다
      await new Promise(r => setTimeout(r, 200));
      const fail = m => { msg.textContent = m; if (!dlg.open) dlg.showModal(); };   // 실패하면 쓴 글 그대로 다시 연다
      try {
        const r = await fetch('/api/feedback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fbBuildBody(k, text, fbCurrentContext(fbKeyDebug))) });
        const j = await r.json().catch(() => ({ status: 'error', message: '응답을 읽지 못했어요' }));
        if (j.status === 'success') {
          dlg.querySelector('#fbText').value = '';
          fbKeyDebug = null;
          if (typeof toast === 'function') toast(j.message);
        } else fail(j.message || '저장하지 못했어요.');
      } catch (e) { fail('서버에 연결하지 못했어요. 수업 비서 서버가 켜져 있나요?'); }
      dlg.querySelector('#fbSend').disabled = false;
    };
  };
  const fbOpen = () => {
    if (!dlg) fbBuild();
    if (!dlg.open) fbKeyDebug = typeof window.getKeyDebug === 'function' ? window.getKeyDebug() : null;
    dlg.querySelector('#fbMsg').textContent = '';
    if (!dlg.open) dlg.showModal();
    dlg.querySelector('#fbText').focus();
  };
  const fbBind = () => { const b = document.getElementById('feedbackBtn'); if (b) b.onclick = fbOpen; };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fbBind); else fbBind();
  if (window.addShortcut) window.addShortcut('KeyG', '📣 신고·제안', fbOpen);   // keys.js 의 단축키 묶음
}
