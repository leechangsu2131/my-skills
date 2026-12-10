"""지비톡 쪽지 빠른 저장: 쪽지를 보다가 단축키 한 번 → 확인 창에서 Enter → 일정DB(카톡 아침 알림 시트)에 한 줄.

    켜기        pythonw quick_save.py              (창 없이 뒤에서 단축키를 기다린다. 처음엔 python 으로 켜서 오류를 본다)
                수업 비서 실행_수업비서.bat 이 --if-not-running 으로 함께 켠다(교사 요청 2026-12-10)
    끄기        python quick_save.py --stop
    시험        python quick_save.py --once --dry-run   (복사해 둔 글로 확인 창만 띄우고 시트에는 안 쓴다)
    자동 켜기   python quick_save.py --install-startup  (윈도우 시작 프로그램에 바로가기)

흐름
  1. 지비톡 '받은 쪽지읽기' 창이나 '쪽지관리함'에서 쪽지를 보고 있을 때 Ctrl+Alt+J (바꾸기: ADMIN_GBETALK__QUICK_SAVE_HOTKEY).
     앞에 있는 지비톡 창의 본문 칸(RICHEDIT50W, id 1022)을 UIA 로 '읽기만' 한다. 지비톡에는 키를 하나도 보내지 않는다
     (보관 작업에서 Enter·Delete 가 엉뚱한 버튼에 간 적이 있어서 — references/troubleshooting.md).
     지비톡 창이 앞에 없으면 클립보드 글을 쓴다(공문·메일 내용을 복사해 두고 같은 단축키).
  2. 확인 창: 날짜·구분·내용이 먼저 간단 규칙으로 채워지고, Gemini 가 한 줄로 줄여 오면 바꿔 넣는다(직접 고친 칸은 그대로).
  3. Enter = 일정DB 에 저장(출처 '지비톡', 대상 '전체', 상태 빈칸 → 다음 아침 카톡부터 나옴), Esc = 취소.
     시트에 못 쓰면 이 PC 의 data_dir()/quick_save/pending.jsonl 에 모았다가 다음 저장 때 다시 넣는다.

일정DB 규칙(구분·키·날짜 형식)은 school-todo-kakao 와 같다 — 그 스킬의 schooltodo 모듈을 그대로 불러 쓴다.
쪽지 본문은 Gemini API 로 나간다. 끄려면 중앙 .env 에 ADMIN_GBETALK__QUICK_SAVE_AI=off, 모델은 ADMIN_GBETALK__QUICK_SAVE_MODEL.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import central_env_path, data_dir, load_env  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent
TODO_DIR = SKILL_DIR.parent / "school-todo-kakao"
if str(TODO_DIR) not in sys.path:
    sys.path.append(str(TODO_DIR))  # 뒤에 붙인다: 이 스킬 파일 이름을 가리지 않게
from schooltodo.dates import KO_WEEKDAY, parse_date, resolve_year  # noqa: E402
from schooltodo.inbox import parse_line  # noqa: E402
from schooltodo.sync import make_key  # noqa: E402

CATEGORIES = ("개인", "학교", "출장", "공지")
CATEGORY_HELP = "개인=내가 할 일(마감)  학교=행사  출장=내 출장  공지=알아 둘 것"
SOURCE = "지비톡"
MAX_TEXT = 60
MAX_BODY_FOR_AI = 6000
DEFAULT_HOTKEY = "ctrl+alt+j"  # Ctrl+Alt+S 는 교사 PC 에서 다른 프로그램이 이미 씀(2026-12-10)
DEFAULT_MODEL = "gemini-flash-lite-latest"  # 1초 안팎(2026-12-10 시험: 3.8-flash 는 30초). ADMIN_GBETALK__QUICK_SAVE_MODEL
MUTEX_NAME = "Local\\my-skills-admin-gbetalk-quick-save"
STARTUP_LINK = "지비톡 빠른 저장.lnk"
NATIVE_HOST_NAME = "kr.myskills.gbetalk_quicksave"  # teacherlesson-from-neis/extension/background.js 와 같은 이름
NATIVE_HOST_KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{NATIVE_HOST_NAME}"
HOST_BAT = SKILL_DIR / "quick_save_host.bat"
EXTENSION_DIR = SKILL_DIR.parent / "teacherlesson-from-neis" / "extension"


# ──────────────────────────── 순수 함수 (시험 대상) ────────────────────────────

_REL = {"오늘": 0, "금일": 0, "내일": 1, "익일": 1, "모레": 2}
_DATE_IN_TEXT = re.compile(
    r"(?<![\d.])(?:(20\d\d)\s*[.\-/년]\s*)?(\d{1,2})\s*(?:월\s*|[./]\s*)(\d{1,2})(?:\s*일)?(?![\d%])")
_GREETING_WORD = re.compile(r"안녕하|수고|감사|고맙|좋은\s*(아침|하루|오후|주말)|반갑")
_BULLET = re.compile(r"^(?:[\s\-*•·○◎●□■▶▷☞※>]+|\s*\d{1,2}[.)]\s+)+")


def _is_greeting(line: str) -> bool:
    """짧은 인사·호칭 줄(선생님들 안녕하세요^^, 수고 많으십니다, ○○님,)."""
    core = re.sub(r"[\^~!.,?\s]", "", line)
    return not core or (len(core) <= 20 and (bool(_GREETING_WORD.search(line)) or re.fullmatch(r".{0,6}님들?", core)))


def guess_date(text: str, today: date) -> date | None:
    """본문에서 '오늘 이후' 첫 날짜. 12월 18일 / 12. 18.(목) / 2026.12.18 / 12/18 / 내일·모레. 없으면 None."""
    found: list[tuple[int, date]] = []
    for m in _DATE_IN_TEXT.finditer(text):
        month, day = int(m[2]), int(m[3])
        if m[1]:
            try:
                d = date(int(m[1]), month, day)
            except ValueError:
                continue
        else:
            d = resolve_year(month, day, today)
        if d is not None and d >= today:
            found.append((m.start(), d))
    for word, n in _REL.items():
        i = text.find(word)
        if i >= 0:
            found.append((i, today + timedelta(days=n)))
    return min(found)[1] if found else None


def guess_line(text: str) -> str:
    """인사말·빈 줄·글머리표를 건너뛴 첫 줄을 MAX_TEXT 자로."""
    for raw in text.replace("\r", "\n").split("\n"):
        line = " ".join(_BULLET.sub("", raw).split())
        if len(line) >= 4 and not _is_greeting(line):
            return line[:MAX_TEXT]
    return " ".join(text.split())[:MAX_TEXT]


def local_guess(text: str, today: date) -> dict:
    return {"date": guess_date(text, today), "category": "출장" if "출장" in text else "개인",
            "text": guess_line(text)}


def parse_ai_answer(answer: str, today: date) -> dict | None:
    """Gemini 답(JSON 한 덩어리)을 {date, category, text} 로. 못 읽으면 None."""
    m = re.search(r"\{.*\}", answer or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m[0])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    text = " ".join(str(data.get("text") or "").split())[:MAX_TEXT]
    if not text:
        return None
    raw_date = data.get("date")
    d = parse_date(raw_date, today) if raw_date not in (None, "", "null") else None
    if d is not None and (d < today or abs(d.year - today.year) > 1):
        # AI 가 연도를 엉뚱하게 붙임(2026-12-10 실제: 쪽지 "12월 23일" → 2023-12-23). 월·일만 믿고 연도는 오늘 기준으로
        fixed = resolve_year(d.month, d.day, today)
        if fixed is not None and fixed >= today:
            d = fixed
    category = str(data.get("category") or "").strip()
    return {"date": d, "category": category if category in CATEGORIES else "개인", "text": text}


def parse_date_field(value: str, today: date) -> date | None:
    """확인 창 날짜 칸: 2026-12-18 / 12/18 / 12월 18일 / 내일 / 금요일 / 다음주 화요일."""
    s = (value or "").strip()
    if not s:
        return None
    d = parse_date(s, today)
    if d is not None:
        return d
    probe = parse_line(f"{s} 확인", today)  # 날짜 부분을 다 먹고 '확인'만 남아야 날짜로 인정
    return probe.date if probe is not None and probe.text == "확인" else None


def build_row(d: date, category: str, text: str) -> dict:
    text = " ".join(text.split())
    return {"키": make_key(d, text), "날짜": d.isoformat(), "구분": category, "내용": text,
            "상태": "", "출처": SOURCE, "대상": "전체"}  # 내가 고른 것은 대상 거름에 걸리면 안 된다(빠른입력과 같음)


def label(d: date) -> str:
    return f"{d.month}/{d.day}({KO_WEEKDAY[d.weekday()]})"


_MODS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}


def parse_hotkey(spec: str) -> tuple[int, int]:
    """'ctrl+alt+j' → (RegisterHotKey 조합키, 가상 키 코드). 글자·숫자·F1~F12."""
    mods, vk = 0, None
    for part in [p.strip().lower() for p in (spec or "").split("+") if p.strip()]:
        if part in _MODS:
            mods |= _MODS[part]
        elif re.fullmatch(r"[a-z0-9]", part):
            vk = ord(part.upper())
        elif re.fullmatch(r"f([1-9]|1[0-2])", part):
            vk = 0x70 + int(part[1:]) - 1
        else:
            raise ValueError(f"단축키에서 '{part}' 를 모르겠어요. 예) ctrl+alt+j")
    if vk is None or not mods:
        raise ValueError("단축키는 ctrl/alt/shift/win 중 하나 이상 + 글자 하나로 적어 주세요. 예) ctrl+alt+j")
    return mods, vk


# ──────────────────────────── 설정 ────────────────────────────

def setting(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


# ──────────────────────────── Gemini ────────────────────────────

PROMPT = """너는 초등 교사의 업무 비서다. 오늘은 {today}({wd})이다. 아래는 교사가 받은 업무 쪽지다.
교사가 자기 일정표에 남길 한 줄을 JSON 하나로만 답하라: {{"date": "YYYY-MM-DD" 또는 null, "category": "개인|학교|출장|공지", "text": "..."}}
- date: 교사가 챙겨야 할 날. 쪽지에 연도가 없으면 오늘({today}) 이후 가장 가까운 그 날짜의 연도를 쓴다. 제출·회신·신청이면 마감일, 행사·연수·회의면 그날. 여럿이면 가장 먼저 챙길 날. 없으면 null.
- category: 교사가 직접 해야 할 일(제출·회신·준비·신청)=개인, 학교 행사=학교, 교사 본인의 출장=출장, 알아 두기만 할 안내=공지.
- text: 40자 이내. 무엇을 해야 하는지 드러나게(예: "겨울방학 방과후 신청서 행정실 제출"). 날짜·인사말·이모티콘은 빼고,
  본문 서명에 보낸 부서나 사람이 보이면 끝에 괄호로 붙인다(예: "(교무부)").
