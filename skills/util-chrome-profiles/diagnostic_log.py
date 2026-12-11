"""Small, bounded, content-free diagnostics for the Chrome profile manager."""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path


_SAFE_FIELDS = {
    "component": str, "phase": str, "reason": str, "result": str,
    "error_type": str, "browser": str, "page_kind": str,
    "reply_state": str, "previous_state": str,
    "reply_enabled": bool, "peek_enabled": bool, "pause_enabled": bool,
    "foreground": bool, "streaming": bool,
    "target_count": int, "tab_count": int, "claude_tab_count": int,
    "message_count": int, "text_chars": int, "elapsed_ms": int, "retry": int,
    "left_count": int, "dialog_count": int,
}
_SLUG = re.compile(r"^[A-Za-z0-9_.-]{1,48}$")
_MAX_EVENT_BYTES = 512 * 1024
_BACKUP_COUNT = 3
_LOCK = threading.Lock()


def log_path() -> Path:
    """Return the local data-folder path without putting diagnostics in the repo."""
    import sys

    shared = next(
        p / "_shared" for p in Path(__file__).resolve().parents
        if (p / "_shared" / "skill_env.py").is_file()
    )
    if str(shared) not in sys.path:
        sys.path.insert(0, str(shared))
    from skill_env import data_dir

    return data_dir("util-chrome-profiles", "diagnostics") / "events.jsonl"


def _validated_fields(fields: dict) -> dict:
    clean = {}
    for key, value in fields.items():
        expected = _SAFE_FIELDS.get(key)
        if expected is None or type(value) is not expected:
            continue
        if expected is str:
            if not _SLUG.fullmatch(value):
                continue
        elif expected is int:
            if not 0 <= value <= 2_147_483_647:
                continue
        clean[key] = value
    return clean


def _backup_path(path: Path, number: int) -> Path:
    return path.with_name(f"{path.stem}.{number}{path.suffix}")


def _rotate(path: Path, max_bytes: int, backups: int) -> None:
    if backups < 1 or not path.exists() or path.stat().st_size < max_bytes:
        return
    oldest = _backup_path(path, backups)
    oldest.unlink(missing_ok=True)
    for number in range(backups - 1, 0, -1):
        previous = _backup_path(path, number)
        if previous.exists():
            os.replace(previous, _backup_path(path, number + 1))
    os.replace(path, _backup_path(path, 1))


def record_event(event: str, *, path: Path | None = None,
                 max_bytes: int = _MAX_EVENT_BYTES, backups: int = _BACKUP_COUNT,
                 **fields) -> bool:
    """Append one structured event; content, URLs, titles and unknown fields are dropped.

    String fields are short code-like values (for example ``foreground_window``),
    never free-form text. The log rotates so routine polling cannot grow it without bound.
    """
    if not isinstance(event, str) or not _SLUG.fullmatch(event):
        return False
    try:
        path = Path(path) if path is not None else log_path()
        item = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "event": event}
        item.update(_validated_fields(fields))
        line = json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            _rotate(path, max_bytes, backups)
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line)
        return True
    except Exception:
        # Diagnostics are optional and must never interrupt the monitored workflow.
        return False
