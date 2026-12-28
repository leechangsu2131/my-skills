"""Supabase-backed schedule reads and progress mutations for the lesson assistant."""
from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
import truststore

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
from skill_env import load_env  # noqa: E402

SUBJECTS = "lesson_subjects"
UNITS = "lesson_units"
LESSONS = "lesson_lessons"
SLOTS = "lesson_slots"
LESSON_REL = "id,lesson_id,slot_date,slot_period,slot_order,status,source,memo,lesson:lesson_lessons(id,legacy_lesson_id,subject_id,unit_id,lesson_number,title,pdf_path,start_page,end_page,note,sort_order,subject:lesson_subjects(id,name,color),unit:lesson_units(name))"


_sessions: dict = {}          # (url, key) → Session. 요청마다 새 연결(TLS 악수)을 맺던 것을 재사용해 빠르게 한다
_sessions_lock = threading.Lock()
_PROGRESS_LOCK = threading.Lock()  # 진도 읽기·변경을 한 요청씩 처리
_truststore_done = False


def _client():
    global _truststore_done
    load_env()
    url = (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not url or not key:
        raise RuntimeError("중앙 .env에 SUPABASE_URL과 SUPABASE_SERVICE_ROLE_KEY가 필요합니다.")
    with _sessions_lock:
        if not _truststore_done:
            truststore.inject_into_ssl()
            _truststore_done = True
        session = _sessions.get((url, key))
        if session is None:
            session = requests.Session()
            session.headers.update({"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            adapter = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=8)  # 동시 갱신용 연결 8개까지
            session.mount("https://", adapter); session.mount("http://", adapter)
            _sessions[(url, key)] = session
    return url, session


def _parallel(fn, items, workers: int = 6):
    """items 마다 fn 을 동시에 실행한다(슬롯 여러 개를 하나씩 차례로 고치면 요청 수만큼 기다려야 해서).
    하나라도 실패하면 첫 오류를 그대로 올린다. 한 번에 한 행씩만 건드리는 갱신이라 서로 영향이 없다."""
    items = list(items)
    if len(items) <= 1:
        return [fn(i) for i in items]
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as pool:
        return list(pool.map(fn, items))


def _get(table, **params):
    url, session = _client()
    out, offset = [], 0
    while True:
        query = {"select": "*", "limit": 1000, "offset": offset, **params}
        response = session.get(f"{url}/rest/v1/{table}", params=query, timeout=30)
        if not response.ok:
            raise RuntimeError(f"Supabase {table} 조회 실패 ({response.status_code})")
        rows = response.json()
        out.extend(rows)
        if len(rows) < 1000:
            return out
        offset += len(rows)


def _patch(table, row_id, values):
    url, session = _client()
    response = session.patch(
        f"{url}/rest/v1/{table}", params={"id": f"eq.{row_id}"},
        headers={"Prefer": "return=representation"}, json=values, timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Supabase {table} 갱신 실패 ({response.status_code})")
    return response.json()


def _post(table, values):
    url, session = _client()
    response = session.post(
        f"{url}/rest/v1/{table}", headers={"Prefer": "return=representation"},
        json=values, timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Supabase {table} 추가 실패 ({response.status_code})")
    return response.json()


def _period(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def lesson_display_labels(lessons: list[dict]) -> dict:
    """Build display-only lesson numbers within each subject and unit."""
    labels = {}
    groups = {}
    for lesson in lessons:
        groups.setdefault((lesson.get("subject_id"), lesson.get("unit_id")), []).append(lesson)
    for group in groups.values():
        ordered = sorted(group, key=lambda row: (int(row.get("sort_order") or 0), str(row.get("id") or "")))
        numbered = []
        next_number = 1
        for lesson in ordered:
            number = _period(lesson.get("lesson_number"))
            if number is None:
                number = next_number
            next_number = number + 1
            numbered.append((lesson, number))
        start = 0
        while start < len(numbered):
            title = str(numbered[start][0].get("title") or "").strip()
            end = start + 1
            while title and end < len(numbered) and str(numbered[end][0].get("title") or "").strip() == title:
                end += 1
            run = numbered[start:end]
            first, last = run[0][1], run[-1][1]
            display = str(first) if len(run) == 1 else f"{first}~{last}"
            for index, (lesson, number) in enumerate(run, 1):
                labels[lesson.get("id")] = {
                    "number": number,
                    "lesson": display,
                    "lesson_part": f"{index}/{len(run)}" if len(run) > 1 else "",
                }
            start = end
    return labels


def day_schedule(day: date) -> list[dict]:
    # PostgREST relation names match the workspace schema.
    slots = _get(SLOTS, slot_date=f"eq.{day.isoformat()}", order="slot_period,slot_order", select=LESSON_REL)
    if not slots:
        return []
    lessons = _get(LESSONS, order="sort_order", select="id,subject_id,unit_id,lesson_number,title,sort_order")
    display_labels = lesson_display_labels(lessons)
    rows = []
    for slot in slots:
        lesson = slot.get("lesson") or {}
        subject = lesson.get("subject") or {}
        unit = lesson.get("unit") or {}
        label = display_labels.get(lesson.get("id"), {})
        rows.append({
            "period": _period(slot.get("slot_period")), "subject": subject.get("name", ""),
            "unit": unit.get("name", ""), "lesson": label.get("lesson", str(lesson.get("lesson_number") or "")),
            "lesson_part": label.get("lesson_part", ""),
            "title": lesson.get("title") or "", "record_key": lesson.get("legacy_lesson_id") or "",
            "slot_id": slot.get("id"), "status": slot.get("status", "planned"),
            "has_pdf": bool(lesson.get("pdf_path")),
            "plan_note": (slot.get("memo") or "") if slot.get("source") == "replan" else "",
            "_lesson_sort": int(lesson.get("sort_order") or 0),
            "_slot_order": slot.get("slot_order") or 0,
            "_manual_catch_up": slot.get("source") == "manual_catch_up" and slot.get("status", "planned") == "planned",
        })
    # A completed previous lesson can share a period with the current planned
    # lesson. Prefer planned rows. If every row is complete, show the latest
    # lesson in curriculum order rather than whichever duplicate PostgREST
    # happened to return first (e.g. lesson 1 masking lesson 4 on the same day).
    # Among planned rows, a lesson the teacher just chose with "여기부터 다시 잡기"
    # (catch-up, still planned) comes first, newest choice first. Otherwise an
    # earlier lesson chosen for a period that already holds a later planned lesson
    # would never show (ISSUE-033). When it is done, the later lesson shows again.
    def rank(row):
        manual = row["_manual_catch_up"]
        return (
            row["status"] != "planned",
            not manual,
            -row["_slot_order"] if manual else 0,
            -row["_lesson_sort"],
            -row["_slot_order"],
        )

    by_period = {}
    for row in rows:
        key = row["period"] if row["period"] is not None else row["slot_id"]
        previous = by_period.get(key)
        if previous is None or rank(row) < rank(previous):
            by_period[key] = row
    selected = list(by_period.values())
    for row in selected:
        row.pop("_lesson_sort", None)
        row.pop("_slot_order", None)
        row.pop("_manual_catch_up", None)
    return sorted(selected, key=lambda x: x["period"] or 99)


def schedule_range(start: date, end: date) -> dict[str, list[dict]]:
    """Read only lesson slots in a bounded date range, grouped by date."""
    if end < start or (end - start).days > 41:
        raise ValueError("시간표 조회 범위는 42일 안이어야 합니다.")
    slots = _get(SLOTS, **{
        "and": f"(slot_date.gte.{start.isoformat()},slot_date.lte.{end.isoformat()})",
        "order": "slot_date,slot_period,slot_order", "select": LESSON_REL,
    })
    lessons = _get(LESSONS, order="sort_order", select="id,subject_id,unit_id,lesson_number,title,sort_order")
    display_labels = lesson_display_labels(lessons)
    by_day: dict[str, dict[object, dict]] = {}
    for slot in slots:
        day_key = str(slot.get("slot_date") or "")
        lesson = slot.get("lesson") or {}
        if not day_key or not lesson:
            continue
        subject = lesson.get("subject") or {}
        unit = lesson.get("unit") or {}
        label = display_labels.get(lesson.get("id"), {})
        row = {
            "period": _period(slot.get("slot_period")), "subject": subject.get("name", ""),
            "unit": unit.get("name", ""), "lesson": label.get("lesson", str(lesson.get("lesson_number") or "")),
            "lesson_part": label.get("lesson_part", ""), "title": lesson.get("title") or "",
            "record_key": lesson.get("legacy_lesson_id") or "", "slot_id": slot.get("id"),
            "status": slot.get("status", "planned"),
            "plan_note": (slot.get("memo") or "") if slot.get("source") == "replan" else "",
            "_lesson_sort": int(lesson.get("sort_order") or 0),
            "_slot_order": slot.get("slot_order") or 0,
            "_manual_catch_up": slot.get("source") == "manual_catch_up" and slot.get("status", "planned") == "planned",
        }
        key = row["period"] if row["period"] is not None else row["slot_id"]
        previous = by_day.setdefault(day_key, {}).get(key)
        def rank(item):
            manual = item["_manual_catch_up"]
            return (item["status"] != "planned", not manual,
                    -item["_slot_order"] if manual else 0, -item["_lesson_sort"], -item["_slot_order"])
        if previous is None or rank(row) < rank(previous):
            by_day[day_key][key] = row

    out: dict[str, list[dict]] = {}
    for offset in range((end - start).days + 1):
        day_key = (start + timedelta(days=offset)).isoformat()
        rows = list(by_day.get(day_key, {}).values())
        for row in rows:
            row.pop("_lesson_sort", None)
            row.pop("_slot_order", None)
            row.pop("_manual_catch_up", None)
        out[day_key] = sorted(rows, key=lambda item: item["period"] or 99)
    return out


OVERDUE_DAYS_BACK = 14     # 오늘 앞 며칠까지 '지난 미완료 차시'를 찾을지(그보다 오래된 것은 알림에 안 뜸)
OVERDUE_LIMIT = 30


def overdue_planned(day: date, days_back: int = OVERDUE_DAYS_BACK) -> list[dict]:
    """오늘(day) 앞 날짜에 미완료(planned)로 남은 슬롯을 읽는다. 읽기만 한다(DB 를 바꾸지 않음, ISSUE-043).

    오늘 앞 days_back 일 안의 슬롯만 보고, 같은 차시(record_key)가 여러 슬롯에 남아 있으면 가장 최근 것 하나만 돌려준다.
    결과: 오래된 날짜부터 최대 OVERDUE_LIMIT 개, 각 항목 {subject, unit, lesson, title, record_key, slot_id, original_date, original_period}.
    """
    start = day - timedelta(days=days_back)
    slots = _get(SLOTS, **{"and": f"(slot_date.gte.{start.isoformat()},slot_date.lt.{day.isoformat()})"},
                 status="eq.planned", order="slot_date,slot_period,slot_order", select=LESSON_REL)
    latest: dict[str, dict] = {}
    for slot in slots:
        slot_date = str(slot.get("slot_date") or "")[:10]
        lesson = slot.get("lesson") or {}
        key = lesson.get("legacy_lesson_id") or ""
        if slot.get("status") != "planned" or not slot_date or not key or slot_date >= day.isoformat():
            continue
        row = {
            "subject": (lesson.get("subject") or {}).get("name", ""),
            "unit": (lesson.get("unit") or {}).get("name", ""),
            "lesson": str(lesson.get("lesson_number") or ""),
            "title": lesson.get("title") or "",
            "record_key": key,
            "slot_id": slot.get("id"),
            "original_date": slot_date,
            "original_period": _period(slot.get("slot_period")),
        }
        previous = latest.get(key)
        if previous is None or (slot_date, row["original_period"] or 0) >= (previous["original_date"], previous["original_period"] or 0):
            latest[key] = row
    rows = sorted(latest.values(), key=lambda r: (r["original_date"], r["original_period"] or 99))
    return rows[-OVERDUE_LIMIT:]


def upcoming(subject: str) -> list[dict]:
    subjects = _get(SUBJECTS, name=f"eq.{subject}")
    if not subjects:
        return []
    lessons = _get(LESSONS, subject_id=f"eq.{subjects[0]['id']}", order="sort_order")
    display_labels = lesson_display_labels(lessons)
    slots = _get(SLOTS)
    by_lesson = {}
    for slot in slots:
        by_lesson.setdefault(slot.get("lesson_id"), []).append(slot)
    out = []
    for lesson in lessons:
        occurrences = by_lesson.get(lesson["id"], [])
        planned = [s for s in occurrences if s.get("status") == "planned"]
        label = display_labels.get(lesson.get("id"), {})
        out.append({
            "record_key": lesson.get("legacy_lesson_id") or "", "unit": "", # filled from unit relation below
            "lesson": label.get("lesson", str(lesson.get("lesson_number") or "")),
            "lesson_part": label.get("lesson_part", ""), "title": lesson.get("title") or "",
            "done": bool(occurrences) and not planned,
            "planned_date": min((s.get("slot_date", "") for s in planned), default=""),
            "planned_period": next((_period(s.get("slot_period")) for s in planned), None),
            "slot_id": next((s.get("id") for s in planned), None),
            "sort_order": lesson.get("sort_order", 0),
        })
    units = {u["id"]: u.get("name", "") for u in _get(UNITS)}
    lesson_unit = {l["id"]: units.get(l.get("unit_id"), "") for l in lessons}
    for row, lesson in zip(out, lessons):
        row["unit"] = lesson_unit.get(lesson["id"], "")
    return out


def subject_names() -> list[str]:
    """Subjects registered in Supabase, in the teacher's configured order."""
    return [row.get("name", "") for row in _get(SUBJECTS, order="sort_order", select="id,name,sort_order")
            if row.get("name")]


def records() -> list[dict]:
    """Return schedule rows in the legacy column shape for content builders."""
    lessons = _get(LESSONS, order="sort_order", select=(
        "id,legacy_lesson_id,lesson_number,title,pdf_path,start_page,end_page,note,extension_count,sort_order,"
        "subject:lesson_subjects(name),unit:lesson_units(name)"
    ))
    slots = _get(SLOTS, order="slot_date,slot_period,slot_order")
    by_lesson = {}
    for slot in slots:
        by_lesson.setdefault(slot.get("lesson_id"), []).append(slot)
    result = []
    for lesson in lessons:
        occurrences = by_lesson.get(lesson["id"], [])
        planned = sorted((s for s in occurrences if s.get("status") == "planned"), key=_slot_key)
        subject = lesson.get("subject") or {}
        unit = lesson.get("unit") or {}
        result.append({
            "lesson_id": lesson.get("legacy_lesson_id") or "",
            "과목": subject.get("name", ""), "대단원": unit.get("name", ""),
            "차시": str(lesson.get("lesson_number") or ""), "수업내용": lesson.get("title") or "",
            "pdf파일": lesson.get("pdf_path") or "", "시작페이지": lesson.get("start_page") or "",
            "끝페이지": lesson.get("end_page") or "", "비고": lesson.get("note") or "",
            "연장횟수": lesson.get("extension_count") or 0, "_row": lesson.get("sort_order") or 0,
            "계획일": planned[0].get("slot_date", "") if planned else "",
            "계획교시": planned[0].get("slot_period", "") if planned else "",
            "실행여부": bool(occurrences) and not planned,
        })
    return result


def _slots_joined():
    return _get(SLOTS, order="slot_date,slot_period,slot_order", select=LESSON_REL)


def _lesson_by_key(key: str):
    rows = _get(LESSONS, legacy_lesson_id=f"eq.{key}")
    return rows[0] if rows else None


def progress(action: str, body: dict) -> dict:
    """진도 변경 요청을 한 번에 하나씩 처리해 같은 옛 자료로 덮어쓰지 않게 한다."""
    with _PROGRESS_LOCK:
        return _progress_unlocked(action, body)


def _truthy(value) -> bool:
    return value is True or str(value).strip().lower() in ("1", "true", "yes", "on")


def _push_plan(planned: list[dict], dest: tuple, vacancy: dict | None) -> list[tuple[dict, dict]]:
    """따라잡기로 한 칸에 차시가 들어갈 때 그 칸의 뒤 차시들을 다음 칸으로 미는 계획 (T79, ISSUE-033).

    planned = 그 과목의 예정 슬롯(고른 차시·방금 완료 처리할 앞 차시는 뺀 것), dest = (날짜, 교시).
    그 칸에 예정 차시가 없으면 밀 것이 없다. 있으면 그 칸부터의 예정 슬롯이 차례로 다음 슬롯의 자리(날짜·교시·순서)를 받는다.
    고른 차시가 원래 더 뒤 칸에 있었다면(vacancy) 그 자리까지만 밀고, 아니면 맨 끝 슬롯이 마지막 날짜 + 간격의 새 자리로 간다
    ('연장'과 같은 방식). 돌려주는 값: [(슬롯, 새 자리)].
    """
    ordered = sorted([s for s in planned if s.get("slot_date")], key=_slot_key)  # 날짜 없는 슬롯(과목 바꾸기 등)은 밀지 않는다
    chain = [s for s in ordered if (s["slot_date"], _period(s.get("slot_period")) or 0) >= (dest[0], dest[1] or 0)]
    if not chain or (chain[0]["slot_date"], _period(chain[0].get("slot_period")) or 0) != (dest[0], dest[1] or 0):
        return []  # 그 칸에 밀려날 예정 차시가 없음
    spot = lambda s: {"slot_date": s["slot_date"], "slot_period": s.get("slot_period"), "slot_order": s.get("slot_order") or 1}
    if vacancy is not None:
        end_key = _slot_key(vacancy)
        chain = [s for s in chain if _slot_key(s) < end_key]
        tail = spot(vacancy)
    else:
        dates = [s.get("slot_date") for s in ordered if s.get("slot_date")]
        gap = 7
        for prev, current in zip(dates, dates[1:]):
            diff = (date.fromisoformat(current) - date.fromisoformat(prev)).days
            if diff > 0:
                gap = diff
        last = chain[-1]
        tail = {"slot_date": (date.fromisoformat(last["slot_date"]) + timedelta(days=gap)).isoformat(),
                "slot_period": last.get("slot_period"), "slot_order": last.get("slot_order") or 1}
    spots = [spot(s) for s in chain] + [tail]
    return [(s, spots[i + 1]) for i, s in enumerate(chain)
            if any(s.get(k) != spots[i + 1][k] for k in ("slot_date", "slot_period", "slot_order"))]


def _today() -> date:
    return date.today()


def _cell(slot) -> tuple:
    return (slot.get("slot_date") or "", _period(slot.get("slot_period")) or 0)


def _refill_plan(rows: list[dict], stale: list[dict], target: dict | None, dest: tuple,
                 keep_dest: bool) -> list[tuple[dict, dict]]:
    """앞 차시를 건너뛴 뒤: 남은 차시를 고른 칸 다음부터 진도 순서대로 다시 채우는 계획 (ISSUE-058).

    rows = 고른 차시 뒤의 예정 슬롯, stale = 고른 칸 뒤에 남게 되는 '이미 함' 슬롯(날짜를 비워 칸을 내준다),
    keep_dest = 고른 칸에 있던 뒤 차시를 그대로 둘지('밀기'를 끈 경우). 칸이 모자라면 끝 차시는 날짜 없음.
    """
    if keep_dest:
        rows = [r for r in rows if _cell(r) != dest]
    vacancy = [target] if target and target.get("status") == "planned" else []
    cells: dict[tuple, dict] = {}
    for row in sorted(stale + vacancy + rows, key=_slot_key):
        if row.get("slot_date") and _cell(row) > dest:
            cells.setdefault(_cell(row), {"slot_date": row["slot_date"], "slot_period": row.get("slot_period"),
                                          "slot_order": row.get("slot_order") or 1})
    spots = [cells[k] for k in sorted(cells)]
    ordered = sorted(rows, key=lambda r: (int((r.get("lesson") or {}).get("sort_order") or 0), _slot_key(r)))
    empty = {"slot_date": None, "slot_period": None}
    plan = [(r, dict(empty)) for r in stale]
    for index, row in enumerate(ordered):
        spot = spots[index] if index < len(spots) else empty
        if any(row.get(k) != v for k, v in spot.items()):
            plan.append((row, dict(spot)))
    return plan


def _lessons_without_slot(chosen: dict, slots: list[dict]) -> list[dict]:
    """고른 차시 뒤의 차시 중 시간표 행이 하나도 없는 것. 빈칸 채우기에 넣을 수 있게 슬롯 모양으로 돌려준다."""
    have = {s.get("lesson_id") for s in slots}
    order = int(chosen.get("sort_order") or 0)
    return [{"id": None, "lesson_id": row["id"], "lesson": row, "slot_date": None, "slot_period": None,
             "slot_order": 1, "status": "planned"}
            for row in _get(LESSONS, subject_id=f"eq.{chosen['subject_id']}")
            if row["id"] not in have and int(row.get("sort_order") or 0) > order]


def _push_then(pushes: list[tuple[dict, dict]], rest) -> None:
    """밀기를 적용하고 이어서 rest() 를 한다. 하나라도 실패하면 밀었던 슬롯을 원래 자리로 되돌리고 오류를 다시 올린다
    (일부만 밀린 채 남으면 같은 자리에 두 슬롯이 겹치므로 — 검토 지적)."""
    try:
        _parallel(lambda job: _patch(SLOTS, job[0]["id"], job[1]), pushes)
        rest()
    except Exception as exc:
        if pushes:
            original = lambda row: {"slot_date": row["slot_date"], "slot_period": row.get("slot_period"), "slot_order": row.get("slot_order") or 1}
            try:
                _parallel(lambda job: _patch(SLOTS, job[0]["id"], original(job[0])), pushes)
            except Exception as back:
                raise RuntimeError("차시를 밀다가 실패했고 되돌리기도 실패했어요. 시간표를 열어 같은 칸에 차시가 겹쳤는지 확인해 주세요.") from back
            raise RuntimeError(f"진도 반영 중 실패해 밀었던 {len(pushes)}개를 원래 자리로 되돌렸어요. 앞 차시 완료 표시는 일부 반영됐을 수 있어요. 시간표를 확인한 뒤 다시 시도해 주세요. ({exc})") from exc
        raise


def _progress_unlocked(action: str, body: dict) -> dict:
    subject = str(body.get("subject") or "")
    key = str(body.get("record_key") or "")
    slot_id = str(body.get("slot_id") or "")
    day = str(body.get("target_date") or "")
    slots = _slots_joined()
    def lesson_of(slot):
        return slot.get("lesson") or {}
    def subject_of(slot):
        return (lesson_of(slot).get("subject") or {}).get("name", "")
    def target_matches(slot):
        lesson = lesson_of(slot)
        return (slot.get("id") == slot_id if slot_id else lesson.get("legacy_lesson_id") == key)

    if action == "replace-subject":
        return replace_subject_period(slots, body)

    if action == "done":
        candidates = [s for s in slots if target_matches(s) and s.get("status") == "planned"
                      and (not day or s.get("slot_date") == day)]
        if not candidates:
            return {"status": "error", "message": "완료할 예정 슬롯을 찾지 못했어요."}
        _patch(SLOTS, candidates[0]["id"], {"status": "done"})
        return {"status": "success", "updated": 1, "message": "수업 완료를 기록했어요."}

    if action == "undone":  # '이 차시 완료' 되돌리기: 그 한 칸이 done 일 때만 planned 로
        if not slot_id:
            return {"status": "error", "message": "되돌릴 칸을 알 수 없어요."}
        if not any(s.get("id") == slot_id and s.get("status") == "done" for s in slots):
            return {"status": "error", "message": "완료로 표시된 칸이 아니라 되돌리지 않았어요."}
        _patch(SLOTS, slot_id, {"status": "planned"})
        return {"status": "success", "updated": 1, "message": "완료 표시를 되돌렸어요."}

    if action == "push":
        try:
            days = int(body.get("days", 7))
            from_date = date.fromisoformat(str(body.get("from_date") or day))
        except (TypeError, ValueError):
            return {"status": "error", "message": "미룰 날짜나 일수가 올바르지 않아요."}
        targets = [s for s in slots if subject_of(s) == subject and s.get("status") == "planned"
                   and s.get("slot_date", "") >= from_date.isoformat()]
        _parallel(lambda row: _patch(SLOTS, row["id"], {"slot_date": (date.fromisoformat(row["slot_date"]) + timedelta(days=days)).isoformat()}), targets)
        return {"status": "success", "updated": len(targets), "message": f"{len(targets)}개 슬롯을 {days}일 미뤘어요."}

    if action == "extend":
        target = next((s for s in slots if target_matches(s) and subject_of(s) == subject
                       and s.get("status") == "planned" and (not day or s.get("slot_date") == day)), None)
        if not target:
            return {"status": "error", "message": "연장할 예정 슬롯을 찾지 못했어요."}
        subject_slots = sorted([s for s in slots if subject_of(s) == subject and s.get("status") == "planned"], key=_slot_key)
        lesson_id = target.get("lesson_id")
        insertion = next((i for i, s in enumerate(subject_slots) if s["id"] == target["id"]), -1) + 1
        while insertion < len(subject_slots) and subject_slots[insertion].get("lesson_id") == lesson_id:
            insertion += 1
        last = subject_slots[-1]
        dates = [s.get("slot_date") for s in subject_slots if s.get("slot_date")]
        gap = 7
        for prev, current in zip(dates, dates[1:]):
            diff = (date.fromisoformat(current) - date.fromisoformat(prev)).days
            if diff > 0:
                gap = diff
        future = {
            "slot_date": (date.fromisoformat(last["slot_date"]) + timedelta(days=gap)).isoformat(),
            "slot_period": last.get("slot_period"), "slot_order": last.get("slot_order") or 1,
        }
        templates = [{"slot_date": s["slot_date"], "slot_period": s.get("slot_period"), "slot_order": s.get("slot_order") or 1} for s in subject_slots]
        templates.append(future)
        rewritten = subject_slots[:insertion] + [None] + subject_slots[insertion:]
        url, session = _client()
        jobs = []
        for index, row in enumerate(rewritten):
            template = templates[index]
            if row is None or any(row.get(k) != template[k] for k in ("slot_date", "slot_period", "slot_order")):
                jobs.append((row, template))
        def apply(job):
            row, template = job
            if row is None:
                result = session.post(f"{url}/rest/v1/{SLOTS}", headers={"Prefer": "return=representation"},
                    json={"lesson_id": lesson_id, **template, "status": "planned", "source": "manual_extend", "memo": ""}, timeout=30)
                if not result.ok: raise RuntimeError(f"Supabase 슬롯 추가 실패 ({result.status_code})")
            else:
                _patch(SLOTS, row["id"], template)
        _parallel(apply, jobs)
        changed = len(jobs)
        return {"status": "success", "updated": changed, "message": f"차시를 연장하고 {changed}개 시간표 슬롯을 조정했어요."}

    if action == "catch-up":
        lesson = _lesson_by_key(key)
        subject_rows = _get(SUBJECTS, name=f"eq.{subject}") if subject else []
        if not lesson or not subject_rows or lesson.get("subject_id") != subject_rows[0].get("id"):
            return {"status": "error", "message": "선택한 차시를 진도표에서 찾지 못했어요."}
        try:
            from_day = date.fromisoformat(day)
        except (TypeError, ValueError):
            return {"status": "error", "message": "오늘 날짜를 확인할 수 없어 차시를 옮기지 못했어요."}

        matches = [s for s in slots if target_matches(s) and subject_of(s) == subject]
        target = next((s for s in matches if s.get("status") == "planned"), None)
        if target is None and slot_id:
            target = next((s for s in matches if s.get("id") == slot_id), None)
        if target is None:
            target = next((s for s in matches if s.get("status") == "done"), None)

        # The UI promises to make the selected lesson today's lesson. Previously
        # this used the chronologically first slot in the whole semester, so an
        # out-of-date April slot kept today's lesson unchanged (and a repeat click
        # became a no-op). Prefer an existing slot for today; otherwise use the
        # first planned class on or after the requested date.
        wanted_period = _period(body.get("target_period"))
        today_slots = sorted(
            [s for s in slots if subject_of(s) == subject and s.get("slot_date") == from_day.isoformat()
             and (wanted_period is None or _period(s.get("slot_period")) == wanted_period)],
            key=_slot_key,
        )
        if not today_slots and wanted_period is not None:
            today_slots = sorted(
                [s for s in slots if subject_of(s) == subject and s.get("slot_date") == from_day.isoformat()],
                key=_slot_key,
            )
        order = int(lesson.get("sort_order") or 0)
        def sort_of(slot):
            return int(lesson_of(slot).get("sort_order") or 0)
        mine = [s for s in slots if subject_of(s) == subject]
        # 건너뛴 차시인데 앞으로의 칸을 차지한 채 '이미 함'으로 남은 것(예전 동작이 만든 것 포함)
        done_ahead = [s for s in mine if s.get("status") == "done" and sort_of(s) < order
                      and (s.get("slot_date") or "") >= max(from_day, _today()).isoformat()]
        if today_slots:
            destination = today_slots[0]
        else:
            future = [s for s in mine if s.get("status") == "planned"
                      and (s.get("slot_date") or "") >= from_day.isoformat()]
            if future:  # 예정 칸이 하나라도 남았으면, 그보다 앞의 건너뛴 '이미 함' 칸부터 씀
                future += [s for s in done_ahead if s["slot_date"] >= from_day.isoformat()]
            future.sort(key=_slot_key)
            destination = future[0] if future else None
        if destination is None:
            if target is None or target.get("status") != "planned":
                return {"status": "error", "message": "오늘 이후 옮길 예정 시간표 칸을 찾지 못했어요."}
            destination = target
        dest_date, dest_period = destination.get("slot_date"), destination.get("slot_period")
        dest = _cell(destination)

        # A catch-up means all earlier curriculum lessons are already covered,
        # not all rows whose calendar dates happen to precede an old target slot.
        earlier = [s for s in mine if s.get("status") == "planned" and sort_of(s) < order]
        push_rest = _truthy(body.get("push_rest"))
        stale = [s for s in done_ahead + [e for e in earlier if (e.get("slot_date") or "") >= _today().isoformat()]
                 if _cell(s) > dest]
        refill = bool(earlier or stale)
        gone = {s["id"] for s in earlier} | ({target["id"]} if target else set())
        later = [s for s in mine if s.get("status") == "planned" and s["id"] not in gone]
        if refill:
            later = [s for s in later if sort_of(s) >= order]
            later += _lessons_without_slot(lesson, slots)
            pushes = _refill_plan(later, stale, target, dest, keep_dest=not push_rest)
        elif push_rest:  # '뒤 차시 밀기'(T79): 그 칸에 있던 뒤 차시들을 다음 칸으로
            vacancy = target if target and target.get("status") == "planned" and target.get("slot_date") else None
            if vacancy is not None and _slot_key(vacancy) < (dest[0], dest[1], 0):
                vacancy = None  # 고른 차시가 원래 더 앞 칸에 있었으면 비는 자리가 없다 → 맨 끝으로 민다
            pushes = _push_plan(later, dest, vacancy)
        else:
            pushes = []

        # 시간표 행이 아직 없는 차시는 되돌릴 것이 없으므로 따로 두었다가 맨 마지막에 한 번에 추가한다
        added = [{"lesson_id": row["lesson_id"], **spot, "status": "planned", "source": "manual_catch_up", "memo": ""}
                 for row, spot in pushes if row["id"] is None and spot["slot_date"]]
        pushes = [(row, spot) for row, spot in pushes if row["id"] is not None]

        moving = {row["id"] for row, _ in pushes} | ({target["id"]} if target else set())
        same_period = [s for s in slots if s.get("slot_date") == dest_date
                       and s.get("slot_period") == dest_period and s["id"] not in moving]
        dest_order = max((_period(s.get("slot_order")) or 0 for s in same_period), default=0) + 1
        place = {"slot_date": dest_date, "slot_period": dest_period, "slot_order": dest_order,
                 "status": "planned", "source": "manual_catch_up"}

        def finish():
            _parallel(lambda row: _patch(SLOTS, row["id"], {"status": "done"}), earlier)
            if target:
                _patch(SLOTS, target["id"], place)
            else:
                _post(SLOTS, [{"lesson_id": lesson["id"], **place, "memo": ""}])
            if added:
                _post(SLOTS, added)
        _push_then(pushes, finish)

        completed = len({s.get("lesson_id") for s in earlier})
        moved = sum(1 for _, spot in pushes if spot["slot_date"]) + len(added)
        extra = ""
        if refill:
            undated = sum(1 for row, spot in pushes if spot["slot_date"] is None and row.get("status") == "planned"
                          and row.get("slot_date"))
            if moved:
                extra += f" 뒤 차시 {moved}개를 다음 {subject} 시간부터 차례로 다시 배치했어요."
            if undated:
                extra += f" 칸이 모자란 {undated}개는 날짜 없음이 됐어요."
        elif pushes:
            extra = f" 그 칸 이후 같은 과목 차시 {len(pushes)}개는 한 칸씩 밀었어요."
        return {"status": "success", "updated": len(earlier), "completed": completed, "pushed": moved,
                "message": f"선택한 차시를 {dest_date}에 배치하고 앞의 예정 차시 {completed}개를 완료 처리했어요.{extra}"}
    return {"status": "error", "message": "지원하지 않는 진도 작업이에요."}


def replace_subject_period(slots: list[dict], body: dict) -> dict:
    """Replace today's planned class with another subject's selected lesson.

    The displaced class is moved into the next slots of its own subject. The
    selected subject's lesson sequence is advanced into its now-vacant slots.
    The final displaced lesson can remain without a dated slot at the end of
    the existing plan.
    """
    subject = str(body.get("subject") or "").strip()
    slot_id = str(body.get("slot_id") or "")
    target_key = str(body.get("target_record_key") or "")
    day = str(body.get("target_date") or "")
    period = _period(body.get("target_period"))
    if not subject or not slot_id or not target_key or not day or period is None:
        return {"status": "error", "message": "현재 교시와 바꿀 과목·차시 정보가 필요해요."}
    try:
        date.fromisoformat(day)
    except ValueError:
        return {"status": "error", "message": "수업 날짜를 확인해 주세요."}

    current = next((row for row in slots if row.get("id") == slot_id), None)
    if not current or current.get("status") != "planned":
        return {"status": "error", "message": "바꿀 현재 교시의 예정 슬롯을 찾지 못했어요."}
    if current.get("slot_date") != day or _period(current.get("slot_period")) != period:
        return {"status": "error", "message": "현재 화면의 날짜·교시와 진도표가 달라요. 화면을 새로고침해 주세요."}
    old_lesson = current.get("lesson") or {}
    old_subject = (old_lesson.get("subject") or {}).get("name", "")
    old_lesson_id = current.get("lesson_id")
    if not old_subject or not old_lesson_id:
        return {"status": "error", "message": "현재 교시의 과목 정보를 읽지 못했어요."}

    selected = _lesson_by_key(target_key)
    if not selected:
        return {"status": "error", "message": "선택한 차시를 진도표에서 찾지 못했어요."}
    subject_rows = _get(SUBJECTS, id=f"eq.{selected.get('subject_id')}")
    new_subject = subject_rows[0].get("name", "") if subject_rows else ""
    if not new_subject:
        return {"status": "error", "message": "선택한 차시의 과목을 찾지 못했어요."}
    if new_subject == old_subject:
        return {"status": "error", "message": "같은 과목 안의 차시는 ‘실제로 할 차시 고르기’를 사용해 주세요."}
    if selected.get("id") == old_lesson_id:
        return {"status": "error", "message": "현재 차시와 같은 차시는 선택할 수 없어요."}

    subject_lessons = _get(LESSONS, subject_id=f"eq.{selected['subject_id']}", order="sort_order",
                           select="id,legacy_lesson_id,lesson_number,title,sort_order")
    selected_sort = int(selected.get("sort_order") or 0)
    selected_planned = sorted(
        [row for row in slots if (row.get("lesson") or {}).get("id") == selected.get("id")
         and row.get("status") == "planned"],
        key=_slot_key,
    )
    cutoff = _slot_key(current)
    # The slot formerly assigned to the selected lesson, followed by all
    # upcoming slots of that subject, becomes the runway for later lessons.
    target_slots = sorted(
        [row for row in slots if row.get("status") == "planned"
         and ((row.get("lesson") or {}).get("subject") or {}).get("name") == new_subject
         and int((row.get("lesson") or {}).get("sort_order") or 0) >= selected_sort
         and _slot_key(row) > cutoff],
        key=_slot_key,
    )

    # Previously uncompleted lessons before the selected class are treated as
    # covered, matching the existing catch-up action.
    earlier = [row for row in slots if row.get("status") == "planned"
               and ((row.get("lesson") or {}).get("subject") or {}).get("name") == new_subject
               and int((row.get("lesson") or {}).get("sort_order") or 0) < selected_sort]

    by_lesson = {}
    for row in slots:
        by_lesson.setdefault((row.get("lesson") or {}).get("id"), []).append(row)
    later_lessons = []
    for lesson in subject_lessons:
        if int(lesson.get("sort_order") or 0) <= selected_sort:
            continue
        occurrences = by_lesson.get(lesson.get("id"), [])
        if occurrences and not any(row.get("status") == "planned" for row in occurrences):
            continue  # keep later lessons already recorded as completed
        later_lessons.append(lesson)

    # Move the displaced lesson and its following sequence one existing
    # subject slot later. The final lesson stays in the lesson table without a
    # date, so it is still available to schedule after the current plan ends.
    old_future = sorted(
        [row for row in slots if row.get("status") == "planned"
         and ((row.get("lesson") or {}).get("subject") or {}).get("name") == old_subject
         and _slot_key(row) > cutoff],
        key=_slot_key,
    )
    old_sequence = [old_lesson_id] + [(row.get("lesson") or {}).get("id") for row in old_future]
    displaced_tail = old_sequence[-1]

    jobs = []
    for row in earlier:
        jobs.append((row, {"status": "done"}))
    for index, row in enumerate(old_future):
        jobs.append((row, {"lesson_id": old_sequence[index], "source": "manual_subject_change"}))
    for index, row in enumerate(target_slots):
        if index < len(later_lessons):
            jobs.append((row, {"lesson_id": later_lessons[index]["id"], "status": "planned",
                               "source": "manual_subject_change"}))
        else:
            # A slot left at the end of the selected subject's plan has no
            # class assigned; clear its date so it does not appear as a blank
            # period in the schedule.
            jobs.append((row, {"lesson_id": None, "slot_date": None, "slot_period": None,
                               "status": "planned", "source": "manual_subject_change"}))

    _parallel(lambda job: _patch(SLOTS, job[0]["id"], job[1]), jobs)

    # If the selected lesson was already planned in an earlier calendar slot,
    # clear that old row so it does not remain as a duplicate planned class.
    target_future_ids = {row.get("id") for row in target_slots}
    for row in selected_planned:
        if row.get("id") not in target_future_ids and _slot_key(row) <= cutoff:
            _patch(SLOTS, row["id"], {"lesson_id": None, "slot_date": None, "slot_period": None,
                                       "status": "planned", "source": "manual_subject_change"})

    # If the tail lesson has no remaining planned slot, preserve it as a
    # date-less lesson instead of marking it complete or dropping it.
    tail_has_plan_elsewhere = any(
        row.get("status") == "planned" and (row.get("lesson") or {}).get("id") == displaced_tail
        and row.get("id") != current.get("id") and row.get("id") not in {x.get("id") for x in old_future}
        for row in slots
    )
    if displaced_tail and not tail_has_plan_elsewhere:
        _post(SLOTS, {"lesson_id": displaced_tail, "slot_date": None, "slot_period": None,
                      "slot_order": 1, "status": "planned", "source": "manual_subject_change",
                      "memo": "다음 같은 과목 수업으로 이월"})

    _patch(SLOTS, current["id"], {"lesson_id": selected["id"], "status": "planned",
                                   "source": "manual_subject_change", "memo": "교시 과목 변경"})
    updated = len(jobs) + 1
    return {"status": "success", "updated": updated,
            "message": f"{day} {period}교시를 {new_subject} 「{selected.get('title') or ''}」로 바꿨어요. "
                       f"기존 {old_subject} 차시는 다음 {old_subject} 시간으로 넘기고, 뒤 차시를 재배치했어요. "
                       "현재 계획 끝의 마지막 차시는 날짜 없이 남아 있어요."}


def _slot_key(slot):
    return (slot.get("slot_date") or "", _period(slot.get("slot_period")) or 0,
            _period(slot.get("slot_order")) or 0, str(slot.get("id") or ""))


def pdf_for_lesson(record_key: str) -> bytes:
    lesson = _lesson_by_key(record_key)
    if not lesson or not lesson.get("pdf_path"):
        raise FileNotFoundError("Supabase 차시 지도서 경로가 없어요.")
    raw = os.path.expandvars(os.path.expanduser(str(lesson["pdf_path"])))
    sys.path.insert(0, str(REPO / "skills" / "teacherlesson-schedule"))
    import schedule
    resolved = schedule.resolve_pdf_path(raw)
    if not os.path.isfile(resolved):
        raise FileNotFoundError("이 PC에서 지도서 PDF를 찾지 못했어요.")
    import fitz
    with fitz.open(resolved) as doc:
        is_split = "pdf_splits" in {p.casefold() for p in Path(raw).parts} and os.path.isfile(raw)
        start, end = lesson.get("start_page"), lesson.get("end_page")
        if not is_split and start and end and (resolved != raw or doc.page_count > int(end)):
            out = fitz.open()
            a, z = max(0, int(start) - 1), min(doc.page_count - 1, int(end) - 1)
            if z < a:
                raise FileNotFoundError("진도표의 PDF 쪽수가 파일 범위와 맞지 않아요.")
            out.insert_pdf(doc, from_page=a, to_page=z)
            data = out.tobytes(); out.close()
            return data
        return doc.tobytes()
