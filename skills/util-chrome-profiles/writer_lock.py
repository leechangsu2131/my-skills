"""공유 설정(config.json)은 한 번에 한 PC 만 저장한다 (ISSUE-066).

OneDrive 는 PC 마다 복사본을 두고 나중에 맞춘다. 두 PC 매니저가 같은 파일을 저장하면 부딪혀 한쪽이
config-<PC>-N.json 사본으로 빠지고 옛 내용이 되돌아온다(ISSUE-065). 사람은 한 번에 한 PC 만 쓰므로
'사람이 지금 쓰는 PC' 만 저장하게 한다.

- 공유 폴더의 writer.json: {"pc": 저장 담당 PC, "since": 맡은 시각, "config_hash": 담당이 마지막으로 저장한 config.json 지문}
- 담당이 아닌 PC 는 읽기만 하고, 바꾼 것은 메모리에 들고 있다가 담당이 되면 합쳐 저장한다.
- 이 PC 에서 1분 안에 사람 입력이 있으면 담당을 넘겨받는다. 단 앞 담당이 마지막으로 저장한 내용이
  이 PC 까지 내려온 뒤(지문이 같아진 뒤)에 — OneDrive 가 아직 못 맞췄으면 최대 3분 기다린다.
- writer.json 이 아예 없으면(처음 켬, PC 한 대) 바로 담당이 된다.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
from datetime import datetime
from pathlib import Path

TAKEOVER_INPUT_SEC = 60   # 이 초 안에 사람 입력이 있으면 '지금 이 PC 를 쓰는 중'
SYNC_WAIT_SEC = 180       # 앞 담당의 마지막 저장이 내려오기를 기다리는 최대 초
PENDING_MAX_DAYS = 3


def this_pc() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"


def writer_path(config: Path) -> Path:
    return Path(config).with_name("writer.json")


def read_writer(path: Path) -> dict | None:
    """없거나 깨졌으면 None. OneDrive 가 쓰는 중이라 못 읽은 것도 None 이지만, 그때는 파일이 있으므로 exists 로 가린다."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("pc"), str) else None


def file_hash(path: Path) -> str:
    try:
        return hashlib.sha1(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def write_writer(path: Path, pc: str, config_hash: str, since: str | None = None) -> dict:
    data = {"pc": pc, "since": since or datetime.now().isoformat(timespec="seconds"), "config_hash": config_hash}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return data


def decide(writer: dict | None, writer_exists: bool, me: str, idle_sec: float, local_hash: str,
           waited_sec: float) -> str:
    """'writer'(이미 담당) · 'take'(지금 넘겨받음) · 'wait'(넘겨받을 차례인데 앞 담당 저장이 아직 안 내려옴) · 'reader'."""
    if writer is None:
        # 파일이 없으면 처음 — 바로 맡는다. 있는데 못 읽었으면(OneDrive 가 쓰는 중) 이번 차례는 읽기만
        return "take" if not writer_exists else "reader"
    if writer.get("pc") == me:
        return "writer"
    if idle_sec > TAKEOVER_INPUT_SEC:
        return "reader"
    if not writer.get("config_hash") or writer.get("config_hash") == local_hash or waited_sec >= SYNC_WAIT_SEC:
        return "take"
    return "wait"


# Reader handoff files use pending-, never config-, to avoid conflict-copy matching.
def pending_path(config: Path, pc: str) -> Path:
    return Path(config).with_name(f"pending-{pc}.json")


def pending_files(config: Path) -> list[Path]:
    try:
        return sorted(p for p in Path(config).parent.glob("pending-*.json") if p.is_file())
    except OSError:
        return []


def write_pending(path: Path, pc: str, base: dict, ours: dict, at: str | None = None) -> dict:
    data = {"pc": pc, "at": at or datetime.now().isoformat(timespec="microseconds"),
            "base": base, "ours": ours}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return data


def read_pending(path: Path) -> dict | None:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or not isinstance(data.get("pc"), str)
            or not isinstance(data.get("at"), str) or not isinstance(data.get("base"), dict)
            or not isinstance(data.get("ours"), dict)):
        return None
    return data
