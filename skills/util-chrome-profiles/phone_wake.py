"""PC 가 폰(네트워크 신호)으로 깨어났는지 윈도우 System 기록에서 읽는다 (ISSUE-253).

느린 일(wevtutil·PowerShell)이라 뒤 스레드에서만 부른다. 못 읽으면 '폰으로 깨운 것 아님'으로 본다.
"""
from __future__ import annotations

import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

FRESH = 180.0   # 깨어난 시각이 이 안인 기록만 이번 것
TRIES = 6       # 기록이 늦게 써질 수 있어 다시 읽는 횟수
GAP = 5.0
QUIET_AFTER = 30.0   # '모름'으로 깼으면 이 동안 손을 안 대야 폰으로 봄
KINDS = {"0": "모름", "1": "전원 단추", "5": "장치", "8": "예약 타이머"}   # WakeSourceType
QUERY = "*[System[Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1]]"


def _run(args: list[str]) -> str:
    done = subprocess.run(args, capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    if done.returncode != 0:
        return ""
    try:
        return done.stdout.decode("utf-8")
    except UnicodeDecodeError:   # wevtutil 의 한글은 PC 의 옛 글자표(ISSUE-253)
        return done.stdout.decode("mbcs", errors="replace")


def parse_wake(xml: str) -> tuple[float, str] | None:
    """기록 XML → (깨어난 시각, 깨운 것의 글). 글은 WakeSourceType·WakeSourceText 를 이은 것."""
    data = dict(re.findall(r"<Data Name=['\"](\w+)['\"]>([^<]*)</Data>", xml or ""))
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", data.get("WakeTime", ""))
    if not m:
        return None
    when = datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc).timestamp()   # 기록은 UTC
    return when, f"{data.get('WakeSourceType', '')} {data.get('WakeSourceText', '')}"


def read_wake() -> tuple[float, str] | None:
    try:
        return parse_wake(_run(["wevtutil", "qe", "System", f"/q:{QUERY}", "/c:1", "/rd:true", "/f:xml"]))
    except (OSError, subprocess.SubprocessError):
        return None


def read_adapters() -> list[str]:
    """진짜 네트워크 장치 이름들 — 기록의 글은 PC 언어를 타지만 장치 이름은 같다."""
    try:
        out = _run(["powershell", "-NoProfile", "-Command", "(Get-NetAdapter -Physical).InterfaceDescription"])
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def woken_by_network(idle=lambda: float("inf"), read=read_wake, adapters=read_adapters, now=time.time,
                     sleep=time.sleep) -> tuple[bool, str]:
    """(폰이 깨운 것으로 보나, log 에 남길 까닭). idle = 키보드·마우스를 안 댄 초."""
    woke_at = now()
    for turn in range(TRIES):
        event = read()
        if event and abs(woke_at - event[0]) <= FRESH:
            break
        if turn < TRIES - 1:
            sleep(GAP)
    else:
        return False, "기록 못 읽음"
    when, (kind, _, text) = event[0], event[1].partition(" ")
    why = f"{kind} ({KINDS.get(kind, '그 밖')})"
    if kind == "5":   # 장치 — 네트워크 장치일 때만
        by_phone = any(name.lower() in text.lower() for name in adapters())
        return by_phone, f"{why} · {'네트워크' if by_phone else '네트워크 아닌'} 장치"
    if kind != "0":
        return False, why
    # 보드에 따라 매직 패킷이 '모름'으로 남는다 — 깨어난 뒤 손댄 적이 없어야 폰으로 봄
    wait = when + QUIET_AFTER - now()
    if wait > 0:
        sleep(wait)
    touched = now() - idle() > when + 1
    return not touched, f"{why} · 손댐 {'있음' if touched else '없음'}"


def last_claude_use(home: Path | None = None) -> float:
    """Claude Code 대화 파일 가운데 가장 새 수정 시각(내용은 읽지 않음). 없으면 0."""
    newest = 0.0
    for path in ((home or Path.home()) / ".claude" / "projects").glob("*/*.jsonl"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            pass
    return newest
