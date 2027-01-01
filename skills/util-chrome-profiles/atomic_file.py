"""파일을 임시 파일에 쓰고 한 번에 바꿔 끼운다 — OneDrive 폴더에서도 빠르게 (ISSUE-201).

OneDrive 폴더에 내용 있는 새 파일을 쓰면 한 번에 약 140ms 가 걸린다(12-24 잼: 폴더 안 임시 파일 139ms, 밖에서 만들어
바꿔 끼우면 2ms). 설정 저장은 config.json·writer.json 두 개라 화면이 0.3초씩 멈췄다. 임시 파일만 OneDrive 밖에 만들고,
바꿔 끼우기는 예전처럼 한 번에 한다(쓰다가 꺼져도 원래 파일이 깨지지 않음). OneDrive 는 똑같이 올린다.
"""
from __future__ import annotations

import os
import threading
import uuid
from pathlib import Path


def in_onedrive(path: Path) -> bool:
    return any(part.lower().startswith("onedrive") for part in Path(path).parts)


def _staging(path: Path) -> Path | None:
    """OneDrive 밖의 임시 파일 자리(스레드마다 다르게). 쓸 곳이 없으면 None."""
    base = os.environ.get("LOCALAPPDATA")
    if not base or not in_onedrive(path) or in_onedrive(Path(base)):
        return None
    return Path(base) / "my-skills" / "staging" / f"{os.getpid()}-{threading.get_ident()}-{path.name}.tmp"


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = _staging(path)
    if tmp is not None:
        try:
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
            return
        except OSError:   # 다른 드라이브라 바꿔 끼울 수 없거나 잠깐 잠김 — 예전 방식으로 한 번 더
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}-{threading.get_ident()}-{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
