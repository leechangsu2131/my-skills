"""ISSUE-252 PC 가 바쁠 때 — 우선순위, 멈춘 순간의 PC 사정 기록, 다음 차례 없는 그룹 줄."""
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import chrome_profiles as cp
import group_now as gn
import pc_load
import process_priority
from test_group_now import card
from test_ui_stall import _monitor_stub

SKILL_DIR = Path(__file__).parent
NORMAL, BELOW, ABOVE = 0x20, 0x4000, 0x8000
# 시험 프로세스 자신은 건드리지 않게 짧은 python 자식 안에서 잰다
READ = ("import ctypes as c; k = c.windll.kernel32; k.GetCurrentProcess.restype = c.c_void_p; "
        "k.GetPriorityClass.argtypes = [c.c_void_p]; print(k.GetPriorityClass(k.GetCurrentProcess()))")
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="윈도우 우선순위")


@pytest.fixture
def delegate(monkeypatch):
    monkeypatch.syspath_prepend(str(SKILL_DIR.parent / "util-ai-delegate"))
    import delegate as module
    return module


class FakeKernel:
    def __init__(self, ok, now):
        self.GetCurrentProcess = lambda: -1
        self.SetPriorityClass = lambda _h, _v: ok
        self.GetPriorityClass = lambda _h: now


@pytest.mark.parametrize("ok,now,result", [(1, ABOVE, True), (0, NORMAL, False), (1, NORMAL, False)])
def test_raise_priority_is_true_only_when_read_back(monkeypatch, ok, now, result):
    monkeypatch.setattr(process_priority, "_kernel32", lambda: FakeKernel(ok, now))
    assert process_priority.raise_priority() is result


def test_raise_priority_failure_does_not_raise(monkeypatch):
    def boom():
        raise OSError("no")

    monkeypatch.setattr(process_priority, "_kernel32", boom)
    assert process_priority.raise_priority() is False


@windows_only
def test_manager_goes_above_normal_but_its_children_stay_normal():
    code = ("import subprocess, sys, process_priority as p; print(p.raise_priority()); "
            f"exec({READ!r}); sys.stdout.flush(); subprocess.run([sys.executable, '-c', {READ!r}])")
    out = subprocess.run([sys.executable, "-c", code], cwd=SKILL_DIR, capture_output=True, text=True,
                         check=True, creationflags=NORMAL).stdout.split()
    assert out == ["True", str(ABOVE), str(NORMAL)]


@windows_only
def test_worker_and_its_children_run_below_normal(delegate):
    code = (f"exec({READ!r}); import subprocess, sys; sys.stdout.flush(); "
            f"subprocess.run([sys.executable, '-c', {READ!r}])")
    rc, out, _ = delegate._run_process("codex", [sys.executable, "-c", code], None, SKILL_DIR, 30)
    assert rc == 0 and out.split() == [str(BELOW), str(BELOW)]


@windows_only
def test_only_worker_runs_are_lowered(delegate, monkeypatch):
    flags = []
    monkeypatch.setattr(delegate.subprocess, "run", lambda cmd, **kw: flags.append(kw["creationflags"])
                        or SimpleNamespace(returncode=0, stdout="", stderr=""))
    for word in ("usage", "update", "login", "exec"):
        delegate._run_process("codex", ["x", word], None, None, 5)
    assert [bool(f & BELOW) for f in flags] == [False, False, False, True]


@windows_only
def test_pc_load_reads_cpu_memory_and_faults_under_one_ms():
    meter = pc_load.Meter()
    costs = []
    for _ in range(50):
        started = time.perf_counter()
        meter.begin()
        load = meter.end()
        costs.append((time.perf_counter() - started) * 1000)
    assert min(costs) < 1.0 and load["free"] > 0 and load["faults"] >= 0


