"""총괄이 문서 등에서 끝낸 일을 대화별로 표시한다 (ISSUE-286)."""
from __future__ import annotations

import re
from datetime import datetime


def task_ref(value: str) -> tuple[str, str | None] | None:
    """작업 번호와 갈래. 조사·문장부호는 갈래가 아니며, 모호하면 None."""
    text = str(value or "").strip()
    m = re.match(r"^([A-Z]{1,3}\d+(?:-\d+)*)(.*)$", text, re.I)
    if not m:
        return None
    number, tail = m.group(1).upper(), m.group(2)
    branch = None
    particles = {"은", "는", "이", "을", "를", "와", "과"}
    if tail and "가" <= tail[0] <= "힣":
        if tail[0] not in particles:
            branch, tail = tail[0], tail[1:]
            if tail and "가" <= tail[0] <= "힣" and tail[0] not in particles:
                return None
    if tail and tail[0].isascii() and tail[0].isalpha():
        return None
    return number, branch


def matches(closed: str, current: str) -> bool:
    a, b = task_ref(closed), task_ref(current)
    if not a or not b:
        return False
    root, branch = a
    other, other_branch = b
    return other == root and (branch is None or other_branch == branch)


def record_key(sid: str, url: str) -> str:
    return f"{sid}\n{url}"


def mark(store: dict, sid: str, url: str, number: str, prefix: str, at: str, why: str) -> None:
    store[record_key(sid, url)] = {"sid": sid, "url": url, "number": number, "prefix": prefix,
                                  "at": at, "why": why, "mark": at, "active": True}


def is_closed(store: dict, sid: str, url: str, current_prefix: str | None, current_number: str | None) -> bool:
    row = store.get(record_key(sid, url)) if isinstance(store, dict) else None
    if not isinstance(row, dict) or row.get("active") is False:
        return False
    # 못 읽은 글은 닫힘을 유지. 새로 맡긴 글은 시각과 무관하게 되살린다.
    if current_prefix is None:
        return True
    return str(row.get("prefix") or "") == current_prefix


def merge(*sources) -> dict:
    out = {}
    for source in sources:
        for key, row in (source.items() if isinstance(source, dict) else ()):
            if not isinstance(row, dict):
                continue
            old = out.get(key)
            if old is None or str(row.get("mark") or row.get("at") or "") > str(old.get("mark") or old.get("at") or ""):
                out[key] = row
    return out


_ASSIGN = re.compile(r"(?:투자|맡긴 일|맡아\s*주세요|이어받아\s*주세요)\s*[:：]?\s*((?:T|S|P)\d+(?:-\d+)*[가-힣]?)", re.I)
_CONTINUE = re.compile(r"^(?:다음|계속)[.!。!]*$", re.I)


def assigned_work(messages: list[dict]) -> list[dict]:
    """마지막 맡긴 일. 같은 본문은 앞부분 표시로 합치고 가장 이른 확인 시각을 쓴다."""
    grouped = {}
    for msg in messages or ():
        if (msg or {}).get("who") != "나":
            continue
        body = " ".join(str((msg or {}).get("text") or "").split())
        if "확인 끝났습니다" in body and "더 이어서 할 것은 없습니다" in body:
            continue
        if not re.search(r"맡아|이어받", body):
            continue
        m = _ASSIGN.search(body)
        if not m or _CONTINUE.fullmatch(body):
            continue
        number = m.group(1)
        prefix = str(msg.get("prefix") or body[:80]) + "\n" + str(msg.get("norm") or body[:220])
        try:
            at = datetime.fromisoformat(str(msg.get("at") or "")).timestamp()
        except (ValueError, TypeError):
            at = None
        key = (prefix, number)
        row = grouped.setdefault(key, {"number": number, "prefix": prefix, "at": at,
                                      "handoff": "이어받" in body, "body": body})
        if at is not None and (row["at"] is None or at < row["at"]):
            row["at"] = at
    return sorted(grouped.values(), key=lambda row: row["at"] if row["at"] is not None else float("-inf"))


def handed_off_assignment(own: dict, others: list[dict]) -> str:
    """확실히 같은 갈래를 더 늦게 이어받은 계정의 짧은 이름만 반환한다."""
    own_ref = task_ref(own.get("number", ""))
    own_at = own.get("at")
    if not own_ref or own_at is None:
        return ""
    for other in others or ():
        their_ref = task_ref(other.get("number", ""))
        if (not other.get("handoff") or not their_ref or their_ref != own_ref
                or other.get("at") is None or other["at"] <= own_at):
            continue
        return str(other.get("who") or "")
    return ""
