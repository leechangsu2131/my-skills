"""대리 확인용 9222 Chrome 이 새로 띄우는 창을 선생님 화면 뒤에 두기(ISSUE-062).

    with quiet_windows(pid_of):
        subprocess.Popen(chrome …)

- 그 Chrome(pid)의 **새** 창만 맨 뒤로 보내고, 저절로 앞에 왔으면 쓰시던 창을 다시 앞으로 — 선생님 Chrome·이미 있던 나이스 창은 안 건드린다.
- 최소화하지 않는다: 최소화한 창은 화면을 안 그려 사진이 안 찍힌다.
- 기다리는 사이 선생님이 스스로 그 창을 고르면(마우스·키보드) 그대로 둔다. 되돌리기는 두 번까지만.
- 매니저 `_watch_quiet_launch`(크롬 프로필 ISSUE-202)와 같은 방식 — 공용 코드는 만들지 않으므로 필요한 만큼만 여기에.
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from typing import Callable

POLL = 0.05
SETTLE = 1.5     # 창이 뜬 뒤 이만큼 더 지켜본다(Chrome 이 늦게 앞으로 가져옴)
MAX_RETURN = 2


class Win:
    """쓰는 user32 만 — 시험에서는 대역으로 바꾼다."""

    def __init__(self) -> None:
        import ctypes
        import ctypes.wintypes as w
        self.c, self.w = ctypes, w
        u = self.u = ctypes.WinDLL("user32")
        self.k = ctypes.WinDLL("kernel32")
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.IsWindowVisible.argtypes = u.IsWindow.argtypes = u.SetForegroundWindow.argtypes = [w.HWND]
        u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
        u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        self.proto = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def pid(self, hwnd: int) -> int:
        p = self.w.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, self.c.byref(p))
        return p.value

    def windows(self) -> set[int]:
        """보이는 Chrome 창 모두(어느 Chrome 인지는 pid 로 가른다)."""
        out: set[int] = set()

        def each(h, _l):
            if self.u.IsWindowVisible(h):
                b = self.c.create_unicode_buffer(64)
                self.u.GetClassNameW(h, b, 64)
                if b.value == "Chrome_WidgetWin_1":
                    out.add(h)
            return True
        self.u.EnumWindows(self.proto(each), 0)
        return out

    def front(self) -> int:
        return self.u.GetForegroundWindow() or 0

    def to_back(self, hwnd: int) -> None:
        self.u.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # HWND_BOTTOM, 크기·자리 그대로, 활성화 안 함

    def bring(self, hwnd: int) -> None:
        """쓰시던 창을 다시 앞으로. 뒤에서 도는 프로그램은 바로 못 바꾸게 막혀 있어 앞 창 스레드에 잠깐 붙는다."""
        if not self.u.IsWindow(hwnd):
            return
        me = self.k.GetCurrentThreadId()
        other = self.u.GetWindowThreadProcessId(self.front(), None)
        joined = bool(other and other != me and self.u.AttachThreadInput(me, other, True))
        try:
            self.u.SetForegroundWindow(hwnd)
        finally:
            if joined:
                self.u.AttachThreadInput(me, other, False)

    def picked(self) -> bool:
        """바로 전 확인 뒤로 사람이 마우스 단추·Alt·Win 을 눌렀나."""
        return any([bool(self.u.GetAsyncKeyState(vk) & 0x8001) for vk in (0x01, 0x12, 0x5B, 0x5C)])   # 모두 읽어 비운다


class Keeper:
    def __init__(self, win, pid_of: Callable[[], int]) -> None:
        self.win, self.pid_of = win, pid_of
        self.before = win.windows()
        self.mine: set[int] = set()
        self.used = win.front()       # 쓰시던 창
        self.returned = 0
        self.seen_at = 0.0
        self.left_alone = False       # 사람이 골랐으면 그만
        win.picked()

    def tick(self, now: float) -> None:
        picked = self.win.picked()
        pid = self.pid_of() or 0
        if pid:
            for h in self.win.windows() - self.before - self.mine:
                if self.win.pid(h) == pid:
                    self.mine.add(h)
                    self.seen_at = now
                    self.win.to_back(h)
        front = self.win.front()
        if front not in self.mine:
            if front and (front in self.before or self.win.pid(front) != pid):   # 막 뜬 그 Chrome 창은 아님
                self.used = front     # 그사이 다른 창으로 옮겨 가셨으면 거기가 쓰시던 창
            return
        if self.left_alone or self.returned >= MAX_RETURN:
            return
        if picked:
            self.left_alone = True
            return
        self.returned += 1
        self.win.to_back(front)
        if self.used:
            self.win.bring(self.used)


@contextmanager
def quiet_windows(pid_of: Callable[[], int], win=None, settle: float = SETTLE):
    """이 안에서 그 Chrome 이 띄운 새 창을 뒤에 둔다. 윈도우가 아니거나 못 지켜봐도 하던 일은 그대로 한다."""
    if win is None and os.name != "nt":
        yield None
        return
    try:
        keeper = Keeper(win or Win(), pid_of)
    except Exception:
        yield None
        return
    stop = threading.Event()

    def watch() -> None:
        ended = 0.0
        while True:
            now = time.monotonic()
            try:
                keeper.tick(now)
            except Exception:
                return
            if stop.is_set():
                ended = ended or now   # 창이 떴으면 뜬 뒤 settle, 아직이면 그 두 배까지 기다린다
                if (keeper.mine and now - keeper.seen_at >= settle) or now - ended >= settle * 2:
                    return
            time.sleep(POLL)
    t = threading.Thread(target=watch, daemon=True)
    t.start()
    try:
        yield keeper
    finally:
        stop.set()
        t.join(settle * 2 + 1)
