from datetime import datetime, timedelta
from contextlib import nullcontext
import copy
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QEvent, QPoint, QPointF, QThread, Qt, QSettings
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QListWidgetItem, QMenu, QMessageBox

import chrome_profiles as cp


def test_claude_tab_cleanup_preserves_claude_tabs():
    tabs = [
        {"name": "Google", "selected": False},
        {"name": "프로젝트 - Claude", "selected": True},
        {"name": "Claude - 작업", "selected": False},
        {"name": "YouTube", "selected": False},
    ]
    assert [tab["name"] for tab in cp.tabs_to_close(tabs, "non_claude")] == ["Google", "YouTube"]
    assert cp.tabs_to_close([{"name": "Google", "selected": True}], "non_claude") == []


def test_active_claude_tab_requires_single_selected_claude_tab():
    tabs = [
        {"name": "Google", "selected": False},
        {"name": "Claude - 대화", "selected": True},
    ]
    assert cp.active_claude_tab(tabs) == (1, tabs[1])
    assert cp.active_claude_tab([{**tabs[0], "selected": True}, tabs[1]]) is None
    assert cp.active_claude_tab([{"name": "Google", "selected": True}]) is None


def test_profile_service_and_tab_preferences_persist_by_account(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.set_service_unavailable(["Profile 1"], "codex", True)
        mgr.set_service_unavailable(["Profile 1"], "antigravity", True)
        mgr.set_keep_all_tabs(["Profile 1"], True)

        item = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == "Profile 1")
        assert item.text(3) == "×"
        assert item.text(4) == "×"
        assert "사용 불가" in item.toolTip(3)
        assert mgr.keep_all_tabs("Profile 1")
        saved = mgr.cfg_to_file()["profile_options"]["acct:a@example.com"]
        assert saved == {"unavailable_services": ["antigravity", "codex"], "keep_all_tabs": True}

        mgr.set_service_unavailable(["Profile 1"], "codex", False)
        assert item.text(3) == ""
        assert item.text(4) == "×"
    finally:
        mgr.close()


def test_code_check_runs_in_worker_and_returns_to_ui_thread(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    main_thread = QThread.currentThread()
    seen = []
    calls = 0

    def changed_since(_stamps):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("temporary git failure")
        time.sleep(0.04)
        return []

    monkeypatch.setattr(cp.code_update, "changed_since", changed_since)
    monkeypatch.setattr(mgr, "_apply_code_update", lambda changed: seen.append((changed, QThread.currentThread())))
    try:
        start = time.perf_counter()
        mgr.check_code_update()
        assert (time.perf_counter() - start) < 0.04

        deadline = time.monotonic() + 2
        while mgr._code_check_running and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.005)
        qapp.processEvents()
        assert not mgr._code_check_running

        mgr.check_code_update()  # 첫 예외 뒤 다음 분의 조회도 시작할 수 있어야 함
        deadline = time.monotonic() + 2
        while mgr._code_check_running and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.005)
        qapp.processEvents()
        assert not mgr._code_check_running
        assert calls == 2
        assert len(seen) == 1 and seen[0][0] == []
        assert seen[0][1] == main_thread
    finally:
        mgr.close()


def test_scan_done_saves_changed_chat_urls_once_per_batch(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    saves = []
    monkeypatch.setattr(mgr, "save", lambda: saves.append(dict(mgr.cfg["last_chat_urls"])))
    monkeypatch.setattr(mgr, "note_chat_items", lambda *_a, **_kw: None)
    monkeypatch.setattr(cp, "extract_chat_url", lambda url: url)
    mgr.windows = {
        811: {"key": "Profile 1", "folder": None, "text_watch": [], "text_seen": set()},
        812: {"key": "Profile 2", "folder": None, "text_watch": [], "text_seen": set()},
    }
    mgr.cfg["last_chat_urls"] = {}
    try:
        mgr.on_texts({811: {"url": "chat-1", "text": None}, 812: {"url": "chat-2", "text": None}})
        assert mgr.cfg["last_chat_urls"] == {"acct:a@example.com": "chat-1", "acct:b@example.com": "chat-2"}
        assert len(saves) == 1
    finally:
        mgr.close()


def test_monitor_window_titles_are_read_off_ui_and_cached(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    main_thread = QThread.currentThread()
    worker_threads = []
    mgr.windows = {811: {}}
    monkeypatch.setattr(cp, "win_title", lambda hwnd: worker_threads.append(QThread.currentThread()) or f"title-{hwnd}")
    try:
        mgr._request_window_titles()
        deadline = time.monotonic() + 2
        while mgr._window_title_refreshing and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.005)
        qapp.processEvents()
        assert not mgr._window_title_refreshing
        assert mgr._window_title_cache == {811: "title-811"}
        assert len(worker_threads) == 1 and worker_threads[0] != main_thread
        # 동일 결과는 캐시된 값을 다시 바꾸거나 UI 갱신을 요구하지 않는다.
        prior_cache = mgr._window_title_cache
        mgr._window_titles_finished((True, {811: "title-811"}, None, 1.0))
        assert mgr._window_title_cache is prior_cache
    finally:
        mgr.close()


def test_tab_cleanup_skips_foreground_and_keep_all_tabs(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            811: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        seen = []
        monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: True)
        monkeypatch.setattr(cp, "browser_tabs", lambda hwnd: seen.append(hwnd) or [])
        notices = []
        monkeypatch.setattr(QMessageBox, "information", lambda *_a, **_kw: notices.append(True))
        mgr.close_tabs_bulk("non_claude")
        assert seen == []
        assert notices

        notices.clear()
        monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
        mgr.set_keep_all_tabs(["Profile 1"], True)
        mgr.close_tabs_bulk("non_claude")
        assert seen == []
        assert notices
    finally:
        mgr.close()


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


@pytest.fixture(autouse=True)
def keep_diagnostic_logs_in_test_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(cp.diag_log, "log_path", lambda: tmp_path / "diagnostics" / "events.jsonl")
    monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)   # 실제 데이터 폴더 automation.log 에 안 씀


def _make_manager(tmp_path, monkeypatch, with_unlinked=False, profiles=None, links_file="profile_links.json"):
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / links_file)
    monkeypatch.setattr(cp.usage_pause, "store_path", lambda: tmp_path / "pauses.json")
    browser = cp.BROWSERS[0]
    edge = cp.BROWSERS[1]
    monkeypatch.setattr(cp, "load_profiles", (lambda: copy.deepcopy(profiles(browser, edge))) if profiles else lambda: {
        "Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
        "Profile 2": {"name": "계정2", "folder": "Profile 2", "browser": browser, "sid": "acct:b@example.com"},
        "Profile 3": {"name": "계정3", "folder": "Profile 3", "browser": browser, "sid": "acct:c@example.com"},
        **({"edge:Profile 9": {"name": "Edge · 로그인 안 함", "folder": "Profile 9", "browser": edge,
                               "sid": "edge:Profile 9"}} if with_unlinked else {}),
    })
    monkeypatch.setattr(cp, "chrome_windows", lambda: [])
    monkeypatch.setattr(cp, "browser_render_status", lambda: {})
    monkeypatch.setattr(cp.Manager, "register_hotkeys", lambda self: None)
    monkeypatch.setattr(cp.RepoStatusReader, "start", lambda self: None)   # 시험마다 work_status.py 를 띄우지 않게(12-12: 148개 뜸)
    monkeypatch.setattr(cp.Manager, "start_scan", lambda self: None)
    mgr = cp.Manager()
    mgr.scan_timer.stop()
    mgr.monitor_timer.stop()
    mgr.config_timer.stop()
    mgr.watch_timer.stop()
    mgr.code_timer.stop()
    return mgr


def test_unreadable_profile_links_do_not_get_overwritten_after_manager_starts(qapp, tmp_path, monkeypatch):
    link_file = tmp_path / "profile_links.json"
    link_file.write_text('{"keep": "keep@example.com"}', encoding="utf-8")
    original_read = cp.config_merge.shared_json.read
    calls = 0

    def fail_first(path, *args, **kwargs):
        nonlocal calls
        if Path(path) == link_file and calls == 0:
            calls += 1
            raise OSError("temporary lock")
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(cp.config_merge.shared_json, "read", fail_first)
    mgr = _make_manager(tmp_path, monkeypatch, with_unlinked=True)
    try:
        assert mgr._profile_links_load_failed
        mgr.relink_profile("edge:Profile 9", "new@example.com")
        saved = json.loads(link_file.read_text(encoding="utf-8"))
        assert saved["keep"] == "keep@example.com"
        assert saved["edge:Profile 9"] == "new@example.com"
    finally:
        mgr.close()


def test_unlink_after_unreadable_profile_links_keeps_other_disk_links(qapp, tmp_path, monkeypatch):
    link_file = tmp_path / "profile_links.json"
    link_file.write_text('{"Profile 1": "old@example.com", "Profile 2": "keep@example.com"}', encoding="utf-8")
    original_read = cp.config_merge.shared_json.read

    failed = False

    def fail_initial_load(path, *args, **kwargs):
        nonlocal failed
        if Path(path) == link_file and not failed:
            failed = True
            raise OSError("temporary lock")
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(cp.config_merge.shared_json, "read", fail_initial_load)
    mgr = _make_manager(tmp_path, monkeypatch, with_unlinked=True)
    try:
        assert mgr._profile_links_load_failed
        info = mgr.profile_info["Profile 1"]
        info["own_sid"] = "Profile 1"
        info["sid"] = "acct:old@example.com"
        mgr.key_of_sid[info["sid"]] = "Profile 1"
        mgr.relink_profile("Profile 1", None)
        assert json.loads(link_file.read_text(encoding="utf-8")) == {"Profile 2": "keep@example.com"}
    finally:
        mgr.close()


