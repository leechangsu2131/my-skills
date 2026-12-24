"""ISSUE-233 세로줄 '답할 것' 한 줄 — 할 일을 맨 앞에. 문구는 12-25 새벽의 실제 답."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import ask_line
import chrome_profiles as cp
from side_bar import ask_rows


@pytest.mark.parametrize("ask,commands,line", [
    ('이미 드라이브에 저장되니 결과를 붙여 넣지 말고 "돌렸어"라고만 하시면 제가 읽겠습니다.', 0, "명령 돌리고 알려 주기"),
    ("이미 드라이브에 저장되니 결과를 붙여 넣지 말고 알려 주세요.", 1, "명령 돌리기"),
    ("시트 🎯 비중조절신호의 SK하이닉스 행 점검 기록에서 1월 11일 재점검을 3월 판단과 합칠지 정해 주세요.", 0, "정하기: 1월 11일 재점검을 3월 판단과 합칠지"),
    ("(먼저) MR !146을 합칠까요? 「합쳐」 / 「나중에」. 추천은 「합쳐」입니다.", 0, "합칠까요? MR !146"),
    ("claude-web-1427 세션에 “!64 검토 댓글 반영해줘”라고 말해 주세요.", 0, "1427에게 전하기: !64 검토 댓글 반영해줘"),
    ("휴대폰에서 「선택해제」가 눌리는지 봐 주세요.", 0, "확인: 「선택해제」가 눌리는지"),
    ("학생이 쓸 태블릿에서 한 번 찍어 봐 주세요. 카메라가 잘 열리는지, 사진이 옆으로 돌아가 보이지 않는지 알려 주세요.", 0, "학생이 쓸 태블릿에서 한 번 찍어 보기"),   # 187
    ("이 스킬이 있는 my-skills 저장소는 아직 확인하지 않았으니, 원하시면 접근할 수 있는지 먼저 보고 바꿀 문구를 보여드리겠습니다.", 0,
     "원하시면: 접근할 수 있는지 먼저 보고 바꿀 문구를 보여드리겠습니다."),   # 161
    ("[상태] 하는 일: T137 2026-12-25 하루 기록 / 끝낸 것: 일지 1·새 노트 4·TASKS·작업 일지 / 다음: 선생님 확인 3줄, 흡수 후보 2건 승인 여부 / 막힘: 없음", 0,
     "선생님 확인 3줄, 흡수 후보 2건 승인 여부"),   # 160
    ("알 수 없는 꼴의 물음인가요?", 0, "알 수 없는 꼴의 물음인가요?"),
    ("", 0, ""),
])
def test_action_comes_first(ask, commands, line):
    assert ask_line.short_ask(ask, commands) == line


TWO_TODOS = """• 손대지 않은 것:◦ ISSUE-002는 교사 결정이 먼저입니다.
교사가 정할 것은 두 가지입니다.
• #293을 합쳐도 되는지입니다(문서만 바뀝니다).
• 지난 기록의 지도서 PDF를 지울지입니다. 따로 시켜 주세요.
[상태] 하는 일: 대기 / 다음: 교사가 정한 일 / 막힘: 없음"""
T168 = """지금 사이트에 있는 것
• 첫 화면 교사 메뉴
아직 남은 일 (선생님이 확인하실 것)
• 실서버에서 비밀번호 계정 만들기 1회: 목록에 따르면 아직 0개예요.
• 새 5개 카드 설명이 맞는지 한 번 훑어봐 주세요.
막히면 화면에 나온 글을 그대로 알려 주세요."""


def test_list_under_todo_heading_is_the_todo():
    assert ask_line.line(TWO_TODOS, "") == "합칠까요? #293 외 1"
    assert ask_line.line(T168, "") == "실서버에서 비밀번호 계정 만들기 1회 외 1"
    assert cp.extract_ask_sentence(T168, 240).startswith("1) 실서버에서 비밀번호 계정 만들기 1회")


@pytest.mark.parametrize("text", ["", "한 일\n• 고쳤습니다", "해주실 일\n• 없음", "선생님이 하실 일은 없습니다.\n끝."])
def test_no_todo_list(text):
    assert ask_line.todo_items(text) == ()


def test_side_bar_row_shows_short_line_and_keeps_full_question_in_tip():
    card = {"kind": "ask", "open": True, "name": "172", "chat_url": "u", "key": "P", "ask_text": "시트에서 … 정해 주세요.", "ask_short": "정하기: 재점검"}
    rows, _ = ask_rows([{"name": "투자", "cards": [card]}])
    assert rows[0]["text"] == "? 172 정하기: 재점검" and "시트에서 … 정해 주세요." in rows[0]["tooltip"]
    card.pop("ask_short")   # 짧은 글이 없는 카드는 예전처럼
    assert "시트에서" in ask_rows([{"name": "투자", "cards": [card]}])[0][0]["text"]
