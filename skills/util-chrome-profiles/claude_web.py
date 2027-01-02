"""claude.ai 에 새 Chrome 창으로 조용히 질문하고 답을 저장한다."""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any
import web_stop

LOGIN_RE = re.compile(r"/(?:login|sign[-_]in|signin|auth)(?:/|$)", re.I)
LIMIT_RE = re.compile(r"사용량 제한에 도달")
STOP_WORDS = ("응답 중단", "응답 중지", "중지", "Stop", "stop")
STREAMING_NAMES = ("현재 스트리밍 중인 메시지", "Streaming message")   # chrome_profiles.py 에서 옮겨 씀
SETTLE_SECONDS = 60   # 멈춤 단추 없이 글이 이만큼 그대로여야 끝(ISSUE-288 — 조사 중에는 잠깐씩 멈춘다)
STREAMING_SETTLE_SECONDS = 600   # 멈춤 단추 없이 스트리밍 이름만 남으면 — 끝난 뒤에도 남을 수 있다(ISSUE-016)
PROJECT_RE = re.compile(
    r"(?:(?:https://)?claude\.ai/project/)?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/?")


class ClaudeWebError(RuntimeError):
    pass


def normalized(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def prompt_matches(actual: str, expected: str) -> bool:
    return normalized(actual) == normalized(expected)


def is_max_effort(name: str) -> bool:
    """'최대' 또는 뒤에 사용량 안내가 붙은 '최대 사용량 3.5× 이상'(ISSUE-278)."""
    return (name or "").split()[:1] == ["최대"]


def announcement_close_control(controls: list[Any]):
    """확인된 새 기능 안내에서 본문 뒤의 닫기 단추만 반환한다."""
    names = []
    buttons = []
    for control in controls:
        try:
            kind, name = control.ControlTypeName, control.Name.strip()
        except Exception:
            continue  # 화면 갱신 중 사라진 UIA 요소
        names.append((kind, name))
        if kind == "ButtonControl":
            buttons.append((control, name))
    if not any(kind == "TextControl" and name == "신규" for kind, name in names):
        return None
    for (_, previous_name), (current, current_name) in zip(buttons, buttons[1:]):
        if previous_name == "사용해 보기" and current_name == "닫기":
            return current
    return None


def new_answer_lines(names: list[str], before: set[str] | None = None, prompt: str = "") -> list[str]:
    """답 묶음에서 읽은 글은 중복·질문 조각이어도 순서대로 모두 보존한다."""
    return [name.strip() for raw in names if (name := (raw or "").strip())]


MESSAGE_ARTICLE_RE = re.compile(r"^\d+개 메시지 중 \d+번째$")


def last_message_text(articles: list[tuple[str, list[str]]], screen_text: list[str]) -> tuple[str, bool]:
    """마지막 메시지 묶음의 글을 반환한다. 못 찾으면 화면 전체 글을 보존한다."""
    matches = [texts for label, texts in articles if MESSAGE_ARTICLE_RE.fullmatch((label or "").strip())]
    if matches:
        return "\n".join(new_answer_lines(matches[-1])), False
    return "\n".join(new_answer_lines(screen_text)), True


def login_wait_state(url: str, since: float | None, now: float, threshold: float = 10) -> tuple[float | None, bool]:
    path = urllib.parse.urlsplit(url).path.lower()
    if LOGIN_RE.search(path):
        since = now if since is None else since
        return since, now - since >= threshold
    return None, False


def answer_complete(busy: bool, same_count: int, quiet_seconds: float, settle: float = SETTLE_SECONDS) -> bool:
    return not busy and same_count >= 3 and quiet_seconds >= settle


def project_id(value: str) -> str:
    """--project 에 받은 프로젝트 주소나 ID 에서 ID 만. 이름은 받지 않는다."""
    match = PROJECT_RE.fullmatch(value.strip())
    if not match:
        raise ClaudeWebError(f"--project 에는 프로젝트 주소(https://claude.ai/project/…)나 ID 를 적습니다: {value}")
    return match.group(1)


def on_start_page(url: str, pid: str) -> bool:
    """새 대화를 보내도 되는 화면인가. 주소창 글은 https:// 가 빠져 있을 수 있다."""
    if not pid:
        return "/new" in url
    return bool(re.search(rf"claude\.ai/project/{pid}/?(?:[?#]|$)", url))


def wait_model_label(native, hwnd: int) -> str:
    """입력칸이 먼저 뜨고 모델 단추는 늦게 그려진다. 새 기능 안내가 가리면 한 번 닫는다. 못 읽으면 ''."""
    label = native.model_label(hwnd)
    end = time.monotonic() + 25
    dismissed = False
    while not label and time.monotonic() < end:
        if not dismissed and native.dismiss_announcement(hwnd):
            dismissed = True
            end = time.monotonic() + 25
        time.sleep(1)
        label = native.model_label(hwnd)
    return label


def write_answer(out: str, model: str, url: str, answer: str, links: list[str], *, incomplete: bool, screen_fallback: bool = False) -> str:
    heading = ("미완성\n아직 끝나지 않음 — 아래는 중간 글입니다\n" if incomplete else "") + ("화면 전체\n" if screen_fallback else "")
    result = f"{heading}모델·노력: {model}\n대화 주소: {url}\n\n{answer.strip()}\n"
    if links:
        result += "\n## 답에 붙은 주소\n" + "\n".join(links) + "\n"
    Path(out).expanduser().write_text(result, encoding="utf-8")
    return result


class Native:
    """UIA와 창 조작 경계. 시험에서는 이 바깥을 가짜로 바꾼다."""

    def __init__(self) -> None:
        if os.name != "nt":
            raise ClaudeWebError("claude_web.py 는 Windows에서 실행합니다.")
        import ctypes
        import uiautomation as auto
        import win32api, win32con, win32gui, win32process
        self.ctypes, self.auto = ctypes, auto
        self.win32api, self.win32con = win32api, win32con
        self.win32gui, self.win32process = win32gui, win32process
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "skills" / "util-worker-foreman"))
        sys.path.insert(0, str(root / "tools"))
        import quiet_window
        import duet_send
        import chrome_profiles as cp
        self.quiet_window, self.duet, self.cp = quiet_window, duet_send, cp

    def foreground(self) -> int:
        return self.win32gui.GetForegroundWindow()

    def windows(self) -> set[int]:
        out = set()
        self.win32gui.EnumWindows(lambda h, _: out.add(h) if self.win32gui.IsWindowVisible(h) and self.win32gui.GetClassName(h) == "Chrome_WidgetWin_1" else None, None)
        return out

    def regular_chrome_pid(self) -> int:
        """일반 Chrome 본 프로세스 하나를 찾는다(디버깅 전용·renderer 제외)."""
        try:
            import win32com.client
            wmi = win32com.client.GetObject("winmgmts:")
            rows = wmi.ExecQuery("SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name = 'chrome.exe'")
            for row in rows:
                line = row.CommandLine or ""
                if "--type=" not in line and "--user-data-dir" not in line:
                    return int(row.ProcessId)
        except Exception:
            pass
        return 0

    def launch(self, profile: str, url: str) -> tuple[int, int]:
        before = self.windows()
        used = self.foreground()
        exe = self.cp.find_exe(self.cp.BROWSERS[0])
        if not exe:
            raise ClaudeWebError("Chrome 실행 파일을 찾지 못했습니다.")
        proc = None
        target = [0]
        # 새 창이 생기기 전에도 평소 Chrome 본 프로세스 PID로 감시를 시작한다.
        target[0] = self.regular_chrome_pid()
        def target_pid():
            return target[0]
        started = time.monotonic()
        with self.quiet_window.quiet_windows(target_pid) as keeper:
            proc = subprocess.Popen([exe, f"--profile-directory={profile}", "--new-window", url])
            if not target[0]:
                target[0] = proc.pid
            deadline = time.monotonic() + 45
            hwnd = 0
            while time.monotonic() < deadline:
                for h in self.windows() - before:
                    if "claude.ai" in (self.cp.page_url(h) or ""):
                        hwnd = h
                        target[0] = self.win32process.GetWindowThreadProcessId(h)[1]
                        break
                if hwnd:
                    break
                time.sleep(.2)
        self.launch_seconds = time.monotonic() - started
        self.returned_to_used = bool(keeper and keeper.used == used and self.foreground() == used)
        if not hwnd:
            raise ClaudeWebError("claude.ai 새 창을 찾지 못했습니다.")
        return hwnd, proc.pid

    def page_url(self, hwnd: int) -> str:
        return self.cp.page_url(hwnd) or ""

    def controls(self, hwnd: int, kinds: tuple[str, ...] = ("TextControl", "ButtonControl", "HyperlinkControl", "StatusBarControl", "ToolTipControl")) -> list[Any]:
        root = self.auto.ControlFromHandle(hwnd)
        found: list[Any] = []
        def walk(control, depth=0):
            if depth > 45 or len(found) > 7000:
                return
            try:
                if control.ControlTypeName in kinds and control.Name:
                    found.append(control)
                for child in control.GetChildren():
                    walk(child, depth + 1)
            except Exception:
                raise
        walk(root)
        return found

    def read_retry(self, hwnd: int, kinds=None) -> list[Any]:
        last = None
        for n in range(6):
            try:
                return self.controls(hwnd, kinds or ("TextControl", "ButtonControl", "HyperlinkControl", "StatusBarControl", "ToolTipControl"))
            except Exception as exc:
                last = exc
                if n < 5:
                    time.sleep(1.5)
        raise ClaudeWebError(f"화면을 읽지 못했습니다: {last}")

    def composer(self, hwnd: int):
        found = self.cp.find_input(hwnd)
        return found[0] if found else None

    def value(self, box) -> str:
        return (box.GetValuePattern().Value or "").replace("\r\n", "\n")

    def set_value(self, box, text: str) -> None:
        box.GetValuePattern().SetValue(text)

    def foreground_action(self, hwnd: int, action) -> float:
        home = self.foreground()
        try:
            elapsed, returned = self.duet.quietly(hwnd, home, action, settle=.2)
        except Exception as exc:
            raise ClaudeWebError(f"UIA 조작에 실패했습니다: {exc}") from exc
        if not returned:
            raise ClaudeWebError("앞 창으로 돌아오지 못했습니다.")
        return elapsed

    def model_label(self, hwnd: int) -> str:
        for c in self.read_retry(hwnd, ("ButtonControl", "TextControl")):
            try:
                if c.ControlTypeName == "ButtonControl" and c.Name.startswith("모델:"):
                    return c.Name
            except Exception:
                continue  # 페이지 갱신 중 사라진 UIA 요소
        return ""

    def dismiss_announcement(self, hwnd: int) -> bool:
        controls = self.read_retry(hwnd, ("TextControl", "ButtonControl"))
        close = announcement_close_control(controls)
        if close is None:
            return False
        self.foreground_action(hwnd, lambda: close.GetInvokePattern().Invoke())
        return True

    def current_model(self, hwnd: int) -> str:
        return wait_model_label(self, hwnd)

    def choose_max(self, hwnd: int) -> str:
        label = wait_model_label(self, hwnd)
        if "최대" in label:
            return label
        buttons = self.read_retry(hwnd, ("ButtonControl", "MenuItemControl", "RadioButtonControl"))
        model = next((c for c in buttons if c.ControlTypeName == "ButtonControl" and c.Name.startswith("모델:")), None)
        if not model:
            visible = "\n".join(c.Name.strip() for c in self.read_retry(hwnd) if c.Name and c.Name.strip())
            raise ClaudeWebError(f"모델·노력 메뉴를 찾지 못했습니다. 화면 글: {visible[:200]}")
        self.foreground_action(hwnd, lambda: model.GetExpandCollapsePattern().Expand())
        time.sleep(.5)
        choices = self.read_retry(hwnd, ("ButtonControl", "MenuItemControl", "RadioButtonControl"))
        effort = next((c for c in choices if c.ControlTypeName == "MenuItemControl" and "노력" in c.Name), None)
        if effort:
            self.foreground_action(hwnd, lambda: effort.GetExpandCollapsePattern().Expand())
            time.sleep(.5)
            choices = self.read_retry(hwnd, ("ButtonControl", "MenuItemControl", "RadioButtonControl"))
        maximum = next((c for c in choices if c.ControlTypeName in ("RadioButtonControl", "MenuItemControl", "ButtonControl") and is_max_effort(c.Name)), None)
        if not maximum:
            raise ClaudeWebError("노력 '최대' 선택지를 찾지 못했습니다.")
        def select():
            try:
                maximum.GetInvokePattern().Invoke()
            except Exception:
                maximum.GetSelectionItemPattern().Select()
        self.foreground_action(hwnd, select)
        time.sleep(.7)
        label = self.model_label(hwnd)
        if "최대" not in label:
            raise ClaudeWebError("노력 '최대' 선택을 다시 읽어 확인하지 못했습니다.")
        return label

    def click_send(self, hwnd: int, on_press) -> float:
        button = next((c for c in self.read_retry(hwnd, ("ButtonControl",)) if c.Name.strip() in ("보내기", "메시지 보내기", "Send", "Send message") and c.IsEnabled), None)
        if not button:
            raise ClaudeWebError("보내기 단추를 찾지 못했습니다. 질문은 칸에 남아 있습니다.")
        def press():
            invoke = button.GetInvokePattern().Invoke
            on_press()   # 누른 뒤 어디서 실패해도 '보냈을 수 있음'으로 남는다
            invoke()
        return self.foreground_action(hwnd, press)

    def status_lines(self, hwnd: int) -> list[str]:
        # 한도는 짧은 상태 알림에서만 찾는다. 본문·질문·답은 검사하지 않는다.
        cs = self.read_retry(hwnd, ("StatusBarControl", "ToolTipControl"))
        return [c.Name.strip() for c in cs if c.Name and len(c.Name.strip()) <= 180]

    def response(self, hwnd: int, before: set[str], prompt: str) -> tuple[str, list[str], bool]:
        controls = self.read_retry(hwnd)
        busy = False
        skipped = False
        texts = []
        links = []
        for c in controls:
            try:
                kind, name = c.ControlTypeName, c.Name.strip()
            except Exception:
                skipped = True
                continue  # 답을 그리는 중 사라진 요소 하나만 건너뛴다
            if kind == "ButtonControl" and any(w in name for w in STOP_WORDS):
                busy = True
            if not name or kind == "ButtonControl":
                continue
            if kind == "HyperlinkControl":
                if name in before:
                    continue
                try:
                    href = c.GetValuePattern().Value
                    if href and href not in links:
                        links.append(href)
                except Exception:
                    pass
            elif kind == "TextControl":
                texts.append(name)
        articles = self.message_articles(hwnd)
        streaming = getattr(self, "streaming", False)   # message_articles 가 채운다
        self.name_only = streaming and not busy
        busy = busy or streaming
        answer, screen_fallback = last_message_text(articles, texts)
        self.screen_fallback = screen_fallback
        return answer.strip(), links, busy or skipped

    def message_articles(self, hwnd: int) -> list[tuple[str, list[str]]]:
        root = self.auto.ControlFromHandle(hwnd)
        found = []
        self.streaming = False
        def walk(control, depth=0):
            if depth > 45:
                return
            try:
                name = control.Name or ""
                if name in STREAMING_NAMES:
                    try:
                        if not control.IsOffscreen:   # 화면 밖은 안 침(chrome_profiles.read_messages 와 같게)
                            self.streaming = True
                    except Exception:
                        self.streaming = True
                if MESSAGE_ARTICLE_RE.fullmatch(name.strip()):
                    pieces = []
                    def collect(node, level=0):
                        if level > 30:
                            return
                        if node.ControlTypeName == "TextControl" and node.Name:
                            pieces.append(node.Name)
                        for child in node.GetChildren():
                            collect(child, level + 1)
                    for child in control.GetChildren():
                        collect(child)
                    found.append((name, pieces))
                for child in control.GetChildren():
                    walk(child, depth + 1)
            except Exception:
                return
        walk(root)
        return found

    def close(self, hwnd: int) -> None:
        self.win32gui.PostMessage(hwnd, self.win32con.WM_CLOSE, 0, 0)


