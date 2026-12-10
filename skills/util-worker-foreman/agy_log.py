"""Antigravity 대화 읽기(ISSUE-022): 선생님이 작업반장(Antigravity) 답을 복사해 붙이지 않아도 총괄(Claude Code)이 읽게.

    python agy_log.py                    작업반장 대화(제목에 Foreman·작업반장)의 마지막 6 주고받기 — 선생님 말과 답만
    python agy_log.py --turns 20         마지막 20 주고받기
    python agy_log.py --all              대화 전체
    python agy_log.py --tools            돌린 명령도 한 줄씩
    python agy_log.py --list             이 PC 의 최근 Antigravity 대화(제목·마지막 시각)
    python agy_log.py --id f136aef4      그 대화(앞 몇 글자만)
    python agy_log.py --title 투자        제목에 그 글자가 든 가장 최근 대화

Antigravity 는 대화를 `~/.gemini/antigravity/conversations/<id>.db`(SQLite, steps 표의 protobuf)에 남긴다.
읽기 전용으로 열고 아무것도 쓰지 않는다. 형식은 공개 문서가 없어 12-11 판에서 찾은 칸 번호를 쓴다 —
Antigravity 가 바뀌어 안 읽히면 `--raw` 로 칸을 다시 찾는다(KNOWHOW §3).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

AGY = Path(os.environ.get("USERPROFILE") or Path.home()) / ".gemini" / "antigravity"
USER_STEP, MODEL_STEP = 14, 15          # steps.step_type
USER_TEXT, MODEL_TEXT = (19, 2), (20, 1)  # 글이 든 칸(protobuf 필드 경로)
TIME_PATH = (5, 1, 1)                     # 단계 시각(초, UTC)
FOREMAN_TITLE = re.compile(r"foreman|작업반장", re.I)


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    val = shift = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        shift += 7
        if b < 0x80:
            return val, i


def fields(buf: bytes, path: tuple = ()) -> list[tuple[tuple, object]]:
    """protobuf 를 스키마 없이 펼친다 → [(필드 경로, 글 또는 정수)]. 길이 칸은 안쪽 묶음으로 먼저 읽어 보고
    (끝까지 맞아떨어질 때만), 안 되면 글로 — 글 먼저면 짧은 묶음이 우연히 글자로만 되어 있을 때 안쪽 칸을 놓친다."""
    out, i, n = [], 0, len(buf)
    while i < n:
        key, i = _varint(buf, i)
        f, wt = key >> 3, key & 7
        if not 0 < f < 1000:
            raise ValueError("field number")
        if wt == 0:
            v, i = _varint(buf, i)
            out.append((path + (f,), v))
        elif wt == 1:
            i += 8
        elif wt == 5:
            i += 4
        elif wt == 2:
            ln, i = _varint(buf, i)
            chunk = buf[i:i + ln]
            i += ln
            if i > n:
                raise ValueError("short")
            try:
                inner = fields(chunk, path + (f,)) if chunk else []
            except (ValueError, IndexError):
                inner = []
            if inner:
                out += inner
                continue
            try:
                s = chunk.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if s and sum(c.isprintable() or c in "\n\t" for c in s) / len(s) > 0.95:
                out.append((path + (f,), s))
        else:
            raise ValueError(f"wire type {wt}")
    return out


def first(items: list, path: tuple, kind=str):
    return next((v for p, v in items if p == path and isinstance(v, kind)), None)


def title_of(cid: str) -> str:
    p = AGY / "annotations" / f"{cid}.pbtxt"
    m = re.search(r'title:"((?:[^"\\]|\\.)*)"', p.read_text(encoding="utf-8", errors="ignore")) if p.is_file() else None
    return m.group(1) if m else ""


def conversations() -> list[tuple[str, str, float]]:
    """[(id, 제목, 마지막으로 바뀐 때)] 최근 것부터."""
    d = AGY / "conversations"
    found = [(p.stem, title_of(p.stem), p.stat().st_mtime) for p in d.glob("*.db")] if d.is_dir() else []
    return sorted(found, key=lambda t: -t[2])


def pick(cid: str = "", title: str = "") -> tuple[str, str] | None:
    convs = conversations()
    if cid:
        hit = [c for c in convs if c[0].startswith(cid)]
    elif title:
        hit = [c for c in convs if title.lower() in c[1].lower()]
    else:
        hit = [c for c in convs if FOREMAN_TITLE.search(c[1])] or convs
    return (hit[0][0], hit[0][1]) if hit else None


def tool_line(items: list) -> str:
    """도구 부르기 단계의 한 줄 요약(명령·파일)."""
    for _p, v in items:
        if isinstance(v, str) and v.startswith("{"):
            try:
                args = json.loads(v)
            except ValueError:
                continue
            what = args.get("CommandLine") or args.get("Path") or args.get("AbsolutePath") or ""
            if what:
                return " ".join(str(what).split())[:160]
    return ""


def read_steps(db: Path, tools: bool = False) -> list[dict]:
    """[{when, who: '선생님'|'작업반장'|'명령', text}] 차례대로."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("select idx, step_type, step_payload from steps where step_type in (?, ?) order by idx",
                           (USER_STEP, MODEL_STEP)).fetchall()
    finally:
        con.close()
    out = []
    for _idx, kind, payload in rows:
        try:
            items = fields(payload or b"")
        except (ValueError, IndexError):
            continue
        secs = first(items, TIME_PATH, int)
        when = datetime.fromtimestamp(secs) if secs else None
        if kind == USER_STEP:
            text = first(items, USER_TEXT)
            if text:
                out.append({"when": when, "who": "선생님", "text": text.strip()})
            continue
        text = first(items, MODEL_TEXT)
        if text and text.strip():
            out.append({"when": when, "who": "작업반장", "text": text.strip()})
        elif tools:
            line = tool_line(items)
            if line:
                out.append({"when": when, "who": "명령", "text": line})
    return out


