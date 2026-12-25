// 🗑 지울 녹음 후보 칸 (T118). 순수 함수(Node 시험)와 화면 코드. 스스로 지우지 않고, 확인창에서 '확인'을 눌러야 서버에 지우라고 보낸다.

// 초 → "10분" / "1시간 5분" / "30초"
function cleanDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s}초`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m}분` : (m % 60 ? `${Math.floor(m / 60)}시간 ${m % 60}분` : `${Math.floor(m / 60)}시간`);
}

// 후보 한 줄 글 — "11-20 쉬는 시간 09:40~09:50 (10분) · 파일 지움 1 · 표시만 0 — 요약"
function cleanLine(c) {
  const day = String(c.날짜 || '').slice(5);
  const extra = c.요약 ? ` — ${c.요약}` : '';
  return `${day} ${c.종류}${c.근거 ? `(${c.근거})` : ''} ${String(c.시작).slice(0, 5)}~${String(c.끝).slice(0, 5)} (${cleanDuration(c.길이초)}) · 파일 지움 ${(c.지울파일 || []).length} · 표시만 ${(c.표시만 || []).length}${extra}`;
}

// 지울 목록 → {keys, files, marks}. 파일은 구간 사이에 겹쳐 세지 않는다.
function cleanTotals(list) {
  const files = new Set();
  const keys = [];
  for (const c of list || []) {
    keys.push(c.key);
    for (const f of c.지울파일 || []) files.add(`${c.날짜}/${f}`);
  }
  return { keys, files: files.size, marks: keys.length };
}

// 확인창 글
function cleanConfirmText(list) {
  const t = cleanTotals(list);
  const guessed = (list || []).filter(c => c.근거 && c.근거 !== '기록').length;
  const warn = guessed ? `\n⚠ ${guessed}개는 시각을 '추정'해 나눈 구간이라 수업 소리가 들었을 수 있어요.` : '';
  return `녹음 파일 ${t.files}개를 지우고 구간 ${t.marks}개를 정리 표시해요.${warn}\n받아쓴 글은 남아요. 지운 녹음은 되돌릴 수 없어요. 계속할까요?`;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { cleanDuration, cleanLine, cleanTotals, cleanConfirmText };
}

// ──────── 화면 (브라우저에서만) ────────
if (typeof document !== 'undefined' && document.getElementById('cleanBox')) {
  let cleanItems = [];
  const msg = text => { document.getElementById('cleanMsg').textContent = text || ''; };
  const draw = () => {
    const box = document.getElementById('cleanList');
    box.textContent = '';
    if (!cleanItems.length) {
      box.textContent = '지울 후보가 없어요.';
    }
    for (const c of cleanItems) {
      const row = document.createElement('div');
      row.className = 'row';
      const label = document.createElement('span');
      label.textContent = cleanLine(c);
      const keep = document.createElement('button');
      keep.type = 'button';
      keep.textContent = '보관';
      keep.onclick = async () => {
        const r = await post('/api/day-cleanup/keep', { key: c.key });
        msg(r.message);
        if (r.status === 'success') load();
      };
      row.append(label, keep);
      box.append(row);
    }
    document.getElementById('cleanDelete').disabled = !cleanItems.length;
  };
  let readFailed = false;
  const load = async () => {
    let j = null;
    try { j = await (await fetch('/api/day-cleanup')).json(); } catch (e) { /* 아래에서 알림 */ }
    if (!j || j.status !== 'success') {
      readFailed = true;
      cleanItems = [];
      msg((j && j.message) || '후보를 못 읽었어요.');
      const again = document.createElement('button');
      again.type = 'button';
      again.textContent = '다시 읽기';
      again.onclick = load;
      const box = document.getElementById('cleanList');
      box.textContent = '';
      box.append(again);
      document.getElementById('cleanDelete').disabled = true;
      return;
    }
    if (readFailed) { readFailed = false; msg(''); }
    cleanItems = j.candidates || [];
    draw();
  };
  document.getElementById('cleanBox').addEventListener('toggle', e => { if (e.target.open) load(); });
  document.getElementById('cleanDelete').onclick = async () => {
    if (!cleanItems.length || !window.confirm(cleanConfirmText(cleanItems))) return;
    const r = await post('/api/day-cleanup/delete', { keys: cleanTotals(cleanItems).keys, confirm: true });
    msg(r.message);
    load();
  };
}
