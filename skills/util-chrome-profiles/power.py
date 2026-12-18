"""Windows PC 전원(절전) 설정 읽기·바꾸기 (ISSUE-133 1·2단계).

화면(PySide6) 없이 `powercfg` 출력 해석과 명령·관리자 작업 실행만 담는다.
- `powercfg /q` 출력은 Windows 언어마다 글이 다르므로(한국어 `현재 AC 전원 설정 색인`,
  영어 `Current AC Power Setting Index` 등), 글 대신 줄 끝 `0x` 16진수와
  들여쓰기·AC/DC 표지로 설정 인덱스 두 줄을 읽는다.
- 출력 인코딩은 PC 환경(콘솔 코드페이지)에 따라 UTF-8 또는 cp949 일 수 있다.
- `/requests`·`/requestsoverride` 는 관리자 작업(`MySkills-PowerRequests`)이
  `data_dir()` 아래 `power_requests.txt` 에 UTF-8 로 저장한 결과를 읽는다.
"""
from __future__ import annotations

import ctypes
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys
import time

try:
    from skill_env import data_dir
except ImportError:
    _shared = next(
        p / "_shared"
        for p in Path(__file__).resolve().parents
        if (p / "_shared" / "skill_env.py").is_file()
    )
    if str(_shared) not in sys.path:
        sys.path.insert(0, str(_shared))
    from skill_env import data_dir

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SKILL_NAME = "util-chrome-profiles"
REQUESTS_TASK_NAME = "MySkills-PowerRequests"
REQUESTS_OUTPUT_FILENAME = "power_requests.txt"
_TIMESTAMP_PREFIX = "TIMESTAMP:"
_REQUESTS_MARKER = "===REQUESTS==="
_OVERRIDE_MARKER = "===OVERRIDE==="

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


_OVERRIDE_SECTIONS = ("SERVICE", "PROCESS", "DRIVER")
_FRAC_TRIM_RE = re.compile(r"(\.\d{6})\d+")


def requests_output_path() -> Path:
    """관리자 작업이 `/requests`·`/requestsoverride` 결과를 저장할 고정 파일 경로."""
    return data_dir(_SKILL_NAME) / REQUESTS_OUTPUT_FILENAME


def parse_requests_override(text: str) -> list[str]:
    """`powercfg /requestsoverride` 출력에서 무시(예외) 등록 줄을 뽑는다."""
    stripped = (text or "").strip()
    if not stripped:
        return []
    low = stripped.lower()
    if any(hint in low for hint in _PERMISSION_HINTS):
        return []

    items: list[str] = []
    current_section: str | None = None
    for raw_line in stripped.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        hdr = re.fullmatch(r"\[?([A-Z]+)\]?:?", line)
        if hdr and hdr.group(1) in _OVERRIDE_SECTIONS:
            current_section = hdr.group(1)
            continue
        if current_section is None:
            continue
        if line.rstrip(".").lower() in ("none", "없음"):
            continue
        items.append(f"[{current_section}] {line}")
    return items


def _parse_iso_timestamp(value: str) -> datetime | None:
    cleaned = _FRAC_TRIM_RE.sub(r"\1", value.strip())
    if not cleaned:
        return None
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def _as_naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt


def _split_requests_file(text: str) -> tuple[str | None, datetime | None, str, str, bool, bool]:
    """결과 파일에서 시각 머리줄, requests 본문, override 본문, 구획 표지 유무를 나눈다."""
    cleaned = (text or "").lstrip("\ufeff")
    lines = cleaned.splitlines()
    raw_ts: str | None = None
    ts: datetime | None = None
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.upper().startswith(_TIMESTAMP_PREFIX):
            raw_ts = s[len(_TIMESTAMP_PREFIX):].strip()
            ts = _parse_iso_timestamp(raw_ts)
        break

    req_lines: list[str] = []
    ovr_lines: list[str] = []
    section: str | None = None
    has_req = False
    has_ovr = False
    for line in lines:
        marker = line.strip()
        if marker == _REQUESTS_MARKER:
            has_req = True
            section = "req"
            continue
        if marker == _OVERRIDE_MARKER:
            has_ovr = True
            section = "ovr"
            continue
        if section == "req":
            req_lines.append(line)
        elif section == "ovr":
            ovr_lines.append(line)
    return raw_ts, ts, "\n".join(req_lines), "\n".join(ovr_lines), has_req, has_ovr


def _read_requests_file(path: Path) -> tuple[str | None, datetime | None, str, str, bool, bool] | None:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    return _split_requests_file(text)


