"""Chrome 프로필 매니저 설정을 PC 사이에 공유할 경로를 고른다."""
from __future__ import annotations

import os
import re
import shutil
import socket
import json
from pathlib import Path

SKILL = "util-chrome-profiles"


def _env_map(env: dict[str, str] | None) -> dict[str, str]:
    """Windows 의 dict(os.environ) 은 키가 대문자(ONEDRIVE 등)로 바뀌므로 대소문자 없이 찾게 맞춘다."""
    raw = os.environ if env is None else env
    out = dict(raw)
    for k, v in raw.items():
        out.setdefault(k.upper(), v)
    return out


def _env_get(env: dict[str, str], name: str, default: str | None = None) -> str | None:
    return env.get(name) if name in env else env.get(name.upper(), default)


def _expand(value: str, env: dict[str, str]) -> str:
    value = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%",
                   lambda m: _env_get(env, m.group(1), m.group(0)) or m.group(0), value)
    return os.path.expanduser(value)


def shared_data_dir(local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """OneDrive 공유 데이터 폴더를 고른다. 사용자 지정 또는 로컬 대체 경로를 존중한다."""
    env = _env_map(env)
    configured = _env_get(env, "MY_SKILLS_DATA_DIR")
    if configured:
        return Path(_expand(configured, env)) / SKILL
    onedrive = next((_env_get(env, name) for name in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer")
                     if _env_get(env, name)), None)
    if not onedrive:
        return local_data_dir
    return Path(_expand(onedrive, env)) / "95. 개인" / "my-skills-data" / SKILL


def shared_file_path(filename: str, local_data_dir: Path, env: dict[str, str] | None = None,
                     *, merge_legacy_if_shared_exists: bool = True) -> Path:
    """공유 파일 경로를 돌려주고, 이 PC의 기존 파일은 한 번 병합한다.

    로컬 원본은 수정·삭제하지 않는다. 같은 항목의 값이 다르면 공유본을 유지하고
    다른 PC만 가진 항목은 공유본에 더한다. PC별 완료 표시는 OneDrive가 아닌
    로컬 데이터 폴더에 둔다. merge_legacy_if_shared_exists=False 이면 공유 파일이
    이미 있을 때 오래된 로컬 파일을 섞지 않고 공유본을 기준으로 쓴다.
    """
    shared_dir = shared_data_dir(local_data_dir, env)
    target = shared_dir / filename
    legacy = local_data_dir / filename
    if target.resolve() == legacy.resolve():
        return target
    identity = "-".join((os.environ.get("COMPUTERNAME", socket.gethostname()), os.environ.get("USERNAME", "user")))
    identity = re.sub(r"[^A-Za-z0-9._-]+", "_", identity).strip("._-") or "device"
    marker = local_data_dir / f".{filename}.shared-v1-{identity}"
    if not target.exists() and legacy.is_file():
        shared_dir.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".migrating")
        shutil.copy2(legacy, temporary)
        os.replace(temporary, target)
        marker.write_text("copied\n", encoding="utf-8")
    elif target.is_file() and legacy.is_file() and not marker.exists() and not merge_legacy_if_shared_exists:
        marker.write_text("shared-authoritative\n", encoding="utf-8")
    elif target.is_file() and legacy.is_file() and not marker.exists():
        try:
            local_data = json.loads(legacy.read_text(encoding="utf-8"))
            shared_data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return target  # 손상된 파일은 덮어쓰지 않는다. 다음 실행에서 다시 시도한다.
        if not isinstance(local_data, dict) or not isinstance(shared_data, dict):
            return target
        merged = _merge_config(local_data, shared_data)
        if merged != shared_data:
            temporary = target.with_suffix(".migrating")
            temporary.write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, target)
        marker.write_text("merged\n", encoding="utf-8")
    return target


def _merge_values(local, shared):
    """공유 값 우선, 로컬에만 있는 dict/list 항목은 보존한다."""
    if isinstance(local, dict) and isinstance(shared, dict):
        merged = dict(shared)
        for key, value in local.items():
            merged[key] = _merge_values(value, shared[key]) if key in shared else value
        return merged
    if isinstance(local, list) and isinstance(shared, list):
        return shared + [value for value in local if value not in shared]
    return shared


def _merge_config(local: dict, shared: dict) -> dict:
    merged = _merge_values(local, shared)
    local_groups, shared_groups = local.get("groups"), shared.get("groups")
    if isinstance(local_groups, list) and isinstance(shared_groups, list):
        groups = [dict(group) if isinstance(group, dict) else group for group in shared_groups]
        by_name = {group.get("name"): group for group in groups if isinstance(group, dict)}
        for group in local_groups:
            if not isinstance(group, dict) or group.get("name") not in by_name:
                groups.append(dict(group) if isinstance(group, dict) else group)
                if isinstance(group, dict):
                    by_name[group.get("name")] = groups[-1]
                continue
            existing = by_name[group.get("name")]
            local_profiles = group.get("profiles", [])
            shared_profiles = existing.get("profiles", [])
            if isinstance(local_profiles, list) and isinstance(shared_profiles, list):
                existing["profiles"] = shared_profiles + [key for key in local_profiles if key not in shared_profiles]
        merged["groups"] = groups
    return merged


def config_path(local_data_dir: Path, env: dict[str, str] | None = None) -> Path:
    """그룹·계정 설정은 공유본을 기준으로 한다. 공유본이 이미 있으면 로컬 설정을 섞지 않는다."""
    return shared_file_path("config.json", local_data_dir, env, merge_legacy_if_shared_exists=False)