def test_successful_pause_reload_clears_failed_flag_and_allows_save(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.pause_path.write_text('{"old": {"resume": "2027-01-03T12:00"}}', encoding="utf-8")
        cp.usage_pause.LOAD_FAILED = True
        mgr.reload_pauses(force=True)
        assert cp.usage_pause.LOAD_FAILED is False
        assert mgr.save_pauses() is True
        assert "old" in json.loads(mgr.pause_path.read_text(encoding="utf-8"))
    finally:
        mgr.close()


def test_record_pause_none_still_reloads_and_repairs(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(cp.usage_pause, "record", lambda *a: None)
    monkeypatch.setattr(mgr, "reload_pauses", lambda force=False: calls.append(("reload", force)))
    mgr._pause_repair_pending = True
    monkeypatch.setattr(mgr, "save_pauses", lambda: calls.append(("save", True)))
    try:
        assert mgr.record_pause("Profile 1", "no time") is None
        assert calls == [("reload", True), ("save", True)]
    finally:
        mgr.close()


def _wait_code_check(qapp, mgr):
    deadline = time.monotonic() + 2
    while mgr._code_check_running and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert not mgr._code_check_running


def _wait_restart_check(qapp, mgr):
    deadline = time.monotonic() + 3
    while getattr(mgr, "_restart_check_job", None) is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert getattr(mgr, "_restart_check_job", None) is None


def test_write_json_atomic_creates_missing_shared_parent(tmp_path):
    path = tmp_path / "OneDrive" / "95. 개인" / "my-skills-data" / "util-chrome-profiles" / "config.json"

    cp.write_json_atomic(path, {"groups": [], "quota_pauses": {"codex": {}, "antigravity": {}}})

    assert path.is_file()
    assert cp.json.loads(path.read_text(encoding="utf-8"))["groups"] == []
    assert not path.with_suffix(".json.tmp").exists()


def test_goto_dialog_default_url(qapp):
    dlg_empty = cp.GotoDialog(None, "전체", [], "tab", True, True)
    assert dlg_empty.url.currentText() == cp.DEFAULT_GOTO_URL
    assert dlg_empty.url.findText(cp.DEFAULT_GOTO_URL) >= 0

    dlg_recent = cp.GotoDialog(None, "전체", ["https://naver.com"], "tab", True, True)
    assert dlg_recent.url.currentText() == "https://naver.com"
    assert dlg_recent.url.findText(cp.DEFAULT_GOTO_URL) >= 0


def test_pause_close_button_and_action(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            101: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            102: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            103: {"key": "Profile 3", "folder": "Profile 3", "browser": "chrome", "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        now_dt = datetime.now()
        future = (now_dt + timedelta(hours=1)).isoformat(timespec="minutes")
        past = (now_dt - timedelta(minutes=10)).isoformat(timespec="minutes")
        mgr.pauses = {
            "acct:a@example.com": {"resume": future, "line": "일시 중지"},
            "acct:b@example.com": {"resume": future, "line": "일시 중지"},
            "acct:c@example.com": {"resume": past, "line": "지난 시각"},
        }
        monkeypatch.setattr(mgr, "front_target", lambda _k: True)
        mgr.update_pause_summary(now_dt)
        assert not mgr.pause_close_button.isHidden()
        assert "일괄 닫기… (일 안 하는 창 2)" in mgr.pause_close_button.text()
        assert mgr.paused_windows(now_dt) == [101, 102]

        closed = []
        monkeypatch.setattr(cp, "close_window", lambda hwnd: closed.append(hwnd))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        mgr.close_paused_windows()
        assert closed == [101, 102]

        mgr.pauses = {}
        mgr.update_pause_summary(now_dt)
        assert mgr.pause_close_button.isHidden()
    finally:
        mgr.close()


def test_tree_menu_multi_select_close(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            201: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            202: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        items = mgr.profile_items()
        assert len(items) >= 2
        items[0].setSelected(True)
        items[1].setSelected(True)

        captured_actions = []
        closed = []
        monkeypatch.setattr(cp, "close_window", lambda hwnd: closed.append(hwnd))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    captured_actions.append(act.text())
                    if "고른 프로필 창 닫기" in act.text():
                        act.trigger()
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        rect = mgr.tree.visualItemRect(items[0])
        mgr.tree_menu(rect.center())

        assert any("고른 프로필 2개 열기" in t for t in captured_actions)
        assert any("고른 프로필 창 닫기 (2개)" in t for t in captured_actions)
        assert sorted(closed) == [201, 202]
    finally:
        mgr.close()


def test_close_menu_includes_paused_option(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            301: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            302: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        future = (datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {"acct:a@example.com": {"resume": future, "line": "일시 중지"}}

        captured = []
        closed = []
        monkeypatch.setattr(cp, "close_window", lambda hwnd: closed.append(hwnd))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    captured.append((act.text(), act.isEnabled()))
                    if "일시 중지된 창만 닫기" in act.text():
                        act.trigger()
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        mgr.close_menu()

        assert any("모든 프로필 창 닫기 (2개)" in t and en for t, en in captured)
        assert any("일시 중지된 창만 닫기 (1개)" in t and en for t, en in captured)
        assert closed == [301]
    finally:
        mgr.close()


def test_prioritize_claude_hwnds_and_bg_tab(qapp, tmp_path, monkeypatch):
    titles = {10: "Google - Chrome", 20: "Claude - Chrome", 30: "YouTube - Chrome"}
    assert cp.prioritize_claude_hwnds([10, 20, 30], title_fn=titles.get) == [20, 10, 30]

    monkeypatch.setattr(cp, "browser_tabs", lambda hwnd: [
        {"name": "Google", "selected": True, "close": None},
        {"name": "Claude - 프로젝트", "selected": False, "close": None},
    ])
    assert cp.find_claude_tab(10) == "Claude - 프로젝트"

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            10: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                 "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        mgr.on_texts({10: {"text": "", "chat": None, "clicked": None, "claude_tab": "Claude - 프로젝트"}})
        assert mgr.windows[10]["claude_tab"] == "Claude - 프로젝트"
        item = mgr.profile_items()[0]
        monkeypatch.setattr(cp, "win_title", lambda h: "Google - Chrome")
        state, tip = mgr.column_state(item, "Profile 1")
        assert state == "💬 클로드(탭)"
        assert "백그라운드 클로드 탭: Claude - 프로젝트" in tip

        # 제목은 Claude 인데 아직 본문을 못 읽었거나 메시지 없음이어도 빈칸 대신 '💬 클로드' 표시
        monkeypatch.setattr(cp, "win_title", lambda h: "Claude - Chrome")
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        mgr.windows[10]["claude_tab"] = None
        state2, _ = mgr.column_state(item, "Profile 1")
        assert state2 == "💬 클로드"

        mgr.update_reply(10, {"messages": [], "streaming": False})
        assert mgr.column_state(item, "Profile 1")[0] == "💬 클로드"
    finally:
        mgr.close()


def test_quota_pause_calc_and_tree_columns(qapp, tmp_path, monkeypatch):
    jan31 = datetime(2026, 1, 31, 10, 30)
    assert cp.calc_quota_resume("codex", jan31) == datetime(2026, 2, 28, 10, 30)
    assert cp.calc_quota_resume("antigravity", datetime(2026, 11, 29, 14, 0)) == datetime(2026, 12, 6, 14, 0)
    assert cp.quota_pause_text("2026-01-01T00:00", datetime(2026, 1, 2, 0, 0)) is None

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        headers = [mgr.tree.headerItem().text(i) for i in range(mgr.tree.columnCount())]
        assert headers == ["그룹 / 프로필", "창", "작업자 · 작업 · 상태", "코덱스", "안티그래비티"]
        assert mgr.tree.header().visualIndex(cp.WORKER_COL) == 2
        assert cp.WORKER_COL == cp.WORK_COL == 2

        items = mgr.profile_items()
        assert len(items) >= 2
        p1, p2 = items[0], items[1]

        # Alt+클릭으로 코덱스 / 안티그래비티 토글
        monkeypatch.setattr(QApplication, "keyboardModifiers", staticmethod(lambda: Qt.KeyboardModifier.AltModifier))
        mgr.on_tree_click(p1, 3)
        mgr.on_tree_click(p1, 4)
        assert p1.text(3).startswith("⏸ ")
        assert not p1.icon(4).isNull() and p1.text(4)[:2].isdigit()
        assert "갱신 예정" in p1.toolTip(3)

        # 다시 Alt+클릭하면 해제
        mgr.on_tree_click(p1, 3)
        assert p1.text(3) == ""

        # 코덱스/안티그래비티 칸을 더블클릭해도 표시 토글이 아니라 프로필 창 열기 실행
        opened = []
        monkeypatch.setattr(mgr, "open_profiles", lambda ks, **kw: opened.append(list(ks)))
        mgr.on_double_click(p1, 3)
        assert opened == [[p1.data(0, cp.ROLE)]]
        assert p1.text(3) == ""

        # Alt+클릭으로 다중 선택 일괄 토글
        p1.setSelected(True)
        p2.setSelected(True)
        mgr.on_tree_click(p1, 3)
        assert p1.text(3).startswith("⏸ ")
        assert p2.text(3).startswith("⏸ ")

        # 만료된 시각은 자동 제거
        mgr.cfg["quota_pauses"]["codex"]["Profile 1"] = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="minutes")
        mgr.refresh_work(0.0)
        assert p1.text(3) == ""
        assert p2.text(3).startswith("⏸ ")
    finally:
        mgr.close()


def test_manager_task_tabs_render_order_and_todo_buckets(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        cards = [
            {"key": "Profile 1", "hwnd": 0, "name": "Profile 1", "worker": "소연", "kind": "idle", "work": {"doing": "T140 기능 작업"}},
            {"key": "Profile 2", "hwnd": 0, "name": "Profile 2", "worker": "지민", "kind": "ask", "kind_note": "답 필요", "work": {"doing": "T129 화면 개편"}},
            {"key": "Profile 3", "hwnd": 0, "name": "Profile 3", "worker": "민수", "kind": "run", "commands": ["python"], "work": {"doing": "T130 제목"}},
        ]
        monkeypatch.setattr(mgr, "dashboard_state", lambda: {
            "groups": [{"name": "수업", "cards": cards}], "todo": [], "todos": [],
        })
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()
        group = mgr.task_tree.topLevelItem(0)
        assert group.text(0).startswith("수업")
        assert "T129" in group.child(0).text(0)
        assert "T130" in group.child(1).text(0)
        assert "T140" in group.child(2).text(0)
        todo_titles = [mgr.todo_tree.topLevelItem(i).text(0) for i in range(mgr.todo_tree.topLevelItemCount())]
        assert todo_titles == ["내가 할 일", "⏸ 멈춤", "❓ 내 답 필요", "✅ 끝남"]
        activated = []
        monkeypatch.setattr(mgr, "side_bar_activate", lambda row: activated.append(row))
        mgr.on_task_tree_click(group.child(0), 0)
        assert activated == [{"key": "Profile 2", "hwnd": 0}]
        mgr.right_tabs.setCurrentIndex(2)
        assert not mgr.task_view_timer.isActive()
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_task_tab_shows_history_done_idle_sections_and_assign_menu(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        state = {
            "groups": [
                {
                    "name": "홈페이지",
                    "cards": [
                        {"key": "Profile 1", "hwnd": 101, "name": "163", "worker": "163", "kind": "ask", "work": {"doing": "T129 질문"}},
                        {"key": "Profile 2", "hwnd": 0, "name": "181", "worker": "", "kind": "idle", "work": {"doing": ""}},
                    ],
                },
                {
                    "name": "미분류",
                    "cards": [
                        {"key": "Profile 3", "hwnd": 0, "name": "182", "worker": "", "kind": "idle", "work": {"doing": ""}},
                    ],
                },
            ],
            "todo": [],
            "todos": [],
            "task_history": [
                {
                    "group": "홈페이지",
                    "older_done": 4,
                    "rows": [
                        {"id": "T129", "title": "질문 일", "status": "선생님", "status_head": "선생님", "done": False, "worker": "163", "locked_by": []},
                        {"id": "T135", "title": "안 잡은 일", "status": "열림", "status_head": "열림", "done": False, "worker": "", "locked_by": []},
                        {"id": "T120", "title": "끝난 일", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-18",
                         "merge": {"merger": "176", "at": datetime.now().isoformat(timespec="minutes")}, "worker": "163", "locked_by": []},
                    ],
                },
            ],
        }
        monkeypatch.setattr(mgr, "dashboard_state", lambda: state)
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()

        home = mgr.task_tree.topLevelItem(0)
        assert home.text(0) == "홈페이지  ❓1 ❗1 · ✅1 💤1"
        children = [home.child(i) for i in range(home.childCount())]
        assert [c.text(0).split(" · ")[0] for c in children[:2]] == ["T129", "T135"]
        assert "❗ 안 잡음" in children[1].text(0)
        done_node, idle_node = children[2], children[3]
        assert done_node.text(0) == "✅ 끝남 1개"
        assert not done_node.isExpanded()
        assert done_node.childCount() == 2 and "더 지난 4개" in done_node.child(1).text(0)
        assert idle_node.text(0) == "💤 일 없는 계정 1개 — 181"
        assert not idle_node.isExpanded()
        assert idle_node.child(0).text(0) == "181"

        # 일 없는 계정 클릭 → 기존 클릭 동작으로 그 프로필 열기
        activated = []
        monkeypatch.setattr(mgr, "side_bar_activate", lambda row: activated.append(row))
        mgr.on_task_tree_click(idle_node.child(0), 0)
        assert activated == [{"key": "Profile 2", "hwnd": 0}]

        # 미분류 그룹은 '💤 일 없는 계정 n개' 한 줄만
        unassigned_grp = mgr.task_tree.topLevelItem(1)
        assert unassigned_grp.text(0) == "미분류  💤1"
        assert unassigned_grp.childCount() == 1 and unassigned_grp.child(0).text(0) == "💤 일 없는 계정 1개 — 182"

        # 펼침 상태가 새 개수로 다시 그려도 유지됨
        idle_node.setExpanded(True)
        state["groups"][0]["cards"].append(
            {"key": "Profile 4", "hwnd": 0, "name": "183", "worker": "", "kind": "idle", "work": {"doing": ""}}
        )
        mgr.refresh_task_tabs()
        home2 = mgr.task_tree.topLevelItem(0)
        idle_node2 = home2.child(home2.childCount() - 1)
        assert idle_node2.text(0) == "💤 일 없는 계정 2개 — 181·183" and idle_node2.isExpanded()

        # ❗ 안 잡음 줄 우클릭 → '맡기기…' → assign_item 호출
        t135_item = home2.child(1)
        assigned = []
        monkeypatch.setattr(mgr, "assign_item", lambda g, k, fallback_item=None: assigned.append((g, k, fallback_item)))

        class FakeMenu(QMenu):
            def exec(self, *_a, **_kw):
                for act in self.actions():
                    if "맡기기" in act.text():
                        act.trigger()
                        return act
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(t135_item).center())
        assert assigned == [("홈페이지", "T135", {"key": "T135", "aliases": ["안 잡은 일"]})]
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_task_tab_sections_signature_skip_and_wheel_guard(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        state = {
            "groups": [
                {
                    "name": "홈페이지",
                    "cards": [
                        {"key": "Profile 1", "hwnd": 101, "name": "164", "worker": "164",
                         "kind": "review", "work": {"doing": "T90 검토"}},
                    ],
                },
                {"name": "옵시디언", "cards": []},
            ],
            "todo": [],
            "todos": [],
            "task_history": [
                {
                    "group": "홈페이지",
                    "older_done": 5,
                    "rows": [
                        {"id": "T90", "title": "검토 일", "status": "진행", "status_head": "진행", "done": False, "worker": "164", "locked_by": []},
                        {"id": "T91", "title": "대기 일", "status": "대기", "status_head": "대기", "done": False, "worker": "", "locked_by": []},
                        {"id": "T10", "title": "선생님1", "status": "선생님", "status_head": "선생님", "done": False, "worker": "", "locked_by": []},
                        {"id": "T11", "title": "선생님2", "status": "선생님", "status_head": "선생님", "done": False, "worker": "", "locked_by": []},
                        {"id": "T12", "title": "합침확인1", "status": "선생님 — MR !91 합침 확인", "status_head": "선생님", "done": False, "worker": "", "locked_by": []},
                        {"id": "T20", "title": "제안1", "status": "제안", "status_head": "제안", "done": False, "worker": "", "locked_by": []},
                        {"id": "T30", "title": "보류1", "status": "보류", "status_head": "보류", "done": False, "worker": "", "locked_by": []},
                        {"id": "T40", "title": "완료1", "status": "완료", "status_head": "완료", "done": True,
                         "done_at": "2026-12-18", "merge": {"merger": "176", "at": datetime.now().isoformat(timespec="minutes")}, "worker": "164", "locked_by": []},
                    ],
                },
                {
                    "group": "옵시디언",
                    "older_done": 0,
                    "rows": [
                        {"id": "T1", "title": "열린 일", "status": "열림", "status_head": "열림", "done": False, "worker": "", "locked_by": []},
                    ],
                },
            ],
        }
        monkeypatch.setattr(mgr, "dashboard_state", lambda: state)
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()

        home = mgr.task_tree.topLevelItem(0)
        assert home.text(0) == "홈페이지  🔍1 ❗1 · 🧪1 👀2 💡1 ⏸1 ✅1"
        child_texts = [home.child(i).text(0) for i in range(home.childCount())]
        assert child_texts[2:] == ["🧪 합침·실제 확인만 1개", "👀 선생님 결정·처리 2개", "💡 제안 1개", "⏸ 보류 1개", "✅ 끝남 1개"]
        assert all(not home.child(i).isExpanded() for i in range(2, 7))

        # 서명이 같으면 트리를 다시 만들지 않음
        rebuilt_groups = []
        orig_build = mgr._task_tree_build_group
        monkeypatch.setattr(mgr, "_task_tree_build_group",
                            lambda root, gname, data, expanded, role: (rebuilt_groups.append(gname), orig_build(root, gname, data, expanded, role)))
        orig_home_id = id(mgr.task_tree.topLevelItem(0))
        orig_obs_child_id = id(mgr.task_tree.topLevelItem(1).child(0))
        mgr.refresh_task_tabs()
        assert rebuilt_groups == []
        assert id(mgr.task_tree.topLevelItem(0)) == orig_home_id

        # 한 그룹만 바뀌면 바뀐 그룹 자식만 교체
        state["task_history"][0]["rows"].append(
            {"id": "T21", "title": "제안2", "status": "제안", "status_head": "제안", "done": False, "worker": "", "locked_by": []}
        )
        mgr.refresh_task_tabs()
        assert rebuilt_groups == ["홈페이지"]
        assert mgr.task_tree.topLevelItem(0).text(0) == "홈페이지  🔍1 ❗1 · 🧪1 👀2 💡2 ⏸1 ✅1"
        assert id(mgr.task_tree.topLevelItem(1).child(0)) == orig_obs_child_id

        # 마우스 휠 직후(1.5초 안)에는 refresh_task_tabs 건너뜀
        rebuilt_groups.clear()
        wheel_ev = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, -120),
                               Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                               Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(mgr.task_tree.viewport(), wheel_ev)
        state["task_history"][0]["rows"].append(
            {"id": "T22", "title": "제안3", "status": "제안", "status_head": "제안", "done": False, "worker": "", "locked_by": []}
        )
        mgr.refresh_task_tabs()
        assert rebuilt_groups == []
        assert mgr.task_tree.topLevelItem(0).text(0) == "홈페이지  🔍1 ❗1 · 🧪1 👀2 💡2 ⏸1 ✅1"

        # 1.5초 지난 뒤에는 정상 반영 + 50ms 초과 시 단계별 ms 와 함께 automation_log 기록
        mgr._task_scroll_at -= 2.0
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        tick = [10.0, 10.02, 10.03, 10.05, 10.06, 10.07, 10.08]
        tick_idx = [0]
        def fake_perf():
            i = tick_idx[0]
            tick_idx[0] += 1
            return tick[i] if i < len(tick) else tick[-1]
        monkeypatch.setattr(cp.time, "perf_counter", fake_perf)
        mgr.refresh_task_tabs()
        assert rebuilt_groups == ["홈페이지"]
        assert mgr.task_tree.topLevelItem(0).text(0) == "홈페이지  🔍1 ❗1 · 🧪1 👀2 💡3 ⏸1 ✅1"
        assert logs and logs[0][0] == "작업 탭 계산 느림"
        log_msg = logs[0][1][0]
        for part in ("state ", "history ", "rows ", "sig ", "tree "):
            assert part in log_msg
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_task_tab_pc_only_header_idle_names_tooltips_and_card_merge_running(qapp, tmp_path, monkeypatch):
    """ISSUE-143: PC 전용 접힘 칸·머리줄 일치·💤 이름(최대 6 + 외 N)·HTML 색 풍선·running/merge_request 카드."""
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")
        chat = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: "#287 검토 - Claude - Chrome")

        # 답하는 중이면 코드 블록이 있어도 commands 를 비우고 merge_request 도 False
        mgr.replies = {701: {"status": "답하는 중", "chat": {"messages": [
            {"who": "Claude", "text": "재검토 중 — python tools/pr_queue.py --merge 287 --name 176"}
        ]}}}
        running_card = mgr.dashboard_card("Profile 1", datetime.now(), [], "깃허브")
        assert running_card["kind"] == "run" and running_card["commands"] == [] and running_card["merge_request"] is False

        # 답이 끝났고 합치기 요청 문구면 merge_request=True
        mgr.replies = {701: {"status": "끝남", "chat": {"messages": [
            {"who": "Claude", "text": "재검토 통과 — 합쳐 주세요\n```bash\npython tools/pr_queue.py --merge 287 --name 176\n```"}
        ]}}}
        done_card = mgr.dashboard_card("Profile 1", datetime.now(), [], "깃허브")
        assert done_card["merge_request"] is True

        idle_cards = [
            {"key": f"Profile {10 + i}", "hwnd": 0, "name": f"계정{i}", "worker": "", "kind": "idle", "work": {"doing": ""}}
            for i in range(8)
        ]
        state = {
            "groups": [{"name": "깃허브", "cards": [done_card, *idle_cards]}],
            "todo": [], "todos": [],
            "task_history": [{
                "group": "깃허브", "older_done": 0,
                "rows": [
                    {"id": "T97", "title": "개선안", "status": "P · 결정 대기(교사가 개선안 검토)", "status_head": "결정", "grade": "P", "done": False, "worker": ""},
                    {"id": "T77", "title": "PC 일", "status": "P · 열림", "status_head": "열림", "grade": "P", "done": False, "worker": ""},
                    {"id": "T30", "title": "보류 일", "status": "보류", "status_head": "보류", "done": False, "worker": ""},
                ],
            }],
        }
        monkeypatch.setattr(mgr, "dashboard_state", lambda: state)
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()

        gh = mgr.task_tree.topLevelItem(0)
        assert gh.text(0) == "깃허브  🔀1 · 👀1 ⏸1 💻1 💤8"
        gh_tip = gh.toolTip(0)
        assert "<html>" in gh_tip and "#d08770" in gh_tip and "#e6a23c" in gh_tip and "#7aa2f7" in gh_tip
        assert "답변 필요" not in gh_tip

        secs = [gh.child(i) for i in range(gh.childCount())]
        assert [s.text(0) for s in secs[1:]] == [
            "👀 선생님 결정·처리 1개",
            "⏸ 보류 1개",
            "💻 교사 PC 에서 할 일 1개",
            "💤 일 없는 계정 8개 — 계정0·계정1·계정2·계정3·계정4·계정5 외 2",
        ]
        pc_node = secs[3]
        assert not pc_node.isExpanded()
        assert "클로드 웹은 못 맡음" in pc_node.child(0).toolTip(0) and "#7aa2f7" in pc_node.child(0).toolTip(0)
        assert "검토 끝, 합칠 차례" in secs[0].toolTip(0) and "#d08770" in secs[0].toolTip(0)
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_task_tab_cache_board_version_and_large_sample_speed(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    browser = cp.BROWSERS[0]
    profiles = {}
    groups_cfg = []
    group_repos = {}
    task_boards = {}
    todo_items = {}
    now_dt = datetime.now()
    g_sizes = [7, 7, 7, 7, 6, 6]
    p_idx = 0
    for gi, cnt in enumerate(g_sizes):
        gname = f"그룹{gi + 1}"
        sids = []
        for _ in range(cnt):
            p_idx += 1
            key = f"Profile {p_idx}"
            sid = f"acct:user{p_idx}@example.com"
            profiles[key] = {"name": f"16{p_idx}", "folder": key, "browser": browser, "sid": sid}
            sids.append(sid)
        groups_cfg.append({"name": gname, "profiles": sids})
        group_repos[gname] = f"Repo{gi + 1}"
        tasks = {}
        merges = []
        worklog = {}
        for ti in range(25):
            tno = f"T{gi * 25 + ti + 1}"
            status = "완료" if ti < 5 else ("선생님 — MR !91 합침" if ti < 10 else ("선생님" if ti < 14 else ("제안" if ti < 18 else "열림")))
            tasks[tno] = {"id": tno, "text": f"{tno} 할 일 {ti}", "files": "a.py", "status": status, "worker": ""}
            merges.append({"at": now_dt.isoformat(timespec="seconds"), "subject": f"merge: task/{tno} (PR #{10 + ti}, 작성 a, 합침 b)"})
            worklog[f"w{ti % 5}"] = worklog.get(f"w{ti % 5}", []) + [f"- {now_dt:%Y-%m-%d %H:%M} {tno} 진행"]
        task_boards[gname] = {"error": "", "tasks": tasks, "owners": {}, "merges": merges, "worklog": worklog, "done_dates": {}}
    for i in range(30):
        gi = i % 6
        todo_items[f"td{i}"] = {"text": f"T{gi * 25 + (i % 15) + 1} 할 일", "group": f"그룹{gi + 1}",
                                "state": "doing" if i % 2 else "todo", "sid": f"acct:user{(i % 40) + 1}@example.com" if i % 2 else ""}

    (tmp_path / "config.json").write_text(json.dumps({
        "id_version": 2, "groups": groups_cfg, "group_repos": group_repos, "todo_items": todo_items,
    }, ensure_ascii=False), encoding="utf-8")

    mgr = _make_manager(tmp_path, monkeypatch, profiles=lambda _b, _e: profiles)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        mgr.task_boards = task_boards
        mgr.right_tabs.setCurrentIndex(0)

        calls = {"history": 0, "rows": 0}
        orig_history = cp.task_board.task_history
        orig_rows = cp.work_board.task_tab_rows
        monkeypatch.setattr(cp.task_board, "task_history",
                            lambda *a, **kw: (calls.__setitem__("history", calls["history"] + 1), orig_history(*a, **kw))[1])
        monkeypatch.setattr(cp.work_board, "task_tab_rows",
                            lambda *a, **kw: (calls.__setitem__("rows", calls["rows"] + 1), orig_rows(*a, **kw))[1])

        t0 = time.perf_counter()
        mgr.refresh_task_tabs()
        first_s = time.perf_counter() - t0
        first_root = mgr.task_tree.topLevelItem(0)
        assert calls == {"history": 6, "rows": 6}
        assert first_s < 0.1

        # 같은 입력 두 번째 + state 캐시 만료 시뮬레이션: task_history·task_tab_rows 모두 재계산 안 함
        mgr._state_cache = None
        t1 = time.perf_counter()
        mgr.refresh_task_tabs()
        second_s = time.perf_counter() - t1
        assert mgr.task_tree.topLevelItem(0) is first_root
        assert calls == {"history": 6, "rows": 6}
        assert second_s < 0.02
        assert second_s <= max(first_s / 5.0, 0.005)

        # 작업표 판 번호가 바뀌면(on_task_boards) 다시 계산
        ver_before = mgr.task_boards_ver
        mgr.on_task_boards(task_boards)
        assert mgr.task_boards_ver == ver_before + 1
        mgr.refresh_task_tabs()
        assert calls == {"history": 12, "rows": 12}
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_task_title_extract_and_auto_rename_guards(qapp, tmp_path, monkeypatch):
    assert cp.extract_task_title([{"text": "작업 T129 진행"}]) == "T129"
    assert cp.extract_task_title([{"text": "T123 자기소개"}, {"text": "MR !80 검토"}]) == "MR80 검토 · T123"
    assert cp.extract_task_title([{"text": "PR #81 준비"}]) == "PR81 검토"
    assert cp.extract_task_title([{"text": "task/t129-title"}]) == "T129-title"

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["auto_task_title"] = True
        mgr.cfg["auto_title_mode"] = "hard"
        mgr.cfg["auto_title_done"] = {}
        mgr.cfg["manual_title_chats"] = {}
        mgr.windows = {11: {"key": "Profile 1", "chat_url": "https://claude.ai/chat/auto"},
                       12: {"key": "Profile 1", "chat_url": "https://claude.ai/chat/manual"},
                       13: {"key": "Profile 1", "chat_url": "https://claude.ai/chat/numbered"}}
        monkeypatch.setattr(cp, "win_title", lambda _h: "Untitled - Claude")
        monkeypatch.setattr(mgr, "save", lambda *_a, **_kw: None)
        deferred = []
        monkeypatch.setattr(mgr, "when_idle", lambda _h, fn, **_kw: deferred.append(fn))
        mgr.maybe_auto_task_title(11, {"messages": [{"text": "T129 스킬 개편"}]})
        mgr.maybe_auto_task_title(11, {"messages": [{"text": "T129 다시"}]})
        assert len(deferred) == 1
        # 실제 이름 변경이 성공하기 전에는 auto_title_done 에 먼저 적지 않는다(ISSUE-141)
        assert "https://claude.ai/chat/auto" not in mgr.cfg["auto_title_done"]
        mgr.cfg["manual_title_chats"]["https://claude.ai/chat/manual"] = True
        mgr.maybe_auto_task_title(12, {"messages": [{"text": "T129"}]})
        assert len(deferred) == 1
        monkeypatch.setattr(cp, "win_title", lambda _h: "T123 직접 정한 제목 - Claude")
        mgr.maybe_auto_task_title(13, {"messages": [{"text": "T129"}]})
        assert len(deferred) == 1
        assigned = []
        monkeypatch.setattr(mgr, "schedule_auto_chat_title", lambda hwnd, url, title: assigned.append((hwnd, url, title)))
        mgr.cfg["todo_items"] = {"item-1": {"text": "T129 화면 개편", "await": {"hwnd": 11, "before": ""}}}
        mgr.link_todo_chats(11, "Profile 1", "https://claude.ai/chat/assigned")
        assert assigned == [(11, "https://claude.ai/chat/assigned", "T129 화면 개편")]
        monkeypatch.setattr(mgr, "worker_name", lambda _key: "소연작업자너무긴이름")
        monkeypatch.setattr(mgr, "key_recommend", lambda _key: ("", ""))
        worker_text, _tip, _blocked = mgr.worker_column(mgr.profile_items()[0])
        assert worker_text.startswith("소연작업자")
        assert len(worker_text.split(" │", 1)[0]) == 6
    finally:
        mgr.close()


def test_side_bar_short_name_and_recent_tooltip():
    from side_bar import card_line, short_name
    assert short_name("소연작업자 (s@example.com)") == "소연작업자"
    assert short_name("lee.long@example.com") == "lee.lo"
    info = card_line({"name": "프로필 123 (s@example.com)", "worker": "", "kind": "run",
                      "chat_title": "T129 작업", "recents": [{"title": f"T{i} 제목"} for i in range(1, 5)]})
    assert "프로필" in info["text"]
    assert "T3 제목" in info["tooltip"] and "T4 제목" not in info["tooltip"]
    assert card_line({"kind": "working", "work": {"blocked": "PR 올림"}})["icon"] == "🔀"
    assert card_line({"kind": "working", "work": {"doing": "검토 부탁"}})["icon"] == "🔍"


def test_90_percent_warning_excluded_from_paused_close(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            401: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            402: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        now_dt = datetime.now()
        future = (now_dt + timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {
            "acct:a@example.com": {"resume": future, "text": "90% 사용 · 초기화", "kind": "warn", "pct": 90},
            "acct:b@example.com": {"resume": future, "text": "일시 중지됨", "kind": "pause"},
        }
        assert mgr.is_hard_pause("Profile 1") is False
        assert mgr.is_hard_pause("Profile 2") is True
        assert mgr.paused_windows(now_dt) == [402]
        assert mgr.pause_short("Profile 1", now_dt).startswith("⚠90% ")
        assert mgr.pause_short("Profile 2", now_dt).startswith("⏸")
        mgr.update_pause_summary(now_dt)
        assert "일괄 닫기… (일 안 하는 창 1)" in mgr.pause_close_button.text()
    finally:
        mgr.close()


def test_detect_streaming_logic():
    # 응답 중지 단추가 보이면 진행 중
    assert cp.detect_streaming(False, True, False) is True
    assert cp.detect_streaming(True, True, True) is True
    # 답변 완료 후 보내기 단추가 보이면 스트리밍 잔존 요소가 남아 있어도 완료 처리
    assert cp.detect_streaming(True, False, True) is False
    assert cp.detect_streaming(False, False, True) is False
    # 버튼이 모두 안 보일 때만 보이는 streaming article 여부 사용
    assert cp.detect_streaming(True, False, False) is True
    assert cp.detect_streaming(False, False, False) is False


def test_reply_toast_popup_and_click(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            501: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        activated = []
        monkeypatch.setattr(cp, "activate", lambda hwnd: activated.append(hwnd))

        # 처음 스트리밍 중 → 끝남으로 전환되면 ReplyToast 표시
        mgr.update_reply(501, {"messages": [{"who": "나", "text": "안녕", "when": ""}], "streaming": True})
        assert not mgr.reply_toast.isVisible()

        mgr.update_reply(501, {"messages": [{"who": "Claude", "text": "구현을 마쳤습니다. 확인할까요?", "when": ""}], "streaming": False})
        assert not mgr.reply_toast.isVisible()   # 잠깐 모았다가(ISSUE-034)
        mgr.flush_notices()
        assert mgr.reply_toast.isVisible()
        assert mgr.reply_toast.hwnd == 501
        assert "내 답 필요" in mgr.reply_toast.title_label.text()
        assert "구현을 마쳤습니다" in mgr.reply_toast.body_label.text()

        # 팝업 클릭 시 해당 창 활성화 후 숨김
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPoint(5, 5), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        mgr.reply_toast.mousePressEvent(ev)
        assert activated == [501]
        assert not mgr.reply_toast.isVisible()
    finally:
        mgr.reply_toast.close()
        mgr.close()


def test_project_id_memory_and_dialog(qapp, tmp_path, monkeypatch):
    assert cp.extract_project_id("https://claude.ai/project/019a-bcde-1234") == "019a-bcde-1234"
    assert cp.extract_project_id("https://claude.ai/new") is None
    saved = {"깃랩 관리": "uuid-1", "수업 도우미": "uuid-2"}
    assert cp.find_saved_project_id(saved, "깃랩관리") == ("깃랩 관리", "uuid-1")
    assert cp.find_saved_project_id(saved, "") is None  # 이름 없는 요청은 여러 프로젝트 중 맨 앞을 고르지 않는다
    assert cp.find_saved_project_id(saved, "없는이름") is None

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save_project_id("Profile 1", "깃랩 관리", "https://claude.ai/project/uuid-1")
        mgr.save_project_id("Profile 2", "깃랩 관리", "https://claude.ai/project/uuid-2")
        assert mgr.cfg["project_ids"]["acct:a@example.com"]["깃랩 관리"] == "uuid-1"
        assert mgr.cfg["project_ids"]["acct:b@example.com"]["깃랩 관리"] == "uuid-2"

        dlg = cp.ProjectIdsDialog(mgr)
        assert dlg.table.rowCount() == 2
        dlg.table.selectRow(0)
        dlg.delete_selected()
        assert dlg.table.rowCount() == 1
        dlg.close()
    finally:
        mgr.close()


def test_select_claude_tab_and_startup_prefs(qapp, tmp_path, monkeypatch):
    selected = []

    class FakePat:
        def Select(self):
            selected.append("ok")

    class FakeCtrl:
        def GetSelectionItemPattern(self):
            return FakePat()

    monkeypatch.setattr(cp, "browser_tabs", lambda hwnd: [
        {"name": "Google", "selected": True, "close": None, "control": None},
        {"name": "Claude - 대화", "selected": False, "close": None, "control": FakeCtrl()},
    ])
    assert cp.select_claude_tab(101) == "Claude - 대화"
    assert selected == ["ok"]

    import json
    for folder, sess in (("Profile 1", {"restore_on_startup": 4, "startup_urls": ["https://claude.ai/new"]}),
                         ("Profile 2", {"restore_on_startup": 1}), ("Profile 3", None)):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "Secure Preferences").write_text(json.dumps({"session": sess} if sess else {}), encoding="utf-8")
    chrome = {"user_data": tmp_path}
    infos = {f"k{i}": {"folder": f"Profile {i}", "browser": chrome} for i in (1, 2, 3)}
    infos["edge:x"] = {"folder": "Profile 9", "browser": chrome}
    assert cp.startup_pending(infos, "https://claude.ai/new") == ["Profile 2", "Profile 3"]   # 엣지는 뺌

    dlg = cp.StartupSettingsDialog(None, "테스트 1개", 2)
    assert dlg.urls.text() == "https://claude.ai/new"
    dlg.close()


def test_dark_pending_reads_color_scheme_and_skips_edge(tmp_path):
    import json
    chrome = {"prefix": "", "user_data": tmp_path / "chrome"}
    edge = {"prefix": "edge:", "user_data": tmp_path / "edge"}
    prefs = {"Default": {"browser": {"theme": {"color_scheme2": 2}}},   # 이미 어둡게
             "Profile 1": {"browser": {"theme": {"color_scheme2": 0}}},  # 기기 따름
             "Profile 2": {"profile": {"name": "값 없음"}}}               # 값 없음 = 기기 따름
    for folder, data in prefs.items():
        (chrome["user_data"] / folder).mkdir(parents=True)
        (chrome["user_data"] / folder / "Preferences").write_text(json.dumps(data), encoding="utf-8")
    info = {folder: {"browser": chrome, "folder": folder} for folder in prefs}
    info["Profile 9"] = {"browser": chrome, "folder": "Profile 9"}          # 파일 없음 → 시도해 본다
    info["edge:Default"] = {"browser": edge, "folder": "Default"}          # Edge 는 뺀다
    assert cp.pref_color_scheme(chrome["user_data"] / "Default" / "Preferences") == 2
    assert cp.pref_color_scheme(chrome["user_data"] / "Profile 2" / "Preferences") == 0
    assert cp.pref_color_scheme(tmp_path / "없음") is None
    assert cp.dark_pending(info) == ["Profile 1", "Profile 2", "Profile 9"]


def test_make_profiles_dark_skips_when_all_dark(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        shown, started = [], []
        monkeypatch.setattr(cp, "dark_pending", lambda info: [])
        monkeypatch.setattr(cp.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
        monkeypatch.setattr(mgr.dark_worker, "start", lambda jobs: started.append(jobs))
        mgr.make_profiles_dark()
        assert started == [] and "이미 '어둡게'" in shown[0]
    finally:
        mgr.close()


def test_sleeping_tab_retains_previous_status(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            601: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        monkeypatch.setattr(cp, "win_title", lambda h: "Claude - Chrome")

        # 먼저 정상 대화 상태('끝남')를 읽음
        mgr.update_reply(601, {"messages": [{"who": "Claude", "text": "완료", "when": ""}], "streaming": False})
        item = mgr.profile_items()[0]
        assert mgr.column_state(item, "Profile 1")[0] == "✅ 대기"

        # 절전 탭이 되어 chat=None 이 들어와도 제목이 Claude 이면 이전 상태 유지 + 💤 표시
        mgr.update_reply(601, None, has_text=False)
        state, tip = mgr.column_state(item, "Profile 1")
        assert state == "💤 ✅ 대기"
        assert "절전 탭" in tip

        # 다시 깨어나 정상 응답을 읽으면 💤 해제
        mgr.update_reply(601, {"messages": [{"who": "Claude", "text": "완료", "when": ""}], "streaming": False})
        assert mgr.column_state(item, "Profile 1")[0] == "✅ 대기"
    finally:
        mgr.close()


def test_quota_hour_display_and_edit(qapp, tmp_path, monkeypatch):
    base = datetime(2026, 11, 29, 14, 30)
    assert cp.parse_quota_resume("2026-12-06 18:00", base) == datetime(2026, 12, 6, 18, 0)
    assert cp.parse_quota_resume("12/06 9시", base) == datetime(2026, 12, 6, 9, 0)
    assert cp.parse_quota_resume("12/06", base) == datetime(2026, 12, 6, 14, 30)
    assert cp.parse_quota_resume("3일 후", base) == datetime(2026, 12, 2, 14, 30)
    assert cp.parse_quota_resume("5시간 후", base) == datetime(2026, 11, 29, 19, 30)

    txt, tip = cp.quota_pause_text("2026-12-06T18:00", base)
    assert txt == "⏸ 12/06 18시"
    assert "2026-12-06 18:00" in tip

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        from PySide6.QtWidgets import QInputDialog
        future_str = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d 18:00")
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: (future_str, True))
        mgr.edit_quota_pause(["Profile 1"], "codex")
        p1 = mgr.profile_items()[0]
        assert p1.text(3).endswith(" 18시")
    finally:
        mgr.close()


def test_scan_projects_and_rename_task_title(qapp, tmp_path, monkeypatch):
    assert cp.extract_task_title([{"who": "나", "text": "t19 시작하자"}]) == "T19"
    assert cp.extract_task_title([{"who": "Claude", "text": "브랜치 task/T110-theme-layout 에서 진행"}]) == "T110-theme-layout"
    assert cp.extract_task_title([{"who": "나", "text": "t19"}], prefix="깃랩") == "깃랩 T19"
    assert cp.extract_task_title([{"who": "나", "text": "아무 말"}]) is None

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            701: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        monkeypatch.setattr(cp, "collect_project_links", lambda hwnd: [("깃랩", "pid-git"), ("수업", "pid-cls")])
        assert mgr.scan_projects_from_windows() == 2
        assert mgr.cfg["project_ids"]["acct:a@example.com"] == {"깃랩": "pid-git", "수업": "pid-cls"}

        mgr.replies[701] = {"chat": {"messages": [{"who": "Claude", "text": "T19 작업 진행합니다."}], "streaming": False}, "status": "끝남", "seen": 0.0}
        renamed = []
        from PySide6.QtWidgets import QInputDialog
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("", True))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)
        monkeypatch.setattr(cp, "rename_claude_chat", lambda h, t: (renamed.append((h, t)) or True, ""))
        mgr.rename_chats_by_task(targets=[701])
        assert renamed == [(701, "T19")]
    finally:
        mgr.close()


def test_pause_persists_across_tab_switch_and_pause_done_expiry(qapp, tmp_path, monkeypatch):
    now_dt = datetime(2026, 11, 29, 15, 30)
    # 구형식 문자열 pause_done 은 더 이상 영구 차단하지 않음
    assert cp.is_pause_done_recent("오후 5:50까지", "오후 5:50까지", now_dt) is False
    # 2시간 이내 만료 직후는 중복 기록 방지
    recent = {"text": "오후 5:50까지", "until": (now_dt + timedelta(minutes=30)).isoformat(timespec="minutes")}
    assert cp.is_pause_done_recent(recent, "오후 5:50까지", now_dt) is True
    # 2시간 지난 뒤에는 같은 문구여도 새로 기록 허용
    old = {"text": "오후 5:50까지", "until": (now_dt - timedelta(minutes=1)).isoformat(timespec="minutes")}
    assert cp.is_pause_done_recent(old, "오후 5:50까지", now_dt) is False

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            801: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        future = (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")
        mgr.pauses = {"acct:a@example.com": {"resume": future, "text": "오후 5:50까지", "kind": "pause"}}
        mgr.save_pauses()

        # 다른 탭을 열어서 일시 중지 문구가 없는 페이지가 읽혀도 기존 일시 중지 유지
        mgr.on_texts({801: {"text": "구글 검색 화면", "chat": None, "clicked": None, "claude_tab": None}})
        assert "acct:a@example.com" in mgr.pauses

        # pauses.json 이 쓰기 중 깨져도 기존 pauses 를 빈 값으로 덮어쓰지 않음
        mgr.pause_path.write_text("{broken", encoding="utf-8")
        mgr.reload_pauses(force=True)
        assert "acct:a@example.com" in mgr.pauses
    finally:
        mgr.close()


def test_read_bg_claude_tab_peek_and_restore(monkeypatch, tmp_path):
    events = []

    class FakePat:
        def __init__(self, name):
            self.name = name

        def Select(self):
            events.append(("select", self.name))

    class FakeCtrl:
        def __init__(self, name):
            self.name = name

        def GetSelectionItemPattern(self):
            return FakePat(self.name)

    monkeypatch.setattr(cp, "browser_tabs", lambda hwnd: [
        {"name": "Google", "selected": True, "close": None, "control": FakeCtrl("Google")},
        {"name": "Claude - 대화", "selected": False, "close": None, "control": FakeCtrl("Claude")},
    ])
    monkeypatch.setattr(cp, "page_text", lambda hwnd: events.append(("text", hwnd)) or "오후 5:50까지 무료 메시지를 모두 사용했습니다.")
    monkeypatch.setattr(cp, "read_messages", lambda hwnd: events.append(("chat", hwnd)) or {"messages": [], "streaming": False})
    monkeypatch.setattr(cp._user32, "LockSetForegroundWindow", lambda flag: events.append(("lock", flag)))
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(cp.time, "sleep", lambda *_: None)

    # 현재 포그라운드 창이면 탭 전환하지 않고 탭 이름만 반환
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 901)
    text, chat, name = cp.read_bg_claude_tab(901)
    assert (text, chat, name) == (None, None, "Claude - 대화")
    assert events == []
    log_rows = [json.loads(line) for line in (tmp_path / "diagnostics" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log_rows[-1]["reason"] == "target_window_foreground"

    # 백그라운드 창: 포그라운드 잠금 → Claude 읽기 → 원래 Google 탭 복귀 → 잠금 해제
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 999)
    text, chat, name = cp.read_bg_claude_tab(901)
    assert "오후 5:50" in text
    assert chat == {"messages": [], "streaming": False}
    assert name == "Claude - 대화"
    assert events == [
        ("lock", 1),           # LockSetForegroundWindow(LOCK)
        ("select", "Claude"),
        ("text", 901),
        ("chat", 901),
        ("select", "Google"), # 읽기 후 원래 선택 탭 복귀
        ("lock", 2),           # LockSetForegroundWindow(UNLOCK)
    ]
    log_rows = [json.loads(line) for line in (tmp_path / "diagnostics" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log_rows[-1]["event"] == "background_tab_read"
    assert log_rows[-1]["result"] == "read"
    assert "Claude - 대화" not in json.dumps(log_rows, ensure_ascii=False)


def test_read_bg_claude_tab_skips_settled_tab_until_name_changes(monkeypatch, tmp_path):
    """답이 끝난 걸 읽은 뒤 탭은 다시 고르지 않는다 — 고를 때마다 창이 왔다갔다(ISSUE-113)."""
    events = []
    tab_name = {"v": "새 채팅 - Claude - 메모리 사용량 - 50MB"}
    chat = {"v": {"messages": [{"role": "assistant", "text": "끝"}], "streaming": False}}

    class FakeCtrl:
        def __init__(self, name):
            self.name = name

        def GetSelectionItemPattern(self):
            ctrl = self

            class Pat:
                def Select(self):
                    events.append(("select", ctrl.name))
            return Pat()

    monkeypatch.setattr(cp, "browser_tabs", lambda hwnd: [
        {"name": "수업 자료", "selected": True, "close": None, "control": FakeCtrl("수업")},
        {"name": tab_name["v"], "selected": False, "close": None, "control": FakeCtrl("Claude")},
    ])
    monkeypatch.setattr(cp, "page_text", lambda hwnd: "글")
    monkeypatch.setattr(cp, "read_messages", lambda hwnd: chat["v"])
    monkeypatch.setattr(cp._user32, "LockSetForegroundWindow", lambda flag: None)
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 999)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    monkeypatch.setattr(cp.time, "sleep", lambda *_: None)
    settled = {}

    # 답하는 중이면 기억하지 않음 → 다음에도 읽음
    chat["v"] = {"messages": [{"role": "assistant", "text": "…"}], "streaming": True}
    cp._read_bg_claude_tab(901, settled=settled)
    assert settled == {}
    # 끝난 답을 읽으면 기억 → 다음 차례엔 탭을 고르지 않음(메모리 사용량 숫자가 바뀌어도)
    chat["v"] = {"messages": [{"role": "assistant", "text": "끝"}], "streaming": False}
    cp._read_bg_claude_tab(901, settled=settled)
    assert settled == {901: "새 채팅"}
    events.clear()
    tab_name["v"] = "새 채팅 - Claude - 메모리 사용량 - 80MB"
    text, got, name, _ = cp._read_bg_claude_tab(901, settled=settled)
    assert events == [] and text is None and got is None and name.startswith("새 채팅")
    rows = [json.loads(line) for line in (tmp_path / "diagnostics" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["reason"] == "settled"
    # 대화 이름이 바뀌면(새 글을 보냄) 다시 읽음
    tab_name["v"] = "수업 정리 - Claude"
    cp._read_bg_claude_tab(901, settled=settled)
    assert ("select", "Claude") in events and settled == {901: "수업 정리"}
    # 가려져 빈 읽기는 기억하지 않음
    settled.clear()
    chat["v"] = {"messages": [], "streaming": False, "blank": True}
    cp._read_bg_claude_tab(901, settled=settled)
    assert settled == {}


def test_foreground_child_window_is_protected(monkeypatch):
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 1001)
    monkeypatch.setattr(cp.win32gui, "GetAncestor", lambda hwnd, _flag: 901 if hwnd in (901, 1001) else hwnd)
    assert cp.is_foreground_window(901)
    assert not cp.is_foreground_window(902)


def test_text_scanner_logs_single_active_claude_tab_without_page_content(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "uiautomation", SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: "https://claude.ai/chat/private-id")
    monkeypatch.setattr(cp, "page_text", lambda _hwnd: "private page contents")
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: {
        "messages": [{"who": "Claude", "text": "private answer"}], "streaming": False,
    })
    scanner = cp.TextScanner()
    scanner.peek_bg_claude = True
    scanner.auto_click = ["계속"]
    scanner.read_replies = True
    scanner._run([901])

    log_text = (tmp_path / "diagnostics" / "events.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in log_text.splitlines()]
    active = next(row for row in rows if row["event"] == "active_page_scan")
    assert active["page_kind"] == "claude"
    assert active["reply_state"] == "has_messages"
    assert active["message_count"] == 1
    skipped = next(row for row in rows if row["event"] == "background_tab_check")
    assert skipped["reason"] == "active_page_read_available"
    assert "private" not in log_text
    assert "/chat/" not in log_text


def test_permission_prompt_parsed_and_choice_follows_teacher_scope():
    """커넥터 권한 요청(ISSUE-092): 읽기 → 항상 허용, GitLab·GitHub 쓰기 → 한 번 허용, 지우기·보내기·다른 서비스 쓰기 → 직접."""
    text = "앞의 글이 길게 있고 학교에서 쓴 말도 있음\nClaude가 gitlab에서 List merge requests을(를) 사용하려고 합니다\n거부 항상 허용 한 번 허용"
    assert cp.permission_prompt(text) == ("gitlab", "List merge requests")
    real = ("입력이 필요합니다\n￼\nClaude가 \ngitlab\n에서 \nList merge requests, 설명\n을(를) 사용하려고 합니다\n"
            "Project id\nchangsu423/homepage\n거부\n항상 허용\n한 번 허용")   # 12-11 164 실제 화면 글
    assert cp.permission_prompt(real) == ("gitlab", "List merge requests")
    assert cp.permission_prompt("Claude wants to use Create branch from GitHub. Deny") == ("GitHub", "Create branch")
    new = ("쁜 응답 재시도 오전 6:58 ￼ ￼ Claude가 ‘ gitlab ’의  List commits, 설명  도구를 사용하려고 합니다 "
           "항상 허용하도록 선택하신 이후 이 도구가 변경되어 다시 승인이 필요합니다. 커넥터 관리 First, 설명  15 Project")  # 12-20 새 꼴(ISSUE-171)
    assert cp.permission_prompt(new) == ("gitlab", "List commits")
    assert cp.permission_prompt("Claude가 ‘Google Drive’의 Create file 도구를 사용하려고 합니다") == ("Google Drive", "Create file")
    assert cp.permission_prompt("Claude가 사용했습니다 — 답이 끝남") is None
    assert cp.permission_choice("gitlab", "List merge requests") == "always"
    assert cp.permission_choice("Google Drive", "search_files") == "always"
    assert cp.permission_choice("gitlab", "Create merge request") == "once"
    assert cp.permission_choice("GitHub", "Merge pull request") == "once"
    assert cp.permission_choice("gitlab", "Delete branch") == "ask"
    assert cp.permission_choice("Gmail", "Send email") == "ask"
    assert cp.permission_choice("Google Drive", "Create file") == "ask"     # 다른 서비스 쓰기
    assert cp.permission_choice("gitlab", "") == "ask"


def test_text_scanner_auto_allow_presses_in_scope_and_only_notifies_out_of_scope(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "uiautomation", SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    page = {"text": "Claude가 gitlab에서 Get file contents을(를) 사용하려고 합니다"}
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: "https://claude.ai/chat/x")
    monkeypatch.setattr(cp, "page_text", lambda _hwnd: page["text"])
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: None)
    monkeypatch.setattr(cp, "find_claude_tab", lambda _hwnd: "대화 - Claude")
    monkeypatch.setattr(cp, "recent_chats", lambda _hwnd: [])
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    pressed = []
    monkeypatch.setattr(cp, "auto_click_once", lambda hwnd, names, skip_if_streaming=True:
                        pressed.append((names, skip_if_streaming)) or names[0])
    scanner = cp.TextScanner()
    scanner.read_replies = True
    results = []
    scanner.done.connect(results.append)
    scanner._run([905])   # '알림만'(기본)이면 안 누르고 한 번 알림
    assert pressed == [] and results[-1][905]["allowed"] == ("ask", "gitlab", "Get file contents")
    scanner.allow_level = "scope"
    scanner._run([905])
    assert pressed == [(list(cp.ALLOW_ALWAYS_NAMES), False)]   # 답을 쓰는 중이어도 누름
    assert results[-1][905]["allowed"] == ("always", "gitlab", "Get file contents")
    page["text"] = "Claude가 gitlab에서 Delete branch을(를) 사용하려고 합니다"
    scanner._run([905])
    scanner._run([905])
    assert len(pressed) == 1   # 범위 밖은 안 누름
    assert [r[905]["allowed"] for r in results[-2:]] == [("ask", "gitlab", "Delete branch"), None]   # 알림은 한 번만
    scanner.allow_level = "all"   # 모두 허용 — 범위 밖도 '항상 허용'(ISSUE-093, 교사 결정)
    scanner._run([905])
    assert pressed[-1] == (list(cp.ALLOW_ALWAYS_NAMES), False)
    assert results[-1][905]["allowed"] == ("always", "gitlab", "Delete branch")


def test_allow_level_from_old_checkbox_and_choice_by_level():
    """권한 요청 단계(ISSUE-093): 옛 체크 칸 값을 옮겨 받고, 단계마다 누를 것이 달라짐."""
    assert cp.allow_level_of({}) == "notify" and cp.allow_level_of({"auto_allow": False}) == "notify"
    assert cp.allow_level_of({"auto_allow": True}) == "scope"
    assert cp.allow_level_of({"auto_allow": False, "allow_level": "all"}) == "all"
    assert cp.allow_level_of({"allow_level": "엉뚱"}) == "notify"
    assert [v for v, _ in cp.ALLOW_LEVELS] == ["all", "scope", "notify"]   # 위에서 아래로 넓은 것부터
    assert cp.level_choice("all", "ask") == "always" and cp.level_choice("all", "once") == "always"
    assert cp.level_choice("scope", "ask") == "ask" and cp.level_choice("scope", "once") == "once"
    assert cp.level_choice("notify", "always") == "ask"


def test_front_due_waits_a_minute_of_not_using_and_skips_dashboard():
    """Claude 탭 앞에 두기(ISSUE-051): Claude 아닌 탭이 창을 안 쓰는 동안 1분 넘게 앞에 있을 때만, 현황판은 빼고."""
    since = {}
    url = "github.com/x/y"
    assert not cp.front_due(since, 1, url, "other", False, 100.0)            # 처음 본 때부터 센다
    assert not cp.front_due(since, 1, url, "other", True, 150.0)             # 쓰는 창 — 다시 센다
    assert not cp.front_due(since, 1, url, "other", False, 200.0)
    assert cp.front_due(since, 1, url, "other", False, 150.0 + cp.FRONT_AFTER)
    assert not cp.front_due(since, 1, "https://claude.ai/chat/x", "claude", False, 999.0) and 1 not in since
    for local in ("127.0.0.1:8765/?t=abc", "http://127.0.0.1:8765/", "localhost:3000"):
        assert not cp.front_due(since, 2, local, "other", False, 0.0)
        assert not cp.front_due(since, 2, local, "other", False, 9999.0)
    assert not cp.front_due(since, 3, "", "unknown", False, 9999.0)   # 주소를 못 읽은 탭(새 탭 등)은 안 바꿈
    for local in ("file:///C:/Users/x/Downloads/index.html", "FILE:///D:/수업/page.html"):   # 띄워 둔 수업 자료(ISSUE-113)
        assert not cp.front_due(since, 4, local, "other", False, 0.0)
        assert not cp.front_due(since, 4, local, "other", False, 9999.0)


def test_text_scanner_brings_claude_tab_front_only_for_listed_windows(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "uiautomation", SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    state = {"url": "https://github.com/x"}
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: state["url"])
    monkeypatch.setattr(cp, "page_text", lambda _hwnd: "page text")
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: None)
    monkeypatch.setattr(cp, "find_claude_tab", lambda _hwnd: "대화 - Claude")
    monkeypatch.setattr(cp, "recent_chats", lambda _hwnd: [])
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    moved = []
    def bring(hwnd):
        moved.append(hwnd)
        state["url"] = "https://claude.ai/chat/abc"
        return "대화 - Claude"
    monkeypatch.setattr(cp, "bring_claude_tab_front", bring)
    scanner = cp.TextScanner()
    scanner.read_replies = True
    results = []
    scanner.done.connect(results.append)
    scanner.other_since = {903: 0.0, 904: 0.0}   # 둘 다 오래전부터 다른 탭
    scanner.front_hwnds = {903}                   # 904 는 미분류 등 — 안 바꿈
    scanner._run([904])
    assert moved == [] and results[-1][904]["fronted"] is None
    scanner._run([903])
    assert moved == [903] and results[-1][903]["fronted"] == "대화 - Claude"
    assert results[-1][903]["url"].startswith("https://claude.ai/")   # 바꾼 뒤 그 탭을 바로 읽음
    assert 903 not in scanner.other_since


def test_text_scanner_skips_foreground_and_reads_background_when_enabled(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "uiautomation", SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: "https://example.test/")
    monkeypatch.setattr(cp, "page_text", lambda _hwnd: "page text")
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: None)
    monkeypatch.setattr(cp, "find_claude_tab", lambda _hwnd: "Claude - inactive")
    calls = []
    monkeypatch.setattr(cp, "_read_bg_claude_tab", lambda *a, **kw: calls.append("bg") or ("bg text", {"messages": [], "streaming": False}, "Claude - inactive", None))
    monkeypatch.setattr(cp, "auto_click_once", lambda *a, **kw: calls.append("click"))

    # 1) 대상 창이 맨 앞(foreground)이면 백그라운드 탭 선택·자동 클릭 모두 건너뜀
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: True)
    scanner = cp.TextScanner()
    scanner.peek_bg_claude = True
    scanner.auto_click = ["계속"]
    scanner.read_replies = True
    results = []
    scanner.done.connect(results.append)
    scanner._run([902])

    assert calls == []
    assert results[0][902]["claude_tab"] == "Claude - inactive"
    log_text = (tmp_path / "diagnostics" / "events.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in log_text.splitlines()]
    fg_skipped = [row for row in rows if row.get("reason") == "target_window_foreground"]
    assert len(fg_skipped) == 2

    # 2) 뒤쪽 창이고 옵션을 켜면 _read_bg_claude_tab 으로 백그라운드 Claude 탭을 읽음
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    results.clear()
    scanner._run([902])
    assert calls == ["bg"]
    assert results[0][902]["text"] == "bg text"


def test_antigravity_auth_url_records_once_when_not_paused(qapp, tmp_path, monkeypatch):
    assert cp.is_antigravity_auth_url("https://antigravity.google/auth-success?app=antigravity") is True
    assert cp.is_antigravity_auth_url("https://claude.ai/projects") is False

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            951: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        auth_url = "https://antigravity.google/auth-success?app=antigravity"

        # 1) 안티그래비티 일시 중지 기록이 없으면 1주일 후 갱신 자동 기록
        mgr.on_texts({951: {"text": "Success", "chat": None, "clicked": None, "claude_tab": None, "url": auth_url}})
        p1 = mgr.profile_items()[0]
        assert not p1.icon(4).isNull() and p1.text(4)[:2].isdigit()   # 회색 ⏸ 아이콘 + 날짜(12-13)
        recorded_iso = mgr.cfg["quota_pauses"]["antigravity"]["Profile 1"]

        # 2) 이미 더 빠른/유효한 기록이 있으면 덮어쓰지 않음
        earlier = (datetime.now() + timedelta(days=2)).isoformat(timespec="minutes")
        mgr.cfg["quota_pauses"]["antigravity"]["Profile 1"] = earlier
        mgr.on_texts({951: {"text": "Success", "chat": None, "clicked": None, "claude_tab": None, "url": auth_url}})
        assert mgr.cfg["quota_pauses"]["antigravity"]["Profile 1"] == earlier
        assert recorded_iso != earlier
    finally:
        mgr.close()


def test_find_pause_line_behind_long_artifact():
    artifact = "\n".join([f"소설 문장 {i}번째 줄입니다." for i in range(120)])
    page = f"대화 내용\n오후 5:50까지 무료 메시지를 모두 사용했습니다.\n업그레이드\n{artifact}"
    assert cp.find_pause_line(page) == "오후 5:50까지 무료 메시지를 모두 사용했습니다."
    # 인용문은 무시
    quoted = f'"오후 5:50까지 무료 메시지를 모두 사용했습니다."\n{artifact}'
    assert cp.find_pause_line(quoted) is None


def test_claude_excluded_and_skip_peek_when_paused(qapp, tmp_path, monkeypatch):
    orig_start_scan = cp.Manager.start_scan
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            961: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
            962: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        mgr.set_claude_excluded(["Profile 1"], True)
        p1, p2 = mgr.profile_items()[0], mgr.profile_items()[1]
        assert mgr.is_claude_excluded("Profile 1") is True
        assert mgr.column_state(p1, "Profile 1")[0] == "🚫 제외"

        # Profile 2 는 이미 일시 중지 시각이 잡혀 있음
        future = (datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {"acct:b@example.com": {"resume": future, "text": "일시 중지", "kind": "pause"}}

        started = []
        monkeypatch.setattr(mgr.scanner, "start", lambda hwnds: started.append(list(hwnds)))
        orig_start_scan(mgr)
        assert started == [[962]]
        assert 962 in mgr.scanner.skip_peek
    finally:
        mgr.close()


def test_group_instructions_dialog_and_initial_values(qapp):
    dlg = cp.GroupPromptDialog(None, ["A그룹", "B그룹"], {
        "A그룹": {"continue": "계속", "new": "시작", "project_name": "깃랩", "instructions": "공통 지침"}
    }, current="A그룹")
    assert dlg.project_name.text() == "깃랩"
    assert dlg.instructions.toPlainText() == "공통 지침"
    dlg.instructions.setPlainText("수정된 지침")
    dlg.switch("B그룹")
    assert dlg.prompts["A그룹"]["instructions"] == "수정된 지침"
    dlg.close()

    idlg = cp.InstructionsDialog(None, "A그룹 2개", initial_body="수정된 지침", initial_project="깃랩")
    assert idlg.body.toPlainText() == "수정된 지침"
    assert idlg.project_name.text() == "깃랩"
    idlg.close()


def test_profile_tags_display_and_select(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        from PySide6.QtWidgets import QInputDialog
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("투자, 수업", True))
        mgr.set_profile_tags(["Profile 1", "Profile 2"])
        p1, p2, p3 = mgr.profile_items()[:3]
        assert p1.data(0, cp.TAG_ROLE) == "투자, 수업"
        assert p2.data(0, cp.TAG_ROLE) == "투자, 수업"
        assert p3.data(0, cp.TAG_ROLE) == ""
        assert p1.text(0) == "계정1"

        mgr.select_by_tag("투자")
        selected = mgr.selected_profiles()
        assert selected == ["Profile 1", "Profile 2"]

        # 비우면 태그 해제
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("", True))
        mgr.set_profile_tags(["Profile 1"])
        assert p1.text(0) == "계정1"
    finally:
        mgr.close()


def test_rename_group_migrates_work_and_prompts(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        from PySide6.QtWidgets import QInputDialog
        grp = mgr.group_item("원래그룹")
        mgr.cfg["work"]["group:원래그룹"] = {"start": 100.0, "alert_min": 60, "alerted": False}
        mgr.cfg["group_prompts"] = {"원래그룹": {"continue": "다음", "instructions": "지침"}}

        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("새그룹", True))
        mgr.rename_group(grp)
        assert grp.text(0) == "새그룹"
        assert "group:새그룹" in mgr.cfg["work"] and "group:원래그룹" not in mgr.cfg["work"]
        assert mgr.cfg["group_prompts"]["새그룹"]["instructions"] == "지침"
        assert "원래그룹" not in mgr.cfg["group_prompts"]
    finally:
        mgr.close()


def test_inline_quota_edit_and_drag_fill(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        items = mgr.profile_items()
        assert len(items) >= 3
        p1, p2, p3 = items[0], items[1], items[2]

        # 1) 인라인 편집기로 날짜·시간 입력 후 Enter -> 저장
        mgr.open_inline_quota_edit(p1, 3)
        ed = mgr._inline_editor
        assert ed is not None
        future_str = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d 16:00")
        ed.setText(future_str)
        ed.returnPressed.emit()
        assert p1.text(3).endswith(" 16시")

        # 2) 구글 시트식 드래그 일괄 채우기(p1 -> p3)
        between = mgr.tree._items_between(p1, p3)
        assert between == [p1, p2, p3]
        mgr.apply_quota_fill(p1, between, 3)
        assert p2.text(3) == p1.text(3)
        assert p3.text(3) == p1.text(3)

        # 3) 빈칸을 인라인 편집으로 해제 후 드래그 -> 일괄 해제
        mgr.open_inline_quota_edit(p1, 3)
        mgr._inline_editor.setText("")
        mgr._inline_editor.returnPressed.emit()
        assert p1.text(3) == ""
        mgr.apply_quota_fill(p1, between, 3)
        assert p2.text(3) == ""
        assert p3.text(3) == ""
    finally:
        mgr.close()


def test_memo_accounts_and_codex_quota(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        from PySide6.QtWidgets import QInputDialog
        grp = mgr.group_item("ChatGPT(메모)")
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("gpt1@example.com, gpt2@example.com", True))
        mgr.add_memo_account(group="ChatGPT(메모)")

        memos = [it for it in mgr.profile_items() if mgr.is_memo(it.data(0, cp.ROLE))]
        assert len(memos) == 2
        m1 = memos[0]
        mkey = m1.data(0, cp.ROLE)
        assert m1.text(0) == "📝 gpt1@example.com"
        assert m1.text(1) == "-"
        assert mgr.column_state(m1, mkey)[0] == "📝 메모"
        assert mgr.local_key(mkey) == mkey

        # 메모 계정도 Alt+클릭으로 코덱스 갱신일 토글·표시 가능
        monkeypatch.setattr(QApplication, "keyboardModifiers", staticmethod(lambda: Qt.KeyboardModifier.AltModifier))
        mgr.on_tree_click(m1, 3)
        assert m1.text(3).startswith("⏸ ")

        # 이름 수정 및 삭제
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("gpt1-수정@example.com", True))
        mgr.edit_memo_account(mkey)
        assert m1.text(0) == "📝 gpt1-수정@example.com"

        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        mgr.remove_memo_accounts([mkey])
        assert mkey not in mgr.cfg["memo_accounts"]
        assert grp.childCount() == 1
    finally:
        mgr.close()


def test_format_profile_name_and_returned_reopen(qapp, tmp_path, monkeypatch):
    assert cp.format_profile_name("sc.gyo6.net", "262a168@sc.gyo6.net") == "168 (262a168@sc.gyo6.net)"
    assert cp.format_profile_name("sc.gyo6.net", "262a1427@sc.gyo6.net") == "1427 (262a1427@sc.gyo6.net)"
    assert cp.format_profile_name("소연", "hansoyeon080@gmail.com") == "소연 (hansoyeon080@gmail.com)"

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            991: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        mgr.on_texts({991: {"text": "대화", "chat": None, "clicked": None, "claude_tab": None,
                            "url": "https://claude.ai/chat/abc-123"}})
        assert mgr.cfg["last_chat_urls"]["acct:a@example.com"] == "https://claude.ai/chat/abc-123"

        # 창을 닫은 상태에서 일시 중지가 만료된 Profile 1 + 일시 중지가 없는 Profile 3 모두 대상
        # (이미 열려 있는 Profile 2 는 대상에서 제외)
        mgr.windows = {
            992: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0, "text_watch": [], "text_seen": set()},
        }
        past = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="minutes")
        mgr.pauses = {
            "acct:a@example.com": {"resume": past, "text": "일시 중지", "kind": "pause"},
            "acct:b@example.com": {"resume": past, "text": "일시 중지", "kind": "pause"},
        }
        mgr.save_pauses()
        mgr.check_pauses(datetime.now())
        mgr.update_pause_summary(datetime.now())
        assert mgr.open_button.text() == "열기 (▶2) ▾"

        # 열기 ▾ 메뉴에서 대기 없는 계정 일괄 열기 확인
        menu_actions = []

        class FakeOpenMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    menu_actions.append((act.text(), act.isEnabled()))
                return None

        monkeypatch.setattr(cp, "QMenu", FakeOpenMenu)
        mgr.open_menu()
        assert any("대기 없는 계정 일괄 열기 (2개)" in t and en for t, en in menu_actions)

        # 열기 클릭 시 저장된 채팅 URL 로 launch_queue 에 올라감
        launched = []
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue))

        class FakeBox:
            ButtonRole = QMessageBox.ButtonRole
            def __init__(self, *_):
                self._open = object()
            def setWindowTitle(self, *_): pass
            def setText(self, *_): pass
            def addButton(self, text, role):
                return self._open if text == "열기만" else object()   # ISSUE-039: '열기만' / '열고 … 이어서'
            def exec(self): pass
            def clickedButton(self): return self._open

        monkeypatch.setattr(cp, "QMessageBox", FakeBox)
        mgr.cfg["last_chat_urls"]["acct:c@example.com"] = "https://claude.ai/chat/ccc-333"
        mgr.open_returned_accounts()
        assert ("Profile 1", "https://claude.ai/chat/abc-123", True) in launched
        assert ("Profile 3", "https://claude.ai/chat/ccc-333", True) in launched
        # launch_queue 에 올라가 있는 동안은 중복 대상에서 제외됨
        assert mgr.returned_targets() == []
        assert mgr.open_button.text() == "열기 ▾"

        # 아직 일시 중지 대기가 남은 계정은 대상에서 제외됨
        mgr.launch_queue.clear()
        future = (datetime.now() + timedelta(minutes=30)).isoformat(timespec="minutes")
        mgr.pauses = {"acct:c@example.com": {"resume": future, "text": "일시 중지", "kind": "pause"}}
        assert [t[1] for t in mgr.returned_targets()] == ["Profile 1"]
    finally:
        mgr.close()


def test_broadcast_menu_and_recommend_mode_skips_paused(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        actions = []

        class FakeBMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    actions.append(act.text())
                return None

        monkeypatch.setattr(cp, "QMenu", FakeBMenu)
        mgr.broadcast_menu()
        assert any("직접 입력·전송" in t for t in actions)
        assert any("새 채팅" in t for t in actions)
        assert any("계속 진행" in t for t in actions)
        assert any("추천대로 진행" in t for t in actions)

        # Profile 1 은 일시 중지, Profile 2 는 '내 답 필요', Profile 3 은 '끝남'
        mgr.windows = {
            1001: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                   "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            1002: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(),
                   "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
            1003: {"key": "Profile 3", "folder": "Profile 3", "browser": "chrome", "item": QListWidgetItem(),
                   "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        future = (datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {"acct:a@example.com": {"resume": future, "text": "일시 중지", "kind": "pause"}}
        mgr.replies = {
            1002: {"chat": {"messages": [], "streaming": False}, "status": "내 답 필요", "seen": 0.0},
            1003: {"chat": {"messages": [], "streaming": False}, "status": "끝남", "seen": 0.0},
        }

        sent = []
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)
        monkeypatch.setattr(cp, "get_clipboard", lambda: "")
        monkeypatch.setattr(cp, "set_clipboard", lambda *_: None)
        monkeypatch.setattr(cp, "activate", lambda *_: True)
        monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/chat/111")
        monkeypatch.setattr(cp, "dismiss_popups", lambda h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda h: False)
        monkeypatch.setattr(cp, "find_input", lambda h: ("ctrl",))
        monkeypatch.setattr(cp, "type_and_send", lambda h, c, txt: sent.append((h, txt)) or True)
        monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)

        mgr.run_group_mode("recommend", targets=[1001, 1002, 1003])
        assert sent == [(1002, "추천하는 방식으로 진행해 주세요")]

        # 새 채팅 프리셋 모드(new_auto) 도 그룹 프롬프트 미설정 상태에서도 바로 동작
        sent.clear()
        monkeypatch.setattr(mgr, "reach_project", lambda *a, **kw: ("https://claude.ai/project/p1", ""))
        monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/chat/new-999")
        mgr.run_group_mode("new_auto", targets=[1002])
        assert len(sent) == 1 and sent[0][0] == 1002 and "10번" in sent[0][1]
    finally:
        mgr.close()


def test_project_ids_bulk_start_url_open_and_edge_title_cleanup(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        # Edge/다중탭 접미사가 포함된 창 제목도 프로젝트명만 깔끔히 저장
        mgr.windows = {
            501: {"key": "Profile 1", "folder": "Profile 1", "browser": "edge", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        pid1 = "11111111-1111-1111-1111-111111111111"
        pid2 = "22222222-2222-2222-2222-222222222222"
        monkeypatch.setattr(cp, "page_url", lambda h: f"https://claude.ai/project/{pid1}")
        monkeypatch.setattr(cp, "win_title", lambda h: "학습 웹페이지 관리 - Claude - 개인")
        mgr.remember_claude(501)
        assert mgr.cfg["project_ids"]["acct:a@example.com"] == {"학습 웹페이지 관리": pid1}

        # 두 번째 계정도 추가 (창 닫힌 상태)
        mgr.cfg["project_ids"]["acct:b@example.com"] = {"투자 관리": pid2}
        mgr.save()

        monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)
        dlg = cp.ProjectIdsDialog(mgr)
        assert dlg.table.rowCount() == 2

        # 1) 선택 없이 '시작 URL로 지정' -> 전체 행의 프로필 start_url 일괄 지정 (트리 칸에서는 숨김)
        dlg.apply_to_start_url()
        assert mgr.cfg["start_url"]["Profile 1"] == f"https://claude.ai/project/{pid1}"
        assert mgr.cfg["start_url"]["Profile 2"] == f"https://claude.ai/project/{pid2}"
        assert all(f"https://claude.ai/project/{pid}" not in " ".join(it.text(c) for c in range(it.columnCount()))
                   for it, pid in zip(mgr.profile_items(), (pid1, pid2)))

        # 2) '일괄 열기' -> 이미 해당 프로젝트(pid1)를 보고 있는 Profile 1 은 activate 만 하고 새 탭/새 창 안 엶,
        # 닫힌 Profile 2 는 새 창(True)으로 launch_queue 추가
        launched = []
        activated = []
        monkeypatch.setattr(cp.win32gui, "IsWindow", lambda h: h == 501)
        monkeypatch.setattr(cp, "activate", lambda h: activated.append(h) or True)
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue))

        dlg.open_projects()
        assert 501 in activated
        assert not any(key == "Profile 1" for key, _, _ in launched)
        assert ("Profile 2", f"https://claude.ai/project/{pid2}", True) in launched

        # 3) Profile 1 이 다른 페이지에 있을 때는 새 창(True)이 아니라 기존 창에 새 탭(False)으로 엶
        launched.clear()
        mgr.launch_queue.clear()
        monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/chats")
        dlg.open_projects()
        assert ("Profile 1", f"https://claude.ai/project/{pid1}", False) in launched
    finally:
        mgr.close()


def test_pending_body_windows_reply_window_and_bulk_check(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            601: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0,
                  "text_watch": [], "text_seen": set(), "claude_tab": "Claude - 작업"},
            602: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0,
                  "text_watch": [], "text_seen": set()},
        }
        mgr.replies = {
            602: {"chat": {"messages": [{"who": "Claude", "text": "완료했습니다.", "when": "방금"}], "streaming": False},
                  "status": "끝남", "seen": 0.0},
        }
        monkeypatch.setattr(cp, "win_title", lambda h: "Google" if h == 601 else "Claude")

        assert mgr.pending_body_windows() == [601]

        rw = cp.ReplyWindow(mgr)
        rw.refresh()
        assert rw.rows == [602, 601]
        assert "읽기 대기" in rw.table.item(1, 1).text()
        assert "백그라운드 클로드 탭" in rw.table.item(1, 3).text()

        rw.only_pending.setChecked(True)
        assert rw.rows == [601]

        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)
        monkeypatch.setattr(cp.win32gui, "IsWindow", lambda h: True)
        monkeypatch.setattr(cp, "page_url", lambda h: "https://google.com")
        monkeypatch.setattr(cp, "page_text", lambda h: "")
        monkeypatch.setattr(cp, "read_messages", lambda h: None)
        monkeypatch.setattr(cp, "find_claude_tab", lambda h: "Claude - 작업")
        monkeypatch.setattr(cp, "is_foreground_window", lambda h: False)
        monkeypatch.setattr(cp, "_read_bg_claude_tab", lambda h, **kw: (
            "작업 끝났습니다.",
            {"messages": [{"who": "Claude", "text": "확인 완료", "when": "방금"}], "streaming": False},
            "Claude - 작업",
            None,
        ))
        monkeypatch.setattr(mgr, "remember_claude", lambda h: None)

        mgr.check_pending_windows()
        assert mgr.replies[601]["status"] == "끝남"
        assert mgr.pending_body_windows() == []

        # 우클릭 '그룹으로 옮기기' (move_profiles_to_group) 로 프로필을 다른 그룹으로 이동
        mgr.group_item("크롬프로필 미배정")
        mgr.move_profiles_to_group(["Profile 1"], "크롬프로필 미배정")
        assert mgr.group_of("Profile 1") == "크롬프로필 미배정"
    finally:
        mgr.close()


def test_tree_columns_order_and_widths_persist(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        header = mgr.tree.header()
        last = header.count() - 1
        # '시작 URL'(논리 인덱스 3)을 맨 오른쪽으로 이동하고 너비 변경
        header.moveSection(header.visualIndex(3), last)
        mgr.tree.setColumnWidth(3, 195)
        expected_order = [header.logicalIndex(v) for v in range(header.count())]
        assert expected_order[-1] == 3
        mgr.save()
    finally:
        mgr.close()

    mgr2 = _make_manager(tmp_path, monkeypatch)
    try:
        header2 = mgr2.tree.header()
        restored_order = [header2.logicalIndex(v) for v in range(header2.count())]
        assert restored_order == expected_order
        assert mgr2.tree.columnWidth(3) == 195
    finally:
        mgr2.close()


def test_on_scan_ignores_stale_past_pause_banner(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            701: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": QListWidgetItem(),
                  "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0,
                  "text_watch": set(), "text_seen": set()},
        }
        mgr.pause_box.setChecked(True)
        fake_now = datetime(2026, 11, 30, 18, 52)

        class FakeDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return fake_now

        monkeypatch.setattr(cp, "datetime", FakeDateTime)
        recorded = []
        monkeypatch.setattr(mgr, "record_pause", lambda key, line: recorded.append((key, line)))

        # 18:52 에 이미 지난 "오후 5:50까지" 배너가 남아 있으면 내일 17:50으로 기록하지 않고 무시
        mgr.on_texts({701: {"text": "오후 5:50까지 무료 메시지를 모두 사용했습니다.", "url": "https://claude.ai/chat/1"}})
        assert recorded == []

        # 18:52 에 앞으로 5시간 뒤인 "오후 11:50까지" 배너는 정상 기록
        mgr.on_texts({701: {"text": "오후 11:50까지 무료 메시지를 모두 사용했습니다.", "url": "https://claude.ai/chat/1"}})
        assert recorded == [("Profile 1", "오후 5:50까지 무료 메시지를 모두 사용했습니다.".replace("5:50", "11:50"))]
    finally:
        mgr.close()


def test_many_notices_are_shown_once(qapp, tmp_path, monkeypatch):
    """짧은 사이 알림이 여러 개면 트레이·팝업·답변 팝업을 한 번씩만(ISSUE-034), 소리는 없음(ISSUE-205)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        tray, popup, toast, beeps = [], [], [], []
        monkeypatch.setattr(mgr.tray, "showMessage", lambda title, msg: tray.append((title, msg)))
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, seconds=6: popup.append(text))
        monkeypatch.setattr(mgr.reply_toast, "show_reply", lambda hwnd, title, body, seconds=8: toast.append((hwnd, title, body)))
        monkeypatch.setattr(cp.QApplication, "beep", staticmethod(lambda: beeps.append(1)))

        mgr.notify("⏸ 계정1", "17:00 부터 다시 쓸 수 있습니다.", 8)
        mgr.notify("▶ 계정2", "이제 다시 쓸 수 있어요.", 15)
        mgr.notify("⏱ 계정3", "작업 2시간 지났습니다.", 15)
        mgr.notify_reply(11, "💬 계정1 · 끝남", "답 1")
        mgr.notify_reply(12, "💬 계정2 · 끝남", "답 2")
        assert tray == [] and toast == []   # 바로 띄우지 않고 모은다
        mgr.flush_notices()
        assert len(tray) == 1 and tray[0][0] == "🔔 알림 3개"
        assert "⏸ 계정1" in tray[0][1] and "⏱ 계정3" in tray[0][1]
        assert len(popup) == 1 and beeps == []
        assert toast == [(12, "💬 답변 2개", "• 계정1 · 끝남\n• 계정2 · 끝남")]

        tray.clear(); popup.clear(); toast.clear(); beeps.clear()
        mgr.notify("🖱 계정1", "'계속' 단추를 자동으로 눌렀습니다.")
        mgr.flush_notices()
        assert tray == [("🖱 계정1", "'계속' 단추를 자동으로 눌렀습니다.")]
        assert popup == [] and beeps == [] and toast == []
    finally:
        mgr.close()


def test_open_chat_by_name_uses_saved_or_open_window_chats(qapp, tmp_path, monkeypatch):
    """대화 이름으로 들어가기: 저장된 주소가 없으면 열린 창의 대화 목록에서 이름으로 찾고, 찾은 주소를 기억한다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["account_chat_lists"] = {"acct:a@example.com": [{"id": "1", "name": "수업", "items": [
            {"title": "과제 정리", "url": "", "project": "직접 입력"},
            {"title": "단원 계획", "url": "https://claude.ai/chat/11111111-1111-1111-1111-111111111111", "project": "p"},
        ]}]}
        opened = []
        monkeypatch.setattr(mgr, "open_chat_url", lambda key, url: opened.append((key, url)))
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1"}}
        monkeypatch.setattr(cp.win32gui, "IsWindow", lambda hwnd: True)
        monkeypatch.setattr(cp, "page_url", lambda hwnd: "https://claude.ai/chat/22222222-2222-2222-2222-222222222222")
        monkeypatch.setattr(cp, "win_title", lambda hwnd: "지금 대화 - Claude - Chrome")
        monkeypatch.setattr(cp, "collect_project_chat_links", lambda hwnd, include_navigation=False: [
            ("과제 정리하기 (2학기)", "https://claude.ai/chat/33333333-3333-3333-3333-333333333333")])

        assert mgr.read_open_chats("Profile 1") == [
            ("지금 대화", "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"),
            ("과제 정리하기 (2학기)", "https://claude.ai/chat/33333333-3333-3333-3333-333333333333")]
        assert mgr.open_chat_by_title("Profile 1", "단원 계획")
        assert mgr.open_chat_by_title("Profile 1", "과제 정리")   # 이름 일부가 맞는 열린 대화
        assert opened == [("Profile 1", "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"),
                          ("Profile 1", "https://claude.ai/chat/33333333-3333-3333-3333-333333333333")]
        item = mgr.cfg["account_chat_lists"]["acct:a@example.com"][0]["items"][0]
        assert item["url"] == "https://claude.ai/chat/33333333-3333-3333-3333-333333333333"
        assert cp.Manager.match_chat("지금 대화", [("지금 대화 2", "u2"), ("지금 대화", "u1")]) == "u1"
        assert cp.Manager.match_chat("없는 대화", [("지금 대화", "u1")]) is None
    finally:
        mgr.close()


def test_rename_current_chat_to_my_title(qapp, tmp_path, monkeypatch):
    """지금 대화 이름을 내가 적은 이름으로 바꾸고, 저장한 대화 목록 이름도 맞춘다(ISSUE-035)."""
    assert cp.chat_title_from_window("과제 정리 - Claude - Chrome") == "과제 정리"
    assert cp.chat_title_from_window("Claude - Microsoft Edge") == ""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.cfg["account_chat_lists"] = {"acct:a@example.com": [{"id": "1", "name": "수업", "items": [
            {"title": "옛 이름", "url": chat1, "project": "p"}]}]}
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1"},
                       702: {"key": "Profile 2", "folder": "Profile 2"},
                       703: {"key": "Profile 3", "folder": "Profile 3"}}
        urls = {701: chat1, 702: "https://claude.ai/chat/22222222-2222-2222-2222-222222222222",
                703: "https://claude.ai/new"}
        monkeypatch.setattr(mgr, "target_windows", lambda targets: ([701, 702, 703], "전체"))
        monkeypatch.setattr(cp, "page_url", lambda hwnd: urls[hwnd])
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"옛 이름 {hwnd} - Claude - Chrome")
        asked = []
        answers = iter([("2학기 과제 정리", True), ("", False)])   # 두 번째 창은 취소(건너뜀)

        def fake_get_text(parent, title, label, text=""):
            asked.append(text)
            return next(answers)
        monkeypatch.setattr(cp.QInputDialog, "getText", staticmethod(fake_get_text))
        renamed = []
        monkeypatch.setattr(cp, "rename_claude_chat", lambda hwnd, title: (renamed.append((hwnd, title)) or (True, "")))

        mgr.rename_current_chats()
        assert asked == ["옛 이름 701", "옛 이름 702"]   # 대화가 아닌 창(703)은 묻지 않음, 지금 이름을 미리 넣어 둠
        assert renamed == [(701, "2학기 과제 정리")]
        assert mgr.cfg["account_chat_lists"]["acct:a@example.com"][0]["items"][0]["title"] == "2학기 과제 정리"
    finally:
        mgr.close()


def test_start_scan_fronts_ungrouped_windows_when_peek_on(qapp, tmp_path, monkeypatch):
    """뒤 탭 읽기를 켜면 미분류 창도 Claude 탭 앞에 두기 대상 — 20초마다 뒤 탭을 고르며 왔다갔다 안 하게(ISSUE-113)."""
    real_scan = cp.Manager.start_scan   # _make_manager 가 막아 두므로 먼저 잡아 둠
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "text_watch": False},
                       702: {"key": "Profile 3", "folder": "Profile 3", "text_watch": False}}
        monkeypatch.setattr(mgr.scanner, "start", lambda hwnds: None)
        mgr.front_box.setChecked(True)
        mgr.reply_box.setChecked(True)
        mgr.peek_bg_box.setChecked(False)
        real_scan(mgr)
        assert mgr.scanner.front_hwnds == {701}          # 예전처럼 일 그룹 창만
        mgr.peek_bg_box.setChecked(True)
        real_scan(mgr)
        assert mgr.scanner.front_hwnds == {701, 702}     # 미분류 창도
        mgr.front_box.setChecked(False)
        real_scan(mgr)
        assert mgr.scanner.front_hwnds == set()
    finally:
        mgr.close()


