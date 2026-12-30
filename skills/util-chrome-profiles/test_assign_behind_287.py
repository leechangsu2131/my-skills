"""새 대화의 뒤 전송에 쓸 프로젝트 ID 고르기 (ISSUE-287)."""
import chrome_profiles as cp


def _manager(projects=None, pinned=None):
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {22: {"key": "P1"}}
    mgr.profile_info = {"P1": {}}
    mgr.sid = lambda key: "sid:P1"
    mgr.cfg = {"project_ids": {"sid:P1": dict(projects or {})}, "group_project": {}}
    mgr.group_project_of = lambda _sid, _group: pinned
    return mgr


def test_assign_behind_uses_group_pin_first():
    mgr = _manager({"저장 프로젝트": "saved-id"}, ("pin-id", "고정 프로젝트"))
    assert mgr.assign_saved_project(22, "g", "고정 프로젝트") == ("고정 프로젝트", "pin-id")


def test_assign_behind_uses_only_unambiguous_saved_name():
    mgr = _manager({"수업": "class-id", "회의": "meeting-id"})
    assert mgr.assign_saved_project(22, "g", "수업") == ("수업", "class-id")
    assert mgr.assign_saved_project(22, "g", "없는 이름") is None
    assert mgr.assign_saved_project(22, "g", "") is None


# ───── 창 뒤에서 보내기 ─────
PROJECT = "https://claude.ai/project/class-id"


def _screen(monkeypatch, sends, url="https://claude.ai/chat/old", opened=PROJECT, idle=lambda: 9.0):
    """가짜 화면 — sends 는 send_behind 가 차례로 줄 답(예외면 던진다)."""
    mgr = _manager({"수업": "class-id"})
    mgr.profile_info = {"P1": {"exe": "chrome.exe", "folder": "Profile 1"}}
    seen = {"url": {22: url}, "launched": [], "sent": 0, "old": [], "notes": [], "signals": []}
    now = [0.0]
    monkeypatch.setattr(cp, "QUIET_SEND", True)   # conftest 가 꺼 둔다
    monkeypatch.setattr(cp.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(cp.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(cp, "user_idle_seconds", idle)
    monkeypatch.setattr(cp.win32gui, "IsIconic", lambda h: False)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 99)
    monkeypatch.setattr(cp, "page_url", lambda h: seen["url"].get(h))
    monkeypatch.setattr(cp, "find_input", lambda h: (object(),))
    monkeypatch.setattr(cp, "chrome_windows", lambda: [22])
    monkeypatch.setattr(cp, "automation_log", lambda *a: None)
    monkeypatch.setattr(cp, "confirm_signal", lambda n, *a, **k: seen["signals"].append(n))
    monkeypatch.setattr(cp, "get_clipboard", lambda: "복사하신 것")
    monkeypatch.setattr(cp, "set_clipboard", lambda v: seen["old"].append("클립보드"))
    monkeypatch.setattr(cp, "keep_foreground", lambda h: seen["old"].append("창 되돌림"))
    monkeypatch.setattr(cp.off_ui, "run", lambda fn: fn())
    monkeypatch.setattr(cp.off_ui, "on_ui", lambda fn: fn())
    monkeypatch.setattr(cp.quiet_view, "read", lambda h, reader, done, **k: reader())
    cp._typing_interrupted.clear()
    cp._typing_why.clear()

    def popen(args):
        seen["launched"].append(args)
        if opened:
            seen["url"][22] = opened

    def send_behind(h, text, send=True):
        seen["sent"] += 1
        r = sends.pop(0)
        if isinstance(r, Exception):
            raise r
        if r == "손":
            cp._typing_interrupted[h] = True
            return False
        return r
    monkeypatch.setattr(cp.subprocess, "Popen", popen)
    monkeypatch.setattr(cp, "send_behind", send_behind)
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **k: seen["old"].append("앞으로 꺼내 보냄") or True)
    mgr._watch_quiet_launch = lambda *a: None
    mgr.reach_project = lambda *a, **k: (PROJECT, "")
    mgr.label = lambda h: "170"
    mgr.dashboard_note = lambda h, text, done=True: seen["notes"].append((text, done))
    mgr.notify = mgr._note_hands = mgr.set_work_chat = mgr._watch_sent_window = lambda *a: None
    mgr.pending_assign = {}
    mgr.replies = {}
    return mgr, seen


def _assign(mgr, front="", **kw):
    mgr.run_assign(22, "g", "일", "일", "맡길 글", True, project="수업", quiet=True, front=front, **kw)
    return mgr._last_assign_ok, mgr._last_assign_error


