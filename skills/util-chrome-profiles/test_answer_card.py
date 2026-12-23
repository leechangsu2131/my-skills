import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QInputMethodEvent, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import answer_card as ac


def _make_item(**overrides):
    base = {
        "url": "https://claude.ai/chat/1",
        "hwnd": 101,
        "key": "k1",
        "name": "167",
        "group": "개발",
        "title": "옛 주소 처리",
        "reply_text": "두 가지 방법이 있습니다. 첫 번째 방식을 추천합니다.",
        "recommend_text": "추천하는 방식으로 진행해 주세요",
        "since": 100.0,
    }
    base.update(overrides)
    return base


def _press_key(widget, key, modifiers=Qt.KeyboardModifier.NoModifier, text=""):
    ev = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text)
    QApplication.sendEvent(widget, ev)


def test_recommend_sentence_only_when_present():
    assert ac.recommend_sentence("") == ""
    assert ac.recommend_sentence("두 가지 방법이 있습니다. 어느 쪽으로 할까요?") == ""
    assert ac.recommend_sentence("A안과 B안이 있습니다. A안을 추천합니다. 참고로 시간은 5분입니다.") == "A안을 추천합니다."
    # 마지막 추천 문장을 고른다
    multi = "첫째를 권장합니다. 둘째도 괜찮습니다. 셋째를 권해 드립니다."
    assert ac.recommend_sentence(multi) == "셋째를 권해 드립니다."
    # 앞 1500자 바깥의 추천 문장은 보지 않는다
    old_rec = "옛 방식을 추천합니다. " + ("가" * 1600)
    assert ac.recommend_sentence(old_rec) == ""
    # 200자를 넘으면 200자까지만 자른다
    long_rec = "이 방식을 권장합니다 " + ("나" * 250)
    res = ac.recommend_sentence(long_rec)
    assert len(res) == 200 and res.startswith("이 방식을 권장합니다")
    # '권합니다' 단독 확인
    assert ac.recommend_sentence("진행을 권합니다.") == "진행을 권합니다."


def test_no_yes_button_without_recommendation(qapp):
    card = ac.AnswerCard()
    try:
        item = _make_item(reply_text="두 가지 안이 있습니다. 어느 쪽으로 할까요?")
        card.show_item(item)
        qapp.processEvents()
        assert card.recommend_box.isHidden()
        assert not card.yes_btn.isVisible()
        # 추천이 없으면 빈 Enter 로 보내지 않는다
        sent = []
        card._on_send = lambda it, txt: sent.append((it["url"], txt))
        _press_key(card.input_edit, Qt.Key.Key_Return)
        assert sent == []
    finally:
        card.close()


def test_enter_sends_text_then_next(qapp):
    sent = []
    queue = [_make_item(url="https://claude.ai/chat/2", name="168", title="둘째 일", reply_text="어떻게 할까요?")]
    card = ac.AnswerCard(
        on_send=lambda it, txt: sent.append((it["url"], txt)),
        on_next=lambda: queue.pop(0) if queue else None,
    )
    try:
        card.show_item(_make_item())
        qapp.processEvents()
        card.input_edit.setPlainText("A안으로 해 주세요")
        _press_key(card.input_edit, Qt.Key.Key_Return)
        qapp.processEvents()
        assert sent == [("https://claude.ai/chat/1", "A안으로 해 주세요")]
        assert "168" in card.header_label.text()
        assert "둘째 일" in card.header_label.text()
        assert card.input_edit.toPlainText() == ""
        assert card.isVisible()
    finally:
        card.close()


def test_empty_enter_uses_recommendation(qapp):
    sent = []
    card = ac.AnswerCard(
        on_send=lambda it, txt: sent.append((it["url"], txt)),
        on_next=lambda: None,
    )
    try:
        card.show_item(_make_item(recommend_text="A안 추천대로 진행"))
        qapp.processEvents()
        assert card.yes_btn.isVisible()
        assert card.input_edit.toPlainText() == ""
        _press_key(card.input_edit, Qt.Key.Key_Return)
        qapp.processEvents()
        assert sent == [("https://claude.ai/chat/1", "A안 추천대로 진행")]
    finally:
        card.close()