def test_dashboard_state_cards_todo_and_actions(qapp, tmp_path, monkeypatch):
    """현황판: 그룹별 카드·내가 할 일, 단추는 매니저가 화면 스레드에서 처리(ISSUE-030 ①)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1", "Profile 2"], "깃허브")
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1"}}
        mgr.replies = {701: {"status": "내 답 필요", "chat": {"messages": [
            {"who": "나", "text": "해 줘"}, {"who": "Claude", "text": "A 와 B 중 어느 쪽으로 할까요?"}]}}}
        mgr.cfg["worker_names"] = {"acct:a@example.com": "claude-web-163"}
        state = mgr.dashboard_state()
        groups = {g["name"]: g["cards"] for g in state["groups"]}
        card1, card2 = groups["깃허브"]
        assert card1["worker"] == "claude-web-163" and card1["open"] and card1["hwnd"] == 701
        assert card1["status"] == "내 답 필요" and card1["rec"] == "look"
        assert card1["kind"] == "ask" and card2["kind"] == "idle"   # 작업 상태 칸(ISSUE-050)
        assert mgr.front_target("Profile 1") and not mgr.front_target(None)   # 일 그룹 창만 Claude 탭 앞에 두기(ISSUE-051)
        assert "어느 쪽으로" in card1["last"]
        assert card2["key"] == "Profile 2" and not card2["open"]
        assert state["todo"][0]["text"].startswith("❓ claude-web-163")
        json.dumps(state)   # 그대로 JSON 으로 보낼 수 있어야 함
        chats = mgr.dashboard_chats()   # 카드를 펼치면 보여 줄 최근 대화 전체
        assert [m["text"] for m in chats[701]["messages"]] == ["해 줘", "A 와 B 중 어느 쪽으로 할까요?"]
        assert chats[701]["status"] == "내 답 필요"
        json.dumps(chats)

        mgr.dashboard = cp.dashboard.DashboardServer(port=0)   # 서버는 띄우지 않고 대기열만 씀
        focused, opened = [], []
        monkeypatch.setattr(cp, "activate", lambda hwnd: focused.append(hwnd))
        monkeypatch.setattr(mgr, "open_profiles", lambda keys, **kw: opened.append(keys))
        mgr.dashboard.actions.put({"action": "focus", "key": "Profile 1", "hwnd": 701})
        mgr.dashboard.actions.put({"action": "focus", "key": "Profile 1", "hwnd": 999})   # 없는 창은 무시
        mgr.dashboard.actions.put({"action": "open", "key": "Profile 2", "hwnd": 0})
        mgr.dashboard.actions.put({"action": "open", "key": "없는 프로필", "hwnd": 0})
        mgr.handle_dashboard_actions()
        assert focused == [701] and opened == [["Profile 2"]]

        # 대화 제목: 대화 창이면 카드에 보이고, 현황판에서 고치면 claude.ai·대화 목록에도 적용(ISSUE-036)
        chat = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows[701]["chat_url"] = chat
        monkeypatch.setattr(cp, "win_title", lambda hwnd: "옛 대화 이름 - Claude - Chrome")
        monkeypatch.setattr(cp, "page_url", lambda hwnd: chat)
        mgr.cfg["account_chat_lists"] = {"acct:a@example.com": [{"id": "1", "name": "수업", "items": [
            {"title": "옛 대화 이름", "url": chat, "project": "p"}]}]}
        card = {g["name"]: g["cards"] for g in mgr.dashboard_state()["groups"]}["깃허브"][0]
        assert card["is_chat"] and card["chat_title"] == "옛 대화 이름"
        renamed = []
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99)   # 실제 키보드·마우스 사용과 상관없이
        monkeypatch.setattr(cp, "rename_claude_chat", lambda hwnd, title: (renamed.append((hwnd, title)) or (True, "")))
        mgr.dashboard.actions.put({"action": "rename", "key": "Profile 1", "hwnd": 701, "title": "새 대화 이름"})
        mgr.handle_dashboard_actions()
        qapp.processEvents()
        assert renamed == [(701, "새 대화 이름")]
        assert mgr.cfg["account_chat_lists"]["acct:a@example.com"][0]["items"][0]["title"] == "새 대화 이름"
    finally:
        mgr.dashboard = None
        mgr.close()


def test_dashboard_reply_blocked_commands_and_excluded_profile(qapp, tmp_path, monkeypatch):
    """현황판 다음 판(ISSUE-054): 카드에서 답 보내기 · 일지 막힘 · 명령 대기함 · 🚫 제외 계정으로 현황판 열기."""
    mgr = _make_manager(tmp_path, monkeypatch)
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    try:
        mgr.move_profiles_to_group(["Profile 1", "Profile 2"], "깃허브")
        repo = tmp_path / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "scripts").mkdir()
        (repo / "scripts" / "collect.py").write_text("print('ok')", encoding="utf-8")
        mgr.cfg["group_repos"] = {"깃허브": str(repo)}
        chat = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat}}
        mgr.replies = {701: {"status": "끝남", "chat": {"messages": [
            {"who": "Claude", "text": "다음을 실행해 주세요 python scripts/collect.py --sheet 2026-12 Copy 그리고 python scripts/none.py"}]}}}
        mgr.cfg["worker_names"] = {"acct:a@example.com": "claude-web-163"}
        mgr.repo_status = {"claude-web-163": "2026-12-03 10:00 T5 막힘 — 시트 권한이 필요함"}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: "대화 - Claude - Chrome")

        state = mgr.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["blocked"] == "시트 권한이 필요함" and card["kind"] == "ask" and card["rec"] == "look"
        assert any(t["text"].startswith("🚧 claude-web-163") for t in state["todo"])
        assert card["chat_url"] == chat and card["can_reply"]
        assert card["commands"] == [{"cmd": "python scripts/collect.py --sheet 2026-12", "ok": True, "why": ""},
                                    {"cmd": "python scripts/none.py", "ok": False, "why": "저장소에 없는 파일: scripts/none.py"}]
        assert cp.repo_blocked("2026-12-03 T5 막힘 풀림 — 이어서") == "" and cp.repo_blocked("T5 막힘") == "까닭 안 적음"

        # 답 보내기: 손 안 쓸 때, 보던 대화가 그대로일 때만
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        sent, now_url = [], [chat]
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99)
        monkeypatch.setattr(cp, "page_url", lambda hwnd: now_url[0])
        monkeypatch.setattr(cp, "dismiss_popups", lambda hwnd: [])
        monkeypatch.setattr(cp, "is_streaming", lambda hwnd: False)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 701)
        monkeypatch.setattr(cp, "find_input", lambda hwnd, hint="": (object(), "입력칸"))
        monkeypatch.setattr(cp, "type_and_send", lambda hwnd, control, text, send=True, files=None: sent.append((hwnd, text)) or True)
        monkeypatch.setattr(cp, "get_clipboard", lambda: None)
        monkeypatch.setattr(cp, "keep_foreground", lambda previous: None)
        mgr.dashboard.actions.put({"action": "reply", "key": "Profile 1", "hwnd": 701, "text": "2번으로", "url": chat})
        mgr.handle_dashboard_actions()
        assert sent == [(701, "2번으로")] and "답을 보냈습니다" in mgr.dashboard_log[-1]["text"]
        now_url[0] = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"   # 그사이 다른 대화로
        mgr.dashboard.actions.put({"action": "reply", "key": "Profile 1", "hwnd": 701, "text": "또", "url": chat})
        mgr.handle_dashboard_actions()
        assert len(sent) == 1 and "다른 대화" in mgr.dashboard_log[-1]["text"]

        # 명령 대기함: 지금 답에 없는 명령·허용 안 된 명령은 확인 창도 안 띄움
        asked = []
        monkeypatch.setattr(cp.QMessageBox, "exec", lambda self: asked.append(self.text()) or 0)
        mgr.run_command_from_dashboard(701, "python scripts/other.py")
        mgr.run_command_from_dashboard(701, "python scripts/none.py")
        assert asked == [] and "실행 안 함" in mgr.dashboard_log[-1]["text"]
        mgr.run_command_from_dashboard(701, "python scripts/collect.py --sheet 2026-12")   # 확인 창 → 누르지 않음 = 취소
        assert len(asked) == 1 and "$ python scripts/collect.py --sheet 2026-12" in asked[0]
        assert "실행 취소" in mgr.dashboard_log[-1]["text"]

        # 🚫 제외 계정: 창이 열린 것 먼저, 없으면 트리 순서. 없으면 None(기본 브라우저)
        assert mgr.dashboard_profile() is None
        for k in ("Profile 2", "Profile 3"):
            mgr.profile_info[k]["exe"] = "chrome.exe"
        mgr.set_claude_excluded(["Profile 2", "Profile 3"], True)
        assert mgr.dashboard_profile() in ("Profile 2", "Profile 3")
        mgr.windows[702] = {"key": "Profile 3", "folder": "Profile 3"}
        assert mgr.dashboard_profile() == "Profile 3"
    finally:
        mgr.dashboard = None
        mgr.close()


def test_stalled_streaming_window_moves_to_stopped(qapp, tmp_path, monkeypatch):
    """'명령어 실행하는 중'에서 멈춘 창: 답하는 중인데 쓰는 글이 10분 그대로면 ⏸ 칸(ISSUE-055)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1"}}
        clock = [1000.0]
        monkeypatch.setattr(cp.time, "time", lambda: clock[0])
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        chat = {"messages": [{"who": "나", "text": "dㅡㅇ"}], "streaming": True, "stream_sig": "20:명령어 1개 실행하는 중"}
        mgr.update_reply(701, chat)
        clock[0] += 5 * 60
        mgr.update_reply(701, dict(chat))
        assert mgr.replies[701]["still_since"] == 1000.0
        clock[0] += 6 * 60
        card = {c["key"]: c for g in mgr.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "stopped" and card["kind_note"].startswith("11분째 그대로")
        mgr.update_reply(701, {**chat, "stream_sig": "35:명령어 1개 실행함 결과 …"})   # 글이 늘면 다시 셈
        assert mgr.replies[701]["still_since"] == clock[0]
        card = {c["key"]: c for g in mgr.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "run"

        # 가려져 글을 못 읽는 Claude 창은 👁 못 읽음(ISSUE-058), Chrome 이 '가려진 창도 그리기' 없이 켜졌으면 맨 위 안내
        mgr.replies.pop(701)
        mgr.windows[701]["chat_url"] = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.render_missing = ["Chrome"]
        mgr.browser_info = {"Chrome": {"flags": False, "since": "12-01 17:35", "how": "작업 표시줄"}}
        mgr.render_box.setChecked(True)
        state = mgr.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "unread" and "가려진 창도 그리기" in state["render_note"]
    finally:
        mgr.close()


def test_reopened_window_hidden_behind_is_woken_then_continued(qapp, tmp_path, monkeypatch):
    """소진으로 다시 연 창이 다른 창에 가려져 글을 못 읽으면 손 안 쓸 때 잠깐 앞으로 가져와
    비차단 QTimer 로 읽고 이어 간다 — 2초 뒤 깨워 5초 간격으로 다시(ISSUE-056·179)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    logs, done, fronts = [], [], []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    try:
        now = 1000.0
        chat_url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat_url}}
        mgr.pending_continue["Profile 1"] = now + 180
        mgr._resume_opened_at["Profile 1"] = now - 3.0
        mgr.pending_send.add("Profile 1")
        monkeypatch.setattr(cp.time, "time", lambda: now)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 555)
        monkeypatch.setattr(cp.quiet_view, "show", lambda hwnd: fronts.append(hwnd) or True)
        monkeypatch.setattr(cp.quiet_view, "hide", lambda hwnd: fronts.append(("back", hwnd)))
        monkeypatch.setattr(cp, "activate", lambda hwnd: pytest.fail("창을 앞으로 꺼냄(ISSUE-209)"))
        monkeypatch.setattr(cp, "page_url", lambda _h: chat_url)
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        reads = iter([None, {"messages": [{"who": "나", "text": "해 줘"}], "streaming": False}])
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: next(reads))
        monkeypatch.setattr(mgr, "continue_interrupted", lambda hwnd, send=True: done.append((hwnd, send)))

        mgr.check_pending_continue(701)   # 글을 못 읽음 → 비차단 깨우기 시작
        assert 701 in mgr._resume_waking and fronts == [701]
        mgr._wake_poll_tick(701)
        mgr._wake_poll_tick(701)
        assert fronts == [701, ("back", 701)]   # 앞으로 꺼내지 않고 그렸다가 되돌림
        assert done == [(701, True)] and "Profile 1" not in mgr.pending_continue
        assert mgr.replies[701]["status"] == "보낸 뒤 대기"
        assert logs[-1][0] == "소진으로 연 창 깨워 읽기 (ISSUE-179)" and "읽고 이어 감" in logs[-1][1][0]

        # 앞으로 가져와도 못 읽으면 5초 안에는 다시 안 뺏고, 5초 뒤에는 다시 깨운다
        mgr.pending_continue["Profile 1"] = now + 180
        mgr._resume_opened_at["Profile 1"] = now - 3.0
        mgr._resume_wake_at.pop("Profile 1", None)
        mgr.replies.pop(701, None)
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: None)
        fronts.clear()
        mgr.check_pending_continue(701)
        for _ in range(cp.RESUME_WAKE_MAX_POLLS):
            mgr._wake_poll_tick(701)
        mgr.check_pending_continue(701)
        assert fronts.count(701) == 1 and "못 읽음" in logs[-1][1][0]
        now += 6.0
        mgr.check_pending_continue(701)
        assert fronts.count(701) == 2
        mgr._finish_wake(701, None, "정리")
    finally:
        mgr.close()


def test_spent_resume_waits_for_close_record_resume_time(qapp, tmp_path, monkeypatch):
    """소진 일괄 이어서는 대기시간이 돌아온 것만: pauses.json 기록이 없어도 닫을 때 적은 풀리는 시각이 남았으면 안 엶(ISSUE-057)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now = cp.datetime.now()
        later = (now + cp.timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.cfg["closed_states"] = {
            "acct:a@example.com": {"state": "interrupted", "at": now.isoformat(), "resume": later, "url": ""},
            "acct:b@example.com": {"state": "done", "at": now.isoformat(), "resume": "", "url": ""}}
        assert [k for k, _u, _r in mgr.spent_targets()] == ["Profile 2"]
        assert mgr.spent_waiting("Profile 1") and not mgr.spent_waiting("Profile 2")
        opened = []
        monkeypatch.setattr(mgr, "resume_accounts", lambda items, continue_interrupted: opened.append(items))
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        mgr.dashboard.actions.put({"action": "resume", "key": "Profile 1", "hwnd": 0})
        mgr.handle_dashboard_actions()
        assert opened == []   # 카드 [열고 이어서]도 아직 대기 중이면 안 엶
        assert [k for k, _u, _r in mgr.spent_targets(now + cp.timedelta(hours=2))] == ["Profile 1", "Profile 2"]
    finally:
        mgr.dashboard = None
        mgr.close()


def test_stalled_answer_window_is_woken_and_reread(qapp, tmp_path, monkeypatch):
    """'답하는 중'으로 10분 넘게 그대로인 창은 앞으로 꺼내지 않고 다시 그리게 해서 읽는다(ISSUE-209) — 가려진 창은 답이 끝나도
    화면이 안 바뀌다가 보이면 그려짐(12-04 교사: "새로고침이 아니라 내가 화면을 보면 나온다", ISSUE-061). 새로고침은 안 함.
    창마다 15분에 한 번."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat_url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat_url}}
        clock = [10_000.0]
        monkeypatch.setattr(cp.time, "time", lambda: clock[0])
        monkeypatch.setattr(cp.time, "sleep", lambda s: None)
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99)
        monkeypatch.setattr(cp, "page_url", lambda hwnd: chat_url)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 555)
        fronts = []
        monkeypatch.setattr(cp, "activate", lambda hwnd: pytest.fail("창을 앞으로 꺼냄(ISSUE-209)"))

        def quiet_read(hwnd, reader, done, **_kw):
            fronts.append(hwnd)
            return reader()
        monkeypatch.setattr(cp.quiet_view, "read", quiet_read)
        pool = cp.QThreadPool.globalInstance()

        def settle():   # 뒤 스레드가 읽고 신호가 화면에 닿을 때까지
            pool.waitForDone(5000)
            qapp.processEvents()
        chat = {"messages": [{"who": "Claude", "text": "…", "when": "12분 전"}, {"who": "나", "text": "동의 시작", "when": ""}],
                "streaming": True, "stream_sig": "0:"}
        done = {"messages": chat["messages"] + [{"who": "Claude", "text": "다 했습니다.", "when": "방금"}], "streaming": False}
        shown = [chat]   # 앞으로 가져왔을 때 보이는 화면
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: shown[0])

        mgr.update_reply(701, chat)
        mgr.check_stalled_wake(701)
        assert fronts == []                       # 아직 지켜본 시간이 짧음(오래 도는 명령일 수 있음)
        clock[0] += 5 * 60
        mgr.update_reply(701, dict(chat))
        mgr.check_stalled_wake(701)               # 그려도 그대로 → 정말 도는 중, 새로고침 안 함
        settle()
        assert fronts == [701] and "정말 도는 중" in mgr.dashboard_log[-1]["text"]
        clock[0] += 10 * 60
        mgr.update_reply(701, dict(chat))
        mgr.check_stalled_wake(701)
        assert fronts == [701]                    # 15분 안에는 다시 안 함
        clock[0] += 6 * 60
        shown[0] = done                           # 가려져 안 그려졌던 끝난 답 — 보이면 나옴
        mgr.check_stalled_wake(701)
        settle()
        assert fronts == [701, 701] and mgr.replies[701]["status"] == "끝남"
        assert "다시 그려 읽음" in mgr.dashboard_log[-1]["text"]
        clock[0] += 60 * 60
        mgr.check_stalled_wake(701)
        assert fronts == [701, 701]               # 끝난 창은 안 함
    finally:
        mgr.close()


def test_state_log_and_preview_grid(qapp, tmp_path, monkeypatch):
    """1분마다 창별 상태 기록, 10분마다 미리보기 모음 그림(ISSUE-064) — 시험에선 tmp 폴더."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")
        item = QListWidgetItem()
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "item": item}}
        mgr.replies = {701: {"status": "끝남", "chat": {"messages": [{"who": "Claude", "text": "다 했습니다."}]}}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: "대화 - Claude - Chrome")
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda hwnd: False)
        limit = time.monotonic() + 5
        while getattr(mgr, "_state_log_job", None) is not None and time.monotonic() < limit:   # 켤 때 적던 것이 끝나야 새로 적음
            qapp.processEvents(); time.sleep(0.01)
        mgr.browser_info = {"Chrome": {"flags": False, "since": "12-01 17:35", "how": "작업 표시줄"}}
        root = tmp_path / "state2"   # 매니저를 만들 때 이미 한 번 적으므로 새 기록 폴더로
        mgr.state_log = cp.state_log.StateLog(root)
        mgr._state_log_at = mgr._preview_at = 0.0
        t = cp.time.time()
        mgr.log_state(t)
        while mgr._state_log_job is not None and time.monotonic() < limit:   # 쓰기는 뒤에서(ISSUE-252)
            qapp.processEvents(); time.sleep(0.01)
        rec = json.loads(next(root.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()[0])
        assert rec["w"]["Profile 1"]["status"] == "끝남" and rec["browsers"]["Chrome"].startswith("그리기 꺼짐 · 12-01 17:35")
        assert len(list((root / "previews").glob("*.jpg"))) == 1
        mgr.log_state(t + 30)   # 1분 안에는 다시 안 함
        assert len(next(root.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()) == 1
        assert "Ctrl+Shift+Q" in cp.render_note(mgr.browser_info) and cp.render_note({"Chrome": {"flags": True}}) == ""
    finally:
        mgr.close()


def test_summary_title_only_for_allowed_groups(qapp, tmp_path, monkeypatch):
    """요약 제목은 '요약 허용' 그룹에서만 Gemini 로 보내고, 제안만 한다(ISSUE-037)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")
        chat = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat},
                       702: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat}}
        mgr.replies = {701: {"status": "끝남", "chat": {"messages": [{"who": "나", "text": "현황판 만들자"}]}},
                       702: {"status": "끝남", "chat": {"messages": [{"who": "나", "text": "학생 상담"}]}}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"지금 이름 {hwnd} - Claude - Chrome")
        sent = []
        monkeypatch.setattr(cp.chat_summary, "suggest_title",
                            lambda messages, **kw: (sent.append(messages) or ("T19 현황판 만들기", "")))

        assert not mgr.summary_allowed("Profile 1")   # 기본 꺼짐
        assert mgr.suggest_chat_title(701) == "지금 이름 701" and sent == []
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
        mgr.set_summary_group("깃허브", True)
        assert mgr.cfg["summary_groups"] == ["깃허브"]
        assert mgr.suggest_chat_title(701) == "T19 현황판 만들기"
        assert mgr.suggest_chat_title(702) == "지금 이름 702"   # 미분류 그룹은 보내지 않음
        assert len(sent) == 1

        mgr.request_title_suggestion(701)   # 현황판: 뒤에서 만들고 카드에 제안
        for t in cp.threading.enumerate():
            if t.name == "chat-title-summary":
                t.join(5)
        mgr.request_title_suggestion(702)
        cards = {c["key"]: c for g in mgr.dashboard_state()["groups"] for c in g["cards"]}
        assert cards["Profile 1"]["can_suggest"] and cards["Profile 1"]["suggestion"] == {"title": "T19 현황판 만들기"}
        assert not cards["Profile 2"]["can_suggest"] and "꺼져" in cards["Profile 2"]["suggestion"]["error"]
        assert len(sent) == 2

        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        mgr.dashboard.actions.put({"action": "dismiss", "key": "Profile 1", "hwnd": 701})
        mgr.handle_dashboard_actions()
        assert 701 not in mgr.title_suggestions
    finally:
        mgr.dashboard = None
        mgr.close()


def test_close_state_classification():
    assert cp.close_state(None) == "unknown"
    assert cp.close_state({"streaming": True, "messages": [{"who": "Claude", "text": "쓰는 중"}]}) == "interrupted"
    assert cp.close_state({"streaming": False, "messages": [{"who": "나", "text": "해 줘"}]}) == "interrupted"
    assert cp.close_state({"streaming": False, "messages": [{"who": "Claude", "text": "A 로 할까요, B 로 할까요?"}]}) == "asking"
    assert cp.close_state({"streaming": False, "messages": [{"who": "Claude", "text": "다 했습니다."}]}) == "done"


def test_paused_close_remembers_state_and_resumes_interrupted(qapp, tmp_path, monkeypatch):
    """일시 중지 일괄 닫기 때 상태를 적어 두고, 풀린 뒤 중단된 것만 '② 계속'을 한 번 보낸다(ISSUE-039)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        chat2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
                       702: {"key": "Profile 1", "folder": "Profile 1", "chat_url": None},
                       703: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2}}
        mgr.replies = {701: {"status": "일시 중지", "chat": {"streaming": False, "messages": [{"who": "나", "text": "구현해 줘"}]}},
                       703: {"status": "일시 중지", "chat": {"streaming": False, "messages": [{"who": "Claude", "text": "다 했습니다."}]}}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"대화 {hwnd} - Claude - Chrome")
        monkeypatch.setattr(mgr, "paused_windows", lambda now_dt=None: [701, 702, 703])
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
        closed, logged, read = [], [], []
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, lines)))
        # 20초 읽기로 못 읽은 창(702)은 닫기 직전에 한 번 읽는다
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: read.append(hwnd) or {
            "streaming": False, "messages": [{"who": "Claude", "text": "A 로 할까요, B 로 할까요?"}]})
        records = {h: mgr.window_close_record(h) for h in (701, 702)}
        assert read == [702] and records[702]["state"] == "asking" and records[702]["how"] == "닫기 직전 읽기"
        assert records[701]["how"] == "20초 읽기"
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: None)   # claude.ai 탭이 아니면 그대로 모름
        assert mgr.window_close_record(702)["state"] == "unknown" and mgr.window_close_record(702)["how"] == "읽은 대화 없음"

        mgr.close_paused_windows()
        assert closed == [701, 702, 703]
        states = mgr.cfg["closed_states"]
        assert states["acct:a@example.com"]["state"] == "interrupted"   # 창 둘 중 '중단됨'을 남김
        assert states["acct:a@example.com"]["url"] == chat1 and states["acct:a@example.com"]["title"] == "대화 701"
        assert states["acct:b@example.com"]["state"] == "done"
        assert logged and logged[-1][0] == "일시 중지 일괄 닫기" and len(logged[-1][1]) == 3   # 닫은 창마다 한 줄
        assert any("중단됨" in x and "20초 읽기" in x for x in logged[-1][1])

        assert set(states["acct:a@example.com"]) >= {"resume", "group", "how"}   # 소진 기록(ISSUE-052)

        mgr.windows = {}   # 닫힌 뒤 현황판: 소진으로 닫은 계정은 모두 ⏸ 칸, 풀렸으면 '열고 이어서'
        state = mgr.dashboard_state()
        cards = {c["key"]: c for g in state["groups"] for c in g["cards"]}
        assert cards["Profile 1"]["can_resume"] and cards["Profile 1"]["closed"]["label"] == "중단됨"
        assert cards["Profile 2"]["can_resume"] and cards["Profile 2"]["closed"]["label"] == "답 받음"
        assert cards["Profile 1"]["kind"] == cards["Profile 2"]["kind"] == "stopped"
        assert state["spent"] == 2 and state["todo"][0].get("resume_all") == 2
        assert [k for k, _u, _r in mgr.spent_targets()] == ["Profile 1", "Profile 2"]   # 중단됨 먼저

        launched = []
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)   # 현황판 '한꺼번에 열고 이어서'
        mgr.dashboard.actions.put({"action": "resume_all", "key": "", "hwnd": 0})
        mgr.handle_dashboard_actions()
        mgr.dashboard = None
        # pc_limits 안이면 한꺼번에 연다(ISSUE-179). '다 했습니다' 만으로는 끝났다는 증거가 아니라 하던 대화로(ISSUE-196)
        assert launched == [("Profile 1", chat1, True), ("Profile 2", chat2, True)]
        assert set(mgr.pending_continue) == {"Profile 1", "Profile 2"}
        assert mgr.pending_send == {"Profile 1"}   # '계속' 말은 중단됐던 것만
        mgr._resume_finish("Profile 1", "단추 누름")
        mgr._resume_finish("Profile 2", "이어 갈 것 없음")
        qapp.processEvents()
        assert mgr.resume_session is None
        # 열기만으로는 기록을 안 지움 — '계속'을 누른 뒤에 다시 열림(ISSUE-077). 막 시도한 것은 10분 동안 목록에서 빠짐
        assert not any(r.get("opened") for r in mgr.cfg["closed_states"].values())
        assert all(r.get("tried") for r in mgr.cfg["closed_states"].values())
        assert mgr.spent_targets() == [] and mgr.closed_state("Profile 1") is not None
        assert [k for k, _u, _r in mgr.spent_targets(cp.datetime.now() + cp.timedelta(minutes=11))] == ["Profile 1", "Profile 2"]
        assert any(t == "소진된 것 모두 이어서" for t, _ in logged)

        continued = []
        monkeypatch.setattr(mgr, "run_group_mode", lambda mode, targets=None, quiet=False, **_kwargs:
                            continued.append((mode, targets, quiet)) or (["계속 누름"], []))
        mgr.windows = {801: {"key": "Profile 1", "folder": "Profile 1", "chat_url": None}}
        mgr.replies = {}
        mgr.pending_continue["Profile 1"] = time.time() + 300  # 이전 차례가 끝난 뒤 이어서 처리할 계정을 모의
        mgr.check_pending_continue(801)   # 아직 대화를 못 읽음 → 기다림
        assert "Profile 1" in mgr.pending_continue
        mgr.windows[801]["chat_url"] = chat1
        mgr.replies = {801: {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "구현해 줘"}]}}}
        mgr.check_pending_continue(801)
        qapp.processEvents()
        assert continued == [("continue", [801], True)] and not mgr.pending_continue
        assert not mgr.pending_send
        assert mgr.closed_state("Profile 1") is None and mgr.closed_state("Profile 2") is not None   # 보낸 것만 다시 열림

        # 끝남으로 닫았던 창(Profile 2): 말은 안 보내고 '계속'·'다시 시도' 단추만 있으면 누름(ISSUE-053)
        clicks, notes = [], []
        monkeypatch.setattr(cp, "auto_click_once", lambda h, names: clicks.append((h, tuple(names))) or "다시 시도")
        monkeypatch.setattr(mgr, "notify", lambda title, text: notes.append(text))
        mgr.windows[802] = {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2}
        mgr.replies[802] = {"status": "답 받음", "chat": {"messages": [{"who": "Claude", "text": "다 했습니다."}]}}
        mgr.pending_continue["Profile 2"] = time.time() + 300
        mgr.check_pending_continue(802)
        qapp.processEvents()
        assert continued == [("continue", [801], True)]   # run_group_mode 는 안 부름
        assert [h for h, _n in clicks] == [802] and "'다시 시도'" in notes[-1] and not mgr.pending_continue
        assert logged[-1][0] == "소진으로 연 창 단추" and "'다시 시도' 누름" in logged[-1][1][0]
        assert mgr.closed_state("Profile 2") is None

        # 끝남으로 기록됐어도 다시 열어 읽은 대화가 내 메시지로 끝나면(답 못 받음) '계속' 말까지
        mgr.pending_continue["Profile 2"] = time.time() + 180
        mgr.replies[802] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "해 줘"}]}}
        mgr.check_pending_continue(802)
        qapp.processEvents()
        assert continued[-1] == ("continue", [802], True)
    finally:
        mgr.close()


