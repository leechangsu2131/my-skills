"""계정별 대화 작업 기록 · 자동감시 (ISSUE-067).

- 작업 기록(공유 설정 chat_history): {sid: {대화 주소: {title, project, first, seen, status}}}.
  매니저가 창을 읽을 때 본 대화(지금 대화 + 프로젝트 대화 목록 위쪽)를 쌓는다. 어떤 계정이 무슨 대화를
  언제부터 언제까지 했는지 남기려고. 같은 대화는 30분에 한 번만 '본 시각'을 고쳐 저장 횟수를 줄인다.
- 북마크: 기존 '계정별 대화 목록'(account_chat_lists)의 '⭐ 북마크' 목록 — 매니저 관리 창에서도 보인다.
- 자동감시(공유 설정 watches): {sid: {url, title, since, fired, last}} — 계정마다 대화 하나.
  그 계정이 일시 중지·소진되었다가 풀리면 2분 뒤 그 대화로 가서 '계속'·'다시 시도'(작업 중 멈췄으면 '계속' 말).
  끌 때까지 풀릴 때마다 한다. fired = 마지막으로 이어서 한 '풀린 시각'(같은 풀림에 두 번 안 하게).
"""
from __future__ import annotations

from datetime import datetime, timedelta

HISTORY_MAX = 80          # 계정마다 남길 대화 수(최근 본 순)
SEEN_REFRESH_MIN = 30     # 같은 대화의 '본 시각'을 고치는 간격
WATCH_DELAY_MIN = 2       # 풀린 뒤 이만큼 기다렸다가 이어서(서버 시계 차이)
BOOKMARK_LIST = "⭐ 북마크"
MENU_CHATS = 25           # 메뉴 한 칸에 보일 대화 수


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def note_chats(history: dict, sid: str, chats: list[dict], project: str = "", now: datetime | None = None) -> bool:
    """chats = [{url, title, status?}] 를 그 계정 기록에 더한다. 바뀌었으면 True."""
    now_s = _iso(now or datetime.now())
    refresh = _iso((now or datetime.now()) - timedelta(minutes=SEEN_REFRESH_MIN))
    account = history.setdefault(sid, {})
    changed = False
    for chat in chats:
        url = chat.get("url")
        if not url:
            continue
        old = account.get(url) if isinstance(account.get(url), dict) else None
        rec = dict(old or {})
        if chat.get("title"):
            rec["title"] = str(chat["title"])[:100]
        rec.setdefault("title", "")
        if project:
            rec["project"] = project
        rec.setdefault("project", "")
        if chat.get("status"):
            rec["status"] = chat["status"]
        if chat.get("ready") is not None:   # 끝나서 새 일을 줘도 되는 대화인가(ISSUE-229)
            rec["ready"] = bool(chat["ready"])
        rec.setdefault("first", now_s)
        if not old or str(old.get("seen") or "") < refresh:
            rec["seen"] = now_s
        if rec != old:
            account[url] = rec
            changed = True
    if len(account) > HISTORY_MAX:
        keep = sorted(account, key=lambda u: str(account[u].get("seen") or ""), reverse=True)[:HISTORY_MAX]
        for url in [u for u in account if u not in keep]:
            del account[url]
        changed = True
    return changed


