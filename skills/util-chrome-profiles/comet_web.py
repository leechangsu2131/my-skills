"""코멧(퍼플렉시티 브라우저)에 새 질문을 보내고 답·표·원문 주소를 마크다운으로 저장한다 (ISSUE-289).

    python comet_web.py ask  --prompt-file 질문.txt --out 답.md [--timeout 900] [--again]
    python comet_web.py read --url https://www.perplexity.ai/session/… --out 답.md   # 이미 보낸 대화 다시 읽기

입력칸은 프로그램이 넣은 글을 받지 않는다. 그래서 질문을 실은 주소를 창 뒤에서 연다 — 여는 것이 곧 보내는 것이다.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import msvcrt
import os
import re
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

import web_stop

SITE = "https://www.perplexity.ai"
MAX_URL = 8000            # 4,623자까지 실제로 됨(12-30). 그보다 많이 길면 서버가 안 받을 수 있다
HUMAN_WORDS = ("verify you are human", "verify you're human", "사람인지 확인", "사람임을 확인")
LIMIT_RE = re.compile(r"한도에 도달|한도를 (?:모두|다) (?:사용|썼)|limit reached|reached your .{0,30}limit", re.I)
TRUSTED = "신뢰할 수 있는 도메인"
QUERY_COPY, ANSWER_COPY, STOP = "쿼리 복사", "복사", "응답 중지"
COMET_DATA = Path(os.environ.get("LOCALAPPDATA", "")) / "Perplexity" / "Comet" / "User Data"


class CometWebError(RuntimeError):
    pass


class NotSent(CometWebError):
    """질문이 안 간 것이 분명함."""


class NeedsPerson(CometWebError):
    """사람이 그 창에서 해야 함 — 창을 닫지 않는다."""


class LimitReached(CometWebError):
    """코멧이 명시적으로 사용 한도 화면을 보임."""


def account_state_path() -> Path:
    from data_paths import data_dir
    return data_dir("util-chrome-profiles") / "comet_accounts.json"


@contextlib.contextmanager
def account_lock(path: Path | None = None):
    """다른 호출이 계정 메뉴를 만지는 동안 기다린다."""
    lock_path = (path or account_state_path()).with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as f:
        if f.seek(0, os.SEEK_END) == 0:
            f.write(b"\0")
            f.flush()
        f.seek(0)
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(.2)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def comet_profiles() -> list[dict[str, str]]:
    """Local State에서 활성 프로필 키를 읽는다. 이메일·표시 이름은 반환하지 않는다."""
    state = json.loads((COMET_DATA / "Local State").read_text(encoding="utf-8"))
    cache = state.get("profile", {}).get("info_cache", {})
    profiles = []
    for folder in cache:
        if folder == "Default":
            base = "changsu"
        else:
            name = str(cache[folder].get("name", "")).strip().casefold()
            base = profile_alias_base(name, folder)
        profiles.append({"folder": folder, "base": base})
    return profiles


def profile_alias_base(name: str, folder: str) -> str:
    name = name.strip().casefold()
    base = "soyeon" if name in ("소연", "soryeon", "soyeon") else re.sub(r"[^a-z0-9]+", "-", name).strip("-")
    return base or folder.casefold().replace(" ", "-")


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def read_account_state(path: Path | None = None) -> dict:
    try:
        return json.loads((path or account_state_path()).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"accounts": {}, "threads": {}, "limits": {}}


def write_account_state(state: dict, path: Path | None = None) -> None:
    target = path or account_state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)


def account_aliases(profiles: list[dict], emails: dict[str, list[str]], known: dict | None = None) -> list[dict[str, str]]:
    known = known or {}
    out = []
    for profile in profiles:
        existing = {v.get("email_sha256"): alias for alias, v in known.items()
                    if v.get("profile") == profile["folder"] and v.get("email_sha256")}
        if profile["base"] == "soyeon":
            existing = {digest: ("soyeon-" + alias.rsplit("-", 1)[1]
                                 if alias.startswith("soryeon-") and alias.rsplit("-", 1)[1].isdigit() else alias)
                        for digest, alias in existing.items()}
        next_index = max((int(alias.rsplit("-", 1)[1]) for alias in existing.values()
                          if alias.startswith(profile["base"] + "-") and alias.rsplit("-", 1)[1].isdigit()), default=0) + 1
        stable = sorted(set(emails.get(profile["folder"], [])), key=email_hash)
        for email in stable:
            digest = email_hash(email)
            alias = existing.get(digest)
            if alias is None:
                alias = f"{profile['base']}-{next_index}"
                next_index += 1
            out.append({"alias": alias, "folder": profile["folder"], "hash": digest, "email": email})
    return out


def choose_accounts(aliases: list[dict], state: dict, chosen: str = "", now=None) -> list[dict]:
    now = now or dt.datetime.now().astimezone()
    by_alias = {item["alias"]: item for item in aliases}
    if chosen and chosen not in by_alias:
        raise NotSent(f"계정 별명 {chosen!r}을 찾지 못했습니다.")
    ordered = [by_alias[chosen]] if chosen else sorted(
        aliases, key=lambda x: state.get("accounts", {}).get(x["alias"], {}).get("last_used") or "")
    return [item for item in ordered if not (
        (until := state.get("accounts", {}).get(item["alias"], {}).get("cooldown_until")) and
        dt.datetime.fromisoformat(until) > now)]


def may_switch_profile(existing_profiles: list[str], target_profile: str, current_email: str, target_email: str) -> bool:
    """사람이 쓰는 프로필은 그대로 두고, 다른 프로필은 계정을 바꿀 수 있다."""
    if email_hash(current_email) == email_hash(target_email):
        return True
    return bool(target_profile and all(existing_profiles) and target_profile not in existing_profiles)


@dataclass
class Node:
    kind: str
    name: str = ""
    cls: str = ""
    href: str = ""
    kids: list["Node"] = field(default_factory=list)
    raw: object = None    # 누를 때만 쓰는 화면 컨트롤

    def walk(self):
        yield self
        for kid in self.kids:
            yield from kid.walk()


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def clean_href(href: str) -> str:
    """원문 주소에 붙은 추적용 꼬리만 뗀다."""
    parts = urllib.parse.urlsplit(href)
    if "utm_" not in parts.query:
        return href
    query = "&".join(p for p in parts.query.split("&") if not p.startswith("utm_"))
    return urllib.parse.urlunsplit(parts._replace(query=query))


def search_url(prompt: str) -> str:
    if not prompt.strip():
        raise NotSent("질문이 비어 있습니다.")
    url = f"{SITE}/search?q=" + urllib.parse.quote(prompt.strip(), safe="")
    if len(url) > MAX_URL:
        raise NotSent(f"질문이 너무 깁니다(주소로 {len(url):,}자, {MAX_URL:,}자까지). 보내지 않았습니다. 줄이거나 나눠 주세요.")
    return url


# ───── 화면 → 답 ─────
def answer_parts(root: Node) -> tuple[Node | None, Node | None, bool]:
    """(질문 묶음, 답 묶음, 끝났나). 마지막 '쿼리 복사' 와 그 뒤 '복사' 단추 사이. '복사' 는 답이 끝나야 생긴다."""
    found: tuple[Node | None, Node | None, bool] = (None, None, False)
    for parent in root.walk():
        names = [k.name if k.kind == "Button" else "" for k in parent.kids]
        if QUERY_COPY not in names:
            continue
        start = len(names) - 1 - names[::-1].index(QUERY_COPY)
        after = parent.kids[start + 1:]
        stop = next((i for i, k in enumerate(after) if k.kind == "Button" and k.name == ANSWER_COPY), None)
        groups = [k for k in after[:stop] if k.kind == "Group" and any(x.name for x in k.walk())]
        answer = groups[-1] if stop is not None and len(groups) > 1 else None
        found = (groups[0] if groups else None, answer, stop is not None)
    return found


def is_busy(root: Node) -> bool:
    return any(n.kind == "Button" and n.name.startswith(STOP) for n in root.walk())


def inline(node: Node) -> str:
    if node.kind in ("Image", "Button"):
        return ""
    if node.kind == "Hyperlink":
        label = " ".join(node.name.replace(TRUSTED, "").split()) or node.href
        return f"[{label}]({clean_href(node.href)})" if node.href else label
    if "group/trigger" in node.cls:   # 여러 출처를 묶은 표시 — 주소는 맨 아래 출처 목록에
        text = " ".join(k.name for k in node.walk() if k.kind == "Text" and not k.kids and k.name.strip())
        return f"(출처 묶음: {text})" if text else ""
    if not node.kids:
        return "" if node.kind == "Group" else node.name.replace("\xa0", " ")
    return "".join(inline(k) for k in node.kids)


def table_md(node: Node) -> str:
    rows = []
    for row in node.kids:
        cells = [k for k in row.kids if k.kind in ("DataItem", "HeaderItem", "Header", "Custom")]
        if cells:
            rows.append([" ".join(inline(c).split()).replace("|", "\\|") for c in cells])
    if not rows:
        return ""
    width = max(map(len, rows))
    rows = [r + [""] * (width - len(r)) for r in rows]

    def line(cells):
        return "| " + " | ".join(cells) + " |"
    return "\n".join([line(rows[0]), line(["---"] * width), *map(line, rows[1:])])


def is_heading(node: Node) -> bool:
    return node.kind == "Text" and "font-semibold" in node.cls and "leading-tight" in node.cls


def blocks(node: Node, depth: int = 0) -> list[str]:
    if node.kind in ("Table", "DataGrid"):
        return [table_md(node)]
    if node.kind == "List":
        out = []
        for item in (k for k in node.kids if k.kind == "ListItem"):
            mark, inner = "- ", []
            for kid in item.kids:
                if kid.kind == "Text" and not kid.kids and re.fullmatch(r"\s*(?:[•◦▪‣]|\d+\.)\s*", kid.name):
                    mark = kid.name.strip() + " " if kid.name.strip()[0].isdigit() else "- "
                else:
                    inner += blocks(kid, depth + 1)
            pad = "  " * depth
            out.append(pad + mark + f"\n{pad}  ".join(x.strip("\n") for x in inner if x.strip()))
        return ["\n".join(out)]
    if is_heading(node):
        return ["## " + " ".join((node.name or inline(node)).split())]
    if any(k is not node and (k.kind in ("Table", "DataGrid", "List") or is_heading(k)) for k in node.walk()):
        return [b for kid in node.kids for b in blocks(kid, depth)]
    if node.kids and any("my-2" in k.cls for k in node.kids):   # 문단 여럿
        return [b for kid in node.kids for b in blocks(kid, depth)]
    text = re.sub(r"[ \t]+", " ", inline(node)).strip()
    return [text] if text else []


def answer_md(node: Node) -> str:
    return "\n\n".join(b for b in blocks(node) if b.strip())


def source_list(root: Node) -> list[tuple[str, str]]:
    """펼친 출처 창의 (제목, 주소). 옆줄의 지난 질문과 섞이지 않게 '출처' 단추가 든 창만 본다."""
    out: list[tuple[str, str]] = []
    for pane in root.walk():
        if not any(k.kind == "Button" and k.name == "출처" for k in pane.kids):
            continue
        for link in pane.walk():
            if link.kind != "Hyperlink" or not link.href.startswith("http"):
                continue
            texts = [k.name for k in link.walk() if k.kind == "Text" and k.name.strip()]
            title = " ".join((texts[1] if len(texts) > 1 else link.name).split())[:160]
            href = clean_href(link.href)
            if href not in {u for _t, u in out}:
                out.append((title, href))
    return out


def thread_text(root: Node) -> str:
    """질문·답이 오가는 자리의 글. 답을 쓰는 중에는 어디까지가 답인지 표시가 없다."""
    found = ""
    for parent in root.walk():
        if any(k.kind == "Button" and k.name == QUERY_COPY for k in parent.kids):
            found = " ".join(n.name for n in parent.walk() if n.kind == "Text" and not n.kids and n.name.strip())
    return found


def screen_stop(root: Node) -> tuple[str, str] | None:
    """(종류, 까닭). 옆줄의 지난 질문(목록)과 질문·답이 오가는 자리는 보지 않는다 — 답 속의 '한도'에 속지 않게."""
    skip = {id(p) for p in root.walk() if any(k.kind == "Button" and k.name == QUERY_COPY for k in p.kids)}

    def seen(node: Node):
        if id(node) in skip or node.kind == "ListItem":
            return
        yield node
        for kid in node.kids:
            yield from seen(kid)
    for node in seen(root):
        text = " ".join(node.name.split())
        if not text or len(text) > 240 or node.kind not in ("Text", "Button", "Hyperlink"):
            continue
        low = text.casefold().replace("’", "'")
        if any(w in low for w in HUMAN_WORDS):
            return "human", "사람 확인 화면이 떴습니다. 코멧 창에서 직접 확인해 주세요."
        if low in ("로그인", "sign in", "log in"):
            return "login", "코멧의 퍼플렉시티 로그인이 풀렸습니다. 코멧 창에서 직접 로그인해 주세요."
        if LIMIT_RE.search(text):
            return "limit", f"사용 한도 안내: {text[:80]}"
    return None


def write_answer(out: str, url: str, answer: str, sources: list[tuple[str, str]], note: str = "",
                 alias: str = "", account_email: str = "") -> None:
    body = f"답한 곳: 코멧(퍼플렉시티 검색)\n" + (f"계정 별명: {alias}\n" if alias else "") + f"대화 주소: {url}\n" + (f"주의: {note}\n" if note else "") + f"\n{answer.strip()}\n"
    if sources:
        body += "\n## 출처 목록\n" + "\n".join(f"- {title} — {href}" for title, href in sources) + "\n"
    if account_email:
        body = re.sub(re.escape(account_email), "[메일 숨김]", body, flags=re.I)
    Path(out).expanduser().write_text(body, encoding="utf-8")


# ───── 창 ─────
class Native:
    def __init__(self) -> None:
        if os.name != "nt":
            raise NotSent("comet_web.py 는 Windows에서 실행합니다.")
        import uiautomation as auto
        import win32con
        import win32gui
        import win32api
        import win32process
        root = Path(__file__).resolve().parents[2]
        sys.path[:0] = [str(root / "skills" / "util-worker-foreman"), str(root / "tools")]
        import chrome_profiles as cp
        import duet_send
        import quiet_window
        import quiet_view
        self.auto, self.win32con, self.win32gui = auto, win32con, win32gui
        self.win32api, self.win32process = win32api, win32process
        self.quiet_window, self.duet, self.cp = quiet_window, duet_send, cp
        self.quiet_view = quiet_view
        self.launch_seconds = 0.0
        self._account_expanded: set[int] = set()
        self._account_cache: dict[int, tuple[str, list[tuple[str, Node]]]] = {}
        self.initial_windows = self.windows()
        self.opened_windows: set[int] = set()

    def windows(self) -> set[int]:
        found: set[int] = set()
        process_names: dict[int, bool] = {}
        gui = self.win32gui

        def add(hwnd, _):
            if gui.IsWindowVisible(hwnd) and gui.GetClassName(hwnd) == "Chrome_WidgetWin_1":
                pid = self.win32process.GetWindowThreadProcessId(hwnd)[1]
                if pid not in process_names:
                    handle = None
                    try:
                        handle = self.win32api.OpenProcess(0x0410, False, pid)
                        process_names[pid] = self.win32process.GetModuleFileNameEx(handle, 0).casefold().endswith("\\comet.exe")
                    except Exception:
                        process_names[pid] = False
                    finally:
                        if handle:
                            self.win32api.CloseHandle(handle)
                if process_names[pid]:
                    found.add(hwnd)
        gui.EnumWindows(add, None)
        return found

    def main_process(self) -> tuple[int, bool]:
        """켜져 있는 코멧 본체의 (pid, 화면 읽기 옵션으로 켜졌나). 안 켜졌으면 (0, False)."""
        script = "Get-CimInstance Win32_Process -Filter \"Name='comet.exe'\" | % { \"$($_.ProcessId)|$($_.CommandLine)\" }"
        done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        for line in done.stdout.splitlines():
            pid, _, command = line.partition("|")
            if pid.strip().isdigit() and "--type=" not in command:
                return int(pid), "--force-renderer-accessibility" in command
        return 0, False

    def launch(self, url: str, profile_directory: str | None = None) -> int:
        exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Perplexity" / "Comet" / "Application" / "comet.exe"
        if not exe.is_file():
            raise NotSent("이 PC 에서 코멧을 찾지 못했습니다.")
        pid, readable = self.main_process()
        if pid and not readable:   # 이 옵션은 본체가 처음 켜질 때만 먹는다
            raise NotSent("코멧이 이미 열려 있어 화면을 읽을 수 없습니다. 코멧 창을 모두 닫고 다시 시켜 주세요. 보내지 않았습니다.")
        before, started, hwnd = self.windows(), time.monotonic(), 0
        box = [pid]                # 이미 켜져 있으면 새 창도 본체의 것이다
        with self.quiet_window.quiet_windows(lambda: box[0]):
            profile_arg = [f"--profile-directory={profile_directory}"] if profile_directory else []
            proc = subprocess.Popen([str(exe), *profile_arg, *([] if pid else self.cp.RENDER_FLAGS), "--new-window", url])
            box[0] = pid or proc.pid
            while not hwnd and time.monotonic() - started < 45:
                time.sleep(.2)
                hwnd = next((h for h in self.windows() - before if "perplexity.ai" in (self.cp.page_url(h) or "")), 0)
        self.launch_seconds = time.monotonic() - started
        if not hwnd:
            raise CometWebError("코멧 창이 45초 안에 안 떴습니다. 질문이 갔을 수도 있으니 코멧의 지난 대화부터 봐 주세요.")
        self.opened_windows.add(hwnd)
        return hwnd

    def _act(self, hwnd: int, node: Node, pattern: str) -> bool:
        end = time.monotonic() + 60
        while self.duet.idle() < 1.5:
            if time.monotonic() >= end:
                return False
            time.sleep(.1)
        def invoke():
            pid = self.auto.PatternId
            if pattern in ("ExpandCollapse", "Collapse") and node.raw.GetPattern(pid.ExpandCollapsePattern):
                action = node.raw.GetExpandCollapsePattern()
                (action.Collapse if pattern == "Collapse" else action.Expand)(waitTime=0)
            else:
                action = node.raw.GetPattern(pid.InvokePattern)
                if action is None:
                    raise CometWebError("화면 단추가 바뀌어 다시 읽어야 합니다.")
                action.Invoke(waitTime=0)
        try:
            tool_window = hwnd in self.opened_windows and self.duet.idle() >= 1.5
            self.duet.quietly(hwnd, self.win32gui.GetForegroundWindow(), invoke, settle=.2, must=tool_window)
        except SystemExit as exc:
            raise CometWebError(str(exc)) from exc
        return True

    def _account_button(self, hwnd: int) -> Node:
        def candidate(nodes):
            eligible = [
                x for i, x in enumerate(nodes)
                if x.kind == "Button"
                and any(y.kind == "Button" and y.name == "업그레이드" for y in nodes[i + 1:i + 12])
                and x.name not in ("세션 작업", "업그레이드")
            ]
            return eligible[-1] if eligible else None

        def ready(root):
            nodes = list(root.walk()) if root is not None else []
            return (any(x.kind == "Button" and x.name == "검색" for x in nodes)
                    and candidate(nodes) is not None)

        end = time.monotonic() + 35
        nudged = False
        while time.monotonic() < end:
            root = self.page(hwnd)
            nodes = list(root.walk())
            if any(x.kind == "Button" and x.name == "검색" for x in nodes):
                button = candidate(nodes)
                if button:
                    return button
            if not nudged and time.monotonic() + 29 < end:
                self.quiet_view.read(
                    hwnd, lambda: self.page(hwnd),
                    ready, seconds=8,
                )
                nudged = True
            time.sleep(.25)
        raise CometWebError("계정 이름 단추를 찾지 못했습니다.")

    def account_menu(self, hwnd: int) -> tuple[str, list[tuple[str, Node]]]:
        """현재 메일과 선택 가능한 메일을 읽는다. 원문은 호출자 메모리에만 둔다."""
        if hwnd in self._account_cache:
            return self._account_cache[hwnd]
        avatar = self._account_button(hwnd)
        try:
            acted = self._act(hwnd, avatar, "ExpandCollapse")
        except CometWebError:
            avatar = self._account_button(hwnd)
            acted = self._act(hwnd, avatar, "ExpandCollapse")
        if not acted:
            raise CometWebError("계정 이름 단추를 누르지 못했습니다.")
        time.sleep(1.2)
        menu = list(self.page(hwnd).walk())
        # 최근 화면은 계정 MenuItem의 Name에서 '계정 전환' 문구가 빠지고 메일만 노출한다.
        # 계정 메일이 든 MenuItem 하나만 전환 트리거로 삼는다.
        switch = next((x for x in menu if x.kind == "MenuItem" and
                       re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", x.name)), None)
        if switch is None:
            raise CometWebError("계정 전환 메뉴를 찾지 못했습니다.")
        switch_text = " ".join(x.name for x in switch.walk())
        current_match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", switch_text)
        if not current_match:
            raise CometWebError("현재 계정 메일을 화면에서 확인하지 못했습니다.")
        current = current_match.group(0)
        before = {(x.kind, x.name) for x in menu}
        if not self._act(hwnd, switch, "ExpandCollapse"):
            raise CometWebError("계정 전환 목록을 열지 못했습니다.")
        self._account_expanded.add(hwnd)
        time.sleep(1.2)
        nodes = list(self.page(hwnd).walk())
        choices = []
        for node in nodes:
            if node.kind != "MenuItem" or (node.kind, node.name) in before:
                continue
            # 어떤 프로필은 MenuItem.Name이 비고 메일이 자식 Text에만 있다.
            for child in node.walk():
                for email in re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", child.name):
                    if all(email.casefold() != old.casefold() for old, _ in choices):
                        choices.append((email, node))
        self._account_cache[hwnd] = (current, choices)
        return current, choices

    def _collapse_account_menu(self, hwnd: int) -> None:
        if hwnd not in self._account_expanded:
            return
        avatar = self._account_button(hwnd)
        self._act(hwnd, avatar, "Collapse")
        self._account_expanded.discard(hwnd)
        self._account_cache.pop(hwnd, None)
        time.sleep(.3)

    def select_account(self, hwnd: int, email: str) -> bool:
        current, choices = self.account_menu(hwnd)
        if email.casefold() == current.casefold():
            self._collapse_account_menu(hwnd)
            return True
        target = next((node for value, node in choices if value.casefold() == email.casefold()), None)
        if target is None:
            raise CometWebError("고른 계정이 화면 목록에 없습니다. 전송하지 않았습니다.")
        if not self._act(hwnd, target, "Invoke"):
            raise CometWebError("계정 선택 전에 손이 계속 바빴습니다. 전송하지 않았습니다.")
        self._account_expanded.discard(hwnd)
        self._account_cache.pop(hwnd, None)
        time.sleep(2.5)
        observed, _ = self.account_menu(hwnd)
        self._collapse_account_menu(hwnd)
        if observed.casefold() != email.casefold():
            raise CometWebError("바뀐 계정을 화면에서 확인하지 못했습니다. 전송하지 않았습니다.")
        return True

    def url(self, hwnd: int) -> str:
        url = self.cp.page_url(hwnd) or ""
        return url if not url or url.startswith("http") else "https://www." + url.removeprefix("www.")

    def page(self, hwnd: int) -> Node:
        """웹 화면만 베껴 온다. 브라우저 도구 막대에는 늘 '중지' 단추가 있어 섞이면 안 된다."""
        def copy(control, depth=0) -> Node:
            kind = control.ControlTypeName.removesuffix("Control")
            href = (control.GetValuePattern().Value or "") if kind == "Hyperlink" else ""
            node = Node(kind, control.Name or "", control.ClassName or "", href, raw=control)
            if depth < 80:
                node.kids = [copy(k, depth + 1) for k in control.GetChildren()]
            return node

        def docs(control, depth=0):
            if control.ControlTypeName == "DocumentControl" and control.AutomationId == "RootWebArea":
                yield copy(control)
            elif depth < 30:
                for kid in control.GetChildren():
                    yield from docs(kid, depth + 1)
        error: Exception | None = None
        for _ in range(5):         # 답이 그려지는 동안에는 컨트롤이 사라져 COM 오류가 난다
            try:
                return Node("Page", kids=list(docs(self.auto.ControlFromHandle(hwnd))))
            except Exception as exc:
                error = exc
                time.sleep(.6)
        raise CometWebError(f"코멧 화면을 읽지 못했습니다({type(error).__name__}).")

    def press(self, hwnd: int, node: Node) -> bool:
        """손이 1.5초 쉴 때만 누른다. 60초 안에 못 쉬면 누르지 않는다."""
        end = time.monotonic() + 60
        while self.duet.idle() < 1.5:
            if time.monotonic() >= end:
                return False
            time.sleep(.1)
        try:
            self.duet.quietly(hwnd, self.win32gui.GetForegroundWindow(),
                              lambda: node.raw.GetInvokePattern().Invoke(waitTime=0), settle=.2,
                              must=hwnd in self.opened_windows and self.duet.idle() >= 1.5)
        except SystemExit as exc:
            raise CometWebError(str(exc)) from exc
        return True

    def window_profile(self, hwnd: int) -> str:
        """툴바의 AvatarToolbarButton 이름으로 이 창의 Comet 프로필을 찾는다."""
        root = self.auto.ControlFromHandle(hwnd)
        stack = [root]
        while stack:
            control = stack.pop()
            try:
                if control.AutomationId == "AvatarToolbarButton":
                    label = (control.Name or "").strip().casefold()
                    info = json.loads((COMET_DATA / "Local State").read_text(encoding="utf-8"))
                    for profile in comet_profiles():
                        display = str(info.get("profile", {}).get("info_cache", {}).get(profile["folder"], {}).get("name", "")).strip().casefold()
                        if label and label in {display, profile["base"], profile["folder"].casefold()}:
                            return profile["folder"]
                stack.extend(control.GetChildren())
            except Exception:
                continue
        return ""

    def close(self, hwnd: int) -> None:
        self._account_expanded.discard(hwnd)
        self._account_cache.pop(hwnd, None)
        try:
            if self.win32gui.IsWindow(hwnd):
                self.win32gui.PostMessage(hwnd, self.win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass


# ───── 묻기·읽기 ─────
def wait_answer(n, hwnd: int, prompt: str, timeout: float) -> str:
    """답이 끝날 때까지 기다린다. 끝 = '복사' 단추가 생김 + '응답 중지' 가 없음 + 두 번 읽어 같음."""
    end, previous, misses, last, still = time.monotonic() + timeout, "", 0, "", 0
    first = squash(next((line for line in prompt.splitlines() if line.strip()), ""))
    while time.monotonic() < end:
        try:
            root = n.page(hwnd)
            misses = 0
        except CometWebError:
            misses += 1
            if misses >= 5:
                raise
            time.sleep(1)
            continue
        stop = screen_stop(root)
        if stop:
            if stop[0] == "human":
                web_stop.human_check("comet")
            raise (LimitReached if stop[0] == "limit" else NeedsPerson)(stop[1])
        query, answer, done = answer_parts(root)
        if query and first and first not in squash("".join(x.name for x in query.walk() if not x.kids)):
            raise CometWebError("화면의 질문이 보낸 글과 다릅니다. 답을 저장하지 않았습니다.")
        if done and answer and not is_busy(root):
            text = answer_md(answer)
            if text and text == previous:
                return text
            previous = text
        now = thread_text(root)
        still = still + 1 if now and now == last and not done and not is_busy(root) else 0
        last = now
        if still >= 10:            # 쓰지도 끝나지도 않음 — 한도·오류 안내가 답 자리에 떴을 때
            message = f"답이 나오다 멈췄습니다. 화면의 마지막 글: {now[-120:]}"
            if LIMIT_RE.search(now) and not answer:
                raise LimitReached(message)
            raise CometWebError(message)
        time.sleep(1.5)
    raise CometWebError(f"{timeout:.0f}초 안에 답이 끝나지 않았습니다.")


def read_sources(n, hwnd: int) -> tuple[list[tuple[str, str]], str]:
    """(출처 목록, 못 읽은 까닭). 답은 이미 받았으니 여기서 실패해도 답은 남긴다."""
    try:
        buttons = [b for b in n.page(hwnd).walk() if b.kind == "Button" and re.fullmatch(r"\d+개 출처", b.name)]
        if not buttons:
            return [], "출처 목록 단추가 없음"
        if not n.press(hwnd, buttons[-1]):
            return [], "손이 계속 바빠 출처 목록을 펴지 못함"
        rows: list[tuple[str, str]] = []
        for _ in range(8):
            time.sleep(.7)
            rows = source_list(n.page(hwnd))
            if rows:
                break
        want = int(re.match(r"\d+", buttons[-1].name).group())
        return rows, "" if len(rows) >= want else f"출처 {want}개 가운데 {len(rows)}개만 읽음"
    except Exception as exc:
        return [], f"출처 목록을 못 읽음({type(exc).__name__})"


def run(prompt: str, out: str, timeout: float = 900, again: bool = False, url: str = "", native=None,
        profile_directory: str | None = None, alias: str = "", account_email: str = "",
        on_sent=None, state_path: Path | None = None) -> str:
    """url 이 있으면 그 대화를 읽기만 한다(보내지 않음)."""
    target = url or search_url(prompt)
    if not url:
        blocked = web_stop.blocked("comet")
        if blocked:
            raise NotSent(blocked)
        if not again and web_stop.repeat_blocked("comet", prompt):
            raise NotSent("오늘 이미 보냈는데 답을 못 받은 질문입니다. 코멧의 지난 대화를 `read --url` 로 읽어 보고, 정말 안 갔을 때만 --again 을 붙입니다.")
    n = native or Native()
    hwnd, chat, keep = 0, url, False
    if not url:
        web_stop.record_failed("comet", prompt)   # 여는 것이 곧 보내기다 — 도중에 꺼져도 두 번 안 가게 먼저 적는다
    try:
        try:
            hwnd = (n.launch(target, profile_directory=profile_directory)
                    if profile_directory else n.launch(target))
            if not url and on_sent:
                on_sent()
        except NotSent:
            if not url:
                web_stop.record_success("comet", prompt)
            raise
        try:
            answer = wait_answer(n, hwnd, prompt, timeout)
        except CometWebError as exc:
            chat = n.url(hwnd) or chat
            keep = isinstance(exc, NeedsPerson)
            if chat and not url and alias:
                state = read_account_state(state_path)
                state.setdefault("threads", {})[chat] = {"alias": alias, "last_used": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
                write_account_state(state, state_path)
            tail = "" if url else f"\n질문은 이미 갔을 수 있습니다. 다시 보내지 말고 읽어 주세요: read --url {chat}"
            raise type(exc)(f"{exc}{tail}") from exc
        chat = n.url(hwnd) or chat
        write_answer(out, chat, answer, [], alias=alias, account_email=account_email)        # 출처를 펴다 막혀도 답은 남게
        sources, note = read_sources(n, hwnd)
        write_answer(out, chat, answer, sources, note, alias, account_email)
        if not url:
            web_stop.record_success("comet", prompt)
        tables = len(re.findall(r"^\| ---", answer, re.M))
        return (f"코멧: 답 저장 ({out}) — {len(answer):,}자 · 표 {tables}개 · 출처 {len(sources)}개"
                f"{' · ' + note if note else ''}\n대화: {chat}")
    finally:
        if hwnd and not keep:
            n.close(hwnd)


def _open_profile(n: Native, folder: str) -> int:
    hwnd = n.launch(SITE, profile_directory=folder)
    try:
        n._account_button(hwnd)  # 기다릴 때까지 화면이 그려졌는지 확인
    except Exception:
        n.close(hwnd)
        raise
    return hwnd


def refresh_accounts(n=None, state_path: Path | None = None, only_profile: str = "") -> list[dict[str, str]]:
    n = n or Native()
    profiles = [p for p in comet_profiles() if not only_profile or p["folder"] == only_profile]
    visible: dict[str, list[str]] = {}
    state = read_account_state(state_path)
    for profile in profiles:
        hwnd = _open_profile(n, profile["folder"])
        try:
            current, choices = n.account_menu(hwnd)
            visible[profile["folder"]] = list(dict.fromkeys([current, *(email for email, _ in choices)]))
        finally:
            n.close(hwnd)
    aliases = account_aliases(profiles, visible, state.get("accounts", {}))
    known = state.get("accounts", {})
    refreshed_hashes = {item["hash"] for item in aliases}
    alias_by_hash = {item["hash"]: item["alias"] for item in aliases}
    old_alias_by_hash = {value.get("email_sha256"): alias for alias, value in known.items()}
    prior_by_hash = {value.get("email_sha256"): value for value in known.values()}
    used_by_alias: dict[str, str] = {}
    for thread in state.get("threads", {}).values():
        alias, used = thread.get("alias"), thread.get("last_used", "")
        if alias and used and (alias not in used_by_alias or used > used_by_alias[alias]):
            used_by_alias[alias] = used
    for thread in state.get("threads", {}).values():
        old_alias = thread.get("alias")
        digest = next((h for h, alias in old_alias_by_hash.items() if alias == old_alias), None)
        if digest in alias_by_hash:
            thread["alias"] = alias_by_hash[digest]
    updated = {alias: value for alias, value in known.items()
               if not (value.get("profile") in {p["folder"] for p in profiles} and value.get("email_sha256") in refreshed_hashes)}
    updated.update({item["alias"]: {
        "profile": item["folder"], "email_sha256": item["hash"],
        "last_used": prior_by_hash.get(item["hash"], {}).get("last_used") or used_by_alias.get(item["alias"]),
        "cooldown_until": prior_by_hash.get(item["hash"], {}).get("cooldown_until"),
    } for item in aliases})
    state["accounts"] = updated
    write_account_state(state, state_path)
    # 화면에 보이는 이메일은 메모리에서만 유지한다.
    return aliases


def account_rows(state_path: Path | None = None) -> list[str]:
    state = read_account_state(state_path)
    now = dt.datetime.now().astimezone()
    rows = []
    for alias, item in sorted(state.get("accounts", {}).items()):
        until = item.get("cooldown_until")
        resting = bool(until and dt.datetime.fromisoformat(until) > now)
        rows.append(f"{alias} · 마지막 사용 {item.get('last_used') or '없음'} · {'쉼 ' + until if resting else '쉼 아님'}")
    return rows


def ask_account(prompt: str, out: str, timeout: float = 900, again: bool = False,
                chosen: str = "", native=None, state_path: Path | None = None) -> str:
    """가장 오래 쉬지 않은 계정을 골라 묻고, 한도일 때만 다음 계정에 한 번 넘긴다."""
    if prompt.count("??") > 3 and not re.search(r"[가-힣ㄱ-ㅎㅏ-ㅣ]", prompt):
        raise NotSent("질문 파일의 글자가 깨져 있습니다. UTF-8 로 다시 저장해 주세요")
    n = native or Native()
    with account_lock(state_path):
        state = read_account_state(state_path)
        profiles = comet_profiles()
        if state.get("accounts"):
            aliases = [{"alias": alias, "folder": item["profile"], "hash": item["email_sha256"]}
                       for alias, item in state["accounts"].items() if item.get("profile") in {p["folder"] for p in profiles}]
        else:
            aliases = refresh_accounts(n, state_path)
            state = read_account_state(state_path)
        now = dt.datetime.now().astimezone()
        candidates = choose_accounts(aliases, state, chosen, now)
        if not candidates:
            next_times = [v["cooldown_until"] for v in state["accounts"].values() if v.get("cooldown_until")]
            raise NotSent("모든 코멧 계정이 쉬는 중입니다. 가장 이른 해제 시각: " + (min(next_times) if next_times else "확인 필요"))
        failures = []
        for item in candidates:
            # 후보가 고른 프로필 하나만 연다. 현재 계정이 목표면 메뉴 선택은 생략한다.
            hwnd = _open_profile(n, item["folder"])
            start_email, changed = "", False
            try:
                start_email, choices = n.account_menu(hwnd)
                target = next((email for email, _ in [(start_email, None), *choices]
                               if email_hash(email) == item["hash"]), "")
                if not target:
                    # 상태 해시와 메뉴가 안 맞으면 이 프로필만 다시 읽고 한 번 맞춘다.
                    n._collapse_account_menu(hwnd)
                    refreshed = refresh_accounts(n, state_path, only_profile=item["folder"])
                    fresh = next((x for x in refreshed if x["hash"] == item["hash"]), None)
                    if fresh:
                        item["alias"] = fresh["alias"]
                        target = fresh["email"]
                    if not target:
                        if chosen:
                            raise NotSent("선택한 계정을 화면에서 찾지 못했습니다. 보내지 않았습니다.")
                        failures.append(item["alias"] + "(화면 목록에 없음)")
                        continue
                open_profiles = [n.window_profile(existing) for existing in n.initial_windows]
                if not may_switch_profile(open_profiles, item["folder"], start_email, target):
                    # 이 프로필의 선생님 창은 건드리지 않고 다음 계정 후보로 간다.
                    failures.append(item["alias"] + "(프로필 사용 중)")
                    continue
                if email_hash(start_email) != item["hash"]:
                    n.select_account(hwnd, target)
                    changed = True
                try:
                    def record_used():
                        state = read_account_state(state_path)
                        state["accounts"][item["alias"]]["last_used"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
                        write_account_state(state, state_path)

                    result = run(prompt, out, timeout, again, native=n,
                                 profile_directory=item["folder"], alias=item["alias"], account_email=target,
                                 on_sent=record_used)
                    state = read_account_state(state_path)
                    state["accounts"][item["alias"]]["cooldown_until"] = None
                    chat = re.search(r"대화: (https://\S+)", result)
                    if chat:
                        state["threads"][chat.group(1)] = {"alias": item["alias"], "last_used": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
                    write_account_state(state, state_path)
                    return result
                except LimitReached as exc:
                    web_stop.record_success("comet", prompt)  # 확인된 한도는 미전송이므로 다음 계정에서 보낼 수 있다
                    until = (dt.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1))
                    state = read_account_state(state_path)
                    state["accounts"][item["alias"]]["cooldown_until"] = until.isoformat(timespec="seconds")
                    safe_text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[메일 숨김]", str(exc))
                    state["limits"][item["alias"]] = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "message": safe_text[:300]}
                    write_account_state(state, state_path)
                    failures.append(item["alias"])
                    # 다음 계정으로 같은 질문은 확인된 한도에서만 딱 한 번씩 진행.
                    continue
            finally:
                try:
                    if start_email and changed:
                        try:
                            n.select_account(hwnd, start_email)
                        except (CometWebError, SystemExit) as restore_error:
                            raise CometWebError(f"원래 계정 복귀 확인 실패: {restore_error}") from restore_error
                finally:
                    n.close(hwnd)
        raise NotSent("사용 가능한 계정에서 보내지 못했습니다: " + ", ".join(failures))


def read_account(url: str, out: str, timeout: float, native=None, state_path: Path | None = None) -> str:
    n = native or Native()
    with account_lock(state_path):
        state = read_account_state(state_path)
        known = state.get("threads", {}).get(url)
        aliases = [{"alias": a, "folder": v["profile"], "hash": v["email_sha256"]}
                   for a, v in state.get("accounts", {}).items() if v.get("profile") and v.get("email_sha256")]
        item = next((x for x in aliases if known and x["alias"] == known.get("alias")), None)
        if item is None and known:
            raise NotSent("이 대화를 보낸 계정을 현재 화면에서 확인하지 못했습니다.")
        if item is None:
            profiles = comet_profiles()
            hwnd = n.launch(url)
            item = None
            start_email = ""
            try:
                start_email, _ = n.account_menu(hwnd)
                profile = next((p for p in profiles if p["folder"] == n.window_profile(hwnd)), None)
                if profile:
                    item = {"alias": profile["base"] + "-?", "folder": profile["folder"], "hash": email_hash(start_email), "email": start_email}
                if not item:
                    raise NotSent("이 대화 주소는 기록에 없고, 현재 켜진 계정에서 찾지 못했습니다.")
                result = run("", out, timeout, url=url, native=n, profile_directory=item["folder"], alias=item["alias"], account_email=start_email)
                return result
            finally:
                n.close(hwnd)
        hwnd = _open_profile(n, item["folder"])
        start_email, changed = "", False
        try:
            start_email, choices = n.account_menu(hwnd)
            visible = [(start_email, None), *choices]
            target = next((email for email, _ in visible if email_hash(email) == item["hash"]), "")
            if not target:
                raise NotSent("기록된 계정을 화면 목록에서 찾지 못했습니다. 대화를 열지 않았습니다.")
            existing_profiles = [n.window_profile(existing) for existing in n.initial_windows]
            if not may_switch_profile(existing_profiles, item["folder"], start_email, target):
                raise NotSent("코멧을 사용 중인 기존 창이 있어 계정을 바꾸지 않았습니다.")
            if email_hash(start_email) != item["hash"]:
                n.select_account(hwnd, target)
                changed = True
            result = run("", out, timeout, url=url, native=n, profile_directory=item["folder"], alias=item["alias"], account_email=target)
            return result
        finally:
            try:
                if start_email and changed:
                    try:
                        n.select_account(hwnd, start_email)
                    except (CometWebError, SystemExit) as restore_error:
                        raise CometWebError(f"원래 계정 복귀 확인 실패: {restore_error}") from restore_error
            finally:
                n.close(hwnd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ask = sub.add_parser("ask", help="새 질문을 보내고 답을 저장")
    ask.add_argument("--prompt-file", required=True)
    ask.add_argument("--again", action="store_true", help="정말 안 간 것을 확인한 뒤 같은 질문을 다시 보냄")
    ask.add_argument("--account", help="코멧 계정 별명(생략하면 오래 안 쓴 계정)")
    read = sub.add_parser("read", help="이미 보낸 대화를 읽어 저장(보내지 않음)")
    read.add_argument("--url", required=True)
    accounts = sub.add_parser("accounts", help="프로필별 코멧 계정·마지막 사용·쉼 상태")
    accounts.add_argument("--refresh", action="store_true", help="두 프로필의 계정 목록을 다시 읽음")
    for each in (ask, read):
        each.add_argument("--out", required=True)
        each.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "accounts":
            with account_lock():
                refresh_accounts()
            for row in account_rows():
                print(row)
        elif args.cmd == "read":
            if not re.match(r"https://(?:www\.)?perplexity\.ai/(?:session|search|thread)/", args.url):
                raise NotSent("퍼플렉시티 대화 주소가 아닙니다.")
            print(read_account(args.url, args.out, args.timeout))
        else:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
            print(ask_account(prompt, args.out, args.timeout, args.again, args.account))
        return 0
    except (CometWebError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
