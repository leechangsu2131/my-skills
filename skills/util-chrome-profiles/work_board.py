"""작업판 · 할 일 목록 (ISSUE-069).

- 상태 줄: 작업자(Claude)가 답 끝에 붙이는 한 줄
      [상태] 하는 일: … / 끝낸 것: … / 다음: … / 막힘: 없음
  을 매니저가 읽어 공유 설정 work_status {sid: {doing, done, next, blocked, at}} 에 둔다. 현황판 맨 위 작업판이
  작업자마다 이 한 줄을 보여 줘서, 대화를 하나씩 열어 보지 않아도 누가 무엇을 하는지 보인다.
- 할 일 목록 = 작업 목록(작업 기준 현황): 공유 설정 todo_items {id: {text, group, state, sid, made, assigned, finished,
  chats: [{sid, url, at}], await: {hwnd, before}}}. 맡긴 대화가 chats 에 쌓여서, 소진으로 다른 계정이 이어받아도
  같은 작업 줄에 '지나온 계정'으로 보인다. await = 새 대화로 맡긴 창 — 그 창 대화 주소가 바뀌면 그 대화를 묶는다.
  state = todo(아무도 안 맡음) · doing(맡김) · done(끝). 현황판에서 적고, 골라서 맡기고, 끝내면 ✔.
  맡긴 작업자의 상태 줄 '끝낸 것'에 그 일이 보이면 저절로 끝으로.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta

STATUS_HINT = ("답을 마칠 때마다 맨 끝에 이 한 줄을 붙여 주세요(현황판 작업판이 읽습니다):\n"
               "[상태] 하는 일: … / 끝낸 것: … / 다음: … / 막힘: 없음")
ASK_STATUS = ("지금까지 한 일을 아래 한 줄로만 알려 주세요(다른 말 없이). 앞으로 답을 마칠 때마다 맨 끝에 이 줄을 붙여 주세요.\n"
              "[상태] 하는 일: … / 끝낸 것: … / 다음: … / 막힘: 없음")
FIELDS = {"doing": ("하는 일", "하는일", "지금 하는 일", "작업"),
          "done": ("끝낸 것", "끝낸것", "끝낸 일", "끝", "완료"),
          "next": ("다음", "다음 할 일"),
          "blocked": ("막힘", "막힌 것")}
NONE_WORDS = {"", "없음", "없다", "-", "—", "x", "none", "n/a"}
TEXT_MAX = 300
DONE_KEEP_DAYS = 3        # 현황판에 끝난 일을 보여 주는 기간
DONE_DROP_DAYS = 14       # 끝난 일을 목록에서 지우는 기간
_LINE = re.compile(r"^[\s>*_`-]*\[상태\][\s*_`]*(.+)$", re.M)
_PART = re.compile(r"\s+[/|]\s+|\s*｜\s*")


def _clean(text: str) -> str:
    return " ".join(str(text or "").split()).strip("*_` ")


def parse_status(text: str) -> dict | None:
    """답 글에서 마지막 [상태] 줄을 읽는다. 없으면 None."""
    found = _LINE.findall(text or "")
    if not found:
        return None
    out = {}
    for part in _PART.split(found[-1]):
        name, sep, value = part.partition(":")
        if not sep:
            continue
        name = _clean(name)
        for field, names in FIELDS.items():
            if name in names:
                out[field] = _clean(value)[:120]
    if not out:
        return None
    for field in FIELDS:
        out.setdefault(field, "")
        if out[field].lower() in NONE_WORDS or out[field] in ("…", "..."):
            out[field] = ""
    return out


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def add_todo(items: dict, text: str, group: str = "", now: datetime | None = None) -> dict:
    text = " ".join(str(text or "").split())[:TEXT_MAX]
    item = {"text": text, "group": group, "state": "todo", "sid": "", "made": _iso(now or datetime.now()),
            "assigned": "", "finished": ""}
    items[uuid.uuid4().hex[:12]] = item
    return item


def set_state(items: dict, tid: str, state: str, sid: str = "", now: datetime | None = None) -> bool:
    """state: todo · doing · done · del. 바뀌었으면 True."""
    item = items.get(tid)
    if not isinstance(item, dict):
        return False
    if state == "del":
        del items[tid]
        return True
    now_s = _iso(now or datetime.now())
    if state == "todo":
        item.update(state="todo", sid="", assigned="", finished="")
    elif state == "doing":
        item.update(state="doing", sid=sid or item.get("sid", ""), assigned=now_s, finished="")
    elif state == "done":
        item.update(state="done", finished=now_s)
    else:
        return False
    return True


def link_chat(items: dict, tid: str, sid: str, url: str, now: datetime | None = None) -> bool:
    """작업에 대화를 묶는다(같은 주소는 한 번). 맡은 작업자도 그 계정으로."""
    item = items.get(tid)
    if not isinstance(item, dict) or not url:
        return False
    chats = item.setdefault("chats", [])
    item["sid"] = sid or item.get("sid", "")
    if any(isinstance(c, dict) and c.get("url") == url for c in chats):
        return False
    chats.append({"sid": sid, "url": url, "at": _iso(now or datetime.now())})
    del chats[:-20]
    return True


def task_of_url(items: dict, url: str) -> str:
    """그 대화가 묶인 작업 id(없으면 '') — 끝나지 않은 작업 먼저."""
    hits = [t for t, i in items.items() if isinstance(i, dict) and url
            and any(isinstance(c, dict) and c.get("url") == url for c in i.get("chats") or [])]
    hits.sort(key=lambda t: items[t].get("state") == "done")
    return hits[0] if hits else ""


def trail(item: dict) -> list[str]:
    """그 작업을 거쳐 간 계정(sid) 순서대로, 겹침 없이."""
    return list(dict.fromkeys(c.get("sid") for c in item.get("chats") or [] if isinstance(c, dict) and c.get("sid")))


def auto_done(items: dict, sid: str, status: dict, now: datetime | None = None) -> list[str]:
    """sid 작업자에게 맡긴 일 중 상태 줄 '끝낸 것'에 보이는 것을 끝으로. 끝낸 id 들."""
    done_text = _norm(status.get("done", ""))
    if not done_text:
        return []
    out = []
    for tid, item in items.items():
        if not isinstance(item, dict) or item.get("state") != "doing" or item.get("sid") != sid:
            continue
        key = _norm(item.get("text", ""))[:12]
        if key and key in done_text:
            set_state(items, tid, "done", now=now)
            out.append(tid)
    return out


def prune(items: dict, now: datetime | None = None) -> bool:
    """끝난 지 14일 지난 일은 지운다."""
    edge = _iso((now or datetime.now()) - timedelta(days=DONE_DROP_DAYS))
    old = [t for t, i in items.items() if isinstance(i, dict) and i.get("state") == "done" and str(i.get("finished")) < edge]
    for tid in old:
        del items[tid]
    return bool(old)


def todo_view(items: dict, names: dict | None = None, now: datetime | None = None) -> list[dict]:
    """현황판용: 안 맡음 → 맡김 → 끝(3일 안) 순, 같은 칸은 오래된 것 먼저. names = {sid: 작업자 이름}."""
    names = names or {}
    edge = _iso((now or datetime.now()) - timedelta(days=DONE_KEEP_DAYS))
    order = {"todo": 0, "doing": 1, "done": 2}
    rows = []
    for tid, item in items.items():
        if not isinstance(item, dict) or item.get("state") not in order:
            continue
        if item["state"] == "done" and str(item.get("finished")) < edge:
            continue
        chats = [c for c in item.get("chats") or [] if isinstance(c, dict)]
        rows.append({"id": tid, "text": item.get("text", ""), "group": item.get("group", ""), "state": item["state"],
                     "trail": [names.get(s, s.split(":")[-1].split("@")[0]) for s in trail(item)],
                     "url": chats[-1].get("url", "") if chats else "", "waiting": bool(item.get("await")),
                     "who": names.get(item.get("sid", ""), "") if item.get("sid") else "",
                     "sid": item.get("sid", ""),
                     "when": str(item.get("finished") or item.get("assigned") or item.get("made") or "")[5:16].replace("T", " ")})
    rows.sort(key=lambda r: (order[r["state"]], r["when"] if r["state"] != "done" else ""))
    return rows
