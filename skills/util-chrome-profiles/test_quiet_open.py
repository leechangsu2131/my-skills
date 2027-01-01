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


class _Desk:
    """창 대역: 앞 창·새로 뜬 창·시계·QTimer 를 손으로 돌린다."""

    def __init__(self, monkeypatch, mgr, front=11):
        self.front, self.windows, self.now, self.timers = front, [11, 33], 0.0, []
        self.behind, self.returned, self.logged, self.signals, self.picked = [], [], [], [], False
        self.aumid = {22: "app.new", 44: "app.other"}
        mgr.aumids = {"app.new": "new", "app.other": "other"}
        mgr.windows = {}   # 막 뜬 창은 매니저 목록에 아직 없다
        mgr.profiles["other"] = "Other"
        monkeypatch.setattr(cp, "chrome_windows", lambda: list(self.windows))
        monkeypatch.setattr(cp, "window_aumid", lambda hwnd: self.aumid.get(hwnd))
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: self.front)
        monkeypatch.setattr(cp.win32gui, "SetWindowPos", lambda *a: self.behind.append(a))
        monkeypatch.setattr(cp, "keep_foreground", self._back)
        monkeypatch.setattr(cp, "user_picked_window", lambda hwnd: self.picked)
        monkeypatch.setattr(cp, "automation_log", lambda *a: self.logged.append(a))
        monkeypatch.setattr(cp, "confirm_signal", lambda *a, **kw: self.signals.append(a))
        monkeypatch.setattr(cp.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: self.timers.append(fn))

    def _back(self, hwnd):
        self.returned.append(hwnd)
        self.front = hwnd

    def step(self, count=1):
        for _ in range(count):
            self.now += 0.1
            due, self.timers = self.timers, []
            for fn in due:
                fn()


