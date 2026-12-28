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

import html
import re
import uuid
from datetime import datetime, timedelta

import task_board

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
TEACHER_HEADS = ("선생님", "교사 결정", "결정 대기", "선생님 결정", "보고됨")   # 보고됨: 투자 작업판 — 작업자 끝, 선생님 확인·완료 표시만
PROPOSAL_HEADS = ("제안",)
HOLD_HEADS = ("보류",)
DONE_DAYS = 3
DONE_MAX = 10
MERGED_CHECK_WORDS = ("합침", "합쳐", "병합", "main 직접", "배포")
_MERGED_FUTURE_RE = re.compile(r"합쳐\s*(?:야|주|달)|(?:병합|배포)\s*(?:전|예정|필요|요청)")
_TEACHER_STATUS_RE = re.compile(r"^(?:선생님|결정\s*대기|교사\s*결정|교사가\b[^\n]*?검토|보고됨)")
_LINE = re.compile(r"^[\s>*_`-]*\[상태\][\s*_`]*(.+)$", re.M)
_PART = re.compile(r"\s+[/|]\s+|\s*｜\s*")
_NON_WORD_RE = re.compile(r"[\W_]+")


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
    return _NON_WORD_RE.sub("", str(text or "")).lower()


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def add_todo(items: dict, text: str, group: str = "", now: datetime | None = None) -> dict:
    full = str(text or "").strip()
    text = " ".join(full.split())[:TEXT_MAX]
    item = {"text": text, "group": group, "state": "todo", "sid": "", "made": _iso(now or datetime.now()),
            "assigned": "", "finished": ""}
    if full != text:
        item["full"] = full   # 화면은 짧은 text, 맡길 때는 이 원문 — 긴 지시가 잘려 사라지지 않게(ISSUE-185)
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
    item.pop("after", None)   # 손으로 맡기거나 되돌린 일은 더는 '잇기'가 아님(ISSUE-198)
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


TAB_LEGEND: dict[str, tuple[str, str, str, str]] = {
    "ask": ("❓", "답변 필요", "#e6a23c", "작업자가 선생님께 물음"),
    "review": ("🔍", "검토", "#d08770", "다른 작업자의 검토 차례"),
    "merge": ("🔀", "합치기", "#d08770", "검토 끝, 합칠 차례"),
    "commands": ("⌨", "코드 실행 요청", "#b48ead", "선생님 PC 에서 칠 명령"),
    "stopped": ("⏸", "소진", "#89939e", "토큰 소진·잠깐 멈춤"),
    "run": ("✍", "답하는 중", "#5e9de6", "작업자가 답을 쓰는 중"),
    "unassigned": ("❗", "안 잡음", "#e06c75", "웹 작업자가 맡을 수 있는데 아무도 안 잡음"),
    "locked": ("🔒", "잠김", "#76808b", "앞선 일 먼저"),
    "unread": ("…", "상태 읽는 중", "#89939e", "가려져 창 내용을 아직 못 읽음"),
    "other": ("📋", "진행", "#89939e", "작업표에 적힌 진행 상태"),
    "pc_only": ("💻", "교사 PC 전용", "#7aa2f7", "클로드 웹은 못 맡음 — 교사 PC 의 Codex·Antigravity·Claude Code 가 함"),
    "teacher_check": ("🧪", "합침·실제 확인만", "#63b883", "코드는 합침 — 실제 화면·기기 확인만 남음"),
    "teacher_decide": ("👀", "선생님 결정·처리", "#e6a23c", "선생님이 고르거나 처리할 일"),
    "proposal": ("💡", "제안", "#b48ead", "아직 하기로 정하지 않은 제안"),
    "hold": ("⏸", "보류", "#89939e", "지금은 하지 않고 멈춰 둔 일"),
    "done": ("✅", "끝남", "#63b883", "최근 끝난 일"),
    "idle": ("💤", "일 없는 계정", "#76808b", "지금 맡은 일이 없는 계정"),
}
_TAB_KIND = {k: v[:3] for k, v in TAB_LEGEND.items()}
_TAB_RANK = {
    "ask": 0, "review": 0, "merge": 0, "commands": 0, "stopped": 0,
    "run": 1,
    "unassigned": 2,
    "locked": 3,
    "other": 4, "idle": 4, "unread": 4, "done": 4,
}
_TASK_NO_RE = re.compile(r"\b(T\d+(?:-\d+)?)\b", re.I)
_ID_TOKEN_RE = re.compile(r"^([A-Z]{1,2})(\d+)(?:-(\d+))?$")
_KNOWN_ID_TOKEN_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{1,2}\d+(?:-\d+)?)(?![0-9]|-\d)", re.I)
_STRIP_SEP_RE = re.compile(r"^\s*[·:\-]?\s*")
_EDGE_PREFIX_RE = re.compile(r"^edge[\s·:|\-(]*", re.I)
_ISO_DT_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T\s](\d{2}:\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:?\d{2})?)?")
_MD_HM_RE = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})(?:\s+(\d{2}:\d{2}))?(?!\d)")
_MERGE_WORDS = ("PR 올림", "합칠 준비", "합칠 것", "검토 통과", "병합")
_MERGE_REQ_RE = re.compile(r"pr_queue\.py\s+--merge|합쳐\s*주|합치면\s*돼|병합")
_REVIEW_WORDS = ("검토", "MR", "PR")
_TEACHER_REVIEW_RE = re.compile(r"(?:교사|선생님)(?:가|는|이|의|님|께서)?\s*(?:\S+\s+){0,2}?검토")
_PR_MR_TOKEN_RE = re.compile(
    r"(?<![A-Z0-9])(?:(PR)\s*[#]?\s*(\d+)|(MR)\s*[!#]?\s*(\d+)|(#)(\d+)|(!)(\d+))(?!\d)", re.I
)
_LOCAL_SLOT_RE = re.compile(r"^P\d+$", re.I)


