"""매니저 되살리기 (ISSUE-187) — Chrome·Edge 프로필 매니저가 갑자기 꺼졌을 때만 다시 켠다.

Qt·chrome_profiles 를 부르지 않는다. 표시는 이 PC 전용
`data_dir("util-chrome-profiles")/state/manager_alive.json` 에 둔다.
되살린 기록(1시간 3회 제한·처음 꺼짐 시각)은 같은 폴더 `manager_keep_alive.json` 에 따로 둔다.

안 켜는 때: 선생님이 직접 닫음 · PC 를 끄거나 다시 켬 · 설정 '갑자기 꺼지면 다시 켜기 (이 PC)' 를 끔.

예약 작업은 이 파일이 직접 만들지 않는다. 등록 명령(PowerShell, 검은 창 안 뜸, 로그온해 있는 동안 5분마다):

    $dir = (Resolve-Path "skills\\util-chrome-profiles").Path
    $pyw = (Get-Command pythonw).Source
    $action = New-ScheduledTaskAction -Execute $pyw -Argument "`"$dir\\keep_alive.py`"" -WorkingDirectory $dir
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Hidden -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskPath "\\my-skills\\" -TaskName "매니저 되살리기" -Action $action -Trigger $trigger -Settings $settings

지우기:
    Unregister-ScheduledTask -TaskPath "\\my-skills\\" -TaskName "매니저 되살리기" -Confirm:$false
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

SKILL = "util-chrome-profiles"
HERE = Path(__file__).resolve().parent

MARKER_FILENAME = "manager_alive.json"
STATE_FILENAME = "manager_keep_alive.json"
SETTING_FILENAME = "manager_keep_alive_setting.json"
RECHECK_SECONDS = 20.0
SECOND_LOOK_WAIT_SECONDS = 25.0
REVIVE_WINDOW_SECONDS = 3600.0
MAX_REVIVALS_PER_HOUR = 3
CONFIRM_TITLE = "확인 신호 — 매니저 되살림 (ISSUE-187)"

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.wintypes.DWORD),
        ("dwHighDateTime", ctypes.wintypes.DWORD),
    ]


def _default_data_dir() -> Path:
    shared = next(p / "_shared" for p in HERE.parents if (p / "_shared" / "skill_env.py").is_file())
    if str(shared) not in sys.path:
        sys.path.insert(0, str(shared))
    from skill_env import data_dir
    return data_dir(SKILL)


def marker_path(base_dir: Path | None = None) -> Path:
    """매니저 생존 표시 파일 경로 (이 PC 전용)."""
    return (Path(base_dir) if base_dir is not None else _default_data_dir()) / "state" / MARKER_FILENAME


def state_path(base_dir: Path | None = None) -> Path:
    """되살리기 기록 파일 경로 (이 PC 전용)."""
    return (Path(base_dir) if base_dir is not None else _default_data_dir()) / "state" / STATE_FILENAME


def setting_path(base_dir: Path | None = None) -> Path:
    """'갑자기 꺼지면 다시 켜기' 켬/끔 (이 PC 전용 — 예약 작업도 PC 마다 따로라서)."""
    return (Path(base_dir) if base_dir is not None else _default_data_dir()) / "state" / SETTING_FILENAME


def revive_enabled(path: Path | str) -> bool:
    """설정이 없거나 못 읽으면 켬."""
    data = _read_json_dict(Path(path))
    return data is None or data.get("enabled") is not False


def set_revive_enabled(path: Path | str, enabled: bool) -> None:
    _atomic_write_json(Path(path), {"enabled": bool(enabled)})


def _uptime_seconds() -> float | None:
    """PC 를 켠 뒤 지난 초(절전 시간 포함). 못 얻으면 None."""
    if os.name != "nt":
        return None
    tick = ctypes.WinDLL("kernel32").GetTickCount64
    tick.restype = ctypes.c_ulonglong
    return tick() / 1000.0


def _is_valid_pid(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """임시 파일에 쓰고 os.replace 로 한 번에 바꾼다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as f:
            tmp_name = f.name
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
        tmp_name = None
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _read_json_dict(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_marker(path: Path | str) -> dict[str, Any] | None:
    """표시 파일을 읽는다. 없거나 깨졌거나 pid 가 이상하면 None."""
    data = _read_json_dict(Path(path))
    if not data or not _is_valid_pid(data.get("pid")):
        return None
    return data


def _read_state(path: Path) -> dict[str, Any]:
    data = _read_json_dict(path)
    if not data:
        return {"revivals": [], "first_seen_dead": None, "dead_pid": None, "dead_created": None}
    raw_revivals = data.get("revivals")
    revivals = [float(x) for x in raw_revivals if _is_number(x)] if isinstance(raw_revivals, list) else []
    first_seen = float(data["first_seen_dead"]) if _is_number(data.get("first_seen_dead")) else None
    dead_pid = data.get("dead_pid") if _is_valid_pid(data.get("dead_pid")) else None
    dead_created = data.get("dead_created") if _is_number(data.get("dead_created")) else None
    return {
        "revivals": revivals,
        "first_seen_dead": first_seen,
        "dead_pid": dead_pid,
        "dead_created": dead_created,
    }


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [ctypes.wintypes.DWORD, ctypes.wintypes.BOOL, ctypes.wintypes.DWORD]
    k.OpenProcess.restype = ctypes.wintypes.HANDLE
    k.GetExitCodeProcess.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(ctypes.wintypes.DWORD)]
    k.GetExitCodeProcess.restype = ctypes.wintypes.BOOL
    k.GetProcessTimes.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    k.GetProcessTimes.restype = ctypes.wintypes.BOOL
    k.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
    k.CloseHandle.restype = ctypes.wintypes.BOOL
    return k


