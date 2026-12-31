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


def _pull_plan(ordered: list[dict], vacancy: dict) -> list[tuple[dict, dict]]:
    """뒤 날짜의 차시 하나를 앞 교시로 빼 왔을 때, 그 빈자리 뒤의 같은 과목 예정 차시들을 한 칸씩 당긴다.

    예정 차시의 수와 순서는 그대로 두고 (slot_date, slot_period, slot_order) 만 옮긴다.
    """
    spot = lambda s: {"slot_date": s["slot_date"], "slot_period": s.get("slot_period"), "slot_order": s.get("slot_order") or 1}
    vac_key = _slot_key(vacancy)
    after = [s for s in sorted([x for x in ordered if x.get("slot_date")], key=_slot_key) if _slot_key(s) > vac_key]
    if not after:
        return []
    spots = [spot(vacancy)] + [spot(s) for s in after[:-1]]
    return [(s, spots[i]) for i, s in enumerate(after)
            if any(s.get(k) != spots[i][k] for k in ("slot_date", "slot_period", "slot_order"))]


def _planned_slot_before(slot: dict) -> dict:
    return {
        "slot_date": slot.get("slot_date"),
        "slot_period": slot.get("slot_period"),
        "slot_order": slot.get("slot_order") or 1,
        "status": slot.get("status", "planned"),
        "source": slot.get("source") or "",
        "memo": slot.get("memo") or "",
    }


def _short_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]})"


def _short_title(title: str, limit: int = 24) -> str:
    clean = " ".join(str(title or "").split())
    return clean if len(clean) <= limit else clean[:limit] + "…"


def _slot_subject(slot: dict) -> str:
    return ((slot.get("lesson") or {}).get("subject") or {}).get("name", "")


NO_REMAINING_LESSON_MSG = "이 과목은 남은 차시가 없어요. 차시를 고르거나 과목만 바꿀 수 있어요."


def pick_auto_lesson(
    slots: list[dict],
    subject_id: str,
    all_lessons: list[dict],
    *,
    target_date: str = "",
    target_period: int | None = None,
    today: date | None = None,
) -> tuple[dict | None, dict | None]:
    """자동으로 넣을 차시(와 그 슬롯)를 한 규칙으로 고른다.

    1) 오늘 이후 예정(planned) 슬롯 가운데 바꾸려는 날짜·교시 뒤에 오는 가장 가까운 것.
       (이미 완료(done)한 슬롯이 같은 차시에 있으면 뺀다.)
    2) 뒤에 없으면 날짜 없는 planned 가운데 이번 학기에 밀려난 것(source=manual_subject_change).
    3) 그것도 없으면 (None, None) — 자동으로 고르지 않고 과목만 바꾸기/수동 선택을 안내한다.
    """
    today_iso = (today or _today()).isoformat()
    lessons_by_id = {l.get("id"): l for l in all_lessons if l.get("id")}
    if not lessons_by_id:
        return None, None
    done_lesson_ids = {
        s.get("lesson_id") or (s.get("lesson") or {}).get("id")
        for s in slots
        if s.get("status") == "done"
    }
    candidates = [
        s for s in slots
        if s.get("status") == "planned"
        and (s.get("lesson_id") or (s.get("lesson") or {}).get("id")) in lessons_by_id
        and (s.get("lesson_id") or (s.get("lesson") or {}).get("id")) not in done_lesson_ids
    ]
    cutoff = (today_iso, 0)
    t_day = str(target_date or "").strip()
    if t_day:
        try:
            date.fromisoformat(t_day)
            cutoff = (t_day, _period(target_period) or 0)
        except ValueError:
            cutoff = (today_iso, 0)

    dated_after = [
        s for s in candidates
        if s.get("slot_date")
        and s["slot_date"] >= today_iso
        and (s["slot_date"], _period(s.get("slot_period")) or 0) > cutoff
    ]
    if dated_after:
        picked = min(dated_after, key=_slot_key)
        lid = picked.get("lesson_id") or (picked.get("lesson") or {}).get("id")
        return lessons_by_id[lid], picked

    pushed_dateless = [
        s for s in candidates
        if not s.get("slot_date") and s.get("source") == "manual_subject_change"
    ]
    if pushed_dateless:
        picked = min(
            pushed_dateless,
            key=lambda s: (
                int(lessons_by_id[s.get("lesson_id") or (s.get("lesson") or {}).get("id")].get("sort_order") or 0),
                str(s.get("id") or ""),
            ),
        )
        lid = picked.get("lesson_id") or (picked.get("lesson") or {}).get("id")
        return lessons_by_id[lid], picked

    return None, None


