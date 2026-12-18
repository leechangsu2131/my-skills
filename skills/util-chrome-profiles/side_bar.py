"""오른쪽 프로필 띠(ISSUE-126·128). Windows AppBar 표시 UI."""
from __future__ import annotations

import atexit
import ctypes
import ctypes.wintypes
import json
import re
from typing import Callable

from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QSizePolicy

EXPANDED_WIDTH = 240
COLLAPSED_WIDTH = 52
ABM_NEW, ABM_REMOVE, ABM_QUERYPOS, ABM_SETPOS = 0, 1, 2, 3
ABN_POSCHANGED = 1
ABE_RIGHT = 2
WM_APP = 0x8000

KIND = {
    "ask": ("❓", "답변 필요", "#e6a23c"), "commands": ("⌨", "코드 실행 요청", "#b48ead"),
    "review": ("🔍", "검토", "#d08770"), "merge": ("🔀", "합칠 준비", "#d08770"),
    "stopped": ("⏸", "소진", "#89939e"),
    "run": ("✍", "답하는 중", "#5e9de6"), "done": ("✅", "끝남", "#63b883"),
    "idle": ("💤", "빈 창·닫힘", "#76808b"), "unread": ("…", "상태 읽는 중", "#89939e"),
}


def short_name(value: str) -> str:
    """작업자 우선, 없으면 프로필 이름. 괄호·이메일 뒤를 빼고 6자로 맞춘다.
    엣지는 모두 'Edge' 로 보여 누군지 몰라 `E(한멜)` 꼴로(ISSUE-132)."""
    raw = str(value or "").strip()
    if raw.lower().startswith("edge"):
        rest = re.sub(r"^edge[\s·:|\-(]*", "", raw, flags=re.I).strip(" )·-")
        rest = rest.split("(", 1)[0].split("@", 1)[0].strip()
        return f"E({rest[:3]})" if rest else "Edge"
    name = raw.split("(", 1)[0].strip()
    if "@" in name:
        name = name.split("@", 1)[0].strip()
    return name[:6]


def resume_hour(text: str) -> str:
    """'⏸ 11:10까지 (2시간…)'·'11:40 풀림' → '11시'·'11시반'(분은 안 씀, ISSUE-132). 시각이 없으면 ''."""
    m = re.search(r"(\d{1,2}):(\d{2})", str(text or ""))
    if not m:
        return ""
    return f"{int(m.group(1))}시" + ("반" if int(m.group(2)) >= 30 else "")


def card_line(card: dict, todos: list[dict] | None = None) -> dict:
    """현황판 카드에서 한 줄 표시 정보를 고른다."""
    kind = card.get("kind", "idle")
    work_text = str(card.get("work", {})) + " " + str(card.get("chat_title", "")) + " " + " ".join(
        str(r.get("text", "")) for r in (todos or []) if r.get("key") == card.get("key"))
    if kind == "ask": key = "ask"
    elif any(t in work_text for t in ("PR 올림", "합칠 준비", "합칠 것", "검토 통과")): key = "merge"
    elif any(t in work_text for t in ("검토", "MR", "PR")): key = "review"
    elif card.get("commands"): key = "commands"
    elif kind in ("paused", "stopped") or (card.get("closed") or {}).get("state") == "spent" or card.get("pause"): key = "stopped"
    elif kind in ("working", "run"): key = "run"
    elif kind == "done": key = "done"
    elif kind == "unread": key = "unread"
    else: key = "idle"
    icon, label, color = KIND[key]
    who = short_name(card.get("worker") or card.get("name", ""))
    closed_title = (card.get("closed") or {}).get("title", "")
    recent_title = (card.get("recent") or {}).get("title", "")
    # 창이 닫혀 있어도 작업 대화(닫을 때 적은 제목 → 기억한 작업 대화) 제목을 보인다(ISSUE-131·132)
    task = card.get("chat_title") or (card.get("work") or {}).get("doing", "") or closed_title or recent_title
    note = card.get("kind_note", "")
    hour = ""
    if key == "stopped":
        when = card.get("pause") or note
        hour = resume_hour(when)
        task = closed_title or card.get("chat_title") or recent_title or task or when   # 멈춘 대화 제목, 시각은 이름 옆에 작게
    task = " ".join(str(task).split())[:46]
    text = f"{icon} " + " · ".join(x for x in (who, task) if x)   # 요청 아이콘을 맨 앞에 — 좁은 띠에서 잘리지 않게
    recents = [str(r.get("title") or "") for r in card.get("recents", [])[:3] if r.get("title")]
    full = f"{text} · {label}" + (f" · {card['pause']}" if card.get("pause") else "") + (
        ("\n최근 대화:\n" + "\n".join(recents)) if recents else "")
    role = card.get("role") or {}
    if role:   # 역할·전문 주제(ISSUE-118) — 줄에는 꼬리표 아이콘만, 풍선 도움말에 전체
        full += f"\n역할: {role.get('role', '')}" + (f" · 전문: {', '.join(role.get('topics') or [])}" if role.get("topics") else "")
    tag = str(role.get("tag") or "")
    return {"text": text, "icon": icon, "label": label, "color": color, "name": who, "task": task, "hour": hour,
            "tag": (re.match(r"[^\w\s]+", tag) or [""])[0], "tooltip": full + (f" — {note}" if note and note not in full else "")}


