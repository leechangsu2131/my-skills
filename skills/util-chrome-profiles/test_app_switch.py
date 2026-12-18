"""크롬 프로필 매니저 ↔ VS Code 단축키(ISSUE-144) 단위·UI 시험."""
import copy
import ctypes

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import side_bar as sb


def _make_manager(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / "profile_links.json")
    monkeypatch.setattr(cp.usage_pause, "store_path", lambda: tmp_path / "pauses.json")
    browser = cp.BROWSERS[0]
    monkeypatch.setattr(cp, "load_profiles", lambda: copy.deepcopy({
        "Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
    }))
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


def test_is_app_switch_key_predicate():
    need = cp.app_switch_spec("Hanja+RShift+`")
    assert need == frozenset({"hanja", "rshift"})
    assert cp.app_switch_spec("한자+RShift+~") == need
    assert cp.app_switch_spec("RCtrl+Shift+`") == frozenset({"hanja", "shift"})   # 옛 기본값 — 한자·오른쪽 Ctrl 같은 자리
    assert cp.app_switch_spec("Ctrl+Alt+Q") is None and cp.app_switch_spec("") is None
    assert cp.is_app_switch_key(cp.VK_OEM_3, {"hanja", "rshift", "shift"}, need, alt=False) is True
    assert cp.is_app_switch_key(cp.VK_OEM_3, {"hanja", "shift"}, need, alt=False) is False      # 왼쪽 Shift 만
    assert cp.is_app_switch_key(cp.VK_OEM_3, {"rshift", "shift"}, need, alt=False) is False     # 한자 없음(왼쪽 Ctrl+Shift+` = VS Code 터미널)
    assert cp.is_app_switch_key(cp._VK.VK_TAB, {"hanja", "rshift"}, need, alt=False) is False   # Tab
    assert cp.is_app_switch_key(cp.VK_OEM_3, {"hanja", "rshift"}, need, alt=True) is False      # Alt 함께


def test_low_level_hook_callback_hanja_rshift_backtick(qapp, monkeypatch):
    triggered = []
    next_calls = []
    key_calls = []
    state = {}
    clock = {"t": 100.0}

    monkeypatch.setattr(cp._user32, "CallNextHookEx",
                        lambda hook, code, wp, lp: next_calls.append((code, wp, lp)) or 42)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda _ms, fn: triggered.append(fn))

    proc = cp._make_app_switch_hook_proc(lambda: triggered.append("ran"), cp.app_switch_spec("Hanja+RShift+`"),
                                         key_down=lambda vk: key_calls.append(vk) or state.get(vk, 0),
                                         clock=lambda: clock["t"])
    kb = cp._KBDLLHOOKSTRUCT()
    ptr = ctypes.addressof(kb)
    down, up = cp.WM_KEYDOWN, 0x0101
    on = -32768

    # 1) 다른 키(Tab) → 키 상태도 안 읽고 그대로 넘김
    kb.vkCode = cp._VK.VK_TAB
    state.update({cp.VK_RSHIFT: on, cp.VK_SHIFT: on, cp.VK_RCONTROL: on})
    assert proc(0, down, ptr) == 42 and key_calls == [] and triggered == []

    # 2) 왼쪽 Ctrl+Shift+` (한자·오른쪽 Ctrl 없음) → 그대로 넘김
    state.clear(); state.update({cp.VK_SHIFT: on, cp.VK_RSHIFT: on})
    kb.vkCode = cp.VK_OEM_3
    assert proc(0, down, ptr) == 42 and triggered == []

    # 3) 한자 누르고 있음 + 왼쪽 Shift 만 → 넘김(오른쪽 Shift 필요)
    state.clear(); state.update({cp.VK_HANJA: on, cp.VK_SHIFT: on})
    assert proc(0, down, ptr) == 42 and triggered == []

    # 4) 한자 키 신호는 그대로 넘기되 시각을 적음 → 0.5초 뒤 오른쪽 Shift+` → 삼키고 한 번
    state.clear()
    kb.vkCode = cp.VK_HANJA
    assert proc(0, down, ptr) == 42
    assert proc(0, up, ptr) == 42
    clock["t"] += 0.5
    state.update({cp.VK_RSHIFT: on, cp.VK_SHIFT: on})
    kb.vkCode = cp.VK_OEM_3
    assert proc(0, down, ptr) == 1
    assert len(triggered) == 1
    triggered[0]()
    assert triggered[-1] == "ran"

    # 5) 누르고 있어 반복된 keydown → 삼키기만, 6) 뗌도 삼키고 그 뒤 keyup 은 넘김
    assert proc(0, down, ptr) == 1 and len(triggered) == 2
    assert proc(0, up, ptr) == 1
    assert proc(0, up, ptr) == 42

    # 7) 한자 누른 지 1초 넘음 → 넘김(그냥 오른쪽 Shift+~ = 물결표 입력)
    clock["t"] += 2
    assert proc(0, down, ptr) == 42 and len(triggered) == 2

    # 8) 한자 대신 오른쪽 Ctrl 로 잡히는 키보드 → 동작
    state[cp.VK_RCONTROL] = on
    assert proc(0, down, ptr) == 1 and len(triggered) == 3

    # 9) Alt 같이 → 넘김
    assert proc(0, up, ptr) == 1
    kb.flags = cp.LLKHF_ALTDOWN
    assert proc(0, down, ptr) == 42 and len(triggered) == 3


