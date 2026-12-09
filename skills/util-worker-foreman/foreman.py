"""작업반장(중간 관리자): 크롬 프로필 매니저 현황판에서 작업자들의 상태·답을 뽑아 한 장 브리핑을 만들고,
중간 관리자(Codex·Antigravity)가 쓴 답 초안 가운데 **승인된 것만** 작업자 대화에 보낸다.

    python foreman.py brief [--all]            작업자 브리핑(살펴볼 것 먼저) — 화면 + data_dir/briefs/
    python foreman.py chat <작업자> [--last N]  한 작업자의 대화 글(최근 N개, 기본 6)
    python foreman.py drafts                   살펴볼 작업자마다 빈 초안 칸을 drafts.md 에 더함(있는 칸은 그대로)
    python foreman.py send [--dry-run]         drafts.md 에서 '승인: [x]' 이고 '보냄' 줄이 없는 것만 보냄

매니저와는 현황판 주소 파일(%LOCALAPPDATA%\\my-skills\\util-chrome-profiles\\dashboard.json)과 HTTP 로만 잇는다 —
매니저 코드를 가져다 쓰지 않는다(공용 코드 안 만듦, CONTRIBUTING). 대화 글은 학생 정보가 섞일 수 있어 저장소가 아니라 data_dir 에만.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

SKILL = "util-worker-foreman"
INFO_PATH = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "my-skills" / "util-chrome-profiles" / "dashboard.json"

# 현황판 카드 kind(크롬 프로필 work_kind) → 살펴볼 차례와 표시
KIND = {
    "ask": (0, "❓", "답이 필요함"),
    "stopped": (1, "⏸", "멈춤"),
    "done": (2, "✅", "끝나고 기다림"),
    "unread": (3, "👁", "못 읽음(가려진 창)"),
    "run": (4, "⏳", "일하는 중"),
    "idle": (5, "·", "쉬는 중"),
}
NEEDS_DRAFT = ("ask", "stopped", "done")
LAST_CHARS = 500
PLACEHOLDER = "(보낼 글)"


class ManagerOff(RuntimeError):
    pass


def call(method: str, path: str, body: dict | None = None, info_path: Path = INFO_PATH) -> dict:
    """매니저 현황판에 묻는다. 꺼져 있거나 거절하면 ManagerOff."""
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ManagerOff("매니저 현황판 주소 파일이 없습니다 — 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 합니다")
    try:
        conn = http.client.HTTPConnection("127.0.0.1", int(info["port"]), timeout=10)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        sep = "&" if "?" in path else "?"
        conn.request(method, f"{path}{sep}t={info['token']}", body=data,
                     headers={"Content-Type": "application/json"} if data else {})
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
    except (OSError, KeyError, ValueError) as exc:
        raise ManagerOff(f"매니저 현황판에 연결하지 못했습니다 — {exc}")
    if resp.status != 200:
        raise ManagerOff(f"매니저 현황판이 거절했습니다(HTTP {resp.status})")
    return json.loads(raw or b"{}")


# ---------- 카드 ----------

def cards(state: dict) -> list[dict]:
    """현황판 상태 → 카드 목록(그룹 이름을 붙여서)."""
    out = []
    for g in state.get("groups") or []:
        for c in g.get("cards") or []:
            out.append({**c, "group": g.get("name", "")})
    return out


def find_card(state: dict, who: str) -> dict | None:
    """작업자 이름(카드 이름·작업자 이름표) 또는 프로필 키로 카드 하나. 열린 창을 먼저."""
    found = [c for c in cards(state) if who in (c.get("key"), c.get("name"), c.get("worker"))]
    found.sort(key=lambda c: (not c.get("hwnd"), not c.get("open")))
    return found[0] if found else None


def order(c: dict) -> tuple:
    return (KIND.get(c.get("kind"), (9, "", ""))[0], c.get("group", ""), c.get("name", ""))


def label(c: dict) -> str:
    who = c.get("name") or c.get("key") or "?"
    return f"{who} ({c['worker']})" if c.get("worker") and c.get("worker") != who else who


def short(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= n else "…" + text[-n:]


# ---------- brief ----------

def make_brief(state: dict, now: datetime, show_all: bool = False) -> str:
    lines = [f"# 작업자 브리핑 — {now:%Y-%m-%d %H:%M}", "",
             "> 살펴볼 차례: ❓ 답 필요 → ⏸ 멈춤 → ✅ 끝나고 기다림 → 👁 못 읽음 → ⏳ 일하는 중. "
             "대화 전체는 `python foreman.py chat <이름>`, 답 초안은 `python foreman.py drafts` 뒤 drafts.md 에.", ""]
    todo = [t.get("text", "") for t in state.get("todo") or [] if t.get("text")]
    if todo:
        lines += ["## 매니저가 뽑은 '내가 할 일'", ""] + [f"- {t}" for t in todo] + [""]
    shown, quiet = [], []
    for c in sorted(cards(state), key=order):
        kind = c.get("kind") or "idle"
        if kind == "idle" and not show_all:
            quiet.append(label(c))
            continue
        shown.append(c)
    current = None
    for c in shown:
        kind = c.get("kind") or "idle"
        _, icon, title = KIND.get(kind, (9, "•", kind))
        if kind != current:
            lines += [f"## {icon} {title}", ""]
            current = kind
        head = f"### {label(c)} — {c.get('kind_note') or c.get('status') or ''}"
        lines += [head.rstrip(" —"), f"- 그룹: {c.get('group') or '-'} · 프로필: {c.get('key')}"
                  + (" · 창 닫힘" if not c.get("open") else "")]
        if c.get("chat_title") or c.get("chat_url"):
            lines.append(f"- 대화: 「{c.get('chat_title') or '제목 모름'}」 {c.get('chat_url') or ''}".rstrip())
        work = c.get("work") or {}
        parts = [f"{k}: {short(work.get(f), 160)}" for k, f in
                 (("하는 일", "doing"), ("끝낸 것", "done"), ("다음", "next"), ("막힘", "blocked")) if work.get(f)]
        if parts:
            lines.append("- 상태 줄: " + " / ".join(parts))
        if c.get("blocked"):
            lines.append(f"- 일지 막힘: {short(c['blocked'], 200)}")
        if c.get("last"):
            lines.append(f"- 마지막 답(끝 {LAST_CHARS}자): {short(c['last'], LAST_CHARS)}")
        if c.get("rec_label"):
            lines.append(f"- 매니저 추천: {c['rec_label']}" + (f" — {c['rec_reason']}" if c.get("rec_reason") else ""))
        if c.get("pause"):
            lines.append(f"- 사용량: {c['pause']}")
        if c.get("repo"):
            lines.append(f"- 저장소: {short(c['repo'], 300)}")
        lines.append("")
    if quiet:
        lines += [f"## · 쉬는 중 {len(quiet)}", "", ", ".join(quiet), ""]
    return "\n".join(lines)


# ---------- drafts ----------

DRAFTS_HEAD = """# 작업반장 답 초안

