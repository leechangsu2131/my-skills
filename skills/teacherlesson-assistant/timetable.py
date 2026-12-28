"""하루·주간·월별 화면이 함께 쓰는 시간표 채우기 모듈.

진도표(Supabase)에는 예정 차시의 날짜·교시만 있어서, 차시가 없는 교시(체육·자율·동아리·진로·전담)나
이미 지난 날의 수업이 비어 보인다. 이 모듈은 **빈 교시만** 아래 차례로 채운다:

    진도표 → 바꾼 기록(changes.json) → 학년말 등 계획 파일(with_plan_cells) → 나이스(neis_week.json)

진도표에 수업이 있는 교시는 절대 가리지 않는다.
요청 한 번에 각 파일을 한 번만 읽고, 크롬에는 절대 붙지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import term_replan

SUBJECT_ALIASES = {
    "자율·자치활동": "자율",
    "자율자치활동": "자율",
    "동아리활동": "동아리",
    "진로활동": "진로",
}

_KST = timezone(timedelta(hours=9))
_REFRESH_LOCK = threading.Lock()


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


def load_changes(path: Path | None = None) -> list[dict]:
    """차시 없는 과목으로 바꾼 기록(changes.json)을 읽는다."""
    target = path if path is not None else changes_file()
    if not target or not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            items = data.get("changes", [])
        elif isinstance(data, list):
            items = data
        else:
            return []
        return [item for item in items if isinstance(item, dict)]
    except (OSError, ValueError, TypeError) as exc:
        print(f"[timetable] 바꾼 시간표 기록을 못 읽었어요: {type(exc).__name__}: {exc}", file=sys.stderr)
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

        # 2순위: 바꾼 기록(차시 없는 과목으로 바꾼 것)
        for period, cell in changes_by_day.get(iso, {}).items():
            if period not in taken:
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