def test_spent_recorded_when_seen_and_resumed_open_or_closed(qapp, tmp_path, monkeypatch):
    """소진을 본 순간 기록 → 어떻게 닫든 풀리면 '이어서'에 남고, 열린 창은 그 자리에서 이어 감(ISSUE-077)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        chat9 = "https://claude.ai/chat/99999999-9999-9999-9999-999999999999"
        sid1, sid2 = mgr.sid("Profile 1"), mgr.sid("Profile 2")
        now = cp.datetime.now()
        later = (now + cp.timedelta(hours=1)).isoformat(timespec="minutes")
        logged = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, lines)))
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"대화 {hwnd} - Claude - Chrome")
        monkeypatch.setattr(mgr, "save_pauses", lambda: None)
        mgr.windows = {801: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
                       802: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat9}}
        mgr.replies = {801: {"status": "일시 중지", "chat": {"streaming": True, "messages": [{"who": "Claude", "text": "쓰다가"}]}},
                       802: {"status": "일시 중지", "chat": {"streaming": False, "messages": [{"who": "Claude", "text": "끝"}]}}}
        mgr.pauses = {sid1: {"resume": later, "text": "한도", "kind": "pause"},
                      sid2: {"resume": later, "text": "한도", "kind": "pause"}}
        mgr.note_spent(801)
        mgr.note_spent(802)
        rec1 = mgr.closed_state("Profile 1")
        assert rec1["state"] == "interrupted" and rec1["how"] == "소진 감지" and rec1["resume"] == later
        assert logged[0][0] == "소진 기록"
        mgr.note_spent(801)   # 같은 소진을 또 봐도 그대로
        assert mgr.closed_state("Profile 1") is rec1

        # 일시 중지 중엔 '일을 이어 갔다'로 안 봄 — 잘려 끝난 답의 마지막 모습만 적어 둠
        rec1["at"] = (now - cp.timedelta(minutes=10)).isoformat(timespec="minutes")
        mgr.drop_stale_close_record("Profile 1", {"streaming": False, "messages": [{"who": "Claude", "text": "쓰다가 잘림"}]}, chat1)
        assert mgr.closed_state("Profile 1") and rec1["last"] == "쓰다가 잘림"
        assert mgr.spent_open_targets() == [] and mgr.spent_targets() == []   # 아직 대기 중

        # 풀림. Profile 1 은 그냥 닫혔고(X), Profile 2 는 다른 대화를 보는 채 열려 있음
        mgr.pauses = {}
        for r in mgr.cfg["closed_states"].values():
            r["resume"] = (now - cp.timedelta(minutes=1)).isoformat(timespec="minutes")
        mgr.windows = {802: {**mgr.windows[802], "chat_url": "https://claude.ai/chat/88888888-8888-8888-8888-888888888888"}}
        assert [k for k, _u, _r in mgr.spent_targets()] == ["Profile 1"]
        assert [(k, h) for k, h, _u, _r in mgr.spent_open_targets()] == [("Profile 2", 802)]
        assert mgr.spent_count() == 2
        launched, idle = [], []
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        monkeypatch.setattr(mgr, "when_idle", lambda hwnd, fn: idle.append(hwnd))
        shown = []
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, seconds=6: shown.append(text))
        monkeypatch.setattr(cp.QMessageBox, "question", lambda *a, **k: pytest.fail("띠에서는 묻지 않는다(ISSUE-196)"))
        assert mgr.resume_spent_from_band() == 2
        assert len(shown) == 1 and shown[0].startswith("▶ 이어서 2개")
        assert launched == [("Profile 1", chat1, True)] and idle == [802]   # 닫힌 건 열고, 열린 창은 기록 대화로 옮김
        assert mgr.pending_send == {"Profile 1"} and set(mgr.pending_continue) == {"Profile 1", "Profile 2"}
        assert mgr.spent_count() == 0   # 막 시도한 것은 거듭 안 엶

        # 아직 다른 대화를 보는 중이면 누르지 않음 → 기록 대화가 뜨면 단추
        clicks = []
        monkeypatch.setattr(cp, "auto_click_once", lambda h, names: clicks.append(h) or "계속")
        monkeypatch.setattr(mgr, "notify", lambda *a, **k: None)
        mgr.check_pending_continue(802)
        qapp.processEvents()
        assert clicks == [] and "Profile 2" in mgr.pending_continue
        mgr.windows[802]["chat_url"] = cp.extract_chat_url(mgr.cfg["closed_states"][sid2]["url"])
        mgr.check_pending_continue(802)
        qapp.processEvents()
        assert clicks == [802] and mgr.closed_state("Profile 2") is None   # 누른 뒤 다시 열림
        assert mgr.closed_state("Profile 1") is not None   # 아직 안 이어 간 것은 남음
    finally:
        mgr.close()


def test_todo_returned_lines_bundle_and_skip_working_or_paused(qapp, tmp_path, monkeypatch):
    """'다시 쓸 수 있어요'·❓ 는 현황판이 한 줄로 묶도록 표시, 답하는 중·또 멈춘 계정은 빼고, 답하는 것을 보면 치운다(ISSUE-078).
    이을 일이 남은 계정만 — 끝난 대화·사흘 넘게 지난 기록은 할 일이 아니다(ISSUE-232, 162)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid1, sid2 = mgr.sid("Profile 1"), mgr.sid("Profile 2")
        now = cp.datetime.now()
        at = (now - cp.timedelta(hours=2)).isoformat(timespec="minutes")
        mgr.cfg["returned_pauses"].update({sid1: {"url": "u1", "at": at}, sid2: {"url": "u2", "at": at}})
        mgr.cfg["returned_handled"] = []
        mgr.windows = {}
        history = mgr.cfg.setdefault("chat_history", {})
        history[sid1], history[sid2] = {"u1": {"status": "끝남"}}, {"u2": {"status": "일시 중지"}}
        assert [t["key"] for t in mgr.dashboard_state()["todo"] if t.get("bundle") == "returned"] == ["Profile 2"]
        history[sid1]["u1"]["status"] = "보낸 뒤 대기"
        mgr.cfg["returned_pauses"][sid1]["at"] = (now - cp.timedelta(days=8)).isoformat(timespec="minutes")
        assert [t["key"] for t in mgr.dashboard_state()["todo"] if t.get("bundle") == "returned"] == ["Profile 2"]
        mgr.cfg["returned_pauses"][sid1]["at"] = at
        rows = [t for t in mgr.dashboard_state()["todo"] if t.get("bundle") == "returned"]
        assert {t["key"] for t in rows} == {"Profile 1", "Profile 2"} and all(t["who"] for t in rows)

        mgr.pauses = {sid2: {"resume": (now + cp.timedelta(hours=1)).isoformat(timespec="minutes"), "text": "한도", "kind": "pause"}}
        rows = [t for t in mgr.dashboard_state()["todo"] if t.get("bundle") == "returned"]
        assert [t["key"] for t in rows] == ["Profile 1"]   # 또 멈춘 것은 ⏸ 칸에만

        monkeypatch.setattr(mgr, "save", lambda *a, **k: None)
        mgr.note_returned_worked("Profile 2")   # 아직 멈춤이면 그대로
        assert sid2 not in mgr.cfg["returned_handled"]
        mgr.note_returned_worked("Profile 1")
        assert sid1 in mgr.cfg["returned_handled"]
        assert not [t for t in mgr.dashboard_state()["todo"] if t.get("bundle") == "returned"]
    finally:
        mgr.close()


def test_auto_close_paused_windows_toggle(qapp, tmp_path, monkeypatch):
    """'일시 중지 창 자동 닫기'(ISSUE-079): 켜면 일시 중지를 본 지 1분 뒤 기록하고 닫는다 — 일 그룹 창만, 앞 창·치는 중엔 미룸."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1"], "깃허브")   # Profile 2 는 미분류(개인 브라우징) — 안 닫음
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        later = (cp.datetime.now() + cp.timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {mgr.sid("Profile 1"): {"resume": later, "text": "한도", "kind": "pause"},
                      mgr.sid("Profile 2"): {"resume": later, "text": "한도", "kind": "pause"}}
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
                       702: {"key": "Profile 2", "folder": "Profile 2", "chat_url": None}}
        mgr.replies = {701: {"status": "일시 중지", "chat": {"messages": [{"who": "나", "text": "구현해 줘"}]}}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"대화 {hwnd} - Claude - Chrome")
        closed, logged = [], []
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, lines)))
        monkeypatch.setattr(mgr, "notify", lambda *a, **k: None)
        idle = {"s": 100.0}
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["s"])
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 0)

        mgr.auto_close_paused(1000.0)   # 꺼져 있으면 아무것도
        assert not closed and not mgr._paused_since
        mgr.auto_close_box.setChecked(True)
        assert mgr.cfg["auto_close_paused"] is True   # 공유 설정에 저장
        mgr.auto_close_paused(1000.0)
        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER - 1)
        assert not closed   # 아직 1분 안 됨
        idle["s"] = 1.0
        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER)
        assert not closed   # 사람이 치는 중
        idle["s"] = 100.0
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 701)
        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER)
        assert not closed   # 보고 있는 창
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 0)
        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER)
        assert closed == [701]   # 미분류 702 는 그대로
        rec = mgr.closed_state("Profile 1")
        assert rec["state"] == "interrupted" and rec["url"] == chat1 and rec["resume"] == later
        assert logged[-1][0] == "일시 중지 자동 닫기"

        mgr.dashboard = cp.dashboard.DashboardServer(port=0)   # 현황판 단추로 끄기
        assert mgr.dashboard_state()["auto_close"] is True
        mgr.dashboard.actions.put({"action": "auto_close", "key": "", "hwnd": 0, "on": False})
        mgr.handle_dashboard_actions()
        mgr.dashboard = None
        assert not mgr.auto_close_box.isChecked() and mgr.cfg["auto_close_paused"] is False
    finally:
        mgr.dashboard = None
        mgr.close()


def test_unpainted_window_keeps_last_read_and_is_woken_before_close(qapp, tmp_path, monkeypatch):
    """가려져 안 그려진 창(메시지 칸만 있고 글 0)의 빈 읽기는 앞서 읽은 대화를 덮지 않고, 그래도 못 읽어 '모름'이면
    자동 닫기 전에 한 번 깨워 읽은 뒤 닫는다(ISSUE-082, 12-09 163·166·171·172·1427·174 가 모두 '모름')."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.move_profiles_to_group(["Profile 1", "Profile 2"], "깃허브")
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        chat2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
        later = (cp.datetime.now() + cp.timedelta(hours=1)).isoformat(timespec="minutes")
        mgr.pauses = {mgr.sid(k): {"resume": later, "text": "한도", "kind": "pause"} for k in ("Profile 1", "Profile 2")}
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
                       702: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2}}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: f"대화 {hwnd} - Claude - Chrome")
        monkeypatch.setattr(mgr, "remember_claude", lambda hwnd: None)
        blank = {"messages": [], "streaming": False, "stream_sig": "", "blank": 10}
        assert cp.unpainted_chat(blank) and not cp.unpainted_chat({"messages": [], "streaming": False})

        # 701: 앞서 읽은 대화가 있으면 빈 읽기가 와도 그대로 → '중단됨'
        mgr.update_reply(701, {"messages": [{"who": "나", "text": "구현해 줘"}], "streaming": False})
        mgr.update_reply(701, blank)
        assert mgr.replies[701]["chat"]["messages"] and mgr.replies[701]["sleeping"]
        # 702: 한 번도 못 읽음
        mgr.update_reply(702, blank)

        closed, logged, fronts = [], [], []
        reads = {701: blank, 702: blank}
        monkeypatch.setattr(cp, "read_messages", lambda hwnd: reads[hwnd])
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, lines)))
        monkeypatch.setattr(mgr, "notify", lambda *a, **k: None)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 100.0)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 555)
        monkeypatch.setattr(cp.quiet_view, "show", lambda hwnd: fronts.append(hwnd) or True)
        monkeypatch.setattr(cp.quiet_view, "hide", lambda hwnd: fronts.append(("back", hwnd)))
        monkeypatch.setattr(cp, "activate", lambda hwnd: pytest.fail("창을 앞으로 꺼냄(ISSUE-209)"))
        monkeypatch.setattr(cp.time, "sleep", lambda s: None)
        mgr.auto_close_box.setChecked(True)

        def woken_read(hwnd):   # 앞으로 가져오면 그려짐
            return {"messages": [{"who": "Claude", "text": "다 했습니다."}], "streaming": False, "blank": 0}                 if fronts and fronts[-1] == hwnd else blank
        monkeypatch.setattr(cp, "read_messages", woken_read)

        mgr.auto_close_paused(1000.0)
        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER)
        assert closed == [701]   # 701 은 앞서 읽은 대화로 바로 닫고, 702 는 깨워 읽기만
        assert fronts == [702, ("back", 702)]
        woke = [x for x in logged if not x[0].startswith("설정 ")]   # 설정 바뀜 기록(ISSUE-100)은 빼고
        assert woke[0][0] == "닫기 전 깨워 읽기" and "메시지 1개" in woke[0][1][0]
        assert mgr.closed_state("Profile 1")["state"] == "interrupted"
        assert "앞서 읽은 대화" in mgr.closed_state("Profile 1")["how"]

        mgr.auto_close_paused(1000.0 + cp.AUTO_CLOSE_AFTER + 1)   # 다음 차례: 읽은 대화로 닫음
        assert closed == [701, 702] and mgr.closed_state("Profile 2")["state"] == "done"
        assert fronts.count(702) == 1   # 창마다 한 번만 깨움
    finally:
        mgr.close()


def test_codex_score_scrubber_drag_wheel_and_date(qapp, tmp_path, monkeypatch):
    """코덱스 칸 한 줄: 왼쪽 막대를 눌러·끌어 0~100(5씩), 휠 1씩, 오른쪽은 날짜, 여러 줄 고르면 모두(ISSUE-080)."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.resize(1400, 700)
        mgr.show()
        mgr.tree.setColumnWidth(cp.CODEX_COL, 150)
        qapp.processEvents()
        items = {it.data(0, cp.ROLE): it for it in mgr.profile_items()}
        p1, p2 = items["Profile 1"], items["Profile 2"]
        mgr.tree.scrollToItem(p1)
        qapp.processEvents()
        rect = mgr.tree.visualRect(mgr.tree.indexFromItem(p1, cp.CODEX_COL))
        bar = cp.CodexScoreDelegate.bar_rect(rect)
        y = bar.center().y()
        assert cp.CodexScoreDelegate.value_at(rect, bar.left()) == 0
        assert cp.CodexScoreDelegate.value_at(rect, bar.right() + 1) == 100
        assert cp.CodexScoreDelegate.value_at(rect, bar.left() + bar.width() // 2) == 50

        vp = mgr.tree.viewport()
        QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(bar.left() + bar.width() // 4, y))
        assert p1.data(cp.CODEX_COL, cp.SCORE_ROLE) == 25   # 누른 자리 값이 바로
        QTest.mouseMove(vp, QPoint(bar.left() + bar.width() * 7 // 10, y))
        QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(bar.left() + bar.width() * 7 // 10, y))
        assert mgr.cfg["quota_scores"]["Profile 1"] == 70
        assert mgr._score_timer.isActive()   # 손 멈춘 뒤 저장
        mgr._score_timer.timeout.emit()
        assert p1.data(cp.CODEX_COL, cp.SCORE_ROLE) == 70 and p1.text(cp.CODEX_COL) == ""   # 칸 글은 날짜만

        # 그냥 휠은 트리 스크롤 — 막대 위에서도 값이 안 바뀐다. Ctrl+휠일 때만 1씩(ISSUE-099)
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QWheelEvent
        ev_plain = QWheelEvent(QPointF(bar.center()), QPointF(vp.mapToGlobal(bar.center())), QPoint(0, 0), QPoint(0, 120),
                               Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        mgr.tree.wheelEvent(ev_plain)
        assert p1.data(cp.CODEX_COL, cp.SCORE_ROLE) == 70
        assert mgr.cfg["quota_scores"]["Profile 1"] == 70

        ev_ctrl = QWheelEvent(QPointF(bar.center()), QPointF(vp.mapToGlobal(bar.center())), QPoint(0, 0), QPoint(0, 120),
                              Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False)
        mgr.tree.wheelEvent(ev_ctrl)
        assert p1.data(cp.CODEX_COL, cp.SCORE_ROLE) == 71
        assert mgr.cfg["quota_scores"]["Profile 1"] == 71

        # 여러 줄을 골라 두고 그중 하나를 끌면 모두
        mgr.tree.clearSelection()
        p1.setSelected(True)
        p2.setSelected(True)
        QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(bar.left() + 1, y))
        assert mgr.cfg["quota_scores"]["Profile 1"] == mgr.cfg["quota_scores"]["Profile 2"] == 0
        assert p1.isSelected() and p2.isSelected()   # 막대 누르기는 선택을 안 바꿈

        # 날짜가 있으면 오른쪽에, 사용 불가면 막대 없음
        mgr.set_quota_pause(["Profile 1"], "codex", True)
        mgr._score_timer.timeout.emit()
        assert p1.text(cp.CODEX_COL).startswith("⏸ ") and p1.data(cp.CODEX_COL, cp.SCORE_ROLE) == 0
        mgr.tree.viewport().repaint()   # 그리기가 터지지 않는지
    finally:
        mgr.close()


def test_tree_shows_spent_chat_then_lifted_mark_until_continued(qapp, tmp_path, monkeypatch):
    """매니저 '작업·상태' 칸: 멈춘 동안 '⏸풀림 「대화」', 풀린 뒤 '↺소진→풀림 「대화」'(청록)+이름 칸 빨간 점, 이어 가면 사라짐(ISSUE-081)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now = cp.datetime.now()
        later = now + cp.timedelta(hours=1)
        sid = mgr.sid("Profile 1")
        mgr.cfg["closed_states"][sid] = {"state": "interrupted", "url": "", "title": "매매일지 정리", "last": "",
                                         "at": (now - cp.timedelta(hours=4)).isoformat(timespec="minutes"),
                                         "how": "소진 감지", "resume": later.isoformat(timespec="minutes"), "group": "", "pc": "PC"}
        p1 = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == "Profile 1")
        mgr.refresh_work(cp.time.time())
        assert f"⏸{later:%H:%M} 「매매일지 정리」" in p1.text(2) and not p1.data(0, cp.SPENT_ROLE)

        mgr.cfg["closed_states"][sid]["resume"] = (now - cp.timedelta(minutes=5)).isoformat(timespec="minutes")
        mgr.refresh_work(cp.time.time())
        at = (now - cp.timedelta(hours=4)).strftime("%H:%M")
        assert f"↺{at} 소진→" in p1.text(2) and "「매매일지 정리」" in p1.text(2)
        assert p1.data(0, cp.SPENT_ROLE) and p1.foreground(2).color() == cp.LIFTED_COLOR
        assert "멈췄던 대화: 매매일지 정리" in p1.toolTip(2)
        mgr.tree.viewport().repaint()   # 빨간 점 그리기가 터지지 않는지

        mgr.mark_close_record_opened("Profile 1")   # 이어 감
        mgr.refresh_work(cp.time.time())
        assert "↺" not in p1.text(2) and not p1.data(0, cp.SPENT_ROLE)
    finally:
        mgr.close()


def test_tree_shows_recent_chat_when_not_spent(qapp, tmp_path, monkeypatch):
    """소진이 아니어도 '작업·상태' 칸에 그 계정이 마지막으로 연 대화 「제목」 — 닫힌 계정도(ISSUE-083). 소진 표시가 있으면 그쪽만."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid = mgr.sid("Profile 1")
        url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        p1 = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == "Profile 1")
        mgr.refresh_work(cp.time.time())
        assert "「" not in p1.text(2)   # 연 대화가 없으면 아무것도

        mgr.cfg["last_chat_urls"][sid] = url
        mgr.cfg.setdefault("chat_history", {})[sid] = {url: {"title": "홈페이지 관리 이관 작업과 남은 정리", "project": "학교",
                                                            "first": "2026-12-09T09:00", "seen": "2026-12-09T10:20"}}
        mgr.refresh_work(cp.time.time())
        assert "「홈페이지 관리 이관 작업과 남은…」" in p1.text(2)
        assert "최근 대화: 홈페이지 관리 이관 작업과 남은 정리 (프로젝트 학교) · 12/09 10:20 봄" in p1.toolTip(2)

        now = cp.datetime.now()   # 소진 기록이 있으면 소진 표시만(같은 칸에 대화 제목 둘 안 붙임)
        mgr.cfg["closed_states"][sid] = {"state": "done", "url": url, "title": "매매일지 정리", "last": "",
                                         "at": now.isoformat(timespec="minutes"), "how": "소진 감지",
                                         "resume": (now + cp.timedelta(hours=1)).isoformat(timespec="minutes"),
                                         "group": "", "pc": "PC"}
        mgr.refresh_work(cp.time.time())
        assert "「매매일지 정리」" in p1.text(2) and "홈페이지" not in p1.text(2)
    finally:
        mgr.close()


def _group_of(mgr, key):
    for it in mgr.profile_items():
        if it.data(0, cp.ROLE) == key:
            return it.parent().text(0)
    return None


def test_stale_manager_save_keeps_other_pc_group_moves(qapp, tmp_path, monkeypatch):
    """오래 켜 둔 PC 가 저장해도 다른 PC 가 그 사이 옮긴 그룹 배치를 지우지 않는다(ISSUE-033)."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
        {"name": "깃허브", "profiles": []}]})
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        other = json.loads(config.read_text(encoding="utf-8"))   # 다른 PC: b 를 깃허브로
        other["groups"][0]["profiles"].remove("acct:b@example.com")
        other["groups"][1]["profiles"].append("acct:b@example.com")
        other["tags"] = {"acct:c@example.com": ["다른PC"]}
        cp.write_json_atomic(config, other)

        mgr.move_profiles_to_group(["Profile 1"], "깃허브")   # 이 PC: a 를 깃허브로(옛 화면 상태에서 저장)
        saved = json.loads(config.read_text(encoding="utf-8"))
        groups = {g["name"]: g["profiles"] for g in saved["groups"]}
        assert groups["깃허브"] == ["acct:a@example.com", "acct:b@example.com"]
        assert groups["미분류"] == ["acct:c@example.com"]
        assert saved["tags"] == {"acct:c@example.com": ["다른PC"]}

        qapp.processEvents()   # 다른 PC 변경을 화면에도 들인다
        assert _group_of(mgr, "Profile 2") == "깃허브"
        assert mgr.cfg["tags"] == {"acct:c@example.com": ["다른PC"]}
        mgr.save()   # 받아들인 뒤 저장해도 그대로
        assert json.loads(config.read_text(encoding="utf-8"))["groups"] == saved["groups"]
    finally:
        mgr.close()


@pytest.mark.parametrize("role", ["writer", "reader"])
def test_second_save_before_screen_catches_up_keeps_other_pc_groups(qapp, tmp_path, monkeypatch, role):
    """병합해 저장한 뒤 화면이 받아들이기 전에(메뉴가 열려 있으면 2초 넘게) 또 저장해도 다른 PC 변경을 되돌리지 않는다(ISSUE-219)."""
    config, mgr = _grouped_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        other = json.loads(config.read_text(encoding="utf-8"))   # 다른 PC: b 를 새 그룹 투자로, a 를 미분류로
        other["groups"] = [{"name": "미분류", "profiles": ["acct:c@example.com", "acct:a@example.com"]},
                           {"name": "투자", "profiles": ["acct:b@example.com"]}]
        cp.write_json_atomic(config, other)
        if role == "reader":
            monkeypatch.setattr(mgr, "check_writer", lambda flush=True: None)
            mgr.writer_role = False
        for _ in range(3):
            mgr.save()
        mgr.move_profiles_to_group(["Profile 3"], "깃허브")   # 받아들이기 전에 사람이 옮긴 것도 남는다
        qapp.processEvents()
        assert [_group_of(mgr, f"Profile {n}") for n in (1, 2)] == ["미분류", "투자"]
        if role == "writer":
            groups = {g["name"]: g["profiles"] for g in json.loads(config.read_text(encoding="utf-8"))["groups"]}
            assert groups["투자"] == ["acct:b@example.com"] and "acct:a@example.com" in groups["미분류"]
        else:
            assert json.loads(config.read_text(encoding="utf-8"))["groups"] == other["groups"]
            mgr.save()
            left = cp.writer_lock.read_pending(cp.writer_lock.pending_path(config, cp.writer_lock.this_pc()))
            assert left is None or "투자" in [g["name"] for g in left["ours"]["groups"]]
    finally:
        mgr.close()


def _grouped_manager(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:c@example.com"]},
        {"name": "깃허브", "profiles": ["acct:a@example.com", "acct:b@example.com"]}]})
    return config, _make_manager(tmp_path, monkeypatch)


@pytest.mark.parametrize("how", ["missing", "locked"])
def test_unreadable_shared_config_is_not_taken_as_deleted(qapp, tmp_path, monkeypatch, how):
    """저장하는 순간 파일이 잠깐 안 보이거나 잠겨도 그룹 배치를 비우거나 다른 PC 변경을 덮지 않는다(ISSUE-220)."""
    config, mgr = _grouped_manager(tmp_path, monkeypatch)
    later, wrote = [], []
    try:
        mgr.save()
        good = json.loads(config.read_text(encoding="utf-8"))
        monkeypatch.setattr(cp.time, "sleep", lambda _s: None)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: later.append((ms, fn)))
        real_write, real_read = cp.write_json_atomic, cp.config_merge.read_json
        monkeypatch.setattr(cp, "write_json_atomic", lambda p, d: (wrote.append(p), real_write(p, d)))
        if how == "missing":
            config.rename(tmp_path / "hidden.json")
        else:
            monkeypatch.setattr(cp.config_merge, "read_json", lambda p: None if p == config else real_read(p))
        for _ in range(8):   # 저장이 몰려도 다시 보기는 하나
            mgr.save()
        assert wrote == [] and [ms for ms, _fn in later] == [2000]
        # 다시 보이면 다른 PC 가 그사이 바꾼 것까지 합쳐 저장
        good["groups"][0]["profiles"], good["groups"][1]["profiles"] = [], good["groups"][1]["profiles"] + ["acct:c@example.com"]
        real_write(config, good)
        monkeypatch.setattr(cp.config_merge, "read_json", real_read)
        later.pop()[1]()
        assert json.loads(config.read_text(encoding="utf-8"))["groups"] == good["groups"]
        assert mgr._unread_saves == 0
    finally:
        mgr.close()


def test_shared_config_gone_for_good_is_written_back(qapp, tmp_path, monkeypatch):
    config, mgr = _grouped_manager(tmp_path, monkeypatch)
    later = []
    try:
        monkeypatch.setattr(cp.time, "sleep", lambda _s: None)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: later.append(fn))
        config.unlink()
        mgr.save()
        for _ in range(cp.CONFIG_READ_TRIES):
            assert not config.exists()
            later.pop(0)()
        groups = {g["name"]: g["profiles"] for g in json.loads(config.read_text(encoding="utf-8"))["groups"]}
        assert groups["깃허브"] == ["acct:a@example.com", "acct:b@example.com"]
        config.unlink()
    finally:
        mgr.close()
    assert config.exists()   # 끌 때는 미루지 않고 남긴다


def test_start_waits_for_locked_config(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    monkeypatch.setattr(cp, "CONFIG", config)
    naps = []
    monkeypatch.setattr(cp.time, "sleep", lambda s: naps.append(s) or (config.write_text('{"a": 1}', encoding="utf-8") if len(naps) == 2 else None))
    with pytest.raises(FileNotFoundError):
        cp.read_config_at_start()
    assert naps == []                      # 처음 쓰는 곳은 기다리지 않음
    cp.writer_lock.writer_path(config).write_text("{}", encoding="utf-8")
    assert cp.read_config_at_start() == {"a": 1} and len(naps) == 2
    config.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        cp.read_config_at_start()


def test_sync_from_disk_adopts_other_pc_changes_without_writing(qapp, tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
        {"name": "투자", "profiles": []}]})
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        other = json.loads(config.read_text(encoding="utf-8"))
        other["groups"] = [{"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com"]},
                           {"name": "투자", "profiles": ["acct:c@example.com"]}]
        cp.write_json_atomic(config, other)
        mgr.cfg_mtime = -1   # 파일이 바뀐 것처럼
        mgr.sync_config_from_disk()
        qapp.processEvents()
        assert _group_of(mgr, "Profile 3") == "투자"
        assert json.loads(config.read_text(encoding="utf-8")) == other
    finally:
        mgr.close()