def last_turns(steps: list[dict], turns: int) -> list[dict]:
    """선생님 말 turns 개 전부터 끝까지."""
    starts = [i for i, s in enumerate(steps) if s["who"] == "선생님"]
    return steps[starts[-turns]:] if len(starts) >= turns else steps


def render(steps: list[dict]) -> str:
    lines = []
    for s in steps:
        when = f"[{s['when']:%m-%d %H:%M}] " if s["when"] else ""
        if s["who"] == "명령":
            lines.append(f"{when}  🔧 {s['text']}")
        else:
            mark = "🧑 선생님" if s["who"] == "선생님" else "🤖 작업반장"
            lines += ["", f"{when}{mark}:", s["text"]]
    return "\n".join(lines).strip()


def opt(args: list[str], name: str, default: str = "") -> str:
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main(args: list[str]) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if "--list" in args:
        for cid, title, mtime in conversations()[:15]:
            print(f"{datetime.fromtimestamp(mtime):%m-%d %H:%M}  {cid[:8]}  {title or '(제목 없음)'}")
        return
    hit = pick(opt(args, "--id"), opt(args, "--title"))
    if not hit:
        sys.exit(f"Antigravity 대화를 못 찾았습니다({AGY / 'conversations'})")
    cid, title = hit
    db = AGY / "conversations" / f"{cid}.db"
    if "--raw" in args:   # 형식이 바뀌었을 때 칸 번호 찾기: 마지막 단계 몇 개의 긴 글 칸
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        for idx, kind, payload in con.execute("select idx, step_type, step_payload from steps order by idx desc limit 8"):
            for p, v in fields(payload or b""):
                if isinstance(v, str) and len(v) > 30:
                    print(idx, kind, p, v[:80].replace("\n", " / "))
        return
    steps = read_steps(db, tools="--tools" in args)
    shown = steps if "--all" in args else last_turns(steps, int(opt(args, "--turns", "6")))
    print(f"# Antigravity 대화 — {title or '(제목 없음)'} ({cid[:8]}, 단계 {len(steps)}개 중 {len(shown)}개)\n")
    print(render(shown) or "(읽은 글 없음 — 형식이 바뀌었으면 --raw)")


if __name__ == "__main__":
    main(sys.argv[1:])
