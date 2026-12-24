"""이 스킬이 쓰는 자료 폴더 찾기 — 한 번 찾은 자리는 기억한다 (ISSUE-201).

공용 `skill_env.data_dir` 은 부를 때마다 중앙 .env 를 통째로 다시 해석해 14ms 가 걸린다. 매니저는 화면 스레드에서
창마다·매초·기록 한 줄마다 부르므로, 창 20개를 작업표시줄에 묶을 때 0.3초씩 멈췄다. 자료 폴더 자리는 켜져 있는 동안
바뀌지 않는다(.env 에서 옮기면 매니저를 다시 켜야 따라간다 — 설정 파일 자리 CONFIG 도 켤 때 정해져 원래 그랬다).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_SHARED = str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file()))
if _SHARED not in sys.path:   # 부를 때마다 넣으면 sys.path 가 끝없이 길어진다
    sys.path.insert(0, _SHARED)
import skill_env  # noqa: E402

_roots: dict[tuple, Path] = {}


def data_dir(skill: str, *sub: str, create: bool = True) -> Path:
    """skill_env.data_dir 과 같은 자리. 폴더 만들기는 매번 확인한다(켜 둔 사이 지워져도 다시 생기게)."""
    key = (skill, os.environ.get("MY_SKILLS_DATA_DIR"), os.environ.get("MY_SKILLS_ENV"))   # 시험은 이 값을 바꾼다
    root = _roots.get(key)
    if root is None:
        root = _roots[key] = skill_env.data_dir(skill, create=False)
    path = root.joinpath(*sub)
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path
