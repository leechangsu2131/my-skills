from datetime import datetime, timedelta
from types import SimpleNamespace
import os
import sys
import time

import pytest

import power


KO_POWERCFG_Q = """\
전원 구성표 GUID: a1841308-3541-4fab-bc81-f71556f20b4a  (절전)
  GUID 별칭: SCHEME_MAX
  하위 그룹 GUID: 238c9fa8-0aad-41ed-83f4-97be242c8f20  (절전)
    GUID 별칭: SUB_SLEEP
    전원 설정 GUID: 29f6c1db-86da-48c5-9fdb-f2b67b1f44da  (다음 시간 후 절전 모드로 전환)
      GUID 별칭: STANDBYIDLE
      가능한 최소 설정: 0x00000000
      가능한 최대 설정: 0xffffffff
      가능한 설정 증가: 0x00000001
      가능한 설정 단위: 초
    현재 AC 전원 설정 색인: 0x00000e10
    현재 DC 전원 설정 색인: 0x00000258
"""

EN_POWERCFG_Q = """\
Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)
  GUID Alias: SCHEME_BALANCED
  Subgroup GUID: 238c9fa8-0aad-41ed-83f4-97be242c8f20  (Sleep)
    GUID Alias: SUB_SLEEP
    Power Setting GUID: 9d7815a6-7ee4-497e-8888-515a05f02364  (Hibernate after)
      GUID Alias: HIBERNATEIDLE
      Minimum Possible Setting: 0x00000000
      Maximum Possible Setting: 0xffffffff
      Possible Setting Increment: 0x00000001
      Possible Setting Units: Seconds
    Current AC Power Setting Index: 0x00000000
    Current DC Power Setting Index: 0x0000012c
"""

OTHER_LANG_POWERCFG_Q = """\
GUID de combinaison : 381b4222-f694-41f0-9685-ff5bb260df2e
  GUID du sous-groupe : 238c9fa8-0aad-41ed-83f4-97be242c8f20
    GUID du paramètre : 3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e
      Paramètre minimal possible : 0x00000000
      Paramètre maximal possible : 0xffffffff
      Incrément possible : 0x00000001
    Index CA actuel : 0x0000012c
    Index CC actuel : 0x00000078
"""


def test_parse_powercfg_q_korean_english_zero_and_invalid():
    assert power.parse_powercfg_q(KO_POWERCFG_Q) == {"ac": 60, "dc": 10}
    assert power.parse_powercfg_q(EN_POWERCFG_Q) == {"ac": 0, "dc": 5}
    assert power.parse_powercfg_q(OTHER_LANG_POWERCFG_Q) == {"ac": 5, "dc": 2}
    assert power.format_minutes(0) == "안 함"
    assert power.format_minutes(60) == "60분"
    assert power.format_minutes(None) == "읽지 못함"

    assert power.parse_powercfg_q("") == {"ac": None, "dc": None}
    assert power.parse_powercfg_q("잘못된 매개 변수입니다.") == {"ac": None, "dc": None}
    assert power.parse_powercfg_q("가능한 최소 설정: 0x00000000\n가능한 최대 설정: 0xffffffff") == {
        "ac": None,
        "dc": None,
    }


def test_read_power_decodes_utf8_and_cp949(monkeypatch):
    def fake_run(cmd, **_kw):
        setting = cmd[-1]
        if setting == "STANDBYIDLE":
            return SimpleNamespace(returncode=0, stdout=KO_POWERCFG_Q.encode("utf-8"), stderr=b"")
        if setting == "VIDEOIDLE":
            return SimpleNamespace(returncode=0, stdout=EN_POWERCFG_Q.encode("cp949", errors="ignore"), stderr=b"")
        return SimpleNamespace(returncode=0, stdout=KO_POWERCFG_Q.encode("cp949"), stderr=b"")

    monkeypatch.setattr(power.subprocess, "run", fake_run)
    res = power.read_power()
    assert res == {
        "standby": {"ac": 60, "dc": 10},
        "video": {"ac": 0, "dc": 5},
        "hibernate": {"ac": 60, "dc": 10},
    }


