"""문제 신고 단축키·묶음 저장·현황판 API(ISSUE-151) 단위·UI 시험."""
import copy
import http.client
import json
import re
import time
from datetime import datetime, timedelta

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

import chrome_profiles as cp
import confirm_check as cc
import dashboard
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


def test_write_problem_report_five_files_and_capture_failure(tmp_path, monkeypatch):
    now = datetime(2026, 12, 19, 12, 0, 0)
    base_dir = tmp_path / "data"
    cfg_path = tmp_path / "shared" / "config.json"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text("{}", encoding="utf-8")
    (cfg_path.parent / "writer.json").write_text(
        json.dumps({"pc": "TESTPC", "since": "2026-12-19T11:50:00", "config_hash": "abc"}),
        encoding="utf-8",
    )

    def fake_git(args, cwd, timeout=5.0):
        if args == ["rev-parse", "HEAD"]:
            return "deadbeef1234"
        if args[0] == "log":
            return "deadbeef 12-19 11:55 fix: 예시 커밋"
        return ""

    monkeypatch.setattr(cp, "_run_git_readonly", fake_git)

    img = QImage(16, 16, QImage.Format.Format_RGB32)
    img.fill(QColor("#336699"))
    snapshot = {
        "mode": "full",
        "automation": {"auto_click": True, "allow_level": "all"},
        "allow_level": "all",
        "claude_excluded_count": 2,
        "group_count": 4,
        "process_note": "pid 1234 · 부른 길 test",
        "worktree_read_only": True,
    }
    name, folder = cp.write_problem_report(
        base_dir,
        snapshot,
        note="단추가 안 눌림",
        screen_image=img,
        writer_cfg_path=cfg_path,
        repo_root=tmp_path,
        now=now,
    )
    assert name == "20261219-120000"
    assert sorted(p.name for p in folder.iterdir()) == [
        "README.txt",
        "commits.txt",
        "log.txt",
        "screen.png",
        "state.json",
    ]
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert state["mode"] == "full"
    assert state["automation"] == {"auto_click": True, "allow_level": "all"}
    assert state["allow_level"] == "all"
    assert state["claude_excluded_count"] == 2
    assert state["group_count"] == 4
    assert state["writer"]["pc"] == "TESTPC"
    assert state["process_note"] == "pid 1234 · 부른 길 test"
    assert state["code_commit"] == "deadbeef1234"
    assert state["worktree_read_only"] is True
    assert "deadbeef 12-19 11:55 fix: 예시 커밋" in (folder / "commits.txt").read_text(encoding="utf-8")
    readme = (folder / "README.txt").read_text(encoding="utf-8")
    assert "2026-12-19 12:00:00" in readme and "단추가 안 눌림" in readme

    # 캡처 실패(None) + git 실패("") 대역이면 screen.png 없이도 나머지 4개 파일은 생성됨
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    name2, folder2 = cp.write_problem_report(
        base_dir,
        snapshot,
        note="",
        screen_image=None,
        writer_cfg_path=cfg_path,
        repo_root=tmp_path,
        now=now + timedelta(seconds=1),
    )
    assert name2 == "20261219-120001"
    assert sorted(p.name for p in folder2.iterdir()) == [
        "README.txt",
        "commits.txt",
        "log.txt",
        "state.json",
    ]
    assert (folder2 / "commits.txt").read_text(encoding="utf-8") == ""
    assert json.loads((folder2 / "state.json").read_text(encoding="utf-8"))["code_commit"] == ""


