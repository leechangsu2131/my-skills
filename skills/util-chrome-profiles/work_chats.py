"""PC별 작업 대화 기록 읽기·쓰기 (ISSUE-131)."""
from __future__ import annotations

import json
import os
import re
import socket
from datetime import datetime, timedelta, timezone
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


def merge_rows(*sources: dict) -> dict:
    """계정마다 active_at 가 가장 늦은 기록(같으면 앞 것)."""
    merged: dict[str, dict] = {}
    for source in sources:
        for sid, row in (source or {}).items():
            if isinstance(row, dict) and row.get("url") and (
                    sid not in merged or _stamp(row.get("active_at")) > _stamp(merged[sid].get("active_at"))):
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


_AGO = re.compile(r"\s*(?:(방금)|(어제)|(\d+)\s*(초|분|시간|일)\s*전)\s*")


def age_upper_minutes(when: str | None) -> int | None:
    """메시지 끝 시각 글('방금'·'5분 전'·'1시간 전'·'어제'·'3일 전') → 가장 오래됐을 수 있는 분.
    '1시간 전'은 1시간 59분 전일 수도 있으므로 넉넉히 잡는다 — 옛 대화를 실제보다 최근으로 잘못 보지 않게."""
    m = _AGO.fullmatch(when or "")
    if not m:
        return None
    if m.group(1):
        return 1
    if m.group(2):
        return 2 * 1440
    n, unit = int(m.group(3)), m.group(4)
    return {"초": 1, "분": n + 1, "시간": (n + 1) * 60, "일": (n + 1) * 1440}[unit]


def last_activity(messages: list | None, now: datetime) -> datetime | None:
    """대화 마지막 메시지의 시각(화면 글로, 넉넉히 오래된 쪽). 모르면 None."""
    for message in reversed(messages or []):
        if isinstance(message, dict) and message.get("when"):
            age = age_upper_minutes(str(message["when"]))
            return now - timedelta(minutes=age) if age is not None else None
    return None


def is_newer(record: dict | None, url: str, at: datetime, same_gap_min: int = 2) -> bool:
    """at 에 활동이 있던 url 이 지금 작업 대화 기록(record)을 바꿀 만한지.
    다른 대화는 기록보다 늦을 때만, 같은 대화는 same_gap_min 분 넘게 늦을 때만(쓰기 줄이기)."""
    if not record or not record.get("url"):
        return True
    old = _stamp(record.get("active_at"))
    at = at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
    if record.get("url") != url:
        return at > old
    return at - old >= timedelta(minutes=same_gap_min)


def _stamp(value) -> datetime:
    try:
        stamp = datetime.fromisoformat(str(value))
        return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
