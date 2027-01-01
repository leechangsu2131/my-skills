from datetime import datetime
import json

import pytest

import usage_pause as up

NOW = datetime(2026, 11, 28, 9, 30)


@pytest.mark.parametrize("text, want", [
    ("일시 중지됨: 무료 사용량은 오후 12:10 이후 다시 제공됩니다. 그때 계속하세요.", datetime(2026, 11, 28, 12, 10)),
    ("무료 사용량은 오전 8:05 이후 다시 제공됩니다", datetime(2026, 11, 29, 8, 5)),  # 지난 시각 → 내일
    ("사용량 한도에 도달했습니다. 오후 3시 이후 다시 사용할 수 있어요", datetime(2026, 11, 28, 15, 0)),
    ("오후 12:30에 한도가 초기화됩니다", datetime(2026, 11, 28, 12, 30)),  # 오후 12시 = 낮 12시
    ("5-hour limit reached ∙ resets 3pm", datetime(2026, 11, 28, 15, 0)),
    ("You've hit the Free plan limit. Try again after 12:10 PM.", datetime(2026, 11, 28, 12, 10)),
    ("Usage limit reached. Your limit will reset at 1:05 AM", datetime(2026, 11, 29, 1, 5)),
    ("사용량 한도 — 2시간 30분 후 다시 시도하세요", datetime(2026, 11, 28, 12, 0)),
    ("usage limit, try again in 3 hours", datetime(2026, 11, 28, 12, 30)),
    ("한도에 도달했습니다. 14:20 이후 다시 사용", datetime(2026, 11, 28, 14, 20)),
    # claude.ai 무료 메시지 안내(2026-11-28 실제 화면 문구)
    ("오후 6:00까지 무료 메시지를 모두 사용했습니다.", datetime(2026, 11, 28, 18, 0)),
    ("오후 6:00까지 무료 메시지를 다시 사용할 수 없습니다", datetime(2026, 11, 28, 18, 0)),
    ("무료 메시지는 오후 8:30에 다시 제공되며, 지금 Pro 플랜으로 계속 이용하실 수도 있습니다.", datetime(2026, 11, 28, 20, 30)),
    ("18시까지 무료 메시지를 사용하였습니다.", datetime(2026, 11, 28, 18, 0)),
    ("You are out of free messages until 6:00 PM", datetime(2026, 11, 28, 18, 0)),
])
def test_find_resume(text, want):
    assert up.find_resume(text, NOW) == want


@pytest.mark.parametrize("text", ["", "오늘 회의는 오후 3시", "12:10 에 점심", "사용량 한도에 도달했습니다",
                                  "무료 메시지를 모두 사용했습니다", "2시간 동안 메시지를 사용했습니다"])
def test_no_resume(text):
    assert up.find_resume(text, NOW) is None


def test_record_list_and_due(tmp_path):
    path = tmp_path / "pauses.json"
    assert up.record(path, "claude-web-3", "무료 사용량은 오후 12:10 이후 다시 제공됩니다", NOW) == datetime(2026, 11, 28, 12, 10)
    assert up.record(path, "gpt-1", "Try again after 10:00 AM", NOW) == datetime(2026, 11, 28, 10, 0)
    assert up.record(path, "x", "아무 말", NOW) is None
    rows = up.due(up.load(path), datetime(2026, 11, 28, 11, 0))
    assert [(n, ok) for n, _, ok in rows] == [("gpt-1", True), ("claude-web-3", False)]


def test_classify_90_percent_warning(tmp_path):
    assert up.classify_usage("세션 한도의 90%를 사용했습니다. 오후 12:10에 초기화됩니다.") == ("warn", 90)
    assert up.classify_usage("You've used 85% of your limit. Resets at 3:00 PM") == ("warn", 85)
    assert up.classify_usage("일시 중지됨: 무료 사용량은 오후 12:10 이후 다시 제공됩니다.") == ("pause", None)
    assert up.classify_usage("100% 사용 · 한도에 도달했습니다. 14:00 이후 다시 사용") == ("pause", None)

    path = tmp_path / "pauses.json"
    assert up.record(path, "warn-acct", "사용량 90% 도달 · 오후 12:10 초기화", NOW) == datetime(2026, 11, 28, 12, 10)
    saved = up.load(path)["warn-acct"]
    assert saved["kind"] == "warn"
    assert saved["pct"] == 90
    assert up.is_warn_entry(saved) is True