def test_write_problem_report_filters_logs_older_than_30_minutes(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    now = datetime(2026, 12, 19, 12, 0, 0)
    base_dir = tmp_path / "data"
    diag_dir = base_dir / "diagnostics"
    diag_dir.mkdir(parents=True)

    old_ts = (now - timedelta(minutes=35)).strftime("%Y-%m-%d %H:%M:%S")
    new_ts = (now - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    (base_dir / "automation.log").write_text(
        f"[{old_ts}] 오래된 자동화\n  OLD_AUTO_DETAIL\n"
        f"[{new_ts}] 최근 자동화\n  user@example.com NEW_AUTO_DETAIL\n",
        encoding="utf-8",
    )
    (base_dir / "error.log").write_text(
        f"[{old_ts}]\nOLD_ERROR\n"
        f"[{new_ts}]\nNEW_ERROR\n",
        encoding="utf-8",
    )
    old_iso = (now - timedelta(minutes=40)).astimezone().isoformat(timespec="seconds")
    new_iso = (now - timedelta(minutes=5)).astimezone().isoformat(timespec="seconds")
    new_iso2 = (now - timedelta(minutes=25)).astimezone().isoformat(timespec="seconds")
    (diag_dir / "events.1.jsonl").write_text(
        json.dumps({"time": old_iso, "event": "old_rotated"}) + "\n"
        + json.dumps({"time": new_iso2, "event": "recent_rotated"}) + "\n",
        encoding="utf-8",
    )
    (diag_dir / "events.jsonl").write_text(
        json.dumps({"time": old_iso, "event": "old_event"}) + "\n"
        + json.dumps({"time": new_iso, "event": "recent_event"}) + "\n",
        encoding="utf-8",
    )

    _, folder = cp.write_problem_report(
        base_dir,
        {"mode": "standard"},
        writer_cfg_path=tmp_path / "config.json",
        repo_root=tmp_path,
        now=now,
    )
    log_text = (folder / "log.txt").read_text(encoding="utf-8")
    assert "OLD_AUTO_DETAIL" not in log_text
    assert "NEW_AUTO_DETAIL" in log_text
    assert "user@example.com" in log_text  # 로컬 전용이므로 이메일은 그대로 유지
    assert "OLD_ERROR" not in log_text
    assert "NEW_ERROR" in log_text
    assert "old_rotated" not in log_text
    assert "recent_rotated" in log_text
    assert "old_event" not in log_text
    assert "recent_event" in log_text


def test_write_problem_report_keeps_latest_20(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    base_dir = tmp_path / "data"
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True)
    for i in range(20):
        (reports_dir / f"20261219-1000{i:02d}").mkdir()

    now = datetime(2026, 12, 19, 10, 0, 20)
    _, newest = cp.write_problem_report(
        base_dir,
        {"mode": "full"},
        writer_cfg_path=tmp_path / "config.json",
        repo_root=tmp_path,
        now=now,
    )
    remaining = sorted(p.name for p in reports_dir.iterdir() if p.is_dir())
    assert len(remaining) == 20
    assert "20261219-100000" not in remaining
    assert "20261219-100001" in remaining
    assert newest.name == "20261219-100020"
    assert remaining[-1] == "20261219-100020"


def test_write_problem_report_never_reads_env_or_secret_token(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    base_dir = tmp_path / "data"
    repo_root = tmp_path / "repo"
    base_dir.mkdir(parents=True)
    repo_root.mkdir(parents=True)
    secret_env = "SUPER_SECRET_ENV_VALUE_987654"
    secret_token = "DASHBOARD_SECRET_TOKEN_112233"
    (base_dir / ".env").write_text(f"API_KEY={secret_env}\n", encoding="utf-8")
    (repo_root / ".env").write_text(f"OTHER_KEY={secret_env}\n", encoding="utf-8")
    (base_dir / "dashboard.json").write_text(
        json.dumps({"url": f"http://127.0.0.1:8765/?t={secret_token}", "token": secret_token}),
        encoding="utf-8",
    )

    _, folder = cp.write_problem_report(
        base_dir,
        {"mode": "full", "automation": {}, "allow_level": "all"},
        note="비밀값 미포함 확인",
        writer_cfg_path=tmp_path / "config.json",
        repo_root=repo_root,
        now=datetime(2026, 12, 19, 12, 5, 0),
    )
    for path in folder.iterdir():
        if path.suffix in (".txt", ".json"):
            content = path.read_text(encoding="utf-8")
            assert secret_env not in content
            assert secret_token not in content


def test_report_hotkey_unique_and_labeled():
    assert cp.DEFAULT_HOTKEYS["report"] == "Ctrl+Alt+Q"
    assert "report" in cp.HOTKEY_IDS
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    mods, vk = cp.parse_hotkey(cp.DEFAULT_HOTKEYS["report"])
    assert mods and vk == ord("Q")

    norm = [str(v).strip().lower() for v in cp.DEFAULT_HOTKEYS.values()]
    assert len(norm) == len(set(norm))
    assert sb.HOTKEY_LABELS["report"] == "문제 신고"
    assert any("Ctrl+Alt+Q" in line and "문제 신고" in line for line in sb.hotkey_sheet_lines(cp.DEFAULT_HOTKEYS))


def test_dashboard_problem_report_and_manager_cancel_signal(qapp, tmp_path, monkeypatch):
    srv = dashboard.DashboardServer(port=0)
    srv.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
        conn.request(
            "POST",
            f"/api/action?t={srv.token}",
            body=json.dumps({"action": "problem_report", "note": "  화면이   멈춤\n테스트  "}),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        assert resp.status == 200
        conn.close()
        queued = srv.actions.get_nowait()
        assert queued == {"action": "problem_report", "key": "", "hwnd": 0, "note": "화면이 멈춤 테스트"}
    finally:
        srv.stop()

    cp.reset_confirm_signals()
    logs = []
    balloons = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path / "data")
    monkeypatch.setattr(cp, "_capture_all_screens", lambda: None)
    monkeypatch.setattr(cp, "_capture_foreground_window", lambda *_a, **_kw: {})
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    monkeypatch.setattr(cp.Manager, "_ask_report_note", lambda _self: "")

    mgr = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(mgr.tray, "showMessage", lambda title, msg: balloons.append((title, msg)))
    logs.clear()

    folder = mgr.make_problem_report(sync=True, now=datetime(2026, 12, 19, 12, 10, 0))
    assert folder is not None and folder.is_dir()
    assert "reports/20261219-121000" in balloons[0][1]
    assert any(t == "문제 신고 (ISSUE-151)" and str(folder) in ls[0] for t, ls in logs)
    sig_titles = [t for t, _ in logs if t.startswith("확인 신호 — ")]
    assert len(sig_titles) == 1
    assert sig_titles[0] == "확인 신호 — 문제 신고 묶음 20261219-121000 (ISSUE-151)"
    assert any(re.search(p, sig_titles[0]) for p in cc.SIGNALS[151]["ok"])
    assert any("문제 신고" in a.text() for a in mgr.tray_menu.actions())

    called = []
    monkeypatch.setattr(mgr, "make_problem_report", lambda *a, **kw: called.append(True))
    mgr.on_hotkey(cp.HOTKEY_IDS["report"])
    assert called == [True]
    mgr.close()


def _fake_bgra_image(w: int, h: int, color: QColor = QColor("#224488")) -> tuple[bytes, int, int]:
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(color)
    return bytes(img.constBits())[: w * h * 4], w, h


def test_problem_report_captures_foreground_window_before_dialog(qapp, tmp_path, monkeypatch):
    cp.reset_confirm_signals()
    logs = []
    order = []
    mgr = _make_manager(tmp_path, monkeypatch)
    mgr_hwnd = int(mgr.winId())
    other_hwnd = mgr_hwnd + 12345
    long_title = "아주 긴 작업 창 제목입니다 — 1234567890"

    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path / "data")
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    monkeypatch.setattr(cp, "_capture_all_screens", lambda: QImage(20, 20, QImage.Format.Format_RGB32))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: (order.append("fg"), other_hwnd)[1])
    monkeypatch.setattr(cp.win32gui, "GetAncestor", lambda h, _f: h)
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda _h: True)
    monkeypatch.setattr(cp.win32gui, "GetClassName", lambda _h: "Chrome_WidgetWin_1")
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _h: long_title)
    monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)
    monkeypatch.setattr(cp.win32gui, "GetWindowRect", lambda _h: (100, 100, 240, 220))
    monkeypatch.setattr(cp.win32api, "GetSystemMetrics", lambda idx: {76: 0, 77: 0, 78: 1920, 79: 1080}.get(idx, 0))
    monkeypatch.setattr(cp, "_visible_window_rect", lambda _h: ((100, 100, 240, 220), (108, 100, 232, 212)))
    monkeypatch.setattr(cp, "capture_bits", lambda _h: (order.append("capture"), _fake_bgra_image(140, 120))[1])
    monkeypatch.setattr(cp.Manager, "_ask_report_note", lambda _self: (order.append("dialog"), "메모")[1])

    try:
        logs.clear()
        folder = mgr.make_problem_report(sync=True, now=datetime(2026, 12, 20, 12, 21, 0))
        assert order.index("fg") < order.index("capture") < order.index("dialog")
        front_path = folder / "front.png"
        assert front_path.is_file()
        front_img = QImage(str(front_path))
        assert (front_img.width(), front_img.height()) == (124, 112)
        readme = (folder / "README.txt").read_text(encoding="utf-8")
        assert f"앞 창: {long_title} (front.png)" in readme
        sig_175 = [t for t, _ in logs if "ISSUE-175" in t]
        assert sig_175 == [f"확인 신호 — 신고 앞 창 캡처: {long_title[:20]} (ISSUE-175)"]

        # 앞 창이 매니저 자신이면 front.png 없음, 확인 신호 175 없음
        logs.clear()
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: mgr_hwnd)
        folder_self = mgr.make_problem_report(sync=True, note="매니저", ask=False, now=datetime(2026, 12, 20, 12, 22, 0))
        assert not (folder_self / "front.png").exists()
        readme_self = (folder_self / "README.txt").read_text(encoding="utf-8")
        assert "앞 창" not in readme_self
        assert not [t for t, _ in logs if "ISSUE-175" in t]

        # 앞 창이 최소화·화면 밖이면 건너뛰고 README 에 까닭
        logs.clear()
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: other_hwnd)
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: True)
        folder_min = mgr.make_problem_report(sync=True, note="최소화", ask=False, now=datetime(2026, 12, 20, 12, 23, 0))
        assert not (folder_min / "front.png").exists()
        assert "앞 창 캡처 못 함 — 최소화됨" in (folder_min / "README.txt").read_text(encoding="utf-8")
        assert not [t for t, _ in logs if "ISSUE-175" in t]

        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)
        monkeypatch.setattr(cp, "_visible_window_rect", lambda _h: ((-3000, -3000, -2800, -2800), (-3000, -3000, -2800, -2800)))
        folder_off = mgr.make_problem_report(sync=True, note="화면밖", ask=False, now=datetime(2026, 12, 20, 12, 24, 0))
        assert not (folder_off / "front.png").exists()
        assert "앞 창 캡처 못 함 — 화면 밖" in (folder_off / "README.txt").read_text(encoding="utf-8")
    finally:
        mgr.close()


