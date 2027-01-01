import ctypes
import re
import statistics
import threading
import time
from datetime import datetime

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp


def test_background_call_ignores_only_deleted_qt_signal_error():
    job = cp.BackgroundCall(lambda: "done")
    class DeletedSignal:
        def emit(self, _value):
            raise RuntimeError("Signal source has been deleted")
    job.signals = type("Signals", (), {"finished": DeletedSignal()})()
    job.run()  # shutdown cleanup must not produce an error

    class OtherBrokenSignal:
        def emit(self, _value):
            raise RuntimeError("unexpected Qt failure")
    job.signals = type("Signals", (), {"finished": OtherBrokenSignal()})()
    with pytest.raises(RuntimeError, match="unexpected Qt failure"):
        job.run()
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


def test_monitor_slow_stage_name_and_thread_time_are_logged(monkeypatch):
    import time
    from types import SimpleNamespace

    def slow_pause(*_args):
        # 빠른 CPU 에서도 UI_SLOW_MS(80ms) 를 넘기고 실제 일한 시간을 남기게 한다.
        end = time.perf_counter() + (cp.UI_SLOW_MS + 30.0) / 1000.0
        total = 0
        while time.perf_counter() < end:
            total += sum(i * i for i in range(10_000))
        return total

    rows = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    mgr = SimpleNamespace(
        sync_windows=lambda *_args: None, _request_window_titles=lambda: None,
        capture_some=lambda *_args: None, refresh_work=lambda *_args: None,
        check_pauses=slow_pause,
        hands_busy=lambda: False, auto_close_paused=lambda *_args: None,
        step_one_by_one=lambda *_args: None, update_pause_summary=lambda *_args: None,
        track_reply_seen=lambda: None, update_minimized=lambda: None, update_render_hint=lambda: None,
        check_restore_bubbles=lambda *_args: None, _auto_report_new_failures=lambda *_args: None,
        log_state=lambda *_args: None, pending_continue={}, _check_pending_continue_deadlines=lambda _now: None, windows={}, dashboard=None,
        idle_spin=SimpleNamespace(value=lambda: 60), _dashboard_at=0.0,
        _window_title_refreshing=False, scanner=None, _window_touched_at={},
        _tidy_usage=SimpleNamespace(note=lambda *_a: None, foreground_exe=lambda: ""), _tidy_usage_at=float("inf"),   # 쓰신 프로그램 적기(ISSUE-271)
        tidy_tick=lambda *_a: None,
    )
    cp.Manager.monitor(mgr)
    line = next(lines[0] for title, lines in rows if title == "monitor 단계")
    assert "오래 걸린 것: check_pauses" in line
    assert "일한 시간" in line


def _monitor_stub(**over):
    from types import SimpleNamespace

    base = dict(
        sync_windows=lambda *_args: None, _request_window_titles=lambda: None,
        capture_some=lambda *_args: None, refresh_work=lambda *_args: None,
        check_pauses=lambda *_args: None,
        hands_busy=lambda: False, auto_close_paused=lambda *_args: None,
        step_one_by_one=lambda *_args: None, update_pause_summary=lambda *_args: None,
        track_reply_seen=lambda: None, update_minimized=lambda: None, update_render_hint=lambda: None,
        check_restore_bubbles=lambda *_args: None, _auto_report_new_failures=lambda *_args: None,
        log_state=lambda *_args: None, pending_continue={}, _check_pending_continue_deadlines=lambda _now: None, windows={}, dashboard=None,
        idle_spin=SimpleNamespace(value=lambda: 60), _dashboard_at=0.0,
        _window_title_refreshing=False, scanner=None, _window_touched_at={},
        _tidy_usage=SimpleNamespace(note=lambda *_a: None, foreground_exe=lambda: ""), _tidy_usage_at=float("inf"),   # 쓰신 프로그램 적기(ISSUE-271)
        tidy_tick=lambda *_a: None,
    )
    base.update(over)
    return SimpleNamespace(**base)


def test_monitor_slow_line_skips_outer_stage_when_inner_stage_is_known(monkeypatch):
    from types import SimpleNamespace
    import queue

    rows = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    monkeypatch.setattr(cp, "UI_SLOW_MS", 0.0)

    def slow_state():
        mgr._dashboard_state_parts = [("그룹·카드", 30.0, 30.0), ("할 일", 1.0, 1.0)]
        time.sleep(0.04)
        return {}

    def set_state(_state):
        dash._last_state_parts = ((20.0, 20.0), (0.1, 0.1))

    dash = SimpleNamespace(running=True, actions=queue.Queue(), set_state=set_state,
                           set_chats=lambda _chats: setattr(dash, "_last_chats_parts", ((0.1, 0.1), (0.1, 0.1))))
    mgr = _monitor_stub(dashboard=dash, dashboard_state=slow_state, dashboard_chats=lambda: {})
    cp.Manager.monitor(mgr)
    line = next(lines[0] for title, lines in rows if title == "monitor 단계")
    assert "오래 걸린 것:" in line and "나머지 안" not in line
    assert "dashboard_state.그룹·카드" in line
    assert not re.search(r"(?<![\w.])dashboard_state \d", line)
    assert not re.search(r"(?<![\w.])dashboard\.set_state \d", line)