def requests_task_installed() -> bool:
    """작업 스케줄러에 `MySkills-PowerRequests` 작업이 등록돼 있는지 확인한다."""
    try:
        proc = subprocess.run(
            ["schtasks", "/query", "/tn", REQUESTS_TASK_NAME],
            capture_output=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install_task_command(output_path: Path | None = None) -> tuple[str, str]:
    """관리자 작업 등록용 `(실행 파일, 매개변수)` 를 만든다.

    사용자 입력을 받지 않고 `data_dir()` 고정 경로만 따옴표로 감싸 전달한다.
    """
    out_path = Path(output_path) if output_path is not None else requests_output_path()
    out_str = str(out_path)
    if any(ch in out_str for ch in ("\r", "\n", "\0")):
        raise ValueError("출력 경로에 제어 문자를 넣을 수 없습니다.")

    ps_out = out_str.replace("'", "''")
    task_script = (
        "& { param([string]$out) "
        "$ErrorActionPreference='Stop'; "
        "chcp 65001 | Out-Null; "
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
        "$d=[System.IO.Path]::GetDirectoryName($out); "
        "if($d){[System.IO.Directory]::CreateDirectory($d)|Out-Null}; "
        "$ts=[DateTime]::Now.ToString('yyyy-MM-ddTHH:mm:ss.ffffffzzz'); "
        "$nl=[Environment]::NewLine; "
        "$req=(powercfg /requests 2>&1 | Out-String); "
        "$ovr=(powercfg /requestsoverride 2>&1 | Out-String); "
        "$txt='TIMESTAMP: '+$ts+$nl+'===REQUESTS==='+$nl+$req+$nl+'===OVERRIDE==='+$nl+$ovr; "
        "[System.IO.File]::WriteAllText($out,$txt,[System.Text.UTF8Encoding]::new($false)) "
        "} " + f"'{ps_out}'"
    )
    action_args = f'-NoProfile -NonInteractive -WindowStyle Hidden -Command "{task_script}"'
    install_ps = (
        f"$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '{action_args.replace(chr(39), chr(39) * 2)}';"
        "$p=New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) "
        "-LogonType Interactive -RunLevel Highest;"
        "$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;"
        f"Register-ScheduledTask -TaskName '{REQUESTS_TASK_NAME}' -Action $a -Principal $p -Settings $s -Force | Out-Null"
    )
    params = '-NoProfile -NonInteractive -WindowStyle Hidden -Command "' + install_ps.replace('"', '\\"') + '"'
    return "powershell.exe", params


def _shell_execute_runas(exe: str, params: str) -> int:
    shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
    if shell32 is None:
        raise OSError("Windows ShellExecuteW 를 사용할 수 없습니다.")
    return int(shell32.ShellExecuteW(None, "runas", exe, params, None, 0))


def install_requests_task(wait_timeout: float = 5.0) -> tuple[bool, str]:
    """UAC(`ShellExecuteW` `runas`)로 관리자 작업 `MySkills-PowerRequests` 를 설치한다."""
    try:
        exe, params = install_task_command()
        rc = _shell_execute_runas(exe, params)
    except (ValueError, OSError) as exc:
        return False, f"관리자 작업 설치를 시작하지 못했습니다: {exc}"

    if rc <= 32:
        if rc == 5:
            return False, "관리자 권한 허용(UAC)이 취소되었거나 거부되었습니다."
        return False, f"관리자 작업 설치 실행에 실패했습니다(코드 {rc})."

    if wait_timeout > 0:
        deadline = time.monotonic() + float(wait_timeout)
        while True:
            if requests_task_installed():
                return True, f"관리자 작업({REQUESTS_TASK_NAME})을 설치했습니다."
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.15, remaining))
        return False, "관리자 작업 설치를 확인하지 못했습니다. 잠시 후 새로고침해 보세요."

    return True, f"관리자 작업({REQUESTS_TASK_NAME})을 설치했습니다."


def uninstall_requests_task(wait_timeout: float = 5.0) -> tuple[bool, str]:
    """등록된 관리자 작업 `MySkills-PowerRequests` 를 지운다(필요 시 UAC `runas`)."""
    if not requests_task_installed():
        return True, "설치된 관리자 작업이 없습니다."

    try:
        rc = _shell_execute_runas("schtasks.exe", f"/delete /tn {REQUESTS_TASK_NAME} /f")
    except OSError as exc:
        return False, f"관리자 작업 삭제를 시작하지 못했습니다: {exc}"

    if rc <= 32:
        if rc == 5:
            return False, "관리자 권한 허용(UAC)이 취소되었거나 거부되었습니다."
        return False, f"관리자 작업 삭제 실행에 실패했습니다(코드 {rc})."

    if wait_timeout > 0:
        deadline = time.monotonic() + float(wait_timeout)
        while True:
            if not requests_task_installed():
                return True, f"관리자 작업({REQUESTS_TASK_NAME})을 지웠습니다."
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.15, remaining))
        return False, "관리자 작업이 아직 남아 있습니다. 잠시 후 다시 확인해 주세요."

    return True, f"관리자 작업({REQUESTS_TASK_NAME})을 지웠습니다."


def run_requests_task(timeout: float = 10.0) -> tuple[list[str] | None, str]:
    """관리자 작업을 실행하고 결과 파일이 새로 써질 때까지 기다려 `/requests` 를 읽는다."""
    out_path = requests_output_path()
    before = _read_requests_file(out_path)
    before_ts = before[1] if before else None

    try:
        proc = subprocess.run(
            ["schtasks", "/run", "/tn", REQUESTS_TASK_NAME],
            capture_output=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"관리자 작업을 실행하지 못했습니다: {exc}"

    if proc.returncode != 0:
        msg = _decode_output(proc.stderr or proc.stdout).strip()
        return None, msg or f"관리자 작업 실행 실패(종료 코드 {proc.returncode})"

    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        parsed = _read_requests_file(out_path)
        if parsed is not None:
            _raw_ts, ts, req_text, _ovr_text, has_req, has_ovr = parsed
            is_complete = ts is not None and has_req and has_ovr
            is_newer = is_complete and (
                before_ts is None or _as_naive(ts) > _as_naive(before_ts)
            )
            if is_newer:
                return parse_powercfg_requests(req_text, returncode=0)

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(0.15, remaining))

    return None, f"결과 파일({out_path.name}) 갱신 시간이 초과되었습니다({float(timeout):g}초)."


def read_requests_override(output_path: Path | None = None) -> list[str]:
    """저장된 결과 파일에서 `powercfg /requestsoverride` 무시 목록 줄을 읽는다."""
    path = Path(output_path) if output_path is not None else requests_output_path()
    parsed = _read_requests_file(path)
    if parsed is None:
        return []
    _raw_ts, _ts, _req_text, ovr_text, _has_req, has_ovr = parsed
    if not has_ovr:
        return []
    return parse_requests_override(ovr_text)
