from pathlib import Path
import importlib.util

import pytest

MODULE=Path(__file__).with_name("nb_ask.py")
spec=importlib.util.spec_from_file_location("nb_ask",MODULE)
ask=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ask)


class FakeClient:
    def __init__(self, answer="답 끝", failure="", question="여러 줄\n물음"):
        self.answer=answer; self.failure=failure; self.sent=False; self.deleted=False; self.polls=0; self.question=question
    def js(self,script):
        if "새 대화|새 채팅" in script: return True
        if "messages:[...document.querySelectorAll" in script: return {"inputs":[{}],"messages":0}
        if "x.value ?? x.innerText" in script: return self.question
        if "if('value' in x)" in script: return True
        if "send|보내기|전송" in script and "stop=[..." not in script: return True
        if "stop=[..." in script:
            self.polls+=1
            return {"stop":False,"sendEnabled":True,"text":self.answer,"progress":False}
        if "role=alert" in script: return self.failure
        if "delete" in script.lower(): self.deleted=True
        raise AssertionError(script)


def test_new_conversation_and_complete_answer_checks_progress_and_send(monkeypatch):
    client=FakeClient()
    monkeypatch.setattr(ask.time,"sleep",lambda *_:None)
    answer=ask._send_question(client,"여러 줄\n물음")
    assert answer=="답 끝" and client.polls>=4 and not client.deleted


def test_quota_message_is_not_saved_as_an_answer(monkeypatch):
    client=FakeClient(answer="요청 한도에 도달했습니다",failure="요청 한도에 도달했습니다",question="질문")
    monkeypatch.setattr(ask.time,"sleep",lambda *_:None)
    with pytest.raises(RuntimeError,match="한도"):
        ask._send_question(client,"질문")
    assert not client.deleted


def test_existing_conversation_is_not_deleted_when_new_chat_button_is_missing():
    class Existing:
        def js(self,script):
            if "새 대화|새 채팅" in script: return False
            if ".map(x=>(x.getAttribute('aria-label')" in script: return []
            if "delete" in script.lower(): raise AssertionError("삭제는 호출되면 안 됨")
            raise AssertionError(script)
    with pytest.raises(RuntimeError,match="기존 대화는 보존"):
        ask._new_chat(Existing())
