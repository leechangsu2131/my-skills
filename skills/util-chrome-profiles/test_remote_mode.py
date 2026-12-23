import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings

import chrome_profiles as cp
import remote_mode
import side_bar
from remote_mode import RemoteControl, is_remote_line, remote_name, start_and_check


@pytest.fixture
def make(qapp, tmp_path):
    def _make(world, **kw):
        got = SimpleNamespace(awake=[], log=[], said=[])
        rc = RemoteControl(got.awake.append, got.log.append, got.said.append,
                           settings=QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat),
                           scan=lambda: world["on"], run=kw.pop("run", lambda fn: fn()), **kw)
        return rc, got
    return _make


def test_only_remote_server_lines():
    assert is_remote_line(r'"C:\x\claude.exe" remote-control --name home-pc')
    assert not is_remote_line(r'"C:\x\claude.exe" --resume abc')
    assert not is_remote_line(r'C:\my-remote-control\claude.exe --resume abc')
    assert not is_remote_line(None)


def test_name_follows_login_file(tmp_path, monkeypatch):
    bat = tmp_path / "s.bat"
    monkeypatch.setenv("COMPUTERNAME", "SCHOOL")
    assert remote_name(bat) == "school"
    bat.write_text('"%CL%" remote-control --name home-pc --permission-mode auto', encoding="utf-8")
    assert remote_name(bat) == "home-pc"


def test_start_does_not_double_launch():
    started = []
    assert start_and_check(lambda: ["1:a"], lambda: started.append(1), 0) == ["1:a"]
    assert start_and_check(lambda: None, lambda: started.append(1), 0) is None   # 못 읽으면 겹쳐 켜지 않음
    assert started == []
    seen = iter([[], ["2:b"]])
    assert start_and_check(lambda: next(seen), lambda: started.append(1), 0) == ["2:b"]
    assert started == [1]


def test_click_holds_then_releases_without_killing(make):
    world, killed = {"on": []}, []

    def start():
        world["on"] = ["1:a"]
        return world["on"]
    rc, got = make(world, start=start, stop_fn=killed.append)
    assert rc.state == "off"
    rc.click()
    assert rc.state == "hold" and got.awake == [True]
    rc.click()
    assert rc.state == "on" and got.awake == [True, False] and killed == []


def test_login_started_remote_does_not_block_sleep(make):
    rc, got = make({"on": ["1:a"]})
    rc.poll()
    assert rc.state == "on" and got.awake == []


def test_closed_window_releases_but_failed_read_does_not(make):
    world = {"on": ["1:a"]}
    rc, got = make(world, start=lambda: world["on"])
    rc.click()
    world["on"] = None
    rc.poll()
    assert rc.state == "hold"
    world["on"] = []
    rc.poll()
    assert rc.state == "off" and got.awake == [True, False]


def test_hold_survives_manager_restart_not_reboot(make):
    world = {"on": ["1:a"]}
    rc, _ = make(world, start=lambda: world["on"])
    rc.click()
    rc2, got2 = make(world)
    rc2.poll()
    assert rc2.state == "hold" and got2.awake == [True]
    world["on"] = ["1:b"]   # 재부팅 뒤 번호가 같아도 켜진 시각이 다름
    rc3, got3 = make(world)
    rc3.poll()
    assert rc3.state == "on" and True not in got3.awake


def test_failed_start_reports_and_does_not_hold(make):
    def boom():
        raise FileNotFoundError("claude.exe 를 찾지 못했습니다")
    rc, got = make({"on": []}, start=boom)
    rc.click()
    assert rc.state == "off" and True not in got.awake and "찾지 못했습니다" in got.said[-1]
    rc, got = make({"on": []}, start=lambda: [])
    rc.click()
    assert rc.state == "off" and "켜자마자" in got.said[-1]


def test_click_during_poll_is_kept(make):
    jobs = []
    rc, _ = make({"on": []}, start=lambda: ["1:a"], run=jobs.append)
    rc.poll()
    rc.click()
    jobs.pop(0)()
    assert rc.state == "starting"
    jobs.pop(0)()
    assert rc.state == "hold"


def test_turn_off(make):
    world = {"on": ["1:a"]}
    rc, got = make(world, start=lambda: world["on"], stop_fn=lambda tokens: world.update(on=[]))
    rc.click()
    rc.turn_off()
    assert rc.state == "off" and got.awake[-1] is False


def test_awake_reasons_do_not_cancel_each_other(monkeypatch):
    calls = []
    monkeypatch.setattr(cp, "keep_system_awake", calls.append)
    mgr = SimpleNamespace(_awake=False, remote=SimpleNamespace(holding=True))
    cp.Manager._apply_awake(mgr)          # 시각 예약이 끝나도 원격은 계속
    mgr._awake, mgr.remote.holding = True, False
    cp.Manager._apply_awake(mgr)          # 원격을 풀어도 시각 예약은 계속
    mgr._awake = False
    cp.Manager._apply_awake(mgr)
    assert calls == [True, True, False]
    mgr.remote.holding = True
    assert "원격" in cp.Manager.power_awake_status(mgr)


def test_side_bar_button(make, qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(side_bar, "QSettings",
                        lambda *_a: QSettings(str(tmp_path / "b.ini"), QSettings.Format.IniFormat))
    world = {"on": ["1:a"]}
    rc, _ = make(world, start=lambda: world["on"])
    base = dict(screen=qapp.primaryScreen, dashboard_state=lambda: {"groups": [], "todo": []})
    bar = side_bar.SideBar(SimpleNamespace(remote=rc, **base))
    try:
        assert bar.remote_btn.text() == "📱 원격 켜기"
        bar.remote_btn.click()
        assert bar.remote_btn.text() == "📱 원격 켜짐 · 안 잠듦"
        bar.collapsed = True
        bar._sync_remote_button()
        assert bar.remote_btn.text() == "📱●"
    finally:
        bar.close()
    bar = side_bar.SideBar(SimpleNamespace(**base))   # 원격이 없는 매니저(옛 대역)
    try:
        assert bar.remote_btn.isHidden()
    finally:
        bar.close()


def test_manager_shows_result_next_to_mouse(tmp_path, monkeypatch, qapp):
    from test_chrome_profiles_ui import _make_manager
    awake, said = [], []
    monkeypatch.setattr(cp, "keep_system_awake", awake.append)
    monkeypatch.setattr(cp.remote_mode.RemoteControl, "poll", lambda self: None)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, sec: said.append(text))
        mgr.remote.settings = QSettings(str(tmp_path / "m.ini"), QSettings.Format.IniFormat)
        mgr.remote._run, mgr.remote._start = (lambda fn: fn()), (lambda: ["1:a"])
        mgr.side_bar.remote_btn.click()
        assert mgr.remote.state == "hold" and awake[-1] is True and "Code 탭" in said[-1]
    finally:
        mgr.close()
