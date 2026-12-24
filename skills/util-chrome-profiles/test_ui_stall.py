import ctypes
import statistics
import threading
import time

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
from test_chrome_profiles_ui import _make_manager, _wait_code_check


def test_top_windows_filters_and_keeps_order(monkeypatch):
    rows = {
        10: (True, "Chrome_WidgetWin_1", "Chrome", 0, 101),
        20: (False, "Chrome_WidgetWin_1", "Hidden", 0, 102),
        30: (True, "Other", "Other", 0, 103),
        40: (True, "Chrome_WidgetWin_1", "Dialog", 10, 104),
        50: (True, "Chrome_WidgetWin_1", "", 0, 105),
        60: (True, "Chrome_WidgetWin_1", "VS Code", 0, 106),
    }
    calls = []

    class User32:
        def EnumWindows(self, callback, _param):
            calls.append("enum")
            for hwnd in rows:
                callback(hwnd, 0)
            return 1

        def IsWindowVisible(self, hwnd):
            calls.append(("visible", hwnd))
            return rows[hwnd][0]

        def GetClassNameW(self, hwnd, buffer, _size):
            calls.append(("class", hwnd))
            buffer.value = rows[hwnd][1]
            return len(buffer.value)

        def GetWindowTextLengthW(self, hwnd):
            calls.append(("title", hwnd))
            return len(rows[hwnd][2])

        def GetWindow(self, hwnd, _cmd):
            calls.append(("owner", hwnd))
            return rows[hwnd][3]

        def GetWindowThreadProcessId(self, hwnd, ptr):
            calls.append(("pid", hwnd))
            ctypes.cast(ptr, ctypes.POINTER(ctypes.wintypes.DWORD))[0] = rows[hwnd][4]
            return 1

    monkeypatch.setattr(cp, "_enum_user32", User32())
    assert cp.top_windows("Chrome_WidgetWin_1") == [(10, 101), (60, 106)]
    assert [c for c in calls if isinstance(c, tuple) and c[0] == "pid"] == [("pid", 10), ("pid", 60)]
    assert calls.index(("visible", 10)) < calls.index(("class", 10)) < calls.index(("title", 10))
    assert calls.index(("title", 10)) < calls.index(("owner", 10)) < calls.index(("pid", 10))


def test_enum_failure_raises_not_empty(monkeypatch):
    class User32:
        def EnumWindows(self, _callback, _param):
            return 0

    monkeypatch.setattr(cp, "_enum_user32", User32())
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5)
    with pytest.raises(OSError):
        cp.top_windows("Chrome_WidgetWin_1")


def test_chrome_windows_same_as_win32gui():
    for _attempt in range(3):
        old = []

        def callback(hwnd, _param):
            if (cp.win32gui.IsWindowVisible(hwnd)
                    and cp.win32gui.GetClassName(hwnd) == "Chrome_WidgetWin_1"
                    and cp.win32gui.GetWindowText(hwnd)
                    and not cp.win32gui.GetWindow(hwnd, cp.win32con.GW_OWNER)
                    and cp._is_chrome_pid(cp.win32process.GetWindowThreadProcessId(hwnd)[1])):
                old.append(hwnd)
            return True

        cp.win32gui.EnumWindows(callback, None)
        new = cp.chrome_windows()
        if old == new:
            return
    assert old == new


def test_window_list_fast_while_thread_busy():
    stop = threading.Event()

    def calculate():
        value = 1
        while not stop.is_set():
            value = (value * 1664525 + 1013904223) & 0xFFFFFFFF

    worker = threading.Thread(target=calculate)
    worker.start()
    try:
        samples = []
        for _ in range(20):
            started = time.perf_counter()
            cp.chrome_windows()
            samples.append((time.perf_counter() - started) * 1000)
        assert statistics.median(samples) < 50
    finally:
        stop.set()
        worker.join(timeout=2)
        assert not worker.is_alive()


def test_restart_blocker_does_not_compile_on_ui_thread(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    main_thread = threading.get_ident()
    compile_threads = []
    stamps = {"changed.py": 3.0}
    monkeypatch.setattr(cp.code_update, "changed_since", lambda _start: ["changed.py"])
    monkeypatch.setattr(cp.code_update, "code_stamps", lambda: stamps)
    monkeypatch.setattr(cp.code_update, "broken_files", lambda: compile_threads.append(threading.get_ident()) or [])
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: cp.RESTART_IDLE + 1)
    monkeypatch.setattr(mgr, "busy_work", lambda: False)
    monkeypatch.setattr(mgr, "try_auto_restart", lambda: None)
    try:
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert compile_threads and compile_threads[0] != main_thread
        mgr.restart_blocker()
        assert compile_threads == [compile_threads[0]]
    finally:
        mgr.close()


