"""복사해 온 명령을 명령 창에 붙여 실행하면, 끝났을 때 그 결과를 집어 낸다 (ISSUE-191).

사람이 고르고 실행한다. 여기서는 읽기만 한다: 명령 창 글(PowerShell·cmd)을 프롬프트마다 나누고, 대화에서 복사한 명령과
똑같은 입력이 새로 생겼는지·그 뒤에 다음 프롬프트가 떴는지(=끝남)를 본다. 화면·클립보드를 바꾸지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

TERMINAL_CLASSES = ("CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass")
COPY_KEEP_SEC = 15 * 60       # 복사한 뒤(또는 그 명령이 끝난 뒤) 이만큼만 명령 창을 지켜본다
TRAIL_SEC = 10 * 60           # 복사한 명령에 이어 손으로 친 것을 같은 대화 것으로 보는 동안
ENTER_WAIT_SEC = 5            # 마지막 줄이 이만큼 Enter 를 기다리면 앞줄 결과부터 넘긴다(ISSUE-240)
TYPED_WAIT_SEC = 30           # 출력 없이 가만있는 입력(치다 만 글일 수 있음)은 이만큼만 '도는 중'으로 본다
MAX_COPIES = 12
MAX_CODE_CHARS = 20000
RESULT_CHARS = 3500           # 더 길면 claude.ai 가 첨부 조각으로 바꿀 수 있어 들어갔는지 확인하기 어렵다
_TAG = r"(?:\([^)\n]{1,60}\)\s?)?(?:\[[^\]\n]{1,60}\]\s?)?"
PROMPT_RE = re.compile(rf"^{_TAG}(?:PS [^>\n]{{1,260}}>|[A-Za-z]:\\[^>|<*?\"\n]{{0,260}}>)")


def compact(text: str) -> str:
    return "".join((text or "").replace("\0", "").split())   # PC 사이 클립보드가 끝에 \0 을 붙여 놓기도 함(ISSUE-240)


@dataclass
class Entry:
    """프롬프트 한 번: lines[0] 은 프롬프트를 뗀 입력, 그 아래는 이어 쓴 줄(>>)과 출력."""
    prompt: str
    lines: list[str]
    waiting: bool = False   # 맨 끝 입력이 Enter 를 기다리는 중(커서가 아직 그 줄에 있음, ISSUE-240)

    def text(self) -> str:
        return "\n".join([(self.prompt + " " + self.lines[0].strip()).rstrip(), *self.lines[1:]]).rstrip()


def parse_entries(text: str) -> list[Entry]:
    out: list[Entry] = []
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        m = PROMPT_RE.match(line)
        if m:
            out.append(Entry(m.group(0), [line[m.end():]]))
        elif out:
            out[-1].lines.append(line)
    return out


STRAY_CHARS = 2   # Enter 를 기다리는 줄 끝에 딸려 붙은 글자(단축키를 누르다 남은 E 등)는 이만큼 봐준다


def _consume(entry: Entry, code: list[str]) -> int:
    """이 프롬프트의 입력이 code 앞쪽 몇 줄과 똑같은지. 다르면 0."""
    used, pos, lines = 0, 0, entry.lines
    while used < len(code) and pos < len(lines):
        if used:
            if not lines[pos].startswith(">>"):
                break
            if not compact(lines[pos][2:]):   # 빈 줄
                pos += 1
                continue
        got = ""
        start = pos
        while pos < len(lines):
            piece = lines[pos][2:] if used and pos == start else lines[pos]
            got += compact(piece)
            pos += 1
            if got == code[used] or not code[used].startswith(got):
                break   # 창 폭에서 접혀 줄이 나뉜 것이면 이어 붙여 본다
        if got != code[used] and not (
                entry.waiting and got.startswith(code[used]) and len(got) - len(code[used]) <= STRAY_CHARS):
            return 0
        used += 1
    return used


def code_lines(code: str) -> list[str]:
    return [c for c in (compact(x) for x in (code or "").splitlines()) if c]


@dataclass
class Match:
    start: int
    last: int
    done: bool
    waiting: bool = False   # 마지막 줄만 Enter 를 기다림 — 앞줄들은 다 돌았음


def find_runs(entries: list[Entry], code: str, cut: bool = False) -> list[Match]:
    """이 명령을 실행한 자리들(위에서 아래로). 여러 줄이 한 줄씩 따로 실행된 것도 한 번으로 묶는다.
    cut=True 면 거꾸로, 두 줄 넘게 돌다가 다른 명령으로 바뀐 자리만."""
    want = code_lines(code)
    out: list[Match] = []
    i = 0
    while want and i < len(entries):
        used = _consume(entries[i], want)
        if not used:
            i += 1
            continue
        start = last = i
        j = i + 1
        broken = False
        while used < len(want) and j < len(entries):
            n = _consume(entries[j], want[used:])
            if n:
                used, last = used + n, j
            elif compact(entries[j].lines[0]) and not entries[j].waiting:   # 중간에 다른 명령을 침 → 이 묶음은 아님
                broken = True
                break
            j += 1
        if broken:
            if cut and used >= 2:
                out.append(Match(start, last, True))
            i += 1
            continue
        complete = used == len(want)
        if not cut:
            out.append(Match(start, last, complete and last + 1 < len(entries), complete and entries[last].waiting))
        i = max(j, last + 1) if not complete else last + 1
    return out


def run_text(entries: list[Entry], m: Match) -> str:
    return "\n".join(e.text() for e in entries[m.start:m.last + 1]).strip()


def last_run(entries: list[Entry]) -> tuple[str, str, bool] | None:
    """직접 친 명령까지 포함해 마지막으로 실행한 것 → (입력 첫 줄, 글, 끝났나)."""
    for i in range(len(entries) - 1, -1, -1):
        if compact(entries[i].lines[0]):
            m = Match(i, i, i + 1 < len(entries))
            return entries[i].lines[0].strip(), run_text(entries, m), m.done
    return None


def leftover_input(entries: list[Entry], has_result: bool) -> bool:
    """맨 끝 프롬프트의 글이 치다 만 것인가(실행 중이 아님) — 단축키를 누르다 남은 'E' 한 글자를 '도는 중'으로 보고
    끝없이 기다렸다(ISSUE-215). 출력이 없고, 넣을 결과가 이미 있거나 두 글자 이하일 때만."""
    if not entries or not compact(entries[-1].lines[0]) or any(x.strip() for x in entries[-1].lines[1:]):
        return False
    return has_result or entries[-1].waiting or len(compact(entries[-1].lines[0])) <= 2


BAD_LINE = re.compile(r"^\s*(?:FAIL|FAILED|ERROR|not ok|✖|✗|✘|❌)\b|^\s*[✖✗✘❌]|\b\w*(?:Error|Exception):|^E\s{2,}")
GOOD_LINE = re.compile(r"^\s*(?:OK|ok|PASS|PASSED|✓|✔|✅)(?:\s|$)")


def trim(text: str, limit: int = RESULT_CHARS) -> str:
    """길면 앞(무슨 명령인지)·가운데의 실패 줄·끝(요약)을 차례대로 남긴다. 수백 줄 가운데 FAIL 이 빠지지 않게."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    lines = [x if len(x) <= 400 else x[:400] + "…" for x in text.splitlines()]
    keep: set[int] = set()

    def take(order, room: int) -> None:
        for i in order:
            room -= len(lines[i]) + 1
            if room < 0:
                break
            keep.add(i)
    keep.add(0)
    take(range(1, len(lines)), limit // 8)
    take([i for i, x in enumerate(lines) if BAD_LINE.search(x) and not GOOD_LINE.match(x)], limit // 2)
    used = sum(len(lines[i]) + 1 for i in keep)
    take(range(len(lines) - 1, -1, -1), max(200, limit - used - 100))
    out: list[str] = []
    prev = -1
    for i in sorted(keep):
        if i - prev > 1:
            out.append(f"…({i - prev - 1}줄 줄임)…")
        out.append(lines[i])
        prev = i
    return "\n".join(out)


def message(results: list["Result"]) -> str:
    """입력칸에 넣을 글. 여럿이면 실행한 차례대로."""
    share = max(900, RESULT_CHARS // max(1, len(results)))
    body = "\n\n".join(trim(r.text, share) for r in results)
    return f"PC 에서 실행한 결과입니다.\n```\n{body}\n```\n"


@dataclass
class Copy:
    text: str
    hwnd: int
    label: str
    url: str = ""
    at: float = 0.0
    key: str = ""      # 계정(프로필) 열쇠와 대화 이름 — 창이 닫혀도 누가 시켰는지 알게
    title: str = ""
    seen: dict[str, int] = field(default_factory=dict)       # 명령 창 → 이미 있던(또는 처리한) 실행 수
    running: dict[str, float] = field(default_factory=dict)  # 명령 창 → 도는 것을 처음 본 때
    half: dict[str, str] = field(default_factory=dict)       # 끝난 것처럼 보인 글(두 번 같아야 끝)
    waits: dict[str, float] = field(default_factory=dict)    # 명령 창 → 마지막 줄이 Enter 를 기다리는 것을 처음 본 때
    first_pass: bool = False


@dataclass
class Result:
    text: str
    url: str
    hwnd: int
    label: str
    terminal: str
    seconds: float
    at: float
    tried: bool = False   # 저절로 넣기를 해 봤으나 못 넣음 → 단축키를 기다림
    key: str = ""
    title: str = ""
    command: str = ""
    told: bool = False    # '창이 닫혀 있다'고 알렸음 — 그 대화가 다시 열리면 넣는다
    put_at: float = 0.0   # 넣은 때(0 = 아직)
    pending: str = ""     # 아직 Enter 를 안 누른 마지막 줄

    def who(self) -> str:
        return " ".join(x for x in (self.label, f"「{self.title}」" if self.title else "") if x) or "모르는 대화"

    def last_line(self) -> str:
        lines = [x.strip() for x in self.text.splitlines() if x.strip()]
        return lines[-1][:120] if len(lines) > 1 else "(출력 없음)"


@dataclass
class Trail:
    """이 명령 창에서 마지막으로 실행한 복사 명령과, 그 뒤 어디까지 모았는지."""
    copy: Copy
    upto: int                 # 여기 앞 프롬프트까지는 모음
    at: float
    quiet: list[str] = field(default_factory=list)   # 출력 없는 명령(cd 등) — 다음 결과 앞에 붙인다
    typed: str = ""           # 지금 도는(또는 치는 중인) 입력과 처음 본 때
    since: float = 0.0
    output: bool = False
    tail: int = -1            # Enter 를 기다리던 마지막 줄 — 나중에 돌면 그 결과도 이어서 모은다


class Tracker:
    """복사한 명령들과 명령 창 글을 맞춰 끝난 결과를 돌려준다(순수 — 시각·글은 부르는 쪽이 줌)."""

    def __init__(self) -> None:
        self.copies: list[Copy] = []
        self.trails: dict[str, Trail] = {}

    def add_copy(self, text: str, hwnd: int, label: str, url: str = "", now: float | None = None,
                 key: str = "", title: str = "") -> Copy | None:
        synced = "\0" in (text or "")
        text = (text or "").replace("\0", "")
        lines = code_lines(text)
        if not lines or len("".join(lines)) < 2 or len(text) > MAX_CODE_CHARS:
            return None
        now = time.time() if now is None else now
        old = next((c for c in self.copies if code_lines(c.text) == lines), None)
        if old and synced:   # 다른 PC 를 거쳐 돌아온 같은 글 — 그때 앞에 있던 창의 것이 아니다(ISSUE-240)
            return old
        if old and old.running:   # 도는 중에 같은 것을 또 복사 — 먼저 것을 그대로 지켜본다
            old.at = now
            return old
        self.copies = [c for c in self.copies if c is not old]
        copy = Copy(text, hwnd, label, url, now, key, title)
        self.copies.append(copy)
        while len(self.copies) > MAX_COPIES:
            idle = next((c for c in self.copies if not c.running), None)
            self.copies.remove(idle or self.copies[0])
        return copy

    def follow(self, terminal: str, command: str, entries: list[Entry], hwnd: int, label: str, url: str,
               now: float) -> Copy:
        """직접 친 명령이 아직 돌 때: 지금 도는 그것부터 지켜본다."""
        copy = Copy(command, hwnd, label, url, now, first_pass=True)
        copy.seen[terminal] = max(0, len(find_runs(entries, command)) - 1)
        copy.running[terminal] = now
        self.copies.append(copy)
        return copy

    def active(self, now: float) -> bool:
        self.copies = [c for c in self.copies if c.running or now - c.at < COPY_KEEP_SEC]
        self.trails = {k: t for k, t in self.trails.items() if t.typed or now - t.at < TRAIL_SEC}
        return bool(self.copies or self.trails)

    def running_urls(self, now: float | None = None) -> set[str]:
        now = time.time() if now is None else now
        return {c.url for c in self.copies if c.running} | {
            t.copy.url for t in self.trails.values() if t.typed and (t.output or now - t.since < TYPED_WAIT_SEC)}

    def _follow_trail(self, key: str, entries: list[Entry], now: float) -> list[Result]:
        """복사한 명령 뒤에 손으로 친(고쳐 친) 명령도 같은 대화 것으로 모은다. 다른 대화 것을 복사했으면 거기서 끝."""
        trail = self.trails[key]
        if any(c.at > trail.at and c.url != trail.copy.url for c in self.copies) or (
                now - trail.at > TRAIL_SEC and not trail.typed):
            del self.trails[key]
            return []
        copied = [(r.start, r.last) for c in self.copies for r in find_runs(entries, c.text)]
        trail.upto = min(trail.upto, len(entries))
        out: list[Result] = []
        trail_typed = ""
        for i in range(trail.upto, len(entries)):
            if i != trail.tail and any(a <= i <= b for a, b in copied):   # 복사한 명령은 위에서 따로 모은다
                break
            entry = entries[i]
            command = entry.lines[0].strip()
            done = i + 1 < len(entries)
            if not command:
                if done:
                    trail.upto = i + 1
                continue
            if entry.waiting:   # 아직 안 돌린 글 — 다른 결과를 붙잡지 않는다
                break
            if not done:
                trail_typed = command
                if trail.typed != command:
                    trail.since = now
                trail.output = any(x.strip() for x in entry.lines[1:])
                break
            text = entry.text()
            trail.upto, seconds = i + 1, now - trail.since if trail.typed == command else 0.0
            trail.at = now
            if not any(x.strip() for x in entry.lines[1:]):
                trail.quiet.append(text)
                continue
            c = trail.copy
            out.append(Result("\n".join([*trail.quiet, text]), c.url, c.hwnd, c.label, key, seconds, now,
                              key=c.key, title=c.title, command=command[:300]))
            trail.quiet = []
        trail.typed = trail_typed
        return out

    def update(self, terminals: dict[str, list[Entry]], now: float, open_hwnds: set[int] | None = None) -> list[Result]:
        """open_hwnds: 지금 떠 있는 명령 창 — 닫힌 창에서 돌던 것은 그만 기다린다(뒤로 간 탭은 계속 기다림)."""
        out: list[Result] = []
        for key in list(self.trails):
            if key in terminals:
                out += self._follow_trail(key, terminals[key], now)
            elif open_hwnds is not None and int(key.split(":")[0]) not in open_hwnds:
                del self.trails[key]
        for copy in self.copies:
            for key in [k for k in copy.running if k not in terminals]:
                gone = open_hwnds is not None and int(key.split(":")[0]) not in open_hwnds
                if gone or now - copy.running[key] > 12 * 3600:
                    copy.running.pop(key, None)
            for key, entries in terminals.items():
                runs = find_runs(entries, copy.text)
                if key not in copy.seen:
                    # 복사할 때 이미 있던 실행은 옛것. 나중에 처음 본 창(새 창·뒤 탭)은 끝나 있는 것만 옛것
                    copy.seen[key] = len(runs) if not copy.first_pass else sum(1 for r in runs if r.done)
                if len(runs) < copy.seen[key]:   # 화면을 지웠거나 오래된 줄이 밀려남
                    copy.seen[key] = len(runs)
                new = runs[copy.seen[key]:]
                changed = not new and key in copy.running and self._cut_run(entries, copy)
                if changed:   # 돌던 묶음의 끝 줄이 다른 명령으로 바뀜 — 앞줄 결과까지 버리지 않는다(ISSUE-240)
                    new = [changed]
                if not new:
                    copy.running.pop(key, None)
                    copy.half.pop(key, None)
                    continue
                run = new[0]
                if run.waiting and run.last == run.start:   # 붙이기만 함 — 아직 아무것도 안 돌았음
                    copy.running.pop(key, None)
                    continue
                started = copy.running.setdefault(key, now)
                if run.waiting:
                    if now - copy.waits.setdefault(key, now) < ENTER_WAIT_SEC:
                        continue
                else:
                    copy.waits.pop(key, None)
                    if not run.done:
                        copy.half.pop(key, None)
                        continue
                pending = " ".join(entries[run.last].lines[0].split()) if run.waiting else ""
                text = run_text(entries, Match(run.start, run.last - 1, True) if pending else run)
                if pending:
                    text += f"\n(마지막 줄 `{pending}` 은 아직 실행하지 않음)"
                if copy.half.get(key) != text:   # 그리는 도중일 수 있어 한 번 더 본다
                    copy.half[key] = text
                    continue
                copy.half.pop(key, None)
                copy.running.pop(key, None)
                copy.waits.pop(key, None)
                if not changed:
                    copy.seen[key] += 1
                copy.at = now
                before = self.trails.get(key)
                if before and before.quiet and before.copy.url == copy.url:   # 사이에 친 cd 등
                    text = "\n".join([*before.quiet, text])
                out.append(Result(text, copy.url, copy.hwnd, copy.label, key, max(0.0, now - started), now,
                                  key=copy.key, title=copy.title, command=copy.text.strip()[:300], pending=pending))
                self.trails[key] = Trail(copy, run.last if pending else run.last + 1, now, tail=run.last if pending else -1)
            copy.first_pass = True
        return out

    def _cut_run(self, entries: list[Entry], copy: Copy) -> Match | None:
        """돌던 묶음이 끝 줄에서 다른 명령으로 바뀐 자리. 첫 줄들이 같은 다른 복사 명령이 돈 것이면 아니다."""
        others = [r.start for c in self.copies if c is not copy for r in find_runs(entries, c.text)]
        found = [r for r in find_runs(entries, copy.text, cut=True) if r.start not in others]
        return found[-1] if found else None


KEEP_RESULTS = 40


def save(path: Path, copies: list[Copy], results: list[Result]) -> None:
    """누가 시킨 명령인지·결과를 이 PC 에만 적어 둔다(매니저를 다시 켜도, 창이 닫혀도 남게)."""
    data = {"copies": [asdict(c) | {"half": {}} for c in copies],
            "results": [asdict(r) | {"text": trim(r.text, 12000)} for r in results[-KEEP_RESULTS:]]}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load(path: Path) -> tuple[list[Copy], list[Result]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))

        def make(cls, rows):
            names = {f.name for f in fields(cls)}
            return [cls(**{k: v for k, v in row.items() if k in names}) for row in rows]
        return make(Copy, data.get("copies") or []), make(Result, data.get("results") or [])
    except (OSError, ValueError, TypeError, AttributeError):
        return [], []


def terminal_windows() -> list[int]:
    """보이는 명령 창(맨 앞에 가까운 것부터)."""
    import win32gui
    found: list[int] = []

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) in TERMINAL_CLASSES:
            found.append(hwnd)
        return True
    win32gui.EnumWindows(visit, None)
    return found


def at_prompt(before: str) -> bool:
    """커서 앞의 글 → 커서가 아직 입력 줄에 있나. Enter 를 누르면 커서가 다음 줄로 간다(조용히 도는 명령과 가림, ISSUE-240)."""
    return bool(PROMPT_RE.match(re.split(r"\r\n|\r|\n", before or "")[-1]))


def _cursor_at_prompt(pattern) -> bool:
    try:
        doc, spot = pattern.DocumentRange, pattern.GetSelection()[0]
        doc.MoveEndpointByRange(1, spot, 0)   # 처음~커서
        return at_prompt(doc.GetText(-1))
    except Exception:   # 커서를 안 알려 주는 창 — 예전처럼
        return False


def read_terminals(hwnds: list[int] | None = None) -> dict[str, list[Entry]]:
    """명령 창 글을 읽는다(읽기만). 열쇠 'hwnd:조각번호'. 뒤로 간 탭은 안 보여 못 읽는다. 다른 스레드에서 부를 것."""
    import uiautomation as auto
    from uiautomation import uiautomation as core
    auto.Logger.SetLogFile("")
    client = core._AutomationClient.instance().IUIAutomation
    prop = auto.PropertyId
    out: dict[str, list[Entry]] = {}
    for hwnd in terminal_windows() if hwnds is None else hwnds:
        try:
            root = auto.ControlFromHandle(hwnd).Element
            found = root.FindAll(4, client.CreatePropertyCondition(prop.ClassNameProperty, "TermControl"))
            if not found.Length:
                found = root.FindAll(4, client.CreatePropertyCondition(
                    prop.ControlTypeProperty, auto.ControlType.DocumentControl))
            for i in range(found.Length):
                ctrl = auto.Control.CreateControlFromElement(found.GetElement(i))
                pattern = ctrl.GetPattern(auto.PatternId.TextPattern)
                text = pattern.DocumentRange.GetText(-1)
                key = f"{hwnd}:{'.'.join(str(x) for x in ctrl.GetRuntimeId())}"
                entries = out[key] = parse_entries(text)
                if entries and compact(entries[-1].lines[0]) and not any(x.strip() for x in entries[-1].lines[1:]):
                    entries[-1].waiting = _cursor_at_prompt(pattern)   # 0.5초쯤 걸려 필요한 때만
        except Exception:   # 권한이 높은 창·닫히는 창
            continue
    return out
