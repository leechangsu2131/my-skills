"""그룹이 지금 무엇을 하고 있나 — 작업 번호를 일 이름으로 바꾸고, 같은 일을 하는 계정들을 한 줄로 잇는다(ISSUE-232).

선생님: "mr42 이렇게 뜨는데 병합중이구나는 아는데 뭘하는건지는 모르겠네 … 그룹에서 뭘하고 있네 누가 누구와 연결되네가 안보여서".
매니저가 이미 읽은 카드·작업표만 쓴다(파일·바깥 명령 없음).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import task_board

TOPIC_MAX = 30
_TID = r"[A-Z]\d{1,4}(?:-\d+)?"
_REF_RE = re.compile(rf"(?:MR\s*!?\s*|!)(\d{{1,5}})|(?:PR\s*#?\s*|#)(\d{{1,5}})|(?<![A-Za-z0-9])({_TID})(?![A-Za-z0-9])", re.I)
_CODE_RE = re.compile(r"`([^`]*)`")
_STEP_RE = re.compile(r"^(?:[①-⑳]|\d+\s*단계|[(\[]?\d+[.)\]])\s*:?\s*")
_REVIEW_RE = re.compile(r"검토(?!\s*(?:댓글|의견|결과|보고))")
_REVIEW_FIX_RE = re.compile(r"검토\s*(?:댓글|의견)[^.\n]{0,30}(?:반영|고)")
_ASK_MERGE_RE = re.compile(r"합칠까요|합쳐도|합치기\s*(?:승인|대기)|병합할까요|머지할까요|「합쳐」")


def _skip_note(text: str) -> str:
    """맨 앞 '(선생님 요청 2026-12-23 「시작」)' 같은 괄호 설명을 뺀다(괄호 안 괄호까지)."""
    text = text.strip()
    while text.startswith("("):
        depth = 0
        for i, ch in enumerate(text):
            depth += (ch == "(") - (ch == ")")
            if depth == 0:
                break
        else:
            return text
        rest = text[i + 1:].strip()
        if not rest:
            return text
        text = rest
    return text


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split()).strip(" ·:,-")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ·,") + "…"


def topic(text: str, limit: int = TOPIC_MAX) -> str:
    """작업표 할 일 글 → 짧은 일 이름. '(선생님 요청 …) 내 그림 도장을 3D 공작소에 넣기: 제작 화면 …' → '내 그림 도장을 3D 공작소에 넣기'."""
    body = _skip_note(_CODE_RE.sub(r"\1", str(text or "")).replace("*", "").replace("\\", ""))
    body = _STEP_RE.sub("", body)
    head = re.split(r"[(\[]|:\s|\.\s|\s—\s|;\s", body, maxsplit=1)[0]
    return _cut(head if len(head.strip()) >= 4 else body, limit)


def refs_in(text: str) -> list[tuple[str, str]]:
    """글에 나온 번호 [('MR','142'), ('PR','295'), ('T','T184')] — 나온 차례, 중복 없이."""
    out: list[tuple[str, str]] = []
    for m in _REF_RE.finditer(str(text or "")):
        ref = ("MR", str(int(m[1]))) if m[1] else ("PR", str(int(m[2]))) if m[2] else ("T", m[3].upper())
        if ref not in out:
            out.append(ref)
    return out


def merge_index(board: dict | None) -> dict[tuple[str, str], str]:
    """MR·PR 번호 → 일 번호. 약한 것부터 채우고 센 것이 덮는다: 할 일 글에 나온 번호 < 상태 칸의 번호 < 'T176 !135' 처럼 짝지어
    적힌 것 < 합침 커밋 제목의 가지 이름(task/T184-… (MR !142)). 짝을 안 보면 남의 번호를 제 것으로 읽는다(!135 는 T176, T188 아님)."""
    tasks = (board or {}).get("tasks") or {}
    weak: dict[tuple[str, str], str] = {}
    strong: dict[tuple[str, str], str] = {}
    for field in ("text", "status"):
        for tid, task in tasks.items():
            value = str((task or {}).get(field) or "")
            for m in re.finditer(rf"({_TID})\s*(?:\(?MR\s*)?!(\d+)", value):
                if m[1] in tasks:
                    strong[("MR", str(int(m[2])))] = m[1]
            for ref in refs_in(value):
                if ref[0] != "T":
                    weak[ref] = tid
    for row in (board or {}).get("merges") or ():
        subject = str((row or {}).get("subject") or "")
        branch = re.search(rf"task/({_TID})(?![0-9])", subject)
        if branch and branch[1] in tasks and "into 'main'" in subject:
            strong.update({ref: branch[1] for ref in refs_in(subject.split("into 'main'")[-1]) if ref[0] != "T"})
    return {**weak, **strong}


def merged_refs(board: dict | None) -> set[tuple[str, str]]:
    """이미 main 에 들어간 MR·PR 번호 — 합침 커밋 제목과, 끝난 일의 상태 칸에 적힌 번호."""
    out: set[tuple[str, str]] = set()
    for row in (board or {}).get("merges") or ():
        subject = str((row or {}).get("subject") or "")
        out |= {("PR", str(int(n))) for n in re.findall(r"(?:pull request |PR\s*)#(\d+)", subject)}
        out |= {("MR", str(int(n))) for n in re.findall(r"MR\s*!(\d+)", subject)}
    for task in ((board or {}).get("tasks") or {}).values():
        status = str((task or {}).get("status") or "")
        if task_board.is_done(status):
            out |= {ref for ref in refs_in(re.split(r"앞 기록|이전:", status)[0]) if ref[0] != "T"}
    return out


def board_done(title: str, board: dict | None, merged: set | None = None) -> str:
    """대화 제목에 적힌 일이 작업표에서 모두 끝났으면 그 번호('T190'), 하나라도 남았거나 번호가 없으면 ''."""
    tasks, refs = (board or {}).get("tasks") or {}, refs_in(title)
    merged = merged_refs(board) if merged is None else merged
    for kind, no in refs:
        if not (task_board.is_done(str((tasks.get(no) or {}).get("status") or "")) if kind == "T" else (kind, no) in merged):
            return ""
    return "·".join({"MR": "!", "PR": "#", "T": ""}[k] + n for k, n in refs)


def find_task(refs: list[tuple[str, str]], board: dict | None, index: dict | None = None) -> str:
    """번호들 가운데 작업표에서 뜻을 아는 첫 일 번호. 없으면 ''."""
    tasks = (board or {}).get("tasks") or {}
    index = merge_index(board) if index is None else index
    for kind, no in refs:
        tid = no if kind == "T" and no in tasks else index.get((kind, no), "")
        if tid:
            return tid
    return ""


def plain_title(title: str) -> str:
    """대화 제목에서 번호·꼬리표를 뺀 일 이름. 'T184 곱셈 수모형 조작판 수정' → '곱셈 수모형 조작판 수정'. 번호뿐이면 ''."""
    text = _REF_RE.sub(" ", str(title or ""))
    text = re.sub(r"[(\[]\s*[)\]]|✅|(?:^|\s)[·:|]+(?=\s|$)", " ", text)
    text = re.sub(r"^\W*\d{1,3}\s+(?=검토)", "", " ".join(text.split()))
    text = " ".join(text.split()).strip(" ·:-")
    return text if len(re.findall(r"[가-힣A-Za-z]", re.sub(r"검토|요청|잡기|또는|합치기", "", text))) >= 2 else ""


def job_of(card: dict, board: dict | None, index: dict | None = None) -> tuple[str, str]:
    """카드가 하는 일 (일 번호 또는 '', 일 이름). 작업표에서 잡은 일 → 원래 대화 제목의 번호 → 답에 나온 번호 → 제목 글."""
    tasks = (board or {}).get("tasks") or {}
    title = str(card.get("chat_title") or (card.get("closed") or {}).get("title") or (card.get("left_chat") or {}).get("title")
                or (card.get("recent") or {}).get("title") or "")
    first = str(card.get("first_title") or "")
    now = str(card.get("task_now") or "")
    tid = now if now in tasks else find_task(refs_in(title), board, index) or find_task(refs_in(first), board, index)
    if tid:
        return tid, str(tasks[tid].get("name") or topic(tasks[tid].get("text", "")) or tid)
    return "", _cut(plain_title(first or title) or plain_title(title) or first or title, TOPIC_MAX)


def numbers(card: dict, tid: str = "", name: str = "") -> list[str]:
    """일 이름 뒤에 작게 붙일 번호 ['!142', 'T184'] — 합치기 번호 먼저. 이름에 이미 나온 번호는 뺀다."""
    refs = refs_in(str(card.get("chat_title") or (card.get("closed") or {}).get("title") or ""))
    refs = refs if any(k != "T" for k, _n in refs) else refs + refs_in(str(card.get("first_title") or ""))
    out = [{"MR": "!", "PR": "#"}[k] + n for k, n in refs if k != "T"]
    out += [tid] if tid else [] if out else [n for k, n in refs if k == "T"]   # 작업표에 없는 T 번호는 답에 스친 것일 수 있다
    return [n for i, n in enumerate(out) if n not in out[:i] and not re.search(rf"{re.escape(n)}(?!\d)", name)]


def is_review(title: str, mine: str) -> bool:
    """남의 일을 검토하는 대화인가 — 내가 시킨 말이나 제목으로. '검토 댓글을 반영해 줘'는 고치는 일."""
    head = " ".join(str(mine or "").split())[:160]
    if _REVIEW_FIX_RE.search(head):
        return False
    return bool(_REVIEW_RE.search(head) or (len(head) < 12 and _REVIEW_RE.search(str(title or ""))))


def next_people(reply: str, me: str, names: set[str]) -> list[str]:
    """답 끝에 적힌 다음 차례 계정 — '전달→182', '코드 확인은 182가', '해주실 일 claude-web-1427 “…”'."""
    tail = str(reply or "")[-700:]
    out: list[str] = []
    for m in re.finditer(r"(?:전달\s*→\s*|claude-web-)(\d{3,4})|(?<!\d)(\d{3,4})\s*(?:에게|가\s|이\s|님|의?\s*재?검토)", tail):
        name = m[1] or m[2]
        if name in names and name != me and name not in out:
            out.append(name)
    return out[:2]


def settled_question(ask: str, board: dict | None, merged: set | None = None) -> str:
    """'!146 을 합칠까요?' 라고 물었는데 이미 합쳐졌으면 까닭 한 줄, 아니면 ''."""
    refs = [r for r in refs_in(ask) if r[0] != "T"]
    if not refs or not _ASK_MERGE_RE.search(str(ask or "")):
        return ""
    merged = merged_refs(board) if merged is None else merged
    if not all(r in merged for r in refs):
        return ""
    return "물었던 " + "·".join(("!" if k == "MR" else "#") + n for k, n in refs) + " 은 이미 합쳐짐"


# ───── 그룹이 지금 하는 일 줄 ─────
LINE_MAX = 7
STATES = {"run": ("✍", "하는 중"), "ask": ("❓", "선생님 답 기다림"), "next": ("🔗", "다음 사람 차례"),
          "check": ("👀", "선생님이 확인할 것"), "hold": ("🔨", "맡은 일(지금은 쉼)"), "stopped": ("⏸", "사용량이 돌아오면 이어서"),
          "unread": ("❔", "아직 못 읽음")}
_ORDER = list(STATES)


OLD_DAYS = 3
_SAID_RE = re.compile(r"(?:(\d{1,2})월\s*(\d{1,2})일)?\s*(?:오전|오후)?\s*(?:\d{1,2}:\d{2})?\s*(?:\S{0,4}\s*한도의\s*\d+%를\s*사용했습니다\.?)?\s*$")


def old_day(text: str, today: date | None = None) -> str:
    """답 끝에 붙은 날짜가 사흘 넘게 지났으면 '12/1', 아니면 ''. 오늘 답은 시각만 붙는다."""
    m = _SAID_RE.search(str(text or "")[-80:])
    if not m or not m[1]:
        return ""
    today = today or datetime.now().date()
    try:
        said = date(today.year, int(m[1]), int(m[2]))
        said = said.replace(year=today.year - 1) if said > today else said
    except ValueError:
        return ""
    return f"{said.month}/{said.day}" if (today - said).days > OLD_DAYS else ""


_AT_RE = re.compile(r"(?:(\d{1,2})월\s*(\d{1,2})일\s*)?(오전|오후)\s*(\d{1,2}):(\d{2})\s*(?:\S{0,4}\s*한도의\s*\d+%를\s*사용했습니다\.?)?\s*$")


def said_at(text: str, now: datetime | None = None) -> datetime | None:
    """메시지 글 끝의 시각('오전 4:03' = 오늘, '12월 24일 오후 5:30'). 화면은 '3시간 전' 칸을 비워 두고 여기에만 적는다."""
    m = _AT_RE.search(str(text or "")[-80:])
    if not m:
        return None
    now = now or datetime.now()
    try:
        at = now.replace(hour=int(m[4]) % 12 + (12 if m[3] == "오후" else 0), minute=int(m[5]), second=0, microsecond=0)
        if m[1]:
            at = at.replace(month=int(m[1]), day=int(m[2]))
            return at.replace(year=at.year - 1) if at > now + timedelta(minutes=2) else at
    except ValueError:
        return None
    return at - timedelta(days=1) if at > now + timedelta(minutes=2) else at   # 자정을 막 넘긴 화면


def old_stamp(stamp: str | None, now: datetime | None = None) -> str:
    """기록된 활동 시각('2026-12-20T18:36:38+09:00')이 사흘 넘게 지났으면 '12/20', 아니면 ''."""
    try:
        at = datetime.fromisoformat(str(stamp or "")).replace(tzinfo=None)
    except ValueError:
        return ""
    return f"{at.month}/{at.day}" if ((now or datetime.now()).date() - at.date()).days > OLD_DAYS else ""


def seen_text(stamp: str | None, today: date | None = None) -> str:
    """마지막으로 본 때 — 오늘이면 '04:51', 아니면 '12/24 19:10'."""
    try:
        at = datetime.fromisoformat(str(stamp or ""))
    except ValueError:
        return ""
    return f"{at:%H:%M}" if at.date() == (today or datetime.now().date()) else f"{at.month}/{at.day} {at:%H:%M}"


def _name(card: dict) -> str:
    raw = str(card.get("worker") or card.get("name") or "").split(" (")[0].strip()
    if raw.startswith("Edge"):
        raw = raw.split("·")[-1].strip()
    return re.sub(r"^claude-web-", "", raw, flags=re.I)


def _state(card: dict, info: dict, following: list[str]) -> str:
    """카드가 그룹 줄에 오를 까닭. '' = 쉬는 계정(끝 줄에 이름만)."""
    kind = card.get("kind")
    if kind == "run":
        return "run"
    if kind == "unread" and not card.get("old"):   # 가려져 못 읽는 창 — 마지막으로 본 상태로 말하고, 그것도 없으면 모른다고 한다
        last = info.get("last") or ""
        return {"내 답 필요": "ask", "일시 중지": "stopped", "끝남": "hold" if card.get("task_now") else ""}.get(last, "unread")
    if kind == "stopped":
        closed = card.get("closed") or {}
        return "stopped" if card.get("task_now") or "끊긴 답" in str(card.get("kind_note") or "") or closed.get("state") in ("interrupted", "asking") else ""
    if card.get("old") or card.get("fresh"):
        return ""
    if kind == "ask":
        return "ask"
    if kind == "done" and not info.get("ready"):
        if following:
            return "next"
        if info.get("todo") and not card.get("settled"):
            return "check"
    return "hold" if card.get("task_now") else ""


def lines(cards: list[dict], infos: dict[str, dict], names: set[str]) -> list[dict]:
    """그룹 제목과 계정 줄 사이에 보일 줄들 [{icon, state, text, tip, key, hwnd}].
    infos[key] = {reply, mine, at(시각), todo, ready}. 같은 일(작업표 번호·같은 합치기 요청·똑같이 시킨 말)은 한 줄로 묶는다."""
    rows: list[dict] = []
    for order, card in enumerate(cards):
        info = infos.get(card.get("key")) or {}
        job = card.get("job") or {}
        me = _name(card)
        title = str(card.get("first_title") or card.get("chat_title") or "")
        mine = " ".join(str(info.get("mine") or "").split())
        following = next_people(info.get("reply", ""), me, names)
        marks = {r for r in refs_in(f"{card.get('chat_title') or ''} {card.get('first_title') or ''}") if r[0] != "T"}
        rows.append({"card": card, "me": me, "id": job.get("id") or "", "name": job.get("name") or "", "next": following, "nos": job.get("nos") or [],
                     "state": _state(card, info, following), "review": is_review(title, mine), "refs": marks,
                     "same": mine[:200] if len(mine) >= 80 else "", "at": str(info.get("at") or ""), "todo": info.get("todo") or "",
                     "order": order})
    groups: list[list[dict]] = []
    for row in sorted(rows, key=lambda r: r["review"]):   # 고치는 사람 먼저, 검토하는 사람은 그 일에 붙인다
        home = next((g for g in groups if any(
            (row["id"] and row["id"] == x["id"]) or (row["same"] and row["same"] == x["same"])
            or (row["review"] != x["review"] and row["refs"] & x["refs"]) for x in g)), None)
        home.append(row) if home is not None else groups.append([row])
    out: list[dict] = []
    shown: set[str] = set()
    for members in groups:
        lead_name = members[0]["name"]
        for m in members[1:]:   # '77 검토' 만으로는 무엇을 검토하는지 모른다 — 이어진 일 이름으로(계정 줄도 이것을 씀)
            if m["review"] and not m["id"] and not members[0]["review"] and lead_name:
                m["card"]["job"] = {**(m["card"].get("job") or {}), "name": f"검토: {lead_name}"}
        live = [m for m in members if m["state"] not in ("", "unread")]
        if not live or not members[0]["name"]:
            continue
        lead = max(live, key=lambda m: m["at"])   # 가장 늦게 말한 사람의 말이 지금 상태
        # 늦게 말한 사람이 넘긴 데가 없으면 앞사람의 옛 '넘김'은 지난 말 — 그것을 고르면 다음 차례가 비어 죽었다(ISSUE-252)
        state = lead["state"] if lead["state"] == "next" else min((m["state"] for m in live if m["state"] != "next"), key=_ORDER.index)
        makers = [m["me"] for m in members if not m["review"]]
        reviewers = [m["me"] for m in members if m["review"]]
        after = [n for n in lead["next"] if n != lead["me"]] if state == "next" else []
        if after:
            verb = " 검토" if set(after) & set(reviewers) or "검토" in lead["name"] or re.search(
                rf"{re.escape(after[0])}[^.\n]{{0,30}}(?:검토|확인)|(?:검토|확인)[^.\n]{{0,12}}{re.escape(after[0])}", lead_reply(infos, lead)) else ""
            who = f"{lead['me']} → {'·'.join(after)}{verb} 차례"
        elif state == "next":   # 넘긴 데가 자기 자신
            who = f"{lead['me']} 차례"
        elif reviewers:
            who = "·".join(makers) + (" ← " if makers else "") + "·".join(reviewers)
            who += "" if not makers and "검토" in members[0]["name"] else " 검토"
        else:
            who = "·".join(makers)
        icon, label = STATES[state]
        tid, name = next((m["id"] for m in members if m["id"]), ""), members[0]["name"]
        nos = sorted(dict.fromkeys(n for m in members for n in m["nos"]), key=lambda n: n[0] not in "!#")   # 합치기 번호 먼저
        nos = " ".join(nos[:3])   # 이름만으로는 어느 것인지 못 찾는다 — 번호도 같이(선생님 12-25)
        hour = f" · {lead['card'].get('hour')}" if state == "stopped" and lead["card"].get("hour") else ""
        tip = [f"{icon} {label}{hour}", " · ".join(x for x in (tid, name) if x)]
        since = "" if lead["card"].get("kind") != "unread" else seen_text((infos.get(lead["card"].get("key")) or {}).get("at"))
        if since:
            tip.append(f"{since} 에 본 것 — 지금은 창이 가려져 아직 못 읽음")
        tip += [f"{m['me']}: {_cut(m['todo'], 120)}" for m in live if m["todo"]]
        target = next((r["card"] for r in rows if after and r["me"] == after[0]), None) or lead["card"]
        out.append({"icon": icon, "state": state, "who": who, "name": name, "nos": nos, "text": f"{who} · {name}" + (f" ({nos})" if nos else "")
                    + (f" · {since} 기준" if since else ""), "since": since,
                    "passed": [m["card"].get("key") for m in live if state == "next" and m["state"] == "ask" and m["at"] < lead["at"]], "tip": "\n".join(tip),
                    "key": target.get("key") or "", "hwnd": int(target.get("hwnd") or 0), "order": min(m["order"] for m in members)})
        shown |= {m["me"] for m in members}
    out.sort(key=lambda r: (_ORDER.index(r["state"]), r["order"]))
    more = len(out) - LINE_MAX
    if more > 0:
        rest = out[LINE_MAX:]
        out = out[:LINE_MAX] + [{"icon": "…", "state": "more", "who": "", "name": "", "text": f"외 {more}가지",
                                 "tip": "\n".join(f"{r['icon']} {r['text']}" for r in rest), "key": "", "hwnd": 0}]
    idle = [r for r in rows if r["me"] not in shown and r["card"].get("open")]
    unknown = [r["me"] for r in idle if r["state"] == "unread"]   # 모르는 것을 '쉼'이라고 하지 않는다(12-25 05:03 다시 켠 직후 32개가 다 쉼)
    idle = [r for r in idle if r["state"] != "unread"]
    resting = [r["me"] for r in idle if not r["card"].get("old")]
    if unknown:
        out.append({"icon": "❔", "state": "unread", "who": "", "name": "", "text": "아직 못 읽음 " + "·".join(unknown),
                    "tip": "창이 가려져 답을 아직 못 읽었습니다 — 쉬는지 일하는지 모름", "key": "", "hwnd": 0})
    old = [f"{r['me']}({r['card']['old']})" for r in idle if r["card"].get("old")]
    if resting:
        out.append({"icon": "💤", "state": "rest", "who": "", "name": "", "text": "쉼 " + "·".join(resting),
                    "tip": "하던 일이 끝나 새 일을 줄 수 있는 계정\n" + "\n".join(
                        f"{r['me']}: {r['name'] or '(하던 일 모름)'}" for r in idle if not r["card"].get("old")), "key": "", "hwnd": 0})
    if old:
        out.append({"icon": "🕰", "state": "old", "who": "", "name": "", "text": "오래된 대화 " + "·".join(old),
                    "tip": "사흘 넘게 말이 없던 대화 — 할 일에는 안 올립니다", "key": "", "hwnd": 0})
    return out


def lead_reply(infos: dict[str, dict], row: dict) -> str:
    return str((infos.get(row["card"].get("key")) or {}).get("reply") or "")[-700:]
