"""12-22 신고·단축키 묶음 시험 — ISSUE-181(안티그래비티 날짜), 144(훅 전용 스레드), 164(일시 중지 닫기 단축키·단축키 창),
173 덧(띠 줄 오른쪽 클릭 위로/아래로), 157 덧(쿠키 띠는 권한 아님)."""
import copy
import ctypes
import time
from datetime import datetime

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QSettings

import chrome_profiles as cp
import side_bar
from side_bar import CardRow, SideBar


# ───── ISSUE-181 ─────
def test_agy_login_pause_target_keeps_known_cycle():
    now = datetime(2026, 12, 22, 10, 6)
    # 12-22 169: 59% 남음 · 12-26 06:10 다시 참 → 로그인만 했다고 날짜를 바꾸지 않음
    assert cp.agy_login_pause_target(None, {"left": 59, "resets": "2026-12-26T06:10"}, now) is None
    # 다 씀(0%)으로 읽혀 있으면 그 다시 차는 날로
    assert cp.agy_login_pause_target(None, {"left": 0, "resets": "2026-12-26T06:10"}, now) == datetime(2026, 12, 26, 6, 10)
    # 이미 다 씀 표시가 살아 있으면 그대로
    assert cp.agy_login_pause_target("2026-12-24T09:00", None, now) is None
    # 기록이 없거나 지난 기록이면 옛 짐작(7일)
    assert cp.agy_login_pause_target(None, None, now) == datetime(2026, 12, 29, 10, 6)
    assert cp.agy_login_pause_target(None, {"left": 59, "resets": "2026-12-20T06:10"}, now) == datetime(2026, 12, 29, 10, 6)
    assert cp.agy_login_pause_target(None, {"left": 59, "resets": "모름"}, now) == datetime(2026, 12, 29, 10, 6)


# ───── ISSUE-164 ─────
def test_check_hotkeys_format_and_duplicates():
    assert cp.check_hotkeys(dict(cp.DEFAULT_HOTKEYS)) == []
    assert cp.DEFAULT_HOTKEYS["close_paused"] == "Ctrl+Alt+W" and "close_paused" in cp.HOTKEY_IDS
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    assert cp.check_hotkeys({"report": "", "show": "Ctrl+Alt+T"}) == []          # 빈 값 = 끔
    bad = cp.check_hotkeys({"report": "Ctrl+Alt+한", "show": "Ctrl+Alt+T", "toggle": "ctrl+alt+t"})
    assert any("report" in p and "꼴" in p for p in bad)
    assert any("toggle" in p and "겹침" in p for p in bad)
    assert cp.check_hotkeys({"app_switch": "Hanja+RShift+`", "report": "Ctrl+Alt+Q"}) == []


def test_hotkey_labels_and_sheet_include_close_paused():
    assert side_bar.HOTKEY_LABELS["close_paused"] == "일 안 하는 창 골라 닫기"
    assert "Ctrl+Alt+W  일 안 하는 창 골라 닫기" in side_bar.hotkey_sheet_lines({"close_paused": "Ctrl+Alt+W"})


def _make_manager(tmp_path, monkeypatch):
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
    for t in (mgr.scan_timer, mgr.monitor_timer, mgr.config_timer, mgr.watch_timer, mgr.code_timer):
        t.stop()
    return mgr


def test_close_paused_hotkey_and_task_tab_button(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        popups, shown, closed = [], [], []
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_: popups.append(text))
        monkeypatch.setattr(mgr, "show_manager", lambda: shown.append(True))
        monkeypatch.setattr(mgr, "close_spare_windows", lambda *_: closed.append(True))

        monkeypatch.setattr(mgr, "front_target", lambda _k: True)
        mgr.windows = {}
        mgr.on_hotkey(cp.HOTKEY_IDS["close_paused"])
        assert popups and "없습니다" in popups[-1] and shown == [] and closed == []   # 없으면 매니저를 끌어오지 않음

        mgr.windows = {11: {"key": "Profile 1"}, 22: {"key": "Profile 2"}}
        monkeypatch.setattr(mgr, "spare_count", lambda *_: 2)
        mgr.on_hotkey(cp.HOTKEY_IDS["close_paused"])
        assert shown == [True] and closed == [True]

        # 작업 탭에도 같은 단추(미리보기 탭 단추와 함께 보이고 숨음)
        mgr.update_pause_summary(datetime.now())
        for btn in (mgr.pause_close_button, mgr.task_pause_close_button):
            assert not btn.isHidden()
            assert "일괄 닫기… (일 안 하는 창 2)" in btn.text() and "Ctrl+Alt+W" in btn.text()
        monkeypatch.setattr(mgr, "spare_count", lambda *_: 0)
        mgr.update_pause_summary(datetime.now())
        assert mgr.pause_close_button.isHidden() and mgr.task_pause_close_button.isHidden()
    finally:
        mgr.close()