def test_new_chat_goes_out_behind_without_touching_front_or_clipboard(monkeypatch):
    mgr, seen = _screen(monkeypatch, [True])
    assert _assign(mgr) == (True, "")
    assert seen["launched"] == [["chrome.exe", "--profile-directory=Profile 1", PROJECT]]
    assert seen["old"] == [] and seen["signals"] == [287] and 22 in mgr.pending_assign


def test_already_on_project_page_opens_nothing(monkeypatch):
    mgr, seen = _screen(monkeypatch, [True], url=PROJECT)
    assert _assign(mgr)[0] is True and seen["launched"] == []


def test_after_pressing_send_never_again(monkeypatch):
    for sends in ([False], [RuntimeError("누른 뒤 오류")], [None, RuntimeError("다시 그리다 오류")]):
        for front in ("", "ask"):
            mgr, seen = _screen(monkeypatch, list(sends))
            ok, why = _assign(mgr, front)
            assert ok is False and why not in (cp.NEED_FRONT, cp.INTERRUPTED) and "글은 안 넣음" not in why
            assert seen["old"] == [] and seen["sent"] == len(sends)


def test_surely_unsent_falls_back_only_when_allowed(monkeypatch):
    mgr, seen = _screen(monkeypatch, [None, None])
    assert _assign(mgr) == (True, "") and "앞으로 꺼내 보냄" in seen["old"]   # 직접 누르신 것 — 이어서 바로
    mgr, seen = _screen(monkeypatch, [None, None])
    assert _assign(mgr, "ask") == (False, cp.NEED_FRONT) and seen["old"] == []
    assert "뒤에서 못 보냄(입력칸에 못 넣음)" in seen["notes"][-1][0] and seen["notes"][-1][1] is False


def test_page_not_opening_is_told(monkeypatch):
    mgr, seen = _screen(monkeypatch, [], opened="")
    assert _assign(mgr, "ask") == (False, cp.NEED_FRONT) and seen["sent"] == 0
    assert "프로젝트 화면이 안 열림" in seen["notes"][-1][0]


def test_busy_hands_open_nothing_and_ask_again(monkeypatch):
    mgr, seen = _screen(monkeypatch, [], idle=lambda: 0.0)
    assert _assign(mgr, "ask", retry=True) == (False, cp.INTERRUPTED)
    assert seen["launched"] == [] and seen["old"] == []


def _waiting(monkeypatch, sends, **kw):
    mgr, seen = _screen(monkeypatch, sends, **kw)
    waits = []
    mgr.when_idle = lambda hwnd, fn, **k: waits.append((fn, k))
    kept = []
    mgr.defer_assign_message = lambda h, g, text: kept.append(text)
    return mgr, seen, waits, kept


def test_wait_uses_short_gap_then_long_only_when_window_must_come_front(monkeypatch):
    mgr, seen, waits, kept = _waiting(monkeypatch, [None, None])
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "수업", [])
    fn, k = waits.pop()
    assert (k["idle_seconds"], k["max_wait"]) == (cp.QUIET_HANDS_SEC, 1800)
    fn()
    fn, k = waits.pop()
    assert (k["idle_seconds"], k["max_wait"]) == (cp.QUIET_IDLE, 1800) and seen["old"] == []
    assert mgr._new_chat_waiting == [(22, "g", "맡길 글")]   # 끄면 '적어 둔 일'로
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "수업", [])
    assert waits == []   # 오래 기다리는 동안 또 시켜도 하나
    k["on_giveup"]()
    assert kept == ["맡길 글"]   # 30분 동안 틈이 없어도 글은 남는다
    fn()
    assert seen["old"] == []   # 옮긴 뒤에는 보내지 않는다


def test_wait_front_path_sends_once(monkeypatch):
    mgr, seen, waits, _kept = _waiting(monkeypatch, [None, None])
    done = []
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "수업", [], on_sent=lambda: done.append(1))
    waits.pop()[0]()
    waits.pop()[0]()
    assert seen["old"].count("앞으로 꺼내 보냄") == 1 and done == [1] and waits == []


def test_interrupted_behind_retries_behind(monkeypatch):
    mgr, seen, waits, _kept = _waiting(monkeypatch, ["손", True])
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "수업", [])
    waits.pop()[0]()
    fn, k = waits.pop()
    assert k["idle_seconds"] == cp.QUIET_HANDS_SEC
    fn()
    assert seen["sent"] == 2 and seen["old"] == [] and mgr._last_assign_ok is True


def test_file_waits_for_short_rest_from_the_start(monkeypatch):
    """ISSUE-291: 파일이 있어도 attach_behind 로 먼저 시도하므로 처음부터 1.5초만 기다린다."""
    mgr, _seen, waits, _kept = _waiting(monkeypatch, [])
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "수업", ["C:/a.pdf"])
    assert waits[0][1]["idle_seconds"] == cp.QUIET_HANDS_SEC
