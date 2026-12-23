from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import keep_alive as ka


@pytest.fixture(autouse=True)
def _block_real_spawn(monkeypatch: pytest.MonkeyPatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError(f"시험에서 실제 프로세스 실행 금지: {args!r}")

    monkeypatch.setattr(subprocess, "Popen", _forbidden)
    monkeypatch.setattr(ka.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError(f"실제 sleep 금지: {s}")))


def test_alive_does_nothing(tmp_path: Path):
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=1234, now=1000.0, created=5000)

    info = ka.read_marker(m)
    assert ka.decide(info, True, [], 1000.0) == (False, "살아 있음")

    launched: list[Path] = []
    slept: list[float] = []
    ok, reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: 1000.0,
        sleep_fn=slept.append,
        alive_fn=lambda pid, created: True,
        launch_fn=launched.append,
    )
    assert ok is False
    assert reason == "살아 있음"
    assert launched == []
    assert slept == []
    assert not (tmp_path / "automation.log").exists()


def test_closed_by_user_stays_closed(tmp_path: Path):
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=2222, now=1000.0, created=6000)
    assert ka.mark_closed_by_user(m, pid=2222) is True

    info = ka.read_marker(m)
    assert info is not None and info["closed_by_user"] is True
    assert ka.decide(info, False, [], 1030.0, first_seen_dead=1000.0)[0] is False

    launched: list[Path] = []
    slept: list[float] = []
    ok, reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: 1030.0,
        sleep_fn=slept.append,
        alive_fn=lambda pid, created: False,
        launch_fn=launched.append,
    )
    assert ok is False
    assert "직접 끔" in reason
    assert launched == []
    assert slept == []


def test_crash_revives_after_second_look(tmp_path: Path):
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=3333, now=1000.0, created=7000)
    info = ka.read_marker(m)

    # 처음 꺼짐: 바로 켜지 않는다.
    assert ka.decide(info, False, [], 1100.0)[0] is False
    # 20초가 아직 안 넘음: 아직 안 켠다.
    assert ka.decide(info, False, [], 1120.0, first_seen_dead=1100.0)[0] is False
    # 20초 넘게 뒤에도 꺼져 있음: 켠다.
    assert ka.decide(info, False, [], 1125.0, first_seen_dead=1100.0)[0] is True

    clock = [1100.0]
    slept: list[float] = []
    launched: list[Path] = []

    def fake_sleep(seconds: float) -> None:
        slept.append(seconds)
        clock[0] += seconds

    ok, _reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: clock[0],
        sleep_fn=fake_sleep,
        alive_fn=lambda pid, created: False,
        launch_fn=launched.append,
    )
    assert ok is True
    assert slept == [25.0]
    assert launched == [ka.HERE]
    log_text = (tmp_path / "automation.log").read_text(encoding="utf-8")
    assert "확인 신호 — 매니저 되살림 (ISSUE-187)" in log_text


def test_no_file_does_nothing(tmp_path: Path):
    assert ka.decide(None, False, [], 1000.0)[0] is False

    m = ka.marker_path(tmp_path)
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text("{broken json", encoding="utf-8")
    assert ka.read_marker(m) is None

    launched: list[Path] = []
    slept: list[float] = []
    ok, _reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: 1000.0,
        sleep_fn=slept.append,
        alive_fn=lambda pid, created: False,
        launch_fn=launched.append,
    )
    assert ok is False
    assert launched == []
    assert slept == []


def test_reused_pid_is_dead(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ka, "_process_state", lambda pid: (True, 9999))
    assert ka.process_alive(1234, 9999) is True
    assert ka.process_alive(1234, 1111) is False

    # 권한 없어 못 보면(created=None, alive=True) 살아 있는 것으로 친다.
    monkeypatch.setattr(ka, "_process_state", lambda pid: (True, None))
    assert ka.process_alive(1234, 1111) is True

    # 죽은 프로세스.
    monkeypatch.setattr(ka, "_process_state", lambda pid: (False, None))
    assert ka.process_alive(1234, 9999) is False

    # 실제 현재 프로세스로도 확인(읽기 전용).
    monkeypatch.undo()
    if os.name == "nt":
        real_created = ka.process_created(os.getpid())
        assert real_created is not None
        assert ka.process_alive(os.getpid(), real_created) is True
        assert ka.process_alive(os.getpid(), real_created - 10_000_000) is False


