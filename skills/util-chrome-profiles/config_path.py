"""Chrome 프로필 매니저 설정을 PC 사이에 공유할 경로를 고른다."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

SKILL = "util-chrome-profiles"


def _expand(value: str, env: dict[str, str]) -> str:
    value = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", lambda m: env.get(m.group(1), m.group(0)), value)
    return os.path.expanduser(value)


def config_path(local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """OneDrive 공유 폴더를 기본으로 쓰고, 기존 로컬 설정은 최초 1회 옮긴다.

    MY_SKILLS_DATA_DIR 또는 중앙 설정의 UTIL_CHROME_PROFILES__MY_SKILLS_DATA_DIR가
    지정되면 그 값을 우선한다. OneDrive를 찾지 못하면 기존 로컬 경로를 유지한다.
    """
    env = dict(os.environ if env is None else env)
    configured = env.get("MY_SKILLS_DATA_DIR")
    if configured:
        shared_dir = Path(_expand(configured, env)) / SKILL
    else:
        onedrive = next((env.get(name) for name in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer")
                         if env.get(name)), None)
        if not onedrive:
            return local_data_dir / "config.json"
        shared_dir = Path(_expand(onedrive, env)) / "95. 개인" / "my-skills-data" / SKILL

    target = shared_dir / "config.json"
    legacy = local_data_dir / "config.json"
    if not target.exists() and legacy.is_file():
        shared_dir.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".migrating")
        shutil.copy2(legacy, temporary)
        os.replace(temporary, target)
    return target