def test_link_unsigned_profile_to_account_moves_it_to_shared_group(qapp, tmp_path, monkeypatch):
    """로그인 안 한 Edge 프로필에 아이디를 알려 주면 공유본에서 그 아이디가 있던 그룹으로 간다(ISSUE-033)."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com",
                                     "edge:Profile 9"]},
        {"name": "투자", "profiles": ["edge:acct:x@example.com"]}],
        "profile_options": {"edge:acct:x@example.com": {"keep_all_tabs": True}},
        "tags": {"edge:Profile 9": ["옛태그"]}})
    mgr = _make_manager(tmp_path, monkeypatch, with_unlinked=True)
    try:
        key = "edge:Profile 9"
        assert mgr.needs_link(key)
        item = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == key)
        assert "계정 연결" in item.toolTip(0)

        mgr.relink_profile(key, "X@Example.com")
        assert json.loads((tmp_path / "profile_links.json").read_text(encoding="utf-8")) == {key: "x@example.com"}
        assert not mgr.needs_link(key)
        assert _group_of(mgr, key) == "투자"
        assert mgr.keep_all_tabs(key)
        saved = json.loads(config.read_text(encoding="utf-8"))
        groups = {g["name"]: g["profiles"] for g in saved["groups"]}
        assert groups["투자"] == ["edge:acct:x@example.com"]
        assert key not in groups["미분류"]
        assert saved["tags"] == {"edge:acct:x@example.com": ["옛태그"]}
    finally:
        mgr.close()

    again = _make_manager(tmp_path, monkeypatch, with_unlinked=True)   # 다시 켜도 연결 유지
    try:
        assert _group_of(again, "edge:Profile 9") == "투자"
        again.relink_profile("edge:Profile 9", None)
        assert again.needs_link("edge:Profile 9")
        assert json.loads((tmp_path / "profile_links.json").read_text(encoding="utf-8")) == {}
    finally:
        again.close()


def test_change_claude_email_of_signed_in_profile_is_shared(qapp, tmp_path, monkeypatch):
    """로그인 이메일이 Claude 계정과 다른 프로필은 공유 설정에 '로그인 이메일 → Claude 계정'으로 저장해
    폴더 이름이 다른 PC 에서도 같은 계정으로 맞춰진다(ISSUE-043)."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
        {"name": "투자", "profiles": ["edge:acct:real@example.com"]}],
        "tags": {"edge:acct:ms@outlook.com": ["옛태그"]}})

    def pc_a(browser, edge):
        return {"Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
                "edge:Default": {"name": "Edge · 업무 (ms@outlook.com)", "folder": "Default", "browser": edge,
                                 "sid": "edge:acct:ms@outlook.com"}}

    def pc_b(browser, edge):   # 다른 PC: 같은 로그인 이메일이 다른 폴더에
        return {"Profile 3": {"name": "계정1", "folder": "Profile 3", "browser": browser, "sid": "acct:a@example.com"},
                "edge:Profile 4": {"name": "Edge · 업무 (ms@outlook.com)", "folder": "Profile 4", "browser": edge,
                                   "sid": "edge:acct:ms@outlook.com"}}

    mgr = _make_manager(tmp_path, monkeypatch, profiles=pc_a)
    try:
        mgr.relink_profile("edge:Default", "Real@Example.com")
        assert mgr.sid("edge:Default") == "edge:acct:real@example.com"
        assert _group_of(mgr, "edge:Default") == "투자"
        assert "🔗 real@example.com" in mgr.profile_display_name("edge:Default")
        saved = json.loads(config.read_text(encoding="utf-8"))
        assert saved["account_links"] == {"edge:acct:ms@outlook.com": "real@example.com"}
        assert saved["tags"] == {"edge:acct:real@example.com": ["옛태그"]}
        assert not (tmp_path / "profile_links.json").exists()   # 이 PC 파일에는 적지 않음
    finally:
        mgr.close()

    other = _make_manager(tmp_path, monkeypatch, profiles=pc_b, links_file="b_links.json")
    try:
        assert other.sid("edge:Profile 4") == "edge:acct:real@example.com"
        assert _group_of(other, "edge:Profile 4") == "투자"
        other.relink_profile("edge:Profile 4", None)   # 다른 PC 에서 해제해도 공유 설정에서 지워짐
        assert other.sid("edge:Profile 4") == "edge:acct:ms@outlook.com"
        assert json.loads(config.read_text(encoding="utf-8"))["account_links"] == {}
        monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_kw: None)
        other.relink_profile("edge:Profile 4", "a@example.com")   # Edge 이므로 edge:acct:a — 겹치지 않아 허용
        assert other.sid("edge:Profile 4") == "edge:acct:a@example.com"
    finally:
        other.close()


def test_set_claude_email_on_other_pc_row(qapp, tmp_path, monkeypatch):
    """'이 PC에 없음' 행도 Claude 이메일을 정하거나 지울 수 있다 — 로그인 이메일 행은 공유 account_links 에도."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
        {"name": "깃허브", "profiles": ["edge:acct:x@icloud.com", "edge:애플", "edge:Profile 8"]}],
        "tags": {"edge:acct:x@icloud.com": ["t"]}, "start_url": {"edge:애플": "https://claude.ai"}})
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.relink_foreign("edge:acct:x@icloud.com", "Real@Example.com")
        saved = json.loads(config.read_text(encoding="utf-8"))
        assert saved["account_links"] == {"edge:acct:x@icloud.com": "real@example.com"}
        groups = {g["name"]: g["profiles"] for g in saved["groups"]}
        assert groups["깃허브"][0] == "edge:acct:real@example.com"
        assert saved["tags"] == {"edge:acct:real@example.com": ["t"]}
        # 다시 바꾸면 원래 로그인 sid 기준으로 연결만 바뀐다
        mgr.relink_foreign("edge:acct:real@example.com", "other@example.com")
        assert json.loads(config.read_text(encoding="utf-8"))["account_links"] == {"edge:acct:x@icloud.com": "other@example.com"}

        mgr.relink_foreign("edge:애플", "b@example.com")   # 폴더 이름만 남은 행 → 이메일 sid 로(연결 표 없이)
        saved = json.loads(config.read_text(encoding="utf-8"))
        groups = {g["name"]: g["profiles"] for g in saved["groups"]}
        assert "edge:acct:b@example.com" in groups["깃허브"] and "edge:애플" not in groups["깃허브"]
        assert saved["start_url"]["edge:acct:b@example.com"] == "https://claude.ai"

        monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_kw: QMessageBox.StandardButton.Yes)
        mgr.forget_foreign("edge:Profile 8")
        groups = {g["name"]: g["profiles"] for g in json.loads(config.read_text(encoding="utf-8"))["groups"]}
        assert "edge:Profile 8" not in groups["깃허브"]
    finally:
        mgr.close()


def test_foreign_row_merges_into_local_profile(qapp, tmp_path, monkeypatch):
    """옛 폴더 이름 행을 이 PC 프로필 계정으로 정하면 다른 PC 행은 없어지고 이 PC 프로필 설정이 남는다."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:c@example.com"]},
        {"name": "깃허브", "profiles": ["acct:b@example.com", "애플"]}],
        "start_url": {"acct:b@example.com": "https://mine", "애플": "https://old"}})
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.relink_foreign("애플", "b@example.com")
        saved = json.loads(config.read_text(encoding="utf-8"))
        groups = {g["name"]: g["profiles"] for g in saved["groups"]}
        assert groups["깃허브"] == ["acct:b@example.com"]
        assert saved["start_url"]["acct:b@example.com"] == "https://mine"
        assert "애플" not in saved["start_url"]
    finally:
        mgr.close()


def test_launch_next_waits_for_cold_browser_first_window(qapp, tmp_path, monkeypatch):
    """꺼진 Chrome 을 켤 때 첫 창이 뜰 때까지 같은 브라우저의 다음 프로필은 기다리고, 다른 브라우저(Edge)는 먼저 띄운다 —
    켜지는 중에 들어온 요청을 Chrome 이 버려 소진 8개 중 첫 하나만 뜬 일(ISSUE-091)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.profile_info["Profile 1"]["exe"] = r"C:\Chrome\chrome.exe"
        mgr.profile_info["Profile 2"]["exe"] = r"C:\Chrome\chrome.exe"
        mgr.profile_info["Profile 3"]["exe"] = r"C:\Edge\msedge.exe"
        has_window = {"chrome.exe": False, "msedge.exe": True}
        monkeypatch.setattr(cp, "browser_has_window", lambda exe: has_window[exe])
        launched, timers = [], []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args: launched.append(args[-1]))
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append(ms))
        mgr.launch_queue = [("Profile 1", "u1", True), ("Profile 2", "u2", True), ("Profile 3", "u3", True)]

        mgr.launch_next()   # Chrome 꺼짐 → 첫 창
        mgr.launch_next()   # Profile 2 는 기다리고 Edge 먼저
        assert launched == ["u1", "u3"]
        mgr.launch_next()   # 남은 것은 켜지는 중인 Chrome 것뿐 — 띄우지 않고 1초 뒤 다시
        assert launched == ["u1", "u3"] and timers[-1] == 1000 and mgr.launch_queue[0][0] == "Profile 2"

        has_window["chrome.exe"] = True   # 첫 창이 뜸
        mgr._cold_retry = False
        mgr.launch_next()
        assert launched == ["u1", "u3", "u2"] and not mgr.launch_queue
    finally:
        mgr.close()


def test_open_and_enter_recent_uses_open_windows_and_launches_rest(qapp, tmp_path, monkeypatch):
    """열고 최근 대화로: claude 창이 열린 프로필은 그 창, 없으면 새 창(저장 프로젝트 또는 프로젝트 목록) →
    창이 준비되면 모두 대화 목록 맨 위로, 탭은 닫지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["project_ids"] = {"acct:b@example.com": {"홈페이지": "pid-b"}}
        for info in mgr.profile_info.values():
            info["exe"] = "chrome.exe"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "item": QListWidgetItem()}}
        urls = {701: "https://claude.ai/chat/x", 702: "https://claude.ai/project/pid-b", 703: "https://claude.ai/projects"}
        monkeypatch.setattr(cp, "page_url", lambda h: urls.get(h, ""))
        monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_kw: QMessageBox.StandardButton.Yes)
        launched = []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args: launched.append(args[-1]))
        monkeypatch.setattr(cp, "browser_has_window", lambda exe: True)   # 이 PC 의 Chrome 이 꺼져 있어도(ISSUE-091)
        calls = []
        monkeypatch.setattr(mgr, "enter_project_chat", lambda which, **kw: calls.append((which, kw)))
        monkeypatch.setattr(mgr, "sync_windows", lambda now: False)

        mgr.open_and_enter_recent(["Profile 1", "Profile 2", "Profile 3"])
        for _ in range(5):
            qapp.processEvents()
            if not mgr.launch_queue:
                break
            mgr.launch_next()
        assert launched == ["https://claude.ai/project/pid-b", cp.DEFAULT_GOTO_URL]
        assert mgr.project_start_opts["close"] is False and mgr.project_start_opts["extra"] == [701]
        assert mgr.project_start_keys is None   # 마지막 창을 띄우면 마무리가 예약됨 — 다음 '열고 최근 대화로'가 막히지 않음(ISSUE-060)

        # 새 창이 뜬 뒤 마무리
        mgr.windows[702] = {"key": "Profile 2", "folder": "Profile 2", "item": QListWidgetItem()}
        mgr.windows[703] = {"key": "Profile 3", "folder": "Profile 3", "item": QListWidgetItem()}
        opts = {k: v for k, v in mgr.project_start_opts.items() if k != "delay"}
        mgr.finish_project_start_mode(["Profile 2", "Profile 3"], **opts)
        assert calls == [("top", {"targets": [701, 702, 703], "close_other_tabs": False, "project_name": "",
                                  "allow_foreground_targets": True})]

        calls.clear()   # 모두 열려 있으면 바로 들어간다
        mgr.open_and_enter_recent(["Profile 1"])
        assert calls and calls[0][1]["targets"] == [701]
    finally:
        mgr.windows = {}
        mgr.close()


def test_report_unclosed_windows(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(cp, "window_alive", lambda h: h == 2)
        monkeypatch.setattr(cp, "owned_popup_titles", lambda h: ["사이트에서 나가시겠습니까?"] if h == 2 else [])
        mgr.report_unclosed({1: "계정1", 2: "계정2"}, {1: 0, 2: 1})
        msg = mgr.statusBar().currentMessage()
        assert "1개가 아직 안 닫혔습니다" in msg and "계정2 [모니터 2]" in msg and "나가시겠습니까" in msg
    finally:
        mgr.close()


def test_two_pcs_different_edge_logins_same_claude_account(qapp, tmp_path, monkeypatch):
    """PC A 는 Edge 에 ms-a, PC B 는 ms-b 로 로그인했지만 같은 Claude 계정을 쓴다.
    PC A 에서 내 프로필과 회색 행(PC B 의 ms-b)을 각각 같은 Claude 이메일로 정하면 두 PC 모두 그 계정 하나로 맞춰진다."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "edge:acct:ms-b@outlook.com"]},
        {"name": "홈페이지", "profiles": []}]})

    def pc_a(browser, edge):
        return {"Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
                "edge:Default": {"name": "Edge · A (ms-a@outlook.com)", "folder": "Default", "browser": edge,
                                 "sid": "edge:acct:ms-a@outlook.com"}}

    def pc_b(browser, edge):
        return {"Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
                "edge:Profile 2": {"name": "Edge · B (ms-b@outlook.com)", "folder": "Profile 2", "browser": edge,
                                   "sid": "edge:acct:ms-b@outlook.com"}}

    mgr = _make_manager(tmp_path, monkeypatch, profiles=pc_a)
    try:
        mgr.relink_profile("edge:Default", "claude@example.com")      # 이 PC 의 Edge
        mgr.move_profiles_to_group(["edge:Default"], "홈페이지")
        mgr.relink_foreign("edge:acct:ms-b@outlook.com", "claude@example.com")   # 저 PC 의 Edge(회색 행)
        saved = json.loads(config.read_text(encoding="utf-8"))
        assert saved["account_links"] == {"edge:acct:ms-a@outlook.com": "claude@example.com",
                                          "edge:acct:ms-b@outlook.com": "claude@example.com"}
        all_sids = sum((g["profiles"] for g in saved["groups"]), [])
        assert all_sids.count("edge:acct:claude@example.com") == 1 and "edge:acct:ms-b@outlook.com" not in all_sids
        assert _group_of(mgr, "edge:Default") == "홈페이지"
    finally:
        mgr.close()

    other = _make_manager(tmp_path, monkeypatch, profiles=pc_b, links_file="b_links.json")
    try:
        assert other.sid("edge:Profile 2") == "edge:acct:claude@example.com"
        assert _group_of(other, "edge:Profile 2") == "홈페이지"
    finally:
        other.close()


def test_other_pc_account_link_is_adopted(qapp, tmp_path, monkeypatch):
    """켜 둔 매니저도 다른 PC 가 공유 설정에 적은 계정 연결을 받아들인다."""
    config = tmp_path / "config.json"
    cp.write_json_atomic(config, {"id_version": 2, "groups": [
        {"name": "미분류", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
        {"name": "투자", "profiles": ["acct:real@example.com"]}]})
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        disk = json.loads(config.read_text(encoding="utf-8"))
        disk["account_links"] = {"acct:b@example.com": "real@example.com"}
        disk["groups"][0]["profiles"].remove("acct:b@example.com")
        cp.write_json_atomic(config, disk)
        mgr.cfg_mtime = None
        mgr.sync_config_from_disk()
        mgr.adopt_config()
        assert mgr.sid("Profile 2") == "acct:real@example.com"
        assert _group_of(mgr, "Profile 2") == "투자"
    finally:
        mgr.close()


def test_pick_rename_buttons_new_claude_labels():
    names = ["사이드바 숨기기", "작업 A에 대한 더 많은 옵션", "작업 B에 대한 더 많은 옵션",
             "작업 B, 세션 이름 바꾸기", "작업 B에 대한 더 많은 옵션", "보내기"]
    assert cp.pick_rename_buttons(names) == (3, 4, "작업 B")
    assert cp.pick_rename_buttons(["x", "More options", "보내기"]) == (None, 1, "")
    assert cp.pick_rename_buttons(["보내기"]) == (None, None, "")
    # 계정에 따라 '채팅 이름 바꾸기'
    assert cp.pick_rename_buttons(["홈페이지에 대한 더 많은 옵션", "작업 C, 채팅 이름 바꾸기",
                                   "작업 C에 대한 더 많은 옵션"]) == (1, 2, "작업 C")
    # 제목을 모르면 프로젝트·다른 대화의 '…에 대한 더 많은 옵션' 은 절대 고르지 않는다
    assert cp.pick_rename_buttons(["홈페이지에 대한 더 많은 옵션", "작업 C에 대한 더 많은 옵션"]) == (None, None, "")
    # 창 제목으로 안 제목과 맞는 옵션만
    assert cp.pick_rename_buttons(["홈페이지에 대한 더 많은 옵션", "작업 C에 대한 더 많은 옵션"], "작업 C") == (None, 1, "작업 C")


def test_run_in_claude_tab_switches_and_restores(monkeypatch):
    state = {"url": "127.0.0.1:8765/?t=x", "fg": 5}
    picks = []

    class Tab:
        def __init__(self, url):
            self.url = url

        def GetSelectionItemPattern(self):
            return SimpleNamespace(Select=lambda: (picks.append(self.url), state.update(url=self.url)))

    tabs = [{"name": "현황판", "selected": True, "control": Tab("127.0.0.1:8765/?t=x")},
            {"name": "새 탭 - Claude", "selected": False, "control": Tab("claude.ai/new")},
            {"name": "작업 B - Claude", "selected": False, "control": Tab("claude.ai/chat/abc")}]
    monkeypatch.setattr(cp, "page_url", lambda h: state["url"])
    monkeypatch.setattr(cp, "browser_tabs", lambda h: tabs)
    monkeypatch.setattr(cp, "is_claude_title", lambda n: "Claude" in (n or ""))
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: state["fg"])
    restored = []
    monkeypatch.setattr(cp, "keep_foreground", lambda prev: restored.append(prev))
    seen = []
    ok = cp.run_in_claude_tab(9, lambda: (seen.append(state["url"]) or (True, "")))
    assert ok == (True, "") and seen == ["claude.ai/chat/abc"]
    assert picks == ["claude.ai/new", "claude.ai/chat/abc", "127.0.0.1:8765/?t=x"]   # 원래 탭으로 되돌림
    assert restored == [5]
    # 이미 대화 탭이면 바꾸지 않는다
    picks.clear(); state["url"] = "claude.ai/chat/abc"
    assert cp.run_in_claude_tab(9, lambda: (True, "")) == (True, "") and picks == []
    # Claude 탭이 없으면 하지 않는다
    state["url"] = "naver.com"
    monkeypatch.setattr(cp, "browser_tabs", lambda h: [tabs[0]])
    assert cp.run_in_claude_tab(9, lambda: (True, ""))[0] is False



def test_stale_close_record_dropped_when_account_reopened_another_way(qapp, tmp_path, monkeypatch):
    """소진 기록(ISSUE-052): 이어서 열기가 아닌 다른 방법으로 다시 열어 대화를 읽으면 지난 기록은 지움 — 방금 닫은 것은 3분 둠."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        from datetime import datetime, timedelta
        old = (datetime.now() - timedelta(minutes=10)).isoformat(timespec="minutes")
        mgr.cfg["closed_states"] = {"acct:a@example.com": {"state": "interrupted", "url": "", "title": "", "at": old}}
        mgr.windows = {}
        assert [k for k, _u, _r in mgr.spent_targets()] == ["Profile 1"]
        mgr.pauses = {"acct:a@example.com": {"resume": (datetime.now() + timedelta(hours=1)).isoformat()}}
        assert mgr.spent_targets() == []   # 아직 일시 중지 중이면 안 엶
        mgr.pauses = {}
        mgr.cfg["closed_states"]["acct:a@example.com"]["at"] = datetime.now().isoformat(timespec="minutes")
        mgr.drop_stale_close_record("Profile 1")
        assert mgr.closed_state("Profile 1")   # 방금 닫음 — 그대로
        mgr.cfg["closed_states"]["acct:a@example.com"]["at"] = old
        url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.cfg["closed_states"]["acct:a@example.com"].update(url=url, last="옛 답")
        seen = {"messages": [{"who": "Claude", "text": "옛 답"}], "streaming": False}
        mgr.drop_stale_close_record("Profile 1", seen, url)
        assert mgr.closed_state("Profile 1")   # 다른 일로 켜서 보기만 함 — 기록 남김(교사 2026-12-06)
        other = {"messages": [{"who": "Claude", "text": "다른 대화 답"}], "streaming": False}
        mgr.drop_stale_close_record("Profile 1", other, "https://claude.ai/chat/22222222-2222-2222-2222-222222222222")
        assert mgr.closed_state("Profile 1")   # 다른 대화를 봄 — 그대로
        mgr.drop_stale_close_record("Profile 1", {"messages": [{"who": "Claude", "text": "새 답"}], "streaming": False}, url)
        assert mgr.closed_state("Profile 1") is None   # 그 대화에 새 답 — 이어서 함
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "unknown", "url": "", "title": "", "last": "", "at": old}
        mgr.drop_stale_close_record("Profile 1", {"messages": [{"who": "Claude", "text": "x"}], "streaming": True}, "")
        assert mgr.closed_state("Profile 1") is None   # 답하는 중 — 이어서 함

        # 다시 닫을 때 대화를 못 읽었으면 앞 기록의 대화·상태를 이어받음
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "interrupted", "url": url, "title": "매매일지 정리",
                                                           "last": "옛 답", "at": old, "how": "20초 읽기"}
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": ""}}
        mgr.remember_close_states({701: {"state": "unknown", "url": "", "title": "", "last": "", "at": old,
                                         "how": "읽은 대화 없음", "resume": "", "group": "", "pc": "PC"}})
        kept = mgr.cfg["closed_states"]["acct:a@example.com"]
        assert (kept["state"], kept["url"], kept["title"]) == ("interrupted", url, "매매일지 정리")
    finally:
        mgr.close()


def test_conflict_copy_close_records_absorbed(qapp, tmp_path, monkeypatch):
    """ISSUE-065: OneDrive 충돌 사본(config-pc-N.json)에만 남은 소진 기록을 주워 오고, 다시 연 표시가 늦으면 되살리지 않는다."""
    import json
    from datetime import datetime, timedelta
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now = datetime.now()
        at = (now - timedelta(hours=2)).isoformat(timespec="minutes")
        copy_path = cp.CONFIG.with_name(cp.CONFIG.stem + "-pc-3.json")
        copy_path.write_text(json.dumps({"closed_states": {
            "acct:a@example.com": {"state": "interrupted", "url": "", "title": "t", "at": at},
            "acct:b@example.com": {"state": "done", "url": "", "title": "", "at": at},
        }}), encoding="utf-8")
        mgr.cfg["closed_states"] = {"acct:b@example.com": {"state": "done", "url": "", "title": "", "at": at,
                                                         "opened": (now - timedelta(hours=1)).isoformat(timespec="minutes")}}
        mgr.windows = {}
        assert mgr.absorb_conflict_copies() is True
        assert mgr.closed_state("Profile 1")["state"] == "interrupted"   # 사본에만 있던 기록 되살림
        assert mgr.closed_state("Profile 2") is None                      # 그 뒤 다시 열었으면 그대로
        assert mgr.absorb_conflict_copies() is False                      # 사본이 그대로면 다시 안 읽음
        on_disk = json.loads(cp.CONFIG.read_text(encoding="utf-8"))["closed_states"]
        assert on_disk["acct:a@example.com"]["state"] == "interrupted"
    finally:
        mgr.close()


def test_only_writer_pc_saves_shared_config(qapp, tmp_path, monkeypatch):
    """ISSUE-066: 저장 담당이 다른 PC 면 읽기만 하고, 사람이 이 PC 를 쓰기 시작하면 앞 담당 저장이 내려온 뒤 넘겨받아 저장."""
    import json
    import writer_lock as wl
    idle = {"sec": 999.0}
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["sec"])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.writer_role   # writer.json 이 없으면 처음 켠 PC 가 맡음
        mgr.save()
        wpath = wl.writer_path(cp.CONFIG)
        assert wl.read_writer(wpath)["config_hash"] == wl.file_hash(cp.CONFIG)

        wl.write_writer(wpath, "OTHER", "다른-지문")   # 다른 PC 가 넘겨받음
        before = cp.CONFIG.read_text(encoding="utf-8")
        mgr.cfg["tags"]["acct:a@example.com"] = ["읽기만 동안 바꿈"]
        mgr.save()
        assert not mgr.writer_role and cp.CONFIG.read_text(encoding="utf-8") == before   # 파일은 그대로
        assert "읽기만" in mgr.windowTitle()

        idle["sec"] = 2.0   # 사람이 이 PC 를 씀 — 그런데 OTHER 의 마지막 저장이 아직 안 내려옴
        mgr.check_writer()
        assert not mgr.writer_role and mgr._takeover_since is not None
        wl.write_writer(wpath, "OTHER", wl.file_hash(cp.CONFIG))   # 내려옴
        mgr.check_writer()
        assert mgr.writer_role and wl.read_writer(wpath)["pc"] == wl.this_pc()
        on_disk = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        assert on_disk["tags"]["acct:a@example.com"] == ["읽기만 동안 바꿈"]   # 들고 있던 변경을 저장
        assert not mgr.windowTitle().endswith(")")
    finally:
        mgr.close()


def test_note_history_records_chat_project(qapp, tmp_path, monkeypatch):
    """ISSUE-072: 대화 화면이면 머리글 프로젝트(current_project)를 작업 기록에 — 지금 대화와 사이드바 목록 모두.
    프로젝트 밖 대화는 비워 두고, 못 읽은 때(None)는 아는 값을 덮지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {}
        monkeypatch.setattr(cp, "win_title", lambda h: "합평 녹취 정리 - Claude")
        cur = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
        side = "https://claude.ai/chat/33333333-3333-3333-3333-333333333333"
        out = "https://claude.ai/chat/44444444-4444-4444-4444-444444444444"
        mgr.note_history(0, "Profile 1", cur, cur, [{"url": side, "title": "오늘 수업 하평"}], "소설쓰기")
        h = mgr.cfg["chat_history"][mgr.sid("Profile 1")]
        assert h[cur]["project"] == "소설쓰기" and h[side]["project"] == "소설쓰기"
        mgr.note_history(0, "Profile 1", out, out, [], "")
        assert h[out]["project"] == ""
        mgr.note_history(0, "Profile 1", cur, cur, [], None)
        assert h[cur]["project"] == "소설쓰기"
    finally:
        mgr.close()


def test_watch_runs_after_lift_and_menu_state(qapp, tmp_path, monkeypatch):
    """ISSUE-067: 자동감시 — 닫아 둔 계정은 풀린 2분 뒤 감시 대화로 열고(닫은 PC 만, 사람이 안 쓸 때), 열린 창은 그 대화로 가서
    이어서. 같은 풀림에 두 번 안 함. 현황판 카드에 메뉴(프로젝트·대화)·감시 줄, 맨 위 감시 목록."""
    from datetime import datetime, timedelta
    import writer_lock as wl
    url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    idle = {"sec": 999.0}
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["sec"])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {}
        mgr.pauses = {}
        opened = []
        monkeypatch.setattr(mgr, "launch_next", lambda: opened.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        mgr.cfg["project_ids"]["acct:a@example.com"] = {"투자": "p1"}
        mgr.cfg["chat_history"]["acct:a@example.com"] = {url: {"title": "매매일지", "project": "투자", "seen": "2026-12-04T10:00"}}
        mgr.set_watch("Profile 1", url, "")
        assert mgr.cfg["watches"]["acct:a@example.com"]["title"] == "매매일지"   # 기록에서 제목

        lift = datetime.now() - timedelta(minutes=5)
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "interrupted", "url": "https://claude.ai/chat/old",
                                                           "at": (lift - timedelta(hours=5)).isoformat(timespec="minutes"),
                                                           "resume": lift.isoformat(timespec="minutes"), "pc": "다른PC"}
        mgr.run_watches()
        assert opened == []                     # 다른 PC 가 닫은 계정은 안 엶
        mgr.cfg["closed_states"]["acct:a@example.com"]["pc"] = wl.this_pc()
        idle["sec"] = 5.0
        mgr.run_watches()
        assert opened == []                     # 사람이 이 PC 를 쓰는 중
        idle["sec"] = 999.0
        mgr.run_watches()
        assert opened == [("Profile 1", url, True)]   # 닫을 때 대화가 아니라 감시 대화로
        assert mgr.pending_send == {"Profile 1"} and "Profile 1" in mgr.pending_continue
        assert mgr.cfg["watches"]["acct:a@example.com"]["fired"] == lift.isoformat(timespec="minutes")
        mgr.pending_continue.clear()
        mgr.run_watches()
        assert opened == [("Profile 1", url, True)]   # 같은 풀림엔 다시 안 함

        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/other"}}
        gone = []
        monkeypatch.setattr(mgr, "when_idle", lambda h, fn: gone.append(h))
        lift2 = datetime.now() - timedelta(minutes=3)
        mgr.cfg["returned_pauses"]["acct:a@example.com"] = {"url": "", "at": lift2.isoformat(timespec="minutes")}
        mgr.run_watches()
        assert gone == [701] and "Profile 1" in mgr.pending_continue      # 열린 창: 감시 대화로 가서 이어서
        assert "acct:a@example.com" in mgr.cfg["returned_handled"]

        card = {c["key"]: c for g in mgr.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["watch"]["title"] == "매매일지" and card["watch"]["note"].startswith("▶")
        assert card["menu"]["projects"][0]["name"] == "투자" and card["menu"]["projects"][0]["chats"][0]["watched"]
        assert mgr.dashboard_state()["watches"][0]["name"] == card["name"]
    finally:
        mgr.close()


def test_dashboard_bookmark_and_unwatch(qapp, tmp_path, monkeypatch):
    url = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        for req in ({"action": "bookmark", "key": "Profile 1", "hwnd": 0, "url": url, "title": "가"},
                    {"action": "watch", "key": "Profile 1", "hwnd": 0, "url": url, "title": "가"}):
            mgr.dashboard.actions.put(req)
        mgr.handle_dashboard_actions()
        lists = mgr.cfg["account_chat_lists"]["acct:a@example.com"]
        assert lists[0]["name"] == "⭐ 북마크" and lists[0]["items"][0]["url"] == url
        assert mgr.cfg["watches"]["acct:a@example.com"]["url"] == url
        mgr.dashboard.actions.put({"action": "unwatch", "key": "Profile 1", "hwnd": 0})
        mgr.handle_dashboard_actions()
        assert "acct:a@example.com" not in mgr.cfg["watches"]
        mgr.dashboard = None
    finally:
        mgr.close()


def test_spent_schedule_opens_after_time_on_writer_pc(qapp, tmp_path, monkeypatch):
    """ISSUE-068: 시각 예약 — 예약 시각부터 그날 풀린 소진 계정을 저절로 열고 이어서. 저장 담당 PC 만, 사람이 1분 손 뗐을 때,
    지난 시각을 적으면 내일, 날짜가 지나면 없어짐, 취소."""
    from datetime import datetime, timedelta
    idle = {"sec": 999.0}
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["sec"])
    awake, wakes = [], []
    monkeypatch.setattr(cp, "keep_system_awake", awake.append)
    monkeypatch.setattr(cp, "set_wake_task", lambda w: wakes.append(w) or True)
    monkeypatch.setattr(cp, "run_in_background", lambda fn: fn())
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        calls = []
        monkeypatch.setattr(mgr, "resume_spent", lambda confirm=True: calls.append(confirm) or 2)
        targets = {"list": [("Profile 1", "u", {"state": "unknown"})]}
        monkeypatch.setattr(mgr, "spent_targets", lambda now_dt=None: targets["list"])
        now = datetime.now()
        later = (now + timedelta(minutes=30)).strftime("%H:%M")
        if later > now.strftime("%H:%M"):   # 자정 근처가 아니면: 아직 안 된 예약은 안 엶
            mgr.set_spent_schedule(later)
            assert mgr.cfg["spent_schedule"] == {"date": now.date().isoformat(), "time": later}
            mgr.run_spent_schedule()
            assert calls == []
        earlier = now - timedelta(minutes=1)
        mgr.cfg["spent_schedule"] = {"date": now.date().isoformat(), "time": earlier.strftime("%H:%M")}
        mgr.writer_role = False
        mgr.run_spent_schedule()
        assert calls == []                      # 저장 담당이 아닌 PC
        mgr.writer_role = True
        idle["sec"] = 5.0
        mgr.run_spent_schedule()
        assert calls == []                      # 사람이 쓰는 중
        idle["sec"] = 999.0
        targets["list"] = []
        mgr.run_spent_schedule()
        assert calls == []                      # 아직 풀린 게 없음
        targets["list"] = [("Profile 1", "u", {"state": "unknown"})]
        mgr.run_spent_schedule()
        assert calls == [False]                 # 확인 창 없이 열고 이어서
        assert mgr.dashboard_state()["spent_schedule"].endswith(earlier.strftime("%H:%M"))

        fixed = datetime(2026, 12, 5, 15, 0)
        mgr.set_spent_schedule("14:00", now_dt=fixed)
        assert mgr.cfg["spent_schedule"]["date"] == "2026-12-06"   # 지난 시각 → 내일
        assert mgr.spent_schedule(datetime(2026, 12, 7, 9, 0)) is None   # 날짜 지나면 없음
        mgr.set_spent_schedule("")
        assert "spent_schedule" not in mgr.cfg

        # 절전 막기: 예약이 있고 닫아 둔 계정이 남은 동안만(12-05 14:00 예약이 PC 절전으로 안 된 일)
        awake.clear()
        mgr.writer_role = True
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "unknown", "url": "", "at": "2026-12-05T08:52",
                                                           "resume": "2026-12-05T13:40"}
        mgr.cfg["spent_schedule"] = {"date": now.date().isoformat(), "time": "23:59"}
        mgr.run_spent_schedule()
        assert awake == [True] and mgr.dashboard_state()["spent_schedule"].endswith("PC 안 잠듦")
        mgr.run_spent_schedule()
        assert awake == [True]                  # 바뀔 때만 부름
        mgr.cfg["closed_states"]["acct:a@example.com"]["opened"] = "2026-12-05T14:00"
        mgr.run_spent_schedule()
        assert awake == [True, False]           # 다 열었으면 풂

        # 깨우기 작업: 예약 2분 전으로 등록, 같은 예약이면 다시 안 부름, 예약이 지났거나 없으면 지움
        wakes.clear()
        mgr._wake_at = None
        future = datetime.now() + timedelta(days=1)
        mgr.cfg["spent_schedule"] = {"date": future.date().isoformat(), "time": "14:00"}
        mgr.run_spent_schedule()
        mgr.run_spent_schedule()
        assert wakes == [datetime.fromisoformat(f"{future.date().isoformat()}T13:58")]
        mgr.cfg.pop("spent_schedule")
        mgr.run_spent_schedule()
        assert wakes[-1] is None and len(wakes) == 2
    finally:
        mgr.close()


def test_work_board_status_line_and_todo_assign(qapp, tmp_path, monkeypatch):
    """ISSUE-069: 답 끝 [상태] 줄 → 작업판 한 줄(공유 설정), 없으면 대화 제목·답 첫 문장. 할 일 맡기기 → 맡김 + 상태 줄 부탁,
    '끝낸 것'에 보이면 저절로 끝."""
    import work_board as wb
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid = "acct:a@example.com"
        card = mgr.card_work(sid, "매매일지 정리", "11월분을 넣었습니다. 다음은 12월.", None)
        assert card["own"] is False and card["doing"] == "매매일지 정리" and card["guess"] == "11월분을 넣었습니다."
        chat = {"messages": [{"who": "Claude", "text": "끝.\n[상태] 하는 일: 매매일지 / 끝낸 것: 11월분 / 다음: 12월분 / 막힘: 없음"}],
                "streaming": False}
        mgr.note_work_status("Profile 1", chat)
        assert mgr.cfg["work_status"][sid]["doing"] == "매매일지" and mgr.cfg["work_status"][sid]["blocked"] == ""
        card = mgr.card_work(sid, "다른 제목", "", None)
        assert card["own"] is True and card["next"] == "12월분"

        tid = next(iter((wb.add_todo(mgr.cfg["todo_items"], "12월 매매일지 입력", "") and mgr.cfg["todo_items"])))
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/x"}}
        later = []
        monkeypatch.setattr(mgr, "when_idle", lambda h, fn: later.append((h, fn)))
        sent = []
        monkeypatch.setattr(mgr, "reply_from_dashboard", lambda h, t, u, **kw: sent.append((h, t, u)))
        mgr.assign_todo(tid, 701, "here")
        assert mgr.cfg["todo_items"][tid]["state"] == "doing" and mgr.cfg["todo_items"][tid]["sid"] == sid
        later[0][1]()
        assert sent[0][0] == 701 and sent[0][1].startswith("12월 매매일지 입력") and "[상태]" in sent[0][1]
        mgr.assign_todo("없는id", 701, "new")      # 없는 할 일 — 조용히 알림만
        chat["messages"][0]["text"] = "[상태] 하는 일: 정리 / 끝낸 것: 12월 매매일지 입력 / 다음: 없음"
        mgr.note_work_status("Profile 1", chat)
        assert mgr.cfg["todo_items"][tid]["state"] == "done"
        rows = mgr.dashboard_state()["todos"]
        assert rows and rows[0]["state"] == "done" and "status_hint" in mgr.dashboard_state()
    finally:
        mgr.close()


def test_task_board_links_chats_handoff_and_adopt(qapp, tmp_path, monkeypatch):
    """ISSUE-071: 작업 기준 현황 — 새 대화로 맡기면 그 창의 새 대화 주소를 작업에 묶고, 다른 계정이 이어받으면 '지나온 계정'에
    쌓이며 이어받는 글에 앞 작업자 상태가 붙음. 작업 줄은 지금 작업자의 상태 줄(그 작업 대화일 때만). 안 묶인 대화는 등록."""
    import work_board as wb
    u1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    u2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        items = mgr.cfg["todo_items"]
        wb.add_todo(items, "12월 매매일지 입력", "")
        tid = list(items)[-1]
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": u2}}
        later = []
        monkeypatch.setattr(mgr, "when_idle", lambda h, fn: later.append(fn))
        mgr.assign_todo(tid, 701, "new")
        assert items[tid]["await"] == {"hwnd": 701, "before": u2} and not items[tid].get("chats")
        mgr.link_todo_chats(701, "Profile 1", u2)
        assert "await" in items[tid]                          # 아직 예전 대화
        mgr.link_todo_chats(701, "Profile 1", u1)
        assert "await" not in items[tid] and [c["url"] for c in items[tid]["chats"]] == [u1]
        assert wb.task_of_url(items, u1) == tid

        mgr.windows[701]["chat_url"] = u1
        mgr.cfg["work_status"]["acct:a@example.com"] = {"doing": "매매일지", "done": "11월분", "next": "12월분", "blocked": "",
                                                        "url": u1, "at": "2026-12-06T09:00"}
        state = mgr.dashboard_state()
        row = [r for r in state["todos"] if r["id"] == tid][0]
        assert row["own"] and row["news"] == "11월분" and row["next"] == "12월분" and row["chat_url"] == u1
        assert state["unlinked"] == []                       # 지금 대화는 작업에 묶임

        # 다른 계정이 이어받음 — 이어받는 글에 앞 작업자 상태, 지나온 계정에 쌓임
        sent = []
        monkeypatch.setattr(mgr, "reply_from_dashboard", lambda h, t, u, **kw: sent.append(t))
        other = [k for k in mgr.profile_info if k != "Profile 1"][0]
        mgr.windows = {702: {"key": other, "folder": other, "chat_url": u2}}
        mgr.assign_todo(tid, 702, "here")
        later[-1]()
        assert "이어받습니다" in sent[0] and "11월분" in sent[0] and "12월분" in sent[0]
        assert len(wb.trail(items[tid])) == 2

        # 안 묶인 대화 → 작업으로 등록
        mgr.windows = {703: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/33333333-3333-3333-3333-333333333333"}}
        assert [u["url"][-4:] for u in mgr.dashboard_state()["unlinked"]] == ["3333"]
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        mgr.dashboard.actions.put({"action": "todo_adopt", "key": "Profile 1", "hwnd": 703,
                                   "url": "https://claude.ai/chat/33333333-3333-3333-3333-333333333333", "title": "학교 기물 관리"})
        mgr.handle_dashboard_actions()
        assert any(i["text"] == "학교 기물 관리" and i["state"] == "doing" for i in items.values())
        assert mgr.dashboard_state()["unlinked"] == []
    finally:
        mgr.close()


def test_code_update_restarts_itself_when_stable_and_idle(tmp_path, monkeypatch, qapp):
    """ISSUE-084: 새 판이면 저절로 다시 켠다 — 코드가 1분 그대로·문법 맞음·사람이 30초 안 씀·하던 일 없음일 때만,
    앞 판 pid·창 자리를 넘기고, 저절로 켤 때는 저장 담당을 넘겨받지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        launched, logs = [], []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **kw: "--restarted" in args and launched.append(args))   # 앞 시험이 뒤에서 돌리는 git 은 안 셈
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append(title))
        monkeypatch.setattr(mgr, "notify", lambda *a, **kw: None)
        monkeypatch.setattr(cp.QApplication, "quit", lambda: None)
        checked = []
        monkeypatch.setattr(mgr, "check_writer", lambda flush=True: flush and checked.append(1))   # 끌 때 넘겨받기(flush)만 셈
        stamps = {"chrome_profiles.py": 100.0}
        monkeypatch.setattr(cp.code_update, "code_stamps", lambda folder=None: dict(stamps))
        monkeypatch.setattr(cp.code_update, "changed_since", lambda start: ["chrome_profiles.py"])
        broken = []
        monkeypatch.setattr(cp.code_update, "broken_files", lambda folder=None: list(broken))
        idle = {"s": 100.0}
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["s"])

        mgr.check_code_update()   # 처음 봄 — 1분 더 그대로인지 봐야 함
        _wait_code_check(qapp, mgr)
        assert not launched and mgr.restart_blocker() == ""   # (두 번째로 보면 켜도 됨)
        mgr._code_snapshot = {}
        stamps["chrome_profiles.py"] = 160.0   # 또 바뀜(받는 중)
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched
        broken.append("chrome_profiles.py")
        stamps["chrome_profiles.py"] = 161.0   # 파일 내용 변경과 함께 stamps도 바뀜
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched and "문법 오류" in mgr.statusBar().currentMessage()
        broken.clear()
        stamps["chrome_profiles.py"] = 162.0
        idle["s"] = 5.0
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched   # 사람이 쓰는 중
        idle["s"] = 100.0
        mgr.pending_continue["Profile 1"] = cp.time.time() + 300
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched and "하던 일" in mgr.statusBar().currentMessage()
        mgr.pending_continue.clear()
        mgr.auto_restart_box.setChecked(False)
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched   # 꺼 두면 알리기만
        mgr.auto_restart_box.setChecked(True)
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert not launched
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert len(launched) == 1 and logs[-1] == "새 판으로 저절로 다시 켜기"
        args = launched[0]
        assert args[1].endswith("chrome_profiles.py") and "--restarted" in args
        assert args[args.index("--wait-pid") + 1] == str(cp.os.getpid()) and "--window-state" in args
        assert not checked   # 저절로 껐을 때는 저장 담당을 넘겨받지 않음
    finally:
        mgr._auto_restarting = False
        mgr.close()


