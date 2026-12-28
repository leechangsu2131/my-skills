"""Remind the main Claude session to delegate after substantial direct code edits."""
from __future__ import annotations

import json
import ast
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

CODE_EXTENSIONS = {".py", ".kt", ".kts", ".java", ".js", ".mjs", ".ts", ".tsx",
                   ".jsx", ".css", ".html", ".xml", ".ps1", ".sh", ".sql", ".gs"}
TOOLS = {"Edit", "Write", "NotebookEdit", "Bash", "PowerShell"}


def _state_dir() -> Path:
    root = next(p / "_shared" for p in Path(__file__).resolve().parents
                if (p / "_shared" / "skill_env.py").is_file())
    sys.path.insert(0, str(root))
    from skill_env import data_dir
    return Path(data_dir("util-ai-delegate")) / "direct_work"


def _code_path(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    path = Path(os.path.expandvars(value.strip().strip('"\'')))
    try:
        resolved = path.resolve()
        docs = (Path.home() / "Documents" / "GitHub").resolve()
        if os.path.commonpath((str(resolved).casefold(), str(docs).casefold())) != str(docs).casefold():
            return None
    except (OSError, ValueError):
        return None
    if path.suffix.lower() not in CODE_EXTENSIONS:
        return None
    return str(path)


def _lines(text: object) -> int:
    if not isinstance(text, str) or not text:
        return 0
    return len(text.splitlines())


def _edit_lines(inp: dict) -> tuple[int, list[str]]:
    path = _code_path(inp.get("file_path") or inp.get("notebook_path"))
    if not path:
        return 0, []
    tool = inp.get("_tool_name")
    if tool == "Write":
        return _lines(inp.get("content")), [path]
    if tool == "NotebookEdit":
        return _lines(inp.get("new_source") or inp.get("source")), [path]
    old, new = inp.get("old_string"), inp.get("new_string")
    if isinstance(old, str) and isinstance(new, str):
        # Count lines changed on both sides of the edit, not the unchanged context.
        import difflib
        before, after = old.splitlines(), new.splitlines()
        changed = sum((i2 - i1) + (j2 - j1) for tag, i1, i2, j1, j2 in
                      difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes()
                      if tag != "equal")
        return changed, [path]
    return 0, []


def _shell_writes(command: object) -> tuple[int, list[str]]:
    if not isinstance(command, str):
        return 0, []
    # Parse the Python write calls when the whole shell payload is valid Python.
    if re.search(r"\b(?:write_text|write_bytes)\s*\(|\bopen\s*\(", command):
        try:
            tree = ast.parse(command)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                if node.func.attr not in {"write_text", "write_bytes", "write"} or not node.args:
                    continue
                receiver = node.func.value
                if isinstance(receiver, ast.Call) and receiver.args:
                    path_value = ast.literal_eval(receiver.args[0])
                    if isinstance(receiver.func, ast.Name) and receiver.func.id == "open":
                        if len(receiver.args) < 2 or "w" not in ast.literal_eval(receiver.args[1]):
                            continue
                elif isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name) and receiver.func.id == "Path" and receiver.args:
                    path_value = ast.literal_eval(receiver.args[0])
                else:
                    continue
                path = _code_path(path_value)
                content = ast.literal_eval(node.args[0])
                if path and isinstance(content, (str, bytes)):
                    return len(content.splitlines()), [path]
        except (SyntaxError, ValueError, TypeError, OSError):
            pass
    found: dict[str, int] = {}
    # Shell heredocs, including cat > file.ext <<'TAG'.
    tags = re.findall(r"<<-?\s*(['\"]?)([\w.-]+)\1", command)
    tag = tags[0][1] if tags else None
    if tag:
        before = command.split("<<", 1)[0]
        candidates = re.findall(r"(?:>\s*|\btee\s+)(?:'([^']+)'|\"([^\"]+)\"|(\S+))", before, re.I)
        for group in candidates:
            candidate = next((part for part in group if part), "")
            path = _code_path(candidate)
            if path:
                tail = command.split("<<", 1)[1].splitlines()[1:]
                try:
                    end = next(i for i, line in enumerate(tail) if line.strip() == tag)
                    found[path] = end
                except StopIteration:
                    pass
    write_signal = re.compile(r"(?:write_text\s*\(|write_bytes\s*\(|open\s*\([^\n]*?['\"](?:w|a|wb|ab)['\"]|\b(?:Set-Content|Out-File|tee)\b|\bsed\s+-i\b|(?:>|>>))", re.I)
    if not write_signal.search(command):
        return 0, []
    py_path = re.search(r"(?:Path|open)\s*\(\s*r?(['\"])(.*?)\1", command, re.S)
    py_body = re.search(r"(?:write_text|write_bytes|\.write)\s*\(\s*((?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"))", command)
    if py_path and py_body:
        path = _code_path(py_path.group(2))
        if path:
            try:
                content = ast.literal_eval(py_body.group(1))
                return len(content.splitlines()), [path]
            except (SyntaxError, ValueError, AttributeError):
                pass
    paths = re.findall(r"(?:['\"])([^'\"]+\.(?:" + "|".join(e[1:] for e in CODE_EXTENSIONS) +
                     r"))(?:['\"])|([A-Za-z]:\\[^\s'\"]+\.(?:" + "|".join(e[1:] for e in CODE_EXTENSIONS) + r"))", command, re.I)
    for pair in paths:
        candidate = next((part for part in pair if part), "")
        path = _code_path(candidate)
        if not path:
            continue
        if path in found:
            continue
        body_count = 0
        # Capture the first string argument of Path.write_text/write_bytes or open(...).write.
        call = re.search(r"(?:write_text|write_bytes|\.write)\s*\(\s*((?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"))", command)
        if call:
            try:
                body_count = len(ast.literal_eval(call.group(1)).splitlines())
            except (SyntaxError, ValueError):
                body_count = len(call.group(1).splitlines())
        else:
            ps = re.search(r"(?:Set-Content|Out-File)\b[^\n]*?-Value\s+@?['\"]?\s*\r?\n(.*?)(?:\r?\n['\"]?@|$)", command, re.I | re.S)
            if ps:
                body_count = len(ps.group(1).splitlines())
            elif re.search(r"(?:>|tee\b|sed\s+-i)", command, re.I):
                body_count = 1
        if body_count:
            found[path] = body_count
    return sum(found.values()), list(found)