def _first_planned_lesson(slots: list[dict], subject_id: str, subject_name: str, all_lessons: list[dict],
                          *, target_date: str = "", target_period: int | None = None,
                          today: date | None = None) -> dict | None:
    """그 과목의 자동 선택 차시를 pick_auto_lesson 으로 고른다."""
    lesson, _ = pick_auto_lesson(
        slots, subject_id, all_lessons,
        target_date=target_date, target_period=target_period, today=today,
    )
    return lesson


def _inversions(seq: list[int]) -> int:
    return sum(1 for i in range(len(seq)) for j in range(i + 1, len(seq)) if seq[i] > seq[j])


def _preserve_subject_order(slots: list[dict], subject_name: str, ops_by_id: dict[str, dict],
                            min_date: str) -> None:
    """auto-pick 뒤 그 과목의 오늘 이후 예정 차시 순서가 기존보다 나빠졌으면 자리만 다시 맞춘다."""
    before_dated = sorted(
        [s for s in slots if s.get("status") == "planned" and _slot_subject(s) == subject_name
         and s.get("slot_date") and s["slot_date"] >= min_date],
        key=_slot_key,
    )
    before_inv = _inversions([int((s.get("lesson") or {}).get("sort_order") or 0) for s in before_dated])

    after_dated = []
    for s in slots:
        if s.get("status") != "planned" or _slot_subject(s) != subject_name:
            continue
        op = ops_by_id.get(s["id"])
        state = op["after"] if op else s
        if state.get("slot_date") and state["slot_date"] >= min_date and state.get("status") == "planned":
            after_dated.append((s, (state["slot_date"], _period(state.get("slot_period")) or 0,
                                    _period(state.get("slot_order")) or 1, str(s.get("id") or ""))))
    after_dated.sort(key=lambda pair: pair[1])
    after_inv = _inversions([int((s.get("lesson") or {}).get("sort_order") or 0) for s, _ in after_dated])
    if after_inv <= before_inv:
        return

    # 자리 모음은 그대로 두고 sort_order 순으로 다시 놓는다(lesson_id 는 안 건드림)
    spots = [
        {"slot_date": key[0], "slot_period": key[1], "slot_order": key[2]}
        for _, key in after_dated
    ]
    ordered_slots = sorted(
        [s for s, _ in after_dated],
        key=lambda s: (int((s.get("lesson") or {}).get("sort_order") or 0), _slot_key(s)),
    )
    for slot, spot in zip(ordered_slots, spots):
        before = _planned_slot_before(slot)
        if any(before.get(k) != spot[k] for k in ("slot_date", "slot_period", "slot_order")):
            base_after = dict(ops_by_id[slot["id"]]["after"]) if slot["id"] in ops_by_id else dict(before)
            ops_by_id[slot["id"]] = {
                "slot_id": slot["id"],
                "lesson_id": slot.get("lesson_id"),
                "subject": subject_name,
                "title": (slot.get("lesson") or {}).get("title") or "",
                "before": before,
                "after": {**base_after, **spot, "source": "manual_subject_change"},
            }
        elif slot["id"] in ops_by_id:
            ops_by_id.pop(slot["id"], None)


def _displace_ops(slots: list[dict], old_subject: str, day: str, period: int) -> tuple[list[dict], list[str]]:
    """(day, period) 부터의 old_subject 예정 슬롯을 _push_plan 으로 한 칸씩 민다. 마지막은 날짜 없음.

    lesson_id 는 절대 건드리지 않으므로 차시가 사라지거나 순서가 바뀌지 않는다.
    """
    mine = sorted(
        [s for s in slots if s.get("status") == "planned" and _slot_subject(s) == old_subject and s.get("slot_date")],
        key=_slot_key,
    )
    pushes = _push_plan(mine, (day, period), vacancy=None)
    if not pushes:
        return [], []
    last_slot = pushes[-1][0]
    ops = []
    notes = []
    for idx, (row, spot) in enumerate(pushes):
        before = _planned_slot_before(row)
        if idx == len(pushes) - 1:
            after = {**before, "slot_date": None, "slot_period": None, "source": "manual_subject_change"}
        else:
            after = {**before, **spot, "source": "manual_subject_change"}
        ops.append({"slot_id": row["id"], "lesson_id": row.get("lesson_id"),
                    "subject": old_subject, "title": (row.get("lesson") or {}).get("title") or "",
                    "before": before, "after": after})
    first_op = ops[0]
    first_title = _short_title(first_op["title"])
    if len(ops) == 1:
        notes.append(f"{old_subject} 「{first_title}」는 날짜 없음")
    else:
        nxt = first_op["after"]
        nxt_label = f"{_short_day(nxt['slot_date'])} {nxt['slot_period']}교시" if nxt.get("slot_date") else "날짜 없음"
        notes.append(f"{old_subject} 「{first_title}」는 {nxt_label}로, 뒤 차시도 한 칸씩(마지막 1개는 날짜 없음)")
    _ = last_slot
    return ops, notes