def test_vscode_windows_z_order_and_switch_app_focus(qapp, tmp_path, monkeypatch):
    # EnumWindows Z-순서: 10(Chrome), 20(숨김 Code), 30(소유창 Code), 40(제목 없음 Code), 50(최근 Code), 60(옛 Code)
    fake_windows = {
        10: {"visible": True, "cls": "Chrome_WidgetWin_1", "title": "Chrome", "owner": 0, "pid": 1001, "exe": "chrome.exe"},
        20: {"visible": False, "cls": "Chrome_WidgetWin_1", "title": "Hidden VS Code", "owner": 0, "pid": 1002, "exe": "code.exe"},
        30: {"visible": True, "cls": "Chrome_WidgetWin_1", "title": "Owned Dialog", "owner": 50, "pid": 1002, "exe": "code.exe"},
        40: {"visible": True, "cls": "Chrome_WidgetWin_1", "title": "", "owner": 0, "pid": 1002, "exe": "code.exe"},
        50: {"visible": True, "cls": "Chrome_WidgetWin_1", "title": "a.py - Visual Studio Code", "owner": 0, "pid": 1002, "exe": "code.exe"},
        60: {"visible": True, "cls": "Chrome_WidgetWin_1", "title": "b.py - Visual Studio Code", "owner": 0, "pid": 1003, "exe": "code.exe"},
    }
    monkeypatch.setattr(cp.win32gui, "EnumWindows", lambda cb, _: [cb(h, None) for h in fake_windows])
    monkeypatch.setattr(cp.win32gui, "IsWindowVisible", lambda h: fake_windows[h]["visible"])
    monkeypatch.setattr(cp.win32gui, "GetClassName", lambda h: fake_windows[h]["cls"])
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda h: fake_windows[h]["title"])
    monkeypatch.setattr(cp.win32gui, "GetWindow", lambda h, _cmd: fake_windows[h]["owner"])
    monkeypatch.setattr(cp.win32process, "GetWindowThreadProcessId", lambda h: (1, fake_windows[h]["pid"]))
    monkeypatch.setattr(cp, "_pid_exe_name", lambda pid: {1001: "chrome.exe", 1002: "code.exe", 1003: "code.exe"}.get(pid, ""))

    assert cp.vscode_windows() == [50, 60]
    assert cp.recent_vscode_window() == 50

    orig_register = cp.Manager.register_hotkeys
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        activated = []
        shown = []
        fg_state = {"front": False}
        monkeypatch.setattr(cp, "activate", lambda hwnd: activated.append(hwnd) or True)
        monkeypatch.setattr(mgr, "is_manager_foreground", lambda: fg_state["front"])
        monkeypatch.setattr(mgr, "show_manager", lambda: shown.append(True))

        # 매니저가 앞이 아니면 → 매니저 보이기
        mgr.switch_app_focus()
        assert shown == [True]
        assert activated == []

        # 매니저가 앞이면 → 가장 최근 VS Code 창(Z 순서 50)으로
        fg_state["front"] = True
        picked = []
        monkeypatch.setattr(cp, "recent_vscode_window", lambda: picked.append(True) or 50)
        mgr.switch_app_focus()
        assert picked == [True]
        assert activated == [50]

        # VS Code 창이 없으면 → 상태 표시줄 안내
        activated.clear()
        monkeypatch.setattr(cp, "recent_vscode_window", lambda: None)
        mgr.switch_app_focus()
        assert activated == []
        assert "VS Code" in mgr.statusBar().currentMessage()
    finally:
        cp.Manager.register_hotkeys = orig_register
        mgr.close()


