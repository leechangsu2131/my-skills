"""휴대폰 원격(Claude Code `claude remote-control`) 켜기와, 켜 둔 동안만 절전 막기 (ISSUE-197).

- 절전을 막는 것은 단추로 켠 바로 그 원격 창이 살아 있는 동안만이다. 로그인할 때 저절로 켜진 원격은 절전을 막지 않는다.
- 켠 표시는 '프로세스 번호:켜진 시각'으로 이 PC(QSettings)에 적는다. 매니저가 새 판으로 다시 켜져도 이어지고, 재부팅하면 저절로 풀린다.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal

START_BAT = Path.home() / ".claude" / "start-remote-control.bat"   # 로그인 때 켜는 파일(docs/REMOTE_PC.md)
REMOTE_ARG = re.compile(r'\sremote-control(?=\s|$)')
START_WAIT = 8.0   # 켠 뒤 이만큼 살아 있어야 켜진 것으로 봄


def is_remote_line(line: str) -> bool:
    return bool(REMOTE_ARG.search(line or ""))


def scan_processes() -> list[str] | None:
    """켜져 있는 원격 제어의 ['번호:켜진 시각']. 못 읽으면 None(꺼진 것으로 보지 않게)."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            rows = win32com.client.GetObject("winmgmts:").ExecQuery(
                "SELECT ProcessId, CommandLine, CreationDate FROM Win32_Process WHERE Name = 'claude.exe'")
            return [f"{row.ProcessId}:{row.CreationDate}" for row in rows if is_remote_line(row.CommandLine)]
        finally:
            rows = None
            pythoncom.CoUninitialize()
    except Exception:
        return None


def claude_exe(home: Path | None = None) -> Path | None:
    """VS Code 확장에 든 가장 새 claude.exe, 없으면 따로 설치한 것."""
    home = home or Path.home()
    found = sorted(home.glob(".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude.exe"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    found.append(home / ".local" / "bin" / "claude.exe")
    return next((p for p in found if p.is_file()), None)


def remote_name(bat: Path = START_BAT) -> str:
    """폰에 보일 이름 — 로그인 때 켜는 파일과 같은 이름, 없으면 컴퓨터 이름."""
    try:
        m = re.search(r"--name\s+(\S+)", bat.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        m = None
    return m.group(1) if m else os.environ.get("COMPUTERNAME", "my-pc").lower()


def launch() -> None:
    """최소화된 콘솔 창으로 켠다(창 없이 켜면 바로 꺼짐)."""
    exe = claude_exe()
    if exe is None:
        raise FileNotFoundError("claude.exe 를 찾지 못했습니다")
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 7   # SW_SHOWMINNOACTIVE
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    subprocess.Popen([str(exe), "remote-control", "--name", remote_name(), "--permission-mode", "auto"],
                     cwd=str(Path(__file__).resolve().parents[3]), env=env, startupinfo=info,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)


def start_and_check(scan=scan_processes, start=launch, wait: float = START_WAIT) -> list[str] | None:
    """이미 켜져 있으면 그대로, 아니면 켜고 살아 있는지까지 본다."""
    found = scan()
    if found or found is None:   # None = 못 읽음 — 겹쳐 켜지 않게 그만둔다
        return found
    start()
    time.sleep(wait)
    return scan()


def stop(tokens: list[str]) -> None:
    alive = scan_processes() or []
    for token in tokens:
        if token in alive:   # 그사이 번호가 다른 프로그램에 다시 쓰였으면 건드리지 않음
            subprocess.run(["taskkill", "/T", "/F", "/PID", token.split(":")[0]], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)


def _in_thread(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


class RemoteControl(QObject):
    """세로줄 '📱 원격' 단추의 상태. 느린 일은 뒤 스레드, 상태와 절전 막기는 화면 스레드에서만 바꾼다."""
    changed = Signal()
    _done = Signal(str, object, str)   # (무슨 일, 켜진 것들, 오류)

    def __init__(self, set_awake, log, notify, *, settings=None, scan=scan_processes, start=start_and_check,
                 stop_fn=stop, run=_in_thread, parent=None):
        super().__init__(parent)
        self._set_awake, self._log, self._notify = set_awake, log, notify
        self._scan, self._start, self._stop, self._run = scan, start, stop_fn, run
        self.settings = settings or QSettings("MySkills", "ChromeProfilesRemote")
        self.token = self.settings.value("hold", "", type=str) or ""
        self.tokens: list[str] = []
        self.holding = False
        self.busy = ""
        self._done.connect(self._on_done)

    @property
    def state(self) -> str:
        """off · starting · on(잠들 수 있음) · hold(안 잠듦)"""
        if self.busy == "start":
            return "starting"
        return "hold" if self.holding else "on" if self.tokens else "off"

    def _go(self, what: str, fn) -> None:
        if self.busy:
            return
        self.busy = what

        def work():
            try:
                self._done.emit(what, fn(), "")
            except Exception as exc:
                self._done.emit(what, None, str(exc) or type(exc).__name__)
        self._run(work)
        self.changed.emit()

    def poll(self) -> None:
        self._go("poll", self._scan)

    def click(self) -> None:
        if self.holding:
            self._hold("")
            self._log("원격: 절전 막기 풂 — 원격 창은 그대로 (ISSUE-197)")
            self._notify("PC 가 평소처럼 잠들 수 있습니다. 잠들면 폰 연결이 끊깁니다.")
            self.changed.emit()
        elif self.busy == "poll":   # 상태를 읽는 짧은 동안 누른 것도 놓치지 않음
            self._after_poll = True
        else:
            self._go("start", self._start)

    _after_poll = False

    def turn_off(self) -> None:
        tokens = list(self.tokens)

        def work():
            self._stop(tokens)
            return self._scan()
        self._go("stop", work)

    def _hold(self, token: str) -> None:
        self.token, self.holding = token, bool(token)
        self.settings.setValue("hold", token)
        self._set_awake(self.holding)

    def _on_done(self, what: str, tokens, error: str) -> None:
        self.busy = ""
        if tokens is not None:
            self.tokens = list(tokens)
            if self.token and self.token not in self.tokens:   # 창이 닫힘·재부팅
                was = self.holding
                self._hold("")
                if was:
                    self._log("원격: 창이 닫혀 절전 막기 풂 (ISSUE-197)")
            elif self.token and not self.holding:              # 매니저만 다시 켜짐
                self._hold(self.token)
        if what == "start":
            if tokens:
                self._hold(self.tokens[0])
                self._log("확인 신호 — 원격 켬: 절전 막는 중 (ISSUE-197)")
                self._notify("원격을 켰습니다. 폰 Claude 앱 → Code 탭에서 고르세요. 켜 둔 동안 PC 가 잠들지 않습니다.")
            else:
                why = error or ("켜진 원격을 읽지 못했습니다" if tokens is None else "켜자마자 꺼졌습니다")
                self._log(f"원격: 켜기 실패 — {why} (ISSUE-197)")
                self._notify(f"원격을 켜지 못했습니다 — {why}")
        elif what == "stop":
            self._log(f"원격: 완전히 끔{'' if tokens == [] else ' 실패'} (ISSUE-197)")
        if self._after_poll:
            self._after_poll = False
            if not self.holding:
                self._go("start", self._start)
        self.changed.emit()