def plan_subject_replace(slots: list[dict], body: dict) -> dict:
    """교시의 과목 바꾸기 계획만 세운다(DB 에 쓰지 않음).

    body:
      - target_date: "YYYY-MM-DD"
      - target_period: int
      - new_subject: 바꿀 과목 이름(필수 — 없으면 body["subject"] 가 아닌 target_record_key 로 유추)
      - slot_id: 현재 교시에 진도표 슬롯이 있으면 그 ID (없으면 None/빈 문자열)
      - subject: 현재 교시의 과목 이름(없어도 됨)
      - target_record_key: 들어올 차시 키(비어 있으면 진도표 과목일 때 아직 안 한 첫 차시 자동 선택)
      - new_title / note: 차시 없는 과목으로 바꿀 때 적을 제목·메모
      - complete_earlier: 기본 False (교사 결정 — 들어오는 과목의 앞 미완료 차시를 자동 완료 처리하지 않음)
    """
    day = str(body.get("target_date") or "").strip()
    period = _period(body.get("target_period"))
    slot_id = str(body.get("slot_id") or "").strip()
    target_key = str(body.get("target_record_key") or "").strip()
    requested_new_subject = str(body.get("new_subject") or "").strip()
    old_subject_hint = str(body.get("subject") or "").strip()
    complete_earlier = _truthy(body.get("complete_earlier"))
    if not day or period is None:
        return {"status": "error", "message": "바꿀 날짜와 교시 정보가 필요해요."}
    try:
        date.fromisoformat(day)
    except ValueError:
        return {"status": "error", "message": "수업 날짜를 확인해 주세요."}

    current = next((row for row in slots if row.get("id") == slot_id), None) if slot_id else None
    if slot_id:
        if not current:
            return {"status": "error", "message": "바꿀 현재 교시의 예정 슬롯을 찾지 못했어요."}
        if current.get("status") == "done":
            return {"status": "error", "message": "이미 완료한 수업은 바꿀 수 없어요."}
        if current.get("status") != "planned":
            return {"status": "error", "message": "바꿀 현재 교시의 예정 슬롯을 찾지 못했어요."}
    if current is None:
        # slot_id 없이 불렸어도 그날 그 교시에 완료 슬롯이 있으면 막는다
        if any(row.get("status") == "done" and row.get("slot_date") == day
               and _period(row.get("slot_period")) == period for row in slots):
            return {"status": "error", "message": "이미 완료한 수업은 바꿀 수 없어요."}
        # slot_id 없이 불렸어도 그날 그 교시에 예정 슬롯이 있으면 그것을 현재 교시로 잡는다
        current = next(
            (row for row in slots if row.get("status") == "planned"
             and row.get("slot_date") == day and _period(row.get("slot_period")) == period),
            None,
        )
    if current and (current.get("slot_date") != day or _period(current.get("slot_period")) != period):
        return {"status": "error", "message": "현재 화면의 날짜·교시와 진도표가 달라요. 화면을 새로고침해 주세요."}

    old_subject = _slot_subject(current) if current else old_subject_hint
    old_lesson_id = current.get("lesson_id") if current else None
    if current and (not old_subject or not old_lesson_id):
        return {"status": "error", "message": "현재 교시의 과목 정보를 읽지 못했어요."}

    selected = None
    auto_slot = None
    auto_picked = False
    notice = ""
    new_subject = requested_new_subject
    if target_key:
        selected = _lesson_by_key(target_key)
        if not selected:
            return {"status": "error", "message": "선택한 차시를 진도표에서 찾지 못했어요."}
        subject_rows = _get(SUBJECTS, id=f"eq.{selected.get('subject_id')}")
        new_subject = subject_rows[0].get("name", "") if subject_rows else ""
        if not new_subject:
            return {"status": "error", "message": "선택한 차시의 과목을 찾지 못했어요."}
        if current and old_subject == new_subject:
            return {"status": "error", "message": "같은 과목 안의 차시는 ‘실제로 할 차시 고르기’를 사용해 주세요."}
        if current and selected.get("id") == old_lesson_id:
            return {"status": "error", "message": "현재 차시와 같은 차시는 선택할 수 없어요."}
    elif requested_new_subject:
        if current and old_subject == requested_new_subject:
            return {"status": "error", "message": "같은 과목 안의 차시는 ‘실제로 할 차시 고르기’를 사용해 주세요."}
        subject_rows = _get(SUBJECTS, name=f"eq.{requested_new_subject}")
        if subject_rows:
            sub_lessons = _get(LESSONS, subject_id=f"eq.{subject_rows[0]['id']}", order="sort_order",
                               select="id,legacy_lesson_id,lesson_number,title,sort_order")
            auto_picked = True
            selected, auto_slot = pick_auto_lesson(
                slots, subject_rows[0]["id"], sub_lessons,
                target_date=day, target_period=period,
            )
            if selected is None and sub_lessons:
                notice = NO_REMAINING_LESSON_MSG
    else:
        return {"status": "error", "message": "바꿀 과목을 골라 주세요."}

    ops_by_id: dict[str, dict] = {}
    new_slots: list[dict] = []
    notes: list[str] = []

    # 1) 현재 교시의 기존 과목 차시 밀기(완료로 바꾸지 않고 다음 같은 과목 시간으로, 끝은 날짜 없음)
    if current and old_subject:
        disp_ops, disp_notes = _displace_ops(slots, old_subject, day, period)
        for op in disp_ops:
            ops_by_id[op["slot_id"]] = op
        notes.extend(disp_notes)

    # 2) 들어올 과목 처리
    if selected is not None:
        selected_planned = sorted(
            [row for row in slots if row.get("status") == "planned"
             and ((row.get("lesson") or {}).get("id") == selected.get("id") or row.get("lesson_id") == selected.get("id"))],
            key=_slot_key,
        )
        # 기존 교시와 같은 과목이 아닌 경우만 앞 미완료 차시 자동 완료 옵션 허용(기본 False!)
        if complete_earlier:
            selected_sort = int(selected.get("sort_order") or 0)
            earlier = [row for row in slots if row.get("status") == "planned"
                       and _slot_subject(row) == new_subject
                       and int((row.get("lesson") or {}).get("sort_order") or 0) < selected_sort]
            for row in earlier:
                before = _planned_slot_before(row)
                ops_by_id[row["id"]] = {"slot_id": row["id"], "lesson_id": row.get("lesson_id"),
                                        "subject": new_subject, "title": (row.get("lesson") or {}).get("title") or "",
                                        "before": before, "after": {**before, "status": "done"}}

        if selected_planned:
            today_iso = _today().isoformat()
            if auto_slot is not None and any(r["id"] == auto_slot["id"] for r in selected_planned):
                src = auto_slot
            else:
                # 같은 차시에 봄 중복 planned 가 있어도 오늘 이후·바꾸는 교시 뒤 슬롯을 우선 고른다
                dated_future = [r for r in selected_planned if r.get("slot_date") and r["slot_date"] >= today_iso]
                dated_after = [r for r in dated_future if (r["slot_date"], _period(r.get("slot_period")) or 0) > (day, period)]
                src = (dated_after or dated_future or selected_planned)[0]
            # 고른 차시가 뒤에 있었다면 원래 자리에서 뒤 차시들을 한 칸씩 당긴다
            if src.get("slot_date") and (src["slot_date"], _period(src.get("slot_period")) or 0) > (day, period):
                mine_new = [r for r in slots if r.get("status") == "planned" and _slot_subject(r) == new_subject
                            and r["id"] != src["id"] and r.get("slot_date")]
                for row, spot in _pull_plan(mine_new, src):
                    if row["id"] in ops_by_id:
                        continue
                    before = _planned_slot_before(row)
                    ops_by_id[row["id"]] = {"slot_id": row["id"], "lesson_id": row.get("lesson_id"),
                                            "subject": new_subject, "title": (row.get("lesson") or {}).get("title") or "",
                                            "before": before, "after": {**before, **spot, "source": "manual_subject_change"}}
            before = _planned_slot_before(src)
            ops_by_id[src["id"]] = {
                "slot_id": src["id"], "lesson_id": src.get("lesson_id"),
                "subject": new_subject, "title": selected.get("title") or "",
                "before": before,
                "after": {**before, "slot_date": day, "slot_period": period, "slot_order": 1,
                          "status": "planned", "source": "manual_subject_change", "memo": "교시 과목 변경"},
            }
            # 같은 차시가 중복 planned 로 남아 있었다면 날짜를 비워 두어 중복 표시를 막는다(차시는 그대로)
            for dup in selected_planned:
                if dup["id"] != src["id"] and dup["id"] not in ops_by_id:
                    b = _planned_slot_before(dup)
                    ops_by_id[dup["id"]] = {
                        "slot_id": dup["id"], "lesson_id": dup.get("lesson_id"),
                        "subject": new_subject, "title": selected.get("title") or "",
                        "before": b,
                        "after": {**b, "slot_date": None, "slot_period": None, "source": "manual_subject_change"},
                    }
            if auto_picked:
                _preserve_subject_order(slots, new_subject, ops_by_id, min(today_iso, day))
        else:
            new_slots.append({
                "lesson_id": selected["id"], "slot_date": day, "slot_period": period,
                "slot_order": 1, "status": "planned", "source": "manual_subject_change",
                "memo": "교시 과목 변경",
            })
        head = f"{_short_day(day)} {period}교시 {old_subject or '빈 칸'} → {new_subject} 「{_short_title(selected.get('title') or '')}」"
        change_record = None
    else:
        head = f"{_short_day(day)} {period}교시 {old_subject or '빈 칸'} → {new_subject}"
        if notice:
            notes.append(notice)
        change_record = {
            "date": day, "period": period, "subject": new_subject,
            "title": str(body.get("new_title") or ""), "note": str(body.get("note") or ""),
        }

    summary = head + (" / " + " · ".join(notes) if notes else "")
    slot_ops = list(ops_by_id.values())
    return {
        "status": "success",
        "kind": "replace",
        "day": day, "period": period,
        "old_subject": old_subject,
        "new_subject": new_subject,
        "notice": notice,
        "selected_lesson": (
            {"record_key": selected.get("legacy_lesson_id") or "", "title": selected.get("title") or "",
             "lesson_number": str(selected.get("lesson_number") or "")}
            if selected else None
        ),
        "slot_ops": slot_ops,
        "new_slots": new_slots,
        "change_record": change_record,
        "clear_change_at": [(day, period)] if selected is not None else [],
        "summary": summary,
    }


