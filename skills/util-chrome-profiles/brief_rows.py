"""지시서를 오른쪽 띠에 보일 줄로 바꾸고, 눌렀을 때의 흐름을 맡는다 (ISSUE-186).

파일·git 은 배경(`BriefCache.scan`)에서만 읽는다. 화면은 `snapshot()` 만 본다.
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path

import brief_run
import briefs

LIMIT = 2
DEAD_AFTER = 60.0     # 띄운 지 이만큼은 pid 가 없어도 '도중에 꺼짐'으로 보지 않는다
_ORDER = {"멈춤": 0, "검토 기다림": 1, "하는 중": 2, "대기": 3}   # 선생님이 볼 것부터
_STATUS_RE = re.compile(r"^\s*-?\s*\**상태\**\s*:\s*(.*)$", re.MULTILINE)
_ISSUE_RE = re.compile(r"^### ISSUE-(\d+)\b", re.MULTILINE)


def merged_issues(text: str) -> set[int]:
    """상태 줄이 있고 📌·🔵(아직 안 함)이 아닌 이슈 번호. 상태를 못 읽으면 끝난 것으로 치지 않는다."""
    out: set[int] = set()
    heads = list(_ISSUE_RE.finditer(text or ""))
    for i, head in enumerate(heads):
        body = text[head.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        status = _STATUS_RE.search(body)
        if status and status[1].strip() and "📌" not in status[1] and "🔵" not in status[1]:
            out.add(int(head[1]))
    return out


def runner_alive() -> bool:
    try:
        pid = int(brief_run.lock_path().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return brief_run.is_pid_alive(pid)


def main_repo(here: str | Path) -> Path | None:
    """이 파일이 든 저장소의 원래 폴더(`git worktree list` 첫 줄)."""
    try:
        done = subprocess.run(["git", "-C", str(here), "worktree", "list", "--porcelain"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=20,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    first = (done.stdout.splitlines() or [""])[0]
    return Path(first[len("worktree "):]) if done.returncode == 0 and first.startswith("worktree ") else None


def rows(items: list[dict], merged: set[int], alive: bool, repo: Path | None, now: float) -> list[dict]:
    out = []
    for item in items:
        state, title, note = item["state"], item["title"] or "지시서", item.get("note") or ""
        if state == "하는 중" and not alive and now - float(item.get("mtime") or now) >= DEAD_AFTER:
            state, note = "멈춤", "도중에 꺼짐"
        blocked = state == "대기" and bool(item.get("after")) and item["after"] not in merged
        tree, bad = None, ""
        if repo is not None:
            try:
                tree = briefs.tree_path(repo, item.get("branch") or "")
            except ValueError:
                bad = "지시서에 가지 이름(가지 `task/…`)이 없음"
        text = {"대기": f"지시서: {title}", "하는 중": f"하는 중: {title}",
                "검토 기다림": f"검토: {title}", "멈춤": f"멈춤: {title}"}[state]
        if blocked:
            text = f"… 앞 일 기다림({item['after']}) {title}"
        out.append({"path": item["path"], "title": title, "state": state, "note": note, "text": text,
                    "tree": tree, "tree_exists": bool(tree and tree.exists()), "problem": bad,
                    "clickable": state == "검토 기다림" or (state in ("대기", "멈춤") and not blocked),
                    "tooltip": " · ".join(x for x in (title, note, bad, Path(item["path"]).name) if x)})
    out.sort(key=lambda r: (_ORDER[r["state"]], not r["clickable"]))
    return out


class BriefCache:
    def __init__(self, folder: str | Path, issues_file: str | Path, here: str | Path, on_done=None) -> None:
        self.folder, self.issues_file, self.here = Path(folder), Path(issues_file), Path(here)
        self.on_done = on_done                 # 새로 '검토 기다림'이 된 줄 하나마다(켤 때 이미 있던 것은 빼고)
        self.repo: Path | None = None
        self._rows: list[dict] = []
        self._alive = False
        self._review: set[str] | None = None
        self._busy = threading.Lock()

    def scan(self, now: float | None = None) -> bool:
        """배경에서만 부른다. 이미 도는 중이면 False."""
        if not self._busy.acquire(blocking=False):
            return False
        try:
            if self.repo is None:
                self.repo = main_repo(self.here)
            items = briefs.scan(self.folder)
            for item in items:
                try:
                    item["mtime"] = Path(item["path"]).stat().st_mtime
                except OSError:
                    item["mtime"] = 0.0
            text = ""
            if any(i.get("after") for i in items):
                try:
                    text = self.issues_file.read_text(encoding="utf-8")
                except OSError:
                    pass
            self._alive = runner_alive()
            found = rows(items, merged_issues(text), self._alive, self.repo, time.time() if now is None else now)
            review = {str(r["path"]) for r in found if r["state"] == "검토 기다림"}
            fresh = [] if self._review is None else [r for r in found if str(r["path"]) in review - self._review]
            self._rows, self._review = found, review
            for row in fresh:
                if self.on_done:
                    self.on_done(row)
            return True
        finally:
            self._busy.release()

    def snapshot(self, limit: int = LIMIT) -> list[dict]:
        return [dict(r) for r in self._rows[:limit]]

    @property
    def running(self) -> bool:
        return self._alive


def done_text(row: dict) -> str:
    minutes = re.search(r"(\d+)분\s*$", row.get("note") or "")
    return f"지시서 끝남: {row['title']} {minutes[1] if minutes else '?'}분"


def activate(row: dict, repo: Path | None, running: bool, confirm, copy, status, launch=None) -> bool:
    """누른 줄을 처리한다. 검토 → 붙일 문장 복사, 대기·멈춤 → 한 번 묻고 맡김. 합치지 않는다."""
    if not row.get("clickable"):
        return False
    name = Path(row["path"]).name
    if row["state"] == "검토 기다림":
        line = f"{row['tree'].name if row.get('tree') else '작업 폴더'} 검토해 줘 — 지시서 {name}"
        copy(line)
        status(f"복사함 — 총괄에게 붙여 넣으세요: {line}")
        return True
    if running:
        status("지시서가 이미 하나 도는 중입니다 — 끝나면 다시 눌러 주세요")
        return False
    if repo is None or row.get("problem") or not row.get("tree"):
        status(f"맡기지 못함 — {row.get('problem') or '저장소 폴더를 못 찾음'} ({name})")
        return False
    resume = bool(row["tree_exists"])
    if not confirm(f"{'이어서 맡길까요?' if resume else '맡길까요?'}\n\n{row['title']}\n폴더: {row['tree'].name}"):
        return False
    try:
        (launch or brief_run.launch)(row["path"], repo, resume)
    except OSError as exc:
        status(f"맡기지 못함 — {exc}")
        return False
    status(f"맡겼습니다 — {row['title']}")
    return True
