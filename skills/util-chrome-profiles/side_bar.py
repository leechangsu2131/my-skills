"""오른쪽 프로필 띠(ISSUE-126·128). Windows AppBar 표시 UI."""
from __future__ import annotations

import atexit
import ctypes
import ctypes.wintypes
import html
import json
import re
import time
from typing import Callable

import phone_link
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QSettings, QPoint, QRect
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QSizePolicy,
    QScrollArea, QMenu, QToolButton,
)

EXPANDED_WIDTH = 240
FONT_MIN, FONT_MAX, FONT_AUTO_MAX = 8, 16, 11   # 띠 글자(pt). 윈도우 글자를 150% 로 키운 PC 는 13.5pt 라 제목이 7자만 보였다(ISSUE-193)
WIDTH_MIN, WIDTH_MAX, WIDTH_STEP = 200, 480, 40
COLLAPSED_WIDTH = 52
ABM_NEW, ABM_REMOVE, ABM_QUERYPOS, ABM_SETPOS = 0, 1, 2, 3
ABN_POSCHANGED = 1
ABE_RIGHT = 2
WM_APP = 0x8000

KIND = {
    "ask": ("❓", "답변 필요", "#e6a23c"), "commands": ("⌨", "코드 실행 요청", "#b48ead"),
    "review": ("🔍", "검토", "#d08770"), "merge": ("🔀", "합칠 준비", "#d08770"),
    "stopped": ("⏸", "소진", "#89939e"),
    "run": ("✍", "답하는 중", "#5e9de6"), "done": ("✅", "끝남", "#63b883"),
    "idle": ("💤", "빈 창·닫힘", "#76808b"), "unread": ("…", "상태 읽는 중", "#89939e"),
    "fresh": ("🆕", "새 일 받기", "#77c9c5"),
    "halt": ("⏹", "멈춤", "#b0707a"),
}
_EDGE_PREFIX_RE = re.compile(r"^edge[\s·:|\-(]*", re.I)
_AI_PREFIX_RE = re.compile(r"^(?:claude|codex|gemini|chatgpt)(?:[-_ ]*web)?[-_ ]+", re.I)   # 'claude-web-171' → '171'(ISSUE-165)
_RESUME_HHMM_RE = re.compile(r"(?:(내일)\s*|(\d{1,2}/\d{1,2})\s*)?(?<!\d)(\d{1,2}):(\d{2})")
_TAG_ICON_RE = re.compile(r"[^\w\s]+")


def short_name(value: str) -> str:
    """작업자 우선, 없으면 프로필 이름. 괄호·이메일 뒤를 빼고 6자로 맞춘다.
    엣지는 모두 'Edge' 로 보여 누군지 몰라 `E(한멜)` 꼴로(ISSUE-132)."""
    raw = str(value or "").strip()
    if raw.lower().startswith("edge"):
        rest = _EDGE_PREFIX_RE.sub("", raw).strip(" )·-")
        rest = rest.split("(", 1)[0].split("@", 1)[0].strip()
        return f"E({rest[:3].strip()})" if rest else "Edge"
    name = raw.split("(", 1)[0].strip()
    name = _AI_PREFIX_RE.sub("", name) or name   # 6자로 자르면 'claude' 만 남아 번호가 안 보였다(ISSUE-165)
    if "@" in name:
        name = name.split("@", 1)[0].strip()
    return name[:6]


def resume_hour(text: str) -> str:
    """'⏸ 11:10까지 (2시간…)'·'11:40 풀림' → '11시'·'11시반'(분은 안 씀, ISSUE-132). 내일이면 '내일 10시',
    그 뒤면 날짜만 '12/30'(주간 한도, ISSUE-262). 시각이 없으면 ''."""
    m = _RESUME_HHMM_RE.search(str(text or ""))
    if not m:
        return ""
    if m.group(2):
        return m.group(2)
    return ("내일 " if m.group(1) else "") + f"{int(m.group(3))}시" + ("반" if int(m.group(4)) >= 30 else "")


def is_stopped(card: dict) -> bool:
    """정말 멈춘(소진) 카드인가. '⚠ 90% 사용' 경고는 아직 쓸 수 있으니 아님(ISSUE-166, 매니저 is_hard_pause 와 같은 뜻)."""
    pause = str(card.get("pause") or "").strip()
    return (card.get("kind") in ("paused", "stopped") or (card.get("closed") or {}).get("state") == "spent"
            or bool(pause and not pause.startswith("⚠")))


def card_line(card: dict, todos: list[dict] | None = None, queue_rows: list[dict] | None = None) -> dict:
    """현황판 카드에서 한 줄 표시 정보를 고른다."""
    kind = "fresh" if card.get("fresh") else card.get("kind", "idle")
    work_text = str(card.get("work", {})) + " " + str(card.get("chat_title", "")) + " " + " ".join(
        str(r.get("text", "")) for r in (todos or []) if r.get("key") == card.get("key"))
    if not card.get("open") and not card.get("finished"):   # 닫힌 창은 답을 못 읽음 — 제목 끝 ✅(ISSUE-141)로 트리와 같게(ISSUE-160)
        last_title = (card.get("closed") or {}).get("title") or (card.get("recent") or {}).get("title") or card.get("chat_title")
        if str(last_title or "").rstrip().endswith("✅"):
            card = {**card, "finished": True}
    if card.get("halted"): key = "halt"   # 선생님이 멈춘 일이 맨 먼저(ISSUE-299)
    elif card.get("fresh"): key = "fresh"
    elif is_stopped(card): key = "stopped"   # 소진이 먼저 — 제목에 MR·검토가 있어도 🔍 로 숨지 않게(ISSUE-166)
    elif kind == "ask": key = "ask"
    elif card.get("start_page") and not card.get("task_now"): key = "fresh"   # 새 일을 적는 화면이 이미 떠 있음(ISSUE-243)
    elif not card.get("finished") and any(t in work_text for t in ("PR 올림", "합칠 준비", "합칠 것", "검토 통과")): key = "merge"
    elif not card.get("finished") and any(t in work_text for t in ("검토", "MR", "PR")): key = "review"
    elif card.get("commands"): key = "commands"
    elif kind in ("working", "run"): key = "run"
    elif kind == "done" or card.get("finished"): key = "done"
    elif kind == "unread": key = "unread"
    else: key = "idle"
    icon, label, color = KIND[key]
    who = short_name(card.get("worker") or card.get("name", ""))
    closed_title = (card.get("closed") or {}).get("title", "")
    recent_title = (card.get("recent") or {}).get("title", "")
    # 창이 닫혀 있어도 작업 대화(닫을 때 적은 제목 → 기억한 작업 대화) 제목을 보인다(ISSUE-131·132)
    task = card.get("chat_title") or (card.get("work") or {}).get("doing", "") or closed_title or recent_title
    job = str((card.get("job") or {}).get("name") or "")
    if job and card.get("chat_title"):   # 'MR !142' 만으로는 무슨 일인지 모른다 — 작업표의 일 이름으로(ISSUE-232)
        task = job
    note = card.get("kind_note", "")
    left_title = str((card.get("left_chat") or {}).get("title") or "")
    if left_title and key == "idle":   # 빈 새 대화가 떠 있어도 하던 대화가 보이게(ISSUE-229)
        task = f"↩ {left_title}"
        note = "빈 새 대화가 떠 있음 — 목록 맨 위에 하던 대화가 있어요"
    if key == "fresh" and not card.get("fresh"):
        task, note = card["start_page"], "여기에 새 일을 적으면 됩니다" + (f"\n지난 일: {recent_title}" if recent_title else "")
    hour = str(card.get("old") or "")   # 사흘 넘은 대화는 날짜를 이름 옆에 작게(ISSUE-232)
    if job and task == job and not hour:   # 일 이름 옆에 번호 하나를 작게(합치기 번호 먼저), 나머지는 풍선(ISSUE-232, 선생님 "번호도 나오긴 해야")
        hour = next(iter(card["job"].get("nos") or ()), "")
    if key == "stopped":
        when = card.get("pause") or note
        hour = resume_hour(when) or ("풀림" if card.get("can_resume") else "")   # 닫힌 채 풀린 계정이 그냥 ⏸ 면 아직 소진인 줄 안다(ISSUE-243)
        task = closed_title or card.get("chat_title") or recent_title or task or when   # 멈춘 대화 제목, 시각은 이름 옆에 작게
    now = "" if job and card.get("chat_title") else str(card.get("task_now_label") or card.get("task_now") or "")   # 작업표에서 잡고 있는 일 — 대화 제목만으로는 무엇을 하는지 모름(ISSUE-199)
    now_id = str(card.get("task_now") or "")
    if now and str(task).strip().casefold() == now_id.casefold():
        task = now
    elif now and not re.search(rf"(?<![A-Za-z0-9]){re.escape(now_id)}(?![0-9])", str(task), re.I):   # 번호가 이미 보이면 두 번 적지 않는다
        task = f"{now} · {task}" if task else now
    task = " ".join(str(task).split())[:46]
    text = f"🆕 {who} · 새 일 받기" if card.get("fresh") else f"{icon} " + " · ".join(x for x in (who, task) if x)
    arrived = bool(card.get("arrived")) and key not in ("stopped", "run")   # 온 답을 아직 안 봄 — 보이는 것만 바꿈(ISSUE-250)
    if arrived:
        icon, color = "📩", "#f2c14e"
        text = f"📩 {who} · 답 옴" + ("" if card.get("fresh") or not task else f" · {task}")
        task = f"답 옴 · {task}" if task else "답 옴"
    recents = [str(r.get("title") or "") for r in card.get("recents", [])[:3] if r.get("title")]
    header = f"{text} · {label}" + (f" · {card['pause']}" if card.get("pause") else "")
    if card.get("fresh") and not arrived:
        header = f"🆕 {who} · 새 일 받기\n지난 일: {card.get('chat_title') or (card.get('closed') or {}).get('title') or (card.get('recent') or {}).get('title') or '(제목 없음)'}"
    if job and str(card.get("chat_title") or "") not in ("", job):
        header += f"\n대화: {card['chat_title']}"
    if (card.get("job") or {}).get("nos"):
        header += "\n번호: " + " ".join(card["job"]["nos"])
    if note and note not in header:
        header += f" — {note}"
    if card.get("halted"):
        header += "\n이어서가 이 대화를 건너뜁니다 · 오른쪽 클릭 → 다시 하기"
    elif card.get("fresh"):
        header += "\n누르면 끝난 대화를 그대로 엽니다 · 새 일은 오른쪽 클릭 → 새 대화로 열기"
    tip_lines = [header]
    ask_text = str(card.get("ask_text") or "").strip()
    if ask_text:
        tip_lines.append(f"물음: {ask_text}")
    finish_note = str(card.get("finish_note") or "").strip()
    if card.get("finished"):
        tip_lines.append(f"끝남: {finish_note or '시킨 일 끝남'}")
    first_title = str(card.get("first_title") or "").strip()
    if first_title and first_title != task:
        tip_lines.append(f"처음 일: {first_title}")
    if recents:
        tip_lines.append("최근 대화:\n" + "\n".join(recents))
    role = card.get("role") or {}
    if role:   # 역할·전문 주제(ISSUE-118) — 줄에는 꼬리표 아이콘만, 풍선 도움말에 전체
        tip_lines.append(f"역할: {role.get('role', '')}" + (f" · 전문: {', '.join(role.get('topics') or [])}" if role.get("topics") else ""))
    q_rows = [r for r in (queue_rows or ()) if isinstance(r, dict)]
    q_count = len(q_rows)
    q_paused = (key == "stopped") and q_count > 0
    q_color = ("#e6a23c" if q_paused else "#9ec5ff") if q_count else ""
    q_sig_items = []
    if q_count:
        q_lines = []
        for idx, r in enumerate(q_rows, start=1):
            no = int(r.get("no") or idx)
            snippet = " ".join(str(r.get("short") or r.get("full") or r.get("text") or "").split())[:40]
            q_sig_items.append((str(r.get("tid") or ""), no, snippet))
            if snippet:
                q_lines.append(f"{no}. {snippet}")
        if q_lines:
            tip_lines.append("다음 차례:\n" + "\n".join(q_lines))
        else:
            tip_lines.append(f"다음 차례: +{q_count}")
        if q_paused:
            tip_lines.append("풀리면 이어서 보냄 · 오른쪽 클릭으로 옮기기")
    tag = str(role.get("tag") or "")
    tag_icon = (_TAG_ICON_RE.match(tag) or [""])[0]
    tooltip = "\n".join(tip_lines)
    sig = (text, key, color, who, task, hour, tag_icon, tooltip, q_count, q_paused, q_color, tuple(q_sig_items))
    return {"text": text, "kind": key, "icon": icon, "label": label, "color": color, "name": who, "task": task, "hour": hour,
            "tag": tag_icon, "tooltip": tooltip,
            "queue_count": q_count, "queue_paused": q_paused, "queue_color": q_color, "queue_rows": q_rows,
            "sig": sig}


def _emit_signal(manager, issue: int, text: str) -> None:
    """매니저의 confirm_signal 이 있으면 호출한다(ISSUE-150, 가짜 매니저 시험 안전)."""
    fn = getattr(manager, "confirm_signal", None)
    if callable(fn):
        fn(issue, text)


def _todos_by_key(todos: list[dict] | None) -> dict[str, list[dict]]:
    by_key: dict[str, list[dict]] = {}
    for r in todos or ():
        k = r.get("key")
        if k:
            by_key.setdefault(k, []).append(r)
    return by_key


def group_summary(cards: list[dict], todos: list[dict] | None = None,
                  todos_by_key: dict[str, list[dict]] | None = None) -> str:
    """접힌 그룹 제목에 쓸 요약: 'n  ✍1 🔍2 💤18' 꼴(KIND 순서, 0 아닌 것만)."""
    by_key = todos_by_key if todos_by_key is not None else (_todos_by_key(todos) if todos else {})
    counts = {k: 0 for k in KIND}
    for card in cards:
        counts[card_line(card, by_key.get(card.get("key")))["kind"]] += 1
    icons = " ".join(f"{icon}{counts[k]}" for k, (icon, _, _) in KIND.items() if counts[k])
    return f"{len(cards)}  {icons}" if icons else str(len(cards))


def count_line(groups: list[dict]) -> str:
    """띠 맨 위 숫자 줄: 미분류 그룹을 빼고 open 카드의 run/ask/done 수(ISSUE-183)."""
    counts = {"run": 0, "ask": 0, "done": 0}
    for group in groups or ():
        if group.get("name") == "미분류":
            continue
        for card in group.get("cards", ()):
            if card.get("open") and card.get("kind") in counts:
                counts[card["kind"]] += 1
    return f"일함 {counts['run']} · 기다림 {counts['ask']} · 쉼 {counts['done']}"


