"""ISSUE-205 소리 없는 알림 · 206 로그인 풀린 창 바로 알림 · 207 보내는 중 끼어들면 다시 기다림."""
import re
from pathlib import Path

import pytest

import chrome_profiles as cp
import failure_watch
import side_bar
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401
from test_quiet_open import _bare_manager

LOGIN = "claude.ai/login?from=logout&reauth=1&returnTo=%2Fchat%2F1"
CHAT = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"


# ── 205 소리 ──
def test_tray_notice_has_no_sound_flag(qapp, monkeypatch):  # noqa: F811
    tray, sent = cp.SilentTray(), []
    monkeypatch.setattr(tray, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(tray, "_message_window", lambda: 77)
    monkeypatch.setattr(cp.win32gui, "Shell_NotifyIcon", lambda what, data: sent.append((what, data)))
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append(issue))
    monkeypatch.setattr(cp.QSystemTrayIcon, "showMessage", lambda *a: pytest.fail("소리 나는 Qt 알림"))
    tray.showMessage("🔔" * 60, "가" * 400)
    what, data = sent[0]
    assert what == cp.win32gui.NIM_MODIFY and data[:3] == (77, 0, cp.win32gui.NIF_INFO)
    assert data[9] & 0x10   # NIIF_NOSOUND
    assert len(data[6]) == 255 and len(data[8].encode("utf-16-le")) <= 63 * 2
    assert signals == [205]


def test_tray_notice_failure_stays_silent(qapp, monkeypatch):  # noqa: F811
    tray, logs = cp.SilentTray(), []
    monkeypatch.setattr(tray, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(tray, "_message_window", lambda: (_ for _ in ()).throw(LookupError()))
    monkeypatch.setattr(cp.QSystemTrayIcon, "showMessage", lambda *a: pytest.fail("소리 나는 Qt 알림"))
    monkeypatch.setattr(cp, "automation_log", lambda *a: logs.append(a))
    later = []
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: later.append(fn))
    tray.showMessage("제목", "글")
    assert logs == [] and len(later) == 1   # 한 번 못 띄운 것은 3초 뒤 다시(ISSUE-240)
    later[0]()
    assert "ISSUE-205" in logs[0][0] and len(later) == 1


def test_no_tray_environment_leaves_no_log(qapp, monkeypatch):  # noqa: F811
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda *a: logs.append(a))
    cp.SilentTray().showMessage("제목", "글")   # 시험(offscreen)에는 트레이가 없다
    assert logs == []


def test_no_beep_left_in_manager():
    here = Path(cp.__file__).parent
    for name in ("chrome_profiles.py", "side_bar.py", "answer_card.py", "power.py"):
        assert not re.search(r"\.beep\(|MessageBeep|winsound|\bbeep=", (here / name).read_text(encoding="utf-8")), name


# ── 206 로그인 풀림 ──
def _resuming(qapp, tmp_path, monkeypatch, clock):  # noqa: F811
    mgr = _make_manager(tmp_path, monkeypatch)
    logs, notes = [], []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(mgr, "notify", lambda *a, **k: notes.append(a))
    monkeypatch.setattr(cp.time, "time", lambda: clock[0])
    monkeypatch.setattr(cp, "read_messages", lambda hwnd: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda previous: None)
    mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": ""}}
    mgr.pending_continue["Profile 1"] = clock[0] + 180
    mgr._start_resume_session(["Profile 1"], active_keys=["Profile 1"], urls={"Profile 1": CHAT})
    return mgr, logs, notes


def _read(mgr, url):
    mgr._on_resume_read_done(701, None, (True, (url, None), None, 0.0))


def test_logged_out_window_is_told_right_away(qapp, tmp_path, monkeypatch):  # noqa: F811
    clock = [1000.0]
    mgr, logs, notes = _resuming(qapp, tmp_path, monkeypatch, clock)
    try:
        _read(mgr, cp.LOGGED_OUT)
        assert "Profile 1" in mgr.pending_continue   # 여는 도중 스친 것일 수 있어 한 번으로는 아님
        clock[0] += 4
        _read(mgr, cp.LOGGED_OUT)
        assert "Profile 1" not in mgr.pending_continue and mgr.resume_session is None
        assert not any("이어서 한 번 더" in t for t, _ in logs)   # 다시 열어도 로그인 화면이다
        assert any("로그인이 풀림" in " ".join(lines) for _t, lines in logs)
        assert notes and "로그인" in notes[-1][1]
    finally:
        mgr.close()


