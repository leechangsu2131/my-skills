"""ISSUE-253 폰으로 깨우면 원격을 켜고, 안 쓰면 다시 잠들게 · 다시 켜는 틈에 잠들지 않게. 절전·프로세스·기록은 모두 대역."""
import inspect
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings

import chrome_profiles as cp
import phone_wake
import remote_mode
import side_bar
from remote_mode import RemoteControl, PHONE_QUIET, start_window

NIC = "Realtek PCIe GbE Family Controller"


def xml(source: str, wake: str = "2026-12-26T05:31:00.1234567Z", kind: int = 5) -> str:
    return (f"<Event><EventData><Data Name='SleepTime'>2026-12-26T05:06:00.0000000Z</Data>"
            f"<Data Name='WakeTime'>{wake}</Data><Data Name='WakeSourceType'>{kind}</Data>"
            f"<Data Name='WakeSourceText'>{source}</Data></EventData></Event>")


WOKE = phone_wake.parse_wake(xml(NIC))[0]


def woke_record(source: str = "", kind: int = 5, **kw):
    return phone_wake.parse_wake(xml(source, kind=kind, **kw))


def judge(events, idle=lambda _now: float("inf")):
    left, waits, clock = list(events), [], [WOKE + 10]

    def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds

    result, why = phone_wake.woken_by_network(
        idle=lambda: idle(clock[0]), read=lambda: left.pop(0) if left else None, adapters=lambda: [NIC],
        now=lambda: clock[0], sleep=sleep)
    return result, waits, why


def test_network_adapter_wake_is_phone():
    assert judge([woke_record(NIC)]) == (True, [], "5 (장치) · 네트워크 장치")


@pytest.mark.parametrize("kind,source", [
    (1, ""), (3, ""), (8, r"UpdateOrchestrator\Schedule Wake To Work"),
    (5, "AMD USB 3.10 eXtensible Host Controller - 1.10(Microsoft)")])
def test_button_timer_and_usb_wakes_seen_on_this_pc_are_not_phone(kind, source):
    result, waits, why = judge([woke_record(source, kind)])
    assert (result, waits) == (False, []) and why.startswith(f"{kind} (")


def test_unknown_wake_left_untouched_for_30_seconds_is_phone():
    assert judge([woke_record(kind=0)]) == (True, [20.0], "0 (모름) · 손댐 없음")
    assert judge([woke_record(kind=0)], idle=lambda now: now - WOKE + 600)[0]   # 잠들기 전부터 안 댄 시간
    assert judge([woke_record(kind=0)], idle=lambda now: now - WOKE)[0]         # 깨운 그 순간의 입력


def test_unknown_wake_touched_afterwards_is_not_phone():
    assert judge([woke_record(kind=0)], idle=lambda now: now - WOKE - 5) == (False, [20.0], "0 (모름) · 손댐 있음")


def test_unreadable_log_counts_as_not_phone_after_six_tries():
    result, waits, why = judge([])
    assert (result, len(waits), why) == (False, 5, "기록 못 읽음")
    assert phone_wake.parse_wake("") is None


def test_late_log_is_read_again_and_old_record_is_ignored():
    old = woke_record(NIC, wake="2026-12-26T01:00:00Z")
    result, waits, _ = judge([old, None, woke_record(NIC)])
    assert (result, len(waits)) == (True, 2)


@pytest.mark.parametrize("encoding", ["utf-8", "mbcs"])
def test_korean_output_is_read_in_either_encoding(monkeypatch, encoding):
    try:
        raw = "예약 타이머".encode(encoding)
    except UnicodeEncodeError:
        pytest.skip("이 윈도우의 기본 코드페이지(mbcs)가 한글을 담지 못함")
    done = SimpleNamespace(returncode=0, stdout=raw)
    monkeypatch.setattr(phone_wake.subprocess, "run", lambda *_a, **_kw: done)
    assert phone_wake._run(["x"]) == "예약 타이머"


def test_last_claude_use_reads_only_file_times(tmp_path):
    folder = tmp_path / ".claude" / "projects" / "a"
    folder.mkdir(parents=True)
    assert phone_wake.last_claude_use(tmp_path) == 0
    (folder / "s.jsonl").write_text("x", encoding="utf-8")
    os.utime(folder / "s.jsonl", (1000, 1000))
    assert phone_wake.last_claude_use(tmp_path) == 1000


