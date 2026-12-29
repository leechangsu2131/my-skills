"""Block direct NEIS/HiTalk browser control from the chief Claude session."""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

LIMIT = 1024 * 1024
# 늘 켜 두는 도구 — 나이스 글자가 들어 있어도 나이스·하이톡을 조작하는 것이 아니다
SAFE_SKILLS = {"teacherlesson-assistant", "util-bat-launcher", "personal-knowledge-inbox", "admin-gbetalk"}
SENSITIVE = re.compile(
    r"(?:neis\.go\.kr|cpr\.core\.platform|\bhiclass\b|\bhitalk\b|하이톡|나이스)", re.I
)
DEBUG = re.compile(
    r"websocketdebuggerurl|connect_over_cdp|debuggeraddress|"
    r"remote-debugging-port|debugger_address|devtoolsactiveport|"
    r"(?:create_connection|urlopen|requests\.(?:get|post|request)|httpx\.(?:get|post|request)|"
    r"websocket\.create_connection|\.connect)\s*\(", re.I
)
IMPORT_PY = re.compile(r"(?:^|;)\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)
IMPORT_JS = re.compile(r"(?:require\s*\(\s*['\"](\./[^'\"]+)['\"]|from\s*['\"](\./[^'\"]+)['\"])")


def _state_dir() -> Path:
    root = next(p / "_shared" for p in Path(__file__).resolve().parents
                if (p / "_shared" / "skill_env.py").is_file())
    sys.path.insert(0, str(root))
    from skill_env import data_dir
    return Path(data_dir("util-ai-delegate")) / "direct_work"


def _read(path: Path) -> str:
    try:
        if path.is_file() and path.stat().st_size <= LIMIT:
            return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return ""


def _expand_vars(command: str) -> str:
    values: dict[str, str] = {}
    assignment = r"(?m)(?:^|[;&|]\s*)(?:export\s+)?\$?([A-Za-z_]\w*)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s;&|]+))"
    for m in re.finditer(assignment, command):
        values[m.group(1)] = next((x for x in m.groups()[1:] if x is not None), "")
    for key, value in values.items():
        pattern = r"\$(?:env:)??" + re.escape(key) + r"(?P<suffix>(?:[/\\][^\s;&|\"']*)?)\b|\$\{" + re.escape(key) + r"\}(?P<suffix2>(?:[/\\][^\s;&|\"']*)?)"
        command = re.sub(pattern, lambda m: value + (m.group("suffix") or m.group("suffix2") or ""),
                         command, flags=re.I if "$env:" + key in command.lower() else 0)
    return command


def _split_commands(command: str) -> list[str]:
    # Remove heredoc text before splitting; it is considered separately only when
    # passed to an interpreter, never when written as documentation.
    command = re.sub(r"(?is)<<\s*(['\"]?)([\w.-]+)\1\s*\n.*?\n\s*\2(?=\s|$)", " ", command)
    parts: list[str] = []
    start = 0
    quote = ""
    i = 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == quote and (i == 0 or command[i - 1] != "\\"):
                quote = ""
        elif char in "'\"":
            quote = char
        elif char in ";|\n&":
            part = command[start:i].strip()
            if part:
                parts.append(part)
            if char in "|&" and i + 1 < len(command) and command[i + 1] == char:
                i += 1
            start = i + 1
        i += 1
    tail = command[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _interpreter_script(segment: str) -> str | None:
    text = re.sub(r"^\s*&\s*", "", segment.strip())
    try:
        tokens = shlex.split(text, posix=False)
    except ValueError:
        tokens = re.findall(r'"[^\"]*"|\'[^\']*\'|[^\s]+', text)
    tokens = [t.strip("'\"") for t in tokens]
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.lower() == "env":
            i += 1; continue
        if re.fullmatch(r"[A-Za-z_]\w*=.*", token):
            i += 1; continue
        if token.lower() == "timeout":
            i += 2; continue
        if re.fullmatch(r"(?:.*[\\/])?(?:python(?:\d+(?:\.\d+)?)?|py|node)(?:\.exe)?", token, re.I):
            i += 1
            while i < len(tokens):
                arg = tokens[i]
                if arg in {"-c", "-e"}:
                    return "=" + (tokens[i + 1] if i + 1 < len(tokens) else "")
                if arg in {"-Command", "-"}:
                    return None
                if arg.startswith("-"):
                    i += 2 if arg in {"-X", "-r", "--require"} else 1
                    continue
                return arg
            return None
        return None
    return None


def _is_exempt(command: str) -> bool:
    return bool(re.search(r"(?:pytest|\b unittest\b|node\s+--test|python\s+-m\s+(?:pytest|unittest)|py\s+-m\s+(?:pytest|unittest))", command, re.I))


def _executed_sources(command: str, cwd: Path) -> list[tuple[Path | None, str]]:
    expanded = _expand_vars(command)
    out: list[tuple[Path | None, str]] = []
    virtual: dict[Path, str] = {}
    # A heredoc can create a script and execute it in the same tool call.
    for m in re.finditer(r"(?is)(?:cat\s+)?(?:>|-Path\s+)\s*(['\"]?)([^\s'\";]+\.(?:py|js|mjs|cjs|ts))\1[^\n]*<<\s*['\"]?([\w.-]+)['\"]?\s*\n(.*?)\n\s*\3(?:\s|$)", expanded):
        target = Path(m.group(2))
        if not target.is_absolute(): target = cwd / target
        virtual[target.resolve()] = m.group(4)
    # Here-doc bodies are code only when fed to an interpreter; cat > documentation is ignored.
    heredoc_code = ""
    for m in re.finditer(r"(?is)\b(?:python|python\d*|py|node)\b[^\n]*?<<\s*['\"]?([\w.-]+)['\"]?\s*\n(.*?)\n\s*\1(?:\s|$)", expanded):
        heredoc_code += "\n" + m.group(2)
    if heredoc_code:
        out.append((None, heredoc_code))

    # Inspect each execution independently, including scripts after shell wrappers.
    for segment in _split_commands(expanded):
        if _is_exempt(segment):
            continue
        script = _interpreter_script(segment)
        if not script:
            continue
        if script.startswith("="):
            out.append((None, script[1:]))
            continue
        if Path(script).name.lower() in {"delegate.py", "foreman.py"}:
            continue
        p = Path(script)
        if not p.is_absolute(): p = cwd / p
        p = p.resolve()
        if any(x == "skills" and y in SAFE_SKILLS for x, y in zip(p.parts, p.parts[1:])): continue
        content = virtual.get(p, "") or _read(p)
        if content: out.append((p, content))
        # Inspect only direct local imports, one module deep.
        refs = IMPORT_PY.findall(content) if p.suffix.lower() == ".py" else IMPORT_JS.findall(content)
        for pair in refs:
            mod = next((x for x in pair if x), "")
            if not mod: continue
            if p.suffix.lower() == ".py":
                names = [x for x in mod.split(".") if x]   # from . import x 는 이름이 비어 오류가 났다
                if not names: continue
                rel = Path(*names)
                candidates = [p.parent / rel.with_suffix(".py"), p.parent / rel / "__init__.py"]
            else:
                rel = Path(mod)
                candidates = [p.parent / rel, *(p.parent / (mod + ext) for ext in (".js", ".mjs", ".cjs", ".ts"))]
            for candidate in candidates:
                body = virtual.get(candidate.resolve(), "") or _read(candidate.resolve())
                if body:
                    out.append((candidate.resolve(), body)); break
    return out


def _direct_screen(command: str, cwd: Path) -> bool:
    sources = _executed_sources(command, cwd)
    texts = [body for _, body in sources]
    code = "\n".join(texts)
    has_connection = bool(DEBUG.search(code))
    has_debug_port = bool(re.search(r"(?:9222|9223|websocketdebuggerurl|debuggeraddress|remote-debugging-port|debugger_address|devtoolsactiveport)", code, re.I))
    return has_connection and has_debug_port and bool(SENSITIVE.search(code))


def _audit(command: str, session_id: str, raw_phrase: str, state_dir: Path | None) -> None:
    try:
        target = (state_dir or _state_dir()) / "screen_ok.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        row = {"time": datetime.now(timezone.utc).isoformat(), "phrase": raw_phrase,
               "session_id": session_id}
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def main(raw: str | None = None, state_dir: Path | None = None) -> str:
    try:
        obj = json.loads(sys.stdin.read() if raw is None else raw)
        if not isinstance(obj, dict) or obj.get("hook_event_name") != "PreToolUse": return ""
        if obj.get("agent_id") or obj.get("agent_type"): return ""
        if obj.get("tool_name") not in {"Bash", "PowerShell"}: return ""
        inp = obj.get("tool_input") or {}
        command = inp.get("command") if isinstance(inp, dict) else None
        if not isinstance(command, str) or len(command.encode("utf-8", "ignore")) > LIMIT: return ""
        cwd = Path(obj.get("cwd") or ".").resolve()
        if not _direct_screen(command, cwd): return ""
        phrase_match = re.search(r"(?m)\bCHIEF_DIRECT_OK\s*=\s*(['\"])(.*?)\1", command)
        if phrase_match and phrase_match.group(2).strip():
            _audit(command, str(obj.get("session_id") or ""), phrase_match.group(2), state_dir)
            return ""
        reason = ("나이스·하이톡 실제 조작은 로컬 작업자에게 맡길 일입니다. "
                  "`python skills/util-ai-delegate/delegate.py run --engine agy --full --once --prompt-file <지시서>`로 맡기세요. "
                  "선생님이 직접 하라고 하신 경우에는 명령에 `CHIEF_DIRECT_OK=\"선생님 말씀 그대로\"`를 넣으세요.")
        return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                         "permissionDecision": "deny", "permissionDecisionReason": reason}}, ensure_ascii=False)
    except Exception:
        return ""


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout):   # 윈도 기본(cp949)이면 안내 글이 깨진다
        stream.reconfigure(encoding="utf-8", errors="replace")
    print(main())
