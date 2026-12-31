"""export.py 순수 함수 시험 (네트워크·비밀값·실제 학생 자료 없이, 가짜 이름만 사용).

- parse_names: 이름 칸 글(JSON 배열·쉼표·공백)을 이름 목록으로
- export_to_excel: 학생별로 나눠 시트를 만드는 부분 (저장 위치는 임시 폴더로 바꿔서 시험)
"""
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import export  # noqa: E402

NAME_COL = "🧑‍🎓 이름"


# ── parse_names ────────────────────────────────────────────────

@pytest.mark.parametrize("raw", [None, "", "   "])
def test_parse_names_empty_inputs(raw):
    assert export.parse_names(raw) == []


def test_parse_names_json_array():
    assert export.parse_names('["학생A", "학생B", "학생C"]') == ["학생A", "학생B", "학생C"]


def test_parse_names_json_array_with_outer_spaces():
    assert export.parse_names('  ["학생A","학생B"]  ') == ["학생A", "학생B"]


def test_parse_names_json_array_strips_and_drops_blank_items():
    assert export.parse_names('[" 학생A ", "", "  ", "학생B"]') == ["학생A", "학생B"]


def test_parse_names_comma_separated():
    assert export.parse_names("학생A,학생B,학생C") == ["학생A", "학생B", "학생C"]


def test_parse_names_comma_and_space():
    assert export.parse_names("학생A, 학생B ,  학생C") == ["학생A", "학생B", "학생C"]


def test_parse_names_whitespace_separated():
    assert export.parse_names("학생A 학생B\t학생C\n학생D") == ["학생A", "학생B", "학생C", "학생D"]


def test_parse_names_single_name():
    assert export.parse_names("학생A") == ["학생A"]


def test_parse_names_leading_trailing_separators():
    assert export.parse_names(", 학생A, 학생B, ") == ["학생A", "학생B"]


def test_parse_names_empty_json_array():
    assert export.parse_names("[]") == []


def test_parse_names_broken_json_falls_back_to_split():
    # JSON 이 깨져도 멈추지 않고 쉼표·공백으로 나눈다(대괄호·따옴표는 남는 것이 현재 동작).
    result = export.parse_names('["학생A", "학생B"')
    assert len(result) == 2
    assert "학생A" in result[0] and "학생B" in result[1]


def test_parse_names_brackets_without_json_are_removed():
    assert export.parse_names("[학생A 학생B]") == ["학생A", "학생B"]


def test_parse_names_json_array_with_non_string_items_does_not_crash():
    result = export.parse_names('["학생A", 3]')
    assert "학생A" in result


def test_parse_names_comma_list_keeps_names_with_inner_space():
    assert export.parse_names("학생 A, 학생 B") == ["학생 A", "학생 B"]


def test_parse_names_comma_list_still_splits_space_separated_full_names():
    assert export.parse_names("학생A 학생B, 학생C") == ["학생A", "학생B", "학생C"]


def test_parse_names_comma_list_keeps_one_char_surname_together():
    assert export.parse_names("김 철수, 학생A") == ["김 철수", "학생A"]


def test_parse_names_json_array_drops_null():
    assert export.parse_names('["학생A", null]') == ["학생A"]


# ── export_to_excel ────────────────────────────────────────────

@pytest.fixture
def out_dir(tmp_path, monkeypatch):
    """data_dir() 결과를 임시 폴더로 바꿔 개인정보가 실제 폴더에 쓰이지 않게 한다."""
    monkeypatch.setattr(export, "data_dir", lambda: tmp_path)
    return tmp_path


def _open(out_dir):
    return load_workbook(out_dir / "student_records.xlsx")


def test_get_supabase_data_keeps_tls_verification_enabled(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "fake-test-key")
    monkeypatch.setenv("SUPABASE_TABLE_NAME", "fake_table")
    monkeypatch.setattr(export, "load_env", lambda: None)
    captured = {}

    class FakeResponse:
        ok = True
        def json(self):
            return [{"id": 1}]

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(export.requests, "get", fake_get)
    assert export.get_supabase_data() == [{"id": 1}]
    assert captured["url"] == "https://example.invalid/rest/v1/fake_table?select=*&order=id.asc"
    assert captured.get("verify", True) is not False


