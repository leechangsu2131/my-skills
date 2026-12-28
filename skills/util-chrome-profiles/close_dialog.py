"""일 안 하는 창을 골라 닫는 묻는 창(ISSUE-257). 소리 없음."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget

import idle_windows

HWND = Qt.ItemDataRole.UserRole
WHY = Qt.ItemDataRole.UserRole + 1


class CloseDialog(QDialog):
    """rows = [(hwnd, 이름, 닫을까, 까닭)], programs = tidy 요청 사전 목록. exec() 뒤 choice = 'pick' / 'all' / ''."""

    def __init__(self, parent, rows: list[tuple[int, str, bool, str]], total: int = 0, kept=(), programs=()):
        super().__init__(parent)
        self.setWindowTitle("창 한 번에 닫기")
        self.choice = ""
        rows = sorted(rows, key=lambda r: (0, idle_windows.is_ask(r[3])) if r[2] else (1, not idle_windows.is_ask(r[3])))   # 무리 안 순서는 받은 대로
        count = sum(1 for r in rows if r[2])
        asks = sum(1 for r in rows if r[2] and idle_windows.is_ask(r[3]))   # 메모리가 모자라 미리 체크된 부탁(ISSUE-261)
        layout = QVBoxLayout(self)
        self.title = QLabel("안 쓰시는 프로그램을 고르세요" if programs and not rows else
                            f"창 {count}개를 닫을까요? (일 안 하는 창 {count - asks} · 부탁 남은 창 {asks})" if asks
                            else f"일 안 하는 창 {count}개를 닫을까요?" if count else "일 안 하는 창이 없습니다.")
        self.title.setStyleSheet("font-size:15px; font-weight:bold;")
        layout.addWidget(self.title)
        self.sub = QLabel("메모리가 모자라 부탁 남은 창도 골랐습니다 — 할 일은 세로줄에 남고, 누르면 다시 열립니다"
                          if asks else "대화는 claude.ai 에 그대로 남습니다")
        self.sub.setStyleSheet("color:#8b96a5; font-size:11px;")
        self.sub.setVisible(bool(rows))
        layout.addWidget(self.sub)
        self.list = QListWidget()
        self.list.setVisible(bool(rows))
        if rows:
            self.list.setMinimumHeight(min(240, 24 * len(rows)))
            self.list.setMaximumHeight(240)
        for hwnd, name, close, why in rows:
            item = QListWidgetItem(f"{name}  —  {why}" + ("  (○ 세로줄에 남음)" if hwnd in kept and idle_windows.is_ask(why) else ""))
            item.setToolTip(item.text())
            item.setData(HWND, hwnd)
            item.setData(WHY, why)
            item.setFlags(Qt.ItemFlag.NoItemFlags if why in idle_windows.LOCKED else
                          Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Checked if close else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        layout.addWidget(self.list, 1)
        self.program_list = QListWidget()
        self.program_list.setVisible(bool(programs))
        self.program_prefs = {}
        for program in programs:
            key, name, mb, hours, why = (program[k] for k in ("key", "name", "mb", "hours", "why"))
            row = QHBoxLayout()
            item = QListWidgetItem()
            item.setData(HWND, key)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            choice = QComboBox()
            choice.addItems(["이번만", "늘 닫기", "절대 안 닫기"])
            choice.setFixedWidth(112)
            choice.setToolTip("메모리가 모자라고 1시간 넘게 안 쓰셨을 때 저절로 닫습니다. 저장 안 한 것이 있으면 그 프로그램이 물어봅니다.")
            choice.currentIndexChanged.connect(lambda index, it=item: self._program_pref_changed(it, index))
            self.program_prefs[key] = choice
            label = QLabel(f"{name} — {why} · {mb:.0f}MB")
            label.setToolTip(label.text())
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            row.addWidget(label, 1)
            row.addWidget(choice, 0)
            container = QWidget()
            container.setLayout(row)
            item.setSizeHint(QSize(0, max(choice.sizeHint().height(), label.sizeHint().height()) + 6))
            self.program_list.addItem(item)
            self.program_list.setItemWidget(item, container)
        if programs:
            row_height = max(32, self.program_list.sizeHintForRow(0))
            self.program_list.setFixedHeight(row_height * min(5, len(programs)) + 4)
        if programs:
            if rows:
                self.program_heading = QLabel("안 쓰시는 프로그램")
                self.program_heading.setStyleSheet("font-size:13px; font-weight:bold;")
                layout.addWidget(self.program_heading)
            layout.addWidget(self.program_list)
        self.all_btn = QPushButton(f"일 그룹 창 모두 닫기 ({total})")
        self.all_btn.setStyleSheet("font-size:11px; padding:2px 6px;")
        self.all_btn.setVisible(total > count)
        self.all_btn.clicked.connect(lambda: self._done("all"))
        self.ok_btn = QPushButton()
        self.ok_btn.clicked.connect(lambda: self._done("pick"))
        self.ask_btn = QPushButton("물음도 모두 체크")
        self.ask_btn.setEnabled(any(idle_windows.is_ask(r[3]) for r in rows))
        self.ask_btn.clicked.connect(self.check_asks)
        self.cancel_btn = QPushButton("취소")
        self.cancel_btn.clicked.connect(self.reject)
        for btn in (self.all_btn, self.ask_btn, self.cancel_btn):
            btn.setAutoDefault(False)
        buttons = QHBoxLayout()
        buttons.addWidget(self.all_btn)
        buttons.addStretch(1)
        for btn in (self.ok_btn, self.ask_btn, self.cancel_btn):
            buttons.addWidget(btn)
        layout.addLayout(buttons)
        self.list.itemChanged.connect(self._sync)
        self.program_list.itemChanged.connect(self._sync)
        for choice in self.program_prefs.values():
            choice.currentIndexChanged.connect(self._sync)
        self.ok_btn.setDefault(True)
        self._sync()
        screen = self.screen()
        if screen is not None:
            self.setMaximumHeight(min(640, screen.availableGeometry().height() - 60))
        else:
            self.setMaximumHeight(640)
        self.adjustSize()
        self.resize(max(700, self.width()), self.height())

    def _items(self):
        return [self.list.item(i) for i in range(self.list.count())]

    def _ask_checked(self) -> bool:
        return any(idle_windows.is_ask(it.data(WHY)) and it.checkState() == Qt.CheckState.Checked for it in self._items())

    def picked(self) -> list[int]:
        return [it.data(HWND) for it in self._items()
                if it.flags() & Qt.ItemFlag.ItemIsUserCheckable and it.checkState() == Qt.CheckState.Checked]

    def picked_programs(self) -> list[str]:
        return [self.program_list.item(i).data(HWND) for i in range(self.program_list.count())
                if self.program_list.item(i).checkState() == Qt.CheckState.Checked]

    def program_preferences(self) -> dict[str, str]:
        return {key: ("always" if combo.currentIndex() == 1 else "never" if combo.currentIndex() == 2 else "")
                for key, combo in self.program_prefs.items()}

    def _program_pref_changed(self, item, index: int) -> None:
        item.setCheckState(Qt.CheckState.Checked if index == 1 else Qt.CheckState.Unchecked)
        item.setFlags(Qt.ItemFlag.NoItemFlags if index == 2 else
                      Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        self._sync()

    def check_asks(self) -> None:
        """부탁 창을 모두 체크하거나, 하나라도 체크돼 있으면 모두 푼다."""
        checked = self._ask_checked()
        for item in self._items():
            if idle_windows.is_ask(item.data(WHY)):
                item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)

    def _sync(self, *_) -> None:
        n = len(self.picked()) + len(self.picked_programs())
        remember = n == 0 and any(combo.currentIndex() == 2 for combo in self.program_prefs.values())
        self.ok_btn.setText("기억하기" if remember else f"{n}개 닫기")
        self.ok_btn.setEnabled(n > 0 or remember)
        self.ask_btn.setText("물음은 남기기" if self._ask_checked() else "물음도 모두 체크")
        self.ask_btn.setVisible(bool(self.list.count()))

    def _done(self, choice: str) -> None:
        self.choice = choice
        self.accept()
