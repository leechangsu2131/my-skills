import json
import os
import re
import time
import functools
import threading
from datetime import date, datetime, timedelta
from io import BytesIO

import fitz
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS

import schedule
from skill_env import data_dir  # schedule 이 _shared 를 경로에 넣어 둠


# 실행 기록(최근 50건)은 데이터 폴더에 둔다 — 현재 폴더 기준 상대 경로면 켠 폴더마다 다른 파일이 생김(ISSUE-10)
LOG_NAME = "activity_log.json"
LEGACY_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), LOG_NAME)
SPLIT_PDF_FILENAME_PATTERN = re.compile(r"_p\d+(?:-\d+)?\.pdf$", re.IGNORECASE)
DASHBOARD_CACHE_TTL_SECONDS = max(0.0, float(os.getenv("DASHBOARD_CACHE_TTL_SECONDS", "3")))
_DASHBOARD_CACHE = {}
# 이 서버 프로세스 안에서 수업배치 쓰기(연결·읽기·변경·기록·캐시 비우기)를 한 번에 하나씩만 실행한다(ISSUE-004, T77).
_SCHEDULE_WRITE_LOCK = threading.Lock()


def log_action(action, subject, details=""):
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "subject": subject,
        "details": details,
    }
    logs = load_logs()
    logs.insert(0, log_entry)
    logs = logs[:50]
    with open(log_path(), "w", encoding="utf-8") as handle:
        json.dump(logs, handle, ensure_ascii=False, indent=2)


def log_path():
    return str(data_dir("teacherlesson-schedule") / LOG_NAME)


def load_logs():
    path = log_path()
    if not os.path.exists(path):
        path = LEGACY_LOG_FILE  # 새 파일이 아직 없으면 스킬 폴더의 옛 기록을 이어 씀(옛 파일은 고치지 않음)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return []


def _pdf_download_name(record):
    return (
        f"{record.get(schedule.COLUMN_SUBJECT, 'lesson')}_"
        f"{record.get(schedule.COLUMN_LESSON, 'fragment')}.pdf"
    )


def _is_pre_split_pdf(pdf_path):
    normalized = os.path.normpath(pdf_path)
    parts = [part.casefold() for part in normalized.split(os.sep) if part]
    if "pdf_splits" in parts:
        return True
    return SPLIT_PDF_FILENAME_PATTERN.search(os.path.basename(normalized)) is not None


def _send_pdf_file(pdf_path, record):
    return send_file(
        pdf_path,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=_pdf_download_name(record),
    )


def _parse_pdf_page_range(record):
    start_text = schedule._clean_text(record.get(schedule.COLUMN_START_PAGE, ""))
    end_text = schedule._clean_text(record.get(schedule.COLUMN_END_PAGE, ""))
    if not start_text and not end_text:
        return None
    try:
        start_page = int(start_text) if start_text else None
        end_page = int(end_text) if end_text else start_page
    except ValueError:
        return None
    if start_page is None or end_page is None or start_page < 1 or end_page < start_page:
        return None
    return start_page, end_page


def _month_bounds(target_date):
    month_start = target_date.replace(day=1)
    if target_date.month == 12:
        next_month = date(target_date.year + 1, 1, 1)
    else:
        next_month = date(target_date.year, target_date.month + 1, 1)
    return month_start, next_month - timedelta(days=1)


def _week_bounds(target_date):
    week_start = target_date - timedelta(days=target_date.weekday())
    return week_start, week_start + timedelta(days=4)


def _parse_item_date(item):
    return schedule._parse_date(
        item.get("planned_date") or item.get("slot_date") or item.get(schedule.COLUMN_DATE),
        allow_blank=True,
    )


def _item_status(item):
    status = schedule._clean_text(item.get("status")).casefold()
    if status:
        return status
    return "done" if schedule._is_done(item) else "planned"


def _sort_serialized_items(items):
    return sorted(
        items,
        key=lambda item: (
            _parse_item_date(item) or date.max,
            schedule._safe_int(item.get("planned_period")),
            schedule._safe_int(item.get("lesson")),
            schedule._safe_int(item.get("row_number")),
        ),
    )