def run_ask(profile: str, prompt: str, out: str, think: str | None = None, timeout: float = 3600,
            trial: bool = False, native=None, again: bool = False, project: str | None = None) -> str:
    if not prompt.strip():
        raise ClaudeWebError("질문이 비어 있습니다.")
    if not profile.strip():
        raise ClaudeWebError("Chrome 프로필을 지정해 주세요.")
    pid = "" if project is None else project_id(project)
    start_url = f"https://claude.ai/project/{pid}" if pid else "https://claude.ai/new"
    wrong_page = ("프로젝트 화면으로 가지 못해 보내지 않았습니다. 프로필이 그 프로젝트를 볼 수 있는지 확인해 주세요."
                  if pid else "새 대화 주소가 아니어서 멈췄습니다.")
    if blocked := web_stop.blocked("claude"):
        raise ClaudeWebError(blocked)
    if not again and web_stop.repeat_blocked("claude", prompt):
        raise ClaudeWebError("claude: 같은 질문을 오늘 이미 보낸 뒤 답을 못 받았습니다. 까닭을 먼저 확인하고 --again 을 붙입니다.")
    n = native or Native()
    started = time.monotonic()
    hwnd = 0
    front_seconds = 0.0
    launch_seconds = 0.0
    returned_to_used = False
    answer = ""
    links: list[str] = []
    model = ""
    url = ""
    screen_fallback = False
    completed = False
    sent = False
    try:
        hwnd, _pid = n.launch(profile, start_url)
        launch_seconds = float(getattr(n, "launch_seconds", 0.0))
        returned_to_used = bool(getattr(n, "returned_to_used", False))
        deadline = time.monotonic() + min(timeout, 90)
        box = None
        login_since = None
        while time.monotonic() < deadline:
            url = n.page_url(hwnd)
            login_since, expired = login_wait_state(url, login_since, time.monotonic())
            if expired:
                raise ClaudeWebError("로그인 화면이 10초 넘게 이어집니다. 새 창에서 로그인한 뒤 다시 실행해 주세요.")
            if "/chat/" in url:
                raise ClaudeWebError("새 대화가 아닌 기존 대화로 이동해 멈췄습니다.")
            box = n.composer(hwnd)
            if box and (not pid or on_start_page(n.page_url(hwnd), pid)):
                break
            time.sleep(.5)
        if not box:
            raise ClaudeWebError("로그인 또는 새 대화 입력칸을 확인하지 못했습니다.")
        if not on_start_page(n.page_url(hwnd), pid):
            raise ClaudeWebError(wrong_page)
        notices = n.status_lines(hwnd)
        quota = next((s for s in notices if "메시지 한도에 도달했습니다" in s), "")
        if quota:
            reset = next((m.group(0) for m in (re.search(r"(?:초기화|재설정)[^\n]{0,30}(?:\d{1,2}:\d{2}|20\d{2}[-/.]\d{1,2}[-/.]\d{1,2})", s) for s in notices) if m), "초기화 시각을 화면에서 읽지 못함")
            raise ClaudeWebError(f"메시지 한도에 도달했습니다 — {reset}")
        model = n.choose_max(hwnd) if think == "max" else n.current_model(hwnd)
        if think == "max" and "최대" not in model:
            raise ClaudeWebError("노력 '최대'를 확인하지 못해 보내지 않았습니다.")
        if n.value(box).strip():
            raise ClaudeWebError("새 대화 입력칸에 기존 글이 있어 멈췄습니다.")
        before_controls = n.read_retry(hwnd)
        before = {c.Name.strip() for c in before_controls if c.Name and c.Name.strip()}
        front_seconds += n.foreground_action(hwnd, lambda: n.set_value(box, prompt))
        reread = n.value(n.composer(hwnd) or box)
        if not prompt_matches(reread, prompt):
            raise ClaudeWebError("넣은 글이 달라 보내지 않았습니다. 입력칸을 확인해 주세요.")
        if trial:
            front_seconds += n.foreground_action(hwnd, lambda: n.set_value(box, ""))
            if n.value(box).strip():
                raise ClaudeWebError("시험 글을 지웠는지 확인하지 못했습니다.")
            return f"시험 완료: {len(prompt)}자 넣고 지움"
        if not on_start_page(n.page_url(hwnd), pid):   # 글을 넣는 동안 다른 화면으로 넘어갔을 수 있다
            front_seconds += n.foreground_action(hwnd, lambda: n.set_value(box, ""))
            raise ClaudeWebError(wrong_page)
        model = model or "읽지 못함"
        # 이 지점 뒤에는 재시도하지 않는다. 단추를 한 번만 누른다.
        def mark_sent():
            nonlocal sent
            sent = True

        front_seconds += n.click_send(hwnd, mark_sent)
        if n.value(box).strip():
            raise ClaudeWebError("보내기 뒤 입력칸이 비지 않았습니다. 다시 보내지 말고 화면을 확인해 주세요.")
        url = n.page_url(hwnd)
        post_login_since = None
        login_deadline = time.monotonic() + 10.5
        while time.monotonic() < login_deadline:
            post_login_since, expired = login_wait_state(url, post_login_since, time.monotonic())
            if expired:
                raise ClaudeWebError("보내기 뒤 로그인 화면이 10초 넘게 이어졌습니다. 다시 보내지 말고 로그인 상태를 확인해 주세요.")
            # 프로젝트 화면에서는 보낸 뒤 대화 주소로 바뀌기까지 잠깐 걸릴 수 있다.
            if not LOGIN_RE.search(urllib.parse.urlsplit(url).path.lower()) and (not pid or "/chat/" in url):
                break
            time.sleep(.5)
            url = n.page_url(hwnd)
        if "/chat/" not in url:
            raise ClaudeWebError("보내기 뒤 대화 주소를 확인하지 못했습니다. 다시 보내지 말고 화면을 확인해 주세요.")
        end = time.monotonic() + timeout
        previous, same_count = "", 0
        quiet_since = None
        name_seen = float("-inf")   # 멈춤 단추 없이 스트리밍 이름만 마지막으로 본 때
        login_since = None
        read_failed_since = None
        while time.monotonic() < end:
            url = n.page_url(hwnd)
            login_since, expired = login_wait_state(url, login_since, time.monotonic())
            if expired:
                raise ClaudeWebError("답을 기다리는 중 로그인 화면이 10초 넘게 이어졌습니다.")
            try:
                statuses = n.status_lines(hwnd)
                current, links, busy = n.response(hwnd, before, prompt)
            except Exception as exc:
                now = time.monotonic()
                read_failed_since = now if read_failed_since is None else read_failed_since
                if now - read_failed_since > 120:
                    raise ClaudeWebError(
                        f"답을 읽지 못했습니다. 대화 주소: {url}. 질문은 이미 갔습니다. 다시 보내지 마세요. ({exc})"
                    ) from exc
                same_count, quiet_since = 0, None   # 못 읽은 동안은 그대로였다고 세지 않는다
                time.sleep(.8)
                continue
            read_failed_since = None
            status = "\n".join(statuses)
            notice = web_stop.screen_notice(status, prompt, answer)
            if notice:
                kind, line = notice
                if kind == "suspended":
                    until = web_stop.account_stop("claude", line)
                    raise ClaudeWebError(f"claude: 계정 정지 안내 — {until:%Y-%m-%d %H:%M}까지")
                until = web_stop.human_check("claude")
                raise ClaudeWebError(f"claude: 사람 확인 안내 — {until:%Y-%m-%d %H:%M}까지")
            if any(LIMIT_RE.search(s) for s in statuses):
                raise ClaudeWebError("사용량 제한에 도달했습니다.")
            screen_fallback = bool(getattr(n, "screen_fallback", False))
            now = time.monotonic()
            name_only = getattr(n, "name_only", False)
            if name_only:   # 이름만으로는 도는 중이라 못 박지 않고, 더 오래 그대로인지 본다
                busy, name_seen = False, now
            if current and current != previous:
                previous, same_count, answer = current, 0, current
                quiet_since = None if busy else now
                write_answer(out, model, url, answer, links, incomplete=True, screen_fallback=screen_fallback)
            elif current and not busy:
                same_count += 1
                quiet_since = now if quiet_since is None else quiet_since
            else:
                same_count, quiet_since = 0, None
            quiet = 0 if quiet_since is None else now - quiet_since
            if not name_only:
                quiet = min(quiet, now - name_seen)   # 이름이 사라진 뒤에도 SETTLE_SECONDS 는 더 본다
            if answer_complete(busy, same_count, quiet, STREAMING_SETTLE_SECONDS if name_only else SETTLE_SECONDS):
                break
            time.sleep(.8)
        else:
            saved = "저장한 글은 중간 글입니다" if answer else "답 글은 읽지 못했습니다"
            raise ClaudeWebError(
                f"아직 끝나지 않음(시간 초과): 정한 시간 안에 답이 끝난 것을 확인하지 못했습니다. {saved}. "
                f"대화 주소: {url}. 질문은 이미 갔습니다. 다시 보내지 마세요.")
        if not answer:
            raise ClaudeWebError("답 글을 읽지 못했습니다.")
        result = write_answer(out, model, url, answer, links, incomplete=False, screen_fallback=screen_fallback)
        web_stop.record_success("claude", prompt)
        completed = True
        return result
    except Exception as exc:
        if not sent or "다시 보내지" in str(exc):
            raise
        raise ClaudeWebError(
            f"{exc} 질문이 갔을 수 있습니다. 다시 보내지 마세요. claude.ai 대화 목록에서 확인해 주세요.") from exc
    finally:
        front_seconds = max(front_seconds, 0.0)
        print(f"여는 동안 {launch_seconds:.2f}초 / 넣고 누르는 동안 {front_seconds:.2f}초 / 쓰시던 창으로 돌아옴: {'예' if returned_to_used else '아니오'}", flush=True)
        if sent and not trial and not completed:
            web_stop.record_failed("claude", prompt)
        if answer and not trial and not completed:
            try:
                write_answer(out, model, url, answer, links, incomplete=True, screen_fallback=screen_fallback)
            except OSError:
                pass
        if trial and hwnd:
            n.close(hwnd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ask = sub.add_parser("ask")
    ask.add_argument("--profile", required=True)
    ask.add_argument("--think", choices=("max",), help="적을 때만 '최대'로 바꿈. 없으면 그 창의 설정 그대로")
    ask.add_argument("--project", help="이 프로젝트 화면에서 새 대화를 엶(주소나 ID)")
    ask.add_argument("--prompt-file", required=True)
    ask.add_argument("--out", required=True)
    ask.add_argument("--timeout", type=float, default=3600)
    ask.add_argument("--trial", action="store_true")
    ask.add_argument("--again", action="store_true", help="까닭을 확인한 뒤 같은 질문을 다시 보냄")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
        result = run_ask(args.profile, prompt, args.out, args.think, args.timeout, args.trial, again=args.again,
                         project=args.project)
        print(result if args.trial else f"Claude: 결과 저장 ({args.out})")
        return 0
    except (ClaudeWebError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