def legend_line_html(kind_key: str) -> str:
    """아이콘 뜻 한 줄(색 포함 HTML)."""
    entry = TAB_LEGEND.get(kind_key)
    if not entry:
        return ""
    icon, label, color, desc = entry
    return f'<span style="color:{color}">{html.escape(icon)} {html.escape(label)} — {html.escape(desc)}</span>'


def legend_tooltip_html(kind_keys: list[str] | tuple[str, ...]) -> str:
    """여러 아이콘 뜻을 순서·중복 정리해 HTML 풍선으로 만든다."""
    lines: list[str] = []
    seen: set[str] = set()
    for k in kind_keys:
        if k in seen or k not in TAB_LEGEND:
            continue
        seen.add(k)
        lines.append(legend_line_html(k))
    return f"<html>{'<br>'.join(lines)}</html>" if lines else ""


def row_tooltip_html(kind_key: str, lines: list[str]) -> str:
    """줄 풍선 첫 줄에 그 줄 아이콘의 뜻 한 줄(색 포함)을 넣고 나머지 줄을 이어 붙인다."""
    parts: list[str] = []
    head = legend_line_html(kind_key)
    if head:
        parts.append(head)
    for ln in lines:
        s = str(ln or "").strip()
        if s:
            parts.append(html.escape(s))
    return f"<html>{'<br>'.join(parts)}</html>" if parts else ""


def is_merge_request(text: str, commands: list | None = None) -> bool:
    """글이나 명령 목록이 합치기 요청(pr_queue.py --merge·합쳐 주·합치면 돼·병합 등)인지."""
    cmd_text = " ".join(str(c.get("cmd") if isinstance(c, dict) else c) for c in (commands or []))
    joined = f"{text or ''} {cmd_text}"
    return bool(_MERGE_REQ_RE.search(joined) or any(w in joined for w in _MERGE_WORDS))


def _card_is_merge_request(card: dict) -> bool:
    if card.get("merge_request"):
        return True
    work_text = f"{card.get('work') or {}} {card.get('chat_title') or ''} {card.get('last') or ''} {card.get('kind_note') or ''}"
    return is_merge_request(work_text, card.get("commands"))


def _has_review_word(text: str) -> bool:
    cleaned = _TEACHER_REVIEW_RE.sub("", str(text or ""))
    return any(w in cleaned for w in _REVIEW_WORDS)


def _is_teacher_status(raw_status: str, head: str) -> bool:
    if head.startswith("선생님"):
        return True
    body = task_board.GRADE.sub("", str(raw_status or "").strip())
    return bool(_TEACHER_STATUS_RE.match(body))


def _extract_pr_refs(text: str) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for m in _PR_MR_TOKEN_RE.finditer(str(text or "")):
        if m.group(1):
            out.append(("PR", int(m.group(2))))
        elif m.group(3):
            out.append(("MR", int(m.group(4))))
        elif m.group(5):
            out.append(("", int(m.group(6))))
        elif m.group(7):
            out.append(("MR", int(m.group(8))))
    return out


def _lookup_pr_tid(text: str, pr_to_tid: dict[tuple[str, int], str] | None) -> str:
    if not pr_to_tid or not text:
        return ""
    for kind, num in _extract_pr_refs(text):
        if kind:
            tid = pr_to_tid.get((kind, num)) or pr_to_tid.get(("", num))
        else:
            tid = pr_to_tid.get(("PR", num)) or pr_to_tid.get(("MR", num)) or pr_to_tid.get(("", num))
        if tid:
            return tid
    return ""


def merged_waiting_check(status: str) -> bool:
    """상태 글이 코드 합침·반영 후 선생님 실제 확인만 남은 상태인지(ISSUE-137 3차)."""
    text = str(status or "").strip()
    if not text:
        return False
    cleaned = _MERGED_FUTURE_RE.sub("", text)
    return any(w in cleaned for w in MERGED_CHECK_WORDS)