def test_passing_login_url_is_not_logged_out(qapp, tmp_path, monkeypatch):  # noqa: F811
    clock = [1000.0]
    mgr, _logs, notes = _resuming(qapp, tmp_path, monkeypatch, clock)
    try:
        monkeypatch.setattr(mgr, "check_pending_continue", lambda *a, **k: None)
        _read(mgr, cp.LOGGED_OUT)
        clock[0] += 2
        _read(mgr, CHAT)
        clock[0] += 5
        _read(mgr, cp.LOGGED_OUT)
        assert "Profile 1" in mgr.pending_continue and notes == []
    finally:
        mgr.close()


def test_wake_poll_stops_at_login(qapp, tmp_path, monkeypatch):  # noqa: F811
    clock = [1000.0]
    mgr, _logs, _notes = _resuming(qapp, tmp_path, monkeypatch, clock)
    try:
        monkeypatch.setattr(cp, "page_url", lambda hwnd: LOGIN)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99)
        monkeypatch.setattr(cp.quiet_view, "show", lambda hwnd: True)
        mgr.wake_and_continue(701)
        mgr._wake_poll_tick(701)
        assert 701 in mgr._resume_waking
        clock[0] += 4
        mgr._wake_poll_tick(701)
        assert 701 not in mgr._resume_waking and "Profile 1" not in mgr.pending_continue
    finally:
        mgr.close()


@pytest.mark.parametrize("url,hit", [(LOGIN, True), ("https://claude.ai/login", True), ("claude.ai/new", False),
                                     ("claude.ai/chat/login-help", False), ("evil.com/claude.ai/login", False)])
def test_login_url(url, hit):
    assert bool(cp.LOGIN_URL_RE.search(url)) is hit


def test_band_says_logged_out_apart_from_other_failures():
    failure_watch.reset()
    failure_watch.note("소진으로 연 창 이어서 못 함 (ISSUE-156)", [f"192 — 로그인 풀림({cp.LOGGED_OUT})"], now=1.0)
    failure_watch.note("소진 이어서 — 192: 열림 5초 · 읽힘 - · 누름/입력 - → 로그인 풀림 (ISSUE-179)", [], now=1.0)
    failure_watch.note("소진 이어서 — 167: 열림 5초 · 읽힘 - · 누름/입력 - → 기한 지남 (ISSUE-179)", [], now=1.0)
    texts = [r["text"] for r in side_bar.failure_lines(failure_watch.active(now=2.0))]
    failure_watch.reset()
    assert texts == ["! 로그인 풀림 1 — 192", "! 이어서 못 함 1 — 167"]


# ── 207 보내는 중 끼어듦 ──
def _typing(monkeypatch, fronts):
    """fronts: 앞 창을 물을 때마다 하나씩(마지막 것은 되풀이)."""
    keys, seq = [], list(fronts)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: seq.pop(0) if len(seq) > 1 else seq[0])
    monkeypatch.setattr(cp, "focus_input", lambda *a: True)
    monkeypatch.setattr(cp, "set_clipboard", lambda t: None)
    monkeypatch.setattr(cp, "set_clipboard_files", lambda p: keys.append("files"))
    monkeypatch.setattr(cp, "press_keys", lambda mods, key: keys.append(key))
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: keys.append("v"))
    monkeypatch.setattr(cp, "confirm_sent", lambda hwnd: True)
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    return keys


def test_interrupted_before_paste_is_marked(monkeypatch):
    keys = _typing(monkeypatch, [99])
    assert cp.type_and_send(22, None, "글") is False
    assert cp._typing_interrupted.get(22) is True and "v" not in keys


def test_interrupted_after_paste_is_not_marked(monkeypatch):
    """글이 이미 들어간 뒤면 '안 넣음'이라고 하지 않는다 — 다시 보내면 헷갈린다. 단추로 끝내는 것은 test_send_reason_270."""
    keys = _typing(monkeypatch, [22, 22, 99])
    monkeypatch.setattr(cp, "pasted_state", lambda *_: "there")
    monkeypatch.setattr(cp, "send_by_button", lambda _h: "보내기 단추를 못 찾음")
    assert cp.type_and_send(22, None, "글") is False
    assert not cp._typing_interrupted.get(22) and "v" in keys and cp.win32con.VK_RETURN not in keys


