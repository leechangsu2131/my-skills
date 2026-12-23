"""다음 일 줄 세우기 차례 규칙 (ISSUE-186, 조각 1 — 순수 코드).

Qt·win32·파일을 부르지 않는다.
`items` 는 `todo_items` dict(`work_board.add_todo`·`work_board.set_state` 를 쓴다).
줄 세운 일은 `state == "todo"` 이고 `queue_sid`(계정 sid)·`queue_no`(1부터)를 가진다.
"""
from __future__ import annotations

from datetime import datetime

import work_board

MAX_PER_ACCOUNT = 3
MAX_TRIES = 2
FINISH_WAIT_SECONDS = 20.0


def _clean(value) -> str:
    return str(value or "").strip()


def _norm_text(value) -> str:
    return " ".join(str(value or "").split())


def _item_text(item: dict) -> str:
    return str(item.get("full") or item.get("text") or "")


def _ts(now) -> float:
    if isinstance(now, datetime):
        return now.timestamp()
    return float(now)


def _queue_no(item: dict) -> int:
    val = item.get("queue_no")
    return val if isinstance(val, int) and not isinstance(val, bool) else 10**9


def _is_queued(item, sid: str = "") -> bool:
    if not isinstance(item, dict) or item.get("state") != "todo":
        return False
    qsid = _clean(item.get("queue_sid"))
    if not qsid:
        return False
    if sid and qsid != sid:
        return False
    return True


def _renumber(items: dict, sid: str) -> None:
    sid_clean = _clean(sid)
    if not sid_clean:
        return
    for idx, (_tid, item) in enumerate(rows(items, sid_clean), start=1):
        item["queue_no"] = idx


def rows(items: dict, sid: str) -> list[tuple[str, dict]]:
    """sid 의 남은 차례를 번호 순 `[(tid, item)]` 으로 돌려준다."""
    sid_clean = _clean(sid)
    if not sid_clean:
        return []
    found = [(tid, item) for tid, item in items.items() if _is_queued(item, sid_clean)]
    found.sort(key=lambda pair: (_queue_no(pair[1]), str(pair[1].get("made") or ""), pair[0]))
    return found


def counts(items: dict) -> dict[str, int]:
    """계정별 남은 차례 수 `{sid: n}`."""
    out: dict[str, int] = {}
    for item in items.values():
        if _is_queued(item):
            qsid = _clean(item.get("queue_sid"))
            out[qsid] = out.get(qsid, 0) + 1
    return out


def add(items: dict, sid: str, text: str, group: str = "", now: datetime | None = None) -> dict:
    """계정 차례에 일 하나를 넣는다. `{ok, tid, no, why}`."""
    sid_clean = _clean(sid)
    if not sid_clean:
        return {"ok": False, "tid": "", "no": 0, "why": "계정이 비어 있음"}
    raw = _clean(text)
    norm = _norm_text(raw)
    if not norm:
        return {"ok": False, "tid": "", "no": 0, "why": "글이 비어 있음"}
    existing = rows(items, sid_clean)
    if any(_norm_text(_item_text(it)) == norm for _tid, it in existing):
        return {"ok": False, "tid": "", "no": 0, "why": "같은 계정에 같은 일이 이미 있음"}
    if len(existing) >= MAX_PER_ACCOUNT:
        return {"ok": False, "tid": "", "no": 0, "why": f"계정마다 {MAX_PER_ACCOUNT}개까지 줄 세울 수 있음"}
    item = work_board.add_todo(items, raw, group, now=now)
    tid = next((k for k, v in items.items() if v is item), "")
    item["queue_sid"] = sid_clean
    item["queue_no"] = len(existing) + 1
    _renumber(items, sid_clean)
    return {"ok": True, "tid": tid, "no": item["queue_no"], "why": ""}


def remove(items: dict, tid: str) -> bool:
    """차례에서만 빼고 '적어 둔 일'(`state == 'todo'`)로 남긴다. 번호를 다시 매긴다."""
    item = items.get(tid)
    if not isinstance(item, dict):
        return False
    qsid = _clean(item.pop("queue_sid", ""))
    item.pop("queue_no", None)
    if not qsid:
        return False
    _renumber(items, qsid)
    return True


def move(items: dict, tid: str, new_sid: str) -> dict:
    """줄 세운 일을 다른 계정 차례로 옮긴다. 3개를 넘으면 거절하고 그대로 둔다."""
    target = _clean(new_sid)
    if not target:
        return {"ok": False, "why": "계정이 비어 있음"}
    item = items.get(tid)
    if not _is_queued(item):
        return {"ok": False, "why": "차례에 없는 일"}
    old_sid = _clean(item.get("queue_sid"))
    if old_sid == target:
        return {"ok": True, "why": ""}
    target_rows = rows(items, target)
    if len(target_rows) >= MAX_PER_ACCOUNT:
        return {"ok": False, "why": f"계정마다 {MAX_PER_ACCOUNT}개까지 줄 세울 수 있음"}
    item["queue_sid"] = target
    item["queue_no"] = len(target_rows) + 1
    _renumber(items, old_sid)
    _renumber(items, target)
    return {"ok": True, "why": ""}


