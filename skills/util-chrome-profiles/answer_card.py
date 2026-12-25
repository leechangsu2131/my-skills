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
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import assign_line

CARD_WIDTH = 420
RECOMMEND_TAIL = 1500
RECOMMEND_MAX_LEN = 200
REPLY_TAIL = 700
COMMAND_LINES = 8
EMPTY_CLOSE_MS = 1000
INPUT_HINT = "답을 적고 Enter (줄 바꿈 Shift+Enter)"
DEFAULT_RECOMMEND_TEXT = "추천하는 방식으로 진행해 주세요"
ASSIGN_DEBOUNCE_MS = 300
ASSIGN_INPUT_HINT = "시킬 일을 적으세요 (예: 알림장 글꼴 키워 줘 / 167 … / 나중에 …)"
ASSIGN_HELP_IDLE = "Enter 확정 · ↑↓ 다른 계정 · Esc 닫기"
ASSIGN_HELP_CONFIRMED = "한 번 더 Enter 맡기기 · 글을 고치면 풀림 · Esc 닫기"
ASSIGN_HELP_LATER = "누구에게 비어 있음 — 한 번 더 Enter 나중에로 적기 · Esc 닫기"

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
QLineEdit#assignInput {
    background: #182029;
    color: #e6e8eb;
    border: 1px solid #49576b;
    border-radius: 4px;
    font-size: 12px;
    padding: 6px 8px;
}
QLabel#didLabel {
    color: #aeb8c4;
    font-size: 12px;
}
QLabel#commandLabel {
    background: #11161c;
    color: #d6e2ee;
    border: 1px solid #3a4654;
    border-radius: 4px;
    padding: 6px;
    font-family: Consolas, "D2Coding", monospace;
    font-size: 12px;
}
QLabel#checkLabel {
    color: #8fd19e;
    font-size: 13px;
}
QLabel#todoLabel {
    color: #ffd98a;
    font-size: 14px;
    font-weight: bold;
}
QLabel#assignKeyLabel {
    color: #9aa7b8;
    font-size: 12px;
}
QLabel#assignHelpLabel {
    color: #89939e;
    font-size: 11px;
}
QLabel#assignOthersLabel {
    color: #89939e;
    font-size: 11px;
}
"""

_ASSIGN_VALUE_NORMAL = "color: #e6e8eb; font-size: 12px;"
_ASSIGN_VALUE_BOLD = "color: #e6e8eb; font-size: 12px; font-weight: bold;"
_ASSIGN_VALUE_GUESS = "color: #f5c26b; font-size: 12px;"
_ASSIGN_VALUE_GUESS_BOLD = "color: #f5c26b; font-size: 12px; font-weight: bold;"
_ASSIGN_WHY_NORMAL = "color: #aeb8c4; font-size: 11px;"
_ASSIGN_WHY_GUESS = "color: #f5c26b; font-size: 11px;"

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


class _AssignInput(QLineEdit):
    """한 줄 일 주기 글칸: Enter(자동 반복·한글 조합 중 무시), ↑↓ 다른 계정, Esc 닫기."""

    enter_pressed = Signal()
    escape_pressed = Signal()
    arrow_pressed = Signal(int)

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
        if key == Qt.Key.Key_Up:
            event.accept()
            self.arrow_pressed.emit(-1)
            return
        if key == Qt.Key.Key_Down:
            event.accept()
            self.arrow_pressed.emit(1)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._ime_composing or event.isAutoRepeat():
                event.accept()
                return
            event.accept()
            self.enter_pressed.emit()
            return
        super().keyPressEvent(event)


class _AssignMsgEdit(QPlainTextEdit):
    """보낼 글 편집칸: Esc 닫기."""

    escape_pressed = Signal()
    enter_pressed = Signal()
    enter_sends = False   # 다른 그룹에 보내기: Enter 로 보냄, Shift+Enter 는 줄 바꿈(ISSUE-251)
    _ime_composing = False

    def inputMethodEvent(self, event) -> None:
        self._ime_composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.escape_pressed.emit()
            return
        if (self.enter_sends and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            event.accept()
            if not (self._ime_composing or event.isAutoRepeat()):
                self.enter_pressed.emit()
            return
        super().keyPressEvent(event)


class AnswerCard(QWidget):
    """띠 왼쪽에 뜨는 답 카드 하나(두 모양: 답하기 / 일 주기, 포커스 받음, 폭 420px)."""

    def __init__(
        self,
        side_bar=None,
        on_send: Callable[[dict, str], object] | None = None,
        on_open: Callable[[dict], object] | None = None,
        on_run: Callable[[dict], object] | None = None,
        on_trial: Callable[[dict], object] | None = None,
        on_handoff: Callable[[dict], object] | None = None,
        on_later: Callable[[dict], object] | None = None,
        on_did: Callable[[dict], object] | None = None,
        on_next: Callable[[], dict | None] | None = None,
        parent: QWidget | None = None,
        empty_close_ms: int = EMPTY_CLOSE_MS,
        on_assign: Callable[[dict], object] | None = None,
        on_assign_plan: Callable[[str], dict | None] | None = None,
        on_assign_context: Callable[[], dict] | None = None,
        on_review: Callable[[dict], object] | None = None,
        on_group_targets: Callable[[dict], list] | None = None,
        on_group_plan: Callable[[dict, str], object] | None = None,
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
        self._on_run = on_run
        self._on_trial = on_trial
        self._on_handoff = on_handoff
        self._on_review = on_review
        self._on_group_targets = on_group_targets
        self._on_group_plan = on_group_plan
        self._on_later = on_later
        self._on_did = on_did
        self._on_next = on_next
        self._on_assign = on_assign
        self._on_assign_plan = on_assign_plan
        self._on_assign_context = on_assign_context
        self._empty_close_ms = max(0, int(empty_close_ms))

        self._mode = "answer"
        self._item: dict | None = None
        self._recommend = ""
        self._risky = False
        self._showing_empty = False

        self._assign_context_override: dict | None = None
        self._assign_base_plan: dict | None = None
        self._assign_plan: dict | None = None
        self._assign_plan_text = ""
        self._assign_candidates: list[tuple[str, str]] = []
        self._assign_cand_index = 0
        self._assign_confirmed = False
        self._assign_msg_edited = False
        self._assign_custom_msg = ""
        self._assign_editing_msg = False
        self._suppress_msg_edit_signal = False
        self._assign_error_set = False

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self._on_empty_timeout)

        self._assign_timer = QTimer(self)
        self._assign_timer.setSingleShot(True)
        self._assign_timer.setInterval(ASSIGN_DEBOUNCE_MS)
        self._assign_timer.timeout.connect(self._recompute_assign_plan)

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

        # 답하기 모양 영역
        self.answer_panel = QWidget()
        ans_body = QVBoxLayout(self.answer_panel)
        ans_body.setContentsMargins(0, 0, 0, 0)
        ans_body.setSpacing(8)

        # 먼저 한 일·하실 일 두 줄, 답 전체는 눌러서 펼침(ISSUE-225)
        self.did_label = QLabel("")
        self.did_label.setObjectName("didLabel")
        self.todo_label = QLabel("")
        self.todo_label.setObjectName("todoLabel")
        self.check_label = QLabel("")   # 🤖 대신 확인 결과(ISSUE-227)
        self.check_label.setObjectName("checkLabel")
        for label in (self.did_label, self.check_label, self.todo_label):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            ans_body.addWidget(label)
        # 돌릴 명령 + 대신 돌리기(ISSUE-228)
        self.command_label = QLabel("")
        self.command_label.setObjectName("commandLabel")
        self.command_label.setTextFormat(Qt.TextFormat.PlainText)
        self.command_label.setWordWrap(True)
        self.command_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ans_body.addWidget(self.command_label)
        self.run_btn = QPushButton("▶ 대신 돌리기")
        self.run_btn.setAutoDefault(False)
        self.run_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.run_btn.setToolTip("명령을 한 번 더 보여 주고, 확인하면 이 PC 에서 반중력이 돌립니다. 끝나면 결과를 이 대화에 보낼 수 있습니다.")
        self.run_btn.clicked.connect(self._handle_run_clicked)
        ans_body.addWidget(self.run_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.trial_btn = QPushButton("")   # 작업자가 못 해 본 시험을 반중력이 대신(ISSUE-241)
        self.trial_btn.setAutoDefault(False)
        self.trial_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.trial_btn.setToolTip("이 할 일을 이 PC 의 반중력이 대신 해 봅니다(Ctrl+Alt+M). 홈페이지는 시험용 학생 계정만 쓰고, 지우기·합치기는 안 합니다.")
        self.trial_btn.clicked.connect(self._handle_trial_clicked)
        ans_body.addWidget(self.trial_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.handoff_btn = QPushButton("")   # 웹 작업자가 자기 자리에서 못 하는 일을 이 PC 의 코덱스가 이어받기(ISSUE-242)
        self.handoff_btn.setAutoDefault(False)
        self.handoff_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.handoff_btn.setToolTip("작업자가 적어 준 글로 이 PC 의 코덱스가 따로 뗀 폴더에서 이어받습니다. 저장은 총괄이 검토한 뒤에 합니다.")
        self.handoff_btn.clicked.connect(self._handle_handoff_clicked)
        ans_body.addWidget(self.handoff_btn, 0, Qt.AlignmentFlag.AlignLeft)
        pass_row = QHBoxLayout()   # 다른 계정에 넘기기(ISSUE-251)
        pass_row.setContentsMargins(0, 0, 0, 0)
        pass_row.setSpacing(6)
        self.review_btn = QPushButton("")
        self.review_btn.setAutoDefault(False)
        self.review_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.review_btn.clicked.connect(self._handle_review_clicked)
        self.review_btn.hide()
        pass_row.addWidget(self.review_btn)
        self.group_btn = QPushButton("↗ 다른 그룹에")
        self.group_btn.setAutoDefault(False)
        self.group_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.group_btn.setToolTip("다른 그룹의 노는 계정에 이 답의 한 일·하실 일을 넘깁니다. 글을 고치고 Enter 로 보냅니다.")
        self.group_btn.clicked.connect(self._handle_group_clicked)
        self.group_btn.hide()
        pass_row.addWidget(self.group_btn)
        pass_row.addStretch(1)
        ans_body.addLayout(pass_row)

        self.more_btn = QPushButton("답 전체 보기 ▾")
        self.more_btn.setAutoDefault(False)
        self.more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # 누른 뒤에도 바로 답을 칠 수 있게
        self.more_btn.clicked.connect(lambda: self._show_full(self.reply_view.isHidden()))
        ans_body.addWidget(self.more_btn, 0, Qt.AlignmentFlag.AlignLeft)

        # 답 전체 (순수 글자, 굴려 봄)
        self.reply_view = QPlainTextEdit()
        self.reply_view.setObjectName("replyView")
        self.reply_view.setReadOnly(True)
        self.reply_view.setMinimumHeight(110)
        self.reply_view.setMaximumHeight(220)
        ans_body.addWidget(self.reply_view)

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
        ans_body.addWidget(self.recommend_box)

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
        ans_body.addLayout(input_row)

        # 아래 단추: [창 열기] [나중에] [했음] [이 계정에 다음 일]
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
        self.did_btn = QPushButton("했음")
        self.did_btn.setToolTip("이 할 일을 세로줄에서 뺍니다. 아무에게도 보내지 않고, 새 답이 오면 다시 보입니다.")
        self.did_btn.setAutoDefault(False)
        self.did_btn.setDefault(False)
        self.did_btn.clicked.connect(self._handle_did_clicked)
        action_row.addWidget(self.did_btn)
        self.next_job_btn = QPushButton("이 계정에 다음 일")
        self.next_job_btn.setObjectName("nextJobBtn")
        self.next_job_btn.setAutoDefault(False)
        self.next_job_btn.setDefault(False)
        self.next_job_btn.clicked.connect(self._handle_next_job_clicked)
        action_row.addWidget(self.next_job_btn)
        action_row.addStretch(1)
        ans_body.addLayout(action_row)
        body.addWidget(self.answer_panel)

        # 일 주기 모양 영역 (ISSUE-185)
        self.assign_panel = QWidget()
        asg_body = QVBoxLayout(self.assign_panel)
        asg_body.setContentsMargins(0, 0, 0, 0)
        asg_body.setSpacing(6)

        self.assign_input = _AssignInput()
        self.assign_input.setObjectName("assignInput")
        self.assign_input.setPlaceholderText(ASSIGN_INPUT_HINT)
        self.assign_input.textChanged.connect(self._on_assign_text_changed)
        self.assign_input.enter_pressed.connect(self._handle_assign_enter)
        self.assign_input.escape_pressed.connect(self.close)
        self.assign_input.arrow_pressed.connect(self._cycle_assign_account)
        asg_body.addWidget(self.assign_input)

        # 누구에게
        who_row = QHBoxLayout()
        who_row.setContentsMargins(0, 0, 0, 0)
        who_row.setSpacing(6)
        who_key_lbl = QLabel("누구에게")
        who_key_lbl.setObjectName("assignKeyLabel")
        who_key_lbl.setFixedWidth(56)
        who_row.addWidget(who_key_lbl, 0, Qt.AlignmentFlag.AlignTop)
        who_right = QVBoxLayout()
        who_right.setContentsMargins(0, 0, 0, 0)
        who_right.setSpacing(2)
        who_top = QHBoxLayout()
        who_top.setContentsMargins(0, 0, 0, 0)
        who_top.setSpacing(6)
        self.assign_who_label = QLabel("")
        self.assign_who_label.setObjectName("assignWhoLabel")
        self.assign_who_label.setTextFormat(Qt.TextFormat.PlainText)
        who_top.addWidget(self.assign_who_label, 0)
        self.assign_why_label = QLabel("")
        self.assign_why_label.setObjectName("assignWhyLabel")
        self.assign_why_label.setTextFormat(Qt.TextFormat.PlainText)
        self.assign_why_label.setWordWrap(True)
        who_top.addWidget(self.assign_why_label, 1)
        who_right.addLayout(who_top)
        self.assign_others_label = QLabel("")
        self.assign_others_label.setObjectName("assignOthersLabel")
        self.assign_others_label.setTextFormat(Qt.TextFormat.PlainText)
        self.assign_others_label.hide()
        who_right.addWidget(self.assign_others_label)
        who_row.addLayout(who_right, 1)
        asg_body.addLayout(who_row)

        # 어디에
        where_row = QHBoxLayout()
        where_row.setContentsMargins(0, 0, 0, 0)
        where_row.setSpacing(6)
        where_key_lbl = QLabel("어디에")
        where_key_lbl.setObjectName("assignKeyLabel")
        where_key_lbl.setFixedWidth(56)
        where_row.addWidget(where_key_lbl, 0, Qt.AlignmentFlag.AlignTop)
        self.assign_where_label = QLabel("")
        self.assign_where_label.setObjectName("assignWhereLabel")
        self.assign_where_label.setTextFormat(Qt.TextFormat.PlainText)
        self.assign_where_label.setWordWrap(True)
        where_row.addWidget(self.assign_where_label, 1)
        asg_body.addLayout(where_row)

        # 보낼 글 + [고치기]
        msg_row = QHBoxLayout()
        msg_row.setContentsMargins(0, 0, 0, 0)
        msg_row.setSpacing(6)
        msg_key_lbl = QLabel("보낼 글")
        msg_key_lbl.setObjectName("assignKeyLabel")
        msg_key_lbl.setFixedWidth(56)
        msg_row.addWidget(msg_key_lbl, 0, Qt.AlignmentFlag.AlignTop)
        msg_mid = QVBoxLayout()
        msg_mid.setContentsMargins(0, 0, 0, 0)
        msg_mid.setSpacing(4)
        self.assign_msg_label = QLabel("")
        self.assign_msg_label.setObjectName("assignMsgLabel")
        self.assign_msg_label.setTextFormat(Qt.TextFormat.PlainText)
        self.assign_msg_label.setWordWrap(True)
        self.assign_msg_label.setStyleSheet(_ASSIGN_VALUE_NORMAL)
        msg_mid.addWidget(self.assign_msg_label)
        self.assign_msg_edit = _AssignMsgEdit()
        self.assign_msg_edit.setObjectName("assignMsgEdit")
        self.assign_msg_edit.setMinimumHeight(54)
        self.assign_msg_edit.setMaximumHeight(110)
        self.assign_msg_edit.textChanged.connect(self._on_assign_msg_edited)
        self.assign_msg_edit.escape_pressed.connect(self.close)
        self.assign_msg_edit.enter_pressed.connect(self._handle_assign_enter)
        self.assign_msg_edit.hide()
        msg_mid.addWidget(self.assign_msg_edit)
        msg_row.addLayout(msg_mid, 1)
        self.edit_msg_btn = QPushButton("고치기")
        self.edit_msg_btn.setObjectName("editMsgBtn")
        self.edit_msg_btn.setAutoDefault(False)
        self.edit_msg_btn.setDefault(False)
        self.edit_msg_btn.clicked.connect(self._toggle_assign_msg_edit)
        msg_row.addWidget(self.edit_msg_btn, 0, Qt.AlignmentFlag.AlignTop)
        asg_body.addLayout(msg_row)

        # 도움말 한 줄
        self.assign_help_label = QLabel(ASSIGN_HELP_IDLE)
        self.assign_help_label.setObjectName("assignHelpLabel")
        self.assign_help_label.setTextFormat(Qt.TextFormat.PlainText)
        asg_body.addWidget(self.assign_help_label)

        self.assign_panel.hide()
        body.addWidget(self.assign_panel)

        root.addWidget(self.content_widget)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.close()
            return
        if self._mode == "answer" and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._risky and not self.input_edit.toPlainText().strip():
                event.accept()
                return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        self._close_timer.stop()
        self._assign_timer.stop()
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

    def _show_full(self, on: bool) -> None:
        self.reply_view.setVisible(on)
        self.more_btn.setText("답 접기 ▴" if on else "답 전체 보기 ▾")
        if on:
            self._scroll_reply_to_bottom()
        if self.isVisible():
            self._position_near_sidebar()

    def _scroll_reply_to_bottom(self) -> None:
        bar = self.reply_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _apply_item_view(self, item: dict, *, update_reply: bool) -> None:
        self._item = dict(item)
        header = _header_text(item)
        if self.header_label.text() != header:
            self.header_label.setText(header)
        full = str(item.get("reply_full") or "")
        reply = full or str(item.get("reply_text") or "")
        did, todo = str(item.get("did") or "").strip(), str(item.get("todo") or "").strip()
        commands = "\n\n".join(str(x).strip() for x in item.get("commands") or [])
        if commands:
            todo = "아래 명령을 PC 에서 돌리기" + (f"\n{todo}" if todo else "")
        lines = commands.splitlines()
        self.command_label.setText("\n".join(lines[:COMMAND_LINES]) + (f"\n… 외 {len(lines) - COMMAND_LINES}줄" if len(lines) > COMMAND_LINES else ""))
        self.command_label.setVisible(bool(commands))
        self.run_btn.setVisible(bool(commands and self._on_run is not None and item.get("hwnd")))
        self.set_trial(item.get("trial"))
        self.set_handoff(item.get("handoff"))
        self.set_review(item.get("review"))
        self.group_btn.setVisible(bool(item.get("group_send") and self._on_group_plan is not None))
        self.did_label.setText(f"한 일  {did}")
        check = str(item.get("check") or "").strip()
        self.did_label.setVisible(bool(did and (todo or check)))
        self.check_label.setText(check if todo or not check.startswith("🤖 대신 확인함") else f"{check}\n하실 일 없음")
        self.check_label.setVisible(bool(check))
        self.todo_label.setText(f"하실 일  {todo}")
        self.todo_label.setVisible(bool(todo))
        self.more_btn.setVisible(bool(todo or check))
        if update_reply:
            self.reply_view.setPlainText(full or reply[-REPLY_TAIL:])
            self._show_full(not (todo or check))   # 하실 일을 못 찾으면 예전처럼 답을 바로 보인다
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

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        is_assign = (mode == "assign")
        self.answer_panel.setVisible(not is_assign)
        self.assign_panel.setVisible(is_assign)
        if is_assign:
            self.header_label.setText("시킬 일")
        else:
            self._assign_timer.stop()
            self.header_label.setText(_header_text(self._item) if self._item else "")

    def _display_item(self, item: dict, *, reset_input: bool) -> None:
        self._close_timer.stop()
        self._showing_empty = False
        self.empty_label.hide()
        self.content_widget.show()
        self._set_mode("answer")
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
        same_item = self._item is not None and _item_identity(self._item) == _item_identity(item)
        if self._mode == "assign" and same_item:
            # 일 주기 모양에서 같은 답 물음으로 돌아오면 쓰던 답을 그대로 유지
            self._display_item(item, reset_input=False)
            return
        if (
            self.isVisible()
            and not self._showing_empty
            and self._mode == "answer"
            and same_item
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

    def set_trial(self, trial: dict | None) -> None:
        """시험 맡기기 단추만 바꾼다 — 쓰던 답은 그대로."""
        self._set_side_button("trial", self.trial_btn, trial, self._on_trial)

    def press_trial(self) -> bool:
        """단축키 Ctrl+Alt+M — 떠 있는 카드에 맡기기 단추가 있으면 누른다(ISSUE-247)."""
        if not self.isVisible() or self._mode != "answer" or self.trial_btn.isHidden():
            return False
        if self.trial_btn.isEnabled():
            self.trial_btn.click()
        return True

    def set_handoff(self, handoff: dict | None) -> None:
        self._set_side_button("handoff", self.handoff_btn, handoff, self._on_handoff)

    def _set_side_button(self, name: str, btn: QPushButton, look: dict | None, on_click) -> None:
        if self._item is not None:
            self._item[name] = look
        show = bool(look and on_click is not None and (self._item or {}).get("hwnd"))
        btn.setVisible(show)
        if show:
            btn.setText(str(look.get("text") or ""))
            btn.setEnabled(bool(look.get("enabled")))

    def set_review(self, review: dict | None) -> None:
        self._set_side_button("review", self.review_btn, review, self._on_review)
        self.review_btn.setToolTip(str((review or {}).get("tip") or ""))

    def press_review(self) -> bool:
        """단축키 Ctrl+Alt+K — 떠 있는 카드에 검토 단추가 있으면 누른다. 흐려도 불러 까닭을 알린다(ISSUE-251)."""
        if not self.isVisible() or self._mode != "answer" or self.review_btn.isHidden():
            return False
        self._handle_review_clicked()
        return True

    def _handle_review_clicked(self) -> None:
        self._side_clicked(self._on_review, self.set_review)

    def group_menu(self) -> QMenu:
        """다른 그룹 목록 — 노는 계정이 없는 그룹은 흐리게."""
        menu = QMenu(self)
        item = dict(self._item or {})
        rows = self._on_group_targets(item) if self._on_group_targets is not None else []
        for group, who in rows:
            act = menu.addAction(f"{group} → {who}" if who else f"{group} (노는 계정 없음)")
            act.setEnabled(bool(who))
            act.triggered.connect(lambda _=False, g=group: self.show_handover(item, g))
        return menu

    def _handle_group_clicked(self) -> None:
        self._close_timer.stop()
        self.group_menu().exec(self.group_btn.mapToGlobal(self.group_btn.rect().bottomLeft()))

    def show_handover(self, item: dict, group: str) -> None:
        """일 주기 모양을 받을 계정·글이 채워진 채 연다. 저절로 보내지 않는다(ISSUE-251)."""
        plan = self._on_group_plan(item, group) if self._on_group_plan is not None else None
        if not plan:
            return
        self.show_assign()
        self.assign_input.hide()
        self._assign_base_plan = dict(plan)
        self._assign_msg_edited = True
        self._assign_custom_msg = str(plan.get("message") or "")
        self._apply_candidate_to_plan()
        self.assign_msg_edit.enter_sends = True
        self.assign_msg_edit.setMaximumHeight(220)
        self.assign_msg_edit.setMinimumHeight(140)
        self._toggle_assign_msg_edit()
        self.edit_msg_btn.hide()
        self._render_assign_plan()
        self._position_near_sidebar()

    def _handle_trial_clicked(self) -> None:
        self._side_clicked(self._on_trial, self.set_trial)

    def _handle_handoff_clicked(self) -> None:
        self._side_clicked(self._on_handoff, self.set_handoff)

    def _side_clicked(self, on_click, show_look) -> None:
        """확인·결과 창을 가리지 않게 카드를 내렸다가 다시 보인다."""
        if self._item is None or on_click is None:
            return
        item = self._item
        self.hide()
        look = on_click(dict(item))
        if self._item is item:
            show_look(look)
            self.show()

    def _handle_run_clicked(self) -> None:
        """확인 창을 가리지 않게 카드를 내리고, 취소하면 다시 보인다."""
        if self._item is None or self._on_run is None:
            return
        self.hide()
        if not self._on_run(dict(self._item)):
            self.show()

    def _handle_later_clicked(self) -> None:
        self._put_off(self._on_later)

    def _handle_did_clicked(self) -> None:
        self._put_off(self._on_did)

    def _put_off(self, tell) -> None:
        if self._item is None:
            return
        item = dict(self._item)
        self.input_edit.clear()
        if tell is not None:
            tell(item)
        nxt = self._on_next() if self._on_next is not None else None
        if nxt is not None:
            self._display_item(nxt, reset_input=True)
        else:
            self._show_empty_and_close()

    def _handle_next_job_clicked(self) -> None:
        name = str((self._item or {}).get("name") or "").strip()
        prefill = f"{name} " if name else ""
        self.show_assign(prefill=prefill)

    # ───── 일 주기 모양 (ISSUE-185) ─────

    def _reset_assign_state(self) -> None:
        self._assign_timer.stop()
        self._assign_base_plan = None
        self._assign_plan = None
        self._assign_plan_text = ""
        self._assign_candidates = []
        self._assign_cand_index = 0
        self._assign_confirmed = False
        self._assign_msg_edited = False
        self._assign_custom_msg = ""
        self._assign_editing_msg = False
        self.assign_input.show()
        self.edit_msg_btn.show()
        self.assign_msg_edit.enter_sends = False
        self.assign_msg_edit.setMinimumHeight(54)
        self.assign_msg_edit.setMaximumHeight(110)
        self._suppress_msg_edit_signal = True
        try:
            self.assign_msg_edit.clear()
        finally:
            self._suppress_msg_edit_signal = False
        self.assign_msg_edit.hide()
        self.assign_msg_label.show()
        self.edit_msg_btn.setText("고치기")

    def show_assign(self, prefill: str = "", *, context: dict | None = None) -> None:
        """일 주기 모양으로 카드를 연다. 쓰던 답(`input_edit`)은 지우지 않는다."""
        self._close_timer.stop()
        self._showing_empty = False
        self.empty_label.hide()
        self.content_widget.show()
        self._assign_context_override = context
        self._reset_assign_state()
        self._set_mode("assign")
        self.assign_input.blockSignals(True)
        try:
            self.assign_input.setText(str(prefill or ""))
            self.assign_input.setCursorPosition(len(self.assign_input.text()))
        finally:
            self.assign_input.blockSignals(False)
        self._recompute_assign_plan()
        self._position_near_sidebar()
        self.show()
        self.raise_()
        self.activateWindow()
        self.assign_input.setFocus()

    def _compute_plan_for_text(self, text: str) -> dict | None:
        if not text or not text.strip():
            return None
        if self._on_assign_plan is not None:
            return self._on_assign_plan(text)
        if self._assign_context_override is not None:
            ctx = self._assign_context_override
        elif self._on_assign_context is not None:
            ctx = self._on_assign_context()
        else:
            ctx = {}
        return assign_line.plan(text, ctx)

    def _build_candidates(self, base: dict | None) -> list[tuple[str, str]]:
        if not isinstance(base, dict) or base.get("mode") == "chain":
            return []
        cands: list[tuple[str, str]] = []
        who = str(base.get("who") or "").strip()
        who_key = str(base.get("who_key") or "").strip()
        if who or who_key:
            cands.append((who, who_key))
        others = list(base.get("others") or [])
        others_keys = list(base.get("others_keys") or [])
        for i, label in enumerate(others):
            lab = str(label or "").strip()
            key = str(others_keys[i] or "").strip() if i < len(others_keys) else ""
            if lab and (lab, key) not in cands:
                cands.append((lab, key))
        return cands

    def set_assign_error(self, why: str) -> None:
        """보내기 거절 시 글을 지우지 않고 까닭을 도움말 줄에 띄운다(ISSUE-186)."""
        text = str(why or "").strip()
        self._assign_error_set = bool(text)
        self.assign_help_label.setText(text or "맡길 수 없습니다 — 내용을 확인해 주세요")

    def _apply_candidate_to_plan(self) -> None:
        base = self._assign_base_plan
        if not isinstance(base, dict):
            self._assign_plan = None
            return
        plan = dict(base)
        if self._assign_candidates and 0 < self._assign_cand_index < len(self._assign_candidates):
            who, who_key = self._assign_candidates[self._assign_cand_index]
            plan["who"] = who
            plan["who_key"] = who_key
            plan["where"] = "적어 두기" if plan.get("mode") == "later" else "새 대화"
            if plan.get("mode") == "line_up":
                plan["mode"] = "send"
                plan["queue_no"] = 0
            plan["chat_url"] = ""
            plan["why"] = "직접 바꿈"
            plan["guess"] = False
        elif plan.get("mode") == "send" and "일하는 중" in str(plan.get("why") or ""):
            plan["mode"] = "line_up"
        if self._assign_msg_edited:
            plan["message"] = self._assign_custom_msg
        self._assign_plan = plan

    def _set_assign_confirmed(self, confirmed: bool) -> None:
        self._assign_confirmed = bool(confirmed)
        self._render_assign_plan()

    def _on_assign_text_changed(self, _text: str) -> None:
        self._assign_cand_index = 0
        self._assign_error_set = False
        if self._assign_confirmed:
            self._assign_confirmed = False
            self._render_assign_plan()
        self._assign_timer.start()

    def _on_assign_msg_edited(self) -> None:
        if self._suppress_msg_edit_signal:
            return
        self._assign_msg_edited = True
        self._assign_custom_msg = self.assign_msg_edit.toPlainText()
        if self._assign_plan is not None:
            self._assign_plan["message"] = self._assign_custom_msg
        if self._assign_confirmed:
            self._assign_confirmed = False
        self._render_assign_plan()

    def _toggle_assign_msg_edit(self) -> None:
        if self._assign_editing_msg:
            self._assign_editing_msg = False
            self.assign_msg_edit.hide()
            self.assign_msg_label.show()
            self.edit_msg_btn.setText("고치기")
            self._render_assign_plan()
            self.assign_input.setFocus()
            return
        self._assign_editing_msg = True
        current_msg = self._assign_custom_msg if self._assign_msg_edited else str((self._assign_plan or {}).get("message") or "")
        self._suppress_msg_edit_signal = True
        try:
            self.assign_msg_edit.setPlainText(current_msg)
            cursor = self.assign_msg_edit.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.assign_msg_edit.setTextCursor(cursor)
        finally:
            self._suppress_msg_edit_signal = False
        self.assign_msg_label.hide()
        self.assign_msg_edit.show()
        self.edit_msg_btn.setText("완료")
        self.assign_msg_edit.setFocus()

    def _recompute_assign_plan(self) -> None:
        self._assign_timer.stop()
        text = self.assign_input.text()
        self._assign_plan_text = text
        base = self._compute_plan_for_text(text)
        self._assign_base_plan = dict(base) if isinstance(base, dict) else None
        self._assign_candidates = self._build_candidates(self._assign_base_plan)
        if self._assign_cand_index >= len(self._assign_candidates):
            self._assign_cand_index = 0
        self._apply_candidate_to_plan()
        self._render_assign_plan()

    def _cycle_assign_account(self, step: int) -> None:
        if self._assign_timer.isActive() or self._assign_plan_text != self.assign_input.text():
            self._recompute_assign_plan()
        if isinstance(self._assign_plan, dict) and self._assign_plan.get("mode") == "chain":
            return
        if len(self._assign_candidates) < 2:
            return
        self._assign_cand_index = (self._assign_cand_index + int(step)) % len(self._assign_candidates)
        self._assign_confirmed = False
        self._apply_candidate_to_plan()
        self._render_assign_plan()

    def _render_assign_plan(self) -> None:
        plan = self._assign_plan
        if not plan:
            self.assign_who_label.setText("")
            self.assign_who_label.setStyleSheet(_ASSIGN_VALUE_NORMAL)
            self.assign_why_label.setText("")
            self.assign_why_label.setStyleSheet(_ASSIGN_WHY_NORMAL)
            self.assign_others_label.hide()
            self.assign_where_label.setText("")
            self.assign_where_label.setStyleSheet(_ASSIGN_VALUE_NORMAL)
            if self._assign_msg_edited:
                self.assign_msg_label.setText(self._assign_custom_msg)
            else:
                self.assign_msg_label.setText("")
            self.assign_msg_label.setStyleSheet(_ASSIGN_VALUE_NORMAL)
            self.assign_help_label.setText(ASSIGN_HELP_IDLE)
            return

        who = str(plan.get("who") or "").strip()
        why = str(plan.get("why") or "").strip()
        guess = bool(plan.get("guess"))
        group = str(plan.get("group") or "").strip()
        where = str(plan.get("where") or "").strip()
        mode = str(plan.get("mode") or "send").strip()

        self.assign_who_label.setText(who or "없음")
        self.assign_who_label.setStyleSheet(_ASSIGN_VALUE_GUESS if (guess or not who) else _ASSIGN_VALUE_NORMAL)
        self.assign_why_label.setText(f"({why})" if why else "")
        self.assign_why_label.setStyleSheet(_ASSIGN_WHY_GUESS if (guess or not who) else _ASSIGN_WHY_NORMAL)

        other_labels = [
            lab for i, (lab, _k) in enumerate(self._assign_candidates)
            if i != self._assign_cand_index and lab
        ]
        if other_labels:
            self.assign_others_label.setText(f"다른 계정: {' · '.join(other_labels)}   ↑↓")
            self.assign_others_label.show()
        else:
            self.assign_others_label.setText("")
            self.assign_others_label.hide()

        if mode == "chain":
            after_name = str(plan.get("after_name") or plan.get("after_key") or "앞 계정").strip()
            target = who or "쉬는 계정"
            where_text = f"⏳ {after_name} 끝나면 → {target}"
            if group:
                where_text = f"{group}, {where_text}"
        elif mode == "line_up":
            qno = int(plan.get("queue_no") or 1)
            where_text = f"{who or '계정'} 다음 차례로 ({qno}번째)"
            if group:
                where_text = f"{group}, {where_text}"
        else:
            where_parts = [p for p in (group, where) if p]
            where_text = ", ".join(where_parts)
            if mode == "together" and where_text:
                where_text += " (보내지 않음)"
        self.assign_where_label.setText(where_text or "적어 두기")
        self.assign_where_label.setStyleSheet(_ASSIGN_VALUE_GUESS if guess else _ASSIGN_VALUE_NORMAL)

        raw_msg = self._assign_custom_msg if self._assign_msg_edited else str(plan.get("message") or "")
        display_msg = raw_msg if (mode in ("later", "chain") or self._assign_msg_edited) else f"{raw_msg} (+ 끝맺음 규칙)"
        self.assign_msg_label.setText(display_msg)
        msg_font = self.assign_msg_label.font()
        msg_font.setBold(self._assign_confirmed)
        self.assign_msg_label.setFont(msg_font)
        self.assign_msg_label.setStyleSheet(_ASSIGN_VALUE_BOLD if self._assign_confirmed else _ASSIGN_VALUE_NORMAL)

        if self._assign_editing_msg:
            edit_font = self.assign_msg_edit.font()
            edit_font.setBold(self._assign_confirmed)
            self.assign_msg_edit.setFont(edit_font)

        if self._assign_confirmed:
            if not who and mode != "later":
                self.assign_help_label.setText(ASSIGN_HELP_LATER)
            else:
                self.assign_help_label.setText(ASSIGN_HELP_CONFIRMED)
        else:
            self.assign_help_label.setText(ASSIGN_HELP_IDLE)

    def _handle_assign_enter(self) -> None:
        if self._assign_timer.isActive() or self._assign_plan_text != self.assign_input.text():
            self._recompute_assign_plan()
        if not self._assign_plan:
            return
        if not self._assign_confirmed:
            self._set_assign_confirmed(True)
            return
        final_plan = dict(self._assign_plan)
        if self._assign_msg_edited:
            final_plan["message"] = self._assign_custom_msg.strip()
        if final_plan.get("mode") != "chain" and not str(final_plan.get("who") or "").strip():
            final_plan["mode"] = "later"
            final_plan["where"] = "적어 두기"
        if not str(final_plan.get("message") or "").strip():
            return
        if self._on_assign is not None:
            self._assign_error_set = False
            res = self._on_assign(final_plan)
            if isinstance(res, dict):
                if not res.get("ok"):
                    self.set_assign_error(str(res.get("why") or ""))
                    return
            elif res is False:
                if not self._assign_error_set:
                    self.assign_help_label.setText("맡길 수 없습니다 — 내용을 확인해 주세요")
                return
        self._assign_error_set = False
        self._reset_assign_state()
        self.assign_input.blockSignals(True)
        try:
            self.assign_input.clear()
        finally:
            self.assign_input.blockSignals(False)
        self.close()

    def is_composing(self) -> bool:
        """카드가 보이고 글칸에 포커스가 있고 글이 있으면 참. 닫힌 카드는 거짓."""
        if not self.isVisible() or self._showing_empty:
            return False
        if self._mode == "assign":
            if self.assign_input.hasFocus() and self.assign_input.text().strip():
                return True
            if (
                self.assign_msg_edit.isVisible()
                and self.assign_msg_edit.hasFocus()
                and self.assign_msg_edit.toPlainText().strip()
            ):
                return True
            return False
        return bool(self.input_edit.hasFocus() and self.input_edit.toPlainText().strip())