def _increment(input_obj: dict) -> tuple[int, list[str]]:
    tool = input_obj.get("tool_name")
    if tool not in TOOLS:
        return 0, []
    inp = input_obj.get("tool_input")
    if not isinstance(inp, dict):
        return 0, []
    if tool in {"Edit", "Write", "NotebookEdit"}:
        inp = dict(inp, _tool_name=tool)
        return _edit_lines(inp)
    return _shell_writes(inp.get("command"))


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
        state = {"lines": 0, "next": 21, "files": []}
    total = int(state.get("lines", 0)) + amount
    names = list(dict.fromkeys([*state.get("files", []), *[Path(p).name for p in files]]))[-20:]
    next_at = int(state.get("next", 21))
    alert = amount > 0 and total >= next_at
    if alert:
        next_at = 121 if next_at <= 21 else next_at + 100
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"lines": total, "next": next_at, "files": names,
                               "updated": datetime.fromtimestamp(now, timezone.utc).isoformat()}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    return total, alert


def main(raw: str | None = None, state_dir: Path | None = None) -> str:
    try:
        obj = json.loads(sys.stdin.read() if raw is None else raw)
        if not isinstance(obj, dict) or obj.get("hook_event_name") != "PostToolUse":
            return ""
        # Claude Code includes agent_id for subagent calls. Those edits belong to the delegate.
        if obj.get("agent_id") or obj.get("agent_type"):
            return ""
        sid = obj.get("session_id")
        if not isinstance(sid, str) or not sid:
            return ""
        count, files = _increment(obj)
        if count <= 0:
            return ""
        total, alert = _update(sid, count, files, state_dir or _state_dir())
        if not alert:
            return ""
        context = (f"이 대화에서 총괄이 코드를 {total}줄 직접 고쳤습니다.\n"
                   "여기서 멈추고 남은 일은 `delegate.py run --full --write --prompt-file` 로 시험·올리기·기록까지 맡기세요.\n"
                   "선생님이 직접 하라고 하셨거나 맡긴 쪽이 같은 데서 두 번 막혔으면 그대로 진행하세요.")
        return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                   "additionalContext": context}}, ensure_ascii=False)
    except Exception:
        return ""


if __name__ == "__main__":
    output = main()
    if output:
        sys.stdout.buffer.write((output + "\n").encode("utf-8"))