def test_same_code_not_compiled_twice(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    compile_calls = []
    stamps = {"changed.py": 4.0}
    monkeypatch.setattr(cp.code_update, "changed_since", lambda _start: ["changed.py"])
    monkeypatch.setattr(cp.code_update, "code_stamps", lambda: stamps)
    monkeypatch.setattr(cp.code_update, "broken_files", lambda: compile_calls.append(1) or [])
    monkeypatch.setattr(mgr, "try_auto_restart", lambda: None)
    try:
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert len(compile_calls) == 1  # 같은 stamps 는 다시 컴파일하지 않음
        assert mgr.restart_blocker() == "코드가 바뀌는 중"  # 두 안정 표본 전에는 재시작 안 함
        assert len(compile_calls) == 1
    finally:
        mgr.close()


def test_stale_syntax_result_does_not_restart(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(mgr.auto_restart_box, "isChecked", lambda: True)
    monkeypatch.setattr(cp.code_update, "code_stamps", lambda: {"changed.py": 9.0})
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: cp.RESTART_IDLE + 1)
    monkeypatch.setattr(mgr, "busy_work", lambda: False)
    mgr._syntax_stamps = {"changed.py": 8.0}
    mgr._syntax_result = []
    try:
        assert mgr.restart_blocker() == "코드가 바뀌는 중"
    finally:
        mgr.close()


def test_busy_user_still_sees_syntax_error(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    stamps = {"broken.py": 2.0}
    monkeypatch.setattr(mgr.auto_restart_box, "isChecked", lambda: True)
    monkeypatch.setattr(cp.code_update, "code_stamps", lambda: stamps)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0)
    monkeypatch.setattr(mgr, "try_auto_restart", lambda: None)
    try:
        mgr._code_check_finished((True, (["broken.py"], ["broken.py"], stamps), None, 1.0))
        assert "문법 오류" in mgr.statusBar().currentMessage()
        assert mgr.restart_blocker() == "사용 중"
    finally:
        mgr.close()


def test_same_reply_is_judged_once():
    """같은 답은 정규식을 다시 돌리지 않고, 앞부분만 다른 긴 답도 끝이 같으면 같은 판정(ISSUE-223)."""
    cp._finish_state_of_tail.cache_clear()
    end = "시험이 모두 통과해서 작업을 마쳤습니다."
    first = cp.reply_finish_state("가" * 2000 + end)
    assert first == cp.reply_finish_state("나" + "가" * 2000 + end) == ("finished", "작업 마침")
    assert cp._finish_state_of_tail.cache_info().misses == 1
    assert cp.reply_finish_state("") == cp.reply_finish_state(None) == ("", "")
    assert cp.is_asking_reply("어느 쪽으로 할까요?") and not cp.is_asking_reply(None)


def test_group_of_matches_tree(tmp_path, monkeypatch):
    """그룹 찾기를 빨리 멈추게 바꿔도 트리의 모든 계정에서 예전 방식과 같다(ISSUE-223)."""
    m = _make_manager(tmp_path, monkeypatch)
    try:
        items = m.profile_items()
        assert items
        for item in items:
            key = item.data(0, cp.ROLE)
            old = next((i.parent().text(0) for i in items if i.data(0, cp.ROLE) == key
                        and i.parent() and i.parent() is not m.other_group), None)
            assert m.group_of(key) == old
        assert m.group_of("없는 계정") is None
    finally:
        m.close()


def test_tests_do_not_touch_real_settings():
    """시험이 만드는 매니저 설정은 레지스트리가 아니라 임시 파일(ISSUE-223)."""
    from PySide6.QtCore import QSettings
    for made in (QSettings("MySkills", "ChromeProfilesManager"), cp.QSettings("MySkills", "ChromeProfilesSideBar")):
        assert made.format() == QSettings.Format.IniFormat and made.fileName().endswith(".ini")


def test_browser_check_runs_off_ui_thread(tmp_path, monkeypatch, qapp):
    """10분마다 하는 브라우저 설정 확인(WMI)이 화면 스레드를 붙잡지 않고, 결과는 안내에 나온다(ISSUE-223)."""
    m = _make_manager(tmp_path, monkeypatch)
    try:
        deadline = time.monotonic() + 5
        while getattr(m, "_render_job", None) is not None and time.monotonic() < deadline:
            qapp.processEvents()
        seen = []

        def slow():
            seen.append(threading.current_thread() is threading.main_thread())
            time.sleep(0.3)
            return {"Chrome": {"flags": False, "since": "12-24 10:00", "how": ""}}

        monkeypatch.setattr(cp, "browser_main_info", slow)
        m.render_box.blockSignals(True); m.render_box.setChecked(True); m.render_box.blockSignals(False)
        started = time.perf_counter()
        m.update_render_hint(force=True)
        m.update_render_hint(force=True)   # 읽는 중이면 또 시작하지 않음
        assert time.perf_counter() - started < 0.15
        deadline = time.monotonic() + 5
        while m._render_job is not None and time.monotonic() < deadline:
            qapp.processEvents()
        assert seen == [False]
        assert m.render_missing == ["Chrome"] and not m.render_hint.isHidden()
    finally:
        m.close()
