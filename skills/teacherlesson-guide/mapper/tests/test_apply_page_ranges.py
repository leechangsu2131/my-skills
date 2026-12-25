import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply_page_ranges as apr  # noqa: E402

PDF = "%GUIDE_ROOT%\\수학\\guide.pdf"


def row(lesson, unit="6. 분수", subject="수학", **extra):
    return {"과목": subject, "대단원": unit, "차시": lesson, "수업내용": f"내용{lesson}",
            "pdf파일": "old.pdf", "시작페이지": "", "끝페이지": "", **extra}


def entry(first, to, start, end):
    return {"from": first, "to": to, "title": "", "pdf파일": PDF, "시작페이지": start, "끝페이지": end}


@pytest.mark.parametrize("value, expected", [
    ("3", [3]), ("3~4", [3, 4]), ("3∼4", [3, 4]), ("3차시", [3]), ("3(3~4)", [3, 4]),
    ("", []), ("4~3", []), ("0", []), ("단원 도입", []), ("1,2", []),
])
def test_lesson_numbers(value, expected):
    assert apr.lesson_numbers(value) == expected


def test_fills_only_target_unit_and_keeps_input():
    rows = [row("1"), row("2"), row("1", unit="5. 길이"), row("1", subject="사회")]
    out, result = apr.apply_ranges(rows, [entry(1, 1, 4, 7), entry(2, 2, 8, 9)], "수학", "6단원")
    assert [(r["pdf파일"], r["시작페이지"], r["끝페이지"]) for r in out[:2]] == [(PDF, 4, 7), (PDF, 8, 9)]
    assert out[2:] == rows[2:]
    assert rows[0]["pdf파일"] == "old.pdf"
    assert not result["unmatched_rows"] and not result["unused_lessons"]


def test_grouped_and_expanded_lessons():
    ranges = [entry(1, 2, 4, 7), entry(3, 3, 8, 9), entry(4, 4, 10, 12)]
    out, _ = apr.apply_ranges([row("1"), row("2"), row("3(3~4)")], ranges, "수학", "6. 분수")
    assert [(r["시작페이지"], r["끝페이지"]) for r in out] == [(4, 7), (4, 7), (8, 12)]


def test_reports_mismatch():
    _, result = apr.apply_ranges([row("1"), row("2~3"), row("정리")], [entry(1, 2, 4, 7)], "수학", "6단원")
    assert [r["차시"] for r in result["unmatched_rows"]] == ["2~3", "정리"]
    assert result["unused_lessons"] == [2]


@pytest.mark.parametrize("unit", ["7단원", "분수", "6.1"])
def test_unknown_unit_is_not_guessed(unit):
    with pytest.raises(ValueError):
        apr.apply_ranges([row("1")], [entry(1, 1, 4, 7)], "수학", unit)


def test_number_matching_two_units_is_refused():
    with pytest.raises(ValueError):
        apr.apply_ranges([row("1"), row("1", unit="6단원")], [entry(1, 1, 4, 7)], "수학", "6")


@pytest.mark.parametrize("ranges", [[entry(1, 1, 7, 4)], [entry(1, 2, 1, 2), entry(2, 2, 3, 4)]])
def test_bad_ranges_refused(ranges):
    with pytest.raises(ValueError):
        apr.apply_ranges([row("1")], ranges, "수학", "6단원")


def run(tmp_path, rows, ranges, *extra):
    rows_path, ranges_path = tmp_path / "rows.json", tmp_path / "page_ranges.json"
    rows_path.write_text(json.dumps({"generated_at": "x", "rows": rows}, ensure_ascii=False), encoding="utf-8")
    ranges_path.write_text(json.dumps(ranges, ensure_ascii=False), encoding="utf-8")
    before = rows_path.read_bytes()
    code = apr.main(["--rows-json", str(rows_path), "--ranges", str(ranges_path),
                     "--subject", "수학", "--unit", "6단원", *extra])
    assert rows_path.read_bytes() == before
    return code, tmp_path / "rows_pages.json"


def test_preview_writes_nothing_and_save_writes_new_file(tmp_path):
    code, out = run(tmp_path, [row("1")], [entry(1, 1, 4, 7)])
    assert code == 0 and not out.exists()
    code, out = run(tmp_path, [row("1")], [entry(1, 1, 4, 7)], "--save")
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and saved["generated_at"] == "x" and saved["rows"][0]["끝페이지"] == 7


def test_mismatch_saves_only_with_allow_partial(tmp_path):
    rows, ranges = [row("1"), row("2")], [entry(1, 1, 4, 7)]
    code, out = run(tmp_path, rows, ranges, "--save")
    assert code == 2 and not out.exists()
    code, out = run(tmp_path, rows, ranges, "--save", "--allow-partial")
    saved = json.loads(out.read_text(encoding="utf-8"))["rows"]
    assert code == 0 and saved[0]["시작페이지"] == 4 and saved[1]["pdf파일"] == "old.pdf"


def test_save_never_overwrites_existing_file(tmp_path):
    """5단원을 채운 뒤 6단원을 같은 이름으로 저장하면 5단원 쪽이 사라지던 것."""
    rows, ranges = [row("1", unit="5. 길이"), row("1")], [entry(1, 1, 4, 7)]
    code, out = run(tmp_path, rows, ranges, "--save")
    first = out.read_bytes()
    assert code == 0
    assert run(tmp_path, rows, ranges, "--save")[0] == 2 and out.read_bytes() == first
    other = tmp_path / "memo.json"
    other.write_text("x", encoding="utf-8")
    assert run(tmp_path, rows, ranges, "--save", "--out", str(other))[0] == 2 and other.read_text(encoding="utf-8") == "x"
    assert run(tmp_path, rows, ranges, "--save", "--out", str(tmp_path / "new.json"))[0] == 0


def test_out_must_not_be_input(tmp_path):
    with pytest.raises(SystemExit):
        run(tmp_path, [row("1")], [entry(1, 1, 4, 7)], "--save", "--out", str(tmp_path / "rows.json"))