def test_restart_button_restarts_now_with_guards(tmp_path, monkeypatch, qapp):
    """ISSUE-086: '🔄 다시 켜기' 단추 — 문법 오류면 안 켜고, 하던 일이 있으면 묻고(아니오면 안 켬),
    켤 때는 사람이 앞에 있으니 저장 담당을 넘겨받는다. 새 판을 받으면 단추 글이 바뀐다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        launched, logs, warned, asked = [], [], [], []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **kw: launched.append(args))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append(title))
        monkeypatch.setattr(cp.QApplication, "quit", lambda: None)
        checked = []
        monkeypatch.setattr(mgr, "check_writer", lambda flush=True: flush and checked.append(1))
        broken = ["chrome_profiles.py"]
        monkeypatch.setattr(cp.code_update, "broken_files", lambda folder=None: list(broken))
        monkeypatch.setattr(cp.QMessageBox, "warning", lambda *a, **kw: warned.append(a))
        answer = {"v": cp.QMessageBox.StandardButton.No}
        monkeypatch.setattr(cp.QMessageBox, "question", lambda *a, **kw: asked.append(a) or answer["v"])

        assert mgr.restart_button.text() == "🔄 다시 켜기"
        mgr.restart_button.click()
        assert getattr(mgr, "_restart_check_job", None) is not None  # 누르는 호출은 검사 완료를 기다리지 않음
        _wait_restart_check(qapp, mgr)
        assert warned and not launched   # 문법 오류
        broken.clear()
        mgr.pending_continue["Profile 1"] = cp.time.time() + 300
        mgr.restart_now()
        _wait_restart_check(qapp, mgr)
        assert asked and not launched   # 하던 일 — '아니오'
        answer["v"] = cp.QMessageBox.StandardButton.Yes
        mgr.restart_now()
        _wait_restart_check(qapp, mgr)
        assert len(launched) == 1 and "--restarted" in launched[0] and logs[-1] == "단추로 다시 켜기"
        assert checked and not mgr._auto_restarting   # 사람이 눌렀으니 담당 넘겨받음

        mgr.auto_restart_box.setChecked(False)
        monkeypatch.setattr(mgr, "notify", lambda *a, **kw: None)
        monkeypatch.setattr(cp.code_update, "changed_since", lambda start: ["chrome_profiles.py"])
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert mgr.restart_button.text() == "🔄 새 판으로 다시 켜기"
    finally:
        mgr.pending_continue.clear()
        mgr._auto_restarting = False
        mgr.close()


def test_code_update_shows_new_version_note(tmp_path, monkeypatch, qapp):
    """ISSUE-075: 켠 뒤 코드가 바뀌면 창 제목에 '새 판 있음', 알림은 한 번만, 저장 담당 표시와 함께."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        notes = []
        mgr.auto_restart_box.setChecked(False)   # 저절로 다시 켜기는 아래 시험에서(진짜 매니저를 띄우지 않게)
        monkeypatch.setattr(mgr, "notify", lambda *a, **kw: notes.append(a))
        monkeypatch.setattr(cp.code_update, "code_stamps", lambda folder=None: {})
        monkeypatch.setattr(cp.code_update, "broken_files", lambda folder=None: [])
        monkeypatch.setattr(cp.code_update, "changed_since", lambda start: [])
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert "새 판" not in mgr.windowTitle() and not notes
        monkeypatch.setattr(cp.code_update, "changed_since", lambda start: ["chrome_profiles.py"])
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        mgr.check_code_update()
        _wait_code_check(qapp, mgr)
        assert "새 판 있음" in mgr.windowTitle() and len(notes) == 1
        mgr._writer_note = "설정 읽기만(저장 담당: OTHER)"
        mgr.refresh_title()
        assert "새 판 있음" in mgr.windowTitle() and "읽기만" in mgr.windowTitle()
    finally:
        mgr.close()


def test_quota_read_note_tells_when_and_dims_old_values():
    """util-ai-delegate ISSUE-121: 사용량 칸이 언제 읽은 값인지, 8일 넘으면 흐리게."""
    now = datetime(2026, 12, 25, 4, 0)
    note, old = cp.quota_read_note("2026-12-24T20:44", now)
    assert note == "12/24 20:44에 읽음" and not old
    note, old = cp.quota_read_note("2026-12-16T20:44", now)
    assert "오래된 값" in note and old
    assert cp.quota_read_note(None, now) == ("실제 값을 읽은 적 없음(손으로 적었거나 위임 도구에 없는 계정)", False)


def test_antigravity_cell_shows_spent_or_left_with_date():
    now = datetime(2026, 12, 12, 19, 0)
    spent = cp.quota_pause_text("2026-12-19T19:06", now)
    assert cp.antigravity_cell(spent, None, now)[0] == "⏸ 12/19 19시"
    text, tip = cp.antigravity_cell(None, {"left": 35, "resets": "2026-12-19T19:06"}, now)
    assert text == "▶ 12/19 19시" and "35%" in tip
    assert cp.antigravity_cell(None, {"left": 35, "resets": "2026-12-01T00:00"}, now) is None   # 지난 값
    assert cp.antigravity_cell(None, None, now) is None


def test_reopened_chat_seen_answering_is_not_sent_next(qapp, tmp_path, monkeypatch):
    """닫을 때 '중단됨'(짐작)이었어도, 다시 연 뒤 답을 쓰는 것을 봤으면 끝난 답 뒤에 '다음'을 보내지 않는다
    (ISSUE-097, 12-12 171: 다 끝난 T2 답 뒤에 '다음')."""
    mgr = _make_manager(tmp_path, monkeypatch)
    done = []
    try:
        chat_url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat_url}}
        mgr.pending_continue["Profile 1"] = cp.time.time() + 300
        mgr.pending_send.add("Profile 1")
        monkeypatch.setattr(mgr, "continue_interrupted", lambda hwnd, send=True: done.append((hwnd, send)))
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: fn())
        mgr.replies[701] = {"status": "답하는 중", "chat": {"messages": [{"who": "Claude", "text": "쓰는 중"}], "streaming": True}}
        mgr.check_pending_continue(701)
        assert done == []                       # 아직 답하는 중이면 기다림
        mgr.replies[701] = {"status": "답 끝남", "chat": {"messages": [{"who": "Claude", "text": "다 했습니다."}], "streaming": False}}
        mgr.check_pending_continue(701)
        assert done == [(701, False)]           # 단추만 보고 말은 안 보냄
        assert not mgr.pending_send and not mgr.pending_alive

        # 답을 쓰는 것을 못 봤고 기록이 '중단됨'이면 예전처럼 보낸다
        done.clear()
        mgr.pending_continue["Profile 1"] = cp.time.time() + 300
        mgr.pending_send.add("Profile 1")
        mgr.check_pending_continue(701)
        assert done == [(701, True)]
    finally:
        mgr.close()


def test_antigravity_icon_grey_pause_blue_play(qapp):
    spent = cp.ag_icon("⏸").pixmap(16, 16).toImage()
    left = cp.ag_icon("▶").pixmap(16, 16).toImage()
    g, b = spent.pixelColor(2, 8), left.pixelColor(2, 8)   # 네모 테두리 안쪽 바탕색
    assert abs(g.red() - g.blue()) < 20 and b.blue() > b.red() + 80


def test_launch_respects_this_pc_window_limit_and_gap(qapp, tmp_path, monkeypatch):
    """학교 PC 처럼 램이 적으면 이 PC 만 '창 최대 n개·간격 x초' — 넘으면 줄 서서 창이 닫히길 기다린다(ISSUE-098)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        for k in ("Profile 1", "Profile 2", "Profile 3"):
            mgr.profile_info[k]["exe"] = r"C:\Chrome\chrome.exe"
        monkeypatch.setattr(cp, "browser_has_window", lambda exe: True)
        launched, timers = [], []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args: launched.append(args[-1]))
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append(ms))
        mgr.cfg["pc_limits"] = {cp.writer_lock.this_pc(): {"max_windows": 2, "launch_gap": 3}}
        mgr.windows = {11: {"key": "Profile 9"}}            # 이미 창 1개
        mgr.launch_queue = [("Profile 1", "u1", True), ("Profile 2", "u2", True), ("Profile 3", "u3", False)]
        mgr.launch_next()
        assert launched == ["u1"] and timers[-1] == 3000      # 간격 3초
        mgr.launch_next()                                     # 창 2개(1 + 방금 띄운 것) — 새 창은 기다리고 새 탭 먼저
        assert launched == ["u1", "u3"]
        mgr.launch_next()
        assert launched == ["u1", "u3"] and timers[-1] == 10_000 and mgr.launch_queue[0][0] == "Profile 2"
        mgr._launched_at = []                                 # 띄운 창이 닫힘
        mgr.windows = {}
        mgr._limit_retry = False
        mgr.launch_next()
        assert launched == ["u1", "u3", "u2"] and not mgr.launch_queue
    finally:
        mgr.close()



def test_single_open_ignores_window_limit_bulk_waits(qapp, tmp_path, monkeypatch):
    """창 수 제한은 일괄 열기만 — 하나씩 직접 여는 것(트리·현황판 '열기')은 꽉 차도 바로, 여러 번 눌러도 창 하나(ISSUE-103)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        for k in ("Profile 1", "Profile 2", "Profile 3"):
            mgr.profile_info[k]["exe"] = r"C:\Chrome\chrome.exe"
        monkeypatch.setattr(cp, "browser_has_window", lambda exe: True)
        launched, timers = [], []
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args: launched.append(args))
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append(ms))
        mgr.cfg["pc_limits"] = {cp.writer_lock.this_pc(): {"max_windows": 1}}
        mgr.windows = {11: {"key": "Profile 9"}}            # 이미 꽉 참
        mgr.launch_queue = [("Profile 1", "u1", True)]      # 일괄로 줄 선 것
        mgr.launch_next()
        assert launched == []                                # 일괄은 기다림
        mgr.open_profiles(["Profile 2"], force_new=False)    # 하나 직접 열기
        mgr.open_profiles(["Profile 2"], force_new=False)    # 또 눌러도
        mgr._limit_retry = False
        mgr.launch_next()
        opened = [a for a in launched if "--profile-directory=Profile 2" in a]
        assert len(opened) == 1                              # 제한 넘어 바로, 한 번만
        assert [q[0] for q in mgr.launch_queue] == ["Profile 1"] and not mgr.solo_launch
        mgr.open_profiles(["Profile 1", "Profile 3"], force_new=False)   # 여러 개 고르기 = 일괄 → 제한 받음
        mgr._limit_retry = False
        mgr.launch_next()
        assert not [a for a in launched if "--profile-directory=Profile 3" in a]
    finally:
        mgr.close()


def test_startup_open_respects_this_pc_cap(qapp, tmp_path, monkeypatch):
    """풀 모드(켤 때 Claude 창 열기)여도 이 PC 의 startup_open 이 0 이면 안 열고, n 이면 n개만(ISSUE-101 — 아침 시작에 전부 뜸)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        targets = [("Profile 1", "u1"), ("Profile 2", "u2"), ("Profile 3", "u3")]
        monkeypatch.setattr(mgr, "startup_claude_targets", lambda: list(targets))
        monkeypatch.setattr(mgr, "launch_next", lambda: None)
        pc = cp.writer_lock.this_pc()
        mgr.cfg["pc_limits"] = {pc: {"startup_open": 0}}
        mgr.launch_queue = []
        mgr.open_startup_claude_profiles()
        assert mgr.launch_queue == []
        mgr.cfg["pc_limits"] = {pc: {"startup_open": 2}}
        mgr.open_startup_claude_profiles()
        assert [k for k, _u, _n in mgr.launch_queue] == ["Profile 1", "Profile 2"]
        mgr.launch_queue = []
        mgr.cfg["pc_limits"] = {"다른PC": {"startup_open": 0}}   # 다른 PC 값은 여기 안 먹음 — 공유 설정대로 모두
        mgr.open_startup_claude_profiles()
        assert len(mgr.launch_queue) == 3
        assert "켤 때 자동 열기 공유 설정대로" in mgr.pc_limits_text()
    finally:
        mgr.close()


def test_mode_not_pushed_to_file_unless_person_changed_it(qapp, tmp_path, monkeypatch):
    """풀로 둔 모드가 사람 손 없이 표준으로 바뀌어 파일에 써지면 안 됨 — 파일 값으로 되돌림(ISSUE-102)."""
    (tmp_path / "config.json").write_text(json.dumps({"automation_mode": "full", **cp.MODE_PRESETS["full"]}),
                                          encoding="utf-8")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.automation_mode() == "full" and mgr._mode_touched is False
        mgr.building = True                                   # 코드가 칸을 바꿈(사람 아님)
        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("standard"))
        mgr._apply_preset_to_widgets("standard")
        mgr.building = False
        mgr.save()
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["automation_mode"] == "full" and saved["auto_click"] is True
        qapp.processEvents()
        assert mgr.automation_mode() == "full" and mgr.click_box.isChecked() is True

        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("standard"))   # 사람이 고르면 그대로 저장
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["automation_mode"] == "standard" and saved["auto_click"] is False
    finally:
        mgr.close()

def test_mode_of_full_standard_custom():
    assert cp.mode_of(cp.MODE_PRESETS["full"]) == "full"
    assert cp.mode_of(cp.MODE_PRESETS["standard"]) == "standard"
    assert cp.mode_of({**cp.MODE_PRESETS["full"], "auto_click": False}) == "custom"
    assert cp.mode_of({**cp.MODE_PRESETS["standard"], "allow_level": "scope"}) == "custom"
    assert cp.mode_of({}) == "custom"
    copied = cp.preset_values("full")
    copied["auto_click"] = False
    assert cp.MODE_PRESETS["full"]["auto_click"] is True


def test_automation_mode_switch_save_and_startup_apply(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.automation_mode() == "standard"
        mgr.idle_spin.setValue(90)
        mgr.filter_box.setChecked(True)

        save_calls = []
        orig_save = mgr.save
        monkeypatch.setattr(mgr, "save", lambda *a: (save_calls.append(True), orig_save(*a)))

        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("full"))
        assert len(save_calls) == 1   # 칸마다 저장되지 않고 한 번만
        assert mgr.click_box.isChecked() is True
        assert mgr.auto_close_box.isChecked() is True
        assert mgr.peek_bg_box.isChecked() is True
        assert mgr.unminimize_box.isChecked() is True
        assert mgr.startup_claude_box.isChecked() is True
        assert mgr.allow_level() == "all"
        assert mgr.scanner.allow_level == "all"
        assert mgr.idle_spin.value() == 90 and mgr.filter_box.isChecked() is True
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["automation_mode"] == "full"
        assert saved["allow_level"] == "all"
        assert saved["auto_allow"] is True

        # 칸 하나를 손으로 끄면 저절로 '사용자 지정'
        mgr.click_box.setChecked(False)
        assert mgr.automation_mode() == "custom"
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["automation_mode"] == "custom"
        assert saved["auto_click"] is False
        assert saved["auto_close_paused"] is True

        # 표준으로 바꾼 뒤 '사용자 지정'을 직접 골라도 칸 값은 그대로
        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("standard"))
        assert mgr.allow_level() == "notify" and not mgr.click_box.isChecked()
        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("custom"))
        assert mgr.automation_mode() == "custom"
        assert mgr.allow_level() == "notify" and not mgr.click_box.isChecked()
    finally:
        mgr.close()

    # 저장된 설정에 automation_mode: full 이고 칸 값이 표준이어도 다시 켜면 풀 값으로 적용
    (tmp_path / "config.json").write_text(json.dumps({
        "automation_mode": "full",
        **cp.MODE_PRESETS["standard"],
        "auto_allow": False,
    }), encoding="utf-8")
    mgr2 = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr2.automation_mode() == "full"
        assert mgr2.click_box.isChecked() is True
        assert mgr2.auto_close_box.isChecked() is True
        assert mgr2.startup_claude_box.isChecked() is True
        assert mgr2.allow_level() == "all"
        assert mgr2.scanner.allow_level == "all"
    finally:
        mgr2.close()

    # automation_mode 가 없는 옛 설정: 프리셋과 맞지 않으면 custom
    (tmp_path / "config.json").write_text(json.dumps({
        "auto_click": True,
        "auto_close_paused": False,
    }), encoding="utf-8")
    mgr3 = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr3.automation_mode() == "custom"
        assert mgr3.click_box.isChecked() is True
        assert mgr3.auto_close_box.isChecked() is False
    finally:
        mgr3.close()



def test_setting_changes_lists_only_changed_setting_keys():
    """ISSUE-100: 설정이 되돌아가면 automation.log 로 누가 바꿨는지 보게 — 바뀐 설정 칸만 줄로."""
    import chrome_profiles as cp
    before = {"auto_click": False, "allow_level": "notify", "groups": [1]}
    after = {"auto_click": True, "allow_level": "notify", "groups": [2]}
    assert cp.setting_changes(before, after) == ["auto_click: False → True"]
    assert cp.setting_changes(after, after) == []
    assert cp.setting_changes({}, after) == []   # 처음 채우는 값은 바뀜이 아님


def test_settings_combos_ignore_wheel_unless_focused(qapp, tmp_path, monkeypatch):
    """ISSUE-100: 화면을 굴리다 모드 칸 위를 지나면 풀 → 표준으로 바뀌어 저장되던 문제 — 초점 없으면 휠 무시."""
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.mode_combo.setCurrentIndex(mgr.mode_combo.findData("full"))
        for w in (mgr.mode_combo, mgr.allow_combo, mgr.idle_spin):
            before = w.currentIndex() if hasattr(w, "currentIndex") else w.value()
            ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                             Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            qapp.sendEvent(w, ev)
            after = w.currentIndex() if hasattr(w, "currentIndex") else w.value()
            assert after == before, w
        assert mgr.automation_mode() == "full"
    finally:
        mgr.close()


def test_reader_saves_changed_closed_state_to_pending_once(qapp, tmp_path, monkeypatch):
    import json
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        before = cp.CONFIG.read_text(encoding="utf-8")
        wl.write_writer(wl.writer_path(cp.CONFIG), "OTHER-PC", "other-hash")
        mgr.check_writer(flush=False)
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "done", "at": "2026-12-15T10:00:00"}
        mgr.save()
        pending = wl.pending_path(cp.CONFIG, wl.this_pc())
        first = wl.read_pending(pending)
        assert first and first["ours"]["closed_states"]["acct:a@example.com"]["state"] == "done"
        assert cp.CONFIG.read_text(encoding="utf-8") == before
        mgr.save()
        assert wl.read_pending(pending)["at"] == first["at"]
        # Once the same merged state reaches config.json, the reader removes its handoff.
        cp.write_json_atomic(cp.CONFIG, first["ours"])
        mgr.save()
        assert not pending.exists()
    finally:
        mgr.close()


_RECENT_DAY = (datetime.now() - timedelta(hours=12)).strftime("%Y-%m-%d")   # pending 은 3일 지나면 버림(ISSUE-112) — 고정 날짜는 만료됨


def test_writer_absorbs_pending_once_without_reverting_later_value(qapp, tmp_path, monkeypatch):
    import json
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        pending = wl.pending_path(cp.CONFIG, "OTHER-PC")
        base = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        ours = copy.deepcopy(base)
        ours["closed_states"]["acct:a@example.com"] = {"state": "done", "at": f"{_RECENT_DAY}T10:00:00"}
        wl.write_pending(pending, "OTHER-PC", base, ours, at=f"{_RECENT_DAY}T10:01:00.123456")
        assert mgr.absorb_pending_files() is True
        on_disk = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        assert on_disk["closed_states"]["acct:a@example.com"]["state"] == "done"
        assert on_disk["pending_applied"]["OTHER-PC"] == f"{_RECENT_DAY}T10:01:00.123456"
        assert pending.exists()  # The writer never deletes another PC's file.
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "interrupted", "at": f"{_RECENT_DAY}T11:00:00"}
        mgr.save()
        assert mgr.absorb_pending_files() is False
        reread = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        assert reread["closed_states"]["acct:a@example.com"]["state"] == "interrupted"
    finally:
        mgr.close()


def test_auto_restart_close_keeps_reader_pending_file(qapp, tmp_path, monkeypatch):
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    mgr.save()
    wl.write_writer(wl.writer_path(cp.CONFIG), "OTHER-PC", "other-hash")
    mgr.check_writer(flush=False)
    mgr.cfg["closed_states"]["acct:b@example.com"] = {"state": "done", "at": f"{_RECENT_DAY}T12:00:00"}
    mgr._auto_restarting = True
    mgr.close()
    pending = wl.read_pending(wl.pending_path(cp.CONFIG, wl.this_pc()))
    assert pending and pending["ours"]["closed_states"]["acct:b@example.com"]["state"] == "done"


def test_writer_absorbs_pending_group_change_into_file_and_memory(qapp, tmp_path, monkeypatch):
    """ISSUE-112: 담당은 pending 을 파일끼리 합친다 — self.cfg 에 섞으면 save() 가 그룹을 화면에서 다시 만들어 덮는다."""
    import json
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        base = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        ours = copy.deepcopy(base)
        ours["groups"] = ours["groups"] + [{"name": "학교에서 만든 그룹", "profiles": []}]
        wl.write_pending(wl.pending_path(cp.CONFIG, "OTHER-PC"), "OTHER-PC", base, ours, at=f"{_RECENT_DAY}T10:00:00.000001")
        assert mgr.absorb_pending_files() is True
        names = [g["name"] for g in json.loads(cp.CONFIG.read_text(encoding="utf-8"))["groups"]]
        assert "학교에서 만든 그룹" in names
        mgr.sync_config_from_disk()   # 다음 5초 점검: 다른 PC 변경처럼 받아들임
        mgr.adopt_config()
        mgr.save()
        names = [g["name"] for g in json.loads(cp.CONFIG.read_text(encoding="utf-8"))["groups"]]
        assert "학교에서 만든 그룹" in names
        assert "학교에서 만든 그룹" in [g["name"] for g in mgr.cfg["groups"]]
    finally:
        mgr.close()


def test_writer_merges_and_removes_own_leftover_pending(qapp, tmp_path, monkeypatch):
    """ISSUE-112: 저절로 다시 켜지기 전 읽기만이던 이 PC 프로세스가 남긴 파일 — 새 프로세스 메모리엔 없으니 합친 뒤 지운다."""
    import json
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        mgr.check_writer()   # 담당을 넘겨받아도 자기 파일은 지우지 않음
        base = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        ours = copy.deepcopy(base)
        ours["closed_states"]["acct:c@example.com"] = {"state": "done", "at": f"{_RECENT_DAY}T09:00:00"}
        own = wl.pending_path(cp.CONFIG, wl.this_pc())
        wl.write_pending(own, wl.this_pc(), base, ours, at=f"{_RECENT_DAY}T09:00:01.000000")
        mgr.check_writer()
        assert own.exists()
        assert mgr.absorb_pending_files() is True
        disk = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        assert disk["closed_states"]["acct:c@example.com"]["state"] == "done"
        assert not own.exists()
    finally:
        mgr.close()


def test_reader_writes_no_pending_when_config_unreadable(qapp, tmp_path, monkeypatch):
    """ISSUE-112: 디스크를 못 읽었을 때 빈 base 로 전체 설정을 넘기면 담당 설정을 통째로 덮으므로 넘기지 않는다."""
    import writer_lock as wl
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.save()
        wl.write_writer(wl.writer_path(cp.CONFIG), "OTHER-PC", "other-hash")
        mgr.check_writer(flush=False)
        cp.CONFIG.write_text("{깨진", encoding="utf-8")
        monkeypatch.setattr(cp.time, "sleep", lambda *_: None)
        mgr.cfg["closed_states"]["acct:a@example.com"] = {"state": "done", "at": "2026-12-15T10:00:00"}
        mgr.save()
        assert not wl.pending_path(cp.CONFIG, wl.this_pc()).exists()
    finally:
        mgr.close()


def test_reorder_group_names():
    names = ["미분류", "깃허브", "홈페이지"]
    assert cp.reorder(names, "깃허브", "up") == ["깃허브", "미분류", "홈페이지"]
    assert cp.reorder(names, "깃허브", "down") == ["미분류", "홈페이지", "깃허브"]
    assert cp.reorder(names, "홈페이지", "top") == ["홈페이지", "미분류", "깃허브"]
    assert cp.reorder(names, "미분류", "bottom") == ["깃허브", "홈페이지", "미분류"]
    assert cp.reorder(names, "미분류", "up") == names
    assert cp.reorder(names, "미분류", "top") == names
    assert cp.reorder(names, "홈페이지", "down") == names
    assert cp.reorder(names, "홈페이지", "bottom") == names
    assert cp.reorder(names, "없는그룹", "up") == names
    assert cp.reorder([], "미분류", "up") == []


def test_move_group_order_updates_tree_config_dashboard_and_menu(qapp, tmp_path, monkeypatch):
    import writer_lock as wl

    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {"name": "미분류", "profiles": ["acct:a@example.com"]},
            {"name": "깃허브", "profiles": ["acct:b@example.com"]},
            {"name": "홈페이지", "profiles": ["acct:c@example.com"]},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        # 기타 브라우저 창 그룹이 있어도 일반 그룹 맨 아래 뒤로 밀리지 않고 항상 맨 아래를 유지한다
        mgr.windows = {
            901: {"key": "@Other.App", "folder": None, "aumid": "Other.App", "browser": "chrome",
                  "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        mgr.refresh_other_group()
        assert mgr.group_names() == ["미분류", "깃허브", "홈페이지"]

        # 미분류도 맨 아래로 이동 가능
        assert mgr.move_group_order("미분류", "bottom") is True
        assert mgr.group_names() == ["깃허브", "홈페이지", "미분류"]
        assert mgr.tree.topLevelItem(mgr.tree.topLevelItemCount() - 1) is mgr.other_group
        assert [g["name"] for g in mgr.cfg["groups"]] == ["깃허브", "홈페이지", "미분류"]
        assert [g["name"] for g in json.loads(cp.CONFIG.read_text(encoding="utf-8"))["groups"]] == ["깃허브", "홈페이지", "미분류"]
        assert mgr.dashboard_state()["group_names"] == ["깃허브", "홈페이지", "미분류"]

        # 트리 그룹 오른쪽 클릭 '그룹 순서' 하위 메뉴 확인 및 실행
        target_item = mgr.group_item("미분류")
        sub_actions = []

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    if act.text() == "그룹 순서" and act.menu() is not None:
                        for sub_act in act.menu().actions():
                            sub_actions.append((sub_act.text(), sub_act.isEnabled()))
                            if sub_act.text() == "맨 위로":
                                sub_act.trigger()
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        rect = mgr.tree.visualItemRect(target_item)
        mgr.tree_menu(rect.center())

        assert sub_actions == [("위로", True), ("아래로", False), ("맨 위로", True), ("맨 아래로", False)]
        assert mgr.group_names() == ["미분류", "깃허브", "홈페이지"]

        # 읽기만 PC(writer_role=False)에서도 pending 에 순서 변경이 기록된다
        wl.write_writer(wl.writer_path(cp.CONFIG), "OTHER-PC", "other-hash")
        mgr.check_writer(flush=False)
        assert mgr.move_group_order("홈페이지", "up") is True
        pending = wl.read_pending(wl.pending_path(cp.CONFIG, wl.this_pc()))
        assert [g["name"] for g in pending["ours"]["groups"]] == ["미분류", "홈페이지", "깃허브"]
    finally:
        mgr.close()


def test_window_count_column_min_width_and_group_totals(qapp, tmp_path, monkeypatch):
    # 옛 저장 폭(예: 12 또는 34)이 최소 폭보다 작아도 version=2 열 순서를 유지한 채 최소 폭 이상으로 늘린다.
    (tmp_path / "config.json").write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {"name": "업무", "profiles": ["acct:a@example.com", "acct:b@example.com"]},
            {"name": "미분류", "profiles": ["acct:c@example.com"]},
        ],
        "tree_columns": {"version": 2, "order": [0, 1, 2, 4, 3], "widths": [240, 18, 280, 150, 105]},
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(cp.Manager, "attach_taskbar_group", lambda self, hwnd: None)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.tree.columnWidth(cp.WINDOW_COL) >= cp.WINDOW_COL_MIN_WIDTH
        header = mgr.tree.header()
        assert [header.logicalIndex(v) for v in range(header.count())] == [0, 1, 2, 4, 3]
        assert mgr.tree.columnWidth(3) == 150

        # 사용자가 더 좁게 줄이려 해도 최소 폭 아래로 내려가지 않는다
        mgr.tree.setColumnWidth(cp.WINDOW_COL, 16)
        assert mgr.tree.columnWidth(cp.WINDOW_COL) >= cp.WINDOW_COL_MIN_WIDTH

        # 열린 창이 Profile 1(2개), Profile 2(0개), Profile 3(1개), 기타 창(2개)일 때 그룹 합계까지 표시
        aumids = cp.aumid_table(mgr.profile_info)
        rev_aumid = {v: k for k, v in aumids.items()}
        fake_map = {101: rev_aumid["Profile 1"], 102: rev_aumid["Profile 1"], 103: rev_aumid["Profile 3"],
                    201: "Other.App.One", 202: "Other.App.One"}
        monkeypatch.setattr(cp, "chrome_windows", lambda: list(fake_map))
        monkeypatch.setattr(cp, "window_aumid", lambda h: fake_map.get(h))
        monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _h: "Claude")
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)

        assert mgr.sync_windows(time.time()) is True
        work_grp = mgr.group_item("업무")
        ungrouped = mgr.group_item(cp.UNGROUPED)
        assert work_grp.text(cp.WINDOW_COL) == "2"
        assert ungrouped.text(cp.WINDOW_COL) == "1"
        assert mgr.other_group is not None and mgr.other_group.text(cp.WINDOW_COL) == "2"

        # 메모 계정은 '-' 를 유지하고 그룹 합계는 0이면 빈칸
        mgr.cfg["memo_accounts"]["memo:1"] = "memo@example.com"
        mgr.group_item("메모그룹").addChild(mgr.profile_item("memo:1"))
        mgr.update_window_counts()
        memo_grp = mgr.group_item("메모그룹")
        assert memo_grp.child(0).text(cp.WINDOW_COL) == "-"
        assert memo_grp.text(cp.WINDOW_COL) == ""

        # 창 목록이 바뀌지 않았으면 col 1 setText 를 다시 부르지 않는다
        calls = []
        orig_set_text = cp.QTreeWidgetItem.setText
        monkeypatch.setattr(cp.QTreeWidgetItem, "setText",
                            lambda it, col, txt: (calls.append((col, txt)) if col == cp.WINDOW_COL else None, orig_set_text(it, col, txt))[1])
        assert mgr.sync_windows(time.time()) is False
        assert calls == []
    finally:
        mgr.close()


def test_left_panel_min_width_and_splitter_persists(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    prev_sizes = settings.value("splitter_sizes")
    settings.remove("splitter_sizes")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.left_panel.minimumSizeHint().width() <= 500
        assert mgr.left_panel.minimumSizeHint().width() <= 400
        mgr.resize(1200, 720)
        mgr.show()
        qapp.processEvents()
        mgr.splitter.setSizes([400, 800])
        qapp.processEvents()
        assert mgr.splitter.sizes()[0] <= 410
        mgr._save_splitter_sizes()
    finally:
        mgr.close()

    mgr2 = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr2.splitter.sizes()[0] <= 410
    finally:
        mgr2.close()
        if prev_sizes is None:
            settings.remove("splitter_sizes")
        else:
            settings.setValue("splitter_sizes", prev_sizes)


def test_timed_logs_slow_callbacks_with_cooldown(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        perf_vals = iter([10.0, 10.095, 20.0, 20.110, 30.0, 30.120, 40.0, 40.100, 50.0, 50.020])
        mono_vals = iter([100.0, 120.0, 125.0, 170.0])
        monkeypatch.setattr(cp.time, "perf_counter", lambda: next(perf_vals, 60.0))
        monkeypatch.setattr(cp.time, "monotonic", lambda: next(mono_vals, 200.0))

        assert mgr.timed("monitor", lambda: "ok") == "ok"
        mgr.timed("monitor", lambda: None)      # 20초 뒤(1분 안) 같은 이름 → 건너뜀
        mgr.timed("config_sync", lambda: None)  # 다른 이름은 기록
        mgr.timed("monitor", lambda: None)      # 70초 뒤(1분 지남) → 다시 기록
        mgr.timed("monitor", lambda: None)      # 20ms (< 80ms) → 기록 안 함

        assert len(logs) == 3
        assert logs[0][0] == "UI 멈춤" and logs[0][1][0].startswith("monitor 95.")
        assert logs[1][1][0].startswith("config_sync 120.")
        assert logs[2][1][0].startswith("monitor 100.")
        with monkeypatch.context() as m:   # 다시 켜느라 스스로 닫는 1초는 따로(ISSUE-201)
            m.setattr(cp.time, "perf_counter", iter([0.0, 1.0]).__next__)
            m.setitem(mgr.__dict__, "_auto_restarting", True)
            mgr.timed("code_check", lambda: None)
        assert logs[-1][1][0].startswith("code_check(다시 켜는 중) 1000.")
    finally:
        mgr.close()


def test_monitor_skips_tree_settext_when_unchanged_and_wheel_guard(qapp, tmp_path, monkeypatch):
    browser = cp.BROWSERS[0]
    profiles = {}
    groups_cfg = []
    chat_history = {}
    last_chat_urls = {}
    worker_names = {}
    p_idx = 0
    for gi in range(6):
        sids = []
        for _ in range(7 if gi < 4 else 6):
            p_idx += 1
            key = f"Profile {p_idx}"
            sid = f"acct:user{p_idx}@example.com"
            profiles[key] = {"name": f"{160 + p_idx} ({sid[5:]})", "folder": key, "browser": browser, "sid": sid, "own_sid": sid, "exe": "chrome.exe"}
            sids.append(sid)
            url = f"https://claude.ai/chat/chat-{p_idx}"
            last_chat_urls[sid] = url
            chat_history[sid] = {url: {"title": f"T{p_idx} 대화", "project": "proj", "status": "대기"}}
            worker_names[sid] = f"w{p_idx}"
        groups_cfg.append({"name": f"그룹{gi + 1}", "profiles": sids})
    (tmp_path / "config.json").write_text(json.dumps({
        "id_version": 2, "groups": groups_cfg, "chat_history": chat_history,
        "last_chat_urls": last_chat_urls, "worker_names": worker_names,
    }, ensure_ascii=False), encoding="utf-8")

    fake_hwnds = list(range(1001, 1031))
    aumids = cp.aumid_table(profiles)
    rev_aumid = {v: k for k, v in aumids.items()}
    monkeypatch.setattr(cp.Manager, "attach_taskbar_group", lambda self, hwnd: None)

    mgr = _make_manager(tmp_path, monkeypatch, profiles=lambda _b, _e: profiles)
    try:
        monkeypatch.setattr(cp, "chrome_windows", lambda: fake_hwnds)
        monkeypatch.setattr(cp, "window_aumid", lambda h: rev_aumid.get(f"Profile {h - 1000}", ""))
        monkeypatch.setattr(cp, "win_title", lambda h: f"T{h - 1000} 대화 - Claude")
        monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda h: f"T{h - 1000} 대화 - Claude")
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)
        monkeypatch.setattr(cp, "capture_bits", lambda _h: None)
        monkeypatch.setattr(cp, "foreground_root_window", lambda: 0)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 100.0)
        monkeypatch.setattr(cp, "restore_bubbles", lambda: {})
        mgr.last_render_check = time.time()
        mgr._state_log_at = time.time()
        mgr.sync_windows(time.time())
        for h in fake_hwnds:
            mgr.windows[h]["chat_url"] = f"https://claude.ai/chat/chat-{h - 1000}"
            mgr.replies[h] = {"status": "대기", "chat": {"messages": [{"who": "Claude", "text": "완료"}]}, "seen": time.time()}

        mgr.monitor()  # 첫 1회 정착

        set_calls = []
        orig_set_text = cp.QTreeWidgetItem.setText
        monkeypatch.setattr(cp.QTreeWidgetItem, "setText",
                            lambda it, col, txt: (set_calls.append((col, txt)), orig_set_text(it, col, txt))[1])
        t0 = time.perf_counter()
        for _ in range(10):
            mgr.monitor()
        avg_ms = (time.perf_counter() - t0) / 10 * 1000.0
        assert set_calls == []
        assert avg_ms < 10.0

        # 메인 트리 휠 직후 1.5초 안에는 refresh_work 를 건너뛴다
        refreshed = []
        monkeypatch.setattr(mgr, "refresh_work", lambda now: refreshed.append(now))
        wheel_ev = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, -120),
                               Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                               Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(mgr.tree.viewport(), wheel_ev)
        mgr.monitor()
        assert refreshed == []
        mgr._main_tree_scroll_at -= 2.0
        mgr.monitor()
        assert len(refreshed) == 1

        # config 파일 수정 시각·크기가 같으면 5초 점검에서 파일을 다시 읽지 않는다
        mgr.sync_config_from_disk()
        reads = []
        monkeypatch.setattr(cp.config_merge, "read_json", lambda p: reads.append(p) or {})
        mgr.sync_config_from_disk()
        assert reads == []
    finally:
        mgr.close()


def test_dashboard_move_group_action(tmp_path, monkeypatch, qapp):
    """ISSUE-124: 명령 큐 move_group 으로 새 프로필을 지정한 그룹으로 옮기고 저장한다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        assert mgr.group_of("Profile 1") == "미분류"
        mgr.dashboard.actions.put({"action": "move_group", "key": "Profile 1", "hwnd": 0, "group": "홈페이지"})
        mgr.handle_dashboard_actions()
        assert mgr.group_of("Profile 1") == "홈페이지"
        assert any("홈페이지" in n["text"] for n in mgr.dashboard_log)
    finally:
        mgr.dashboard = None
        mgr.close()


