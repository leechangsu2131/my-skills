"""켤 때 옛 수업 비서 정리(takeover.py) — 진짜 5180 은 건드리지 않는다."""
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import json
import urllib.request

import pytest

SK = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SK))
import takeover as tk  # noqa: E402

BAT = f'cmd.exe /c "C:\\x\\{tk.BAT}"'


def test_targets_only_assistant_and_its_bat():
    procs = {1: (0, "explorer.exe", ""), 10: (1, "cmd.exe", BAT), 11: (10, "python.exe", "python assistant_server.py --open"),
             12: (11, "python.exe", "python x\\assistant_server.py --open --child"),
             13: (10, "pythonw.exe", "pythonw ..\\admin-gbetalk\\quick_save.py"), 14: (10, "cmd.exe", "cmd /c prepare_lessons.py")}
    assert tk.targets(12, procs.get, set()) == [10, 11, 12]      # 새 판(지켜보는 것까지)
    assert tk.targets(11, procs.get, set()) == [10, 11]          # 옛 판
    assert tk.targets(11, procs.get, {10}) == [11]               # 내 창은 안 끔
    assert tk.targets(13, procs.get, set()) == [] and tk.targets(99, procs.get, set()) == []


def test_recording(tmp_path):
    assert tk.recording({"blocker": "녹음 중"}, tmp_path, 0)
    f = tmp_path / "audio" / "a.webm"; f.parent.mkdir(); f.write_bytes(b"x")
    assert tk.recording({}, tmp_path, time.time())
    os.utime(f, (time.time() - 200,) * 2)
    assert not tk.recording({}, tmp_path, time.time())


def test_verdict():
    new = {"boot": "a", "supervised": True, "changed": {"server": [], "page": ["web/a.js"]}}
    assert tk.verdict("LessonAssistant/1", new, True, False) == "keep-new"
    assert tk.verdict("LessonAssistant/1", new, True, True) == "keep-rec"
    for old in ({}, {**new, "supervised": False}, {**new, "changed": {"server": ["a.py"], "page": []}}):
        assert tk.verdict("LessonAssistant/1", old, True, False) == "replace"
    assert tk.verdict("", {}, True, False) == "replace"                     # 답이 없음(멈춤)
    assert tk.verdict("nginx", new, True, False) == "busy" and tk.verdict("", {}, False, False) == "busy"


@pytest.mark.skipif(os.name != "nt", reason="윈도우에서만")
def test_start_lock_one_at_a_time_and_freed_when_owner_dies():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    code = f"import sys,time; sys.path.insert(0, {str(SK)!r}); import takeover; l = takeover.StartLock({port}); print(l.held, flush=True); time.sleep(60)"
    other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
    try:
        assert other.stdout.readline().strip() == b"True"
        waiting = tk.StartLock(port, timeout=0.5); assert not waiting.held; waiting.release()
        other.kill(); other.wait(10)                                         # 쥔 채 죽어도 안 남는다
        mine = tk.StartLock(port, timeout=5); assert mine.held; mine.release(); mine.release()
    finally:
        other.kill()


def test_release_when_up_after_limit_or_exit(monkeypatch):
    monkeypatch.setattr(tk, "_get", lambda *a: ("", ""))

    class Lock:
        held = True

        def release(self):
            self.held = False

    now = [0.0]
    lock = Lock(); tick = tk.release_when_up(lock, 1, clock=lambda: now[0])
    tick(); assert lock.held
    now[0] = 31; tick(); assert not lock.held
    lock = Lock(); tk.release_when_up(lock, 1, clock=lambda: 0)(True); assert not lock.held
    lock = Lock(); monkeypatch.setattr(tk, "_get", lambda *a: ("LessonAssistant/1", "{}"))
    tk.release_when_up(lock, 1, clock=lambda: 0)(); assert not lock.held


