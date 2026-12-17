"""날짜가 없는 뒤 차시를 과목의 요일·교시에 맞춰 채운다 (ISSUE-059 복구용). 기본은 미리보기, --apply 일 때만 씀.

    python fill_blank_slots.py 국어 --pattern "월2,화4,수1,목12,금12" --start 2026-12-18 --skip 2026-12-25 2027-01-01
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

WEEKDAYS = "월화수목금"


def parse_pattern(text: str) -> dict[int, list[int]]:
    """'월2,목12' → {0: [2], 3: [1, 2]} (요일 한 글자 뒤의 숫자 하나하나가 교시)."""
    out = {}
    for part in text.replace(" ", "").split(","):
        if len(part) < 2 or part[0] not in WEEKDAYS or not part[1:].isdigit() or "0" in part[1:]:
            raise ValueError(f"요일·교시를 읽지 못했어요: {part!r}")
        out[WEEKDAYS.index(part[0])] = sorted({int(c) for c in part[1:]})
    return out


def plan_fill(lessons: list[dict], slots: list[dict], pattern: dict[int, list[int]], start: date, end: date,
              skip: set[str]) -> list[dict]:
    """마지막으로 날짜가 있는 차시 뒤부터, 비어 있는 칸에 진도 순서대로 넣을 계획. 아무것도 쓰지 않는다.

    lessons = 한 과목의 차시, slots = 전 과목의 시간표 행(다른 과목이 있는 칸은 건너뜀).
    돌려주는 값: [{lesson, slot_id(행이 없으면 None), slot_date, slot_period}]
    """
    mine = {row["id"]: row for row in lessons}
    last = max((int(mine[s["lesson_id"]].get("sort_order") or 0) for s in slots
                if s.get("lesson_id") in mine and s.get("slot_date")), default=0)
    by_lesson: dict = {}
    for s in slots:
        by_lesson.setdefault(s.get("lesson_id"), []).append(s)
    queue = []
    for row in sorted(lessons, key=lambda r: int(r.get("sort_order") or 0)):
        rows = by_lesson.get(row["id"], [])
        if int(row.get("sort_order") or 0) > last and all(r.get("status") == "planned" for r in rows):
            queue.append((row, rows[0]["id"] if rows else None))
    taken = {(s["slot_date"], int(s.get("slot_period") or 0)) for s in slots if s.get("slot_date")}
    plan, day = [], start
    while queue and day <= end:
        iso = day.isoformat()
        for period in pattern.get(day.weekday(), []):
            if queue and iso not in skip and (iso, period) not in taken:
                row, slot_id = queue.pop(0)
                plan.append({"lesson": row, "slot_id": slot_id, "slot_date": iso, "slot_period": period})
        day += timedelta(days=1)
    return plan


def apply_plan(plan: list[dict], db) -> None:
    """계획을 쓴다. 행이 있으면 고치고, 없으면 한 번에 추가한다."""
    spot = lambda p: {"slot_date": p["slot_date"], "slot_period": p["slot_period"], "slot_order": 1,
                      "status": "planned", "source": "manual_fill"}
    new = [{"lesson_id": p["lesson"]["id"], **spot(p), "memo": ""} for p in plan if p["slot_id"] is None]
    for p in plan:
        if p["slot_id"] is not None:
            db._patch(db.SLOTS, p["slot_id"], spot(p))
    if new:
        db._post(db.SLOTS, new)


def main(argv=None) -> int:
    import supabase_schedule as sm
    ap = argparse.ArgumentParser(description="빈 시간표 칸 채우기(기본 미리보기)")
    ap.add_argument("subject")
    ap.add_argument("--pattern", required=True)
    ap.add_argument("--start", required=True, type=date.fromisoformat)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--skip", nargs="*", default=[], help="수업 없는 날(YYYY-MM-DD)")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    subjects = sm._get(sm.SUBJECTS, name=f"eq.{args.subject}")
    if not subjects:
        print("과목을 찾지 못했어요.")
        return 1
    lessons = sm._get(sm.LESSONS, subject_id=f"eq.{subjects[0]['id']}")
    plan = plan_fill(lessons, sm._slots_joined(), parse_pattern(args.pattern), args.start,
                     args.end or args.start + timedelta(days=60), set(args.skip))
    for p in plan:
        print(f"{p['slot_date']} {p['slot_period']}교시  {p['lesson'].get('title', '')}")
    if not args.apply:
        print(f"미리보기 {len(plan)}개 — 아무것도 바꾸지 않았어요. 맞으면 --apply 를 붙여 다시 실행하세요.")
    else:
        apply_plan(plan, sm)
        print(f"{len(plan)}개를 시간표에 넣었어요.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    sys.exit(main())
