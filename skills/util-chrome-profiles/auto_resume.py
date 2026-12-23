"""풀리면 저절로 이어서 할지 · 어느 창을 닫을지 판단하는 순수 코드 (ISSUE-187).

Qt·win32·파일을 부르지 않는다. 시각은 모두 인자 `now`(초 단위 float) 로 받는다.
"""
from __future__ import annotations

import math
from typing import Any

COOLDOWN_SECONDS = 30 * 60
CLOSE_AFTER_SECONDS = 10 * 60


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    if not math.isfinite(f):
        return None
    return f


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _has_spent(spent: Any) -> bool:
    if isinstance(spent, bool):
        return spent
    if isinstance(spent, (int, float)):
        return math.isfinite(float(spent)) and float(spent) > 0
    return bool(spent)


def should_run(
    on: bool,
    writer: bool,
    idle: float,
    spent: int | bool,
    busy: bool,
    need_idle: float,
) -> tuple[bool, str]:
    """저절로 이어서를 지금 돌려도 되는지와 안 되는 까닭을 돌려준다."""
    if not on:
        return (False, "꺼져 있음")
    if not writer:
        return (False, "저장 담당 아님")
    idle_val = _as_float(idle)
    need_val = _as_float(need_idle)
    if idle_val is None or need_val is None or idle_val < need_val:
        return (False, "손 쓰는 중")
    if not _has_spent(spent):
        return (False, "풀린 계정 없음")
    if busy:
        return (False, "이어서·보내기·맡기기 도는 중")
    return (True, "")


class Cooldown:
    """같은 계정은 30분 안에 다시 저절로 이어서 하지 않게 막는 기록."""

    def __init__(self, seconds: float = COOLDOWN_SECONDS) -> None:
        sec = _as_float(seconds)
        self.seconds = COOLDOWN_SECONDS if sec is None or sec < 0 else sec
        self._last: dict[str, float] = {}

    def ok(self, sid: str, now: float) -> bool:
        """지금 sid 를 다시 이어서 해도 되면 True. 빈 sid 이거나 30분 안이면 False."""
        clean_sid = str(sid or "").strip()
        now_f = _as_float(now)
        if not clean_sid or now_f is None:
            return False
        last = self._last.get(clean_sid)
        if last is None:
            return True
        if now_f - last >= self.seconds:
            self._last.pop(clean_sid, None)
            return True
        return False

    def note(self, sid: str, now: float) -> None:
        """sid 를 방금 시도한 시각을 적는다."""
        clean_sid = str(sid or "").strip()
        now_f = _as_float(now)
        if not clean_sid or now_f is None:
            return
        self._last[clean_sid] = now_f

    def dump(self) -> dict[str, float]:
        """저장용 사전을 돌려준다."""
        return dict(self._last)

    def load(self, data: Any, now: float) -> None:
        """저장해 둔 기록을 불러온다. 이미 30분이 지난 항목은 버린다."""
        self._last.clear()
        if not isinstance(data, dict):
            return
        now_f = _as_float(now)
        if now_f is None:
            return
        for raw_sid, raw_ts in data.items():
            sid = str(raw_sid or "").strip()
            ts = _as_float(raw_ts)
            if not sid or ts is None:
                continue
            if now_f - ts < self.seconds:
                self._last[sid] = ts


def handed_off(
    task_key: str,
    sid: str,
    spent_at: float | None,
    claims: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> str:
    """소진된 뒤에 다른 계정이 같은 task_key 를 잡았으면 그 sid, 아니면 "" (ISSUE-161).

    task_key 는 저장소까지 든 값(예: 'my-skills:T69')으로 그대로 견준다.
    빈 값이거나 때를 모르면 건너뛰지 않도록 "" 를 돌려준다.
    """
    clean_key = str(task_key or "").strip()
    clean_sid = str(sid or "").strip()
    spent_ts = _as_float(spent_at)
    if not clean_key or not clean_sid or spent_ts is None or not claims:
        return ""
    latest_sid = ""
    latest_at = spent_ts
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        claim_sid = str(claim.get("sid") or "").strip()
        claim_key = str(claim.get("task_key") or "").strip()
        claim_ts = _as_float(claim.get("at"))
        if not claim_sid or claim_sid == clean_sid or claim_key != clean_key:
            continue
        if claim_ts is None or claim_ts <= spent_ts:
            continue
        if claim_ts > latest_at:
            latest_at = claim_ts
            latest_sid = claim_sid
    return latest_sid


def slots_needed(limit: int, open_count: int, waiting: int) -> int:
    """지금 열려 있는 모든 창을 세어, waiting 개를 열 때 모자란 자리 수를 돌려준다.

    limit <= 0 은 제한 없음 → 0.
    """
    lim = _as_int(limit)
    opened = _as_int(open_count)
    wait = _as_int(waiting)
    if lim is None or opened is None or wait is None:
        return 0
    if lim <= 0 or wait <= 0:
        return 0
    return max(0, max(0, opened) + wait - lim)


def windows_to_close(
    windows: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    need: int,
    now: float,
    after: float = CLOSE_AFTER_SECONDS,
) -> list[Any]:
    """자리를 비우기 위해 닫아도 되는 일 그룹 끝난 창을 오래된 순으로 need 개까지 돌려준다."""
    need_n = _as_int(need)
    now_f = _as_float(now)
    if need_n is None or need_n <= 0 or now_f is None or not windows:
        return []
    candidates: list[tuple[float, int, Any]] = []
    seen_hwnds: set[Any] = set()
    for idx, w in enumerate(windows):
        if not isinstance(w, dict):
            continue
        hwnd = w.get("hwnd")
        if hwnd is None or isinstance(hwnd, bool) or not hwnd:
            continue
        if hwnd in seen_hwnds:
            continue
        if not w.get("work_group"):
            continue
        if w.get("finish_state") != "finished":
            continue
        finished_at = _as_float(w.get("finished_at"))
        if finished_at is None or now_f - finished_at <= after:
            continue
        if w.get("foreground"):
            continue
        draft = w.get("draft")
        if not isinstance(draft, str) or draft != "":
            continue
        if w.get("queued") or w.get("pending_reply") or w.get("streaming"):
            continue
        seen_hwnds.add(hwnd)
        candidates.append((finished_at, idx, hwnd))
    candidates.sort(key=lambda item: (item[0], item[1]))
    return [hwnd for _, _, hwnd in candidates[:need_n]]
