"""Windows PC 전원(절전) 설정 읽기·바꾸기 (ISSUE-133 1단계).

화면(PySide6) 없이 `powercfg` 출력 해석과 명령 실행만 담는다.
- `powercfg /q` 출력은 Windows 언어마다 글이 다르므로(한국어 `현재 AC 전원 설정 색인`,
  영어 `Current AC Power Setting Index` 등), 글 대신 줄 끝 `0x` 16진수와
  들여쓰기·AC/DC 표지로 설정 인덱스 두 줄을 읽는다.
- 출력 인코딩은 PC 환경(콘솔 코드페이지)에 따라 UTF-8 또는 cp949 일 수 있다.
"""
from __future__ import annotations

import re
import subprocess

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

POWER_SETTINGS = (
    ("standby", "SUB_SLEEP", "STANDBYIDLE", "절전"),
    ("video", "SUB_VIDEO", "VIDEOIDLE", "화면 끄기"),
    ("hibernate", "SUB_SLEEP", "HIBERNATEIDLE", "최대 절전"),
)

REQUEST_SECTIONS = ("DISPLAY", "SYSTEM", "EXECUTION")
_ALL_REQUEST_SECTIONS = (
    "DISPLAY",
    "SYSTEM",
    "AWAYMODE",
    "EXECUTION",
    "PERFBOOST",
    "ACTIVELOCKSCREEN",
)
ADMIN_REQUIRED_MSG = "관리자 권한이 있어야 보임(2단계에서 해결)"

_HEX_LINE_RE = re.compile(r"^([ \t]*)([^:\r\n]+?):\s*0x([0-9a-fA-F]+)\s*$")
_AC_RE = re.compile(r"\bAC\b")
_DC_RE = re.compile(r"\bDC\b")
_PERMISSION_HINTS = (
    "관리자 권한",
    "administrator privileges",
    "elevated command prompt",
    "액세스가 거부",
    "access is denied",
)

_LAST_ERROR = ""


