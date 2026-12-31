"""휴대폰 원격(Claude Code `claude remote-control`) 켜기와, 켜 둔 동안만 절전 막기 (ISSUE-197).

- 절전을 막는 것은 단추로 켠 바로 그 원격 창이 살아 있는 동안만이다. 로그인할 때 저절로 켜진 원격은 절전을 막지 않는다.
- 처음 켜면 명령 창이 폴더 신뢰·원격 허용을 묻고 기다린다. 창은 살아 있어도 폰에는 안 뜨므로 '켜짐'으로 세지 않고
  그 창을 앞에 띄운다. 답은 선생님이 누른다 — 여기서 대신 누르지 않는다(ISSUE-216).
- VS Code 대화를 폰에 잇게 켜 둔 PC(phone_link)에서는 VS Code 가 켜져 있으면 그것이 곧 원격이다 — 따로 창을 띄우지 않고
  VS Code 가 켜져 있는 동안만 절전을 막는다. 그 표시는 'code:' 로 시작하고, 끄기에서 절대 끄지 않는다(ISSUE-221).
- 폰(네트워크)으로 깨어난 PC 는 원격 창을 저절로 켜고 '폰이 깨움' 까닭으로 막는다. 60분 동안 쓴 흔적이 없으면 풀고,
  이 길로 켠 창만 닫는다(ISSUE-253).
- 켠 표시는 '프로세스 번호:켜진 시각'으로 이 PC(QSettings)에 적는다. 매니저가 새 판으로 다시 켜져도 이어지고, 재부팅하면 저절로 풀린다.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

import console_text
import phone_link
import phone_wake

START_BAT = Path.home() / ".claude" / "start-remote-control.bat"   # 로그인 때 켜는 파일(docs/REMOTE_PC.md)
REMOTE_ARG = re.compile(r'\sremote-control(?=\s|$)')
TRUST_ASK = re.compile(r"enter to confirm", re.I)
YES_ASK = re.compile(r"(?:\(y/n\)|\[y/n\])\s*\S?$", re.I)
ASK_EVERY = 3000   # 물음에 답하셨는지 다시 보는 사이(ms)
START_WAIT = 8.0   # 켠 뒤 이만큼 살아 있어야 켜진 것으로 봄
CHECK_HOLD = 5 * 60     # 깨어난 뒤 까닭을 확인하는 동안 막는 초(ISSUE-253)
PHONE_QUIET = 60 * 60   # 폰이 깨운 뒤 이만큼 안 쓰면 절전 허락(ISSUE-253)
PHONE_TICK = 60_000     # 쓴 흔적을 보는 사이(ms)


def is_remote_line(line: str) -> bool:
    return bool(REMOTE_ARG.search(line or ""))


CODE = "code:"   # VS Code 가 원격 노릇을 하는 표시의 머리


def tokens_of(rows, linked: bool) -> list[str]:
    """프로세스 줄(이름·번호·명령줄·켜진 시각) → 켜진 원격들. 폰에 잇는 PC 면 VS Code(가장 먼저 켜진 것)가 맨 앞."""
    remote = [f"{pid}:{made}" for name, pid, line, made in rows if name.lower() == "claude.exe" and is_remote_line(line)]
    code = sorted((str(made), pid) for name, pid, _line, made in rows if name.lower() == "code.exe") if linked else []
    return [f"{CODE}{pid}:{made}" for made, pid in code[:1]] + remote


def scan_processes() -> list[str] | None:
    """켜져 있는 원격의 표시들(tokens_of). 못 읽으면 None(꺼진 것으로 보지 않게)."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            rows = win32com.client.GetObject("winmgmts:").ExecQuery(
                "SELECT Name, ProcessId, CommandLine, CreationDate FROM Win32_Process "
                "WHERE Name = 'claude.exe' OR Name = 'Code.exe'")
            return tokens_of([(row.Name, row.ProcessId, row.CommandLine, row.CreationDate) for row in rows],
                             phone_link.is_on())
        finally:
            rows = None
            pythoncom.CoUninitialize()
    except Exception:
        return None


