"""작업표(TASKS.md)에서 확인한 일의 상태 칸만 `완료(선생님 확인 MM-DD HH:MM)` 로 바꿔 main 에 올린다 (ISSUE-138).

- 선생님 작업 폴더(repo)의 현재 브랜치·파일은 건드리지 않는다 — `data_dir()` 아래 임시 worktree(`--detach origin/main`)에서만 고쳐 push 한 뒤 지운다.
- 파일을 통째로 다시 쓰지 않고 대상 줄의 상태 칸만 바꾼다(다른 줄·줄바꿈 꼴 CRLF/LF 유지).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402
import task_board  # noqa: E402

SKILL = "util-chrome-profiles"


def _git(repo: Path, *args: str, timeout: int = 60) -> tuple[int, str, str]:
    try:
        p = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(repo), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        err = (p.stderr or p.stdout or "").strip()
        return p.returncode, p.stdout, err
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


def _locate_and_mark(md: str, tid: str, stamp: str) -> tuple[int, str, str]:
    """(줄 인덱스, 바꾸기 전 줄, 바꾼 뒤 줄). 못 찾거나 이미 끝난 상태면 ValueError."""
    tid_clean = str(tid or "").strip()
    if not tid_clean:
        raise ValueError("번호가 비어 있음")
    tid_upper = tid_clean.upper()
    stamp_clean = str(stamp or "").strip()
    done_status = f"완료(선생님 확인 {stamp_clean})" if stamp_clean else "완료(선생님 확인)"

    status_at = None
    no_status = False
    for idx, raw_line in enumerate(md.splitlines()):
        stripped = raw_line.strip()
        head = [c.strip() for c in stripped.strip("|").split("|")] if stripped.startswith("|") else []
        if head and head[0] in ("번호", "#", "ID", "id"):
            status_at = next((i - 1 for i, c in enumerate(head) if "상태" in c), None)
            no_status = status_at is None
            continue
        m = task_board.ROW.match(stripped)
        if not m or no_status:
            continue
        if m.group(1).upper() != tid_upper:
            continue

        cells = [c.strip() for c in m.group(2).split("|")]
        if status_at is not None:
            if status_at < 0 or status_at >= len(cells):
                raise ValueError(f"{tid_clean}: 상태 칸 위치가 맞지 않음")
            cell_idx = status_at
        else:
            if len(cells) <= 1:
                raise ValueError(f"{tid_clean}: 상태 칸을 찾지 못함")
            cell_idx = len(cells) - 1

        old_status = cells[cell_idx]
        if task_board.is_done(old_status):
            raise ValueError(f"{tid_clean}: 이미 끝난 상태({old_status})")

        gm = task_board.GRADE.match(old_status.strip())
        if gm:
            grade_prefix = re.sub(r"\s*·\s*", " · ", gm.group(0))
            new_status = f"{grade_prefix}{done_status}"
        else:
            new_status = done_status

        pipes = [pos for pos, ch in enumerate(raw_line) if ch == "|"]
        if len(pipes) <= cell_idx + 2:
            raise ValueError(f"{tid_clean}: 표 구분선(|) 개수가 맞지 않음")
        start = pipes[cell_idx + 1] + 1
        end = pipes[cell_idx + 2]
        old_cell = raw_line[start:end]
        if old_cell.strip():
            lead = " " if old_cell[:1].isspace() else ""
            trail = " " if old_cell[-1:].isspace() else ""
            new_cell = f"{lead}{new_status}{trail}"
        elif old_cell:
            new_cell = f" {new_status} "
        else:
            new_cell = new_status
        new_line = raw_line[:start] + new_cell + raw_line[end:]
        return idx, raw_line, new_line

    raise ValueError(f"{tid_clean}: 작업표에서 찾지 못함")


def mark_done_line(md: str, tid: str, stamp: str) -> tuple[str, str]:
    """TASKS.md 글에서 tid 줄의 '상태' 칸만 `완료(선생님 확인 {stamp})` 로 바꾼 (전, 후) 줄을 돌려준다."""
    _, old_line, new_line = _locate_and_mark(md, tid, stamp)
    return old_line, new_line


def find_tasks_path(repo_or_tree: Path) -> str:
    """task_board.TASK_FILES 순서대로 작업표 파일의 상대 경로를 찾는다."""
    root = Path(repo_or_tree)
    for name in task_board.TASK_FILES:
        if (root / name).is_file():
            return name
    return ""


def _split_eol(line_with_end: str) -> tuple[str, str]:
    if line_with_end.endswith("\r\n"):
        return line_with_end[:-2], "\r\n"
    if line_with_end.endswith("\n"):
        return line_with_end[:-1], "\n"
    if line_with_end.endswith("\r"):
        return line_with_end[:-1], "\r"
    return line_with_end, ""


def _commit_with_identity(worktree: Path, message: str) -> tuple[int, str]:
    rc_name, name, _ = _git(worktree, "config", "--get", "user.name")
    rc_mail, mail, _ = _git(worktree, "config", "--get", "user.email")
    args: list[str] = []
    if rc_name != 0 or not name.strip():
        args.extend(["-c", "user.name=크롬 프로필 매니저"])
    if rc_mail != 0 or not mail.strip():
        args.extend(["-c", "user.email=manager@local"])
    args.extend(["commit", "-m", message])
    rc, _, err = _git(worktree, *args)
    return rc, err


def mark_done(repo: Path, tids: list[str], stamp: str, tasks_path: str = "", retries: int = 3,
              expected: dict[str, str] | None = None) -> dict:
    """임시 worktree(origin/main)에서 tids 줄의 상태만 바꿔 커밋·push 한다.
    expected={번호: 선생님이 본 상태 글} 이면 지금 상태 글이 다른 번호는 건너뛴다(그사이 누가 잡거나 바꿈).

    반환: {"done": [...], "skipped": {tid: 이유}, "commit": sha, "error": ""}.
    """
    repo = Path(repo)
    clean_tids = list(dict.fromkeys(str(t).strip() for t in (tids or []) if str(t).strip()))
    if not clean_tids:
        return {"done": [], "skipped": {}, "commit": "", "error": "완료로 적을 번호가 없음"}
    if not (repo / ".git").exists():
        return {"done": [], "skipped": {}, "commit": "", "error": f"git 저장소가 아님: {repo}"}

    rc, _, err = _git(repo, "fetch", "--quiet", "origin", timeout=90)
    if rc != 0:
        return {"done": [], "skipped": {}, "commit": "", "error": f"git fetch 실패: {err}"}
    rc, _, _ = _git(repo, "rev-parse", "--verify", "--quiet", "origin/main")
    if rc != 0:
        return {"done": [], "skipped": {}, "commit": "", "error": "원격 main 브랜치(origin/main)를 찾지 못함"}

    tmp_root = data_dir(SKILL) / "worktrees"
    tmp_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = tmp_root / f"mark-done-{uuid.uuid4().hex[:10]}"
    max_tries = max(1, int(retries))

    try:
        rc, _, err = _git(repo, "worktree", "add", "--detach", str(tmp_dir), "origin/main")
        if rc != 0:
            return {"done": [], "skipped": {}, "commit": "", "error": f"임시 worktree 생성 실패: {err}"}

        last_err = ""
        last_skipped: dict[str, str] = {}
        for attempt in range(max_tries):
            if attempt > 0:
                rc, _, err = _git(tmp_dir, "fetch", "--quiet", "origin", timeout=90)
                if rc != 0:
                    return {"done": [], "skipped": last_skipped, "commit": "", "error": f"git fetch 실패: {err}"}
                rc, _, err = _git(tmp_dir, "reset", "--hard", "origin/main")
                if rc != 0:
                    return {"done": [], "skipped": last_skipped, "commit": "", "error": f"git reset 실패: {err}"}

            rel_path = (tasks_path or "").strip() or find_tasks_path(tmp_dir)
            target_file = tmp_dir / rel_path if rel_path else None
            if not rel_path or target_file is None or not target_file.is_file():
                return {"done": [], "skipped": {}, "commit": "", "error": f"작업표 파일을 찾지 못함: {rel_path or 'TASKS.md'}"}

            raw_bytes = target_file.read_bytes()
            has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
            text = raw_bytes[3:].decode("utf-8") if has_bom else raw_bytes.decode("utf-8")
            lines_with_ends = text.splitlines(keepends=True)

            done_ids: list[str] = []
            skipped: dict[str, str] = {}
            now_status = {k.upper(): v.get("status", "") for k, v in task_board.parse_tasks("".join(lines_with_ends)).items()}
            seen = {str(k).upper(): str(v) for k, v in (expected or {}).items()}
            for tid in clean_tids:
                current_md = "".join(lines_with_ends)
                if tid.upper() in seen and tid.upper() in now_status and now_status[tid.upper()].strip() != seen[tid.upper()].strip():
                    skipped[tid] = f"{tid}: 그사이 상태가 바뀜(지금: {now_status[tid.upper()][:40]})"
                    continue
                try:
                    line_idx, old_line, new_line = _locate_and_mark(current_md, tid, stamp)
                except ValueError as exc:
                    skipped[tid] = str(exc)
                    continue
                body, eol = _split_eol(lines_with_ends[line_idx])
                if body == old_line:
                    lines_with_ends[line_idx] = new_line + eol
                else:
                    skipped[tid] = f"{tid}: 줄 내용이 일치하지 않음"
                    continue
                done_ids.append(tid)

            last_skipped = skipped
            if not done_ids:
                return {"done": [], "skipped": skipped, "commit": "", "error": ""}

            new_bytes = "".join(lines_with_ends).encode("utf-8")
            if has_bom:
                new_bytes = b"\xef\xbb\xbf" + new_bytes
            target_file.write_bytes(new_bytes)

            rc, _, err = _git(tmp_dir, "add", "--", rel_path)
            if rc != 0:
                return {"done": [], "skipped": skipped, "commit": "", "error": f"git add 실패: {err}"}

            msg = f"docs: {'·'.join(done_ids)} 완료 (선생님 확인, 크롬 프로필 매니저)"
            rc, err = _commit_with_identity(tmp_dir, msg)
            if rc != 0:
                return {"done": [], "skipped": skipped, "commit": "", "error": f"git commit 실패: {err}"}

            rc, sha_out, err = _git(tmp_dir, "rev-parse", "HEAD")
            sha = sha_out.strip() if rc == 0 else ""

            rc, _, err = _git(tmp_dir, "push", "origin", "HEAD:main", timeout=90)
            if rc == 0:
                return {"done": done_ids, "skipped": skipped, "commit": sha, "error": ""}
            last_err = err

        return {"done": [], "skipped": last_skipped, "commit": "", "error": f"git push 실패: {last_err}"}
    finally:
        _git(repo, "worktree", "remove", "--force", str(tmp_dir))
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        _git(repo, "worktree", "prune")
