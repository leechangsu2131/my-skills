"""하루·주간·월별 화면이 함께 쓰는 시간표 채우기 모듈.

진도표(Supabase)에는 예정 차시의 날짜·교시만 있어서, 차시가 없는 교시(체육·자율·동아리·진로·전담)나
이미 지난 날의 수업이 비어 보인다. 이 모듈은 **빈 교시만** 아래 차례로 채운다:

    진도표 → 바꾼 기록(changes.json) → 학년말 등 계획 파일(with_plan_cells) → 나이스(neis_week.json)

진도표에 수업이 있는 교시는 절대 가리지 않는다.
요청 한 번에 각 파일을 한 번만 읽고, 크롬에는 절대 붙지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import term_replan

SUBJECT_ALIASES = {
    "자율·자치활동": "자율",
    "자율자치활동": "자율",
    "동아리활동": "동아리",
    "진로활동": "진로",
}
NO_LESSON_SUBJECTS = ("체육", "자율", "동아리", "진로", "영어")
DEFAULT_SUBJECT_ORDER = ("국어", "수학", "사회", "과학", "도덕", "영어", "음악", "미술", "체육", "자율", "동아리", "진로")

_KST = timezone(timedelta(hours=9))
_REFRESH_LOCK = threading.Lock()
_CHANGE_LOCK = threading.Lock()


def canonical_subject(name: str) -> str:
    """나이스와 계획 파일의 과목 이름 차이를 맞춘다."""
    cleaned = " ".join(str(name or "").split())
    return SUBJECT_ALIASES.get(cleaned, cleaned)


def same_subject(a: str, b: str) -> bool:
    """표시 이름이 조금 달라도 같은 과목이면 참."""
    ca, cb = canonical_subject(a), canonical_subject(b)
    return bool(ca and cb and ca == cb)


def changes_file() -> Path | None:
    """두 PC 가 함께 보는 바꾼 기록 파일 경로(OneDrive 가 없으면 None)."""
    base = term_replan.onedrive_data_dir()
    return base / "timetable" / "changes.json" if base else None


def load_neis_cache(path: Path | None = None) -> dict:
    """저장된 neis_week.json 만 읽는다. 크롬에 붙지 않는다."""
    target = path if path is not None else term_replan.neis_file()
    if not target or not target.is_file():
        return {"updatedAt": "", "records": []}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("records"), list):
            return {"updatedAt": "", "records": []}
        return {"updatedAt": str(data.get("updatedAt") or ""), "records": data["records"]}
    except (OSError, ValueError, TypeError) as exc:
        print(f"[timetable] 나이스 시간표를 못 읽었어요: {type(exc).__name__}: {exc}", file=sys.stderr)
        return {"updatedAt": "", "records": []}


def load_plans(folder: Path | None = None) -> list[dict]:
    """계획 폴더의 JSON 파일을 가장 나중에 고친 순으로 한 번에 읽는다."""
    target = folder if folder is not None else term_replan.plan_dir()
    if not target or not target.is_dir():
        return []
    plans: list[dict] = []
    try:
        paths = sorted(target.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError as exc:
        print(f"[timetable] 계획 폴더를 못 읽었어요: {type(exc).__name__}: {exc}", file=sys.stderr)
        return []
    for path in paths:
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(plan, dict) and "start" in plan and "end" in plan:
                plans.append(plan)
        except (OSError, ValueError, TypeError) as exc:
            print(f"[timetable] 계획 파일({path.name})을 못 읽었어요: {type(exc).__name__}: {exc}", file=sys.stderr)
    return plans


class ChangesReadError(RuntimeError):
    """쓰기 전 changes.json 을 읽지 못했을 때 올린다(깨진 파일 덮어쓰기 방지)."""


def load_changes_strict(path: Path | None = None) -> list[dict]:
    """changes.json 을 엄격하게 읽는다. 파일이 없으면 [], 깨졌거나 못 읽으면 ChangesReadError."""
    target = path if path is not None else changes_file()
    if not target or not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ChangesReadError(f"바꾼 시간표 기록({target.name})을 읽지 못했어요. 파일이 깨졌을 수 있어 저장을 멈췄어요.") from exc
    if isinstance(data, dict):
        items = data.get("changes", [])
        if not isinstance(items, list):
            raise ChangesReadError(f"바꾼 시간표 기록({target.name}) 모양이 올바르지 않아 저장을 멈췄어요.")
    elif isinstance(data, list):
        items = data
    else:
        raise ChangesReadError(f"바꾼 시간표 기록({target.name}) 모양이 올바르지 않아 저장을 멈췄어요.")
    return [item for item in items if isinstance(item, dict)]


def load_changes(path: Path | None = None) -> list[dict]:
    """차시 없는 과목으로 바꾼 기록(changes.json)을 화면 표시용으로 읽는다(실패하면 빈 목록)."""
    try:
        return load_changes_strict(path)
    except ChangesReadError as exc:
        print(f"[timetable] {exc}", file=sys.stderr)
        return []


def neis_updated_label(updated_at: str) -> str:
    """ISO 시각을 '12/17' 처럼 짧은 한국 날짜로 바꾼다."""
    raw = str(updated_at or "").strip()
    if not raw:
        return ""
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(_KST)
        return f"{dt.month}/{dt.day}"
    except ValueError:
        try:
            d = date.fromisoformat(raw[:10])
            return f"{d.month}/{d.day}"
        except ValueError:
            return ""


def _neis_meta(cache: dict) -> dict:
    updated_at = str(cache.get("updatedAt") or "")
    return {
        "updated_at": updated_at,
        "updated_label": neis_updated_label(updated_at),
    }


def _change_cell(entry: dict) -> dict | None:
    try:
        period = int(entry["period"])
    except (KeyError, TypeError, ValueError):
        return None
    if entry.get("blank") is True:
        return {"period": period, "blank": True, "from": "변경", "change_id": str(entry.get("id") or "")}
    subject = canonical_subject(entry.get("subject", ""))
    if not subject:
        return None
    return {
        "period": period,
        "subject": subject,
        "unit": "",
        "lesson": "",
        "lesson_part": "",
        "title": str(entry.get("title") or ""),
        "record_key": "",
        "slot_id": None,
        "status": "",
        "has_pdf": False,
        "plan_note": str(entry.get("note") or ""),
        "plan_only": True,
        "from": "변경",
        "change_id": str(entry.get("id") or ""),
    }


def _neis_cell(rec: dict) -> dict | None:
    try:
        period = int(rec["period"])
    except (KeyError, TypeError, ValueError):
        return None
    subject = canonical_subject(rec.get("subject", ""))
    if not subject:
        return None
    return {
        "period": period,
        "subject": subject,
        "unit": str(rec.get("unit") or ""),
        "lesson": "",
        "lesson_part": "",
        "title": str(rec.get("content") or ""),
        "record_key": "",
        "slot_id": None,
        "status": "",
        "has_pdf": False,
        "plan_note": "",
        "plan_only": True,
        "from": "나이스",
    }


def fill_range(
    start: date,
    end: date,
    items_by_day: dict[str, list[dict]],
    *,
    plan_folder: Path | None = None,
    neis_path: Path | None = None,
    changes_path: Path | None = None,
    use_default_sources: bool = True,
) -> tuple[dict[str, list[dict]], dict]:
    """날짜 범위의 빈 교시를 바꾼 기록 → 계획 파일 → 나이스 차례로 채우고, 나이스와 다르면 표시한다.

    반환: (채운 items_by_day, {"updated_at": ..., "updated_label": ...})
    파일은 요청 한 번에 한 번씩만 읽는다.
    """
    start_iso, end_iso = start.isoformat(), end.isoformat()
    if use_default_sources or neis_path is not None:
        cache = load_neis_cache(neis_path)
    else:
        cache = {"updatedAt": "", "records": []}
    neis_grid = term_replan.grid(cache.get("records", []), start_iso, end_iso)

    if use_default_sources or changes_path is not None:
        all_changes = load_changes(changes_path)
    else:
        all_changes = []
    changes_by_day: dict[str, dict[int, dict]] = {}
    for entry in all_changes:
        day_iso = str(entry.get("date") or "")
        if not (start_iso <= day_iso <= end_iso):
            continue
        cell = _change_cell(entry)
        if cell is not None:
            # 같은 날·교시에 여러 변경이 있으면 뒤(최신) 기록을 쓴다
            changes_by_day.setdefault(day_iso, {})[cell["period"]] = cell

    if use_default_sources or plan_folder is not None:
        plans = load_plans(plan_folder)
    else:
        plans = []

    neis_by_day: dict[str, dict[int, dict]] = {}
    for (day_iso, period), rec in neis_grid.items():
        neis_by_day.setdefault(day_iso, {})[int(period)] = rec

    filled: dict[str, list[dict]] = {}
    current = start
    while current <= end:
        iso = current.isoformat()
        rows = [dict(r) for r in items_by_day.get(iso, [])]
        taken = {int(r["period"]) for r in rows if r.get("period") is not None and str(r.get("period")).isdigit()}

        # 2순위: 바꾼 기록(차시 없는 과목으로 바꾼 것 또는 빈 칸으로 비운 것 — 진도표는 위에서 이미 taken 이라 항상 이김)
        for period, cell in changes_by_day.get(iso, {}).items():
            if period not in taken:
                if not cell.get("blank"):
                    rows.append(cell)
                taken.add(period)

        # 3순위: 계획 파일(with_plan_cells 재사용, 미리 읽은 plans 를 넘겨 중복 읽기 방지)
        if plans:
            rows = term_replan.with_plan_cells(current, rows, folder=plan_folder, plans=plans)
            taken = {int(r["period"]) for r in rows if r.get("period") is not None and str(r.get("period")).isdigit()}

        # 4순위: 나이스
        day_neis = neis_by_day.get(iso, {})
        for period, rec in day_neis.items():
            if period not in taken:
                cell = _neis_cell(rec)
                if cell is not None:
                    rows.append(cell)
                    taken.add(period)

        # 나이스와 과목이 다르면(이름 차이는 같은 것으로 봄) 작은 회색 글로 붙일 값을 단다
        for row in rows:
            period_val = row.get("period")
            if period_val is not None and str(period_val).isdigit():
                neis_rec = day_neis.get(int(period_val))
                if neis_rec and not same_subject(row.get("subject", ""), neis_rec.get("subject", "")):
                    row["neis_subject"] = canonical_subject(neis_rec.get("subject", ""))
                else:
                    row.pop("neis_subject", None)

        filled[iso] = sorted(rows, key=lambda r: int(r["period"]) if r.get("period") is not None and str(r.get("period")).isdigit() else 99)
        current += timedelta(days=1)

    return filled, _neis_meta(cache)


def fill_day(
    day: date,
    lessons: list[dict],
    *,
    plan_folder: Path | None = None,
    neis_path: Path | None = None,
    changes_path: Path | None = None,
    use_default_sources: bool = True,
) -> tuple[list[dict], dict]:
    """하루 시간표의 빈 교시를 fill_range 와 똑같은 규칙으로 채운다."""
    filled, meta = fill_range(
        day,
        day,
        {day.isoformat(): lessons},
        plan_folder=plan_folder,
        neis_path=neis_path,
        changes_path=changes_path,
        use_default_sources=use_default_sources,
    )
    return filled.get(day.isoformat(), []), meta


def refresh_neis_background() -> None:
    """수업 비서를 켤 때 뒤에서 한 번만 나이스 교시표를 새로 읽어 본다. 실패하면 조용히 옛것을 쓴다."""
    def _worker():
        if not _REFRESH_LOCK.acquire(blocking=False):
            return
        try:
            term_replan.load_neis(refresh=True)
        except Exception as exc:
            print(f"[timetable] 나이스 시간표 뒤에서 갱신 건너뜀: {type(exc).__name__}: {exc}", file=sys.stderr)
        finally:
            _REFRESH_LOCK.release()

    threading.Thread(target=_worker, name="neis-refresh", daemon=True).start()


# ──────────────────────────── 과목 바꾸기 · 맞바꾸기 · 되돌리기 ────────────────────────────

def backup_dir() -> Path:
    return term_replan.data_dir("teacherlesson-assistant") / "schedule_backups"


def write_changes_atomic(changes: list[dict], path: Path | None = None) -> Path:
    """changes.json 을 임시 파일에 쓴 뒤 os.replace 로 한 번에 바꿔치기한다(BOM 없는 UTF-8)."""
    target = path if path is not None else changes_file()
    if target is None:
        raise RuntimeError("OneDrive 폴더를 찾지 못해 바꾼 기록(changes.json)을 저장할 수 없어요.")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(_KST).isoformat(timespec="seconds"),
        "changes": changes,
    }
    tmp = target.with_name(f"{target.name}.tmp.{os.getpid()}.{uuid4().hex[:6]}")
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise
    return target


def _merge_changes(current: list[dict], clear_at: list[tuple[str, int]], records: list[dict]) -> list[dict]:
    """clear_at 칸의 옛 바꾼 기록을 지우고, 새 records 로 같은 (date, period) 를 덮어쓴다."""
    drop = {(str(d), int(p)) for d, p in clear_at}
    drop.update((str(r["date"]), int(r["period"])) for r in records)
    kept = []
    for item in current:
        try:
            key = (str(item.get("date") or ""), int(item.get("period")))
        except (TypeError, ValueError):
            kept.append(item)
            continue
        if key not in drop:
            kept.append(item)
    now = datetime.now(_KST).isoformat(timespec="seconds")
    for rec in records:
        if rec.get("blank") is True:
            kept.append({
                "id": f"chg-{uuid4().hex[:8]}",
                "date": str(rec["date"]),
                "period": int(rec["period"]),
                "subject": "",
                "blank": True,
                "title": "",
                "note": str(rec.get("note") or ""),
                "created_at": now,
                "source": "change",
            })
        else:
            kept.append({
                "id": f"chg-{uuid4().hex[:8]}",
                "date": str(rec["date"]),
                "period": int(rec["period"]),
                "subject": canonical_subject(rec["subject"]),
                "title": str(rec.get("title") or ""),
                "note": str(rec.get("note") or ""),
                "created_at": now,
                "source": "change",
            })
    return sorted(kept, key=lambda c: (str(c.get("date") or ""), int(c.get("period") or 99), str(c.get("id") or "")))


def _norm_slot_fields(row: dict) -> dict:
    """백업의 before/after 와 현재 DB 행을 비교할 때 쓰는 정규화된 칸 값."""
    period = row.get("slot_period")
    if period is not None and str(period).strip() != "":
        try:
            period = int(period)
        except (TypeError, ValueError):
            pass
    else:
        period = None
    order = row.get("slot_order")
    try:
        order = int(order) if order is not None else 1
    except (TypeError, ValueError):
        order = 1
    return {
        "slot_date": row.get("slot_date") or None,
        "slot_period": period,
        "slot_order": order,
        "status": str(row.get("status") or ""),
        "source": str(row.get("source") or ""),
        "memo": str(row.get("memo") or ""),
    }


def _slot_matches(current_row: dict | None, expected: dict) -> bool:
    if current_row is None:
        return False
    cur = _norm_slot_fields(current_row)
    exp = _norm_slot_fields(expected)
    return all(cur[k] == exp[k] for k in expected.keys() if k in cur)


def plan_fingerprint(plan: dict) -> str:
    """미리보기 계획(슬롯 바꿈·추가·기록)을 정렬한 JSON 의 SHA-256 해시."""
    canonical = {
        "kind": plan.get("kind") or "",
        "slot_ops": sorted(
            [
                {
                    "slot_id": str(op.get("slot_id") or ""),
                    "lesson_id": str(op.get("lesson_id") or ""),
                    "before": _norm_slot_fields(op.get("before") or {}),
                    "after": _norm_slot_fields(op.get("after") or {}),
                }
                for op in (plan.get("slot_ops") or [])
            ],
            key=lambda x: (x["slot_id"], x["lesson_id"]),
        ),
        "new_slots": sorted(
            list(plan.get("new_slots") or []),
            key=lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False),
        ),
        "change_record": plan.get("change_record") or None,
        "change_records": sorted(
            list(plan.get("change_records") or []),
            key=lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False),
        ),
        "clear_change_at": sorted([[str(d), int(p)] for d, p in (plan.get("clear_change_at") or [])]),
    }
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def available_subjects(db=None, *, neis_path: Path | None = None, use_default_sources: bool = True,
                       target_date: str = "", target_period: int | None = None,
                       today: date | None = None) -> list[dict]:
    """진도표 과목 + 차시 없는 과목(체육·자율·동아리·진로·영어 등) 목록을 돌려준다.

    자동 선택 차시는 supabase_schedule.pick_auto_lesson 한 함수를 그대로 쓴다.
    """
    import supabase_schedule as sm

    names: list[str] = []
    seen: set[str] = set()
    first_by_subject: dict[str, dict | None] = {}
    has_db_lessons: set[str] = set()
    no_remaining_msg = sm.NO_REMAINING_LESSON_MSG

    def add(name: str):
        canon = canonical_subject(name)
        if canon and canon not in seen:
            seen.add(canon)
            names.append(canon)

    if db is not None:
        picker = getattr(db, "pick_auto_lesson", sm.pick_auto_lesson)
        db_subjects = db._get(db.SUBJECTS, order="sort_order", select="id,name,sort_order")
        all_lessons = db._get(db.LESSONS, order="sort_order", select="id,legacy_lesson_id,subject_id,lesson_number,title,sort_order")
        slots = db._get(db.SLOTS, order="slot_date,slot_period,slot_order", select="id,lesson_id,slot_date,slot_period,slot_order,status,source")
        lessons_by_sub: dict[str, list[dict]] = {}
        for l in all_lessons:
            lessons_by_sub.setdefault(l.get("subject_id"), []).append(l)
        for sub in db_subjects:
            name = canonical_subject(sub.get("name", ""))
            if not name:
                continue
            add(name)
            sub_lessons = lessons_by_sub.get(sub.get("id"), [])
            if sub_lessons:
                has_db_lessons.add(name)
            picked_lesson, picked_slot = picker(
                slots, sub.get("id"), sub_lessons,
                target_date=target_date, target_period=target_period, today=today,
            )
            if picked_lesson is not None:
                first_by_subject[name] = {
                    "record_key": picked_lesson.get("legacy_lesson_id") or "",
                    "lesson_number": str(picked_lesson.get("lesson_number") or ""),
                    "title": picked_lesson.get("title") or "",
                    "slot_id": picked_slot.get("id") if picked_slot else "",
                    "slot_date": picked_slot.get("slot_date") if picked_slot else None,
                    "slot_period": picked_slot.get("slot_period") if picked_slot else None,
                }
            else:
                first_by_subject[name] = None

    for name in DEFAULT_SUBJECT_ORDER:
        add(name)
    if use_default_sources or neis_path is not None:
        for rec in load_neis_cache(neis_path).get("records", []):
            add(rec.get("subject", ""))

    out = []
    for name in names:
        has_lessons = name in has_db_lessons
        fp = first_by_subject.get(name)
        if fp is not None:
            auto_msg = ""
        elif has_lessons:
            auto_msg = no_remaining_msg
        else:
            auto_msg = "차시가 없는 과목이에요. 이 교시 과목만 바꾸고 원래 차시는 다음 시간으로 밀려요."
        out.append({
            "name": name,
            "has_lessons": has_lessons,
            "has_remaining": fp is not None,
            "first_planned": fp,
            "auto_message": auto_msg,
        })
    return out


def _save_backup(payload: dict, folder: Path | None = None) -> Path:
    target_dir = folder if folder is not None else backup_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"before_timetable_{datetime.now(_KST):%Y%m%d_%H%M%S}_{uuid4().hex[:6]}.json"
    path = target_dir / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _safe_backup_path(backup_id: str, folder: Path | None = None) -> Path:
    target_dir = (folder if folder is not None else backup_dir()).resolve()
    raw = str(backup_id or "").strip()
    if not raw or "/" in raw or "\\" in raw or ".." in raw or not raw.endswith(".json"):
        raise ValueError("되돌릴 백업 이름이 올바르지 않아요.")
    path = (target_dir / raw).resolve()
    if not path.is_relative_to(target_dir) or not path.is_file():
        raise FileNotFoundError("되돌릴 백업 파일을 찾지 못했어요.")
    return path


def _change_key(entry: dict) -> tuple[str, int] | None:
    try:
        return (str(entry.get("date") or ""), int(entry.get("period")))
    except (TypeError, ValueError):
        return None


def _apply_selective_changes_undo(current: list[dict], touched: set[tuple[str, int]],
                                  before_by_key: dict[tuple[str, int], list[dict]]) -> list[dict]:
    """touched 에 속한 (date, period) 만 before 값으로 되돌리고 나머지 기록은 지금 것을 지킨다."""
    kept = []
    for item in current:
        k = _change_key(item)
        if k is not None and k in touched:
            continue
        kept.append(item)
    for k in sorted(touched):
        kept.extend(before_by_key.get(k, []))
    return sorted(kept, key=lambda c: (str(c.get("date") or ""), int(c.get("period") or 99), str(c.get("id") or "")))


def preview_change(body: dict, db, *, changes_path: Path | None = None,
                   neis_path: Path | None = None, plan_folder: Path | None = None,
                   use_default_sources: bool = True) -> dict:
    """바꾸기/맞바꾸기 미리보기(읽기만, 아무것도 쓰지 않음)."""
    mode = str(body.get("mode") or "replace").strip()
    slots = db._slots_joined()
    if mode == "swap":
        day_a = str(body.get("date_a") or "").strip()
        day_b = str(body.get("date_b") or "").strip()
        try:
            period_a = int(body.get("period_a"))
            period_b = int(body.get("period_b"))
        except (TypeError, ValueError):
            return {"status": "error", "message": "맞바꿀 두 교시 정보가 필요해요."}
        # 차시 없는 칸의 과목/제목이 안 넘어왔으면 현재 화면 시간표에서 채운다
        info_a = {"subject": str(body.get("subject_a") or ""), "title": str(body.get("title_a") or "")}
        info_b = {"subject": str(body.get("subject_b") or ""), "title": str(body.get("title_b") or "")}
        if not info_a["subject"] or not info_b["subject"]:
            try:
                s_day = min(date.fromisoformat(day_a), date.fromisoformat(day_b))
                e_day = max(date.fromisoformat(day_a), date.fromisoformat(day_b))
                filled, _ = fill_range(s_day, e_day, {}, plan_folder=plan_folder, neis_path=neis_path,
                                       changes_path=changes_path, use_default_sources=use_default_sources)
                for key, d_iso, p_no, info in (("a", day_a, period_a, info_a), ("b", day_b, period_b, info_b)):
                    if not info["subject"]:
                        hit = next((r for r in filled.get(d_iso, []) if r.get("period") == p_no), None)
                        if hit:
                            info["subject"] = hit.get("subject", "")
                            info["title"] = info["title"] or hit.get("title", "")
            except ValueError:
                pass
        plan = db.plan_period_swap(
            slots, day_a, period_a, day_b, period_b,
            subject_a=info_a["subject"], subject_b=info_b["subject"],
            title_a=info_a["title"], title_b=info_b["title"],
        )
        if plan.get("status") != "success":
            return plan
        return {
            "status": "success",
            "mode": "swap",
            "summary": plan["summary"],
            "message": plan["summary"],
            "plan_hash": plan_fingerprint(plan),
            "plan": plan,
        }

    plan = db.plan_subject_replace(slots, {**body, "complete_earlier": False})
    if plan.get("status") != "success":
        return plan
    return {
        "status": "success",
        "mode": "replace",
        "summary": plan["summary"],
        "message": plan["summary"],
        "notice": plan.get("notice") or "",
        "selected_lesson": plan.get("selected_lesson"),
        "plan_hash": plan_fingerprint(plan),
        "plan": plan,
    }


def apply_change(body: dict, db, *, changes_path: Path | None = None,
                 backup_folder: Path | None = None, neis_path: Path | None = None,
                 plan_folder: Path | None = None, use_default_sources: bool = True) -> dict:
    """백업 후 바꾸기/맞바꾸기를 적용한다. 쓰다가 실패하면 까닭과 되돌리는 길을 돌려준다."""
    expected_hash = str(body.get("plan_hash") or "").strip()
    if not expected_hash:
        return {"status": "error", "message": "그 사이 시간표가 바뀌었어요. 미리보기를 다시 눌러 주세요."}
    with _CHANGE_LOCK:
        prev = preview_change(body, db, changes_path=changes_path, neis_path=neis_path,
                              plan_folder=plan_folder, use_default_sources=use_default_sources)
        if prev.get("status") != "success":
            return prev
        if prev.get("plan_hash") != expected_hash:
            return {"status": "error", "message": "그 사이 시간표가 바뀌었어요. 미리보기를 다시 눌러 주세요."}
        plan = prev["plan"]
        if use_default_sources or changes_path is not None:
            try:
                changes_before = load_changes_strict(changes_path)
            except ChangesReadError as exc:
                return {"status": "error", "message": str(exc)}
        else:
            changes_before = []
        records = list(plan.get("change_records") or [])
        if plan.get("change_record"):
            records.append(plan["change_record"])
        clear_at = [(str(d), int(p)) for d, p in (plan.get("clear_change_at") or [])]
        touched_set: set[tuple[str, int]] = {(str(r["date"]), int(r["period"])) for r in records}
        touched_set.update(clear_at)
        has_clear_hit = any(_change_key(c) in set(clear_at) for c in changes_before)
        need_changes_write = bool(records or (clear_at and has_clear_hit))
        changes_after = _merge_changes(changes_before, clear_at, records) if need_changes_write else changes_before

        before_by_key: dict[str, list[dict]] = {}
        for d, p in sorted(touched_set):
            key_str = f"{d}#{p}"
            before_by_key[key_str] = [c for c in changes_before if _change_key(c) == (d, p)]

        # 백업 먼저
        backup_payload = {
            "kind": plan["kind"],
            "created_at": datetime.now(_KST).isoformat(timespec="seconds"),
            "summary": plan["summary"],
            "plan_hash": prev["plan_hash"],
            "slot_ops": plan.get("slot_ops", []),
            "new_slots": plan.get("new_slots", []),
            "added_slot_ids": [],
            "added_slots": [],
            "changes_before": changes_before,
            "changes_after": changes_after,
            "touched_change_keys": [[d, p] for d, p in sorted(touched_set)] if need_changes_write else [],
            "changes_before_by_key": before_by_key if need_changes_write else {},
            "wrote_changes": need_changes_write,
        }
        backup_path = _save_backup(backup_payload, backup_folder)
        added_ids: list[str] = []
        added_slots: list[dict] = []
        try:
            if plan.get("slot_ops") or plan.get("new_slots"):
                added_ids = db.apply_slot_plan(plan.get("slot_ops", []), plan.get("new_slots", []))
                if added_ids:
                    for sid, row in zip(added_ids, plan.get("new_slots", [])):
                        added_slots.append({"id": sid, "after": dict(row)})
                    backup_payload["added_slot_ids"] = added_ids
                    backup_payload["added_slots"] = added_slots
                    backup_path.write_text(json.dumps(backup_payload, ensure_ascii=False, indent=2), encoding="utf-8")
            if need_changes_write:
                write_changes_atomic(changes_after, changes_path)
        except Exception as exc:
            # changes.json 쓰기 단계에서 실패했으면 방금 바꾼 DB 슬롯도 되돌린다
            if plan.get("slot_ops") or added_ids:
                try:
                    db.undo_slot_plan(plan.get("slot_ops", []), added_ids, added_slots=added_slots)
                except Exception as back:
                    return {
                        "status": "error",
                        "backup_id": backup_path.name,
                        "message": f"저장 중 실패했고 자동 되돌리기도 실패했어요({exc} / {back}). 백업 {backup_path.name} 으로 되돌려 주세요.",
                    }
            return {
                "status": "error",
                "backup_id": backup_path.name,
                "message": f"시간표를 바꾸지 못했어요({exc}). 백업: {backup_path.name}",
            }

        return {
            "status": "success",
            "mode": plan["kind"],
            "backup_id": backup_path.name,
            "plan_hash": prev["plan_hash"],
            "summary": plan["summary"],
            "message": plan["summary"],
        }


def undo_change(backup_id: str, db, *, changes_path: Path | None = None,
                backup_folder: Path | None = None) -> dict:
    """백업 파일 하나로 진도표 슬롯과 건드린 changes.json 칸만 되돌린다."""
    with _CHANGE_LOCK:
        try:
            path = _safe_backup_path(backup_id, backup_folder)
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, FileNotFoundError, OSError) as exc:
            return {"status": "error", "message": str(exc) or "되돌릴 백업 파일을 찾지 못했어요."}
        if data.get("undone_at"):
            return {"status": "error", "backup_id": path.name, "message": "이미 되돌린 기록이에요."}

        slot_ops = data.get("slot_ops") or []
        added_ids = data.get("added_slot_ids") or []
        added_slots = data.get("added_slots") or []
        added_map = {str(a.get("id")): a.get("after") for a in added_slots if a.get("id") and a.get("after")}

        # 1) 아무것도 쓰기 전에 슬롯이 백업의 after 와 같은지 확인
        if slot_ops or added_ids:
            try:
                current_rows = db._get(db.SLOTS)
            except Exception as exc:
                return {"status": "error", "backup_id": path.name, "message": f"진도표를 확인하지 못했어요({exc})."}
            by_id = {str(r.get("id")): r for r in current_rows}
            for op in slot_ops:
                if not _slot_matches(by_id.get(str(op.get("slot_id"))), op.get("after") or {}):
                    return {
                        "status": "error",
                        "backup_id": path.name,
                        "message": "그 사이 진도표가 바뀌었어요. 되돌리지 않았어요.",
                    }
            for sid in added_ids:
                cur_row = by_id.get(str(sid))
                exp_after = added_map.get(str(sid))
                if cur_row is None or (exp_after and not _slot_matches(cur_row, exp_after)):
                    return {
                        "status": "error",
                        "backup_id": path.name,
                        "message": "그 사이 진도표가 바뀌었어요. 되돌리지 않았어요.",
                    }

        # 2) changes.json 도 쓰기 전에 엄격하게 읽어 둔다
        wrote_changes = bool(data.get("wrote_changes"))
        restored_changes: list[dict] | None = None
        if wrote_changes:
            try:
                current_changes = load_changes_strict(changes_path)
            except ChangesReadError as exc:
                return {"status": "error", "backup_id": path.name, "message": str(exc)}
            raw_touched = data.get("touched_change_keys")
            if isinstance(raw_touched, list) and raw_touched:
                touched = {(str(pair[0]), int(pair[1])) for pair in raw_touched}
                raw_before = data.get("changes_before_by_key") or {}
                before_by_key = {
                    (str(d), int(p)): list(raw_before.get(f"{d}#{p}", []))
                    for d, p in touched
                }
            else:
                # 옛 백업 호환: before/after 에서 달라진 (date, period) 만 추린다
                b_list = data.get("changes_before") or []
                a_list = data.get("changes_after") or []
                touched = set()
                b_map: dict[tuple[str, int], list[dict]] = {}
                a_map: dict[tuple[str, int], list[dict]] = {}
                for c in b_list:
                    k = _change_key(c)
                    if k is not None:
                        b_map.setdefault(k, []).append(c)
                for c in a_list:
                    k = _change_key(c)
                    if k is not None:
                        a_map.setdefault(k, []).append(c)
                for k in set(b_map) | set(a_map):
                    if b_map.get(k) != a_map.get(k):
                        touched.add(k)
                before_by_key = {k: b_map.get(k, []) for k in touched}
            restored_changes = _apply_selective_changes_undo(current_changes, touched, before_by_key)

        # 3) 슬롯 되돌리기 → changes.json 쓰기 (뒤에서 실패하면 슬롯을 after 로 복구)
        slots_undone = False
        try:
            if slot_ops or added_ids:
                db.undo_slot_plan(slot_ops, added_ids, added_slots=added_slots)
                slots_undone = True
            if wrote_changes and restored_changes is not None:
                write_changes_atomic(restored_changes, changes_path)
        except Exception as exc:
            if slots_undone:
                try:
                    for op in slot_ops:
                        db._patch(db.SLOTS, op["slot_id"], op["after"])
                    for sid in added_ids:
                        if sid in added_map:
                            db._patch(db.SLOTS, sid, added_map[sid])
                except Exception as back:
                    return {
                        "status": "error",
                        "backup_id": path.name,
                        "message": f"되돌리지 못했고 일부 복구도 실패했어요({exc} / {back}). 백업 파일({path.name})은 그대로 남아 있어요.",
                    }
            return {
                "status": "error",
                "backup_id": path.name,
                "message": f"되돌리지 못했어요({exc}). 백업 파일({path.name})은 그대로 남아 있어요.",
            }

        data["undone_at"] = datetime.now(_KST).isoformat(timespec="seconds")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "status": "success",
            "backup_id": path.name,
            "message": f"되돌렸어요: {data.get('summary') or ''}".strip(),
        }
