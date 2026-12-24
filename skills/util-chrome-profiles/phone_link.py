"""VS Code 에서 여는 Claude Code 대화를 저절로 폰(Claude 앱 Code 탭)에 잇는 설정 (ISSUE-218).

`~/.claude/settings.json` 의 `remoteControlAtStartup` 이고 PC 마다 따로다. 저절로 켜지 않는다 —
안 정해진 PC 에서 세로줄 단추를 보여 주고, 선생님이 누를 때만 그 한 줄을 더한다.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import atomic_file

KEY = "remoteControlAtStartup"


def settings_path() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
    if not isinstance(data, dict):
        raise ValueError("설정 파일 꼴이 다름")
    return data


def undecided(path: Path | None = None) -> bool:
    """Claude Code 를 쓰는 PC 인데 켠다·끈다를 정한 적이 없으면 True. 일부러 끈 것(false)은 다시 묻지 않는다."""
    path = path or settings_path()
    try:
        return path.parent.is_dir() and KEY not in _load(path)
    except (OSError, ValueError):
        return False


def is_on(path: Path | None = None) -> bool:
    try:
        return _load(path or settings_path()).get(KEY) is True
    except (OSError, ValueError):
        return False


def turn_on(path: Path | None = None) -> None:
    """다른 설정은 그대로 두고 켠다. 읽을 수 없는 파일은 덮어쓰지 않고 오류를 낸다."""
    path = path or settings_path()
    data = _load(path)
    data[KEY] = True
    atomic_file.write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