def test_parse_and_read_requests():
    sample_mixed = """\
DISPLAY:
없음.

SYSTEM:
[PROCESS] \\Device\\HarddiskVolume3\\chrome.exe
오디오 스트림이 현재 사용 중입니다.

AWAYMODE:
None.

EXECUTION:
[PROCESS] \\Device\\HarddiskVolume3\\python.exe

PERFBOOST:
[DRIVER] Legacy Kernel Caller
"""
    items, note = power.parse_powercfg_requests(sample_mixed)
    assert items == [
        "[SYSTEM] [PROCESS] \\Device\\HarddiskVolume3\\chrome.exe",
        "[SYSTEM] 오디오 스트림이 현재 사용 중입니다.",
        "[EXECUTION] [PROCESS] \\Device\\HarddiskVolume3\\python.exe",
    ]
    assert "3개" in note

    sample_empty = "DISPLAY:\nNone.\n\nSYSTEM:\n없음.\n\nEXECUTION:\nNone.\n"
    items_empty, _ = power.parse_powercfg_requests(sample_empty)
    assert items_empty == []

    err_ko = "이 명령에는 관리자 권한이 필요하며 관리자 권한 명령 프롬프트에서 명령을 실행해야 합니다."
    assert power.parse_powercfg_requests(err_ko, returncode=1)[0] is None
    assert "관리자 권한" in power.parse_powercfg_requests(err_ko, returncode=1)[1]

    err_en = "This command requires administrator privileges and must be executed from an elevated command prompt."
    assert power.parse_powercfg_requests(err_en, returncode=1)[0] is None
    assert power.parse_powercfg_requests("", returncode=0)[0] is None


def test_read_requests_subprocess_permission_error(monkeypatch):
    err_bytes = "이 명령에는 관리자 권한이 필요하며...".encode("utf-8")
    monkeypatch.setattr(
        power.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(returncode=1, stdout=b"", stderr=err_bytes),
    )
    items, note = power.read_requests()
    assert items is None
    assert "관리자 권한" in note


def test_standby_command_and_set_standby(monkeypatch):
    assert power.standby_command(30, ac=False) == ["powercfg", "/change", "standby-timeout-dc", "30"]
    assert power.standby_command(0, ac=True) == ["powercfg", "/change", "standby-timeout-ac", "0"]

    seen = []

    def fake_ok(cmd, **_kw):
        seen.append(cmd)
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(power.subprocess, "run", fake_ok)
    assert power.set_standby(30, ac=False) is True
    assert seen == [["powercfg", "/change", "standby-timeout-dc", "30"]]

    monkeypatch.setattr(
        power.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(returncode=1, stdout=b"", stderr="액세스가 거부되었습니다.".encode("utf-8")),
    )
    assert power.set_standby(30, ac=True) is False
    assert "액세스가 거부" in power.last_error()


def _drop(dialog) -> None:
    """닫고 바로 지운다. 닫기만 하면 파이썬이 아무 때나 치우다 'access violation' 으로 가끔 죽었다(100번에 3번, ISSUE-208)."""
    import shiboken6
    dialog.close()
    shiboken6.delete(dialog)


