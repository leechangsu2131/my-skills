"""다시 켜기 직전에 읽어 둔 답을 잠깐 적었다가, 켜지자마자 세로줄·답 카드에 보여 준다 (ISSUE-234).

새 판으로 다시 켤 때마다 창 30개를 새로 읽는 1분 남짓 세로줄이 비었다. 창은 그대로이니 창 번호·계정·제목이 같으면
그때 답을 보여 준다. **보여 주기만 한다** — 저절로 보내는 기능은 Manager.replies(이번에 새로 읽은 것)만 본다.
답에는 하던 일이 적혀 있어 이 PC 데이터 폴더에만 두고, 읽으면 바로 지운다.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import atomic_file

FILE_NAME = "replies_before.json"
SAVED_MAX_SEC = 180   # 이보다 오래전에 적은 것은 다시 켜기가 아니라 껐다 켠 것 — 안 씀
SHOW_MAX_SEC = 300    # 켜고 이만큼 지나도 새로 못 읽은 창은 '못 읽음'으로 되돌린다


def save(path: Path, rows: dict[int, dict], now: float | None = None, seen: dict | None = None) -> None:
    """rows: {창 번호: {key, title, url, reply}}, seen: {대화 주소: 본 답의 끝 글}(ISSUE-250). 둘 다 없으면 앞의 것을 지운다."""
    if not rows and not seen:
        Path(path).unlink(missing_ok=True)
        return
    atomic_file.write_text(Path(path), json.dumps({"at": time.time() if now is None else now,
                                                   "rows": {str(h): r for h, r in rows.items()}, "seen": seen or {}},
                                                  ensure_ascii=False, default=str))


def take(path: Path, now: float | None = None) -> dict[int, dict]:
    """적어 둔 것을 읽고 지운다. 오래됐거나 깨졌으면 {}."""
    return take_all(path, now)[0]


def take_all(path: Path, now: float | None = None) -> tuple[dict[int, dict], dict[str, str]]:
    """(답, 본 답 표시)를 읽고 지운다. 오래됐거나 깨졌으면 ({}, {})."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    now = time.time() if now is None else now
    try:
        if not 0 <= now - float(data.get("at", 0)) <= SAVED_MAX_SEC:
            return {}, {}
        rows = {int(h): r for h, r in data["rows"].items() if isinstance(r, dict) and isinstance(r.get("reply"), dict)}
        return rows, {str(u): str(m) for u, m in (data.get("seen") or {}).items()}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {}, {}