def test_report_dialog_retries_activation_until_it_is_foreground(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    activations = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda n, msg, **_kw: signals.append((n, msg)))
    active_hwnd = {"value": -1}
    def activate(hwnd):
        activations.append(hwnd)
        if len(activations) >= 3:
            active_hwnd["value"] = hwnd
        return active_hwnd["value"] == hwnd
    monkeypatch.setattr(cp, "activate", activate)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: active_hwnd["value"])
    def close_dialog():
        dialog = qapp.activeModalWidget()
        if dialog:
            dialog.accept()
    cp.QTimer.singleShot(1500, close_dialog)
    try:
        assert mgr._ask_report_note() == ""
        assert len(activations) >= 3
        assert any(n == 256 and msg.startswith("신고 창 바로 앞으로:") for n, msg in signals)
    finally:
        mgr.close()


def test_report_dialog_stops_delayed_focus_after_close(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    activations = []
    mgr._problem_report_started_at = None
    monkeypatch.setattr(cp, "activate", lambda hwnd: activations.append(hwnd) or False)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: -1)
    cp.QTimer.singleShot(20, lambda: qapp.activeModalWidget().accept() if qapp.activeModalWidget() else None)
    try:
        assert mgr._ask_report_note() == ""
        count_after_close = len(activations)
        QTest.qWait(350)
        assert len(activations) == count_after_close
    finally:
        mgr.close()


