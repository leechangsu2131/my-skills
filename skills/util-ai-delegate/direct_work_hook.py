"""Remind the main Claude session to delegate after substantial direct code edits."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

CODE_EXTENSIONS = {".py", ".kt", ".kts", ".java", ".js", ".mjs", ".ts", ".tsx",
                   ".jsx", ".css", ".html", ".xml", ".ps1", ".sh", ".sql", ".gs"}
TOOLS = {"Edit", "Write", "NotebookEdit", "Bash", "PowerShell"}
GITHUB_ROOT = Path(os.environ.get("DIRECT_WORK_GITHUB_ROOT", Path.home() / "Documents" / "GitHub"))


def _state_dir() -> Path:
    root = next(p / "_shared" for p in Path(__file__).resolve().parents
                if (p / "_shared" / "skill_env.py").is_file())
    sys.path.insert(0, str(root))
    from skill_env import data_dir
    return Path(data_dir("util-ai-delegate")) / "direct_work"


def _git(args: list[str], cwd: Path, timeout: float = 1.0) -> bytes | None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        result = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=timeout,
                                creationflags=flags, check=False)
        return result.stdout if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _command_names(command: str) -> set[str]:
    names = set()
    # Find a final filename only; paths and shell/Python expression semantics are ignored.
    extensions = "|".join(re.escape(ext[1:]) for ext in CODE_EXTENSIONS)
    candidates = [m.group(1) for m in re.finditer(r"['\"]([^'\"]+\.(?:" + extensions + r"))['\"]", command, re.IGNORECASE)]
    candidates.extend(m.group(1) for m in re.finditer(r"(?<![\w.-])([^\s\"'<>|;&()]+\.(?:" +
                                                      extensions + r"))(?![\w.-])", command, re.IGNORECASE))
    for candidate in candidates:
        names.add(candidate.replace("\\", "/").rsplit("/", 1)[-1].casefold())
    return names


def _target_repos(command: str, cwd: object) -> list[Path]:
    roots = []
    if isinstance(cwd, str) and cwd:
        try:
            roots.append(Path(cwd).resolve())
        except (OSError, ValueError):
            pass
    try:
        children = list(GITHUB_ROOT.iterdir())
    except OSError:
        children = []
    for candidate in children:
        marker = re.compile(r"Documents[/\\]+GitHub[/\\]+" + re.escape(candidate.name) + r"(?:[/\\]|['\"\s])", re.IGNORECASE)
        if not marker.search(command):
            continue
        try:
            candidate = candidate.resolve()
            roots.append(candidate)
        except (OSError, ValueError):
            pass
    return list(dict.fromkeys(roots))


def _changed_files(repo: Path) -> dict[str, tuple[Path, int]]:
    raw = _git(["status", "--porcelain", "-z", "--untracked-files=all"], repo)
    if raw is None:
        return {}
    diff = _git(["diff", "--numstat", "-z", "HEAD"], repo) or b""
    numstat: dict[str, int] = {}
    parts = diff.split(b"\0")
    index = 0
    while index < len(parts):
        entry = parts[index]
        index += 1
        fields = entry.split(b"\t", 2)
        if len(fields) != 3:
            continue
        added, deleted, rel = fields
        if not rel:
            # Rename/copy records have the old and new paths in the next fields.
            if index + 1 < len(parts):
                index += 1
                rel = parts[index]
                index += 1
            else:
                continue
        try:
            numstat[os.fsdecode(rel)] = (int(added) if added.isdigit() else 0) + (int(deleted) if deleted.isdigit() else 0)
        except ValueError:
            continue
    entries = raw.split(b"\0")
    found: dict[str, tuple[Path, int]] = {}
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        status = entry[:2].decode("ascii", "replace")
        rel = os.fsdecode(entry[3:])
        if "R" in status or "C" in status:
            if index < len(entries):
                rel = os.fsdecode(entries[index])
                index += 1
        path = (repo / rel).resolve()
        if path.suffix.casefold() not in CODE_EXTENSIONS or not path.is_file():
            continue
        try:
            stat = path.stat()
            mtime = stat.st_mtime
        except OSError:
            continue
        if status == "??":
            try:
                lines = len(path.read_bytes().splitlines())
            except OSError:
                continue
            delta = lines
        else:
            delta = numstat.get(rel, 0)
        key = str(path).casefold()
        found[key] = (path, delta)
    return found


def _shell_delta(obj: dict, state: dict, now: float) -> tuple[int, list[str]]:
    tool_input = obj.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return 0, []
    names = _command_names(command)
    if not names:
        return 0, []
    if re.search(r"\bgit\s+(?:checkout|pull|merge|rebase|stash)\b", command, re.IGNORECASE):
        return 0, []
    repos = _target_repos(command, obj.get("cwd"))
    if not repos:
        return 0, []
    duration = obj.get("duration_ms")
    since = now - max(0.0, float(duration) / 1000) - 2 if isinstance(duration, (int, float)) else now - 10
    command_lines = len(command.splitlines())
    saved = state.setdefault("files", {})
    total = 0
    names_seen = []
    for repo in repos:
        for key, (path, current) in _changed_files(repo).items():
            if path.name.casefold() not in names_seen and path.name.casefold() not in names:
                continue
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if mtime < since or mtime > now + 1:
                continue
            previous = saved.get(key)
            if previous is None:
                delta = min(current, command_lines)
            else:
                delta = max(0, current - int(previous))
            saved[key] = current
            if delta:
                total += delta
                names_seen.append(path.name.casefold())
    return total, names_seen


def _edit_lines(inp: dict) -> tuple[int, list[str]]:
    path = inp.get("file_path") or inp.get("notebook_path")
    if not isinstance(path, str) or Path(path).suffix.casefold() not in CODE_EXTENSIONS:
        return 0, []
    try:
        resolved = Path(path).resolve()
        github = GITHUB_ROOT.resolve()
        if os.path.commonpath((str(resolved).casefold(), str(github).casefold())) != str(github).casefold():
            return 0, []
    except (OSError, ValueError):
        return 0, []
    tool = inp.get("_tool_name")
    if tool == "Write":
        content = inp.get("content")
        return (len(content.splitlines()), [str(resolved)]) if isinstance(content, str) else (0, [])
    if tool == "NotebookEdit":
        content = inp.get("new_source") or inp.get("source")
        return (len(content.splitlines()), [str(resolved)]) if isinstance(content, str) else (0, [])
    old, new = inp.get("old_string"), inp.get("new_string")
    if isinstance(old, str) and isinstance(new, str):
        import difflib
        before, after = old.splitlines(), new.splitlines()
        changed = sum((i2 - i1) + (j2 - j1) for tag, i1, i2, j1, j2 in
                      difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes()
                      if tag != "equal")
        return changed, [str(resolved)]
    return 0, []


def _increment(input_obj: dict, state: dict | None = None, now: float | None = None) -> tuple[int, list[str]]:
    tool = input_obj.get("tool_name")
    if tool not in TOOLS:
        return 0, []
    inp = input_obj.get("tool_input")
    if not isinstance(inp, dict):
        return 0, []
    if tool in {"Edit", "Write", "NotebookEdit"}:
        return _edit_lines(dict(inp, _tool_name=tool))
    return _shell_delta(input_obj, state if state is not None else {}, time.time() if now is None else now)


def _update(session_id: str, amount: int, files: list[str], state_dir: Path, now: float | None = None) -> tuple[int, bool]:
    state_dir.mkdir(parents=True, exist_ok=True)
    now = time.time() if now is None else now
    for old in state_dir.glob("*.json"):
        try:
            if now - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"
    target = state_dir / (safe + ".json")
    try:
        state = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {"lines": 0, "next": 21, "files": {}}
    if not isinstance(state.get("files"), dict):
        state["files"] = {}
    total = int(state.get("lines", 0)) + amount
    names = list(dict.fromkeys([*state.get("names", []), *[Path(p).name for p in files]]))[-20:]
    next_at = int(state.get("next", 21))
    alert = amount > 0 and total >= next_at
    if alert:
        next_at = 121 if next_at <= 21 else next_at + 100
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"lines": total, "next": next_at, "files": state["files"], "names": names,
                               "updated": datetime.fromtimestamp(now, timezone.utc).isoformat()}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    return total, alert


def main(raw: str | None = None, state_dir: Path | None = None) -> str:
    try:
        obj = json.loads(sys.stdin.read() if raw is None else raw)
        if not isinstance(obj, dict) or obj.get("hook_event_name") != "PostToolUse":
            return ""
        if obj.get("agent_id") or obj.get("agent_type"):
            return ""
        sid = obj.get("session_id")
        if not isinstance(sid, str) or not sid:
            return ""
        target = state_dir or _state_dir()
        target.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", sid)[:120] or "unknown"
        try:
            state = json.loads((target / (safe + ".json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {"lines": 0, "next": 21, "files": {}}
        count, files = _increment(obj, state)
        if count <= 0:
            # Keep file baselines even when the threshold has not been reached.
            _update(sid, 0, [], target)
            saved_path = target / (safe + ".json")
            try:
                stored = json.loads(saved_path.read_text(encoding="utf-8"))
                stored["files"] = state.get("files", {})
                saved_path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
            except (OSError, ValueError):
                pass
            return ""
        total, alert = _update(sid, count, files, target)
        if not alert:
            saved_path = target / (safe + ".json")
            try:
                stored = json.loads(saved_path.read_text(encoding="utf-8"))
                stored["files"] = state.get("files", {})
                saved_path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
            except (OSError, ValueError):
                pass
            return ""
        context = (f"이 대화에서 총괄이 코드를 {total}줄 직접 고쳤습니다.\n"
                   "여기서 멈추고 남은 일은 `delegate.py run --full --write --prompt-file` 로 시험·올리기·기록까지 맡기세요.\n"
                   "선생님이 직접 하라고 하셨거나 맡긴 쪽이 같은 데서 두 번 막혔으면 그대로 진행하세요.")
        return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, ensure_ascii=False)
    except Exception:
        return ""


if __name__ == "__main__":
    output = main()
    if output:
        sys.stdout.buffer.write((output + "\n").encode("utf-8"))