def _serialize_lesson_item(item):
    subject = schedule._subject_of(item)
    lesson_id = schedule._clean_text(item.get(schedule.COLUMN_LESSON_ID))
    planned_date = schedule._clean_text(
        item.get("slot_date") or item.get(schedule.COLUMN_DATE)
    )
    planned_period = schedule._clean_text(
        item.get("slot_period") or item.get("planned_period") or item.get("계획교시")
    )
    status = _item_status(item)
    row_number = item.get("_row")
    record_key = lesson_id or item.get("_record_key") or row_number

    payload = dict(item)
    payload.update(
        {
            "subject": subject,
            "lesson_id": lesson_id,
            "record_key": record_key,
            "row_number": row_number,
            "bridge_row": item.get("_bridge_row"),
            "title": schedule._clean_text(item.get(schedule.COLUMN_TITLE)),
            "lesson": schedule._clean_text(item.get(schedule.COLUMN_LESSON)),
            "unit": schedule._clean_text(item.get(schedule.COLUMN_UNIT)),
            "planned_date": planned_date,
            "planned_period": planned_period,
            "pdf_path": schedule._clean_text(item.get(schedule.COLUMN_PDF)),
            "status": status,
            "is_done": status == "done",
        }
    )
    return payload


def _serialize_lessons(items):
    return [_serialize_lesson_item(item) for item in items]


def _build_subject_timeline(records, subjects, bridge_rows, today):
    timeline_items = _sort_serialized_items(
        _serialize_lessons(
            schedule.get_schedule_range(records, bridge_rows=bridge_rows, include_done=True)
        )
    )

    grouped = {}
    for item in timeline_items:
        grouped.setdefault(item["subject"], []).append(item)

    timeline = {}
    for subject in subjects:
        items = _sort_serialized_items(grouped.get(subject, []))
        upcoming = [item for item in items if not item["is_done"]]
        recent_done = [item for item in items if item["is_done"]]
        recent_done = sorted(recent_done, key=lambda item: (_parse_item_date(item) or date.min, str(item.get("planned_period") or "")), reverse=True)

        next_item = None
        future_pending = [item for item in upcoming if (_parse_item_date(item) or today) >= today]
        if future_pending:
            next_item = future_pending[0]
        elif upcoming:
            next_item = upcoming[0]

        timeline[subject] = {
            "subject": subject,
            "next": next_item,
            "upcoming": upcoming[:8],
            "recent": recent_done[:4],
            "items": items,
            "completed_count": len(recent_done),
            "total_count": len(items),
        }

    return timeline


def _cache_now():
    return time.monotonic()


def _dashboard_cache_key(board_date):
    return board_date.isoformat() if board_date else "__default__"


def _clear_dashboard_cache():
    _DASHBOARD_CACHE.clear()


def _get_cached_dashboard_payload(board_date=None):
    if DASHBOARD_CACHE_TTL_SECONDS <= 0:
        return None

    key = _dashboard_cache_key(board_date)
    entry = _DASHBOARD_CACHE.get(key)
    if entry is None:
        return None

    if entry["expires_at"] <= _cache_now():
        _DASHBOARD_CACHE.pop(key, None)
        return None

    return entry["payload"]


def _store_cached_dashboard_payload(board_date, payload):
    if DASHBOARD_CACHE_TTL_SECONDS <= 0:
        return payload

    _DASHBOARD_CACHE[_dashboard_cache_key(board_date)] = {
        "expires_at": _cache_now() + DASHBOARD_CACHE_TTL_SECONDS,
        "payload": payload,
    }
    return payload


