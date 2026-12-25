"""tools/group_review.py — 상태 낱말 맞추기, 표마다 다른 상태 칸, 묵은 창 나누기, 같은 날 다시 저장."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import group_review as gr  # noqa: E402


def test_bucket_words_of_each_group():
    assert gr.bucket("R · 완료(2026-11-26 합침)") == "끝남"
    assert gr.bucket("병합 (MR !8)") == "끝남"
    assert gr.bucket("**선생님**(MR !65 합침)") == "닫기 기다림"
    assert gr.bucket("보고됨") == "닫기 기다림"
    assert gr.bucket("진행(claude-web-1 12-23 10:00)") == "열림"
    assert gr.bucket("보류") == "미룸"
    assert gr.bucket("R · 취소(선생님 12-15)") == "끝남"
    assert gr.bucket("P · 결정 대기(교사가 개선안 검토)") == "닫기 기다림"
    assert gr.bucket("P(교사 PC 크롬 프로필) · 대기 — 12-15") == "열림"
    assert gr.bucket("처음 보는 말") == "모름"


def test_board_states_uses_header_of_each_table():
    text = ("| 번호 | 할 일 | 등급·상태 |\n|---|---|---|\n| T1 | 가 | R · 완료 |\n\n"
            "| 번호 | 할 일 | 상태 | 작업자 |\n|---|---|---|---|\n| T2 | 나 | 진행 | 161 |\n\n"
            "| 묶음 | 왜 |\n|---|---|\n| T9 | 상태 칸 없는 표 |\n")
    assert gr.board_states(text) == ["R · 완료", "진행"]


def _recs(minutes, row):
    t0 = datetime(2026, 12, 24, 0, 0)
    return [{"t": f"{t0 + timedelta(minutes=m):%Y-%m-%d %H:%M:%S}", "full": True, "w": {"p": row}} for m in range(minutes)]


def test_stale_window_is_counted_apart():
    row = {"name": "1", "group": "깃허브", "open": True, "kind": "ask", "chat_title": "가"}
    n = gr.account_numbers(_recs(8 * 60 + 1, row))["깃허브"]
    assert n["기다림"] == 0.5 and n["묵은 기다림"] == 0.5 and n["계정"] == 1


def test_unread_moment_does_not_restart_stale_clock():
    row = {"name": "1", "group": "깃허브", "open": True, "kind": "run", "chat_title": "가"}
    recs = _recs(8 * 60 + 1, row)
    recs[120]["w"] = {"p": {"name": "1", "group": "깃허브", "open": True, "kind": "unread"}}
    assert gr.account_numbers(recs)["깃허브"]["묵은 일함"] == 0.5


def test_save_replaces_same_day(tmp_path):
    p = tmp_path / "r.jsonl"
    gr.save(p, "2026-12-23", {"투자": {"커밋": 1}})
    gr.save(p, "2026-12-24", {"투자": {"커밋": 2}})
    gr.save(p, "2026-12-24", {"투자": {"커밋": 3}})
    got = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
    assert [(x["날짜"], x["그룹"]["투자"]["커밋"]) for x in got] == [("2026-12-23", 1), ("2026-12-24", 3)]


def test_group_repo_finds_the_folder_this_pc_has(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_SKILLS_DATA_DIR", str(tmp_path / "data"))
    vault = tmp_path / "vault"
    for p in (tmp_path / "invest" / ".git", vault / ".git", tmp_path / "data" / "util-chrome-profiles"):
        p.mkdir(parents=True)
    (tmp_path / "data" / "util-chrome-profiles" / "config.json").write_text(
        json.dumps({"group_repos": {"옵시디언": f"C:\\없는곳;{vault}", "투자": "https://docs.google.com/x"}}), encoding="utf-8")
    assert gr.group_repo(tmp_path, "투자") == tmp_path / "invest"      # 학교 PC 이름
    assert gr.group_repo(tmp_path, "옵시디언") == vault
    assert gr.group_repo(tmp_path, "홈페이지") == tmp_path / "HomePage"   # 없으면 원래 이름(못 읽음으로 나옴)


def test_shallow_clone_is_not_counted(monkeypatch):
    now = int(datetime.now().timestamp())

    def fake(shallow, oldest):
        return lambda repo, *a: shallow if a[0] == "rev-parse" else f"{now}\n{oldest}\n" if "--format=%ct" in a else "\x01\n\ntools/a.py\n"

    monkeypatch.setattr(gr, "git", fake("true", now - 86400))
    row = gr.commits("깃허브", Path("."))
    assert "커밋" not in row and "커밋 못 셈" in gr.table({"깃허브": row})
    monkeypatch.setattr(gr, "git", fake("true", now - 8 * 86400))      # 얕아도 7일은 다 있음
    assert gr.commits("깃허브", Path("."))["커밋"] == 1
    monkeypatch.setattr(gr, "git", fake("false", now - 86400))
    assert gr.commits("깃허브", Path("."))["커밋"] == 1