def test_three_per_hour(tmp_path: Path):
    info = {"pid": 4444, "created": 8000, "started": 1000.0, "closed_by_user": False}
    now = 5000.0
    revivals_three = [2000.0, 3000.0, 4900.0]
    assert ka.decide(info, False, revivals_three, now, first_seen_dead=now - 30.0)[0] is False

    # 가장 오래된 기록이 1시간을 넘으면 다시 켤 수 있다.
    revivals_old = [1399.0, 3000.0, 4900.0]
    assert ka.decide(info, False, revivals_old, now, first_seen_dead=now - 30.0)[0] is True

    # run_once 도 state 파일의 3회 기록을 보고 막는다.
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=4444, now=1000.0, created=8000)
    ka.state_path(tmp_path).write_text(
        json.dumps({"revivals": revivals_three, "first_seen_dead": None}),
        encoding="utf-8",
    )
    launched: list[Path] = []
    slept: list[float] = []
    ok, _reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: now,
        sleep_fn=slept.append,
        alive_fn=lambda pid, created: False,
        launch_fn=launched.append,
    )
    assert ok is False
    assert launched == []
    assert slept == []


def test_old_manager_cannot_mark_new(tmp_path: Path):
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=100, now=1000.0, created=10000)
    ka.mark_started(m, pid=200, now=1010.0, created=20000)

    # 앞 판(pid=100)이 닫히면서 표시하려 해도 새 판(pid=200) 표시를 덮지 않는다.
    assert ka.mark_closed_by_user(m, pid=100) is False
    info = ka.read_marker(m)
    assert info is not None
    assert info["pid"] == 200
    assert info["created"] == 20000
    assert info["closed_by_user"] is False

    # 새 판 자신이 닫을 때는 표시된다.
    assert ka.mark_closed_by_user(m, pid=200) is True
    assert ka.read_marker(m)["closed_by_user"] is True


def test_launch_is_faked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    calls: list[tuple[list[str], dict]] = []

    def fake_popen(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return object()

    monkeypatch.setattr(ka, "_find_pythonw", lambda: r"C:\Fake\pythonw.exe")
    ka.launch_manager(tmp_path, popen=fake_popen)

    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd == [r"C:\Fake\pythonw.exe", "chrome_profiles.py"]
    assert kwargs["cwd"] == str(tmp_path)
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL
    assert kwargs["close_fds"] is True
    if os.name == "nt":
        assert kwargs["creationflags"] & ka._DETACHED_PROCESS
        assert kwargs["creationflags"] & ka._CREATE_NEW_PROCESS_GROUP


def test_error_logged_to_error_log(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    m = ka.marker_path(tmp_path)
    ka.mark_started(m, pid=5555, now=1000.0, created=9000)

    monkeypatch.setattr(ka, "_default_data_dir", lambda: tmp_path)
    monkeypatch.setattr(ka, "process_alive", lambda pid, created: False)
    monkeypatch.setattr(ka.time, "sleep", lambda _s: None)

    clock = [1000.0]

    def fake_time() -> float:
        val = clock[0]
        clock[0] += 25.0
        return val

    def boom(_folder: Path):
        raise OSError("실행 파일 없음")

    monkeypatch.setattr(ka.time, "time", fake_time)
    monkeypatch.setattr(ka, "launch_manager", boom)

    with pytest.raises(OSError, match="실행 파일 없음"):
        ka.main()

    err_text = (tmp_path / "error.log").read_text(encoding="utf-8")
    assert "keep_alive: OSError: 실행 파일 없음" in err_text


@pytest.mark.parametrize("enabled, uptime, word", [(False, 99999.0, "꺼 둠"), (True, 50.0, "PC 를 다시 켬")])
def test_stays_off_by_setting_or_after_reboot(tmp_path: Path, enabled: bool, uptime: float, word: str):
    ka.mark_started(ka.marker_path(tmp_path), pid=4444, now=1000.0, created=8000)
    ka.set_revive_enabled(ka.setting_path(tmp_path), enabled)
    launched: list[Path] = []
    slept: list[float] = []
    ok, reason = ka.run_once(
        base_dir=tmp_path,
        now_fn=lambda: 1100.0,
        sleep_fn=slept.append,
        alive_fn=lambda pid, created: False,
        launch_fn=launched.append,
        uptime_fn=lambda: uptime,
    )
    assert ok is False and word in reason
    assert launched == [] and slept == []


def test_turned_off_while_rechecking(tmp_path: Path):
    ka.mark_started(ka.marker_path(tmp_path), pid=4444, now=1000.0, created=8000)
    clock = [1100.0]
    launched: list[Path] = []

    def sleep_and_turn_off(seconds: float) -> None:
        clock[0] += seconds
        ka.set_revive_enabled(ka.setting_path(tmp_path), False)

    ok, _ = ka.run_once(base_dir=tmp_path, now_fn=lambda: clock[0], sleep_fn=sleep_and_turn_off,
                        alive_fn=lambda pid, created: False, launch_fn=launched.append, uptime_fn=lambda: 99999.0)
    assert ok is False and launched == []
