// ⌨ 단축키 묶음 — 왼쪽 Shift + 오른쪽 Shift 를 함께(또는 0.6초 안에 이어서) 누르면 목록이 열리고, 이어서 글자 하나를 누른다.
// Ctrl·Alt 조합은 크롬과 PC 전역 단축키가 많이 써서 쓰지 않는다(교사 요청 2026-12-25).
// 새 단축키: addShortcut('KeyX', '이름', 함수) 한 줄. 글자는 e.code 로 가려서 한글 입력 상태에서도 된다.
// 목록에는 크롬 매니저처럼 '그냥 누르면 되는 키'도 함께 보여 준다(INFO). 화면의 키 동작을 바꾸면 여기도 고친다.
(function () {
  const SEQ_MS = 600;         // 서로 다른 쪽 Shift 를 이어서 누를 때 허용 간격(ms)
  const MAX_SHIFT_LOG = 12;   // 신고에 붙일 최근 Shift/blur 기록 개수(글자 키는 절대 기록하지 않음)
  const MAX_SHIFT_CODE_LEN = 32;
  const MAX_GAP_MS = 3600000;
  const items = new Map();    // e.code → { label, run }
  const shifts = new Set();   // 지금 눌려 있는 Shift ('ShiftLeft' | 'ShiftRight' | 'ShiftUnknown')
  const shiftLog = [];        // [{ t: 'down'|'up', side: 'L'|'R'|'?', repeat, gap, (쪽 모름: code, location) } | { t: 'blur', gap }]
  let lastShift = null;       // { side, at } — 바로 앞 Shift down
  let lastLogAt = null;
  let menuOpened = false;
  let menu = null;
  const INFO = [   // index.html 에 이미 있는 키 — 안내만
    ['← →  PageUp·PageDown', '이전·다음 단계 (발표용 리모컨도)'],
    ['+  −', '이 단계 시간 1분 늘리기·줄이기'],
    ['Enter', '메모 칸에서 저장'],
    ['Esc', '메모 칸에서 지우기'],
  ];

  const shiftSide = e => {
    if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') return e.code;
    if (e.key === 'Shift') {
      if (e.location === 1) return 'ShiftLeft';
      if (e.location === 2) return 'ShiftRight';
      return 'ShiftUnknown';
    }
    return '';
  };

  const shiftLabel = side => (side === 'ShiftLeft' ? 'L' : side === 'ShiftRight' ? 'R' : '?');

  const shiftLogEntry = (t, side, e) => {
    const label = shiftLabel(side);
    const entry = { t, side: label, repeat: !!e.repeat };
    if (label === '?') {
      entry.code = typeof e.code === 'string'
        ? Array.from(e.code.replace(/[\x00-\x1f\x7f]/g, '').trim()).slice(0, MAX_SHIFT_CODE_LEN).join('')
        : '';
      if (Number.isInteger(e.location) && e.location >= 0 && e.location <= 9) entry.location = e.location;
    }
    return entry;
  };

  const logGap = () => {
    const now = Date.now();
    const gap = lastLogAt == null ? 0 : Math.max(0, Math.min(MAX_GAP_MS, Math.round(now - lastLogAt)));
    lastLogAt = now;
    return gap;
  };

  const pushLog = entry => {
    const last = shiftLog[shiftLog.length - 1];
    if (entry.t === 'blur' && last && last.t === 'blur') return;
    if (entry.t === 'down' && entry.repeat && last && last.t === 'down' && last.repeat && last.side === entry.side) return;
    shiftLog.push({ ...entry, gap: logGap() });
    while (shiftLog.length > MAX_SHIFT_LOG) shiftLog.shift();
  };

  const clearShiftState = () => { shifts.clear(); lastShift = null; };

  window.addShortcut = (code, label, run) => { items.set(code, { label, run }); };
  window.getKeyDebug = () => ({ key_menu_opened: menuOpened, shift_log: shiftLog.map(x => ({ ...x })) });

  const pick = code => { menu.close(); items.get(code).run(); };

  const openMenu = () => {
    if (!menu) {
      menu = document.createElement('dialog');
      menu.id = 'keyMenu';
      menu.tabIndex = -1;
      menu.style.cssText = 'min-width:260px;border:1px solid var(--line,#ccd);border-radius:12px;padding:16px;background:var(--card,#fff);color:var(--ink,#222)';
      document.body.appendChild(menu);
    }
    menu.innerHTML = '<h3 style="margin:0 0 8px">⌨ 단축키 — 글자를 누르세요 (Esc 닫기)</h3>';
    for (const [code, it] of items) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'ghost';
      b.style.cssText = 'display:block;width:100%;text-align:left';
      b.textContent = `${code.replace(/^(Key|Digit)/, '')}   ${it.label}`;
      b.onclick = () => pick(code);
      menu.appendChild(b);
    }
    const info = document.createElement('div');
    info.style.cssText = 'margin-top:12px;border-top:1px solid var(--line,#ccd);padding-top:8px;font-size:13px';
    info.textContent = ['이 목록을 닫고 그냥 누르는 키 (단계·시간 키는 글칸 밖에서)', ...INFO.map(([k, what]) => `${k}   ${what}`)].join('\n');
    info.style.cssText += ';white-space:pre-line';
    menu.appendChild(info);
    if (!menu.open) menu.showModal();
    menuOpened = true;
    clearShiftState();   // 윈도우는 양쪽을 함께 누르면 한쪽 뗌을 안 보낼 때가 있다 — 남겨 두면 다음에 Shift 하나만 눌러도 열린다
    menu.focus();   // 글칸에 커서를 두지 않아 누른 글자가 적히지 않는다
  };

  window.addEventListener('keydown', e => {
    if (menu && menu.open) {
      e.stopImmediatePropagation();   // 목록이 떠 있을 때는 수업 단계 넘기기 같은 다른 키 동작을 막는다
      if (items.has(e.code) && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); if (!e.repeat) pick(e.code); }
      return;
    }
    const side = shiftSide(e);
    if (!side) {
      clearShiftState();   // 다른 키(글자 등)가 사이에 오면 이어 누름·겹침 기억을 비운다(ㅆ·ㄲ·대문자 치다 열리지 않게)
      return;
    }
    pushLog(shiftLogEntry('down', side, e));
    if (e.ctrlKey || e.altKey || e.metaKey) { clearShiftState(); return; }
    const now = Date.now();
    shifts.add(side);
    const seqOk = lastShift !== null && lastShift.side !== side && now - lastShift.at <= SEQ_MS;
    // e.repeat 로 거르지 않는다 — 윈도우 진짜 키보드는 두 번째 Shift 를 늘 '반복'(repeat: true)으로 알린다(ISSUE-063)
    if (shifts.size === 2 || seqOk) { e.preventDefault(); openMenu(); return; }
    if (!e.repeat || !lastShift) lastShift = { side, at: now };
  }, true);
  window.addEventListener('keyup', e => {
    const side = shiftSide(e);
    if (side) {
      pushLog(shiftLogEntry('up', side, e));
      shifts.delete(side);
    }
  }, true);
  window.addEventListener('blur', () => { clearShiftState(); pushLog({ t: 'blur' }); });   // 창을 벗어나면 뗌을 못 받으므로 비운다
})();
