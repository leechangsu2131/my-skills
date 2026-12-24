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
        got = SimpleNamespace(awake=[], log=[], said=[], front=[])
        rc = RemoteControl(got.awake.append, got.log.append, got.said.append,
                           settings=QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat),
                           scan=lambda: world["on"], look_fn=lambda _t: world.get("look", (7, "")),
                           front=got.front.append, run=kw.pop("run", lambda fn: fn()), **kw)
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


TRUST = """  Trust this folder?

  (node:93764) Warning: Setting the NODE_TLS_REJECT_UNAUTHORIZED environment variable to '0' makes TLS connections
(Use `claude.exe --trace-warnings ...` to show where the warning was created)
  enter to confirm ·esc to cancel

"""   # 12-24 15:33 실제 화면


def test_reads_what_the_console_waits_for():
    assert remote_mode.asking_key(TRUST) == "Enter"
    assert remote_mode.asking_key("Remote Control lets you…\nEnable Remote Control? (y/n) ") == "y 와 Enter"
    assert remote_mode.asking_key("Trust C:\\repos? [y/N]") == "y 와 Enter"
    assert remote_mode.asking_key("Enable Remote Control? (y/n) y\nConnected\nhttps://claude.ai/code") == ""
    assert remote_mode.asking_key("") == ""


def test_look_waits_for_second_question():
    def reader(*screens):
        left = list(screens)
        return lambda _pid: left.pop(0)
    look = remote_mode.look
    assert look("5:a", reader((7, TRUST)), 0) == (7, "Enter")
    assert look("5:a", reader((7, "checking"), (7, "Enable Remote Control? (y/n)")), 0) == (7, "y 와 Enter")
    assert look("5:a", reader((7, "Connected"), (7, "Connected")), 0) == (7, "")
    assert look("5:a", reader((0, "")), 0) is None and look("5:a", reader((7, " ")), 0) is None


def test_waiting_console_is_not_called_on(make):
    world = {"on": ["1:a"], "look": (7, "Enter")}
    rc, got = make(world, start=lambda: world["on"])
    rc.click()
    assert rc.state == "ask" and got.front == [7] and "Enter" in got.said[-1]
    assert not any("원격 켬" in line for line in got.log)
    rc.click()                       # 다시 누르면 절전을 푸는 게 아니라 그 창을 앞으로
    assert got.front == [7, 7] and rc.holding
    world["look"] = None             # 못 읽은 것은 답한 것이 아님
    rc.poll()
    assert rc.state == "ask"
    world["look"] = (7, "y 와 Enter")
    rc.poll()
    assert rc.state == "ask" and got.front == [7, 7]
    world["look"] = (7, "")
    rc.poll()
    assert rc.state == "hold" and "Code 탭" in got.said[-1] and any("ISSUE-216" in x and "확인 신호" in x for x in got.log)


def test_ready_console_is_not_read_again(make):
    world, seen = {"on": ["1:a"]}, []
    rc, _ = make(world)
    rc._look = lambda token: seen.append(token) or (7, "")
    rc.poll()
    rc.poll()
    world["on"] = ["2:b"]
    rc.poll()
    assert seen == ["1:a", "2:b"]


def test_vscode_is_the_remote_when_linked():
    rows = [("Code.exe", 20, "Code.exe --type=gpu", "20261224085230"), ("Code.exe", 9, "Code.exe", "20261224085227"),
            ("claude.exe", 5, "claude.exe remote-control --name x", "20261224153311"),
            ("claude.exe", 6, "claude.exe --resume a", "20261224090000")]
    assert remote_mode.tokens_of(rows, True) == ["code:9:20261224085227", "5:20261224153311"]
    assert remote_mode.tokens_of(rows, False) == ["5:20261224153311"]
    assert remote_mode.look("code:9:x", lambda _pid: 1 / 0) == (0, "")


def test_vscode_click_only_holds_sleep_and_is_never_killed(make, monkeypatch):
    world, killed = {"on": ["code:9:a"]}, []
    rc, got = make(world, start=lambda: start_and_check(lambda: world["on"], lambda: 1 / 0, 0), stop_fn=killed.append)
    rc.poll()
    assert rc.state == "on" and rc.by_code and got.awake == []
    rc.click()                       # 새 창을 띄우지 않음(띄우면 1/0)
    assert rc.state == "hold" and got.awake == [True] and "VS Code" in got.said[-1] and got.front == []
    rc.turn_off()
    assert killed == [[]]
    world["on"] = []                 # VS Code 를 닫음
    rc.poll()
    assert rc.state == "off" and got.awake[-1] is False
    ran = []
    monkeypatch.setattr(remote_mode, "scan_processes", lambda: ["code:9:a", "5:b"])
    monkeypatch.setattr(remote_mode.subprocess, "run", lambda args, **_kw: ran.append(args[-1]))
    remote_mode.stop(["code:9:a", "5:b"])
    assert ran == ["5"]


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
        mgr.remote._look = lambda _token: (7, "")
        mgr.side_bar.remote_btn.click()
        assert mgr.remote.state == "hold" and awake[-1] is True and "Code 탭" in said[-1]
    finally:
        mgr.close()
