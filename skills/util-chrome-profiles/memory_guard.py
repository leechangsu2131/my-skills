"""메모리가 모자란지 보는 곳(ISSUE-257). 여기서 창을 닫지 않는다 — 알리고 새 창을 미루게 하고, `judge_windows` 가 부탁 남은 창도 닫아도 되는지 볼 때 쓴다(ISSUE-261)."""
import ctypes

HIGH = 85    # 이 이상이
STREAK = 3   # 연달아 이만큼 재지면 '모자람'
LOW = 80     # 이 아래로 내려가면 풀림


class _Mem(ctypes.Structure):   # MEMORYSTATUSEX — v0 전체 램, v1 남은 램
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"v{i}", ctypes.c_ulonglong) for i in range(7)]


def _read() -> _Mem | None:
    try:
        info = _Mem()
        info.length = ctypes.sizeof(info)
        return info if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)) else None
    except (AttributeError, OSError):
        return None


def read_percent() -> int | None:
    """지금 쓰는 메모리 비율(%). 못 읽으면 None(모름)."""
    info = _read()
    return None if info is None else int(info.load)


def read_free_bytes() -> int | None:
    """지금 남은 메모리(바이트). 못 읽으면 None(ISSUE-252)."""
    info = _read()
    return None if info is None else int(info.v1)


class MemoryGuard:
    def __init__(self):
        self.short = False
        self.percent: int | None = None
        self._streak = 0

    def feed(self, percent: int | None) -> str:
        """잰 값 하나 → 'started'(모자람 시작) / 'cleared'(풀림) / ''."""
        self.percent = percent
        was = self.short
        if percent is None:
            self.short, self._streak = False, 0
        elif percent >= HIGH:
            self._streak += 1
            self.short = was or self._streak >= STREAK
        else:
            self._streak = 0
            if percent < LOW:
                self.short = False
        return "started" if self.short and not was else "cleared" if was and not self.short else ""