def test_task_done_finished_shows_status_notifies_and_refreshes(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    notices = []
    refreshed = []
    read_groups = []
    logs = []
    monkeypatch.setattr(mgr, "notify", lambda title, msg, popup_seconds=None: notices.append((title, msg, popup_seconds)))
    monkeypatch.setattr(mgr, "isVisible", lambda: True)
    monkeypatch.setattr(mgr.right_tabs, "currentIndex", lambda: 0)
    monkeypatch.setattr(mgr, "refresh_task_tabs", lambda: refreshed.append(True))
    monkeypatch.setattr(mgr, "read_task_board", lambda group: read_groups.append(group))
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
    try:
        # 1. 건너뜀(이미 끝난 상태)
        mgr._on_task_done_finished({
            "group": "옵시디언",
            "repo_label": "leechangsu",
            "tids": ["T20"],
            "result": {"done": [], "skipped": {"T20": "T20: 이미 끝난 상태(완료(선생님 확인 12-20 19:58))"}, "commit": "", "error": ""},
        })
        assert mgr.statusBar().currentMessage() == "T20 은 이미 완료 — 바꿀 것 없음"
        assert notices[-1][1] == "T20 은 이미 완료 — 바꿀 것 없음"
        assert refreshed and read_groups == ["옵시디언"]
        assert logs[-1][0] == "완료로 적기 (ISSUE-175)"

        # 2. 바꿈
        refreshed.clear()
        read_groups.clear()
        mgr._on_task_done_finished({
            "group": "옵시디언",
            "repo_label": "leechangsu",
            "tids": ["T20"],
            "result": {"done": ["T20"], "skipped": {}, "commit": "abcdef1234", "error": ""},
        })
        assert "✔ T20 완료로 적음" in mgr.statusBar().currentMessage()
        assert "✔ T20 완료로 적음" in notices[-1][1]
        assert refreshed and read_groups == ["옵시디언"]

        # 3. 실패
        refreshed.clear()
        read_groups.clear()
        mgr._on_task_done_finished({
            "group": "옵시디언",
            "repo_label": "leechangsu",
            "tids": ["T20"],
            "result": {"done": [], "skipped": {}, "commit": "", "error": "push 거절"},
        })
        assert "push 거절" in mgr.statusBar().currentMessage()
        assert "push 거절" in notices[-1][1]
        assert not refreshed and not read_groups

        # 4. 단일 작업표 읽기 완료 시 task_boards_ver 증가 + 캐시 무효화 + 즉시 갱신
        before_ver = mgr.task_boards_ver
        mgr._on_single_task_board({"옵시디언": {"tasks": {}}})
        assert mgr.task_boards_ver == before_ver + 1
        assert refreshed
    finally:
        mgr.close()


def test_auto_report_once_per_day(qapp, tmp_path, monkeypatch):
    import failure_watch as fw

    fw.reset()
    cp.reset_confirm_signals()
    logs = []
    balloons = []
    status_msgs = []
    dash_notes = []
    calls = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, list(lines))))
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path / "data")
    monkeypatch.setattr(cp, "_capture_all_screens", lambda: None)
    monkeypatch.setattr(cp, "_capture_foreground_window", lambda *_a, **_kw: {})
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")

    def _forbid_dialog(*_a, **_kw):
        raise AssertionError("자동 신고에서는 QInputDialog 를 띄우면 안 됩니다")

    monkeypatch.setattr(cp.Manager, "_ask_report_note", _forbid_dialog)
    mgr = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(mgr.tray, "showMessage", lambda title, msg: balloons.append((title, msg)))
    monkeypatch.setattr(mgr.statusBar(), "showMessage", lambda msg, *_a: status_msgs.append(msg))
    monkeypatch.setattr(mgr, "dashboard_note", lambda *_a, **_kw: dash_notes.append((_a, _kw)))

    real_make = mgr.make_problem_report

    def _sync_make(*args, **kwargs):
        calls.append((kwargs.get("note"), kwargs.get("ask"), kwargs.get("quiet")))
        kwargs["sync"] = True
        return real_make(*args, **kwargs)

    monkeypatch.setattr(mgr, "make_problem_report", _sync_make)
    logs.clear()

    days_file = cp.state_log.state_dir() / "auto_report_days.json"
    try:
        day1 = datetime(2026, 12, 23, 9, 0, 0)
        fw.note("소진으로 연 창 이어서 못 함", ["187 (u@e.com) — 오류"], now=day1.timestamp())
        assert mgr._auto_report_new_failures(day1) == []   # 첫 바퀴는 적어 둔 날짜를 뒤에서 읽기만(ISSUE-252)
        mgr._auto_report_days_loaded((True, None, None, 0.0))   # 화면을 돌리면 매니저의 다른 일까지 끼어들어 직접 넘긴다
        assert mgr._auto_report_new_failures(day1) == ["자동: 이어서 187"]
        assert calls == [("자동: 이어서 187", False, True)]
        # 조용히 저장: 풍선·상태줄·현황판 알림·ISSUE-151 확인 신호 없음
        assert balloons == []
        assert status_msgs == []
        assert dash_notes == []
        assert not [t for t, _ in logs if t.startswith("확인 신호 — ")]
        assert any(t == "문제 신고 자동 (ISSUE-183)" for t, _ in logs)
        auto_dirs = [p.name for p in (tmp_path / "data" / "reports").iterdir() if p.is_dir()]
        assert len(auto_dirs) == 1 and auto_dirs[0].endswith("-auto")

        # 같은 날 같은 실패 재확인 → 안 부름
        assert mgr._auto_report_new_failures(day1 + timedelta(minutes=5)) == []
        assert len(calls) == 1

        # 같은 날 같은 기능의 다른 계정 실패 → 하루 한 번이라 안 부름
        t1b = day1 + timedelta(minutes=10)
        fw.note("소진으로 연 창 이어서 못 함", ["직장 (u@e.com) — 오류"], now=t1b.timestamp())
        assert mgr._auto_report_new_failures(t1b) == []
        assert len(calls) == 1

        # 매니저가 다시 켜져도(메모리 비움) 하루 한 번
        for _ in range(500):   # 날짜 쓰기도 뒤에서 — 파일에 적힌 뒤 다시 켠 것처럼
            if days_file.exists():
                break
            time.sleep(0.01)
        mgr._auto_report_days_loaded((True, cp.config_merge.read_json(days_file), None, 0.0))
        mgr._seen_active_failure_ids = set()
        assert mgr._auto_report_new_failures(t1b) == []
        assert len(calls) == 1

        # 같은 날 다른 기능 실패 → 한 번 부름
        t1c = day1 + timedelta(minutes=15)
        fw.check_tasks([{"name": "daily", "result": 1, "last": "", "next": ""}], now=t1c.timestamp())
        assert mgr._auto_report_new_failures(t1c) == ["자동: 예약 작업 daily"]
        assert len(calls) == 2

        # 다음 날 같은 기능의 새 실패 → 다시 한 번 부름
        day2 = datetime(2026, 12, 24, 9, 0, 0)
        fw.note("소진으로 연 창 이어서 못 함", ["188 (u@e.com) — 오류"], now=day2.timestamp())
        assert mgr._auto_report_new_failures(day2) == ["자동: 이어서 188"]
        assert len(calls) == 3
    finally:
        fw.reset()
        cp.reset_confirm_signals()
        mgr.close()


