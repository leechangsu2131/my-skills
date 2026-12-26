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


HEAD = "| " + " | ".join(v.COLUMNS) + " |\n|" + "---|" * 9 + "\n"
NOTE = {"책": "1. 무조건 **분할**로 산다\n2. 거래량이 터지면 본다\n"}
DOC = {"docs/a.md": "사전 계획된 분할만 한다. 손절은 적어 둔다"}


def test_check_passes_when_both_quotes_are_real():
    row = "| 1 | [[책]] | 무조건 분할로 산다 | 책 | docs/a.md | 사전 계획된 분할만 한다 | 일부만 |  | 계획이 빠짐 |"
    assert v.check_table(HEAD + row, NOTE, DOC) == ([], [], 1)


def test_check_catches_made_up_quotes_and_lazy_none():
    rows = ("| 1 | [[책]] | 무조건 한 번에 산다 | 책 | docs/a.md | 없는 글을 적음 | 이미 있음 |  | 같음 |\n"
            "| 2 | [[책]] | 거래량이 터지면 본다 | 책 |  |  | 없음 | 거래량 | 없음 |")
    bad, _, n = v.check_table(HEAD + rows, NOTE, DOC)
    assert n == 2 and len(bad) == 3


def test_check_warns_when_target_is_only_a_heading():
    docs = {"docs/a.md": "## 3. 리스크를 나누어 보기 위한 분류\n손절은 미리 적어 둔다\n"}
    row = "| 1 | [[책]] | 거래량이 터지면 본다 | 책 | docs/a.md | 리스크를 나누어 보기 위한 분류 | 일부만 |  | 평판이 빠짐 |"
    bad, look, _ = v.check_table(HEAD + row, NOTE, docs)
    assert not bad and "제목" in look[0]


def test_check_warns_when_one_sentence_props_up_many_rows():
    rows = "\n".join(f"| {i} | [[책]] | 거래량이 터지면 본다 | 책 | docs/a.md | 손절은 적어 둔다 | 일부만 |  | 억지 {i} |" for i in range(3))
    bad, look, _ = v.check_table(HEAD + rows, NOTE, DOC, cover="1. [[시장이 고점인지]]\n2. https://youtu.be/abcdefgh\n")
    assert not bad and len(look) == 1 and "3번" in look[0]


def test_check_points_to_hits_and_missing_lines():
    row = "| 2 | [[책]] | 거래량이 터지면 본다 | 책 |  |  | 없음 | 거래량, 급등, 손절 | 없음 |"
    bad, look, _ = v.check_table(HEAD + row, NOTE, DOC, cover=NOTE["책"])
    assert not bad and len(look) == 2 and "손절" in look[0] and "분할" in look[1]