def _build_dashboard_payload(board_date=None):
    ws = schedule.connect()
    records = schedule.load_all(ws)
    bridge_rows = schedule.load_bridge_rows_for_progress_ws(ws)
    subjects = schedule.get_subjects(records)

    today = date.today()
    board_date = board_date or today
    week_start, week_end = _week_bounds(board_date)
    month_start, month_end = _month_bounds(board_date)
    next_school_day = schedule.get_next_school_day(
        records,
        start_date=today,
        bridge_rows=bridge_rows,
        include_done=True,
    )

    today_items = _serialize_lessons(
        schedule.get_schedule_by_date(records, today, bridge_rows=bridge_rows, include_done=True)
    )
    next_school_day_items = _serialize_lessons(
        schedule.get_schedule_by_date(
            records,
            next_school_day,
            bridge_rows=bridge_rows,
            include_done=True,
        )
    ) if next_school_day else []
    thisweek_items = _serialize_lessons(
        schedule.get_schedule_range(
            records,
            start_date=week_start,
            end_date=week_end,
            bridge_rows=bridge_rows,
            include_done=True,
        )
    )
    thismonth_items = _serialize_lessons(
        schedule.get_schedule_range(
            records,
            start_date=month_start,
            end_date=month_end,
            bridge_rows=bridge_rows,
            include_done=True,
        )
    )
    agenda_items = _serialize_lessons(
        schedule.get_schedule_range(
            records,
            start_date=today,
            bridge_rows=bridge_rows,
            include_done=True,
        )
    )
    subject_timeline = _build_subject_timeline(records, subjects, bridge_rows, today)

    views = [
        {
            "id": "history",
            "label": "History",
            "title": "Recent Activity",
            "type": "history_feed",
            "data": load_logs(),
        },
        {
            "id": "today",
            "label": "Today",
            "title": f"Today ({today.isoformat()})",
            "type": "lesson_list",
            "date": today.isoformat(),
            "data": today_items,
        },
        {
            "id": "next_school_day",
            "label": "Next School Day",
            "title": (
                f"Next School Day ({next_school_day.isoformat()})"
                if next_school_day
                else "Next School Day"
            ),
            "type": "lesson_list",
            "date": next_school_day.isoformat() if next_school_day else "",
            "data": next_school_day_items,
        },
        {
            "id": "thisweek",
            "label": "This Week",
            "title": f"This Week ({week_start.isoformat()} - {week_end.isoformat()})",
            "type": "lesson_list",
            "board_date": board_date.isoformat(),
            "start_date": week_start.isoformat(),
            "end_date": week_end.isoformat(),
            "data": thisweek_items,
        },
        {
            "id": "thismonth",
            "label": "This Month",
            "title": f"This Month ({month_start.isoformat()} - {month_end.isoformat()})",
            "type": "lesson_list",
            "board_date": board_date.isoformat(),
            "start_date": month_start.isoformat(),
            "end_date": month_end.isoformat(),
            "data": thismonth_items,
        },
        {
            "id": "subject_timeline",
            "label": "Timeline",
            "title": "Subject Schedule Timeline",
            "type": "subject_timeline",
            "data": subject_timeline,
        },
        {
            "id": "agenda",
            "label": "Agenda",
            "title": "Upcoming Lesson Slots",
            "type": "lesson_list",
            "data": agenda_items,
        },
    ]

    return {"views": views, "subjects": subjects, "board_date": board_date.isoformat(), "today": today.isoformat()}


def _dashboard_payload(board_date=None):
    cached_payload = _get_cached_dashboard_payload(board_date)
    if cached_payload is not None:
        return cached_payload

    payload = _build_dashboard_payload(board_date=board_date)
    return _store_cached_dashboard_payload(board_date, payload)


def _action_success(result, status_code=200):
    return jsonify(
        {
            "status": "success",
            "message": result.get("message", ""),
            "result": result,
        }
    ), status_code


def _action_error(message, status_code=400):
    return jsonify({"status": "error", "message": message}), status_code


def _json_schedule_errors(view):
    """시트 읽기·머리글 문제(`schedule.ScheduleError`, ValueError 의 하위가 아님)를 JSON 오류(500)로 바꾼다.

    수업 비서가 "알 수 없는 오류" 대신 문장을 그대로 보여 줄 수 있게 한다(ISSUE-005).
    쓰기 잠금(`_SCHEDULE_WRITE_LOCK`)은 각 경로의 `with` 로 건다(T77).
    `@app.route` 바로 아래에 붙인다.
    """
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except schedule.ScheduleError as exc:
            return _action_error(str(exc), 500)

    return wrapper


app = Flask(__name__)
CORS(app)


_ISO_DATE_WITH_TIME = re.compile(r"^(\d{4}-\d{1,2}-\d{1,2})[T ]\d")


