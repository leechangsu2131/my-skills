"""term_replan(남은 수업 다시 짜기) 시험 — 진짜 Supabase·크롬 없이 메모리 표로 돈다."""
import copy
import json
import pathlib
import sys
from datetime import datetime

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import term_replan as tr  # noqa: E402

SUBJECTS = {"s1": "국어", "s2": "수학", "s3": "음악"}
LESSONS = [{"id": f"{s}-{n}", "legacy_lesson_id": f"{k}{n}", "subject_id": s, "title": f"{k}{n}", "sort_order": n}
           for s, k in (("s1", "k"), ("s2", "m"), ("s3", "u")) for n in (1, 2, 3)]
NEIS = {("2026-12-28", 1): {"subject": "국어"}, ("2026-12-28", 2): {"subject": "수학"},
        ("2026-12-29", 1): {"subject": "자율·자치활동"}}


def slot(sid, lesson, day, period, status="planned"):
    return {"id": sid, "lesson_id": lesson, "slot_date": day, "slot_period": period, "slot_order": 1,
            "status": status, "source": "progress_sync", "memo": None}


def slots():
    return [slot("a", "s1-1", "2026-12-21", 1, "done"), slot("b", "s1-2", "2026-12-23", 1),
            slot("c", "s2-3", "2026-12-08", 2), slot("d", "s3-1", None, None),
            slot("old", "s3-1", "2026-06-01", 5)]


def plan(**more):
    base = {"start": "2026-12-28", "end": "2027-01-08", "cells": [
        {"date": "2026-12-28", "period": 1, "do": "국어", "key": "k2", "what": "고쳐 쓰기"},
        {"date": "2026-12-28", "period": 2, "do": "음악", "key": "u1", "what": "합주", "note": "수학 칸"},
        {"date": "2026-12-29", "period": 1, "do": "자율", "what": "안전"}],
        "done": [{"key": "m3", "note": "더 안 함"}], "later": []}
    return {**base, **more}


def run(p=None, rows=None):
    return tr.check(p or plan(), LESSONS, rows or slots(), SUBJECTS, NEIS, "2026-12-24", "2026-08-15")


def test_moves_lessons_into_other_subjects_periods():
    ops, errors, notes = run()
    assert (errors, notes) == ([], [])
    got = {op["slot_id"]: op["after"] for op in ops}
    assert set(got) == {"b", "c", "d"}          # 1학기에 남은 옛 행(old)은 건드리지 않는다
    assert (got["b"]["slot_date"], got["b"]["slot_period"]) == ("2026-12-28", 1)
    assert got["d"]["memo"] == "합주 · 수학 칸"
    assert got["c"]["status"] == "done" and got["c"]["slot_date"] == "2026-12-08"  # 끝냄은 날짜를 그대로 둔다


def test_later_clears_date():
    ops, errors, _ = run(plan(done=[], later=[{"key": "m3"}]))
    after = next(op["after"] for op in ops if op["key"] == "m3")
    assert not errors and after["slot_date"] is None and after["status"] == "planned"


@pytest.mark.parametrize("cell, word", [
    ({"date": "2026-12-28", "period": 1, "do": "국어", "key": "k3"}, "한 교시에 두 가지"),
    ({"date": "2026-12-29", "period": 1, "do": "수학", "key": "k3"}, "차시는 국어"),
    ({"date": "2026-12-29", "period": 1, "do": "국어", "key": "없음"}, "진도표에 없는"),
    ({"date": "2026-12-29", "period": 1, "do": "국어", "key": "k2"}, "두 번"),
    ({"date": "2026-12-29", "period": 1, "do": "국어", "key": "k1"}, "옮길 시간표 행이 없어요"),
    ({"date": "2026-12-23", "period": 1, "do": "자율"}, "지난 날짜"),
])
def test_blocks_bad_cells(cell, word):
    p = plan()
    p["cells"] = [c for c in p["cells"] if c["date"] != "2026-12-29"] + [cell]
    assert any(word in e for e in run(p)[1])


def test_blocks_when_unlisted_lesson_already_sits_there():
    _, errors, _ = run(rows=slots() + [slot("e", "s2-1", "2026-12-28", 1)])
    assert any("계획에 없는 차시가 이미" in e for e in errors)


def test_tells_leftovers_and_blank_periods():
    p = plan()
    p["cells"] = p["cells"][:2]
    _, errors, notes = run(p, slots() + [slot("e", "s2-1", "2026-12-14", 1), slot("f", "s2-2", "2026-12-30", 1)])
    assert not errors
    assert any("못 끝낸 채" in n for n in notes) and any("계획에서 빠진" in n for n in notes)
    assert any("안 적은 교시" in n for n in notes)


