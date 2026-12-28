"""작업 번호 ↔ 대화 색인 (ISSUE-145): 작업 줄을 누르면 그 일을 한 대화로.

- 번호는 그룹마다 따로다(깃허브 T78 ≠ 옵시디언 T78) → 열쇠는 (그룹, 번호). 그룹을 모르는 대화는 쓰지 않는다.
- 세기: 매니저가 맡기며 적은 것(할 일의 대화·대화 기록의 tasks) > 대화 제목 > 내가 보낸 글 > Claude 답.
  글·답에서 본 번호는 chat_items(item_links.chat_items 규칙)에 남은 것만 쓴다.
- 매니저가 적지 않은 번호(제목·글·답)는 번호만 같을 수 있어 대화 제목을 작업표 글과 견준다. 낱말이 겹치는 그룹으로 잇고
  (계정이 옮겨도), 겹치는 곳이 없으면 지금 그룹에 sure=False — 누르기·표시에는 안 쓰고 오른쪽 클릭 메뉴에만.
- 대화 기록(chat_history)의 tasks = ["그룹:T78"] — 계정이 그룹을 옮겨도 그때 그룹이 남는다.
"""
from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache

TID_RE = re.compile(r"\b([A-Z]{1,2}\d+(?:-\d+)?)\b", re.I)
TASKS_MAX = 6    # 대화마다 남길 번호 수(최근)
BY_MANAGER, BY_TITLE, BY_MINE, BY_REPLY = 4, 3, 2, 1
_HOW_RANK = {"맡기기": BY_MANAGER, "제목": BY_TITLE, "목록 제목": BY_TITLE, "내 메시지": BY_MINE, "Claude 답": BY_REPLY}
# 뜻 없는 흔한 말 — 한글은 앞 2글자로 견주므로 그 꼴로
_COMMON = frozenset("작업 정리 확인 점검 처리 수정 고치 고친 고침 만들 만든 항목 검토 보고 추가 개선 관련 진행 완료 하기 하는 있는 없는 mr pr".split())


@lru_cache(maxsize=4096)
def words(text: str) -> frozenset:
    """견줄 낱말: 작업 번호·기호를 빼고 2글자 이상. 한글은 조사가 붙으니 앞 2글자, 영어·숫자는 소문자 통째로."""
    tokens = re.findall(r"[가-힣]+|[a-z0-9]+", TID_RE.sub(" ", str(text or "")).lower())
    keys = (t[:2] if "가" <= t[0] <= "힣" else t for t in tokens if len(t) >= 2)
    return frozenset(k for k in keys if k not in _COMMON)


def numbers_in(text: str) -> list[str]:
    """글의 작업 번호(대문자, 겹침 없이). MR47·PR12 는 합치기 번호라 뺀다."""
    return list(dict.fromkeys(n.upper() for n in TID_RE.findall(str(text or "")) if not re.match(r"(?:MR|PR)\d", n, re.I)))


def add_tasks(history: dict, sid: str, url: str, group: str, numbers: list[str], title: str = "",
              now: datetime | None = None) -> bool:
    """대화 기록에 '그룹:번호'를 더한다. 새로 생긴 것이 있을 때만 True(그때만 저장)."""
    if not (sid and url and group and numbers):
        return False
    old = (history.get(sid) or {}).get(url)
    have = list(old.get("tasks") or []) if isinstance(old, dict) else []
    new = [t for t in dict.fromkeys(f"{group}:{n.upper()}" for n in numbers) if t not in have]
    if not new:
        return False
    stamp = (now or datetime.now()).isoformat(timespec="minutes")
    record = old if isinstance(old, dict) else {"title": title[:100], "project": "", "first": stamp, "seen": stamp}
    history.setdefault(sid, {})[url] = {**record, "tasks": (have + new)[-TASKS_MAX:]}
    return True


