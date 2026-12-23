"""지시서를 매니저와 따로 도는 프로세스로 맡기는 실행기 (ISSUE-186, 조각 4).

사용법:
    python brief_run.py <지시서> --repo <저장소 폴더> [--resume]

커밋·푸시·합치기는 하지 않는다. 명령은 늘 목록(list)으로 부르며 shell=True 는 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import briefs  # noqa: E402
import state_log  # noqa: E402

DELEGATE = HERE.parent / "util-ai-delegate" / "delegate.py"
TIMEOUT_SEC = 2400
REASON_LIMIT = 60
LOCK_NAME = "brief_run.lock"


def lock_path() -> Path:
    return state_log.state_dir() / LOCK_NAME


def pick_engine(codex_auth: Path | None = None) -> str:
    """~/.codex/auth.json 이 있으면 codex, 없으면 agy."""
    auth = Path.home() / ".codex" / "auth.json" if codex_auth is None else Path(codex_auth)
    return "codex" if auth.is_file() else "agy"


def is_pid_alive(pid: int) -> bool:
    """해당 pid 프로세스가 살아 있는지 확인한다."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        process_query_limited = 0x1000
        still_active = 259
        error_access_denied = 5
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = k32.OpenProcess(process_query_limited, False, pid)
        if not handle:
            return ctypes.get_last_error() == error_access_denied
        try:
            code = ctypes.c_ulong()
            if k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == still_active
            return True
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _read_lock_pid(path: Path) -> int:
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    try:
        pid = int(raw)
    except ValueError:
        return 0
    return pid if pid > 0 else 0


