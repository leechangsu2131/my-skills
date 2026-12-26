"""메모리가 모자라면 새 창 기다리기(ISSUE-257)."""
import time

import chrome_profiles as cp
import memory_guard as mg
from test_auto_resume_slots import CHAT_1, FINISHED_TEXT, _add_win
from test_chrome_profiles_ui import qapp  # noqa: F401
from test_spare_windows import mgr  # noqa: F401


def test_three_in_a_row_and_release_below_80():
    g = mg.MemoryGuard()
    assert [g.feed(p) for p in (90, 90, 70, 85, 85)] == ["", "", "", "", ""]
    assert g.feed(85) == "started" and g.short
    assert g.feed(80) == "" and g.short
    assert g.feed(79) == "cleared" and not g.short


def test_unreadable_does_not_block():
    g = mg.MemoryGuard()
    for _ in range(3):
        g.feed(95)
    assert g.feed(None) == "cleared" and not g.short and g.percent is None
    assert g.feed(95) == "" and not g.short


def test_notify_once(mgr, monkeypatch):  # noqa: F811
    notes = []
    monkeypatch.setattr(mgr, "notify", lambda *a, **_k: notes.append(a))
    monkeypatch.setattr(mg, "read_percent", lambda: 90)
    for _ in range(5):
        mgr.memory_tick(force=True)
    assert len(notes) == 1 and mgr.memory_guard.short


def _launcher(m, monkeypatch):
    spawned = []
    monkeypatch.setattr(m, "launch_next", cp.Manager.launch_next.__get__(m))
    monkeypatch.setattr(m, "pc_limit", lambda _n, default=0: default)
    monkeypatch.setattr(cp, "browser_has_window", lambda _n: True)
    monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **_k: spawned.append(args))
    monkeypatch.setattr(cp.QTimer, "singleShot", staticmethod(lambda *_a: None))
    for _ in range(3):
        m.memory_guard.feed(90)
    return spawned


def test_new_window_waits_tab_and_solo_open(mgr, monkeypatch):  # noqa: F811
    spawned = _launcher(mgr, monkeypatch)
    _add_win(mgr, 1, "Profile 1", FINISHED_TEXT, time.time() - 300)
    mgr.launch_queue[:] = [("Profile 11", CHAT_1, True)]
    mgr.launch_next()
    assert spawned == [] and mgr.closed == [] and len(mgr.launch_queue) == 1   # 저절로 닫지 않음
    mgr.launch_queue.append(("Profile 12", CHAT_1, False))
    mgr.launch_next()
    assert len(spawned) == 1 and mgr.launch_queue == [("Profile 11", CHAT_1, True)]
    mgr.solo_launch.add("Profile 11")
    mgr.launch_next()
    assert len(spawned) == 2 and not mgr.launch_queue and mgr.closed == []


def test_side_bar_row_appears_and_goes(mgr, monkeypatch):  # noqa: F811
    from side_bar import SideBar
    level = [90]
    monkeypatch.setattr(mg, "read_percent", lambda: level[0])
    monkeypatch.setattr(mgr, "spare_count", lambda: 3)
    pressed = []
    monkeypatch.setattr(mgr, "close_paused_by_hotkey", lambda: pressed.append(1))
    before, bar = mgr.side_bar, SideBar(mgr)
    monkeypatch.setattr(mgr, "side_bar", bar)
    try:
        assert bar.memory_btn.isHidden()
        for _ in range(3):
            mgr.memory_tick(force=True)
        assert not bar.memory_btn.isHidden() and "90%" in bar.memory_btn.text() and "3개" in bar.memory_btn.toolTip()
        bar.memory_btn.click()
        assert pressed == [1] and mgr.closed == []   # 누르면 묻는 창으로만 — 바로 닫지 않음
        level[0] = 70
        mgr.memory_tick(force=True)
        assert bar.memory_btn.isHidden()
    finally:
        monkeypatch.setattr(mgr, "side_bar", before)
        bar.deleteLater()
