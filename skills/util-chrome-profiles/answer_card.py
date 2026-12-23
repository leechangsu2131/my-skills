"""띠 왼쪽에 뜨는 답 카드 창 (ISSUE-184).

- 띠(`SideBar`)는 포커스를 받지 않는 창이라 글칸을 띠 안에 둘 수 없다.
- 자리 잡기는 `side_bar.HotkeySheet.show_sheet` 를 본보기로 하되, 이 창은 포커스를 받는다.
- 동작은 콜백(`on_send`, `on_open`, `on_later`, `on_next`)으로만 알린다.
- 화면 스레드에서 기다림(`time.sleep`)·바깥 명령을 쓰지 않고, 글은 순수 글자로만 보인다.
"""
from __future__ import annotations

import re
from typing import Callable

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

CARD_WIDTH = 420
RECOMMEND_TAIL = 1500
RECOMMEND_MAX_LEN = 200
REPLY_TAIL = 700
EMPTY_CLOSE_MS = 1000
INPUT_HINT = "답을 적고 Enter (줄 바꿈 Shift+Enter)"
DEFAULT_RECOMMEND_TEXT = "추천하는 방식으로 진행해 주세요"

RECOMMEND_WORDS = ("추천", "권해", "권합니다", "권장")
RISKY_WORDS = ("삭제", "지우", "지울", "배포", "결제", "구매", "공개", "초기화", "발송")

_SENTENCE_SPLIT_RE = re.compile(r"(?:\r?\n+|(?<=[.!?。！？])\s+)")

_CARD_STYLE = """
QWidget#answerCard {
    background: #202833;
    color: #e6e8eb;
    border: 1px solid #5a6a80;
}
QLabel {
    color: #e6e8eb;
    border: 0;
    background: transparent;
}
QLabel#headerLabel {
    color: #9ec5ff;
    font-weight: bold;
    font-size: 12px;
}
QLabel#recommendLabel {
    color: #f0d399;
    font-size: 12px;
    background: #2b3544;
    border: 1px solid #4c5d75;
    border-radius: 4px;
    padding: 6px 8px;
}
QLabel#emptyLabel {
    color: #cfd6de;
    font-size: 14px;
    font-weight: bold;
    padding: 28px 12px;
}
QPlainTextEdit {
    background: #182029;
    color: #e6e8eb;
    border: 1px solid #49576b;
    border-radius: 4px;
    font-size: 12px;
    padding: 4px;
}
QPlainTextEdit#replyView {
    background: #1a222c;
}
QPushButton {
    background: #2d3a4b;
    color: #e6e8eb;
    border: 1px solid #4f6078;
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
}
QPushButton:hover {
    background: #38495e;
}
QPushButton#closeBtn {
    background: transparent;
    border: 0;
    color: #9aa7b8;
    padding: 0 4px;
    font-size: 14px;
}
QPushButton#closeBtn:hover {
    color: #ffffff;
}
QPushButton#sendBtn {
    background: #2f65a3;
    border-color: #4f86c6;
    color: #ffffff;
    font-weight: bold;
}
QPushButton#sendBtn:hover {
    background: #3a75b8;
}
"""

_YES_BTN_NORMAL_STYLE = (
    "QPushButton { background: #2d6a4f; border: 1px solid #52b788; "
    "color: #ffffff; font-weight: bold; border-radius: 4px; padding: 5px 10px; font-size: 12px; }"
    "QPushButton:hover { background: #367d5e; }"
)
_YES_BTN_RISKY_STYLE = (
    "QPushButton { background: #9b2c2c; border: 1px solid #e06c75; "
    "color: #ffffff; font-weight: bold; border-radius: 4px; padding: 5px 10px; font-size: 12px; }"
    "QPushButton:hover { background: #b83232; }"
)


def recommend_sentence(text: str) -> str:
    """마지막 답 끝 1500자에서 추천·권해·권합니다·권장이 든 마지막 문장(최대 200자). 없으면 ''."""
    tail = str(text or "")[-RECOMMEND_TAIL:]
    if not tail:
        return ""
    for part in reversed(_SENTENCE_SPLIT_RE.split(tail)):
        sentence = part.strip()
        if sentence and any(word in sentence for word in RECOMMEND_WORDS):
            return sentence[:RECOMMEND_MAX_LEN]
    return ""