def failure_lines(items: list[dict]) -> list[dict]:
    """failure_watch.active() 목록을 기능별로 묶어 최대 3줄로 만든다(ISSUE-183)."""
    grouped: dict[tuple[str, str], dict] = {}   # 까닭이 다르면 줄도 따로(로그인 풀림 ≠ 이어서 못 함, ISSUE-206)
    stuck: list[dict] = []
    for item in items or ():
        feature = str(item.get("feature") or "실패")
        label = str(item.get("text") or feature)
        if feature == "막힘":   # 까닭이 저마다 달라 한 줄씩, 맨 위에 — 이름이 잘리지 않게 앞에(ISSUE-202)
            names = [str(n) for n in item.get("names") or ()]
            stuck.append({"feature": feature, "label": label, "count": 1, "names": names, "ids": [item.get("id")],
                          "text": f"🧱 {', '.join(names)} — {label}"})
            continue
        row = grouped.setdefault((feature, label), {"feature": feature, "label": label, "count": 0, "names": [], "ids": []})
        row["count"] += int(item.get("count") or 1)
        for name in item.get("names") or ():
            clean = str(name).strip()
            if clean and clean not in row["names"]:
                row["names"].append(clean)
        item_id = item.get("id")
        if item_id and item_id not in row["ids"]:
            row["ids"].append(item_id)
    rows = stuck + list(grouped.values())
    result = []
    for row in rows[:3]:
        if row["feature"] == "막힘":
            result.append(row)
            continue
        names = row["names"]
        who = ", ".join(names[:3]) + (f" 외 {len(names) - 3}" if len(names) > 3 else "")   # 띠 폭 240 에서 잘리지 않게
        row["text"] = f"! {row['label']} {row['count']}" + (f" — {who}" if who else "")
        result.append(row)
    if len(rows) > 3:
        result[-1]["text"] += f" … 외 {len(rows) - 3}"
    return result


ASK_LIMIT = 14   # 끝난 답의 할 일까지 보여 11줄쯤 된다 — 8이면 셋이 "외 3"에 다시 숨는다(ISSUE-246)
ASSIGN_TODO_LIMIT = 3


def short_todo(text: str) -> str:
    """'T175 (선생님 요청 2026-12-23) 우…' 처럼 좁은 줄을 다 차지하는 날짜 괄호는 줄에서만 뺀다(풍선에는 그대로)."""
    out = " ".join(re.sub(r"\([^()]*\d{4}-\d{2}-\d{2}[^()]*\)", " ", text).split())
    return out or text


def assign_sending_rows(state: dict | None = None, manager=None) -> list[dict]:
    """지금 보내는 중인 일 목록을 띠 한 줄 형태로 돌려준다(ISSUE-185)."""
    raw: list[dict] = []
    fn = getattr(manager, "assign_sending_rows", None) if manager is not None else None
    if callable(fn):
        raw = [r for r in (fn() or ()) if isinstance(r, dict)]
    elif isinstance(state, dict) and isinstance(state.get("assign_sending"), list):
        raw = [r for r in state["assign_sending"] if isinstance(r, dict)]
    elif manager is not None:
        for job in getattr(manager, "_assign_queue", ()) or ():
            if isinstance(job, dict):
                raw.append(job)
        for job in (getattr(manager, "_assign_queue_urls", None) or {}).values():
            if isinstance(job, dict):
                raw.append(job)
    out: list[dict] = []
    for item in raw:
        name = short_name(item.get("name") or item.get("who") or "")
        title = " ".join(str(item.get("title") or item.get("raw_message") or item.get("message") or "").split())[:20]
        body = " ".join(x for x in (name, title) if x)
        if not body:
            continue
        text = f"→ {body} (보내는 중)"
        group = str(item.get("group") or "").strip()
        tip = " · ".join(x for x in (text, group) if x)
        out.append({"name": name, "title": title, "group": group, "text": text, "tooltip": tip})
    return out


def assign_todo_rows(state: dict | None = None, todo_items: dict | None = None,
                     unassigned: list[dict] | None = None, *, limit: int = ASSIGN_TODO_LIMIT) -> list[dict]:
    """'줄 일' 최대 limit 줄: todo_items(state=='todo') 먼저, 그다음 배경에서 셈한 안 잡은 일(ISSUE-185)."""
    max_rows = max(0, int(limit))
    if max_rows == 0:
        return []
    st = state if isinstance(state, dict) else {}
    rows: list[dict] = []
    seen_prefills: set[str] = set()

    # 1) todo_items (state == 'todo')
    src_todos: list[dict] = []
    if isinstance(todo_items, dict):
        src_todos = [v for v in todo_items.values() if isinstance(v, dict)]
    elif isinstance(st.get("todo_items"), dict):
        src_todos = [v for v in st["todo_items"].values() if isinstance(v, dict)]
    elif isinstance(st.get("todos"), list):
        src_todos = [v for v in st["todos"] if isinstance(v, dict)]

    chain_ids = {str(r.get("id") or "") for r in (st.get("chains") or []) if isinstance(r, dict)}
    for item in src_todos:
        if len(rows) >= max_rows:
            return rows
        if str(item.get("state") or "todo") != "todo":
            continue
        if str(item.get("queue_sid") or "").strip():
            continue
        if item.get("after") or str(item.get("id") or "") in chain_ids:   # 잇기는 따로 보임(ISSUE-198)
            continue
        text = " ".join(str(item.get("text") or "").split())
        if not text:
            continue
        group = str(item.get("group") or "").strip()
        whole = str(item.get("full") or text).strip()
        prefill = f"{group} {whole}" if (group and not whole.startswith(group)) else whole
        if prefill in seen_prefills:
            continue
        seen_prefills.add(prefill)
        label = f"· {short_todo(text)[:40]}"
        tip = " · ".join(x for x in ("적어 둔 일", group, text) if x)
        rows.append({
            "source": "todo",
            "group": group,
            "no": "",
            "text": label,
            "prefill": prefill,
            "tooltip": tip,
        })

    # 2) 저장소 작업표의 안 잡은 일 (배경에서 미리 셈해 둔 것만 사용 — task_tab_rows 호출 금지)
    src_unassigned = unassigned if unassigned is not None else st.get("unassigned_tasks")
    for item in src_unassigned or ():
        if len(rows) >= max_rows:
            return rows
        if not isinstance(item, dict):
            continue
        group = str(item.get("group") or "").strip()
        no = str(item.get("no") or "").strip()
        title = " ".join(str(item.get("title") or item.get("assign_title") or item.get("text") or "").split())
        body = " ".join(x for x in (no, title) if x)
        if not body:
            continue
        prefill = f"{group} {body}" if (group and not body.startswith(group)) else body
        if prefill in seen_prefills:
            continue
        seen_prefills.add(prefill)
        label = f"· {body[:26]}"
        tip = " · ".join(x for x in ("안 잡은 일", group, body) if x)
        rows.append({
            "source": "unassigned",
            "group": group,
            "no": no,
            "text": label,
            "prefill": prefill,
            "tooltip": tip,
        })
    return rows


def chain_rows(state: dict | None) -> list[dict]:
    """걸어 둔 잇기를 `⏳167→163 검토해 줘` 줄로(ISSUE-198). 모양은 매니저 `chain_rows()` 와 같다."""
    out = []
    for item in (state or {}).get("chains") or ():
        if not isinstance(item, dict) or not str(item.get("id") or ""):
            continue
        before = str(item.get("after_name") or item.get("after") or "앞 계정")
        body = " ".join(str(item.get("text") or "").split())
        target = body if item.get("to") else f"쉬는 계정 {body}"   # 뒤 계정 이름은 글 맨 앞에 이미 있음
        ready = bool(item.get("ready"))
        at = item.get("at")
        when = time.strftime("%m-%d %H:%M", time.localtime(at)) if isinstance(at, (int, float)) and at else ""
        head = f"{before} 의 답이 끝남 — 쉬는 계정이 생기면 보냄" if ready else f"{before} 의 다음 답이 끝나면 보냄"
        out.append({
            "id": str(item["id"]),
            "text": f"⏳쉬는 계정 기다림: {body}" if ready else f"⏳{before}→{target}",
            "tooltip": "\n".join(x for x in (head, body, f"건 시각 {when}" if when else "", "누르면 뺄 수 있음") if x),
        })
    return out


def ask_rows(groups: list[dict] | None, waiting=(), snoozed=(), since: dict | None = None,
             *, now: float | None = None, limit: int = ASK_LIMIT) -> tuple[list[dict], int]:
    """열린 창의 kind=='ask' 카드(미분류 제외)를 오래 기다린 순으로 돌려준다(ISSUE-184).

    보내려고 기다리는(`waiting`) 줄은 '↑ …' 로 맨 아래, `snoozed` 로 숨긴 줄은 뺀다.
    반환값은 (보여 줄 최대 limit 줄, 그 밖에 더 있는 수).
    """
    waiting_set = {str(u).strip() for u in (waiting or ()) if str(u or "").strip()}
    if isinstance(snoozed, dict):
        cur_now = time.time() if now is None else float(now)
        snoozed_set = {str(u).strip() for u, until in snoozed.items() if str(u or "").strip() and float(until) > cur_now}
    else:
        snoozed_set = {str(u).strip() for u in (snoozed or ()) if str(u or "").strip()}
    since_map = since or {}
    collected: list[tuple[int, float, int, dict]] = []
    idx = 0
    for group in groups or ():
        g_name = str(group.get("name") or "")
        if g_name == "미분류":
            continue
        for card in group.get("cards", ()):
            if not (card.get("kind") == "ask" or card.get("mine")) or not card.get("open") or card.get("old"):   # 오래된 물음은 할 일에서 한 줄로
                continue
            if card.get("put_away"):   # 카드에서 [했음]을 누른 답(ISSUE-246)
                continue
            url = str(card.get("chat_url") or "").strip()
            if url and url in snoozed_set:
                continue
            is_waiting = bool(url and url in waiting_set)
            who = short_name(card.get("worker") or card.get("name", ""))
            ask_text = str(card.get("ask_text") or "").strip()
            chat_title = str(card.get("chat_title") or "").strip()
            job = str((card.get("job") or {}).get("name") or "")
            snippet = " ".join((str(card.get("ask_short") or "") or ask_text or job or chat_title).split())[:60]
            prefix = "↑" if is_waiting else "?"
            text = f"{prefix} " + " ".join(x for x in (who, snippet) if x)
            since_val = since_map.get(url) if url in since_map else (since_map.get(card.get("key")) if not url else None)
            try:
                since_num = float(since_val) if since_val is not None else float("inf")
            except (TypeError, ValueError):
                since_num = float("inf")
            tip_lines = [" · ".join(x for x in (text, g_name) if x)]
            if ask_text:
                tip_lines.append(f"물음: {ask_text}")
            if chat_title and chat_title != ask_text:
                tip_lines.append(f"대화: {chat_title}")
            if is_waiting:
                tip_lines.append("보내는 중(기다림)")
            row = {
                "url": url,
                "hwnd": int(card.get("hwnd") or 0),
                "key": str(card.get("key") or ""),
                "name": who,
                "group": g_name,
                "title": chat_title,
                "ask_text": ask_text,
                "snippet": snippet,
                "mine": list(card.get("mine") or ()),
                "since": 0.0 if since_num == float("inf") else since_num,
                "waiting": is_waiting,
                "text": text,
                "tooltip": "\n".join(tip_lines),
            }
            collected.append((1 if is_waiting else 0, since_num, idx, row))
            idx += 1
    collected.sort(key=lambda item: (item[0], item[1], item[2]))
    all_rows = [item[3] for item in collected]
    shown = all_rows[:max(0, int(limit))]
    return shown, max(0, len(all_rows) - len(shown))


def find_resume_row(state: dict) -> dict | None:
    """state['todo'] 에서 소진됐다 풀린 계정(resume_all) 줄을 찾는다(ISSUE-184)."""
    for row in state.get("todo") or ():
        if isinstance(row, dict) and row.get("resume_all"):
            return row
    return None


def step_group(names: list[str], current: str | None, step: int) -> str | None:
    """그룹 목록에서 step 만큼 앞뒤 이동(끝에서는 빙 돎). 목록이 비면 None, current 가 없으면 첫 이름."""
    if not names:
        return None
    if current is None or current not in names:
        return names[0]
    return names[(names.index(current) + step) % len(names)]


HOTKEY_LABELS = {
    "show": "작업 시간 보기",
    "toggle": "지금 창 작업 시작/멈춤",
    "sidebar": "오른쪽 세로 띠 보이기/숨기기",
    "sidebar_view": "전체보기 / 그룹별보기",
    "sidebar_next": "다음 그룹 / 한 화면 아래",
    "sidebar_prev": "이전 그룹 / 한 화면 위",
    "code_run": "마지막 답 코드 블록 실행",
    "shell_result": "명령 창 결과를 대화에 넣기",
    "app_switch": "매니저 앞으로",
    **{f"shell_{i}": f"명령 창 폴더 {i} 열기" for i in range(1, 10)},
    "shell_list": "명령 창 번호표 보기",
    "report": "문제 신고",
    "close_paused": "일 안 하는 창 골라 닫기",
    "close_front": "지금 보는 크롬 창 닫기",
    "answer": "맨 위 물음 답 카드 열기",
    "assign": "한 줄로 일 주기 카드 열기",
    "trial": "이 할 일을 반중력에 맡기기",
    "review": "같은 그룹 노는 계정에 MR 검토 맡기기",
    "library": "담당·스킬 찾기",
}


def memory_button_text(waiting: int, percent: int, rest: str, suffix: str = "", collapsed: bool = False) -> tuple[str, str]:
    """메모리 자리 대기 중에는 남은 수와 닫기 동작을 세로 띠 단추에 보인다(ISSUE-300)."""
    if waiting:
        label = f"▶ 메모리 자리 기다림 · 남은 {waiting}개 — 🧹 일 안 하는 창 닫기"
        return (f"▶{waiting}" if collapsed else label), label
    return (f"🧠 {percent}%" if collapsed else f"🧠 메모리 {percent}% — {rest}{suffix}"), f"메모리 {percent}% — {rest}"


def _display_hotkey(key: str) -> str:
    key = re.sub(r"(?i)\brctrl\b", "오른쪽 Ctrl", key)
    key = re.sub(r"(?i)\brshift\b", "오른쪽 Shift", key)
    return re.sub(r"(?i)\bhanja\b", "한자", key)


