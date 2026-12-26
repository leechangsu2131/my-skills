"""화면이 멈춘 순간의 PC 사정 — CPU·남은 메모리·페이지 폴트(ISSUE-252). 매 바퀴 재도 1ms 안쪽."""
import ctypes
import ctypes.wintypes

import memory_guard

GB = 1024 ** 3
CPU_BUSY = 90   # 이 %를 넘으면 'CPU 바쁨'으로 센다


class _Counters(ctypes.Structure):   # PROCESS_MEMORY_COUNTERS
    _fields_ = [("cb", ctypes.wintypes.DWORD), ("PageFaultCount", ctypes.wintypes.DWORD)] + [
        (f"v{i}", ctypes.c_size_t) for i in range(8)]


try:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.GetCurrentProcess.argtypes = []
    _kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    _kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.wintypes.FILETIME)] * 3
    _kernel32.GetSystemTimes.restype = ctypes.wintypes.BOOL
    _kernel32.K32GetProcessMemoryInfo.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(_Counters),
                                                  ctypes.wintypes.DWORD]
    _kernel32.K32GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL
except (AttributeError, OSError):
    _kernel32 = None


def system_times() -> tuple[int, int] | None:
    """(쉰 시간, 전체 시간) — 켠 뒤 누적. 못 읽으면 None."""
    if _kernel32 is None:
        return None
    idle, kernel, user = (ctypes.wintypes.FILETIME() for _ in range(3))
    if not _kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None
    idle_n, kernel_n, user_n = ((t.dwHighDateTime << 32) | t.dwLowDateTime for t in (idle, kernel, user))
    return idle_n, kernel_n + user_n   # 커널 시간에 쉰 시간이 들어 있다


def page_faults() -> int | None:
    """이 프로세스의 누적 페이지 폴트 수."""
    if _kernel32 is None:
        return None
    info = _Counters()
    info.cb = ctypes.sizeof(info)
    if not _kernel32.K32GetProcessMemoryInfo(_kernel32.GetCurrentProcess(), ctypes.byref(info), info.cb):
        return None
    return int(info.PageFaultCount)


class Meter:
    """바퀴 시작에 begin(), 끝에 end(). CPU 는 지난 바퀴 끝부터, 페이지 폴트는 이번 바퀴 동안."""

    def __init__(self):
        self._times = system_times()
        self._faults: int | None = None

    def begin(self) -> None:
        self._faults = page_faults()

    def end(self) -> dict:
        """{cpu: %, free: 바이트, faults: 늘어난 수} — 못 읽은 값은 None."""
        times, before = system_times(), self._times
        self._times = times
        cpu = None
        if times and before and times[1] > before[1]:
            cpu = max(0.0, min(100.0, 100.0 * (1 - (times[0] - before[0]) / (times[1] - before[1]))))
        faults = page_faults()
        grown = None if faults is None or self._faults is None else (faults - self._faults) & 0xFFFFFFFF
        return {"cpu": cpu, "free": memory_guard.read_free_bytes(), "faults": grown}


def describe(load: dict) -> str:
    """멈춘 바퀴 줄 끝에 붙일 글. 읽은 것이 하나도 없으면 ''."""
    parts = []
    if load.get("cpu") is not None:
        parts.append(f"CPU {load['cpu']:.0f}%")
    if load.get("free") is not None:
        parts.append(f"남은 메모리 {load['free'] / GB:.1f}GB")
    if load.get("faults") is not None:
        parts.append(f"페이지 폴트 {load['faults']}")
    return " · PC: " + " · ".join(parts) if parts else ""