def plan_period_swap(slots: list[dict], day_a: str, period_a: int, day_b: str, period_b: int,
                     subject_a: str = "", subject_b: str = "", title_a: str = "", title_b: str = "",
                     today: date | None = None) -> dict:
    """같은 주 안 두 교시 맞바꾸기 계획만 세운다(DB 에 쓰지 않음).

    자리만 맞바꾼 뒤, 영향받은 진도표 과목마다 (맞바꾼 뒤의 자리 모음)에 (원래 순서의 차시)를
    앞에서부터 다시 놓아 차시 순서가 뒤집히지 않게 한다.
    """
    try:
        da, db_ = date.fromisoformat(day_a), date.fromisoformat(day_b)
    except ValueError:
        return {"status": "error", "message": "맞바꿀 날짜를 확인해 주세요."}
    if (day_a, period_a) == (day_b, period_b):
        return {"status": "error", "message": "같은 교시끼리는 바꿀 수 없어요."}
    if da.isocalendar()[:2] != db_.isocalendar()[:2]:
        return {"status": "error", "message": "같은 주 안의 두 교시만 맞바꿀 수 있어요."}

    for d_chk, p_chk in ((day_a, period_a), (day_b, period_b)):
        if any(r.get("status") == "done" and r.get("slot_date") == d_chk
               and _period(r.get("slot_period")) == p_chk for r in slots):
            return {"status": "error", "message": "이미 완료한 수업은 맞바꿀 수 없어요."}

    slot_a = next((r for r in slots if r.get("status") == "planned"
                   and r.get("slot_date") == day_a and _period(r.get("slot_period")) == period_a), None)
    slot_b = next((r for r in slots if r.get("status") == "planned"
                   and r.get("slot_date") == day_b and _period(r.get("slot_period")) == period_b), None)
    label_a = _slot_subject(slot_a) if slot_a else subject_a
    label_b = _slot_subject(slot_b) if slot_b else subject_b
    if not label_a and not label_b:
        return {"status": "error", "message": "두 칸 모두 비어 있어 바꿀 수업이 없어요."}

    today_iso = (today or _today()).isoformat()
    cutoff = today_iso if (day_a >= today_iso and day_b >= today_iso) else min(day_a, day_b)

    # 1) 자리만 먼저 맞바꾼 가상 좌표
    virtual: dict[str, tuple[str, int, int]] = {}
    affected_subjects: list[str] = []
    if slot_a:
        virtual[slot_a["id"]] = (day_b, period_b, 1)
        if label_a and label_a not in affected_subjects:
            affected_subjects.append(label_a)
    if slot_b:
        virtual[slot_b["id"]] = (day_a, period_a, 1)
        if label_b and label_b not in affected_subjects:
            affected_subjects.append(label_b)

    # 2) 영향받은 과목마다 (맞바꾼 뒤의 자리 모음)에 (원래 순서의 차시)를 앞에서부터 다시 놓는다
    slot_ops: list[dict] = []
    order_notes: list[str] = []
    swapped_ids = {s["id"] for s in (slot_a, slot_b) if s}
    for subj in affected_subjects:
        orig_slots = sorted(
            [r for r in slots if r.get("status") == "planned" and _slot_subject(r) == subj
             and r.get("slot_date") and r["slot_date"] >= cutoff],
            key=_slot_key,
        )
        new_spots = sorted(
            [
                virtual.get(
                    r["id"],
                    (r["slot_date"], _period(r.get("slot_period")) or 0, _period(r.get("slot_order")) or 1),
                )
                for r in orig_slots
            ]
        )
        extra_moved = 0
        for row, spot_key in zip(orig_slots, new_spots):
            before = _planned_slot_before(row)
            spot = {"slot_date": spot_key[0], "slot_period": spot_key[1], "slot_order": spot_key[2]}
            if any(before.get(k) != spot[k] for k in ("slot_date", "slot_period", "slot_order")):
                slot_ops.append({
                    "slot_id": row["id"], "lesson_id": row.get("lesson_id"),
                    "subject": subj, "title": (row.get("lesson") or {}).get("title") or "",
                    "before": before,
                    "after": {**before, **spot, "source": "manual_subject_change"},
                })
                if row["id"] not in swapped_ids:
                    extra_moved += 1
        if extra_moved:
            order_notes.append(f"{subj} 차시 순서 유지({extra_moved}개 자리 조정)")

    # 3) 진도표 없는 칸(나이스·계획·변경·빈 칸) 기록; 떠난 자리가 빈 칸이면 '비움'으로 가린다
    change_records = []
    clear_at = []
    if slot_a:
        clear_at.append((day_b, period_b))
    elif label_a:
        change_records.append({"date": day_b, "period": period_b, "subject": label_a, "title": title_a, "note": "교시 맞바꾸기"})
    else:
        change_records.append({"date": day_b, "period": period_b, "subject": "", "blank": True, "title": "", "note": "교시 맞바꾸기(비움)"})

    if slot_b:
        clear_at.append((day_a, period_a))
    elif label_b:
        change_records.append({"date": day_a, "period": period_a, "subject": label_b, "title": title_b, "note": "교시 맞바꾸기"})
    else:
        change_records.append({"date": day_a, "period": period_a, "subject": "", "blank": True, "title": "", "note": "교시 맞바꾸기(비움)"})

    summary = f"{_short_day(day_a)} {period_a}교시 {label_a or '빈 칸'} ↔ {_short_day(day_b)} {period_b}교시 {label_b or '빈 칸'}"
    if order_notes:
        summary += " / " + " · ".join(order_notes)
    return {
        "status": "success",
        "kind": "swap",
        "slot_ops": slot_ops,
        "new_slots": [],
        "change_records": change_records,
        "clear_change_at": clear_at,
        "summary": summary,
    }