def _copy(tmp_path):
    skip = shutil.ignore_patterns("__pycache__", ".pytest_cache")
    shutil.copytree(SK.parent / "_shared", tmp_path / "skills" / "_shared", ignore=skip)
    copy = tmp_path / "skills" / SK.name
    shutil.copytree(SK, copy, ignore=skip)
    (tmp_path / "e.env").write_text("", encoding="utf-8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    data = tmp_path / "data" / "teacherlesson-assistant"; data.mkdir(parents=True)
    cfg = json.loads((SK / "config.example.json").read_text(encoding="utf-8-sig")); cfg["port"] = port
    (data / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SUPABASE")}
    env.update(MY_SKILLS_DATA_DIR=str(tmp_path / "data"), MY_SKILLS_ENV=str(tmp_path / "e.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               LESSON_ASSISTANT_NO_PIP="1")

    def start(*args):
        return subprocess.Popen([sys.executable, "assistant_server.py", *args], cwd=copy, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def boot(not_=None):
        for _ in range(200):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=3) as r:
                    b = json.load(r)["boot"]
                if b != not_:
                    return b
            except OSError:
                pass
            time.sleep(0.2)
        return None

    start.env = env
    return copy, data, port, start, boot


def _close(made, port):
    for p in made:
        if p.poll() is None:
            p.terminate()
    for _ in range(50):
        if not tk._owner(port):
            break
        time.sleep(0.2)
    assert not tk._owner(port)


def _listeners(port):
    import psutil
    return [c.pid for c in psutil.net_connections("tcp")
            if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port]


@pytest.mark.skipif(os.name != "nt", reason="윈도우에서만")
def test_second_start_replaces_old_keeps_new(tmp_path):
    copy, data, port, start, boot = _copy(tmp_path)
    made = [start()]                                   # 옛 방식(지켜보는 것 없이)
    try:
        first = boot(); assert first
        made.append(start("--supervise"))
        second = boot(first); assert second and made[0].wait(5) is not None
        pid = _listeners(port)
        same = start("--supervise"); made.append(same)          # 이미 새 판이면 그대로
        assert same.wait(30) == 0 and "이미 켜져" in same.stdout.read().decode("utf-8")
        assert boot() == second and _listeners(port) == pid
        os.utime(copy / "ment.py", (time.time() + 5,) * 2)      # 서버 파일이 바뀜
        made.append(start("--supervise"))
        third = boot(second); assert third and made[1].wait(5) is not None
        (data / "a.webm").write_bytes(b"x")            # 녹음 중
        os.utime(copy / "ment.py", (time.time() + 9,) * 2)
        last = start("--supervise"); made.append(last)
        assert last.wait(30) == 0 and "녹음 중" in last.stdout.read().decode("utf-8")
        assert boot() == third
        plain = start(); made.append(plain)            # 포트를 나눠 쥐지 않는다
        assert plain.wait(20) != 0 and boot() == third
    finally:
        _close(made, port)


# 시험 전용: 켜는 파이썬에서만 psutil 을 못 찾게 한다(sitecustomize 는 PYTHONPATH 로 저절로 불린다)
NO_PSUTIL = """import sys
class _NoPsutil:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "psutil":
            raise ModuleNotFoundError("No module named 'psutil'", name=name)
sys.meta_path.insert(0, _NoPsutil())
"""


@pytest.mark.skipif(os.name != "nt", reason="윈도우에서만")
def test_starts_without_psutil_and_keeps_running_one(tmp_path):
    _, _, port, start, boot = _copy(tmp_path)
    block = tmp_path / "block"; block.mkdir()
    (block / "sitecustomize.py").write_text(NO_PSUTIL, encoding="utf-8")
    start.env["PYTHONPATH"] = str(block)
    made = [start("--supervise")]
    try:
        first = boot(); assert first
        again = start("--supervise"); made.append(again)
        out = again.communicate(timeout=60)[0].decode("utf-8")
        assert again.returncode == 0 and "못 깐 부품: psutil" in out and "그대로 써요" in out
        assert boot() == first and made[0].poll() is None
    finally:
        _close(made, port)


def test_without_psutil_free_port_starts_and_stranger_is_busy(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "psutil", None)          # import psutil 이 실패한다
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    assert tk.take_over(port, tmp_path) == "start"
    monkeypatch.setattr(tk, "_get", lambda *a: ("nginx", ""))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); s.listen()
        assert tk.take_over(s.getsockname()[1], tmp_path) == "busy"


@pytest.mark.skipif(os.name != "nt", reason="윈도우에서만")
def test_two_starts_at_once_leave_one_server(tmp_path):
    _, _, port, start, boot = _copy(tmp_path)
    made = [start("--supervise"), start("--supervise")]
    try:
        for _ in range(300):
            if any(p.poll() is not None for p in made):
                break
            time.sleep(0.2)
        done = [p for p in made if p.poll() is not None]
        assert len(done) == 1 and done[0].returncode == 0
        assert "이미 켜져" in done[0].stdout.read().decode("utf-8")
        b = boot(); assert b
        time.sleep(2)
        assert boot() == b and len(_listeners(port)) == 1
    finally:
        _close(made, port)
