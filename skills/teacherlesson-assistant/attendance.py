"""Local-only attendance notes. Student names never leave the teacher PC."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import threading
import uuid
from datetime import date, datetime
from pathlib import Path

import submissions


KINDS = ("출석", "질병결석", "미인정결석", "출석인정", "지각", "조퇴", "결과")
MAX_ENTRIES_PER_DAY = 300
MAX_NOTE_LENGTH = 500
_LOCK = threading.RLock()


def _clean_text(value, label: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str):
        value = ""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", value).strip()
    text = re.sub(r"\s+", " ", text)[:limit]
    if required and not text:
        raise ValueError(f"{label}을(를) 적어 주세요.")
    return text


def _day(value: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc


def _path(base, day: str) -> Path:
    return Path(base) / f"{_day(day)}.json"


def _read(path: Path) -> list[dict]:
    end = time.monotonic() + 1
    while True:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as exc:
            if time.monotonic() >= end:
                raise ValueError("오늘 출결 기록을 읽지 못했어요. 잠시 뒤 다시 해 주세요.") from exc
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        if not isinstance(value, list):
            raise ValueError("오늘 출결 기록을 읽지 못했어요. 잠시 뒤 다시 해 주세요.")
        return value


def _write(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entries, ensure_ascii=False, indent=2))
        end = time.monotonic() + 1
        while True:
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if time.monotonic() >= end:
                    raise ValueError("출결을 저장하지 못했어요. 다시 눌러 주세요.") from None
                time.sleep(0.005 + (time.monotonic() % 0.02))
    except OSError:
        raise ValueError("출결을 저장하지 못했어요. 다시 눌러 주세요.") from None
    finally:
        tmp.unlink(missing_ok=True)


def get(base, roster_path, day: str) -> dict:
    day = _day(day)
    with _LOCK:
        entries = _read(_path(base, day))
    roster = submissions.load_roster(roster_path)
    return {
        "status": "success", "date": day,
        "roster": {str(number): name for number, name in sorted(roster.items())},
        "entries": sorted(entries, key=lambda item: str(item.get("created_at", "")), reverse=True),
        "storage": "이 PC의 데이터 폴더",
    }


def add(base, roster_path, body: dict) -> dict:
    if not isinstance(body, dict):
        raise ValueError("기록 형식이 잘못됐어요.")
    day = _day(body.get("date", ""))
    try:
        period = int(body.get("period")) if body.get("period") not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("교시는 1~12 사이 숫자로 적어 주세요.") from None
    if period is not None and not 1 <= period <= 12:
        raise ValueError("교시는 1~12 사이여야 해요.")
    kind = body.get("kind")
    if kind not in KINDS:
        raise ValueError("출결 종류를 목록에서 골라 주세요.")
    try:
        number = int(body.get("student_no")) if body.get("student_no") not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("번호는 1~60 사이 숫자로 적어 주세요.") from None
    if number is not None and not 1 <= number <= 60:
        raise ValueError("번호는 1~60 사이여야 해요.")

    roster = submissions.load_roster(roster_path)
    name = roster.get(number, "") if number is not None else ""
    if not name:
        name = _clean_text(body.get("student_name"), "학생 이름", 80)
    if number is None and not name:
        raise ValueError("학생 번호나 이름을 적어 주세요.")
    note = _clean_text(body.get("note"), "메모", MAX_NOTE_LENGTH)
    entry = {
        "id": uuid.uuid4().hex,
        "date": day,
        "period": period,
        "student_no": number,
        "student_name": name,
        "kind": kind,
        "note": note,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    path = _path(base, day)
    with _LOCK:
        entries = _read(path)
        if len(entries) >= MAX_ENTRIES_PER_DAY:
            raise ValueError(f"하루에 {MAX_ENTRIES_PER_DAY}건까지만 기록할 수 있어요.")
        entries.append(entry)
        _write(path, entries)
    return {"status": "success", "entry": entry, "storage": "이 PC의 데이터 폴더"}