def _compact(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def work_project(account: dict | None, last_url: str | None, group_project: str,
                 known_projects: list[str] | None = None) -> str:
    """새 대화로 맡길 때 갈 프로젝트 이름(ISSUE-095). 그룹 프로젝트 이름(예: '메모')이 그 계정에 없으면
    그 계정이 실제로 일하던 프로젝트(마지막 대화 → 최근 본 대화 순)로. 아무것도 모르면 그룹 이름 그대로."""
    want = _compact(group_project)
    if want and any(want in _compact(n) for n in known_projects or []):
        return group_project
    account = account if isinstance(account, dict) else {}
    skip = {"", "열린 프로젝트", "직접 입력"}
    rec = account.get(last_url or "") if last_url else None
    if isinstance(rec, dict) and str(rec.get("project") or "") not in skip:
        return str(rec["project"])
    recent = sorted((r for r in account.values() if isinstance(r, dict) and str(r.get("project") or "") not in skip),
                    key=lambda r: str(r.get("seen") or ""), reverse=True)
    return str(recent[0]["project"]) if recent else group_project


def bookmarks(chat_lists: list | None) -> list[dict]:
    """account_chat_lists 의 '⭐ 북마크' 목록 항목들 [{title, url}]."""
    for entry in chat_lists or []:
        if isinstance(entry, dict) and entry.get("name") == BOOKMARK_LIST:
            return [i for i in entry.get("items") or [] if isinstance(i, dict) and i.get("url")]
    return []


def toggle_bookmark(chat_lists: list, url: str, title: str, project: str = "") -> bool:
    """북마크에 넣거나 뺀다. 넣었으면 True."""
    entry = next((e for e in chat_lists if isinstance(e, dict) and e.get("name") == BOOKMARK_LIST), None)
    if entry is None:
        import uuid
        entry = {"id": uuid.uuid4().hex, "name": BOOKMARK_LIST, "items": []}
        chat_lists.insert(0, entry)
    items = entry.setdefault("items", [])
    for i, item in enumerate(items):
        if isinstance(item, dict) and item.get("url") == url:
            del items[i]
            return False
    items.append({"title": title, "url": url, "project": project})
    return True


def menu_tree(account_history: dict | None, project_names: list[str], marks: list[dict],
              watched_url: str = "") -> dict:
    """현황판 우클릭 메뉴용: {bookmarks, projects: [{name, chats}], other, history}. 대화는 최근 본 순."""
    account_history = account_history if isinstance(account_history, dict) else {}
    marked = {m["url"] for m in marks}

    def item(url: str, rec: dict) -> dict:
        return {"url": url, "title": rec.get("title") or "(제목 없음)", "seen": str(rec.get("seen") or "")[5:16].replace("T", " "),
                "status": rec.get("status", ""), "project": rec.get("project", ""),
                "watched": url == watched_url, "marked": url in marked}

    chats = sorted(((u, r) for u, r in account_history.items() if isinstance(r, dict)),
                   key=lambda t: str(t[1].get("seen") or ""), reverse=True)
    names = list(dict.fromkeys(list(project_names) + [r.get("project") for _u, r in chats if r.get("project")]))
    projects = [{"name": n, "chats": [item(u, r) for u, r in chats if r.get("project") == n][:MENU_CHATS]} for n in names]
    other = [item(u, r) for u, r in chats if not r.get("project")][:MENU_CHATS]
    marks_out = [item(m["url"], {**(account_history.get(m["url"]) or {}), "title": m.get("title") or
                                 (account_history.get(m["url"]) or {}).get("title")}) for m in marks]
    return {"bookmarks": marks_out, "projects": projects, "other": other,
            "history": [item(u, r) for u, r in chats][:MENU_CHATS]}


def _norm(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def search_chats(history: dict | None, query: str, chat_lists: dict | None = None) -> list[dict]:
    """모든 계정에서 대화 찾기(ISSUE-074): 작업 기록(chat_history) + 계정별 대화 목록(account_chat_lists)의
    대화 제목·프로젝트에 query 의 낱말이 모두 든 것. 띄어쓰기는 달라도 찾는다('학기말성적' = '학기말 성적').
    [{sid, url, title, project, seen, status, list}] — 최근 본 순, 같은 계정·같은 대화는 한 줄. query 가 비면 전부."""
    rows: dict[tuple[str, str], dict] = {}
    for sid, account in (history if isinstance(history, dict) else {}).items():
        for url, rec in (account if isinstance(account, dict) else {}).items():
            if isinstance(rec, dict) and url:
                rows[(sid, url)] = {"sid": sid, "url": url, "title": str(rec.get("title") or ""),
                                    "project": str(rec.get("project") or ""), "seen": str(rec.get("seen") or ""),
                                    "status": str(rec.get("status") or ""), "list": ""}
    for sid, entries in (chat_lists if isinstance(chat_lists, dict) else {}).items():
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            for item in entry.get("items") or []:
                if not isinstance(item, dict) or not (item.get("url") or item.get("title")):
                    continue
                url = str(item.get("url") or "")
                row = rows.get((sid, url)) if url else None
                if row is None:
                    row = {"sid": sid, "url": url, "title": str(item.get("title") or ""),
                           "project": str(item.get("project") or ""), "seen": "", "status": "", "list": ""}
                    rows[(sid, url or f"title:{_norm(item.get('title'))}")] = row
                row["title"] = row["title"] or str(item.get("title") or "")
                row["project"] = row["project"] or str(item.get("project") or "")
                row["list"] = row["list"] or str(entry.get("name") or "")
    terms = _norm(query).split()

    def hit(row: dict) -> bool:
        hay = _norm(f"{row['title']} {row['project']} {row['list']}")
        tight = hay.replace(" ", "")
        return all(t in hay or t in tight for t in terms)

    return sorted((r for r in rows.values() if hit(r)), key=lambda r: r["seen"], reverse=True)


def watch_due(lift: datetime | None, fired: str, now: datetime) -> bool:
    """풀린 시각 lift 에서 2분 지났고, 그 풀림에 아직 안 했으면 True."""
    return bool(lift) and now >= lift + timedelta(minutes=WATCH_DELAY_MIN) and _iso(lift) != fired


def watch_wait_note(lift_future: datetime | None) -> str:
    if lift_future:
        return f"⏸ {lift_future:%H:%M} 풀림 → {lift_future + timedelta(minutes=WATCH_DELAY_MIN):%H:%M} 이어서 예정"
    return "감시 중 — 멈추면 풀린 뒤 이어서"
