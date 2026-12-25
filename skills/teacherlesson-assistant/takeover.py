"""수업 비서를 켤 때 이미 켜져 있던 것을 정리하고 새것 하나만 남긴다 (ISSUE-061, 교사 "자동으로 다 꺼지고 알맞은거 켜지지").

윈도우에서는 같은 포트에 서버가 둘 켜져도 오류가 안 나고, 화면은 계속 먼저 켜진 옛 서버에 붙는다. 그래서 켜기 전에
그 포트를 쥔 것이 수업 비서면 끈다. 녹음 중이면 끄지 않고 켜져 있는 것을 그대로 쓴다.
함께 켜진 다른 것(쪽지 저장·수업 준비)은 같은 bat 의 자식이라도 건드리지 않는다.
"""
from __future__ import annotations

import json
import pathlib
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


def take_over(port: int, data: pathlib.Path) -> str:
    """'start' = 켜도 됨 · 'keep' = 켜져 있는 것을 그대로 · 'busy' = 다른 프로그램이 포트를 씀 · 'stuck' = 옛것이 안 꺼짐."""
    import psutil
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
    if not pids or (name and not name.startswith("LessonAssistant")):
        return "busy"
    if recording(info, data, time.time()):
        return "keep"
    _stop(pids)
    for _ in range(50):
        if not _owner(port):
            print("켜져 있던 옛 수업 비서를 끄고 새로 켜요.")
            return "start"
        time.sleep(0.1)
    return "stuck"
