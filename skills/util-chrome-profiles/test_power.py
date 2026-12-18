from datetime import datetime, timedelta
from types import SimpleNamespace
import os
import sys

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
    monkeypatch.setattr(power, "read_requests", lambda: (None, power.ADMIN_REQUIRED_MSG))

    dlg = cp.PowerDialog(None, awake_status_fn=lambda: "막는 중 (시각 예약 14:00, 25분 남음)")
    try:
        assert dlg.table.item(0, 0).text() == "60분"
        assert dlg.table.item(0, 1).text() == "10분"
        assert dlg.table.item(2, 0).text() == "안 함"
        assert "25분 남음" in dlg.awake_label.text()
        assert "관리자 권한" in dlg.requests_box.toPlainText()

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
        dlg.close()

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