def is_risky(text: str) -> bool:
    """마지막 답 끝 700자에 위험한 낱말이 있으면 참."""
    tail = str(text or "")[-REPLY_TAIL:]
    return any(word in tail for word in RISKY_WORDS)


def _header_text(item: dict) -> str:
    parts = [
        str(item.get("name") or "").strip(),
        str(item.get("group") or "").strip(),
        str(item.get("title") or "").strip(),
    ]
    return " · ".join(p for p in parts if p)


def _item_identity(item: dict | None) -> tuple[str, str]:
    if not isinstance(item, dict):
        return ("", "")
    url = str(item.get("url") or "").strip()
    if url:
        return ("url", url)
    key = str(item.get("key") or "").strip()
    reply = str(item.get("reply_text") or "")
    return ("key", f"{key}\n{reply}")


class _YesButton(QPushButton):
    """위험한 물음일 때는 Enter·Space 키로 안 눌리고 마우스로만 눌리는 단추."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.risky = False
        self.setAutoDefault(False)
        self.setDefault(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.risky and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            event.accept()
            return
        super().keyPressEvent(event)


class _ReplyInput(QPlainTextEdit):
    """Enter=전송, Shift+Enter=줄 바꿈, Esc=닫기, 한글 조합 중 Enter 무시."""

    enter_pressed = Signal()
    escape_pressed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ime_composing = False

    def inputMethodEvent(self, event) -> None:
        preedit = event.preeditString() if event is not None else ""
        self._ime_composing = bool(preedit)
        super().inputMethodEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            event.accept()
            self.escape_pressed.emit()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
                return
            if self._ime_composing or event.isAutoRepeat():
                event.accept()
                return
            event.accept()
            self.enter_pressed.emit()
            return
        super().keyPressEvent(event)


class AnswerCard(QWidget):
    """띠 왼쪽에 뜨는 답 카드 하나(포커스 받음, 폭 420px)."""

    def __init__(
        self,
        side_bar=None,
        on_send: Callable[[dict, str], object] | None = None,
        on_open: Callable[[dict], object] | None = None,
        on_later: Callable[[dict], object] | None = None,
        on_next: Callable[[], dict | None] | None = None,
        parent: QWidget | None = None,
        empty_close_ms: int = EMPTY_CLOSE_MS,
    ) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(parent, flags)
        self.setObjectName("answerCard")
        self.setFixedWidth(CARD_WIDTH)
        self.setStyleSheet(_CARD_STYLE)

        self.side_bar = side_bar
        self._on_send = on_send
        self._on_open = on_open
        self._on_later = on_later
        self._on_next = on_next
        self._empty_close_ms = max(0, int(empty_close_ms))

        self._item: dict | None = None
        self._recommend = ""
        self._risky = False
        self._showing_empty = False

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self._on_empty_timeout)

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # 빈 상태 안내 (다음 물음이 없을 때 1초 표시)
        self.empty_label = QLabel("답할 것 없음")
        self.empty_label.setObjectName("emptyLabel")
        self.empty_label.setTextFormat(Qt.TextFormat.PlainText)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.hide()
        root.addWidget(self.empty_label)

        # 본문 영역
        self.content_widget = QWidget()
        body = QVBoxLayout(self.content_widget)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)

        # 맨 위: 이름 · 그룹 · 대화 제목 + 닫기 단추
        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.setSpacing(6)
        self.header_label = QLabel("")
        self.header_label.setObjectName("headerLabel")
        self.header_label.setTextFormat(Qt.TextFormat.PlainText)
        self.header_label.setWordWrap(True)
        head_row.addWidget(self.header_label, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setAutoDefault(False)
        self.close_btn.setDefault(False)
        self.close_btn.setFixedWidth(22)
        self.close_btn.clicked.connect(self.close)
        head_row.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        body.addLayout(head_row)

        # 물음: 마지막 답 끝 700자 (순수 글자, 굴려 봄, 맨 아래가 보이게)
        self.reply_view = QPlainTextEdit()
        self.reply_view.setObjectName("replyView")
        self.reply_view.setReadOnly(True)
        self.reply_view.setMinimumHeight(110)
        self.reply_view.setMaximumHeight(220)
        body.addWidget(self.reply_view)

        # 추천 문장 + [응, 추천대로] (추천 문장이 없으면 칸 숨김)
        self.recommend_box = QWidget()
        rec_layout = QVBoxLayout(self.recommend_box)
        rec_layout.setContentsMargins(0, 0, 0, 0)
        rec_layout.setSpacing(6)
        self.recommend_label = QLabel("")
        self.recommend_label.setObjectName("recommendLabel")
        self.recommend_label.setTextFormat(Qt.TextFormat.PlainText)
        self.recommend_label.setWordWrap(True)
        rec_layout.addWidget(self.recommend_label)
        self.yes_btn = _YesButton("응, 추천대로")
        self.yes_btn.setObjectName("yesBtn")
        self.yes_btn.clicked.connect(self._handle_yes_clicked)
        rec_layout.addWidget(self.yes_btn)
        body.addWidget(self.recommend_box)

        # 글칸 + [보내기]
        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(6)
        self.input_edit = _ReplyInput()
        self.input_edit.enter_pressed.connect(self._handle_enter)
        self.input_edit.escape_pressed.connect(self.close)
        self.input_edit.setObjectName("inputEdit")
        self.input_edit.setPlaceholderText(INPUT_HINT)
        self.input_edit.setMinimumHeight(56)
        self.input_edit.setMaximumHeight(100)
        input_row.addWidget(self.input_edit, 1)
        self.send_btn = QPushButton("보내기")
        self.send_btn.setObjectName("sendBtn")
        self.send_btn.setAutoDefault(False)
        self.send_btn.setDefault(False)
        self.send_btn.clicked.connect(self._handle_send_clicked)
        input_row.addWidget(self.send_btn, 0, Qt.AlignmentFlag.AlignBottom)
        body.addLayout(input_row)

        # 아래 단추: [창 열기] [나중에]
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(6)
        self.open_btn = QPushButton("창 열기")
        self.open_btn.setAutoDefault(False)
        self.open_btn.setDefault(False)
        self.open_btn.clicked.connect(self._handle_open_clicked)
        action_row.addWidget(self.open_btn)
        self.later_btn = QPushButton("나중에")
        self.later_btn.setAutoDefault(False)
        self.later_btn.setDefault(False)
        self.later_btn.clicked.connect(self._handle_later_clicked)
        action_row.addWidget(self.later_btn)
        action_row.addStretch(1)
        body.addLayout(action_row)

        root.addWidget(self.content_widget)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.close()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._risky and not self.input_edit.toPlainText().strip():
                event.accept()
                return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        self._close_timer.stop()
        super().hideEvent(event)

    def _position_near_sidebar(self) -> None:
        self.adjustSize()
        self.setFixedWidth(CARD_WIDTH)
        screen = (
            self.side_bar.target_screen()
            if self.side_bar is not None and hasattr(self.side_bar, "target_screen")
            else QGuiApplication.primaryScreen()
        )
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if self.side_bar is not None and self.side_bar.isVisible():
            sb_geo = self.side_bar.geometry()
            x = sb_geo.left() - self.width() - 8
            y = sb_geo.top() + 8
        elif avail is not None:
            x = avail.right() - self.width() - 12
            y = avail.top() + 12
        else:
            return
        if avail is not None:
            x = max(avail.left() + 4, min(x, avail.right() - self.width() - 4))
            y = max(avail.top() + 4, min(y, avail.bottom() - self.height() - 4))
        self.move(x, y)

    def _scroll_reply_to_bottom(self) -> None:
        bar = self.reply_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _apply_item_view(self, item: dict, *, update_reply: bool) -> None:
        self._item = dict(item)
        header = _header_text(item)
        if self.header_label.text() != header:
            self.header_label.setText(header)
        reply = str(item.get("reply_text") or "")
        if update_reply:
            self.reply_view.setPlainText(reply[-REPLY_TAIL:])
            self._scroll_reply_to_bottom()
        rec = recommend_sentence(reply)
        risky = is_risky(reply)
        self._recommend = rec
        self._risky = risky
        self.yes_btn.risky = risky
        if rec:
            self.recommend_label.setText(rec)
            self.yes_btn.setStyleSheet(_YES_BTN_RISKY_STYLE if risky else _YES_BTN_NORMAL_STYLE)
            self.yes_btn.setToolTip(
                "위험한 말이 보여 마우스로만 누를 수 있습니다" if risky else ""
            )
            self.recommend_box.show()
        else:
            self.recommend_label.setText("")
            self.yes_btn.setStyleSheet(_YES_BTN_NORMAL_STYLE)
            self.yes_btn.setToolTip("")
            self.recommend_box.hide()

    def _display_item(self, item: dict, *, reset_input: bool) -> None:
        self._close_timer.stop()
        self._showing_empty = False
        self.empty_label.hide()
        self.content_widget.show()
        self._apply_item_view(item, update_reply=True)
        if reset_input:
            draft = str(item.get("draft") or "")
            self.input_edit.setPlainText(draft)
            if draft:
                cursor = self.input_edit.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                self.input_edit.setTextCursor(cursor)
        self._position_near_sidebar()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_edit.setFocus()

    def show_item(self, item: dict | None) -> None:
        """카드를 표시하거나 갱신한다. 같은 물음이 다시 오면 쓰던 글과 커서를 건드리지 않는다."""
        if item is None:
            self._show_empty_and_close()
            return
        if (
            self.isVisible()
            and not self._showing_empty
            and self._item is not None
            and _item_identity(self._item) == _item_identity(item)
        ):
            same_reply = str(self._item.get("reply_text") or "") == str(item.get("reply_text") or "")
            self._apply_item_view(item, update_reply=not same_reply)
            draft = str(item.get("draft") or "")
            if draft and not self.input_edit.toPlainText().strip():
                self.input_edit.setPlainText(draft)
                cursor = self.input_edit.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                self.input_edit.setTextCursor(cursor)
            return
        self._display_item(item, reset_input=True)

    def _show_empty_and_close(self) -> None:
        self._item = None
        self._recommend = ""
        self._risky = False
        self.yes_btn.risky = False
        self._showing_empty = True
        self.content_widget.hide()
        self.empty_label.show()
        self._position_near_sidebar()
        self.show()
        self.raise_()
        self._close_timer.start(self._empty_close_ms)

    def _on_empty_timeout(self) -> None:
        self._showing_empty = False
        self.close()

    def _send_and_advance(self, text: str) -> None:
        if self._item is None or not text.strip():
            return
        item = dict(self._item)
        if self._on_send is not None and self._on_send(item, text) is False:   # 줄에 못 넣음 — 쓴 글을 그대로 둔다
            self.input_edit.setPlaceholderText("보낼 수 없습니다 — [창 열기]로 직접 답해 주세요")
            return
        self.input_edit.setPlaceholderText(INPUT_HINT)
        self.input_edit.clear()
        nxt = self._on_next() if self._on_next is not None else None
        if nxt is not None:
            self._display_item(nxt, reset_input=True)
        else:
            self._show_empty_and_close()

    def _recommendation_payload(self) -> str:
        if not self._item:
            return ""
        return str(self._item.get("recommend_text") or "").strip() or DEFAULT_RECOMMEND_TEXT

    def _handle_enter(self) -> None:
        typed = self.input_edit.toPlainText().strip()
        if typed:
            self._send_and_advance(typed)
            return
        if self._recommend and not self._risky:
            self._send_and_advance(self._recommendation_payload())

    def _handle_send_clicked(self) -> None:
        typed = self.input_edit.toPlainText().strip()
        if typed:
            self._send_and_advance(typed)

    def _handle_yes_clicked(self) -> None:
        if not self._recommend:
            return
        self._send_and_advance(self._recommendation_payload())

    def _handle_open_clicked(self) -> None:
        if self._item is not None and self._on_open is not None:
            self._on_open(dict(self._item))

    def _handle_later_clicked(self) -> None:
        if self._item is None:
            return
        item = dict(self._item)
        self.input_edit.clear()
        if self._on_later is not None:
            self._on_later(item)
        nxt = self._on_next() if self._on_next is not None else None
        if nxt is not None:
            self._display_item(nxt, reset_input=True)
        else:
            self._show_empty_and_close()

    def is_composing(self) -> bool:
        """카드가 보이고 글칸에 포커스가 있고 글이 있으면 참. 닫힌 카드는 거짓."""
        if not self.isVisible() or self._showing_empty:
            return False
        return bool(self.input_edit.hasFocus() and self.input_edit.toPlainText().strip())
