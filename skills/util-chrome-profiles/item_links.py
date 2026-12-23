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
IDLE_HEADS = ("선생님", "보류", "제안", "대기")   # 작업표 상태 첫 낱말 — 작업자가 붙잡고 있지 않은 일(ISSUE-087)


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
        # '두 곳에서 맡음'은 실제로 붙잡은 일(진행·막힘·검토)의 작업자가 둘 이상일 때만 — 선생님 확인 대기·보류·제안·대기는
        # 아무도 일하지 않는 중이고, 같은 작업자가 이어서 한 일(T53→T58)은 겹침이 아님(ISSUE-087)
        held = {t.get("owner") or t["id"] for t in open_tasks if not str(t.get("status", "")).startswith(IDLE_HEADS)}
        if len(held) > 1 or len(places) > 1:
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


# ───── 맡기기 (ISSUE-048): ❗ 아무도 안 맡은 항목을 빈 창의 새 대화로 ─────
ASSIGN_NAME = "{항목} {별칭}"
CLOSING_RULE = ("되돌릴 수 있는 것은 묻지 말고 추천하는 쪽으로 하고 끝에 한 줄로 알려 주세요. "
                "삭제·배포·돈·학생에게 보이는 화면만 물어봐 주세요.")
ASSIGN_MESSAGE = ("이 대화는 `{항목}`{별칭괄호} 하나만 맡습니다. 시작 전에 저장소 작업표(TASKS.md 등)에서 `{항목}` 을 찾아 "
                  "이미 누가 맡았으면 시작하지 말고 알려 주세요.")


def compose_assign_message(text: str, status_hint: str = "") -> str:
    """한 줄로 맡길 보낼 글: 쓴 글 그대로 + CLOSING_RULE + STATUS_HINT (각 한 번만)."""
    body = str(text or "").strip()
    parts = [body] if body else []
    if CLOSING_RULE not in body:
        parts.append(CLOSING_RULE)
    hint = str(status_hint or "").strip()
    if hint and hint not in body:
        parts.append(hint)
    return "\n\n".join(parts)


def fill(template: str, item: dict) -> str:
    """틀의 {항목}·{별칭}(첫 별칭)·{별칭들}·{별칭괄호}(' (별칭)' 또는 빈칸)를 채운다. 다른 중괄호는 그대로."""
    aliases = item.get("aliases") or []
    first = aliases[0] if aliases else ""
    text = (template.replace("{별칭괄호}", f" ({first})" if first else "").replace("{별칭들}", ", ".join(aliases))
            .replace("{별칭}", first).replace("{항목}", item["key"]))
    return "\n".join(" ".join(line.split()) for line in text.strip().splitlines())


def assign_candidates(wins: list[dict]) -> list[dict]:
    """맡길 창 고르기. wins = [{hwnd, name, status, rec, items, paused}] → 고를 만한 순서로 [{…, why, order}].
    답하는 중·보낸 뒤 대기·일시 중지(⏸) 창은 뺀다. 이미 다른 항목을 맡은 창은 뒤로(이유에 그 항목)."""
    out = []
    for w in wins:
        status, items = w.get("status", ""), w.get("items") or []
        if w.get("paused") or status in ("답하는 중", "보낸 뒤 대기", "일시 중지"):
            continue
        if items:
            order, why = 2, "이미 " + ", ".join(items[:2]) + " 맡음"
        elif status in ("", "메시지 없음"):
            order, why = 0, "빈 창(대화 없음)"
        elif w.get("rec") == "new":
            order, why = 0, "일 하나 끝남"
        elif status == "내 답 필요":
            order, why = 3, "질문으로 끝남 — 답부터"
        else:
            order, why = 1, "끝나고 기다리는 중"
        out.append({**w, "why": why, "order": order})
    return sorted(out, key=lambda w: (w["order"], str(w.get("name", ""))))
