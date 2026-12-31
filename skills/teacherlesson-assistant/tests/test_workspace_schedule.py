"""작업공간 달력 API의 범위·읽기 동작 시험."""
import pathlib
import sys
from datetime import date

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import workspace_schedule  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_timetable(monkeypatch, tmp_path):
    """이 PC 의 실제 neis_week.json·OneDrive 계획 파일이 섞이지 않게 빈 경로로 막는다."""
    import term_replan
    import timetable
    monkeypatch.setattr(term_replan, "neis_file", lambda: tmp_path / "no_neis.json")
    monkeypatch.setattr(term_replan, "plan_dir", lambda: None)
    monkeypatch.setattr(timetable, "changes_file", lambda: None)


def test_supabase_range_is_requested_once_and_fills_empty_days(monkeypatch):
    calls = []
    rows = {"2026-11-30": [{"period": 2, "subject": "사회", "title": "가짜 차시"}]}

    class FakeSupabase:
        @staticmethod
        def schedule_range(start, end):
            calls.append((start, end))
            return rows

    monkeypatch.setitem(sys.modules, "supabase_schedule", FakeSupabase)
    result = workspace_schedule.schedule_range("2026-11-30", "2026-12-01",
                                               {"periods": [{"no": 1}]}, lambda *_: pytest.fail("fallback 호출"))

    assert calls == [(date(2026, 11, 30), date(2026, 12, 1))]
    assert result["days"] == {
        "2026-11-30": [{"period": 2, "subject": "사회", "title": "가짜 차시"}],
        "2026-12-01": [],
    }
    assert result["periods"] == [{"no": 1}]


def test_legacy_backend_uses_read_only_day_loader():
    calls = []

    def load(cfg, day):
        calls.append(day)
        return ([{"period": 1, "subject": "국어"}] if day.day == 1 else [], "legacy")

    result = workspace_schedule.schedule_range("2026-12-01", "2026-12-03",
                                               {"schedule_backend": "legacy"}, load)
    assert calls == [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
    assert result["days"]["2026-12-01"][0]["subject"] == "국어"
    assert result["days"]["2026-12-03"] == []


@pytest.mark.parametrize(("start", "end"), [
    ("bad", "2026-12-01"), ("2026-12-02", "2026-12-01"),
    ("2026-01-01", "2026-02-12"),
])
def test_rejects_invalid_or_oversized_ranges(start, end):
    with pytest.raises(ValueError):
        workspace_schedule.schedule_range(start, end, {}, lambda *_: [])
