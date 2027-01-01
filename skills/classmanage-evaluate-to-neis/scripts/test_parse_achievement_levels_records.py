import ast
import os
import subprocess
import sys
from pathlib import Path

from parse_achievement_levels import LEVELS, parse_level

ROOT = Path(__file__).resolve().parents[3]


def test_parse_level_accepts_spaced_exact_labels():
    assert parse_level(" 매우 잘함 ") == ("매우잘함", False)
    assert parse_level("노력 요함") == ("노력요함", False)


def test_parse_level_does_not_promote_substrings():
    assert parse_level("매우 잘함") == ("매우잘함", False)
    assert parse_level("정말 잘함") == ("정말 잘함", False)


def test_parse_level_removes_whitespace_before_exact_comparison():
    assert parse_level("매우   잘함 (추정)") == ("매우잘함", True)


def test_parser_values_match_both_neis_receiver_tables():
    expected = {"매우잘함": "1 ", "잘함": "2 ", "노력요함": "3 ", "미응시": "99"}
    for relative in ("skills/admin-neis-bot/neis_all_subjects.py", "skills/admin-neis-bot/neis_korean_lit_entry.py"):
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        tables = [
            ast.literal_eval(node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "LEVEL_TO_CODE" for target in node.targets)
        ]
        assert expected in tables
        assert all(parse_level(label)[0] in tables[0] for label in LEVELS)


def test_unknown_level_stops_before_creating_output_files(tmp_path):
    source = tmp_path / "levels.md"
    out = tmp_path / "records.json"
    source.write_text("## 수학\n| 학생 | 평가 [4수01-01] |\n|---|---|\n| 학생A | 잘함 아닌 단계 |\n", encoding="utf-8")
    script = Path(__file__).with_name("parse_achievement_levels.py")
    result = subprocess.run(
        [sys.executable, str(script), "--input", str(source), "--json", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert result.returncode == 2
    assert "입력 자료를 만들지 않았습니다" in result.stdout
    assert not out.exists()