def test_group_profile_keys_and_tree_group_menu_open_close(qapp, tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {"name": "홈페이지", "profiles": ["acct:a@example.com", "acct:other_pc@example.com", "acct:b@example.com", "memo:gpt1"]},
            {"name": "빈그룹", "profiles": ["acct:only_other@example.com"]},
            {"name": "미분류", "profiles": ["acct:c@example.com"]},
        ],
        "memo_accounts": {"memo:gpt1": "메모계정"},
    }, ensure_ascii=False), encoding="utf-8")

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        # group_profile_keys: 이 PC 프로필만 트리 순서로(다른 PC 회색 줄·메모 제외), 없는 그룹 조회로 그룹이 생기지 않음
        assert mgr.group_profile_keys("홈페이지") == ["Profile 1", "Profile 2"]
        assert mgr.group_profile_keys("빈그룹") == []
        assert mgr.group_profile_keys("없는그룹") == []
        assert "없는그룹" not in mgr.group_names()

        mgr.windows = {
            901: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome",
                  "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        calls = []
        monkeypatch.setattr(mgr, "open_profiles", lambda ks: calls.append(("open", list(ks))))
        monkeypatch.setattr(mgr, "open_and_enter_recent", lambda ks: calls.append(("recent", list(ks))))
        monkeypatch.setattr(mgr, "confirm_close", lambda hs, scope: calls.append(("close", list(hs), scope)) or True)

        captured = []
        trigger_text = None

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                captured.append([(a.text(), a.isEnabled()) for a in self_menu.actions() if not a.isSeparator()])
                if trigger_text:
                    for a in self_menu.actions():
                        if a.text() == trigger_text:
                            a.trigger()
                            break
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)

        home_rect = mgr.tree.visualItemRect(mgr.group_item("홈페이지"))
        for text in ("▶ 그룹 열기 (2개)", "▶ 그룹 열고 최근 대화로 (2개)", "✕ 그룹 창 모두 닫기 (1개)"):
            trigger_text = text
            mgr.tree_menu(home_rect.center())

        assert ("▶ 그룹 열기 (2개)", True) in captured[0]
        assert ("▶ 그룹 열고 최근 대화로 (2개)", True) in captured[0]
        assert ("✕ 그룹 창 모두 닫기 (1개)", True) in captured[0]
        assert calls == [
            ("open", ["Profile 1", "Profile 2"]),
            ("recent", ["Profile 1", "Profile 2"]),
            ("close", [901], "'홈페이지' 그룹의 창"),
        ]

        captured.clear()
        trigger_text = None
        empty_rect = mgr.tree.visualItemRect(mgr.group_item("빈그룹"))
        mgr.tree_menu(empty_rect.center())
        assert ("▶ 그룹 열기 (0개)", False) in captured[0]
        assert ("▶ 그룹 열고 최근 대화로 (0개)", False) in captured[0]
        assert ("✕ 그룹 창 모두 닫기 (0개)", False) in captured[0]
    finally:
        mgr.close()


def test_idle_accounts_filter_and_sort(qapp, tmp_path, monkeypatch):
    browser = cp.BROWSERS[0]
    config_file = tmp_path / "config.json"
    future = (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")
    past = (datetime.now() - timedelta(hours=1)).isoformat(timespec="minutes")
    config_file.write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {
                "name": "홈페이지",
                "profiles": [
                    "acct:a@example.com",  # 열린 끝남 (최근 활동 1시간 전, 경험 없음)
                    "acct:b@example.com",  # 열린 끝남 (최근 활동 10분 전, T135 경험 있음 → 더 먼저)
                    "acct:c@example.com",  # 열린 질문(❓ 내 답 필요) → 제외
                    "acct:d@example.com",  # 열린 답하는 중 → 제외
                    "acct:e@example.com",  # 닫힘 + 일시 중지(미래) → 제외
                    "acct:f@example.com",  # 닫힘 (과거 경고, 경험 없음, 오래 쉼 5시간 전)
                    "acct:g@example.com",  # 닫힘 (경험 없음, 2시간 전 → f 보다 뒤)
                    "acct:h@example.com",  # Claude 제외 → 제외
                    "acct:i@example.com",  # 닫힘 + 미래 사용량 경고(pause_of > now) → 제외
                    "memo:gpt1",           # 메모 → 제외
                ],
            },
        ],
        "memo_accounts": {"memo:gpt1": "메모"},
        "claude_excluded": ["acct:h@example.com"],
        "chat_history": {
            "acct:a@example.com": {"https://claude.ai/chat/1": {"title": "이전 작업", "seen": "2026-12-18T19:00"}},
            "acct:b@example.com": {"https://claude.ai/chat/2": {"title": "T135 반응형 메뉴 정리", "seen": "2026-12-18T20:50"}},
            "acct:f@example.com": {"https://claude.ai/chat/3": {"title": "다른 일", "seen": "2026-12-18T15:00"}},
            "acct:g@example.com": {"https://claude.ai/chat/4": {"title": "또 다른 일", "seen": "2026-12-18T18:00"}},
        },
    }, ensure_ascii=False), encoding="utf-8")

    def profiles_fn(br, _edge):
        return {
            f"Profile {i}": {"name": f"계정{i}", "folder": f"Profile {i}", "browser": br, "sid": f"acct:{ch}@example.com"}
            for i, ch in enumerate("abcdefghi", 1)
        }

    mgr = _make_manager(tmp_path, monkeypatch, profiles=profiles_fn)
    try:
        mgr.pauses = {
            "acct:e@example.com": {"resume": future, "line": "일시 중지"},
            "acct:f@example.com": {"resume": past, "kind": "warn", "line": "지난 경고"},
            "acct:i@example.com": {"resume": future, "kind": "warn", "line": "90% 도달"},
        }
        mgr.windows = {
            101: {"key": "Profile 1", "folder": "Profile 1", "item": QListWidgetItem()},
            102: {"key": "Profile 2", "folder": "Profile 2", "item": QListWidgetItem()},
            103: {"key": "Profile 3", "folder": "Profile 3", "item": QListWidgetItem()},
            104: {"key": "Profile 4", "folder": "Profile 4", "item": QListWidgetItem()},
        }
        mgr.replies = {
            101: {"status": "끝남"},
            102: {"status": "끝남"},
            103: {"status": "내 답 필요"},
            104: {"status": "답하는 중"},
        }
        # key_recommend 가 'new' 여도 포함, 'look'/'wait' 은 제외 확인
        orig_kr = mgr.key_recommend
        monkeypatch.setattr(mgr, "key_recommend", lambda k: ("new", "일 끝남") if k == "Profile 2" else orig_kr(k))

        cands = mgr.idle_accounts("홈페이지", "T135", "반응형 메뉴")
        assert [c["key"] for c in cands] == ["Profile 2", "Profile 1", "Profile 6", "Profile 7"]
        assert cands[0] == {"key": "Profile 2", "name": "계정2", "open": True, "hwnd": 102, "why": "끝남 — 새 대화로"}
        assert cands[1] == {"key": "Profile 1", "name": "계정1", "open": True, "hwnd": 101, "why": "멈춰 기다림 — 하던 일 남았는지 확인"}   # continue 는 끝남(new) 뒤
        assert cands[2] == {"key": "Profile 6", "name": "계정6", "open": False, "hwnd": 0, "why": "창 닫힘 — 열어서"}
        assert cands[3] == {"key": "Profile 7", "name": "계정7", "open": False, "hwnd": 0, "why": "창 닫힘 — 열어서"}
    finally:
        mgr.close()


def test_task_tab_idle_assign_menu_and_dispatch(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps({
        "id_version": 2,
        "groups": [{"name": "홈페이지", "profiles": ["acct:a@example.com", "acct:b@example.com"]}],
    }, ensure_ascii=False), encoding="utf-8")

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        mgr.windows = {
            101: {"key": "Profile 1", "folder": "Profile 1", "item": QListWidgetItem()},
        }
        mgr.replies = {101: {"status": "끝남"}}
        state = {
            "groups": [{"name": "홈페이지", "cards": []}],
            "todo": [],
            "todos": [],
            "task_history": [{
                "group": "홈페이지",
                "older_done": 0,
                "rows": [{"id": "T135", "title": "안 잡은 일", "status": "열림", "status_head": "열림",
                          "done": False, "worker": "", "locked_by": []}],
            }],
        }
        monkeypatch.setattr(mgr, "dashboard_state", lambda: state)
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()

        home = mgr.task_tree.topLevelItem(0)
        t135_item = home.child(0)
        rect = mgr.task_tree.visualItemRect(t135_item)

        # 1) 우클릭 메뉴 구조 확인 + '아무나 (추천: …)' 로 열린 계정 시키기 → AssignDialog 대역이 hwnd 101 로 불림
        sub_items = []
        dlg_calls = []

        class FakeAssignDialog:
            def __init__(self, parent, group, item, cands, name_tpl, msg_tpl, send):
                dlg_calls.append((group, item["key"], [c["hwnd"] for c in cands]))
            def exec(self):
                return cp.QDialog.DialogCode.Rejected

        monkeypatch.setattr(cp, "AssignDialog", FakeAssignDialog)

        class FakeMenuOpen(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if "할 일 없는 계정" in act.text() and act.menu():
                        sub = act.menu()
                        sub_items.append([(a.text(), a.isEnabled(), a.isSeparator()) for a in sub.actions()])
                        sub.actions()[0].trigger()
                        return sub.actions()[0]
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenuOpen)
        mgr.on_task_tree_menu(rect.center())

        assert sub_items == [[
            ("아무나 (추천: 계정1 — 멈춰 기다림 — 하던 일 남았는지 확인)", True, False),
            ("", True, True),
            ("계정1 — 멈춰 기다림 — 하던 일 남았는지 확인", True, False),
            ("계정2 — 창 닫힘 — 열어서", True, False),
        ]]
        assert dlg_calls == [("홈페이지", "T135", [101])]

        # 2) 같은 작업을 방금 다른 창에 맡기는 중이면 '또 맡길까요?' 확인을 거침
        dlg_calls.clear()
        asked = []
        monkeypatch.setattr(cp.QMessageBox, "question",
                            lambda *_a, **_kw: asked.append(_a[2]) or QMessageBox.StandardButton.No)
        mgr.pending_assign[999] = {"item": "T135", "group": "홈페이지", "title": "T135", "until": time.time() + 60,
                                   "url": "", "seen": 0.0, "tries": 0, "busy": 0.0, "before": ""}
        mgr.on_task_tree_menu(rect.center())
        assert len(asked) == 1 and "또 맡길까요?" in asked[0]
        assert dlg_calls == []
        mgr.pending_assign.clear()

        # 3) 닫힌 계정 선택 → open_profiles 대역 불림 → 창이 뜨면 AssignDialog 대역 불림
        opened = []
        monkeypatch.setattr(mgr, "open_profiles", lambda ks: opened.append(list(ks)))
        scheduled = []
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: scheduled.append((ms, fn)))

        class FakeMenuClosed(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if "할 일 없는 계정" in act.text() and act.menu():
                        for sub_act in act.menu().actions():
                            if "계정2 — 창 닫힘" in sub_act.text():
                                sub_act.trigger()
                                return sub_act
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenuClosed)
        mgr.on_task_tree_menu(rect.center())
        assert opened == [["Profile 2"]]
        assert "Profile 2" in mgr.pending_idle_assign
        assert len(scheduled) == 1 and scheduled[0][0] == 1000

        # 새 창 202 가 뜬 뒤 타이머 콜백 실행 → AssignDialog 가 202 로 뜸
        mgr.windows[202] = {"key": "Profile 2", "folder": "Profile 2", "item": QListWidgetItem()}
        scheduled[0][1]()
        assert dlg_calls == [("홈페이지", "T135", [202])]
        assert "Profile 2" not in mgr.pending_idle_assign

        # 4) 닫힌 계정이 끝내 안 뜨면(시간 넘음) 상태 표시줄·automation_log("맡기기", …) 에 기록
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda cat, lines: logs.append((cat, list(lines))))
        mgr.windows.pop(202, None)
        scheduled.clear()
        mgr.on_task_tree_menu(rect.center())
        assert "Profile 2" in mgr.pending_idle_assign
        mgr.pending_idle_assign["Profile 2"]["deadline"] = time.time() - 1
        scheduled[0][1]()
        assert "창이 안 떠 못 맡김" in mgr.statusBar().currentMessage()
        assert any(cat == "맡기기" and any("창이 안 떠 못 맡김" in ln for ln in lines) for cat, lines in logs)
        assert "Profile 2" not in mgr.pending_idle_assign

        # 5) 후보 없음 → 흐린 비활성 안내 줄
        mgr.replies[101] = {"status": "답하는 중"}
        mgr.pauses["acct:b@example.com"] = {"resume": (datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes")}
        sub_items.clear()

        class FakeMenuEmpty(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if "할 일 없는 계정" in act.text() and act.menu():
                        sub_items.append([(a.text(), a.isEnabled()) for a in act.menu().actions()])
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenuEmpty)
        mgr.on_task_tree_menu(rect.center())
        assert sub_items == [[("할 일 없는 계정 없음 — 미분류 계정 준비는 다음 단계(ISSUE-142 2단계)", False)]]
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_latest_work_refs_and_ask_sentence():
    # 나온 순서(중복 없이 최대 3개): PR #293 → '#293', '#294', 'ISSUE-017'
    reply_178 = (
        "남의 PR #293 검토, #294 올림. util-ai-delegate 점검까지 했습니다.\n"
        "선생님 결정이 필요한 것은 하나입니다. accounts --refresh 가 손으로 건 "
        "안티그래비티 pause 를 풀어 버리는데, 이게 의도한 동작인지 알려 주세요(util-ai-delegate ISSUE-017)."
    )
    assert cp.latest_work_refs(reply_178) == ["#293", "#294", "ISSUE-017"]
    assert cp.latest_work_refs("MR !80 검토 후 T129 작업 시작, T129 재확인") == ["MR !80", "T129"]
    assert cp.latest_work_refs("T128 끝내고 PR #293, #294, ISSUE-017 진행") == ["#293", "#294", "ISSUE-017"]
    assert cp.latest_work_refs("색상 #5e9de6 와 시각 2026-12-18T20:10 은 번호 아님") == []
    assert cp.latest_work_refs("일반 안내 문장만 있습니다.") == []

    ask = cp.extract_ask_sentence(reply_178)
    assert ask.startswith("accounts --refresh 가 손으로 건 안티그래비티 pause 를 풀어 버리는데, 이게 의도한 동작인지 알려 주세요")
    assert len(ask) <= 80
    assert cp.extract_ask_sentence("모든 작업이 끝났습니다.") == ""


def test_work_column_and_card_follow_latest_work_and_ask_text(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {
            951: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome",
                  "item": QListWidgetItem(), "watch": False, "last_change": 0.0,
                  "alerted": False, "last_read": 0.0, "chat_url": "https://claude.ai/chat/c178"},
        }
        monkeypatch.setattr(cp, "win_title", lambda _h: "PR289 검토 · T128 GitHub 레포지토리 충돌 확인 - Claude")
        item = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == "Profile 1")

        # 1) 제목 번호와 최근 답 번호가 같으면 그대로
        mgr.replies[951] = {
            "status": "끝남",
            "chat": {"messages": [{"who": "Claude", "text": "PR #289 검토 완료했습니다."}], "streaming": False},
            "seen": time.time(), "sleeping": False, "still_since": time.time(),
        }
        text, tip, _ = mgr.worker_column(item)
        assert "PR289 검토 · T128 GitHub 레포지토리 충돌 확인" in text
        assert "처음 일:" not in tip
        card = mgr.dashboard_card("Profile 1", datetime.now(), [])
        assert card["chat_title"] == "PR289 검토 · T128 GitHub 레포지토리 충돌 확인"
        assert card["ask_text"] == ""

        # 2) 다른 일로 넘어가 질문으로 끝나면 최근 번호 중심 + 풍선 '물음:'(둘째 줄)·'처음 일:' + ask_text
        reply_178 = (
            "남의 PR #293 검토, #294 올림.\n"
            "선생님 결정이 필요한 것은 하나입니다. accounts --refresh 가 손으로 건 "
            "안티그래비티 pause 를 풀어 버리는데, 이게 의도한 동작인지 알려 주세요(util-ai-delegate ISSUE-017)."
        )
        mgr.replies[951] = {
            "status": "내 답 필요",
            "chat": {"messages": [{"who": "Claude", "text": reply_178}], "streaming": False},
            "seen": time.time(), "sleeping": False, "still_since": time.time(),
        }
        mgr.refresh_work(time.time())
        work_txt = item.text(cp.WORK_COL)
        work_tip = item.toolTip(cp.WORK_COL)
        assert "#293 검토 · #294 · ISSUE-017" in work_txt
        assert "PR289" not in work_txt
        assert work_tip.splitlines()[1].startswith("물음: accounts --refresh")
        assert "처음 일: PR289 검토 · T128 GitHub 레포지토리 충돌 확인" in work_tip

        card2 = mgr.dashboard_card("Profile 1", datetime.now(), [])
        assert card2["kind"] == "ask" and card2["kind_note"] == "질문으로 끝남"
        assert card2["chat_title"] == "#293 검토 · #294 · ISSUE-017"
        assert card2["first_title"] == "PR289 검토 · T128 GitHub 레포지토리 충돌 확인"
        assert card2["ask_text"].startswith("accounts --refresh") and "알려 주세요" in card2["ask_text"]   # 온전한 물음은 풍선에(ISSUE-233)
        assert card2["ask_short"]
    finally:
        mgr.close()


def test_auto_retitle_on_work_change_legacy_true_manual_and_cooldown(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now_t = [1000.0]
        monkeypatch.setattr(cp.time, "time", lambda: now_t[0])
        monkeypatch.setattr(mgr, "save", lambda *_a, **_kw: None)
        deferred = []
        monkeypatch.setattr(mgr, "when_idle", lambda _h, fn, **_kw: deferred.append(fn))

        url_legacy = "https://claude.ai/chat/legacy178"
        url_manual = "https://claude.ai/chat/manual178"
        mgr.windows = {
            21: {"key": "Profile 1", "folder": "Profile 1", "chat_url": url_legacy},
            22: {"key": "Profile 2", "folder": "Profile 2", "chat_url": url_manual},
        }
        monkeypatch.setattr(mgr, "notify", lambda *_a, **_kw: None)
        mgr.cfg["auto_task_title"] = True
        mgr.cfg["auto_title_mode"] = "always"
        mgr.cfg["auto_title_done"] = {url_legacy: True}   # 옛 True 값 = 번호 모름
        mgr.cfg["manual_title_chats"] = {url_manual: True}

        titles = {
            21: "PR289 검토 · T128 GitHub 레포지토리 충돌 확인 - Claude",
            22: "PR289 직접 정한 제목 - Claude",
        }
        monkeypatch.setattr(cp, "win_title", lambda h: titles.get(h, ""))

        # 같은 번호(#289)면 다시 바꾸지 않고 번호 문자열로 정규화
        mgr.maybe_auto_task_title(21, {"messages": [{"who": "Claude", "text": "PR #289 확인 중"}]})
        assert len(deferred) == 0
        assert isinstance(mgr.cfg["auto_title_done"][url_legacy], str)

        # 옛 True 값도 번호가 바뀌면 한 번 다시 바꿈
        mgr.cfg["auto_title_done"][url_legacy] = True
        renamed = []
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda h, fn, **_kw: fn())
        monkeypatch.setattr(cp, "page_url", lambda h: url_legacy if h == 21 else url_manual)
        monkeypatch.setattr(cp, "rename_claude_chat", lambda h, t: renamed.append((h, t)) or (True, ""))
        mgr.maybe_auto_task_title(21, {"messages": [{"who": "Claude", "text": "PR #293 검토, #294 올림, ISSUE-017"}]})
        assert len(deferred) == 1
        deferred[-1]()
        assert len(renamed) == 1 and renamed[0][0] == 21
        assert renamed[0][1].startswith("#293") and "GitHub" in renamed[0][1]
        assert mgr.cfg["auto_title_done"][url_legacy] == "#293 · #294 · ISSUE-017"

        # 10분 안에는 번호가 또 바뀌어도 두 번 안 함
        now_t[0] += 300
        mgr.maybe_auto_task_title(21, {"messages": [{"who": "Claude", "text": "T130 새 일"}]})
        assert len(deferred) == 1

        # 10분 지나면 다시 바꿈
        now_t[0] += 301
        mgr.maybe_auto_task_title(21, {"messages": [{"who": "Claude", "text": "T130 새 일"}]})
        assert len(deferred) == 2

        # 손으로 바꾼 제목(manual_title_chats)은 절대 안 건드림
        mgr.maybe_auto_task_title(22, {"messages": [{"who": "Claude", "text": "PR #293 검토, #294 올림"}]})
        assert len(deferred) == 2
    finally:
        mgr.close()


def test_reply_finish_state_examples():
    reply_175 = "T124와 T128을 완료로 표시하고 합쳤어요. PR #289도 정리했고 더 시키신 작업은 다 끝났어요."
    state_175, why_175 = cp.reply_finish_state(reply_175)
    assert state_175 == "finished" and why_175

    reply_178 = (
        "남의 PR #293 검토, #294 올림. util-ai-delegate 점검까지 했습니다.\n"
        "선생님 결정이 필요한 것은 하나입니다. accounts --refresh 가 손으로 건 "
        "안티그래비티 pause 를 풀어 버리는데, 이게 의도한 동작인지 알려 주세요(util-ai-delegate ISSUE-017)."
    )
    assert cp.reply_finish_state(reply_178)[0] == "asking"

    # 실제 끝맺음·진행·애매한 문장 예
    assert cp.reply_finish_state("PR #289 검토와 테스트를 마쳤습니다.")[0] == "finished"
    assert cp.reply_finish_state("MR !80 올림 처리 완료.\n[상태] 하는 일: T129 / 끝낸 것: MR !80 / 다음: 없음 / 막힘: 없음")[0] == "finished"
    assert cp.reply_finish_state("새로 맡을 수 있는 일은 지금 없습니다.")[0] == "finished"
    assert cp.reply_finish_state("지금 시험을 돌리는 중입니다.")[0] == "midway"
    assert cp.reply_finish_state("PR #289 합쳤습니다. 이어서 하겠습니다.")[0] == "midway"
    assert cp.reply_finish_state("다음 단계로 넘어가면 계속할까요?")[0] == "asking"
    assert cp.reply_finish_state("안녕하세요. 반갑습니다.") == ("", "")
    # ISSUE-172: 조건 붙은 인사말·다음 일 묻기는 '끝남'
    t145 = ("승인 창이 뜨면 허용해 주세요. MR !95가 합쳐졌습니다. 할 일 목록 T145는 「완료」로 바꾸고, 일지에 「합침」 줄을 적었습니다.\n"
            "남은 일 ⏳ 운영 주소에서 화면 한 번 확인\n운영 주소에서 이상한 곳이 있으면 알려 주세요.")
    assert cp.reply_finish_state(t145)[0] == "finished" and cp.extract_ask_sentence(t145) == ""
    assert cp.reply_finish_state("T50~T62 까지 다 해 놓았습니다. 이제 뭘 할까요?") == ("finished", "끝남 — 다음 일 물음")
    assert cp.reply_finish_state("T20으로 새로 할 일은 남아 있지 않습니다.")[0] == "finished"
    assert cp.reply_finish_state("시험이 실패했습니다. 고칠까요, 그냥 둘까요?")[0] == "asking"
    assert cp.reply_finish_state("두 안 중 어느 쪽으로 할지 알려 주세요.")[0] == "asking"
    # 끝난 번호는 다른 번호가 함께 있으면 카드 제목에서 뺌(ISSUE-172 T20·T88)
    reply = "T20 은 할 일이 없습니다. T88 은 지금 노트 두 개를 옮기는 중입니다."
    assert cp.work_display_title("옵시디언 메모 할일", reply, {("T", "20")})[0] == "T88"
    assert "T20" in cp.work_display_title("옵시디언 메모 할일", reply)[0]
    assert cp.work_display_title("옵시디언", "T20 은 끝났습니다.", {("T", "20")})[0] == "T20"   # 다 끝난 번호뿐이면 그대로
    # 남이 맡은 번호는 내 이름으로 쓰지 않음(ISSUE-199, 189 가 'T159 는 165 에게' 라고 써서 T159 로 보임)
    reply = "T167 을 마무리했습니다. T159 는 claude-web-165 에게 맡기고 T173 은 164 의 담당이라 두었습니다. T159 상태를 적어 주세요."
    assert cp.work_display_title("홈페이지 다음 할 일", reply, {("T", "167"), ("T", "173")}, {("T", "159"), ("T", "173")})[0] == "T167"
    assert cp.work_display_title("홈페이지 다음 할 일", "T159 는 165 에게.", None, {("T", "159")}) == ("홈페이지 다음 할 일", "")


def test_recommend_action_card_tree_and_done_title(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now_t = [1000.0]
        monkeypatch.setattr(cp.time, "time", lambda: now_t[0])
        monkeypatch.setattr(mgr, "save", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a, **_kw: None)
        deferred = []
        monkeypatch.setattr(mgr, "when_idle", lambda _h, fn, **_kw: deferred.append(fn))

        url_175 = "https://claude.ai/chat/c175"
        url_manual = "https://claude.ai/chat/c175manual"
        mgr.windows = {
            31: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome",
                 "item": QListWidgetItem(), "watch": False, "last_change": 0.0,
                 "alerted": False, "last_read": 0.0, "chat_url": url_175},
            32: {"key": "Profile 2", "folder": "Profile 2", "browser": "chrome",
                 "item": QListWidgetItem(), "watch": False, "last_change": 0.0,
                 "alerted": False, "last_read": 0.0, "chat_url": url_manual},
        }
        titles = {31: "T124 · T128 - Claude", 32: "손 제목 - Claude"}
        monkeypatch.setattr(cp, "win_title", lambda h: titles.get(h, ""))
        monkeypatch.setattr(cp, "page_url", lambda h: url_175 if h == 31 else url_manual)
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda h, fn, **_kw: fn())
        renamed = []

        def fake_rename(h, t):
            renamed.append((h, t))
            titles[h] = f"{t} - Claude"
            return True, ""

        monkeypatch.setattr(cp, "rename_claude_chat", fake_rename)
        mgr.cfg["auto_task_title"] = True
        mgr.cfg["auto_title_mode"] = "always"
        mgr.cfg["auto_title_done"] = {url_175: "T124 · T128"}
        mgr.cfg["manual_title_chats"] = {url_manual: True}

        # 1) finished → recommend_action == new, card finished=True, 트리 아이콘 ✅ + 풍선 끝남:
        reply_175 = "T124와 T128을 완료로 표시하고 합쳤어요. 더 시키신 작업은 다 끝났어요."
        mgr.replies[31] = {
            "status": "끝남",
            "chat": {"messages": [{"who": "Claude", "text": reply_175}], "streaming": False},
            "seen": now_t[0], "sleeping": False, "still_since": now_t[0],
        }
        rec, why = mgr.recommend_action(31)
        assert rec == "new" and "시킨 일 끝남" in why
        card = mgr.dashboard_card("Profile 1", datetime.now(), [])
        assert card["kind"] == "done" and card["finished"] is True and card["finish_note"]
        assert card["rec"] == "new"

        mgr.refresh_work(now_t[0])
        item1 = next(it for it in mgr.profile_items() if it.data(0, cp.ROLE) == "Profile 1")
        assert item1.text(cp.WORK_COL).startswith("✅ ")
        assert "끝남: " in item1.toolTip(cp.WORK_COL)

        # 2) asking → look 그대로, 모름 → continue 그대로
        mgr.replies[31]["status"] = "내 답 필요"
        mgr.replies[31]["chat"] = {"messages": [{"who": "Claude", "text": "이게 의도한 동작인지 알려 주세요."}], "streaming": False}
        assert mgr.recommend_action(31)[0] == "look"
        assert mgr.dashboard_card("Profile 1", datetime.now(), [])["finished"] is False

        mgr.replies[31]["status"] = "끝남"
        mgr.replies[31]["chat"] = {"messages": [{"who": "Claude", "text": "네, 확인했습니다."}], "streaming": False}
        assert mgr.recommend_action(31)[0] == "continue"
        assert mgr.dashboard_card("Profile 1", datetime.now(), [])["finished"] is False

        # 3) 제목에 ✅ 1회 붙임 → 다시 안 붙임 → 손 제목 보호 → 새 일 뒤 뗌
        chat_175 = {"messages": [{"who": "Claude", "text": reply_175}]}
        mgr.maybe_auto_task_title(31, chat_175)
        assert len(deferred) == 1
        deferred[-1]()
        assert renamed == [(31, "T124 · T128 ✅")]

        # 이미 ✅ 로 끝남 → 10분 지나도 다시 안 붙임
        now_t[0] += 700
        mgr.maybe_auto_task_title(31, chat_175)
        assert len(deferred) == 1

        # manual_title_chats 는 절대 안 건드림
        mgr.maybe_auto_task_title(32, chat_175)
        assert len(deferred) == 1

        # 새 일을 보내거나(내가 보낸 글 / 다음 답이 finished 아님) 다음 자동 제목 때 ✅ 뗌
        mgr.maybe_auto_task_title(31, {"messages": [
            {"who": "Claude", "text": reply_175},
            {"who": "나", "text": "T124 확인 한 번 더"},
        ]})
        assert len(deferred) == 2
        deferred[-1]()
        assert renamed[-1] == (31, "T124 · T128")

        # 다시 ✅ 붙인 뒤, mark_chat_active_for_title 또는 진행 중 답글로도 ✅ 뗌
        now_t[0] += 700
        mgr.maybe_auto_task_title(31, chat_175)
        assert len(deferred) == 3
        deferred[-1]()
        assert renamed[-1] == (31, "T124 · T128 ✅")
        now_t[0] += 700
        mgr.maybe_auto_task_title(31, {"messages": [{"who": "Claude", "text": "T124 다시 확인 중입니다."}]})
        assert len(deferred) == 4
        deferred[-1]()
        assert renamed[-1] == (31, "T124 · T128")
    finally:
        mgr.close()