def test_risky_yes_needs_mouse(qapp):
    sent = []
    card = ac.AnswerCard(
        on_send=lambda it, txt: sent.append((it["url"], txt)),
        on_next=lambda: None,
    )
    try:
        item = _make_item(
            reply_text="옛 파일을 삭제하고 배포하는 방식을 추천합니다.",
            recommend_text="추천하는 방식으로 진행해 주세요",
        )
        card.show_item(item)
        qapp.processEvents()
        assert ac.is_risky(item["reply_text"]) is True
        assert "#9b2c2c" in card.yes_btn.styleSheet()

        # Enter 로는 [응] 이 눌리지 않는다
        _press_key(card.input_edit, Qt.Key.Key_Return)
        _press_key(card.yes_btn, Qt.Key.Key_Return)
        _press_key(card.yes_btn, Qt.Key.Key_Space)
        assert sent == []

        # 마우스 클릭으로는 눌린다
        QTest.mouseClick(card.yes_btn, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert sent == [("https://claude.ai/chat/1", "추천하는 방식으로 진행해 주세요")]
    finally:
        card.close()


def test_refresh_keeps_typed_text(qapp):
    card = ac.AnswerCard()
    try:
        item = _make_item()
        card.show_item(item)
        qapp.processEvents()
        card.input_edit.setPlainText("쓰고 있던 답장")
        cursor = card.input_edit.textCursor()
        cursor.setPosition(3)
        card.input_edit.setTextCursor(cursor)

        # 3초 갱신으로 같은 물음이 다시 들어옴
        card.show_item(_make_item())
        qapp.processEvents()
        assert card.input_edit.toPlainText() == "쓰고 있던 답장"
        assert card.input_edit.textCursor().position() == 3
    finally:
        card.close()


def test_no_more_closes(qapp):
    sent = []
    card = ac.AnswerCard(
        on_send=lambda it, txt: sent.append((it["url"], txt)),
        on_next=lambda: None,
        empty_close_ms=1000,
    )
    try:
        card.show_item(_make_item())
        qapp.processEvents()
        card.input_edit.setPlainText("알겠어요")
        _press_key(card.input_edit, Qt.Key.Key_Return)
        qapp.processEvents()
        assert sent == [("https://claude.ai/chat/1", "알겠어요")]
        assert card.isVisible()
        assert card.empty_label.isVisible()
        assert card.empty_label.text() == "답할 것 없음"
        assert card._close_timer.isActive()
        assert card._close_timer.interval() == 1000

        # 타이머가 울리면 닫힌다 (실제 대기 대신 바로 만료 호출)
        card._on_empty_timeout()
        qapp.processEvents()
        assert not card.isVisible()
        assert not card.is_composing()
    finally:
        card.close()


def test_reply_shown_as_plain_text(qapp):
    card = ac.AnswerCard()
    try:
        html_reply = "<b>굵은글씨</b> <script>alert(1)</script> & <a href='http://x'>링크</a>"
        item = _make_item(
            name="<b>이름</b>",
            title="<img src=x>",
            reply_text=html_reply,
        )
        card.show_item(item)
        qapp.processEvents()
        assert card.reply_view.toPlainText() == html_reply
        assert card.header_label.textFormat() == Qt.TextFormat.PlainText
        assert "<b>이름</b>" in card.header_label.text()
        assert "<img src=x>" in card.header_label.text()
        assert card.recommend_label.textFormat() == Qt.TextFormat.PlainText
    finally:
        card.close()


def test_is_risky_words():
    for w in ("삭제", "지우", "지울", "배포", "결제", "구매", "공개", "초기화", "발송"):
        assert ac.is_risky(f"이 작업은 {w}합니다") is True
    assert ac.is_risky("단순 조회만 합니다") is False
    # 700자 바깥은 보지 않는다
    assert ac.is_risky("삭제합니다 " + ("가" * 700)) is False


def test_shift_enter_esc_and_ime_enter(qapp):
    sent = []
    card = ac.AnswerCard(
        on_send=lambda it, txt: sent.append((it["url"], txt)),
        on_next=lambda: None,
    )
    try:
        card.show_item(_make_item())
        qapp.processEvents()
        card.input_edit.setPlainText("첫줄")
        cursor = card.input_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        card.input_edit.setTextCursor(cursor)

        # Shift+Enter 는 줄 바꿈
        _press_key(card.input_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier, "\n")
        assert sent == []
        assert "\n" in card.input_edit.toPlainText()

        # 한글 조합 중 Enter 는 보내지 않는다
        ime_start = QInputMethodEvent("ㅎ", [])
        QApplication.sendEvent(card.input_edit, ime_start)
        _press_key(card.input_edit, Qt.Key.Key_Return)
        assert sent == []
        ime_end = QInputMethodEvent()
        ime_end.setCommitString("한")
        QApplication.sendEvent(card.input_edit, ime_end)

        # Esc 는 창을 닫는다
        _press_key(card.input_edit, Qt.Key.Key_Escape)
        qapp.processEvents()
        assert not card.isVisible()
    finally:
        card.close()


def test_is_composing_and_sidebar_position(qapp):
    class FakeSideBar(QWidget):
        def target_screen(self):
            return QApplication.primaryScreen()

    sb = FakeSideBar()
    sb.setGeometry(QRect(600, 100, 240, 500))
    sb.show()
    card = ac.AnswerCard(side_bar=sb)
    try:
        assert card.is_composing() is False
        card.show_item(_make_item())
        qapp.processEvents()
        assert card.width() == 420
        assert card.geometry().right() < sb.geometry().left()
        # 포커스가 있어도 글이 비어 있으면 거짓
        card.input_edit.clear()
        assert card.is_composing() is False
        card.input_edit.setPlainText("작성 중")
        card.input_edit.setFocus()
        qapp.processEvents()
        if card.input_edit.hasFocus():
            assert card.is_composing() is True
        card.close()
        assert card.is_composing() is False
    finally:
        card.close()
        sb.close()


def test_text_kept_when_queue_refuses(qapp):
    from answer_card import AnswerCard
    nexts = []
    card = AnswerCard(on_send=lambda item, text: False, on_next=lambda: nexts.append(1))
    try:
        card.show_item({"url": "u1", "name": "161", "reply_text": "할까요?"})
        card.input_edit.setPlainText("길게 쓴 답")
        card._handle_send_clicked()
        assert card.input_edit.toPlainText() == "길게 쓴 답" and nexts == []
    finally:
        card.close()