def test_no_time_spent_banner_recorded_as_lifted_now(tmp_path):
    """ISSUE-180: 시각 없는 '무료 사용량이 소진되어 일시 중지' 안내도 소진으로 — 지금 풀림, no_time 표시."""
    banner = "무료 사용량이 소진되어 일시 중지되었습니다. 계속하면 Claude가 멈춘 지점부터 이어서 진행합니다."
    assert up.is_no_time_spent(banner) is True
    assert up.is_no_time_spent(f"'{banner}' 문구를 찾도록 고쳤습니다") is False   # 대화 속 인용은 아님
    assert up.is_no_time_spent("무료 사용량은 오후 12:10 이후 다시 제공됩니다") is False   # 시각 있는 것은 원래 길
    path = tmp_path / "pauses.json"
    assert up.record(path, "changsu", banner, NOW) == NOW.replace(second=0, microsecond=0)
    saved = up.load(path)["changsu"]
    assert saved["no_time"] is True and saved["kind"] == "pause"


def test_record_unreadable_file_returns_none_without_changing_bytes(tmp_path, monkeypatch):
    path = tmp_path / "pauses.json"
    path.write_bytes(b'{"old": 1}')
    monkeypatch.setattr(up.shared_json, "read", lambda *a, **k: ({}, "failed"))
    assert up.record(path, "new", "무료 사용량은 오후 12:10 이후 다시 제공", NOW) is None
    assert path.read_bytes() == b'{"old": 1}'


def test_no_time_text_does_not_read_or_write_file(tmp_path, monkeypatch):
    path = tmp_path / "pauses.json"
    original = '{"old": {"resume": "2026-11-28T12:00"}}'
    path.write_text(original, encoding="utf-8")
    before_mtime = path.stat().st_mtime_ns
    monkeypatch.setattr(up.shared_json, "read", lambda *a, **k: pytest.fail("unexpected read"))
    monkeypatch.setattr(up.atomic_file, "write_text", lambda *a, **k: pytest.fail("unexpected write"))
    assert up.record(path, "new", "No reset time is mentioned here.", NOW) is None
    assert path.read_text(encoding="utf-8") == original
    assert path.stat().st_mtime_ns == before_mtime


def test_no_time_text_does_not_create_missing_file(tmp_path, monkeypatch):
    path = tmp_path / "missing.json"
    monkeypatch.setattr(up.shared_json, "read", lambda *a, **k: pytest.fail("unexpected read"))
    monkeypatch.setattr(up.atomic_file, "write_text", lambda *a, **k: pytest.fail("unexpected write"))
    assert up.record(path, "new", "No reset time is mentioned here.", NOW) is None
    assert not path.exists()


@pytest.mark.parametrize("text, want", [
    ("주간 메시지 한도에 도달했습니다. 한도는 12월 27일 오전 10:00에 초기화됩니다.", datetime(2026, 12, 27, 10)),
    ("무료 메시지를 모두 사용하셔서 12월 27일 오전 10:00까지 메시지를 보낼 수 없습니다", datetime(2026, 12, 27, 10)),
    ("한도는 12월 27일 10:00에 초기화됩니다", datetime(2026, 12, 27, 10)),
    ("limit resets 12/27 오전 10:00", datetime(2026, 12, 27, 10)),
    ("limit resets Dec 27, 10:00 AM", datetime(2026, 12, 27, 10)),
    ("limit resets December 27 at 10 AM", datetime(2026, 12, 27, 10)),
    ("한도는 12월 27일 (일) 오전 10:00에 초기화됩니다", datetime(2026, 12, 27, 10)),
    ("한도는 12월 27일 일요일 오전 10:00에 초기화됩니다", datetime(2026, 12, 27, 10)),
])
def test_find_dated_resume(text, want):
    assert up.has_date(text)
    assert up.find_resume(text, datetime(2026, 12, 26, 17, 41)) == want


def test_date_boundaries_and_display():
    now = datetime(2026, 12, 26, 17, 41)
    assert up.find_resume("한도는 12월 30일 오전 10:00에 초기화", now) == datetime(2026, 12, 30, 10)
    assert up.when_text(datetime(2026, 12, 26, 18), now) == "18:00"
    assert up.when_text(datetime(2026, 12, 27, 10), now) == "내일 10:00"
    assert up.when_text(datetime(2026, 12, 30, 10), now) == "12/30 10:00"
    assert up.find_resume("한도는 12월 25일 오전 10:00에 초기화", now) is None
    assert up.find_resume("한도는 12월 30일 이후 약 오전 10:00에 초기화", now) is None
    assert up.find_resume("한도는 2월 30일 오전 10:00에 초기화", now) is None
    assert up.find_resume("한도는 1월 2일 오전 10:00에 초기화", datetime(2026, 12, 31, 18)) == datetime(2027, 1, 2, 10)
    assert up.is_no_time_spent("무료 사용량이 소진되어 일시 중지되었습니다. 12월 25일 오전 10:00") is False


def test_plain_fraction_is_not_a_date():
    text = "메시지 3/5 사용, 한도에 도달했습니다. 오후 6시 이후 다시 사용"
    assert not up.has_date(text) and up.find_resume(text, datetime(2026, 12, 26, 17, 41)) == datetime(2026, 12, 26, 18)
