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


def _make_assign_context():
    return {
        "accounts": [
            {"key": "P1", "name": "182", "group": "홈페이지", "topics": ["알림장"], "titles": [], "idle_since": 100, "state": "idle", "open": True},
            {"key": "P2", "name": "175", "group": "홈페이지", "topics": [], "titles": [], "idle_since": 200, "state": "idle", "open": True},
            {"key": "P3", "name": "164", "group": "홈페이지", "topics": [], "titles": [], "idle_since": 300, "state": "idle", "open": True},
        ],
        "groups": ["홈페이지", "my-skills"],
        "chats": [],
        "last_group": "홈페이지",
        "now": 7300,
    }


def _press_key_repeat(widget, key, *, autorepeat=False):
    ev = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, "", autorepeat)
    QApplication.sendEvent(widget, ev)


def test_assign_two_enters(qapp):
    assigned = []
    ctx = _make_assign_context()
    card = ac.AnswerCard(
        on_assign=lambda plan: assigned.append(dict(plan)) or True,
        on_assign_context=lambda: ctx,
    )
    try:
        card.show_assign()
        qapp.processEvents()
        assert card._assign_timer.interval() == 300

        # 쓰는 동안 0.3초 디바운스 타이머가 작동하고, 다시 치면 다시 시작한다
        card.assign_input.setText("알림장 글꼴 키워 줘")
        assert card._assign_timer.isActive()
        card._recompute_assign_plan()
        qapp.processEvents()

        assert card.assign_who_label.text() == "182"
        # 그룹 짐작이면 노랗게 표시
        assert "#f5c26b" in card.assign_who_label.styleSheet()
        assert "#f5c26b" in card.assign_where_label.styleSheet()
        assert "끝맺음 규칙" in card.assign_msg_label.text()
        assert card.assign_msg_label.font().bold() is False

        # Enter 한 번: 확정(보낼 글 굵게), 아직 맡기지 않음
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert assigned == []
        assert card.assign_msg_label.font().bold() is True
        assert card.isVisible()

        # 두 번째 Enter: 맡기기 + 창 닫기
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert len(assigned) == 1
        assert assigned[0]["who"] == "182"
        assert assigned[0]["who_key"] == "P1"
        assert assigned[0]["mode"] == "send"
        assert not card.isVisible()
        assert card.is_composing() is False

        # 누구에게가 비어 있으면 두 번째 Enter 는 'later'(나중에) 로 적는다
        empty_ctx = {"accounts": [], "groups": ["홈페이지"], "chats": [], "last_group": "홈페이지", "now": 7300}
        card.show_assign("알림장 색 점검", context=empty_ctx)
        qapp.processEvents()
        assert card.assign_who_label.text() == "없음"
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert "나중에" in card.assign_help_label.text()
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert len(assigned) == 2
        assert assigned[1]["mode"] == "later"
        assert assigned[1]["where"] == "적어 두기"
    finally:
        card.close()


def test_assign_held_enter_counts_once(qapp):
    assigned = []
    card = ac.AnswerCard(
        on_assign=lambda plan: assigned.append(dict(plan)) or True,
        on_assign_context=_make_assign_context,
    )
    try:
        card.show_assign("알림장 글꼴 키워 줘")
        qapp.processEvents()

        # 첫 Enter: 확정
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        qapp.processEvents()
        assert card._assign_confirmed is True
        assert assigned == []

        # 꾹 누른 자동 반복 Enter 는 세지 않는다 (한 번으로만 셈)
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=True)
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=True)
        qapp.processEvents()
        assert assigned == []
        assert card.isVisible()

        # 한글 조합 중 Enter 도 세지 않는다
        ime_start = QInputMethodEvent("ㅎ", [])
        QApplication.sendEvent(card.assign_input, ime_start)
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        qapp.processEvents()
        assert assigned == []
        assert card.isVisible()

        # 조합 취소(글 변경 없음) 뒤 실제 Enter 한 번 → 그때 비로소 맡기기
        QApplication.sendEvent(card.assign_input, QInputMethodEvent())
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        qapp.processEvents()
        assert len(assigned) == 1

        # 글자가 확정 커밋되면 내용이 바뀐 것이므로 확정이 풀려 Enter 두 번이 다시 필요하다
        card.show_assign("알림장 글꼴 키워 줘")
        qapp.processEvents()
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        assert card._assign_confirmed is True
        QApplication.sendEvent(card.assign_input, QInputMethodEvent("ㅎ", []))
        ime_commit = QInputMethodEvent()
        ime_commit.setCommitString("요")
        QApplication.sendEvent(card.assign_input, ime_commit)
        qapp.processEvents()
        assert card._assign_confirmed is False
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        assert len(assigned) == 1 and card._assign_confirmed is True
        _press_key_repeat(card.assign_input, Qt.Key.Key_Return, autorepeat=False)
        assert len(assigned) == 2
    finally:
        card.close()


