"""새 판이면 수업 비서가 스스로 다시 켠다 (본보기: util-chrome-profiles/code_update.py).

켜 둔 서버는 저장소를 받아도 옛 판 그대로인데 web/ 파일은 요청마다 새로 읽혀, 화면만 새것이 되어
조용히 안 되는 일이 생긴다. 그래서
- `--open` 으로 켜면 '지켜보는 프로세스'(supervise)가 서버를 자식으로 돌리고, 자식이 75 로 끝나면 새 판으로 다시 돌린다.
- 서버(Updater)는 바뀐 파일, 새 판이 정말 켜지는지, 지금 다시 켜면 안 되는 까닭(녹음 등)을 화면에 알려 준다.
"""
from __future__ import annotations

import os
import pathlib
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse

FOLDER = pathlib.Path(__file__).resolve().parent
RESTART_CODE = 75
REC_QUIET_S = 90.0       # 마지막 녹음 조각(10초마다) 뒤 이만큼 지나야 녹음이 끝난 것으로 본다
EARLY_DEATH_S = 10.0
RETRY_WAIT_S = 5.0
_NOT_COUNTED = ("/api/version", "/api/restart")


def _is_code(path: pathlib.Path) -> bool:
    return path.suffix == ".py" and not path.name.startswith("test_") and path.name != "conftest.py"


def stamps(folder: pathlib.Path = FOLDER) -> dict[str, float]:
    """스킬 폴더 *.py(시험 빼고)와 web/* 의 수정 시각. 이름은 'a.py', 'web/b.js'."""
    folder = pathlib.Path(folder)
    files = [p for p in folder.glob("*.py") if _is_code(p)] + list((folder / "web").glob("*"))
    out = {}
    for path in files:
        try:
            if path.is_file():
                out[path.relative_to(folder).as_posix()] = path.stat().st_mtime
        except OSError:
            pass
    return out


def changed(start: dict[str, float], folder: pathlib.Path = FOLDER, now: dict[str, float] | None = None) -> dict[str, list[str]]:
    """켤 때(start)와 달라진 파일(바뀜·생김·없어짐). server = 다시 켜야 함, page = 새로고침이면 됨."""
    now = stamps(folder) if now is None else now
    names = sorted(n for n in set(start) | set(now) if start.get(n) != now.get(n))
    return {"server": [n for n in names if not n.startswith("web/")],
            "page": [n for n in names if n.startswith("web/")]}


def page_rev(now: dict[str, float]) -> str:
    return str(hash(tuple(sorted((n, t) for n, t in now.items() if n.startswith("web/")))))


def broken_files(folder: pathlib.Path = FOLDER) -> list[str]:
    bad = []
    for path in sorted(pathlib.Path(folder).glob("*.py")):
        if not _is_code(path):
            continue
        try:
            compile(path.read_bytes(), str(path), "exec")
        except (SyntaxError, ValueError, OSError):
            bad.append(path.name)
    return bad


