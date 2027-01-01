"""제미나이 웹에 말해 둔 것을 조용히 읽어 온다 (ISSUE-010) — `intake.py gemini` 가 쓴다.

선생님이 쓰는 Chrome 프로필로 새 창 하나를 맨 뒤에 열고, 왼쪽 최근 대화를 위(최근)에서부터 읽다가 새로 한 말이 없는 대화를
만나면 멈춘다. 창은 앞에 두지 않는다: 저절로 앞에 오면 곧바로 쓰던 창으로 되돌리고(guard), 그리기는 quiet_view(ISSUE-209).
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = "https://gemini.google.com/app"
SAID, ANSWER = "말씀하신 내용", "Gemini의 응답"
CHAT = re.compile(r"gemini\.google\.com/app/([0-9a-f]{12,})")
MAX_CHATS = 12
IDLE, IDLE_WAIT = 20, 1800   # 예약 실행: 손을 20초 뗐을 때 시작, 최대 30분 기다림(크롬 매니저 QUIET_IDLE 과 같게)


def user_turns(items: list[tuple[str, str]]) -> list[str]:
    """화면 글(종류, 글) → 선생님이 한 말들. '말씀하신 내용 …' 제목과 'Gemini의 응답' 제목 사이의 본문."""
    turns, cur = [], None
    for kind, name in [*items, ("HeadingControl", ANSWER)]:
        name = name.strip()
        if name.startswith((SAID, ANSWER)):
            if cur:
                turns.append("\n".join(cur))
            cur = [] if name.startswith(SAID) else None
        elif cur is not None and kind == "TextControl" and len(name) > 1 and name not in cur:
            cur.append(name)
    return turns


def mark(turn: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", "", turn).encode()).hexdigest()[:12]


def fresh_chats(chats, read, known: dict, log=print) -> list[dict]:
    """최근 대화 목록 [(번호, 제목)] 을 위에서부터 read(번호) → 한 말들. 새로 한 말이 없는 대화를 만나면 멈춘다.
    known: 번호 → 읽은 말 표시들(None = 예전 대화라 안 읽음). 읽은 것은 known 에 더한다.
    못 읽은 대화는 known['_retry'] 에 적어 두고, 다음에는 멈춘 곳보다 아래에 있어도 찾아 읽는다(ISSUE-016)."""
    retry = known.pop("_retry", [])
    listed = {cid for cid, _ in chats}
    failed = [cid for cid in retry if cid not in listed]   # 목록에 안 보이면 계속 들고 있는다
    out, stopped = [], False
    for n, (cid, title) in enumerate(chats):
        if cid not in retry and (stopped or n >= MAX_CHATS):
            continue
        turns = read(cid)
        if not turns:
            log(f"  못 읽음: {title}")   # 표시하지 않고 적어 두어 다음에 다시 읽는다
            failed.append(cid)
            continue
        old = known.get(cid, [])
        new = turns[-1:] if old is None else [t for t in turns if mark(t) not in old]   # 예전 대화를 이어 쓴 것은 마지막 말만
        known[cid] = [mark(t) for t in turns]
        if not new:
            stopped = True
            continue
        out.append({"id": cid, "title": title, "turns": new})
    if failed:
        known["_retry"] = failed
    return out


def idle_seconds() -> float:
    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    info = Info(ctypes.sizeof(Info))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000


def wait_idle(log=print) -> None:
    end = time.monotonic() + IDLE_WAIT
    while idle_seconds() < IDLE:
        if time.monotonic() > end:
            log("  30분 동안 계속 쓰셔서 이번엔 안 엶 — 다음 예약 때")
            raise SystemExit(0)
        time.sleep(2)


class QuietGemini:
    """맨 뒤에 연 제미나이 창 하나. with 로 쓰고, 끝나면 이 창만 닫는다."""

    def __init__(self, profile: str = "Default"):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "util-chrome-profiles"))
        import quiet_view
        import uia_fast
        import uiautomation as auto
        import win32con
        import win32gui
        self.quiet, self.fast, self.auto, self.con, self.gui = quiet_view, uia_fast, auto, win32con, win32gui
        self.profile, self.hwnd, self.stolen, self._stop = profile, 0, 0, False

    def _windows(self) -> set[int]:
        found: set[int] = set()
        self.gui.EnumWindows(lambda h, _: found.add(h) if self.gui.IsWindowVisible(h)
                             and self.gui.GetClassName(h).startswith("Chrome_WidgetWin") else None, None)
        return found

    def _ours(self, h: int) -> bool:   # 그사이 선생님이 새로 연 다른 창을 잡지 않게 제목까지 본다
        return h not in self._before and "Gemini" in self.gui.GetWindowText(h)

    def _to_back(self) -> None:
        c = self.con
        self.gui.SetWindowPos(self.hwnd, c.HWND_BOTTOM, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE | c.SWP_NOACTIVATE)

    def _give_back(self, front: int, now: int) -> None:
        """쓰던 창을 다시 앞으로 — 입력 스레드를 잠깐 이어야 Windows 가 허락한다(chrome_profiles.activate 와 같은 방법)."""
        user32, me = ctypes.windll.user32, ctypes.windll.kernel32.GetCurrentThreadId()
        thread = user32.GetWindowThreadProcessId(ctypes.c_void_p(now), None)
        joined = thread and thread != me and user32.AttachThreadInput(me, thread, True)
        try:
            user32.SetForegroundWindow(ctypes.c_void_p(front))
        finally:
            if joined:
                user32.AttachThreadInput(me, thread, False)

    def _guard(self) -> None:
        front = self.gui.GetForegroundWindow()
        while not self._stop:
            try:
                now = self.gui.GetForegroundWindow()
                if now and not self.hwnd and self._ours(now):
                    self.hwnd = now
                fresh = now and now not in self._before and self.gui.GetClassName(now).startswith("Chrome_WidgetWin")
                if now and (now == self.hwnd or (fresh and not self.hwnd)):   # 막 뜬 창은 아직 제목이 없다 — '쓰던 창'으로 기억하면 되돌릴 때마다 이 창을 부른다(12-24 21번)
                    self.stolen += 1
                    self._give_back(front, now)
                    if self.hwnd and self.gui.GetForegroundWindow() == self.hwnd:   # 못 되돌렸으면 접었다 뒤에서 다시 편다
                        self.gui.ShowWindow(self.hwnd, self.con.SW_SHOWMINNOACTIVE)
                        time.sleep(0.05)
                        self.gui.ShowWindow(self.hwnd, self.con.SW_SHOWNOACTIVATE)
                    if self.hwnd:
                        self._to_back()
                elif now:
                    front = now
            except Exception:
                pass
            time.sleep(0.03)

    def __enter__(self):
        chrome = next((p for p in (Path(os.environ.get(v, "")) / "Google/Chrome/Application/chrome.exe"
                                   for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")) if p.is_file()), None)
        if not chrome:
            raise RuntimeError("Chrome 을 못 찾음")
        self._before = self._windows()
        threading.Thread(target=self._guard, daemon=True).start()
        subprocess.Popen([str(chrome), f"--profile-directory={self.profile}", "--new-window", HOME])
        end = time.monotonic() + 20
        while time.monotonic() < end and not self.hwnd:
            self.hwnd = next((h for h in self._windows() if self._ours(h)), 0)
            time.sleep(0.03)
        if not self.hwnd:
            self._stop = True
            raise RuntimeError("제미나이 창이 안 열림")
        self._to_back()
        return self

    def __exit__(self, *_):
        try:
            if self._ours(self.hwnd):
                self.auto.ControlFromHandle(self.hwnd).GetWindowPattern().Close()
                time.sleep(0.5)
        finally:
            self._stop = True

    def _controls(self) -> list:
        try:
            return self.fast.read_controls(self.auto.ControlFromHandle(self.hwnd))
        except Exception:   # 읽는 사이 화면이 바뀜
            return []

    def _wait(self, done, seconds: float) -> list:
        """창을 안 보이게 그리게 해 두고 done 이 참일 때까지 읽는다. quiet_view 는 창이 접혀 있거나 작은 창이 딸려 있으면
        바로 None 을 주고, 깨우는 신호(nudge)는 한 번뿐이라 페이지가 준비되기 전이면 헛나간다(목록 0개, 12-24) → 3초씩 끊어 다시."""
        end, ok = time.monotonic() + seconds, [False]

        def check(cs) -> bool:   # done 은 읽을 때마다 한 번만 부른다(두 번 이어 같은지 세는 done 이 있다)
            ok[0] = done(cs)
            return ok[0]
        while True:
            got = self.quiet.read(self.hwnd, self._controls, check, seconds=3)
            if ok[0] or time.monotonic() >= end:
                return (got or []) if ok[0] else []   # 덜 나온 글은 쓰지 않는다 — 다음에 다시 읽는다
            time.sleep(0.3)

    def _links(self, controls) -> list[tuple[str, str, object]]:
        out = []
        for c in controls:
            if c.ControlTypeName == "HyperlinkControl":
                m = CHAT.search(str(c.Element.GetCachedPropertyValue(self.fast.VALUE) or ""))
                if m and m.group(1) not in [x[0] for x in out]:
                    out.append((m.group(1), c.Name.strip(), c))
        return out

    def chats(self) -> list[tuple[str, str]]:
        cs = self._wait(lambda c: len(self._links(c)) > 3, 25)
        return [(i, t) for i, t, _ in self._links(cs)]

    def read(self, cid: str) -> list[str]:
        link = next((c for i, _, c in self._links(self._controls()) if i == cid), None)
        if link is None:
            return []
        before = user_turns([(c.ControlTypeName, c.Name) for c in self._controls()])
        self.quiet.show(self.hwnd)   # 누르면 Chrome 이 이 창을 앞으로 부른다 — 먼저 1픽셀로 줄여 두면 화면은 안 가린다(_wait 가 되돌림)
        link.GetPattern(self.auto.PatternId.InvokePattern).Invoke()
        last: list = [None]

        def turns(cs):
            return user_turns([(c.ControlTypeName, c.Name) for c in cs])

        def done(cs):   # 앞 대화가 아니고, 두 번 이어 같으면 다 나온 것
            now = turns(cs or [])
            ok = bool(now) and now != before and now == last[0]
            last[0] = now
            return ok
        got = turns(self._wait(done, 15))
        return [] if got == before else got
