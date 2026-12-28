"""다른 작업 창에서 합쳐 끝난 이어서 대상을 찾는다."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

import diagnostic_log as diag_log
import group_now
import work_board

_PR = re.compile(r"(?:\(PR\s*#|pull request\s*#|PR\s*#)(\d+)", re.I)
_MR = re.compile(r"\bMR\s*!\s*(\d+)", re.I)
_TASK = re.compile(r"task/([A-Z]{1,2}\d+(?:-\d+)?)(?![0-9])", re.I)
_NOT_TO_MAIN = re.compile(
    r"merge:\s*(?:origin/)?main\s*(?:→|->|into)\s*"
    r"|Merge\s+(?:remote-tracking\s+)?branch\s+['\"]?(?:origin/)?main['\"]?\s+into\s+",
    re.I,
)
_TO_MAIN = re.compile(r"into\s+['\"]?main['\"]?(?:\s|$|\()", re.I)
_OURS = re.compile(r"^\s*할 일\s*[:：]\s*(.*)$", re.M)
_STATUS_PART = re.compile(
    r"\s+[/|]\s+|\s*｜\s*|\s*·\s*(?=(?:하는\s*일|하는일|지금\s*하는\s*일|작업|끝낸\s*것|끝낸것|끝낸\s*일|끝|완료|다음(?:\s*할\s*일)?|막힘|막힌\s*것)\s*[:：])"
)
_REF_PREFIX = {"PR": "#", "MR": "!", "T": ""}


def _parse_dt(value: object) -> datetime | None:
    """ISO 시각을 같은 기준(현지 타임존 포함)으로 바꾼다. %cI(+09:00)와 타임존 없는 기록을 함께 견준다."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.astimezone()


def format_refs(refs: list[tuple[str, str]]) -> str:
    """번호 목록을 사람에게 보이는 꼴('#316·!138·T275')로 바꾼다."""
    return "·".join(f"{_REF_PREFIX.get(kind, kind)}{no}" for kind, no in refs)


def merged_at(merges: list[dict]) -> dict[tuple[str, str], str]:
    """PR·MR·task/T 번호가 main 으로 들어간 시각. main 을 task 가지에 합친 줄은 제외."""
    out: dict[tuple[str, str], str] = {}
    parsed: dict[tuple[str, str], datetime] = {}

    def record(ref: tuple[str, str], at: str, when: datetime | None) -> None:
        if ref not in out:
            out[ref] = at
            if when is not None:
                parsed[ref] = when
            return
        prev = parsed.get(ref)
        if when is not None and (prev is None or when > prev):
            out[ref] = at
            parsed[ref] = when

    for row in merges or ():
        subject = str((row or {}).get("subject") or "")
        if _NOT_TO_MAIN.search(subject):
            continue
        if not (_PR.search(subject) or _MR.search(subject) or _TO_MAIN.search(subject) or "병합" in subject):
            continue
        at = str((row or {}).get("at") or "")
        when = _parse_dt(at)
        for n in _PR.findall(subject):
            record(("PR", str(int(n))), at, when)
        for n in _MR.findall(subject):
            record(("MR", str(int(n))), at, when)
        for n in _TASK.findall(subject):
            tid = n.upper()
            if tid == "S8":
                continue
            record(("T", tid), at, when)
    return out


def _state_open_text(line: str) -> tuple[str, bool]:
    """[상태] 한 줄에서 '끝낸 것'을 빼고 하는 일·다음·막힘 글만 모은다. (글, 필드를 읽었는지)."""
    kept: list[str] = []
    saw_field = False
    for part in _STATUS_PART.split(line):
        name, sep, value = part.partition(":")
        if not sep:
            name, sep, value = part.partition("：")
        if not sep:
            continue
        clean_name = work_board._clean(name)
        for field, names in work_board.FIELDS.items():
            if clean_name in names:
                saw_field = True
                clean_value = work_board._clean(value)
                if field != "done" and clean_value.lower() not in work_board.NONE_WORDS and clean_value not in ("…", "..."):
                    kept.append(clean_value)
                break
    return " ".join(kept), saw_field


