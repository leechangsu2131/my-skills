"""작업자 답 끝의 할 일을 '누가 할 일인가'로 나눈다 — 읽기만 한다 (ISSUE-246).

보내기·누르기·합치기는 하지 않는다. 판정(`route`)은 순수 함수이고, 실제 상태를 묻는 것은 명령 쪽뿐이다.
- 답 끝에 정해진 `[할 일]` 묶음이 있으면 그것만 믿는다. 없으면 '해줄 일' 목록 · '선생님 확인:' · '[상태] … 다음:' 세 자리만 읽는다.
  그 밖의 글에서 할 일을 짐작해 뽑지 않는다(지난 일 설명이 할 일로 둔갑했다).
- 헷갈리면 선생님 몫. 선생님 일을 남에게 넘기는 실수가 그 반대보다 나쁘다.

    python todo_route.py show [이름] [--json|--md]
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import ask_line
import dashboard
import merge_watch

LABEL = {"merge": "합치기", "tell": "전하기", "other": "다른 작업자", "pc": "PC", "teacher": "선생님",
         "optional": "봐도 됨", "settled": "이미 됨"}


@dataclass(frozen=True)
class Todo:
    kind: str
    who: str
    what: str
    line: str
    why: str


_REF_RE = re.compile(r"(?<![\w&!])(?:(MR)\s*!?|(PR)\s*#?|(!)|(#))\s*(\d{1,5})(?!\d)", re.I)
_FORM_HEAD_RE = re.compile(r"^[\s`*_#]*\[할\s*일\][\s`*_]*$")
_FORM_ROW_RE = re.compile(r"^\s*[-•*]\s*[`*]*([가-힣A-Za-z ]+?)[`*]*\s*(?:[:：]\s*(.*?))?[\s`]*$")
_FORM_KIND = {"합치기": "merge", "전하기": "tell", "다른작업자": "other", "pc": "pc", "선생님": "teacher", "봐도됨": "optional"}
_LIST_HEAD_RE = re.compile(r"(?:결정하거나|정하거나|확인하거나)?\s*해\s*(?:줄|주실)\s*일\s*(?:[:：]\s*(.*))?$")
_CHECK_RE = re.compile(r"^\s*선생님\s*확인\s*[:：]\s*(.*)$")
_NEXT_RE = re.compile(r"다음\s*[:：]\s*(.*?)\s*(?:/\s*막힘\s*[:：]|$)")
_NOTHING_RE = re.compile(r"^\(?(?:지금(?:은|\s*볼\s*것은)?\s*)?(?:(?:정할|할|해\s*줄)\s*것\s*(?:은\s*)?)?없(?:음|습니다)")
_LATER_RE = re.compile(r"\((합친\s*뒤.+?)\)?\s*$")
_IF_WANTED_RE = re.compile(r"원하(?:실|시면|는)")
_DANGER_RE = re.compile(r"발송|결제|삭제|제출|비밀번호|토큰|권한|개인정보|(?:메일|쪽지|문자|메시지)\S*\s*(?:\S+\s*)?보내")
_MERGE_RE = re.compile(r"합치(?:기|거나|고|면|자|세요|는)|합쳐|합칩|병합(?!\s*완료)|머지|검토해|검토를\s*기다")
_PC_RE = re.compile(r"[\w./\\-]+\.py(?![A-Za-z0-9_])|(?<!\S)--[a-z][\w-]*")
_RUN_RE = re.compile(r"돌리|돌린|돌려|실행|PC\S*\s+(?:python|--)")
_TELL_RE = re.compile(r"전달\s*→\s*(?:claude-web-)?(\d{3,4})|(?:claude-web-)?(?<!\d)(\d{3,4})\s*(?:에게|께)")
_OTHER_RE = re.compile(r"(?:작업자|채팅|세션)\S*\s*(?:\([^)]*\)\s*)?(?:에게|에|가|께)\s")
_OPTIONAL_RE = re.compile(r"(?:보시면\s*됩니다|보시면\s.*(?:있습니다|됩니다)|봐도\s*됩니다)[.\s]*$")
_AND_THEN_RE = re.compile(r"(?<=[린한은]\s뒤)\s+|,\s*(?=결과)")
_RESULT_LINE_RE = re.compile(r"^[^:：]{1,30}[:：].*(?:완료|합침|병합했|합쳤)")
_ASKS_RE = re.compile(r"\?|주세요|할까요|맞나요|정해|미정")


def refs_in(text: str) -> list[tuple[str, str]]:
    return list(_refs_of(str(text or "")))


@functools.lru_cache(maxsize=1024)   # 글만 봄 — 답이 바뀌면 새로 뽑음(ISSUE-252)
def _refs_of(text: str) -> tuple[tuple[str, str], ...]:
    out = [("MR" if m[1] or m[3] else "PR", str(int(m[5]))) for m in _REF_RE.finditer(text)]
    return tuple(dict.fromkeys(out))


def ref_name(ref: tuple[str, str]) -> str:
    return f"{ref[0]} {'!' if ref[0] == 'MR' else '#'}{ref[1]}"


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[`]|\*\*", "", str(text or "")).split()).lstrip("-*•◦ ").strip()


def form_rows(full: str) -> list[tuple[str, str, str]] | None:
    """`[할 일]` 묶음 → [(낱말, 글, 원문 줄)]. 묶음이 없으면 None."""
    lines = str(full or "").splitlines()
    at = next((i for i in range(len(lines) - 1, -1, -1) if _FORM_HEAD_RE.match(lines[i])), None)
    if at is None:
        return None
    rows = []
    for line in lines[at + 1:]:
        if not line.strip() or line.strip().startswith("```"):
            if rows:
                break
            continue
        m = _FORM_ROW_RE.match(line)
        if not m:
            if line.lstrip()[:1] in "-•*":
                rows.append(("", _plain(line), line))
                continue
            break
        rows.append((re.sub(r"\s", "", m[1]).lower(), _plain(m[2] or ""), line))
    return rows


def left_text(t: Todo) -> str:
    """세로줄에 보일 글. 합치기·전하기·PC 도 아직은 선생님이 시키셔야 하므로(3단계 전) 무엇인지 앞에 붙인다."""
    return t.what if t.kind == "teacher" else f"{LABEL[t.kind]}: {t.who + ' ' if t.who else ''}{t.what}"


def form_left(full: str) -> list[str] | None:
    """`[할 일]` 묶음에 남은 일들(없음·봐도 됨 빼고). 묶음이 없거나 줄을 하나도 못 읽었으면 None(예전 방식으로 본다)."""
    rows = form_rows(str(full or "")[-4000:])
    if not rows:
        return None
    return [text if word == "선생님" else _plain(line) for word, text, line in rows if word not in ("없음", "봐도됨") and _plain(line)]


def items(full: str) -> list[tuple[str, str, str]]:
    """형식이 없는 답에서 할 일이 적히는 세 자리만 → [(자리, 글, 원문 줄)]. 자리 = list·check·next·unread."""
    text = str(full or "")[-4000:]
    lines = text.splitlines()
    out: list[tuple[str, str, str]] = []
    todo = ask_line.todo_items(text)
    out += [("list", _plain(t), next((ln for ln in lines if t[:20] in ln), t)) for t in todo]
    head = next((i for i in range(len(lines) - 1, -1, -1) if _LIST_HEAD_RE.search(lines[i])), None)
    if head is not None and not todo:
        inline = _plain(_LIST_HEAD_RE.search(lines[head])[1] or "")
        after = next((ln for ln in lines[head + 1:] if ln.strip()), "")
        if inline:
            out.append(("list", inline, lines[head]))
        elif after.lstrip()[:1] in ("•", "-", "*"):
            for line in lines[head + 1:]:
                if line.lstrip()[:1] in ("•", "-", "*"):
                    out.append(("list", _plain(line), line))
                elif line.strip():
                    break
        elif after and not after.lstrip().startswith(("[상태]", "선생님 확인", "선생님확인")) and not _NOTHING_RE.match(_plain(after)):
            out.append(("list", _plain(after), after))
        elif not _NOTHING_RE.match(_plain(after)):
            out.append(("unread", "할 일 목록", lines[head]))
    for line in lines:
        if m := _CHECK_RE.match(line):
            out.append(("check", _plain(m[1]), line))
        elif re.match(r"\s*\[[^\]]{2,8}\]", line):
            m = _NEXT_RE.search(line)
            if m:
                out.append(("next", _plain(m[1]), line))
            elif re.search(r"PR\s*올림|MR\s*올림|검토\s*대기", line):
                out.append(("next", "검토하고 합치기", line))
    return [x for x in out if x[1]]


def _merge(text: str, line: str, full: str, states: dict) -> Todo:
    """합칠 것 하나. 번호가 글에 없으면 그 줄, 그래도 없으면 답 전체에 하나뿐인 번호."""
    refs = refs_in(text) or refs_in(line)
    if not refs:
        whole = refs_in(full)
        refs = whole if len(whole) == 1 else []
    name = " · ".join(map(ref_name, refs))
    if refs and all(r in states and states[r] != "열림" for r in refs):
        return Todo("settled", "", name, line, ", ".join(dict.fromkeys(states[r] for r in refs)))
    if not refs:
        return Todo("merge", "", _plain(text), line, "번호를 못 찾음")
    return Todo("merge", "", name, line, "" if all(r in states for r in refs) else "상태 모름")


def _pc(text: str, line: str) -> list[Todo]:
    head, *rest = _AND_THEN_RE.split(text, maxsplit=1)
    if not rest:
        return [Todo("pc", "", text, line, "")]
    if re.search(r"알려\s*주", rest[0]):   # 결과를 알려 주는 것까지가 돌린 쪽 일
        return [Todo("pc", "", text, line, "")]
    return [Todo("pc", "", head, line, ""), Todo("teacher", "", rest[0], line, "앞 일 뒤에")]


def _tell(number: str, text: str, line: str, me: str, names) -> list[Todo]:
    if number == str(me):
        return []
    if number not in names:
        return [Todo("teacher", "", text, line, "모르는 이름")]
    return [Todo("tell", number, text, line, "")]


def _free(place: str, text: str, line: str, full: str, me: str, names, states: dict) -> list[Todo]:
    if place == "unread":
        return [Todo("teacher", "", text, line, "목록을 못 읽음")]
    if _NOTHING_RE.match(text):
        later = _LATER_RE.search(text)
        return [Todo("optional", "", later[1], line, "합친 뒤에")] if later else []
    if _IF_WANTED_RE.search(text) and not _ASKS_RE.search(text):
        return []
    if _RESULT_LINE_RE.match(text) and not _ASKS_RE.search(text):
        return []
    if _DANGER_RE.search(text):
        return [Todo("teacher", "", text, line, "조심할 낱말")]
    # 한 항목에 문장이 여럿이면 '이 PC 에서 돌릴 것'만 따로 뗀다. 나머지는 이어진 말이라 쪼개지 않는다
    sentences = re.split(r"(?<=[.!?])\s+", text)
    runs = [s for s in sentences if _PC_RE.search(s) and _RUN_RE.search(s) and not refs_in(s)]
    out = [t for s in runs for t in _pc(s, line)]
    text = " ".join(s for s in sentences if s not in runs).strip()
    if not text:
        return out
    refs = refs_in(text)
    if _MERGE_RE.search(text) and (refs or place == "next") and not re.match(r"합친\s*뒤", text):
        todo = _merge(text, line, full, states)
        # text 는 ask_line 이 앞머리 "선생님이" 를 뗀 글이라 원문 줄로 본다 — 안 그러면 선생님 일이 남에게 간다
        if todo.kind == "merge" and re.search(r"(?:선생님|교사)\S*\s.*보신\s*뒤|말씀\s*전까지", line):
            todo = Todo("teacher", "", text, line, "선생님이 보신 뒤 합치기")
        return [*out, todo]
    if refs and all(states.get(r, "열림") != "열림" for r in refs) and re.search(r"남아|기다|대기", text):
        return [*out, _merge(text, line, full, states)]
    if m := _TELL_RE.search(text):
        return [*out, *_tell(m[1] or m[2], text, line, me, names)]
    if _OTHER_RE.search(text) and re.search(r"맡겨|시켜|해\s*줘|전해", text):
        return [*out, Todo("other", "", text, line, "")]
    if _OPTIONAL_RE.search(text):
        return [*out, Todo("optional", "", text, line, "")]
    return [*out, Todo("teacher", "", text, line, "합친 뒤에" if re.match(r"합친\s*뒤", text) else "")]


def _formed(word: str, text: str, line: str, full: str, me: str, names, states: dict) -> list[Todo]:
    if word == "없음":
        return []
    kind = _FORM_KIND.get(word)
    if not kind or not text:
        return [Todo("teacher", "", text or _plain(line), line, "형식을 못 읽음")]
    if kind in ("merge", "tell", "other", "pc") and _DANGER_RE.search(text):
        return [Todo("teacher", "", text, line, "조심할 낱말")]
    if kind == "merge":
        return [_merge(text, line, full, states)]
    if kind == "tell":
        m = re.match(r"(?:claude-web-)?(\d{3,4})\s*(?:에게|\|)?\s*[|:]?\s*(.*)$", text)
        return _tell(m[1], m[2] or text, line, me, names) if m else [Todo("teacher", "", text, line, "모르는 이름")]
    return [Todo(kind, "", text, line, "")]


def route(full: str, me: str = "", names=(), states: dict | None = None) -> list[Todo]:
    """답 하나 → 할 일들. states = {("MR","159"): "12-25 15:54 합쳐짐" | "닫힘" | "열림"}, 모르는 번호는 넣지 않는다."""
    names, states = {str(n) for n in names}, states or {}
    rows = form_rows(full)
    if rows is not None:
        found = [("form", t) for word, text, line in rows for t in _formed(word, text, line, full, me, names, states)]
        if not rows:
            found = [("form", Todo("teacher", "", "할 일 목록", "[할 일]", "목록을 못 읽음"))]
    else:
        found = [(place, t) for place, text, line in items(full) for t in _free(place, text, line, full, me, names, states)]
        asked = any(place in ("list", "check") for place, _ in found)
        # '다음: 태블릿 확인' 은 바로 아래 '선생님 확인' 과 같은 말이다
        found = [(p, t) for p, t in found if not (p == "next" and t.kind == "teacher" and asked)]
    out: list[Todo] = []
    for _, t in found:
        if not any((o.kind, o.who, o.what) == (t.kind, t.who, t.what) for o in out):
            out.append(t)
    return out


@functools.lru_cache(maxsize=512)
def route_cached(full: str, me: str, names: frozenset, states: tuple) -> tuple[Todo, ...]:
    """화면이 3초마다 부르는 길 — 같은 답을 다시 나누지 않는다. states = ((ref, 상태), …)."""
    return tuple(route(full, me, names, dict(states)))


def wanted_refs(full: str, me: str, names) -> list[tuple[str, str]]:
    """상태를 물어볼 번호 — 합칠 것으로 나온 것만."""
    todos = route_cached(full, me, frozenset(names), ())
    return [r for r in refs_in(full[-4000:]) if any(r in refs_in(t.what + t.line) or t.kind == "merge" for t in todos)]


# ───── 실제 상태 묻기 (읽기 전용) ─────
PR_GROUPS = ("깃허브",)   # 다른 그룹의 '#12' 는 이 저장소 PR 이 아니다


def can_ask(group: str, ref: tuple[str, str]) -> bool:
    return group in (merge_watch.PROJECTS if ref[0] == "MR" else PR_GROUPS)


def _when(value: str) -> str:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")


def _gitlab_open(req, timeout=15):
    if token := os.environ.get("GITLAB_TOKEN"):
        req.add_header("PRIVATE-TOKEN", token)
    return urllib.request.urlopen(req, timeout=timeout)


def ref_state(group: str, ref: tuple[str, str]) -> str:
    """'12-25 15:54 합쳐짐' · '닫힘' · '열림' · ''(못 물어봄). 확인 못 한 것을 끝났다고 하지 않는다."""
    if not can_ask(group, ref):
        return ""
    try:
        if ref[0] == "MR":
            project = merge_watch.PROJECTS[group]
            row = merge_watch.fetch_mr(project, int(ref[1]), opener=_gitlab_open)
            state = row["state"]
            at = datetime.fromtimestamp(row["merged_at"]).strftime("%m-%d %H:%M ") if row["merged_at"] else ""
        else:
            done = subprocess.run(["gh", "pr", "view", ref[1], "--json", "state,mergedAt"], cwd=Path(__file__).resolve().parent,
                                  capture_output=True, text=True, encoding="utf-8", timeout=15, check=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            row = json.loads(done.stdout)
            state, at = row["state"].lower(), _when(row["mergedAt"]) + " " if row.get("mergedAt") else ""
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return ""
    return {"merged": at + "합쳐짐", "closed": "닫힘", "opened": "열림", "open": "열림"}.get(state, "")


def read_all(call=None, state_of=ref_state) -> list[dict]:
    """켜진 매니저가 읽어 둔 답 → [{'group','name','todos'}]. `/api/state`·`/api/chat` 만 부른다."""
    if call is None:
        info = dashboard.read_info()
        call = lambda path: dashboard._call(info, "GET", path)  # noqa: E731
    cards = [(str(g.get("name") or ""), c) for g in call("/api/state").get("groups", []) for c in g.get("cards", []) if c.get("hwnd")]
    names = {str(c.get("name") or "").removeprefix("claude-web-") for _, c in cards}
    replies = []
    for group, card in cards:
        said = [m for m in call(f"/api/chat?hwnd={int(card['hwnd'])}").get("messages", []) if m.get("who") == "Claude"]
        if said:
            asks = str(card.get("ask_short") or card.get("ask_text") or "") if card.get("kind") == "ask" else ""
            replies.append((group, str(card.get("name") or ""), str(said[-1].get("full") or said[-1].get("text") or ""), asks))
    # 합칠 것으로 나온 답의 번호만 묻는다
    wanted = list(dict.fromkeys((g, r) for g, me, full, _ in replies for r in wanted_refs(full, me, names)))
    with ThreadPoolExecutor(max_workers=4) as pool:
        states = dict(zip(wanted, pool.map(lambda w: state_of(*w), wanted)))
    rows = []
    for g, me, full, asks in replies:
        todos = route(full, me.removeprefix("claude-web-"), names, {r: s for (gg, r), s in states.items() if gg == g and s})
        if asks and not todos:   # 목록 없이 물음으로 끝난 답 — 매니저가 읽은 물음을 빠뜨리지 않는다
            todos = [Todo("teacher", "", _plain(asks), asks, "물음으로 끝남")]
        rows.append({"group": g, "name": me, "todos": todos})
    return rows


def to_md(rows: list[dict]) -> str:
    """util-onepage 형식 글."""
    count = {k: sum(t.kind == k for r in rows for t in r["todos"]) for k in LABEL}
    cut = lambda s: s.replace("|", "/")[:90]  # noqa: E731
    out = [f"# 선생님이 하실 일은 {count['teacher']}개입니다", "", "## 숫자: 답에 적힌 할 일"]
    out += [f"- {count[k]}개 | {LABEL[k]}" for k in LABEL if count[k]]
    for k in ("teacher", "merge", "tell", "other", "pc", "optional", "settled"):
        if count[k]:
            out += ["", f"## 표: {LABEL[k]}", "| 누구 답 | 할 일 | 덧붙임 |", "|---|---|---|"]
            out += [f"| {r['name']} | {cut((t.who + '에게 ' if t.who else '') + t.what)} | {t.why} |" for r in rows for t in r["todos"] if t.kind == k]
    return "\n".join(out)


def main(argv=None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
    from skill_env import load_env
    p = argparse.ArgumentParser(description="답에 적힌 할 일을 누가 할 일인지 나눠 보기(읽기만)")
    p.add_argument("command", choices=["show"])
    p.add_argument("name", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--md", action="store_true")
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    load_env()
    try:
        rows = read_all()
    except (SystemExit, OSError) as exc:
        print(f"매니저를 못 읽음: {exc}", file=sys.stderr)
        return 1
    rows = [r for r in rows if not args.name or args.name in r["name"]]
    if args.json:
        print(json.dumps([{**r, "todos": [asdict(t) for t in r["todos"]]} for r in rows], ensure_ascii=False, indent=1))
    elif args.md:
        print(to_md(rows))
    else:
        for r in rows:
            for t in r["todos"]:
                print(f"{r['name']} → {LABEL[t.kind]} {t.who + ': ' if t.who else ''}{t.what}" + (f"  ({t.why})" if t.why else ""))
        print(f"답 {len(rows)}개 — " + " · ".join(f"{LABEL[k]} {sum(t.kind == k for r in rows for t in r['todos'])}" for k in LABEL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
