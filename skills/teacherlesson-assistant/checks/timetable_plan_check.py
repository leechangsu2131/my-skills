"""진짜 진도표를 읽기만 하며 ②(과목 바꾸기·맞바꾸기·자동 차시 선택) 불변식을 확인한다.

- 쓰기 함수(_patch/_post)는 시작 즉시 막고, changes.json·백업 폴더에도 쓰지 않는다.
- 학생·보호자 이름·비밀값은 출력하지 않는다(건수·날짜·교시·과목명·차시번호만).
- 이번 주·다음 주(월~금) 모든 조합을 메모리에서 돌려 1분 안에 끝낸다.
"""
from __future__ import annotations

import copy
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import supabase_schedule as sm  # noqa: E402
import timetable as tt  # noqa: E402


def _block_write(*_args, **_kwargs):
    raise RuntimeError("읽기 전용 확인 스크립트에서는 쓰기를 할 수 없어요.")


def _inversions(seq: list[int]) -> int:
    return sum(1 for i in range(len(seq)) for j in range(i + 1, len(seq)) if seq[i] > seq[j])


def _state_from_slots(slots: list[dict], lessons_by_id: dict, subjects_by_id: dict, min_date: str):
    all_planned: dict[str, set[str]] = {}
    dated_orders: dict[str, list[tuple[tuple, int]]] = {}
    done_ids: set[str] = set()
    for s in slots:
        lid = s.get("lesson_id") or (s.get("lesson") or {}).get("id")
        if s.get("status") == "done":
            done_ids.add(str(s.get("id") or ""))
            continue
        if s.get("status") != "planned":
            continue
        lesson = s.get("lesson") or lessons_by_id.get(lid)
        if not lesson:
            continue
        sub = (lesson.get("subject") or {}).get("name") or (subjects_by_id.get(lesson.get("subject_id")) or {}).get("name", "")
        if not sub:
            continue
        all_planned.setdefault(sub, set()).add(str(lid))
        if s.get("slot_date") and s["slot_date"] >= min_date:
            key = (s["slot_date"], sm._period(s.get("slot_period")) or 0, sm._period(s.get("slot_order")) or 1, str(s.get("id") or ""))
            dated_orders.setdefault(sub, []).append((key, int(lesson.get("sort_order") or 0)))
    orders = {sub: [so for _, so in sorted(rows, key=lambda x: x[0])] for sub, rows in dated_orders.items()}
    return all_planned, orders, done_ids


def _apply_virtual(base_slots: list[dict], plan: dict) -> list[dict]:
    by_id = {str(s["id"]): dict(s) for s in base_slots}
    for op in plan.get("slot_ops") or []:
        sid = str(op["slot_id"])
        if sid in by_id:
            by_id[sid].update(op["after"])
    out = list(by_id.values())
    for idx, row in enumerate(plan.get("new_slots") or []):
        nr = dict(row)
        nr.setdefault("id", f"virtual-new-{idx}")
        out.append(nr)
    return out


def _week_days(start: date) -> list[str]:
    monday = start - timedelta(days=start.weekday())
    return [(monday + timedelta(days=i)).isoformat() for i in range(5)]