class CardRow(QFrame):
    def __init__(self, info: dict, profile_icon, callback, collapsed: bool = False):
        super().__init__()
        self.setToolTip(info["tooltip"])
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"QFrame {{ border-left:4px solid {info['color']}; }} QLabel {{ border:0; }}")
        row = QHBoxLayout(self); row.setContentsMargins(4, 2, 2, 2); row.setSpacing(3)
        if profile_icon and not profile_icon.isNull():
            avatar = QLabel(); avatar.setPixmap(profile_icon.pixmap(22, 22)); avatar.setFixedSize(24, 24); row.addWidget(avatar)
        icon = QLabel(info["icon"]); icon.setFixedWidth(22); row.addWidget(icon)
        if not collapsed:
            name = QLabel(info["name"]); name.setFixedWidth(48); row.addWidget(name)
            if info.get("tag"):   # 역할 꼬리표 아이콘(🔍 검토·합치기 전담, 🧊 3D …, ISSUE-118)
                tag = QLabel(info["tag"]); tag.setFixedWidth(16); row.addWidget(tag)
            if info.get("hour"):   # 멈춘 것: 풀리는 시각만 작게(ISSUE-132)
                hour = QLabel(info["hour"]); hour.setStyleSheet("color:#89939e;font-size:9px"); row.addWidget(hour)
            sep = QLabel("│"); sep.setStyleSheet("color:#89939e"); row.addWidget(sep)
            title = ElidedLabel(info["task"]); title.setMinimumWidth(0)
            title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            row.addWidget(title, 1)
        self._callback = callback

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._callback()
        super().mousePressEvent(event)


class ElidedLabel(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.full_text = text

    def resizeEvent(self, event):
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, max(0, self.width() - 2)))
        super().resizeEvent(event)


def visible_todos(state: dict, limit: int = 6) -> tuple[list[dict], int]:
    rows = state.get("todo") or []
    total = len(rows)
    rows = rows[:limit]
    return rows, max(0, total - len(rows))


def appbar_width(collapsed: bool) -> int:
    return COLLAPSED_WIDTH if collapsed else EXPANDED_WIDTH


class AppBar:
    """SHAppBarMessage 래퍼. api 인자는 테스트에서 대체할 수 있다."""
    def __init__(self, hwnd: int, api=None, callback_message: int = WM_APP + 71):
        self.hwnd, self.api, self.callback_message = hwnd, api or self._shell_api(), callback_message
        self.registered = False
        self.last_rect = None

    @staticmethod
    def _shell_api():
        from PySide6.QtGui import QGuiApplication
        if not hasattr(ctypes, "windll") or QGuiApplication.platformName() == "offscreen":
            return lambda *_: 0   # 시험(화면 없음)에서 진짜 바탕화면 자리를 잡지 않게
        return ctypes.windll.shell32.SHAppBarMessage

    def _data(self):
        class APPBARDATA(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.wintypes.DWORD), ("hWnd", ctypes.wintypes.HWND),
                        ("uCallbackMessage", ctypes.wintypes.UINT), ("uEdge", ctypes.wintypes.UINT),
                        ("rc", ctypes.wintypes.RECT), ("lParam", ctypes.wintypes.LPARAM)]
        data = APPBARDATA()
        data.cbSize = ctypes.sizeof(APPBARDATA); data.hWnd = self.hwnd
        data.uCallbackMessage = self.callback_message; data.uEdge = ABE_RIGHT
        return data

    def register(self, width: int, height: int, top: int = 0, left: int = 0, right: int | None = None):
        if not self.registered:
            self.api(ABM_NEW, ctypes.byref(self._data())); self.registered = True
            atexit.register(self.remove)
        self.position(width, height, top, left, right)

    def position(self, width: int, height: int, top: int = 0, left: int = 0, right: int | None = None):
        if not self.registered: return
        data = self._data()
        right = right if right is not None else left + width
        data.rc.left, data.rc.top, data.rc.right, data.rc.bottom = right - width, top, right, top + height
        self.api(ABM_QUERYPOS, ctypes.byref(data))
        data.rc.left = data.rc.right - width
        data.rc.bottom = min(data.rc.bottom, top + height)
        self.api(ABM_SETPOS, ctypes.byref(data))
        self.last_rect = (data.rc.left, data.rc.top, data.rc.right, data.rc.bottom)
        return self.last_rect

    def remove(self):
        if self.registered:
            self.api(ABM_REMOVE, ctypes.byref(self._data()))
            self.registered = False


