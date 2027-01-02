from datetime import datetime, timedelta

import goal_state


NOTE = """- 부르는 말: 묶음
- 스킬: demo
| 번호 | 할 일 | 먼저 | 상태 |
|---|---|---|---|
| T335 | 첫 일 | | R · 웹 |
| T342 | 둘째 일 | | R · 웹 |
| T329 | 셋째 일 | | R · 웹 |
| T272 | 넷째 일 | | R · 웹 |
| T273 | 선행 일 | | R · 웹 |
| T274 | 선행 일 | | R · 웹 |
| T275 | 선행 일 | | R · 웹 |
| T276 | 선행 일 | | R · 웹 |
| T278 | 선행 일 | | R · 웹 |
| T279 | 다섯째 일 | | R · 웹 |
| T277 | 여섯째 일 | T271,T272,T273,T274,T275,T276,T278 | R · 웹 |
| T271 | 일곱째 일 | | R · 웹 |
| T280 | 여덟째 일 | | R · 웹 |
"""
NOW = datetime(2026, 12, 30, 12)


def make(monkeypatch, branches=(), prs=(), logs=None, manager=None, merged=(), errors=None):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    import claim_task
    monkeypatch.setattr(claim_task, "row_done", lambda row, merged=None: row["no"] == "T272" or row["no"] in (merged or set()))
    monkeypatch.setattr(claim_task, "takeover_reason", lambda s, limit=claim_task.STALE_HOURS:
                        "stale" if s["hours"] >= 2 and s["kind"] not in claim_task.NO_TAKEOVER else None)
    return goal_state.build_goal_state(NOTE, list(branches), list(prs), logs or {}, manager or {"cards": []},
                                       NOW, set(merged), NOW - timedelta(days=2), errors)


def branch(name, when="2026-12-30T11:00:00", owner="worker"):
    return {"name": name, "at": when, "branch_owner": owner}


def log(who="worker", kind="진행", next_text="계속"):
    return {"who": who, "branch_owner": who, "lines": [{"who": who, "kind": kind, "next": next_text}]}


def test_case_1_outside_table_s8_is_doing_and_exhaustion_by_worker(monkeypatch):
    b = branch("task/S8-demo-fix")
    result = make(monkeypatch, [b], logs={b["name"]: log("173")}, manager={"cards": [
        {"name": "173", "worker": "173", "kind": "stopped", "kind_note": "10:00 풀림", "work": {"doing": "other"}}]})
    item = next(x for x in result["rows"] if x["id"] == "S8")
    assert (item["state"], item["who"], item["resume_at"]) == ("stopped", "173", "10:00")


def test_case_2_last_worklog_for_another_task_does_not_claim_branch(monkeypatch):
    b = branch("task/T335-first")
    result = make(monkeypatch, [b], logs={b["name"]: {"who": "worker", "branch_owner": "worker", "lines": [
            {"who": "worker", "kind": "진행", "next": "T342 next", "text": "진행 — T342 next"}]}})
    row = next(x for x in result["rows"] if x["id"] == "T335")
    assert row["state"] == "unknown" and "T342" in row["note"]


def test_case_3_missing_worklog_is_unknown(monkeypatch):
    b = branch("task/T342-second")
    result = make(monkeypatch, [b])
    row = next(x for x in result["rows"] if x["id"] == "T342")
    assert row["state"] == "unknown" and row["who"] == "unknown"


def test_case_4_multiple_workers_in_one_branch_uses_last_matching_worker(monkeypatch):
    b = branch("task/T329-third", when="2026-12-30T11:00:00")
    result = make(monkeypatch, [b], logs={b["name"]: {"who": "worker-b", "branch_owner": "worker-a", "lines": [
        {"who": "worker-a", "kind": "시작"}, {"who": "worker-b", "kind": "이어받음"}]}})
    row = next(x for x in result["rows"] if x["id"] == "T329")
    assert row["state"] == "doing" and row["who"] == "worker-b"


def test_case_5_merged_branch_is_done_and_not_doing(monkeypatch):
    b = branch("task/T272-merged")
    result = make(monkeypatch, [b], merged={b["name"]})
    row = next(x for x in result["rows"] if x["id"] == "T272")
    assert row["state"] == "done"


def test_case_6_failed_external_read_is_unknown_not_zero(monkeypatch):
    result = make(monkeypatch, errors=["gh: 종료 1: auth failed", "매니저: offline"])
    assert result["errors"] and all(x["state"] == "unknown" for x in result["rows"] if x["state"] != "done")


def test_case_7_age_uses_note_row_start(monkeypatch):
    result = make(monkeypatch)
    row = next(x for x in result["rows"] if x["id"] == "T279")
    assert row["days_unclaimed"] == 2


def test_case_8_all_prerequisites_are_reported(monkeypatch):
    result = make(monkeypatch)
    row = next(x for x in result["rows"] if x["id"] == "T277")
    assert "T271" in row["note"] and "T278" in row["note"]


def test_exhausted_card_matches_worklog_owner_without_bundle_word(monkeypatch):
    b = branch("task/T271-seven")
    result = make(monkeypatch, [b], logs={b["name"]: log("173")}, manager={"cards": [
        {"name": "173", "worker": "173", "kind": "stopped", "kind_note": "10:00 풀림", "work": {"doing": "unrelated"}}]})
    row = next(x for x in result["rows"] if x["id"] == "T271")
    assert row["state"] == "stopped" and row["resume_at"] == "10:00"


def test_branch_time_with_offset_is_compared_in_local_time(monkeypatch):
    from datetime import timezone
    when = (NOW - timedelta(minutes=30)).astimezone()
    other = when.astimezone(timezone(when.utcoffset() - timedelta(hours=9))).isoformat()
    b = branch("task/T271-seven", when=other)
    result = make(monkeypatch, [b], logs={b["name"]: log("173")})
    row = next(x for x in result["rows"] if x["id"] == "T271")
    assert row["state"] == "doing"