def _bridge_slot_sort_key(row):
    """수업배치 정렬 키. slot_date 가 '2026-12-01 00:00:00' 처럼 시각이 붙어 있으면 날짜 부분만 쓴다.

    schedule._bridge_row_sort_key 는 'YYYY-MM-DD' 처럼 날짜만 받아서, 시각이 붙으면 ValueError 가 난다.
    """
    text = schedule._clean_text(row.get("slot_date"))
    matched = _ISO_DATE_WITH_TIME.match(text)
    if matched:
        row = {**row, "slot_date": matched.group(1)}
    return schedule._bridge_row_sort_key(row)


@app.route("/api/lessons")
def subject_lessons():
    """한 과목의 모든 차시(완료 포함)를 진도표 순서대로. 수업 비서의 '실제로 할 차시 고르기'가 쓴다."""
    subject = schedule._clean_text(request.args.get("subject", ""))
    if not subject:
        return _action_error("subject 가 필요해요.")
    try:
        ws = schedule.connect()
        records = schedule.load_all(ws)
    except (ValueError, schedule.ScheduleError) as exc:
        return _action_error(f"진도표를 읽지 못했어요: {exc}", 500)
    # 계획 날짜·교시는 수업배치(bridge)의 '계획' 칸에서 읽는다(진도표 날짜 열은 머리글이 덮여 믿기 어려움)
    slots = {}
    bridge = schedule._load_bridge_support(ws)
    try:
        bridge_rows = sorted((bridge or {}).get("rows", []), key=_bridge_slot_sort_key)
    except ValueError as exc:  # 날짜를 도저히 못 읽는 줄: 파이썬 오류 대신 JSON 오류로
        return _action_error(f"수업배치의 날짜를 읽지 못했어요: {exc}", 500)
    for row in bridge_rows:
        lesson_id = schedule._clean_text(row.get(schedule.COLUMN_LESSON_ID))
        if lesson_id and schedule._is_bridge_planned(row) and lesson_id not in slots:
            slots[lesson_id] = (schedule._clean_text(row.get("slot_date"))[:10], schedule._clean_text(row.get("slot_period")))
    items = []
    for record in sorted(records, key=lambda r: r.get("_row", 0)):
        if schedule._clean_text(record.get(schedule.COLUMN_SUBJECT)) != subject:
            continue
        lesson_id = schedule._lesson_id_of(record)
        done = bool(schedule._is_done(record))
        slot_date, slot_period = slots.get(lesson_id, ("", "")) if not done else ("", "")
        items.append({
            "record_key": lesson_id or record.get("_record_key") or record.get("_row"),
            "unit": schedule._clean_text(record.get(schedule.COLUMN_UNIT)),
            "lesson": schedule._clean_text(record.get(schedule.COLUMN_LESSON)),
            "title": schedule._clean_text(record.get(schedule.COLUMN_TITLE)),
            "done": done,
            "planned_date": slot_date,
            "planned_period": slot_period,
        })
    return jsonify({"status": "success", "subject": subject, "items": items})


@app.route("/api/dashboard")
def dashboard():
    board_date_text = request.args.get("board_date")
    board_date = date.fromisoformat(board_date_text) if board_date_text else None
    return jsonify(_dashboard_payload(board_date=board_date))


