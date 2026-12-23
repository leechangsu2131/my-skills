"""답이 끝나면 다음 계정으로 잇기 규칙 (ISSUE-198 — 순수 코드).

Qt·win32·파일을 부르지 않는다.
저장은 `cfg["todo_items"]` 의 항목 하나: `state == "todo"` 이고
`after = {"sid","key","name","group","sig","url","run","at"}` 가 있으면 '잇기'.
`sig` 는 걸 때 끝나 있던 답의 표시(`mark` — 글이 아니라 짧은 해시), `url` 은 그때 대화, `run` 은 건 뒤 답하는 것을 본 대화.
`text`/`full` 은 뒷부분 지시(`163 검토해 줘`), `queue_sid` 는 없다.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime

import assign_line
import work_board

MAX_PER_ACCOUNT = 3
EXPIRE_SECONDS = 24 * 3600.0
FINISHED_WAIT_SECONDS = 20.0
REST_WAIT_SECONDS = 60.0
REPORT_MAX_LEN = 600
MR_TAIL_LEN = 1500
MAX_MRS = 3

_SPLIT_RE = re.compile(r"^(.+?)\s*끝나면(?:\s*,\s*|\s+)(.+)$", re.S)
_REF_RE = re.compile(r"(?<![A-Za-z0-9])(?:(MR)\s*!\s*(\d+)|(PR)\s*#\s*(\d+))(?![A-Za-z0-9])", re.I)
_HEAD_TAIL_RE = re.compile(r"\s*번?\s*[이가]?(?:\s*(?:일|작업))?\s*[이가]?(?:\s+다)?$")
_CLAUDE_WEB_PREFIX = "claude-web-"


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


def _to_datetime(now) -> datetime:
    if isinstance(now, datetime):
        return now
    return datetime.fromtimestamp(float(now))


def _is_chain(item) -> bool:
    if not isinstance(item, dict) or item.get("state") != "todo":
        return False
    after = item.get("after")
    return isinstance(after, dict) and bool(_clean(after.get("sid")))


def _matches_account(acc: dict, token: str) -> bool:
    if assign_line._acc_matches_token(acc, token):
        return True
    low = _clean(token).lower()
    if not low:
        return False
    tok_short = low[len(_CLAUDE_WEB_PREFIX):] if low.startswith(_CLAUDE_WEB_PREFIX) else low
    if not tok_short:
        return False
    for field in ("key", "name"):
        val = _clean(acc.get(field)).lower()
        if not val:
            continue
        val_short = val[len(_CLAUDE_WEB_PREFIX):] if val.startswith(_CLAUDE_WEB_PREFIX) else val
        if not val_short:
            continue
        if (low.startswith(_CLAUDE_WEB_PREFIX) and val == tok_short) or (
            val.startswith(_CLAUDE_WEB_PREFIX) and low == val_short
        ):
            return True
    return False


def _match_accounts(token: str, accounts: list[dict]) -> dict | None:
    cand = _clean(token)
    if not cand:
        return None
    tokens = [cand]
    bare = _HEAD_TAIL_RE.sub("", cand)   # "167이"·"167번이"·"167 다"
    if bare and bare != cand:
        tokens.append(bare)
    for tok in tokens:
        for acc in accounts:
            if isinstance(acc, dict) and _matches_account(acc, tok):
                return acc
    return None


def split(text: str, accounts: list[dict]) -> tuple[dict | None, str]:
    """맨 앞이 `<계정>[이|가] 끝나면[,] <글>` 이면 `(앞 계정 dict, 뒷글)`. 아니면 `(None, 원래 글)`."""
    raw = str(text or "")
    stripped = raw.strip()
    if not stripped:
        return None, raw
    m = _SPLIT_RE.match(stripped)
    if not m:
        return None, raw
    head = m.group(1).strip()
    rest = m.group(2).strip()
    if not rest:
        return None, raw
    acc = _match_accounts(head, accounts or [])
    if acc is None:
        return None, raw
    return acc, rest


def waiting(items: dict) -> list[tuple[str, dict]]:
    """대기 중인 잇기를 적은 순 `[(tid, item)]` 으로 돌려준다."""
    if not isinstance(items, dict):
        return []
    found = [
        (idx, tid, item)
        for idx, (tid, item) in enumerate(items.items())
        if _is_chain(item)
    ]
    found.sort(key=lambda row: (float((row[2].get("after") or {}).get("at") or 0.0), row[0]))
    return [(tid, item) for _idx, tid, item in found]


def add(items: dict, acc: dict, sid: str, sig: str, text: str, group: str, now) -> dict:
    """잇기 하나를 `todo_items` 에 넣는다. `{ok, tid, why}`."""
    sid_clean = _clean(sid)
    if not sid_clean:
        return {"ok": False, "tid": "", "why": "앞 계정이 비어 있음"}
    if not isinstance(acc, dict):
        return {"ok": False, "tid": "", "why": "앞 계정이 비어 있음"}
    raw = _clean(text)
    norm = _norm_text(raw)
    if not norm:
        return {"ok": False, "tid": "", "why": "글이 비어 있음"}
    existing = [
        (tid, item)
        for tid, item in waiting(items)
        if _clean((item.get("after") or {}).get("sid")) == sid_clean
    ]
    if any(_norm_text(_item_text(it)) == norm for _tid, it in existing):
        return {"ok": False, "tid": "", "why": "같은 앞 계정에 같은 잇기가 이미 있음"}
    if len(existing) >= MAX_PER_ACCOUNT:
        return {"ok": False, "tid": "", "why": f"앞 계정마다 {MAX_PER_ACCOUNT}개까지 잇기를 걸 수 있음"}
    key = _clean(acc.get("key"))
    name = _clean(acc.get("name")) or key
    grp = _clean(group) or _clean(acc.get("group"))
    now_dt = _to_datetime(now)
    now_ts = _ts(now)
    item = work_board.add_todo(items, raw, grp, now=now_dt)
    tid = next((k for k, v in items.items() if v is item), "")
    item["after"] = {
        "sid": sid_clean,
        "key": key,
        "name": name,
        "group": grp,
        "sig": _clean(sig),
        "at": now_ts,
    }
    return {"ok": True, "tid": tid, "why": ""}


def mark(text: str) -> str:
    """답 하나를 가리키는 짧은 표시. 글 자체는 공유 설정에 남기지 않는다."""
    tail = _norm_text(text)[-400:]
    return hashlib.sha1(tail.encode("utf-8")).hexdigest()[:16] if tail else ""


def is_new_turn(after: dict, url: str, sig: str) -> bool:
    """건 뒤에 새로 온 답인가. 예전에 끝난 다른 대화를 열어 본 것은 새 답이 아니다.

    - 건 뒤 그 대화에서 답하는 것을 봤으면 새 답
    - 못 봤어도 걸 때와 같은 대화인데 답이 달라졌으면 새 답(읽는 사이에 끝난 짧은 답)
    """
    if not url or not sig:
        return False
    if _clean(after.get("run")) == url:
        return True
    old = _clean(after.get("sig"))
    return bool(old) and _clean(after.get("url")) == url and sig != old


def remove(items: dict, tid: str) -> bool:
    """잇기 표시(`after`)만 떼고 '적어 둔 일'(`state == 'todo'`)로 남긴다."""
    if not isinstance(items, dict):
        return False
    item = items.get(tid)
    if not isinstance(item, dict) or "after" not in item:
        return False
    item.pop("after", None)
    return True


def expired(items: dict, now) -> list[str]:
    """24시간 넘은 잇기의 `after` 를 떼고 tid 목록을 돌려준다."""
    now_ts = _ts(now)
    dropped: list[str] = []
    for tid, item in waiting(items):
        at = (item.get("after") or {}).get("at")
        if isinstance(at, (int, float)) and not isinstance(at, bool) and (now_ts - float(at)) > EXPIRE_SECONDS:
            item.pop("after", None)
            dropped.append(tid)
    return dropped


class TurnWatch:
    """앞 계정의 다음 답이 끝났는지 본다.

    - `finished`: 같은 url·sig 로 20초 넘게 떨어져 두 번(실제 읽은 시각 `seen` 기준)
    - `rest`: 같은 url·sig 로 60초 넘게 떨어져 두 번
    - `text_ok` 가 False(예: 등록 때 `after["sig"]` 와 같은 sig) 또는 그 밖 상태면 셈을 초기화
    """

    def __init__(
        self,
        finished_wait: float = FINISHED_WAIT_SECONDS,
        rest_wait: float = REST_WAIT_SECONDS,
    ) -> None:
        self.finished_wait = float(finished_wait)
        self.rest_wait = float(rest_wait)
        self._seen: dict[str, tuple[str, str, str, float, float]] = {}

    def reset(self, tid: str | None = None) -> None:
        if tid is None:
            self._seen.clear()
        else:
            self._seen.pop(_clean(tid), None)

    def note(self, tid: str, url: str, sig: str, state: str, text_ok: bool, seen) -> bool:
        tid_clean = _clean(tid)
        url_clean = _clean(url)
        sig_clean = _clean(sig)
        if not tid_clean:
            return False
        if not url_clean or not sig_clean or not text_ok:
            self._seen.pop(tid_clean, None)
            return False
        if state not in ("finished", "rest"):
            self._seen.pop(tid_clean, None)
            return False
        if seen is None:
            self._seen.pop(tid_clean, None)
            return False
        seen_ts = _ts(seen)
        prev = self._seen.get(tid_clean)
        if (
            prev is None
            or prev[0] != url_clean
            or prev[1] != sig_clean
            or prev[2] != state
            or seen_ts < prev[4]
        ):
            self._seen[tid_clean] = (url_clean, sig_clean, state, seen_ts, seen_ts)
            return False
        if seen_ts == prev[4]:
            return False
        first_seen = prev[3]
        self._seen[tid_clean] = (url_clean, sig_clean, state, first_seen, seen_ts)
        wait = self.finished_wait if state == "finished" else self.rest_wait
        return (seen_ts - first_seen) > wait


def extract_refs(text: str, *, limit: int = MAX_MRS) -> list[str]:
    """답 끝 1500자에서 `MR !n`·`PR #n` 꼴을 최대 3개 뽑는다."""
    tail = str(text or "")[-MR_TAIL_LEN:]
    if not tail:
        return []
    found: list[str] = []
    for m in _REF_RE.finditer(tail):
        if m.group(1):
            found.append(f"MR !{m.group(2)}")
        elif m.group(3):
            found.append(f"PR #{m.group(4)}")
    seen: set[str] = set()
    picked: list[str] = []
    for ref in reversed(found):
        if ref in seen:
            continue
        seen.add(ref)
        picked.append(ref)
        if len(picked) >= max(0, int(limit)):
            break
    picked.reverse()
    return picked


def build_prev(title: str, reply_text: str, from_name: str, from_group: str = "") -> dict:
    """앞 일의 끝 보고 요약 dict 를 만든다."""
    raw = str(reply_text or "").strip()
    return {
        "name": _clean(from_name) or "앞 계정",
        "group": _clean(from_group),
        "title": " ".join(str(title or "").split()),
        "refs": extract_refs(raw),
        "report": raw[-REPORT_MAX_LEN:] if raw else "",
    }


def compose(text: str, prev: dict | None = None, *, to_group: str | None = None) -> str:
    """뒷글 다음에 앞 일 요약 한 줄(같은 그룹이면 끝 보고 600자 포함)을 붙인다."""
    body = str(text or "").strip()
    if not isinstance(prev, dict):
        return body
    name = _clean(prev.get("name")) or "앞 계정"
    title = " ".join(str(prev.get("title") or "").split())
    refs = [str(r).strip() for r in (prev.get("refs") or ()) if str(r).strip()][:MAX_MRS]
    if title:
        head = f"앞 일: {name} 이 「{title}」에서 끝냄"
    else:
        head = f"앞 일: {name} 이 끝냄"
    if refs:
        head = f"{head} · {' · '.join(refs)}"
    summary = f"({head})"

    report = str(prev.get("report") or "").strip()[-REPORT_MAX_LEN:]
    include_report = False
    if report:
        if "same_group" in prev:
            include_report = bool(prev.get("same_group"))
        elif to_group is not None:
            fg = _clean(prev.get("group"))
            tg = _clean(to_group)
            include_report = bool(fg and tg and fg == tg)
        elif prev.get("to_group") is not None:
            fg = _clean(prev.get("group"))
            tg = _clean(prev.get("to_group"))
            include_report = bool(fg and tg and fg == tg)
        # 어느 그룹으로 가는지 모르면 끝 보고는 넣지 않는다(비공개 그룹 내용이 새지 않게)

    if include_report:
        return f"{body}\n\n{summary}\n앞 일의 끝 보고:\n{report}"
    return f"{body}\n\n{summary}"