def hotkey_sheet_lines(hotkeys: dict, shell_folders: list[str] | None = None) -> list[str]:
    """Alt 단축키 안내 창에 띄울 줄 목록. 빈 값은 빼고, slot_0~8 은 한 줄로 묶는다.
    shell_folders 를 주면 정한 폴더만 그 이름으로(ISSUE-189)."""
    hotkeys = hotkeys or {}
    lines = []
    for name, label in HOTKEY_LABELS.items():
        key = str(hotkeys.get(name) or "").strip()
        if re.fullmatch(r"shell_\d", name) and shell_folders is not None:
            no = int(name[6:])
            folder = shell_folders[no - 1] if no <= len(shell_folders) else ""
            if not folder:
                continue
            first = folder.split(";")[0].strip().rstrip("\\/")
            label = "명령 창: " + re.split(r"[\\/]", first)[-1]
        if key:
            lines.append(f"{_display_hotkey(key)}  {label}")
    if any(str(hotkeys.get(f"slot_{i}") or "").strip() for i in range(9)):
        lines.append("Alt+Shift+0~8  맨 앞 창을 칸으로")
    lines.append("휠(띠 위)  위아래로 넘기기")
    lines.append("그룹 제목 누르기  그 그룹만 보기")
    return lines


class AltHold:
    """Alt 만 delay 초 이상 눌렸을 때만 True. 다른 키를 함께 누르면 그 번 누름에선 False."""
    def __init__(self, delay: float = 0.7):
        self.delay = delay
        self._down_at: float | None = None
        self._tainted = False

    def update(self, alt_down: bool, other_down: bool, now: float) -> bool:
        if not alt_down:
            self._down_at = None
            self._tainted = False
            return False
        if self._down_at is None:
            self._down_at = now
            self._tainted = bool(other_down)
            return False
        if other_down:
            self._tainted = True
            return False
        if self._tainted:
            return False
        return (now - self._down_at) >= self.delay - 1e-9


_ALT_VKS = (0x12, 0xA4, 0xA5)
_OTHER_VKS = tuple(vk for vk in range(0x08, 0xFF) if vk not in _ALT_VKS)


_MODIFIER_VKS = {0x10, 0x11, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3}   # Shift·Ctrl·Win — 오래 눌러도 사람이 누른 것


class StuckKeys:
    """아무도 안 누르는데 늘 '눌림'으로 나오는 키를 뺀다(ISSUE-214). 어떤 PC 는 한/영(0x15)·0x40 이 늘 눌린 것으로 나와
    '다른 키도 누름'으로 보고 안내·번호표가 한 번도 안 떴다. 3초 넘게 눌린 채인 키는 없는 것으로 친다."""
    AFTER = 3.0

    def __init__(self):
        self._since: dict[int, float] = {}

    def pressed(self, down: set[int], now: float) -> set[int]:
        """down 가운데 정말 누른 것."""
        self._since = {vk: self._since.get(vk, now) for vk in down}
        return {vk for vk, at in self._since.items() if vk in _MODIFIER_VKS or now - at < self.AFTER}


_stuck_keys = StuckKeys()


def _key_state():
    """GetAsyncKeyState. PyDLL 은 파이썬 자리를 쥔 채 부른다 — 240번 부를 때마다 놓았다 잡느라 화면이 밀렸다(ISSUE-252)."""
    global _quick_get
    if _quick_get is None:
        get = ctypes.PyDLL("user32").GetAsyncKeyState
        get.argtypes, get.restype = [ctypes.c_int], ctypes.c_short
        _quick_get = get
    return _quick_get


_quick_get = None


def _keys_pressed() -> set[int]:
    get = _key_state()
    return _stuck_keys.pressed({vk for vk in _OTHER_VKS if get(vk) & 0x8000}, time.monotonic())


def _win_alt_state() -> tuple[bool, bool]:
    if not hasattr(ctypes, "windll"):
        return False, False
    return bool(_key_state()(0x12) & 0x8000), bool(_keys_pressed())


_CTRL_ALT_VKS = (*_ALT_VKS, 0x11, 0xA2, 0xA3)
_BESIDE_CTRL_ALT_VKS = tuple(vk for vk in range(0x08, 0xFF) if vk not in _CTRL_ALT_VKS)


def _win_ctrl_alt_state() -> tuple[bool, bool]:
    """(Ctrl 과 Alt 를 함께 누름, 다른 키도 누름)."""
    if not hasattr(ctypes, "windll"):
        return False, False
    get = _key_state()
    if not (get(0x12) & 0x8000 and get(0x11) & 0x8000):
        return False, False
    return True, not _keys_pressed().isdisjoint(_BESIDE_CTRL_ALT_VKS)


def ctrl_alt_sheet_html(rows: list[tuple[int, str, bool]], hotkeys: dict) -> str:
    """Ctrl+Alt 를 누르고 있을 때: 번호 → 명령 창 폴더(크게), 그 아래 다른 Ctrl+Alt 단축키(작게) (ISSUE-192).
    rows = (번호, 폴더 이름, 이 PC 에 있나)."""
    hotkeys = hotkeys or {}
    out = ["<div style='color:#9ec5ff;font-size:13px'><b>Ctrl + Alt + 번호 → 명령 창</b></div>"]
    for no, name, here in rows:
        key = str(hotkeys.get(f"shell_{no}") or "").strip()
        if not key:
            continue
        short = re.sub(r"(?i)^ctrl\+alt\+", "", key)
        gone = "" if here else " <span style='color:#ff9c9c;font-size:12px'>이 PC 에 없음 — 누르면 고르기</span>"
        out.append(f"<div style='font-size:20px'><b style='color:#ffd479'>{html.escape(short)}</b>&nbsp;&nbsp;"
                   f"{html.escape(name)}{gone}</div>")
    if len(out) == 1:
        out.append("<div>정한 폴더가 없습니다 — Ctrl+Alt+1 을 누르면 고릅니다</div>")
    rest = []
    for name, label in HOTKEY_LABELS.items():
        m = re.fullmatch(r"(?i)ctrl\+alt\+(.+)", str(hotkeys.get(name) or "").strip())
        if m and not re.fullmatch(r"shell_\d", name):
            rest.append(f"<b>{html.escape(m.group(1))}</b> {html.escape(label)}")
    if rest:
        out.append("<div style='color:#aab6c4;font-size:12px;margin-top:6px'>" + "<br>".join(rest) + "</div>")
    return "".join(out)