def build(history: dict, todos: dict, work: dict, chat_items: dict, sid_group: dict, is_local,
          texts: dict | None = None) -> dict:
    """{(그룹, 번호): [{sid, url, title, seen, how, local, sure}]} — 확실한 것 먼저, 이 PC 계정, 센 것, 최근 것.
    texts = {(그룹, 번호): 작업표의 작업 글}."""
    texts = texts or {}
    chats: dict[str, dict] = {}                        # 주소 → {sid, title, seen}
    hits: dict[tuple[str, str], dict[str, int]] = {}   # (그룹, 번호) → {주소: 세기}
    tagged: set[tuple[str, str]] = set()               # 매니저가 적은 (주소, 번호)
    found: list[tuple[str, str, int, str]] = []        # 제목·글·답에서 본 (주소, 번호, 세기, 읽을 때 그룹)
    unsure: set[tuple[tuple[str, str], str]] = set()   # ((그룹, 번호), 주소) 번호만 같은 것

    def chat(url: str, sid: str = "", title: str = "", seen: str = "") -> dict:
        row = chats.setdefault(url, {"sid": "", "title": "", "seen": ""})
        row["sid"] = row["sid"] or sid
        row["title"] = row["title"] or str(title or "")
        row["seen"] = max(row["seen"], str(seen or "")[:16].replace("T", " "))
        return row

    def hit(group: str, number: str, url: str, rank: int) -> None:
        row = hits.setdefault((group, number), {})
        row[url] = max(rank, row.get(url, 0))

    def managed(group: str, number: str, url: str) -> None:
        hit(group, number, url, BY_MANAGER)
        tagged.add((url, number))

    for sid, account in (history or {}).items():
        for url, rec in (account or {}).items():
            if not isinstance(rec, dict):
                continue
            chat(url, sid, rec.get("title"), rec.get("seen"))
            for tag in rec.get("tasks") or ():
                group, _, number = str(tag).rpartition(":")
                if group and number:
                    managed(group, number.upper(), url)
    for sid, rec in (work or {}).items():
        if isinstance(rec, dict) and rec.get("url"):
            chat(rec["url"], sid, rec.get("title"), rec.get("active_at"))
    for item in (todos or {}).values():
        if not isinstance(item, dict):
            continue
        for c in item.get("chats") or ():
            if not (isinstance(c, dict) and c.get("url")):
                continue
            chat(c["url"], c.get("sid", ""), "", c.get("at"))
            group = item.get("group") or sid_group.get(c.get("sid"))
            if group:
                for number in numbers_in(item.get("text")):
                    managed(group, number, c["url"])
    for url, entry in (chat_items or {}).items():
        if not isinstance(entry, dict):
            continue
        row = chat(url, "", entry.get("title"), entry.get("at"))
        group, rank = entry.get("group"), _HOW_RANK.get(entry.get("how"))
        if rank and row["sid"]:
            for key in entry.get("keys") or ():
                for number in numbers_in(key):
                    if rank < BY_MANAGER:
                        found.append((url, number, rank, group or ""))
                    elif group:
                        managed(group, number, url)
    for url, row in chats.items():
        for number in numbers_in(row["title"]):
            found.append((url, number, BY_TITLE, ((chat_items or {}).get(url) or {}).get("group") or ""))

    boards: dict[str, list[str]] = {}                  # 번호 → 그 번호가 있는 작업표의 그룹들
    for group, number in sorted(texts):
        boards.setdefault(number, []).append(group)
    for url, number, rank, read_group in found:
        if (url, number) in tagged:                    # 매니저가 적은 것이 있으면 그것만 믿는다
            continue
        current = sid_group.get(chats[url]["sid"]) or read_group
        said = words(chats[url]["title"])
        same = {g: len(said & words(texts[(g, number)])) for g in boards.get(number, ())}
        group = max((g for g in same if same[g]), key=lambda g: (same[g], g == current), default="")
        if not group:
            if not current:
                continue
            group = current
            unsure.add(((group, number), url))
        hit(group, number, url, rank)

    index = {}
    for key, urls in hits.items():
        rows = [{**chats[url], "url": url, "how": rank, "local": bool(is_local(chats[url]["sid"])),
                 "sure": (key, url) not in unsure}
                for url, rank in urls.items() if chats[url]["sid"]]
        if rows:
            rows.sort(key=lambda r: (r["sure"], r["local"], r["how"], r["seen"]), reverse=True)
            index[key] = rows
    return index


def pick(rows: list[dict] | None, sid: str = "") -> dict | None:
    """확실한 것 중 담당 계정의 대화가 있으면 그것, 없으면 가장 센 것. 번호만 같은 것뿐이면 None."""
    rows = [r for r in rows or () if r["sure"]]
    if not rows:
        return None
    return next((r for r in rows if sid and r["sid"] == sid), rows[0])


def ordered(rows: list[dict] | None, sid: str = "") -> list[dict]:
    """메뉴 차례: 누르면 열릴 것 먼저, 번호만 같은 것은 뒤(build 가 그렇게 줄 세움)."""
    first = pick(rows, sid)
    return [first, *(r for r in rows if r is not first)] if first else list(rows or ())