def _write_lock(path: Path, pid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(str(pid), encoding="utf-8")
    os.replace(tmp, path)


def acquire_lock(path: Path | None = None, my_pid: int | None = None) -> bool:
    """잠금 파일을 잡는다. 살아 있는 다른 pid 가 들고 있으면 False, 죽었으면 넘겨받는다."""
    target = lock_path() if path is None else Path(path)
    pid = os.getpid() if my_pid is None else int(my_pid)
    target.parent.mkdir(parents=True, exist_ok=True)

    for _ in range(2):
        try:
            fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            holder = _read_lock_pid(target)
            if holder and holder != pid and is_pid_alive(holder):
                return False
            # 죽었거나 깨진 잠금 — 넘겨받는다.
            _write_lock(target, pid)
            return True
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(str(pid))
            return True
    return False


def release_lock(path: Path | None = None, my_pid: int | None = None) -> None:
    """내 pid 가 적힌 잠금 파일만 지운다."""
    target = lock_path() if path is None else Path(path)
    pid = os.getpid() if my_pid is None else int(my_pid)
    if _read_lock_pid(target) == pid:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass


def clip_reason(text: str, limit: int = REASON_LIMIT) -> str:
    """실패 까닭에서 마지막 유효 줄을 뽑아 한 줄 60자 안으로 줄인다."""
    lines = [" ".join(line.split()) for line in str(text or "").splitlines()]
    non_empty = [line for line in lines if line]
    picked = non_empty[-1] if non_empty else "까닭 없음"
    picked = picked.replace("-->", "->")
    return picked[:limit]


def _default_run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _failure_text(result: subprocess.CompletedProcess, label: str) -> str:
    err = getattr(result, "stderr", "") or ""
    out = getattr(result, "stdout", "") or ""
    if err.strip():
        return clip_reason(err)
    if out.strip():
        return clip_reason(out)
    return clip_reason(f"{label} 실패 (코드 {result.returncode})")


def _read_branch(brief_path: Path) -> str:
    with brief_path.open("r", encoding="utf-8") as f:
        text = f.read(briefs.MAX_READ_CHARS)
    item = briefs.parse_brief(text, brief_path)
    if item is None:
        raise ValueError(f"지시서 첫 줄에 맡김 표시가 없습니다: {brief_path}")
    if not item["branch"]:
        raise ValueError(f"지시서에서 가지 이름을 찾지 못했습니다: {brief_path}")
    return briefs.validate_branch(item["branch"])


def run_brief(
    path: str | Path,
    repo: str | Path,
    resume: bool = False,
    *,
    run_cmd: Callable[[list[str]], subprocess.CompletedProcess] | None = None,
    lock_file: Path | None = None,
    codex_auth: Path | None = None,
    delegate_script: Path | None = None,
    now_fn: Callable[[], datetime] = datetime.now,
) -> int:
    """지시서 하나를 실행한다. 종료 코드를 돌려준다."""
    brief_path = Path(path)
    repo_path = Path(repo)
    runner = _default_run if run_cmd is None else run_cmd
    delegate_path = DELEGATE if delegate_script is None else Path(delegate_script)
    lpath = lock_path() if lock_file is None else Path(lock_file)

    try:
        branch = _read_branch(brief_path)
        tree = briefs.tree_path(repo_path, branch)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if tree.exists() and not resume:
        print(f"작업 폴더가 이미 있습니다 (--resume 필요): {tree}", file=sys.stderr)
        return 2

    if not acquire_lock(lpath):
        print(f"다른 지시서 실행기가 도는 중입니다: {lpath}", file=sys.stderr)
        return 3

    try:
        start_dt = now_fn()
        briefs.set_state(brief_path, "하는 중", f"{start_dt:%m-%d %H:%M} {tree.name}")

        if not tree.exists():
            git_steps = [
                ("git fetch", ["git", "-C", str(repo_path), "fetch", "origin"]),
                (
                    "git worktree add",
                    ["git", "-C", str(repo_path), "worktree", "add", str(tree), "-b", branch, "origin/main"],
                ),
            ]
            for label, cmd in git_steps:
                try:
                    res = runner(cmd)
                except Exception as exc:
                    reason = clip_reason(f"{label}: {exc}")
                    briefs.set_state(brief_path, "멈춤", reason)
                    print(reason, file=sys.stderr)
                    return 1
                if res.returncode != 0:
                    reason = _failure_text(res, label)
                    briefs.set_state(brief_path, "멈춤", reason)
                    print(reason, file=sys.stderr)
                    return int(res.returncode) or 1

        engine = pick_engine(codex_auth)
        delegate_cmd = [
            sys.executable,
            str(delegate_path),
            "run",
            "--engine", engine,
            "--full",
            "--write",
            "--timeout", str(TIMEOUT_SEC),
            "--cd", str(tree),
            "--prompt-file", str(brief_path),
        ]
        try:
            res = runner(delegate_cmd)
        except Exception as exc:
            reason = clip_reason(f"delegate: {exc}")
            briefs.set_state(brief_path, "멈춤", reason)
            print(reason, file=sys.stderr)
            return 1

        if res.returncode == 0:
            end_dt = now_fn()
            minutes = max(0, int((end_dt - start_dt).total_seconds() // 60))
            briefs.set_state(brief_path, "검토 기다림", f"{end_dt:%m-%d %H:%M} {tree.name} {minutes}분")
            return 0

        reason = _failure_text(res, "delegate")
        briefs.set_state(brief_path, "멈춤", reason)
        print(reason, file=sys.stderr)
        return int(res.returncode) or 1
    except Exception as exc:
        reason = clip_reason(f"{type(exc).__name__}: {exc}")
        try:
            briefs.set_state(brief_path, "멈춤", reason)
        except Exception:
            pass
        print(reason, file=sys.stderr)
        return 1
    finally:
        release_lock(lpath)


def launch(path: str | Path, repo: str | Path, resume: bool = False) -> subprocess.Popen:
    """매니저가 부른다: 창 없이 분리된 프로세스로 띄우고 바로 돌아온다."""
    cmd = [sys.executable, str(Path(__file__).resolve()), str(path), "--repo", str(repo)]
    if resume:
        cmd.append("--resume")
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
        "shell": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="지시서 하나를 따로 도는 프로세스로 맡긴다.")
    parser.add_argument("brief", help="지시서 파일 경로")
    parser.add_argument("--repo", required=True, help="기준 git 저장소 폴더")
    parser.add_argument("--resume", action="store_true", help="이미 있는 작업 폴더에서 이어서 실행")
    args = parser.parse_args(argv)
    return run_brief(args.brief, args.repo, resume=args.resume)


if __name__ == "__main__":
    raise SystemExit(main())
