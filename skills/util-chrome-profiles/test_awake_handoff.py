from __future__ import annotations

import inspect
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import awake_handoff as ah

HERE = Path(__file__).resolve().parent


@pytest.mark.skipif(os.name != "nt", reason="Windows named events")
def test_child_takes_after_delay_and_parent_waits():
    code = ("import sys,time; sys.path.insert(0, " + repr(str(HERE)) + "); "
            "import awake_handoff; time.sleep(.20); assert awake_handoff.take(['--wait-pid', sys.argv[1]])")
    handle = ah.offer(os.getpid())
    assert handle
    child = subprocess.Popen([sys.executable, "-c", code, str(os.getpid())])
    started = time.monotonic()
    outcome, ms = ah.wait_taken(handle, child, 2.0)
    assert outcome == "taken" and ms >= 150
    assert time.monotonic() - started < 1.0
    assert child.wait(timeout=2) == 0


@pytest.mark.skipif(os.name != "nt", reason="Windows named events")
def test_child_gone_returns_before_timeout():
    handle = ah.offer(os.getpid())
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.10)"])
    started = time.monotonic()
    outcome, ms = ah.wait_taken(handle, child, 2.0)
    assert outcome == "child_gone" and ms < 1000
    assert time.monotonic() - started < 1.0
    child.wait(timeout=2)


@pytest.mark.skipif(os.name != "nt", reason="Windows named events")
def test_no_take_times_out_and_object_child_is_supported():
    handle = ah.offer(os.getpid())
    outcome, ms = ah.wait_taken(handle, object(), .12)
    assert outcome == "timeout" and ms >= 80


class FakeKernel:
    def __init__(self, execution_result, open_handle=0):
        self.execution_result = execution_result
        self.open_handle = open_handle
        self.set_calls = []
        self.closed = []

    def SetThreadExecutionState(self, flags):
        return self.execution_result

    def OpenEventW(self, access, inherit, name):
        self.opened_name = name
        return self.open_handle

    def SetEvent(self, handle):
        self.set_calls.append(handle)
        return 1

    def CloseHandle(self, handle):
        self.closed.append(handle)
        return 1


def test_execution_failure_does_not_signal_event(monkeypatch):
    fake = FakeKernel(0, 12)
    monkeypatch.setattr(ah, "_kernel", fake)
    assert not ah.take(["--wait-pid", "42"])
    assert fake.set_calls == [] and fake.closed == []


def test_missing_event_is_quiet_and_successful(monkeypatch):
    fake = FakeKernel(1, 0)
    monkeypatch.setattr(ah, "_kernel", fake)
    assert ah.take(["--wait-pid", "42"])
    assert fake.set_calls == []


def test_manager_handoff_order_new_side_and_logging(monkeypatch):
    import chrome_profiles as cp
    source = inspect.getsource(cp.Manager.auto_restart)
    assert source.index("awake_handoff.offer") < source.index("subprocess.Popen")
    main_source = inspect.getsource(cp)
    assert main_source.index("awake_handoff.take(sys.argv)") < main_source.index("from PySide6")
    main = inspect.getsource(cp.main)
    assert main.index("keep_system_awake(True)") < main.index("wait_for_exit") < main.index("window = Manager()")

    waited, confirms, logs, resets = [], [], [], []
    monkeypatch.setattr(cp, "reset_idle_timer", lambda: resets.append(True))
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: confirms.append((issue, text)))
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.awake_handoff, "wait_taken", lambda h, c, *a: waited.append((h, c, a)) or ("taken", 37))
    mgr = SimpleNamespace(_awake=True, remote=None, _awake_handoff_handle=1, _awake_handoff_child=2)
    cp.Manager.nudge_before_restart(mgr)
    assert waited == [(1, 2, ())] and resets
    assert confirms[-1] == (264, '절전 막기 넘겨줌 — 37ms 뒤 새 판이 잡음')
    monkeypatch.setattr(cp.awake_handoff, "wait_taken", lambda h, c, *a: ("timeout", 11))
    cp.Manager.nudge_before_restart(mgr)
    assert logs[-1][0] == '절전 막기 못 넘겨줌 (ISSUE-264)' and logs[-1][1] == ["timeout", "11ms"]
    mgr._awake = False   # 막을 까닭이 없으면 기다리지 않고(0초) 닫기만
    n = (len(confirms), len(logs))
    monkeypatch.setattr(cp.awake_handoff, "wait_taken", lambda h, c, *a: waited.append((h, c, a)) or ("timeout", 0))
    cp.Manager.nudge_before_restart(mgr)
    assert waited[-1] == (1, 2, (0,)) and (len(confirms), len(logs)) == n


def test_failed_start_releases_the_handle_and_keeps_running(monkeypatch):
    import chrome_profiles as cp
    source = inspect.getsource(cp.Manager.auto_restart)
    failed = source[source.index("except OSError"):source.index("_awake_handoff_handle = handoff")]
    assert "wait_taken(handoff, None, 0)" in failed and "return" in failed


def test_confirm_check_matches_issue_264_messages(tmp_path):
    import confirm_check as cc
    log = tmp_path / "automation.log"
    good = "[2026-12-26 20:00:00] 확인 신호 — 절전 막기 넘겨줌 — 37ms 뒤 새 판이 잡음 (ISSUE-264)"
    bad = "[2026-12-26 20:01:00] 절전 막기 못 넘겨줌 (ISSUE-264)"
    log.write_text(good, encoding="utf-8")
    assert cc.run_checks(tmp_path, issues=[264])[0].status == cc.STATUS_OK
    log.write_text(good + "\n" + bad, encoding="utf-8")
    result = cc.run_checks(tmp_path, issues=[264])[0]
    assert result.status == cc.STATUS_BAD and result.ok_count == 1 and result.bad_count == 1


def test_first_minute_after_restart_is_not_released(monkeypatch):
    """다시 켠 새 판이 원격을 다 보기 전에 까닭 없음으로 막기를 풀지 않는다 — 1분 뒤 settle_awake 가 진짜 까닭대로."""
    import chrome_profiles as cp
    calls = []
    monkeypatch.setattr(cp, "keep_system_awake", calls.append)
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **k: None)
    mgr = SimpleNamespace(_awake=False, remote=None, _restart_hold=True)
    mgr._apply_awake = lambda: cp.Manager._apply_awake(mgr)
    mgr._apply_awake()
    cp.Manager.settle_awake(mgr)
    assert calls == [True, False] and mgr._restart_hold is False
    assert cp.Manager._restart_hold is False   # 보통 켤 때는 안 막는다
    main = inspect.getsource(cp.main)
    assert main.index("_restart_hold =") < main.index("window = Manager()") < main.index("window.settle_awake")
