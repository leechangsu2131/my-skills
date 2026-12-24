"""ISSUE-201 — 자료 폴더 자리를 부를 때마다 .env 로 다시 찾지 않는다(화면 스레드가 창마다 14ms 씩 멈추던 것)."""
import sys

import data_paths
import diagnostic_log
import state_log
import work_log


def _count(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(data_paths, "_roots", {})
    monkeypatch.setattr(data_paths.skill_env, "data_dir",
                        lambda skill, create=True: (asked.append(skill), tmp_path / "data" / skill)[1])
    return asked


def test_folder_is_looked_up_once(monkeypatch, tmp_path):
    asked = _count(monkeypatch, tmp_path)
    for _ in range(20):
        assert data_paths.data_dir("util-chrome-profiles") == tmp_path / "data" / "util-chrome-profiles"
    assert data_paths.data_dir("util-chrome-profiles", "replies") == tmp_path / "data" / "util-chrome-profiles" / "replies"
    assert asked == ["util-chrome-profiles"]
    data_paths.data_dir("util-ai-delegate", create=False)
    assert asked == ["util-chrome-profiles", "util-ai-delegate"] and not (tmp_path / "data" / "util-ai-delegate").exists()


def test_deleted_folder_comes_back_and_env_change_is_followed(monkeypatch, tmp_path):
    asked = _count(monkeypatch, tmp_path)
    folder = data_paths.data_dir("util-chrome-profiles")
    folder.rmdir()
    assert data_paths.data_dir("util-chrome-profiles").is_dir()
    monkeypatch.setenv("MY_SKILLS_DATA_DIR", str(tmp_path / "other"))   # 시험·다른 자리
    data_paths.data_dir("util-chrome-profiles")
    assert len(asked) == 2


def test_every_second_paths_use_the_remembered_folder(monkeypatch, tmp_path):
    """매초 부르는 기록 자리들 — .env 를 다시 해석하지도, sys.path 를 늘리지도 않는다."""
    asked = _count(monkeypatch, tmp_path)
    before = list(sys.path)
    monkeypatch.undo()   # conftest 의 state_dir 대역을 걷고 진짜 함수로
    monkeypatch.setattr(data_paths, "_roots", {})
    monkeypatch.setattr(data_paths.skill_env, "data_dir",
                        lambda skill, create=True: (asked.append(skill), tmp_path / "data" / skill)[1])
    for _ in range(10):
        state_log.state_dir()
        diagnostic_log.log_path()
        work_log.store_path()
    assert asked == ["util-chrome-profiles"] and sys.path == before
