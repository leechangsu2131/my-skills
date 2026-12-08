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