def test_retry_does_not_attach_twice(monkeypatch, tmp_path):
    f = tmp_path / "자료.pdf"
    f.write_bytes(b"1")
    chips = []
    monkeypatch.setattr(cp, "attached_names", lambda hwnd, names: [n for n in names if n in chips])
    cp._attached_at.clear()
    keys = _typing(monkeypatch, [22, 99])   # 파일은 붙었고, 글 넣기 전에 앞 창이 바뀜
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: (keys.append("v"), chips.append(f.name)))
    assert cp.type_and_send(22, None, "글", files=[str(f)]) is False
    assert cp._typing_interrupted.get(22) is True and keys.count("files") == 1

    keys = _typing(monkeypatch, [22])
    assert cp.type_and_send(22, None, "글", files=[str(f)]) is True
    assert "files" not in keys and cp._attached_at == {}   # 남아 있던 첨부로 보내고, 다음 글엔 새로 붙인다


def _waiting(monkeypatch, results):
    mgr = _bare_manager()
    mgr.save = lambda: None
    mgr.label = lambda hwnd: "네이버"
    waits, runs, signals = [], [], []
    mgr.when_idle = lambda hwnd, fn, **kw: waits.append(fn)

    def run(*a, retry=False, **kw):
        runs.append(retry)
        mgr._last_assign_error = results[len(runs) - 1]
        mgr._last_assign_ok = not mgr._last_assign_error
    mgr.run_assign = run
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    mgr.wait_new_chat(22, "g", "제목", "글", "project", [])
    while waits:
        waits.pop(0)()
    return runs, signals


def test_new_chat_waits_again_when_interrupted(monkeypatch):
    runs, signals = _waiting(monkeypatch, [cp.INTERRUPTED, ""])
    assert runs == [True, True] and signals[0][0] == 207


def test_new_chat_gives_up_after_four_and_other_errors_do_not_repeat(monkeypatch):
    assert _waiting(monkeypatch, [cp.INTERRUPTED] * 4)[0] == [True, True, True, False]
    assert _waiting(monkeypatch, ["프로젝트 입력칸에 글을 못 넣음"])[0] == [True]


def test_interrupted_run_is_not_reported_as_failure(monkeypatch):
    mgr = _bare_manager()
    mgr.windows = {22: {"key": "new", "folder": "new", "chat_url": ""}}
    mgr.assign_project_of = lambda *a: ("project", "")
    mgr.reach_project = lambda *a, **kw: ("url", "")
    mgr.pending_assign, notes, logs, board = {}, [], [], []
    mgr.notify = lambda *a: notes.append(a)
    mgr.dashboard_note = lambda hwnd, text, done=True: board.append((text, done))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 11)
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "find_input", lambda hwnd: (object(), "input"))
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append(title))

    def typed(*a, **kw):
        cp._typing_interrupted[22] = True
        return False
    monkeypatch.setattr(cp, "type_and_send", typed)
    mgr.run_assign(22, "g", "T1", "t", "글", True, project="project", quiet=True, retry=True)
    assert notes == [] and "맡기기" not in logs and mgr._last_assign_error == cp.INTERRUPTED
    assert "30분까지 기다림" in board[-1][0] and board[-1][1] is False   # 작업반장이 다시 보내지 않게(foreman wait_result)
    mgr.run_assign(22, "g", "T1", "t", "글", True, project="project", quiet=True)
    assert len(notes) == 1 and "맡기기" in logs


# ── 207 이미 있는 대화에 답 보내기 ──
def _replying(monkeypatch, results, keep=True, between=None):
    """reply_until_sent 을 끝까지 돌린다. results: 보낼 때마다의 결과('' = 보냄)."""
    mgr = _bare_manager()
    mgr.replies = {22: {"chat": {"messages": [{"who": "Claude", "text": "어느 쪽으로 할까요?"}]}}}
    mgr.group_of_key = lambda key: "g"
    waits, runs, signals, kept, board = [], [], [], [], []
    mgr.when_idle = lambda hwnd, fn, **kw: waits.append((fn, kw))
    mgr.dashboard_note = lambda hwnd, text, done=True: board.append((text, done))
    mgr.defer_assign_message = lambda hwnd, group, text: kept.append((group, text))

    def reply(hwnd, text, url, files=None, send=True, retry=False):
        runs.append(retry)
        mgr._last_reply_error = results[len(runs) - 1]
        return not mgr._last_reply_error
    mgr.reply_from_dashboard = reply
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append(issue))
    mgr.reply_until_sent(22, "2번으로", CHAT, keep=keep)
    while waits:
        fn, kw = waits.pop(0)
        assert kw["idle_seconds"] == (cp.QUIET_IDLE if mgr._last_reply_error == cp.NOT_FRONT else cp.QUIET_HANDS_SEC) and mgr._new_chat_waiting == ([(22, "g", "2번으로")] if keep else [])
        if between:
            between(mgr, kw)
        fn()
    return mgr, runs, signals, kept, board