def apply_slot_plan(slot_ops: list[dict], new_slots: list[dict] | None = None) -> list[str]:
    """슬롯 변경·추가를 적용하고, 도중 실패하면 이미 고친 슬롯을 원래대로 되돌린 뒤 예외를 올린다."""
    done_ops: list[dict] = []
    added_ids: list[str] = []
    try:
        for op in slot_ops:
            _patch(SLOTS, op["slot_id"], op["after"])
            done_ops.append(op)
        for row in (new_slots or []):
            created = _post(SLOTS, row)
            if isinstance(created, list) and created and created[0].get("id"):
                added_ids.append(created[0]["id"])
            elif isinstance(created, dict) and created.get("id"):
                added_ids.append(created["id"])
    except Exception as exc:
        rollback_errors = []
        for op in reversed(done_ops):
            try:
                _patch(SLOTS, op["slot_id"], op["before"])
            except Exception as back:
                rollback_errors.append(f"{op['slot_id']}: {back}")
        for sid in added_ids:
            try:
                _patch(SLOTS, sid, {"slot_date": None, "slot_period": None})
            except Exception as back:
                rollback_errors.append(f"{sid}: {back}")
        if rollback_errors:
            raise RuntimeError(f"쓰다가 실패했고 일부 되돌리기도 실패했어요({'; '.join(rollback_errors)}). 원오류: {exc}") from exc
        raise RuntimeError(f"쓰다가 실패해서 방금 바꾼 {len(done_ops)}개를 원래대로 되돌렸어요. ({exc})") from exc
    return added_ids


