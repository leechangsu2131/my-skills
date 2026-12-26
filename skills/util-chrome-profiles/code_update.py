"""매니저가 켜진 뒤 코드가 바뀌었는지 본다 — '새 판 있음, 다시 켜 주세요' 안내 (ISSUE-075).

켜 둔 매니저는 저장소를 받아(git pull) 코드가 바뀌어도 예전 판 그대로 돈다. 12-04 이전에 켠 매니저가
12-08 08:42 까지 나흘을 돌며 '한 PC 만 저장'(ISSUE-066)을 모른 채 공유 설정을 저장해 OneDrive 충돌 사본이
밤새 쌓였다. 그래서 켤 때의 코드 시각을 기억해 두고, 그보다 새로 바뀐 코드 파일이 생기면 알린다.
처음엔 알리기만 했는데 껐다 켜기가 번거롭다는 요청(12-09, ISSUE-084)으로, 바뀐 코드가 1분 넘게 그대로이고
문법이 맞으며 사람이 손을 안 쓰고 매니저가 하던 일이 없을 때 저절로 다시 켠다(`wait_for_exit` 로 앞 판이 끝나길 기다림).
"""
from __future__ import annotations

from pathlib import Path

FOLDER = Path(__file__).resolve().parent


def code_files(folder: Path = FOLDER) -> list[Path]:
    """매니저가 쓰는 코드(.py). 시험 파일은 뺀다."""
    return sorted(p for p in Path(folder).glob("*.py")
                  if not p.name.startswith("test_") and p.name != "conftest.py")


def code_stamps(folder: Path = FOLDER) -> dict[str, float]:
    out = {}
    for path in code_files(folder):
        try:
            out[path.name] = path.stat().st_mtime
        except OSError:
            pass
    return out


def changed_since(start: dict[str, float], folder: Path = FOLDER) -> list[str]:
    """켤 때(start)보다 새로 바뀌었거나 새로 생긴 코드 파일 이름."""
    now = code_stamps(folder)
    return sorted(name for name, mtime in now.items() if mtime > start.get(name, 0.0) + 1)


def broken_files(folder: Path = FOLDER) -> list[str]:
    """문법이 깨진 코드 파일 — 저장소를 받는 도중이거나 누가 고치는 중이면 다시 켜지 않는다(ISSUE-084)."""
    import json
    import os
    import subprocess
    import sys

    folder = Path(folder)
    # compile() holds the GIL. Keep it out of the GUI process so even large
    # source files cannot block the event loop (ISSUE-266).
    child = r'''import ctypes, json, os, sys
try:
    if os.name == "nt":
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
except Exception:
    pass
from pathlib import Path
bad = []
for path in sorted(Path(sys.argv[1]).glob("*.py")):
    if path.name.startswith("test_") or path.name == "conftest.py":
        continue
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except (SyntaxError, ValueError, UnicodeDecodeError, OSError):
        bad.append(path.name)
print(json.dumps(bad, ensure_ascii=True))'''
    executable = Path(sys.executable) if sys.executable else None
    if executable and executable.is_file():
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            result = subprocess.run([str(executable), "-I", "-c", child, str(folder)],
                                    capture_output=True, text=True, encoding="utf-8", timeout=60,
                                    creationflags=flags)
            if result.returncode == 0:
                parsed = json.loads(result.stdout)
                expected = {path.name for path in code_files(folder)}
                if (isinstance(parsed, list)
                        and all(isinstance(name, str) and name in expected for name in parsed)
                        and len(set(parsed)) == len(parsed)):
                    return parsed
        except (OSError, subprocess.SubprocessError, UnicodeError, json.JSONDecodeError):
            pass
    # Any child failure or malformed output falls back to the trusted in-process scan.
    bad = []
    for path in code_files(folder):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (SyntaxError, ValueError, UnicodeDecodeError, OSError):
            bad.append(path.name)
    return bad


def wait_for_exit(pid: int, timeout_s: float = 30.0) -> bool:
    """앞 판 매니저(pid)가 끝날 때까지 기다린다 — 단축키·현황판 포트가 겹치지 않게. 끝났으면(또는 없으면) True."""
    import ctypes
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
    if not handle:
        return True
    try:
        return kernel32.WaitForSingleObject(handle, int(timeout_s * 1000)) == 0
    finally:
        kernel32.CloseHandle(handle)


def restart_args(argv: list[str], pid: int, geometry: tuple[int, int, int, int] | None, state: str) -> list[str]:
    """새 판으로 켤 명령줄 인자: 앞 판 인자에서 다시 켜기용 인자는 빼고 새로 붙인다."""
    keep, skip = [], False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg in ("--wait-pid", "--geometry", "--window-state"):
            skip = True
            continue
        if arg == "--restarted":
            continue
        keep.append(arg)
    out = keep + ["--restarted", "--wait-pid", str(pid), "--window-state", state]
    if geometry:
        out += ["--geometry", ",".join(str(int(v)) for v in geometry)]
    return out


def arg_value(argv: list[str], name: str) -> str | None:
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None
