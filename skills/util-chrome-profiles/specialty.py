"""담당·스킬 탭(ISSUE-154·254) — 담당 창·계정별 프로젝트·가진 스킬을 한 나무에서 보고 찾고 열고 맡긴다.

프로젝트·스킬 자료는 inventory.py 가 읽는다. 스킬 읽기·zip·드라이브 담기는 git 을 부르므로 뒤 스레드에서.
담당 목록 원본은 docs/knowhow/specialists.md 표 하나이고 여기서는 읽기만 한다(설정에 또 적으면 둘이 어긋난다).
위쪽 함수는 화면 없이 시험할 수 있는 계산, 아래 SpecialtyTab 이 화면이다.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import inventory

DOC = Path(__file__).resolve().parents[2] / "docs" / "knowhow" / "specialists.md"
RECENT = 3   # 담당마다 보여 줄 최근 대화 수
RELOAD_SEC = 600   # 탭을 열 때 이만큼 지났으면 스킬을 다시 읽는다
OWN_REPO = Path(__file__).resolve().parents[2]
STUDENT = "학생 기록·평가"
SKILL_PREFIX = re.compile(r"^(admin|classmanage|teacherlesson|teacher|homepage|personal|util)-(?=.)")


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


def find_key(row: dict, profiles: dict[str, str], project_ids: dict | None = None, local_key=None) -> str | None:
    """담당 창 → 이 PC 프로필 키(profiles = {키: 보이는 이름}). 같은 브라우저에서 딱 하나일 때만, 짐작하지 않는다.
    표에는 선생님이 부르시는 이름(185·네이버·한멜)이 적혀 있어 프로젝트를 가진 계정 → 같은 이름 → 낱말 순서로 찾는다(ISSUE-254)."""
    edge = row["browser"] == "edge"
    if row.get("project") and local_key:
        owners = [sid for sid, saved in (project_ids or {}).items()
                  if not sid.startswith(("group:", "@", "memo:")) and sid.startswith("edge:") == edge
                  and any(_same(row["project"], title) for title in saved or {})]
        if len(owners) == 1:
            key = local_key(owners[0])
            return key if key in profiles else None
    want = " ".join(row["name"].split()).casefold()
    bare = {}   # 'Edge · ' 와 ' (이메일)' 을 뗀 이름
    for key, name in profiles.items():
        if key.startswith("edge:") == edge:
            name = re.sub(r"\s*\([^()]*@[^()]*\)\s*$", "", name.removeprefix("Edge · "))
            bare[key] = " ".join(name.split()).casefold()
    hits = [k for k, n in bare.items() if n == want] or [k for k, n in bare.items() if f" {want} " in f" {n} "]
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


def repo_paths(text: str, root: Path) -> list[Path]:
    """group_repos 값(';' 로 여럿, 이름만 적으면 root 아래) → 이 PC 에 있는 git 저장소들."""
    out = []
    for part in str(text or "").split(";"):
        part = part.strip().strip('"')
        if not part:
            continue
        path = Path(os.path.expandvars(part))
        path = path if path.is_absolute() else root / path
        if (path / ".git").exists():
            out.append(path)
    return out


def read_sent() -> list[dict]:
    """작업반장 sent.log. 못 읽어도 탭은 떠야 하므로 빈 목록."""
    try:
        folder = str(Path(__file__).resolve().parents[1] / "util-worker-foreman")
        if folder not in sys.path:
            sys.path.append(folder)
        import foreman
        return foreman.parse_sent_blocks()
    except Exception:
        return []


def read_library(group_repos: dict[str, str], root: Path) -> dict:
    """뒤 스레드에서: 저장소 찾기 → 스킬 → 써 본 작업자."""
    repos: dict[str, Path] = {}
    by_group: dict[str, list[str]] = {}
    seen: dict[Path, str] = {}
    for group, text in group_repos.items():
        for path in repo_paths(text, root):
            name = seen.setdefault(path.resolve(), path.name)
            repos.setdefault(name, path)
            by_group.setdefault(group, []).append(name)
    if not repos:   # 연결한 저장소가 없어도 매니저가 도는 저장소 것은 보인다
        repos[OWN_REPO.name] = OWN_REPO
    rows = inventory.skills(repos)
    try:
        used = inventory.usage(read_sent())
    except Exception:
        used = {}
    return {"repos": repos, "by_group": by_group, "skills": rows, "used": used}


def node(nid: str, text: str, kind: str, *, second: str = "", third: str = "", children=None, **extra) -> dict:
    """나무 한 줄의 설계 — 같은지 견줘 보고 달라졌을 때만 다시 그린다."""
    return {"id": nid, "cols": [text, second, third], "data": {"kind": kind, "id": nid, **extra},
            "children": children or []}


def short_name(name: str) -> str:
    """분류로 이미 알 수 있는 앞머리는 뺀다(온 이름은 풍선과 찾기에)."""
    return SKILL_PREFIX.sub("", name)


def skill_tip(skill: dict, rows: list[dict]) -> str:
    tip = f"{skill['name']}\n{skill['desc']}"
    return f"{tip}\n저장소: {skill['repo']}" if len({s["repo"] for s in rows}) > 1 else tip


def skill_line(skill: dict, used: dict) -> str:
    who = ", ".join(f"{n} {d}" for n, d in used.get(skill["dir"], []))
    return f"{short_name(skill['name'])} — {skill['what']}" + (f"  · {who}" if who else "")


# ── 화면 ────────────────────────────────────────────────────────────────
from PySide6.QtCore import QEvent, QSettings, Qt, QThreadPool, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QBrush, QColor, QCursor, QDesktopServices  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

ROLE = Qt.ItemDataRole.UserRole


class AskDialog(QDialog):
    """새 일 맡기기 — 누구에게 · 어느 프로젝트 · 참고할 스킬 · 부탁할 말과 파일."""

    def __init__(self, tab, preset: dict):
        super().__init__(tab)
        self.tab, self.preset = tab, preset
        job = preset.get("job", "")
        self.setWindowTitle(f"새 일 맡기기 — {job}" if job else "새 일 맡기기")
        self.resize(520, 520)
        self.files: list[str] = []
        self.zips: list[str] = []
        self.skills: list[dict] = list(preset.get("skills") or [])
        self._job = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("누구에게"))
        self.who = QComboBox()
        layout.addWidget(self.who)
        layout.addWidget(QLabel("프로젝트"))
        self.project = QComboBox()
        layout.addWidget(self.project)
        layout.addWidget(QLabel("참고할 스킬"))
        self.skill_search = QLineEdit()
        self.skill_search.setPlaceholderText("스킬 이름·설명으로 찾아 고르기" if tab.lib else "스킬 읽는 중…")
        self.skill_search.textChanged.connect(self.find_skills)
        self.skill_search.returnPressed.connect(lambda: self.add_skill(self.matches.item(0)))
        layout.addWidget(self.skill_search)
        self.matches = QListWidget()
        self.matches.setMaximumHeight(110)
        self.matches.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)   # 긴 설명은 말줄임, 온 글은 풍선에
        self.matches.itemClicked.connect(self.add_skill)
        self.matches.itemActivated.connect(self.add_skill)
        self.matches.hide()
        layout.addWidget(self.matches)
        self.chips = QVBoxLayout()
        layout.addLayout(self.chips)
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
        self.preview, self.warning, self.error = QLabel(""), QLabel(""), QLabel("")
        for label in (self.preview, self.warning, self.error):
            label.setWordWrap(True)
            layout.addWidget(label)
        box = QDialogButtonBox()
        self.send = box.addButton("보내기", QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton("그만두기", QDialogButtonBox.ButtonRole.RejectRole)
        box.accepted.connect(self.try_send)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        for button in self.findChildren(QPushButton):   # 스킬 찾기에서 Enter 가 '보내기'를 누르지 않게
            button.setAutoDefault(False)
            button.setDefault(False)
        self.fill_who()
        self.who.currentIndexChanged.connect(self.fill_projects)
        self.fill_projects()
        self.draw_skills()
        self.text.setFocus()

    def fill_who(self) -> None:
        """쉬는 계정 먼저, ⏸ 는 까닭을 붙여 맨 뒤에(못 고름)."""
        mgr, tab = self.tab.mgr, self.tab
        keys = [k for k in mgr.profiles if not mgr.is_memo(k)
                and (k == self.preset.get("key") or not mgr.is_claude_excluded(k))]
        rest = [r["key"] for g in mgr.group_names() for r in mgr.idle_accounts(g)]
        paused = {k for k in keys if mgr.is_hard_pause(k)}
        order = sorted(keys, key=lambda k: (k in paused, rest.index(k) if k in rest else len(rest)))
        for key in order:
            label = (mgr.profiles[key], mgr.group_of(key), tab.account_state(key))
            self.who.addItem(" · ".join(x for x in label if x), key)
            if key in paused:
                self.who.model().item(self.who.count() - 1).setEnabled(False)
        want = self.preset.get("key")
        if want not in order or want in paused:
            free = [k for k in order if k not in paused]
            mine = self.skills[0]["repo"] if self.skills else ""   # 고른 스킬의 저장소를 쓰는 계정 먼저
            want = next((k for k in free if mine in self.repos_of(k)), free[0] if free else None)
        self.who.setCurrentIndex(order.index(want) if want in order else -1)

    def key(self) -> str:
        key = self.who.currentData()
        return "" if not key or self.tab.mgr.is_hard_pause(key) else key

    def repos_of(self, key: str) -> list[str]:
        return (self.tab.lib or {}).get("by_group", {}).get(self.tab.mgr.group_of(key) or "", [])

    def fill_projects(self, *_) -> None:
        mgr, key = self.tab.mgr, self.who.currentData()
        self.project.clear()
        if not key:
            return
        want = self.preset.get("project", "") if key == self.preset.get("key") else ""
        chosen = 0
        for row in inventory.projects(mgr.cfg, mgr.sid(key)):
            if row["doubt"] and row["pid"] != self.preset.get("pid"):
                continue
            name = row["title"]
            if want and any(_same(want, n) for n in (row["title"], *row["aliases"])):
                name, chosen = want, self.project.count()
            self.project.addItem(name, row["pid"])
        if self.project.count():
            self.project.setCurrentIndex(chosen)
        self.update_preview()

    def find_skills(self, text: str) -> None:
        self.matches.clear()
        have = {s["dir"] for s in self.skills}   # 같은 폴더 이름은 zip 이름이 겹쳐 하나만
        rows = (self.tab.lib or {}).get("skills", [])
        found = inventory.find(text, rows, ("name", "dir", "what", "desc", "summary", "category")) if text.strip() else []
        for skill in [s for s in found if s["dir"] not in have][:8]:
            item = QListWidgetItem(f"{short_name(skill['name'])} — {skill['what']}")
            item.setToolTip(skill_tip(skill, rows))
            item.setData(ROLE, skill)
            self.matches.addItem(item)
        self.matches.setVisible(self.matches.count() > 0)

    def add_skill(self, item) -> None:
        if item:
            self.skills.append(item.data(ROLE))
            self.skill_search.clear()
            self.draw_skills()

    def remove_skill(self, skill_id: str) -> None:
        self.skills = [s for s in self.skills if s["id"] != skill_id]
        self.draw_skills()

    def draw_skills(self) -> None:
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        for skill in self.skills:
            chip = QPushButton(f"{skill['name']}  ✕")
            chip.setAutoDefault(False)
            chip.setToolTip("누르면 뺍니다")
            chip.clicked.connect(lambda _=False, i=skill["id"]: self.remove_skill(i))
            self.chips.addWidget(chip)
        self.update_preview()

    def reference(self) -> tuple[str, list[dict]]:
        """(앞에 붙일 말, zip 으로 붙일 스킬). 받는 계정 그룹의 저장소에 있는 것은 글만."""
        if not self.skills:
            return "", []
        mine = self.repos_of(self.who.currentData() or "")
        marked = [{**s, "repo": "" if s["repo"] in mine else s["repo"] or "?"} for s in self.skills]
        text, other = inventory.reference(marked, "")
        ids = {s["id"] for s in other}
        return text, [s for s in self.skills if s["id"] in ids]

    def update_preview(self) -> None:
        text = self.reference()[0]
        self.preview.setText(f"이렇게 붙습니다: {text}" if text else "")
        self.warning.setText("학생 이름·기록은 글에 넣지 마세요" if any(s["category"] == STUDENT for s in self.skills) else "")
        self.preview.setVisible(bool(text))
        self.warning.setVisible(bool(self.warning.text()))

    def message(self) -> str:
        body = self.text.toPlainText().strip()
        prefix = self.reference()[0]
        return f"{prefix}\n\n{body}" if prefix and body else body

    def target(self) -> dict:
        key = self.key()
        return {"key": key, "project": self.project.currentText(), "pid": self.project.currentData(),
                "name": self.tab.mgr.profiles.get(key, key)}

    def try_send(self) -> None:
        """보낼 수 있는지 보고, zip 이 필요하면 뒤 스레드에서 만든 뒤 닫는다(실패하면 글을 둔 채 까닭만)."""
        why = ("부탁할 일을 적어 주세요." if not self.text.toPlainText().strip() else
               "보낼 수 있는 계정을 골라 주세요." if not self.key() else
               "이 계정의 프로젝트를 아직 모릅니다. 그 창에서 프로젝트를 한 번 열어 주세요."
               if not self.project.currentData() else "")
        self.error.setText(why)
        if why:
            return
        need = self.reference()[1]
        self.zips = []
        if not need:
            self.accept()
            return
        self.send.setEnabled(False)
        self.error.setText("붙일 파일 만드는 중…")

        def work() -> list[str]:
            folder = Path(tempfile.mkdtemp(prefix="skill-send-"))
            return [str(inventory.pack(s, folder)) for s in need]
        self._closed = False
        self._job = self.tab.run_background(work, self.packed)

    def done(self, code: int) -> None:
        self._closed = True
        super().done(code)

    def packed(self, result) -> None:
        ok, zips, exc, _ms = result
        if self._closed:   # 만드는 동안 그만두었으면 보내지 않는다
            return
        self.send.setEnabled(True)
        if not ok:
            self.error.setText(f"파일을 만들지 못해 보내지 않았습니다 — {exc}")
            return
        self.zips = zips
        self.accept()

    def pick_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "붙일 파일")
        if names:
            self.files = names
            self.file_label.setText(", ".join(Path(n).name for n in names))


class SpecialtyTab(QWidget):
    OPEN_WAIT = 90   # 닫힌 창을 연 뒤 뜨기를 기다리는 초
    exported = Signal(int, int)   # 드라이브에 담는 중 (몇 번째, 모두) — 뒤 스레드에서 보냄

    def __init__(self, mgr, api):
        """api = chrome_profiles 모듈(activate·page_url 등) — 서로 import 하지 않게 넘겨받는다."""
        super().__init__(mgr)
        self.mgr, self.api = mgr, api
        self._sig = None
        self._doc_rows = None   # 담당 표 — 5초마다 파일을 읽지 않게, 탭을 열 때만 다시
        self._building = False
        self._query, self._before = "", 0   # 지금 그려진 찾기 글 · 찾기 전에 보던 자리
        self.lib: dict | None = None
        self.lib_error = ""
        self._loading = False
        self._loaded_at = 0.0
        self._jobs: set = set()
        self._told = False
        opened = QSettings("MySkills", "ChromeProfilesManager").value("specialty_open")
        self.opened = {"s:jobs"} if opened is None else {opened} if isinstance(opened, str) else set(opened)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.search = QLineEdit()
        self.search.setPlaceholderText("찾기 — 일·프로젝트·스킬·계정")
        self.search.textChanged.connect(lambda _t: self.refresh())
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["일 · 프로젝트 · 스킬", "창", "상태"])
        self.tree.setIndentation(16)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2):
            self.tree.header().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self.open_item(item))
        self.tree.itemExpanded.connect(lambda item: self.remember(item, True))
        self.tree.itemCollapsed.connect(lambda item: self.remember(item, False))
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        self.tree.installEventFilter(self)
        layout.addWidget(self.tree)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.hide()
        layout.addWidget(self.note)
        buttons = []
        for pair in ((("열기", self.open_selected), ("새 일 맡기기…", self.assign_selected)),
                     (("드라이브에 담기", self.export_drive), ("더 보기 ▾", self.show_more))):
            line = QHBoxLayout()
            for text, fn in pair:
                b = QPushButton(text)
                b.clicked.connect(lambda _=False, f=fn: f())
                line.addWidget(b)
                buttons.append(b)
            layout.addLayout(line)
        self.drive_button = buttons[2]
        buttons[3].setToolTip("담당 표 고치기 · 전체 프로젝트 · 스킬 다시 읽기")
        self.exported.connect(lambda i, n: self.drive_button.setText(f"담는 중 {i}/{n}"))
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.refresh)

    # ── 뒤 스레드 ──
    def run_background(self, fn, done):
        job = self.api.BackgroundCall(fn)
        job.setAutoDelete(False)
        self._jobs.add(job)
        job.signals.finished.connect(done)
        job.signals.finished.connect(lambda _r, j=job: self._jobs.discard(j))
        QThreadPool.globalInstance().start(job)
        return job

    def repo_args(self) -> tuple[dict[str, str], Path]:
        names = set(self.mgr.group_names())
        return ({g: str(r) for g, r in self.mgr.cfg.get("group_repos", {}).items() if r and g in names},
                Path(self.api.REPOS_ROOT))

    def load_library(self) -> None:
        if self._loading:
            return
        self._loading, self.lib_error = True, ""
        args = self.repo_args()
        self.run_background(lambda: read_library(*args), self._loaded)
        self.refresh()

    def _loaded(self, result) -> None:
        ok, value, exc, _ms = result
        self._loading = False
        self._loaded_at = time.monotonic()
        if ok:
            self.lib = value
        else:
            self.lib_error = str(exc) or type(exc).__name__
        self.refresh()
        if ok and not self._told:
            self._told = True
            accounts, projects = self.account_counts()
            self.api.confirm_signal(254, f"담당·스킬 탭: 담당 {len(self.rows())} · 계정 {accounts} · "
                                         f"프로젝트 {projects} · 스킬 {len(value['skills'])}", cooldown=0)

    # ── 보기 ──
    def rows(self) -> list[dict]:
        mgr, out = self.mgr, []
        if self._doc_rows is None:
            self._doc_rows = load()
        for row in self._doc_rows:
            key = find_key(row, mgr.profiles, mgr.cfg.get("project_ids", {}), mgr.local_key)
            sid = mgr.sid(key) if key else ""
            pid = project_id(row, mgr.cfg.get("project_ids", {}).get(sid))
            if not key:
                state = "이 PC 에 없음"
            elif pause := mgr.pause_text(key, datetime.now()):
                state = pause
            elif row["project"] and not pid:
                state = "프로젝트 주소 모름"
            else:
                state = self.account_state(key)
            out.append({**row, "key": key, "pid": pid, "state": state,
                        "chats": recent_chats(row, mgr.cfg.get("chat_history", {}).get(sid))})
        return out

    def account_state(self, key: str) -> str:
        pause = self.mgr.pause_text(key, datetime.now())
        return pause or ("열림" if any(st["key"] == key for st in self.mgr.windows.values()) else "닫힘")

    def accounts(self) -> list[tuple[str, list[dict]]]:
        """[(그룹, [{sid, key, name, projects}])] — 매니저 그룹 순서, 묶지 않은 것은 '기타', 다른 PC 계정(그룹 '')은 맨 끝."""
        mgr = self.mgr

        def account(sid: str, key: str, name: str) -> dict:
            return {"sid": sid, "key": key, "name": name, "projects": inventory.projects(mgr.cfg, sid)}
        groups, done = [], set()
        for group in mgr.group_names():
            keys = [k for k in mgr.group_profile_keys(group) if k in mgr.profiles]
            done.update(keys)
            groups.append((group, [account(mgr.sid(k), k, mgr.profiles[k]) for k in keys]))
        rest = [k for k in mgr.profiles if k not in done and not mgr.is_memo(k)]
        groups.append(("기타", [account(mgr.sid(k), k, mgr.profiles[k]) for k in rest]))
        local = {mgr.sid(k) for k in mgr.profiles}
        away = [account(sid, "", mgr.work_label(sid)) for sid in mgr.cfg.get("project_ids", {})
                if sid not in local and not sid.startswith(("memo:", "group:", "@"))]
        groups.append(("", [a for a in away if a["projects"]]))
        return [(g, a) for g, a in groups if a]

    def account_counts(self) -> tuple[int, int]:
        every = [a for _g, accounts in self.accounts() for a in accounts]
        return len(every), sum(not p["doubt"] for a in every for p in a["projects"])

    def job_section(self, rows: list[dict], query: str) -> dict | None:
        if query:
            items = [{**r, "name": r["job"], "title": r["name"], "talk": [c["title"] for c in r["chats"]]} for r in rows]
            hit = {i["name"] for i in inventory.find(query, items, ("name", "title", "project", "note", "talk"))}
            rows = [r for r in rows if r["job"] in hit]
            if not rows:
                return None
        kids = []
        for row in rows:
            talks = [node(f"chat:{row['job']}:{c['url']}", c["title"], "chat", second=c["seen"][5:16].replace("T", " "),
                          third=c["status"], row=row, url=c["url"]) for c in row["chats"]]
            item = node(f"job:{row['job']}", row["job"], "job", second=row["name"], third=row["state"],
                        children=talks, row=row, hit=True)
            item["tip"] = f"{row['note']}\n프로젝트: {row['project'] or '아직 없음'}"
            item["open"] = True
            kids.append(item)
        if not rows:
            kids = [node("none:jobs", "담당 표를 읽지 못했습니다", "none")]
        return node("s:jobs", f"담당 일 {len(rows)}", "section", children=kids)

    def project_section(self, query: str) -> dict | None:
        total, groups, away = 0, [], None
        for group, accounts in self.accounts():
            nodes = []
            for acc in accounts:
                sid, key, name = acc["sid"], acc["key"], acc["name"]
                good = [p for p in acc["projects"] if not p["doubt"]]
                doubt = [p for p in acc["projects"] if p["doubt"]]
                named = False
                if query:
                    named = bool(inventory.find(query, [{"name": name, "group": group}], ("name", "group")))
                    if not named:
                        items = [{**p, "name": p["title"], "account": name} for p in good]
                        good, doubt = inventory.find(query, items, ("name", "aliases", "account")), []
                        if not good:
                            continue
                total += len(good)

                def project(p: dict, hit: bool) -> dict:
                    return node(f"p:{sid}:{p['pid']}", p["title"], "project", second=p["seen"][5:10],
                                third=f"대화 {p['chats']}", key=key, account=name, pid=p["pid"],
                                project=p["title"], hit=hit)
                kids = [project(p, True) for p in good]
                if doubt:
                    fold = node(f"d:{sid}", f"대화 제목이 섞인 듯 {len(doubt)}", "fold",
                                children=[project(p, False) for p in doubt])
                    fold["gray"] = True
                    kids.append(fold)
                nodes.append(node(f"a:{sid}", name, "account", third=self.account_state(key) if key else "",
                                  children=kids, key=key, account=name, hit=named))
            if not nodes:
                continue
            if group:
                groups.append(node(f"g:{group}", group, "fold", children=nodes))
            else:
                away = node("away", f"다른 PC 의 계정 {len(nodes)}", "fold", children=nodes)
        kids = groups + ([away] if away else [])
        if query and not kids:
            return None
        return node("s:proj", f"계정별 프로젝트 {total}", "section", children=kids)

    def skill_section(self, query: str) -> dict | None:
        every = rows = (self.lib or {}).get("skills", [])
        if query:
            rows = inventory.find(query, rows, ("name", "dir", "what", "desc", "summary", "category"))
        used = (self.lib or {}).get("used", {})
        cats: dict[str, list[dict]] = {}
        for skill in rows:
            item = node(f"k:{skill['id']}", skill_line(skill, used), "skill", skill=skill, hit=True)
            item["tip"] = skill_tip(skill, every)
            item["span"] = True   # 좁은 폭에서도 이름과 설명이 보이게 세 칸을 다 씀
            cats.setdefault(skill["category"], []).append(item)
        order = [c for c in inventory.CATEGORY_ORDER if c in cats] + sorted(set(cats) - set(inventory.CATEGORY_ORDER))
        kids = [node(f"c:{c}", f"{c} {len(cats[c])}", "fold", children=cats[c]) for c in order]
        state = []
        if self.lib_error:
            state = [node("retry", f"읽지 못했습니다: {self.lib_error} — 다시(두 번 누르기)", "retry")]
            state[0]["span"] = True
        elif self.lib is None:
            state = [node("loading", "읽는 중…", "none")]
        if query and not kids:
            return None
        title = f"스킬 {len(rows)}" if self.lib else "스킬"
        return node("s:skill", title, "section", children=state + kids)

    def set_active(self, on: bool) -> None:
        if not on:
            self.timer.stop()
            return
        if not self.timer.isActive():
            self._doc_rows = None
            if self.lib is None or time.monotonic() - self._loaded_at > RELOAD_SEC:
                self.load_library()
        self.refresh()
        self.timer.start()

    def refresh(self) -> None:
        rows = self.rows()
        query = self.search.text().strip()
        sections = [s for s in (self.job_section(rows, query), self.project_section(query),
                                self.skill_section(query)) if s]
        if query and not sections:
            sections = [node("none", f"'{query}' 없음", "none")]
        sig = repr((query, sections))
        if sig == self._sig:   # 같으면 다시 그리지 않는다(고른 줄·펼침 유지)
            return
        self._sig = sig
        chosen, scroll = (self.current() or {}).get("id"), self.tree.verticalScrollBar().value()
        if query != self._query:   # 새 찾기는 맨 위부터, 지우면 전에 보던 자리로(ISSUE-254)
            if not self._query:
                self._before = scroll
            scroll = 0 if query else self._before
            self._query = query
        self._building = True
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        for section in sections:
            self.add_node(self.tree.invisibleRootItem(), section, query, chosen)
        self.tree.setUpdatesEnabled(True)
        self.tree.doItemsLayout()   # 줄 자리를 먼저 잡아야 아래쪽 자리도 되돌아간다
        self.tree.verticalScrollBar().setValue(scroll)
        self._building = False
        self.api.confirm_signal(154, f"담당 탭 {len(rows)}개 · 프로젝트 찾음 {sum(bool(r['pid']) for r in rows)}개")

    def add_node(self, parent, spec: dict, query: str, chosen) -> None:
        item = QTreeWidgetItem(spec["cols"])
        item.setData(0, ROLE, spec["data"])
        item.setToolTip(0, spec.get("tip") or spec["cols"][0])
        if spec.get("gray"):
            item.setForeground(0, QBrush(QColor("#888888")))
        parent.addChild(item)
        if spec.get("span"):
            item.setFirstColumnSpanned(True)
        for child in spec["children"]:
            self.add_node(item, child, query, chosen)
        item.setExpanded(bool(query) or spec.get("open", False) or spec["id"] in self.opened)
        if spec["id"] == chosen:
            self.tree.setCurrentItem(item)

    def remember(self, item, opened: bool) -> None:
        """펼친 줄은 이 PC 에 남긴다. 찾는 동안·다시 그리는 동안의 펼침은 남기지 않는다."""
        data = item.data(0, ROLE)
        if self._building or self.search.text().strip() or not data or data["kind"] == "job":
            return
        (self.opened.add if opened else self.opened.discard)(data["id"])
        QSettings("MySkills", "ChromeProfilesManager").setValue("specialty_open", sorted(self.opened))

    def current(self) -> dict | None:
        item = self.tree.currentItem()
        return item.data(0, ROLE) if item else None

    # ── 찾기 ──
    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def first_hit(self):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop(0)
            if (item.data(0, ROLE) or {}).get("hit"):
                return item
            stack[:0] = [item.child(i) for i in range(item.childCount())]
        return None

    def eventFilter(self, obj, event) -> bool:
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            return super().eventFilter(obj, event)
        key = event.key()
        enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if not (enter or (obj is self.search and key in (Qt.Key.Key_Down, Qt.Key.Key_Escape))):
            return super().eventFilter(obj, event)
        if kind == QEvent.Type.ShortcutOverride:   # 창 단축키보다 먼저 받는다
            event.accept()
            return True
        if obj is self.tree:
            self.open_item(self.tree.currentItem())
        elif key == Qt.Key.Key_Escape:
            self.search.clear()
        elif item := self.first_hit():
            self.tree.setCurrentItem(item)
            if enter:
                self.assign_selected()
            else:
                self.tree.setFocus()
        return True

    # ── 열기 ──
    def open_selected(self) -> None:
        self.open_item(self.tree.currentItem())

    def open_item(self, item) -> None:
        data = item.data(0, ROLE) if item else None
        if not data:
            return
        kind = data["kind"]
        if kind in ("section", "fold"):
            item.setExpanded(not item.isExpanded())
        elif kind == "retry":
            self.load_library()
        elif kind == "skill":
            self.open_skill(data["skill"])
        elif kind in ("account", "project"):
            if not data["key"]:
                QMessageBox.information(self, "담당·스킬", f"{data['account']} 프로필이 이 PC 에 없습니다.")
            elif kind == "account":
                self.mgr.open_profiles([data["key"]], force_new=False)
            else:
                self.open_project({"key": data["key"], "pid": data["pid"]})
        elif kind in ("job", "chat"):
            self.open_job(data["row"], data.get("url"))

    def open_job(self, row: dict, url: str | None) -> None:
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

    def open_skill(self, skill: dict) -> None:
        path = Path(skill["path"]) / skill["dir"] / "SKILL.md"
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.say("이 PC 의 작업 폴더에는 아직 없는 스킬입니다. 저장소를 최신으로 받아 주세요.")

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
        data = self.current() or {}
        kind, preset = data.get("kind"), {}
        if kind in ("job", "chat"):
            row = data["row"]
            if not row["pid"]:
                why = "이 PC 에 그 프로필이 없습니다." if not row["key"] else \
                    f"'{row['project']}' 프로젝트 주소를 아직 모릅니다. 그 창에서 프로젝트를 한 번 열어 주세요." if row["project"] else \
                    "아직 프로젝트가 없습니다. [열기]로 쓰던 대화를 열어 이어 가세요."
                QMessageBox.information(self, "새 일 맡기기", why)
                return
            preset = {"key": row["key"], "project": row["project"], "pid": row["pid"], "job": row["job"]}
        elif kind in ("account", "project"):
            if not data["key"]:
                QMessageBox.information(self, "새 일 맡기기", "이 PC 에 그 프로필이 없습니다.")
                return
            preset = {"key": data["key"], "project": data.get("project", ""), "pid": data.get("pid", "")}
        elif kind == "skill":
            preset = {"skills": [data["skill"]]}
        key = preset.get("key")
        if key and self.mgr.is_hard_pause(key):
            QMessageBox.information(self, "새 일 맡기기",
                                    f"{self.mgr.profiles.get(key, key)} 창은 지금 사용량이 찼습니다.\n{self.account_state(key)}")
            return
        self.ask(preset)

    def ask(self, preset: dict) -> None:
        if self.lib is None:
            self.load_library()
        dialog = AskDialog(self, preset)
        if not (dialog.exec() and dialog.text.toPlainText().strip()):
            return
        title = dialog.text.toPlainText().strip().splitlines()[0][:30]   # 대화 이름은 붙인 말이 아니라 선생님 글로
        self.assign(dialog.target(), dialog.message(), dialog.files + dialog.zips, title,
                    [s["name"] for s in dialog.skills])

    def assign(self, row: dict, text: str, files: list[str], title: str = "", skills: list[str] | None = None) -> None:
        title = title or text.splitlines()[0][:30]
        group = self.mgr.group_of(row["key"]) or ""
        hwnd = self.window_of(row["key"])

        def sent() -> None:
            if skills:
                name = self.mgr.profiles.get(row["key"], row["key"])
                self.api.confirm_signal(254, f"스킬 붙여 맡김: {', '.join(skills)} → {name}", cooldown=0)
        if hwnd:
            self.mgr.run_assign(hwnd, group, title, title, text, True, project=row["project"], files=files)
            if getattr(self.mgr, "_last_assign_ok", False):
                sent()
            return
        self.open_project(row)
        until = time.monotonic() + self.OPEN_WAIT

        def check() -> None:
            opened = self.window_of(row["key"])
            if opened:
                extra = {"on_sent": sent} if skills else {}
                self.mgr.wait_new_chat(opened, group, title, text, row["project"], files, **extra)
            elif time.monotonic() < until:
                QTimer.singleShot(2000, check)
            else:   # 적은 글을 잃지 않게 할 일로
                self.mgr.defer_assign_message(0, group, text)
        QTimer.singleShot(2000, check)

    # ── 스킬 파일 ──
    def say(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def export_drive(self) -> None:
        """모든 스킬을 구글 드라이브 '스킬 모음'에(묻지 않고 바로)."""
        if not self.drive_button.isEnabled():
            return
        self.drive_button.setEnabled(False)
        self.drive_button.setText("담는 중…")
        self.say("")
        args, lib, progress = self.repo_args(), self.lib, self.exported

        def work():
            folder = inventory.drive_folder()
            if folder is None:
                return None
            rows = (lib or read_library(*args))["skills"]
            return inventory.export(rows, folder, lambda i, n, _name: progress.emit(i, n))
        self.run_background(work, self._exported)

    def _exported(self, result) -> None:
        ok, value, exc, _ms = result
        self.drive_button.setEnabled(True)
        self.drive_button.setText("드라이브에 담기")
        if not ok:
            self.say(f"드라이브에 담지 못했습니다 — {exc}")
        elif value is None:
            self.say("구글 드라이브가 이 PC 에 연결돼 있지 않습니다")
        else:
            new, same, failed = value["new"], value["same"], value["failed"]
            text = f"스킬 {new + same}개 담음(새로 {new} · 그대로 {same})"
            if failed:
                text += f" · 못 담음 {len(failed)}({failed[0][0]}: {failed[0][1]})"
            self.say(text)
            if new + same:
                self.api.confirm_signal(254, f"스킬 드라이브에 담음: 새로 {new} · 그대로 {same}", cooldown=0)

    def make_file(self, skill: dict) -> None:
        """다른 계정에 넣을 수 있게 zip 하나를 만들고 그 폴더를 연다."""
        def work() -> str:
            folder = Path.home() / "Downloads" / "스킬 파일"
            folder.mkdir(parents=True, exist_ok=True)
            return str(inventory.pack(skill, folder).parent)

        def done(result) -> None:
            ok, folder, exc, _ms = result
            if ok:
                self.say(f"{skill['name']} 파일을 만들었습니다 — 열린 폴더에서 끌어다 넣으세요")
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
            else:
                self.say(f"파일을 만들지 못했습니다 — {exc}")
        self.run_background(work, done)

    # ── 그 밖 ──
    def edit_doc(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOC)))

    def more_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction("담당 표 고치기", self.edit_doc)
        menu.addAction("전체 프로젝트…", self.mgr.manage_project_ids)
        menu.addAction("스킬 다시 읽기", self.load_library)
        return menu

    def show_more(self) -> None:
        self.more_menu().exec(QCursor.pos())

    def item_menu(self, data: dict) -> QMenu:
        menu = QMenu(self)   # 메뉴가 떠 있는 동안 다시 그려질 수 있어 줄 대신 자료를 쥔다
        if data["kind"] == "skill":
            skill = data["skill"]
            menu.addAction("이 스킬로 새 일 맡기기…", lambda: self.ask({"skills": [skill]}))
            menu.addAction("SKILL.md 열기", lambda: self.open_skill(skill))
            menu.addAction("파일로 만들기(다른 계정에 넣을 때)…", lambda: self.make_file(skill))
            return menu
        menu.addAction("열기", self.open_selected)
        menu.addAction("새 일 맡기기…", self.assign_selected)
        guide = data["row"]["guide"] if "row" in data else ""
        if guide:
            menu.addAction("지침 원본 열기", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOC.parent / guide))))
        return menu

    def show_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        data = item.data(0, ROLE) if item else None
        if not data or data["kind"] not in ("job", "chat", "account", "project", "skill"):
            return
        self.tree.setCurrentItem(item)
        self.item_menu(data).exec(self.tree.viewport().mapToGlobal(pos))
