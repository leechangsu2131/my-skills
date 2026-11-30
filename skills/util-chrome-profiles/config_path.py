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


def shared_data_dir(local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """OneDrive 공유 데이터 폴더를 고른다. 사용자 지정 또는 로컬 대체 경로를 존중한다."""
    env = dict(os.environ if env is None else env)
    configured = env.get("MY_SKILLS_DATA_DIR")
    if configured:
        return Path(_expand(configured, env)) / SKILL
    onedrive = next((env.get(name) for name in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer")
                     if env.get(name)), None)
    if not onedrive:
        return local_data_dir
    return Path(_expand(onedrive, env)) / "95. 개인" / "my-skills-data" / SKILL


def shared_file_path(filename: str, local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """공유 폴더의 파일 경로를 돌려주고, 로컬 기존 파일은 첫 실행에 한 번 복사한다."""
    shared_dir = shared_data_dir(local_data_dir, env)
    target = shared_dir / filename
    legacy = local_data_dir / filename
    if not target.exists() and legacy.is_file():
        shared_dir.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".migrating")
        shutil.copy2(legacy, temporary)
        os.replace(temporary, target)
    return target


def config_path(local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """설정 파일도 공유 경로를 쓰고, 기존 로컬 설정은 최초 1회 옮긴다."""
    return shared_file_path("config.json", local_data_dir, env)