def test_done_title_retries_when_stale_record_or_rename_failed(qapp, tmp_path, monkeypatch):
    """ISSUE-141: auto_title_done 에 ✅ 가 먼저 남아 있거나 변경이 실패해도 실제 제목에 ✅ 가 없으면 다시 붙이고, 성공 순간 신호 141 기록."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now_t = [1000.0]
        monkeypatch.setattr(cp.time, "time", lambda: now_t[0])
        monkeypatch.setattr(mgr, "save", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a, **_kw: None)
        deferred = []
        monkeypatch.setattr(mgr, "when_idle", lambda _h, fn, **_kw: deferred.append(fn))
        signals = []
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **_kw: signals.append((issue, text)) or True)
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda head, lines=(): logs.append((head, list(lines))))

        url_175 = "https://claude.ai/chat/90c571aa-7ba9-3ab0-9976-54fd1559837e"
        mgr.profiles["Profile 27"] = "175"
        mgr.windows = {
            41: {"key": "Profile 27", "folder": "Profile 27", "browser": "chrome",
                 "item": QListWidgetItem(), "watch": False, "last_change": 0.0,
                 "alerted": False, "last_read": 0.0, "chat_url": url_175},
        }
        titles = {41: "T124 287 검토 내용 합치기 - Claude"}
        monkeypatch.setattr(cp, "win_title", lambda h: titles.get(h, ""))
        monkeypatch.setattr(cp, "page_url", lambda _h: url_175)
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, fn, **_kw: fn())
        outcomes = [(False, "가려짐"), (True, "")]
        renamed = []

        def fake_rename(h, t):
            ok, err = outcomes.pop(0)
            if ok:
                renamed.append((h, t))
                titles[h] = f"{t} - Claude"
            return ok, err

        monkeypatch.setattr(cp, "rename_claude_chat", fake_rename)
        mgr.cfg["auto_task_title"] = True
        mgr.cfg["auto_title_mode"] = "always"
        # 실제 175 와 같은 상황: auto_title_done 에 이미 ✅ 기록이 남아 있지만 실제 창 제목에는 ✅ 없음
        mgr.cfg["auto_title_done"] = {url_175: "#289 · T124 · T128 ✅"}
        chat_175 = {"messages": [{"who": "Claude", "text": "T124와 T128, #289를 완료로 표시하고 더 시키신 작업은 다 끝났어요."}]}

        # 1) stale auto_title_done 에 막히지 않고 예약됨
        mgr.maybe_auto_task_title(41, chat_175)
        assert len(deferred) == 1
        # 실패 시: 실패 로그만 남기고 신호 141 은 아직 안 남음
        deferred[-1]()
        assert renamed == []
        assert any(h == "자동 제목 변경" and any("실패" in ln for ln in lns) for h, lns in logs)
        assert not any(issue == 141 for issue, _ in signals)

        # 2) auto_title_done 에 ✅ 가 없는 상태에서 쿨다운(10분) 안에는 재시도 안 함, 지난 뒤 재시도 성공 시 저장 + confirm_signal(141)
        mgr.cfg["auto_title_done"][url_175] = "T124"
        now_t[0] += 300
        mgr.maybe_auto_task_title(41, chat_175)
        assert len(deferred) == 1
        now_t[0] += 301
        mgr.maybe_auto_task_title(41, chat_175)
        assert len(deferred) == 2
        assert mgr.cfg["auto_title_done"][url_175] == "T124"   # 성공 전엔 여전히 미변경
        deferred[-1]()
        assert len(renamed) == 1 and renamed[0][0] == 41
        assert renamed[0][1].startswith("T124") and "T128" in renamed[0][1] and "#289" in renamed[0][1] and "287" in renamed[0][1]
        assert mgr.cfg["auto_title_done"][url_175] == "T124 · T128 · #289 ✅"
        assert any(issue == 141 and "제목 ✅" in txt for issue, txt in signals)
    finally:
        mgr.close()


def test_issue158_manual_title_detection_and_auto_title_modes(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "save", lambda *_a, **_kw: None)
        logs = []
        signals = []
        scheduled = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines=(): logs.append((title, list(lines))))
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **_kw: signals.append((issue, text)) or True)
        monkeypatch.setattr(mgr, "schedule_auto_chat_title", lambda hwnd, url, title: scheduled.append((url, title)))
        url_manual = "https://claude.ai/chat/manual-158"
        url_default = "https://claude.ai/chat/default-158"
        url_auto = "https://claude.ai/chat/auto-158"
        mgr.windows = {51: {"key": "P1", "chat_url": url_manual},
                       52: {"key": "P2", "chat_url": url_default},
                       53: {"key": "P3", "chat_url": url_auto}}
        monkeypatch.setattr(mgr, "label", lambda hwnd: f"P{hwnd}")
        titles = {51: "T13 \ud22c\uc790 \uc815\ub9ac - Claude", 52: "\uc0c8 \ub300\ud654 - Claude", 53: "T13 \ud22c\uc790 \uc815\ub9ac - Claude"}
        monkeypatch.setattr(cp, "win_title", lambda hwnd: titles[hwnd])
        chat = {"messages": [{"who": "Claude", "text": "T145 \ud22c\uc790 \ub0b4\uc6a9 \uc815\ub9ac"}]}

        mgr.cfg["auto_title_mode"] = "hard"
        mgr.maybe_auto_task_title(51, chat)
        titles[51] = "\ub0b4 \uc774\ub984 - Claude"
        mgr.maybe_auto_task_title(51, chat)   # 한 번 본 것만으로는 아직(탭 옮김 늦은 제목일 수 있음)
        assert url_manual not in mgr.cfg.get("manual_title_chats", {}) and scheduled == []
        titles[51] = ""   # 빈 제목(Claude 탭 아님)은 무시
        mgr.maybe_auto_task_title(51, chat)
        assert url_manual not in mgr.cfg.get("manual_title_chats", {})
        titles[51] = "\ub0b4 \uc774\ub984 \u2705 - Claude"   # 두 번째(✅·띄어쓰기 차이는 같은 제목)
        mgr.maybe_auto_task_title(51, chat)
        assert mgr.cfg["manual_title_chats"][url_manual] is True
        assert any("\uc120\uc0dd\ub2d8\uc774 \ubc14\uafbc \uc774\ub984 \uc9c0\ud0b4 (ISSUE-158)" in title for title, _ in logs)
        assert any(issue == 158 for issue, _ in signals)
        mgr.maybe_auto_task_title(51, chat)
        assert scheduled == []

        mgr.maybe_auto_task_title(52, chat)  # First default title is not a manual rename
        assert url_default not in mgr.cfg.get("manual_title_chats", {})
        assert scheduled[-1] == (url_default, "T145")

        mgr.cfg["auto_title_mode"] = "off"
        mgr.maybe_auto_task_title(53, chat)
        assert len(scheduled) == 1
        titles[53] = "T145 manager title - Claude"
        mgr.__dict__.setdefault("_title_seen", {})[url_auto] = "T13 previous"
        mgr.__dict__.setdefault("_auto_title_set", {})[url_auto] = "T145 manager title"
        mgr.maybe_auto_task_title(53, chat)
        assert url_auto not in mgr.cfg.get("manual_title_chats", {})
        mgr.cfg["auto_title_mode"] = "hard"
        titles[53] = "\ud22c\uc790 \uc601\uc0c1 \uc815\ub9ac - Claude"
        mgr.__dict__.setdefault("_title_seen", {})[url_auto] = "\ud22c\uc790 \uc601\uc0c1 \uc815\ub9ac"
        mgr.maybe_auto_task_title(53, chat)
        assert len(scheduled) == 1  # Longer readable title stays unchanged
        titles[53] = "\uc815\ub9ac - Claude"
        mgr.__dict__.setdefault("_title_seen", {})[url_auto] = "\uc815\ub9ac"
        mgr.maybe_auto_task_title(53, chat)
        assert scheduled[-1][0] == url_auto and scheduled[-1][1].startswith("T145 " + chr(183) + " ")

        mgr.cfg["auto_title_mode"] = "always"
        titles[53] = "\uc6b4\ub3d9\ud68c \uacc4\ud68d ISSUE-010 - Claude"
        mgr.__dict__.setdefault("_title_seen", {})[url_auto] = "\uc6b4\ub3d9\ud68c \uacc4\ud68d ISSUE-010"
        mgr.maybe_auto_task_title(53, {"messages": [{"who": "Claude", "text": "ISSUE-011 \uc0c8 \uc791\uc5c5"}]})
        assert scheduled[-1][0] == url_auto and scheduled[-1][1].startswith("ISSUE-011 " + chr(183) + " ") and "ISSUE-010" not in scheduled[-1][1]

        mgr.cfg.pop("auto_title_mode")
        mgr.cfg["auto_task_title"] = False
        mgr.maybe_auto_task_title(53, chat)
        assert scheduled[-1][0] == url_auto and scheduled[-1][1].startswith("ISSUE-011 " + chr(183) + " ") and "ISSUE-010" not in scheduled[-1][1]
    finally:
        mgr.close()


def test_issue158_auto_title_waits_for_ten_idle_seconds(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        url = "https://claude.ai/chat/idle-158"
        mgr.windows = {61: {"key": "P1", "chat_url": url}}
        mgr.cfg["auto_title_mode"] = "hard"
        monkeypatch.setattr(cp, "win_title", lambda _h: "새 대화 - Claude")
        waits = []
        monkeypatch.setattr(mgr, "when_idle", lambda hwnd, fn, **kwargs: waits.append((hwnd, kwargs)))
        mgr.maybe_auto_task_title(61, {"messages": [{"who": "Claude", "text": "T145 새 작업"}]})
        assert waits == [(61, {"idle_seconds": 10})]
    finally:
        mgr.close()


def test_issue146_named_work_title_group_scope_manual_title_and_no_repeat(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        scheduled = []
        signals = []
        monkeypatch.setattr(mgr, "schedule_auto_chat_title", lambda hwnd, url, title: scheduled.append((hwnd, url, title)))
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **_kw: signals.append((issue, text)) or True)
        mgr.windows = {71: {"key": "github-account", "chat_url": "https://claude.ai/chat/task146"},
                       72: {"key": "invest-account", "chat_url": "https://claude.ai/chat/task146-other"}}
        monkeypatch.setattr(mgr, "group_of", lambda key: {"github-account": "깃허브", "invest-account": "투자"}.get(key, ""))
        mgr.task_boards = {
            "깃허브": {"tasks": {"T148": {"name": "받은노트 정리"}}, "owners": {}},
            "투자": {"tasks": {"T148": {"name": "비중조절"}}, "owners": {}},
        }
        mgr.cfg["auto_title_mode"] = "hard"
        monkeypatch.setattr(cp, "win_title", lambda hwnd: ("T148 - Claude" if hwnd == 71 else "T148 비중조절 - Claude"))
        chat = {"messages": [{"who": "Claude", "text": "T148 작업을 끝냈습니다."}]}
        mgr.maybe_auto_task_title(71, chat)
        assert scheduled[-1] == (71, "https://claude.ai/chat/task146", "T148 받은노트 정리")
        assert "비중조절" not in scheduled[-1][2]   # 같은 번호라도 다른 그룹 작업표를 보지 않음
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, fn, **_kw: fn())
        monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/chat/task146")
        monkeypatch.setattr(cp, "rename_claude_chat", lambda _h, _t: (True, ""))
        monkeypatch.setattr(mgr, "label", lambda _h: "가짜 계정")
        monkeypatch.setattr(mgr, "rename_saved_chat", lambda *_a, **_kw: None)
        mgr.rename_chat_from_dashboard(71, scheduled[-1][2], automatic=True)
        titles = {71: "T148 받은노트 정리 - Claude", 72: "T148 비중조절 - Claude"}
        monkeypatch.setattr(cp, "win_title", lambda h: titles[h])
        mgr.maybe_auto_task_title(71, chat)
        assert "https://claude.ai/chat/task146" not in mgr.cfg.get("manual_title_chats", {})
        assert any(issue == 146 for issue, _text in signals)

        scheduled.clear()
        mgr.maybe_auto_task_title(72, chat)
        assert scheduled == []   # 이 그룹은 이미 이름이 붙어 있음
        mgr.cfg.setdefault("manual_title_chats", {})["https://claude.ai/chat/task146"] = True
        mgr.maybe_auto_task_title(71, chat)
        assert len(scheduled) == 0

        mgr.cfg["manual_title_chats"].pop("https://claude.ai/chat/task146")
        monkeypatch.setattr(cp, "win_title", lambda _h: "T148 받은노트 정리 - Claude")
        mgr.maybe_auto_task_title(71, chat)
        assert scheduled == []   # 이름이 이미 붙은 매니저 제목은 반복 변경하지 않음
        assert not mgr.cfg.get("manual_title_chats")
    finally:
        mgr.close()


def test_issue146_work_refs_attach_name_once_and_keep_other_refs():
    assert cp.format_work_refs(["T148", "T149", "PR #22", "ISSUE-8"], "", {
        "T148": "받은노트 정리", "T149": "다른 일",
    }) == "T148 받은노트 정리 · T149 · PR #22 · ISSUE-8"
    display, _first = cp.work_display_title("새 대화", "T148 작업", task_names={"T148": "받은노트 정리"})
    assert display == "T148 받은노트 정리"
    display, _first = cp.work_display_title("T148", "T148 작업", task_names={"T148": "받은노트 정리"})
    assert display == "T148 받은노트 정리"


def test_taskbar_id_mark_group_and_mark_other(monkeypatch, tmp_path):
    import taskbar_id

    calls = []

    class Store:
        def SetValue(self, key, value):
            calls.append((key, value))

        def Commit(self):
            calls.append(("commit", None))

    keys = SimpleNamespace(
        PKEY_AppUserModel_RelaunchDisplayNameResource="name",
        PKEY_AppUserModel_RelaunchIconResource="icon",
        PKEY_AppUserModel_RelaunchCommand="command",
        PKEY_AppUserModel_ID="id",
    )
    ps = SimpleNamespace(SHGetPropertyStoreForWindow=lambda *_: Store(), IID_IPropertyStore=object(),
                         PROPVARIANTType=lambda value: value)
    pkg = type(sys)("win32com.propsys")
    pkg.propsys, pkg.pscon = ps, keys
    monkeypatch.setitem(sys.modules, "win32com.propsys", pkg)
    monkeypatch.setattr(taskbar_id, "remember_app_id", lambda _hwnd: "MSEdge.UserData.Profile1")

    group_ico = tmp_path / "group.ico"
    assert taskbar_id.mark_group(123, "홈페이지 (Edge)", 2, '"msedge.exe" --profile-directory="Profile 1"',
                                 group_ico, app_id="MySkills.Group.2.Edge")
    assert calls == [
        ("name", "홈페이지 (Edge)"),
        ("icon", f"{group_ico},0"),
        ("command", '"msedge.exe" --profile-directory="Profile 1"'),
        ("id", "MySkills.Group.2.Edge"),
        ("commit", None),
    ]

    calls.clear()
    monkeypatch.setattr(taskbar_id, "remember_app_id", lambda _hwnd: "Chrome.chromegemini")
    other_ico = tmp_path / "other.ico"
    monkeypatch.setattr(taskbar_id, "window_exe", lambda _hwnd: r"C:\Chrome\chrome.exe")
    assert taskbar_id.mark_other(456, other_ico)
    assert calls == [   # 빈 명령은 예외로 ID 까지 못 가고 아이콘도 안 쓰임 → 그 창 실행 파일(12-19)
        ("name", "기타 브라우저 창"),
        ("icon", f"{other_ico},0"),
        ("command", '"C:\\Chrome\\chrome.exe"'),
        ("id", "MySkills.Other"),
        ("commit", None),
    ]


def test_taskbar_grouping_edge_modes_other_skips_and_restore(qapp, tmp_path, monkeypatch):
    import PySide6.QtCore as qt_core
    import taskbar_id

    real_qsettings = qt_core.QSettings
    tb_store: dict[str, object] = {}

    class FakeTaskbarSettings:
        def value(self, key, default=None, type=None):
            val = tb_store.get(key, default)
            if type is bool:
                return bool(val)
            if type is str:
                return "" if val is None else str(val)
            return val

        def setValue(self, key, val):
            tb_store[key] = val

        def remove(self, key):
            tb_store.pop(key, None)

    def fake_qsettings(org, app):
        if (org, app) == ("MySkills", "ChromeProfilesTaskbarGroups"):
            return FakeTaskbarSettings()
        return real_qsettings(org, app)

    monkeypatch.setattr(qt_core, "QSettings", fake_qsettings)
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    monkeypatch.delenv("CHROME_USER_DATA_DIR", raising=False)
    monkeypatch.delenv("EDGE_USER_DATA_DIR", raising=False)

    (tmp_path / "config.json").write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {"name": "홈페이지", "profiles": ["acct:a@example.com", "edge:acct:ea@example.com",
                                          "edge:acct:eb@example.com", "acct:b@example.com"]},
            {"name": "엣지전용", "profiles": ["edge:acct:eo@example.com"]},
            {"name": "미분류", "profiles": ["acct:c@example.com", "edge:acct:eu@example.com"]},
        ],
        "claude_excluded": ["acct:b@example.com"],
    }, ensure_ascii=False), encoding="utf-8")

    def make_profiles(chrome, edge):
        return {
            "Profile 1": {"name": "크롬1", "folder": "Profile 1", "exe": r"C:\Chrome\chrome.exe",
                          "browser": chrome, "sid": "acct:a@example.com"},
            "Profile 2": {"name": "제외크롬", "folder": "Profile 2", "exe": r"C:\Chrome\chrome.exe",
                          "browser": chrome, "sid": "acct:b@example.com"},
            "Profile 3": {"name": "미분류크롬", "folder": "Profile 3", "exe": r"C:\Chrome\chrome.exe",
                          "browser": chrome, "sid": "acct:c@example.com"},
            "edge:Profile 1": {"name": "Edge · 엣지1", "folder": "Profile 1", "exe": r"C:\Edge\msedge.exe",
                               "browser": edge, "sid": "edge:acct:ea@example.com"},
            "edge:Profile 2": {"name": "Edge · 엣지2", "folder": "Profile 2", "exe": r"C:\Edge\msedge.exe",
                               "browser": edge, "sid": "edge:acct:eb@example.com"},
            "edge:Profile 3": {"name": "Edge · 전용", "folder": "Profile 3", "exe": r"C:\Edge\msedge.exe",
                               "browser": edge, "sid": "edge:acct:eo@example.com"},
            "edge:Profile 4": {"name": "Edge · 미분류", "folder": "Profile 4", "exe": r"C:\Edge\msedge.exe",
                               "browser": edge, "sid": "edge:acct:eu@example.com"},
        }

    icon_calls = []
    group_calls = {}
    other_calls = {}
    restored = []
    from PySide6.QtGui import QIcon
    monkeypatch.setattr(taskbar_id, "make_icon", lambda path, letter="C", color="#1a73e8": (icon_calls.append((path, letter, color)), QIcon())[1])
    monkeypatch.setattr(taskbar_id, "mark_group",
                        lambda hwnd, name, number, command, icon, app_id=None: group_calls.__setitem__(
                            hwnd, {"name": name, "number": number, "command": command, "icon": icon, "app_id": app_id}) or True)
    monkeypatch.setattr(taskbar_id, "mark_other",
                        lambda hwnd, icon, name="기타 브라우저 창", app_id="MySkills.Other": other_calls.__setitem__(
                            hwnd, {"icon": icon, "name": name, "app_id": app_id}) or True)
    monkeypatch.setattr(taskbar_id, "restore_window", lambda hwnd: restored.append(hwnd) or True)

    mgr = _make_manager(tmp_path, monkeypatch, profiles=make_profiles)
    try:
        rev_aumid = {v: k for k, v in cp.aumid_table(mgr.profile_info).items()}
        fake_map = {
            101: rev_aumid["Profile 1"],
            102: rev_aumid["edge:Profile 1"],
            103: rev_aumid["Profile 2"],       # 제외
            104: rev_aumid["Profile 3"],       # 미분류 Chrome
            105: rev_aumid["edge:Profile 4"],  # 미분류 Edge
            106: rev_aumid["edge:Profile 3"],  # Edge 전용 그룹
            201: "Chrome.chromegemini",        # 기타 창
            202: "Chrome.chromechatgpt",       # 기타 창
            203: "MySkills.Other",             # 원래 ID 없는 기타 창 — 건너뜀
        }
        monkeypatch.setattr(cp, "chrome_windows", lambda: list(fake_map))
        monkeypatch.setattr(cp, "window_aumid", lambda h: fake_map.get(h))
        monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _h: "Browser")
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)

        assert mgr.taskbar_edge_combo.currentData() == "same"
        assert mgr.sync_windows(time.time()) is True
        mgr.taskbar_group_box.setChecked(True)

        # 1) same 모드: Chrome·Edge 가 같은 단추, 명령은 첫 Chrome(없으면 첫 Edge)
        assert group_calls[101]["app_id"] == "MySkills.Group.1"
        assert group_calls[101]["name"] == "홈페이지"
        assert group_calls[101]["command"] == r'"C:\Chrome\chrome.exe" --profile-directory="Profile 1"'
        assert group_calls[102]["app_id"] == "MySkills.Group.1"
        assert group_calls[102]["name"] == "홈페이지"
        assert group_calls[102]["command"] == r'"C:\Chrome\chrome.exe" --profile-directory="Profile 1"'
        assert group_calls[106]["app_id"] == "MySkills.Group.2"
        assert group_calls[106]["name"] == "엣지전용"
        assert group_calls[106]["command"] == r'"C:\Edge\msedge.exe" --profile-directory="Profile 3"'

        # 미분류는 한 단추로(12-19 선생님), 제외·원래 ID 없는 MySkills.Other 는 건너뜀
        assert group_calls[104]["app_id"] == group_calls[105]["app_id"] == "MySkills.Group.Ungrouped"
        assert group_calls[104]["name"] == "미분류"
        assert set(group_calls) == {101, 102, 104, 105, 106}
        assert set(other_calls) == {201, 202}
        other_icon = tmp_path / "group_icons" / "other.ico"
        assert (other_icon, "기", "#808080") in icon_calls
        assert other_calls[201] == {"icon": other_icon, "name": "기타 브라우저 창", "app_id": "MySkills.Other"}
        assert mgr.windows[201]["key"] == "@Chrome.chromegemini"

        # 2) guard_wheel: 휠 이벤트로 선택이 바뀌지 않음
        mgr.taskbar_edge_combo.clearFocus()
        wheel = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 120), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(mgr.taskbar_edge_combo, wheel)
        assert mgr.taskbar_edge_combo.currentData() == "same"

        # 3) edge 모드로 바꾸면 즉시 다시 붙임
        group_calls.clear()
        other_calls.clear()
        mgr.taskbar_edge_combo.setCurrentIndex(mgr.taskbar_edge_combo.findData("edge"))
        assert tb_store["edge_mode"] == "edge"
        assert group_calls[101]["app_id"] == "MySkills.Group.1"
        assert group_calls[101]["name"] == "홈페이지"
        assert group_calls[101]["command"] == r'"C:\Chrome\chrome.exe" --profile-directory="Profile 1"'
        assert group_calls[102]["app_id"] == "MySkills.Group.1.Edge"
        assert group_calls[102]["name"] == "홈페이지 (Edge)"
        assert group_calls[102]["command"] == r'"C:\Edge\msedge.exe" --profile-directory="Profile 1"'
        assert group_calls[106]["app_id"] == "MySkills.Group.2.Edge"
        assert group_calls[106]["name"] == "엣지전용 (Edge)"
        assert group_calls[106]["command"] == r'"C:\Edge\msedge.exe" --profile-directory="Profile 3"'
        assert group_calls[104]["app_id"] == "MySkills.Group.Ungrouped"
        assert group_calls[105]["app_id"] == "MySkills.Group.Ungrouped.Edge"
        assert set(group_calls) == {101, 102, 104, 105, 106}
        assert set(other_calls) == {201, 202}

        # 4) 끄면 Chrome·Edge·기타 창 모두 restore_window
        restored.clear()
        mgr.taskbar_group_box.setChecked(False)
        assert set(restored) == set(mgr.windows)
        assert {101, 102, 106, 201, 202}.issubset(set(restored))
        assert tb_store["enabled"] is False
    finally:
        restored.clear()
        win_ids = set(mgr.windows)
        mgr.close()
        assert set(restored) == win_ids





def test_taskbar_icon_not_rewritten_when_same(tmp_path):
    """같은 그룹 아이콘을 창마다 다시 쓰면 탐색기가 쓰는 중 파일을 읽어 흰 문서 아이콘이 됨(ISSUE-148)."""
    import taskbar_id
    icon = tmp_path / "group_icons" / "2.ico"
    taskbar_id.make_icon(icon, "깃", "#34a853")
    first = icon.stat().st_mtime_ns
    data = icon.read_bytes()
    taskbar_id.make_icon(icon, "깃", "#34a853")
    assert icon.stat().st_mtime_ns == first and icon.read_bytes() == data
    taskbar_id.make_icon(icon, "투", "#ea4335")   # 그룹 순서가 바뀌면 그림이 달라져 바꿔 씀
    assert icon.read_bytes() != data
    assert not (tmp_path / "group_icons" / "2.ico.tmp").exists()


def test_move_profile_order_updates_tree_order_config_and_logs(qapp, tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps({
        "id_version": 2,
        "groups": [
            {"name": "G1", "profiles": ["acct:a@example.com", "acct:b@example.com", "acct:c@example.com"]},
            {"name": "G2", "profiles": ["edge:Profile 9"]},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    logs = []
    signals = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines=(): logs.append((title, list(lines))))
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))

    mgr = _make_manager(tmp_path, monkeypatch, with_unlinked=True)
    try:
        logs.clear()
        signals.clear()
        assert list(mgr.profile_order()) == ["Profile 1", "Profile 2", "Profile 3", "edge:Profile 9"]

        # 같은 그룹 안에서 아래로 이동: Profile 1 → Profile 2 뒤
        assert mgr.move_profile_order("Profile 1", "Profile 2", "after") is True
        assert list(mgr.profile_order()) == ["Profile 2", "Profile 1", "Profile 3", "edge:Profile 9"]
        assert mgr.profile_order()["Profile 2"] == 0
        assert mgr.profile_order()["Profile 1"] == 1
        saved = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
        assert saved["groups"][0]["profiles"] == ["acct:b@example.com", "acct:a@example.com", "acct:c@example.com"]
        assert logs[-1][0] == "띠 끌어 놓기 — 계정1 → 계정2 뒤 (ISSUE-173)"
        assert [s for s in signals if s[0] == 173] == [(173, "띠 끌어 놓기: 계정1 자리 바뀜")]

        # 실제로 자리가 안 바뀌는 같은 그룹 이동 → False, 신호 없음
        signals.clear()
        assert mgr.move_profile_order("Profile 1", "Profile 3", "before") is False
        assert [s for s in signals if s[0] == 173] == []

        # 다른 그룹으로 옮기되 전체 트리 순서가 그대로면 저장은 하고 확인 신호는 안 냄
        assert mgr.move_profile_order("Profile 3", "edge:Profile 9", "before") is True
        assert list(mgr.profile_order()) == ["Profile 2", "Profile 1", "Profile 3", "edge:Profile 9"]
        assert mgr.group_of("Profile 3") == "G2"
        assert logs[-1][1] == ["그룹 이동: G1 → G2"]
        assert [s for s in signals if s[0] == 173] == []

        # 다른 그룹으로 옮기면서 전체 트리 순서가 바뀌면 확인 신호 발생
        assert mgr.move_profile_order("edge:Profile 9", "Profile 2", "before") is True
        assert list(mgr.profile_order()) == ["edge:Profile 9", "Profile 2", "Profile 1", "Profile 3"]
        assert mgr.group_of("edge:Profile 9") == "G1"
        assert logs[-1][0] == "띠 끌어 놓기 — Edge · 로그인 안 함 → 계정2 앞 (ISSUE-173)"
        assert [s for s in signals if s[0] == 173] == [(173, "띠 끌어 놓기: Edge · 로그인 안 함 자리 바뀜")]

        # 잘못된 인자 거부
        assert mgr.move_profile_order("Profile 1", "Profile 1", "before") is False
        assert mgr.move_profile_order("Profile 1", "Profile 2", "middle") is False
        assert mgr.move_profile_order("NoSuch", "Profile 2", "before") is False

        # 기타 브라우저 창 그룹 줄은 이동 거부
        mgr.windows = {
            901: {"key": "@Other.App", "folder": None, "aumid": "Other.App", "browser": "chrome",
                  "item": QListWidgetItem(), "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0},
        }
        mgr.refresh_other_group()
        assert mgr.move_profile_order("@Other.App", "Profile 2", "before") is False
        assert mgr.move_profile_order("Profile 2", "@Other.App", "before") is False
    finally:
        mgr.close()


def test_shell_done_notifications_modes_matching_and_confirm_signal(qapp, tmp_path, monkeypatch):
    """ISSUE-176: shell_done 알림 글·프로필 정확/포함 매칭·send/paste/off·창 없음·confirm_signal 성공 시에만."""
    u172 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    mgr = _make_manager(
        tmp_path,
        monkeypatch,
        profiles=lambda b, _e: {
            "P172": {"name": "262a172 (sc.gyo6.net)", "folder": "P172", "browser": b, "sid": "acct:172@example.com"},
            "P1720": {"name": "172", "folder": "P1720", "browser": b, "sid": "acct:exact@example.com"},
        },
    )
    try:
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        notices, sent, logs, signals = [], [], [], []
        monkeypatch.setattr(mgr, "notify", lambda t, m, *a, **k: notices.append((t, m)))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **k: signals.append((issue, text)))
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: cp.TYPING_IDLE + 5)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "page_url", lambda _h: u172)
        monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda hs, title_fn=None: list(hs))
        reply_ok = {"val": True}
        monkeypatch.setattr(
            mgr,
            "reply_from_dashboard",
            lambda h, t, u, files=None, send=True: (sent.append((h, t, u, send)), reply_ok["val"])[1],
        )

        # 1) 이름 정확히 같음(172)이 포함(262a172)보다 우선 + send 성공 → confirm_signal(176)
        mgr.windows = {
            801: {"key": "P172", "folder": "P172", "chat_url": u172},
            802: {"key": "P1720", "folder": "P1720", "chat_url": u172},
        }
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "172", "cmd": "pytest -q", "code": 0, "output": "ok"})
        mgr.handle_dashboard_actions()
        assert notices[-1][1] == "✔ [172] 명령 끝: pytest -q (코드 0)"
        assert sent[-1][0] == 802 and sent[-1][2] == u172 and sent[-1][3] is True
        assert "종료 코드: 0" in sent[-1][1] and "ok" in sent[-1][1]
        assert signals == [(176, "명령 창 결과 보냄: 172")]
        assert any("→ 보냄 (ISSUE-176)" in line for _t, ls in logs for line in ls)

        # 2) send 실패(confirm_sent 실패 등) → confirm_signal 안 남김
        signals.clear()
        reply_ok["val"] = False
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "262a172", "cmd": "run fail", "code": 1, "output": "err"})
        mgr.handle_dashboard_actions()
        assert notices[-1][1] == "✖ [262a172] 명령 끝: run fail (코드 1)"
        assert sent[-1][0] == 801 and sent[-1][3] is True
        assert signals == []
        assert any("→ 실패 (ISSUE-176)" in line for _t, ls in logs for line in ls)

        # 3) paste 모드 → send=False, confirm_signal 안 남김
        reply_ok["val"] = True
        mgr.cfg["shell_pair_send"] = "paste"
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "172", "cmd": "ls", "code": 0, "output": "file"})
        mgr.handle_dashboard_actions()
        assert sent[-1][3] is False
        assert signals == []
        assert any("→ 넣기만 (ISSUE-176)" in line for _t, ls in logs for line in ls)

        # 4) off 모드 → 알림만, 전송 없음
        sent.clear()
        mgr.cfg["shell_pair_send"] = "off"
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "172", "cmd": "dir", "code": 0, "output": ""})
        mgr.handle_dashboard_actions()
        assert sent == []
        assert any("→ 알림만 (ISSUE-176)" in line for _t, ls in logs for line in ls)

        # 5) 창 없음 → 알림만
        mgr.cfg["shell_pair_send"] = "send"
        mgr.windows = {}
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "999", "cmd": "echo hi", "code": 0, "output": ""})
        mgr.handle_dashboard_actions()
        assert sent == []
        assert any("→ 창 없음 (ISSUE-176)" in line for _t, ls in logs for line in ls)
    finally:
        mgr.close()


def test_shell_done_defers_and_gives_up_after_5min(qapp, tmp_path, monkeypatch):
    """ISSUE-176: 타이핑 중이면 when_idle, 답하는 중·대화 주소 없음이면 1초 타이머, 5분 넘으면 포기 기록."""
    u172 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {810: {"key": "Profile 1", "folder": "Profile 1", "chat_url": u172}}
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        monkeypatch.setattr(mgr, "notify", lambda *_a, **_k: None)
        sent, deferred_idle, shots, logs = [], [], [], []
        monkeypatch.setattr(mgr, "reply_from_dashboard", lambda h, t, u, files=None, send=True: (sent.append((h, u, send)), True)[1])
        monkeypatch.setattr(mgr, "when_idle", lambda h, fn, tries=0, idle_seconds=cp.TYPING_IDLE: deferred_idle.append((h, fn)))
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: shots.append((ms, fn)))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
        monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda hs, title_fn=None: list(hs))

        # 1) 타이핑 중 → when_idle 로 미룸
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "page_url", lambda _h: u172)
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "계정1", "cmd": "a", "code": 0, "output": ""})
        mgr.handle_dashboard_actions()
        assert not sent and len(deferred_idle) == 1

        # 2) 답하는 중 → 1초 타이머로 미룸(when_idle 재귀 안 함)
        deferred_idle.clear()
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: cp.TYPING_IDLE + 1)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: True)
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "계정1", "cmd": "b", "code": 0, "output": ""})
        mgr.handle_dashboard_actions()
        assert not sent and not deferred_idle and len(shots) == 1 and shots[0][0] == 1000

        # 3) 대화 주소 없음 → 1초 타이머로 미룸
        shots.clear()
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/new")
        mgr.dashboard.actions.put({"action": "shell_done", "key": "", "hwnd": 0, "profile": "계정1", "cmd": "c", "code": 0, "output": ""})
        mgr.handle_dashboard_actions()
        assert not sent and len(shots) == 1 and shots[0][0] == 1000

        # 4) 5분 초과 → 포기하고 기록
        shots.clear()
        mgr._deliver_shell_done(810, "계정1", "c", 0, "body", True, time.monotonic() - 1)
        assert not sent and not shots
        assert any(t == "명령 창 끝 알림 포기" and "5분 초과" in ls[0] for t, ls in logs)
    finally:
        mgr.close()


def test_reply_from_dashboard_passes_send_arg_directly(qapp, tmp_path, monkeypatch):
    """ISSUE-176: 임시 속성 없이 reply_from_dashboard(..., send=False) 가 type_and_send 에 직접 전달됨."""
    u = "https://claude.ai/chat/33333333-3333-3333-3333-333333333333"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {820: {"key": "Profile 1", "folder": "Profile 1", "chat_url": u}}
        assert not hasattr(mgr, "_dashboard_reply_send")
        calls = []
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, go: go())
        monkeypatch.setattr(cp, "page_url", lambda _h: u)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: None)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 820)
        monkeypatch.setattr(cp, "find_input", lambda _h: (object(), 0))
        monkeypatch.setattr(cp, "get_clipboard", lambda: None)
        monkeypatch.setattr(cp, "keep_foreground", lambda _p: None)
        monkeypatch.setattr(cp, "type_and_send", lambda h, c, text, send=True, files=None: (calls.append(send), True)[1])
        assert mgr.reply_from_dashboard(820, "결과", u, send=False) is True
        assert calls == [False]
        assert not hasattr(mgr, "_dashboard_reply_send")
        assert mgr.reply_from_dashboard(820, "결과", u, send=True) is True
        assert calls == [False, True]
    finally:
        mgr.close()


def test_shell_pair_ui_labels_hotkeys_and_open_folder(qapp, tmp_path, monkeypatch):
    """ISSUE-176: 설정 칸 한글 이름·단축키 등록 표·짝 명령 창 열기(env MYSKILLS_PAIR)."""
    import side_bar as sb
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        # 설정 선택 상자 한글 표시
        labels = [mgr.shell_pair_send.itemText(i) for i in range(mgr.shell_pair_send.count())]
        assert labels == ["보내기", "넣기만", "알림만"]
        assert any(isinstance(w, cp.QLabel) and w.text() == "명령 창 결과" for w in mgr.findChildren(cp.QLabel))

        # 단축키·HOTKEY_LABELS
        for idx in (1, 2, 3):
            key = f"shell_{idx}"
            assert cp.DEFAULT_HOTKEYS[key] == f"Ctrl+Alt+{idx}"
            assert key in cp.HOTKEY_IDS and key in sb.HOTKEY_LABELS
        assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)

        # open_shell_folder: 폴더가 있으면 Popen 에 MYSKILLS_PAIR 전달
        folder = tmp_path / "work1"
        folder.mkdir()
        mgr.cfg["shell_folders"] = [str(folder), "", ""]
        spawned = []
        monkeypatch.setattr(cp.shutil, "which", lambda _n: None)
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args, env=None, **_k: spawned.append((args, env)))
        monkeypatch.setattr(mgr, "foreground_key", lambda: "Profile 2")
        mgr.open_shell_folder(0)
        assert spawned and spawned[0][1]["MYSKILLS_PAIR"] == "계정2"
        assert str(folder) in " ".join(spawned[0][0])

        # 우클릭용 명시적 profile_key
        mgr.open_shell_folder(0, profile_key="Profile 1")
        assert spawned[-1][1]["MYSKILLS_PAIR"] == "계정1"
    finally:
        mgr.close()


def test_usage_cut_reply_is_interrupted_not_finished():
    """사용량으로 끊긴 답은 '중단됨' — '끝남'으로 적혀 이어지지 않던 것(ISSUE-196)."""
    def state(text):
        return cp.close_state({"streaming": False, "messages": [{"who": "Claude", "text": text}]})
    cut = ["MR 상태와 병합 내용을 확인하는 중. 일시 중지됨: 무료 사용량은 오후 8:40 이후 다시 제공됩니다. 그때 계속하세요. 오후 6:37",
           "I’m doing that now.\n일시 중지됨: 12월 24일 오전 12:40에 무료 사용량이 다시 제공됩니다. 그때 계속하세요.\n오후 7:52",
           "고쳐 커밋하고 MR을 올립니다. 사용량 제한이 초기화되는 시각: 오후 6:00 오후 1:10"]
    assert [state(t) for t in cut] == ["interrupted"] * 3
    assert state("화면에 '일시 중지됨: 무료 사용량은 오후 8:40 이후 다시 제공됩니다' 가 뜨는 까닭을 찾아 고쳤습니다. "
                 "시험 12개가 통과했고 저장소에 올려 합쳤습니다.") == "done"   # 답 속 인용
    # 옛 기록(finish 칸 없음)도 끝 글로 가른다
    assert not any(cp.record_finished({"state": "done", "last": t}) for t in cut)
    assert cp.record_finished({"state": "done", "last": "출력은 대기 ⏳입니다. 사용자가 결정하거나 해줄 일: 없음 오전 6:10"})
    assert not cp.record_finished({"state": "done", "last": "Search: 게스트로 둘러보기 오후 6:32"})
    assert not cp.record_finished({"state": "asking", "finish": "finished"}) and not cp.record_finished(None)


def test_finished_spent_account_opens_new_chat_only(qapp, tmp_path, monkeypatch):
    """끝난 계정은 새 대화만 열고 누르거나 보내지 않는다. 하던 계정은 그 대화로 이어 간다(ISSUE-196)."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
        chat2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
        at = (cp.datetime.now() - cp.timedelta(hours=1)).isoformat(timespec="minutes")
        done = {"state": "done", "finish": "finished", "at": at, "resume": "", "url": chat2, "title": "끝난 일"}
        mgr.cfg["closed_states"] = {
            mgr.sid("Profile 1"): {"state": "interrupted", "at": at, "resume": "", "url": chat1, "title": "하던 일"},
            mgr.sid("Profile 2"): dict(done)}
        mgr.windows = {}
        launched, shown = [], []
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        monkeypatch.setattr(mgr, "default_project_of", lambda key: (("홈페이지", "pid-1"), ""))
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, seconds=6: shown.append(text))
        assert mgr.resume_spent_from_band() == 2
        assert launched == [("Profile 1", chat1, True), ("Profile 2", "https://claude.ai/project/pid-1", True)]
        assert set(mgr.pending_continue) == {"Profile 1"} and mgr.pending_send == {"Profile 1"}
        assert "끝난 일이라 새 대화로" in shown[0] and shown[0].count("새 대화로") == 1
        assert mgr.closed_state("Profile 2") is None   # 한 번 열면 목록에서 빠짐

        # 카드 [열고 이어서] 도 같다 · 저장된 프로젝트가 없으면 새 채팅
        launched.clear()
        mgr.cfg["closed_states"][mgr.sid("Profile 2")] = dict(done)
        monkeypatch.setattr(mgr, "default_project_of", lambda key: (None, ""))
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        mgr.dashboard.actions.put({"action": "resume", "key": "Profile 2", "hwnd": 0})
        mgr.handle_dashboard_actions()
        mgr.dashboard = None
        assert launched == [("Profile 2", "https://claude.ai/new", True)] and "Profile 2" not in mgr.pending_continue

        # 창이 이미 열려 있으면 이을 것이 없다
        mgr.cfg["closed_states"][mgr.sid("Profile 2")] = dict(done)
        mgr.windows = {802: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2}}
        assert mgr.spent_open_targets() == []
        mgr.windows = {}
    finally:
        mgr.close()


def test_issue146_bare_number_keeps_its_own_number_and_old_name_does_not_pile_up(qapp, tmp_path, monkeypatch):
    names = {"T148": "받은노트 정리", "T149": "이론 넣기"}
    assert cp.title_description("T148", names) == "" and cp.title_description("T142 · T135", names) == ""
    assert cp.title_description("T148 받은노트 정리", names) == ""
    assert cp.title_description("T148 받은노트 정리 · 표 고치기", names) == "표 고치기"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        scheduled = []
        monkeypatch.setattr(mgr, "schedule_auto_chat_title", lambda _h, _u, title: scheduled.append(title))
        monkeypatch.setattr(mgr, "group_of", lambda _key: "옵시디언")
        monkeypatch.setattr(mgr, "others_work_keys", lambda _key: ())
        mgr.windows = {81: {"key": "vault", "chat_url": "https://claude.ai/chat/a146"}}
        board = {"tasks": {k: {"name": v} for k, v in names.items()}, "owners": {}}
        mgr.task_boards = {"옵시디언": board}
        other = {"messages": [{"who": "Claude", "text": "T149 는 다음에 합니다."}]}
        title = ["T148 ✅ - Claude"]
        monkeypatch.setattr(cp, "win_title", lambda _h: title[0])
        mgr.cfg["auto_title_mode"] = "hard"
        mgr.maybe_auto_task_title(81, other)
        assert scheduled == ["T148 받은노트 정리 ✅"]   # 답에 나온 T149 로 바꾸지 않고 ✅ 도 그대로
        scheduled.clear()
        mgr.task_boards = {"옵시디언": {"tasks": {"T148": {}, "T149": {}}, "owners": {}}}
        mgr.maybe_auto_task_title(81, other)
        assert scheduled == []   # 이름이 없으면 전처럼 그대로
        mgr.task_boards = {"옵시디언": board}
        mgr.cfg["auto_title_mode"] = "always"
        title[0] = "T148 받은노트 정리 - Claude"
        mgr.__dict__.pop("_title_seen", None)
        mgr.maybe_auto_task_title(81, other)
        assert scheduled and scheduled[-1].startswith("T149 이론 넣기") and "받은노트" not in scheduled[-1]
    finally:
        mgr.close()