def import_problem(folder: pathlib.Path = FOLDER) -> str:
    """새 판이 정말 켜지는지 따로 프로세스에서 불러 본다. 문제 없으면 ""."""
    try:
        r = subprocess.run([sys.executable, "-c", "import assistant_server"], cwd=folder, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=60,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return f"새 판을 시험해 보지 못했어요 ({type(exc).__name__})"
    if r.returncode == 0:
        return ""
    lines = (r.stderr or "").strip().splitlines()
    return "새 판이 켜지지 않아요: " + (lines[-1][:200] if lines else f"번호 {r.returncode}")


def check_code(folder: pathlib.Path = FOLDER) -> str:
    bad = broken_files(folder)
    return f"문법 오류 {', '.join(bad)}" if bad else import_problem(folder)


class Checker:
    """바뀐 것이 두 번 연달아 같고(받는 도중 아님) 새 판이 켜질 때만 ready. 시험 실행은 뒤에서, 같은 stamps 는 한 번만."""

    def __init__(self, folder=FOLDER, gap: float = 2.0, clock=time.monotonic, check=check_code):
        self.folder, self.gap, self.clock, self.check = folder, gap, clock, check
        self._lock = threading.Lock()
        self._seen = (None, 0.0)
        self._done: dict[tuple, str] = {}
        self._running: set[tuple] = set()

    def ready(self, start: dict[str, float], now: dict[str, float]) -> tuple[bool, str]:
        diff = changed(start, self.folder, now)
        if not diff["server"] and not diff["page"]:
            return False, ""
        key = tuple(sorted(now.items()))
        with self._lock:
            if self._seen[0] != key:
                self._seen = (key, self.clock())
                return False, ""
            if self.clock() - self._seen[1] < self.gap:
                return False, ""
            if not diff["server"]:
                return True, ""
            if key in self._done:
                return not self._done[key], self._done[key]
            if key not in self._running:
                self._running.add(key)
                threading.Thread(target=self._run, args=(key,), daemon=True).start()
        return False, ""

    def _run(self, key: tuple) -> None:
        try:
            problem = self.check(self.folder)
        except Exception as exc:  # noqa: BLE001  (확인하다 죽으면 '못 켠다'로)
            problem = f"새 판을 확인하지 못했어요 ({type(exc).__name__})"
        with self._lock:
            self._done[key] = problem
            self._running.discard(key)

    def verify_now(self, now: dict[str, float]) -> str:
        key = tuple(sorted(now.items()))
        problem = self.check(self.folder)
        with self._lock:
            self._done[key] = problem
        return problem


def blocker(rec_at: float | None, now: float, phone_active: bool, busy: int, preparing: bool = False) -> str:
    """지금 다시 켜면 안 되는 까닭. 없으면 ""."""
    if rec_at is not None and now - rec_at < REC_QUIET_S:
        return "녹음 중"
    if phone_active:
        return "휴대폰 사진 받는 중"
    if busy > 0 or preparing:
        return "하던 일 마무리 중"
    return ""


class Updater:
    """서버 한 번 켜진 동안의 상태: boot, 켤 때 stamps, 처리 중인 요청 수, 마지막 녹음 조각 시각."""

    def __init__(self, folder=FOLDER, supervised: bool = False, phone_active=lambda: False,
                 preparing=lambda: False, clock=time.monotonic, checker: Checker | None = None):
        self.folder, self.supervised, self.clock = folder, supervised, clock
        self.phone_active, self.preparing = phone_active, preparing
        self.boot = secrets.token_hex(8)
        self.start = stamps(folder)
        self.checker = checker or Checker(folder, clock=clock)
        self.restarting = False
        self.rec_at: float | None = None
        self.busy = 0
        self._lock = threading.Lock()

    def enter(self, path: str) -> bool:
        path = urllib.parse.urlsplit(path).path
        if path in _NOT_COUNTED:
            return False
        with self._lock:
            if path == "/api/rec":
                self.rec_at = self.clock()
            self.busy += 1
        return True

    def leave(self) -> None:
        with self._lock:
            self.busy -= 1

    def blocker(self) -> str:
        def safe(fn):
            try:
                return bool(fn())
            except Exception:  # noqa: BLE001
                return False
        return blocker(self.rec_at, self.clock(), safe(self.phone_active), self.busy, safe(self.preparing))

    def version(self) -> dict:
        now = stamps(self.folder)
        ready, problem = self.checker.ready(self.start, now)
        return {"boot": self.boot, "changed": changed(self.start, self.folder, now), "page_rev": page_rev(now),
                "ready": ready, "problem": problem, "blocker": self.blocker(), "supervised": self.supervised}

    def restart(self, force: bool = False) -> dict:
        def no(message):
            return {"status": "error", "message": message}
        if not self.supervised:
            return no("저절로 다시 켤 수 없어요. 창을 닫고 다시 켜 주세요.")
        why = self.blocker()
        if why == "녹음 중":
            return no("녹음 중이라 다시 켜지 않았어요. 수업을 마친 뒤 눌러 주세요.")
        if why and not force:
            return no(f"{why}이라 잠시 뒤에 다시 켤게요.")
        now = stamps(self.folder)
        if changed(self.start, self.folder, now)["server"]:
            problem = self.checker.verify_now(now)
            if problem:
                return no(f"새 판에 문제가 있어 그대로 뒀어요 — {problem}")
        self.restarting = True
        return {"status": "success"}

    def drain(self, timeout: float = 10.0) -> None:
        """끝내기 전에 처리 중인 요청(저장 등)을 잠깐 기다린다."""
        end = time.monotonic() + timeout
        while self.busy > 0 and time.monotonic() < end:
            time.sleep(0.05)


class Tracked:
    """요청 처리 클래스에 섞어 처리 중인 요청을 센다(아무것도 안 보낸 빈 연결은 안 셈)."""

    updater: Updater
    _counted = False

    def parse_request(self):
        ok = super().parse_request()
        if ok:
            self._counted = self.updater.enter(self.path)
        return ok

    def handle_one_request(self):
        try:
            super().handle_one_request()
        finally:
            if self._counted:
                self._counted = False
                self.updater.leave()


# ── 지켜보는 프로세스 ──

def wants_supervisor(argv: list[str]) -> bool:
    return ("--open" in argv or "--supervise" in argv) and "--child" not in argv


def supervise(argv: list[str], script: str, popen=subprocess.Popen, sleep=time.sleep, clock=time.monotonic,
              on_tick=None, on_restart=None) -> int:
    """서버를 자식으로 돌린다. 75 로 끝나면 창은 새로 열지 않고(--open 빼고) 새 판으로 다시."""
    args, proc, new_version, retried = list(argv), None, False, False
    try:
        while True:
            started = clock()
            proc = popen([sys.executable, script, *args, "--child", "--parent-pid", str(os.getpid())])
            while proc.poll() is None:   # wait() 는 윈도우에서 Ctrl+C 로 못 깨움
                if on_tick:
                    on_tick()
                sleep(0.2)
            code = proc.poll()
            if on_tick:
                on_tick(True)
            args = [a for a in args if a != "--open"]
            if code == RESTART_CODE:
                print("새 판으로 다시 켜요…")
                if on_restart:   # 새 판에 새로 필요해진 부품 깔기(deps.py)
                    on_restart()
                new_version, retried = True, False
                continue
            if new_version and code != 0 and clock() - started < EARLY_DEATH_S:
                if not retried:
                    retried = True
                    print(f"새 판이 바로 꺼졌어요(번호 {code}). {RETRY_WAIT_S:.0f}초 뒤 한 번만 다시 켜 볼게요.")
                    sleep(RETRY_WAIT_S)
                    continue
                print(f"새 판이 켜지지 않아 여기서 멈춰요(번호 {code}). 위의 오류 글을 확인한 뒤 다시 켜 주세요.")
            return code
    except KeyboardInterrupt:
        if proc is not None:
            try:
                proc.wait(10)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                proc.kill()
        return 0


def wait_for_exit(pid: int) -> None:
    """pid 가 끝날 때까지 기다린다."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
        if not handle:
            return
        kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)
        kernel32.CloseHandle(handle)
    else:
        # Check the requested PID, which may not be this process's real parent.
        while True:
            try:
                os.kill(int(pid), 0)
            except ProcessLookupError:
                return
            except PermissionError:
                pass  # The process exists, but cannot be signaled by this user.
            time.sleep(0.5)


def watch_parent(argv: list[str], on_gone) -> None:
    """--parent-pid 의 부모가 사라지면 on_gone() — 고아가 포트를 쥐지 않게."""
    if "--parent-pid" not in argv:
        return
    pid = int(argv[argv.index("--parent-pid") + 1])

    def run():
        wait_for_exit(pid)
        on_gone()
    threading.Thread(target=run, daemon=True).start()