class FinishWatch:
    """같은 url·같은 sig 로 `finished` 를 20초 넘게 떨어져 두 번 봤을 때만 True."""

    def __init__(self, wait_seconds: float = FINISH_WAIT_SECONDS) -> None:
        self.wait_seconds = float(wait_seconds)
        self._seen: dict[str, tuple[str, str, float]] = {}

    def reset(self, sid: str | None = None) -> None:
        if sid is None:
            self._seen.clear()
        else:
            self._seen.pop(_clean(sid), None)

    def note(self, sid: str, url: str, sig: str, state: str, now) -> bool:
        sid_clean = _clean(sid)
        url_clean = _clean(url)
        sig_clean = _clean(sig)
        if not sid_clean or not url_clean or not sig_clean:
            if sid_clean:
                self._seen.pop(sid_clean, None)
            return False
        if state != "finished":
            self._seen.pop(sid_clean, None)
            return False
        now_ts = _ts(now)
        prev = self._seen.get(sid_clean)
        if prev is None or prev[0] != url_clean or prev[1] != sig_clean or now_ts < prev[2]:
            self._seen[sid_clean] = (url_clean, sig_clean, now_ts)
            return False
        return (now_ts - prev[2]) > self.wait_seconds


def next_to_send(items: dict, sid: str, sig: str) -> str:
    """맨 앞 차례 tid. 빈 sid·빈 sig 거나 옛 답(`queue_sent_sig == sig`)·보내는 중이 있으면 ''."""
    sid_clean = _clean(sid)
    sig_clean = _clean(sig)
    if not sid_clean or not sig_clean:
        return ""
    for item in items.values():
        if not isinstance(item, dict):
            continue
        item_sids = {_clean(item.get("queue_sid")), _clean(item.get("sid"))}
        if sid_clean not in item_sids:
            continue
        if item.get("queue_wait"):
            return ""
        sent_sig = _clean(item.get("queue_sent_sig"))
        if sent_sig and sent_sig == sig_clean:
            return ""
    queued = rows(items, sid_clean)
    return queued[0][0] if queued else ""


def begin(items: dict, tid: str, sig: str, now: datetime | None = None) -> bool:
    """보내기 전에 `doing` 으로 바꾸고 `queue_sent_sig`·`queue_try`·`queue_wait` 를 남긴다."""
    item = items.get(tid)
    if not isinstance(item, dict):
        return False
    qsid = _clean(item.get("queue_sid")) or _clean(item.get("sid"))
    if not qsid:
        return False
    work_board.set_state(items, tid, "doing", sid=qsid, now=now)
    item["queue_sent_sig"] = _clean(sig)
    item["queue_try"] = int(item.get("queue_try") or 0) + 1
    item["queue_wait"] = True
    _renumber(items, qsid)
    return True


def confirm(items: dict, tid: str) -> bool:
    """보내기 성공이 확인되면 `queue_wait` 와 차례 표시만 지운다(`queue_sent_sig` 는 남긴다)."""
    item = items.get(tid)
    if not isinstance(item, dict):
        return False
    qsid = _clean(item.pop("queue_sid", ""))
    item.pop("queue_no", None)
    item.pop("queue_wait", None)
    if qsid:
        _renumber(items, qsid)
    return True


def fail(items: dict, tid: str) -> str:
    """글을 안 넣은 것이 확실한 실패만 부른다. `'retry'` 또는 `'stop'`."""
    item = items.get(tid)
    if not isinstance(item, dict):
        return "stop"
    qsid = _clean(item.get("queue_sid")) or _clean(item.get("sid"))
    tries = int(item.get("queue_try") or 0)
    item.pop("queue_sent_sig", None)
    item.pop("queue_wait", None)
    work_board.set_state(items, tid, "todo")
    if tries >= MAX_TRIES:
        item.pop("queue_sid", None)
        item.pop("queue_no", None)
        if qsid:
            _renumber(items, qsid)
        return "stop"
    if qsid:
        item["queue_sid"] = qsid
        item["queue_no"] = 0
        _renumber(items, qsid)
        return "retry"
    item.pop("queue_sid", None)
    item.pop("queue_no", None)
    return "stop"


def unsure(items: dict) -> list[str]:
    """켤 때 부른다. `queue_wait` 가 남은 일의 tid 들을 돌려주고 표시를 지우되 `doing` 그대로 둔다."""
    out: list[str] = []
    for tid, item in items.items():
        if not isinstance(item, dict) or not item.get("queue_wait"):
            continue
        item.pop("queue_wait", None)
        item.pop("queue_sid", None)
        item.pop("queue_no", None)
        out.append(tid)
    return out