def test_close_paused_hotkey_reaches_real_dialog_with_zero_windows(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from test_chrome_profiles_ui import _make_manager

    mgr = _make_manager(tmp_path, monkeypatch)
    shown = []
    monkeypatch.setattr(mgr, "show_manager", lambda: shown.append(True))
    def choose(dialog):
        assert isinstance(dialog, cp.close_dialog.CloseDialog)
        assert dialog.list.count() == 0
        shown.append("dialog")
        dialog.reject()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog, "exec", choose)
    try:
        mgr.windows = {}
        mgr._tidy_asks = [{"key": "editor.exe", "kind": "ask", "name": "편집기", "mb": 200,
                           "hours": 4, "why": "오래 씀"}]
        mgr.on_hotkey(cp.HOTKEY_IDS["close_paused"])
        deadline = time.monotonic() + 3
        while "dialog" not in shown and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(.01)
        assert shown == [True, "dialog"]
    finally:
        mgr.close()


def test_apply_hotkeys_saves_and_reregisters_or_refuses(qapp, tmp_path, monkeypatch):
    orig_register = cp.Manager.register_hotkeys
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        calls = []
        monkeypatch.setattr(mgr, "unregister_hotkeys", lambda: calls.append("un"))
        monkeypatch.setattr(mgr, "register_hotkeys", lambda: calls.append("reg"))
        assert mgr.apply_hotkeys({"close_paused": "Ctrl+Alt+X"}) == []
        assert mgr.cfg["hotkeys"]["close_paused"] == "Ctrl+Alt+X" and calls == ["un", "reg"]
        calls.clear()
        problems = mgr.apply_hotkeys({"close_paused": "Ctrl+Alt+Q"})   # 문제 신고와 겹침
        assert problems and calls == [] and mgr.cfg["hotkeys"]["close_paused"] == "Ctrl+Alt+X"
        assert mgr.apply_hotkeys({"close_paused": ""}) == [] and mgr.cfg["hotkeys"]["close_paused"] == ""
    finally:
        cp.Manager.register_hotkeys = orig_register
        mgr.close()


