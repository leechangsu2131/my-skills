import copy
import ctypes

import chrome_profiles as cp
import window_slots as ws


def test_slot_rect_4x2():
    work = (0, 0, 1920, 1040)
    assert ws.slot_rect(work, 1, 4, 2) == (0, 0, 480, 520)
    assert ws.slot_rect(work, 4, 4, 2) == (1440, 0, 480, 520)
    assert ws.slot_rect(work, 5, 4, 2) == (0, 520, 480, 520)
    assert ws.slot_rect(work, 8, 4, 2) == (1440, 520, 480, 520)


def test_slot_rect_3x2_ignores_7_and_8():
    work = (0, 0, 1920, 1040)
    assert ws.slot_rect(work, 1, 3, 2) == (0, 0, 640, 520)
    assert ws.slot_rect(work, 3, 3, 2) == (1280, 0, 640, 520)
    assert ws.slot_rect(work, 4, 3, 2) == (0, 520, 640, 520)
    assert ws.slot_rect(work, 6, 3, 2) == (1280, 520, 640, 520)
    assert ws.slot_rect(work, 7, 3, 2) is None
    assert ws.slot_rect(work, 8, 3, 2) is None
    assert ws.slot_rect(work, 0, 3, 2) is None


def test_slot_rect_2x2_and_parse_grid():
    assert ws.parse_grid("4x2") == (4, 2)
    assert ws.parse_grid("3×2") == (3, 2)
    assert ws.parse_grid("2x2") == (2, 2)
    assert ws.parse_grid("weird") == (4, 2)
    assert ws.parse_grid(None) == (4, 2)

    work = (0, 0, 1600, 900)
    assert ws.slot_rect(work, 1, 2, 2) == (0, 0, 800, 450)
    assert ws.slot_rect(work, 4, 2, 2) == (800, 450, 800, 450)
    assert ws.slot_rect(work, 5, 2, 2) is None


def test_slot_rect_nonzero_origin_left_monitor_and_top_taskbar():
    # 왼쪽 모니터(음수 x), 위쪽 작업 표시줄(top=40), 오른쪽 세로 띠(AppBar, 240px 제외)
    work = (-1920, 40, -240, 1080)
    assert ws.slot_rect(work, 1, 4, 2) == (-1920, 40, 420, 520)
    assert ws.slot_rect(work, 4, 4, 2) == (-660, 40, 420, 520)
    assert ws.slot_rect(work, 5, 4, 2) == (-1920, 560, 420, 520)
    assert ws.slot_rect(work, 8, 4, 2) == (-660, 560, 420, 520)


def test_compensate_frame():
    assert ws.compensate_frame((0, 0, 480, 520), (100, 100, 500, 500), (107, 100, 493, 493)) == (-7, 0, 494, 527)
    assert ws.compensate_frame((0, 0, 480, 520), (100, 100, 500, 500), None) == (0, 0, 480, 520)


