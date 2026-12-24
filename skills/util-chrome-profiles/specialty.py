"""담당 탭(ISSUE-154) — 분야별 담당 창과 그 프로젝트를 한곳에서 보고 열고 맡긴다.

목록 원본은 docs/knowhow/specialists.md 표 하나이고 여기서는 읽기만 한다(설정에 또 적으면 둘이 어긋난다).
위쪽 함수는 화면 없이 시험할 수 있는 계산, 아래 SpecialtyTab 이 화면이다.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs" / "knowhow" / "specialists.md"
RECENT = 3   # 담당마다 보여 줄 최근 대화 수


def _plain(cell: str) -> str:
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return re.sub(r"[*`]", "", cell).strip()


def parse(text: str) -> list[dict]:
    """표 줄 → {job, browser, name, project, chat, note, guide}. 머리글이 '일 | 담당 창 | …' 인 표만 읽는다.
    담당 창이 Chrome·Edge 로 시작하는 줄만 — 제미나이 웹처럼 매니저가 여는 창이 아닌 줄은 탭에 안 넣는다."""
    rows, on = [], False
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            on = False
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[:2] == ["일", "담당 창"]:
            on = True
            continue
        if not on or len(cells) < 4 or set(cells[0]) <= set("-: "):
            continue
        browser = re.match(r"(chrome|edge)\b", _plain(cells[1]).casefold())
        if not browser:
            continue
        who = re.search(r"\*\*(.+?)\*\*", cells[1])
        project = re.search(r"프로젝트 '([^']+)'", cells[2])
        chat = re.search(r"대화 '([^']+)'", cells[2])
        guide = re.search(r"\]\((specialists/[^)]+\.md)\)", line)
        rows.append({"job": _plain(cells[0]), "browser": browser[1],
                     "name": who[1].strip() if who else _plain(cells[1]).split()[-1],
                     "project": project[1] if project else "", "chat": chat[1] if chat else "",
                     "note": _plain(cells[3]), "guide": guide[1] if guide else ""})
    return rows


def find_key(row: dict, profiles: dict[str, str]) -> str | None:
    """담당 창 이름 → 이 PC 프로필 키. 정확히 하나일 때만(profiles = {키: 보이는 이름})."""
    want = ("edge · " if row["browser"] == "edge" else "") + row["name"].casefold()
    hits = [k for k, n in profiles.items() if n.strip().casefold() == want]
    return hits[0] if len(hits) == 1 else None


def _same(a: str, b: str) -> bool:
    return bool(a) and "".join(a.split()).casefold() == "".join(b.split()).casefold()


def project_id(row: dict, saved: dict[str, str] | None) -> str:
    """저장된 프로젝트에서 이름이 정확히 같은 것 하나만. 비슷한 이름으로 짐작하지 않는다(ISSUE-147)."""
    ids = {pid for title, pid in (saved or {}).items() if _same(row["project"], title)}
    return ids.pop() if len(ids) == 1 else ""


def recent_chats(row: dict, history: dict | None, limit: int = RECENT) -> list[dict]:
    """그 프로젝트(없으면 표에 적힌 대화)의 최근 대화 — 마지막으로 본 순."""
    out = [{"url": url, "title": str(r.get("title") or ""), "seen": str(r.get("seen") or ""), "status": str(r.get("status") or "")}
           for url, r in (history or {}).items() if isinstance(r, dict)
           and (_same(row["project"], str(r.get("project") or "")) or _same(row["chat"], str(r.get("title") or "")))]
    return sorted(out, key=lambda c: c["seen"], reverse=True)[:limit]


def load(doc: Path | None = None) -> list[dict]:
    try:
        return parse((doc or DOC).read_text(encoding="utf-8"))
    except OSError:
        return []


# ── 화면 ────────────────────────────────────────────────────────────────
from PySide6.QtCore import Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

ROLE = Qt.ItemDataRole.UserRole


class AskDialog(QDialog):
    """새 일 맡기기 — 부탁할 말과 파일."""

    def __init__(self, parent, row: dict):
        super().__init__(parent)
        self.setWindowTitle(f"새 일 맡기기 — {row['job']}")
        self.resize(520, 320)
        self.files: list[str] = []
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"{row['name']} 창의 '{row['project']}' 프로젝트에 새 대화로 보냅니다."))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("부탁할 일을 적으세요")
        layout.addWidget(self.text)
        line = QHBoxLayout()
        pick = QPushButton("파일 붙이기…")
        pick.clicked.connect(self.pick_files)
        self.file_label = QLabel("")
        line.addWidget(pick)
        line.addWidget(self.file_label, 1)
        layout.addLayout(line)
        box = QDialogButtonBox()
        box.addButton("보내기", QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton("그만두기", QDialogButtonBox.ButtonRole.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def pick_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "붙일 파일")
        if names:
            self.files = names
            self.file_label.setText(", ".join(Path(n).name for n in names))


class SpecialtyTab(QWidget):
    OPEN_WAIT = 90   # 닫힌 창을 연 뒤 뜨기를 기다리는 초

    def __init__(self, mgr, api):
        """api = chrome_profiles 모듈(activate·page_url 등) — 서로 import 하지 않게 넘겨받는다."""
        super().__init__(mgr)
        self.mgr, self.api = mgr, api
        self._sig = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["일 · 최근 대화", "담당 창", "상태"])
        self.tree.setIndentation(16)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2):
            self.tree.header().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self.open_item(item))
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        layout.addWidget(self.tree)
        for buttons in ((("열기", self.open_selected), ("새 일 맡기기…", self.assign_selected)),
                        (("담당 표 고치기", self.edit_doc), ("전체 프로젝트…", mgr.manage_project_ids))):
            line = QHBoxLayout()
            for text, fn in buttons:
                b = QPushButton(text)
                b.clicked.connect(lambda _=False, f=fn: f())
                line.addWidget(b)
            layout.addLayout(line)
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.refresh)

    # ── 보기 ──
    def rows(self) -> list[dict]:
        mgr, out = self.mgr, []
        for row in load():
            key = find_key(row, mgr.profiles)
            sid = mgr.sid(key) if key else ""
            pid = project_id(row, mgr.cfg.get("project_ids", {}).get(sid))
            hwnds = [h for h, st in mgr.windows.items() if st["key"] == key] if key else []
            if not key:
                state = "이 PC 에 없음"
            elif pause := mgr.pause_text(key, datetime.now()):
                state = pause
            elif row["project"] and not pid:
                state = "프로젝트 주소 모름"
            else:
                state = "열림" if hwnds else "닫힘"
            out.append({**row, "key": key, "pid": pid, "state": state,
                        "chats": recent_chats(row, mgr.cfg.get("chat_history", {}).get(sid))})
        return out

    def set_active(self, on: bool) -> None:
        if on:
            self.refresh()
            self.timer.start()
        else:
            self.timer.stop()

    def refresh(self) -> None:
        rows = self.rows()
        sig = repr(rows)
        if sig == self._sig:   # 같으면 다시 그리지 않는다(고른 줄·펼침 유지)
            return
        self._sig = sig
        chosen, scroll = (self.current() or {}).get("job"), self.tree.verticalScrollBar().value()
        self.tree.clear()
        for row in rows:
            item = QTreeWidgetItem([row["job"], row["name"], row["state"]])
            item.setData(0, ROLE, {"row": row})
            item.setToolTip(0, f"{row['note']}\n프로젝트: {row['project'] or '아직 없음'}")
            self.tree.addTopLevelItem(item)
            for chat in row["chats"]:
                child = QTreeWidgetItem([chat["title"], chat["seen"][5:16].replace("T", " "), chat["status"]])
                child.setData(0, ROLE, {"row": row, "url": chat["url"]})
                item.addChild(child)
            item.setExpanded(True)
            if row["job"] == chosen:
                self.tree.setCurrentItem(item)
        if not rows:
            self.tree.addTopLevelItem(QTreeWidgetItem(["담당 표를 읽지 못했습니다", "", ""]))
        self.tree.verticalScrollBar().setValue(scroll)
        self.api.confirm_signal(154, f"담당 탭 {len(rows)}개 · 프로젝트 찾음 {sum(bool(r['pid']) for r in rows)}개")

    def current(self) -> dict | None:
        item = self.tree.currentItem()
        data = item.data(0, ROLE) if item else None
        return data["row"] if data else None

    # ── 열기 ──
    def open_selected(self) -> None:
        self.open_item(self.tree.currentItem())

    def open_item(self, item) -> None:
        data = item.data(0, ROLE) if item else None
        if not data:
            return
        row, url = data["row"], data.get("url")
        if not row["key"]:
            QMessageBox.information(self, "담당", f"{row['name']} 프로필이 이 PC 에 없습니다.")
        elif url:
            self.mgr.open_chat_url(row["key"], url)
        elif row["pid"]:
            self.open_project(row)
        elif row["chats"]:
            self.mgr.open_chat_url(row["key"], row["chats"][0]["url"])
        else:
            self.mgr.open_profiles([row["key"]], force_new=False)

    def window_of(self, key: str) -> int:
        hwnds = [h for h, st in self.mgr.windows.items() if st["key"] == key]
        return self.api.prioritize_claude_hwnds(hwnds)[0] if hwnds else 0

    def open_project(self, row: dict) -> None:
        mgr, key = self.mgr, row["key"]
        url, hwnd = f"https://claude.ai/project/{row['pid']}", self.window_of(key)
        if hwnd and row["pid"] in (self.api.page_url(hwnd) or ""):
            self.api.activate(hwnd)
            return
        mgr.launch_queue.append((key, url, not hwnd))   # 열린 창이 있으면 새 탭, 없으면 새 창
        if not hwnd:
            mgr.solo_launch.add(key)
        mgr.launch_next()

    # ── 맡기기 ──
    def assign_selected(self) -> None:
        row = self.current()
        if not row:
            QMessageBox.information(self, "새 일 맡기기", "먼저 위에서 일을 고르세요.")
            return
        if not row["pid"]:
            why = "이 PC 에 그 프로필이 없습니다." if not row["key"] else \
                f"'{row['project']}' 프로젝트 주소를 아직 모릅니다. 그 창에서 프로젝트를 한 번 열어 주세요." if row["project"] else \
                "아직 프로젝트가 없습니다. [열기]로 쓰던 대화를 열어 이어 가세요."
            QMessageBox.information(self, "새 일 맡기기", why)
            return
        if self.mgr.is_hard_pause(row["key"]):
            QMessageBox.information(self, "새 일 맡기기", f"{row['name']} 창은 지금 사용량이 찼습니다.\n{row['state']}")
            return
        dialog = AskDialog(self, row)
        if dialog.exec() and dialog.text.toPlainText().strip():
            self.assign(row, dialog.text.toPlainText().strip(), dialog.files)

    def assign(self, row: dict, text: str, files: list[str]) -> None:
        title = text.splitlines()[0][:30]
        group = self.mgr.group_of(row["key"]) or ""
        hwnd = self.window_of(row["key"])
        if hwnd:
            self.mgr.run_assign(hwnd, group, title, title, text, True, project=row["project"], files=files)
            return
        self.open_project(row)
        until = time.monotonic() + self.OPEN_WAIT

        def check() -> None:
            opened = self.window_of(row["key"])
            if opened:
                self.mgr.wait_new_chat(opened, group, title, text, row["project"], files)
            elif time.monotonic() < until:
                QTimer.singleShot(2000, check)
            else:   # 적은 글을 잃지 않게 할 일로
                self.mgr.defer_assign_message(0, group, text)
        QTimer.singleShot(2000, check)

    # ── 그 밖 ──
    def edit_doc(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOC)))

    def show_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        data = item.data(0, ROLE) if item else None
        if not data:
            return
        self.tree.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction("열기", lambda: self.open_item(item))
        menu.addAction("새 일 맡기기…", self.assign_selected)
        guide = data["row"]["guide"]
        if guide:
            menu.addAction("지침 원본 열기", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOC.parent / guide))))
        menu.exec(self.tree.viewport().mapToGlobal(pos))
