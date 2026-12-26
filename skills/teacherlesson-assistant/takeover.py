"""수업 비서를 켤 때 이미 켜져 있던 것을 정리하고 새것 하나만 남긴다 (ISSUE-061, 교사 "자동으로 다 꺼지고 알맞은거 켜지지").

윈도우에서는 같은 포트에 서버가 둘 켜져도 오류가 안 나고, 화면은 계속 먼저 켜진 옛 서버에 붙는다. 그래서 켜기 전에
그 포트를 쥔 것이 수업 비서면 끈다. 녹음 중이거나 이미 새 판이 잘 돌고 있으면 끄지 않고 그대로 쓴다.
켜는 동안은 StartLock 으로 한 번에 하나만 — 거의 동시에 두 번 눌러도 서버는 하나(ISSUE-064).
함께 켜진 다른 것(쪽지 저장·수업 준비)은 같은 bat 의 자식이라도 건드리지 않는다.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import time
import urllib.error
import urllib.request

SCRIPT = "assistant_server.py"
BAT = "실행_수업비서.bat"
REC_QUIET_S = 90.0


def _get(url: str, timeout: float = 3.0):
    """(서버 이름, 글). 답이 없으면 ("", "")."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.headers.get("Server", ""), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:   # 옛 판은 /api/version 을 몰라 404 — 그래도 이름은 준다
        return exc.headers.get("Server", ""), ""
    except (OSError, ValueError):
        return "", ""


def recording(info: dict, data: pathlib.Path, now: float) -> bool:
    """녹음 중인가 — 새 판은 물어보고, 옛 판은 방금 자란 녹음 파일로 본다."""
    if info.get("blocker") == "녹음 중":
        return True
    for path in pathlib.Path(data).rglob("*"):
        try:
            if path.suffix in (".webm", ".mp4") and now - path.stat().st_mtime < REC_QUIET_S:
                return True
        except OSError:
            pass
    return False


def targets(owner: int, look, mine: set[int]) -> list[int]:
    """포트 주인(owner)에서 위로: 수업 비서 python 들과 그 bat 창. look(pid) = (부모, 이름, 명령줄) 또는 None. 위에서부터."""
    out, pid = [], owner
    while pid not in mine and pid not in out:
        found = look(pid)
        if not found:
            break
        parent, name, cmd = found
        ours = (name.lower().startswith("python") and SCRIPT in cmd) or (name.lower() == "cmd.exe" and BAT in cmd)
        if not ours:
            break
        out.append(pid)
        pid = parent
    return out[::-1]


def _look(pid: int):
    """그 프로세스 하나만 읽는다 — 모두 훑으면 17초 걸린다."""
    import psutil
    try:
        p = psutil.Process(pid)
        return p.ppid(), p.name(), " ".join(p.cmdline())
    except (psutil.Error, OSError):
        return None


def _owner(port: int) -> int:
    import psutil
    return next((c.pid or 0 for c in psutil.net_connections("tcp")
                 if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port), 0)


def _stop(pids: list[int]) -> None:
    import psutil
    procs = []
    for pid in pids:
        try:
            p = psutil.Process(pid)
            p.terminate()
            procs.append(p)
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=5)


class StartLock:
    """켜는 과정을 PC 에서 한 번에 하나만(윈도우 이름 있는 뮤텍스, 포트마다). 쥔 프로세스가 죽으면 저절로 풀린다.
    timeout 안에 못 얻으면 held=False 인 채 넘어간다(그때 다시 보면 된다). 얻은 스레드에서 release 한다."""

    def __init__(self, port: int, timeout: float = 30.0):
        self.held, self._handle = False, None
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32")
        k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateMutexW.restype = wintypes.HANDLE
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.ReleaseMutex.argtypes = k.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k = k
        self._handle = k.CreateMutexW(None, False, f"Local\\LessonAssistantStart-{int(port)}")
        if self._handle:   # 0 = 얻음, 0x80 = 쥔 쪽이 죽어서 얻음(WAIT_ABANDONED)
            self.held = k.WaitForSingleObject(self._handle, int(timeout * 1000)) in (0, 0x80)

    def release(self) -> None:
        if not self._handle:
            return
        if self.held:
            self._k.ReleaseMutex(self._handle)
        self._k.CloseHandle(self._handle)
        self.held, self._handle = False, None


def release_when_up(lock, port: int, limit: float = 30.0, clock=time.monotonic):
    """지켜보는 동안 부르는 함수: 새 서버가 답하기 시작하거나, 끝났거나(exited), limit 초가 지나면 잠금을 푼다."""
    end = clock() + limit

    def tick(exited: bool = False) -> None:
        if lock.held and (exited or clock() >= end
                          or _get(f"http://127.0.0.1:{port}/api/version", 1.0)[0].startswith("LessonAssistant")):
            lock.release()
    return tick


def verdict(name: str, info: dict, ours: bool, is_recording: bool) -> str:
    """포트를 쥔 것을 어떻게 할까: 'busy' 남의 프로그램 · 'keep-rec' 녹음 중 · 'keep-new' 이미 새 판 · 'replace' 끄고 새로."""
    if not ours or (name and not name.startswith("LessonAssistant")):
        return "busy"
    if is_recording:
        return "keep-rec"
    changed = info.get("changed")
    if name and info.get("boot") and info.get("supervised") and isinstance(changed, dict) and changed.get("server") == []:
        return "keep-new"
    return "replace"


KEEP_SAY = {"keep-rec": "녹음 중이라 켜져 있는 수업 비서를 그대로 써요.",
            "keep-new": "수업 비서가 이미 켜져 있어 그대로 써요."}


def _without_psutil(port: int) -> str:
    """psutil 을 못 깐 PC — 누가 포트를 쥐었는지 모르니 아무것도 끄지 않는다."""
    with socket.socket() as s:
        s.settimeout(1.0)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return "start"
    if not _get(f"http://127.0.0.1:{port}/api/version")[0].startswith("LessonAssistant"):
        return "busy"
    print("psutil 부품이 없어 끄지 못해, 켜져 있는 수업 비서를 그대로 써요.")
    return "keep"


def take_over(port: int, data: pathlib.Path) -> str:
    """'start' = 켜도 됨 · 'keep' = 켜져 있는 것을 그대로 · 'busy' = 다른 프로그램이 포트를 씀 · 'stuck' = 옛것이 안 꺼짐."""
    try:
        import psutil
    except ImportError:
        return _without_psutil(port)
    owner = _owner(port)
    if not owner:
        return "start"
    name, body = _get(f"http://127.0.0.1:{port}/api/version")
    try:
        info = json.loads(body) if body else {}
    except ValueError:
        info = {}
    me = psutil.Process()
    pids = targets(owner, _look, {me.pid, *(p.pid for p in me.parents())})
    what = verdict(name, info, bool(pids), recording(info, data, time.time()))
    if what == "busy":
        return "busy"
    if what in KEEP_SAY:
        print(KEEP_SAY[what])
        return "keep"
    _stop(pids)
    for _ in range(50):
        if not _owner(port):
            print("켜져 있던 옛 수업 비서를 끄고 새로 켜요.")
            return "start"
        time.sleep(0.1)
    return "stuck"
