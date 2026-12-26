"""명령 대기함 (ISSUE-030 ②): Claude 답글 속 `python <스크립트>.py 인자…` 를 골라 교사가 확인하고 실행한다.

- 웹 글을 그대로 실행하면 끼어든 명령이 돌 수 있으므로:
  ① 그 그룹에 연결한 저장소(group_repos, 이 PC 의 git 폴더) **안에 있는 .py 파일**만,
  ② 인자는 영문·숫자·몇 가지 기호(`-_./\\:@,+=`)만 — 따옴표·;·|·&·<·>·$·괄호·한글이 들어가면 거기서 명령이 끝남,
  ③ 셸 없이(shell=False) 매니저의 파이썬으로, 저장소 폴더에서, 시간 제한,
  ④ 매니저 창에서 정확한 명령을 보여 주고 사람이 누를 때만(자동 실행 없음).
- claude.ai 화면 글은 줄바꿈 없이 이어 붙어 읽히므로(read_messages) 줄 단위가 아니라 낱말 단위로 끝을 정한다.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
from pathlib import Path

MAX_CMD = 400
MAX_COMMANDS = 5
TIMEOUT = 300
_ARG = r"[A-Za-z0-9_./\\:@,+=-]+"
_PY = r"(?:python3?|py)(?:\.exe)?"
# 인자는 다음 `python …` 앞에서 끝 — 화면 글이 줄바꿈 없이 이어 읽혀 명령 여럿이 하나로 붙지 않게(ISSUE-078)
_CMD = re.compile(rf"(?<![\w./\\-]){_PY}\s+({_ARG}\.py)((?:\s+(?!{_PY}(?:\s|$)){_ARG})*)")
STOP_WORDS = {"copy", "복사", "bash", "powershell", "shell", "code", "and", "then", "or", "또는"}


def extract_commands(text: str) -> list[str]:
    """답글 글에서 `python x.py …` 명령들(같은 것은 한 번, 최대 MAX_COMMANDS 개)."""
    return list(_commands_of(text or ""))


@functools.lru_cache(maxsize=512)   # 글만 봄 — 파일이 있는지(check_command)는 기억하지 않는다(ISSUE-252)
def _commands_of(text: str) -> tuple[str, ...]:
    out: list[str] = []
    for m in _CMD.finditer(text):
        args = []
        for tok in m.group(2).split():
            if tok.lower() in STOP_WORDS:
                break
            args.append(tok)
        cmd = " ".join(["python", m.group(1), *args])[:MAX_CMD]
        if cmd not in out:
            out.append(cmd)
        if len(out) >= MAX_COMMANDS:
            break
    return tuple(out)


def check_command(cmd: str, repo: Path | None) -> tuple[list[str] | None, str]:
    """실행해도 되는지. (argv, '') 또는 (None, 까닭). argv[0] 은 이 매니저의 파이썬."""
    if not repo or not (repo / ".git").exists():
        return None, "그룹에 연결한 저장소가 이 PC 에 없음(그룹 오른쪽 클릭 → 저장소 작업표)"
    parts = (cmd or "").split()
    if len(parts) < 2 or parts[0] != "python" or not parts[1].endswith(".py") or len(cmd) > MAX_CMD:
        return None, "python <파일>.py 꼴이 아님"
    if any(not re.fullmatch(_ARG, p) for p in parts[1:]):
        return None, "쓸 수 없는 글자가 있음"
    script = Path(parts[1].replace("\\", "/"))
    if script.is_absolute() or ".." in script.parts:
        return None, "저장소 안 상대 경로만"
    root = repo.resolve()
    full = (root / script).resolve()
    if root not in full.parents or not full.is_file():
        return None, f"저장소에 없는 파일: {parts[1]}"
    if any(p.startswith(".") for p in full.relative_to(root).parts):
        return None, "숨은 폴더의 파일"
    return [python_exe(), str(full), *parts[2:]], ""


def python_exe() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
        exe = exe.with_name("python.exe")
    return str(exe)


def has_dry_run(argv: list[str]) -> bool:
    """스크립트가 --dry-run 을 받는데 명령에 안 붙어 있으면 True(먼저 미리 돌려 보기를 권함)."""
    if any(a in ("--dry-run", "--dry_run", "-n") for a in argv[2:]):
        return False
    try:
        return "--dry-run" in Path(argv[1]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def run_command(argv: list[str], cwd: Path, timeout: int = TIMEOUT) -> tuple[int | None, str]:
    """(종료 코드 — 시간 초과면 None, 출력 stdout+stderr). 셸 없이, 창 없이."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    try:
        out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                             cwd=str(cwd), env=env, shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        return None, text + f"\n[{timeout}초 넘어 멈춤]"
    except OSError as exc:
        return -1, f"[실행 못 함: {exc}]"
    text = out.stdout or ""
    if out.stderr:
        text += ("\n" if text else "") + "[stderr]\n" + out.stderr
    return out.returncode, text


def result_message(cmd: str, code: int | None, output: str, limit: int = 3000) -> str:
    """대화에 붙여 보낼 글: 명령·종료 코드·출력 끝부분(길면 앞을 자름 — 오류는 보통 끝에 있음)."""
    body = output.strip()
    if len(body) > limit:
        body = "…(앞부분 생략)\n" + body[-limit:]
    status = "시간 초과" if code is None else f"종료 코드 {code}"
    return f"PC 에서 실행한 결과입니다 ({status}).\n$ {cmd}\n```\n{body or '(출력 없음)'}\n```"