def test_opens_a_window_even_when_vscode_is_the_remote():
    started, seen = [], iter([["code:9:a"], ["code:9:a", "5:b"]])
    assert start_window(scan=lambda: next(seen), start=lambda: started.append(1), wait=0) == (["code:9:a", "5:b"], True)
    assert started == [1]


def test_existing_window_is_not_doubled_and_not_counted_as_ours():
    boom = lambda: 1 / 0
    assert start_window(scan=lambda: ["5:b"], start=boom, wait=0) == (["5:b"], False)
    assert start_window("5:b", True, scan=lambda: ["5:b"], start=boom, wait=0) == (["5:b"], True)   # 지난번에 우리가 켠 것
    assert start_window(scan=lambda: None, start=boom, wait=0) == (None, False)


@pytest.fixture
def make(qapp, tmp_path):
    def _make(world, by_phone=True, **kw):
        got = SimpleNamespace(awake=[], log=[], said=[], signals=[], killed=[], started=[])
        world.setdefault("now", 100_000.0)
        world.setdefault("idle", float("inf"))
        world.setdefault("used", 0.0)

        def launch():
            got.started.append(1)
            world["on"] = world["on"] + ["5:b"]

        def stop(tokens):
            got.killed.extend(tokens)
            world["on"] = [t for t in world["on"] if t not in tokens]

        rc = RemoteControl(got.awake.append, got.log.append, got.said.append,
                           settings=QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat),
                           scan=lambda: list(world["on"]), stop_fn=stop, look_fn=lambda t: world.get("look", (7, "")),
                           run=kw.pop("run", lambda fn: fn()), judge=lambda _idle: (by_phone, "0 (모름) · 손댐 없음"),
                           start_window=lambda b, m: start_window(b, m, lambda: list(world["on"]), launch, 0),
                           used=lambda: world["used"], idle=lambda: world["idle"], now=lambda: world["now"],
                           signal=got.signals.append, **kw)
        return rc, got
    return _make


def later(rc, world, seconds):
    world["now"] += seconds
    rc.tick()


def test_phone_wake_opens_window_and_blocks_sleep(make):
    world = {"on": ["code:9:a"]}
    rc, got = make(world)
    rc.woke()
    assert got.awake[0] is True and got.started == [1] and rc.state == "phone" and rc.phone_holding
    assert got.signals == ["폰으로 깨어나 원격 켬"]
    assert got.log[0] == "원격: 깨어난 까닭 0 (모름) · 손댐 없음 → 폰으로 봄 (ISSUE-253)"


def test_power_button_wake_blocks_only_for_the_check(make):
    rc, got = make({"on": []}, by_phone=False)
    rc.woke()
    assert got.started == [] and rc.checking and rc._check_timer.interval() == 5 * 60_000
    assert got.log == ["원격: 깨어난 까닭 0 (모름) · 손댐 없음 → 폰 아님 (ISSUE-253)"]
    rc._end_check()
    assert got.awake[-1] is False and rc.state == "off"


def test_two_wake_notices_at_once_are_one(make):
    calls = []
    rc, _ = make({"on": []}, run=calls.append)
    rc.woke()
    rc.woke()
    assert len(calls) == 1


def test_waiting_window_is_not_reported_until_answered(make):
    world = {"on": ["code:9:a"], "look": (7, "Enter")}
    rc, got = make(world)
    rc.woke()
    assert rc.state == "ask" and got.signals == [] and "Enter" in got.said[-1]
    world["look"] = (7, "")
    rc.poll()
    assert rc.state == "phone" and got.signals == ["폰으로 깨어나 원격 켬"]


def test_released_after_an_hour_of_quiet_and_only_our_window_closes(make):
    world = {"on": ["code:9:a"]}
    rc, got = make(world)
    rc.woke()
    rc._end_check()
    later(rc, world, PHONE_QUIET - 60)
    assert rc.phone
    later(rc, world, 61)
    assert not rc.phone and got.killed == ["5:b"] and got.awake[-1] is False
    assert got.signals[-1] == "폰 쓰임 없어 절전 허락"


@pytest.mark.parametrize("how", ["claude", "keyboard"])
def test_use_keeps_it_awake(make, how):
    world = {"on": []}
    rc, got = make(world)
    rc.woke()
    rc._end_check()
    world["now"] += PHONE_QUIET - 60
    if how == "claude":
        world["used"] = world["now"]
    else:
        world["idle"] = 5.0
    rc.tick()
    world["idle"] = float("inf")
    later(rc, world, 120)
    assert rc.phone and got.killed == []


