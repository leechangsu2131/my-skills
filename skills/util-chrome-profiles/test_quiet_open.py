"""ISSUE-202: automated browser work leaves the teacher foreground alone."""
from pathlib import Path

import chrome_profiles as cp
import dashboard
import pytest


def _bare_manager():
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {11: {"key": "old", "folder": "old"}, 22: {"key": "new", "folder": "new"}}
    mgr.profiles = {"old": "Teacher", "new": "Worker"}
    mgr.quiet_launch = set()
    mgr.launch_queue = []
    mgr.cfg = {"start_url": {}}
    mgr.solo_launch = set()
    mgr._dashboard_seq = 0
    mgr.dashboard_log = []
    mgr.label = lambda hwnd: mgr.profiles[mgr.windows[hwnd]["key"]]
    mgr.dashboard_note = lambda hwnd, text, done=True: mgr.dashboard_log.append({"hwnd": hwnd, "text": text})
    return mgr


def test_quiet_launch_goes_behind_and_returns_front(monkeypatch):
    mgr = _bare_manager()
    front = {"hwnd": 22}
    placed, logged, timers = [], [], []
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: front["hwnd"])
    monkeypatch.setattr(cp.win32gui, "SetWindowPos", lambda *a: placed.append(a))
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: front.update(hwnd=hwnd))
    monkeypatch.setattr(cp, "automation_log", lambda *a: logged.append(a))
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **kw: None)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10)
    mgr._watch_quiet_launch("new", 11, {11}, 1.0)
    assert placed and front["hwnd"] == 11
    assert logged[0][0].endswith("ISSUE-202)")
    assert timers[0][0] == 1500
    front["hwnd"] = 22
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.1)
    timers[0][1]()
    assert front["hwnd"] == 22
    assert len(logged) == 1


def test_user_moved_to_other_window_is_left_alone(monkeypatch):
    mgr = _bare_manager()
    calls = []
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 33)
    monkeypatch.setattr(cp.win32gui, "SetWindowPos", lambda *a: calls.append("behind"))
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: calls.append(("return", hwnd)))
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda *a: None)
    mgr._watch_quiet_launch("new", 11, {11}, 1.0)
    assert calls == ["behind"]


def test_delayed_quiet_window_activation_returns_front(monkeypatch):
    mgr = _bare_manager()
    front = {"hwnd": 11}
    timers, returned = [], []
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: front["hwnd"])
    monkeypatch.setattr(cp.win32gui, "SetWindowPos", lambda *a: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: (returned.append(hwnd), front.update(hwnd=hwnd)))
    monkeypatch.setattr(cp, "automation_log", lambda *a: None)
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **kw: None)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
    mgr._watch_quiet_launch("new", 11, {11}, 1.0)
    assert timers[0][0] == 1500
    front["hwnd"] = 22
    timers[0][1]()
    assert returned == [11]
    assert front["hwnd"] == 11


def test_user_click_open_still_comes_front(monkeypatch):
    mgr = _bare_manager()
    mgr.windows = {22: {"key": "new", "folder": "new"}}
    mgr.is_memo = lambda key: False
    activated = []
    mgr.launch_next = lambda: None
    monkeypatch.setattr(cp, "activate", lambda hwnd: activated.append(hwnd))
    mgr.open_profiles(["new"])
    assert activated == [22]


def test_quiet_open_does_not_activate_existing_window(monkeypatch):
    mgr = _bare_manager()
    mgr.windows = {22: {"key": "new", "folder": "new"}}
    mgr.is_memo = lambda key: False
    activated = []
    mgr.launch_next = lambda: None
    monkeypatch.setattr(cp, "activate", lambda hwnd: activated.append(hwnd))
    mgr.open_profiles(["new"], quiet=True)
    assert activated == []


def test_foreman_open_is_quiet():
    source = Path(__file__).parents[1] / "util-worker-foreman" / "foreman.py"
    assert '"quiet": True' in source.read_text(encoding="utf-8")


def test_dashboard_click_open_is_not_quiet():
    assert 'act("open", c.key, 0)' in dashboard.PAGE
    assert 'req["quiet"] = data.get("quiet") is True' in Path(dashboard.__file__).read_text(encoding="utf-8")


