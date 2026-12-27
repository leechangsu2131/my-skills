"""새 판이면 스스로 다시 켜기(self_update.py) 시험."""
import os
import pathlib
import subprocess
import sys
import time

SKILL = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))
import self_update as su  # noqa: E402


def make(tmp_path):
    (tmp_path / "web").mkdir()
    for name in ("assistant_server.py", "test_x.py", "web/a.js"):
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    return su.stamps(tmp_path)


def touch(path, text="x = 2\n", later=10):
    path.write_text(text, encoding="utf-8")
    t = time.time() + later
    os.utime(path, (t, t))


def test_stamps_and_changed(tmp_path):
    start = make(tmp_path)
    assert set(start) == {"assistant_server.py", "web/a.js"}
    assert su.changed(start, tmp_path) == {"server": [], "page": []}
    touch(tmp_path / "test_x.py")
    touch(tmp_path / "web/a.js")
    assert su.changed(start, tmp_path) == {"server": [], "page": ["web/a.js"]}
    touch(tmp_path / "new.py")
    (tmp_path / "assistant_server.py").unlink()
    assert su.changed(start, tmp_path)["server"] == ["assistant_server.py", "new.py"]


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def wait_ready(c, start, now):
    for _ in range(200):
        out = c.ready(start, now)
        if not c._running:
            return c.ready(start, now)
        time.sleep(0.01)
    return out


def test_ready_needs_two_same_sights_and_checks_once(tmp_path):
    start = make(tmp_path)
    clock, calls = Clock(), []
    c = su.Checker(tmp_path, gap=2, clock=clock, check=lambda f: calls.append(1) or "")
    assert c.ready(start, start) == (False, "")
    touch(tmp_path / "assistant_server.py")
    now = su.stamps(tmp_path)
    assert c.ready(start, now) == (False, "")
    assert c.ready(start, now) == (False, "")       # 간격이 안 지남
    clock.t += 3
    assert wait_ready(c, start, now) == (True, "")
    c.ready(start, now)
    assert len(calls) == 1
    touch(tmp_path / "assistant_server.py", later=30)  # 또 바뀌면 처음부터
    assert c.ready(start, su.stamps(tmp_path)) == (False, "")


def test_ready_reports_problem(tmp_path):
    start = make(tmp_path)
    clock = Clock()
    c = su.Checker(tmp_path, gap=0, clock=clock)
    touch(tmp_path / "assistant_server.py", "def (:\n")
    now = su.stamps(tmp_path)
    c.ready(start, now)
    c.ready(start, now)
    assert wait_ready(c, start, now) == (False, "문법 오류 assistant_server.py")


def test_import_problem(tmp_path):
    (tmp_path / "assistant_server.py").write_text("import no_such_module_zz\n", encoding="utf-8")
    assert "no_such_module_zz" in su.check_code(tmp_path)
    (tmp_path / "assistant_server.py").write_text("x = 1\n", encoding="utf-8")
    assert su.check_code(tmp_path) == ""


def test_blocker():
    assert su.blocker(None, 1000, False, 0) == ""
    assert su.blocker(950, 1000, True, 1) == "녹음 중"
    assert su.blocker(900, 1000, False, 0) == ""
    assert su.blocker(None, 1000, True, 1) == "휴대폰 사진 받는 중"
    assert su.blocker(None, 1000, False, 1) == "하던 일 마무리 중"
    assert su.blocker(None, 1000, False, 0, preparing=True) == "하던 일 마무리 중"


def test_updater_counts_and_restart_rules(tmp_path):
    make(tmp_path)
    clock, phone = Clock(), [False]
    u = su.Updater(tmp_path, supervised=True, phone_active=lambda: phone[0], clock=clock)
    assert u.enter("/api/version") is False and u.enter("/api/restart") is False
    assert u.enter("/api/recording-session") and u.rec_at is None
    u.leave()
    assert u.enter("/api/rec?seq=0") and u.rec_at == clock.t
    u.leave()
    assert u.restart(force=True)["status"] == "error" and not u.restarting
    clock.t += 91
    phone[0] = True
    assert "휴대폰" in u.restart()["message"]
    assert u.restart(force=True)["status"] == "success" and u.restarting


def test_updater_refuses_broken_and_unsupervised(tmp_path):
    make(tmp_path)
    assert su.Updater(tmp_path).restart(force=True)["status"] == "error"
    u = su.Updater(tmp_path, supervised=True)
    touch(tmp_path / "assistant_server.py", "def (:\n")
    out = u.restart(force=True)
    assert out["status"] == "error" and "문법 오류" in out["message"] and not u.restarting


def run_supervise(codes, argv=("--open", "--date=2026-12-26"), lasts=60.0):
    clock, calls, naps = Clock(), [], []
    left = list(codes)

    class Child:
        def __init__(self, cmd):
            calls.append(cmd)
            self.code, dur = left.pop(0), lasts
            clock.t += dur if not isinstance(lasts, list) else lasts[len(calls) - 1]

        def poll(self):
            return self.code

    def nap(s):
        naps.append(s)
    return su.supervise(list(argv), "s.py", popen=Child, sleep=nap, clock=clock), calls, naps


def test_supervise_restart_then_exit():
    code, calls, _ = run_supervise([75, 0])
    assert code == 0 and len(calls) == 2
    assert "--open" in calls[0] and "--child" in calls[0] and "--parent-pid" in calls[0]
    assert "--open" not in calls[1] and "--date=2026-12-26" in calls[1]


def test_supervise_calls_on_restart_before_new_child():
    seen, codes = [], [75, 0]

    class Child:
        def __init__(self, cmd):
            seen.append("child"); self.code = codes.pop(0)

        def poll(self):
            return self.code
    assert su.supervise(["--open"], "s.py", popen=Child, on_restart=lambda: seen.append("deps")) == 0
    assert seen == ["child", "deps", "child"]


def test_supervise_early_death_retries_once():
    code, calls, naps = run_supervise([75, 1, 1], lasts=1.0)
    assert code == 1 and len(calls) == 3 and naps == [su.RETRY_WAIT_S]


def test_supervise_no_retry_for_first_start_or_late_death():
    assert len(run_supervise([1], lasts=1.0)[1]) == 1
    assert len(run_supervise([75, 1], lasts=60.0)[1]) == 2


def test_supervise_ctrl_c_is_quiet():
    class Child:
        def __init__(self, cmd):
            pass

        def poll(self):
            raise KeyboardInterrupt

        def wait(self, timeout):
            return 0
    assert su.supervise(["--open"], "s.py", popen=Child) == 0


def test_wants_supervisor():
    assert su.wants_supervisor(["--open"]) and su.wants_supervisor(["--supervise"])
    assert not su.wants_supervisor([]) and not su.wants_supervisor(["--supervise", "--child"])


def test_child_ends_when_parent_dies(tmp_path):
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    child = subprocess.Popen([sys.executable, "-c",
                              "import sys, os, time, self_update as s\n"
                              "s.watch_parent(sys.argv, lambda: os._exit(7))\n"
                              "time.sleep(30)", "--parent-pid", str(parent.pid)], cwd=SKILL)
    try:
        time.sleep(1)
        assert child.poll() is None
        parent.kill()
        parent.wait(10)   # 리눅스는 거두지 않으면 죽은 번호가 남아 살아 있는 것처럼 보임
        assert child.wait(10) == 7
    finally:
        parent.kill()
        child.kill()