def test_power_dialog_offscreen(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("win32gui")
    from PySide6.QtWidgets import QApplication, QMessageBox
    import chrome_profiles as cp

    app = QApplication.instance() or QApplication(sys.argv)
    assert app is not None

    state = {
        "standby": {"ac": 60, "dc": 10},
        "video": {"ac": 5, "dc": 2},
        "hibernate": {"ac": 0, "dc": 0},
    }
    monkeypatch.setattr(power, "read_power", lambda: state)
    monkeypatch.setattr(power, "requests_task_installed", lambda: False)
    monkeypatch.setattr(power, "read_requests", lambda: (None, power.ADMIN_REQUIRED_MSG))

    dlg = cp.PowerDialog(None, awake_status_fn=lambda: "막는 중 (시각 예약 14:00, 25분 남음)")
    try:
        assert dlg.table.item(0, 0).text() == "60분"
        assert dlg.table.item(0, 1).text() == "10분"
        assert dlg.table.item(2, 0).text() == "안 함"
        assert "25분 남음" in dlg.awake_label.text()
        assert "관리자 권한" in dlg.requests_box.toPlainText()
        assert not dlg.install_task_btn.isHidden()

        calls = []
        monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_kw: QMessageBox.StandardButton.Yes)

        def fake_set(mins, ac=True):
            calls.append((mins, ac))
            state["standby"]["ac" if ac else "dc"] = mins
            return True

        monkeypatch.setattr(power, "set_standby", fake_set)
        dlg.power_source.setCurrentIndex(1)  # DC
        dlg.minutes_spin.setValue(0)
        dlg.apply_standby()
        assert calls == [(0, False)]
        assert dlg.table.item(0, 1).text() == "안 함"

        # 실패 시 이유를 경고 창으로 보여 주고 표는 유지
        warnings = []
        monkeypatch.setattr(power, "set_standby", lambda *_a, **_kw: False)
        monkeypatch.setattr(power, "last_error", lambda: "권한이 없습니다.")
        monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, msg: warnings.append(msg))
        dlg.minutes_spin.setValue(45)
        dlg.apply_standby()
        assert warnings and "권한이 없습니다." in warnings[0]
        assert dlg.table.item(0, 1).text() == "안 함"
    finally:
        _drop(dlg)

    # Manager.power_awake_status 단위 확인
    fake_mgr = SimpleNamespace(
        _awake=True,
        spent_schedule=lambda now_dt=None: {
            "date": (now_dt or datetime.now()).date().isoformat(),
            "time": ((now_dt or datetime.now()) + timedelta(minutes=15)).strftime("%H:%M"),
        },
    )
    msg = cp.Manager.power_awake_status(fake_mgr, datetime(2026, 12, 18, 13, 0))
    assert "막는 중" in msg and "15분 남음" in msg
    fake_mgr._awake = False
    assert cp.Manager.power_awake_status(fake_mgr) == "안 막음"


