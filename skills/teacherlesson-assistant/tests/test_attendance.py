"""출결 메모는 임시 데이터 폴더에만 저장한다."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import attendance  # noqa: E402


def roster_file(tmp_path):
    path = tmp_path / "roster.txt"
    path.write_text("학생A\n학생B\n", encoding="utf-8")
    return path


def test_add_uses_local_roster_and_keeps_records_by_date(tmp_path):
    data, roster = tmp_path / "attendance", roster_file(tmp_path)
    result = attendance.add(data, roster, {
        "date": "2026-11-30", "period": "2", "student_no": "1", "student_name": "잘못 입력한 이름",
        "kind": "질병결석", "note": "병원 진료",
    })

    assert result["entry"]["student_name"] == "학생A"
    assert attendance.get(data, roster, "2026-11-30")["entries"] == [result["entry"]]
    assert attendance.get(data, roster, "2026-12-01")["entries"] == []
    assert not list(data.rglob("*.tmp"))
    stored = json.loads((data / "2026-11-30.json").read_text(encoding="utf-8"))
    assert stored[0]["note"] == "병원 진료"


def test_manual_name_is_available_without_roster(tmp_path):
    result = attendance.add(tmp_path / "data", tmp_path / "missing-roster.txt", {
        "date": "2026-11-30", "student_name": "학생A", "kind": "지각",
    })
    assert result["entry"]["student_no"] is None
    assert result["entry"]["student_name"] == "학생A"


@pytest.mark.parametrize("body, message", [
    ({"date": "bad", "kind": "출석", "student_name": "학생A"}, "날짜"),
    ({"date": "2026-11-30", "kind": "기타", "student_name": "학생A"}, "종류"),
    ({"date": "2026-11-30", "period": 13, "kind": "출석", "student_name": "학생A"}, "교시"),
    ({"date": "2026-11-30", "student_no": 61, "kind": "출석"}, "번호"),
    ({"date": "2026-11-30", "kind": "출석"}, "번호나 이름"),
])
def test_invalid_attendance_data_is_not_saved(tmp_path, body, message):
    data = tmp_path / "attendance"
    with pytest.raises(ValueError, match=message):
        attendance.add(data, tmp_path / "roster.txt", body)
    assert not data.exists()


def test_long_note_is_bounded(tmp_path):
    result = attendance.add(tmp_path / "attendance", tmp_path / "none", {
        "date": "2026-11-30", "student_name": "학생A", "kind": "조퇴", "note": "가" * 900,
    })
    assert len(result["entry"]["note"]) == attendance.MAX_NOTE_LENGTH


def test_unreadable_or_corrupt_day_is_not_replaced(tmp_path, monkeypatch):
    data, roster = tmp_path / "attendance", roster_file(tmp_path)
    data.mkdir()
    path = data / "2026-11-30.json"
    original = "{partial"
    path.write_text(original, encoding="utf-8")
    clock = [0.0]
    monkeypatch.setattr(attendance.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(attendance.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))
    body = {"date": "2026-11-30", "student_name": "학생A", "kind": "지각"}
    with pytest.raises(ValueError, match="오늘 출결 기록을 읽지 못했어요"):
        attendance.add(data, roster, body)
    assert path.read_text(encoding="utf-8") == original
    clock[0] = 10
    with pytest.raises(ValueError, match="오늘 출결 기록을 읽지 못했어요"):
        attendance.get(data, roster, "2026-11-30")


def test_save_failure_is_reported_and_old_records_remain(tmp_path, monkeypatch):
    data, roster = tmp_path / "attendance", roster_file(tmp_path)
    original = attendance.add(data, roster, {"date": "2026-11-30", "student_name": "학생A", "kind": "출석"})
    path = data / "2026-11-30.json"
    before = path.read_bytes()
    clock = [0.0]
    monkeypatch.setattr(attendance.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(attendance.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))
    monkeypatch.setattr(attendance.os, "replace", lambda *_args: (_ for _ in ()).throw(PermissionError("held")))
    with pytest.raises(ValueError, match="출결을 저장하지 못했어요. 다시 눌러 주세요."):
        attendance.add(data, roster, {"date": "2026-11-30", "student_name": "학생B", "kind": "지각"})
    assert path.read_bytes() == before
    assert attendance.get(data, roster, "2026-11-30")["entries"] == [original["entry"]]
    assert not list(data.glob("*.tmp"))
