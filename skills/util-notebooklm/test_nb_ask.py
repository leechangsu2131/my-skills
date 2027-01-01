from html.parser import HTMLParser
from pathlib import Path
import importlib.util

import pytest

MODULE = Path(__file__).with_name("nb_ask.py")
spec = importlib.util.spec_from_file_location("nb_ask", MODULE)
ask = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ask)


# `button.citation-marker` and the chat classes below are copied from the live
# NotebookLM DOM observed on 2027-01-01; private answer text is represented by placeholders.
LIVE_HTML = """<div class="chat-message-pair">
  <chat-message class="individual-message"><div class="from-user-container">
    <mat-card-content class="message-content from-user-message-inner-content">
      <div class="message-text-content mat-body-medium" data-testid="chat-message-text">OWN QUESTION</div>
    </mat-card-content>
  </div></chat-message>
  <chat-message class="individual-message"><mat-card-content class="message-content to-user-message-inner-content">
    <div class="message-text-content mat-body-medium"><thinking-chain-view><div class="thinking-chain thinking-chain--collapsed"></div></thinking-chain-view>
      <div class="paragraph normal">ANSWER BODY</div>
      <button aria-haspopup="dialog" data-testid="citation-marker" panelclass="citation-tooltip-panel" class="citation-marker"><span aria-label="2: AI 에이전트·자동화 [a42693].md">2</span></button>
    </div>
  </mat-card-content></chat-message>
</div>
<textarea aria-label="쿼리 상자" class="mat-mdc-autocomplete-trigger query-box-input"></textarea>
<button aria-label="제출" disabled><span>arrow_upward</span></button>"""


class ShapeParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class FakeClient:
    def __init__(self, answer="ANSWER BODY", failure="", question="OWN QUESTION", users=None, answers=None):
        self.answer = answer
        self.failure = failure
        self.question = question
        self.users = list(users or [])
        self.answers = list(answers or [])
        self.polls = 0
        self.deleted = False

    def js(self, script):
        if "button.citation-marker" in script:
            self.polls += 1
            return {
                "question": self.question,
                "answer": self.answer,
                "generating": False,
                "citations": [
                    {"number": "2", "source_name": "AI 에이전트·자동화 [a42693].md", "quoted_text": None},
                    {"number": "2", "source_name": "AI 에이전트·자동화 [a42693].md", "quoted_text": None},
                ],
            }
        if ".from-user-container .message-text-content" in script:
            return {"users": self.users, "answers": self.answers, "stop": False, "hasInput": True}
        if "[role=alert],mat-snack-bar-container,.error-message" in script:
            return self.failure
        if "textarea.query-box-input" in script:
            if "return x &&" in script:
                return self.question
            return True
        if "arrow_upward" in script:
            return True
        if "새 대화|새 채팅" in script:
            return False
        if 'button[aria-label="노트북 구성"]' in script:
            return True
        if "[role=menuitem]" in script and "return b?" in script:
            return {"disabled": False, "ariaDisabled": None, "text": "채팅 기록 삭제"}
        if "[role=menuitem]" in script:
            self.deleted = True
            self.users = []
            self.answers = []
            return True
        if "[role=dialog]" in script:
            return []
        raise AssertionError(script)


def test_live_dom_shape_uses_observed_composer_chat_and_citation_classes():
    parser = ShapeParser()
    parser.feed(LIVE_HTML)
    classes = {value for _, attrs in parser.tags for value in attrs.get("class", "").split()}
    assert {"query-box-input", "from-user-container", "message-text-content", "chat-message-pair", "citation-marker"} <= classes
    citation = next(attrs for _, attrs in parser.tags if attrs.get("data-testid") == "citation-marker")
    assert citation["panelclass"] == "citation-tooltip-panel"
    assert any("button.citation-marker" in value for value in ask._turn_snapshot.__code__.co_consts if isinstance(value, str))


def test_existing_complete_turn_is_reused_without_sending_again(monkeypatch):
    client = FakeClient(answer="ANSWER BODY", question="OWN QUESTION")
    monkeypatch.setattr(ask.time, "sleep", lambda *_: None)
    assert ask._send_question(client, "OWN QUESTION") == "ANSWER BODY"
    assert client.polls >= 4
    assert not client.deleted


def test_only_our_saved_question_can_be_cleared_when_menu_has_no_new_chat():
    client = FakeClient(users=["OWN QUESTION"], answers=["OWN ANSWER"])
    assert ask._new_chat(client, ["OWN QUESTION"]) is None
    assert client.deleted
    assert not client.users and not client.answers


def test_unknown_existing_question_is_preserved():
    client = FakeClient(users=["SOMEONE ELSE"], answers=["answer"])
    with pytest.raises(RuntimeError, match="이번 실행의 물음이 아닌 대화"):
        ask._new_chat(client, ["OWN QUESTION"])
    assert not client.deleted


def test_disabled_delete_option_preserves_owned_conversation():
    class Disabled(FakeClient):
        def js(self, script):
            if "[role=menuitem]" in script and "return b?" in script:
                return {"disabled": True, "ariaDisabled": "true", "text": "채팅 기록 삭제"}
            return super().js(script)

    client = Disabled(users=["OWN QUESTION"], answers=["OWN ANSWER"])
    with pytest.raises(RuntimeError, match="기록 삭제를 쓸 수 없어"):
        ask._new_chat(client, ["OWN QUESTION"])
    assert not client.deleted


def test_citations_keep_source_name_and_leave_unreadable_quote_null():
    client = FakeClient()
    rows = ask._citations(client, "ANSWER BODY")
    assert rows == [{"number": "2", "source_name": "AI 에이전트·자동화 [a42693].md", "quoted_text": None}]


def test_quota_message_is_not_saved_as_an_answer(monkeypatch):
    client = FakeClient(answer="요청 한도에 도달했습니다", failure="요청 한도에 도달했습니다", question="Q")
    monkeypatch.setattr(ask.time, "sleep", lambda *_: None)
    with pytest.raises(RuntimeError, match="한도"):
        ask._wait_answer(client, "Q")


def test_question_shown_as_a_list_is_still_the_same_question():
    sent = "범위: 전체\n\n아래를 적어.\n1) 방법\n2) 까닭\n\n규칙\n- 대본에 있는 말만 써."
    shown = "범위: 전체\n\n\n아래를 적어.\n\n방법\n\n까닭\n\n규칙\n\n대본에 있는 말만 써."
    assert ask._question_key(sent) == ask._question_key(shown)
    assert ask._question_key(sent) != ask._question_key(shown.replace("까닭", "때"))


def test_page_scripts_are_valid_javascript():
    """화면에서 돌 글을 실제로 읽혀 본다. 가짜 화면으로는 깨진 줄바꿈을 못 잡았다."""
    import ast, shutil, subprocess
    if not shutil.which("node"):
        pytest.skip("node 없음")
    scripts = [n.args[0].value for n in ast.walk(ast.parse(MODULE.read_text(encoding="utf-8")))
               if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "js" and isinstance(n.args[0], ast.Constant)]
    assert scripts
    for script in scripts:
        run = subprocess.run(["node", "--check", "-"], input=script, text=True, encoding="utf-8", capture_output=True)
        assert run.returncode == 0, run.stderr