def _decode_output(data: bytes | str) -> str:
    if isinstance(data, str):
        return data
    if not data:
        return ""
    for enc in ("utf-8", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _seconds_to_minutes(seconds: int) -> int:
    if seconds <= 0:
        return 0
    return max(1, round(seconds / 60))


def format_minutes(minutes: int | None) -> str:
    """분 값을 사람이 읽을 글로 바꾼다 (0 → '안 함', None → '읽지 못함')."""
    if minutes is None:
        return "읽지 못함"
    if minutes == 0:
        return "안 함"
    return f"{minutes}분"


def parse_powercfg_q(text: str) -> dict[str, int | None]:
    """`powercfg /q` 출력에서 AC/DC 설정 시간(분)을 뽑는다. 실패하면 None."""
    if not text or not isinstance(text, str):
        return {"ac": None, "dc": None}

    matches: list[tuple[int, str, int]] = []
    for line in text.splitlines():
        m = _HEX_LINE_RE.match(line)
        if m:
            indent = len(m.group(1).expandtabs(4))
            label = m.group(2).strip()
            matches.append((indent, label, int(m.group(3), 16)))

    if len(matches) < 2:
        return {"ac": None, "dc": None}

    ac_vals = [val for _ind, label, val in matches if _AC_RE.search(label)]
    dc_vals = [val for _ind, label, val in matches if _DC_RE.search(label)]
    if ac_vals and dc_vals:
        return {
            "ac": _seconds_to_minutes(ac_vals[-1]),
            "dc": _seconds_to_minutes(dc_vals[-1]),
        }

    # AC/DC 영문 표지가 없는 언어일 때는 GUID 블록 안의 가장 얕은 들여쓰기(최소/최대 줄 제외) 마지막 두 줄을 사용
    if re.search(r"\bGUID\b", text, re.IGNORECASE):
        min_indent = min(ind for ind, _label, _val in matches)
        shallow = [val for ind, _label, val in matches if ind == min_indent]
        if len(shallow) >= 2:
            return {
                "ac": _seconds_to_minutes(shallow[-2]),
                "dc": _seconds_to_minutes(shallow[-1]),
            }

    return {"ac": None, "dc": None}


def read_power() -> dict[str, dict[str, int | None]]:
    """현재 전원 구성표의 절전·화면 끄기·최대 절전 시간(AC/DC 분)을 읽는다."""
    result: dict[str, dict[str, int | None]] = {}
    for key, subgroup, setting, _label in POWER_SETTINGS:
        parsed = {"ac": None, "dc": None}
        try:
            proc = subprocess.run(
                ["powercfg", "/q", "SCHEME_CURRENT", subgroup, setting],
                capture_output=True,
                timeout=10,
                creationflags=_CREATE_NO_WINDOW,
            )
            if proc.returncode == 0:
                parsed = parse_powercfg_q(_decode_output(proc.stdout))
        except (OSError, subprocess.SubprocessError):
            pass
        result[key] = parsed
    return result


def parse_powercfg_requests(text: str, returncode: int = 0) -> tuple[list[str] | None, str]:
    """`powercfg /requests` 출력을 해석한다.

    권한 부족이나 빈/오류 출력이면 (None, 안내글), 정상 출력이면 ([칸별 줄...], 요약글).
    """
    stripped = (text or "").strip()
    if returncode != 0 or not stripped:
        return None, ADMIN_REQUIRED_MSG
    low = stripped.lower()
    if any(hint in low for hint in _PERMISSION_HINTS):
        return None, ADMIN_REQUIRED_MSG

    items: list[str] = []
    current_section: str | None = None
    saw_header = False
    for raw_line in stripped.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        hdr = re.fullmatch(r"\[?([A-Z]+)\]?:?", line)
        if hdr and hdr.group(1) in _ALL_REQUEST_SECTIONS:
            saw_header = True
            current_section = hdr.group(1)
            continue
        if current_section in REQUEST_SECTIONS:
            if line.rstrip(".").lower() in ("none", "없음"):
                continue
            items.append(f"[{current_section}] {line}")

    if not saw_header:
        return None, ADMIN_REQUIRED_MSG
    if not items:
        return [], "잠을 막는 요청이 없습니다."
    return items, f"{len(items)}개 항목이 잠을 막고 있습니다."


def read_requests() -> tuple[list[str] | None, str]:
    """지금 잠을 막는 Windows 요청 목록을 읽는다."""
    try:
        proc = subprocess.run(
            ["powercfg", "/requests"],
            capture_output=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None, ADMIN_REQUIRED_MSG

    if proc.returncode != 0:
        err = _decode_output(proc.stderr or proc.stdout)
        return parse_powercfg_requests(err, returncode=proc.returncode)
    return parse_powercfg_requests(_decode_output(proc.stdout), returncode=0)


def standby_command(minutes: int, ac: bool = True) -> list[str]:
    """절전(대기) 시간 변경용 `powercfg /change` 명령 목록을 만든다."""
    mins = int(minutes)
    if mins < 0:
        raise ValueError("절전 시간(분)은 0 이상이어야 합니다.")
    target = "standby-timeout-ac" if ac else "standby-timeout-dc"
    return ["powercfg", "/change", target, str(mins)]


def last_error() -> str:
    """마지막 `set_standby` 실패 이유."""
    return _LAST_ERROR


def set_standby(minutes: int, ac: bool = True) -> bool:
    """절전(대기) 시간을 바꾼다(0 = 안 함). 성공 여부를 반환한다."""
    global _LAST_ERROR
    _LAST_ERROR = ""
    try:
        cmd = standby_command(minutes, ac=ac)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=15,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        _LAST_ERROR = str(exc)
        return False
    if proc.returncode != 0:
        msg = _decode_output(proc.stderr or proc.stdout).strip()
        _LAST_ERROR = msg or f"종료 코드 {proc.returncode}"
        return False
    return True
