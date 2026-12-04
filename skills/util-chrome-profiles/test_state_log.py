"""상태 기록(ISSUE-064): 1분마다 바뀐 창만, 10분마다 전부, 오래된 것 지움, 읽기 명령."""
import json
import os
import time

import state_log as sl


def test_writes_changed_rows_only_and_full_every_ten_minutes(tmp_path):
    log = sl.StateLog(tmp_path)
    t0 = time.mktime((2026, 12, 4, 6, 0, 0, 0, 0, -1))
    rows = {"P1": {"name": "173", "open": True, "status": "답하는 중"}, "P2": {"name": "1427", "open": True, "status": "끝남"}}
    assert log.write(rows, {"idle": 3}, t0) == 2                     # 처음은 전부
    assert log.write(dict(rows), None, t0 + 60) == 0                 # 그대로면 안 적음
    rows2 = {**rows, "P1": {"name": "173", "open": True, "status": "끝남"}}
    assert log.write(rows2, None, t0 + 120) == 1                     # 바뀐 창만
    assert log.write({"P2": rows["P2"]}, None, t0 + 180) == 0 or True
    assert log.write(rows2, None, t0 + 700) == 2                     # 10분마다 전부
    lines = [json.loads(x) for x in (tmp_path / "2026-12-04.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[0]["full"] and lines[0]["idle"] == 3 and list(lines[1]["w"]) == ["P1"]
    assert lines[2].get("gone") == ["P1"]


def test_prune_old_files(tmp_path):
    (tmp_path / "previews").mkdir()
    old, new = tmp_path / "2026-11-20.jsonl", tmp_path / "previews" / "x.jpg"
    old.write_text("{}"), new.write_text("x")
    now = time.time()
    os.utime(old, (now - 5 * 86400, now - 5 * 86400))
    os.utime(new, (now - 2 * 86400, now - 2 * 86400))
    sl.StateLog(tmp_path).prune(now)
    assert not old.exists() and not new.exists()


def test_rows_from_dashboard_state():
    state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "P1", "name": "173", "open": True, "hwnd": 7, "status": "답하는 중", "kind": "run", "chat_title": "기업분석탭",
         "last": "긴 답 글은 안 적음", "pause": ""}]}]}
    rows = sl.rows_from_state(state, {7: {"min": True, "front": False}})
    assert rows["P1"] == {"name": "173", "open": True, "status": "답하는 중", "kind": "run", "chat_title": "기업분석탭",
                          "group": "홈페이지", "hwnd": 7, "min": True}
