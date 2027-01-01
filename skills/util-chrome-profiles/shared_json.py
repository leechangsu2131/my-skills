"""이 스킬 안에서 상태 JSON 을 안전하게 읽고 바꿔 쓴다."""
from __future__ import annotations

import json
import os
import random
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

try:
    import msvcrt
except ImportError:  # Linux の CI・作業者
    msvcrt = None
    try:
        import fcntl
    except ImportError:
        fcntl = None


def read(path: Path, default, *, seconds: float = 3, valid=None, quarantine: bool = True):
    path = Path(path)
    end = time.monotonic() + seconds
    malformed = False
    while True:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if valid is not None and not valid(value):
                malformed = True
                raise ValueError("JSON 모양이 맞지 않음")
            return value, "ok"
        except FileNotFoundError:
            return default, "missing"
        except (ValueError, json.JSONDecodeError):
            malformed = True
            if time.monotonic() >= end:
                break
            time.sleep(random.uniform(.005, .03))
        except OSError:
            if time.monotonic() >= end:
                return default, "failed"
            time.sleep(random.uniform(.005, .03))
    if not malformed:
        return default, "failed"
    if not quarantine:
        return default, "broken"
    try:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        broken = path.with_name(f"{path.name}.broken-{stamp}")
        os.replace(path, broken)
    except OSError:
        return default, "failed"
    return default, "broken"


@contextmanager
def lock(path: Path, seconds: float = 3):
    lock_path = Path(path).with_suffix(Path(path).suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as f:
        end = time.monotonic() + seconds
        while True:
            try:
                f.seek(0)
                if f.seek(0, os.SEEK_END) == 0:
                    f.write(b"\0")
                    f.flush()
                f.seek(0)
                if msvcrt is not None:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                elif fcntl is not None:
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise TimeoutError(f"잠금 시간 초과: {path}")
                time.sleep(random.uniform(.005, .03))
        try:
            yield
        finally:
            if msvcrt is not None:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            elif fcntl is not None:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def write(path: Path, text: str, *, seconds: float = 3):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f"{path.name}-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        end = time.monotonic() + seconds
        while True:
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if time.monotonic() >= end:
                    raise
                time.sleep(random.uniform(.005, .03))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