def remaining_refs(messages: list[dict]) -> list[tuple[str, str]]:
    """마지막 내 글 뒤 Claude 의 마지막 [상태] 줄(끝낸 것 제외), 없으면 내 글의 할 일 번호."""
    mine = [i for i, m in enumerate(messages or ()) if (m or {}).get("who") == "나"]
    if not mine:
        return []
    last = mine[-1]
    after = "\n".join(
        str((m or {}).get("text") or "")
        for m in messages[last + 1:]
        if (m or {}).get("who") == "Claude"
    )
    states = work_board._LINE.findall(after)
    if states:
        open_text, saw_field = _state_open_text(states[-1])
        if saw_field:
            return group_now.refs_in(open_text)
        return group_now.refs_in(states[-1])
    last_mine = str((messages[last] or {}).get("text") or "")
    own = _OURS.search(last_mine)
    return group_now.refs_in(own.group(1) if own else last_mine)


def done_after(messages: list[dict], merges: list[dict], stopped_at: str) -> list[tuple[str, str]]:
    refs = remaining_refs(messages)
    if not refs:
        return []
    stopped = _parse_dt(stopped_at)
    if stopped is None:
        return []
    merged = merged_at(merges)
    times: list[datetime] = []
    for ref in refs:
        when = _parse_dt(merged.get(ref, ""))
        if when is None:
            return []
        times.append(when)
    return refs if any(when > stopped for when in times) else []


def merged_subset_after(messages: list[dict], merges: list[dict], stopped_at: str) -> list[tuple[str, str]]:
    refs = remaining_refs(messages)
    if not refs:
        return []
    stopped = _parse_dt(stopped_at)
    if stopped is None:
        return []
    merged = merged_at(merges)
    out: list[tuple[str, str]] = []
    for ref in refs:
        when = _parse_dt(merged.get(ref, ""))
        if when is not None and when > stopped:
            out.append(ref)
    return out if len(out) < len(refs) else []


def read_messages(path, sid: str, url: str) -> list[dict]:
    """본문 저장소에서 한 대화만 시간순으로 읽는다."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            rows = db.execute(
                "SELECT id,who,text,coalesce(nullif(created_at,''),seen),prefix,norm FROM messages "
                "WHERE sid=? AND url=? ORDER BY coalesce(nullif(created_at,''),seen),id",
                (sid, url),
            ).fetchall()
    except sqlite3.Error as exc:
        diag_log.record_event("done_elsewhere_read_error", component="done_elsewhere", error_type=type(exc).__name__)
        return []
    return [{"id": ident, "who": who, "text": text, "at": at, "prefix": prefix, "norm": norm}
            for ident, who, text, at, prefix, norm in rows]


def message_version(path, sid: str, url: str) -> int:
    """한 대화가 바뀌었는지 확인하는 가벼운 표식."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            row = db.execute("SELECT coalesce(max(id),0) FROM messages WHERE sid=? AND url=?", (sid, url)).fetchone()
            return int(row[0] or 0) if row else 0
    except sqlite3.Error as exc:
        diag_log.record_event("done_elsewhere_read_error", component="done_elsewhere", error_type=type(exc).__name__)
        return -1


def database_version(path) -> int:
    """메시지 표가 바뀌었는지 캐시에서 확인한다."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            row = db.execute("SELECT coalesce(max(id),0) FROM messages").fetchone()
            return int(row[0] or 0) if row else 0
    except sqlite3.Error as exc:
        diag_log.record_event("done_elsewhere_read_error", component="done_elsewhere", error_type=type(exc).__name__)
        return -1


def read_urls(path, sid: str) -> list[str]:
    """한 계정의 대화 주소만 읽는다(읽기 전용, ISSUE-286)."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            return [row[0] for row in db.execute("SELECT DISTINCT url FROM messages WHERE sid=?", (sid,))]
    except sqlite3.Error as exc:
        diag_log.record_event("done_elsewhere_read_error", component="done_elsewhere", error_type=type(exc).__name__)
        return []
