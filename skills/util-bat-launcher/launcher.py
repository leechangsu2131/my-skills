"""스킬 실행기 — my-skills 의 모든 .bat/.cmd 를 한 창에 모아 더블클릭으로 실행한다.

실행: 실행.bat 더블클릭 (처음 한 번 '바탕화면 바로가기' 를 눌러 두면 다음부터는 바탕화면에서)
목록: python launcher.py --list   (화면 없이 찾은 파일만 출력)
아침: python launcher.py --morning (아침 묶음을 한꺼번에 켜고 창 열기, 바탕화면 '아침 시작')
      python launcher.py --morning-check (화면 없이: 무엇을 켜고 무엇을 건너뛸지만 출력)

분야 → 스킬 → 실행 파일 순서로 보이고, 즐겨찾기·최근 실행은 맨 위에 따로 모인다.
실행은 탐색기에서 더블클릭한 것과 같다(그 bat 이 있는 폴더에서 실행).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

SKILL = "util-bat-launcher"
SKILLS = Path(__file__).resolve().parents[1]          # my-skills/skills
CONFIG = data_dir(SKILL) / "config.json"
SKIP_DIRS = {"node_modules", ".venv", "venv", "__pycache__", ".git", "scratch", "dist", "build", ".next"}
CATEGORY_ORDER = ["학교 행정", "학생 기록·평가", "수업·교사 도구", "홈페이지", "개인·생활", "공통 유틸"]
RECENT_MAX = 8
# 아침 묶음 기본값(교사 결정 2026-12-11: 9222 크롬은 봇 서버 없이, 하이클래스는 뺌). 설정의 "morning" 이 있으면 그것을 쓴다.
MORNING_DEFAULT = ["admin-edufine/launch_chrome_only.bat", "util-chrome-profiles/실행.bat",
                   "teacherlesson-assistant/실행_수업비서.bat"]


def load_cfg() -> dict:
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    for key in ("favorites", "recent", "ran"):   # ran: 한 번이라도 실행한 파일(처음 실행 확인을 다시 묻지 않음)
        cfg.setdefault(key, [])
    cfg.setdefault("morning", list(MORNING_DEFAULT))
    return cfg


def save_cfg(cfg: dict):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def skill_meta(skill_dir: Path) -> dict:
    """SKILL.md 앞머리에서 category·summary·status 만 간단히 읽는다."""
    meta = {"category": "기타", "summary": "", "status": ""}
    md = skill_dir / "SKILL.md"
    if md.is_file():
        head = read_text(md).split("\n---", 2)[0]
        for key in meta:
            m = re.search(rf"^\s*{key}:\s*(.+)$", head, re.M)
            if m:
                meta[key] = m.group(1).split("  #")[0].strip()
    return meta


def _useful(text: str) -> bool:
    """구분선(====, ───)·오류 안내·진행 표시가 아닌, 글자가 있는 설명인지."""
    text = text.strip().strip('"')
    letters = re.findall(r"[A-Za-z가-힣]", text)
    if len(letters) < 3 or text.startswith(("[", "(", "%")):
        return False
    return not re.search(r"(?i)error|fail|오류|실패|install|please|press any key|not found|찾지 못", text)


def bat_note(path: Path) -> str:
    """bat 안 첫 설명 줄을 짧게. title → rem/:: → echo 순서로 본다."""
    try:
        lines = [ln.strip().lstrip("@") for ln in read_text(path).splitlines()[:25]]
    except OSError:
        return ""
    patterns = (r"(?i)^title\s+(.+)", r"(?i)^(?:rem|::)\s*(.+)", r"(?i)^echo\s+(?!(?:off|on)\s*$)(.+)")
    for pattern in patterns:
        for line in lines:
            m = re.match(pattern, line)
            if m and _useful(m.group(1)):
                return m.group(1).replace("^", "").strip().strip('"').strip("─-= ")[:80]
    return ""


def scan() -> list[dict]:
    """[{"rel": 'skills 기준 경로', "skill": 스킬, "name": 스킬 안 경로, "note": 설명, "meta": {...}}]"""
    found = []
    for skill_dir in sorted(SKILLS.iterdir()):
        if not skill_dir.is_dir() or skill_dir.name.startswith(("_", ".")):
            continue
        meta = None
        for root, dirs, files in os.walk(skill_dir):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(files):
                if not name.lower().endswith((".bat", ".cmd")):
                    continue
                path = Path(root) / name
                meta = meta or skill_meta(skill_dir)
                found.append({"rel": path.relative_to(SKILLS).as_posix(), "skill": skill_dir.name,
                              "name": path.relative_to(skill_dir).as_posix(), "note": bat_note(path),
                              "meta": meta})
    return found


# ───── 실행 중인 것: skills 아래 bat·스크립트를 돌리는 프로세스(서버·매니저 등) ─────
RUN_EXE = {"python.exe", "pythonw.exe", "py.exe", "node.exe", "cmd.exe", "powershell.exe", "pwsh.exe"}
RUN_EXT = (".bat", ".cmd", ".py", ".pyw", ".js", ".mjs", ".ps1")
ABS_RE = re.compile(r"[A-Za-z]:\\[^\"<>|*?\r\n]+?\.(?:bat|cmd|pyw?|m?js|ps1)\b", re.I)


def _under_skills(path: Path) -> Path | None:
    try:
        p = path.resolve()
        p.relative_to(SKILLS)
        return p
    except (OSError, ValueError):
        return None


def _target(proc) -> Path | None:
    """이 프로세스가 돌리는 skills 아래 파일(bat·스크립트). 없으면 None.
    명령줄의 절대 경로 → 상대 경로는 그 프로세스의 작업 폴더 기준 → python·node 가 skills 안 폴더에서 돌면 그 폴더."""
    name = (proc.info["name"] or "").lower()
    cmd = proc.info["cmdline"] or []
    for m in ABS_RE.finditer(" ".join(cmd[1:])):
        hit = _under_skills(Path(m.group(0)))
        if hit:
            return hit
    if name not in ("python.exe", "pythonw.exe", "py.exe", "node.exe"):
        return None   # cmd·powershell 은 bat·ps1 경로가 명령줄에 있을 때만(편집기 터미널 같은 빈 셸은 빼기)
    try:
        cwd = Path(proc.cwd())
    except Exception:
        return None
    for arg in cmd[1:]:
        a = arg.strip().strip('"')
        if a.lower().endswith(RUN_EXT) and not Path(a).is_absolute():
            hit = _under_skills(cwd / a)
            if hit:
                return hit
    return _under_skills(cwd) if _under_skills(cwd) and _under_skills(cwd) != SKILLS.resolve() else None


def running() -> list[dict]:
    """[{"pid", "skill", "label", "since", "cmd", "children": [같은 모양]}] — 위에서 띄운 것이 위로(bat → 그 안의 python)."""
    import psutil
    from datetime import datetime
    me = {os.getpid()} | {p.pid for p in psutil.Process().parents()}
    found: dict[int, dict] = {}
    for proc in psutil.process_iter(["pid", "name"]):   # 이름으로 먼저 거름 — 모든 프로세스의 명령줄을 읽으면 20초 걸림
        try:
            if proc.info["pid"] in me or (proc.info["name"] or "").lower() not in RUN_EXE:
                continue
            proc.info.update(proc.as_dict(["ppid", "cmdline", "create_time"]))
            path = _target(proc)
        except (psutil.Error, OSError):
            continue
        if not path:
            continue
        rel = path.relative_to(SKILLS.resolve())
        skill = rel.parts[0]
        folder = (rel if path.is_dir() else rel.parent).as_posix()
        found[proc.info["pid"]] = {
            "pid": proc.info["pid"], "ppid": proc.info["ppid"], "skill": skill,
            "label": f"{skill} / {Path(*rel.parts[1:]).as_posix() or '(폴더)'}",
            "rel": rel.as_posix() if path.suffix.lower() in (".bat", ".cmd") else "", "dir": folder,
            "since": datetime.fromtimestamp(proc.info["create_time"]).strftime("%m-%d %H:%M"),
            "cmd": " ".join(proc.info["cmdline"] or [])[:300], "children": []}
    tops = []
    for item in sorted(found.values(), key=lambda x: x["since"]):
        parent = found.get(item["ppid"])
        (parent["children"] if parent else tops).append(item)
    return tops


def stop_tree(pid: int) -> str:
    """그 프로세스와 그 아래 프로세스를 모두 끈다(먼저 부드럽게, 3초 뒤에도 남으면 강제로)."""
    import psutil
    try:
        root = psutil.Process(pid)
        procs = root.children(recursive=True) + [root]
    except psutil.NoSuchProcess:
        return "이미 꺼져 있습니다."
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=3)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    return f"끔: 프로세스 {len(procs)}개"


# ───── 아침 묶음: 컴퓨터를 켜고 매일 켜는 것들을 한 번에 ─────
def bat_port(path: Path) -> int | None:
    """bat 이 크롬 원격 조종 포트를 여는 것이면 그 번호(9222 등)."""
    try:
        m = re.search(r"--remote-debugging-port=(\d+)", read_text(path))
    except OSError:
        return None
    return int(m.group(1)) if m else None


def port_open(port: int) -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def busy_dirs() -> set[str]:
    """지금 무언가 돌고 있는 skills 아래 폴더(skills 기준 경로)."""
    out: set[str] = set()

    def walk(items):
        for it in items:
            out.add(it["dir"])
            walk(it["children"])
    walk(running())
    return out


def morning_plan(rels: list[str]) -> list[tuple[str, str]]:
    """[(rel, "run" | 이유)] — 이미 켜진 것은 건너뛴다. 크롬 bat 은 포트로, 나머지는 같은 폴더에서 도는 프로세스로 본다."""
    busy = None
    plan = []
    for rel in rels:
        path = SKILLS / rel
        if not path.is_file():
            plan.append((rel, "파일 없음"))
            continue
        port = bat_port(path)
        if port:
            plan.append((rel, f"이미 켜짐(포트 {port})" if port_open(port) else "run"))
            continue
        if busy is None:
            try:
                busy = busy_dirs()
            except Exception:   # psutil 이 없으면 확인 없이 켠다
                busy = set()
        folder = Path(rel).parent.as_posix()
        plan.append((rel, "이미 켜짐" if any(d == folder or d.startswith(folder + "/") for d in busy) else "run"))
    return plan


def run_morning(cfg: dict) -> list[str]:
    """아침 묶음을 차례로 켜고, 줄마다 결과를 돌려준다."""
    import time
    lines = []
    for rel, what in morning_plan(cfg["morning"]):
        if what != "run":
            lines.append(f"건너뜀 {rel} — {what}")
            continue
        path = SKILLS / rel
        try:
            os.startfile(str(path), cwd=str(path.parent))   # 탐색기 더블클릭과 같게, 그 폴더에서
            lines.append(f"켬 {rel}")
            cfg["recent"] = [rel] + [r for r in cfg["recent"] if r != rel][:RECENT_MAX - 1]
            if rel not in cfg["ran"]:
                cfg["ran"].append(rel)
        except OSError as e:
            lines.append(f"실패 {rel} — {e}")
        time.sleep(1)   # 창이 한꺼번에 뜨며 서로 가리지 않게
    return lines


if __name__ == "__main__" and "--morning-check" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    for rel, what in morning_plan(load_cfg()["morning"]):
        print(f"{'켤 것' if what == 'run' else '건너뜀':6} {rel}" + ("" if what == "run" else f" — {what}"))
    sys.exit(0)

if __name__ == "__main__" and "--list" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    for entry in scan():
        print(f"{entry['rel']:70} {entry['note']}")
    sys.exit(0)

if __name__ == "__main__" and "--running" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")

    def _show(items, depth=0):
        for it in items:
            print(f"{'  ' * depth}{it['label']:60} PID {it['pid']:>6}  {it['since']}부터")
            _show(it["children"], depth + 1)
    _show(running())
    sys.exit(0)


# ───────────────────────── 화면 ─────────────────────────
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QBrush, QColor, QFont, QGuiApplication  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QHBoxLayout, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QStyle,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

ROLE = Qt.ItemDataRole.UserRole
PID_ROLE = Qt.ItemDataRole.UserRole + 1   # '실행 중' 줄의 프로세스 번호


class Launcher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("스킬 실행기")
        self.resize(900, 760)
        self.setWindowIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.cfg = load_cfg()

        self.search = QLineEdit()
        self.search.setPlaceholderText("찾기: 스킬·파일 이름·설명 (예: 나이스, 인쇄, 실행)")
        self.search.textChanged.connect(self.rebuild)
        morning = QPushButton("🌅 아침 시작")
        morning.setToolTip("아침 묶음을 한꺼번에 켠다(이미 켜진 것은 건너뜀). 묶음은 오른쪽 클릭 → 아침 묶음에 추가·빼기")
        morning.clicked.connect(self.morning)
        refresh = QPushButton("새로 고침")
        refresh.clicked.connect(self.reload)
        shortcut = QPushButton("바탕화면 바로가기")
        shortcut.setToolTip("바탕화면에 '스킬 실행기'와 '아침 시작' 바로가기를 만든다.")
        shortcut.clicked.connect(self.make_shortcut)
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(morning)
        top.addWidget(refresh)
        top.addWidget(shortcut)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["실행 파일", "설명"])
        self.tree.setColumnWidth(0, 380)
        self.tree.itemActivated.connect(self.on_activate)   # 더블클릭·Enter
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)

        box = QVBoxLayout()
        box.addLayout(top)
        box.addWidget(self.tree)
        central = QWidget()
        central.setLayout(box)
        self.setCentralWidget(central)
        self.statusBar().showMessage("더블클릭(또는 Enter)으로 실행 · 오른쪽 클릭: 즐겨찾기·폴더 열기·내용 보기 · ▶ 실행 중은 오른쪽 클릭 → 끄기")
        self.procs: list[dict] = []
        self.reload()
        self.search.setFocus()
        self.timer = QTimer(self)   # 실행 중인 것은 5초마다 다시 봄(바뀐 때만 목록을 새로 그림)
        self.timer.timeout.connect(self.refresh_running)
        self.timer.start(5000)

    # ───── 목록 ─────
    def reload(self, *_):
        self.entries = {e["rel"]: e for e in scan()}
        self.refresh_running(force=True)

    def refresh_running(self, *_, force: bool = False):
        try:
            procs = running()
        except Exception as e:   # psutil 이 없거나 읽기 실패 — 실행기 자체는 그대로 쓰게
            procs = []
            self.statusBar().showMessage(f"실행 중인 것을 읽지 못했습니다: {e}", 8000)
        sig = lambda ps: [(p["pid"], p["label"], sig(p["children"])) for p in ps]
        if not force and sig(procs) == sig(self.procs):
            return
        self.procs = procs
        scroll = self.tree.verticalScrollBar().value()
        self.rebuild()
        self.tree.verticalScrollBar().setValue(scroll)

    def matches(self, entry: dict, words: list[str]) -> bool:
        hay = " ".join([entry["rel"], entry["note"], entry["meta"]["summary"], entry["meta"]["category"]]).lower()
        return all(w in hay for w in words)

    def bat_item(self, entry: dict, label: str | None = None) -> QTreeWidgetItem:
        item = QTreeWidgetItem([label or entry["name"], entry["note"]])
        item.setData(0, ROLE, entry["rel"])
        item.setToolTip(0, str(SKILLS / entry["rel"]))
        if entry["rel"] in self.cfg["favorites"]:
            item.setText(0, "★ " + item.text(0))
        return item

    def header(self, text: str, note: str = "") -> QTreeWidgetItem:
        item = QTreeWidgetItem([text, note])
        font = QFont()
        font.setBold(True)
        item.setFont(0, font)
        return item

    def rebuild(self, *_):
        words = self.search.text().lower().split()
        shown = [e for e in self.entries.values() if self.matches(e, words)]
        self.tree.clear()

        def pinned(title: str, rels: list[str]):
            items = [self.bat_item(self.entries[r], f"{self.entries[r]['skill']} / {self.entries[r]['name']}")
                     for r in rels if r in self.entries and self.entries[r] in shown]
            if items:
                group = self.header(title)
                group.addChildren(items)
                self.tree.addTopLevelItem(group)

        def proc_item(p: dict) -> QTreeWidgetItem:
            more = len(p["children"])
            item = QTreeWidgetItem([p["label"], f"PID {p['pid']} · {p['since']}부터" + (f" · 안에서 {more}개" if more else "")])
            item.setData(0, PID_ROLE, p["pid"])
            item.setToolTip(0, p["cmd"])
            item.setForeground(0, QBrush(QColor("#1e6b3a")))
            item.addChildren([proc_item(c) for c in p["children"]])
            return item

        procs = [p for p in self.procs if all(w in (p["label"] + " " + p["cmd"]).lower() for w in words)]
        if procs:
            group = self.header(f"▶ 실행 중  ({len(procs)})", "skills 아래 bat·스크립트를 돌리는 프로세스 — 오른쪽 클릭 → 끄기")
            group.addChildren([proc_item(p) for p in procs])
            self.tree.addTopLevelItem(group)

        pinned("🌅 아침 묶음", self.cfg["morning"])
        pinned("★ 즐겨찾기", self.cfg["favorites"])
        pinned("🕘 최근 실행", [r for r in self.cfg["recent"] if r not in self.cfg["favorites"]])

        by_category: dict[str, dict[str, list[dict]]] = {}
        for entry in shown:
            by_category.setdefault(entry["meta"]["category"], {}).setdefault(entry["skill"], []).append(entry)
        order = CATEGORY_ORDER + sorted(c for c in by_category if c not in CATEGORY_ORDER)
        for category in order:
            if category not in by_category:
                continue
            skills = by_category[category]
            cat_item = self.header(f"{category}  ({sum(len(v) for v in skills.values())})")
            for skill, entries in sorted(skills.items()):
                meta = entries[0]["meta"]
                skill_item = QTreeWidgetItem([skill, meta["summary"]])
                skill_item.setToolTip(1, meta["summary"])
                if meta["status"] in ("보관",):
                    skill_item.setForeground(0, QBrush(QColor("gray")))
                skill_item.addChildren([self.bat_item(e) for e in entries])
                cat_item.addChild(skill_item)
            self.tree.addTopLevelItem(cat_item)
        self.tree.expandAll()
        self.setWindowTitle(f"스킬 실행기 — 실행 파일 {len(shown)}개")

    # ───── 실행·메뉴 ─────
    def on_activate(self, item, _column=0):
        rel = item.data(0, ROLE)
        if rel:
            self.run(rel)

    def run(self, rel: str):
        path = SKILLS / rel
        if not path.is_file():
            QMessageBox.warning(self, "스킬 실행기", f"파일이 없습니다:\n{path}")
            self.reload()
            return
        if rel not in self.cfg["ran"]:  # 처음 실행하는 파일은 한 번 묻는다(크롬 강제 종료·프린터 초기화 같은 것도 섞여 있음)
            box = QMessageBox(QMessageBox.Icon.Question, "스킬 실행기",
                              f"처음 실행하는 파일입니다.\n\n{rel}\n{self.entries.get(rel, {}).get('note', '')}\n\n실행할까요?",
                              parent=self)
            run = box.addButton("실행", QMessageBox.ButtonRole.AcceptRole)
            look = box.addButton("내용 먼저 보기", QMessageBox.ButtonRole.ActionRole)
            box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is look:
                self.show_file(path)
                return
            if box.clickedButton() is not run:
                return
            self.cfg["ran"].append(rel)
        try:
            os.startfile(str(path), cwd=str(path.parent))  # 탐색기 더블클릭과 같게, 그 폴더에서
        except OSError as e:
            QMessageBox.warning(self, "스킬 실행기", f"실행하지 못했습니다:\n{path}\n\n{e}")
            return
        self.cfg["recent"] = [rel] + [r for r in self.cfg["recent"] if r != rel][:RECENT_MAX - 1]
        self.save()
        self.statusBar().showMessage(f"실행: {rel}", 8000)
        scroll = self.tree.verticalScrollBar().value()   # 목록을 새로 그려도 보던 자리 유지
        self.rebuild()
        self.tree.verticalScrollBar().setValue(scroll)

    def show_file(self, path: Path):
        try:
            os.startfile("notepad.exe", arguments=f'"{path}"')
        except OSError as e:
            QMessageBox.warning(self, "스킬 실행기", f"메모장을 열지 못했습니다:\n{e}")

    def toggle_favorite(self, rel: str):
        favs = self.cfg["favorites"]
        favs.remove(rel) if rel in favs else favs.append(rel)
        self.save()
        self.rebuild()

    def toggle_morning(self, rel: str):
        bundle = self.cfg["morning"]
        bundle.remove(rel) if rel in bundle else bundle.append(rel)
        self.save()
        self.rebuild()

    def morning(self, *_):
        lines = run_morning(self.cfg)
        self.save()
        self.show_morning(lines)

    def show_morning(self, lines: list[str]):
        started = sum(ln.startswith("켬") for ln in lines)
        self.statusBar().showMessage(f"아침 시작: {started}개 켬 · " + " · ".join(
            f"{ln.split()[0]} {Path(ln.split()[1]).parent.name}" for ln in lines), 20000)
        self.refresh_running(force=True)

    def stop(self, item: QTreeWidgetItem):
        pid = item.data(0, PID_ROLE)
        n = item.childCount()
        ok = QMessageBox.question(self, "스킬 실행기", f"끌까요?\n\n{item.text(0)}\nPID {pid}" + (f" (안에서 돌아가는 {n}개도 함께)" if n else "")
                                  + "\n\n저장하지 않은 것이 있으면 사라질 수 있습니다.")
        if ok != QMessageBox.StandardButton.Yes:
            return
        self.statusBar().showMessage(stop_tree(pid), 8000)
        self.refresh_running(force=True)

    def menu(self, pos):
        item = self.tree.itemAt(pos)
        if item and item.data(0, PID_ROLE):
            menu = QMenu(self)
            menu.addAction("■ 끄기(그 아래 프로세스까지)", lambda: self.stop(item))
            menu.addAction("명령줄 복사", lambda: QGuiApplication.clipboard().setText(item.toolTip(0)))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        rel = item.data(0, ROLE) if item else None
        if not rel:
            return
        path = SKILLS / rel
        menu = QMenu(self)
        menu.addAction("실행", lambda: self.run(rel))
        menu.addAction("즐겨찾기 빼기" if rel in self.cfg["favorites"] else "즐겨찾기 추가",
                       lambda: self.toggle_favorite(rel))
        menu.addAction("아침 묶음에서 빼기" if rel in self.cfg["morning"] else "아침 묶음에 추가",
                       lambda: self.toggle_morning(rel))
        menu.addSeparator()
        menu.addAction("폴더 열기", lambda: os.startfile(str(path.parent)))
        menu.addAction("내용 보기(메모장)", lambda: self.show_file(path))
        menu.addAction("경로 복사", lambda: QGuiApplication.clipboard().setText(str(path)))
        if rel in self.cfg["recent"]:
            menu.addAction("최근 실행에서 지우기", lambda: (self.cfg["recent"].remove(rel), self.save(), self.rebuild()))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def save(self):
        save_cfg(self.cfg)

    def make_shortcut(self, *_):
        desktop = make_shortcuts()
        self.statusBar().showMessage(f"바탕화면에 만들었습니다: {desktop}\\스킬 실행기.lnk, 아침 시작.lnk", 10000)


def make_shortcuts() -> Path:
    """바탕화면에 '스킬 실행기'(창만)와 '아침 시작'(아침 묶음 켜고 창) 바로가기를 만든다."""
    import win32com.client
    shell = win32com.client.Dispatch("WScript.Shell")
    desktop = Path(shell.SpecialFolders("Desktop"))
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    for name, args, desc, icon in (
            ("스킬 실행기", "", "my-skills 의 bat 파일을 모아 실행", ""),
            ("아침 시작", " --morning", "9222 크롬·크롬 프로필·수업 비서 등 아침 묶음을 한꺼번에 켬(켜진 것은 건너뜀)",
             r"%SystemRoot%\System32\imageres.dll,-1023")):
        link = shell.CreateShortCut(str(desktop / f"{name}.lnk"))
        link.TargetPath = str(pythonw if pythonw.exists() else sys.executable)
        link.Arguments = f'"{Path(__file__).resolve()}"{args}'
        link.WorkingDirectory = str(Path(__file__).resolve().parent)
        link.Description = desc
        if icon:
            link.IconLocation = os.path.expandvars(icon)
        link.save()
    return desktop


def raise_other_window() -> bool:
    """다른 실행기 창이 이미 떠 있으면 앞으로 가져오고 True."""
    import win32con
    import win32gui
    found = []
    win32gui.EnumWindows(lambda h, _: found.append(h) if win32gui.IsWindowVisible(h)
                         and win32gui.GetWindowText(h).startswith("스킬 실행기") else None, None)
    for hwnd in found:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
    return bool(found)


def main():
    if "--make-shortcuts" in sys.argv:
        print(make_shortcuts())
        return
    lines = None
    if "--morning" in sys.argv:
        cfg = load_cfg()
        lines = run_morning(cfg)
        save_cfg(cfg)
        (data_dir(SKILL) / "morning_last.txt").write_text("\n".join(lines), encoding="utf-8")
        if raise_other_window():   # 실행기가 이미 떠 있으면 새 창 대신 그 창을 앞으로
            return
    import taskbar_id
    taskbar_id.use_own_button()     # 크롬 프로필 매니저(같은 pythonw)와 작업표시줄 단추를 따로
    app = QApplication(sys.argv)
    window = Launcher()
    icon_path = data_dir(SKILL) / "app_icon.ico"
    window.setWindowIcon(taskbar_id.make_icon(icon_path))
    if lines is not None:
        window.show_morning(lines)
    window.show()
    taskbar_id.mark_window(int(window.winId()), __file__, icon_path)
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:  # pythonw 는 콘솔이 없어 오류가 안 보이므로 창과 파일로 남긴다
        import ctypes
        import traceback
        log = data_dir(SKILL) / "error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        ctypes.windll.user32.MessageBoxW(0, f"시작하지 못했습니다.\n\n{traceback.format_exc()[-800:]}\n\n기록: {log}",
                                         "스킬 실행기", 0x10)
        raise
