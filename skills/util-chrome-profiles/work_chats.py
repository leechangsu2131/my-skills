"""PC별 작업 대화 기록 읽기·쓰기 (ISSUE-131)."""
from __future__ import annotations

import json
import os
import re
import socket
from datetime import datetime, timezone
from pathlib import Path


def pc_name() -> str:
    raw = os.environ.get("COMPUTERNAME") or socket.gethostname()
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._-") or "device"


def merge_files(directory: Path) -> dict:
    merged: dict[str, dict] = {}
    for path in sorted(directory.glob("work_chats.*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        for sid, row in data.items():
            if not isinstance(sid, str) or not isinstance(row, dict) or not row.get("url"):
                continue
            stamp = _stamp(row.get("active_at"))
            previous = _stamp((merged.get(sid) or {}).get("active_at"))
            if stamp > previous:
                merged[sid] = row
    return merged


def write_own(directory: Path, records: dict) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"work_chats.{pc_name()}.json"
    payload = json.dumps(records, ensure_ascii=False, indent=1)
    try:
        unchanged = target.read_text(encoding="utf-8") == payload
    except (OSError, UnicodeError):
        unchanged = False
    if not unchanged:
        temp = target.with_suffix(".json.tmp")
        temp.write_text(payload, encoding="utf-8")
        os.replace(temp, target)
    return target


def _stamp(value) -> datetime:
    try:
        stamp = datetime.fromisoformat(str(value))
        return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
