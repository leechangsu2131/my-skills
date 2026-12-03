"""맡김표 (ISSUE-046 2단계): 항목(아무 글자) ↔ 대화 ↔ 저장소 기록을 잇는 일반 기능.

수행평가 시험 id 는 한 가지 쓰임일 뿐이다 — 항목에는 T 번호, 기능 이름, 단원 이름 등 무엇이든 넣는다.
- 항목 줄: `키` 또는 `키 = 별칭1, 별칭2` (예: `math-3-2-5-perf = 수학 무게, 무게`).
- 대화가 맡은 항목(요약 없이 글자 찾기만): ① 대화 제목에 나온 항목 ② 없으면 내가 보낸 메시지 중 가장 최근에 항목이 나온 것
  ③ 없으면 Claude 답에서 가장 많이 나온 항목 하나(동점이면 모름). Claude 가 '다음은 ○○' 처럼 지나가며 말한 다른 항목은 맡은 것으로 안 침.
- 맡김표 줄: 그 항목의 대화들(📝 매니저가 본 것)과 저장소 일(📋 task_board), 그리고 표시
  ❗ 아무도 안 맡음 / ⚠ 두 곳(다른 창 대화 둘 또는 안 끝난 일 둘) / 📝 대화엔 있는데 작업표엔 없음 / ✅ 작업표에서 완료.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

ACTIVE_HOURS = 48   # 이보다 오래 조용한 대화는 '두 곳' 판단에서 뺀다(지난 대화가 남아 있어도 겹침으로 안 봄)


def parse_items(lines: list[str]) -> list[dict]:
    """['키 = 별칭, 별칭', …] → [{key, aliases}]. 빈 줄·같은 키는 건너뜀."""
    out, seen = [], set()
    for line in lines:
        key, _, rest = str(line).partition("=")
        key = key.strip().strip("`")
        if not key or key in seen:
            continue
        seen.add(key)
        aliases = [a.strip().strip("`") for a in re.split(r"[,，]", rest) if a.strip()]
        out.append({"key": key, "aliases": aliases})
    return out


def _pattern(word: str) -> re.Pattern:
    # 영문·숫자로 된 이름은 앞뒤가 다른 영문·숫자·하이픈이면 다른 이름(T5 ≠ T58, …-perf ≠ …-perf-old)
    left = r"(?<![\w-])" if re.match(r"[\w-]", word[0], re.ASCII) else ""
    right = r"(?![\w-])" if re.match(r"[\w-]", word[-1], re.ASCII) else ""
    return re.compile(left + re.escape(word) + right, re.IGNORECASE)


def mentions(text: str, item: dict) -> int:
    return sum(len(_pattern(w).findall(text or "")) for w in [item["key"], *item["aliases"]] if w)


def chat_items(title: str, messages: list[dict], items: list[dict]) -> tuple[list[str], str]:
    """대화 하나가 맡은 항목 키들과 근거('제목'·'내 메시지'·'Claude 답'). 모르면 ([], '')."""
    if not items:
        return [], ""
    hit = [i["key"] for i in items if mentions(title, i)]
    if hit:
        return hit, "제목"
    for m in reversed(messages or []):
        if m.get("who") == "나":
            hit = [i["key"] for i in items if mentions(str(m.get("text") or ""), i)]
            if hit:
                return hit, "내 메시지"
    said = " ".join(str(m.get("text") or "") for m in messages or [] if m.get("who") != "나")
    counts = sorted(((mentions(said, i), i["key"]) for i in items), reverse=True)
    if counts and counts[0][0] > 0 and (len(counts) == 1 or counts[0][0] > counts[1][0]):
        return [counts[0][1]], "Claude 답"
    return [], ""


def remember(store: dict, url: str, entry: dict, now: datetime | None = None, keep_days: int = 30, limit: int = 300) -> bool:
    """대화 주소별 기록을 갱신. 바뀐 게 있으면 True(그때만 저장). 오래된 것·넘치는 것은 지움."""
    now = now or datetime.now()
    old = store.get(url) or {}
    same = all(old.get(k) == entry.get(k) for k in ("keys", "status", "title", "name", "group"))
    if same and old.get("at"):
        return False
    store[url] = {**entry, "at": now.strftime("%Y-%m-%d %H:%M")}
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%d %H:%M")
    for u in [u for u, e in store.items() if str(e.get("at", "")) < cutoff]:
        store.pop(u, None)
    if len(store) > limit:
        for u, _ in sorted(store.items(), key=lambda kv: kv[1].get("at", ""))[:len(store) - limit]:
            store.pop(u, None)
    return True


def rows(items: list[dict], chats: dict, group: str, board_rows: list[dict] | None, now: datetime | None = None) -> list[dict]:
    """맡김표 줄들. chats = remember 로 모은 {주소: 기록}, board_rows = task_board.checklist 결과(저장소 없으면 None)."""
    now = now or datetime.now()
    active_after = (now - timedelta(hours=ACTIVE_HOURS)).strftime("%Y-%m-%d %H:%M")
    by_key = {r["key"]: r for r in board_rows or []}
    out = []
    for it in items:
        key = it["key"]
        convs = sorted(({"url": u, **e} for u, e in chats.items() if e.get("group") == group and key in (e.get("keys") or [])),
                       key=lambda e: e.get("at", ""), reverse=True)
        tasks = (by_key.get(key) or {}).get("tasks", [])
        open_tasks = [t for t in tasks if not t["done"]]
        places = {e.get("name") for e in convs if e.get("at", "") >= active_after}
        if len(open_tasks) > 1 or len(places) > 1:
            flag = "dup"
        elif not convs and not tasks:
            flag = "none"
        elif tasks and not open_tasks:
            flag = "done"
        elif board_rows is not None and convs and not tasks:
            flag = "no_task"
        else:
            flag = ""
        out.append({"key": key, "aliases": it["aliases"], "chats": convs[:3], "tasks": tasks, "flag": flag})
    return out