def test_assign_edit_after_confirm_unlocks(qapp):
    assigned = []
    card = ac.AnswerCard(
        on_assign=lambda plan: assigned.append(dict(plan)) or True,
        on_assign_context=_make_assign_context,
    )
    try:
        card.show_assign("알림장 글꼴 키워 줘")
        qapp.processEvents()

        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert card._assign_confirmed is True
        assert card.assign_msg_label.font().bold() is True

        # 확정 뒤 한 줄 글칸을 고치면 확정이 즉시 풀린다
        card.assign_input.setText("알림장 글꼴 더 키워 줘")
        qapp.processEvents()
        assert card._assign_confirmed is False
        assert card.assign_msg_label.font().bold() is False
        assert card._assign_timer.isActive()

        # 이 상태에서 Enter 는 맡기기가 아니라 다시 확정만 한다
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert assigned == []
        assert card._assign_confirmed is True

        # [고치기] 로 보낼 글을 고쳐도 확정이 풀린다
        QTest.mouseClick(card.edit_msg_btn, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        card.assign_msg_edit.setPlainText("직접 고친 보낼 글")
        qapp.processEvents()
        assert card._assign_confirmed is False
        assert card.assign_msg_label.font().bold() is False
    finally:
        card.close()


def test_assign_edited_message_kept(qapp):
    assigned = []
    card = ac.AnswerCard(
        on_assign=lambda plan: assigned.append(dict(plan)) or True,
        on_assign_context=_make_assign_context,
    )
    try:
        card.show_assign("알림장 글꼴 키워 줘")
        qapp.processEvents()

        # [고치기] 로 보낼 글 수정 후 [완료]
        QTest.mouseClick(card.edit_msg_btn, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert card.assign_msg_edit.isVisible()
        custom = "선생님이 직접 다듬은 지시문"
        card.assign_msg_edit.setPlainText(custom)
        QTest.mouseClick(card.edit_msg_btn, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert card.assign_msg_label.text() == custom

        # 글을 바꿔 다시 셈해도, 다른 계정으로 바꿔도 직접 고친 보낼 글이 유지된다
        card.assign_input.setText("홈페이지 알림장 색도 같이 바꿔 줘")
        card._recompute_assign_plan()
        _press_key(card.assign_input, Qt.Key.Key_Down)
        qapp.processEvents()
        assert card.assign_msg_label.text() == custom

        _press_key(card.assign_input, Qt.Key.Key_Return)
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert len(assigned) == 1
        assert assigned[0]["message"] == custom
    finally:
        card.close()


def test_assign_arrow_changes_account(qapp):
    assigned = []
    card = ac.AnswerCard(
        on_assign=lambda plan: assigned.append(dict(plan)) or True,
        on_assign_context=_make_assign_context,
    )
    try:
        card.show_assign("알림장 글꼴 키워 줘")
        qapp.processEvents()
        assert card.assign_who_label.text() == "182"
        assert "175" in card.assign_others_label.text()
        assert "164" in card.assign_others_label.text()

        # ↓ 로 다음 후보 계정
        _press_key(card.assign_input, Qt.Key.Key_Down)
        qapp.processEvents()
        assert card.assign_who_label.text() == "175"
        assert card._assign_plan["who_key"] == "P2"

        # 한 번 더 ↓
        _press_key(card.assign_input, Qt.Key.Key_Down)
        qapp.processEvents()
        assert card.assign_who_label.text() == "164"
        assert card._assign_plan["who_key"] == "P3"

        # ↑ 로 이전 계정
        _press_key(card.assign_input, Qt.Key.Key_Up)
        qapp.processEvents()
        assert card.assign_who_label.text() == "175"
        assert card._assign_plan["who_key"] == "P2"

        # Enter 두 번으로 바뀐 계정에 맡긴다
        _press_key(card.assign_input, Qt.Key.Key_Return)
        _press_key(card.assign_input, Qt.Key.Key_Return)
        qapp.processEvents()
        assert len(assigned) == 1
        assert assigned[0]["who"] == "175"
        assert assigned[0]["who_key"] == "P2"
    finally:
        card.close()


def test_answer_draft_survives_assign_mode(qapp):
    item = _make_item(name="167", reply_text="어느 안으로 할까요?")
    card = ac.AnswerCard(on_assign_context=_make_assign_context)
    try:
        card.show_item(item)
        qapp.processEvents()
        card.input_edit.setPlainText("쓰고 있던 답장 초안")
        card.input_edit.setFocus()
        qapp.processEvents()
        if card.input_edit.hasFocus():
            assert card.is_composing() is True

        # '이 계정에 다음 일' 단추 → 일 주기 모양 + 계정 이름 맨 앞
        assert card.next_job_btn.text() == "이 계정에 다음 일"
        QTest.mouseClick(card.next_job_btn, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert card.assign_panel.isVisible()
        assert card.answer_panel.isHidden()
        assert card.assign_input.text() == "167 "

        # 일 주기 모양에서도 is_composing() 이 동작
        card.assign_input.setFocus()
        qapp.processEvents()
        if card.assign_input.hasFocus():
            assert card.is_composing() is True
        card.assign_input.clear()
        assert card.is_composing() is False

        # 다시 답하기 모양으로 돌아와도 쓰던 답이 그대로 남는다
        card.show_item(item)
        qapp.processEvents()
        assert card.answer_panel.isVisible()
        assert card.input_edit.toPlainText() == "쓰고 있던 답장 초안"
    finally:
        card.close()