def test_real_manager_ticks_with_dashboard_on(qapp, tmp_path, monkeypatch):
    """대역 값만 넣은 시험이 놓친 것: 진짜 dashboard_state 가 남긴 단계를 진짜 monitor 가 읽는다(12-26 매 바퀴 멈춤)."""
    from types import SimpleNamespace
    import queue
    import dashboard

    mgr = _make_manager(tmp_path, monkeypatch)
    got = []
    try:
        real = dashboard.DashboardServer.__new__(dashboard.DashboardServer)
        real._lock = threading.Lock()
        mgr.dashboard = SimpleNamespace(running=True, actions=queue.Queue(), stop=lambda: None,
                                        set_state=lambda s: (dashboard.DashboardServer.set_state(real, s), got.append("state")),
                                        set_chats=lambda c: (dashboard.DashboardServer.set_chats(real, c), got.append("chats")))
        mgr._dashboard_at, mgr._state_cache = 0.0, None
        rows = []
        monkeypatch.setattr(cp, "UI_SLOW_MS", 0.0)
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
        mgr.monitor()
        assert got == ["state", "chats"]
        assert mgr._dashboard_state_parts and all(len(row) == 3 for row in mgr._dashboard_state_parts)
        assert any(title == "monitor 단계" for title, _ in rows)
    finally:
        mgr.dashboard = None
        mgr.close()


def test_monitor_does_not_reuse_last_dashboard_state_parts_when_state_is_remembered(monkeypatch):
    from types import SimpleNamespace
    import queue

    rows = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    monkeypatch.setattr(cp, "UI_SLOW_MS", 0.0)
    dash = SimpleNamespace(running=True, actions=queue.Queue(), set_state=lambda _s: None, set_chats=lambda _c: None)
    mgr = _monitor_stub(dashboard=dash, dashboard_state=lambda: {}, dashboard_chats=lambda: {},
                        _dashboard_state_parts=[("그룹·카드", 999.0, 999.0)])
    cp.Manager.monitor(mgr)
    line = next(lines[0] for title, lines in rows if title == "monitor 단계")
    assert "그룹·카드" not in line


def test_monitor_stage_timing_costs_under_point_two_ms_per_tick(monkeypatch):
    monkeypatch.setattr(cp, "UI_SLOW_MS", 10_000.0)
    mgr = _monitor_stub()
    cp.Manager.monitor(mgr)   # 처음 한 번은 통계 칸 만들기라 뺀다
    ticks = []
    for _ in range(200):
        started = time.perf_counter()
        cp.Manager.monitor(mgr)
        ticks.append((time.perf_counter() - started) * 1000.0)
    # 빈 단계로 재면 monitor 자체 몸값 전부가 잰 비용 위쪽 한계다. 평균은 PC 가 바쁘면 흔들려 가장 빠른 바퀴로 본다
    assert min(ticks) < 0.2, min(ticks)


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


def test_same_reply_is_computed_once_per_reply_across_ticks():
    """ISSUE-252 — 같은 답을 바퀴마다 여러 번 판정해도 실제 계산은 답마다 한 번."""
    cp.reply_finish_state.cache_clear()
    replies = [f"{n}번 일을 확인하고 다 끝냈습니다. 오후 8:40" for n in range(20)]
    for _tick in range(3):
        for _place in range(4):
            for text in replies:
                cp.reply_finish_state(text)
    assert cp.reply_finish_state.cache_info().misses == len(replies)


def test_changed_reply_gets_a_new_judgement_right_away():
    """ISSUE-252 — 같은 창의 답이 하는 중 → 끝남 → 물음으로 바뀌면 옛 판정이 남지 않는다. 날짜·시각이 달라도 같다."""
    chat = {"messages": [{"who": "Claude", "text": ""}]}
    seen = []
    for text in ("지금 시험을 돌리는 중입니다.", "시험까지 다 끝냈습니다.", "두 안 중 어느 쪽으로 할까요?"):
        chat["messages"][-1]["text"] = text
        seen.append(cp.work_kind(True, cp.reply_status({**chat, "streaming": False}), chat, None, None, datetime.now())[0])
        assert cp.reply_finish_state(text)[0] == ("midway", "finished", "asking")[len(seen) - 1]
    assert seen == ["done", "done", "ask"]
    for stamp in (" 12월 26일 오후 8:40", " 12월 27일 오전 7:05"):
        assert cp.reply_finish_state("시험까지 다 끝냈습니다." + stamp)[0] == "finished"


def test_cached_lists_cannot_be_changed_by_the_caller():
    """ISSUE-252 — 기억한 것을 받아 간 쪽이 고쳐도 다음 답에 섞이지 않는다."""
    text = "PR #293 과 T129 를 봤습니다. python tools/x.py --dry-run"
    for pick in (cp.latest_work_refs, cp.todo_route.refs_in, cp.command_queue.extract_commands):
        first = pick(text)
        assert first
        first.clear()
        assert pick(text)


def test_dashboard_chats_are_encoded_again_only_when_changed():
    """ISSUE-252 — 현황판 대화는 바뀐 창만 다시 만들고, 넘기는 내용은 그대로."""
    import json
    import dashboard

    server = dashboard.DashboardServer.__new__(dashboard.DashboardServer)
    server._lock = threading.Lock()
    chat = lambda text: {"status": "끝남", "messages": [{"who": "Claude", "text": text}]}
    server.set_chats({1: chat("가"), 2: chat("나")})
    first = server.chat_bytes(1)
    server.set_chats({1: chat("가"), 2: chat("다")})
    assert server.chat_bytes(1) is first
    assert json.loads(server.chat_bytes(2)) == chat("다")
    server.set_chats({2: chat("다")})
    assert server.chat_bytes(1) is None
