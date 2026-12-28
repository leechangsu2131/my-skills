"""다른 작업 창에서 합쳐 끝난 이어서 대상을 찾는다."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

import group_now

_PR = re.compile(r"(?:\(PR\s*#|pull request\s*#|PR\s*#)(\d+)", re.I)
_MR = re.compile(r"\bMR\s*!\s*(\d+)", re.I)
_TASK = re.compile(r"task/([A-Z]{1,2}\d+(?:-\d+)?)", re.I)
_STATE = re.compile(r"^\s*\[상태\]\s*([\s\S]*)$", re.M)
_OURS = re.compile(r"^\s*할 일\s*[:：]\s*(.*)$", re.M)


def merged_at(merges: list[dict]) -> dict[tuple[str, str], str]:
    """PR·MR·task/T 번호가 main 으로 들어간 시각. main 을 task 가지에 합친 줄은 제외."""
    out = {}
    for row in merges or ():
        subject = str((row or {}).get("subject") or "")
        if re.search(r"merge:\s*origin/main\s*→\s*task/", subject, re.I):
            continue
        if not (_PR.search(subject) or _MR.search(subject) or "into 'main'" in subject or "into main" in subject
                or "병합" in subject):
            continue
        at = str((row or {}).get("at") or "")
        for n in _PR.findall(subject): out[("PR", str(int(n)))] = at
        for n in _MR.findall(subject): out[("MR", str(int(n)))] = at
        for n in _TASK.findall(subject): out[("T", n.upper())] = at
    return out


def remaining_refs(messages: list[dict]) -> list[tuple[str, str]]:
    """마지막 내 글 뒤 Claude 상태의 번호, 없으면 내 글의 할 일 번호."""
    mine = [i for i, m in enumerate(messages or ()) if (m or {}).get("who") == "나"]
    if not mine: return []
    last = mine[-1]
    after = "\n".join(str((m or {}).get("text") or "") for m in messages[last + 1:]
                      if (m or {}).get("who") == "Claude")
    state = _STATE.search(after)
    own = _OURS.search(str((messages[last] or {}).get("text") or ""))
    text = state.group(1) if state else (own.group(1) if own else str((messages[last] or {}).get("text") or ""))
    return group_now.refs_in(text)


def done_after(messages: list[dict], merges: list[dict], stopped_at: str) -> list[tuple[str, str]]:
    refs = remaining_refs(messages)
    if not refs: return []
    merged = merged_at(merges)
    try: stopped = datetime.fromisoformat(stopped_at)
    except (TypeError, ValueError): return []
    times = []
    for ref in refs:
        at = merged.get(ref)
        try: when = datetime.fromisoformat(at) if at else None
        except (TypeError, ValueError): when = None
        if when is None: return []
        times.append(when)
    return refs if any(when > stopped for when in times) else []


def merged_subset_after(messages: list[dict], merges: list[dict], stopped_at: str) -> list[tuple[str, str]]:
    refs = remaining_refs(messages)
    if not refs: return []
    merged = merged_at(merges)
    try: stopped = datetime.fromisoformat(stopped_at)
    except (TypeError, ValueError): return []
    out = []
    for ref in refs:
        try: when = datetime.fromisoformat(merged.get(ref, ""))
        except (TypeError, ValueError): continue
        if when > stopped: out.append(ref)
    return out if len(out) < len(refs) else []


def read_messages(path, sid: str, url: str) -> list[dict]:
    """본문 저장소에서 한 대화만 시간순으로 읽는다."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            rows = db.execute("SELECT who,text,coalesce(nullif(created_at,''),seen) FROM messages WHERE sid=? AND url=? ORDER BY coalesce(nullif(created_at,''),seen),id", (sid, url)).fetchall()
    except sqlite3.Error:
        return []
    return [{"who": who, "text": text, "at": at} for who, text, at in rows]
