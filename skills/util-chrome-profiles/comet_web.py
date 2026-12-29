"""코멧(퍼플렉시티 브라우저)에 새 질문을 보내고 답·표·원문 주소를 마크다운으로 저장한다 (ISSUE-289).

    python comet_web.py ask  --prompt-file 질문.txt --out 답.md [--timeout 900] [--again]
    python comet_web.py read --url https://www.perplexity.ai/session/… --out 답.md   # 이미 보낸 대화 다시 읽기

입력칸은 프로그램이 넣은 글을 받지 않는다. 그래서 질문을 실은 주소를 창 뒤에서 연다 — 여는 것이 곧 보내는 것이다.
"""
from __future__ import annotations

import argparse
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


class CometWebError(RuntimeError):
    pass


class NotSent(CometWebError):
    """질문이 안 간 것이 분명함."""


class NeedsPerson(CometWebError):
    """사람이 그 창에서 해야 함 — 창을 닫지 않는다."""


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


def write_answer(out: str, url: str, answer: str, sources: list[tuple[str, str]], note: str = "") -> None:
    body = f"답한 곳: 코멧(퍼플렉시티 검색)\n대화 주소: {url}\n" + (f"주의: {note}\n" if note else "") + f"\n{answer.strip()}\n"
    if sources:
        body += "\n## 출처 목록\n" + "\n".join(f"- {title} — {href}" for title, href in sources) + "\n"
    Path(out).expanduser().write_text(body, encoding="utf-8")


# ───── 창 ─────
class Native:
    def __init__(self) -> None:
        if os.name != "nt":
            raise NotSent("comet_web.py 는 Windows에서 실행합니다.")
        import uiautomation as auto
        import win32con
        import win32gui
        root = Path(__file__).resolve().parents[2]
        sys.path[:0] = [str(root / "skills" / "util-worker-foreman"), str(root / "tools")]
        import chrome_profiles as cp
        import duet_send
        import quiet_window
        self.auto, self.win32con, self.win32gui = auto, win32con, win32gui
        self.quiet_window, self.duet, self.cp = quiet_window, duet_send, cp
        self.launch_seconds = 0.0

    def windows(self) -> set[int]:
        found: set[int] = set()
        gui = self.win32gui

        def add(hwnd, _):
            if gui.IsWindowVisible(hwnd) and gui.GetClassName(hwnd) == "Chrome_WidgetWin_1":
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

    def launch(self, url: str) -> int:
        exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Perplexity" / "Comet" / "Application" / "comet.exe"
        if not exe.is_file():
            raise NotSent("이 PC 에서 코멧을 찾지 못했습니다.")
        pid, readable = self.main_process()
        if pid and not readable:   # 이 옵션은 본체가 처음 켜질 때만 먹는다
            raise NotSent("코멧이 이미 열려 있어 화면을 읽을 수 없습니다. 코멧 창을 모두 닫고 다시 시켜 주세요. 보내지 않았습니다.")
        before, started, hwnd = self.windows(), time.monotonic(), 0
        box = [pid]                # 이미 켜져 있으면 새 창도 본체의 것이다
        with self.quiet_window.quiet_windows(lambda: box[0]):
            proc = subprocess.Popen([str(exe), *([] if pid else self.cp.RENDER_FLAGS), "--new-window", url])
            box[0] = pid or proc.pid
            while not hwnd and time.monotonic() - started < 45:
                time.sleep(.2)
                hwnd = next((h for h in self.windows() - before if "perplexity.ai" in (self.cp.page_url(h) or "")), 0)
        self.launch_seconds = time.monotonic() - started
        if not hwnd:
            raise CometWebError("코멧 창이 45초 안에 안 떴습니다. 질문이 갔을 수도 있으니 코멧의 지난 대화부터 봐 주세요.")
        return hwnd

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
        self.duet.quietly(hwnd, self.win32gui.GetForegroundWindow(),
                          lambda: node.raw.GetInvokePattern().Invoke(waitTime=0), settle=.2)
        return True

    def close(self, hwnd: int) -> None:
        self.win32gui.PostMessage(hwnd, self.win32con.WM_CLOSE, 0, 0)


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
            raise (CometWebError if stop[0] == "limit" else NeedsPerson)(stop[1])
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
            raise CometWebError(f"답이 나오다 멈췄습니다. 화면의 마지막 글: {now[-120:]}")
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


def run(prompt: str, out: str, timeout: float = 900, again: bool = False, url: str = "", native=None) -> str:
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
            hwnd = n.launch(target)
        except NotSent:
            if not url:
                web_stop.record_success("comet", prompt)
            raise
        try:
            answer = wait_answer(n, hwnd, prompt, timeout)
        except CometWebError as exc:
            chat = n.url(hwnd) or chat
            keep = isinstance(exc, NeedsPerson)
            tail = "" if url else f"\n질문은 이미 갔을 수 있습니다. 다시 보내지 말고 읽어 주세요: read --url {chat}"
            raise CometWebError(f"{exc}{tail}") from exc
        chat = n.url(hwnd) or chat
        write_answer(out, chat, answer, [])        # 출처를 펴다 막혀도 답은 남게
        sources, note = read_sources(n, hwnd)
        write_answer(out, chat, answer, sources, note)
        if not url:
            web_stop.record_success("comet", prompt)
        tables = len(re.findall(r"^\| ---", answer, re.M))
        return (f"코멧: 답 저장 ({out}) — {len(answer):,}자 · 표 {tables}개 · 출처 {len(sources)}개"
                f"{' · ' + note if note else ''}\n대화: {chat}")
    finally:
        if hwnd and not keep:
            n.close(hwnd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ask = sub.add_parser("ask", help="새 질문을 보내고 답을 저장")
    ask.add_argument("--prompt-file", required=True)
    ask.add_argument("--again", action="store_true", help="정말 안 간 것을 확인한 뒤 같은 질문을 다시 보냄")
    read = sub.add_parser("read", help="이미 보낸 대화를 읽어 저장(보내지 않음)")
    read.add_argument("--url", required=True)
    for each in (ask, read):
        each.add_argument("--out", required=True)
        each.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "read":
            if not re.match(r"https://(?:www\.)?perplexity\.ai/(?:session|search|thread)/", args.url):
                raise NotSent("퍼플렉시티 대화 주소가 아닙니다.")
            print(run("", args.out, args.timeout, url=args.url))
        else:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
            print(run(prompt, args.out, args.timeout, args.again))
        return 0
    except (CometWebError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