def test_reply_waits_again_when_interrupted(monkeypatch):
    mgr, runs, signals, kept, board = _replying(monkeypatch, [cp.INTERRUPTED, ""])
    assert runs == [True, True] and signals == [207] and kept == [] and mgr._new_chat_waiting == []
    assert "30분까지 기다림" in board[0][0] and board[0][1] is False   # 작업반장이 다시 보내지 않게
    assert _replying(monkeypatch, [cp.INTERRUPTED, ""], keep=False)[1] == [True, True]


def test_reply_other_error_and_fourth_interrupt_do_not_repeat(monkeypatch):
    assert _replying(monkeypatch, ["입력칸에 못 넣음"])[1] == [True]
    assert _replying(monkeypatch, [cp.INTERRUPTED] * 4)[1] == [True, True, True, False]


def test_reply_retries_when_window_would_not_come_front(monkeypatch):
    """12-24 15:44 184 — 관리자 권한 VS Code 가 앞일 때 한 번에 실패로 끝났음. 사이를 두고 다시 보낸다."""
    gaps = []
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: (gaps.append(ms), fn()))
    _mgr, runs, signals, kept, _board = _replying(monkeypatch, [cp.NOT_FRONT, ""])
    assert runs == [True, True] and signals == [207] and kept == [] and gaps == [cp.QUIET_IDLE * 1000]


def test_reply_is_not_sent_to_a_newer_answer(monkeypatch):
    def newer(mgr, _kw):
        mgr.replies[22]["chat"]["messages"].append({"who": "Claude", "text": "다 했습니다."})
    _mgr, runs, signals, kept, _board = _replying(monkeypatch, [cp.INTERRUPTED], between=newer)
    assert runs == [True] and signals == [] and kept == [("g", "2번으로")]   # 글은 안 잃는다


def test_reply_kept_when_manager_closes_while_waiting(monkeypatch):
    _mgr, runs, _signals, kept, _board = _replying(monkeypatch, [cp.INTERRUPTED], between=lambda mgr, _kw: mgr.flush_new_chat_waiting())
    assert runs == [True] and kept == [("g", "2번으로")]   # 끄면서 옮긴 글은 다시 보내지 않는다


def test_reply_giveup_keeps_text(monkeypatch):
    _mgr, runs, _signals, kept, _board = _replying(
        monkeypatch, [cp.INTERRUPTED, ""], between=lambda mgr, kw: kw["on_giveup"]())
    assert runs == [True] and kept == [("g", "2번으로")]


@pytest.mark.parametrize("typed,err,title", [(True, cp.INTERRUPTED, "답 보내기 다시 기다림 (ISSUE-207)"),
                                             (False, "입력칸에 못 넣음", "현황판 답 보내기")])
def test_reply_from_dashboard_tells_interrupted_apart(monkeypatch, typed, err, title):
    """글을 넣기 전에 멈춘 것만 다시 보낼 수 있다 — 넣은 뒤 멈춘 것은 예전처럼 실패."""
    mgr = _bare_manager()
    logs = []
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, go: go())
    monkeypatch.setattr(cp, "page_url", lambda _h: CHAT)
    monkeypatch.setattr(cp, "dismiss_popups", lambda _h: None)
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 22)
    monkeypatch.setattr(cp, "find_input", lambda _h: (object(), 0))
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda _p: None)
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    monkeypatch.setattr(cp, "automation_log", lambda t, lines: logs.append(t))
    monkeypatch.setitem(cp._typing_interrupted, 22, typed)
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **kw: False)
    assert mgr.reply_from_dashboard(22, "글", CHAT, retry=True) is False
    assert mgr._last_reply_error == err and logs == [title]
    assert mgr.reply_from_dashboard(22, "글", CHAT) is False
    assert logs[-1] == "현황판 답 보내기"   # 다시 보낼 곳이 없는 길은 실패로 알린다


def test_answer_queue_waits_longer_when_interrupted():
    import send_queue
    q = send_queue.SendQueue()
    assert q.add(CHAT, 1, "k", "n", "응", now=0.0)
    now, results = 10.0, []
    for _ in range(4):
        assert q.next_ready(now, 5.0, False) is not None
        results.append(q.done(CHAT, False, cp.INTERRUPTED, now))
        assert q.next_ready(now + 1, 5.0, False) is None   # 바로 또 창을 앞으로 가져오지 않는다
        now += 31
    assert results == ["retry", "retry", "retry", "failed"] and q.take_failed(CHAT).text == "응"
