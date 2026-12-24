"""ISSUE-225 답 카드의 한 일·하실 일 · ISSUE-226 앞 창 닫기 단축키."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
from answer_card import AnswerCard
from test_chrome_profiles_ui import _make_manager

# 12-24 신고 때 176 의 화면 조각(목록 내용은 ListItem 이름에만 있다)
PIECES = [
    ("text", "Claude 응답: PR #295를 독립 검토하겠습니다."), ("text", "PR #295를 독립 검토하겠습니다."),
    ("text", "결과: PR #295를 합쳤습니다."), ("text", " "), ("text", "main"), ("text", "에 들어간 것까지 확인했습니다(커밋 "),
    ("text", "fa6f02f7"), ("text", ")."), ("text", "직접 읽고 확인한 것"),
    ("item", "폴더 밖 접근: done에 경로를 넣으면 거절됩니다. show도 같습니다."), ("text", "폴더 밖 접근:"), ("text", "done"), ("text", "show"),
    ("item", "전체 시험은 main 1300개 통과."), ("text", "main"),
    ("text", "[상태] 완료 — PR #295 검토 통과, 합침"), ("text", "선생님 확인: 교사 PC에서 최신 "), ("text", "main"),
    ("text", "을 받아 다시 켠 뒤 "), ("text", "Ctrl+Alt+Q"), ("text", "가 열리는지 확인해 주세요."), ("text", "오전 6:08"),
]


def test_full_reply_keeps_list_text_and_repeated_words():
    assert cp.join_reply_pieces(PIECES).splitlines() == [
        "PR #295를 독립 검토하겠습니다.", "결과: PR #295를 합쳤습니다.", "main에 들어간 것까지 확인했습니다(커밋 fa6f02f7).",
        "직접 읽고 확인한 것", "• 폴더 밖 접근: done에 경로를 넣으면 거절됩니다. show도 같습니다.", "• 전체 시험은 main 1300개 통과.",
        "[상태] 완료 — PR #295 검토 통과, 합침", "선생님 확인: 교사 PC에서 최신 main을 받아 다시 켠 뒤 Ctrl+Alt+Q가 열리는지 확인해 주세요."]


def test_brief_says_what_was_done_and_what_to_do():
    assert cp.reply_brief(cp.join_reply_pieces(PIECES)) == (
        "PR #295를 합쳤습니다.", "교사 PC에서 최신 main을 받아 다시 켠 뒤 Ctrl+Alt+Q가 열리는지 확인해 주세요.")
    did, todo = cp.reply_brief("[상태] 하는 일: T185 / 끝낸 것: 메뉴 연결(MR !146) / 다음: 합치기\n사용자가 결정하거나 해줄 일: • MR !146을 합칠까요?")
    assert (did, todo) == ("메뉴 연결(MR !146)", "MR !146을 합칠까요?")
    assert cp.reply_brief("") == ("", "")


def test_clock_after_empty_todo_is_not_a_question():
    text = "두 노트를 이었습니다. 작업을 마쳤습니다. ④ 사용자가 결정하거나 해줄 일:"   # 184 가 끝났는데 '답할 것'에 '오후 8:40' 으로 떴다
    assert cp.is_asking_reply(text + " 오후 8:40") is False
    assert cp.reply_finish_state(text + " 오후 8:40")[0] == "finished"
    assert cp.extract_ask_sentence(text + " 오후 8:40") == ""
    assert cp.is_asking_reply("사용자가 결정하거나 해줄 일: 합칠까요? 오후 5:39") is True


def test_card_shows_brief_first_and_full_on_click(qapp):
    card = AnswerCard()
    full = cp.join_reply_pieces(PIECES)
    did, todo = cp.reply_brief(full)
    card.show_item({"name": "176", "url": "u", "reply_text": "앞머리만", "reply_full": full, "did": did, "todo": todo})
    assert todo in card.todo_label.text() and did in card.did_label.text()
    assert card.reply_view.isHidden() and not card.more_btn.isHidden()
    card.more_btn.click()
    assert not card.reply_view.isHidden() and "1300개" in card.reply_view.toPlainText()
    card.show_item({"name": "177", "url": "v", "reply_text": "짧은 답"})   # 하실 일을 못 찾으면 답을 바로
    assert not card.reply_view.isHidden() and card.todo_label.isHidden() and card.more_btn.isHidden()
    card.close()


def test_close_front_hotkey_only_closes_profile_window(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        closed, shown = [], []
        monkeypatch.setattr(mgr, "close_now", closed.append)
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: shown.append(text))
        monkeypatch.setattr(mgr, "label", lambda h: "계정1 (a@example.com)")
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 77)
        monkeypatch.setattr(cp._user32, "GetAncestor", lambda h, _f: h)
        monkeypatch.setattr(mgr, "sync_windows", lambda *_a: None)
        mgr.on_hotkey(cp.HOTKEY_IDS["close_front"])            # VS Code 같은 다른 프로그램
        mgr.windows[77] = {"key": "@etc", "folder": None}
        mgr.on_hotkey(cp.HOTKEY_IDS["close_front"])            # 기타 창
        assert closed == [] and len(shown) == 2
        mgr.windows[77] = {"key": "Profile 1", "folder": "Profile 1"}
        mgr.on_hotkey(cp.HOTKEY_IDS["close_front"])
        assert closed == [[77]] and shown[-1] == "계정1 창 닫음"
        mgr.windows.pop(77)
    finally:
        mgr.close()


def test_hotkey_ids_are_unique_and_key_is_known():
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    assert cp.parse_hotkey(cp.DEFAULT_HOTKEYS["close_front"])[1] == 0x08
