"""매니저 우선순위를 한 단계 앞으로 — PC 가 바쁠 때 화면 스레드가 줄 서지 않게(ISSUE-252).

윈도우는 ABOVE_NORMAL 을 자식에게 물려주지 않으므로 매니저가 띄우는 크롬·git·python 은 Normal 이다.
"""
import ctypes
import ctypes.wintypes

ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000   # High·Realtime 은 쓰지 않는다


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE   # 64비트 핸들이 잘리지 않게
    kernel32.SetPriorityClass.argtypes = [ctypes.wintypes.HANDLE, ctypes.wintypes.DWORD]
    kernel32.SetPriorityClass.restype = ctypes.wintypes.BOOL
    kernel32.GetPriorityClass.argtypes = [ctypes.wintypes.HANDLE]
    kernel32.GetPriorityClass.restype = ctypes.wintypes.DWORD
    return kernel32


def raise_priority() -> bool:
    """이 프로세스를 한 단계 앞으로. 다시 읽어 실제로 바뀌었을 때만 True — 실패해도 예외는 없다."""
    try:
        kernel32 = _kernel32()
        me = kernel32.GetCurrentProcess()
        if not kernel32.SetPriorityClass(me, ABOVE_NORMAL_PRIORITY_CLASS):
            return False
        return kernel32.GetPriorityClass(me) == ABOVE_NORMAL_PRIORITY_CLASS
    except (AttributeError, OSError):
        return False