def _short_who(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("claude-web-"):
        raw = raw[11:]
    if raw.lower().startswith("edge"):
        rest = _EDGE_PREFIX_RE.sub("", raw).strip(" )·-")
        rest = rest.split("(", 1)[0].split("@", 1)[0].strip()
        return f"E({rest[:3].strip()})" if rest else "Edge"
    name = raw.split("(", 1)[0].strip()
    if "@" in name:
        name = name.split("@", 1)[0].strip()
    return name[:6]


def _parse_tab_dt(val, now_dt: datetime) -> tuple[datetime, bool] | None:
    if isinstance(val, datetime):
        dt = val.astimezone().replace(tzinfo=None) if val.tzinfo else val
        return dt, True
    text = str(val or "").strip()
    if not text:
        return None
    m = _ISO_DT_RE.search(text)
    if m:
        iso = m.group(1)
        if m.group(2):
            tz = (m.group(4) or "").replace("Z", "+00:00")
            if tz and ":" not in tz:
                tz = tz[:3] + ":" + tz[3:]
            sec = m.group(3) or "00"
            dt = datetime.fromisoformat(f"{iso}T{m.group(2)}:{sec}{tz}")
            if dt.tzinfo:
                dt = dt.astimezone().replace(tzinfo=None)
            return dt, True
        return datetime.fromisoformat(iso), False
    mm = _MD_HM_RE.search(text)
    if mm:
        month, day = int(mm.group(1)), int(mm.group(2))
        hm = mm.group(3)
        try:
            if hm:
                hh, mi = map(int, hm.split(":"))
                cand = datetime(now_dt.year, month, day, hh, mi)
            else:
                cand = datetime(now_dt.year, month, day)
            if (cand.date() - now_dt.date()).days > 31:
                cand = cand.replace(year=now_dt.year - 1)
            return cand, bool(hm)
        except ValueError:
            return None
    return None


def _within_tab_days(dt_info: tuple[datetime, bool] | None, now_dt: datetime, days: int = DONE_DAYS) -> bool:
    if not dt_info:
        return True
    dt, has_time = dt_info
    if has_time:
        return (now_dt - dt) <= timedelta(days=days)
    return (now_dt.date() - dt.date()).days <= days


def _pick_done_dt(candidates: list, now_dt: datetime) -> tuple[datetime, bool] | None:
    fallback = None
    for cand in candidates:
        parsed = _parse_tab_dt(cand, now_dt)
        if not parsed:
            continue
        if parsed[1]:
            return parsed
        if fallback is None:
            fallback = parsed
    return fallback


def _pick_latest_dt(explicit: list, fallback: list, now_dt: datetime) -> tuple[datetime, bool] | None:
    for cand in explicit:
        parsed = _parse_tab_dt(cand, now_dt)
        if parsed:
            return parsed
    best: tuple[datetime, bool] | None = None
    limit = now_dt + timedelta(days=1)
    for cand in fallback:
        parsed = _parse_tab_dt(cand, now_dt)
        if not parsed or parsed[0] > limit:
            continue
        if best is None or (parsed[0], parsed[1]) > (best[0], best[1]):
            best = parsed
    return best


def _compile_extra_ids(known_ids: dict[str, str] | None) -> re.Pattern | None:
    if not known_ids:
        return None
    extras = [u for u in known_ids if not _ID_TOKEN_RE.fullmatch(u)]
    if not extras:
        return None
    alts = "|".join(re.escape(u) for u in extras)
    return re.compile(rf"(?<![A-Z0-9])({alts})(?![0-9]|-\d)", re.I)


def _extract_task_no(text: str, known_ids: dict[str, str] | None = None,
                     extra_re: re.Pattern | None = None,
                     pr_to_tid: dict[tuple[str, int], str] | None = None) -> str:
    s = str(text or "")
    if known_ids:
        for m in _KNOWN_ID_TOKEN_RE.finditer(s):
            orig = known_ids.get(m.group(1).upper())
            if orig is not None:
                return orig
        if extra_re is not None:
            em = extra_re.search(s)
            if em:
                return known_ids[em.group(1).upper()]
    m = _TASK_NO_RE.search(s)
    if m:
        return m.group(1).upper()
    return _lookup_pr_tid(s, pr_to_tid)


def _strip_task_no(no: str, text: str) -> str:
    s = " ".join(str(text or "").split())
    if not no:
        return s
    if s[:len(no)].upper() == no.upper():
        rest = s[len(no):]
        if not rest or not (rest[0].isdigit() or rest[0] == "-"):
            cleaned = _STRIP_SEP_RE.sub("", rest, count=1).strip()
            return cleaned or s
    return s


def _no_sort_key(no: str, title: str) -> tuple:
    if not no:
        return (1, "", 0, 0, title)
    m = _ID_TOKEN_RE.fullmatch(no.upper())
    if m:
        return (0, m.group(1), int(m.group(2)), int(m.group(3) or 0), title)
    return (0, no.upper(), 0, 0, title)


def _no_desc_key(no: str, title: str) -> tuple:
    if not no:
        return (1, "", 0, 0, title)
    m = _ID_TOKEN_RE.fullmatch(no.upper())
    if m:
        return (0, m.group(1), -int(m.group(2)), -int(m.group(3) or 0), title)
    return (0, no.upper(), 0, 0, title)


def _teacher_sort_key(dt_info: tuple[datetime, bool] | None, no: str, title: str) -> tuple:
    if dt_info:
        dt = dt_info[0]
        dt_key = (0, -dt.year, -dt.month, -dt.day, -dt.hour, -dt.minute, -dt.second)
    else:
        dt_key = (1, 0, 0, 0, 0, 0, 0)
    return (*dt_key, *_no_desc_key(no, title))


def _same_worker_card(worker: str, card: dict) -> bool:
    w = str(worker or "").strip()
    if not w:
        return False
    cw = str(card.get("worker") or "").strip()
    cn = str(card.get("name") or "").strip()
    if cw and w == cw:
        return True
    if cn and (w == cn or w.endswith("-" + cn)):
        return True
    sw = _short_who(w)
    return bool(sw) and sw in (_short_who(cw), _short_who(cn))


def _card_kind_key(card: dict) -> str:
    kind = str(card.get("kind") or "idle")
    work_text = f"{card.get('work') or {}} {card.get('chat_title') or ''}"
    reply_text = f"{work_text} {card.get('last') or ''} {card.get('kind_note') or ''}"   # 마지막 답은 합치기 요청 찾기에만(검토 낱말은 답에 흔함)
    if kind == "ask":
        return "ask"
    if kind in ("paused", "stopped") or (card.get("closed") or {}).get("state") == "spent" or card.get("pause"):
        return "stopped"
    if kind in ("working", "run", "running"):
        return "run"
    if card.get("finished") and kind in ("done", "idle", ""):
        return "done"
    if kind == "merge" or card.get("merge_request") or is_merge_request(reply_text, card.get("commands")):
        return "merge"
    if kind == "review" or _has_review_word(work_text):
        return "review"
    if kind == "commands" or card.get("commands"):
        return "commands"
    if kind == "done":
        return "done"
    if kind == "unread":
        return "unread"
    return "idle"


def task_tab_rows(group: dict, todos: list[dict] | None = None, history: dict | None = None,
                  now: datetime | str | None = None) -> dict:
    """매니저 '작업' 탭용 그룹별 순수 요약(ISSUE-137): 작업표(history) + 할 일(todos) + 카드."""
    now_dt = (_parse_tab_dt(now, datetime.now()) or (datetime.now(), True))[0] if now is not None else datetime.now()
    gname = str((group or {}).get("name") or "")
    cards = [c for c in ((group or {}).get("cards") or []) if isinstance(c, dict)]
    h_rows = [r for r in ((history or {}).get("rows") or []) if isinstance(r, dict)]
    known_ids = {str(r["id"]).upper(): str(r["id"]) for r in h_rows if r.get("id")}
    task_names = {str(r["id"]).upper(): str(r.get("name") or "") for r in h_rows if r.get("id") and r.get("name")}
    extra_id_re = _compile_extra_ids(known_ids)
    pr_to_tid: dict[tuple[str, int], str] = {}
    for k_raw, v_tid in ((history or {}).get("pr_map") or {}).items():
        for kind, num in _extract_pr_refs(str(k_raw)):
            pr_to_tid[(kind or "PR", num)] = str(v_tid)
            pr_to_tid.setdefault(("", num), str(v_tid))
    for r in h_rows:   # 실제 합침 기록이 먼저 — 다른 일 상태 글의 'PR #286 뒤' 가 덮어쓰지 않게
        tid = str(r.get("id") or "")
        m = r.get("merge")
        if tid and isinstance(m, dict) and m.get("number"):
            mk = str(m.get("kind") or "PR").upper()
            mn = int(m["number"])
            pr_to_tid[(mk, mn)] = tid
            pr_to_tid.setdefault(("", mn), tid)
    for r in h_rows:   # 그다음 합침 제목·상태 글에서 찾은 번호는 빈자리만
        tid = str(r.get("id") or "")
        if not tid:
            continue
        refs = [p for ref_s in (r.get("merge_refs") or ()) for p in _extract_pr_refs(str(ref_s))]
        refs += list(task_board._extract_status_merge_refs(str(r.get("status") or "")))
        for kind, num in refs:
            pr_to_tid.setdefault((kind or "PR", num), tid)
            pr_to_tid.setdefault(("", num), tid)

    group_todos: list[dict] = []
    for r in todos or []:
        if not isinstance(r, dict):
            continue
        if "group" in r and r["group"] != gname:
            continue
        group_todos.append(r)

    todos_by_no: dict[str, list[dict]] = {}
    free_todos: list[dict] = []
    for r in group_todos:
        no = _extract_task_no(f"{r.get('text', '')} {r.get('doing', '')}", known_ids, extra_id_re, pr_to_tid)
        if no:
            todos_by_no.setdefault(no.upper(), []).append(r)
        else:
            free_todos.append(r)

    cards_by_key = {c["key"]: c for c in cards if c.get("key")}
    cards_by_sid = {c["sid"]: c for c in cards if c.get("sid")}
    card_info: dict[int, tuple[str, str, str, str, str, str]] = {}
    active_card_by_no: dict[str, dict] = {}
    _active_kinds = ("ask", "review", "merge", "commands", "stopped", "run")
    for c in cards:
        ckey = _card_kind_key(c)
        c_no = _extract_task_no(f"{c.get('chat_title', '')} {(c.get('work') or {}).get('doing', '')}",
                                known_ids, extra_id_re, pr_to_tid).upper()
        cw = str(c.get("worker") or "").strip()
        cn = str(c.get("name") or "").strip()
        card_info[id(c)] = (ckey, c_no, cw, cn, _short_who(cw), _short_who(cn))
        if ckey in _active_kinds and c_no and c_no not in active_card_by_no:
            active_card_by_no[c_no] = c
    used_cards: set[str] = set()

    def _find_card_for(todo: dict | None, worker: str, no: str) -> dict | None:
        if todo:
            if todo.get("key") and todo["key"] in cards_by_key:
                return cards_by_key[todo["key"]]
            if todo.get("sid") and todo["sid"] in cards_by_sid:
                return cards_by_sid[todo["sid"]]
        if worker:
            w = str(worker).strip()
            if w:
                sw = _short_who(w)
                for c in cards:
                    _ck, _cno, cw, cn, scw, scn = card_info[id(c)]
                    if (cw and w == cw) or (cn and (w == cn or w.endswith("-" + cn))) or (sw and sw in (scw, scn)):
                        return c
        if no:
            return active_card_by_no.get(no.upper())
        return None

    def _build_open(no: str, title: str, state: str, state_head: str, worker_raw: str,
                    news: str, locked_by: list[str], todo: dict | None, card: dict | None) -> dict:
        if card and card.get("key"):
            used_cards.add(card["key"])
        who_raw = (todo.get("who") if todo else "") or worker_raw or (
            (card.get("worker") or card.get("name")) if card else "") or ""
        who = _short_who(who_raw)

        # 카드가 다른 T 번호를 보고 있으면 라이브 상태(kind)를 이 작업에 덮어쓰지 않음
        card_ok = card is not None
        c_kind = ""
        if card is not None:
            info = card_info.get(id(card))
            c_kind = info[0] if info else _card_kind_key(card)
            if no:
                c_no = info[1] if info else _extract_task_no(
                    f"{card.get('chat_title', '')} {(card.get('work') or {}).get('doing', '')}",
                    known_ids, extra_id_re, pr_to_tid).upper()
                if c_no and c_no != no.upper() and not (todo and todo.get("own")):
                    card_ok = False
                    c_kind = ""

        t_kind = str((todo or {}).get("kind") or "")
        t_cmds = (todo or {}).get("commands") or []
        blocked_txt = ((todo or {}).get("blocked") or (card.get("blocked") if card_ok else "") or "")
        signal_text = " ".join(x for x in (state, news, (todo or {}).get("next", ""),
                                           (card.get("work") or {}).get("doing", "") if card_ok else "",
                                           title if not no and todo else "") if x)
        merge_text = f"{signal_text} {(card.get('last') or '') if card_ok else ''}"   # 마지막 답은 합치기 요청 찾기에만
        is_running = t_kind in ("run", "working", "running") or c_kind == "run"

        if t_kind == "ask" or c_kind == "ask" or state_head == "막힘" or blocked_txt:
            k = "ask"
        elif t_kind in ("stopped", "paused") or c_kind == "stopped":
            k = "stopped"
        elif is_running:
            k = "run"
        elif (t_kind == "merge" or c_kind == "merge"
              or (card_ok and card.get("merge_request"))
              or is_merge_request(merge_text, t_cmds or (card.get("commands") if card_ok else None))):
            k = "merge"
        elif t_kind == "review" or c_kind == "review" or state_head == "검토" or _has_review_word(signal_text):
            k = "review"
        elif t_kind == "commands" or c_kind == "commands" or t_cmds or (card_ok and card.get("commands")):
            k = "commands"
        elif locked_by:
            k = "locked"
        elif not who:
            k = "unassigned"
        elif c_kind in ("idle", "unread") and not state_head:
            k = c_kind
        else:
            k = "other"

        icon, label, color = _TAB_KIND[k]
        if k == "other" and state_head:
            label = state_head
        if k == "locked":
            label = "잠김"
        rank = _TAB_RANK[k]

        full_title = _strip_task_no(no, title)
        clean_title = task_names.get(no.upper(), "") or full_title
        lock_badge = ""
        if locked_by and "🔒" not in clean_title:
            lock_badge = " ".join(f"🔒{ref}" for ref in locked_by)
        short_news = " ".join(str(news or "").split())[:50]
        if short_news == clean_title:
            short_news = ""
        status_badge = f"{icon} {label}".strip()
        merged_badge = "🧪 합침됨" if k == "ask" and merged_waiting_check(state) else ""
        text = " · ".join(x for x in (no, clean_title, lock_badge, short_news, f"👤 {who}" if who else "", status_badge, merged_badge) if x)
        key = (todo.get("key") if todo else "") or (card.get("key") if card else "") or ""
        hwnd = int((todo.get("hwnd") if todo else 0) or (card.get("hwnd") if card else 0) or 0)
        tip_lines = [text]
        if clean_title != full_title and full_title:
            tip_lines.append(f"작업표 전체: {full_title}")
        if state:
            tip_lines.append(f"상태: {state}")
        if news and news != short_news:
            tip_lines.append(f"소식: {news}")
        if locked_by:
            tip_lines.append(f"선행: {', '.join(locked_by)}")
        return {
            "no": no, "title": clean_title, "who": who, "state": state,
            "kind": k, "icon": icon, "label": label, "color": color, "news": news,
            "locked_by": list(locked_by), "key": key, "hwnd": hwnd,
            "unassigned": (k == "unassigned"), "rank": rank,
            "text": text, "tooltip": row_tooltip_html(k, tip_lines),
            "assign_key": no or clean_title, "assign_title": full_title,   # 맡길 때는 전체 글(전문 주제 견주기에도 씀)
            "_sort": (rank, *_no_sort_key(no, clean_title)),
        }

    def _build_section_row(section: str, icon: str, no: str, title: str, state: str, state_head: str,
                           worker_raw: str, news: str, dt_info: tuple[datetime, bool] | None,
                           todo: dict | None, card: dict | None, sort_key: tuple,
                           color: str = "#89939e") -> dict:
        who_raw = (todo.get("who") if todo else "") or worker_raw or (
            (card.get("worker") or card.get("name")) if card else "") or ""
        who = _short_who(who_raw)
        full_title = _strip_task_no(no, title)
        clean_title = task_names.get(no.upper(), "") or full_title   # 짧은 이름이 있으면 이름만, 전체 글은 풍선에(ISSUE-146)
        when = dt_info[0].strftime("%m-%d %H:%M" if dt_info[1] else "%m-%d") if dt_info else ""
        note = state if state and state != state_head and not when else ""
        short_note = " ".join(str(note or "").split())[:30]
        text = " · ".join(x for x in (no, clean_title, f"👤 {who}" if who else "", when or short_note) if x)
        tip_lines = [text]
        if clean_title != full_title and full_title:
            tip_lines.append(f"작업표 전체: {full_title}")
        if state:
            tip_lines.append(f"상태: {state}")
        if news:
            tip_lines.append(f"소식: {news}")
        return {
            "no": no, "title": clean_title, "who": who, "state": state,
            "kind": section, "section": section, "icon": icon, "color": color, "news": news,
            "key": (todo.get("key") if todo else "") or (card.get("key") if card else "") or "",
            "hwnd": int((todo.get("hwnd") if todo else 0) or (card.get("hwnd") if card else 0) or 0),
            "unassigned": False,
            "text": text, "tooltip": row_tooltip_html(section, tip_lines),
            "assign_key": no or clean_title, "assign_title": full_title,   # 맡길 때는 전체 글(전문 주제 견주기에도 씀)
            "_sort": sort_key,
        }

    open_rows: list[dict] = []
    teacher_check_rows: list[dict] = []
    teacher_decide_rows: list[dict] = []
    proposal_rows: list[dict] = []
    hold_rows: list[dict] = []
    pc_only_rows: list[dict] = []
    done_rows: list[dict] = []
    handled_nos: set[str] = set()
    done_nos: set[str] = set()   # 작업표·할 일에서 끝난 번호 — 그 번호를 제목에 단 대화가 줄을 다시 열지 않게(ISSUE-140)
    extra_older_done = 0

    for h in h_rows:
        no = str(h.get("id") or "")
        matched_todos = todos_by_no.pop(no.upper(), []) if no else []
        todo = next((r for r in matched_todos if r.get("state") != "done"), matched_todos[0] if matched_todos else None)
        raw_status = str(h.get("status") or "")
        head = task_board.status_head(raw_status) if raw_status else task_board.status_head(str(h.get("status_head") or ""))
        if h.get("done") or task_board.is_done(raw_status or head):
            if no:
                handled_nos.add(no.upper())
                done_nos.add(no.upper())
            merge = h.get("merge") or {}
            dt_info = _pick_done_dt([merge.get("at"), h.get("done_at"), h.get("last_news"), h.get("status"),
                                     todo.get("finished") if todo else "", todo.get("when") if todo else ""], now_dt)
            if not _within_tab_days(dt_info, now_dt, DONE_DAYS):
                extra_older_done += 1
                continue
            authors = merge.get("authors") or []
            trail = h.get("trail") or (todo.get("trail") if todo else []) or []
            who_raw = (merge.get("merger") or (authors[-1] if authors else "") or h.get("worker")
                       or (todo.get("who") if todo else "") or (trail[-1] if trail else "") or "")
            who = _short_who(who_raw)
            when = dt_info[0].strftime("%m-%d %H:%M" if dt_info[1] else "%m-%d") if dt_info else ""
            full_title = _strip_task_no(no, h.get("title") or (todo.get("text") if todo else ""))
            clean_title = task_names.get(no.upper(), "") or full_title
            text = " · ".join(x for x in (no, clean_title, f"✅ {who}" if who else "✅ 완료", when) if x)
            card = _find_card_for(todo, h.get("worker") or who_raw, no)
            done_rows.append({
                "no": no, "title": clean_title, "who": who, "when": when,
                "key": (h.get("key") or (todo.get("key") if todo else "") or (card.get("key") if card else "") or ""),
                "hwnd": int(h.get("hwnd") or (todo.get("hwnd") if todo else 0) or (card.get("hwnd") if card else 0) or 0),
                "text": text, "tooltip": row_tooltip_html("done", [text] + ([f"작업표 전체: {full_title}"] if clean_title != full_title else [])),
                "_dt": dt_info[0] if dt_info else datetime.min,
            })
            continue

        worker_raw = ((todo.get("who") if todo else "") or h.get("worker") or "")
        card = _find_card_for(todo, worker_raw, no)
        if not card and h.get("key") and h["key"] in cards_by_key:
            card = cards_by_key[h["key"]]
        news = ((todo.get("blocked") or todo.get("news") or todo.get("next")) if todo else "") or str(h.get("last_news") or "")
        title = str(h.get("title") or (todo.get("text") if todo else ""))

        card_ok = card is not None
        c_kind = ""
        if card is not None:
            info = card_info.get(id(card))
            c_kind = info[0] if info else _card_kind_key(card)
            if no:
                c_no = info[1] if info else _extract_task_no(
                    f"{card.get('chat_title', '')} {(card.get('work') or {}).get('doing', '')}",
                    known_ids, extra_id_re, pr_to_tid).upper()
                if c_no and c_no != no.upper() and not (todo and todo.get("own")):
                    card_ok = False
                    c_kind = ""
        t_kind = str((todo or {}).get("kind") or "")
        t_cmds = (todo or {}).get("commands") or []
        has_live_active = (
            t_kind in ("ask", "review", "merge", "commands", "stopped", "paused", "run", "working", "running")
            or c_kind in ("ask", "review", "merge", "commands", "stopped", "run")
            or bool(t_cmds)
            or bool(card_ok and card.get("commands"))
            or bool((todo or {}).get("blocked") or (card.get("blocked") if card_ok else ""))
        )

        if not has_live_active and _is_teacher_status(raw_status, head):
            if no:
                handled_nos.add(no.upper())
            dt_info = _pick_latest_dt(
                [h.get("status_at"), h.get("changed_at"), h.get("updated_at")],
                [raw_status, h.get("last_news"), (h.get("merge") or {}).get("at"),
                 todo.get("at") if todo else "", todo.get("when") if todo else ""],
                now_dt,
            )
            clean_title = _strip_task_no(no, title)
            is_check = merged_waiting_check(raw_status)
            sec_name = "teacher_check" if is_check else "teacher_decide"
            sec_icon = "🧪" if is_check else "👀"
            sec_color = TAB_LEGEND[sec_name][2]
            row = _build_section_row(
                sec_name, sec_icon, no, title, raw_status, head, worker_raw, news, dt_info,
                todo, card if card_ok else None, _teacher_sort_key(dt_info, no, clean_title), color=sec_color,
            )
            if is_check:
                teacher_check_rows.append(row)
            else:
                teacher_decide_rows.append(row)
            continue
        if not has_live_active and head.startswith(PROPOSAL_HEADS):
            if no:
                handled_nos.add(no.upper())
            clean_title = _strip_task_no(no, title)
            proposal_rows.append(_build_section_row(
                "proposal", "💡", no, title, raw_status, head, worker_raw, news, None,
                todo, card if card_ok else None, _no_desc_key(no, clean_title), color=TAB_LEGEND["proposal"][2],
            ))
            continue
        if not has_live_active and head.startswith(HOLD_HEADS):
            if no:
                handled_nos.add(no.upper())
            clean_title = _strip_task_no(no, title)
            hold_rows.append(_build_section_row(
                "hold", "⏸", no, title, raw_status, head, worker_raw, news, None,
                todo, card if card_ok else None, _no_desc_key(no, clean_title), color=TAB_LEGEND["hold"][2],
            ))
            continue
        grade = str(h.get("grade") or "").strip().upper() or task_board._status_grade(raw_status)
        is_local_slot = bool(no and _LOCAL_SLOT_RE.fullmatch(no)) and ("로컬 IDE" in title or title.strip() == "(비어 있음)")
        is_pc = (grade == "P") or is_local_slot
        if not has_live_active and not worker_raw and not todo and not card_ok and is_pc:
            if no:
                handled_nos.add(no.upper())
            clean_title = _strip_task_no(no, title)
            pc_only_rows.append(_build_section_row(
                "pc_only", "💻", no, title, raw_status, head, worker_raw, news, None,
                todo, None, _no_sort_key(no, clean_title), color=TAB_LEGEND["pc_only"][2],
            ))
            continue

        open_rows.append(_build_open(
            no=no, title=title,
            state=str(raw_status or (todo.get("state") if todo else "") or ""),
            state_head=head,
            worker_raw=worker_raw, news=news,
            locked_by=list(h.get("locked_by") or []),
            todo=todo, card=card,
        ))

    remaining_todos = [r for lst in todos_by_no.values() for r in lst] + free_todos
    for todo in remaining_todos:
        no = _extract_task_no(f"{todo.get('text', '')} {todo.get('doing', '')}", known_ids, extra_id_re, pr_to_tid)
        if todo.get("state") == "done":
            if no:
                done_nos.add(no.upper())
            dt_info = _pick_done_dt([todo.get("finished"), todo.get("when")], now_dt)
            if not _within_tab_days(dt_info, now_dt, DONE_DAYS):
                extra_older_done += 1
                continue
            trail = todo.get("trail") or []
            who = _short_who(todo.get("who") or (trail[-1] if trail else "") or "")
            when = dt_info[0].strftime("%m-%d %H:%M" if dt_info[1] else "%m-%d") if dt_info else ""
            clean_title = _strip_task_no(no, todo.get("text") or todo.get("doing") or "")
            text = " · ".join(x for x in (no, clean_title, f"✅ {who}" if who else "✅ 완료", when) if x)
            done_rows.append({
                "no": no, "title": clean_title, "who": who, "when": when,
                "key": str(todo.get("key") or ""), "hwnd": int(todo.get("hwnd") or 0),
                "text": text, "tooltip": row_tooltip_html("done", [text]),
                "_dt": dt_info[0] if dt_info else datetime.min,
            })
            continue
        card = _find_card_for(todo, todo.get("who") or "", no)
        news = str(todo.get("blocked") or todo.get("news") or todo.get("next") or "")
        title = str(todo.get("doing") or todo.get("text") or "")
        open_rows.append(_build_open(
            no=no, title=title, state=str(todo.get("state") or ""), state_head="",
            worker_raw=str(todo.get("who") or ""), news=news, locked_by=[], todo=todo, card=card,
        ))

    idle_accounts: list[str] = []
    idle_cards: list[dict] = []
    for card in cards:
        ckey = card.get("key") or ""
        if ckey in used_cards:
            continue
        info = card_info[id(card)]
        kind = info[0]
        work = card.get("work") or {}
        labels = card.get("tasks") or []
        doing = str(work.get("doing") or (labels[0] if labels else "") or card.get("chat_title") or "").strip()
        no = info[1] or _extract_task_no(f"{doing} {' '.join(map(str, labels))}", known_ids, extra_id_re, pr_to_tid)
        if no and no.upper() in handled_nos and kind in ("idle", "done"):
            kind = "done"
        if no and no.upper() in done_nos:
            # 끝난 일을 제목에 단 대화(ISSUE-140): 제목 낱말('검토'·'합치기')로 잡힌 검토·합치기는 끝난 것으로 보고,
            # 그 대화에 실제로 살아 있는 일(질문·명령·답하는 중)이 있을 때만 끝난 번호를 떼고 따로 보여 준다.
            live = str(card.get("kind") or "")
            if live in ("ask", "commands", "working", "run", "running") or (card.get("commands") and not _card_is_merge_request(card)):
                done_no = no
                open_rows.append(_build_open(
                    no="", title=f"{done_no} 끝남 · 같은 대화에서 이어진 일",
                    state=str(card.get("status") or ""), state_head="",
                    worker_raw=str(card.get("worker") or card.get("name") or ""),
                    news=str(work.get("blocked") or work.get("next") or card.get("kind_note") or ""),
                    locked_by=[], todo=None, card=card,
                ))
                continue
            kind = "done"
        has_active_kind = kind in ("ask", "review", "merge", "commands", "stopped", "run")
        has_work_doing = kind == "idle" and bool(work.get("doing") or labels)
        if has_active_kind or has_work_doing:
            desc = doing or str(work.get("blocked") or work.get("next") or card.get("kind_note") or "")
            open_rows.append(_build_open(
                no=no, title=desc, state=str(card.get("status") or ""), state_head="",
                worker_raw=str(card.get("worker") or card.get("name") or ""),
                news=str(work.get("blocked") or work.get("next") or card.get("kind_note") or ""),
                locked_by=[], todo=None, card=card,
            ))
        else:
            short = info[4] or info[5] or _short_who(ckey)
            idle_accounts.append(short)
            idle_cards.append({"name": short, "key": ckey, "hwnd": int(card.get("hwnd") or 0)})

    open_rows.sort(key=lambda r: r["_sort"])
    teacher_check_rows.sort(key=lambda r: r["_sort"])
    teacher_decide_rows.sort(key=lambda r: r["_sort"])
    proposal_rows.sort(key=lambda r: r["_sort"])
    hold_rows.sort(key=lambda r: r["_sort"])
    pc_only_rows.sort(key=lambda r: r["_sort"])
    done_rows.sort(key=lambda r: r["_dt"], reverse=True)
    if len(done_rows) > DONE_MAX:
        extra_older_done += len(done_rows) - DONE_MAX
        done_rows = done_rows[:DONE_MAX]
    for lst in (open_rows, teacher_check_rows, teacher_decide_rows, proposal_rows, hold_rows, pc_only_rows):
        for r in lst:
            r.pop("_sort", None)
    for r in done_rows:
        r.pop("_dt", None)

    older_done = int((history or {}).get("older_done") or 0) + extra_older_done
    return {
        "open": open_rows,
        "teacher_check": teacher_check_rows,
        "teacher_decide": teacher_decide_rows,
        "teacher": [*teacher_check_rows, *teacher_decide_rows],
        "proposal": proposal_rows,
        "hold": hold_rows,
        "pc_only": pc_only_rows,
        "done": done_rows,
        "older_done": older_done,
        "idle_accounts": idle_accounts,
        "idle_cards": idle_cards,
    }