> 중간 관리자(Codex·Antigravity)가 작업자마다 '까닭'과 '보낼 글'을 쓴다. 보낼 것이 없으면 그 칸을 지운다.
> **승인은 선생님이나 Claude Code 만** `- 승인: [x]` 로. 중간 관리자는 [x] 를 치지 않는다.
> 보내기: `python foreman.py send` — 승인 [x] 이고 '보냄' 줄이 없는 것만. 대화 주소가 지금과 다르거나 답하는 중이면 안 보낸다.
"""

_SECTION = re.compile(r"^## (.+)$", re.M)
_FENCE = re.compile(r"^```글[ \t]*\n(.*?)^```", re.M | re.S)


def draft_block(c: dict) -> str:
    _, icon, title = KIND.get(c.get("kind"), (9, "•", ""))
    return (f"## {label(c)}\n- 프로필: {c.get('key')}\n- 대화: {c.get('chat_url') or ''}\n"
            f"- 상태: {icon} {c.get('kind_note') or title} · 「{c.get('chat_title') or ''}」\n"
            f"- 까닭: \n- 승인: [ ]\n\n```글\n{PLACEHOLDER}\n```\n")


def parse_drafts(text: str) -> list[dict]:
    heads = list(_SECTION.finditer(text))
    out = []
    for i, m in enumerate(heads):
        body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        fence = _FENCE.search(body)
        msg = fence.group(1).strip() if fence else ""

        def field(name: str) -> str:
            f = re.search(rf"^- {name}:[ \t]*(.*)$", body, re.M)
            return f.group(1).strip() if f else ""

        out.append({"title": m.group(1).strip(), "key": field("프로필"), "url": field("대화"),
                    "approved": bool(re.search(r"^- 승인:\s*\[[xX]\]", body, re.M)),
                    "sent": bool(re.search(r"^- 보냄:", body, re.M)),
                    "text": "" if msg == PLACEHOLDER else msg, "start": m.start()})
    return out


def add_drafts(existing: str, state: dict) -> tuple[str, list[str]]:
    """살펴볼 작업자(질문·멈춤·끝남, 창이 열린 것) 가운데 아직 칸이 없는 것만 덧붙인다(같은 프로필·같은 대화면 있는 칸)."""
    text = existing or DRAFTS_HEAD
    have = {(d["key"], d["url"]) for d in parse_drafts(text) if not d["sent"]}
    added = []
    for c in sorted(cards(state), key=order):
        if c.get("kind") not in NEEDS_DRAFT or not c.get("hwnd") or not c.get("can_reply", True):
            continue
        if (c.get("key"), c.get("chat_url") or "") in have:
            continue
        text = text.rstrip("\n") + "\n\n" + draft_block(c)
        added.append(label(c))
    return text, added


def mark_sent(text: str, draft: dict, note: str) -> str:
    """그 초안 칸의 '승인' 줄 아래에 '보냄' 줄을 넣는다."""
    start = draft["start"]
    nxt = _SECTION.search(text, start + 1)
    end = nxt.start() if nxt else len(text)
    section = re.sub(r"^(- 승인:.*)$", lambda m: f"{m.group(1)}\n- 보냄: {note}", text[start:end], count=1, flags=re.M)
    return text[:start] + section + text[end:]


def check_send(draft: dict, card: dict | None) -> str:
    """보내면 안 되는 까닭('' = 보내도 됨)."""
    if not draft["text"]:
        return "보낼 글이 비어 있음"
    if not card or not card.get("hwnd"):
        return "그 작업자 창이 지금 열려 있지 않음"
    if not draft["url"] or card.get("chat_url") != draft["url"]:
        return "대화가 초안 때와 다름 — brief 를 다시 보고 초안을 고칠 것"
    if card.get("status") in ("답하는 중", "보낸 뒤 대기"):
        return "지금 답하는 중 — 끝난 뒤에"
    if card.get("can_reply") is False:
        return "매니저가 이 창에는 답을 못 보낸다고 함"
    return ""


def wait_result(hwnd: int, seq0: int, timeout_s: float) -> str:
    end = time.time() + timeout_s
    while time.time() < end:
        time.sleep(1)
        new = [n for n in call("GET", "/api/state").get("log", []) if n.get("seq", 0) > seq0 and n.get("hwnd") == hwnd]
        if new and new[-1].get("done"):
            return new[-1].get("text", "")
    return "결과 확인 못 함(사람이 키보드·마우스를 쓰는 중이면 매니저가 기다림 — 현황판 처리 줄을 볼 것)"


# ---------- 명령 ----------

def drafts_path() -> Path:
    return data_dir(SKILL) / "drafts.md"


def cmd_brief(args: list[str]) -> None:
    now = datetime.now()
    text = make_brief(call("GET", "/api/state"), now, show_all="--all" in args)
    path = data_dir(SKILL, "briefs") / f"{now:%Y%m%d-%H%M}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n(저장: {path})")


def cmd_chat(args: list[str]) -> None:
    if not args:
        sys.exit("작업자 이름을 주세요: python foreman.py chat 163")
    n = int(args[args.index("--last") + 1]) if "--last" in args else 6
    who = args[0]
    card = find_card(call("GET", "/api/state"), who)
    if not card or not card.get("hwnd"):
        sys.exit(f"'{who}' 의 열린 창이 없습니다")
    chat = call("GET", f"/api/chat?hwnd={int(card['hwnd'])}")
    print(f"# {label(card)} — 「{card.get('chat_title') or ''}」 {card.get('chat_url') or ''}")
    for m in (chat.get("messages") or [])[-n:]:
        print(f"\n--- {m.get('who', '')} {m.get('when', '')}")
        print(m.get("text", ""))


def cmd_drafts(_args: list[str]) -> None:
    path = drafts_path()
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    text, added = add_drafts(old, call("GET", "/api/state"))
    path.write_text(text, encoding="utf-8")
    print(f"초안 파일: {path}")
    print("더한 칸: " + (", ".join(added) if added else "없음(살펴볼 작업자의 칸이 이미 있음)"))


def cmd_send(args: list[str]) -> None:
    dry = "--dry-run" in args
    path = drafts_path()
    if not path.is_file():
        sys.exit("초안 파일이 없습니다 — python foreman.py drafts 먼저")
    text = path.read_text(encoding="utf-8")
    todo = [d for d in parse_drafts(text) if d["approved"] and not d["sent"]]
    if not todo:
        print("보낼 것 없음(승인 [x] 이고 '보냄' 줄이 없는 초안이 없음)")
        return
    state = call("GET", "/api/state")
    for d in reversed(todo):   # 뒤 칸부터 고쳐야 앞 칸 위치가 안 바뀜
        card = find_card(state, d["key"] or d["title"])
        why = check_send(d, card)
        if why:
            print(f"✋ {d['title']}: 안 보냄 — {why}")
            continue
        if dry:
            print(f"(시험) {d['title']}: 보낼 수 있음 — {short(d['text'], 80)}")
            continue
        seq0 = max([n.get("seq", 0) for n in state.get("log", [])] or [0])
        call("POST", "/api/action", {"action": "reply", "key": card["key"], "hwnd": card["hwnd"],
                                     "url": d["url"], "text": d["text"]})
        result = wait_result(int(card["hwnd"]), seq0, 60)
        note = f"{datetime.now():%m-%d %H:%M} — {result}"
        text = mark_sent(text, d, note)
        path.write_text(text, encoding="utf-8")
        with open(data_dir(SKILL) / "sent.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M}] {d['title']} {d['url']}\n{d['text']}\n→ {result}\n\n")
        print(f"✉ {d['title']}: {result}")


def main(argv: list[str]) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    commands = {"brief": cmd_brief, "chat": cmd_chat, "drafts": cmd_drafts, "send": cmd_send}
    if not argv or argv[0] not in commands:
        print(__doc__)
        sys.exit(1)
    try:
        commands[argv[0]](argv[1:])
    except ManagerOff as exc:
        sys.exit(f"⚠ {exc}")


if __name__ == "__main__":
    main(sys.argv[1:])