def test_auto_report_keeps_teacher_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "_run_git_readonly", lambda *_a, **_kw: "")
    base_dir = tmp_path / "data"
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True)
    teacher_names = [f"20261223-1000{i:02d}" for i in range(20)]
    for name in teacher_names:
        (reports_dir / name).mkdir()

    # 자동 묶음 12개 생성 → 사람 신고 20개는 하나도 안 지워지고 자동은 최신 10개만 남음
    for i in range(12):
        cp.write_problem_report(
            base_dir,
            {"mode": "full"},
            note=f"자동: 이어서 {i}",
            writer_cfg_path=tmp_path / "config.json",
            repo_root=tmp_path,
            now=datetime(2026, 12, 23, 10, 1, i),
            auto=True,
        )

    manual_after_auto = sorted(p.name for p in reports_dir.iterdir() if p.is_dir() and not p.name.endswith("-auto"))
    auto_after = sorted(p.name for p in reports_dir.iterdir() if p.is_dir() and p.name.endswith("-auto"))
    assert manual_after_auto == teacher_names
    assert len(auto_after) == cp.REPORT_AUTO_KEEP_COUNT == 10
    assert "20261223-100100-auto" not in auto_after
    assert "20261223-100101-auto" not in auto_after
    assert auto_after[0] == "20261223-100102-auto"
    assert auto_after[-1] == "20261223-100111-auto"

    # 사람 신고 1개를 추가해도 자동 묶음 10개는 그대로 유지되고 사람 신고만 20개로 정리됨
    cp.write_problem_report(
        base_dir,
        {"mode": "full"},
        note="직접 신고",
        writer_cfg_path=tmp_path / "config.json",
        repo_root=tmp_path,
        now=datetime(2026, 12, 23, 10, 2, 0),
        auto=False,
    )
    manual_final = sorted(p.name for p in reports_dir.iterdir() if p.is_dir() and not p.name.endswith("-auto"))
    auto_final = sorted(p.name for p in reports_dir.iterdir() if p.is_dir() and p.name.endswith("-auto"))
    assert len(manual_final) == 20
    assert "20261223-100000" not in manual_final
    assert manual_final[-1] == "20261223-100200"
    assert auto_final == auto_after