def _filetime_to_int(ft: _FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def _process_state(pid: int) -> tuple[bool, int | None]:
    """win32 로 프로세스 상태를 본다.

    돌려주는 값: (실행 중인지, 만든 때 FILETIME 정수 또는 None).
    권한이 없어 못 보면 (True, None) 으로 돌려 살아 있는 것으로 친다.
    """
    if os.name != "nt" or not _is_valid_pid(pid):
        return (False, None)
    k = _kernel32()
    ctypes.set_last_error(0)
    handle = k.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        err = ctypes.get_last_error()
        if err == _ERROR_ACCESS_DENIED:
            return (True, None)
        if err == _ERROR_INVALID_PARAMETER:
            return (False, None)
        return (False, None)
    try:
        code = ctypes.wintypes.DWORD()
        ctypes.set_last_error(0)
        if k.GetExitCodeProcess(handle, ctypes.byref(code)):
            if code.value != _STILL_ACTIVE:
                return (False, None)
        elif ctypes.get_last_error() == _ERROR_ACCESS_DENIED:
            return (True, None)

        created = _FILETIME()
        exited = _FILETIME()
        kernel_t = _FILETIME()
        user_t = _FILETIME()
        ctypes.set_last_error(0)
        if not k.GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(kernel_t),
            ctypes.byref(user_t),
        ):
            if ctypes.get_last_error() == _ERROR_ACCESS_DENIED:
                return (True, None)
            return (False, None)
        return (True, _filetime_to_int(created))
    finally:
        k.CloseHandle(handle)


def process_created(pid: int) -> int | None:
    """프로세스가 만들어진 시각(Win32 FILETIME 정수). 못 얻으면 None."""
    alive, created = _process_state(pid)
    return created if alive else None


def process_alive(pid: int, created: int | float | None = None) -> bool:
    """pid 가 살아 있고 만든 때가 같을 때만 True.

    pid 가 재사용돼 만든 때가 다르면 죽은 것으로 본다.
    권한이 없어 못 보면 살아 있는 것으로 친다.
    """
    alive, actual_created = _process_state(pid)
    if not alive:
        return False
    if created is None or actual_created is None:
        return True
    if not _is_number(created):
        return False
    return int(actual_created) == int(created)


def last_end(info: dict[str, Any] | None, booted: float | None = None) -> str:
    """지난번 매니저가 어떻게 꺼졌나 — 켜질 때 표시를 새로 쓰기 전에 본다(ISSUE-168)."""
    if not isinstance(info, dict) or not _is_valid_pid(info.get("pid")):
        return "지난 기록 없음"
    if info.get("closed_by_user"):
        return "지난번은 직접 끔"
    if booted is not None and _is_number(info.get("started")) and info["started"] < booted:
        return "그 뒤 PC 를 다시 켬"
    return "지난번은 까닭 없이 꺼짐"


def mark_started(
    path: Path | str,
    pid: int | None = None,
    now: float | None = None,
    *,
    created: int | float | None = None,
) -> dict[str, Any]:
    """매니저가 켜졌음을 기록한다."""
    target = Path(path)
    proc_pid = os.getpid() if pid is None else int(pid)
    ts = time.time() if now is None else float(now)
    proc_created = process_created(proc_pid) if created is None else created
    info = {
        "pid": proc_pid,
        "created": proc_created,
        "started": ts,
        "closed_by_user": False,
    }
    _atomic_write_json(target, info)
    return info


