"""일 안 하는 창을 골라 닫는 묻는 창(ISSUE-257). 소리 없음."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

import idle_windows

HWND = Qt.ItemDataRole.UserRole
WHY = Qt.ItemDataRole.UserRole + 1


class CloseDialog(QDialog):
    """rows = [(hwnd, 이름, 닫을까, 까닭)], kept = 닫아도 할 일이 세로줄에 남는 창(ISSUE-261). exec() 뒤 choice = 'pick' / 'all' / '', picked() = 체크한 창."""

    def __init__(self, parent, rows: list[tuple[int, str, bool, str]], total: int = 0, kept=()):
        super().__init__(parent)
        self.setWindowTitle("창 한 번에 닫기")
        self.choice = ""
        rows = sorted(rows, key=lambda r: (0, idle_windows.is_ask(r[3])) if r[2] else (1, not idle_windows.is_ask(r[3])))   # 무리 안 순서는 받은 대로
        count = sum(1 for r in rows if r[2])
        asks = sum(1 for r in rows if r[2] and idle_windows.is_ask(r[3]))   # 메모리가 모자라 미리 체크된 부탁(ISSUE-261)
        layout = QVBoxLayout(self)
        self.title = QLabel(f"창 {count}개를 닫을까요? (일 안 하는 창 {count - asks} · 부탁 남은 창 {asks})" if asks
                            else f"일 안 하는 창 {count}개를 닫을까요?" if count else "일 안 하는 창이 없습니다.")
        self.title.setStyleSheet("font-size:15px; font-weight:bold;")
        layout.addWidget(self.title)
        self.sub = QLabel("메모리가 모자라 부탁 남은 창도 골랐습니다 — 할 일은 세로줄에 남고, 누르면 다시 열립니다"
                          if asks else "대화는 claude.ai 에 그대로 남습니다")
        self.sub.setStyleSheet("color:#8b96a5; font-size:11px;")
        layout.addWidget(self.sub)
        self.list = QListWidget()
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
        self.ok_btn.setDefault(True)
        self._sync()
        self.resize(560, min(640, 150 + 24 * max(4, len(rows))))

    def _items(self):
        return [self.list.item(i) for i in range(self.list.count())]

    def _ask_checked(self) -> bool:
        return any(idle_windows.is_ask(it.data(WHY)) and it.checkState() == Qt.CheckState.Checked for it in self._items())

    def picked(self) -> list[int]:
        return [it.data(HWND) for it in self._items()
                if it.flags() & Qt.ItemFlag.ItemIsUserCheckable and it.checkState() == Qt.CheckState.Checked]

    def check_asks(self) -> None:
        """부탁 창을 모두 체크하거나, 하나라도 체크돼 있으면 모두 푼다."""
        checked = self._ask_checked()
        for item in self._items():
            if idle_windows.is_ask(item.data(WHY)):
                item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)

    def _sync(self, *_) -> None:
        n = len(self.picked())
        self.ok_btn.setText(f"{n}개 닫기")
        self.ok_btn.setEnabled(n > 0)
        self.ask_btn.setText("물음은 남기기" if self._ask_checked() else "물음도 모두 체크")

    def _done(self, choice: str) -> None:
        self.choice = choice
        self.accept()