@pytest.mark.parametrize("count", [0, 1, 999, 1000, 1001, 2000])
def test_get_supabase_data_reads_all_pages_in_stable_order(monkeypatch, count):
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "fake-test-key")
    monkeypatch.setenv("SUPABASE_TABLE_NAME", "fake_table")
    monkeypatch.setattr(export, "load_env", lambda: None)
    requested = []

    class FakeResponse:
        ok = True
        def __init__(self, rows):
            self.rows = rows
        def json(self):
            return self.rows

    rows = [{"id": i} for i in range(count)]
    def fake_get(url, **kwargs):
        requested.append(kwargs["headers"]["Range"])
        start = len(requested) * 1000 - 1000
        return FakeResponse(rows[start:start + 1000])

    monkeypatch.setattr(export.requests, "get", fake_get)
    result = export.get_supabase_data()
    assert result == rows
    assert requested == [f"{start}-{start + 999}" for start in range(0, (count // 1000 + 1) * 1000, 1000)]


def test_get_supabase_data_does_not_return_partial_results_on_later_failure(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "fake-test-key")
    monkeypatch.setenv("SUPABASE_TABLE_NAME", "fake_table")
    monkeypatch.setattr(export, "load_env", lambda: None)
    calls = 0

    class FakeResponse:
        def __init__(self, ok, rows):
            self.ok, self.rows, self.status_code = ok, rows, 503
        def json(self):
            return self.rows

    def fake_get(url, **kwargs):
        nonlocal calls
        calls += 1
        return FakeResponse(calls == 1, [{"id": i} for i in range(1000)] if calls == 1 else [])

    monkeypatch.setattr(export.requests, "get", fake_get)
    with pytest.raises(RuntimeError, match="1000건만 읽혀 전체 자료로 돌려주지 않았습니다"):
        export.get_supabase_data()


def test_export_splits_multi_student_record_into_each_sheet(out_dir):
    records = [
        {"id": 1, NAME_COL: '["학생A", "학생B"]', "내용": "모둠 발표"},
        {"id": 2, NAME_COL: "학생A", "내용": "독서 기록"},
    ]
    export.export_to_excel(records)
    wb = _open(out_dir)
    assert sorted(wb.sheetnames) == ["학생A", "학생B"]
    assert wb["학생A"].max_row == 3  # 머리글 + 기록 2개
    assert wb["학생B"].max_row == 2  # 머리글 + 기록 1개


def test_export_sheet_name_column_holds_only_sheet_owner(out_dir):
    records = [{"id": 1, NAME_COL: "학생A, 학생B", "내용": "함께 한 활동"}]
    export.export_to_excel(records)
    wb = _open(out_dir)
    for student in ("학생A", "학생B"):
        ws = wb[student]
        headers = [c.value for c in ws[1]]
        col = headers.index(NAME_COL) + 1
        assert ws.cell(row=2, column=col).value == student


def test_export_does_not_modify_original_records(out_dir):
    original = {"id": 1, NAME_COL: '["학생A", "학생B"]', "내용": "활동"}
    records = [original]
    export.export_to_excel(records)
    assert original[NAME_COL] == '["학생A", "학생B"]'


def test_export_sheets_sorted_by_student_name(out_dir):
    records = [
        {"id": 1, NAME_COL: "학생C", "내용": "x"},
        {"id": 2, NAME_COL: "학생A", "내용": "y"},
        {"id": 3, NAME_COL: "학생B", "내용": "z"},
    ]
    export.export_to_excel(records)
    assert _open(out_dir).sheetnames == ["학생A", "학생B", "학생C"]


def test_export_sheet_name_replaces_slash_and_backslash(out_dir):
    records = [{"id": 1, NAME_COL: '["학생/A", "학생\\\\B"]', "내용": "x"}]
    export.export_to_excel(records)
    names = _open(out_dir).sheetnames
    assert "학생_A" in names
    assert "학생_B" in names


def test_export_sheet_name_cut_to_31_chars(out_dir):
    long_name = "가" * 40
    export.export_to_excel([{"id": 1, NAME_COL: long_name, "내용": "x"}])
    assert _open(out_dir).sheetnames == ["가" * 31]


def test_export_record_without_name_column_is_skipped(out_dir):
    records = [
        {"id": 1, "내용": "이름 칸 없음"},
        {"id": 2, NAME_COL: "학생A", "내용": "정상"},
    ]
    export.export_to_excel(records)
    assert _open(out_dir).sheetnames == ["학생A"]


def test_export_writes_into_data_dir(out_dir):
    export.export_to_excel([{"id": 1, NAME_COL: "학생A", "내용": "x"}])
    assert (out_dir / "student_records.xlsx").is_file()


def test_export_all_records_without_names_does_not_crash(out_dir):
    export.export_to_excel([{"id": 1, "내용": "이름 없음"}])
    assert not (out_dir / "student_records.xlsx").exists()