def mark_closed_by_user(path: Path | str, pid: int | None = None) -> bool:
    """파일의 pid 가 내 것일 때만 closed_by_user=True 로 표시한다."""
    target = Path(path)
    proc_pid = os.getpid() if pid is None else int(pid)
    info = read_marker(target)
    if info is None or info.get("pid") != proc_pid:
        return False
    updated = dict(info)
    updated["closed_by_user"] = True
    _atomic_write_json(target, updated)
    return True


def _recent_revivals(revivals: list[float] | tuple[float, ...], now: float) -> list[float]:
    return [float(t) for t in revivals if _is_number(t) and now - float(t) < REVIVE_WINDOW_SECONDS]


def decide(
    info: dict[str, Any] | None,
    alive: bool,
    revivals: list[float] | tuple[float, ...],
    now: float,
    *,
    first_seen_dead: float | None = None,
    enabled: bool = True,
    booted: float | None = None,
) -> tuple[bool, str]:
    """매니저를 다시 켤지 판단한다 -> (켤까, 까닭)."""
    if not isinstance(info, dict) or not _is_valid_pid(info.get("pid")):
        return (False, "표시 파일 없음 또는 못 읽음")
    if alive:
        return (False, "살아 있음")
    if info.get("closed_by_user"):
        return (False, "직접 끔")
    if not enabled:
        return (False, "설정에서 꺼 둠")
    if booted is not None and _is_number(info.get("started")) and info["started"] < booted:
        return (False, "그 뒤 PC 를 다시 켬")

    recent = _recent_revivals(revivals, float(now))
    if len(recent) >= MAX_REVIVALS_PER_HOUR:
        return (False, f"1시간 안에 {len(recent)}번 되살림 — 되풀이 멈춤")

    seen = first_seen_dead if first_seen_dead is not None else info.get("first_seen_dead")
    if not _is_number(seen):
        return (False, "꺼진 것을 처음 봄")

    elapsed = float(now) - float(seen)
    if elapsed <= RECHECK_SECONDS:
        return (False, f"다시 확인 대기 중 ({int(max(0.0, elapsed))}초 지남)")

    return (True, f"꺼진 채 {int(elapsed)}초 지남 — 되살림")


def _find_pythonw() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return str(exe)
    sibling = exe.with_name("pythonw.exe")
    if sibling.is_file():
        return str(sibling)
    return shutil.which("pythonw") or "pythonw"


