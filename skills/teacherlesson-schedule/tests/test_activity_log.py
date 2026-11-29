"""서버 실행 기록(activity_log.json)이 어느 폴더에서 켜든 데이터 폴더 한 곳에 쌓이는지(ISSUE-10)."""
import json
from pathlib import Path

import server


def data_file(tmp_path) -> Path:
    return tmp_path / "data" / "teacherlesson-schedule" / "activity_log.json"


def test_log_goes_to_data_dir_not_current_folder(tmp_path, monkeypatch):
    first, second = tmp_path / "cwd1", tmp_path / "cwd2"
    first.mkdir()
    second.mkdir()
    monkeypatch.chdir(first)
    server.log_action("push", "국어", "days=1")
    monkeypatch.chdir(second)  # 다른 폴더에서 켜도 같은 기록
    server.log_action("pull", "수학")
    assert [e["action"] for e in server.load_logs()] == ["pull", "push"]
    assert data_file(tmp_path).is_file()
    assert not (first / "activity_log.json").exists() and not (second / "activity_log.json").exists()


def test_old_file_in_skill_folder_is_carried_over_once(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy.json"
    old = [{"action": "old", "subject": "사회"}]
    legacy.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(server, "LEGACY_LOG_FILE", str(legacy))
    assert [e["action"] for e in server.load_logs()] == ["old"]
    server.log_action("new", "국어")
    assert [e["action"] for e in server.load_logs()] == ["new", "old"]
    assert json.loads(legacy.read_text(encoding="utf-8")) == old  # 옛 파일은 고치지 않음
    legacy.write_text("[]", encoding="utf-8")  # 새 파일이 생긴 뒤에는 옛 파일을 보지 않음
    assert [e["action"] for e in server.load_logs()] == ["new", "old"]


def test_keeps_latest_50_and_survives_broken_file(tmp_path):
    for i in range(53):
        server.log_action(f"a{i}", "국어")
    logs = server.load_logs()
    assert len(logs) == 50 and logs[0]["action"] == "a52" and logs[-1]["action"] == "a3"
    data_file(tmp_path).write_text("{깨짐", encoding="utf-8")
    assert server.load_logs() == []
    server.log_action("again", "국어")
    assert [e["action"] for e in server.load_logs()] == ["again"]


def test_default_legacy_location_is_the_skill_folder():
    import importlib.util

    spec = importlib.util.spec_from_file_location("server_fresh", Path(server.__file__))
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert Path(fresh.LEGACY_LOG_FILE) == Path(server.__file__).resolve().parent / "activity_log.json"
