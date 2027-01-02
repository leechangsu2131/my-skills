"""총괄이 문서 등에서 끝낸 일을 대화별로 표시한다 (ISSUE-286)."""
from __future__ import annotations

import re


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


def is_closed(store: dict, sid: str, url: str, current: str | None) -> bool:
    row = store.get(record_key(sid, url)) if isinstance(store, dict) else None
    if not isinstance(row, dict) or row.get("active") is False:
        return False
    # 못 읽은 글은 닫힘을 유지. 새로 맡긴 글은 시각과 무관하게 되살린다.
    if current is None:
        return True
    return str(row.get("prefix") or "") == current


def stop_key(sid: str, url: str) -> str:
    """선생님이 멈춘 대화의 줄(ISSUE-299) — 총괄이 끝낸 줄과 다른 열쇠라 서로 안 덮는다."""
    return record_key(sid, url) + "\n멈춤"


def set_stop(store: dict, sid: str, url: str, active: bool, at: str) -> None:
    """멈춤·다시 하기. 지우지 않고 active 만 바꿔 늦은 쪽이 이긴다(다른 PC 의 옛 줄이 되살리지 않게)."""
    store[stop_key(sid, url)] = {"sid": sid, "url": url, "number": "", "prefix": "", "at": at, "mark": at,
                                 "why": "선생님이 멈춤", "active": active}


def is_stopped(store, sid: str, url: str) -> bool:
    """새 글이 와도 풀리지 않는다 — '다시 하기'를 눌러야 풀린다."""
    row = store.get(stop_key(sid, url)) if isinstance(store, dict) else None
    return bool(isinstance(row, dict) and row.get("active"))


def stopped_urls(store) -> set:
    """멈춘 대화 주소 — 계정을 모르고 주소만 읽은 곳(창 훑기)에서 견준다."""
    rows = store.items() if isinstance(store, dict) else ()
    return {str(r.get("url") or "") for k, r in rows if str(k).endswith("\n멈춤") and isinstance(r, dict) and r.get("active")}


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


_NUMBER = re.compile(r"(?<![A-Za-z0-9])([TSP]\d+(?:-\d+)*[가-힣]?)", re.I)   # 'MP3' 의 P3 는 번호가 아니다
# 화면이 글 끝에 붙이는 접힘 표시·날짜·시각. 읽은 날에 따라 '오후 6:54' → '12월 28일 오후 6:54' 로 바뀐다. 시각이 있어야 뗀다
_SHOWN_END = re.compile(r"(?:\s*메시지\s*접힘)?(?:\s*(?:오늘|어제|그저께|[월화수목금토일]요일|(?:\d{4}년\s*)?\d{1,2}월\s*\d{1,2}일))?"
                        r"\s*(?:오전|오후)\s*\d{1,2}:\d{2}\s*$|\s*메시지\s*접힘\s*$")
_BETWEEN = re.compile(r"\s*\(그 사이 .*은 다른 창이 합쳤습니다\..*\)$")   # run_group_mode 가 이어가기 말 뒤에 붙이는 글
_CONTINUE = ("다음", "계속")


def _plain(text: str) -> str:
    return _SHOWN_END.sub("", " ".join(str(text or "").split())).strip()


def is_continue(text: str, words=()) -> bool:
    """이어가기 말('다음'·'계속'·그룹 설정 말)뿐인 글인가."""
    body = _BETWEEN.sub("", _plain(text)).rstrip(".!。 ")
    return body in {str(w or "").strip().rstrip(".!。 ") for w in (*_CONTINUE, *words) if str(w or "").strip()}


def is_closing(text: str) -> bool:
    """총괄의 닫는 글. 둘 다 있을 때만 — '이것까지 끝나면 … 확인 끝' 은 일을 시키는 글이다."""
    return "확인 끝났습니다" in text and "더 이어서 할 것은 없습니다" in text


def last_work(messages: list[dict], words=()) -> dict | None:
    """이어가기 말과 닫는 글을 뺀 마지막 내 글. {mark 견줄 표시, number 그 글이나 앞 글의 번호, own 그 글에 번호가 있나, body}."""
    number, last, seen = "", None, set()
    for msg in messages or ():
        if (msg or {}).get("who") != "나":
            continue
        body = _plain(msg.get("text"))
        if not body or is_closing(body) or is_continue(body, words):
            continue
        mark_ = re.sub(r"\s+", "", body)[:400]
        if mark_ in seen:   # 날짜 표기만 바뀐 옛 글이 새 줄로 다시 쌓인 것 — 그 사이 맡긴 새 일보다 뒤로 가면 안 된다
            continue
        seen.add(mark_)
        found = _NUMBER.search(body)
        number = found[1] if found else number
        last = {"mark": mark_, "number": number, "own": bool(found), "body": body}
    return last