def test_quiet_launch_goes_behind_and_returns_front(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.step(3)
    desk.windows.append(22)
    desk.front = 22
    desk.step()
    assert desk.front == 11 and desk.returned == [11]
    hwnd, where, *_rest, flags = desk.behind[0]
    assert (hwnd, where) == (22, cp.win32con.HWND_BOTTOM) and flags & cp.win32con.SWP_NOACTIVATE
    assert desk.logged[0][0] == "화면 앞 (ISSUE-202)"
    assert desk.signals == []   # 1.5초 지켜본 뒤에만 확인 신호
    desk.step(20)
    assert [a[0] for a in desk.signals] == [202] and desk.timers == []


def test_quiet_window_already_behind_still_confirms(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.windows.append(22)
    desk.step(20)
    assert desk.returned == [] and desk.logged == [] and len(desk.signals) == 1


def test_user_moved_to_other_window_is_left_alone(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.front = 33   # 뜨기를 기다리는 사이 사람이 다른 창으로
    desk.step()
    desk.windows.append(22)
    desk.step(3)
    assert desk.front == 33 and desk.returned == []
    desk.front = 22   # 저절로 앞에 오면 처음 창이 아니라 옮겨 간 창으로
    desk.step()
    assert desk.returned == [33]


def test_delayed_quiet_window_activation_returns_front(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.windows.append(22)
    desk.front = 22
    desk.step()
    desk.front = 22   # 되돌린 뒤 저절로 또 앞으로
    desk.step()
    assert desk.returned == [11, 11] and desk.front == 11


def test_user_picks_quiet_window_after_return(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.windows.append(22)
    desk.front = 22
    desk.step()
    desk.front, desk.picked = 22, True
    desk.step(20)
    assert desk.returned == [11] and desk.front == 22 and desk.timers == []


def test_two_quiet_launches_return_to_teacher_window(monkeypatch):
    """이어서 여는 둘째가 첫째 창을 '쓰던 창'으로 잡지 않는다."""
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    mgr._watch_quiet_launch("new", {11, 33})
    desk.windows.append(22)
    desk.front = 22
    mgr._watch_quiet_launch("other", {11, 33, 22})
    desk.step()
    desk.windows.append(44)
    desk.front = 44
    desk.step(20)
    assert set(desk.returned) == {11} and desk.front == 11


def test_quiet_tab_in_open_window_returns_without_moving(monkeypatch):
    mgr = _bare_manager()
    desk = _Desk(monkeypatch, mgr)
    desk.windows.append(22)
    mgr._watch_quiet_launch("new", {11, 33, 22}, (22,))
    desk.step(5)
    desk.front = 22
    desk.step()
    assert desk.returned == [11] and desk.behind == []


def test_user_click_cancels_queued_quiet(monkeypatch):
    mgr = _bare_manager()
    mgr.windows = {}
    mgr.is_memo = lambda key: False
    mgr.launch_next = lambda: None
    mgr.open_profiles(["new"], quiet=True)
    assert mgr.quiet_launch == {"new"}
    mgr.open_profiles(["new"])
    assert mgr.quiet_launch == set() and len(mgr.launch_queue) == 1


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
    assert "quiet" not in dashboard.PAGE   # 서버가 넘기는 것은 test_dashboard.py 가 본다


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
    clock = {"now": 200.0}
    monkeypatch.setattr(cp.time, "time", lambda: clock["now"])
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "other")
    monkeypatch.setattr(cp, "is_claude_title", lambda title: False)
    mgr.windows[22]["chat_url"] = "chat"
    mgr.check_pending_assign(22)
    assert (observed[0]["idle_seconds"], observed[0]["max_wait"]) == (60, 600)
    clock["now"] = 700.0
    mgr.check_pending_assign(22)
    assert len(observed) == 1   # 기다리는 동안 같은 이름 바꾸기를 또 걸지 않는다
    observed[0]["on_giveup"]()
    assert mgr.pending_assign == {} and mgr.dashboard_log == []


def test_rename_skips_when_window_moved_to_other_chat(monkeypatch):
    mgr = _bare_manager()
    other = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    mgr.pending_assign = {22: {"item": "T1", "group": "g", "title": "title", "sent": True,
                               "url": "https://claude.ai/chat/22222222-2222-2222-2222-222222222222",
                               "seen": 100.0, "until": 1e12, "tries": 0, "busy": 0.0}}
    mgr.windows[22]["chat_url"] = mgr.pending_assign[22]["url"]
    mgr.replies = {}
    waits, renamed = [], []
    mgr.when_idle = lambda hwnd, fn, **kw: waits.append(fn)
    mgr.rename_chat_from_dashboard = lambda *a: renamed.append(a)
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "")
    monkeypatch.setattr(cp, "page_url", lambda hwnd: other)
    mgr.check_pending_assign(22)
    waits[0]()
    assert renamed == [] and mgr.pending_assign == {}


def test_waiting_new_chat_kept_as_todo_on_quit(monkeypatch):
    mgr = _bare_manager()
    mgr.save = lambda: None
    ran, waits = [], []
    mgr.when_idle = lambda hwnd, fn, **kw: waits.append((fn, kw))
    mgr.run_assign = lambda *a, **kw: ran.append(a)
    monkeypatch.setattr(cp, "automation_log", lambda *a: None)
    mgr.wait_new_chat(22, "g", "제목", "맡길 글", "project", [])
    assert (waits[0][1]["idle_seconds"], waits[0][1]["max_wait"]) == (cp.QUIET_HANDS_SEC, 1800)
    mgr.flush_new_chat_waiting()
    assert [i["text"] for i in mgr.cfg["todo_items"].values()] == ["맡길 글"]
    waits[0][0]()
    waits[0][1]["on_giveup"]()
    assert ran == [] and len(mgr.cfg["todo_items"]) == 1   # 옮긴 뒤엔 보내지도 두 번 적지도 않음


def test_same_new_chat_waiting_is_not_queued_twice(monkeypatch):
    mgr = _bare_manager()
    waits = []
    mgr.when_idle = lambda hwnd, fn, **kw: waits.append((fn, kw))
    mgr.run_assign = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("한 번만 실행"))
    mgr.wait_new_chat(22, "g", "제목", "같은 글", "project", [])
    mgr.wait_new_chat(22, "g", "제목", "같은 글", "project", [])
    assert len(waits) == 1
    assert mgr._new_chat_waiting == [(22, "g", "같은 글")]
    assert "이미 기다리는 중" in mgr.dashboard_log[-1]["text"]


def test_answer_card_reply_still_fast():
    import send_queue
    assert cp.TYPING_IDLE == send_queue.IDLE_SECONDS == 3   # 답 카드는 send_queue 로 나간다
    assert cp.QUIET_HANDS_SEC == 1.5
    assert send_queue.QUIET_IDLE_SECONDS == cp.QUIET_IDLE == 20
    assert cp.QUIET_IDLE == 20   # quiet open_chat still focuses the target window


def test_quiet_window_never_shows_up(monkeypatch):
    mgr, _front, _returned = _run_assign(monkeypatch)
    assert mgr._last_assign_ok is True


def test_closed_window_drops_pending_rename(monkeypatch):
    """맡긴 창이 닫혔는데 이름 바꾸기 기다림이 남으면 매니저가 새 판으로 다시 켜지지 않는다(12-24 192)."""
    from types import SimpleNamespace
    dropped = []
    fake = SimpleNamespace(
        windows={22: {"item": None}}, pending_assign={22: {"item": "T1"}, 33: {"item": "T2"}},
        thumbs=SimpleNamespace(takeItem=dropped.append, row=lambda item: 0), _window_title_cache={}, _taskbar_grouped=set(),
        taskbar_group_box=SimpleNamespace(isChecked=lambda: False), building=False, refresh_other_group=lambda: None,
        reorder_thumbs=lambda: None, update_window_counts=lambda: None)
    monkeypatch.setattr(cp, "chrome_windows", lambda: [])
    assert cp.Manager.sync_windows(fake, 0.0) is True
    assert fake.windows == {} and list(fake.pending_assign) == [33] and dropped == [0]