def test_move_foreground_to_slot_uses_rcwork_and_borders(monkeypatch):
    calls = {"show": [], "pos": []}
    state = {"fg": 9999, "zoomed": False, "iconic": False, "cls": "Chrome_WidgetWin_1"}

    monkeypatch.setattr(ws.win32gui, "GetForegroundWindow", lambda: state["fg"])
    monkeypatch.setattr(ws.win32gui, "GetAncestor", lambda hwnd, _flag: hwnd)
    monkeypatch.setattr(ws.win32gui, "IsWindow", lambda hwnd: hwnd == 9999)
    monkeypatch.setattr(ws.win32gui, "GetClassName", lambda _hwnd: state["cls"])
    monkeypatch.setattr(ws.win32gui, "IsIconic", lambda _hwnd: state["iconic"])
    monkeypatch.setattr(ws.win32gui, "GetWindowRect", lambda _hwnd: (100, 100, 500, 500))
    monkeypatch.setattr(ws.win32gui, "ShowWindow", lambda hwnd, cmd: calls["show"].append((hwnd, cmd)))
    monkeypatch.setattr(ws.win32gui, "SetWindowPos", lambda *args: calls["pos"].append(args))
    monkeypatch.setattr(ws.win32api, "MonitorFromWindow", lambda _hwnd, _flag: 77)
    monkeypatch.setattr(ws.win32api, "GetMonitorInfo", lambda _mon: {"Work": (-1920, 40, -240, 1080)})
    monkeypatch.setattr(ws.time, "sleep", lambda _s: None)

    class _FakeUser32:
        def IsZoomed(self, _hwnd):
            return 1 if state["zoomed"] else 0

    class _FakeDwmapi:
        def DwmGetWindowAttribute(self, _hwnd, _attr, rect_ptr, _size):
            rect = ctypes.cast(rect_ptr, ctypes.POINTER(ctypes.wintypes.RECT)).contents
            rect.left, rect.top, rect.right, rect.bottom = 107, 100, 493, 493
            return 0

    monkeypatch.setattr(ws.ctypes.windll, "user32", _FakeUser32())
    monkeypatch.setattr(ws.ctypes.windll, "dwmapi", _FakeDwmapi())

    # 최대화된 아무 창(VS Code 등)을 5번 칸으로 옮길 때 복원 후 rcWork + 보이지 않는 테두리 보정 적용
    state["zoomed"] = True
    assert ws.move_foreground_to_slot(5, "4x2") is True
    assert calls["show"] == [(9999, ws.win32con.SW_RESTORE), (9999, ws.win32con.SW_RESTORE)]
    assert calls["pos"][-1][:6] == (9999, 0, -1927, 560, 434, 527)

    # 3x2 설정에서는 7·8번 칸 무시
    calls["pos"].clear()
    assert ws.move_foreground_to_slot(7, "3x2") is False
    assert ws.move_foreground_to_slot(8, "3x2") is False
    assert calls["pos"] == []

    # 0번 = 최대화/되돌리기 토글
    calls["show"].clear()
    state["zoomed"] = False
    assert ws.move_foreground_to_slot(0, "4x2") is True
    state["zoomed"] = True
    assert ws.move_foreground_to_slot(0, "4x2") is True
    assert calls["show"] == [(9999, ws.win32con.SW_MAXIMIZE), (9999, ws.win32con.SW_RESTORE)]

    # 작업 표시줄·바탕화면은 움직이지 않음
    state["cls"] = "Shell_TrayWnd"
    assert ws.move_foreground_to_slot(1, "4x2") is False


def _make_manager_for_hotkeys(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / "profile_links.json")
    monkeypatch.setattr(cp.usage_pause, "store_path", lambda: tmp_path / "pauses.json")
    browser = cp.BROWSERS[0]
    monkeypatch.setattr(cp, "load_profiles", lambda: {
        "Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
    })
    monkeypatch.setattr(cp, "chrome_windows", lambda: [])
    monkeypatch.setattr(cp, "browser_render_status", lambda: {})
    monkeypatch.setattr(cp.Manager, "register_hotkeys", lambda self: None)
    monkeypatch.setattr(cp.RepoStatusReader, "start", lambda self: None)
    monkeypatch.setattr(cp.Manager, "start_scan", lambda self: None)
    mgr = cp.Manager()
    mgr.scan_timer.stop()
    mgr.monitor_timer.stop()
    mgr.config_timer.stop()
    mgr.watch_timer.stop()
    mgr.code_timer.stop()
    return mgr


def test_manager_slot_hotkeys_and_failure_log(qapp, tmp_path, monkeypatch):
    assert cp.DEFAULT_HOTKEYS["slot_0"] == "Alt+Shift+0"
    for i in range(1, 9):
        assert cp.DEFAULT_HOTKEYS[f"slot_{i}"] == f"Alt+Shift+{i}"
        assert cp.parse_hotkey(cp.DEFAULT_HOTKEYS[f"slot_{i}"]) == (0x4005, ord(str(i)))

    orig_register = cp.Manager.register_hotkeys
    mgr = _make_manager_for_hotkeys(tmp_path, monkeypatch)
    try:
        assert mgr.cfg["slot_grid"] == "4x2"

        # register_hotkeys 실패 시 automation.log + 상태 표시줄 기록
        logged = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, list(lines))))
        monkeypatch.setattr(cp._user32, "RegisterHotKey",
                            lambda _hwnd, hid, _mods, _vk: 0 if hid == cp.HOTKEY_IDS["slot_3"] else 1)
        orig_register(mgr)
        assert logged and logged[0][0] == "단축키 등록 실패"
        assert "slot_3=Alt+Shift+3" in logged[0][1][0]
        assert "slot_3=Alt+Shift+3" in mgr.statusBar().currentMessage()

        # on_hotkey 로 5번 칸·0번 최대화 토글 호출 확인 (slot_grid 반영)
        moved = []
        monkeypatch.setattr(cp.window_slots, "move_foreground_to_slot",
                            lambda slot, grid="4x2": moved.append((slot, grid)) or True)
        mgr.cfg["slot_grid"] = "3x2"
        mgr.on_hotkey(cp.HOTKEY_IDS["slot_5"])
        mgr.on_hotkey(cp.HOTKEY_IDS["slot_0"])
        assert moved == [(5, "3x2"), (0, "3x2")]
    finally:
        mgr.close()
