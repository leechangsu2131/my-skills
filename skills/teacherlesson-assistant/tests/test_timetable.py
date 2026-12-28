"""timetable.py 시험 — 우선순위·중복 읽기 방지·이름 차이·크롬 안 붙기 확인."""
import json
import os
import pathlib
import sys
from datetime import date

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import term_replan as tr  # noqa: E402
import timetable as tt  # noqa: E402


def _write_json(path: pathlib.Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_priority_db_then_change_then_plan_then_neis(tmp_path):
    """우선순위: 진도표 → 바꾼 기록 → 계획 파일 → 나이스. 진도표는 절대 안 가린다."""
    neis_path = tmp_path / "neis_week.json"
    _write_json(neis_path, {
        "updatedAt": "2026-12-17T05:20:26.646Z",
        "records": [
            {"date": "2026-12-28", "period": "1", "subject": "국어", "content": "나이스 국어"},
            {"date": "2026-12-28", "period": "2", "subject": "도덕", "content": "나이스 도덕"},
            {"date": "2026-12-28", "period": "3", "subject": "자율·자치활동", "content": "안전"},
            {"date": "2026-12-28", "period": "4", "subject": "체육", "content": "줄넘기"},
            {"date": "2026-12-28", "period": "5", "subject": "영어", "content": "Hello"},
        ],
    })
    plan_dir = tmp_path / "replan"
    _write_json(plan_dir / "p.json", {
        "start": "2026-12-28", "end": "2027-01-08",
        "cells": [
            {"date": "2026-12-28", "period": 1, "do": "체육", "what": "계획이 가리면 안 됨"},
            {"date": "2026-12-28", "period": 2, "do": "음악", "what": "합주"},
            {"date": "2026-12-28", "period": 3, "do": "자율", "what": "학급회의"},
            {"date": "2026-12-28", "period": 4, "do": "동아리", "what": "계획 동아리"},
        ],
    })
    changes_path = tmp_path / "changes.json"
    _write_json(changes_path, {"changes": [
        {"id": "c1", "date": "2026-12-28", "period": 1, "subject": "진로", "title": "진도표가 우선"},
        {"id": "c2", "date": "2026-12-28", "period": 4, "subject": "체육", "title": "바꾼 체육"},
    ]})

    db_rows = {"2026-12-28": [{"period": 1, "subject": "국어", "title": "진도표 국어", "record_key": "k1", "slot_id": "s1", "status": "planned"}]}
    filled, meta = tt.fill_range(
        date(2026, 12, 28), date(2026, 12, 28), db_rows,
        plan_folder=plan_dir, neis_path=neis_path, changes_path=changes_path,
        use_default_sources=False,
    )
    rows = {r["period"]: r for r in filled["2026-12-28"]}

    # 1교시: 진도표가 바꾼 기록·계획을 모두 이김
    assert rows[1]["subject"] == "국어" and rows[1]["record_key"] == "k1"
    assert "neis_subject" not in rows[1]
    # 2교시: 계획이 나이스를 이기고, 과목이 달라 작은 회색 글 표시용 neis_subject 가 붙음
    assert rows[2]["subject"] == "음악" and rows[2]["from"] == "계획" and rows[2]["plan_only"] is True
    assert rows[2]["neis_subject"] == "도덕"
    # 3교시: 계획 '자율' ↔ 나이스 '자율·자치활동' 은 같은 과목이라 neis_subject 없음
    assert rows[3]["subject"] == "자율" and rows[3]["from"] == "계획"
    assert "neis_subject" not in rows[3]
    # 4교시: 바꾼 기록이 계획·나이스를 이김
    assert rows[4]["subject"] == "체육" and rows[4]["from"] == "변경" and rows[4]["title"] == "바꾼 체육"
    assert rows[4]["plan_only"] is True and "neis_subject" not in rows[4]
    # 5교시: 빈 교시를 나이스가 채움
    assert rows[5]["subject"] == "영어" and rows[5]["title"] == "Hello"
    assert rows[5]["from"] == "나이스" and rows[5]["plan_only"] is True and rows[5]["record_key"] == ""
    assert meta["updated_label"] == "12/17"


def test_reads_each_file_only_once_for_42_days(tmp_path, monkeypatch):
    neis_path = tmp_path / "neis_week.json"
    _write_json(neis_path, {"updatedAt": "2026-12-17T05:20:26.646Z", "records": []})
    plan_dir = tmp_path / "replan"
    _write_json(plan_dir / "p.json", {"start": "2026-12-01", "end": "2027-01-10", "cells": [
        {"date": "2026-12-28", "period": 3, "do": "자율", "what": "회의"}
    ]})
    changes_path = tmp_path / "changes.json"
    _write_json(changes_path, {"changes": []})

    reads = []
    orig_read_text = pathlib.Path.read_text

    def counting_read_text(self, *args, **kwargs):
        reads.append(self.name)
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", counting_read_text)
    tt.fill_range(
        date(2026, 12, 1), date(2027, 1, 11), {},
        plan_folder=plan_dir, neis_path=neis_path, changes_path=changes_path,
        use_default_sources=False,
    )
    assert reads.count("neis_week.json") == 1
    assert reads.count("p.json") == 1
    assert reads.count("changes.json") == 1


def test_never_contacts_chrome_when_filling(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "read_neis_from_chrome", lambda *a, **kw: pytest.fail("크롬에 붙으면 안 됨"))
    rows, meta = tt.fill_day(
        date(2026, 12, 24), [],
        neis_path=tmp_path / "missing.json", plan_folder=tmp_path / "noplan", changes_path=tmp_path / "nochange.json",
        use_default_sources=False,
    )
    assert rows == [] and meta["updated_label"] == ""


def test_subject_aliases():
    assert tt.same_subject("자율·자치활동", "자율")
    assert tt.same_subject("동아리활동", "동아리")
    assert tt.same_subject("진로활동", "진로")
    assert not tt.same_subject("도덕", "음악")
    assert tt.canonical_subject("자율·자치활동") == "자율"


def test_neis_updated_label_uses_kst():
    assert tt.neis_updated_label("2026-12-17T05:20:26.646Z") == "12/17"
    assert tt.neis_updated_label("2026-12-16T20:00:00Z") == "12/17"   # UTC 12/16 20시 = KST 12/17 05시
    assert tt.neis_updated_label("") == ""


def test_fill_range_calls_with_plan_cells(tmp_path, monkeypatch):
    plan_dir = tmp_path / "replan"
    _write_json(plan_dir / "p.json", {"start": "2026-12-28", "end": "2026-12-28", "cells": [
        {"date": "2026-12-28", "period": 3, "do": "자율"}
    ]})
    called = []
    orig = tr.with_plan_cells

    def spy(*args, **kwargs):
        called.append(kwargs.get("plans") is not None)
        return orig(*args, **kwargs)

    monkeypatch.setattr(tr, "with_plan_cells", spy)
    filled, _ = tt.fill_range(date(2026, 12, 28), date(2026, 12, 28), {}, plan_folder=plan_dir, use_default_sources=False)
    assert called == [True]
    assert filled["2026-12-28"][0]["subject"] == "자율"


def test_broken_files_do_not_crash(tmp_path):
    bad_neis = tmp_path / "neis.json"
    bad_neis.write_text("{", encoding="utf-8")
    bad_changes = tmp_path / "changes.json"
    bad_changes.write_text("[bad", encoding="utf-8")
    rows, meta = tt.fill_day(date(2026, 12, 28), [{"period": 1, "subject": "국어"}],
                             neis_path=bad_neis, changes_path=bad_changes, plan_folder=tmp_path,
                             use_default_sources=False)
    assert rows == [{"period": 1, "subject": "국어"}]
    assert meta["updated_label"] == ""


def test_refresh_neis_background_swallows_errors(monkeypatch):
    def boom(refresh=True):
        raise RuntimeError("크롬 꺼짐")

    monkeypatch.setattr(tr, "load_neis", boom)
    tt.refresh_neis_background()


def test_neis_cell_has_plan_only_and_content(tmp_path):
    neis_path = tmp_path / "neis.json"
    _write_json(neis_path, {
        "updatedAt": "2026-12-17T05:20:26.646Z",
        "records": [{"date": "2026-12-24", "period": "3", "subject": "영어", "unit": "Lesson 12", "content": "Review"}],
    })
    rows, _ = tt.fill_day(date(2026, 12, 24), [], neis_path=neis_path, use_default_sources=False)
    assert rows == [{
        "period": 3, "subject": "영어", "unit": "Lesson 12", "lesson": "", "lesson_part": "",
        "title": "Review", "record_key": "", "slot_id": None, "status": "",
        "has_pdf": False, "plan_note": "", "plan_only": True, "from": "나이스",
    }]
