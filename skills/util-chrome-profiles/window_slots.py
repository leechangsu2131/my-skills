"""창 자리 단축키(ISSUE-122): 맨 앞 창을 모니터 작업 영역(rcWork)의 격자 칸으로 옮긴다."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import time

import win32api
import win32con
import win32gui

DEFAULT_GRID = "4x2"
SLOT_GRIDS = {"4x2": (4, 2), "3x2": (3, 2), "2x2": (2, 2)}
IGNORED_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"})
DWMWA_EXTENDED_FRAME_BOUNDS = 9


def parse_grid(grid: str | None = DEFAULT_GRID) -> tuple[int, int]:
    """'4x2'·'3x2'·'2x2' 같은 칸 모양 문자열을 (cols, rows)로 바꾼다. 잘못된 값이면 (4, 2)."""
    text = str(grid or "").strip().lower().replace("×", "x")
    if text in SLOT_GRIDS:
        return SLOT_GRIDS[text]
    parts = text.split("x", 1)
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        cols, rows = int(parts[0]), int(parts[1])
        if 1 <= cols <= 8 and 1 <= rows <= 8 and cols * rows <= 16:
            return cols, rows
    return SLOT_GRIDS[DEFAULT_GRID]


def slot_rect(
    work_rect: tuple[int, int, int, int],
    slot: int,
    cols: int = 4,
    rows: int = 2,
) -> tuple[int, int, int, int] | None:
    """작업 영역 (left, top, right, bottom)에서 1부터 시작하는 slot 칸의 (x, y, w, h)를 계산한다.

    위 줄 1..cols, 다음 줄 cols+1..2*cols 순. 범위를 벗어나면 None.
    arrange(tile_windows)와 같은 정수 나눗셈 계산을 쓴다.
    """
    if cols <= 0 or rows <= 0 or slot < 1 or slot > cols * rows:
        return None
    left, top, right, bottom = work_rect
    if right <= left or bottom <= top:
        return None
    w, h = (right - left) // cols, (bottom - top) // rows
    if w <= 0 or h <= 0:
        return None
    r, c = divmod(slot - 1, cols)
    return (left + c * w, top + r * h, w, h)


def compensate_frame(
    target_rect: tuple[int, int, int, int],
    window_rect: tuple[int, int, int, int],
    frame_rect: tuple[int, int, int, int] | None,
) -> tuple[int, int, int, int]:
    """Windows 10/11 의 보이지 않는 테두리(DWM 그림자 여백)를 보정한 SetWindowPos 좌표를 돌려준다."""
    x, y, w, h = target_rect
    if not frame_rect or frame_rect[2] <= frame_rect[0] or frame_rect[3] <= frame_rect[1]:
        return target_rect
    wl, wt, wr, wb = window_rect
    fl, ft, fr, fb = frame_rect
    dl, dt = fl - wl, ft - wt
    dr, db = wr - fr, wb - fb
    return (x - dl, y - dt, w + dl + dr, h + dt + db)


def monitor_work_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """창이 있는 모니터의 작업 영역(작업 표시줄·AppBar 를 뺀 rcWork)."""
    monitor = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
    if not monitor:
        return None
    info = win32api.GetMonitorInfo(monitor)
    return tuple(info["Work"])


def foreground_window() -> int | None:
    """지금 맨 앞 창(최상위 루트 창) 핸들. 바탕화면·작업표시줄은 제외."""
    fg = win32gui.GetForegroundWindow()
    if not fg:
        return None
    hwnd = win32gui.GetAncestor(fg, win32con.GA_ROOT) or fg
    if not win32gui.IsWindow(hwnd):
        return None
    try:
        if win32gui.GetClassName(hwnd) in IGNORED_CLASSES:
            return None
    except Exception:
        pass
    return hwnd


def move_window_to_slot(hwnd: int, slot: int, grid: str | None = DEFAULT_GRID) -> bool:
    """창(hwnd)을 slot(1~8) 칸으로 옮기거나, slot==0 이면 최대화/되돌리기를 전환한다."""
    if not hwnd or not win32gui.IsWindow(hwnd):
        return False
    user32 = ctypes.windll.user32
    if slot == 0:
        action = win32con.SW_RESTORE if user32.IsZoomed(hwnd) else win32con.SW_MAXIMIZE
        win32gui.ShowWindow(hwnd, action)
        return True
    cols, rows = parse_grid(grid)
    work = monitor_work_rect(hwnd)
    if not work:
        return False
    rect = slot_rect(work, slot, cols, rows)
    if rect is None:
        return False
    if win32gui.IsIconic(hwnd) or user32.IsZoomed(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE if win32gui.IsIconic(hwnd) else win32con.SW_RESTORE)
        if user32.IsZoomed(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.15)
    win_rect = win32gui.GetWindowRect(hwnd)
    frame = ctypes.wintypes.RECT()
    hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(frame), ctypes.sizeof(frame)
    )
    frame_rect = (frame.left, frame.top, frame.right, frame.bottom) if hr == 0 else None
    x, y, w, h = compensate_frame(rect, win_rect, frame_rect)
    win32gui.SetWindowPos(hwnd, 0, x, y, w, h, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    return True


def move_foreground_to_slot(slot: int, grid: str | None = DEFAULT_GRID) -> bool:
    """지금 맨 앞 창을 지정한 칸(1~8)으로 옮기거나, slot==0 이면 최대화/되돌리기."""
    hwnd = foreground_window()
    if not hwnd:
        return False
    return move_window_to_slot(hwnd, slot, grid)
