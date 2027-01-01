"""Remind the main Claude session to delegate after substantial direct code edits."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
try:
    import msvcrt
except ImportError:
    msvcrt = None
import shlex
from datetime import datetime, timezone
from pathlib import Path

CODE_EXTENSIONS = {".py", ".kt", ".kts", ".java", ".js", ".mjs", ".ts", ".tsx",
                   ".jsx", ".css", ".html", ".xml", ".ps1", ".sh", ".sql", ".gs"}
TOOLS = {"Edit", "Write", "NotebookEdit", "Bash", "PowerShell"}
GITHUB_ROOT = Path(os.environ.get("DIRECT_WORK_GITHUB_ROOT", Path.home() / "Documents" / "GitHub"))
DIRECT_ACTION_INTERVAL = 5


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


def _split_commands(command: str) -> list[str]:
    """Split shell text into command positions, preserving quoted arguments."""
    lines, heredoc_end = [], None
    for line in command.splitlines():
        if heredoc_end is not None:
            if line.strip() == heredoc_end:
                heredoc_end = None
            continue
        marker = re.search(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1", line)
        if marker:
            heredoc_end = marker.group(2)
        lines.append(line)
    text = "\n".join(lines)
    parts, start, quote, escaped = [], 0, None, False
    i = 0
    while i < len(text):
        char = text[i]
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in {"'", '"', '`'}:
            quote = char
        elif char in ";|&\n":
            parts.append(text[start:i])
            if text[i:i+2] in {"&&", "||"}:
                i += 1
            start = i + 1
        i += 1
    parts.append(text[start:])
    return [part.strip() for part in parts if part.strip()]


def _tokens(segment: str) -> list[str]:
    try:
        tokens = shlex.split(segment, posix=False)
    except ValueError:
        tokens = [token.strip("\"'") for token in re.findall(r'"[^"]*"|\'[^\']*\'|[^\s]+', segment)]
    if tokens:
        tokens[0] = tokens[0].lstrip("(")
        tokens[-1] = tokens[-1].rstrip(")")
    tokens = [token.strip("\"'") for token in tokens]
    return [token for token in tokens if token]


def _command_head(segment: str) -> list[str]:
    tokens = _tokens(segment)
    while tokens:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tokens[0]):
            tokens.pop(0)
        elif tokens[0].casefold() in {"timeout", "nohup", "command", "env", "exec"}:
            tokens.pop(0)
            while tokens and (tokens[0].startswith("-") or re.fullmatch(r"[0-9]+[smhd]?", tokens[0])):
                tokens.pop(0)
        else:
            break
    return tokens


def _merge_action(command: str) -> bool:
    """Recognize merge invocations, leaving git merge and prose alone."""
    for segment in _split_commands(command):
        tokens = _command_head(segment)
        lowered = [token.casefold() for token in tokens]
        if lowered[:3] in (["gh", "pr", "merge"], ["glab", "mr", "merge"]):
            return True
        foreman = next((i for i, token in enumerate(lowered) if token.endswith("foreman.py")), None)
        if foreman is not None and len(lowered) > foreman + 1 and lowered[foreman + 1] == "finish":
            if not any(arg in {"--help", "-h", "--no-merge"} for arg in lowered[foreman + 2:]):
                return True
        if len(lowered) >= 2 and lowered[0] in {"curl", "curl.exe"}:
            if any(re.search(r"/merge_requests?/[^\s]+/merge(?:$|[?#])", arg) for arg in lowered[1:]):
                return True
    return False


def _browser_test_action(command: str, cwd: object) -> bool:
    """Detect browser tests from execution shape, including missing script files."""
    try:
        base = Path(cwd).resolve() if isinstance(cwd, str) and cwd else Path.cwd()
    except (OSError, ValueError):
        base = Path.cwd()
    variables: dict[str, str] = {}
    if re.search(r"\bnode(?:\.exe)?\b", command, re.IGNORECASE) and re.search(r"(?:NODE_PATH|node_path)", command, re.IGNORECASE) and re.search(r"e2e[/\\]node_modules|playwright", command, re.IGNORECASE):
        return True
    loop_values: dict[str, list[str]] = {}
    for loop in re.finditer(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\s+([^;\n]+);\s*do\b", command, re.IGNORECASE):
        loop_values[loop.group(1)] = _tokens(loop.group(2))
    for name, values in loop_values.items():
        if re.search(r"\bnode(?:\.exe)?\b", command, re.IGNORECASE) and re.search(r"(?:/|\\)\$" + re.escape(name) + r"\b", command):
            if any(re.search(r"(?:test|spec|run_batch|matrix)", Path(value.casefold()).name) for value in values):
                return True
    for segment in _split_commands(command):
        segment = re.sub(r"\bdo\s+", "", segment, count=1)
        # Command substitutions execute their contents; ordinary quoted prose does not.
        substitutions = re.findall(r"\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)", segment)
        if any(_browser_test_action(inner, base) for inner in substitutions):
            return True
        tokens = _command_head(segment)
        if not tokens:
            continue
        assignment = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", segment.strip())
        if segment.strip().casefold().startswith("export "):
            exported = re.match(r"export\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)", segment.strip(), re.IGNORECASE)
            if exported:
                variables[exported.group(1)] = exported.group(2).strip("\"'")
            continue
        if assignment:
            value = assignment.group(2).strip("\"'")
            for name, stored in variables.items():
                value = value.replace("$" + name, stored).replace("${" + name + "}", stored)
            variables[assignment.group(1)] = value.replace("$USERPROFILE", str(Path.home()))
            continue
        if tokens[0].casefold() in {"cd", "set-location"} and len(tokens) > 1:
            dest = tokens[1]
            for name, stored in variables.items():
                dest = dest.replace("$" + name, stored).replace("${" + name + "}", stored)
            try:
                base = (base / dest).resolve() if not Path(dest).is_absolute() else Path(dest).resolve()
            except (OSError, ValueError):
                pass
            continue
        executable = tokens[0].casefold()
        if executable in {"grep", "rg", "cat", "sed", "ls", "git", "echo", "printf", "write-output", "write-host"}:
            continue
        expanded = []
        for token in tokens:
            for name, stored in variables.items():
                token = token.replace("$" + name, stored).replace("${" + name + "}", stored)
            expanded.append(token)
        if executable in {"npx", "npx.cmd"} and len(expanded) > 2 and expanded[1:3] == ["playwright", "test"]:
            return True
        if executable not in {"node", "node.exe"}:
            continue
        script = next((arg for i, arg in enumerate(expanded[1:], 1)
                       if not arg.startswith("-") and not (i > 1 and expanded[i-1] in {"-r", "--require"})
                       and re.search(r"\.(?:c?js|mjs)$", arg, re.IGNORECASE)), None)
        if script is None:
            match = re.search(r"\bnode(?:\.exe)?\s+(?:(?:-r|--require)\s+(?:\"[^\"]+\"|'[^']+'|\S+)\s+)*(?:\"([^\"]+\.c?js)\"|'([^']+\.c?js)'|([^\s<>]+\.c?js))", segment, re.IGNORECASE)
            if match:
                script = next(group for group in match.groups() if group)
        if script is None:
            continue
        loop_name = next((name for name in loop_values if "$" + name in script), None)
        if loop_name:
            for value in loop_values[loop_name]:
                candidate = script.replace("$" + loop_name, value)
                if re.search(r"(?:^|[/_.-])(?:test|spec|run_batch|matrix)(?:[/_.-]|$)", Path(candidate.casefold()).name):
                    return True
        normalized = script.replace("\\", "/").casefold()
        filename = Path(normalized).name
        if "e2e/" in normalized or re.search(r"(?:test|spec|run_batch|matrix)", filename) or re.search(r"/s\d+[/\\]", normalized):
            return True
        if re.search(r"(?:e2e[/\\]node_modules|playwright)", segment, re.IGNORECASE) and re.search(r"NODE_PATH|node_path", segment, re.IGNORECASE):
            return True
        path = Path(script)
        if not path.is_absolute():
            path = base / path
        try:
            if path.is_file():
                source = path.read_text(encoding="utf-8", errors="replace")[:200_000].casefold()
                if "playwright" in source or "chromium.launch" in source or "connect_over_cdp" in source or re.search(r"\bpage\.(?:goto|locator)\b", source):
                    return True
        except OSError:
            pass
    return False


def _direct_action(command: str, cwd: object) -> str | None:
    if _merge_action(command):
        return "merge"
    return "test" if _browser_test_action(command, cwd) else None


def _action_alert(session_id: str, action: str, state_dir: Path) -> str:
    return _locked_session(session_id, state_dir, _action_alert_locked, action)


def _locked_session(session_id: str, state_dir: Path, callback, *args):
    state_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"
    lock_path = state_dir / (safe + ".lock")
    with lock_path.open("a+b") as lock:
        end = time.monotonic() + 2
        while True:
            try:
                lock.seek(0, os.SEEK_END)
                if lock.tell() == 0:
                    lock.write(b"0"); lock.flush()
                lock.seek(0)
                if msvcrt:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= end:
                    return ""
                time.sleep(0.005 + (time.monotonic() % 0.02))
        try:
            return callback(session_id, state_dir, *args)
        except OSError:
            return ""
        finally:
            lock.seek(0)
            if msvcrt:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _action_alert_locked(session_id: str, state_dir: Path, action: str) -> str:
    state_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"
    target = state_dir / (safe + ".json")
    state = _read_state(target)
    counts = state.setdefault("direct_actions", {})
    count = int(counts.get(action, 0)) + 1
    counts[action] = count
    try:
        _atomic_json(target, state)
    except OSError:
        return ""
    if action == "test" and (count - 1) % DIRECT_ACTION_INTERVAL:
        return ""
    if action == "merge":
        context = ("총괄이 직접 합치기를 실행했습니다.\n"
                   "합치기는 해당 작업자에게 맡기세요. 맡긴 일이 끊겼으면 이어받지 말고 다른 작업자에게 맡기세요.")
    else:
        context = ("총괄이 직접 브라우저·e2e 시험을 실행했습니다.\n"
                   "시험은 `delegate.py run --engine agy` 또는 `delegate.py run --engine codex`로 맡기세요. 맡긴 일이 끊겼으면 이어받지 말고 다른 작업자에게 맡기세요.")
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, ensure_ascii=False)


def _read_state(target: Path) -> dict:
    end = time.monotonic() + 0.5
    while True:
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"lines": 0, "next": 21, "files": {}}
        except ValueError:
            if time.monotonic() >= end:
                broken = target.with_name(target.name + ".broken-" + time.strftime("%Y%m%d-%H%M%S"))
                os.replace(target, broken)
                return {"lines": 0, "next": 21, "files": {}}
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        except OSError:
            if time.monotonic() >= end:
                raise OSError("session state unavailable")
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        if isinstance(data, dict):
            return data
        broken = target.with_name(target.name + ".broken-" + time.strftime("%Y%m%d-%H%M%S"))
        os.replace(target, broken)
        return {"lines": 0, "next": 21, "files": {}}


def _atomic_json(target: Path, data: dict) -> None:
    import tempfile
    fd, name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data, ensure_ascii=False))
        end = time.monotonic() + 0.5
        while True:
            try:
                os.replace(tmp, target); return
            except PermissionError:
                if time.monotonic() >= end: raise
                time.sleep(0.005 + (time.monotonic() % 0.02))
    finally:
        tmp.unlink(missing_ok=True)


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
            elif current < int(previous):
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


def _update(session_id: str, amount: int, files: list[str], state_dir: Path, now: float | None = None,
            file_state: dict | None = None) -> tuple[int, bool]:
    result = _locked_session(session_id, state_dir, _update_locked, amount, files, now, file_state)
    return result if isinstance(result, tuple) else (0, False)


def _update_locked(session_id: str, state_dir: Path, amount: int, files: list[str], now: float | None = None,
                   file_state: dict | None = None) -> tuple[int, bool]:
    state_dir.mkdir(parents=True, exist_ok=True)
    now = time.time() if now is None else now
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"
    for old in [*state_dir.glob("*.json"), *state_dir.glob("*.json.broken-*"), *state_dir.glob("*.lock")]:
        if old.name == safe + ".lock":
            continue
        try:
            if now - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass
    target = state_dir / (safe + ".json")
    state = _read_state(target)
    if not isinstance(state.get("files"), dict):
        state["files"] = {}
    total = int(state.get("lines", 0)) + amount
    names = list(dict.fromkeys([*state.get("names", []), *[Path(p).name for p in files]]))[-20:]
    next_at = int(state.get("next", 21))
    alert = amount > 0 and total >= next_at
    if alert:
        next_at = 121 if next_at <= 21 else next_at + 100
    if isinstance(file_state, dict):
        state["files"].update(file_state)
    _atomic_json(target, {"lines": total, "next": next_at, "files": state["files"], "names": names,
                          "direct_actions": state.get("direct_actions", {}),
                          "updated": datetime.fromtimestamp(now, timezone.utc).isoformat()})
    return total, alert


def _process_hook(session_id: str, state_dir: Path, obj: dict, action: str | None) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"
    state = _read_state(state_dir / (safe + ".json"))
    count, files = _increment(obj, state)
    total, alert = _update_locked(session_id, state_dir, count, files, file_state=state.get("files", {}))
    action_output = _action_alert_locked(session_id, state_dir, action) if action else ""
    if not alert:
        return action_output
    context = (f"이 대화에서 총괄이 코드를 {total}줄 직접 고쳤습니다.\n"
               "여기서 멈추고 남은 일은 `delegate.py run --full --write --prompt-file` 로 시험·올리기·기록까지 맡기세요.\n"
               "선생님이 직접 하라고 하셨거나 맡긴 쪽이 같은 데서 두 번 막혔으면 그대로 진행하세요.")
    if action_output:
        action_context = json.loads(action_output)["hookSpecificOutput"]["additionalContext"]
        context = action_context + "\n" + context
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, ensure_ascii=False)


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
        tool_input = obj.get("tool_input")
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        action = None
        if isinstance(command, str):
            action = _direct_action(command, obj.get("cwd"))
        try:
            result = _locked_session(sid, target, _process_hook, obj, action)
        except OSError:
            result = ""
        if action == "merge" and not result:
            context = ("총괄이 직접 합치기를 실행했습니다.\n"
                       "합치기는 해당 작업자에게 맡기세요. 맡긴 일이 끊겼으면 이어받지 말고 다른 작업자에게 맡기세요.")
            return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, ensure_ascii=False)
        return result
    except Exception:
        return ""


if __name__ == "__main__":
    output = main()
    if output:
        sys.stdout.buffer.write((output + "\n").encode("utf-8"))