def undo_slot_plan(slot_ops: list[dict], added_slot_ids: list[str] | None = None,
                   *, added_slots: list[dict] | None = None) -> None:
    """백업의 slot_ops 를 before 값으로 되돌리고, 새로 추가됐던 슬롯은 날짜 없음으로 비운다.

    중간에 실패하면 이미 되돌린 슬롯을 다시 after 값으로 맞춘 뒤 예외를 올린다.
    """
    added_map = {str(a.get("id")): a.get("after") for a in (added_slots or []) if a.get("id") and a.get("after")}
    done_ops: list[dict] = []
    done_added: list[str] = []
    try:
        for op in reversed(slot_ops):
            _patch(SLOTS, op["slot_id"], op["before"])
            done_ops.append(op)
        for sid in (added_slot_ids or []):
            _patch(SLOTS, sid, {"slot_date": None, "slot_period": None})
            done_added.append(sid)
    except Exception as exc:
        rollback_errors = []
        for op in reversed(done_ops):
            try:
                _patch(SLOTS, op["slot_id"], op["after"])
            except Exception as back:
                rollback_errors.append(f"{op['slot_id']}: {back}")
        for sid in reversed(done_added):
            if sid in added_map:
                try:
                    _patch(SLOTS, sid, added_map[sid])
                except Exception as back:
                    rollback_errors.append(f"{sid}: {back}")
        if rollback_errors:
            raise RuntimeError(f"되돌리다 실패했고 일부 복구도 실패했어요({'; '.join(rollback_errors)}). 원오류: {exc}") from exc
        raise RuntimeError(f"되돌리다 실패해서 이미 되돌린 {len(done_ops) + len(done_added)}개를 다시 원래 값으로 맞췄어요. ({exc})") from exc


