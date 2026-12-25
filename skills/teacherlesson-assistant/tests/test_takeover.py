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


@pytest.mark.skipif(os.name != "nt", reason="윈도우에서만")
def test_second_start_replaces_first_and_keeps_while_recording(tmp_path):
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
    env.update(MY_SKILLS_DATA_DIR=str(tmp_path / "data"), MY_SKILLS_ENV=str(tmp_path / "e.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def start(*args):
        return subprocess.Popen([sys.executable, "assistant_server.py", *args], cwd=copy, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def boot(not_=None):
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=3) as r:
                    b = json.load(r)["boot"]
                if b != not_:
                    return b
            except OSError:
                pass
            time.sleep(0.2)
        return None

    made = [start()]                                   # 옛 방식(지켜보는 것 없이)
    try:
        first = boot(); assert first
        made.append(start("--supervise"))
        second = boot(first); assert second and made[0].wait(5) is not None
        made.append(start("--supervise"))              # 새 방식끼리도 하나만
        third = boot(second); assert third and made[1].wait(5) is not None
        (data / "a.webm").write_bytes(b"x")            # 녹음 중
        last = start("--supervise"); made.append(last)
        assert last.wait(20) == 0 and "그대로" in last.stdout.read().decode("utf-8")
        assert boot() == third
        plain = start(); made.append(plain)            # 포트를 나눠 쥐지 않는다
        assert plain.wait(20) != 0 and boot() == third
    finally:
        for p in made:
            if p.poll() is None:
                p.terminate()
        for _ in range(50):
            if not tk._owner(port):
                break
            time.sleep(0.2)
    assert not tk._owner(port)