def test_app_switch_config_hook_disabled_and_fallback_register_hotkey(qapp, tmp_path, monkeypatch):
    assert cp.DEFAULT_HOTKEYS["app_switch"] == "Hanja+RShift+`"
    orig_register = cp.Manager.register_hotkeys
    mgr = _make_manager(tmp_path, monkeypatch)

    hooks = []
    unhooks = []
    reg_calls = []
    monkeypatch.setattr(cp, "_install_keyboard_hook", lambda proc: hooks.append(proc) or 9001)
    monkeypatch.setattr(cp, "_uninstall_keyboard_hook", lambda h: unhooks.append(h) or True)
    monkeypatch.setattr(cp._user32, "RegisterHotKey",
                        lambda _hwnd, hid, mods, vk: reg_calls.append((hid, mods, vk)) or 1)
    monkeypatch.setattr(cp._user32, "UnregisterHotKey", lambda _hwnd, _hid: 1)

    try:
        # 1) 기본값 "Hanja+RShift+`" → 저수준 훅만 걸고 RegisterHotKey 는 안 씀
        orig_register(mgr)
        assert len(hooks) == 1
        assert all(hid != cp.HOTKEY_IDS["app_switch"] for hid, _, _ in reg_calls)

        # 2) 빈 값 "" → 기존 훅을 풀고 새 훅·RegisterHotKey 모두 안 씀
        hooks.clear()
        reg_calls.clear()
        mgr.cfg["hotkeys"]["app_switch"] = ""
        orig_register(mgr)
        assert unhooks == [9001]
        assert hooks == []
        assert all(hid != cp.HOTKEY_IDS["app_switch"] for hid, _, _ in reg_calls)

        # 3) "Ctrl+Alt+Q" → 훅 안 걸고 RegisterHotKey 길로 + on_hotkey 동작
        unhooks.clear()
        reg_calls.clear()
        mgr.cfg["hotkeys"]["app_switch"] = "Ctrl+Alt+Q"
        orig_register(mgr)
        assert hooks == []
        assert (cp.HOTKEY_IDS["app_switch"], 0x4003, ord("Q")) in reg_calls

        switched = []
        monkeypatch.setattr(mgr, "switch_app_focus", lambda: switched.append(True))
        mgr.on_hotkey(cp.HOTKEY_IDS["app_switch"])
        assert switched == [True]

        # 4) 다시 기본값으로 훅 건 뒤 매니저 종료 시 UnhookWindowsHookEx 경로 호출
        mgr.cfg["hotkeys"]["app_switch"] = "RCtrl+Shift+`"
        orig_register(mgr)
    finally:
        mgr.close()

    assert 9001 in unhooks


def test_hotkey_sheet_lines_includes_app_switch_and_hides_when_empty():
    lines = sb.hotkey_sheet_lines({"app_switch": "RCtrl+Shift+`"})
    assert "오른쪽 Ctrl+Shift+`  매니저 ↔ VS Code" in lines
    assert "한자+오른쪽 Shift+`  매니저 ↔ VS Code" in sb.hotkey_sheet_lines({"app_switch": "Hanja+RShift+`"})

    lines_off = sb.hotkey_sheet_lines({"app_switch": ""})
    assert not any("VS Code" in line for line in lines_off)
