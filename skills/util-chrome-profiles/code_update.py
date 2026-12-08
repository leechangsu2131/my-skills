"""매니저가 켜진 뒤 코드가 바뀌었는지 본다 — '새 판 있음, 다시 켜 주세요' 안내 (ISSUE-075).

켜 둔 매니저는 저장소를 받아(git pull) 코드가 바뀌어도 예전 판 그대로 돈다. 12-04 이전에 켠 매니저가
12-08 08:42 까지 나흘을 돌며 '한 PC 만 저장'(ISSUE-066)을 모른 채 공유 설정을 저장해 OneDrive 충돌 사본이
밤새 쌓였다. 그래서 켤 때의 코드 시각을 기억해 두고, 그보다 새로 바뀐 코드 파일이 생기면 알린다.
저절로 다시 켜지는 않는다(하던 일·메모리에 든 변경이 끊길 수 있어서).
"""
from __future__ import annotations

from pathlib import Path

FOLDER = Path(__file__).resolve().parent


def code_files(folder: Path = FOLDER) -> list[Path]:
    """매니저가 쓰는 코드(.py). 시험 파일은 뺀다."""
    return sorted(p for p in Path(folder).glob("*.py")
                  if not p.name.startswith("test_") and p.name != "conftest.py")


def code_stamps(folder: Path = FOLDER) -> dict[str, float]:
    out = {}
    for path in code_files(folder):
        try:
            out[path.name] = path.stat().st_mtime
        except OSError:
            pass
    return out


def changed_since(start: dict[str, float], folder: Path = FOLDER) -> list[str]:
    """켤 때(start)보다 새로 바뀌었거나 새로 생긴 코드 파일 이름."""
    now = code_stamps(folder)
    return sorted(name for name, mtime in now.items() if mtime > start.get(name, 0.0) + 1)
