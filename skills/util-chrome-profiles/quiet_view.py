"""가려진 브라우저 창을 앞으로 꺼내지 않고 다시 그리게 한다 (ISSUE-209).

Chrome 은 다른 창에 완전히 가려진 창을 그리지 않아, 끝난 답도 '답하는 중'으로 남는다(ISSUE-061). 그래서 전에는 창을 잠깐
앞으로 꺼냈는데 선생님 화면을 가렸다. 여기서는 창을 맨 위로 올리되 창 모양을 화면 맨 윗줄의 점 하나(1픽셀)로 잘라 둔다 — Chrome 은 보이는
창으로 여겨 정상으로 그리고(12-24 실측: 가림 0번 → 1.5초에 91번), 눈에 띄지 않고, 키보드 초점도 안 옮긴다.
거의 투명하게 만드는 방법은 안 통했고(hidden 그대로), 창마다 첫 번째는 Chrome 이 못 알아채
0.3초 뒤 한 번 더 올려 줘야 했다(nudge — 새 Chrome 5개로 잼, 틀 다시 그리기·이벤트 알림·모양 바꾸기로는 안 됨).
자른 창에는 표시(PROP)를 달아, 매니저가 도중에 꺼져도 다음에 켤 때 sweep 이 되돌린다.
"""
from __future__ import annotations

import ctypes
import threading
import time

import win32api
import win32con
import win32gui

PROP = "MySkills.QuietView"
_FLAGS = win32con.SWP_NOACTIVATE | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
_user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
_user32.GetPropW.restype = ctypes.c_void_p
_user32.RemovePropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
_user32.RemovePropW.restype = ctypes.c_void_p
_user32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
_user32.GetWindowRgnBox.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

_LOCK = threading.RLock()
_shown: dict[int, int] = {}   # 창 → 바로 위에 있던 보통 창(0 = 없음)


def _topmost(hwnd: int) -> bool:
    return bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)


def _above(hwnd: int) -> int:
    """되돌릴 자리 — 바로 위의 보이는 보통 창(늘 맨 위인 창 뒤에 넣으면 이 창도 늘 맨 위가 된다)."""
    h = hwnd
    for _ in range(2000):
        h = win32gui.GetWindow(h, win32con.GW_HWNDPREV)
        if not h:
            return 0
        if win32gui.IsWindowVisible(h) and not _topmost(h) and win32gui.GetWindow(h, win32con.GW_OWNER) != hwnd:
            return h
    return 0


def _dot(hwnd: int) -> tuple[int, int, int, int]:
    """화면 맨 윗줄에 걸리는 창 안 1픽셀(창 안 좌표). 최대화한 창은 위·왼쪽 8픽셀이 화면 밖이라 그만큼 안으로."""
    left, top, right, _bottom = win32gui.GetWindowRect(hwnd)
    mon = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))["Monitor"]
    x = max(left, mon[0]) + min(300, max(1, (min(right, mon[2]) - max(left, mon[0])) // 2)) - left
    y = max(top, mon[1]) - top
    return x, y, x + 1, y + 1


def _has_popup(hwnd: int) -> bool:
    """이 창에 딸린 보이는 작은 창(복원·번역 말풍선 등)이 있나 — 창을 올리면 함께 올라와 선생님 화면에 보인다."""
    found: list[int] = []

    def cb(h, _):
        if win32gui.GetWindow(h, win32con.GW_OWNER) == hwnd and win32gui.IsWindowVisible(h):
            found.append(h)
    win32gui.EnumWindows(cb, None)
    return bool(found)


def show(hwnd: int) -> bool:
    """안 보이게 '보이는 창'으로. 앞 창이거나 이미 늘 맨 위인 창은 건드릴 것이 없어 그대로 True. 못 하면 False(창은 원래대로)."""
    with _LOCK:
        try:
            if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):
                return False
            if hwnd in _shown or win32gui.GetForegroundWindow() == hwnd or _topmost(hwnd):
                return True
            if _user32.GetWindowRgnBox(hwnd, (ctypes.c_long * 4)()):   # 이미 모양을 자른 창 — 되돌릴 모양을 모른다
                return False
            if _has_popup(hwnd):
                return False
            above = _above(hwnd)
            if not _user32.SetPropW(hwnd, PROP, 1):
                return False
            _shown[hwnd] = above
            win32gui.SetWindowRgn(hwnd, win32gui.CreateRectRgnIndirect(_dot(hwnd)), True)   # 자르기 먼저 — 순서가 바뀌면 번쩍인다
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, _FLAGS)
            return True
        except Exception:
            hide(hwnd)
            return False


def nudge(hwnd: int) -> None:
    """show 뒤 0.3초쯤에 한 번 — 창마다 첫 번째는 이것이 있어야 Chrome 이 그리기 시작한다."""
    with _LOCK:
        if hwnd not in _shown or win32gui.GetForegroundWindow() == hwnd:
            return
        try:
            win32gui.SetWindowRgn(hwnd, win32gui.CreateRectRgnIndirect(_dot(hwnd)), True)
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, _FLAGS)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, _FLAGS)
        except Exception:
            hide(hwnd)


def hide(hwnd: int) -> None:
    """원래 자리·원래 모양으로. 그사이 사람이 그 창을 골랐으면 앞에 둔 채 모양만 되돌린다."""
    with _LOCK:
        above = _shown.pop(hwnd, None)
        if above is None and not marked(hwnd):
            return
        for step in (lambda: _put_back(hwnd, above or 0),
                     lambda: _user32.SetWindowRgn(hwnd, None, True),   # 모양은 자리를 되돌린 뒤에
                     lambda: _user32.RemovePropW(hwnd, PROP)):
            try:
                step()
            except Exception:   # 하나가 안 돼도 나머지는 되돌린다
                pass


def _put_back(hwnd: int, above: int) -> None:
    win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, _FLAGS)
    if win32gui.GetForegroundWindow() == hwnd:
        return
    after = above if above and win32gui.IsWindow(above) and not _topmost(above) else win32con.HWND_BOTTOM
    win32gui.SetWindowPos(hwnd, after, 0, 0, 0, 0, _FLAGS)


def marked(hwnd: int) -> bool:
    return bool(_user32.GetPropW(hwnd, PROP))


def sweep(hwnds) -> list[int]:
    """앞 매니저가 도중에 꺼져 잘린 채 남은 창을 되돌린다."""
    left = [h for h in hwnds if h not in _shown and marked(h)]
    for hwnd in left:
        hide(hwnd)
    return left


def read(hwnd: int, reader, done, seconds: float = 4.0, pump=None):
    """안 보이게 그리게 해 두고 done(결과) 가 참일 때까지 reader() 를 되풀이한다. 마지막 결과(못 하면 None).
    뒤 스레드에서 부르면 화면이 안 멈춘다. 그사이 사람이 그 창을 고르면 바로 모양을 되돌리고 계속 읽는다."""
    if not show(hwnd):
        return None
    result = None
    try:
        end = time.monotonic() + seconds
        ticks = 0
        while True:
            for _ in range(5):
                time.sleep(0.1)
                ticks += 1
                if ticks == 3:
                    nudge(hwnd)
                if pump:
                    pump()
                if win32gui.GetForegroundWindow() == hwnd:
                    hide(hwnd)
            result = reader()
            if done(result) or time.monotonic() >= end:
                return result
    finally:
        hide(hwnd)
