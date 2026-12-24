from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import chrome_profiles as cp
import confirm_check as cc
import state_log as sl
import failure_watch

_automation_log = cp.automation_log


def test_timing_titles_split_logs_and_rotate_once(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    delivered = []
    monkeypatch.setattr(failure_watch, "note", lambda title, lines: delivered.append((title, lines)))
    _automation_log("monitor 단계", ["slow"])
    _automation_log("보통 작업", ["result"])
    assert "monitor 단계" in (tmp_path / "timing.log").read_text(encoding="utf-8")
    assert not (tmp_path / "automation.log").read_text(encoding="utf-8").count("monitor 단계")
    assert "보통 작업" in (tmp_path / "automation.log").read_text(encoding="utf-8")
    assert [row[0] for row in delivered] == ["monitor 단계", "보통 작업"]

    (tmp_path / "timing.log").write_text("x" * (cp.TIMING_LOG_MAX_BYTES + 1), encoding="utf-8")
    _automation_log("UI 멈춤", ["next"])
    assert (tmp_path / "timing.log.1").stat().st_size == cp.TIMING_LOG_MAX_BYTES + 1
    assert "UI 멈춤" in (tmp_path / "timing.log").read_text(encoding="utf-8")
    (tmp_path / "timing.log").write_text("y" * (cp.TIMING_LOG_MAX_BYTES + 1), encoding="utf-8")
    _automation_log("scan_done 단계", ["again"])
    assert "next" not in (tmp_path / "timing.log.1").read_text(encoding="utf-8")
    assert "scan_done 단계" in (tmp_path / "timing.log").read_text(encoding="utf-8")


def test_confirm_reads_legacy_and_timing_logs_in_time_order(tmp_path):
    (tmp_path / "automation.log").write_text("[2026-12-24 10:02:00] 옛 monitor 단계\n", encoding="utf-8")
    (tmp_path / "timing.log.1").write_text("[2026-12-24 10:00:00] rotated\n", encoding="utf-8")
    (tmp_path / "timing.log").write_text("[2026-12-24 10:01:00] scan_done 단계\n", encoding="utf-8")
    entries = cc.load_entries(tmp_path)
    assert [entry.text.splitlines()[0] for entry in entries] == ["rotated", "scan_done 단계", "옛 monitor 단계"]
    assert [entry.source for entry in entries] == ["timing.log.1", "timing.log", "automation.log"]

    report = cp._collect_recent_logs(tmp_path, now=datetime(2026, 12, 24, 10, 3), minutes=10)
    assert "=== automation.log" in report and "=== timing.log" in report
    assert report.index("=== automation.log") < report.index("=== timing.log")
    assert "rotated" in report


def test_stalled_same_reply_is_recorded_stopped_but_growing_reply_runs(tmp_path):
    now = datetime(2026, 12, 24, 12, 0)
    stalled_chat = {"messages": [{"who": "Claude", "text": "same last answer", "when": "방금"}], "streaming": True}
    kind, _ = cp.work_kind(True, "답하는 중", stalled_chat, None, None, now, still_min=60)
    rows = sl.rows_from_state({"groups": [{"name": "업무", "cards": [{
        "key": "P1", "name": "165", "open": True, "hwnd": 10, "status": "답하는 중", "kind": kind,
    }]}]})
    assert kind == "stopped"
    assert rows["P1"]["kind"] == "stopped"

    growing_chat = {"messages": [{"who": "Claude", "text": "new text is arriving", "when": "방금"}], "streaming": True}
    assert cp.work_kind(True, "답하는 중", growing_chat, None, None, now, still_min=0)[0] == "run"


def test_issue157_typing_defer_is_not_bad(tmp_path, monkeypatch):
    monkeypatch.setitem(cc.SIGNALS[157], "since", "2026-12-20")   # 시험 자료 날짜에 맞춤
    (tmp_path / "automation.log").write_text(
        "[2026-12-24 10:00:00] 권한 요청 — 쓰는 중이라 미룸 (ISSUE-157)\n"
        "[2026-12-24 10:01:00] 권한 요청 — 오류 (ISSUE-157)\n", encoding="utf-8")
    result = cc.run_checks(tmp_path, issues=[157])[0]
    assert result.bad_count == 1
    assert "오류" in result.last_bad_sample
    (tmp_path / "automation.log").write_text(
        "[2026-12-24 10:00:00] 권한 요청 — 쓰는 중이라 미룸 (ISSUE-157)\n", encoding="utf-8")
    result = cc.run_checks(tmp_path, issues=[157])[0]
    assert result.bad_count == 0
