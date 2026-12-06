"""크롬 프로필 매니저의 실제 상태를 읽는다(읽기만). ISSUE-003
출진(ISSUE-004)만 매니저 현황판의 [맡기기]를 부른다 — 매니저 창에 확인 창이 뜨고 사람이 고르고 누른다.

재료: 매니저가 1분마다 남기는 상태 기록 `my-skills-data/util-chrome-profiles/state/날짜.jsonl`
(util-chrome-profiles/state_log.py — 바뀐 창만 적고 10분마다 전부). 마지막 '전부' 기록부터 앞으로 다시 맞춰 지금 상태를 만든다.
매니저 현황판이 켜져 있으면(dashboard.json) 매니저가 만든 '내가 할 일' 목록도 함께 받는다(GET 만).

창 key(`Profile 28`, `edge:Profile 1`)는 chrome_link 의 sid(`acct:이메일`)로 바꿔, 군영 자리의 크롬 프로필과 맞춘다.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import chrome_link
from skill_env import data_dir

FRESH_SEC = 900          # 마지막 기록이 15분보다 오래되면 꺼진 것으로 본다(바뀐 게 없으면 안 적고 '전부' 기록은 10분마다라 10분 넘게 비기도 함)
FIELDS = ("name", "group", "open", "status", "kind", "kind_note", "chat_title", "pause", "blocked", "rec")


def _state_dir() -> Path:
    return data_dir("util-chrome-profiles", create=False) / "state"


BLIP_SEC = 180


def _secs(a: str, b: str) -> float:
    try:
        return (datetime.strptime(b, "%Y-%m-%d %H:%M:%S") - datetime.strptime(a, "%Y-%m-%d %H:%M:%S")).total_seconds()
    except ValueError:
        return 1e9


def replay(root: Path, now: datetime | None = None, hist: dict | None = None) -> tuple[dict, str, dict]:
    """(창 key → 줄, 마지막 기록 시각, 맨 위 덧붙임) — 오늘(없으면 어제) 파일의 마지막 전부 기록부터 맞춘다.
    hist 를 주면 창마다 {since: 지금 상태가 시작된 시각, titles: [{title, first, last}]}(어제·오늘)도 채운다."""
    now = now or datetime.now()
    recs: list[dict] = []
    for day in (now.date() - timedelta(days=1), now.date()):
        f = root / f"{day:%Y-%m-%d}.jsonl"
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and isinstance(r.get("w"), dict):
                recs.append(r)
    if hist is not None:
        for r in recs:
            t = str(r.get("t", ""))
            for k, v in r["w"].items():
                if not isinstance(v, dict):
                    continue
                h = hist.setdefault(k, {"kind": None, "since": t, "titles": [], "prev": None})
                kind = v.get("kind")
                if kind != h["kind"]:
                    p = h["prev"]
                    # 매니저를 다시 켜면 1분쯤 빈 상태(unread 등)를 거쳐 원래 상태로 돌아온다 → 3분 안에 원래대로면 시작 시각을 되살림
                    if p and p[0] == kind and _secs(p[2], t) <= BLIP_SEC:
                        h["prev"], h["kind"], h["since"] = None, kind, p[1]
                    else:
                        h["prev"] = (h["kind"], h["since"], t)
                        h["kind"], h["since"] = kind, t
                title = str(v.get("chat_title") or "").strip()
                if title:
                    ts = h["titles"]
                    if ts and ts[-1]["title"] == title:
                        ts[-1]["last"] = t
                    else:
                        ts.append({"title": title[:100], "first": t, "last": t})
    start = max((i for i, r in enumerate(recs) if r.get("full")), default=None)
    if start is None:
        return {}, "", {}
    win: dict[str, dict] = {}
    for r in recs[start:]:
        if r.get("full"):
            win = {}
        for k, v in r["w"].items():
            if isinstance(v, dict):
                win[k] = v
        for k in r.get("gone") or []:
            win.pop(k, None)
    last = recs[-1]
    return win, str(last.get("t", "")), {k: last.get(k) for k in ("idle",) if k in last}


def _sid_map() -> dict[str, str]:
    """창 key(브라우저 접두어 + 프로필 폴더) → chrome_link sid."""
    out = {}
    for sid, p in chrome_link.profiles().items():
        out[("edge:" if p["browser"] == "Edge" else "") + p["folder"]] = sid
    return out


INFO_PATH = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "my-skills" / "util-chrome-profiles" / "dashboard.json"


def _dashboard(method: str, path: str, body: dict | None = None) -> dict | None:
    """매니저 현황판(매니저에서 '현황판 열기'를 누르면 켜짐)에 묻기. 꺼져 있거나 거절하면 None."""
    import http.client
    try:
        d = json.loads(INFO_PATH.read_text(encoding="utf-8"))
        conn = http.client.HTTPConnection("127.0.0.1", int(d["port"]), timeout=3)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        sep = "&" if "?" in path else "?"
        conn.request(method, f"{path}{sep}t={d['token']}", body=data, headers={"Content-Type": "application/json"} if data else {})
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return json.loads(raw or b"{}") if resp.status == 200 else None
    except Exception:
        return None


def last_chat(sid: str) -> dict:
    """그 프로필 창에서 매니저가 읽어 둔 최근 대화(현황판이 켜져 있을 때만). 마지막 몇 개만, 길면 자름."""
    st = _dashboard("GET", "/api/state")
    if st is None:
        return {"ok": False, "msg": "매니저 현황판이 꺼져 있어 마지막 답을 읽을 수 없습니다(매니저에서 [현황판 열기])"}
    key = next((k for k, s in _sid_map().items() if s == sid), sid)
    card = next((c for g in st.get("groups", []) for c in g.get("cards", []) if c.get("key") == key and c.get("hwnd")), None)
    if not card:
        return {"ok": False, "msg": "그 창이 열려 있지 않습니다"}
    chat = _dashboard("GET", f"/api/chat?hwnd={int(card['hwnd'])}")
    msgs = (chat or {}).get("messages") or []
    out = [{"who": str(m.get("who", ""))[:10], "text": str(m.get("text") or "")[-1200:], "when": str(m.get("when", ""))[:20]} for m in msgs[-4:]]
    return {"ok": True, "title": card.get("chat_title") or "", "status": card.get("status") or "", "messages": out,
            "msg": "" if out else "아직 읽어 둔 대화가 없습니다(매니저가 20초마다 읽습니다)"}


def _norm_chat(u: str) -> str:
    return str(u or "").split("?")[0].split("#")[0].rstrip("/")


def focus_or_goto(sid: str, url: str) -> tuple[bool, str]:
    """'Claude 열기'를 새 탭 대신 그 계정의 열린 창으로(교사 요청 2026-12-06). 매니저 현황판 동작을 그대로 쓴다.
    - 그 창이 이미 그 대화 → 앞으로만(focus)
    - 다른 대화이고 답하는 중이 아님 → 앞으로 + 그 대화로(goto, 매니저가 키보드·마우스를 잠깐 안 쓸 때 옮김)
    - 주소가 대화가 아님(claude.ai 첫 화면) → 앞으로만
    (False, 까닭) 이면 부르는 쪽이 예전처럼 새 탭으로 연다(현황판 꺼짐·열린 창 없음·답하는 중)."""
    st = _dashboard("GET", "/api/state")
    if st is None:
        return False, "현황판 꺼짐"
    key = next((k for k, s in _sid_map().items() if s == sid), sid)
    card = next((c for g in st.get("groups", []) for c in g.get("cards", []) if c.get("key") == key and c.get("hwnd")), None)
    if not card:
        return False, "그 계정의 열린 창 없음"
    target, now = _norm_chat(url), _norm_chat(card.get("chat_url") or "")
    is_chat = "/chat/" in target
    if is_chat and target != now and card.get("status") == "답하는 중":
        return False, "그 창이 답하는 중이라 건드리지 않음"
    base = {"key": key, "hwnd": int(card["hwnd"])}
    if _dashboard("POST", "/api/action", {"action": "focus", **base}) is None:
        return False, "현황판이 거절"
    if not is_chat or target == now:
        return True, f"{card.get('name', '')} 창을 앞으로 가져왔습니다"
    if _dashboard("POST", "/api/action", {"action": "goto", "url": target, **base}) is None:
        return True, f"{card.get('name', '')} 창을 앞으로 가져왔습니다(대화 옮기기는 거절됨)"
    return True, f"{card.get('name', '')} 창을 앞으로 — 키보드·마우스를 잠깐 놓으면 그 대화로 옮깁니다"


def checklists() -> dict[str, list[dict]]:
    """그룹별 맡김표 항목(매니저 공유 설정 group_checklists, 한 줄 '키 = 별칭, 별칭' — item_links.parse_items 와 같은 규칙)."""
    out = {}
    for group, lines in (chrome_link.manager_config().get("group_checklists") or {}).items():
        items, seen = [], set()
        for line in lines if isinstance(lines, list) else []:
            key, _, rest = str(line).partition("=")
            key = key.strip().strip("`")
            if not key or key in seen:
                continue
            seen.add(key)
            items.append({"key": key[:100], "aliases": [a.strip().strip("`")[:60] for a in rest.replace("，", ",").split(",") if a.strip()]})
        if items:
            out[str(group)] = items
    return out


def assign(group: str, item: str) -> tuple[bool, str]:
    """맡김표 [맡기기]와 같음 — 매니저 창에 확인 창이 뜨고, 맡길 창·첫 메시지는 사람이 고르고 누른다."""
    if item not in {i["key"] for i in checklists().get(group, [])}:
        return False, "맡김표에 없는 항목입니다"
    r = _dashboard("POST", "/api/action", {"action": "assign", "group": group, "item": item})
    if r is None:
        return False, "매니저 현황판이 꺼져 있습니다. 매니저에서 '현황판 열기'를 한 번 누른 뒤 다시 하십시오"
    return bool(r.get("ok")), "매니저 창에 맡기기 확인 창을 띄웠습니다" if r.get("ok") else "매니저가 거절했습니다"


def _todo_id(text: str, key: str, assign: dict | None = None) -> str:
    """문장이 아니라 '표시 + 창 key(또는 그룹|항목)'로 같은 일을 알아본다.
    현황판 목록과 기록으로 만든 목록은 문장이 달라도 id 가 같아야 한다(출처가 바뀔 때 상소가 한꺼번에 처리되지 않게)."""
    mark = text[:1]
    if assign:
        tail = f"{assign.get('group', '')}|{assign.get('item', '')}"
    elif key:
        tail = key
    else:  # ⚠·📝 줄: '⚠ 그룹: 항목 — …'
        group, _, rest = text[1:].strip().partition(":")
        tail = f"{group.strip()}|{rest.split(' — ')[0].strip()}"
    return hashlib.sha1(f"{mark}|{tail}".encode("utf-8")).hexdigest()[:12]


def _chat_items() -> dict[str, dict]:
    """매니저가 대화 ↔ 맡김표 항목을 이어 둔 것(이 PC chat_items.json, ISSUE-046·049). {대화 주소: {keys, title, name, status, at, group}}"""
    p = data_dir("util-chrome-profiles", create=False) / "chat_items.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return {u: v for u, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _repo_label(v: str) -> str:
    v = str(v or "")
    if v.startswith("http"):
        return "구글 문서" if "docs.google" in v else "웹 문서"
    return v.replace("\\", "/").rstrip("/").split("/")[-1]


def corps(st: dict | None, names: dict[str, str] | None = None) -> list[dict]:
    """군단 = 매니저 그룹. 부대 = 그 그룹의 크롬 계정. 부대마다 쓰는 프로젝트 이름(별칭)·맡은 번호(현황판)·최근 출진(대화).
    저장소 작업자 이름은 'claude-web-<짧은 이름>' 규칙(docs/WORKER_GUIDE) — 천하 지도의 성 브랜치와 잇는 데 쓴다."""
    cfg, pr = chrome_link.manager_config(), chrome_link.profiles()
    hist, repos, links = cfg.get("chat_history") or {}, cfg.get("group_repos") or {}, _chat_items()
    cards = {c.get("key"): c for g in (st or {}).get("groups", []) for c in g.get("cards", [])} if isinstance(st, dict) else {}
    out = []
    for g in cfg.get("groups", []):
        if not isinstance(g, dict):
            continue
        members = []
        affairs: dict[str, dict] = {}   # 내정 과제(ISSUE-024③) = Claude 프로젝트, 진척 = 그 프로젝트 대화 수(그룹 전체)
        for sid in g.get("profiles", []):
            p = pr.get(sid)
            if not p:
                continue
            key = ("edge:" if p["browser"] == "Edge" else "") + p["folder"]
            chats = sorted(((u, r) for u, r in (hist.get(sid) or {}).items() if isinstance(r, dict) and str(u).startswith("https://claude.ai/")),
                           key=lambda kv: str(kv[1].get("seen", "")), reverse=True)
            projects: dict[str, int] = {}
            for u, r in chats:
                if r.get("project"):
                    projects[r["project"]] = projects.get(r["project"], 0) + 1
                pname = str(r.get("project") or "").strip()[:40]   # 계정마다 띄어쓰기가 달라('깃랩 투자'·'깃랩투자') 빈칸을 빼고 묶음
                a = affairs.setdefault("".join(pname.split()), {"name": pname, "chats": 0, "last": "", "recent": []})
                a["chats"] += 1
                seen = str(r.get("seen", "")).replace("T", " ")
                a["last"] = max(a["last"], seen)
                a["recent"].append({"title": str(r.get("title", ""))[:80], "url": u, "sid": sid, "seen": seen})
            card = cards.get(key) or {}
            name = (names or {}).get(sid) or p["name"]   # 매니저가 쓰는 이름(상태 기록) 우선 — 예: 이메일 숫자 '080' 대신 '소연'
            members.append({"sid": sid, "name": name, "worker": "claude-web-" + name if p["browser"] == "Chrome" else "",
                            "alias": str((cfg.get("worker_names") or {}).get(sid) or "")[:30],   # 매니저 '작업자 이름'(지침 첫 줄) — 저장소 작업자와 잇기
                            "projects": sorted(projects, key=lambda k: -projects[k])[:3],
                            "tasks": [str(t)[:80] for t in card.get("tasks") or []][:4],
                            "chats": [{"title": str(r.get("title", ""))[:80], "url": u, "project": str(r.get("project", ""))[:40],
                                       "seen": str(r.get("seen", "")).replace("T", " "), "status": str(r.get("status", ""))[:20],
                                       "items": [str(k)[:60] for k in (links.get(u) or {}).get("keys") or []]} for u, r in chats[:6]]})
        for a in affairs.values():
            a["recent"] = sorted(a["recent"], key=lambda x: x["seen"], reverse=True)[:4]
        out.append({"name": str(g.get("name", "")), "repo": _repo_label(repos.get(g.get("name"), "")), "members": members,
                    "affairs": sorted(affairs.values(), key=lambda a: (-a["chats"], a["name"]))[:8]})
    return out


KIND_OF_MARK = {"❓": "ask", "🚧": "blocked", "⏸": "pause", "▶": "resume", "❗": "none", "⚠": "dup", "📝": "no_task"}


def build() -> dict:
    root = _state_dir()
    hist: dict = {}
    win, at, top = replay(root, hist=hist)
    try:
        fresh = bool(at) and (datetime.now() - datetime.strptime(at, "%Y-%m-%d %H:%M:%S")).total_seconds() <= FRESH_SEC
    except ValueError:
        fresh = False
    st = _dashboard("GET", "/api/state")  # 현황판이 대답하면 매니저는 켜져 있다
    fresh = fresh or (st is not None and bool(win))
    smap = _sid_map()
    key_to_sid = {k: smap.get(k, k) for k in win}
    cfg_hist = chrome_link.manager_config().get("chat_history") or {}
    windows = {}
    for k, v in win.items():
        row = {f: v.get(f) for f in FIELDS if v.get(f) not in (None, "")}
        row["key"] = k
        h = hist.get(k) or {}
        row["since"] = h.get("since", "")            # 지금 상태(답하는 중·내 답 필요·끝남…)가 시작된 시각
        # 이전에 맡긴 일: 기록의 대화 제목(어제·오늘, 최근 순) + 매니저 계정 작업 기록(대화 주소가 있어 바로 열 수 있음)
        seen = {}
        for t in reversed(h.get("titles") or []):
            if t["title"] not in seen:
                seen[t["title"]] = {"title": t["title"], "first": t["first"], "last": t["last"], "url": ""}
        for url, c in sorted(((cfg_hist.get(key_to_sid[k]) or {}).items()), key=lambda kv: str((kv[1] or {}).get("seen", "")), reverse=True):
            if not isinstance(c, dict) or not str(url).startswith("https://claude.ai/"):
                continue
            ti = str(c.get("title") or "").strip()[:100]
            if ti in seen:
                seen[ti]["url"] = seen[ti]["url"] or url
            elif ti:
                seen[ti] = {"title": ti, "first": str(c.get("first", "")).replace("T", " "), "last": str(c.get("seen", "")).replace("T", " "), "url": url}
        row["work"] = sorted(seen.values(), key=lambda x: x["last"], reverse=True)[:8]
        windows[key_to_sid[k]] = row
    # 현황판이 켜져 있으면 창 상태는 현황판 것(몇 초 단위)으로 덮는다 — 상태 기록은 1분마다라 출진·귀환 연출이 늦다
    if isinstance(st, dict):
        nows = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for g in st.get("groups", []):
            for c in g.get("cards", []):
                sid = key_to_sid.get(c.get("key")) or smap.get(c.get("key"))
                row = windows.get(sid) if sid else None
                if not row:
                    continue
                if c.get("kind") and c.get("kind") != row.get("kind"):
                    row["since"] = nows   # 기록보다 새 상태 — 시작 시각은 지금으로(기록이 따라오면 기록 값)
                for f in ("kind", "status", "kind_note", "chat_title", "blocked", "pause"):
                    if c.get(f) not in (None, ""):
                        row[f] = c[f]
                    elif f in ("blocked", "pause"):
                        row.pop(f, None)
                row["open"] = bool(c.get("open"))
    # 내가 할 일: 매니저 현황판이 켜져 있으면 그것, 아니면 기록으로 같은 규칙(❓ 답 필요 · 🚧 일지 막힘)
    todo = []
    live = st.get("todo") if isinstance(st, dict) and isinstance(st.get("todo"), list) else None
    # 맡김표: 항목마다 누가 맡았나(현황판이 켜져 있을 때만 앎)
    lists = checklists()
    flags: dict[str, dict] = {}
    for g in (st or {}).get("groups", []) if isinstance(st, dict) else []:
        for r in g.get("checklist") or []:
            who = [c.get("name", "") for c in r.get("chats") or []] + [f"{t.get('id', '')} {t.get('who', '')}".strip() for t in r.get("tasks") or [] if not t.get("done")]
            flags.setdefault(str(g.get("name", "")), {})[str(r.get("key", ""))] = {"flag": r.get("flag") or "", "who": [w for w in who if w][:4]}
    links = _chat_items()
    for g, items in lists.items():
        for it in items:
            it.update(flags.get(g, {}).get(it["key"], {}))
            # 이 항목을 맡은 대화(매니저가 이어 둔 것) — 출진 기록
            it["chats"] = sorted(({"url": u, "title": str(v.get("title", ""))[:80], "name": str(v.get("name", "")), "status": str(v.get("status", "")),
                                   "at": str(v.get("at", ""))} for u, v in links.items() if it["key"] in (v.get("keys") or []) and v.get("group") == g),
                                 key=lambda x: x["at"], reverse=True)[:4]
    if live is not None:
        name_sid = {r.get("name"): s for s, r in windows.items() if r.get("name")}
        for t in live:
            text = str(t.get("text", ""))[:200]
            key = str(t.get("key") or "")
            sid = key_to_sid.get(key) or smap.get(key) or ""
            if not sid:  # key 가 없는 줄은 '이름:' 으로 창을 찾는다
                who = text[2:].split(":")[0].strip()
                sid = name_sid.get(who, "")
            a = t.get("assign")  # ❗ 아무도 안 맡음 줄: 군영에서 바로 출진
            a = {"group": str(a.get("group", ""))[:60], "item": str(a.get("item", ""))[:100]} if isinstance(a, dict) else None
            todo.append({"id": _todo_id(text, key, a), "text": text, "sid": sid, "kind": KIND_OF_MARK.get(text[:1], "etc"), "assign": a})
    else:
        for sid, r in windows.items():
            who = r.get("name", "")
            if r.get("kind") == "ask":
                text = f"❓ {who}: {r.get('kind_note') or '질문으로 끝남'} — 답이 필요해요"
            elif r.get("blocked"):
                text = f"🚧 {who}: 일지 막힘 — {str(r['blocked'])[:80]}"
            else:
                continue
            todo.append({"id": _todo_id(text, r["key"]), "text": text, "sid": sid, "kind": KIND_OF_MARK[text[:1]]})
    return {"ok": bool(win), "fresh": fresh, "at": at, "source": "현황판" if live is not None else "상태 기록",
            "windows": windows, "todo": todo, "checklists": lists, "dashboard": st is not None, "corps": corps(st, {s: w.get("name", "") for s, w in windows.items()}), **top}


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    d = build()
    print(f"매니저 기록 {d['at']} ({'최신' if d['fresh'] else '오래됨'}, {d['source']}) 창 {len(d['windows'])}개")
    for t in d["todo"]:
        print("  할 일:", t["text"])