def asking_key(text: str) -> str:
    """명령 창이 답을 기다리면 누를 키('Enter' 또는 'y 와 Enter'), 아니면 ''."""
    last = [line.strip() for line in (text or "").splitlines() if line.strip()][-4:]
    if last and YES_ASK.search(last[-1]):
        return "y 와 Enter"
    return "Enter" if any(TRUST_ASK.search(line) for line in last) else ""


def look(token: str, read=console_text.read, pause: float = 3.0) -> tuple[int, str] | None:
    """켜진 원격 창의 (창 번호, 누를 키). 못 읽거나 아직 빈 화면이면 None.

    신뢰를 누른 뒤 원격 허용을 또 물을 수 있어, 물음이 없으면 조금 뒤 한 번 더 보고 정한다."""
    if token.startswith(CODE):
        return 0, ""   # VS Code 는 물을 것이 없음
    pid = int(token.split(":")[0])
    for again in (True, False):
        hwnd, text = read(pid)
        if not hwnd or not text.strip():
            return None
        key = asking_key(text)
        if key or not again:
            return hwnd, key
        time.sleep(pause)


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


def start_window(before: str = "", mine: bool = False, scan=scan_processes, start=launch,
                 wait: float = START_WAIT) -> tuple[list[str] | None, bool]:
    """폰이 깨운 길: VS Code 가 잇는 중이어도 원격 '창'이 없으면 하나 켠다. (켜진 것들, 이 길로 켠 창인가)(ISSUE-253).

    before·mine = 지난번 폰이 깨웠을 때의 창. 그 창이 그대로면 이번에도 이 길로 켠 것."""
    found = scan()
    if found is None or any(not t.startswith(CODE) for t in found):
        return found, mine and before in (found or [])
    start()
    time.sleep(wait)
    found = scan()
    return found, any(not t.startswith(CODE) for t in found or [])


def stop(tokens: list[str]) -> None:
    alive = scan_processes() or []
    for token in tokens:
        if token in alive and not token.startswith(CODE):   # 그사이 번호가 다른 프로그램에 다시 쓰였으면 건드리지 않음
            subprocess.run(["taskkill", "/T", "/F", "/PID", token.split(":")[0]], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)


