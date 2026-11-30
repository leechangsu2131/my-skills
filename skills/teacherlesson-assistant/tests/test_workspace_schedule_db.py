"""Supabase 일정 범위 조회는 한 번만 읽고 날짜별로 교시를 나눈다."""
import pathlib
import sys
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import supabase_schedule as schedule  # noqa: E402


def slot(slot_id, day, status, title, order=1):
    return {
        "id": slot_id, "slot_date": day, "slot_period": 2, "slot_order": order,
        "status": status, "source": "", "lesson": {
            "id": slot_id, "legacy_lesson_id": slot_id, "lesson_number": order,
            "title": title, "sort_order": order, "subject": {"name": "사회"},
            "unit": {"name": "우리 지역"},
        },
    }


def test_range_query_is_bounded_and_prefers_planned_slot(monkeypatch):
    calls = []
    slots = [
        slot("done", "2026-11-30", "done", "완료한 차시", 1),
        slot("planned", "2026-11-30", "planned", "예정 차시", 2),
        slot("next", "2026-12-01", "planned", "다음 날짜", 1),
    ]

    def fake_get(table, **params):
        calls.append((table, params))
        if table == schedule.SLOTS:
            return slots
        assert table == schedule.LESSONS
        return []

    monkeypatch.setattr(schedule, "_get", fake_get)
    result = schedule.schedule_range(date(2026, 11, 30), date(2026, 12, 1))

    assert len(calls) == 2
    assert calls[0][1]["and"] == "(slot_date.gte.2026-11-30,slot_date.lte.2026-12-01)"
    assert result["2026-11-30"][0]["title"] == "예정 차시"
    assert result["2026-12-01"][0]["title"] == "다음 날짜"


def test_range_query_keeps_same_period_separate_by_date(monkeypatch):
    rows = [slot("a", "2026-11-30", "planned", "월요일"),
            slot("b", "2026-12-01", "planned", "화요일")]
    monkeypatch.setattr(schedule, "_get", lambda table, **_: rows if table == schedule.SLOTS else [])

    result = schedule.schedule_range(date(2026, 11, 30), date(2026, 12, 1))
    assert [result[day][0]["title"] for day in ("2026-11-30", "2026-12-01")] == ["월요일", "화요일"]


def test_range_query_rejects_more_than_42_days():
    try:
        schedule.schedule_range(date(2026, 1, 1), date(2026, 2, 12))
    except ValueError as exc:
        assert "42" in str(exc)
    else:
        raise AssertionError("42일을 넘는 요청을 거부하지 않음")