def _run_assign(monkeypatch, *, send=True, fail=False):
    mgr = _bare_manager()
    mgr.windows = {22: {"key": "new", "folder": "new", "chat_url": ""}}
    mgr.assign_project_of = lambda *a: ("project", "")
    mgr.progress = lambda *a: pytest.fail("quiet assign created progress")
    mgr.pump = lambda *a: pytest.fail("pump called without progress")
    mgr.set_work_chat = lambda *a: None
    mgr.notify = lambda *a: None
    mgr.pending_assign = {}
    mgr._last_assign_ok = None
    mgr._last_assign_error = ""
    mgr._last_assign_logged = False
    front = {"hwnd": 11}
    returned = []
    def reach(*a, **kw):
        front["hwnd"] = 22
        if fail:
            raise RuntimeError()
        return "url", ""
    mgr.reach_project = reach
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: front["hwnd"])
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: (returned.append(hwnd), front.update(hwnd=hwnd)))
    monkeypatch.setattr(cp, "get_clipboard", lambda: "clip")
    monkeypatch.setattr(cp, "set_clipboard", lambda value: None)
    monkeypatch.setattr(cp, "find_input", lambda hwnd: (object(), "input"))
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **kw: True)
    monkeypatch.setattr(cp, "automation_log", lambda *a: None)
    mgr.run_assign(22, "group", "T1", "title", "body", send, project="project", quiet=True)
    return mgr, front, returned


def test_run_assign_returns_to_previous_window(monkeypatch):
    mgr, front, returned = _run_assign(monkeypatch)
    assert returned == [11]
    assert front["hwnd"] == 11
    assert mgr._last_assign_ok is True


def test_run_assign_returns_even_on_error(monkeypatch):
    mgr, front, returned = _run_assign(monkeypatch, fail=True)
    assert returned == [11]
    assert front["hwnd"] == 11
    assert mgr._last_assign_ok is False


def test_insert_only_stays_front(monkeypatch):
    _mgr, front, returned = _run_assign(monkeypatch, send=False)
    assert returned == []
    assert front["hwnd"] == 22


def test_when_idle_long_wait_keeps_text(monkeypatch):
    mgr = _bare_manager()
    calls, timers = [], []
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append(fn))
    mgr.when_idle(22, lambda: calls.append("ran"), idle_seconds=20, max_wait=1800,
                  on_giveup=lambda: calls.append("queued"))
    for _ in range(1800):
        timers.pop(0)()
    assert calls == ["queued"]


def test_when_idle_default_unchanged(monkeypatch):
    mgr = _bare_manager()
    calls, timers = [], []
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append(fn))
    mgr.when_idle(22, lambda: calls.append("ran"))
    for _ in range(60):
        timers.pop(0)()
    assert calls == []
    assert "1 minute" not in mgr.dashboard_log[-1]["text"]


def test_rename_waits_for_long_idle_and_gives_up_quietly(monkeypatch):
    mgr = _bare_manager()
    mgr.pending_assign = {22: {"item": "T1", "group": "g", "title": "title", "sent": True,
                               "url": "chat", "seen": 100.0, "until": 1000.0, "tries": 0, "busy": 0.0}}
    mgr.replies = {22: {"status": "done"}}
    mgr.chat_items = {}
    mgr.profiles = {"new": "Worker"}
    mgr.sid = lambda key: key
    observed = []
    mgr.when_idle = lambda hwnd, fn, **kw: observed.append(kw)
    monkeypatch.setattr(cp.time, "time", lambda: 200.0)
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "other")
    monkeypatch.setattr(cp, "is_claude_title", lambda title: False)
    mgr.check_pending_assign(22)
    assert observed[0] == {"idle_seconds": 60, "max_wait": 600, "on_giveup": observed[0]["on_giveup"]}


def test_answer_card_reply_still_fast():
    assert cp.TYPING_IDLE == 3


def test_quiet_window_never_shows_up(monkeypatch):
    mgr, _front, _returned = _run_assign(monkeypatch)
    assert mgr._last_assign_ok is True