def _in_thread(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


class RemoteControl(QObject):
    """세로줄 '📱 원격' 단추의 상태. 느린 일은 뒤 스레드, 상태와 절전 막기는 화면 스레드에서만 바꾼다."""
    changed = Signal()
    _done = Signal(str, object, str, object)   # (무슨 일, 켜진 것들, 오류, (창 번호, 누를 키) 또는 None)
    _judged = Signal(bool, str)   # 폰(네트워크)으로 깨어났나, 깨어난 까닭
    _used = Signal(float)      # Claude 를 마지막으로 쓴 시각

    def __init__(self, set_awake, log, notify, *, settings=None, scan=scan_processes, start=start_and_check,
                 stop_fn=stop, look_fn=look, front=lambda _hwnd: None, run=_in_thread, parent=None,
                 judge=phone_wake.woken_by_network, start_window=start_window, used=phone_wake.last_claude_use,
                 idle=lambda: float("inf"), now=time.time, signal=lambda _text: None):
        super().__init__(parent)
        self._set_awake, self._log, self._notify = set_awake, log, notify
        self._scan, self._start, self._stop, self._run = scan, start, stop_fn, run
        self._look, self._front = look_fn, front
        self.settings = settings or QSettings("MySkills", "ChromeProfilesRemote")
        self.token = self.settings.value("hold", "", type=str) or ""
        self.tokens: list[str] = []
        self.holding = False
        self.busy = ""
        self.asking = ""        # 명령 창이 기다리는 키. 비면 물음 없음
        self.ask_hwnd = 0
        self._seen_ready = ""   # 물음이 없는 것을 본 원격 — 다시 읽지 않음
        self._ask_timer = QTimer(self)
        self._ask_timer.setSingleShot(True)
        self._ask_timer.timeout.connect(self.poll)
        self._done.connect(self._on_done)
        self._judge, self._start_window, self._read_used = judge, start_window, used
        self._idle, self._now, self._signal = idle, now, signal
        self.phone_token = self.settings.value("phone", "", type=str) or ""
        self.phone_mine = self.settings.value("phone_mine", False, type=bool)
        self.phone_used = float(self.settings.value("phone_used", 0.0) or 0.0)
        self.phone = False          # 폰이 깨워 막는 중(창이 살아 있는 것을 본 뒤)
        self.checking = False       # 깨어난 까닭을 확인하는 5분
        self._woke_at = 0.0
        self._phone_want = False    # 다른 일이 끝나면 폰 길로 켬
        self._phone_unsaid = False  # 확인 신호를 아직 안 남김
        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.timeout.connect(self._end_check)
        self._judged.connect(self._on_judged)
        self._used.connect(self._on_used)
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self.tick)
        self._tick_timer.start(PHONE_TICK)

    @property
    def state(self) -> str:
        """off · starting · ask(명령 창이 답을 기다림) · on(잠들 수 있음) · hold(안 잠듦) · phone(폰이 깨움)"""
        if self.busy in ("start", "phone"):
            return "starting"
        if self.tokens and self.asking:
            return "ask"
        return "hold" if self.holding else "phone" if self.phone else "on" if self.tokens else "off"

    @property
    def phone_holding(self) -> bool:
        """'폰이 깨움' 까닭으로 막아야 하나 — 확인하는 5분도 여기(ISSUE-253)."""
        return self.phone or self.checking

    @property
    def phone_until(self) -> float:
        """이대로 안 쓰면 풀리는 시각."""
        return self.phone_used + PHONE_QUIET

    def _watched(self, tokens, what: str = "") -> str:
        """물음을 살필 것 — 폰 길에서는 VS Code 표시가 아니라 원격 창(ISSUE-253)."""
        if what == "phone" or self.phone:
            return next((t for t in tokens if not t.startswith(CODE)), tokens[0])
        return tokens[0]

    def _apply(self) -> None:
        self._set_awake(self.holding or self.phone_holding)

    def woke(self) -> None:
        """PC 가 깨어남 — 곧바로 막고, 폰으로 깨운 것인지는 뒤에서 본다(ISSUE-253)."""
        if self._now() - self._woke_at < 30:   # 윈도우 알림과 시계 뜀이 겹쳐 옴
            return
        self._woke_at = self._now()
        self.checking = True
        self._apply()
        self._check_timer.start(CHECK_HOLD * 1000)

        def work():
            try:
                by_phone, why = self._judge(self._idle)
            except Exception as exc:
                by_phone, why = False, f"확인 실패({type(exc).__name__})"
            self._judged.emit(by_phone, why)
        self._run(work)

    def _end_check(self) -> None:
        self.checking = False
        self._apply()
        self.changed.emit()

    def _on_judged(self, by_phone: bool, why: str) -> None:
        self._log(f"원격: 깨어난 까닭 {why} → {'폰으로 봄' if by_phone else '폰 아님'} (ISSUE-253)")
        if by_phone:
            self.wake_by_phone()

    def wake_by_phone(self) -> None:
        self._phone_used(self._now())
        if self.busy:
            self._phone_want = True
            return
        before, mine = self.phone_token, self.phone_mine

        def fn():
            tokens, self.phone_mine = self._start_window(before, mine)
            return tokens
        self._go("phone", fn)

    def _phone_used(self, when: float) -> None:
        self.phone_used = when
        self.settings.setValue("phone_used", when)

    def _phone_hold(self, token: str) -> None:
        self.phone_token, self.phone = token, bool(token)
        if not token:
            self.phone_mine = self._phone_unsaid = False
        self.settings.setValue("phone", token)
        self.settings.setValue("phone_mine", self.phone_mine)
        self._apply()

    def tick(self) -> None:
        if not self.phone or self.checking:
            return

        def work():
            try:
                used = float(self._read_used())
            except Exception:
                used = 0.0
            self._used.emit(used)
        self._run(work)

    def _on_used(self, used: float) -> None:
        if not self.phone:
            return
        now = self._now()
        last = min(max(used, now - self._idle()), now)
        if last > self.phone_used:
            self._phone_used(last)
        if now - self.phone_used >= PHONE_QUIET:
            self._release_phone()
        self.changed.emit()

    def _release_phone(self) -> None:
        """이 길로 켠 창만 닫는다 — 교사가 켠 창(안 잠듦으로 잡은 것 포함)·VS Code 는 그대로."""
        token = self.phone_token
        close = self.phone_mine and token != self.token and not token.startswith(CODE)
        self._phone_hold("")
        self._log("원격: 폰 쓰임 없어 절전 막기 풂" + (" · 켰던 원격 창 닫음" if close else "") + " (ISSUE-253)")
        self._signal("폰 쓰임 없어 절전 허락")
        if not close:
            return
        self.asking, self.ask_hwnd, self._seen_ready = "", 0, ""

        def work():
            self._stop([token])
            return self._scan()
        if self.busy:
            self._run(lambda: self._stop([token]))
        else:
            self._go("close", work)

    def _go(self, what: str, fn) -> None:
        if self.busy:
            return
        self.busy = what

        def work():
            try:
                tokens = fn()
                target = self._watched(tokens, what) if tokens else ""
                fresh = target and target != self._seen_ready
                self._done.emit(what, tokens, "", self._look(target) if fresh else None)
            except Exception as exc:
                self._done.emit(what, None, str(exc) or type(exc).__name__, None)
        self._run(work)
        self.changed.emit()

    def poll(self) -> None:
        self._go("poll", self._scan)

    def click(self) -> None:
        if self.state == "ask":
            self._show_ask()
        elif self.state == "phone":
            self._phone_hold("")
            self._log("원격: '폰이 깨움' 절전 막기 풂 — 원격 창은 그대로 (ISSUE-253)")
            self._notify("PC 가 평소처럼 잠들 수 있습니다. 잠들면 폰 연결이 끊깁니다.")
            self.changed.emit()
        elif self.holding:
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
        tokens = self.windows
        if self.phone_token:
            self._phone_hold("")

        def work():
            self._stop(tokens)
            return self._scan()
        self._go("stop", work)

    def _hold(self, token: str) -> None:
        self.token, self.holding = token, bool(token)
        self.settings.setValue("hold", token)
        self._apply()

    def _show_ask(self) -> None:
        self._front(self.ask_hwnd)
        self._notify(f"앞에 뜬 까만 창에서 {self.asking} 를 눌러 주세요. 그래야 폰에 이 PC 가 뜹니다. 처음 한 번만 묻습니다.")

    def _sync_ask(self, tokens, seen, what: str = "") -> bool:
        """명령 창의 물음을 반영하고, 물음이 방금 다 끝났으면 True."""
        if tokens is None:
            return False
        was = self.asking
        if not tokens:
            self.asking, self.ask_hwnd, self._seen_ready = "", 0, ""
            return False
        if seen is not None:
            self.ask_hwnd, self.asking = seen
            self._seen_ready = "" if self.asking else self._watched(tokens, what)
        if self.asking:
            self._ask_timer.start(ASK_EVERY)
            if self.asking != was:
                self._log(f"원격: 명령 창이 답을 기다림 — {self.asking} (ISSUE-216)")
        return bool(was and not self.asking)

    @property
    def by_code(self) -> bool:
        """VS Code 대화를 폰에 잇는 중인가(따로 켠 원격 창이 아니라)."""
        return bool(self.tokens) and self.tokens[0].startswith(CODE)

    @property
    def windows(self) -> list[str]:
        """따로 켠 원격 창들 — '완전히 끄기'가 끄는 것."""
        return [t for t in self.tokens if not t.startswith(CODE)]

    def _say_ready(self) -> None:
        self._log("확인 신호 — 원격 켬: 절전 막는 중 (ISSUE-197)")
        if self.by_code:
            self._log("확인 신호 — VS Code 가 켜져 있는 동안 절전 막음 (ISSUE-221)")
            self._notify("VS Code 를 켜 둔 동안 PC 가 잠들지 않습니다. 폰 Claude 앱 → Code 탭에서 VS Code 대화를 이어 쓰세요.")
            return
        self._notify(f"원격을 켰습니다. 폰 Claude 앱 → Code 탭에서 '{remote_name()}' 를 고르고 할 일을 쓰세요. "
                     "켜 둔 동안 PC 가 잠들지 않습니다.")

    def _on_done(self, what: str, tokens, error: str, seen=None) -> None:
        self.busy = ""
        answered = self._sync_ask(tokens, seen, what)
        if tokens is not None:
            self.tokens = list(tokens)
            if self.token and self.token not in self.tokens:   # 창이 닫힘·재부팅
                was = self.holding
                self._hold("")
                if was:
                    self._log("원격: 창이 닫혀 절전 막기 풂 (ISSUE-197)")
            elif self.token and not self.holding:              # 매니저만 다시 켜짐
                self._hold(self.token)
            if what != "phone" and self.phone_token:           # 폰이 깨움도 같은 방식(ISSUE-253)
                if self.phone_token not in self.tokens:
                    self._phone_hold("")
                    self._log("원격: 창이 닫혀 '폰이 깨움' 절전 막기 풂 (ISSUE-253)")
                elif not self.phone:
                    self._phone_hold(self.phone_token)
        if what == "start":
            if tokens:
                self._hold(self.tokens[0])
                if self.asking:
                    self._show_ask()
                else:
                    self._say_ready()
            else:
                why = error or ("켜진 원격을 읽지 못했습니다" if tokens is None else "켜자마자 꺼졌습니다")
                self._log(f"원격: 켜기 실패 — {why} (ISSUE-197)")
                self._notify(f"원격을 켜지 못했습니다 — {why}")
        elif what == "phone":
            self._on_phone_start(tokens, error)
        elif answered and self.holding:
            self._log("확인 신호 — 원격 물음에 답하셔서 켜짐 (ISSUE-216)")
            self._say_ready()
        elif what == "stop":
            self._log(f"원격: 완전히 끔{' 실패' if tokens is None or self.windows else ''} (ISSUE-197)")
        if self._phone_unsaid and self.windows and self._seen_ready == self._watched(self.tokens):
            self._phone_unsaid = False   # 창이 살아 있고 물음이 없는 것을 본 뒤에만
            self._signal("폰으로 깨어나 원격 켬")
        if self._after_poll:
            self._after_poll = False
            if not self.holding:
                self._go("start", self._start)
        if self._phone_want and not self.busy:
            self._phone_want = False
            self.wake_by_phone()
        self.changed.emit()

    def _on_phone_start(self, tokens, error: str) -> None:
        if not tokens:
            why = error or ("켜진 원격을 읽지 못했습니다" if tokens is None else "켜자마자 꺼졌습니다")
            self._log(f"원격: 폰이 깨워 켜기 실패 — {why} (ISSUE-253)")
            self._notify(f"원격을 켜지 못했습니다 — {why}")
            return
        self._phone_unsaid = True
        self._phone_hold(self._watched(self.tokens, "phone"))
        if not self.windows:   # VS Code 만 남음 — 이어 쓸 수는 있으니 막기는 둠
            self._log("원격: 폰이 깨워 켠 원격 창이 바로 꺼짐 — VS Code 대화만 이어짐 (ISSUE-253)")
            self._notify("원격 창이 바로 꺼졌습니다. 폰에서 새 대화는 못 열고 VS Code 대화만 이어집니다.")
        if self.asking:
            self._show_ask()