def replace_subject_period(slots: list[dict], body: dict) -> dict:
    """오늘 교시를 다른 과목(또는 차시)으로 바꾼다.

    - 밀려난 기존 과목 차시는 완료 처리하지 않고 _push_plan 으로 다음 같은 과목 시간으로 민다(끝은 날짜 없음).
    - 들어오는 과목의 앞 미완료 차시는 저절로 완료로 바꾸지 않는다(교사 결정 2026-12-28).
    - 차시가 없는 과목(체육·자율 등)으로 바꿀 때는 기존 차시만 밀고, 바꾼 기록은 timetable.py 가 changes.json 에 저장한다.
    """
    plan = plan_subject_replace(slots, body)
    if plan.get("status") != "success":
        return plan
    if _truthy(body.get("dry_run")):
        return {**plan, "message": plan["summary"]}
    if not body.get("new_subject") and not body.get("target_record_key"):
        return {"status": "error", "message": "현재 교시와 바꿀 과목·차시 정보가 필요해요."}
    if plan["slot_ops"] or plan["new_slots"]:
        added_ids = apply_slot_plan(plan["slot_ops"], plan["new_slots"])
    else:
        added_ids = []
    updated = len(plan["slot_ops"]) + len(added_ids)
    return {
        "status": "success",
        "updated": updated,
        "added_slot_ids": added_ids,
        "plan": plan,
        "message": plan["summary"],
    }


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
