"""Small, read-only schedule payloads for the full-window workspace."""
from __future__ import annotations

from datetime import date, timedelta


MAX_DAYS = 42


def schedule_range(start_text: str, end_text: str, cfg: dict, legacy_loader) -> dict:
    """Return only lesson-slot fields for a short calendar range."""
    try:
        start = date.fromisoformat(start_text)
        end = date.fromisoformat(end_text)
    except (TypeError, ValueError) as exc:
        raise ValueError("날짜 형식이 잘못됐어요.") from exc
    days = (end - start).days + 1
    if days < 1 or days > MAX_DAYS:
        raise ValueError("시간표 조회 범위는 1~42일이어야 합니다.")

    if cfg.get("schedule_backend", "supabase") == "supabase":
        import supabase_schedule
        items_by_day = supabase_schedule.schedule_range(start, end)
    else:
        items_by_day = {}
        for offset in range(days):
            current = start + timedelta(days=offset)
            items_by_day[current.isoformat()] = legacy_loader(cfg, current)[0]

    import term_replan
    for offset in range(days):
        current = start + timedelta(days=offset)
        items_by_day[current.isoformat()] = term_replan.with_plan_cells(current, items_by_day.get(current.isoformat(), []))

    return {
        "status": "success", "start": start.isoformat(), "end": end.isoformat(),
        "periods": cfg.get("periods", []),
        "days": { (start + timedelta(days=n)).isoformat(): items_by_day.get((start + timedelta(days=n)).isoformat(), [])
                  for n in range(days) },
    }
