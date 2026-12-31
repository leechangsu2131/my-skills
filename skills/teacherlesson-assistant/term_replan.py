"""남은 수업 다시 짜기 — 나이스 주간학습의 실제 교시에 남은 차시를 다시 놓는다(학년말·주간 진도 조정).

    python term_replan.py grid 2026-12-28 2027-01-08        # 나이스 교시표 보기(읽기만)
    python term_replan.py show 계획.json                     # 계획을 표로 + 어긋난 곳 검사(읽기만)
    python term_replan.py apply 계획.json                    # 무엇이 바뀌는지 미리보기(읽기만)
    python term_replan.py apply 계획.json --apply            # 백업하고 진도표(Supabase)에 쓰고 다시 읽어 확인
    python term_replan.py undo <백업.json> --apply           # 되돌리기

계획 파일(JSON)
    {"title": "...", "start": "2026-12-28", "end": "2027-01-08",
     "cells": [{"date": "2026-12-28", "period": 1, "do": "국어", "key": "lesson-0450", "what": "할 일", "note": "참고"}],
     "done":  [{"key": "lesson-0516", "note": "왜 끝냄으로 두는지"}],
     "later": [{"key": "lesson-0284", "note": "날짜를 비워 두는 까닭"}]}
    - key 가 없는 칸(자율·진로·동아리 등 진도표에 없는 수업)은 진도표에 쓰지 않고, 화면이 이 파일에서 바로 읽어 보여 준다(with_plan_cells).
    - 진도표의 상태는 planned·done 둘뿐이라, 안 하기로 한 차시는 done(+까닭 메모)이나 later 로 둔다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "_shared"))
from skill_env import data_dir  # noqa: E402

WEEKDAYS = "월화수목금토일"
SOURCE = "replan"
FIELDS = ("slot_date", "slot_period", "slot_order", "status", "source", "memo")
NEIS_CACHE_KEY = "teacherlessonNeisCache"
NEIS_EXTENSION_NAME = "NEIS 오늘의 수업"   # teacherlesson-from-neis/extension/manifest.json 의 name


class PlanError(Exception):
    """화면에 그대로 보여 줘도 되는 쉬운 말 이유."""


# ──────────────────────────── 나이스 교시표 ────────────────────────────

def neis_file() -> Path:
    return data_dir("teacherlesson-assistant") / "neis_week.json"


def read_neis_from_chrome(port: int = 9222) -> dict:
    """나이스 확장이 크롬에 저장해 둔 주간학습을 읽는다. 나이스 탭은 건드리지 않고, 확장 저장소만 읽는다."""
    import websocket

    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as res:
        targets = json.load(res)
    script = (f"chrome.runtime.getManifest().name === {json.dumps(NEIS_EXTENSION_NAME)}"
              f" ? chrome.storage.local.get({json.dumps(NEIS_CACHE_KEY)}).then(v => JSON.stringify(v)) : ''")
    for target in targets:
        if target.get("type") != "service_worker" or not target.get("url", "").startswith("chrome-extension://"):
            continue
        ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=15, suppress_origin=True)
        try:
            ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                "params": {"expression": script, "awaitPromise": True, "returnByValue": True}}))
            reply = {}
            while reply.get("id") != 1:
                reply = json.loads(ws.recv())
        finally:
            ws.close()
        value = reply.get("result", {}).get("result", {}).get("value")
        if value:
            cache = json.loads(value).get(NEIS_CACHE_KEY) or {}
            if cache.get("records"):
                return cache
    raise PlanError("나이스 확장에 저장된 주간학습이 없어요.")


def load_neis(refresh: bool = True) -> dict:
    """크롬에서 새로 읽어 파일에 두고, 크롬이 꺼져 있으면 전에 읽어 둔 파일을 쓴다."""
    path = neis_file()
    if refresh:
        try:
            cache = read_neis_from_chrome()
            kept = {"updatedAt": cache.get("updatedAt"), "records": cache["records"]}
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
            return kept
        except Exception as exc:  # 크롬 꺼짐·확장 잠듦·websocket 없음 → 저장해 둔 것
            print(f"(크롬에서 못 읽어 저장해 둔 교시표를 씁니다: {exc})", file=sys.stderr)
    if not path.is_file():
        raise PlanError("나이스 교시표가 없어요. 나이스 [주간학습안내작성]을 한 번 조회한 뒤 다시 해 주세요.")
    return json.loads(path.read_text(encoding="utf-8"))


def grid(records: list[dict], start: str, end: str) -> dict[tuple[str, int], dict]:
    return {(r["date"], int(r["period"])): r for r in records
            if start <= r["date"] <= end and str(r.get("period", "")).isdigit()}


# ──────────────────────────── 계획 검사(순수 함수) ────────────────────────────

def day_label(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})"


def slot_for(rows: list[dict], term_start: str) -> dict | None:
    """그 차시를 옮길 시간표 행: 아직 안 한 행 가운데 이번 학기 것(가장 늦은 날짜), 없으면 날짜 없는 행."""
    planned = [r for r in rows if r.get("status") == "planned"]
    dated = [r for r in planned if (r.get("slot_date") or "") >= term_start]
    if dated:
        return max(dated, key=lambda r: (r["slot_date"], int(r.get("slot_period") or 0)))
    return next((r for r in planned if not r.get("slot_date")), None)


def check(plan: dict, lessons: list[dict], slots: list[dict], subjects: dict, neis: dict, today: str,
          term_start: str) -> tuple[list[dict], list[str], list[str]]:
    """→ (바꿀 것, 막는 문제, 알릴 것). 아무것도 쓰지 않는다."""
    errors, notes, ops = [], [], []
    by_key = {l.get("legacy_lesson_id"): l for l in lessons if l.get("legacy_lesson_id")}
    rows_of = defaultdict(list)
    for s in slots:
        rows_of[s.get("lesson_id")].append(s)

    seen, used, last_sort = set(), {}, {}
    items = [("cell", c) for c in sorted(plan.get("cells", []), key=lambda c: (c["date"], int(c["period"])))]
    items += [("done", c) for c in plan.get("done", [])] + [("later", c) for c in plan.get("later", [])]
    for kind, c in items:
        where = f"{day_label(c['date'])} {c['period']}교시" if kind == "cell" else c.get("key", "")
        if kind == "cell":
            spot = (c["date"], int(c["period"]))
            if spot in used:
                errors.append(f"{where}: 한 교시에 두 가지가 들어 있어요.")
            used[spot] = c
            if not plan["start"] <= c["date"] <= plan["end"]:
                errors.append(f"{where}: 계획 기간 밖이에요.")
            if c["date"] < today:
                errors.append(f"{where}: 지난 날짜예요.")
            if neis and spot not in neis:
                notes.append(f"{where}: 나이스 주간학습에 없는 교시예요.")
        key = c.get("key")
        if not key:
            if kind != "cell":
                errors.append("done·later 에는 key 가 있어야 해요.")
            continue
        lesson = by_key.get(key)
        if lesson is None:
            errors.append(f"{where}: 진도표에 없는 차시예요({key}).")
            continue
        if key in seen:
            errors.append(f"{where}: 같은 차시가 두 번 들어 있어요({key}).")
            continue
        seen.add(key)
        subject = subjects.get(lesson["subject_id"], "")
        if kind == "cell":
            if c.get("do") != subject:
                errors.append(f"{where}: 계획은 {c.get('do')}, 차시는 {subject}예요({key}).")
            order = int(lesson.get("sort_order") or 0)
            if order < last_sort.get(subject, 0):
                notes.append(f"{where}: {subject} 차시 순서가 앞뒤로 바뀌어 있어요.")
            last_sort[subject] = max(order, last_sort.get(subject, 0))
        rows = rows_of[lesson["id"]]
        slot = slot_for(rows, term_start)
        if slot is None:
            if kind == "done" and any((r.get("slot_date") or "") >= term_start for r in rows):
                notes.append(f"{key}: 이미 끝난 차시라 그대로 둬요.")
            else:
                errors.append(f"{where}: 옮길 시간표 행이 없어요({key}).")
            continue
        memo = " · ".join(x for x in (c.get("what"), c.get("note")) if x)[:300]
        after = {"slot_date": c.get("date"), "slot_period": c.get("period"), "slot_order": 1,
                 "status": "planned", "source": SOURCE, "memo": memo}
        if kind == "done":
            after.update({k: slot.get(k) for k in ("slot_date", "slot_period", "slot_order")}, status="done")
        elif kind == "later":
            after.update(slot_date=None, slot_period=None)
        before = {k: slot.get(k) for k in FIELDS}
        if before != after:
            ops.append({"slot_id": slot["id"], "key": key, "subject": subject, "title": lesson.get("title") or "",
                        "before": before, "after": after})

    moved = {op["slot_id"] for op in ops}
    names = {l["id"]: l for l in lessons}
    for s in slots:
        if s["id"] in moved or s.get("status") != "planned" or not s.get("slot_date"):
            continue
        lesson = names.get(s.get("lesson_id"), {})
        if lesson.get("legacy_lesson_id") in seen and (s["slot_date"], s.get("slot_period")) in {
                (c["date"], c["period"]) for c in plan.get("cells", []) if c.get("key") == lesson.get("legacy_lesson_id")}:
            continue  # 이미 계획대로 놓여 있음
        label = f"{subjects.get(lesson.get('subject_id'), '')} {lesson.get('title', '')} ({lesson.get('legacy_lesson_id')})"
        spot = (s["slot_date"], int(s.get("slot_period") or 0))
        if spot in used:
            errors.append(f"{day_label(spot[0])} {spot[1]}교시: 계획에 없는 차시가 이미 있어요 — {label}")
        elif max(today, plan["start"]) <= s["slot_date"] <= plan["end"]:
            notes.append(f"{day_label(spot[0])} {spot[1]}교시: 계획에서 빠진 차시 — {label}")
        elif term_start <= s["slot_date"] < today:
            notes.append(f"{day_label(spot[0])}에 못 끝낸 채 남은 차시 — {label}")
    if neis:
        for spot, r in sorted(neis.items()):
            if spot not in used:
                notes.append(f"{day_label(spot[0])} {spot[1]}교시 {r['subject']}: 계획에 안 적은 교시예요.")
    return ops, errors, notes


def table(plan: dict, neis: dict) -> str:
    lines = ["| 날 | 교시 | 나이스 | 할 수업 | 내용 |", "|---|---|---|---|---|"]
    shown = ""
    for c in sorted(plan["cells"], key=lambda c: (c["date"], int(c["period"]))):
        label = day_label(c["date"])
        body = " — ".join(x for x in (c.get("what"), c.get("note")) if x).replace("|", "/")
        was = neis.get((c["date"], int(c["period"])), {}).get("subject", "")
        lines.append(f"| {label if label != shown else ''} | {c['period']} | {was} | {c['do']} | {body} |")
        shown = label
    return "\n".join(lines)


# ──────────────────────────── 화면에 보태기 ────────────────────────────

def onedrive_data_dir() -> Path | None:
    """두 PC 가 같이 쓰는 OneDrive 안의 teacherlesson-assistant 데이터 폴더."""
    for base in (os.environ.get("OneDriveCommercial"), os.environ.get("OneDrive"), Path.home() / "OneDrive - gyo6.net"):
        folder = Path(base) / "95. 개인" / "my-skills-data" / "teacherlesson-assistant" if base else None
        if folder and folder.parent.is_dir():
            return folder
    return None


def plan_dir() -> Path | None:
    """계획 파일 폴더(두 PC 가 같이 쓰는 OneDrive). OneDrive 가 없으면 None."""
    base = onedrive_data_dir()
    folder = base / "replan" if base else None
    return folder if folder and folder.is_dir() else None


def with_plan_cells(day: date, lessons: list[dict], folder: Path | None = None,
                    plans: list[dict] | None = None) -> list[dict]:
    """진도표가 비워 둔 교시에 계획의 '차시 없는 수업'(체육·자율·동아리·진로·전담)을 보탠다. 읽기만 한다.

    진도표에 수업이 있는 교시는 늘 진도표가 먼저다. 그날이 든 계획이 여럿이면 가장 나중에 고친 것을 쓴다.
    plans 를 넘기면 폴더를 다시 읽지 않는다(timetable.fill_range 에서 요청당 한 번만 읽을 때 사용).
    계획 파일이 없거나 깨져도 수업 화면은 그대로 떠야 하므로 받은 목록을 돌려준다.
    """
    iso = day.isoformat()
    try:
        if plans is None:
            folder = folder or plan_dir()
            loaded = []
            for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if folder else []:
                loaded.append(json.loads(path.read_text(encoding="utf-8")))
            plans = loaded
        for plan in plans:
            if not plan["start"] <= iso <= plan["end"]:
                continue
            taken = {l.get("period") for l in lessons}
            extra = [{"period": int(c["period"]), "subject": c["do"], "unit": "", "lesson": "", "lesson_part": "",
                      "title": c.get("what") or "", "record_key": "", "slot_id": None, "status": "", "has_pdf": False,
                      "plan_note": c.get("note") or "", "plan_only": True, "from": "계획"}
                     for c in plan.get("cells", [])
                     if c["date"] == iso and not c.get("key") and int(c["period"]) not in taken]
            return sorted([*lessons, *extra], key=lambda l: l.get("period") or 99)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"[replan] 계획 파일을 못 읽어 진도표만 보여 줍니다: {type(exc).__name__}: {exc}", file=sys.stderr)
    return lessons


# ──────────────────────────── 진도표 쓰기 ────────────────────────────

def _spot(v: dict) -> str:
    when = f"{day_label(v['slot_date'])} {v['slot_period']}교시" if v.get("slot_date") else "날짜 없음"
    return when + (" 끝냄" if v.get("status") == "done" else "")


def write(ops: list[dict], db, backup_dir: Path, now: datetime) -> Path:
    """바꾸기 전 값을 먼저 파일에 남기고 쓴 뒤, 다시 읽어 같은지 본다."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    path = backup_dir / f"before_replan_{now:%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(ops, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        for op in ops:
            db._patch(db.SLOTS, op["slot_id"], op["after"])
        now_rows = {s["id"]: s for s in db._get(db.SLOTS)}
    except Exception as exc:
        raise PlanError(f"쓰다가 멈췄어요({exc}). 되돌리려면: undo \"{path}\" --apply") from exc
    wrong = [op["key"] for op in ops
             if any(now_rows.get(op["slot_id"], {}).get(k) != v for k, v in op["after"].items())]
    if wrong:
        raise PlanError(f"다시 읽어 보니 다른 차시가 있어요: {', '.join(wrong)}. 되돌리려면: undo \"{path}\" --apply")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="남은 수업 다시 짜기(기본은 읽기만)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grid"); g.add_argument("start"); g.add_argument("end")
    for name in ("show", "apply", "undo"):
        p = sub.add_parser(name); p.add_argument("file", type=Path)
        if name != "show":
            p.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "grid":
            cache = load_neis()
            print(f"나이스에서 읽은 때: {cache.get('updatedAt')}")
            for (d, p), r in sorted(grid(cache["records"], args.start, args.end).items()):
                print(f"{day_label(d)} {p} {r['subject']} | {r.get('content', '')} | {r.get('textbook_page', '')}")
            return 0
        import supabase_schedule as sm
        backups = data_dir("teacherlesson-assistant") / "schedule_backups"
        data = json.loads(args.file.read_text(encoding="utf-8"))
        if args.cmd == "undo":
            ops = [{**op, "before": op["after"], "after": op["before"]} for op in data]
        else:
            neis = grid(load_neis()["records"], data["start"], data["end"])
            start = date.fromisoformat(data["start"])
            term_start = data.get("term_start") or f"{start.year - (start.month < 3)}-{'03-01' if 3 <= start.month < 8 else '08-15'}"
            ops, errors, notes = check(data, sm._get(sm.LESSONS), sm._get(sm.SLOTS),
                                       {s["id"]: s["name"] for s in sm._get(sm.SUBJECTS)}, neis,
                                       date.today().isoformat(), term_start)
            if args.cmd == "show":
                print(table(data, neis) + "\n")
            for n in notes:
                print("· " + n)
            for e in errors:
                print("❌ " + e)
            if errors:
                return 1
        if args.cmd == "show":
            return 0
        for op in ops:
            print(f"{op['subject']} {' '.join(op['title'].split())[:34]} ({op['key']}): {_spot(op['before'])} → {_spot(op['after'])}")
        if not args.apply:
            print(f"미리보기 {len(ops)}개 — 아무것도 바꾸지 않았어요. 맞으면 --apply")
            return 0
        print(f"{len(ops)}개를 바꾸고 다시 읽어 확인했어요. 백업: {write(ops, sm, backups, datetime.now())}")
        return 0
    except PlanError as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
