"""ISSUE-153: 시험·작업 사본이 진짜 공유 설정을 못 쓰게, 중요 값 쓰기는 기록."""
import pytest

import chrome_profiles as cp


def test_guard_blocks_real_shared_config_in_tests():
    with pytest.raises(RuntimeError):
        cp._guard_shared_write(cp.REAL_CONFIG)
    with pytest.raises(RuntimeError):
        cp._guard_shared_write(cp.REAL_CONFIG.with_name("writer.json"))
    with pytest.raises(RuntimeError):
        cp._guard_shared_write(cp.REAL_CONFIG.with_name("pending-PC.json"))


def test_guard_allows_tmp(tmp_path):
    cp._guard_shared_write(tmp_path / "config.json")   # 예외 없음


def test_conftest_redirects_config(tmp_path):
    assert cp.CONFIG != cp.REAL_CONFIG


def test_important_changes_mode_and_excluded():
    disk = {"automation_mode": "full", "auto_click": True, "allow_level": "all", "claude_excluded": ["acct:a@x", "acct:b@x"]}
    merged = {"automation_mode": "standard", "auto_click": False, "allow_level": "all", "claude_excluded": ["acct:a@x", "acct:c@x"]}
    out = cp.important_changes(disk, merged, ["auto_click"])
    assert "automation_mode: 'full' → 'standard'" in out
    assert "auto_click: True → False" in out
    assert "+acct:c@x" in out and "−acct:b@x" in out
    assert not any(x.startswith("allow_level") for x in out)
    assert cp.important_changes(disk, dict(disk), ["auto_click"]) == []


def test_worktree_detection(tmp_path):
    def script_in(root):
        s = root / "skills" / "util-chrome-profiles" / "chrome_profiles.py"
        s.parent.mkdir(parents=True)
        s.write_text("")
        return s
    wt = tmp_path / "wt"
    s = script_in(wt)
    (wt / ".git").write_text("gitdir: elsewhere")   # 작업 사본은 .git 이 파일
    assert cp.is_worktree_script(s)
    main = tmp_path / "main"
    s2 = script_in(main)
    (main / ".git").mkdir()                          # 본 저장소는 폴더
    assert not cp.is_worktree_script(s2)
    s3 = script_in(tmp_path / ".codex" / "worktrees" / "x")
    assert cp.is_worktree_script(s3)