def test_window_the_teacher_opened_is_left_open(make):
    world = {"on": ["1:a"]}
    rc, got = make(world)
    rc.woke()
    rc._end_check()
    later(rc, world, PHONE_QUIET + 1)
    assert not rc.phone and got.killed == [] and got.started == []


def test_teachers_no_sleep_is_not_released(make):
    world = {"on": []}
    rc, got = make(world)
    rc.woke()
    rc._end_check()
    rc._hold("5:b")   # 교사가 '안 잠듦'으로 잡은 것
    later(rc, world, PHONE_QUIET + 1)
    assert rc.state == "hold" and got.awake[-1] is True and got.killed == []


def test_click_releases_phone_hold_without_closing(make):
    rc, got = make({"on": []})
    rc.woke()
    rc._end_check()
    rc.click()
    assert rc.state == "on" and got.awake[-1] is False and got.killed == []


def test_hold_survives_manager_restart_not_reboot(make):
    world = {"on": []}
    rc, _ = make(world)
    rc.woke()
    again, got = make(world)
    again.poll()
    assert again.state == "phone" and again.phone_mine and got.awake[-1] is True
    world["on"] = ["5:other"]   # 재부팅 — 켜진 시각이 다름
    rebooted, got = make(world)
    rebooted.poll()
    assert not rebooted.phone and True not in got.awake


def test_wake_during_a_poll_is_not_lost(make):
    jobs = []
    world = {"on": []}
    rc, got = make(world, run=jobs.append)
    rc.poll()
    rc.wake_by_phone()
    while jobs:
        jobs.pop(0)()
    assert rc.phone and got.started == [1]


def test_side_bar_tells_when_it_releases(make, qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(side_bar, "QSettings",
                        lambda *_a: QSettings(str(tmp_path / "b.ini"), QSettings.Format.IniFormat))
    rc, _ = make({"on": []})
    rc.woke()
    bar = side_bar.SideBar(SimpleNamespace(remote=rc, screen=qapp.primaryScreen,
                                           dashboard_state=lambda: {"groups": [], "todo": []}))
    try:
        assert bar.remote_btn.text() == "📱 폰이 깨움 · 안 잠듦" and "에 풀립니다" in bar.remote_btn.toolTip()
    finally:
        bar.close()


@pytest.mark.parametrize("holding,phone,expected", [(False, False, []), (True, False, [1]), (False, True, [1])])
def test_idle_timer_reset_just_before_restart(monkeypatch, holding, phone, expected):
    calls, notes = [], []
    monkeypatch.setattr(cp, "reset_idle_timer", lambda: calls.append(1))
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **kw: notes.append(text))
    mgr = SimpleNamespace(_awake=False, remote=SimpleNamespace(holding=holding, phone_holding=phone))
    cp.Manager.nudge_before_restart(mgr)
    assert calls == expected and notes == ["다시 켜기 전 손 안 댄 시간 0 으로"] * len(expected)


@pytest.mark.parametrize("how,times", [("_auto_restarting", 1), ("_manual_restarting", 1), ("", 0)])
def test_close_nudges_only_when_restarting(qapp, tmp_path, monkeypatch, how, times):
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(mgr, "nudge_before_restart", lambda: seen.append(1))
    monkeypatch.setattr(mgr, "save", lambda: None)
    if how:
        setattr(mgr, how, True)
    mgr.close()
    assert len(seen) == times


def test_clock_jump_in_monitor_counts_as_wake(qapp, tmp_path, monkeypatch):
    from test_chrome_profiles_ui import _make_manager
    monkeypatch.setattr(remote_mode.RemoteControl, "poll", lambda self: None)
    monkeypatch.setattr(cp, "keep_system_awake", lambda _on: None)
    mgr = _make_manager(tmp_path, monkeypatch)
    woke = []
    monkeypatch.setattr(mgr, "on_wake", lambda: woke.append(1))
    try:
        mgr.monitor()
        mgr.monitor()
        assert woke == []
        mgr._last_tick -= 61
        mgr.monitor()
        assert woke == [1]
    finally:
        mgr.close()


def test_new_manager_blocks_sleep_before_heavy_imports():
    source = inspect.getsource(cp)
    early = source.index('if __name__ == "__main__" and "--restarted" in sys.argv')
    assert early < source.index("import teacher_check") and early < source.index("from PySide6")
