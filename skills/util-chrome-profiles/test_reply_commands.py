"""ISSUE-228 답 카드의 '돌릴 명령'과 '▶ 대신 돌리기'."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import code_run
from answer_card import AnswerCard
from test_chrome_profiles_ui import _make_manager

CODE = "git checkout task/T17-dart-deep\npython -X utf8 dart_deep.py 100220\ngit checkout main"
FULL = ('종목 노트에 업데이트 7로 넣었습니다.\n다음은 PC에서의 원문 대조입니다. 결과를 붙여 넣지 말고 "돌렸어"라고만 하시면 제가 읽겠습니다.\n'
        f"```\n{CODE}\n```\n브랜치가 이미 합쳐졌다면 main에서 git pull 뒤에 실행하시면 됩니다.")


def test_brief_and_commands_are_separate():
    did, todo = cp.reply_brief(FULL)
    assert did == "종목 노트에 업데이트 7로 넣었습니다." and "돌렸어" in todo and "git" not in todo
    assert cp.reply_commands(FULL) == [CODE]


def test_only_terminal_commands_count():
    def box(code, lang=""):
        return f"```{lang}\n{code}\n```"
    assert code_run.command_blocks(box("https://example.com/a.html")) == []
    assert code_run.command_blocks(box("def f():\n    return 1", "python")) == []
    assert code_run.command_blocks(box("182에게: 검토 부탁합니다")) == []
    assert code_run.command_blocks(box("# 받기\ngit pull", "powershell")) == ["# 받기\ngit pull"]
    assert code_run.command_blocks(box(".\\실행.bat")) == [".\\실행.bat"]
    assert cp.reply_commands(FULL + "\n선생님 확인: 없음 (PC 시험은 총괄이 돌립니다)") == []
    assert cp.reply_commands(FULL + "\n선생님 확인: 위 명령을 돌려 주세요.") == [CODE]


def test_code_box_keeps_lines_between_text():
    pieces = [("text", "이렇게 돌리세요."), ("code", f"```\n{CODE}\n```"), ("text", "끝나면 알려 주세요.")]
    assert cp.join_reply_pieces(pieces) == f"이렇게 돌리세요.\n```\n{CODE}\n```\n끝나면 알려 주세요."


@pytest.mark.parametrize("name,ok", [("코드", True), ("powershell 코드", True), ("bash code", True), ("소스 코드 보기", False), ("", False)])
def test_code_group_names(name, ok):
    assert bool(cp._CODE_GROUP_RE.match(name)) is ok


def test_card_shows_commands_and_run_hides_until_cancel(qapp):
    calls, answer = [], [False]
    card = AnswerCard(on_run=lambda it: calls.append(it["commands"]) or answer[0])
    item = {"name": "1427", "url": "u", "hwnd": 7, "reply_text": "x", "reply_full": FULL, "did": "넣었습니다.", "todo": "돌렸어", "commands": [CODE]}
    card.show_item(item)
    assert "아래 명령을 PC 에서 돌리기" in card.todo_label.text() and card.command_label.text() == CODE and not card.run_btn.isHidden()
    card.run_btn.click()
    assert calls == [[CODE]] and card.isVisible()          # 취소 → 카드가 다시 보임
    answer[0] = True
    card.run_btn.click()
    assert not card.isVisible()
    card.show_item({**item, "url": "v", "commands": []})
    assert card.command_label.isHidden() and card.run_btn.isHidden()
    card.close()


def test_run_from_card_uses_preview_path(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        ran = []
        monkeypatch.setattr(mgr, "_run_code_block", lambda hwnd, block: ran.append((hwnd, block["code"])) or True)
        monkeypatch.setattr(mgr.popup, "show_text", lambda *_a: None)
        assert mgr.run_commands_from_card({"hwnd": 77, "commands": [CODE]}) is False and ran == []   # 닫힌 창
        mgr.windows[77] = {"key": "Profile 1", "folder": "Profile 1"}
        assert mgr.run_commands_from_card({"hwnd": 77, "commands": [CODE]}) is True and ran == [(77, CODE)]
        mgr.windows.pop(77)
    finally:
        mgr.close()
