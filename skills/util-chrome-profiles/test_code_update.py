"""ISSUE-075: 켠 뒤 바뀐 코드 파일 찾기."""
import os

import code_update as cu


def test_changed_since_finds_newer_and_new_files_but_not_tests(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "test_a.py").write_text("x")
    start = cu.code_stamps(tmp_path)
    assert list(start) == ["a.py"] and cu.changed_since(start, tmp_path) == []
    later = start["a.py"] + 60
    os.utime(tmp_path / "a.py", (later, later))
    os.utime(tmp_path / "test_a.py", (later, later))
    (tmp_path / "b.py").write_text("y")
    assert cu.changed_since(start, tmp_path) == ["a.py", "b.py"]


def test_broken_files_and_restart_args(tmp_path):
    """ISSUE-084: 문법이 깨진 파일은 다시 켜지 않음 · 다시 켜기 인자는 앞 판 것을 빼고 새로 붙임."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def f(:\n", encoding="utf-8")
    (tmp_path / "test_c.py").write_text("def f(:\n", encoding="utf-8")
    assert cu.broken_files(tmp_path) == ["b.py"]
    args = cu.restart_args(["--x", "--restarted", "--wait-pid", "1", "--geometry", "1,2,3,4"], 99, (5, 6, 700, 800), "min")
    assert args == ["--x", "--restarted", "--wait-pid", "99", "--window-state", "min", "--geometry", "5,6,700,800"]
    assert cu.arg_value(args, "--wait-pid") == "99" and cu.arg_value(args, "--nope") is None
    assert cu.wait_for_exit(2_000_000_000, 0.1)   # 없는 프로세스면 바로 True

