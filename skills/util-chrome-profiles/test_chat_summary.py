import urllib.error

import chat_summary as cs


def test_mask_hides_contacts():
    text = "메일 kim.t@school.kr 전화 010-1234-5678 / 02 123 4567 주민 900101-1234567 날짜 2026-12-01"
    masked = cs.mask(text)
    assert "kim.t@school.kr" not in masked and "[이메일]" in masked
    assert "010-1234-5678" not in masked and "02 123 4567" not in masked and "[전화번호]" in masked
    assert "900101-1234567" not in masked
    assert "2026-12-01" in masked   # 날짜는 그대로


def test_excerpt_keeps_recent_messages_and_limit():
    msgs = [{"who": "나", "text": f"질문 {i}"} for i in range(10)] + [{"who": "Claude", "text": "가" * 5000}]
    excerpt = cs.conversation_excerpt(msgs)
    assert len(excerpt) <= cs.MAX_CHARS
    assert excerpt.endswith("가")
    assert "질문 0" not in cs.conversation_excerpt(msgs[:10])   # 최근 MAX_MESSAGES 개만


def test_clean_title():
    assert cs.clean_title('제목: "T19 현황판 만들기."\n설명...') == "T19 현황판 만들기"
    assert cs.clean_title("") == ""


def test_suggest_title_falls_back_on_busy_model():
    calls = []

    def fake_call(model, key, prompt, timeout):
        calls.append(model)
        if model == cs.MODELS[0]:
            raise urllib.error.HTTPError("u", 503, "busy", {}, None)
        assert "010-1234-5678" not in prompt   # 가린 뒤 보냄
        return "**과제 정리 계획**"

    msgs = [{"who": "나", "text": "과제 정리해 줘, 연락처 010-1234-5678"}, {"who": "Claude", "text": "정리했습니다"}]
    assert cs.suggest_title(msgs, key="k", call=fake_call) == ("과제 정리 계획", "")
    assert calls == cs.MODELS[:2]


def test_suggest_title_reasons(monkeypatch):
    for name in cs.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)
    assert cs.suggest_title([{"who": "나", "text": "x"}], call=lambda *a: "t")[0] is None
    assert cs.suggest_title([], key="k", call=lambda *a: "t") == (None, "읽은 대화 내용이 없음")

    def bad_request(*_):
        raise urllib.error.HTTPError("u", 400, "bad", {}, None)
    assert cs.suggest_title([{"who": "나", "text": "x"}], key="k", call=bad_request) == (None, "Gemini 오류 400")


def test_api_key_order():
    assert cs.api_key({"GEMINI_API_KEY": "b", "UTIL_CHROME_PROFILES__GEMINI_API_KEY": "a"}) == "a"
    assert cs.api_key({"GEMINI_API_KEY_FROM_VAULT_NOTE": "c"}) == "c"
    assert cs.api_key({}) is None