def test_pc_load_text_skips_what_could_not_be_read():
    full = {"cpu": 97.2, "free": pc_load.GB // 2, "faults": 1234}
    assert pc_load.describe(full) == " · PC: CPU 97% · 남은 메모리 0.5GB · 페이지 폴트 1234"
    assert pc_load.describe({"cpu": None, "free": None, "faults": 3}) == " · PC: 페이지 폴트 3"
    assert pc_load.describe({"cpu": None, "free": None, "faults": None}) == ""


def test_stalled_tick_line_and_hourly_summary_tell_pc_load(monkeypatch):
    rows, signals = [], []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text: signals.append(text))
    meter = SimpleNamespace(begin=lambda: None, end=lambda: {"cpu": 97.0, "free": pc_load.GB // 2, "faults": 1234})
    mgr = _monitor_stub(check_pauses=lambda *_a: time.sleep(0.21), _pc_meter_252=meter)
    cp.Manager.monitor(mgr)
    line = next(lines[0] for title, lines in rows if title == "monitor 단계")
    assert line.endswith(" · PC: CPU 97% · 남은 메모리 0.5GB · 페이지 폴트 1234")
    mgr.check_pauses = lambda *_a: None
    mgr._stall_252_stats["at"] -= 3601
    cp.Manager.monitor(mgr)
    assert signals[0].startswith("한 시간 화면 멈춤: 200ms 넘음 1번 · 최대 ")
    assert signals[0].endswith(" · 멈춘 바퀴 가운데 CPU 90% 넘음 1번 · 메모리 1GB 안 남음 1번")
    assert mgr._stall_252_stats["cpu_busy"] == 0 and mgr._stall_252_stats["mem_low"] == 0


def test_short_tick_line_has_no_pc_load(monkeypatch):
    rows = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    monkeypatch.setattr(cp, "UI_SLOW_MS", 0.0)
    mgr = _monitor_stub()
    cp.Manager.monitor(mgr)
    assert "PC:" not in next(lines[0] for title, lines in rows if title == "monitor 단계")


def test_close_records_partial_stall_summary_after_ten_minutes(monkeypatch):
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text: signals.append((issue, text)))
    monkeypatch.setattr(cp.time, "time", lambda: 701.0)
    mgr = SimpleNamespace(_stall_252_stats={"at": 100.0, "count": 3, "max": 450.0,
                                            "steps": {"config_sync": 2, "monitor": 1},
                                            "cpu_busy": 1, "mem_low": 0})
    cp.Manager._log_stall_252_on_close(mgr)
    assert len(signals) == 1 and signals[0][0] == 252
    assert signals[0][1].startswith("10분 동안 화면 멈춤: 200ms 넘음 3번 · 최대 450ms")


def test_close_summary_keeps_zero_but_skips_short_run(monkeypatch):
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text: signals.append(text))
    monkeypatch.setattr(cp.time, "time", lambda: 701.0)
    empty = {"count": 0, "max": 0.0, "steps": {}, "cpu_busy": 0, "mem_low": 0}
    cp.Manager._log_stall_252_on_close(SimpleNamespace(_stall_252_stats={"at": 100.0, **empty}))
    cp.Manager._log_stall_252_on_close(SimpleNamespace(_stall_252_stats={"at": 200.0, **empty}))
    assert len(signals) == 1 and "200ms 넘음 0번" in signals[0]   # 0번도 '안 멈췄다'는 근거


def test_config_sync_records_step_times_only_when_slow(monkeypatch):
    rows = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: rows.append((title, lines)))
    def slow(value):
        def run():
            time.sleep(0.04)
            return value
        return run
    mgr = SimpleNamespace(building=False, _adopt_pending=False, cfg_mtime=1.0, cfg_stamp=(1, 2),
                          check_writer=slow(None), absorb_conflict_copies=slow(False),
                          absorb_pending_files=slow(False), _config_stat=slow((1.0, 1, 2)), save=lambda: None)
    cp.Manager.sync_config_from_disk(mgr)
    assert len(rows) == 1 and rows[0][0] == "config_sync 단계"
    assert all(name in rows[0][1][0] for name in ("check_writer", "충돌 사본", "pending 파일", "설정 stat"))


def test_group_line_names_the_next_person():
    cards = [card(n, job={"id": "T1", "name": "도장"}) for n in ("181", "182")]
    infos = {"181": {"reply": "끝", "at": "2026-12-25T04:00"}, "182": {"reply": "전달→183", "at": "2026-12-25T05:00"}}
    assert gn.lines(cards, infos, {"181", "182", "183"})[0]["text"] == "182 → 183 차례 · 도장"


def test_group_line_says_own_turn_when_next_is_self(monkeypatch):
    monkeypatch.setattr(gn, "next_people", lambda reply, me, names: [me])
    row = gn.lines([card("181", job={"id": "T1", "name": "도장"})], {"181": {"reply": "x"}}, {"181"})[0]
    assert row["text"] == "181 차례 · 도장" and row["key"] == "181"


def test_group_line_ignores_old_handover_when_latest_speaker_names_nobody():
    """12-26 13:50 error.log: 앞사람만 넘긴다고 했고 늦게 말한 사람은 넘긴 데가 없어 IndexError."""
    cards = [card("181", job={"id": "T1", "name": "도장"}), card("182", task_now="T1", job={"id": "T1", "name": "도장"})]
    infos = {"181": {"reply": "전달→183", "at": "2026-12-25T04:00"}, "182": {"reply": "끝", "at": "2026-12-25T05:00"}}
    row = gn.lines(cards, infos, {"181", "182", "183"})[0]
    assert row["state"] == "hold" and row["text"] == "181·182 · 도장"