def main() -> int:
    t0 = time.monotonic()
    today = sm._today()
    today_iso = today.isoformat()

    # 1) 진짜 DB 에서 한 번만 읽는다
    real_subjects = sm._get(sm.SUBJECTS, order="sort_order", select="id,name,sort_order")
    real_lessons = sm._get(sm.LESSONS, order="sort_order", select="id,legacy_lesson_id,subject_id,lesson_number,title,sort_order")
    real_slots_raw = sm._get(sm.SLOTS, order="slot_date,slot_period,slot_order", select="id,lesson_id,slot_date,slot_period,slot_order,status,source,memo")
    real_slots_joined = sm._slots_joined()

    # 2) 쓰기 함수 차단 + 메모리 조회로 교체(이후 네트워크 0회)
    sm._patch = _block_write
    sm._post = _block_write
    subjects_by_id = {s["id"]: s for s in real_subjects}
    lessons_by_id = {l["id"]: l for l in real_lessons}
    lessons_by_sub: dict[str, list[dict]] = {}
    for l in real_lessons:
        lessons_by_sub.setdefault(l.get("subject_id"), []).append(l)

    def mem_get(table, **params):
        def eq(name):
            v = params.get(name)
            return None if v is None else v.removeprefix("eq.")
        if table == sm.SUBJECTS:
            rows = list(real_subjects)
            if eq("id"):
                rows = [r for r in rows if r["id"] == eq("id")]
            if eq("name"):
                rows = [r for r in rows if r["name"] == eq("name")]
            return rows
        if table == sm.LESSONS:
            rows = list(real_lessons)
            if eq("subject_id"):
                rows = [r for r in rows if r["subject_id"] == eq("subject_id")]
            if eq("legacy_lesson_id"):
                rows = [r for r in rows if r["legacy_lesson_id"] == eq("legacy_lesson_id")]
            return rows
        if table == sm.SLOTS:
            return real_slots_raw
        raise RuntimeError(f"예상 밖 조회: {table}")

    sm._get = mem_get
    sm._slots_joined = lambda: real_slots_joined

    # 3) 이번 주·다음 주 시간표(읽기 전용 채우기)
    this_week = _week_days(today)
    next_week = _week_days(today + timedelta(days=7))
    all_days = this_week + next_week
    filled_by_day, _ = tt.fill_range(
        date.fromisoformat(all_days[0]),
        date.fromisoformat(all_days[-1]),
        {},
    )
    filled_map: dict[tuple[str, int], dict] = {}
    for d_iso, rows in filled_by_day.items():
        for r in rows:
            p = r.get("period")
            if p is not None:
                filled_map[(d_iso, int(p))] = r

    # 4) 자동 차시 선택 점검
    done_lesson_ids = {
        s.get("lesson_id") or (s.get("lesson") or {}).get("id")
        for s in real_slots_joined
        if s.get("status") == "done"
    }
    auto_bad = 0
    subj_items = tt.available_subjects(sm, today=today)
    print(f"[기준일] {today_iso} / 과목 {len(subj_items)}개 / 슬롯 {len(real_slots_joined)}개")
    for item in subj_items:
        fp = item.get("first_planned")
        if not fp:
            if item.get("has_lessons"):
                print(f"  자동선택 {item['name']}: 남은 차시 없음 (과목만 바꾸기 가능)")
            continue
        sd = fp.get("slot_date")
        sid = fp.get("slot_id")
        slot_row = next((s for s in real_slots_joined if s.get("id") == sid), None)
        lid = slot_row.get("lesson_id") if slot_row else None
        reason = ""
        if slot_row is None:
            reason = "슬롯 없음"
        elif sd and sd < today_iso:
            reason = f"지난 날짜({sd})"
        elif not sd and slot_row.get("source") != "manual_subject_change":
            reason = "밀려난 차시가 아닌 날짜 없음"
        elif lid in done_lesson_ids:
            reason = "이미 완료한 차시"
        if reason:
            auto_bad += 1
            print(f"  [어긋남] 자동선택 {item['name']}: {reason}")
        else:
            where = f"{sd} {fp.get('slot_period')}교시" if sd else "날짜없음(밀림)"
            print(f"  자동선택 {item['name']}: {where} ({fp.get('lesson_number')}차시)")

    # 5) 기준 상태
    base_all, base_orders, base_done_slots = _state_from_slots(real_slots_joined, lessons_by_id, subjects_by_id, today_iso)
    base_inv = {k: _inversions(v) for k, v in base_orders.items()}
    pre_inverted = {k: v for k, v in base_inv.items() if v > 0}
    if pre_inverted:
        print(f"[원래 순서 어긋난 과목] {pre_inverted}")

    # 대상 칸 모음: 이번 주·다음 주에서 실제 슬롯/채워진 교시가 있는 칸 + 1~6교시
    cells_by_week = []
    for week in (this_week, next_week):
        cells = []
        for d_iso in week:
            for p in range(1, 7):
                cells.append((d_iso, p))
        cells_by_week.append(cells)

    done_cell_set = {
        (s["slot_date"], sm._period(s.get("slot_period")) or 0)
        for s in real_slots_joined
        if s.get("status") == "done" and s.get("slot_date")
    }

    replace_checked = 0
    replace_ok = 0
    replace_bad_set = 0
    replace_bad_order = 0
    replace_bad_done = 0
    replace_bad_hash = 0
    samples: list[str] = []

    subject_names = [i["name"] for i in subj_items]
    for week_cells in cells_by_week:
        for d_iso, p in week_cells:
            for new_sub in subject_names:
                replace_checked += 1
                body = {"mode": "replace", "target_date": d_iso, "target_period": p, "new_subject": new_sub}
                plan = sm.plan_subject_replace(real_slots_joined, body)
                if plan.get("status") != "success":
                    continue
                replace_ok += 1
                if (d_iso, p) in done_cell_set:
                    replace_bad_done += 1
                    if len(samples) < 5:
                        samples.append(f"replace done 통과: {d_iso} {p} -> {new_sub}")
                h = tt.plan_fingerprint(plan)
                if not h or h != tt.plan_fingerprint(plan):
                    replace_bad_hash += 1
                after_slots = _apply_virtual(real_slots_joined, plan)
                after_all, after_orders, after_done_slots = _state_from_slots(after_slots, lessons_by_id, subjects_by_id, today_iso)
                # 새로 추가된 차시 ID만 예외 허용
                added_lids = {str(r.get("lesson_id")) for r in (plan.get("new_slots") or [])}
                all_bad = False
                for sub in set(base_all) | set(after_all):
                    diff_removed = base_all.get(sub, set()) - after_all.get(sub, set())
                    diff_added = after_all.get(sub, set()) - base_all.get(sub, set()) - added_lids
                    if diff_removed or diff_added:
                        all_bad = True
                if all_bad or after_done_slots != base_done_slots:
                    replace_bad_set += 1
                    if len(samples) < 5:
                        samples.append(f"replace 차시모음 어긋남: {d_iso} {p} -> {new_sub}")
                order_bad = False
                for sub, seq in after_orders.items():
                    if _inversions(seq) > base_inv.get(sub, 0):
                        order_bad = True
                        if len(samples) < 5:
                            samples.append(f"replace 순서 역전: {d_iso} {p} -> {new_sub} ({sub})")
                if order_bad:
                    replace_bad_order += 1

    # 6) 맞바꾸기: 같은 주 내 모든 교시 쌍
    swap_checked = 0
    swap_ok = 0
    swap_bad_set = 0
    swap_bad_order = 0
    swap_bad_done = 0
    swap_bad_hash = 0
    for week_cells in cells_by_week:
        for i in range(len(week_cells)):
            da, pa = week_cells[i]
            info_a = filled_map.get((da, pa), {})
            for j in range(i + 1, len(week_cells)):
                db_, pb = week_cells[j]
                info_b = filled_map.get((db_, pb), {})
                swap_checked += 1
                plan = sm.plan_period_swap(
                    real_slots_joined, da, pa, db_, pb,
                    subject_a=str(info_a.get("subject") or ""),
                    subject_b=str(info_b.get("subject") or ""),
                    title_a=str(info_a.get("title") or ""),
                    title_b=str(info_b.get("title") or ""),
                    today=today,
                )
                if plan.get("status") != "success":
                    continue
                swap_ok += 1
                if (da, pa) in done_cell_set or (db_, pb) in done_cell_set:
                    swap_bad_done += 1
                    if len(samples) < 5:
                        samples.append(f"swap done 통과: {da} {pa} <-> {db_} {pb}")
                h = tt.plan_fingerprint(plan)
                if not h or h != tt.plan_fingerprint(plan):
                    swap_bad_hash += 1
                after_slots = _apply_virtual(real_slots_joined, plan)
                after_all, after_orders, after_done_slots = _state_from_slots(after_slots, lessons_by_id, subjects_by_id, today_iso)
                if after_all != base_all or after_done_slots != base_done_slots:
                    swap_bad_set += 1
                    if len(samples) < 5:
                        samples.append(f"swap 차시모음 어긋남: {da} {pa} <-> {db_} {pb}")
                order_bad = False
                for sub, seq in after_orders.items():
                    if _inversions(seq) > base_inv.get(sub, 0):
                        order_bad = True
                        if len(samples) < 5:
                            samples.append(f"swap 순서 역전: {da} {pa} <-> {db_} {pb} ({sub})")
                if order_bad:
                    swap_bad_order += 1

    elapsed = time.monotonic() - t0
    print(f"[자동선택] 어긋남={auto_bad}")
    print(f"[바꾸기] 검사={replace_checked} 성공={replace_ok} 차시어긋남={replace_bad_set} 순서역전={replace_bad_order} 완료통과={replace_bad_done} 지문오류={replace_bad_hash}")
    print(f"[맞바꾸기] 검사={swap_checked} 성공={swap_ok} 차시어긋남={swap_bad_set} 순서역전={swap_bad_order} 완료통과={swap_bad_done} 지문오류={swap_bad_hash}")
    print(f"[걸린 시간] {elapsed:.2f}초")
    for line in samples:
        print("  예시:", line)
    total_bad = (
        auto_bad + replace_bad_set + replace_bad_order + replace_bad_done + replace_bad_hash
        + swap_bad_set + swap_bad_order + swap_bad_done + swap_bad_hash
    )
    print(f"[합계 어긋남] {total_bad}")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