쪽지:
---
{body}
---"""


def ask_gemini(body: str, today: date, timeout: float = 10) -> dict | None:
    key = setting("GEMINI_API_KEY") or setting("GEMINI_API_KEY_FROM_VAULT_NOTE")
    if not key or setting("QUICK_SAVE_AI", "on").lower() in ("off", "0", "no", "false"):
        return None
    model = setting("QUICK_SAVE_MODEL", DEFAULT_MODEL)  # 공용 GEMINI_MODEL(수업 분석용 무거운 모델)은 따르지 않음
    prompt = PROMPT.format(today=today.isoformat(), wd=KO_WEEKDAY[today.weekday()], body=body[:MAX_BODY_FOR_AI])
    payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
               "generationConfig": {"temperature": 0.1, "maxOutputTokens": 1024,
                                    "responseMimeType": "application/json"}}
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read(1_000_000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None  # 키·주소는 화면이나 기록에 남기지 않는다
    try:
        parts = result["candidates"][0]["content"]["parts"]
        return parse_ai_answer("".join(str(p.get("text") or "") for p in parts), today)
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


# ──────────────────────────── 일정DB 저장 ────────────────────────────

class Saver:
    """일정DB 시트 연결을 한 번 열어 두고 재사용한다. 실패한 줄은 pending.jsonl 에 모았다가 다음에 다시 넣는다."""

    def __init__(self, folder: pathlib.Path, dry_run: bool = False):
        self.folder = folder
        self.dry_run = dry_run
        self._db = None
        self._lock = threading.Lock()

    @property
    def pending_path(self) -> pathlib.Path:
        return self.folder / "pending.jsonl"

    def _open(self):
        if self._db is None:
            from schooltodo import envload
            from schooltodo.db import SheetsDb
            env = central_env_path()
            if env is not None and env.parent not in envload.ENV_DIRS:  # 키 파일을 상대 경로로 적은 경우
                envload.ENV_DIRS.append(env.parent)
            self._db = SheetsDb.from_env()
        return self._db

    def _pending(self) -> list[dict]:
        if not self.pending_path.is_file():
            return []
        return [json.loads(l) for l in self.pending_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def _log(self, name: str, record: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def save(self, row: dict, body: str, where: str) -> tuple[bool, str]:
        """(성공?, 화면에 보일 말)."""
        record = {"at": datetime.now().isoformat(timespec="seconds"), "where": where, "row": row,
                  "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(), "body": body}
        if self.dry_run:
            self._log("dry-run.jsonl", record)
            return True, "시험 모드: 시트에는 쓰지 않았어요"
        with self._lock:
            waiting = self._pending()
            try:
                db = self._open()
                have = {(r.get("키") or "").strip() for r in db.rows()}
                new = [r for r in [*(w["row"] for w in waiting), row] if r["키"] not in have]
                db.append(new)
            except BaseException as exc:  # SystemExit: schooltodo 가 설정 문제를 쉬운 말로 알려 줌
                if isinstance(exc, KeyboardInterrupt):
                    raise
                self._db = None
                self._log("pending.jsonl", record)
                reason = str(exc) if isinstance(exc, (SystemExit, ValueError)) else type(exc).__name__
                return False, f"시트에 못 썼어요 — 이 PC 에 모아 두고 다음 저장 때 다시 넣어요.\n({reason[:120]})"
            if waiting:
                self.pending_path.unlink(missing_ok=True)
            self._log("saved.jsonl", record)
            if row not in new:
                return True, "이미 일정DB에 있는 줄이에요"
            extra = f" (밀려 있던 {len(new) - 1}줄도 함께)" if len(new) > 1 else ""
            return True, "저장했어요" + extra


# ──────────────────────────── 지비톡 본문 읽기 (윈도우) ────────────────────────────

def _find_body_edit(top: int) -> int | None:
    import win32gui
    hits: list[int] = []

    def visit(h, _):
        if (win32gui.GetClassName(h) == "RICHEDIT50W" and win32gui.GetDlgCtrlID(h) == 1022
                and win32gui.IsWindowVisible(h)):
            hits.append(h)
        return True

    win32gui.EnumChildWindows(top, visit, None)
    return hits[0] if hits else None


def _read_edit(h: int) -> str:
    try:
        from pywinauto.controls.uiawrapper import UIAWrapper
        from pywinauto.uia_element_info import UIAElementInfo
        text = UIAWrapper(UIAElementInfo(h)).iface_value.CurrentValue
        if text:
            return text
    except Exception:
        pass
    import win32con
    import win32gui
    n = win32gui.SendMessage(h, win32con.WM_GETTEXTLENGTH, 0, 0)
    buf = win32gui.PyMakeBuffer((n + 1) * 2)
    got = win32gui.SendMessage(h, win32con.WM_GETTEXT, n + 1, buf)
    return bytes(buf[: got * 2]).decode("utf-16-le", "replace")


def _clipboard_text() -> str:
    import win32clipboard
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.1)
            continue
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT) or ""
            return ""
        finally:
            win32clipboard.CloseClipboard()
    return ""


def read_note(foreground: int) -> tuple[str, str]:
    """(본문, 어디서). 앞 창이 지비톡이면 본문 칸, 아니면 클립보드."""
    import win32gui
    try:
        cls = win32gui.GetClassName(foreground) if foreground else ""
    except Exception:
        cls = ""
    if cls.startswith("@Messenger"):
        edit = _find_body_edit(foreground)
        text = _read_edit(edit) if edit else ""
        if text.strip():
            return text.replace("\r\n", "\n").replace("\r", "\n"), "지비톡"
        return "", "지비톡 창이지만 본문 칸을 못 찾았어요 (쪽지를 연 창에서 눌러 주세요)"
    return _clipboard_text(), "클립보드"


def _bring_to_front(hwnd: int) -> bool:
    """키 입력 없이 앞으로(AttachThreadInput). 지비톡에 키가 가면 안 되므로 Alt 누르기 요령은 쓰지 않는다."""
    import win32gui
    import win32process
    user32 = ctypes.windll.user32
    if win32gui.GetForegroundWindow() == hwnd:
        return True
    fg = win32gui.GetForegroundWindow()
    a = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
    b = ctypes.windll.kernel32.GetCurrentThreadId()
    if a and a != b:
        user32.AttachThreadInput(a, b, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if a and a != b:
            user32.AttachThreadInput(a, b, False)
    return win32gui.GetForegroundWindow() == hwnd


# ──────────────────────────── 단축키 ────────────────────────────

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000


def hotkey_loop(mods: int, vk: int, events: "queue.Queue") -> None:
    """RegisterHotKey 는 등록한 스레드로만 알림이 오므로 이 스레드에서 등록하고 기다린다."""
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk):
        events.put(("error", "단축키를 등록하지 못했어요. 다른 프로그램이 같은 단축키를 쓰는 것 같아요.\n"
                             "중앙 .env 에 ADMIN_GBETALK__QUICK_SAVE_HOTKEY=ctrl+alt+q 처럼 바꿔 보세요."))
        return
    events.put(("ready", None))
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            events.put(("hotkey", user32.GetForegroundWindow()))


# ──────────────────────────── 확인 창 ────────────────────────────

class App:
    def __init__(self, saver: Saver, hotkey_label: str):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.saver = saver
        self.hotkey_label = hotkey_label
        self.popup = None
        self.events: queue.Queue = queue.Queue()
        self.font = ("맑은 고딕", 11)
        # pythonw 는 오류를 어디에도 보여 주지 않으므로 모든 단계와 오류를 events.log 에 남긴다(→ ISSUE-QS1)
        self.log_path = saver.folder / "events.log"
        self.root.report_callback_exception = lambda *exc: self.log("화면 오류", exc)
        threading.excepthook = lambda a: self.log(f"스레드 오류({a.thread.name if a.thread else '?'})",
                                                  (a.exc_type, a.exc_value, a.exc_traceback))

    def log(self, msg: str, exc=None) -> None:
        import traceback
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
                if exc is not None:
                    f.write("".join(traceback.format_exception(*exc)))
        except OSError:
            pass

    # 단축키 스레드 → 화면 스레드. 한 건이 오류가 나도 다음 단축키는 계속 받는다.
    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                try:
                    if kind == "hotkey":
                        self.open(value)
                    elif kind == "ready":
                        self.log(f"켜짐 (단축키 {self.hotkey_label})")
                        self.toast(f"지비톡 빠른 저장 켜짐 — 쪽지를 보다가 {self.hotkey_label}")
                    elif kind == "error":
                        self.log(f"끝: {value}")
                        ctypes.windll.user32.MessageBoxW(None, value, "지비톡 빠른 저장", 0x10)
                        self.root.destroy()
                        return
                    elif kind == "call":
                        value()
                except Exception:
                    self.log(f"처리 오류({kind})", sys.exc_info())
                    try:
                        self.toast(f"지비톡 빠른 저장 오류 — {self.log_path} 를 확인해 주세요", 5000)
                    except Exception:
                        pass
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def toast(self, text: str, ms: int = 2500):
        tk = self.tk
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        tk.Label(t, text=text, font=self.font, bg="#222", fg="white", padx=14, pady=8).pack()
        t.update_idletasks()
        t.geometry(f"+{t.winfo_screenwidth() - t.winfo_width() - 24}+{t.winfo_screenheight() - t.winfo_height() - 80}")
        t.after(ms, t.destroy)

    def open(self, foreground: int):
        if self.popup is not None and self.popup.winfo_exists():
            _bring_to_front(int(self.popup.wm_frame(), 16))
            return
        body, where = read_note(foreground)
        self.log(f"단축키: {where}, 본문 {len(body)}자")
        if not body.strip():
            self.toast(f"저장할 글이 없어요 — {where}" if where != "클립보드"
                       else "지비톡 쪽지 창을 앞에 두거나, 남길 글을 복사한 뒤 눌러 주세요", 3500)
            return
        self.show(body, where)

    def show(self, body: str, where: str):
        tk = self.tk
        from tkinter import ttk
        today = date.today()
        guess = local_guess(body, today)
        top = tk.Toplevel(self.root)
        self.popup = top
        top.title(f"{where} → 일정DB")
        top.attributes("-topmost", True)
        top.resizable(False, False)
        pad = {"padx": 8, "pady": 4}

        v_date = tk.StringVar(value=(guess["date"] or today).isoformat())
        v_cat = tk.StringVar(value=guess["category"])
        v_text = tk.StringVar(value=guess["text"])
        v_wd = tk.StringVar()
        v_status = tk.StringVar(value="AI 가 한 줄로 줄이는 중…" if setting("QUICK_SAVE_AI", "on") != "off" else "")
        touched: set[str] = set()

        row1 = tk.Frame(top)
        row1.pack(fill="x", **pad)
        tk.Label(row1, text="날짜", font=self.font).pack(side="left")
        e_date = tk.Entry(row1, textvariable=v_date, width=12, font=self.font)
        e_date.pack(side="left", padx=(4, 2))
        tk.Label(row1, textvariable=v_wd, font=self.font, fg="#555", width=10, anchor="w").pack(side="left")
        tk.Label(row1, text="구분", font=self.font).pack(side="left", padx=(8, 4))
        c_cat = ttk.Combobox(row1, textvariable=v_cat, values=CATEGORIES, width=5, state="readonly", font=self.font)
        c_cat.pack(side="left")
        tk.Label(top, text=CATEGORY_HELP, font=("맑은 고딕", 9), fg="#777").pack(anchor="w", padx=8)

        row2 = tk.Frame(top)
        row2.pack(fill="x", **pad)
        tk.Label(row2, text="내용", font=self.font).pack(side="left")
        e_text = tk.Entry(row2, textvariable=v_text, width=52, font=self.font)
        e_text.pack(side="left", padx=4, fill="x", expand=True)

        preview = tk.Text(top, height=5, width=64, font=("맑은 고딕", 9), fg="#555", bg="#f4f4f4",
                          relief="flat", wrap="word")
        preview.insert("1.0", body.strip()[:1500])
        preview.configure(state="disabled")
        preview.pack(fill="x", **pad)

        bottom = tk.Frame(top)
        bottom.pack(fill="x", **pad)
        status = tk.Label(bottom, textvariable=v_status, font=("맑은 고딕", 10), fg="#555", anchor="w",
                          justify="left", wraplength=380)
        status.pack(side="left", fill="x", expand=True)
        b_cancel = tk.Button(bottom, text="취소 (Esc)", font=self.font, width=10)
        b_cancel.pack(side="right", padx=(4, 0))
        b_save = tk.Button(bottom, text="저장 (Enter)", font=self.font, width=12, bg="#2b6cb0", fg="white")
        b_save.pack(side="right")

        def refresh_wd(*_):
            d = parse_date_field(v_date.get(), today)
            v_wd.set(label(d) if d else "← 날짜?")

        def mark(name):
            return lambda *_: touched.add(name)

        refresh_wd()
        v_date.trace_add("write", refresh_wd)
        e_date.bind("<Key>", mark("date"))
        e_text.bind("<Key>", mark("text"))
        c_cat.bind("<<ComboboxSelected>>", mark("cat"))

        def apply_ai(ai):
            if not top.winfo_exists():
                return
            self.log(f"AI: {ai}")
            if ai is None:
                v_status.set("AI 없이 채웠어요 — 고칠 곳만 고치고 Enter")
                return
            if "date" not in touched and ai["date"] is not None:
                v_date.set(ai["date"].isoformat())
            if "cat" not in touched:
                v_cat.set(ai["category"])
            if "text" not in touched:
                v_text.set(ai["text"])
                e_text.icursor("end")
            v_status.set("고칠 곳만 고치고 Enter")

        def run_ai():
            ai = ask_gemini(body, today)
            self.events.put(("call", lambda: apply_ai(ai)))

        if v_status.get():
            threading.Thread(target=run_ai, daemon=True).start()

        busy = {"on": False}

        def close(reason="닫음"):
            self.log(f"창 닫힘: {reason}")
            self.popup = None
            top.destroy()

        def save(*_):
            self.log(f"저장 누름: 날짜={v_date.get()!r} 구분={v_cat.get()!r} 내용={v_text.get()!r} 바쁨={busy['on']}")
            if busy["on"]:
                return
            d = parse_date_field(v_date.get(), today)
            text = " ".join(v_text.get().split())
            if d is None:
                status.configure(fg="#c53030")
                v_status.set("날짜를 못 읽었어요. 예) 12/18, 2026-12-18, 내일, 금요일")
                self.log("막힘: 날짜를 못 읽음")
                e_date.focus_set()
                return
            if d < today:
                status.configure(fg="#c53030")
                v_status.set("지난 날짜예요. 챙길 날짜로 고쳐 주세요.")
                self.log("막힘: 지난 날짜")
                e_date.focus_set()
                return
            if not text:
                status.configure(fg="#c53030")
                v_status.set("내용이 비었어요.")
                e_text.focus_set()
                return
            row = build_row(d, v_cat.get(), text)
            busy["on"] = True
            b_save.configure(state="disabled")
            status.configure(fg="#555")
            v_status.set("저장하는 중…")

            def work():
                ok, msg = self.saver.save(row, body, where)
                self.events.put(("call", lambda: done(ok, msg, row)))

            threading.Thread(target=work, daemon=True).start()

        def done(ok, msg, row):
            self.log(f"저장 결과: {ok} {msg}")
            if ok:
                close("저장 끝")
                self.toast(f"✅ {label(date.fromisoformat(row['날짜']))} [{row['구분']}] {row['내용']} — {msg}", 3000)
            else:
                busy["on"] = False
                if top.winfo_exists():
                    b_save.configure(state="normal")
                    status.configure(fg="#c53030")
                    v_status.set(msg)

        b_save.configure(command=save)
        b_cancel.configure(command=lambda: close("취소 단추"))
        top.bind("<Return>", save)
        top.bind("<KP_Enter>", save)
        top.bind("<Escape>", lambda e: close("Esc"))
        top.protocol("WM_DELETE_WINDOW", lambda: close("창 X"))

        top.update_idletasks()
        w, h = top.winfo_width(), top.winfo_height()
        top.geometry(f"+{(top.winfo_screenwidth() - w) // 2}+{max(40, (top.winfo_screenheight() - h) // 3)}")
        top.deiconify()
        top.lift()
        top.focus_force()
        e_text.focus_set()
        e_text.icursor("end")

        self.log(f"창 열림: 날짜={v_date.get()} 구분={v_cat.get()} 내용={v_text.get()!r}")

        def check_front():
            front = top.winfo_exists() and _bring_to_front(int(top.wm_frame(), 16))
            self.log(f"창이 맨 앞: {bool(front)}")
            if top.winfo_exists() and not front:
                status.configure(fg="#c53030")
                v_status.set("이 창을 한 번 클릭한 뒤 Enter 를 눌러 주세요 (지금 Enter 는 다른 창으로 가요)")

        top.after(150, check_front)

    def run(self, mods: int | None = None, vk: int | None = None, once: bool = False):
        if once:
            self.events.put(("call", lambda: self._once()))
        else:
            threading.Thread(target=hotkey_loop, args=(mods, vk, self.events), daemon=True).start()
        self.root.after(100, self.poll)
        self.root.mainloop()

    def _once(self):
        body, where = read_note(0)
        if not body.strip():
            print("클립보드에 글이 없어요. 남길 글을 복사한 뒤 다시 실행하세요.")
            self.root.destroy()
            return
        self.show(body, where)
        self.popup.bind("<Destroy>", lambda e: self.root.after(3200, self.root.destroy)
                        if e.widget is self.popup or self.popup is None else None)


# ──────────────────────────── 켜기·끄기 ────────────────────────────

def _pid_file() -> pathlib.Path:
    return data_dir() / "quick_save" / "running.pid"


def stop() -> int:
    p = _pid_file()
    if not p.is_file():
        print("켜져 있지 않아요.")
        return 0
    pid = p.read_text(encoding="utf-8").strip()
    r = subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True, text=True)
    p.unlink(missing_ok=True)
    print("껐어요." if r.returncode == 0 else "이미 꺼져 있었어요.")
    return 0


def install_startup() -> int:
    import win32com.client
    startup = pathlib.Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    pythonw = pathlib.Path(sys.executable).with_name("pythonw.exe")
    link = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(startup / STARTUP_LINK))
    link.TargetPath = str(pythonw if pythonw.is_file() else sys.executable)
    link.Arguments = f'"{pathlib.Path(__file__).resolve()}"'
    link.WorkingDirectory = str(SKILL_DIR)
    link.Description = "지비톡 쪽지 빠른 저장 (my-skills admin-gbetalk)"
    link.Save()
    print(f"시작 프로그램에 넣었어요: {startup / STARTUP_LINK}\n빼려면 그 바로가기를 지우세요.")
    return 0


# ──────────────────────── Chrome 확장과 함께 켜기 (네이티브 메시징) ────────────────────────
# teacherlesson-from-neis 확장(background.js)이 Chrome 과 함께 켜질 때 chrome.runtime.connectNative 로 이 입구를 부른다.
# Chrome 은 레지스트리(HKCU\...\NativeMessagingHosts\<이름>)에 등록된 json 의 path(quick_save_host.bat)를 띄운다.

def unpacked_extension_id(path: str) -> str:
    """'압축해제된 확장 로드'로 설치한 확장의 ID: 절대 경로(UTF-16LE)의 SHA-256 앞 32자리를 0-f → a-p 로.
    드라이브 글자는 대문자로 맞춘다(2026-12-10 교사 PC 의 실제 ID 와 맞춰 봄)."""
    if len(path) > 1 and path[1] == ":":
        path = path[0].upper() + path[1:]
    digest = hashlib.sha256(path.encode("utf-16-le")).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def native_message(obj) -> bytes:
    """Chrome 네이티브 메시지 한 통: 4바이트(리틀 엔디언) 길이 + UTF-8 JSON."""
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    return len(data).to_bytes(4, "little") + data


def host_manifest(bat_path: str, ids) -> dict:
    return {"name": NATIVE_HOST_NAME, "description": "지비톡 쪽지 빠른 저장 켜기 (my-skills admin-gbetalk)",
            "path": bat_path, "type": "stdio",
            "allowed_origins": [f"chrome-extension://{i}/" for i in sorted(set(ids))]}


def _installed_extension_ids() -> set[str]:
    """이 PC Chrome 프로필들에 '압축해제'로 깔린 teacherlesson-from-neis 확장의 ID(다른 폴더에서 깔았어도 찾는다)."""
    import glob
    local = os.environ.get("LOCALAPPDATA", "")
    roots = [os.path.join(local, "Google", "Chrome", "User Data"), *glob.glob(os.path.join(local, "my-skills", "*"))]
    found: set[str] = set()
    for root in roots:
        for pref in glob.glob(os.path.join(root, "*", "Secure Preferences")) + glob.glob(os.path.join(root, "*", "Preferences")):
            try:
                with open(pref, encoding="utf-8") as f:
                    settings = (json.load(f).get("extensions") or {}).get("settings") or {}
            except (OSError, ValueError):
                continue
            for ext_id, s in settings.items():
                p = str((s or {}).get("path") or "").replace("/", "\\").rstrip("\\").lower()
                if p.endswith("teacherlesson-from-neis\\extension"):
                    found.add(ext_id)
    return found


def register_native_host() -> int:
    import winreg
    ids = {unpacked_extension_id(str(EXTENSION_DIR.resolve()))} | _installed_extension_ids()
    folder = data_dir() / "quick_save"
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "native-host.json"
    manifest.write_text(json.dumps(host_manifest(str(HOST_BAT.resolve()), ids), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, NATIVE_HOST_KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest))
    print(f"Chrome 에 등록했어요: {NATIVE_HOST_NAME}\n  허용한 확장 ID: {', '.join(sorted(ids))}\n  설정 파일: {manifest}\n"
          "teacherlesson-from-neis 확장을 chrome://extensions 에서 새로고침하면 다음부터 Chrome 과 함께 켜져요.\n"
          "빼려면: python quick_save.py --unregister-native-host")
    return 0


def unregister_native_host() -> int:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, NATIVE_HOST_KEY)
        print("Chrome 등록을 뺐어요.")
    except FileNotFoundError:
        print("등록돼 있지 않아요.")
    return 0


def _is_running() -> bool:
    h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, MUTEX_NAME)  # SYNCHRONIZE
    if h:
        ctypes.windll.kernel32.CloseHandle(h)
    return bool(h)


def _registry_path_dirs() -> list[str]:
    """더블클릭으로 켤 때와 같은 PATH(윈도우에 등록된 시스템+사용자 PATH). Chrome 이 물려받은 PATH 는 다를 수 있다."""
    import winreg
    out: list[str] = []
    for root, sub in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, sub) as key:
                out += [os.path.expandvars(d) for d in str(winreg.QueryValueEx(key, "Path")[0]).split(";") if d.strip()]
        except OSError:
            pass
    return out


def _has_quick_save_parts(pythonw: pathlib.Path) -> bool:
    python = pythonw.with_name("python.exe")
    try:
        r = subprocess.run([str(python if python.is_file() else pythonw), "-c", "import gspread, pywinauto, win32gui"],
                           capture_output=True, timeout=30, creationflags=0x08000000)  # CREATE_NO_WINDOW
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _pythonw_for_quick_save() -> str:
    """빠른 저장을 띄울 pythonw: 부품(gspread·pywinauto·pywin32)이 실제로 불러와지는 것.
    Chrome 이 띄운 입구는 Chrome 이 물려받은 PATH 의 pythonw 로 돌 수 있다(2026-12-10 교사 PC 9222 크롬:
    다른 저장소 .venv → 그 원래 파이썬도 uv 3.12 라 gspread 없음 → 저장 실패) → 등록된 PATH 를 먼저 본다.
    직접 정하려면 중앙 .env 에 ADMIN_GBETALK__QUICK_SAVE_PYTHON=<pythonw.exe 경로>."""
    cands: list[pathlib.Path] = []
    if setting("QUICK_SAVE_PYTHON"):
        cands.append(pathlib.Path(setting("QUICK_SAVE_PYTHON")))
    cands += [pathlib.Path(d) / "pythonw.exe" for d in _registry_path_dirs()]
    cands += [pathlib.Path(sys.executable).with_name("pythonw.exe"),
              pathlib.Path(getattr(sys, "_base_executable", "") or sys.executable).with_name("pythonw.exe")]
    seen: set[str] = set()
    for exe in cands:
        key = str(exe).lower()
        if key in seen or "windowsapps" in key or not exe.is_file():  # Store 가짜 python 은 Store 를 연다
            continue
        seen.add(key)
        if _has_quick_save_parts(exe):
            return str(exe)
    fallback = pathlib.Path(sys.executable).with_name("pythonw.exe")
    return str(fallback if fallback.is_file() else sys.executable)


def native_host(channel_in, channel_out) -> int:
    """Chrome 이 띄운 입구. 빠른 저장이 꺼져 있으면 분리해서 켜고(Chrome 이 꺼져도 남게), Chrome 과의 연결이
    끊길 때까지 기다린다. 표준 출력은 Chrome 과의 통로라 메시지 말고는 아무것도 쓰면 안 된다."""
    log = data_dir() / "quick_save" / "events.log"

    def note(msg: str) -> None:
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
        except OSError:
            pass

    state = "already-running"
    if not _is_running():
        cmd = [_pythonw_for_quick_save(), str(pathlib.Path(__file__).resolve()), "--if-not-running"]
        base = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                 "close_fds": True, "cwd": str(SKILL_DIR)}
        try:
            subprocess.Popen(cmd, creationflags=base | 0x01000000, **quiet)  # CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(cmd, creationflags=base, **quiet)  # Chrome 작업 묶음이 떼어 내기를 막으면
        state = "started"
    note(f"Chrome 확장이 부름: {'빠른 저장을 켬' if state == 'started' else '이미 켜져 있음'}")
    try:
        channel_out.write(native_message({"quick_save": state}))
        channel_out.flush()
        while channel_in.read(65536):  # 확장이 보내는 것은 없다. 끊기면(빈 읽기) 끝
            pass
    except OSError:
        pass
    note("Chrome 과의 연결 끝(빠른 저장은 계속 켜져 있음)")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    if "--native-host" in raw:
        # Chrome 통로(표준 출력)를 따로 쥐고, 다른 출력(설정 경고 등)은 통로로 새지 않게 돌린다
        channel_in, channel_out = sys.stdin.buffer, sys.stdout.buffer
        sys.stdout = sys.stderr
        load_env()
        return native_host(channel_in, channel_out)
    if hasattr(sys.stdout, "reconfigure") and sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="지비톡 쪽지 → 일정DB 단축키 저장")
    ap.add_argument("--register-native-host", action="store_true",
                    help="teacherlesson-from-neis 확장이 Chrome 과 함께 켤 수 있게 이 PC 에 등록(한 번)")
    ap.add_argument("--unregister-native-host", action="store_true", help="위 등록 빼기")
    ap.add_argument("--once", action="store_true", help="단축키 없이 지금 클립보드 글로 확인 창 한 번")
    ap.add_argument("--dry-run", action="store_true", help="시트에 쓰지 않고 data_dir 에 기록만")
    ap.add_argument("--stop", action="store_true", help="켜져 있는 것 끄기")
    ap.add_argument("--if-not-running", action="store_true",
                    help="이미 켜져 있으면 알림 없이 끝냄(수업 비서 실행 bat 처럼 매일 함께 켤 때)")
    ap.add_argument("--install-startup", action="store_true", help="윈도우 시작 프로그램에 바로가기 만들기")
    args = ap.parse_args(argv)
    load_env()
    if args.stop:
        return stop()
    if args.install_startup:
        return install_startup()
    if args.register_native_host:
        return register_native_host()
    if args.unregister_native_host:
        return unregister_native_host()
    folder = data_dir() / "quick_save"
    folder.mkdir(parents=True, exist_ok=True)
    saver = Saver(folder, dry_run=args.dry_run)
    if args.once:
        App(saver, "").run(once=True)
        return 0
    spec = setting("QUICK_SAVE_HOTKEY", DEFAULT_HOTKEY)
    try:
        mods, vk = parse_hotkey(spec)
    except ValueError as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), "지비톡 빠른 저장", 0x10)
        return 2
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)  # noqa: F841 (끝날 때까지 쥐고 있음)
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        if args.if_not_running:
            return 0
        ctypes.windll.user32.MessageBoxW(None, f"이미 켜져 있어요. 쪽지를 보다가 {spec} 를 누르세요.",
                                         "지비톡 빠른 저장", 0x40)
        return 0
    _pid_file().write_text(str(os.getpid()), encoding="utf-8")
    try:
        App(saver, spec.upper().replace("CTRL", "Ctrl").replace("ALT", "Alt").replace("SHIFT", "Shift")).run(mods, vk)
    finally:
        _pid_file().unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