def launch_manager(
    folder: Path | None = None,
    *,
    popen: Callable[..., Any] | None = None,
) -> Any:
    """실행.bat 과 같게 pythonw chrome_profiles.py 를 분리된 프로세스로 창 없이 켠다."""
    target_folder = HERE if folder is None else folder
    popen_fn = subprocess.Popen if popen is None else popen
    pythonw = _find_pythonw()
    flags = (_DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
    return popen_fn(
        [pythonw, "chrome_profiles.py"],
        cwd=str(target_folder),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=flags,
    )


def _append_automation_log(base_dir: Path, title: str, now: float) -> None:
    """chrome_profiles.automation_log / confirm_signal 과 같은 형식으로 한 줄 남긴다."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(now)))
    path = base_dir / "automation.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n[{stamp}] {title}\n")


def _append_error_log(base_dir: Path, message: str, now: float | None = None) -> None:
    ts = time.time() if now is None else float(now)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    one_line = " ".join(str(message).splitlines()).strip()
    path = base_dir / "error.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n[{stamp}] keep_alive: {one_line}\n")


def _same_dead_target(state: dict[str, Any], info: dict[str, Any]) -> bool:
    return (
        state.get("dead_pid") == info.get("pid")
        and state.get("dead_created") == info.get("created")
    )


def run_once(
    *,
    base_dir: Path | None = None,
    now_fn: Callable[[], float] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    alive_fn: Callable[[int, int | float | None], bool] | None = None,
    launch_fn: Callable[[Path], Any] | None = None,
    folder: Path | None = None,
    uptime_fn: Callable[[], float | None] | None = None,
) -> tuple[bool, str]:
    """한 번 보고, 처음 꺼짐이면 25초 뒤 한 번 더 보고 끝낸다."""
    root = Path(base_dir) if base_dir is not None else _default_data_dir()
    now_fn = time.time if now_fn is None else now_fn
    sleep_fn = time.sleep if sleep_fn is None else sleep_fn
    alive_fn = process_alive if alive_fn is None else alive_fn
    launch_fn = launch_manager if launch_fn is None else launch_fn
    target_folder = HERE if folder is None else folder
    m_path = marker_path(root)
    s_path = state_path(root)
    uptime_fn = _uptime_seconds if uptime_fn is None else uptime_fn

    def judge(info, alive, recent, now, first_seen):
        up = uptime_fn()
        return decide(info, alive, recent, now, first_seen_dead=first_seen,
                      enabled=revive_enabled(setting_path(root)), booted=None if up is None else now - up)

    info = read_marker(m_path)
    state = _read_state(s_path)
    now = float(now_fn())
    recent = _recent_revivals(state["revivals"], now)

    alive = bool(alive_fn(info["pid"], info.get("created"))) if info is not None else False
    first_seen = (
        state["first_seen_dead"]
        if info is not None and _same_dead_target(state, info)
        else None
    )
    should_launch, reason = judge(info, alive, recent, now, first_seen)
    stay_off = reason in ("설정에서 꺼 둠", "그 뒤 PC 를 다시 켬")

    if should_launch:
        launch_fn(target_folder)
        recent.append(now)
        _atomic_write_json(s_path, {
            "revivals": recent,
            "first_seen_dead": None,
            "dead_pid": None,
            "dead_created": None,
        })
        _append_automation_log(root, CONFIRM_TITLE, now)
        return (True, reason)

    if info is None or alive or stay_off or info.get("closed_by_user") or len(recent) >= MAX_REVIVALS_PER_HOUR:
        if state["first_seen_dead"] is not None or state["dead_pid"] is not None:
            _atomic_write_json(s_path, {
                "revivals": recent,
                "first_seen_dead": None,
                "dead_pid": None,
                "dead_created": None,
            })
        return (False, reason)

    # 처음 꺼짐: 시각을 남기고 25초 뒤 한 번 더 본다.
    if first_seen is None:
        first_seen = now
        _atomic_write_json(s_path, {
            "revivals": recent,
            "first_seen_dead": first_seen,
            "dead_pid": info["pid"],
            "dead_created": info.get("created"),
        })

    sleep_fn(SECOND_LOOK_WAIT_SECONDS)

    # 기다리는 동안 새 판이 켜졌거나 직접 껐을 수 있으니 다시 읽는다.
    info2 = read_marker(m_path)
    now2 = float(now_fn())
    recent2 = _recent_revivals(recent, now2)
    if info2 is None or info2.get("pid") != info["pid"] or info2.get("created") != info.get("created"):
        _atomic_write_json(s_path, {
            "revivals": recent2,
            "first_seen_dead": None,
            "dead_pid": None,
            "dead_created": None,
        })
        return (False, "다시 확인하는 사이 표시 파일이 바뀜")

    alive2 = bool(alive_fn(info2["pid"], info2.get("created")))
    should_launch2, reason2 = judge(info2, alive2, recent2, now2, first_seen)
    if should_launch2:
        launch_fn(target_folder)
        recent2.append(now2)
        _atomic_write_json(s_path, {
            "revivals": recent2,
            "first_seen_dead": None,
            "dead_pid": None,
            "dead_created": None,
        })
        _append_automation_log(root, CONFIRM_TITLE, now2)
        return (True, reason2)

    if alive2 or info2.get("closed_by_user") or len(recent2) >= MAX_REVIVALS_PER_HOUR:
        _atomic_write_json(s_path, {
            "revivals": recent2,
            "first_seen_dead": None,
            "dead_pid": None,
            "dead_created": None,
        })
    return (False, reason2)


def _watch_env(root: Path) -> None:
    """5분마다 도는 김에 중앙 .env 가 옛 모양으로 돌아갔는지도 본다(tools/env_watch.py). 실패해도 되살리기에는 영향 없음."""
    try:
        sys.path.insert(0, str(HERE.parents[1] / "tools"))
        import env_watch
        env_watch.watch()
    except Exception as exc:  # noqa: BLE001
        _append_error_log(root, f".env 살피기 실패 {type(exc).__name__}: {exc}")


def main() -> int:
    root = _default_data_dir()
    try:
        run_once(base_dir=root)
        _watch_env(root)
        return 0
    except Exception as exc:
        try:
            _append_error_log(root, f"{type(exc).__name__}: {exc}")
        except OSError:
            pass
        raise


if __name__ == "__main__":
    raise SystemExit(main())
