"""update_sheet_page_ranges.py — 가짜 시트로만 확인한다(구글에 접속하지 않음)."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_sheet_page_ranges as tool  # noqa: E402

HEADERS = ["과목", "대단원", "차시", "수업내용", "계획일", "실행여부", "pdf파일", "시작페이지", "끝페이지"]
RANGES = [{"from": 1, "to": 1, "pdf파일": "%GUIDE_ROOT%\\m.pdf", "시작페이지": 4, "끝페이지": 7},
          {"from": 2, "to": 2, "pdf파일": "%GUIDE_ROOT%\\m.pdf", "시작페이지": 8, "끝페이지": 9}]


class FakeSheet:
    def __init__(self, rows, headers=HEADERS):
        self.values = [list(headers)] + [list(r) for r in rows]
        self.writes = []

    def get_all_values(self):
        return [list(r) for r in self.values]

    def batch_update(self, data, value_input_option=None):
        self.writes.append((data, value_input_option))


def sheet():
    return FakeSheet([
        ["국어", "6. 글", "1", "국어 수업", "", "", "k.pdf", "1", "2"],
        ["수학", "6. 분수", "1", "분수 알기", "2026-12-01", "TRUE", "", "", ""],
        ["수학", "6. 분수", "2", "분수 쓰기", "", "FALSE", "%GUIDE_ROOT%\\m.pdf", "8", "12"],
    ])


def run(ws, tmp_path, *extra, ranges=RANGES):
    path = tmp_path / "page_ranges.json"
    path.write_text(json.dumps(ranges, ensure_ascii=False), encoding="utf-8")
    with patch.object(tool.core, "get_sheet", return_value=(None, ws)):
        return tool.main(["--ranges", str(path), "--subject", "수학", "--unit", "6단원", *extra])


def test_preview_writes_nothing(tmp_path, capsys):
    ws = sheet()
    assert run(ws, tmp_path) == 0
    assert ws.writes == []
    assert "'12' → '9'" in capsys.readouterr().out


def test_apply_writes_only_changed_page_cells(tmp_path):
    ws = sheet()
    assert run(ws, tmp_path, "--apply") == 0
    [(data, option)] = ws.writes
    assert option == "RAW"
    assert {d["range"]: d["values"][0][0] for d in data} == {
        "G3": "%GUIDE_ROOT%\\m.pdf", "H3": 4, "I3": 7,  # 3행: 비어 있던 세 칸
        "I4": 9,                                         # 4행: 끝 쪽만 다름
    }


def test_unmatched_lesson_blocks_write_unless_partial(tmp_path):
    ws = sheet()
    assert run(ws, tmp_path, "--apply", ranges=RANGES[:1]) == 2
    assert ws.writes == []
    assert run(ws, tmp_path, "--apply", "--allow-partial", ranges=RANGES[:1]) == 0
    assert [d["range"] for d in ws.writes[0][0]] == ["G3", "H3", "I3"]


def test_same_values_write_nothing(tmp_path):
    ws = FakeSheet([["수학", "6. 분수", "1", "", "", "", "%GUIDE_ROOT%\\m.pdf", "4", "7"]])
    assert run(ws, tmp_path, "--apply", ranges=RANGES[:1]) == 0
    assert ws.writes == []


@pytest.mark.parametrize("headers", [HEADERS[:-1], HEADERS + ["끝페이지"]])
def test_missing_or_repeated_header_stops(tmp_path, headers):
    ws = FakeSheet([["수학", "6. 분수", "1"]], headers=headers)
    assert run(ws, tmp_path, "--apply") == 2
    assert ws.writes == []


def test_short_sheet_row_is_read_as_blank(tmp_path):
    ws = FakeSheet([["수학", "6. 분수", "1"]])
    assert run(ws, tmp_path, "--apply", ranges=RANGES[:1]) == 0
    assert [d["range"] for d in ws.writes[0][0]] == ["G2", "H2", "I2"]


COVERED = ["slot_date", "slot_period", "slot_order", "과목", "lesson_id", "status", "source", "memo", "", "", "lesson_id"]


def test_covered_header_sheet_writes_real_page_columns(tmp_path):
    ws = FakeSheet([["분수 알기", "수학", "6. 분수", "1", "2026. 12. 1", "FALSE", "", "", "", "", "L0001"]],
                   headers=COVERED)
    assert run(ws, tmp_path, "--apply", ranges=RANGES[:1]) == 0
    assert [d["range"] for d in ws.writes[0][0]] == ["G2", "H2", "I2"]


def test_covered_header_with_other_data_stops(tmp_path):
    ws = FakeSheet([["2026-12-01", "1", "1", "수학", "L0001", "planned", "", ""]], headers=COVERED)
    assert run(ws, tmp_path, "--apply", ranges=RANGES[:1]) == 2
    assert ws.writes == []
