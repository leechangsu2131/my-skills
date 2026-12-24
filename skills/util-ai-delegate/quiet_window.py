"""로그인·메일 창을 선생님 화면을 가리지 않고 다룬다 (ISSUE-120, 교사 12-25 "로그인할 때 창 안가리고 조용히").

Chrome 은 가려진 창의 내용을 안 그려 접근성으로 못 읽는다. 그래서 전에는 창을 앞으로 꺼냈다.
여기서는 util-chrome-profiles 의 quiet_view(맨 위에 두되 점 하나로 잘라 둠, 그쪽 ISSUE-209)를 빌려 쓴다.
- catch: 곧 뜰 창을 잡아 쓰던 창으로 되돌리고 안 보이게 / draw: 안 보이게 그리게 / reveal: 사람이 할 일이 있을 때 앞으로
- 그사이 사람이 그 창을 고르면(작업 표시줄 등) 바로 원래 모양으로 되돌린다.
**잘린 창에 마우스 클릭을 하면 그 자리의 다른 창이 눌린다** — 클릭하기 전에 꼭 reveal.
pywin32 가 없는 PC 면 qv 가 None 이라 draw 가 False → 부르는 쪽이 전처럼 앞으로 꺼낸다.
"""
from __future__ import annotations

import atexit
import ctypes
import sys
import threading
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "util-chrome-profiles"))
try:
    import quiet_view as qv
    import win32con
    import win32gui
except ImportError:
    qv = None

_settling: set[int] = set()   # 막 떠서 앞뒤로 오가는 중 — 사람이 고른 것으로 치지 않는다
_mine: set[int] = set()       # 우리가 안 보이게 둔 적 있는 창
_released: set[int] = set()   # 사람에게 넘긴 창 — 다시 숨기지 않는다
_guard = None


def bring_front(hwnd):
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)   # SW_RESTORE
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    fg = u.GetForegroundWindow()
    fg_thread = u.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(fg_thread and fg_thread != me and u.AttachThreadInput(me, fg_thread, True))
    try:
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
    finally:
        if attached:
            u.AttachThreadInput(me, fg_thread, False)


def _chrome_hwnds():
    out = []

    def cb(h, _):
        if (win32gui.IsWindowVisible(h) and win32gui.GetClassName(h).startswith("Chrome_WidgetWin")
                and not win32gui.GetWindow(h, win32con.GW_OWNER)):
            out.append(h)
    win32gui.EnumWindows(cb, None)
    return out


def _watch_people():
    while True:
        time.sleep(0.1)
        try:
            fg = win32gui.GetForegroundWindow()
            if fg in qv._shown and fg not in _settling:
                qv.hide(fg)
        except Exception:
            pass


def draw(hwnd):
    """앞으로 안 꺼내고 그리게 한다. 못 하면 False(부르는 쪽이 앞으로 꺼냄)."""
    global _guard
    if qv is None:
        return False
    if hwnd in _released:
        return True
    if hwnd in qv._shown:
        if qv.marked(hwnd):
            return True
        qv.hide(hwnd)   # 크롬 프로필 매니저가 처음 본 창이라 모양을 되돌려 놓았다(sweep) → 다시
    if win32gui.GetForegroundWindow() == hwnd:
        return True
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
    if not qv.show(hwnd):
        return False
    _mine.add(hwnd)
    if _guard is None:
        _guard = threading.Thread(target=_watch_people, daemon=True)
        _guard.start()
    time.sleep(0.3)
    qv.nudge(hwnd)
    return True


def keep(hwnd):
    """읽기 전에 — 매니저가 모양을 되돌렸거나 사람이 보고 간 우리 창을 다시 그리게. 안 그러면 가려진 채 옛 화면만 읽힌다."""
    if hwnd in _mine:
        draw(hwnd)


def reveal(hwnd):
    """사람이 볼 창 — 원래 모양으로 앞에."""
    _released.add(hwnd)
    if qv is not None:
        qv.hide(hwnd)
    bring_front(hwnd)


def restore_all():
    """잘라 둔 창을 모두 원래 모양으로. 점으로 남으면 사람이 못 쓴다."""
    for hwnd in list(qv._shown) if qv is not None else ():
        qv.hide(hwnd)


atexit.register(restore_all)


class catch:
    """창을 열기 **전에** 만든다. match(창) 인 첫 새 창을 잡아 안 보이게 둔다 — found 에 그 창."""

    def __init__(self, match, seconds=20.0):
        self.found = []
        self._thread = None
        if qv is None:
            return
        before = set(_chrome_hwnds())
        self._thread = threading.Thread(target=self._run, args=(match, before, win32gui.GetForegroundWindow(), seconds), daemon=True)
        self._thread.start()

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)
        return self.found

    def _run(self, match, before, front, seconds):
        import pythoncom
        pythoncom.CoInitialize()   # 앱 ID 읽기(속성 저장소)에 필요
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            fg = win32gui.GetForegroundWindow()
            new = [h for h in _chrome_hwnds() if h not in before]
            if fg and fg not in new:
                front = fg   # 선생님이 지금 쓰는 창
            hit = next((h for h in new if match(h)), None)
            if hit:
                self._settle(hit, front)
                self.found.append(hit)
                return
            time.sleep(0.03)

    @staticmethod
    def _settle(hwnd, front):
        """막 뜬 Chrome 은 한 번 더 앞으로 올 수 있어 1초 지켜본다."""
        _settling.add(hwnd)
        try:
            for _ in range(10):
                if win32gui.GetForegroundWindow() == hwnd and front and win32gui.IsWindow(front):
                    bring_front(front)
                if win32gui.GetForegroundWindow() != hwnd:
                    draw(hwnd)
                time.sleep(0.1)
        except Exception:
            pass   # 그사이 닫힌 창
        finally:
            _settling.discard(hwnd)
