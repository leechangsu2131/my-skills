"""매니저를 다시 켤 때 절전 막기를 새 판에 넘겨주기 — 새 판이 잡은 뒤에야 앞 판이 놓는다(ISSUE-264).

새 판이 맨 처음 부르므로 가벼운 것만 불러온다(PyQt·skill_env 금지).
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258

_kernel = None


def _api():
    global _kernel
    if _kernel is None:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.CreateEventW.restype = wintypes.HANDLE
        kernel.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.OpenEventW.restype = wintypes.HANDLE
        kernel.SetEvent.argtypes = (wintypes.HANDLE,)
        kernel.SetEvent.restype = wintypes.BOOL
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        kernel.SetThreadExecutionState.argtypes = (wintypes.DWORD,)
        kernel.SetThreadExecutionState.restype = wintypes.DWORD
        _kernel = kernel
    return _kernel


def _event_name(pid: int) -> str:
    return rf"Local\my-skills-awake-handoff-{int(pid)}"


def offer(pid: int):
    """앞 판: 새 판을 띄우기 전에 '잡음' 신호 자리를 만든다. 못 만들면 None."""
    try:
        handle = _api().CreateEventW(None, True, False, _event_name(pid))
        return handle or None
    except Exception:
        return None


def take(argv) -> bool:
    """새 판: 절전을 막고, 막힌 뒤에만 앞 판(--wait-pid)에 알린다. 막기는 부른 스레드에 붙으므로 주 스레드에서 부른다.
    앞 판이 옛 코드라 신호 자리가 없으면 막기만 한다."""
    try:
        api = _api()
        if not api.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED):
            return False
        try:
            i = list(argv).index("--wait-pid")
            pid = int(list(argv)[i + 1])
        except (ValueError, IndexError, TypeError):
            return True
        handle = api.OpenEventW(EVENT_MODIFY_STATE, False, _event_name(pid))
        if handle:
            try:
                api.SetEvent(handle)
            finally:
                api.CloseHandle(handle)
        return True
    except Exception:
        return False


def wait_taken(handle, child, timeout_s: float = 15.0) -> tuple[str, int]:
    """앞 판: 새 판이 잡을 때까지 기다린다 → (taken|timeout|child_gone|no_event, 걸린 ms). 끝나면 handle 을 닫는다."""
    started = time.monotonic()
    outcome = "no_event" if not handle else "timeout"
    try:
        if not handle:
            return outcome, int((time.monotonic() - started) * 1000)
        api = _api()
        deadline = started + max(0.0, timeout_s)
        while True:
            poll = getattr(child, "poll", None)
            if callable(poll) and poll() is not None:
                outcome = "child_gone"
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                outcome = "timeout"
                break
            wait_ms = max(1, min(50, int(remaining * 1000)))
            result = api.WaitForSingleObject(handle, wait_ms)
            if result == WAIT_OBJECT_0:
                outcome = "taken"
                break
            if result != WAIT_TIMEOUT:
                outcome = "no_event"
                break
    except Exception:
        outcome = "no_event"
    finally:
        if handle:
            try:
                _api().CloseHandle(handle)
            except Exception:
                pass
    return outcome, int((time.monotonic() - started) * 1000)
