"""python -m pytest -q tests/test_invest_link.py"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import invest_link as v  # noqa: E402

RULES = "### 영역별 규칙 (모두)\n| 영역 | 규칙 | 요지 |\n|---|---|---|\n| 진입 | 6 | 계획된 분할만 |\n\n## 다음\n| 남 | 1 | 2 |\n"
OPEN = ("### 투자 판단 (본인 결정)\n\n| ID | 내용 | 출처 |\n| :-- | :-- | :-- |\n| J1 | 켈리 입력 | 가 |\n"
        "| J13 | 집중할까 | 나 |\n| J7 | 기준 정하기 (해결 2026-11-25, 참조) | 다 |\n\n| 위치 | 값 | 누가 |\n|--|--|--|\n| X | y | z |\n")


@pytest.fixture
def vault(tmp_path):
    (tmp_path / v.NOTES).mkdir(parents=True)
    return tmp_path


def test_page_keeps_open_questions_only_and_links_exact_numbers(vault):
    (vault / v.NOTES / "영상.md").write_text("J13 켈리", encoding="utf-8")
    (vault / v.NOTES / "일지.md").write_text("https://docs.google.com/d/1_J1-a/J13", encoding="utf-8")
    text = v.page_text(RULES, OPEN, vault, "2026-12-24")
    assert "| J13 | 집중할까 | [[영상]] |" in text and "| J1 | 켈리 입력 |  |" in text
    assert "J7" not in text and "| X |" not in text
    assert "| 진입 | 6 | 계획된 분할만 |" in text and "| 남 |" not in text


def test_missing_table_stops_instead_of_empty_page(vault):
    with pytest.raises(SystemExit):
        v.page_text("# 다른 글\n", OPEN, vault, "2026-12-24")


def test_answers_skip_blank_and_already_moved(vault):
    (vault / v.NOTES / "영상.md").write_text(
        "## 한 편\n- 내 답:\n- 내 답(말로 해도 됨):\n### 가\n- 내 답 (2026-12-25): 비중을 줄이겠다\n"
        "### 나\n- 내 답: 벌써 옮김 (→ 투자 사고 노트 G)\n", encoding="utf-8")
    assert v.waiting_answers(vault) == [("영상", "가", "비중을 줄이겠다")]