class SideBar(QWidget):
    def __init__(self, manager, parent=None):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(parent, flags)
        self.manager = manager
        self.settings = QSettings("MySkills", "ChromeProfilesSideBar")
        self.collapsed = self.settings.value("collapsed", False, type=bool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("QWidget { background:#20242b; color:#e6e8eb; } QPushButton { background:#303842; border:0; padding:5px; }")
        self.layout = QVBoxLayout(self); self.layout.setContentsMargins(5, 5, 5, 5); self.layout.setSpacing(3)
        self.toggle = QPushButton("▶" if self.collapsed else "◀")
        self.toggle.clicked.connect(self.toggle_width); self.layout.addWidget(self.toggle)
        self.rows = QVBoxLayout(); self.layout.addLayout(self.rows)
        self.layout.addStretch(1)
        self.todo_title = QLabel("할 일"); self.layout.addWidget(self.todo_title)
        self.todo_rows = QVBoxLayout(); self.layout.addLayout(self.todo_rows)
        self.extra = QPushButton(); self.extra.clicked.connect(manager.open_dashboard); self.layout.addWidget(self.extra)
        self.appbar = AppBar(int(self.winId()))
        self.setFixedWidth(appbar_width(self.collapsed))
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)   # 보일 때만 돎(showEvent)

    def showEvent(self, event):
        super().showEvent(event)
        self._set_noactivate()
        self.place()
        self.refresh()
        self.timer.start(3000)

    def _set_noactivate(self):
        if hasattr(ctypes, "windll"):
            hwnd = int(self.winId()); GWL_EXSTYLE = -20; WS_EX_NOACTIVATE = 0x08000000
            u = ctypes.windll.user32
            style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)

    def target_screen(self):
        """띠를 둘 모니터 = 매니저 창이 있는 모니터. 띠가 다른 모니터로 밀려나도 매니저 쪽으로 돌아온다."""
        manager_screen = getattr(self.manager, "screen", None)
        try:
            screen = manager_screen() if callable(manager_screen) else None
        except RuntimeError:
            screen = None
        return screen or self.screen()

    def place(self):
        screen = self.target_screen()
        if getattr(self, "_placed_screen", None) is not None and self._placed_screen is not screen:
            self.appbar.remove()   # 다른 모니터로 옮길 때는 옛 모니터 자리를 먼저 돌려준다
        self._placed_screen = screen
        full, avail = screen.geometry(), screen.availableGeometry()
        right = full.left() + full.width()                       # 오른쪽 끝은 화면 끝(availableGeometry 는 띠 자신을 빼므로 안 씀)
        top, height = avail.top(), avail.height()                # 위아래는 윈도우 작업표시줄을 피함
        self.appbar.register(self.width(), height, top, full.left(), right)   # register 가 자리도 잡음
        rect = self.appbar.last_rect
        if rect:
            left, top_, right_, bottom = rect
            self.setGeometry(left, top_, right_ - left, bottom - top_)

    def nativeEvent(self, event_type, message):
        kind = event_type.data() if hasattr(event_type, "data") else event_type
        if bytes(kind) == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            appbar = getattr(self, "appbar", None)   # winId() 를 만드는 동안(appbar 전)에도 메시지가 옴
            if appbar and msg.message == appbar.callback_message and msg.wParam == ABN_POSCHANGED:
                QTimer.singleShot(0, self.place)
        return super().nativeEvent(event_type, message)

    def toggle_width(self):
        self.collapsed = not self.collapsed
        self.settings.setValue("collapsed", self.collapsed)
        self.setFixedWidth(appbar_width(self.collapsed)); self.toggle.setText("▶" if self.collapsed else "◀")
        self.place(); self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        self.appbar.remove()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.timer.stop(); self.appbar.remove(); super().closeEvent(event)

    def refresh(self):
        if self.target_screen() is not getattr(self, "_placed_screen", None):   # 매니저를 다른 모니터로 옮김
            self.place()
        dashboard = getattr(self.manager, "dashboard", None)
        try:
            state = json.loads(dashboard.state_bytes().decode("utf-8")) if dashboard and dashboard.running else self.manager.dashboard_state()
        except (ValueError, AttributeError):
            state = self.manager.dashboard_state()
        while self.rows.count():
            item = self.rows.takeAt(0); w = item.widget()
            if w: w.deleteLater()
        for group in state.get("groups", []):
            if not self.collapsed:
                title = QLabel(group.get("name", "")); title.setStyleSheet("font-weight:bold;color:#aab6c4")
                self.rows.addWidget(title)
            for card in group.get("cards", []):
                info = card_line(card, state.get("todo") or [])
                key = card.get("key")
                icon = self.manager.side_bar_icon(key) if hasattr(self.manager, "side_bar_icon") else None
                row = CardRow(info, icon, lambda c=card: self.manager.side_bar_activate(c), self.collapsed)
                self.rows.addWidget(row)
        rows, more = visible_todos(state)
        while self.todo_rows.count():
            item = self.todo_rows.takeAt(0); w = item.widget()
            if w: w.deleteLater()
        self.todo_title.setVisible(not self.collapsed)
        for row in rows:
            label = "·" if self.collapsed else " ".join(str(row.get("text", "")).split())[:48]
            button = QPushButton(label); button.setToolTip(row.get("text", "")); button.setStyleSheet("text-align:left")
            button.clicked.connect(lambda checked=False, r=row: self.manager.side_bar_activate(r))
            self.todo_rows.addWidget(button)
        self.extra.setText(f"+{more}" if more else ("현황판" if self.collapsed else "현황판 열기"))