def test_tools_menu_has_hotkey_item(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        seen = []

        class FakeMenu(cp.QMenu):
            def exec(self_menu, *_):
                seen.extend(a.text() for a in self_menu.actions())

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        mgr.automation_menu()
        assert "⌨ 단축키 보기·바꾸기…" in seen
    finally:
        mgr.close()


# ───── ISSUE-144: 훅은 전용 스레드에서(화면 스레드가 멈춰도 Windows 가 떼지 않게) ─────
def test_keyboard_hook_runs_on_own_thread_and_stops(monkeypatch):
    import threading
    installed, removed = [], []
    monkeypatch.setattr(cp, "_install_keyboard_hook",
                        lambda proc: installed.append(threading.get_ident()) or 0xBEEF)
    monkeypatch.setattr(cp, "_uninstall_keyboard_hook", lambda h: removed.append((h, threading.get_ident())) or True)
    th = cp._KeyboardHookThread(lambda *a: 0)
    assert th.start_and_wait() == 0xBEEF
    assert installed and installed[0] != threading.get_ident()   # 화면(시험) 스레드가 아님
    assert th.is_alive()
    th.stop()
    assert not th.is_alive()
    assert removed == [(0xBEEF, installed[0])]   # 건 스레드가 뗌


def test_manager_app_switch_hook_uses_thread_and_signal(qapp, tmp_path, monkeypatch):
    orig_register = cp.Manager.register_hotkeys
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        procs = []
        monkeypatch.setattr(cp, "_install_keyboard_hook", lambda proc: procs.append(proc) or 9001)
        switched = []
        monkeypatch.setattr(mgr, "show_manager", lambda: switched.append(True))
        assert mgr._install_app_switch_hook(cp.app_switch_spec("Hanja+RShift+`")) is True
        assert mgr._app_switch_thread.is_alive() and mgr._hook_refresh_timer.isActive()
        mgr._hook_bridge.fired.emit()        # 훅 스레드에서 emit 하는 것과 같은 길
        qapp.processEvents()
        assert switched == [True]
        old = mgr._app_switch_thread
        mgr._refresh_app_switch_hook()       # 2분마다 새로 걸기
        assert not old.is_alive() and mgr._app_switch_thread is not old and len(procs) == 2
        mgr._uninstall_app_switch_hook()
        mgr._refresh_app_switch_hook()
        assert not mgr._hook_refresh_timer.isActive()
    finally:
        cp.Manager.register_hotkeys = orig_register
        mgr.close()


# ───── 20초마다 화면 굳음: 소진 문구(팝업 UIA 탐색)는 뒤 스레드에서 ─────
def test_on_texts_uses_scanner_pause_line_without_ui_search(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        hwnd = 777
        mgr.windows[hwnd] = {"key": "Profile 1", "folder": "Profile 1", "text_watch": [], "text_seen": set()}
        called, recorded = [], []
        monkeypatch.setattr(cp, "find_pause_line", lambda *a, **k: called.append(a) or None)
        monkeypatch.setattr(mgr, "record_pause", lambda key, line: recorded.append(line) or False)
        mgr.pause_box.setChecked(True)
        mgr.reply_box.setChecked(False)
        soon = datetime.now() + cp.timedelta(hours=2)   # 고정 시각이면 그 시각 뒤엔 '지난 배너'로 무시돼 시험이 시간 따라 깨짐
        ampm = "오전" if soon.hour < 12 else "오후"
        line = f"{ampm} {(soon.hour % 12) or 12}:00까지 무료 메시지를 모두 사용했습니다."
        mgr.on_texts({hwnd: {"text": "본문\n" + line, "chat": None, "url": "", "pause_line": line}})
        assert called == [] and recorded == [line]          # 화면 스레드에서 다시 찾지 않음
        mgr.on_texts({hwnd: {"text": "본문", "chat": None, "url": ""}})   # 값이 없으면(손으로 읽기) 옛 길
        assert len(called) == 1
    finally:
        mgr.close()


def test_remember_claude_uses_scanned_url_without_uia(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        hwnd = 778
        mgr.windows[hwnd] = {"key": "Profile 1", "folder": "Profile 1", "text_watch": [], "text_seen": set()}
        uia = []
        monkeypatch.setattr(cp, "page_url", lambda h: uia.append(h) or "")
        monkeypatch.setattr(cp, "win_title", lambda h: "투자 - Claude - Chrome")
        monkeypatch.setattr(mgr, "save", lambda *a: None)
        mgr._scan_urls_now = {hwnd: "https://claude.ai/project/0123abcd-0000-0000-0000-000000000000"}
        mgr.remember_claude(hwnd)
        assert uia == []                                  # 20초 읽기 처리 중 — 뒤 스레드가 읽은 주소를 씀
        mgr._scan_urls_now = {}
        mgr.remember_claude(hwnd)                         # 그 밖(이동 직후 등)은 옛 길
        assert uia == [hwnd]
        # on_texts 를 거치면 그 처리 동안만 주소를 쥐고, 끝나면 비움
        mgr.reply_box.setChecked(True)
        chat = {"messages": [{"who": "Claude", "text": "끝났습니다."}], "streaming": False}
        uia.clear()
        mgr.on_texts({hwnd: {"text": "끝났습니다.", "chat": chat, "url": "https://claude.ai/chat/abc", "pause_line": None}})
        assert uia == [] and mgr._scan_urls_now == {}
    finally:
        mgr.close()


def test_on_texts_coalesces_saves_into_one(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        writes = []
        monkeypatch.setattr(mgr, "write_config", lambda data: writes.append(1))
        monkeypatch.setattr(mgr, "_on_texts", lambda res: [mgr.save() for _ in range(4)])
        mgr.on_texts({})
        assert writes == [1]                        # 창마다 네 번 저장하려 해도 끝에서 한 번
        assert mgr._defer_save is False
        monkeypatch.setattr(mgr, "_on_texts", lambda res: None)
        mgr.on_texts({})
        assert writes == [1]                        # 저장할 게 없으면 안 씀
        mgr.save()
        assert writes == [1, 1]                     # 처리 밖에서는 바로 저장

        def boom(res):
            mgr.save()
            raise RuntimeError("x")
        monkeypatch.setattr(mgr, "_on_texts", boom)
        with pytest.raises(RuntimeError):
            mgr.on_texts({})
        assert writes == [1, 1, 1] and mgr._defer_save is False   # 도중에 오류가 나도 저장·해제
    finally:
        mgr.close()


def test_scanner_finds_pause_line_in_background_thread():
    src = open(cp.__file__, encoding="utf-8").read()
    scan = src[src.index("class TextScanner"):src.index("def fmt_hm(")]
    assert "pause_line = find_pause_line(text, hwnd" in scan and '"pause_line": pause_line' in scan


# ───── 173 덧: 띠 줄 오른쪽 클릭 위로/아래로 ─────
def test_sidebar_card_move_targets_and_menu_move(qapp, tmp_path, monkeypatch):
    ini = str(tmp_path / "sidebar.ini")
    monkeypatch.setattr(side_bar, "QSettings", lambda *_: QSettings(ini, QSettings.Format.IniFormat))

    class FakeManager:
        def __init__(self):
            self.moves = []
            self._state = {"groups": [
                {"name": "홈페이지", "cards": [{"key": "P1", "name": "163", "kind": "idle"},
                                          {"key": "P2", "name": "164", "kind": "run"},
                                          {"key": "P3", "name": "165", "kind": "done"}]},
                {"name": "투자", "cards": [{"key": "P4", "name": "182", "kind": "idle"}]},
            ], "todo": []}

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass

        def move_profile_order(self, key, target_key, where):
            self.moves.append((key, target_key, where))
            cards = self._state["groups"][0]["cards"]
            moved = next(c for c in cards if c["key"] == key)
            cards.remove(moved)
            idx = next(i for i, c in enumerate(cards) if c["key"] == target_key)
            cards.insert(idx if where == "before" else idx + 1, moved)
            return True

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()

        def rows():
            return {w.card_key: w for w in bar._card_row_widgets()}

        t = bar.card_move_targets(rows()["P2"])
        assert t == {"up": ("P1", "before"), "down": ("P3", "after"), "top": ("P1", "before"), "bottom": ("P3", "after")}
        t = bar.card_move_targets(rows()["P1"])
        assert t["up"] is None and t["top"] is None and t["bottom"] == ("P3", "after")
        assert bar.card_move_targets(rows()["P4"]) == {"up": None, "down": None, "top": None, "bottom": None}   # 그룹에 혼자

        assert bar.move_card(rows()["P3"], "top") is True
        assert [w.card_key for w in bar._card_row_widgets()][:3] == ["P3", "P1", "P2"]   # 다시 그림
        assert rows()["P1"].contextMenuPolicy() == side_bar.Qt.ContextMenuPolicy.CustomContextMenu

        # 메뉴: 항목·흐림, 누르면 그 대상으로(메뉴가 떠 있는 사이 줄이 다시 그려져도 키로 옮김)
        seen = {}

        class FakeMenu(side_bar.QMenu):
            def exec(self_menu, *_):
                seen.update({a.text(): a.isEnabled() for a in self_menu.actions() if a.text()})
                bar.refresh()                    # 메뉴 중 3초 갱신
                next(a for a in self_menu.actions() if a.text() == "▼ 아래로").trigger()

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)
        rows()["P3"].customContextMenuRequested.emit(side_bar.QPoint(1, 1))
        qapp.processEvents()
        assert seen["▲ 위로"] is False and seen["▼ 아래로"] is True
        assert "줄을 끌어서 놓아도 옮겨집니다" in seen
        assert mgr.moves[-1] == ("P3", "P1", "after")
    finally:
        bar.close()


# ───── ISSUE-184: 답 카드 단축키(answer = Ctrl+Alt+A) ─────
def test_answer_hotkey_no_conflict(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    assert cp.DEFAULT_HOTKEYS["answer"] == "Ctrl+Alt+A"
    assert "answer" in cp.HOTKEY_IDS
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    assert cp.check_hotkeys(dict(cp.DEFAULT_HOTKEYS)) == []
    assert cp.parse_hotkey(cp.DEFAULT_HOTKEYS["answer"]) == (0x4003, ord("A"))

    assert side_bar.HOTKEY_LABELS["answer"] == "맨 위 물음 답 카드 열기"
    assert any(
        "Ctrl+Alt+A" in line and "답 카드" in line
        for line in side_bar.hotkey_sheet_lines(cp.DEFAULT_HOTKEYS)
    )
    readme = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
    assert "Ctrl + Alt + A" in readme and "`answer`" in readme

    # on_hotkey(answer) 가 맨 위 물음을 열고, 물음이 없으면 '답할 것 없음' 1초 안내
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        opened = []
        monkeypatch.setattr(mgr, "open_answer_card", lambda url=None: opened.append(url))
        mgr.on_hotkey(cp.HOTKEY_IDS["answer"])
        assert opened == [None]
    finally:
        mgr.close()

    # 실제로 open_answer_card() 호출 시 물음이 없으면 '답할 것 없음' 1초 타이머
    mgr2 = _make_manager(tmp_path, monkeypatch)
    try:
        mgr2._state_empty = {"groups": [], "todo": []}
        monkeypatch.setattr(mgr2, "_read_answer_state", lambda: mgr2._state_empty)
        mgr2.on_hotkey(cp.HOTKEY_IDS["answer"])
        qapp.processEvents()
        assert mgr2.answer_card is not None and mgr2.answer_card.isVisible()
        assert mgr2.answer_card.empty_label.text() == "답할 것 없음"
        assert mgr2.answer_card._close_timer.interval() == 1000
    finally:
        mgr2.close()


# ───── ISSUE-185: 일 주기 카드 단축키(assign = Ctrl+Alt+N) ─────
def test_assign_hotkey_no_conflict(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    assert cp.DEFAULT_HOTKEYS["assign"] == "Ctrl+Alt+N"
    assert "assign" in cp.HOTKEY_IDS
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    assert cp.check_hotkeys(dict(cp.DEFAULT_HOTKEYS)) == []
    assert cp.parse_hotkey(cp.DEFAULT_HOTKEYS["assign"]) == (0x4003, ord("N"))

    assert side_bar.HOTKEY_LABELS["assign"] == "한 줄로 일 주기 카드 열기"
    assert any(
        "Ctrl+Alt+N" in line and "일 주기 카드" in line
        for line in side_bar.hotkey_sheet_lines(cp.DEFAULT_HOTKEYS)
    )
    readme = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
    assert "Ctrl + Alt + N" in readme and "`assign`" in readme

    # on_hotkey(assign) 가 open_assign_card() 를 불러 일 주기 모양으로 연다
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        opened = []
        monkeypatch.setattr(mgr, "open_assign_card", lambda prefill="": opened.append(prefill))
        mgr.on_hotkey(cp.HOTKEY_IDS["assign"])
        assert opened == [""]
    finally:
        mgr.close()

    mgr2 = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr2, "assign_context", lambda: {
            "groups": ["홈페이지"],
            "accounts": [],
            "chats": [],
            "last_group": "홈페이지",
            "now": 0.0,
        })
        mgr2.on_hotkey(cp.HOTKEY_IDS["assign"])
        qapp.processEvents()
        assert mgr2.answer_card is not None and mgr2.answer_card.isVisible()
        assert mgr2.answer_card._mode == "assign"
        assert mgr2.answer_card._on_assign is not None
        assert mgr2.answer_card._on_assign_context is not None
    finally:
        mgr2.close()