class Db:
    SLOTS = "slots"

    def __init__(self, rows, fail_at=None):
        self.rows, self.fail_at, self.count = {r["id"]: copy.deepcopy(r) for r in rows}, fail_at, 0

    def _patch(self, _table, row_id, values):
        self.count += 1
        if self.count == self.fail_at:
            raise RuntimeError("끊김")
        self.rows[row_id].update(values)

    def _get(self, _table):
        return list(self.rows.values())


def test_write_backs_up_and_undo_restores(tmp_path):
    db = Db(slots())
    path = tr.write(run()[0], db, tmp_path, datetime(2026, 12, 24, 17))
    assert db.rows["b"]["slot_date"] == "2026-12-28"
    assert run(rows=list(db.rows.values()))[:2] == ([], [])   # 다시 돌려도 바꿀 것이 없다
    back = [{**op, "before": op["after"], "after": op["before"]} for op in json.loads(path.read_text(encoding="utf-8"))]
    tr.write(back, db, tmp_path, datetime(2026, 12, 24, 18))
    assert list(db.rows.values()) == slots()


def test_write_failure_names_backup(tmp_path):
    with pytest.raises(tr.PlanError, match="undo"):
        tr.write(run()[0], Db(slots(), fail_at=2), tmp_path, datetime(2026, 12, 24, 17))
    assert list(tmp_path.glob("before_replan_*.json"))


def plan_file(tmp_path, name="p.json", **over):
    cells = [{"date": "2026-12-28", "period": 4, "do": "체육", "what": "줄넘기", "note": "급수표"},
             {"date": "2026-12-28", "period": 1, "do": "자율", "what": "겹치는 칸"},
             {"date": "2026-12-28", "period": 2, "do": "국어", "key": "s1-1", "what": "진도표 차시"},
             {"date": "2026-12-29", "period": 3, "do": "진로", "what": "다른 날"}]
    path = tmp_path / name
    path.write_text(json.dumps({"start": "2026-12-28", "end": "2027-01-08", "cells": cells, **over}, ensure_ascii=False),
                    encoding="utf-8")
    return path


def test_plan_cells_fill_only_empty_periods(tmp_path):
    """체육·자율처럼 진도표에 없는 칸이 화면에서 통째로 빠졌다(2026-12-28). 진도표 수업은 안 가린다."""
    from datetime import date
    plan_file(tmp_path)
    rows = [{"period": 5, "subject": "음악"}, {"period": 1, "subject": "국어"}]
    got = tr.with_plan_cells(date(2026, 12, 28), rows, tmp_path)
    assert [(r["period"], r["subject"]) for r in got] == [(1, "국어"), (4, "체육"), (5, "음악")]
    assert (got[1]["title"], got[1]["plan_note"], got[1]["record_key"], got[1]["plan_only"]) == ("줄넘기", "급수표", "", True)
    assert tr.with_plan_cells(date(2027, 1, 11), rows, tmp_path) == rows   # 기간 밖


def test_broken_plan_file_keeps_lessons(tmp_path):
    from datetime import date
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert tr.with_plan_cells(date(2026, 12, 28), [{"period": 1}], tmp_path) == [{"period": 1}]


def test_newest_plan_wins(tmp_path):
    import os
    from datetime import date
    os.utime(plan_file(tmp_path, "old.json"), (1, 1))
    plan_file(tmp_path, "new.json", cells=[{"date": "2026-12-28", "period": 4, "do": "동아리"}])
    assert [r["subject"] for r in tr.with_plan_cells(date(2026, 12, 28), [], tmp_path)] == ["동아리"]


def test_day_schedule_shows_replan_memo_only(monkeypatch):
    import supabase_schedule as sm
    from datetime import date
    rows = [{**slot("a", "s1-1", "2026-12-28", 1), "source": src, "memo": "합주 칸", "lesson": {"id": "s1-1"}}
            for src in ("replan",)] + [{**slot("b", "s1-2", "2026-12-28", 2), "memo": "옛 메모", "lesson": {"id": "s1-2"}}]
    monkeypatch.setattr(sm, "_get", lambda table, **_: rows if table == sm.SLOTS else [])
    assert [r["plan_note"] for r in sm.day_schedule(date(2026, 12, 28))] == ["합주 칸", ""]