class FolderSheet(QLabel):
    """Ctrl+Alt 를 누르고 있는 동안(또는 Ctrl+Alt+0 뒤 6초) 마우스 옆에 뜨는 번호표. 포커스를 뺏지 않는다(ISSUE-192)."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setStyleSheet("QLabel { background:#202833; color:#f0f0f0; border:1px solid #5a6a80; padding:12px 18px; }")
        self.pinned = QTimer(self)   # Ctrl+Alt+0 으로 띄웠을 때
        self.pinned.setSingleShot(True)
        self.pinned.timeout.connect(self.hide)

    def show_html(self, text: str, seconds: float = 0) -> None:
        self.setText(text)
        self.adjustSize()
        pos = QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left() + 4, min(pos.x() + 18, area.right() - self.width() - 4))
        y = max(area.top() + 4, min(pos.y() + 18, area.bottom() - self.height() - 4))
        self.move(x, y)
        self.show()
        self.raise_()
        if seconds:
            self.pinned.start(int(seconds * 1000))


class HotkeySheet(QWidget):
    """Alt 를 0.7초 이상 누르고 있을 때 포커스를 뺏지 않고 뜨는 단축키 안내 창."""
    def __init__(self, manager, side_bar=None, settings: QSettings | None = None, key_reader=None):
        flags = (Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowStaysOnTopHint)
        super().__init__(None, flags)
        self.manager = manager
        self.side_bar = side_bar
        self.settings = settings or QSettings("MySkills", "ChromeProfilesSideBar")
        self._key_reader = key_reader or _win_alt_state
        self.enabled = self.settings.value("alt_sheet", True, type=bool)
        self.hold = AltHold(0.7)
        self.folder_hold = AltHold(0.35)   # Ctrl+Alt 를 잠깐 누르고 있으면 번호표(ISSUE-192)
        self.folder_sheet = FolderSheet()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("QWidget { background:#202833; color:#e6e8eb; border:1px solid #5a6a80; }")
        box = QVBoxLayout(self); box.setContentsMargins(12, 10, 12, 10); box.setSpacing(4)
        title = QLabel("크롬 프로필 단축키")
        title.setStyleSheet("font-weight:bold; color:#9ec5ff; font-size:12px; border:0;")
        box.addWidget(title)
        self.body = QLabel()
        self.body.setStyleSheet("color:#e6e8eb; font-size:12px; border:0;")
        box.addWidget(self.body)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        if QGuiApplication.platformName() != "offscreen":
            self.timer.start(100)

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.hold.update(False, False, 0.0)
            self.hide()
            self.folder_sheet.hide()

    def show_sheet(self):
        cfg = getattr(self.manager, "cfg", None) or {}
        hotkeys = cfg.get("hotkeys", {})
        self.body.setText("\n".join(hotkey_sheet_lines(hotkeys, cfg.get("shell_folders") or [])))
        self.adjustSize()
        screen = self.side_bar.target_screen() if self.side_bar else QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        if self.side_bar and self.side_bar.isVisible():
            sb_geo = self.side_bar.geometry()
            x = sb_geo.left() - self.width() - 8
            y = sb_geo.top() + 8
        else:
            x = avail.right() - self.width() - 12
            y = avail.top() + 12
        x = max(avail.left() + 4, min(x, avail.right() - self.width() - 4))
        y = max(avail.top() + 4, min(y, avail.bottom() - self.height() - 4))
        self.move(x, y)
        self.show()
        self.raise_()

    def show_folders(self, seconds: float = 0) -> None:
        rows = getattr(self.manager, "shell_folder_rows", lambda: [])()
        hotkeys = (getattr(self.manager, "cfg", None) or {}).get("hotkeys", {})
        self.folder_sheet.show_html(ctrl_alt_sheet_html(rows, hotkeys), seconds)

    def poll_folders(self, now: float, state: tuple[bool, bool]) -> None:
        if self.folder_hold.update(*state, now):
            if not self.folder_sheet.isVisible():
                self.show_folders()
                _emit_signal(self.manager, 192, "Ctrl+Alt 번호표 띄움")
        elif self.folder_sheet.isVisible() and not self.folder_sheet.pinned.isActive():
            self.folder_sheet.hide()

    def _poll(self, now: float | None = None, key_state: tuple[bool, bool] | None = None):
        if not self.enabled:
            if self.isVisible():
                self.hide()
            self.hold.update(False, False, 0.0)
            return
        if key_state is None:
            self.poll_folders(time.monotonic(), _win_ctrl_alt_state())
        alt_down, other_down = key_state if key_state is not None else self._key_reader()
        should_show = self.hold.update(alt_down, other_down, now if now is not None else time.monotonic())
        if should_show:
            if not self.isVisible():
                self.show_sheet()
        elif self.isVisible():
            self.hide()


class GroupHeader(QPushButton):
    def __init__(self, name: str, opened: bool, summary: str, callback: Callable[[], None]):
        super().__init__()
        self.group_name = name
        self.opened = opened
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setText(f"▾ {name}" if opened else f"▸ {name}  {summary}")
        self.setToolTip(f"{name} ({summary})" if summary else name)
        self.setStyleSheet(
            "QPushButton { text-align:left; font-weight:bold; color:#aab6c4; background:transparent;"
            " border:0; padding:3px 4px; } QPushButton:hover { background:#2a303a; }"
        )
        self.clicked.connect(lambda _=False: callback())


def _group_open_hwnds(manager, name: str, keys: list[str] | None = None) -> list[int] | None:
    if hasattr(manager, "work_windows"):
        return manager.work_windows(f"group:{name}")
    if hasattr(manager, "windows") and hasattr(manager, "group_profile_keys"):
        key_set = set(manager.group_profile_keys(name) if keys is None else keys)
        return [h for h, st in manager.windows.items() if st.get("key") in key_set]
    return None


def add_group_window_actions(menu: QMenu, manager, name: str) -> bool:
    """그룹 열기·열고 최근 대화로·창 모두 닫기 메뉴 항목을 붙인다."""
    has_keys = hasattr(manager, "group_profile_keys")
    has_open = has_keys and hasattr(manager, "open_profiles")
    has_recent = has_keys and hasattr(manager, "open_and_enter_recent")
    has_close = hasattr(manager, "confirm_close") and (
        hasattr(manager, "work_windows") or (has_keys and hasattr(manager, "windows"))
    )
    if not (has_open or has_recent or has_close):
        return False
    keys = manager.group_profile_keys(name) if has_keys else []
    if has_open:
        act = menu.addAction(
            f"▶ 그룹 열기 ({len(keys)}개)",
            lambda _=False, ks=keys: manager.open_profiles(ks),
        )
        act.setEnabled(bool(keys))
    if has_recent:
        act = menu.addAction(
            f"▶ 그룹 열고 최근 대화로 ({len(keys)}개)",
            lambda _=False, ks=keys: manager.open_and_enter_recent(ks),
        )
        act.setEnabled(bool(keys))
    if has_close:
        hwnds = _group_open_hwnds(manager, name, keys) or []
        act = menu.addAction(
            f"✕ 그룹 창 모두 닫기 ({len(hwnds)}개)",
            lambda _=False, hs=hwnds, n=name: manager.confirm_close(hs, f"'{n}' 그룹의 창"),
        )
        act.setEnabled(bool(hwnds))
    return True


NOW_COLOR = {"run": "#9ec5ff", "ask": "#f0a35e", "next": "#c9a6f5", "check": "#e6d27a", "hold": "#b9c4d0"}


class NowLine(QLabel):
    """그룹 제목과 계정 줄 사이의 '지금 하는 일' 한 줄(두 줄까지 접힘, ISSUE-232). 누르면 그 창."""
    def __init__(self, row: dict, callback):
        name, who = html.escape(str(row.get("name") or "")), html.escape(str(row.get("who") or ""))
        nos = re.sub(r"([!#])(?=\d)", "\\1\u2060", html.escape(str(row.get("nos") or "")))   # "!" 뒤에서 줄이 갈라지지 않게
        name += f" <nobr><span style='color:#a3adb8;font-size:10px'>{nos}</span></nobr>" if nos else ""
        name += f" <span style='color:#7f8993;font-size:10px'>{row['since']} 기준</span>" if row.get("since") else ""
        body = f"<b>{who}</b> {name}" if who else html.escape(str(row.get("text") or ""))
        super().__init__(f"{row.get('icon', '')} {body}")
        self.row = row
        self._callback = callback if row.get("key") else None
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setMinimumWidth(0)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)   # 새 정책에는 이 표시가 없다 — 두 줄로 접힐 때 높이를 폭에 맞춘다
        self.setSizePolicy(policy)
        self.setWordWrap(True)
        self.setToolTip(str(row.get("tip") or ""))
        self.setStyleSheet(f"color:{NOW_COLOR.get(row.get('state'), '#89939e')}; padding:1px 4px 1px 10px;")
        if self._callback:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if self._callback and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._callback({"key": self.row["key"], "hwnd": self.row.get("hwnd") or 0})
        super().mouseReleaseEvent(event)


class CardRow(QFrame):
    def __init__(self, info: dict, profile_icon, callback, collapsed: bool = False,
                 key: str = "", group_name: str = "", side_bar=None, is_open: bool = True):
        super().__init__()
        self.card_key = key or ""
        self.group_name = group_name or ""
        self._side_bar = side_bar
        self._press_pos: QPoint | None = None
        self._drag_started = False
        self.setToolTip(("창 켜짐" if is_open else "창 꺼짐 — 누르면 엶") + "\n" + info["tooltip"])
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._base_style = f"QFrame {{ border-left:4px solid {info['color']}; }} QLabel {{ border:0; }}"
        self._drag_style = f"QFrame {{ border-left:4px solid {info['color']}; background:#2f3a4a; }} QLabel {{ border:0; }}"
        self.setStyleSheet(self._base_style)
        row = QHBoxLayout(self); row.setContentsMargins(4, 2, 2, 2); row.setSpacing(3)
        if profile_icon and not profile_icon.isNull():
            avatar = QLabel(); avatar.setPixmap(profile_icon.pixmap(22, 22)); avatar.setFixedSize(24, 24); row.addWidget(avatar)
        px = int(getattr(side_bar, "font_px", 0) or 12)
        icon = QLabel(info["icon"]); icon.setFixedWidth(max(22, round(px * 1.5))); row.addWidget(icon)
        self.queue_badge: QLabel | None = None
        self.row_sig = info.get("sig")
        if not collapsed:
            self.window_mark = QLabel("●" if is_open else "○")   # 창이 켜져 있나(ISSUE-193)
            self.window_mark.setStyleSheet(f"color:{'#6fdc8c' if is_open else '#5c6570'}; font-size:10px;")
            self.window_mark.setFixedWidth(11); row.addWidget(self.window_mark)
            dim = "" if is_open else "color:#8b949e;"
            name = QLabel(info["name"]); name.setFixedWidth(round(px * 3.6)); name.setStyleSheet(dim); row.addWidget(name)
            if info.get("tag"):   # 역할 꼬리표 아이콘(🔍 검토·합치기 전담, 🧊 3D …, ISSUE-118)
                tag = QLabel(info["tag"]); tag.setFixedWidth(max(16, round(px * 1.4))); row.addWidget(tag)
            if info.get("hour"):   # 멈춘 것: 풀리는 시각만 작게(ISSUE-132)
                hour = QLabel(info["hour"]); hour.setStyleSheet("color:#a3adb8;font-size:10px"); row.addWidget(hour)
            title = ElidedLabel(info["task"]); title.setMinimumWidth(0); title.setStyleSheet(dim)
            title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            row.addWidget(title, 1)
            q_count = int(info.get("queue_count") or 0)
            if q_count > 0:
                badge = QLabel(f"+{q_count}")
                badge.setObjectName("queueBadge")
                badge.setStyleSheet(
                    f"color:{info.get('queue_color') or '#9ec5ff'}; font-weight:bold; font-size:10px; padding:0 2px;"
                )
                row.addWidget(badge)
                self.queue_badge = badge
        self._callback = callback

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._drag_started = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._press_pos is not None
                and (event.buttons() & Qt.MouseButton.LeftButton)
                and self._side_bar is not None
                and self.card_key
                and self._side_bar.can_drag_cards()):
            pos = event.position().toPoint()
            if not self._drag_started:
                dist = (pos - self._press_pos).manhattanLength()
                if dist >= QApplication.startDragDistance():
                    self._drag_started = True
                    self._side_bar._begin_card_drag(self)
            if self._drag_started:
                self._side_bar._update_card_drag(self.mapToGlobal(pos))
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            was_press = self._press_pos is not None
            was_drag = self._drag_started
            self._press_pos = None
            self._drag_started = False
            if was_drag and self._side_bar is not None:
                self._side_bar._finish_card_drag(self, self.mapToGlobal(event.position().toPoint()))
                event.accept()
                return
            if was_press:
                self._callback()
        super().mouseReleaseEvent(event)


class ElidedLabel(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.full_text = text

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(0)   # 제목 길이만큼 줄이 넓어져 띠 밖으로 밀리지 않게(ISSUE-193)
        return hint

    def _fit(self):
        self.ensurePolished()   # 띠에서 물려받은 글자 크기가 먼저 들어와야 폭을 맞게 잼
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, max(0, self.width() - 2)))

    def resizeEvent(self, event):
        self._fit()
        super().resizeEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.FontChange:   # 띠 글자 크기는 스타일로 늦게 들어온다
            self._fit()
        super().changeEvent(event)


def visible_todos(state: dict, limit: int = 6) -> tuple[list[dict], int]:
    rows = state.get("todo") or []
    total = len(rows)
    rows = rows[:limit]
    return rows, max(0, total - len(rows))


def appbar_width(collapsed: bool, width: int = EXPANDED_WIDTH) -> int:
    return COLLAPSED_WIDTH if collapsed else width


def band_look(system_pt: float, font_pt: int = 0, width: int = 0) -> tuple[float, int]:
    """띠 글자(pt)와 폭. 0 이면 알아서 — 윈도우 글자가 큰 PC 는 글자를 11pt 까지만 키우고 폭을 넓힌다(ISSUE-193)."""
    system_pt = system_pt if system_pt > 0 else 9.0
    pt = min(FONT_MAX, max(FONT_MIN, font_pt)) if font_pt else min(system_pt, FONT_AUTO_MAX)
    auto_width = EXPANDED_WIDTH if system_pt <= 10 else 320
    return pt, (min(WIDTH_MAX, max(WIDTH_MIN, width)) if width else auto_width)


class AppBar:
    """SHAppBarMessage 래퍼. api 인자는 테스트에서 대체할 수 있다."""
    def __init__(self, hwnd: int, api=None, callback_message: int = WM_APP + 71):
        self.hwnd, self.api, self.callback_message = hwnd, api or self._shell_api(), callback_message
        self.registered = False
        self.last_rect = None

    @staticmethod
    def _shell_api():
        from PySide6.QtGui import QGuiApplication
        if not hasattr(ctypes, "windll") or QGuiApplication.platformName() == "offscreen":
            return lambda *_: 0   # 시험(화면 없음)에서 진짜 바탕화면 자리를 잡지 않게
        return ctypes.windll.shell32.SHAppBarMessage

    def _data(self):
        class APPBARDATA(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.wintypes.DWORD), ("hWnd", ctypes.wintypes.HWND),
                        ("uCallbackMessage", ctypes.wintypes.UINT), ("uEdge", ctypes.wintypes.UINT),
                        ("rc", ctypes.wintypes.RECT), ("lParam", ctypes.wintypes.LPARAM)]
        data = APPBARDATA()
        data.cbSize = ctypes.sizeof(APPBARDATA); data.hWnd = self.hwnd
        data.uCallbackMessage = self.callback_message; data.uEdge = ABE_RIGHT
        return data

    def register(self, width: int, height: int, top: int = 0, left: int = 0, right: int | None = None):
        if not self.registered:
            self.api(ABM_NEW, ctypes.byref(self._data())); self.registered = True
            atexit.register(self.remove)
        self.position(width, height, top, left, right)

    def position(self, width: int, height: int, top: int = 0, left: int = 0, right: int | None = None):
        if not self.registered: return
        data = self._data()
        right = right if right is not None else left + width
        data.rc.left, data.rc.top, data.rc.right, data.rc.bottom = right - width, top, right, top + height
        self.api(ABM_QUERYPOS, ctypes.byref(data))
        data.rc.left = data.rc.right - width
        data.rc.bottom = min(data.rc.bottom, top + height)
        self.api(ABM_SETPOS, ctypes.byref(data))
        self.last_rect = (data.rc.left, data.rc.top, data.rc.right, data.rc.bottom)
        return self.last_rect

    def remove(self):
        if self.registered:
            self.api(ABM_REMOVE, ctypes.byref(self._data()))
            self.registered = False


def _foreground_is_ours() -> bool:
    """맨 앞 창이 이 매니저의 창인가. 알 수 없으면 True(손대지 않음)."""
    if not hasattr(ctypes, "windll"):
        return True
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    pid = ctypes.wintypes.DWORD()
    u.GetWindowThreadProcessId(ctypes.c_void_p(u.GetForegroundWindow()), ctypes.byref(pid))
    return pid.value == ctypes.windll.kernel32.GetCurrentProcessId()


def _raise_without_focus(hwnd: int) -> None:
    """맨 위로만 올리고 키보드는 가져오지 않는다 — 다른 창에 치던 Enter 가 '예'로 눌리지 않게."""
    if hasattr(ctypes, "windll"):
        # HWND_TOPMOST, SWP_NOSIZE | NOMOVE | NOACTIVATE | NOOWNERZORDER(매니저 창은 그대로)
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0,
                                          0x0001 | 0x0002 | 0x0010 | 0x0200)


class DialogFronter(QObject):
    """띠·단축키로 부른 확인 창이 다른 창 뒤에 숨으면 띠 옆 맨 위로 옮긴다(ISSUE-196).
    띠는 초점을 안 받는 창이라 거기서 부른 창은 앞으로 나오지 못했다. 창이 새로 뜬 때 한 번만 본다."""
    POLL_MS = 250

    def __init__(self, side_bar, *, find=QApplication.activeModalWidget, is_front=_foreground_is_ours,
                 raise_window=_raise_without_focus):
        super().__init__(side_bar)
        self.side_bar = side_bar
        self._find, self._is_front, self._raise = find, is_front, raise_window
        self._seen = None
        self.timer = QTimer(self)
        self.timer.setInterval(self.POLL_MS)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    def check(self) -> bool:
        dlg = self._find()
        if dlg is None or not dlg.isVisible():
            self._seen = None
            return False
        if dlg is self._seen:
            return False
        self._seen = dlg
        if self._is_front():
            return False
        self.place(dlg)
        self._raise(int(dlg.winId()))
        _emit_signal(self.side_bar.manager, 196, f"뒤에 뜬 확인 창을 앞으로: {dlg.windowTitle()}")
        return True

    def place(self, dlg) -> None:
        avail = self.side_bar.target_screen().availableGeometry()
        frame = dlg.frameGeometry()
        w, h = frame.width(), frame.height()
        if self.side_bar.isVisible():
            band = self.side_bar.frameGeometry()
            x = band.left() - w - 8
            y = QCursor.pos().y() - h // 2 if band.contains(QCursor.pos()) else band.top() + 60
        else:
            x, y = avail.center().x() - w // 2, avail.center().y() - h // 2
        dlg.move(max(avail.left() + 4, min(x, avail.right() - w - 4)),
                 max(avail.top() + 4, min(y, avail.bottom() - h - 4)))


REMOTE_LOOK_CODE = {   # VS Code 대화를 폰에 잇는 PC — 따로 켜는 창이 없다(ISSUE-221)
    "on": ("📱 폰 연결 · 잠들 수 있음", "📱", "#9ec5ff", "VS Code 대화를 폰에서 쓸 수 있지만 PC 가 잠들면 끊깁니다.\n나가기 전에 누르면 VS Code 를 켜 둔 동안 안 잠듭니다."),
    "hold": ("📱 폰 연결 · 안 잠듦", "📱●", "#63b883", "VS Code 를 켜 둔 동안 PC 가 잠들지 않습니다.\n누르면 평소처럼 잠들 수 있게 됩니다."),
}
REMOTE_LOOK = {   # 상태 → (글, 접었을 때, 글자색, 풍선)
    "off": ("📱 원격 켜기", "📱", "#aab6c4", "누르면 폰 Claude 앱 → Code 탭에서 이 PC 에 일을 시킬 수 있고, 켜 둔 동안 PC 가 잠들지 않습니다."),
    "starting": ("📱 원격 켜는 중…", "📱…", "#f0d399", "10초쯤 걸립니다."),
    "ask": ("📱 누르기: 창에서 답 필요", "📱!", "#ffb86b", "원격 명령 창이 처음 한 번 묻고 기다립니다. 답하기 전에는 폰에 안 뜹니다.\n누르면 그 창이 앞에 뜹니다."),
    "on": ("📱 원격 됨 · 잠들 수 있음", "📱", "#9ec5ff", "폰에서 쓸 수 있지만 PC 가 잠들면 끊깁니다. 누르면 켜 둔 동안 안 잠듭니다.\n오른쪽 클릭: 완전히 끄기"),
    "hold": ("📱 원격 켜짐 · 안 잠듦", "📱●", "#63b883", "누르면 PC 가 평소처럼 잠들 수 있게 됩니다(원격은 그대로).\n오른쪽 클릭: 완전히 끄기"),
    "phone": ("📱 폰이 깨움 · 안 잠듦", "📱●", "#63b883", "폰으로 깨워 원격을 켰습니다. Claude 도 키보드·마우스도 60분 동안 안 쓰면 저절로 풀립니다.\n누르면 바로 잠들 수 있게 됩니다(원격은 그대로)."),
}


class SecondClick(QWidget):
    """방금 누른 자리를 두 번 누름 시간만큼 덮는 거의 안 보이는 칸 — 두 번째 누름이 뒤 창으로 새지 않게(ISSUE-250)."""
    def __init__(self, callback):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowOpacity(0.01)
        self._callback = callback
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.hide)

    def wait_at(self, rect: QRect) -> None:
        self.setGeometry(rect); self.show(); self.raise_()
        self.timer.start(QApplication.doubleClickInterval())

    def mousePressEvent(self, event):
        self.timer.stop(); self.hide()
        if event.button() == Qt.MouseButton.LeftButton:
            self._callback()


class _AskRowButton(QPushButton):
    """누르면 대화를 열고, 오른쪽 작은 했음 단추는 따로 처리하는 답 줄."""
    def __init__(self, text: str, did_callback, parent=None, *, show_did=True):
        super().__init__(text, parent)
        self.did_button = QToolButton(self)
        self.did_button.setText("✓")
        self.did_button.setToolTip("끝난 일이면 누르세요 — 새 답이 오면 다시 나옵니다")
        self.did_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.did_button.setStyleSheet("QToolButton { color:#9ed6a6; background:transparent; border:0; padding:0 3px; font-weight:bold; }")
        self.did_button.clicked.connect(did_callback)
        self.did_button.setVisible(show_did)
        self.setStyleSheet(self.styleSheet() + " QPushButton { padding-right:25px; }")
        self._place_did_button()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_did_button()

    def _place_did_button(self):
        self.did_button.setGeometry(max(0, self.width() - 25), 0, 25, self.height())


class SideBar(QWidget):
    def __init__(self, manager, parent=None):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(parent, flags)
        self.manager = manager
        self.settings = QSettings("MySkills", "ChromeProfilesSideBar")
        self.collapsed = self.settings.value("collapsed", False, type=bool)
        mode = self.settings.value("view_mode", "all", type=str)
        self.view_mode = mode if mode in ("all", "group") else "all"
        self.open_group = self.settings.value("open_group", "", type=str) or ""
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._load_look()
        self.layout = QVBoxLayout(self); self.layout.setContentsMargins(5, 5, 5, 5); self.layout.setSpacing(3)
        top_row = QHBoxLayout(); top_row.setContentsMargins(0, 0, 0, 0); top_row.setSpacing(3)
        self.toggle = QPushButton(); self.toggle.setMinimumWidth(0)
        self.toggle.setStyleSheet("padding:5px 2px;")
        self.toggle.clicked.connect(self._toggle_clicked)
        self.view_btn = QPushButton(); self.view_btn.setMinimumWidth(0)
        self.view_btn.setStyleSheet("padding:5px 2px;")
        self.view_btn.clicked.connect(self.toggle_view_mode)
        self.view_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view_btn.customContextMenuRequested.connect(self._show_view_menu)
        self.toggle.installEventFilter(self); self.view_btn.installEventFilter(self)   # 두 번 누르면 매니저(ISSUE-250)
        self._second_click = None
        top_row.addWidget(self.toggle, 1); top_row.addWidget(self.view_btn, 1)
        self.layout.addLayout(top_row)
        self.remote_btn = QPushButton(); self.remote_btn.setMinimumWidth(0)
        self.remote_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.remote_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.remote_btn.customContextMenuRequested.connect(self._show_remote_menu)
        self.layout.addWidget(self.remote_btn)
        self.remote = getattr(manager, "remote", None)
        if self.remote is not None:
            self.remote_btn.clicked.connect(self.remote.click)
            self.remote.changed.connect(self._sync_remote_button)
        self.phone_btn = QPushButton(); self.phone_btn.setMinimumWidth(0)
        self.phone_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.phone_btn.setStyleSheet("text-align:left; color:#ffb86b; padding:3px 4px;")
        self.phone_btn.setToolTip("이 PC 는 아직 안 켜져 있습니다. 한 번 누르면 앞으로 VS Code 에서 여는 Claude Code 대화가\n"
                                  "모두 폰 Claude 앱 → Code 탭에 저절로 뜹니다. 켜면 이 단추는 사라집니다.")
        self.phone_btn.clicked.connect(self._turn_on_phone_link)
        self.layout.addWidget(self.phone_btn)
        self._sync_remote_button()
        self.count_label = QLabel()
        self.count_label.setStyleSheet("color:#aab6c4; font-size:11px; padding:1px 2px;")
        self.count_label.setToolTip("두 번 누르면 매니저 창")
        count_row = QHBoxLayout(); count_row.setContentsMargins(0, 0, 0, 0); count_row.setSpacing(2)
        count_row.addWidget(self.count_label, 1)
        self.close_btn = QPushButton("🧹")
        self.close_btn.setToolTip("일 안 하는 창 한 번에 닫기 — 목록에서 골라 닫는다. 닫기 전에 묻는다")
        self.close_btn.setStyleSheet("QPushButton { background:transparent; border:0; padding:1px 4px; } QPushButton:hover { background:#323a46; }")
        self.close_btn.clicked.connect(self._close_windows)
        count_row.addWidget(self.close_btn)
        self.layout.addLayout(count_row)
        self.memory_btn = QPushButton()   # 메모리가 모자랄 때만(ISSUE-257)
        self.memory_btn.setMinimumWidth(0)
        self.memory_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.memory_btn.setStyleSheet(
            "QPushButton { text-align:left; color:#ffb0a0; background:#43302d; border:0; padding:3px 4px; }"
            "QPushButton:hover { background:#553a36; }"
        )
        self.memory_btn.clicked.connect(self._close_windows)
        self.memory_btn.hide()
        self._memory_shown = 0
        self.layout.addWidget(self.memory_btn)
        self.failure_box = QWidget()
        self.failure_layout = QVBoxLayout(self.failure_box)
        self.failure_layout.setContentsMargins(0, 0, 0, 0)
        self.failure_layout.setSpacing(1)
        self.failure_box.hide()
        self.layout.addWidget(self.failure_box)
        self._failure_signature = None
        self._failure_items: list[dict] = []
        self._failure_lines: list[dict] = []
        self._seen_failure_ids: set[str] = set()
        self._card_hwnds: dict[str, int] = {}
        self.ask_box = QWidget()
        self.ask_layout = QVBoxLayout(self.ask_box)
        self.ask_layout.setContentsMargins(0, 0, 0, 0)
        self.ask_layout.setSpacing(1)
        self.ask_box.hide()
        self.layout.addWidget(self.ask_box)
        self._ask_signature = None
        self.assign_box = QWidget()
        self.assign_layout = QVBoxLayout(self.assign_box)
        self.assign_layout.setContentsMargins(0, 0, 0, 0)
        self.assign_layout.setSpacing(1)
        self.layout.addWidget(self.assign_box)
        self._assign_signature = None
        self.resume_btn = QPushButton()
        self.resume_btn.setMinimumWidth(0)
        self.resume_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.resume_btn.setStyleSheet(
            "QPushButton { text-align:left; color:#f0d399; background:#3a3324; border:0; padding:3px 4px; }"
            "QPushButton:hover { background:#4b422e; }"
        )
        self.resume_btn.clicked.connect(self._activate_resume)
        self.resume_btn.hide()
        self.layout.addWidget(self.resume_btn)
        self.accounts_open = self.settings.value("accounts_open", True, type=bool)
        self.account_header = QPushButton()
        self.account_header.setFlat(True)
        self.account_header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.account_header.setMinimumWidth(0)
        self.account_header.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.account_header.clicked.connect(self.toggle_accounts)
        self.layout.addWidget(self.account_header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_body = QWidget()
        self.rows = QVBoxLayout(self.scroll_body); self.rows.setContentsMargins(0, 0, 0, 0); self.rows.setSpacing(3)
        self._dragging = False
        self._drag_row: CardRow | None = None
        self._refresh_pending = False
        self._pending_reset_scroll = False
        self._rows_signature = None
        self._drop_line = QFrame(self.scroll_body)
        self._drop_line.setFixedHeight(2)
        self._drop_line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._drop_line.setStyleSheet("background:#5e9de6; border:0;")
        self._drop_line.hide()
        self.scroll.setWidget(self.scroll_body)
        self.layout.addWidget(self.scroll, 1)
        self._folded_spacer = QWidget()
        self._folded_spacer.setStyleSheet("background:transparent; border:0;")
        self.layout.addWidget(self._folded_spacer, 1)
        self.appbar = AppBar(int(self.winId()))
        self.hotkey_sheet = HotkeySheet(manager, self, settings=self.settings)
        self.dialog_fronter = DialogFronter(self)
        self._sync_top_buttons()
        self._sync_account_header()
        self.setFixedWidth(appbar_width(self.collapsed, self.band_width))
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)   # 보일 때만 돎(showEvent)

    def _load_look(self):
        """글자 크기·폭(이 PC 전용 — QSettings)을 읽어 입힌다."""
        self.font_pt, self.band_width = band_look(
            QApplication.font().pointSizeF(),
            self.settings.value("font_pt", 0, type=int), self.settings.value("band_width", 0, type=int))
        self.font_px = round(self.font_pt * 96 / 72)
        self.setStyleSheet(
            f"QWidget {{ background:#20242b; color:#e6e8eb; font-size:{self.font_pt:g}pt; }} "
            "QPushButton { background:#303842; border:0; padding:5px; } "
            "QScrollBar:vertical { width:4px; background:transparent; } "
            "QScrollBar::handle:vertical { background:#4a5568; border-radius:2px; min-height:20px; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }"
        )

    def change_look(self, font_step: int = 0, width_step: int = 0):
        """글자·폭을 한 단계 바꾼다. 둘 다 0 이면 처음대로(알아서)."""
        if not font_step and not width_step:
            self.settings.remove("font_pt"); self.settings.remove("band_width")
        if font_step:
            self.settings.setValue("font_pt", min(FONT_MAX, max(FONT_MIN, round(self.font_pt) + font_step)))
        if width_step:
            self.settings.setValue("band_width", min(WIDTH_MAX, max(WIDTH_MIN, self.band_width + width_step)))
        self._load_look()
        self.setFixedWidth(appbar_width(self.collapsed, self.band_width))
        self._rows_signature = None   # 줄 안의 아이콘 칸도 새 글자 크기로 다시
        _emit_signal(self.manager, 193, f"띠 모양: 글자 {self.font_pt:g}pt · 폭 {self.band_width}")
        if self.isVisible():
            self.place()
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self._set_noactivate()
        self.place()
        self.refresh()
        self.timer.start(3000)

    def _set_noactivate(self):
        if hasattr(ctypes, "windll"):
            hwnd = int(self.winId()); GWL_EXSTYLE = -20; WS_EX_NOACTIVATE = 0x08000000
            u = ctypes.windll.user32
            style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)

    def target_screen(self):
        """띠를 둘 모니터 = 매니저 창이 있는 모니터. 띠가 다른 모니터로 밀려나도 매니저 쪽으로 돌아온다."""
        manager_screen = getattr(self.manager, "screen", None)
        try:
            screen = manager_screen() if callable(manager_screen) else None
            if screen is not None:
                screen.geometry()
        except RuntimeError:
            screen = None
        return screen or self.screen() or QGuiApplication.primaryScreen()

    def place(self):
        screen = self.target_screen()
        moved_screen = getattr(self, "_placed_screen", None) is not None and self._placed_screen is not screen
        if moved_screen:
            self.appbar.remove()   # 다른 모니터로 옮길 때는 옛 모니터 자리를 먼저 돌려준다
        self._placed_screen = screen
        full, avail = screen.geometry(), screen.availableGeometry()
        right = full.left() + full.width()                       # 오른쪽 끝은 화면 끝(availableGeometry 는 띠 자신을 빼므로 안 씀)
        top, height = avail.top(), avail.height()                # 위아래는 윈도우 작업표시줄을 피함
        self.appbar.register(self.width(), height, top, full.left(), right)   # register 가 자리도 잡음
        rect = self.appbar.last_rect
        if rect:
            left, top_, right_, bottom = rect
            self.setGeometry(left, top_, right_ - left, bottom - top_)
        tb_box = getattr(self.manager, "taskbar_group_box", None)
        grouped = bool(tb_box.isChecked()) if tb_box is not None and hasattr(tb_box, "isChecked") else False
        rect_s = f"{rect[0]},{rect[1]}-{rect[2]},{rect[3]}" if rect else f"{full.width()}x{full.height()}"
        _emit_signal(self.manager, 126, f"오른쪽 띠 배치: {rect_s} · 그룹묶기 {'켬' if grouped else '끔'} (눈으로: 위치·묶임)")
        if moved_screen:
            _emit_signal(self.manager, 134, f"띠 모니터 이동: {full.left()},{full.top()} {full.width()}x{full.height()} (눈으로: 추종)")

    def nativeEvent(self, event_type, message):
        kind = event_type.data() if hasattr(event_type, "data") else event_type
        if bytes(kind) == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            appbar = getattr(self, "appbar", None)   # winId() 를 만드는 동안(appbar 전)에도 메시지가 옴
            if appbar and msg.message == appbar.callback_message and msg.wParam == ABN_POSCHANGED:
                QTimer.singleShot(0, self.place)
        return super().nativeEvent(event_type, message)

    def _sync_top_buttons(self):
        self.toggle.setText("▶" if self.collapsed else "◀")
        self.toggle.setToolTip(("펼치기" if self.collapsed else "접기") + "\n두 번 누르면 매니저 창")
        if self.collapsed:
            self.view_btn.setText("≡" if self.view_mode == "all" else "▤")
        else:
            self.view_btn.setText("전체" if self.view_mode == "all" else "그룹")
        hk = (getattr(self.manager, "cfg", None) or {}).get("hotkeys", {})
        v = hk.get("sidebar_view") or "Ctrl+Alt+V"
        p = hk.get("sidebar_prev") or "Ctrl+Alt+PageUp"
        n = hk.get("sidebar_next") or "Ctrl+Alt+PageDown"
        self.view_btn.setToolTip(
            f"보기 방식 바꾸기 ({v}): 전체보기(스크롤) / 그룹별보기(한 그룹만)\n"
            f"이전·다음: {p} / {n}\n"
            "오른쪽 클릭: 글자 크기·폭 · Alt 단축키 안내\n두 번 누르면 매니저 창"
        )

    def _turn_on_phone_link(self):
        """이 PC 에서 VS Code 대화를 폰에 저절로 잇기 켜기 — 선생님이 누를 때만(ISSUE-218)."""
        try:
            phone_link.turn_on()
            text = ("켰습니다. 앞으로 VS Code 에서 여는 대화는 폰 Claude 앱 → Code 탭에 뜹니다.\n"
                    "이미 열어 둔 대화는 입력칸에 /remote-control 을 한 번 쳐 주세요.")
        except (OSError, ValueError) as exc:
            text = f"켜지 못했습니다 — Claude 설정 파일을 읽거나 쓸 수 없습니다({type(exc).__name__})."
        self.manager.popup.show_text(text, 10)
        self._sync_remote_button()

    def _sync_remote_button(self):
        """📱 원격 단추 — 꺼짐 / 켜는 중 / 됨(잠들 수 있음) / 켜짐(안 잠듦)(ISSUE-197)."""
        self.phone_btn.setText("📱+" if self.collapsed else "📱 VS Code 대화 폰에 잇기 켜기")
        self.phone_btn.setVisible(phone_link.undecided())
        if self.remote is None:
            self.remote_btn.hide()
            return
        state = self.remote.state
        text, short, color, tip = REMOTE_LOOK_CODE.get(state) if self.remote.by_code and state in REMOTE_LOOK_CODE else REMOTE_LOOK[state]
        self.remote_btn.setText(short if self.collapsed else text)
        if state == "phone":
            tip += f"\n지금부터 안 쓰면 {time.strftime('%H:%M', time.localtime(self.remote.phone_until))} 에 풀립니다."
        self.remote_btn.setToolTip(tip)
        self.remote_btn.setStyleSheet(
            f"QPushButton {{ text-align:{'center' if self.collapsed else 'left'}; color:{color}; background:#262c34;"
            " border:0; padding:3px 4px; } QPushButton:hover { background:#323a46; }")

    def _show_remote_menu(self, pos):
        if self.remote is None or not self.remote.windows:
            return
        menu = QMenu(self)
        menu.addAction("원격 완전히 끄기 (폰에서 하던 일도 끊김)", self.remote.turn_off)
        menu.exec(self.remote_btn.mapToGlobal(pos))

    def _show_view_menu(self, pos):
        menu = QMenu(self)
        act = menu.addAction("Alt 단축키 안내 켜기/끄기")
        act.setCheckable(True)
        act.setChecked(self.hotkey_sheet.enabled)
        act.triggered.connect(self.set_alt_sheet_enabled)
        menu.addSeparator()
        self.add_look_actions(menu)
        menu.exec(self.view_btn.mapToGlobal(pos))

    def add_look_actions(self, menu: QMenu) -> None:
        """글자·폭 바꾸기 — 단추 오른쪽 클릭과 매니저 ⚙ 설정이 같이 쓴다."""
        for label, font_step, width_step in (("글자 크게", 1, 0), ("글자 작게", -1, 0),
                                             ("폭 넓게", 0, WIDTH_STEP), ("폭 좁게", 0, -WIDTH_STEP), ("글자·폭 처음대로", 0, 0)):
            menu.addAction(label, lambda _=False, f=font_step, w=width_step: self.change_look(f, w))

    def set_alt_sheet_enabled(self, enabled: bool):
        self.settings.setValue("alt_sheet", bool(enabled))
        self.hotkey_sheet.set_enabled(bool(enabled))

    def _move_group_order(self, name: str, where: str):
        if hasattr(self.manager, "move_group_order"):
            self.manager.move_group_order(name, where)
        _emit_signal(self.manager, 136, f"띠 그룹 순서: {where} · 보기 {self.view_mode}")
        self.refresh()

    def _show_group_menu(self, name: str, header: GroupHeader, pos):
        has_order = hasattr(self.manager, "move_group_order")
        menu = QMenu(self)
        added_actions = add_group_window_actions(menu, self.manager, name)
        if not added_actions and not has_order:
            menu.deleteLater()
            return
        if added_actions and has_order:
            menu.addSeparator()
        if has_order:
            names = [g.get("name", "") for g in self._read_state().get("groups", [])]
            idx = names.index(name) if name in names else -1
            for where, label, enabled in (
                ("up", "위로", idx > 0),
                ("down", "아래로", 0 <= idx < len(names) - 1),
                ("top", "맨 위로", idx > 0),
                ("bottom", "맨 아래로", 0 <= idx < len(names) - 1),
            ):
                act = menu.addAction(label, lambda _=False, n=name, w=where: self._move_group_order(n, w))
                act.setEnabled(enabled)
        menu.exec(header.mapToGlobal(pos))

    def _sync_account_header(self):
        if self.collapsed:
            self.account_header.setText("▾" if self.accounts_open else "▸")
            self.account_header.setStyleSheet(
                "QPushButton { text-align:center; font-weight:bold; color:#cfd6de; background:#272d36; border:0; padding:2px; }"
                " QPushButton:hover { background:#323a46; }"
            )
        else:
            self.account_header.setText("전체 계정 ▾" if self.accounts_open else "전체 계정 ▸")
            self.account_header.setStyleSheet(
                "QPushButton { text-align:left; font-weight:bold; color:#cfd6de; background:#272d36; border:0; padding:3px 4px; }"
                " QPushButton:hover { background:#323a46; }"
            )
        self.account_header.setToolTip("계정 목록 접기" if self.accounts_open else "계정 목록 펴기")
        self.scroll.setVisible(self.accounts_open)
        self._folded_spacer.setVisible(not self.accounts_open)

    def toggle_accounts(self):
        self.accounts_open = not self.accounts_open
        self.settings.setValue("accounts_open", self.accounts_open)
        self._sync_account_header()

    def toggle_width(self):
        self.collapsed = not self.collapsed
        self.settings.setValue("collapsed", self.collapsed)
        self.setFixedWidth(appbar_width(self.collapsed, self.band_width)); self._sync_top_buttons()
        self._sync_account_header()
        self.place(); self.refresh()

    def _toggle_clicked(self):
        """접기는 바로 한다. 접으면 폭이 바뀌어 단추가 손끝에서 달아나므로, 잠깐 그 자리를 지켜 두 번째 누름을 받는다(ISSUE-250)."""
        spot = QRect(self.toggle.mapToGlobal(QPoint(0, 0)), self.toggle.size())
        visible = self.isVisible()
        self.toggle_width()
        if visible:
            if self._second_click is None:
                self._second_click = SecondClick(self._undo_toggle)
            self._second_click.wait_at(spot)

    def _undo_toggle(self):
        self.toggle_width()
        self._open_manager()

    def _open_manager(self):
        fn = getattr(self.manager, "show_manager_from_band", None)
        if callable(fn):
            fn()

    def eventFilter(self, obj, event):
        # 두 번째 누름은 단추가 그대로 받아 첫 번째를 되돌린다 — 여기서는 매니저만 연다(ISSUE-250)
        if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
            self._open_manager()
        return super().eventFilter(obj, event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= self.count_label.geometry().bottom():
            self._open_manager()   # 맨 위 줄의 틈과 셈 줄(ISSUE-250)
            return
        super().mouseDoubleClickEvent(event)

    def toggle_view_mode(self):
        self.view_mode = "group" if self.view_mode == "all" else "all"
        self.settings.setValue("view_mode", self.view_mode)
        _emit_signal(self.manager, 136, f"띠 보기 전환: {self.view_mode} · 그룹 {self.open_group or '전체'}")
        self._sync_top_buttons()
        self.refresh(reset_scroll=True)

    def select_group(self, name: str):
        if self.view_mode == "group" and self.open_group == name:
            return
        self.view_mode = "group"
        self.open_group = name
        self.settings.setValue("view_mode", self.view_mode)
        self.settings.setValue("open_group", self.open_group)
        self._sync_top_buttons()
        self.refresh(reset_scroll=True)

    def move_group(self, step: int):
        if self.view_mode == "group":
            names = [g.get("name", "") for g in self._read_state().get("groups", [])]
            nxt = step_group(names, self.open_group, step)
            if nxt is not None:
                self.open_group = nxt
                self.settings.setValue("open_group", self.open_group)
                self.refresh(reset_scroll=True)
        else:
            vbar = self.scroll.verticalScrollBar()
            page = vbar.pageStep() or max(100, self.scroll.viewport().height())
            vbar.setValue(max(vbar.minimum(), min(vbar.maximum(), vbar.value() + step * page)))

    def can_drag_cards(self) -> bool:
        return hasattr(self.manager, "move_profile_order")

    def _card_row_widgets(self) -> list[CardRow]:
        out: list[CardRow] = []
        for i in range(self.rows.count()):
            w = self.rows.itemAt(i).widget()
            if isinstance(w, CardRow) and w.card_key:
                out.append(w)
        return out

    def _find_card_drop_target(self, global_pos: QPoint) -> tuple[CardRow, str] | None:
        cards = self._card_row_widgets()
        if not cards:
            return None
        pos = self.scroll_body.mapFromGlobal(global_pos)
        if pos.x() < -40 or pos.x() > self.scroll_body.width() + 40:
            return None
        chosen: tuple[CardRow, str] | None = None
        for row in cards:
            geo = row.geometry()
            if geo.top() <= pos.y() <= geo.bottom():
                chosen = (row, "before" if pos.y() < geo.center().y() else "after")
                break
        if chosen is None:
            vp = self.scroll.viewport()
            vp_pos = vp.mapFromGlobal(global_pos)
            in_vp = vp.rect().contains(vp_pos)
            top_y = cards[0].geometry().top()
            bot_y = cards[-1].geometry().bottom()
            if in_vp or (top_y - 20 <= pos.y() <= bot_y + 20):
                best = None
                for row in cards:
                    geo = row.geometry()
                    for edge_y, where in ((geo.top(), "before"), (geo.bottom(), "after")):
                        cand = (abs(pos.y() - edge_y), row, where)
                        if best is None or cand[0] < best[0]:
                            best = cand
                if best is not None:
                    chosen = (best[1], best[2])
        if chosen is None:
            return None
        if self._drag_row is not None and chosen[0] is self._drag_row:
            return None
        return chosen

    def card_move_targets(self, row: CardRow) -> dict[str, tuple[str, str] | None]:
        """같은 그룹 안에서 위로·아래로·맨 위로·맨 아래로 옮길 (대상 키, before|after). 못 옮기면 None."""
        keys = [w.card_key for w in self._card_row_widgets() if w.group_name == row.group_name]
        if row.card_key not in keys:
            return {"up": None, "down": None, "top": None, "bottom": None}
        i = keys.index(row.card_key)
        return {
            "up": (keys[i - 1], "before") if i > 0 else None,
            "down": (keys[i + 1], "after") if i < len(keys) - 1 else None,
            "top": (keys[0], "before") if i > 0 else None,
            "bottom": (keys[-1], "after") if i < len(keys) - 1 else None,
        }

    def move_card(self, row: CardRow, how: str) -> bool:
        return self._move_card_key(row.card_key, self.card_move_targets(row).get(how))

    def _move_card_key(self, key: str, target: tuple[str, str] | None) -> bool:
        if not key or not target or not hasattr(self.manager, "move_profile_order"):
            return False
        moved = bool(self.manager.move_profile_order(key, target[0], target[1]))
        if moved:
            self.refresh()
        return moved

    def _line_up_rows_for(self, key: str) -> list[dict]:
        if not key:
            return []
        fn = getattr(self.manager, "line_up_rows", None)
        if not callable(fn):
            return []
        try:
            rows = fn(key) or []
        except Exception:
            return []
        out: list[dict] = []
        for idx, r in enumerate(rows, start=1):
            if not isinstance(r, dict):
                continue
            tid = str(r.get("tid") or "").strip()
            text = " ".join(str(r.get("full") or r.get("text") or "").split())
            out.append({
                "tid": tid,
                "no": int(r.get("no") or idx),
                "text": text,
                "short": str(r.get("short") or text)[:40],
            })
        return out

    def _same_group_accounts(self, key: str, group_name: str, state: dict | None = None) -> list[tuple[str, str]]:
        """같은 그룹 안의 다른 계정 (key, 표시 이름) 목록."""
        st = state if isinstance(state, dict) else self._read_state()
        out: list[tuple[str, str]] = []
        seen: set[str] = set()
        for g in st.get("groups", ()):
            if g.get("name", "") != group_name:
                continue
            for card in g.get("cards", ()):
                ck = str(card.get("key") or "").strip()
                if not ck or ck == key or ck in seen:
                    continue
                seen.add(ck)
                name = short_name(card.get("worker") or card.get("name", "") or ck)
                out.append((ck, name))
            break
        return out

    def _line_up_remove(self, tid: str) -> None:
        fn = getattr(self.manager, "line_up_remove", None)
        if callable(fn) and tid:
            fn(tid)
        self.refresh()

    def _line_up_move(self, tid: str, target_key: str) -> None:
        fn = getattr(self.manager, "line_up_move", None)
        if callable(fn) and tid and target_key:
            fn(tid, target_key)
        self.refresh()

    def _show_card_menu(self, row: CardRow, pos: QPoint):
        # 메뉴가 떠 있는 동안 3초 refresh 가 줄을 새로 그려 row 가 지워질 수 있어 키·대상을 먼저 정해 둔다
        key, group_name, at = row.card_key, row.group_name, row.mapToGlobal(pos)
        targets = self.card_move_targets(row)
        can_drag = self.can_drag_cards()
        state = self._read_state()
        q_rows = self._line_up_rows_for(key)
        has_q_actions = bool(q_rows) and (
            hasattr(self.manager, "line_up_remove") or hasattr(self.manager, "line_up_move")
        )
        card = next((c for g in state.get("groups", []) for c in g.get("cards", []) if c.get("key") == key), {})
        hwnd = int(card.get("hwnd") or 0)
        new_chat = bool(card.get("can_new_chat")) and hasattr(self.manager, "open_new_chat")
        can_halt = bool(card.get("work_url")) and hasattr(self.manager, "halt_chat")
        if not can_drag and not has_q_actions and not card.get("fresh") and not new_chat and not can_halt:
            return
        menu = QMenu(self)
        if new_chat:   # 누르기는 늘 그 대화, 새 대화는 여기서만(ISSUE-299)
            menu.addAction("새 대화로 열기", lambda: self.manager.open_new_chat(key, hwnd))
        if can_halt and card.get("halted"):
            menu.addAction("다시 하기", lambda: (self.manager.unhalt_chat(key, hwnd), self.refresh()))
        elif can_halt:
            menu.addAction("이 일 멈추기", lambda: (self.manager.halt_chat(key, hwnd), self.refresh()))
        if card.get("fresh"):
            menu.addAction("이 대화는 아직 안 끝남", lambda: self.manager.mark_not_fresh(key))
        if new_chat or can_halt or card.get("fresh"):
            menu.addSeparator()
        if has_q_actions:
            peers = self._same_group_accounts(key, group_name, state)
            q_menu = menu.addMenu("차례 보기·빼기")
            for idx, item in enumerate(q_rows, start=1):
                tid = item["tid"]
                short = item["short"] or "(글 없음)"
                item_menu = q_menu.addMenu(f"{item['no'] or idx}. {short}")
                if hasattr(self.manager, "line_up_remove"):
                    item_menu.addAction("빼기", lambda _=False, t=tid: self._line_up_remove(t))
                move_menu = item_menu.addMenu("다른 계정으로")
                if peers and hasattr(self.manager, "line_up_move"):
                    for peer_key, peer_name in peers:
                        move_menu.addAction(
                            peer_name,
                            lambda _=False, t=tid, pk=peer_key: self._line_up_move(t, pk),
                        )
                else:
                    empty_act = move_menu.addAction("(옮길 계정 없음)")
                    empty_act.setEnabled(False)
            if can_drag:
                menu.addSeparator()
        if can_drag:
            for how, label in (("up", "▲ 위로"), ("down", "▼ 아래로"), ("top", "⤒ 맨 위로"), ("bottom", "⤓ 맨 아래로")):
                act = menu.addAction(label, lambda _=False, t=targets[how]: self._move_card_key(key, t))
                act.setEnabled(targets[how] is not None)
            menu.addSeparator()
            hint = menu.addAction("줄을 끌어서 놓아도 옮겨집니다")
            hint.setEnabled(False)
        menu.exec(at)

    def _begin_card_drag(self, row: CardRow):
        self._dragging = True
        self._drag_row = row
        self._refresh_pending = False
        self._pending_reset_scroll = False
        row.setStyleSheet(row._drag_style)

    def _update_card_drag(self, global_pos: QPoint):
        target = self._find_card_drop_target(global_pos)
        if target is None:
            self._drop_line.hide()
            return
        target_row, where = target
        geo = target_row.geometry()
        y = geo.top() - 1 if where == "before" else geo.bottom()
        y = max(0, min(y, max(0, self.scroll_body.height() - 2)))
        self._drop_line.setGeometry(0, y, max(1, self.scroll_body.width()), 2)
        self._drop_line.raise_()
        self._drop_line.show()

    def _clear_drag_state(self):
        row = getattr(self, "_drag_row", None)
        if row is not None:
            try:
                row.setStyleSheet(row._base_style)
            except RuntimeError:
                pass
        self._drag_row = None
        self._dragging = False
        if hasattr(self, "_drop_line"):
            self._drop_line.hide()

    def _finish_card_drag(self, row: CardRow, global_pos: QPoint):
        target = self._find_card_drop_target(global_pos) if self._dragging else None
        was_pending = self._refresh_pending
        pending_reset = self._pending_reset_scroll
        self._refresh_pending = False
        self._pending_reset_scroll = False
        self._clear_drag_state()
        gen_before = getattr(self, "_scroll_gen", 0)
        moved = False
        if target is not None and row.card_key:
            target_row, where = target
            if target_row.card_key and target_row.card_key != row.card_key:
                if hasattr(self.manager, "move_profile_order"):
                    moved = bool(self.manager.move_profile_order(row.card_key, target_row.card_key, where))
        refreshed_inside = getattr(self, "_scroll_gen", 0) != gen_before
        if not refreshed_inside and (moved or was_pending):
            self.refresh(reset_scroll=pending_reset)

    def hideEvent(self, event):
        self._clear_drag_state()
        self.timer.stop()
        self.appbar.remove()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._clear_drag_state()
        self.timer.stop(); self.hotkey_sheet.timer.stop(); self.hotkey_sheet.folder_sheet.close(); self.hotkey_sheet.close()
        self.appbar.remove(); super().closeEvent(event)

    def _read_state(self) -> dict:
        dashboard = getattr(self.manager, "dashboard", None)
        try:
            if dashboard and dashboard.running:
                return json.loads(dashboard.state_bytes().decode("utf-8"))
        except (ValueError, AttributeError):
            pass
        if hasattr(self.manager, "recent_dashboard_state"):
            return self.manager.recent_dashboard_state()
        return self.manager.dashboard_state()

    def _restore_scroll(self, value: int, gen: int | None = None):
        if gen is not None and gen != getattr(self, "_scroll_gen", 0):
            return
        vbar = self.scroll.verticalScrollBar()
        vbar.setValue(min(value, vbar.maximum()))

    def refresh(self, reset_scroll: bool = False):
        if getattr(self, "_dragging", False):
            self._refresh_pending = True
            if reset_scroll:
                self._pending_reset_scroll = True
            return
        if self.target_screen() is not getattr(self, "_placed_screen", None):   # 매니저를 다른 모니터로 옮김
            self.place()
        self._sync_top_buttons()
        self._sync_remote_button()
        self._sync_account_header()
        state = self._read_state()
        self._card_hwnds = {
            c["key"]: int(c["hwnd"])
            for g in state.get("groups", [])
            for c in g.get("cards", ())
            if c.get("key") and c.get("hwnd")
        }
        self._refresh_failure_rows(state)
        self._refresh_ask_rows(state)
        self._refresh_assign_rows(state)
        self._refresh_resume_row(state)
        vbar = self.scroll.verticalScrollBar()
        saved_scroll = 0 if reset_scroll else vbar.value()
        groups = state.get("groups", [])
        todos = state.get("todo") or []
        todos_by_key = _todos_by_key(todos) if todos else {}
        names = [g.get("name", "") for g in groups]
        if self.view_mode == "group" and names and self.open_group not in names:
            self.open_group = names[0]
            self.settings.setValue("open_group", self.open_group)
        can_drag = self.can_drag_cards()
        has_q_menu_mgr = hasattr(self.manager, "line_up_remove") or hasattr(self.manager, "line_up_move")
        prepared: list[tuple[str, bool, str, list[tuple[dict, dict, str]]]] = []
        now_rows: dict[str, list[dict]] = {}
        sig_parts = []
        for group in groups:
            g_name = group.get("name", "")
            cards = group.get("cards", [])
            is_open = (self.view_mode == "all") or (g_name == self.open_group)
            summary = "" if (self.collapsed or is_open) else group_summary(cards, todos_by_key=todos_by_key)
            card_entries: list[tuple[dict, dict, str]] = []
            card_sigs = []
            if is_open:
                for card in cards:
                    key = card.get("key") or ""
                    q_rows = self._line_up_rows_for(key)
                    info = card_line(card, todos_by_key.get(key), queue_rows=q_rows)
                    card_entries.append((card, info, key))
                    card_sigs.append((key, int(card.get("hwnd") or 0), bool(card.get("open")), info["sig"]))
            prepared.append((g_name, is_open, summary, card_entries))
            now_rows[g_name] = [r for r in group.get("now") or () if isinstance(r, dict)]
            sig_parts.append((g_name, is_open, summary, tuple(card_sigs),
                              tuple((r.get("icon"), r.get("text"), r.get("tip"), r.get("hwnd")) for r in now_rows[g_name])))
        rows_sig = (self.collapsed, self.view_mode, self.open_group, can_drag, has_q_menu_mgr, tuple(sig_parts))
        if not reset_scroll and rows_sig == getattr(self, "_rows_signature", None):
            return
        self._rows_signature = rows_sig
        self._scroll_gen = getattr(self, "_scroll_gen", 0) + 1
        scroll_gen = self._scroll_gen
        self.scroll.setUpdatesEnabled(False)
        try:
            while self.rows.count():
                item = self.rows.takeAt(0); w = item.widget()
                if w:
                    w.hide(); w.setParent(None); w.deleteLater()
            row_cnt = 0
            edge_cnt = 0
            hour_cnt = 0
            closed_title_cnt = 0
            icon_counts: dict[str, int] = {}
            for g_name, is_open, summary, card_entries in prepared:
                if not self.collapsed:
                    header = GroupHeader(g_name, is_open, summary, lambda n=g_name: self.select_group(n))
                    header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    header.customContextMenuRequested.connect(
                        lambda pos, n=g_name, h=header: self._show_group_menu(n, h, pos)
                    )
                    self.rows.addWidget(header)
                    if is_open:
                        for now_row in now_rows[g_name]:
                            self.rows.addWidget(NowLine(now_row, self.manager.side_bar_activate))
                    elif now_rows[g_name]:   # 접힌 그룹은 풍선 도움말로
                        header.setToolTip(f"{g_name}\n" + "\n".join(f"{r.get('icon', '')} {r.get('text', '')}" for r in now_rows[g_name]))
                if is_open:
                    for card, info, key in card_entries:
                        row_cnt += 1
                        if info["name"].startswith("E("):
                            edge_cnt += 1
                        if info.get("hour"):
                            hour_cnt += 1
                        if not card.get("open") and info.get("task"):
                            closed_title_cnt += 1
                        ic = info["icon"]
                        icon_counts[ic] = icon_counts.get(ic, 0) + 1
                        icon = self.manager.side_bar_icon(key) if hasattr(self.manager, "side_bar_icon") else None
                        row = CardRow(info, icon, lambda c=card: self.manager.side_bar_activate(c),
                                      self.collapsed, key=key, group_name=g_name, side_bar=self,
                                      is_open=bool(card.get("open")))
                        has_q_menu = bool(info.get("queue_count")) and has_q_menu_mgr
                        if key and (can_drag or has_q_menu or card.get("fresh") or card.get("can_new_chat")
                                    or card.get("work_url")):   # 끌기를 몰라도 메뉴로 가능
                            row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                            row.customContextMenuRequested.connect(
                                lambda pos, r=row: self._show_card_menu(r, pos))
                        self.rows.addWidget(row)
            self.rows.addStretch(1)
            if self.scroll_body.isVisible():
                for i in range(self.rows.count()):
                    w = self.rows.itemAt(i).widget()
                    if w is not None:
                        w.show()
            self.rows.activate()
            self.scroll_body.adjustSize()
            self._restore_scroll(saved_scroll, scroll_gen)
            QTimer.singleShot(0, lambda v=saved_scroll, g=scroll_gen: self._restore_scroll(v, g))
            ic_text = " ".join(f"{ic}{cnt}" for ic, cnt in icon_counts.items()) or "없음"
            _emit_signal(self.manager, 128, f"띠 아이콘: 줄 {row_cnt} · {ic_text} (눈으로: 한 줄 배치)")
            _emit_signal(self.manager, 166, f"띠 소진: ⏸{icon_counts.get('⏸', 0)} (눈으로: MR·검토 제목도 ⏸, 90% 경고는 ⏸ 아님)")
            shown_now = [f"{n}: {r['icon']} {r['text']}" for n, is_open, _s, _c in prepared if is_open and not self.collapsed
                         for r in now_rows[n][:2]]
            if shown_now:
                _emit_signal(self.manager, 232, f"그룹이 지금 하는 일 {len(shown_now)}줄 — {' / '.join(shown_now)[:160]}")
            _emit_signal(self.manager, 132, f"띠: 그룹 {len(groups)}·줄 {row_cnt}·Edge E(…) {edge_cnt}·멈춤시각 {hour_cnt}")
            scr = getattr(self, "_placed_screen", None)
            scr_geo = ""
            if scr is not None:
                try:
                    g = scr.geometry()
                    scr_geo = f"{g.width()}x{g.height()}"
                except RuntimeError:
                    scr_geo = "unknown"
            held = [f"{c.get('name', '')} {c['task_now']}" for g in state.get("groups", []) for c in g.get("cards", []) if c.get("task_now")]
            if held:
                _emit_signal(self.manager, 199, f"세로줄 맡은 일: {' · '.join(held[:6])}")
            _emit_signal(self.manager, 134, f"띠 닫힌 대화: 화면 {scr_geo or '미배치'} · 닫힌제목 {closed_title_cnt} (눈으로: 모니터 이동 추종)")
            _emit_signal(self.manager, 136, f"띠 보기: {self.view_mode} · 그룹 {len(groups)} · 줄 {row_cnt}")
        finally:
            self.scroll.setUpdatesEnabled(True)

    def _refresh_ask_rows(self, state: dict) -> None:
        groups = state.get("groups", [])
        sync_fn = getattr(self.manager, "sync_ask_since", None)
        if callable(sync_fn):
            since = sync_fn(groups)
        else:
            since = getattr(self.manager, "ask_since", None) or {}
        sq = getattr(self.manager, "send_queue", None)
        waiting = sq.waiting_urls() if sq is not None and hasattr(sq, "waiting_urls") else ()
        snoozed = getattr(self.manager, "ask_snoozed", None) or {}
        now = time.time()
        all_rows, _ = ask_rows(groups, waiting, snoozed, since, now=now, limit=10_000)
        kept = [{"hwnd": 0, **r} for r in (state.get("kept_asks") or ()) if float(snoozed.get(r["url"]) or 0) <= now]
        # 열린 창의 물음 → 닫힌 창의 물음(ISSUE-260) → 보내는 중
        all_rows = [*all_rows, *[{**r, "kept": True, "waiting": False,
                                  "text": f"○ {r.get('name', '')} {r.get('text', '')}".strip(),
                                  "tooltip": "창은 닫혀 있음 — 누르면 그 대화를 엽니다 · 오른쪽 단추: 했음\n"
                                             + "\n".join(x for x in (r.get("ask_text"), f"대화: {r.get('title')}" if r.get("title") else "") if x)}
                                 for r in kept]]
        all_rows.sort(key=lambda r: (r["waiting"], bool(r.get("kept"))))   # 그 안의 차례는 이미 오래 기다린 순
        rows = all_rows[:ASK_LIMIT]
        more = max(0, len(all_rows) - len(rows))
        pending_rows = [r for r in all_rows if not r["waiting"]]
        pending_count = len(pending_rows)
        first_pending_url = next((r["url"] for r in pending_rows if r["url"]), None)
        self.ask_box.setVisible(bool(all_rows))
        signature = (
            self.collapsed,
            tuple((r["url"], r["hwnd"], r["text"], r["waiting"]) for r in rows),
            more,
            pending_count,
            len(all_rows),
        )
        if signature == self._ask_signature:
            return
        self._ask_signature = signature
        while self.ask_layout.count():
            item = self.ask_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if not all_rows:
            return
        if self.collapsed:
            is_dim = pending_count == 0
            label = f"?{pending_count}" if pending_count > 0 else f"↑{len(all_rows)}"
            style = (
                "QPushButton { text-align:center; color:#89939e; background:#262c34; border:0; padding:2px 4px; }"
                if is_dim else
                "QPushButton { text-align:center; color:#f5c26b; background:#362f23; border:0; padding:2px 4px; }"
                "QPushButton:hover { background:#473d2d; }"
            )
            button = QPushButton(label)
            button.setStyleSheet(style)
            button.setToolTip("\n".join(r["text"] for r in rows))
            target_url = first_pending_url if pending_count > 0 else None
            kept_first = any(r.get("kept") and r["url"] == target_url for r in rows)
            button.clicked.connect(lambda _=False, u=target_url, k=kept_first: self._activate_kept_ask(u) if k else self._activate_ask(u))
            target_row = next((r for r in rows if r["url"] == target_url), None)
            if target_row:
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda pos, b=button, r=target_row: self._ask_menu(b, pos, r))
            self.ask_layout.addWidget(button)
            return
        pending_style = (
            "QPushButton { text-align:left; color:#f5c26b; background:#362f23; border:0; padding:2px 28px 2px 4px; }"
            "QPushButton:hover { background:#473d2d; }"
        )
        waiting_style = (
            "QPushButton { text-align:left; color:#89939e; background:#262c34; border:0; padding:2px 28px 2px 4px; }"
            "QPushButton:hover { background:#2f3640; }"
        )
        kept_style = (
            "QPushButton { text-align:left; color:#c5a66b; background:#302d27; border:0; padding:2px 28px 2px 4px; }"
            "QPushButton:hover { background:#403a2e; }"
        )
        for row in rows:
            button = _AskRowButton(row["text"], lambda _=False, u=row["url"], k=row.get("kept", False), h=row.get("hwnd", 0): self._put_away_ask(u, k, h), show_did=not row["waiting"])
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setStyleSheet(kept_style if row.get("kept") else waiting_style if row["waiting"] else pending_style)
            button.setToolTip(row["tooltip"])
            if row["url"]:
                button.clicked.connect(lambda _=False, u=row["url"], k=row.get("kept", False): self._activate_kept_ask(u) if k else self._activate_ask(u))
            else:   # 대화 주소를 아직 못 읽음 — 카드로는 보낼 곳을 모르니 창을 연다
                button.clicked.connect(lambda _=False, r=row: self.manager.side_bar_activate(r))
            if not row["waiting"]:
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda pos, b=button, r=row: self._ask_menu(b, pos, r))
            self.ask_layout.addWidget(button)
        if more > 0:
            more_label = QLabel(f"… 외 {more}")
            more_label.setStyleSheet("color:#89939e; font-size:11px; padding:1px 4px;")
            self.ask_layout.addWidget(more_label)

    def _activate_ask(self, url: str | None = None) -> None:
        fn = getattr(self.manager, "open_answer_card", None)
        if callable(fn):
            fn(url)

    def _activate_kept_ask(self, url: str) -> None:
        fn = getattr(self.manager, "open_kept_ask", None)
        if callable(fn):
            fn(url)

    def _put_away_ask(self, url: str, kept: bool = False, hwnd: int = 0) -> None:
        fn = getattr(self.manager, "put_away_kept_ask" if kept else "put_away_open_ask", None)
        if callable(fn):
            fn(url) if kept else fn(url, hwnd)

    def _ask_menu(self, button, pos, row: dict) -> None:
        menu = QMenu(self)
        menu.addAction("했음 — 목록에서 빼기", lambda _=False, u=row.get("url"), k=row.get("kept", False), h=row.get("hwnd", 0): self._put_away_ask(u, k, h))
        menu.exec(button.mapToGlobal(pos))

    def _activate_assign(self, prefill: str = "") -> None:
        fn = getattr(self.manager, "open_assign_card", None)
        if callable(fn):
            fn(prefill)

    def _chain_menu(self, button, pos, row: dict) -> None:
        menu = QMenu(self)   # 띠 줄은 메뉴가 떠 있는 동안 다시 만들어질 수 있어 버튼에 매달지 않는다
        menu.addAction("잇기 빼기 (글은 적어 둔 일로)", lambda _=False, t=str(row.get("id") or ""): self._chain_remove(t))
        menu.exec(button.mapToGlobal(pos))

    def _chain_remove(self, tid: str) -> None:
        fn = getattr(self.manager, "chain_remove", None)
        if callable(fn) and tid:
            fn(tid)

    def _refresh_assign_rows(self, state: dict) -> None:
        """'+ 시킬 일' 줄, 보내는 중인 것, '줄 일' 최대 3줄(task_tab_rows 호출 없음, ISSUE-185)."""
        sending = assign_sending_rows(state, self.manager)
        cfg = getattr(self.manager, "cfg", None)
        todo_items = cfg.get("todo_items") if isinstance(cfg, dict) and isinstance(cfg.get("todo_items"), dict) else None
        cached_fn = getattr(self.manager, "cached_unassigned_tasks", None)
        if callable(cached_fn):
            unassigned = cached_fn()
        elif hasattr(self.manager, "_unassigned_tasks_cache"):
            unassigned = getattr(self.manager, "_unassigned_tasks_cache") or []
        else:
            unassigned = None
        todos = assign_todo_rows(state, todo_items=todo_items, unassigned=unassigned, limit=ASSIGN_TODO_LIMIT)
        chains = chain_rows(state)
        brief_fn = getattr(self.manager, "brief_sheet_rows", None)   # 지시서(최대 2줄, ISSUE-186)
        brief_list = brief_fn() if callable(brief_fn) else []
        brief_list = brief_list if isinstance(brief_list, list) else []
        signature = (
            self.collapsed,
            tuple(r["text"] for r in sending),
            tuple((r["source"], r["text"], r["prefill"]) for r in todos),
            tuple((r["id"], r["text"], r["tooltip"]) for r in chains),
            tuple((r["text"], r["clickable"], r["tooltip"], str(r.get("tree")), r.get("tree_exists")) for r in brief_list),
        )
        if signature == self._assign_signature:
            return
        self._assign_signature = signature
        while self.assign_layout.count():
            item = self.assign_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if self.collapsed:
            plus_btn = QPushButton("+")
            plus_btn.setObjectName("assignPlusBtn")
            plus_btn.setStyleSheet(
                "QPushButton { text-align:center; color:#9ec5ff; background:#243040; border:0; padding:3px 4px; font-weight:bold; }"
                "QPushButton:hover { background:#314155; }"
            )
            tip_lines = ["시킬 일 열기"]
            if sending:
                tip_lines.append(f"보내는 중 {len(sending)}개")
            if todos:
                tip_lines.append(f"줄 일 {len(todos)}개")
            tip_lines += [r["text"] for r in brief_list]
            plus_btn.setToolTip("\n".join(tip_lines))
            plus_btn.clicked.connect(lambda _=False: self._activate_assign(""))
            self.assign_layout.addWidget(plus_btn)
            return
        plus_btn = QPushButton("+ 시킬 일")
        plus_btn.setObjectName("assignPlusBtn")
        plus_btn.setMinimumWidth(0)
        plus_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        plus_btn.setStyleSheet(
            "QPushButton { text-align:left; color:#9ec5ff; background:#243040; border:0; padding:3px 4px; font-weight:bold; }"
            "QPushButton:hover { background:#314155; }"
        )
        plus_btn.setToolTip("한 줄로 일 지정하기 카드 열기")
        plus_btn.clicked.connect(lambda _=False: self._activate_assign(""))
        self.assign_layout.addWidget(plus_btn)
        sending_style = "color:#8db6e6; background:#222c38; font-size:11px; padding:2px 4px;"
        for row in sending:
            lbl = QLabel(row["text"])
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setMinimumWidth(0)
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            lbl.setStyleSheet(sending_style)
            lbl.setToolTip(row["tooltip"])
            self.assign_layout.addWidget(lbl)
        todo_style = (
            "QPushButton { text-align:left; color:#cfd6de; background:#262b33; border:0; padding:2px 4px; font-size:11px; }"
            "QPushButton:hover { background:#323944; }"
        )
        for row in chains:
            btn = QPushButton(row["text"])
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setStyleSheet(todo_style)
            btn.setToolTip(row["tooltip"])
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda pos, b=btn, r=row: self._chain_menu(b, pos, r))
            btn.clicked.connect(lambda _=False, b=btn, r=row: self._chain_menu(b, b.rect().bottomLeft(), r))
            self.assign_layout.addWidget(btn)
        for row in todos:
            btn = QPushButton(row["text"])
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setStyleSheet(todo_style)
            btn.setToolTip(row["tooltip"])
            pf = row["prefill"]
            btn.clicked.connect(lambda _=False, text=pf: self._activate_assign(text))
            self.assign_layout.addWidget(btn)
        for row in brief_list:
            btn = QPushButton(row["text"])
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            color = "#ff8a80" if row["state"] == "멈춤" else "#cfd6de" if row["clickable"] else "#7d8590"
            btn.setStyleSheet(todo_style.replace("#cfd6de", color))
            btn.setToolTip(row["tooltip"])
            btn.setEnabled(bool(row["clickable"]))
            btn.clicked.connect(lambda _=False, r=row: self.manager.activate_brief(r))
            self.assign_layout.addWidget(btn)

    def _refresh_resume_row(self, state: dict) -> None:
        resume = find_resume_row(state)
        if not resume:
            self.resume_btn.hide()
            return
        count = int(resume.get("resume_all") or 0)
        full_text = f"▶ 소진됐다 풀린 {count}개"
        align = "center" if self.collapsed else "left"
        self.resume_btn.setStyleSheet(
            f"QPushButton {{ text-align:{align}; color:#f0d399; background:#3a3324; border:0; padding:3px 4px; }}"
            "QPushButton:hover { background:#4b422e; }"
        )
        self.resume_btn.setText(f"▶{count}" if self.collapsed else full_text)
        self.resume_btn.setToolTip(str(resume.get("text") or full_text))
        self.resume_btn.show()

    def sync_memory_button(self) -> None:
        """'모자람'이면 보이고 풀리면 사라진다. 숫자는 5% 넘게 바뀔 때만 다시 쓴다(깜빡임 방지)."""
        guard = getattr(self.manager, "memory_guard", None)
        if guard is None or not guard.short:
            self._memory_shown = 0
            self.memory_btn.hide()
            return
        if abs(guard.percent - self._memory_shown) > 5:
            self._memory_shown = guard.percent
        n = self.manager.spare_count()
        rest = f"일 안 하는 창 {n}개 닫기" if n else "닫을 만한 창 없음"
        waiting = len(getattr(self.manager, "_manual_resume_memory_wait", ()))
        asks = len(getattr(self.manager, "_tidy_asks", ()))
        suffix = f" · 프로그램 {asks}개" if asks else ""
        text, tooltip = memory_button_text(waiting, self._memory_shown, rest, suffix, self.collapsed)
        if self.memory_btn.text() != text:
            self.memory_btn.setText(text)
            self.memory_btn.setToolTip(tooltip)
        self.memory_btn.show()

    def _close_windows(self) -> None:
        fn = getattr(self.manager, "close_paused_by_hotkey", None)
        if callable(fn):
            fn()

    def _activate_resume(self) -> None:
        fn = getattr(self.manager, "resume_spent_from_band", None)
        if callable(fn):
            fn()

    def _refresh_failure_rows(self, state: dict) -> None:
        groups = state.get("groups", [])
        self.count_label.setVisible(not self.collapsed)
        self.close_btn.setVisible(not self.collapsed)
        self.count_label.setText(count_line(groups))
        self.sync_memory_button()
        try:
            import failure_watch
            items = failure_watch.active()
        except Exception:
            items = []
        lines = failure_lines(items)
        total_count = sum(int(x.get("count") or 1) for x in items)
        shown = [f"!{total_count}"] if self.collapsed and items else [x["text"] for x in lines]
        self.failure_box.setVisible(bool(shown))
        signature = (
            self.collapsed,
            tuple(shown),
            tuple(str(x.get("id") or "") for x in items),
        )
        if signature == self._failure_signature:
            return
        self._failure_signature = signature
        self._failure_items = list(items)
        self._failure_lines = list(lines)
        while self.failure_layout.count():
            item = self.failure_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        align = "center" if self.collapsed else "left"
        style = (
            f"QPushButton {{ text-align:{align}; color:#ff5c62; background:#3a2428; border:0; padding:2px 4px; }}"
            "QPushButton:hover { background:#4a2d32; }"
        )
        if self.collapsed and lines:
            all_ids = [x.get("id") for x in items if x.get("id")]
            all_note = "실패: " + "; ".join(x["text"] for x in lines)
            button = QPushButton(shown[0])
            button.setStyleSheet(style)
            button.setToolTip("\n".join(x["text"] for x in lines) + "\n누르면 첫 계정을 앞으로 · 오른쪽 클릭: 알았음 / 기록 모아 두기")
            first_row = lines[0]
            button.clicked.connect(lambda _=False, r=first_row, b=button: self._activate_failure(r, b))
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda pos, b=button, ids=all_ids, note=all_note: self._failure_menu(b, pos, ids, note)
            )
            self.failure_layout.addWidget(button)
        else:
            for row in lines:
                button = QPushButton(row["text"])
                button.setStyleSheet(style)
                button.setToolTip(f"{row['text']}\n{', '.join(row['names'])}\n누르면 첫 계정을 앞으로 · 오른쪽 클릭: 알았음 / 기록 모아 두기")
                row_ids = list(row["ids"])
                row_note = f"실패: {row['text']}"
                button.clicked.connect(lambda _=False, r=row, b=button: self._activate_failure(r, b))
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(
                    lambda pos, b=button, ids=row_ids, note=row_note: self._failure_menu(b, pos, ids, note)
                )
                self.failure_layout.addWidget(button)
        current_ids = {
            str(x.get("id") or f"{x.get('feature', '')}:{(x.get('names') or [''])[0]}")
            for x in items
        }
        previous_ids = self._seen_failure_ids
        if shown:
            for item in items:
                feature = str(item.get("feature") or "실패")
                name = next((str(n) for n in (item.get("names") or []) if n), "예약 작업")
                key_id = str(item.get("id") or f"{feature}:{name}")
                if key_id not in previous_ids:
                    _emit_signal(self.manager, 183, f"실패 알림 띠에 뜸: {feature} {name}")
        self._seen_failure_ids = current_ids

    def _activate_failure(self, row: dict, button=None) -> None:
        names = row.get("names") or []
        name = str(names[0]) if names else ""
        key_fn = getattr(self.manager, "key_of_short_name", None)
        key = key_fn(name) if name and callable(key_fn) else None
        if not key:
            reason = f"계정 '{name or '이름 모름'}'을(를) 찾을 수 없습니다 (예약 작업 등)."
            if button is not None:
                button.setToolTip(reason)
            self.failure_box.setToolTip(reason)
            return
        payload = {"key": key, "name": name}
        hwnd = self._card_hwnds.get(key)
        if hwnd:
            payload["hwnd"] = hwnd
        self.manager.side_bar_activate(payload)

    def _failure_menu(self, button, pos, ids: list[str], report_note: str) -> None:
        menu = QMenu(self)
        menu.addAction("알았음", lambda _=False, item_ids=list(ids): self._ack_failures(item_ids))
        menu.addAction("기록 모아 두기", lambda _=False, note=report_note: self._report_failures(note))
        menu.exec(button.mapToGlobal(pos))

    def _ack_failures(self, ids: list[str]) -> None:
        import failure_watch
        for item_id in ids:
            if item_id:
                failure_watch.acknowledge(item_id)
        self.refresh()

    def _report_failures(self, note: str) -> None:
        fn = getattr(self.manager, "make_problem_report", None)
        if callable(fn):
            fn(note=note, ask=False)