def test_automation_menu_includes_power_management(monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("win32gui")
    from PySide6.QtWidgets import QMenu
    import chrome_profiles as cp
    from test_chrome_profiles_ui import _make_manager, QApplication

    _ = QApplication.instance() or QApplication(sys.argv)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        actions = []

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                for act in self_menu.actions():
                    actions.append(act.text())
                return None

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        mgr.automation_menu()
        assert any("전원(절전) 관리" in text for text in actions)
    finally:
        mgr.close()


def test_requests_task_installed(monkeypatch):
    seen = []

    def fake_ok(cmd, **_kw):
        seen.append(cmd)
        return SimpleNamespace(returncode=0, stdout=b"TaskName: MySkills-PowerRequests", stderr=b"")

    monkeypatch.setattr(power.subprocess, "run", fake_ok)
    assert power.requests_task_installed() is True
    assert seen == [["schtasks", "/query", "/tn", power.REQUESTS_TASK_NAME]]

    monkeypatch.setattr(
        power.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(returncode=1, stdout=b"", stderr=b"ERROR: cannot find"),
    )
    assert power.requests_task_installed() is False

    def raise_os(*_a, **_kw):
        raise OSError("boom")

    monkeypatch.setattr(power.subprocess, "run", raise_os)
    assert power.requests_task_installed() is False


def test_install_task_command_and_runas_calls(monkeypatch, tmp_path):
    out_path = tmp_path / "내 문서" / "power_requests.txt"
    exe, params = power.install_task_command(out_path)
    assert exe == "powershell.exe"
    assert power.REQUESTS_TASK_NAME in params
    assert "-RunLevel Highest" in params
    assert "New-ScheduledTaskTrigger" not in params
    assert f"''{out_path}''" in params or f"'{out_path}'" in params

    with pytest.raises(ValueError):
        power.install_task_command(tmp_path / "bad\nname.txt")

    # runas 대역 호출 (ctypes.windll.shell32.ShellExecuteW)
    calls = []
    installed = {"value": False}

    def fake_shell_execute(hwnd, verb, file, args, directory, show):
        calls.append((hwnd, verb, file, args, directory, show))
        installed["value"] = True
        return 42

    monkeypatch.setattr(power, "requests_output_path", lambda: out_path)
    monkeypatch.setattr(power, "requests_task_installed", lambda: installed["value"])
    monkeypatch.setattr(power.ctypes.windll.shell32, "ShellExecuteW", fake_shell_execute)

    ok, msg = power.install_requests_task(wait_timeout=0.5)
    assert ok is True
    assert power.REQUESTS_TASK_NAME in msg
    assert len(calls) == 1
    assert calls[0][1] == "runas"
    assert calls[0][2] == "powershell.exe"
    assert power.REQUESTS_TASK_NAME in calls[0][3]

    # UAC 취소(SE_ERR_ACCESSDENIED=5)
    monkeypatch.setattr(power.ctypes.windll.shell32, "ShellExecuteW", lambda *_a: 5)
    ok_cancel, msg_cancel = power.install_requests_task(wait_timeout=0.2)
    assert ok_cancel is False
    assert "UAC" in msg_cancel

    # 삭제(uninstall_requests_task) 도 runas 대역 호출
    del_calls = []

    def fake_del_shell(hwnd, verb, file, args, directory, show):
        del_calls.append((verb, file, args))
        installed["value"] = False
        return 42

    installed["value"] = True
    monkeypatch.setattr(power.ctypes.windll.shell32, "ShellExecuteW", fake_del_shell)
    ok_del, _ = power.uninstall_requests_task(wait_timeout=0.5)
    assert ok_del is True
    assert del_calls == [("runas", "schtasks.exe", f"/delete /tn {power.REQUESTS_TASK_NAME} /f")]

    # 이미 없으면 runas 부르지 않음
    del_calls.clear()
    ok_noop, _ = power.uninstall_requests_task(wait_timeout=0.5)
    assert ok_noop is True
    assert del_calls == []


def test_parse_requests_override():
    sample = """\
[SERVICE]
wuauserv SYSTEM

[PROCESS]
chrome.exe DISPLAY SYSTEM
C:\\Program Files\\App\\app.exe EXECUTION

[DRIVER]
Legacy Kernel Caller SYSTEM
"""
    assert power.parse_requests_override(sample) == [
        "[SERVICE] wuauserv SYSTEM",
        "[PROCESS] chrome.exe DISPLAY SYSTEM",
        "[PROCESS] C:\\Program Files\\App\\app.exe EXECUTION",
        "[DRIVER] Legacy Kernel Caller SYSTEM",
    ]
    assert power.parse_requests_override("[SERVICE]\n\n[PROCESS]\n\n[DRIVER]\n") == []
    assert power.parse_requests_override("[SERVICE]\nNone.\n[PROCESS]\n없음.\n") == []
    assert power.parse_requests_override("") == []
    assert power.parse_requests_override("이 명령에는 관리자 권한이 필요하며...") == []


def test_run_requests_task_timestamp_and_timeout(monkeypatch, tmp_path):
    out_path = tmp_path / "power_requests.txt"
    monkeypatch.setattr(power, "requests_output_path", lambda: out_path)

    # 1) 새 결과 파일 생성 확인
    def fake_run_write(cmd, **_kw):
        assert cmd == ["schtasks", "/run", "/tn", power.REQUESTS_TASK_NAME]
        out_path.write_text(
            "TIMESTAMP: 2026-12-18T20:45:00.123456+09:00\n"
            "===REQUESTS===\n"
            "DISPLAY:\n없음.\n\n"
            "SYSTEM:\n[PROCESS] \\Device\\HarddiskVolume3\\chrome.exe\n\n"
            "EXECUTION:\n없음.\n\n"
            "===OVERRIDE===\n"
            "[PROCESS]\nchrome.exe SYSTEM\n",
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(power.subprocess, "run", fake_run_write)
    items, note = power.run_requests_task(timeout=1.0)
    assert items == ["[SYSTEM] [PROCESS] \\Device\\HarddiskVolume3\\chrome.exe"]
    assert "1개" in note
    assert power.read_requests_override() == ["[PROCESS] chrome.exe SYSTEM"]

    # 2) 기존 시각 그대로(갱신 안 됨) → 시간 초과
    monkeypatch.setattr(
        power.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(returncode=0, stdout=b"", stderr=b""),
    )
    items_to, note_to = power.run_requests_task(timeout=0.05)
    assert items_to is None
    assert "초과" in note_to

    # 3) 더 늦은 시각으로 갱신되면 성공
    def fake_run_newer(cmd, **_kw):
        out_path.write_text(
            "TIMESTAMP: 2026-12-18T20:45:01.000000+09:00\n"
            "===REQUESTS===\n"
            "DISPLAY:\nNone.\n\nSYSTEM:\nNone.\n\nEXECUTION:\nNone.\n\n"
            "===OVERRIDE===\n[SERVICE]\n\n[PROCESS]\n\n[DRIVER]\n",
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(power.subprocess, "run", fake_run_newer)
    items_ok, _ = power.run_requests_task(timeout=1.0)
    assert items_ok == []
    assert power.read_requests_override() == []

    # 4) schtasks /run 자체가 실패하면 즉시 실패 반환
    monkeypatch.setattr(
        power.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(returncode=1, stdout=b"", stderr="작업을 찾을 수 없습니다.".encode("utf-8")),
    )
    items_err, note_err = power.run_requests_task(timeout=1.0)
    assert items_err is None
    assert "찾을 수 없습니다" in note_err


def test_power_dialog_task_installed_and_install_button_offscreen(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("win32gui")
    from PySide6.QtWidgets import QApplication, QMessageBox
    import chrome_profiles as cp

    app = QApplication.instance() or QApplication(sys.argv)
    state = {
        "standby": {"ac": 60, "dc": 10},
        "video": {"ac": 5, "dc": 2},
        "hibernate": {"ac": 0, "dc": 0},
    }
    installed = {"value": False}
    monkeypatch.setattr(power, "read_power", lambda: state)
    monkeypatch.setattr(power, "requests_task_installed", lambda: installed["value"])
    monkeypatch.setattr(power, "read_requests", lambda: (None, power.ADMIN_REQUIRED_MSG))
    monkeypatch.setattr(
        power,
        "run_requests_task",
        lambda timeout=10: (["[SYSTEM] [PROCESS] chrome.exe"], "1개 항목이 잠을 막고 있습니다."),
    )
    monkeypatch.setattr(
        power,
        "read_requests_override",
        lambda: ["[PROCESS] chrome.exe SYSTEM"],
    )

    def _pump_until_ready(dlg):
        deadline = time.monotonic() + 2.0
        while not dlg.refresh_btn.isEnabled() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

    # 1) 설치 안 됨 → 단추 보임 → 설치 누르면 바로 다시 읽음
    dlg = cp.PowerDialog(None, awake_status_fn=lambda: "안 막음")
    try:
        assert not dlg.install_task_btn.isHidden()
        assert "관리자 권한" in dlg.requests_box.toPlainText()

        asked = []

        def fake_question(_parent, _title, text):
            asked.append(text)
            return QMessageBox.StandardButton.Yes

        def fake_install():
            installed["value"] = True
            return True, "관리자 작업(MySkills-PowerRequests)을 설치했습니다."

        monkeypatch.setattr(QMessageBox, "question", fake_question)
        monkeypatch.setattr(power, "install_requests_task", fake_install)
        dlg.install_task_btn.click()
        _pump_until_ready(dlg)

        assert asked and "UAC" in asked[0]
        assert dlg.install_task_btn.isHidden()
        assert "[SYSTEM] [PROCESS] chrome.exe" in dlg.requests_box.toPlainText()
        assert "[PROCESS] chrome.exe SYSTEM" in dlg.override_box.toPlainText()
    finally:
        _drop(dlg)

    # 2) 처음부터 설치돼 있음 → 단추 숨김 + 목록·무시 목록 표시
    dlg2 = cp.PowerDialog(None, awake_status_fn=lambda: "안 막음")
    try:
        _pump_until_ready(dlg2)
        assert dlg2.install_task_btn.isHidden()
        assert "[SYSTEM] [PROCESS] chrome.exe" in dlg2.requests_box.toPlainText()
        assert "[PROCESS] chrome.exe SYSTEM" in dlg2.override_box.toPlainText()
    finally:
        _drop(dlg2)