@app.route("/api/done", methods=["POST"])
@_json_schedule_errors
def done():
    data = request.json or {}
    subject = data.get("subject")
    target = data.get("target_date")
    record_key = data.get("record_key")
    bridge_row = data.get("bridge_row")
    target_date = date.fromisoformat(target) if target else None

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.mark_done(
                ws,
                records,
                subject,
                target_date,
                record_key=record_key,
                bridge_row_number=bridge_row,
            )
        except ValueError as exc:
            return _action_error(str(exc))

        log_action(
            "lesson_done",
            subject,
            f"target_date={target_date.isoformat()}" if target_date else "next_slot",
        )
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/push", methods=["POST"])
@_json_schedule_errors
def push():
    data = request.json or {}
    subject = data.get("subject")
    days = data.get("days", 7)
    target = data.get("from_date")
    from_date = date.fromisoformat(target) if target else None

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.push_schedule(ws, records, subject, days, from_date)
        except ValueError as exc:
            return _action_error(str(exc))

        log_action(
            "push_schedule",
            subject,
            f"days={days}, from_date={from_date.isoformat() if from_date else 'all'}",
        )
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/extend", methods=["POST"])
@_json_schedule_errors
def extend():
    data = request.json or {}
    subject = data.get("subject")
    row_number = data.get("row_number")
    bridge_row = data.get("bridge_row")

    try:
        if row_number not in (None, ""):
            row_number = int(row_number)
        else:
            row_number = None
        if bridge_row not in (None, ""):
            bridge_row = int(bridge_row)
        else:
            bridge_row = None
    except ValueError as exc:
        return _action_error(str(exc))

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.extend_lesson(
                ws,
                records,
                subject,
                row_number=row_number,
                bridge_row_number=bridge_row,
            )
        except ValueError as exc:
            return _action_error(str(exc))

        log_action(
            "extend_lesson",
            subject,
            f"row_number={row_number or 'next'}, bridge_row={bridge_row or 'auto'}",
        )
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/pull", methods=["POST"])
@_json_schedule_errors
def pull():
    data = request.json or {}
    bridge_row = data.get("bridge_row")
    subject = data.get("subject", "")

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.pull_bridge_slot(ws, records, bridge_row)
        except ValueError as exc:
            return _action_error(str(exc))

        log_action("pull_subject_flow", subject, f"bridge_row={bridge_row}")
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/catch-up", methods=["POST"])
@_json_schedule_errors
def catch_up():
    data = request.json or {}
    subject = data.get("subject", "")
    bridge_row = data.get("bridge_row")
    record_key = data.get("record_key")

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.catch_up_to_lesson(
                ws,
                records,
                subject,
                bridge_row_number=bridge_row,
                record_key=record_key,
            )
        except ValueError as exc:
            return _action_error(str(exc))

        log_action("catch_up_to_lesson", subject, f"bridge_row={bridge_row}, record_key={record_key or ''}")
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/move", methods=["POST"])
@_json_schedule_errors
def move():
    data = request.json or {}
    bridge_row = data.get("bridge_row")
    direction = data.get("direction")
    subject = data.get("subject", "")

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.move_bridge_slot(ws, records, bridge_row, direction)
        except ValueError as exc:
            return _action_error(str(exc))

        log_action("move_slot", subject, f"bridge_row={bridge_row}, direction={direction}")
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/swap", methods=["POST"])
@_json_schedule_errors
def swap():
    data = request.json or {}
    first_bridge_row = data.get("first_bridge_row")
    second_bridge_row = data.get("second_bridge_row")
    subject = data.get("subject", "")

    with _SCHEDULE_WRITE_LOCK:
        try:
            ws = schedule.connect()
            records = schedule.load_all(ws)
            result = schedule.swap_bridge_slots(ws, records, first_bridge_row, second_bridge_row)
        except ValueError as exc:
            return _action_error(str(exc))

        log_action(
            "swap_slots",
            subject,
            f"first_bridge_row={first_bridge_row}, second_bridge_row={second_bridge_row}",
        )
        _clear_dashboard_cache()
    return _action_success(result)


@app.route("/api/pdf/<record_key>")
def serve_pdf_fragment(record_key):
    ws = schedule.connect()
    records = schedule.load_all(ws)
    record = schedule.find_record_by_key(records, record_key)

    if not record:
        return "Record not found", 404

    raw_pdf_path = schedule._clean_text(record.get(schedule.COLUMN_PDF, ""))
    pdf_path = schedule.resolve_pdf_path(raw_pdf_path)

    if not pdf_path or not os.path.exists(pdf_path):
        return f"PDF not found: {pdf_path}", 404

    if _is_pre_split_pdf(pdf_path):
        return _send_pdf_file(pdf_path, record)

    page_range = _parse_pdf_page_range(record)
    if page_range is None:
        return _send_pdf_file(pdf_path, record)

    start_page, end_page = page_range
    doc = fitz.open(pdf_path)
    page_count = len(doc)
    requested_page_count = end_page - start_page + 1

    if (
        start_page > page_count
        or end_page > page_count
        or requested_page_count >= page_count
    ):
        doc.close()
        return _send_pdf_file(pdf_path, record)

    start_index = start_page - 1
    end_index = end_page - 1
    new_doc = fitz.open()
    new_doc.insert_pdf(doc, from_page=start_index, to_page=end_index)
    pdf_bytes = new_doc.write()
    new_doc.close()
    doc.close()

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=False,
        download_name=_pdf_download_name(record),
    )


if __name__ == "__main__":
    app.run(port=5000, debug=True)
