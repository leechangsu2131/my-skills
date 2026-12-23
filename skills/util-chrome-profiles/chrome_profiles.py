"""Chrome·Edge 프로필 매니저 (Windows / Python 3.10+)

설치: pip install -r requirements.txt
실행: 실행.bat 더블클릭, 또는 pythonw chrome_profiles.py
점검: python chrome_profiles.py --check   (프로필·열린 창 목록만 출력하고 끝냄)

Chrome·Edge 를 평소처럼 실행하고(로그인 상태 유지) Windows API 로 창을 다룬다.
창이 어느 프로필인지는 브라우저가 창마다 붙이는 작업표시줄 앱 ID(AppUserModelID)로 알아낸다.
  Chrome 기본 프로필 → "Chrome",  Profile 4 → "Chrome.UserData.Profile4"
  Edge   기본 프로필 → "MSEdge",  Profile 1 → "MSEdge.UserData.Profile1"
프로필 키: Chrome 은 폴더명 그대로("Profile 4"), Edge 는 "edge:Profile 1".
그래서 매니저 밖에서 연 창, 매니저를 다시 켜기 전부터 열려 있던 창도 프로필별로 잡힌다.
"""
from __future__ import annotations

import calendar
import copy
import ctypes
import ctypes.wintypes
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, load_env  # noqa: E402
from config_path import config_path  # noqa: E402
import chat_summary  # noqa: E402
import config_merge  # noqa: E402
import dashboard  # noqa: E402
import task_board  # noqa: E402
import task_done  # noqa: E402
import item_links  # noqa: E402
import brief_rows  # noqa: E402
import line_up  # noqa: E402
import command_queue  # noqa: E402
import state_log  # noqa: E402
import diagnostic_log as diag_log  # noqa: E402
import code_update  # noqa: E402
import code_run  # noqa: E402
import window_slots  # noqa: E402
import power  # noqa: E402
import auto_resume  # noqa: E402
import keep_alive  # noqa: E402

CODE_AT_START = code_update.code_stamps()   # 켤 때 읽어 들인 코드의 시각 — 뒤에 바뀌면 '새 판 있음'(ISSUE-075)

import win32api  # noqa: E402
import win32clipboard  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402
import win32process  # noqa: E402
import win32ui  # noqa: E402
from win32com.propsys import propsys, pscon  # noqa: E402

SKILL = "util-chrome-profiles"
load_env(skill=SKILL)

_BOARD_TID_RE = re.compile(r"\b([A-Z]{1,2}\d+(?:-\d+)?)\b", re.I)
_MULTI_WS_RE = re.compile(r"\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?다요])\s")

LOCAL = Path(os.environ["LOCALAPPDATA"])
# prefix=프로필 키 앞머리, aumid=앱 ID 바탕, install=설치 폴더(Application 의 상위), env=User Data 덮어쓰기 설정 키
BROWSERS = [
    {"prefix": "", "label": "Chrome", "aumid": "Chrome", "exe": "chrome.exe",
     "install": Path("Google") / "Chrome", "env": "CHROME_USER_DATA_DIR"},
    {"prefix": "edge:", "label": "Edge", "aumid": "MSEdge", "exe": "msedge.exe",
     "install": Path("Microsoft") / "Edge", "env": "EDGE_USER_DATA_DIR"},
]
for _b in BROWSERS:
    _b["user_data"] = Path(os.path.expandvars(os.environ.get(_b["env"], "")) or LOCAL / _b["install"] / "User Data")
BROWSER_EXES = tuple(os.sep + b["exe"] for b in BROWSERS)
CONFIG = config_path(data_dir(SKILL))
REAL_CONFIG = config_path(data_dir(SKILL))  # import 때 고정한 공유 설정 경로 — 시험 대역과 구분
CHAT_ITEMS = data_dir(SKILL) / "chat_items.json"   # 이 PC 전용: 대화 주소 → 맡김표 항목(ISSUE-046, 대화 글은 저장 안 함)
PROFILE_LINKS = data_dir(SKILL) / "profile_links.json"   # 이 PC 전용: 로그인 안 한 프로필 폴더 → 계정 아이디


def _guard_shared_write(path: Path) -> None:
    """시험 코드가 실제 공유 설정 및 관련 파일을 쓰지 못하게 막는다."""
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        return
    path = Path(path).resolve()
    real = Path(REAL_CONFIG).resolve()
    related = {real, real.with_name("writer.json")}
    if path in related or path.parent == real.parent and (
            path.name.startswith("pending-") or
            (path.name.startswith(real.stem + "-") and path.suffix == real.suffix)):
        raise RuntimeError("시험이 진짜 공유 설정에 쓰려 함")


def important_changes(disk: dict, merged: dict, mode_keys=()) -> list[str]:
    """디스크 값과 쓰려는 값의 중요 설정 차이(모드·모드 칸·권한 단계·스캔 제외 +/−). ISSUE-153."""
    out = []
    for key in ("automation_mode", *mode_keys, "allow_level"):
        if key in disk and disk.get(key) != merged.get(key):
            out.append(f"{key}: {disk.get(key)!r} → {merged.get(key)!r}")
    old, new = set(disk.get("claude_excluded") or []), set(merged.get("claude_excluded") or [])
    out += [f"+{sid[:12]}" for sid in sorted(new - old)] + [f"−{sid[:12]}" for sid in sorted(old - new)]
    return out


def is_worktree_script(script: Path) -> bool:
    """스크립트가 git 작업 사본(저장소 루트 .git 이 파일)이나 Codex 작업 폴더에 있나(ISSUE-153)."""
    script = Path(script).resolve()
    low = str(script).lower().replace("\\", "/")
    return (script.parent.parent.parent / ".git").is_file() or "/.codex/worktrees/" in low


def _is_worktree_read_only() -> bool:
    if os.environ.get("MYSKILLS_ALLOW_WORKTREE_WRITE") == "1":
        return False
    return is_worktree_script(Path(__file__))
UNGROUPED = config_merge.UNGROUPED
OTHER = "기타 브라우저 창"
CHANGE_THRESHOLD = 2.0   # 32x32 흑백 축소본의 평균 밝기 차이. 클수록 둔감하다.
CAPTURE_BUDGET = 0.04    # 1초마다 캡처에 쓰는 최대 시간(초). 80ms UI 멈춤 기준 아래로 유지(ISSUE-139).
THUMB_W, THUMB_H = 240, 150


# ───────────────────────── Chrome / Windows 유틸 ─────────────────────────
def find_exe(browser: dict) -> str | None:
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        p = Path(os.environ.get(base, "")) / browser["install"] / "Application" / browser["exe"]
        if p.exists():
            return str(p)
    return None


def format_profile_name(name: str, email: str) -> str:
    """sc.gyo6.net 처럼 도메인만 프로필 이름인 경우 이메일 앞 숫자(예: 262a168 -> 168)를 앞으로 세운다."""
    name = (name or "").strip()
    email = (email or "").strip()
    if email and (not name or "." in name):
        local = email.split("@")[0]
        m = re.match(r"^[0-9]*[a-zA-Z]+(\d+)$", local)
        short = m.group(1) if m else local
        return f"{short} ({email})"
    return f"{name} ({email})" if email else name


def load_profiles() -> dict[str, dict]:
    """설치된 브라우저마다 Local State 에서 프로필을 읽는다.
    {키: {"name": 표시 이름, "folder": 폴더명, "exe": 실행 파일, "browser": 브라우저 정보, "sid": 저장용 이름}}
    키(폴더명, Edge 는 "edge:폴더명")는 이 PC 안에서만 뜻이 있다. 설정 파일에는 PC 가 달라도 같은 계정이면 같은
    sid("acct:이메일", Edge 는 "edge:acct:이메일")로 적는다. 로그인 안 한 프로필은 폴더 키를 그대로 쓴다."""
    out = {}
    for browser in BROWSERS:
        exe, state = find_exe(browser), browser["user_data"] / "Local State"
        if not exe or not state.is_file():
            continue
        cache = json.loads(state.read_text(encoding="utf-8"))["profile"]["info_cache"]
        for folder in sorted(cache, key=_natural):
            info = cache[folder]
            name = format_profile_name(info.get("name") or folder, (info.get("user_name") or "").strip())
            email = (info.get("user_name") or "").strip()
            if browser["prefix"]:
                name = f"{browser['label']} · {name}"
            key = browser["prefix"] + folder
            sid = f"{browser['prefix']}acct:{email.lower()}" if email else key
            out[key] = {"name": name, "folder": folder, "exe": exe, "browser": browser, "sid": sid}
    if not out:
        raise FileNotFoundError("Chrome·Edge 를 찾지 못했습니다.")
    seen: dict[str, int] = {}
    for info in out.values():
        seen[info["sid"]] = seen.get(info["sid"], 0) + 1
    for key, info in out.items():  # 같은 계정이 두 프로필에 있으면(드묾) 헷갈리지 않게 폴더 키로
        if seen[info["sid"]] > 1:
            info["sid"] = key
    return out


def _natural(text: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def _aumid_part(text: str) -> str:
    """Chrome 이 앱 ID 를 만들 때처럼 영문·숫자·점만 남긴다."""
    return re.sub(r"[^A-Za-z0-9.]", "", text)


def aumid_table(profiles: dict[str, dict]) -> dict[str, str]:
    """{창의 앱 ID: 프로필 키}"""
    table = {}
    for key, info in profiles.items():
        browser = info["browser"]
        table[f"{browser['aumid']}.{_aumid_part(browser['user_data'].name)}.{_aumid_part(info['folder'])}"] = key
        if info["folder"] == "Default":
            table[browser["aumid"]] = key
    return table


_exe_cache: dict[int, bool] = {}


def _is_chrome_pid(pid: int) -> bool:
    if pid not in _exe_cache:
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            try:
                exe = win32process.GetModuleFileNameEx(handle, 0)
            finally:
                win32api.CloseHandle(handle)
            _exe_cache[pid] = exe.lower().endswith(BROWSER_EXES)
        except Exception:
            _exe_cache[pid] = False
    return _exe_cache[pid]


_exe_name_cache: dict[int, str] = {}
COLD_START_WAIT = 15   # 꺼진 브라우저를 켤 때 첫 창을 기다리는 최대 초(ISSUE-091)


def _pid_exe_name(pid: int) -> str:
    if pid not in _exe_name_cache:
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            try:
                _exe_name_cache[pid] = os.path.basename(win32process.GetModuleFileNameEx(handle, 0)).lower()
            finally:
                win32api.CloseHandle(handle)
        except Exception:
            _exe_name_cache[pid] = ""
    return _exe_name_cache[pid]


def browser_has_window(exe: str) -> bool:
    """그 브라우저(chrome.exe·msedge.exe)의 보이는 창이 하나라도 있나 — 꺼진 브라우저를 처음 켤 때(ISSUE-091)."""
    want = os.path.basename(str(exe)).lower()
    for hwnd in chrome_windows():
        if _pid_exe_name(win32process.GetWindowThreadProcessId(hwnd)[1]) == want:
            return True
    return False


def window_aumid(hwnd: int) -> str | None:
    try:
        _user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        _user32.GetPropW.restype = ctypes.c_void_p
        _kernel32.GlobalGetAtomNameW.argtypes = [ctypes.c_ushort, ctypes.c_wchar_p, ctypes.c_int]
        _kernel32.GlobalGetAtomNameW.restype = ctypes.c_uint
        atom = _user32.GetPropW(int(hwnd), "MySkills.OrigAppId")
        if atom:
            name = ctypes.create_unicode_buffer(512)
            if _kernel32.GlobalGetAtomNameW(int(atom), name, len(name)):
                return name.value or None
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or None
    except Exception:
        return None


def chrome_windows() -> list[int]:
    """보이는 Chrome·Edge 브라우저 창(대화상자·팝업 제외)."""
    found = []

    def callback(hwnd, _):
        if (win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == "Chrome_WidgetWin_1"
                and win32gui.GetWindowText(hwnd) and not win32gui.GetWindow(hwnd, win32con.GW_OWNER)
                and _is_chrome_pid(win32process.GetWindowThreadProcessId(hwnd)[1])):
            found.append(hwnd)
        return True

    win32gui.EnumWindows(callback, None)
    return found


def vscode_windows() -> list[int]:
    """보이는 VS Code(Code.exe) 최상위 창을 Z 순서(가장 최근 사용 순)로 돌려준다."""
    found: list[int] = []

    def callback(hwnd, _):
        try:
            if (win32gui.IsWindowVisible(hwnd)
                    and win32gui.GetClassName(hwnd) == "Chrome_WidgetWin_1"
                    and win32gui.GetWindowText(hwnd)
                    and not win32gui.GetWindow(hwnd, win32con.GW_OWNER)):
                pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                if _pid_exe_name(pid) == "code.exe":
                    found.append(hwnd)
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        pass
    return found


def recent_vscode_window(windows: list[int] | None = None) -> int | None:
    """가장 최근에 쓴 VS Code 창(Z 순서 첫 번째). 없으면 None."""
    items = vscode_windows() if windows is None else list(windows)
    return items[0] if items else None


def win_title(hwnd: int) -> str:
    try:
        return win32gui.GetWindowText(hwnd) or ""
    except Exception:
        return ""


def chat_title_from_window(title: str) -> str:
    """'대화 이름 - Claude - Chrome' 같은 창 제목에서 대화 이름만. claude.ai 기본 제목이면 ''."""
    if re.fullmatch(r"\s*Claude(\s*[-—–].*)?", title or "", flags=re.IGNORECASE):
        return ""   # 'Claude - Chrome': 대화 이름이 없는 기본 제목
    return re.sub(r"\s*[-—–]\s*Claude.*$", "", title or "").strip()


_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
# 사람이 쓰거나 매니저가 앞으로 가져온 창 — 백그라운드 Claude 탭 '다 읽음' 기억을 지운다(ISSUE-113).
# 화면 스레드(monitor·activate)가 넣고 읽기 스레드(TextScanner)가 뺀다.
_touched_windows: set[int] = set()


def activate(hwnd: int) -> bool:
    """창을 앞으로. Windows 의 포그라운드 제한을 피하려고 입력 스레드를 잠시 잇는다."""
    if not win32gui.IsWindow(hwnd):
        return False
    _touched_windows.add(hwnd)   # 매니저가 그 창에 글을 보내는 등 — 뒤 탭을 다시 읽게
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    me = win32api.GetCurrentThreadId()
    fg = win32gui.GetForegroundWindow()
    fg_thread = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
    attached = False
    try:
        if fg_thread and fg_thread != me:
            attached = bool(_user32.AttachThreadInput(me, fg_thread, True))
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            _user32.AttachThreadInput(me, fg_thread, False)
    return win32gui.GetForegroundWindow() == hwnd


def close_window(hwnd: int) -> None:
    """창의 X 버튼을 누른 것과 같다. 작성 중인 글이 있으면 Chrome 이 '나가시겠습니까?'를 묻는다."""
    if win32gui.IsWindow(hwnd):
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


CLOSE_CHECK_MS = 4000   # 일괄 닫기 뒤 남은 창을 확인하기까지


def window_alive(hwnd: int) -> bool:
    try:
        return bool(win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
    except Exception:
        return False


def monitor_of(hwnd: int) -> int | None:
    """창이 있는 모니터 번호(0부터, 모니터 목록 순서). 모르면 None."""
    try:
        target = int(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))
        return next((i for i, m in enumerate(win32api.EnumDisplayMonitors()) if int(m[0]) == target), None)
    except Exception:
        return None


def owned_popup_titles(hwnd: int) -> list[str]:
    """창에 딸려 떠 있는 확인 창 제목(예: '사이트에서 나가시겠습니까?', '페이지를 복원하시겠습니까?')."""
    titles = []

    def callback(child, _):
        try:
            if win32gui.GetWindow(child, win32con.GW_OWNER) == hwnd and win32gui.IsWindowVisible(child):
                text = win32gui.GetWindowText(child)
                if text:
                    titles.append(text)
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        pass
    return titles


def get_clipboard() -> str | None:
    try:
        win32clipboard.OpenClipboard()
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        pass
    return None


def set_clipboard(text: str) -> None:
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def press_ctrl_v() -> None:
    press_keys([win32con.VK_CONTROL], ord("V"))


# ───── 일괄 입력의 특수 키: {Enter}, {Ctrl+A}, {대기 1} 처럼 중괄호로 적는다 ─────
_VK = win32con
SPECIAL_KEYS = {
    "enter": _VK.VK_RETURN, "엔터": _VK.VK_RETURN, "tab": _VK.VK_TAB, "탭": _VK.VK_TAB,
    "esc": _VK.VK_ESCAPE, "escape": _VK.VK_ESCAPE, "space": _VK.VK_SPACE, "스페이스": _VK.VK_SPACE,
    "backspace": _VK.VK_BACK, "bs": _VK.VK_BACK, "delete": _VK.VK_DELETE, "del": _VK.VK_DELETE,
    "insert": _VK.VK_INSERT, "up": _VK.VK_UP, "down": _VK.VK_DOWN, "left": _VK.VK_LEFT,
    "right": _VK.VK_RIGHT, "home": _VK.VK_HOME, "end": _VK.VK_END, "pageup": _VK.VK_PRIOR,
    "pagedown": _VK.VK_NEXT, **{f"f{i}": getattr(_VK, f"VK_F{i}") for i in range(1, 13)},
}
MODIFIER_KEYS = {"ctrl": _VK.VK_CONTROL, "컨트롤": _VK.VK_CONTROL, "shift": _VK.VK_SHIFT,
                 "시프트": _VK.VK_SHIFT, "alt": _VK.VK_MENU, "알트": _VK.VK_MENU}
EXTENDED_KEYS = {_VK.VK_INSERT, _VK.VK_DELETE, _VK.VK_HOME, _VK.VK_END, _VK.VK_PRIOR, _VK.VK_NEXT,
                 _VK.VK_UP, _VK.VK_DOWN, _VK.VK_LEFT, _VK.VK_RIGHT}
MAX_WAIT = 10.0


_INJECT = {"tick": None, "user_tick": None}   # 매니저가 마지막으로 누른 키 시각 / 그 전 사람의 마지막 입력 시각(ISSUE-063)


def _key_event(vk: int, up: bool) -> None:
    _note_user_input()   # 누르기 전에 사람의 마지막 입력을 적어 둠 — 우리 키가 '사람이 쓰는 중'으로 잡히지 않게
    flags = (win32con.KEYEVENTF_KEYUP if up else 0) | (win32con.KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_KEYS else 0)
    win32api.keybd_event(vk, win32api.MapVirtualKey(vk, 0), flags, 0)
    _INJECT["tick"] = _now_tick()


def press_keys(mods: list[int], vk: int) -> None:
    for m in mods:
        _key_event(m, False)
    _key_event(vk, False)
    _key_event(vk, True)
    for m in reversed(mods):
        _key_event(m, True)


def parse_macro(text: str) -> list[tuple]:
    """글과 {특수 키}를 차례대로 나눈다. 결과: ("text", 글) / ("keys", [수식키], vk, 이름) / ("wait", 초)
    {{ 와 }} 는 중괄호 글자 그대로. 모르는 키 이름이면 ValueError."""
    steps: list[tuple] = []
    buffer = ""
    for m in re.finditer(r"\{\{|\}\}|\{([^{}]*)\}|[^{}]+|[{}]", text):
        token = m.group(0)
        if token in ("{{", "}}"):
            buffer += token[0]
            continue
        if m.group(1) is None:
            buffer += token
            continue
        if buffer:
            steps.append(("text", buffer))
            buffer = ""
        inner = m.group(1).strip()
        wait = re.fullmatch(r"(?i)(?:대기|wait)\s*([\d.]+)\s*(?:초|s)?", inner)
        if wait:
            steps.append(("wait", min(float(wait.group(1)), MAX_WAIT)))
            continue
        parts = [p.strip().lower() for p in inner.replace(" ", "").split("+") if p.strip()]
        if not parts:
            raise ValueError(f"빈 키 이름: {token}")
        *mod_names, key_name = parts
        try:
            mods = [MODIFIER_KEYS[name] for name in mod_names]
        except KeyError as e:
            raise ValueError(f"모르는 수식 키 {e} — Ctrl·Shift·Alt 만 됩니다: {token}") from None
        if key_name in SPECIAL_KEYS:
            vk = SPECIAL_KEYS[key_name]
        elif len(key_name) == 1 and key_name.isascii() and key_name.isalnum():
            vk = ord(key_name.upper())
        else:
            raise ValueError(f"모르는 키 이름: {token}")
        steps.append(("keys", mods, vk, inner))
    if buffer:
        steps.append(("text", buffer))
    return steps


# ───── 탭 정리: UI 자동화(UIA)로 탭 줄을 읽어 지울 탭의 X 단추만 누른다(창 전환·마우스 없음) ─────
CLOSE_BUTTON_NAMES = {"닫기", "close", "탭 닫기", "close tab"}
TAB_MODES = {"others": "다른 탭", "right": "오른쪽 탭", "left": "왼쪽 탭",
             "non_claude": "Claude 탭 외 모두"}


def browser_tabs(hwnd: int) -> list[dict]:
    """창의 탭을 탭 줄 순서대로 [{"name", "selected", "close"}]. 웹 페이지 안(Document)은 들여다보지 않는다."""
    import uiautomation as auto
    tabs, stack = [], [(auto.ControlFromHandle(hwnd), 0)]
    while stack:
        control, depth = stack.pop()
        try:
            kind = control.ControlTypeName
        except Exception:
            continue
        if kind == "TabItemControl":
            try:
                selected = bool(control.GetSelectionItemPattern().IsSelected)
            except Exception:
                selected = False
            buttons = [b for b in control.GetChildren() if b.ControlTypeName == "ButtonControl"]
            close = next((b for b in buttons if (b.Name or "").strip().lower() in CLOSE_BUTTON_NAMES),
                         buttons[-1] if buttons else None)
            tabs.append({"name": control.Name, "selected": selected, "close": close, "control": control})
            continue
        if kind == "DocumentControl" or depth >= 14:
            continue
        children = control.GetChildren()
        stack.extend((c, depth + 1) for c in reversed(children))
    return tabs


def tabs_to_close(tabs: list[dict], mode: str) -> list[dict]:
    """지금 보는 탭(여러 개 골라 둔 경우 그 탭들)을 기준으로 닫을 탭. 보는 탭을 못 찾으면 아무것도 안 닫는다."""
    if mode == "non_claude":
        if not any("claude" in (t.get("name") or "").lower() for t in tabs):
            return []
        return [t for t in tabs if "claude" not in (t.get("name") or "").lower()]
    picked = [i for i, t in enumerate(tabs) if t["selected"]]
    if not picked:
        return []
    if mode == "others":
        return [t for t in tabs if not t["selected"]]
    if mode == "right":
        return tabs[picked[-1] + 1:]
    if mode == "left":
        return tabs[:picked[0]]
    raise ValueError(mode)


def reorder(names: list[str], name: str, where: str) -> list[str]:
    """그룹 이름 목록에서 name 을 where('up'|'down'|'top'|'bottom') 로 옮긴 새 목록을 돌려준다."""
    out = list(names)
    if name not in out:
        return out
    idx = out.index(name)
    if where == "up" and idx > 0:
        out[idx - 1], out[idx] = out[idx], out[idx - 1]
    elif where == "down" and idx < len(out) - 1:
        out[idx], out[idx + 1] = out[idx + 1], out[idx]
    elif where == "top" and idx > 0:
        out.insert(0, out.pop(idx))
    elif where == "bottom" and idx < len(out) - 1:
        out.append(out.pop(idx))
    return out


def active_claude_tab(tabs: list[dict]) -> tuple[int, dict] | None:
    """선택된 탭이 정확히 하나이고 Claude 탭일 때 (위치, 탭)을 돌려준다."""
    picked = [(i, tab) for i, tab in enumerate(tabs) if tab.get("selected")]
    if len(picked) != 1 or "claude" not in (picked[0][1].get("name") or "").lower():
        return None
    return picked[0]


def close_tabs(targets: list[dict]) -> tuple[int, int]:
    """오른쪽부터 차례로 X 단추를 누른다. (닫음, 못 닫음)"""
    closed = failed = 0
    for tab in reversed(targets):
        try:
            tab["close"].GetInvokePattern().Invoke()
            closed += 1
            time.sleep(0.06)
        except Exception:
            failed += 1
    return closed, failed


# ───── 웹 페이지 글 읽기·문구 찾아 누르기 (UIA. 지금 보이는 탭의 페이지만) ─────
CLICKABLE_TYPES = ("ButtonControl", "HyperlinkControl", "MenuItemControl", "TabItemControl",
                   "ListItemControl", "CheckBoxControl", "RadioButtonControl", "SplitButtonControl")
PAUSE_LINE = re.compile(
    r"일시\s*중지|일시\s*멈춤|다시\s*제공|이후\s*다시|사용량.{0,30}(한도|제한|초과|다시)|한도.{0,20}(도달|초과)"
    r"|usage\s*limit|limit.{0,40}(reset|again)|resets?\s+(at|in)|try\s+again\s+(after|at|in)"
    r"|까지\s*무료\s*메시지|무료\s*메시지.{0,20}(다시|사용|제공)|메시지를?\s*(모두\s*)?(사용|소진)(했|하였)"
    r"|다시\s*사용할\s*수\s*없|out\s+of\s+(free\s+)?messages", re.I)
PAUSE_TAIL_LINES = 60   # 일시 중지 안내는 보통 페이지 맨 아래(입력칸 근처)에 뜬다. 대화 속 인용은 무시하려고 끝부분만 본다.


def is_pause_done_recent(done_entry, norm: str | None, now_dt: datetime | None = None) -> bool:
    """방금 끝난 일시 중지 배너(2시간 이내)만 재기록을 막고, 날짜·시간이 새로 도래한 일시 중지는 다시 기록한다."""
    if not norm or not isinstance(done_entry, dict):
        return False
    if done_entry.get("text") != norm:
        return False
    try:
        until = datetime.fromisoformat(done_entry.get("until", ""))
    except ValueError:
        return False
    return (now_dt or datetime.now()) < until


def _uia():
    import uiautomation as auto
    from uiautomation import uiautomation as core
    auto.Logger.SetLogFile("")   # 기본은 지금 폴더(저장소 안)에 @AutomationLog.txt 를 만든다 → 끔
    return auto, core._AutomationClient.instance().IUIAutomation


def page_text(hwnd: int) -> str | None:
    """창의 지금 탭 웹 페이지 글 전체. 못 읽으면 None."""
    auto, client = _uia()
    cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl)
    element = auto.ControlFromHandle(hwnd).Element.FindFirst(4, cond)  # 4 = TreeScope_Descendants
    if not element:
        return None
    try:
        return auto.Control.CreateControlFromElement(element).GetTextPattern().DocumentRange.GetText(-1)
    except Exception:
        return None


def dialog_pause_text(hwnd: int) -> str | None:
    """사용량 제한 팝업 다이얼로그(모달)에서 일시 중지 안내 문구를 읽는다.
    page_text() 는 DocumentControl 만 보므로 모달 팝업 텍스트를 놓칠 때를 보완한다.
    짧은 텍스트만 반환해 성능 영향을 최소화한다."""
    try:
        auto, client = _uia()
        cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.WindowControl)
        root = auto.ControlFromHandle(hwnd)
        dialog = root.Element.FindFirst(4, cond)
        if not dialog:
            return None
        ctrl = auto.Control.CreateControlFromElement(dialog)
        try:
            text = ctrl.GetTextPattern().DocumentRange.GetText(2000)
        except Exception:
            # TextPattern 없으면 모든 Static/Text 자식의 Name 으로 조합
            parts = []
            for child in ctrl.GetChildren():
                name = child.Name or ""
                if name and len(name) < 500:
                    parts.append(name)
            text = " ".join(parts)
        return text or None
    except Exception:
        return None


def find_pause_line(text: str, hwnd: int | None = None) -> str | None:
    """페이지 끝부분(또는 아티팩트가 열려 밀린 경우 앞쪽 배너)에서 '사용량 일시 중지' 줄을 찾는다.
    hwnd 를 넘기면 모달 팝업 다이얼로그 텍스트도 fallback 으로 탐색한다."""
    from usage_pause import find_resume
    all_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    tail = all_lines[-PAUSE_TAIL_LINES:]
    for i in range(len(tail) - 1, -1, -1):
        for candidate in (tail[i], " ".join(tail[i:i + 2])):  # 시각이 다음 줄로 넘어간 경우
            if len(candidate) < 300 and PAUSE_LINE.search(candidate) and (find_resume(candidate) or usage_pause.is_no_time_spent(candidate)):
                return candidate
    # 오른쪽 아티팩트 패널 등이 길게 열려 배너가 끝 60줄 밖으로 밀린 경우 짧은 독립 배너만 추가 탐색
    rest = all_lines[:-PAUSE_TAIL_LINES]
    for i in range(len(rest) - 1, -1, -1):
        ln = rest[i]
        if len(ln) >= 150 or ln.startswith(('"', "'", "예:", "예시")):
            continue
        if PAUSE_LINE.search(ln) and (find_resume(ln) or usage_pause.is_no_time_spent(ln)):
            return ln
    # 모달 팝업 다이얼로그 fallback: page_text 가 DocumentControl 밖의 팝업을 놓칠 때
    if hwnd:
        dlg_text = dialog_pause_text(hwnd)
        if dlg_text:
            dlg_lines = [ln.strip() for ln in dlg_text.splitlines() if ln.strip()]
            for i in range(len(dlg_lines) - 1, -1, -1):
                for candidate in (dlg_lines[i], " ".join(dlg_lines[i:i + 2])):
                    if len(candidate) < 300 and PAUSE_LINE.search(candidate) and (find_resume(candidate) or usage_pause.is_no_time_spent(candidate)):
                        return candidate
    return None


STREAMING_NAMES = ("현재 스트리밍 중인 메시지", "Streaming message")   # claude.ai 가 답을 쓰는 동안 붙이는 메시지 이름
STOP_NAMES = ("응답 중지", "Stop response", "Stop generating")       # 답을 쓰는 동안 보이는 단추
SEND_NAMES = ("메시지 보내기", "Send message")                       # 답이 끝나고 입력 가능한 상태일 때 보이는 단추
AUTO_CLICK_DEFAULT = ["계속", "다시 시도", "Retry", "Continue", "다음", "다시 보내기"]   # 자동으로 누를 단추 이름(정확히 같은 이름만 — 답마다 있는 '재시도'와 섞이지 않게)
AUTO_CLICK_COOLDOWN = 120                        # 같은 창은 2분에 한 번까지
_WHEN = re.compile(r"(방금|\d+\s*(초|분|시간|일)\s*전|어제)\s*$")
_ASKS = re.compile(r"\?\s*$|\?\s|할까요|하시겠|괜찮을까요|좋을까요|원하시면|알려\s*주세요|골라\s*주세요|확인해\s*주세요"
                   r"|어느\s*쪽|어떻게\s*할|승인(?:해\s*주|\s*부탁|하시겠|\s*여부)|답해\s*주시면|정해\s*주세요|결정해\s*주"
                   r"|선택해\s*주|말씀해\s*주|고르시|골라\s*주|번호로|어떨까요|어떤\s*것|바랍니다|답변해\s*주", re.M)
# 질문 꼴이지만 답을 기다리는 게 아닌 문장(ISSUE-172, 12-20 신고 'T145 끝남인데 답변 필요'·'이제 뭘 할까요?도 질문으로 봄'):
# ① 조건 붙은 인사말 '운영 주소에서 이상한 곳이 있으면 알려 주세요' ② 일을 다 하고 다음 일을 묻는 말 '이제 뭘 할까요?'
_COURTESY_RE = re.compile(r"(?:있으면|있으시면|생기면|필요하면|필요하시면|궁금하면|궁금하시면|이상하면|불편하면|안\s*되면|안\s*맞으면"
                          r"|틀리면|다르면|원하시면|싶으시면)\s*(?:언제든(?:지)?\s*)?[^.?!]{0,20}?(?:알려|말씀해|불러|얘기해|이야기해)\s*주")
_NEXT_TASK_RE = re.compile(r"(?:이제|다음(?:에|으로|엔)?|그\s*다음(?:에|으로)?|또|그럼)\s*(?:뭘|무엇을|무얼|뭐|어떤\s*(?:일|작업)을?)\s*"
                           r"(?:할까요|하면\s*될까요|해\s*드릴까요|진행할까요|하실래요|맡을까요)"
                           r"|더\s*(?:시키실|하실|맡기실|맡길|시킬)\s*(?:일|작업)(?:이|은)?\s*(?:있으|있나|있을까)")
_USER_TODO_RE = re.compile(r"사용자가\s*결정하거나\s*해줄\s*일\s*:\s*(.+)")
_ASK_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|(?<=다)\s+")
_ASK_PUNCT_RE = re.compile(r"\?(?:$|\s|['\")\]])")
_ASK_BULLET_RE = re.compile(r"^(?:[\s\-*>•]+|\d+\.\s+)")

# 끝맺음 판별 표지(ISSUE-141): 마지막 답 끝 600자에서 '질문(asking)' 다음으로 확인한다.
REPLY_FINISH_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("더 시키신 작업 다 끝남", re.compile(r"더\s*시키(?:신|실)\s*(?:작업|일)(?:은|이)?\s*(?:다\s*끝났|없)")),
    ("새로 맡을 일 없음", re.compile(r"새로\s*맡을\s*수\s*있는\s*일은\s*지금\s*없")),
    ("[상태] 다음: 없음", re.compile(r"\[상태\][^\n]*다음\s*:\s*없음")),
    ("작업 다 끝남", re.compile(r"(?:다\s*끝났|모두\s*끝났|작업(?:이|은)?\s*끝났|끝냈습니다|끝냈어요)")),
    ("작업 마침", re.compile(r"마쳤습니다|마쳤어요|마무리했(?:습니다|어요)")),
    ("완료", re.compile(r"(?:완료했|완료하였|완료되었|완료됐|완료로\s*표시)")),
    ("합침", re.compile(r"(?:합쳤어요|합쳤습니다|합쳐졌|병합했|머지했|머지\s*완료)")),
    ("PR 올림", re.compile(r"PR(?:\s*#?\s*\d+)?(?:\s*(?:을|를))?\s*올(?:림|렸)")),
    ("MR 완료/올림", re.compile(r"MR\s*!?\s*\d+(?:\s*(?:을|를))?\s*(?:올(?:림|렸)|합(?:침|쳤)|병합|머지|완료|제출)")),
    ("그만둠", re.compile(r"그만둠")),
    ("남은 할 일 없음", re.compile(r"할\s*(?:일|것)(?:은|이)?\s*(?:더\s*)?(?:남아\s*있지\s*않|남지\s*않|없습니다|없어요)")),
)
_REPLY_MIDWAY_RE = re.compile(
    r"이어서\s*(?:진행)?하겠"
    r"|다음\s*단계로"
    r"|(?:돌리는|확인하는|진행하는|기다리는|분석하는|살펴보는|수정하는|테스트하는|검토하는|실행하는|작업하는|준비하는)\s*중(?:입니다|이에요|예요)?"
    r"|(?:확인|진행|검토|테스트|분석|실행|작업|수정|점검)\s*중(?:입니다|이에요|예요)"
    r"|(?:기다리는\s*중|확인하고\s*있|진행하고\s*있|돌리고\s*있|작업하고\s*있|수정하고\s*있|살펴보고\s*있|테스트하고\s*있|분석하고\s*있)"
    r"|[가-힣]+\s*중입니다[.!~\"'\s]*$"
    r"|[가-힣](?:게요|겠습니다|겠어요)"   # '이제 시험 돌릴게요'·'올리겠습니다' — 앞으로 할 일을 말하고 끝남(12-18 총괄)
)


def reply_finish_state(text: str) -> tuple[str, str]:
    """마지막 답 끝부분을 읽어 ('finished'|'asking'|'midway'|'', 까닭 한 줄)을 돌려준다."""
    body = (text or "").strip()
    if not body:
        return "", ""
    if is_asking_reply(body):
        return "asking", "질문으로 끝남"
    tail = body[-600:]
    nxt = None
    for m in _NEXT_TASK_RE.finditer(tail):
        nxt = m   # 다음 일 묻기는 '끝남'(ISSUE-172) — 그 뒤에 진행 중 말이 있으면 아래에서 진행 중이 이김
    best_finish: tuple[int, str] | None = None
    for label, pat in REPLY_FINISH_MARKERS:
        for m in pat.finditer(tail):
            if best_finish is None or m.end() > best_finish[0]:
                best_finish = (m.end(), label)
    if nxt and (best_finish is None or nxt.end() > best_finish[0]):
        best_finish = (nxt.end(), "끝남 — 다음 일 물음")
    best_midway: tuple[int, str] | None = None
    for m in _REPLY_MIDWAY_RE.finditer(tail):
        if best_midway is None or m.end() > best_midway[0]:
            best_midway = (m.end(), m.group(0).strip())
    if best_midway and (best_finish is None or best_midway[0] >= best_finish[0]):
        return "midway", f"진행 중({best_midway[1][:30]})"
    if best_finish:
        return "finished", best_finish[1]
    return "", ""


def _drop_soft_asks(text: str) -> str:
    """조건 붙은 인사말·다음 일 묻기 문장을 빼고 돌려준다(ISSUE-172) — 그것만으로는 '내 답 필요'가 아니다."""
    kept = []
    for line in text.splitlines():
        parts = [p for p in _ASK_SENT_SPLIT_RE.split(line) if not (_COURTESY_RE.search(p) or _NEXT_TASK_RE.search(p))]
        kept.append(" ".join(parts))
    return "\n".join(kept)


def is_asking_reply(text: str) -> bool:
    """마지막 답글이 선택지 제시나 사용자 답변/결정을 요구하는지 판별."""
    tail = _drop_soft_asks((text or "")[-800:])
    if _ASKS.search(tail):
        return True
    m = _USER_TODO_RE.search(tail)
    if m:
        body = m.group(1).strip().strip("*`")
        if body and not body.startswith("없음"):
            return True
    return False


def extract_ask_sentence(text: str, limit: int = 80) -> str:
    """마지막 답 끝부분에서 질문으로 보이는 맨 끝 문장 하나를 최대 limit 자로 뽑는다."""
    tail = (text or "")[-1200:]
    if not tail.strip():
        return ""
    candidates: list[str] = []
    for line in tail.splitlines():
        line = line.strip()
        if not line:
            continue
        for part in _ASK_SENT_SPLIT_RE.split(line):
            cleaned = _ASK_BULLET_RE.sub("", " ".join(part.split())).strip("*` ")
            if cleaned:
                candidates.append(cleaned)
    for cand in reversed(candidates):
        if _COURTESY_RE.search(cand) or _NEXT_TASK_RE.search(cand):
            continue   # 인사말·다음 일 묻기는 물음으로 안 보여 줌(ISSUE-172)
        if _ASKS.search(cand) or _ASK_PUNCT_RE.search(cand):
            return (cand[: max(1, limit - 1)].rstrip() + "…") if len(cand) > limit else cand
    m = _USER_TODO_RE.search(tail)
    if m:
        body = " ".join(m.group(1).split()).strip("*` ")
        if body and not body.startswith("없음"):
            return (body[: max(1, limit - 1)].rstrip() + "…") if len(body) > limit else body
    return ""


def detect_streaming(has_streaming_article: bool, has_stop_button: bool, has_send_button: bool = False) -> bool:
    """claude.ai 답변 중 여부 판별. 보이는 중지 단추가 있으면 진행 중, 보내기 단추가 보이면 완료."""
    if has_stop_button:
        return True
    if has_send_button:
        return False
    return has_streaming_article


def _has_visible_button(doc, auto, client, names: tuple[str, ...]) -> bool:
    """Document 안에서 화면에 보이고 활성화된 ButtonControl 이 있는지 확인한다."""
    btn_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
    for name in names:
        cond = client.CreateAndCondition(
            btn_cond, client.CreatePropertyCondition(auto.PropertyId.NameProperty, name))
        found = doc.FindAll(4, cond)
        for i in range(found.Length if found else 0):
            el = found.GetElement(i)
            try:
                if not el.CurrentIsOffscreen and el.CurrentIsEnabled:
                    return True
            except Exception:
                return True
    return False


def read_messages(hwnd: int) -> dict | None:
    """claude.ai 창의 화면 근처 메시지들(맨 아래 몇 개만 보임). {"messages": [{who, text, when}], "streaming": bool}.
    claude.ai 가 아니면 None. 글은 메모리에만 둔다(저장 단추를 눌렀을 때만 파일로)."""
    auto, client = _uia()
    if "claude.ai" not in (page_url(hwnd) or ""):
        return None
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return None
    found = doc.FindAll(4, client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "article"))
    text_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.TextControl)
    messages, has_streaming_article, stream_sig, blank = [], False, "", 0
    for i in range(found.Length if found else 0):
        article = found.GetElement(i)
        if (article.CurrentName or "") in STREAMING_NAMES:
            try:
                if not article.CurrentIsOffscreen:
                    has_streaming_article = True
            except Exception:
                has_streaming_article = True
            try:   # 쓰는 중인 답의 글 길이·끝 — 오래 그대로면 먹통(ISSUE-055)
                pieces = article.FindAll(4, client.CreatePropertyCondition(
                    auto.PropertyId.ControlTypeProperty, auto.ControlType.TextControl))
                body = " ".join(" ".join((pieces.GetElement(j).CurrentName or "").split())
                                for j in range(pieces.Length if pieces else 0))
                stream_sig = f"{len(body)}:{body[-60:]}"
            except Exception:
                pass
            continue
        pieces = article.FindAll(4, text_cond)
        raw: list[str] = []
        for j in range(pieces.Length if pieces else 0):   # 화면 낭독용으로 같은 글이 두 번 잡히는 것 빼기
            piece = " ".join((pieces.GetElement(j).CurrentName or "").split())
            if piece and piece not in raw:
                raw.append(piece)
        if not raw:   # 메시지 칸('130개 메시지 중 121번째')만 있고 글이 없음 = 가려져 안 그려진 페이지(ISSUE-082)
            blank += 1
            continue
        # 다른(더 긴) 조각 안에 통째로 들어 있는 조각도 뺀다(요약 글 + 본문 조각처럼 겹쳐 잡힐 때)
        parts = [x for x in raw if not any(x != y and x in y for y in raw)]
        text = " ".join(parts).strip()
        half = len(text) // 2   # 그래도 글 전체가 두 번 이어져 있으면 하나만
        if half > 10 and text[:half].strip() == text[half:].strip():
            text = text[:half].strip()
        for prefix in ("입력 내용:", "You said:", "User:"):
            if text.startswith(prefix):
                who, text = "나", text[len(prefix):]
                break
        else:
            for prefix in ("Claude 응답:", "Claude said:", "Claude:"):
                if text.startswith(prefix):
                    who, text = "Claude", text[len(prefix):]
                    break
            else:
                continue
        text = text.strip()
        m = _WHEN.search(text)
        when = m.group(1) if m else ""
        if m:
            text = text[:m.start()].rstrip()
        messages.append({"who": who, "text": text, "when": when})
    has_stop_button = _has_visible_button(doc, auto, client, STOP_NAMES)
    has_send_button = False if has_stop_button else _has_visible_button(doc, auto, client, SEND_NAMES)
    streaming = detect_streaming(has_streaming_article, has_stop_button, has_send_button)
    return {"messages": messages, "streaming": streaming, "stream_sig": stream_sig, "blank": blank}


def unpainted_chat(chat: dict | None) -> bool:
    """메시지 칸은 있는데 글을 하나도 못 읽은 대화 — 다른 창에 가려져 Chrome 이 안 그린 것(ISSUE-082).
    이런 읽기로 앞서 읽은 대화를 덮거나 '모름'으로 닫지 않는다."""
    return bool(chat) and not chat.get("messages") and not chat.get("streaming") and bool(chat.get("blank"))


def reply_status(info: dict | None, paused: bool = False) -> str:
    if info is None:
        return ""
    if info["streaming"]:
        return "답하는 중"
    if paused:
        return "일시 중지"
    msgs = info["messages"]
    if not msgs:
        return "메시지 없음"
    last = msgs[-1]
    if last["who"] == "나":
        return "보낸 뒤 대기"
    return "내 답 필요" if is_asking_reply(last["text"]) else "끝남"


CLOSE_STATE_LABEL = {"interrupted": "중단됨", "asking": "질문으로 끝남", "done": "답 받음", "unknown": "모름"}
CLOSE_STATE_ORDER = ("interrupted", "asking", "done", "unknown")   # 한 계정에 창이 여럿이면 앞쪽 것을 남김
RESTART_IDLE = 30   # 새 판으로 저절로 다시 켜기 전, 사람이 키보드·마우스를 안 쓴 초(ISSUE-084)
AUTO_CLOSE_AFTER = 60   # 일시 중지를 본 뒤 이만큼(초) 지나 자동으로 닫음 — 잘려 끝난 답을 한 번 더 읽고, 사람이 볼 틈(ISSUE-079)
SPENT_RETRY_MIN = 10   # '이어서'를 시도한 소진 기록은 이만큼(분) 지나야 다시 목록에(ISSUE-077)


def live_close_record(record) -> bool:
    """소진으로 닫은 기록이 살아 있는지 — 다시 열었으면 'opened' 가 적혀 있다(ISSUE-065)."""
    return isinstance(record, dict) and record.get("state") in CLOSE_STATE_LABEL and not record.get("opened")


def close_state(chat: dict | None) -> str:
    """닫을 때 대화 상태(ISSUE-039). 답하는 중이었거나 내가 보낸 뒤 답이 없으면 '중단됨'(풀리면 이어서 시킬 것)."""
    if not chat:
        return "unknown"
    if chat.get("streaming"):
        return "interrupted"
    msgs = chat.get("messages") or []
    if not msgs:
        return "unknown"
    last = msgs[-1]
    if last.get("who") == "나":
        return "interrupted"
    return "asking" if is_asking_reply(str(last.get("text") or "")) else "done"


SPENT_NOTE = {"interrupted": "작업 중 멈춤", "asking": "질문으로 끝남", "done": "일은 끝남", "unknown": "상태 모름"}
KIND_ORDER = ("stopped", "ask", "done")   # 현황판 '작업 상태' 세 칸(ISSUE-050): 토큰 끝나 멈춤 · 내 답 필요 · 끝남


STALL_MIN = 10   # 답하는 중·보낸 뒤 대기인데 화면이 이만큼(분) 그대로면 먹통으로 봄(ISSUE-055)


def ago_minutes(when: str | None) -> int | None:
    """메시지 끝 시각 글('방금'·'5분 전'·'11시간 전'·'어제'·'3일 전') → 몇 분 전. 모르면 None."""
    m = re.fullmatch(r"\s*(?:(방금)|(어제)|(\d+)\s*(초|분|시간|일)\s*전)\s*", when or "")
    if not m:
        return None
    if m.group(1):
        return 0
    if m.group(2):
        return 1440
    return int(m.group(3)) * {"초": 0, "분": 1, "시간": 60, "일": 1440}[m.group(4)]


def chat_still_minutes(chat: dict | None, observed_min: int) -> int:
    """화면이 그대로인 분. 매니저가 본 시간(observed)이 5분 넘으면 화면에 적힌 마지막 메시지 시각('11시간 전')도 써서
    켠 지 5분이면 오래 멈춘 창을 알아봄(ISSUE-058). 그 전에는 오래 도는 명령일 수 있어 observed 만."""
    if observed_min < 5:
        return observed_min
    whens = [ago_minutes(m.get("when")) for m in (chat or {}).get("messages") or []]
    whens = [w for w in whens if w is not None]
    return max(observed_min, whens[-1] if whens else 0)


def work_kind(open_: bool, status: str, chat: dict | None, pause_until: datetime | None,
              closed: str | None, now_dt: datetime, returned: bool = False, still_min: int = 0) -> tuple[str, str]:
    """카드 하나를 현황판 칸으로: ('stopped'|'ask'|'done'|'run'|'idle', 짧은 설명).
    pause_until 은 진짜 일시 중지(⚠ 경고 아님)의 풀리는 시각, closed 는 닫을 때 상태(close_state 값, 열려 있으면 None),
    returned 는 일시 중지가 풀렸는데 아직 이어서 시키지 않은 계정, still_min 은 화면이 그대로인 분."""
    interrupted = close_state(chat) == "interrupted" if open_ else closed == "interrupted"
    if not open_ and closed:   # 일시 중지 일괄 닫기로 닫은 계정 = 소진(ISSUE-052): 풀리기 전·후 모두 이 칸
        when = (f"{pause_until:%H:%M} 풀림" if pause_until and pause_until > now_dt else "풀림 — 열고 이어서")
        return "stopped", f"{when} · 닫을 때 {SPENT_NOTE.get(closed, '상태 모름')}"
    if pause_until:
        left = "풀림 시각 지남" if pause_until <= now_dt else f"{pause_until:%H:%M} 풀림"
        return "stopped", f"{left} · " + ("작업 중 멈춤" if interrupted else "멈추기 전 일은 끝남")
    if open_ and returned and interrupted and status != "답하는 중":   # 풀린 뒤에도 내 메시지에 답이 없음 → 아직 멈춘 일
        return "stopped", "풀림 — 내 메시지에 답이 없어요, 이어서 시킬 수 있어요"
    if not open_:
        return "idle", ""
    if status in ("답하는 중", "보낸 뒤 대기") and still_min >= STALL_MIN:   # 토큰 아님 — 명령 실행·세션 재개에서 멈춤 등
        return "stopped", f"{still_min}분째 그대로 — 토큰 아님, 응답이 멈춘 듯('응답 중지' 뒤 다시 보내기)"
    if status == "내 답 필요":
        return "ask", "질문으로 끝남"
    if status == "끝남":
        f_state, f_note = reply_finish_state(last_reply_text(chat))
        if f_state == "finished":
            return "done", f"시킨 일 끝남 — {f_note}"
        return "done", "답이 끝남"
    if status in ("답하는 중", "보낸 뒤 대기"):
        return "run", status
    return "idle", status


def reply_state_code(status: str | None) -> str:
    return {
        "답하는 중": "streaming", "끝남": "completed", "내 답 필요": "awaiting_user",
        "보낸 뒤 대기": "waiting", "일시 중지": "paused", "메시지 없음": "empty",
    }.get(status or "", "unknown")


SMALL_WINDOW_WIDTH = 1000   # 이보다 좁은 창은 페이지 모양이 달라져(사이드바·지침 카드가 숨음) 자동화가 틀리기 쉽다


def maximize(hwnd: int, only_small: bool = False) -> None:
    """창을 최대화. only_small 이면 폭이 SMALL_WINDOW_WIDTH 보다 좁을 때만(바둑판 배열은 그대로 두려고)."""
    if not win32gui.IsWindow(hwnd) or _user32.IsZoomed(hwnd):
        return
    if only_small and not win32gui.IsIconic(hwnd):
        left, _, right, _ = win32gui.GetWindowRect(hwnd)
        if right - left >= SMALL_WINDOW_WIDTH:
            return
    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    time.sleep(0.6)


LAYOUTS = {2: (2, 1), 3: (3, 1), 4: (2, 2), 6: (3, 2), 8: (4, 2), 9: (3, 3), 12: (4, 3), 16: (4, 4)}   # 칸 수 → (가로, 세로)


def work_area_at_cursor() -> tuple[int, int, int, int]:
    """마우스가 있는 모니터의 작업 영역(작업 표시줄 뺀 곳), 실제 화소."""
    monitor = win32api.MonitorFromPoint(win32api.GetCursorPos(), win32con.MONITOR_DEFAULTTONEAREST)
    return win32api.GetMonitorInfo(monitor)["Work"]


def place_window(hwnd: int, x: int, y: int, w: int, h: int) -> None:
    """창을 (x, y, w, h) 칸에 딱 맞게. 최대화·최소화를 풀고(앞으로 가져오지 않음), 보이지 않는 테두리만큼 보정."""
    if win32gui.IsIconic(hwnd) or _user32.IsZoomed(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE if win32gui.IsIconic(hwnd) else win32con.SW_RESTORE)
        if _user32.IsZoomed(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.15)
    rect = win32gui.GetWindowRect(hwnd)
    frame = ctypes.wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(frame), ctypes.sizeof(frame))  # 보이는 테두리
    dl, dt = frame.left - rect[0], frame.top - rect[1]
    dr, db = rect[2] - frame.right, rect[3] - frame.bottom
    win32gui.SetWindowPos(hwnd, 0, x - dl, y - dt, w + dl + dr, h + dt + db,
                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)


def tile_windows(hwnds: list[int], slots: int | None = None) -> int:
    """창들을 마우스가 있는 모니터에 바둑판으로. slots 칸(없으면 창 수에 맞는 가장 작은 배치). 칸보다 많으면 같은 칸에 겹친다."""
    if not hwnds:
        return 0
    if not slots:
        slots = next((n for n in sorted(LAYOUTS) if n >= len(hwnds)), max(LAYOUTS))
    cols, rows = LAYOUTS[slots] if slots in LAYOUTS else (slots, 1)
    left, top, right, bottom = work_area_at_cursor()
    w, h = (right - left) // cols, (bottom - top) // rows
    for i, hwnd in enumerate(hwnds):
        slot = i % (cols * rows)
        r, c = divmod(slot, cols)
        try:
            place_window(hwnd, left + c * w, top + r * h, w, h)
        except Exception:
            pass
    return cols * rows


# 다른 프로그램 창에 가려진 창도 계속 그리게 하는 실행 옵션(브라우저가 처음 켜질 때만 먹는다 — 프로필들이 한 프로세스를 함께 씀)
# --force-renderer-accessibility: 새로 켜는 브라우저 본체부터 접근성 트리를 바로 만든다(ISSUE-179)
RENDER_FLAGS = [
    "--disable-features=CalculateNativeWinOcclusion",
    "--disable-backgrounding-occluded-windows",
    "--force-renderer-accessibility",
]


def _has_render_flags(line: str) -> bool:
    """RENDER_FLAGS 로 켜졌는지(기존 CalculateNativeWinOcclusion 만 있는 본체도 경고하지 않고, 새 --force-renderer-accessibility 도 인정 — ISSUE-179)."""
    return "CalculateNativeWinOcclusion" in line or "--force-renderer-accessibility" in line


def browser_main_info() -> dict[str, dict]:
    """켜진 Chrome·Edge 본 프로세스: {'Chrome': {'flags': bool, 'since': 'MM-DD HH:MM', 'how': '작업 표시줄'|'창 없이 뒤에서'|''}}.
    창을 다 닫아도 본 프로세스가 남아 있으면(백그라운드 앱·시작 부스트) 매니저가 붙이는 설정이 안 먹으므로 알려 주려고(ISSUE-064)."""
    out: dict[str, dict] = {}
    try:
        import win32com.client
        wmi = win32com.client.GetObject("winmgmts:")
        for browser in BROWSERS:
            rows = wmi.ExecQuery(f"SELECT CommandLine, CreationDate FROM Win32_Process WHERE Name = '{browser['exe']}'")
            for row in rows:
                line = row.CommandLine or ""
                if "--type=" in line:
                    continue
                c = str(row.CreationDate or "")
                since = f"{c[4:6]}-{c[6:8]} {c[8:10]}:{c[10:12]}" if len(c) >= 12 else ""
                how = ("작업 표시줄" if "source-shortcut-location=taskbar" in line else
                       "창 없이 뒤에서" if "no-startup-window" in line else "")
                out[browser["label"]] = {"flags": _has_render_flags(line), "since": since, "how": how, "a11y": "--force-renderer-accessibility" in line}
                break
    except Exception:
        pass
    return out


def render_note(info: dict[str, dict]) -> str:
    """'가려진 창도 그리기'가 안 먹은 브라우저 안내. 창을 다 닫아도 본체가 뒤에서 남는 경우를 짚는다(12-04: 창을 다 닫고
    다시 켰는데도 안내가 그대로 — Chrome 본체가 12-01 17:35 작업 표시줄로 켠 그대로, Edge 는 '창 없이 뒤에서')."""
    rows = [(name, i) for name, i in info.items() if not i.get("flags")]
    if not rows:
        return ""
    names = "·".join(name for name, _ in rows)
    since = ", ".join(f"{name} {i['since']}부터" + (f"({i['how']})" if i.get("how") else "") for name, i in rows if i.get("since"))
    return (f"ⓘ {names} 가 '가려진 창도 그리기' 없이 켜져 있어 다른 창에 가려진 창은 미리보기·글 읽기가 멈춥니다"
            f"(토큰 소진·답 끝남을 못 봄). 본체가 {since} 계속 떠 있어 창을 다 닫아도 안 바뀝니다 — "
            "Chrome 은 메뉴 ⋮ → 종료(Ctrl+Shift+Q), Edge 는 메뉴 … → 닫기 로 완전히 끈 뒤 이 매니저에서 여세요(작업 표시줄로 먼저 켜면 또 안 먹음). "
            "다시 안 그러려면 Chrome 설정 → 시스템 → '…닫혀도 백그라운드 앱 계속 실행' 끄기, Edge 설정 → 시스템 → '시작 부스트' 끄기. "
            "탭을 되살리려면 먼저 설정 → 시작 시 → '중단한 위치에서 계속하기'.")


def browser_render_status() -> dict[str, bool]:
    """지금 켜진 Chrome·Edge 본 프로세스가 RENDER_FLAGS 로 켜졌는지. {'Chrome': True/False} (안 켜진 브라우저는 빠짐)."""
    out: dict[str, bool] = {}
    try:
        import win32com.client
        wmi = win32com.client.GetObject("winmgmts:")
        for browser in BROWSERS:
            rows = wmi.ExecQuery(f"SELECT CommandLine FROM Win32_Process WHERE Name = '{browser['exe']}'")
            for row in rows:
                line = row.CommandLine or ""
                if "--type=" in line:   # 렌더러 등 딸린 프로세스는 빼고 본 프로세스만
                    continue
                out[browser["label"]] = _has_render_flags(line)
                break
    except Exception:
        pass
    return out


def restore_behind(hwnd: int) -> None:
    """최소화된 창을 앞으로 가져오지 않고 펼쳐 맨 뒤에 둔다(최소화된 창은 Chrome 이 그리지 않아 미리보기가 멈춤)."""
    if not win32gui.IsWindow(hwnd) or not win32gui.IsIconic(hwnd):
        return
    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)   # 최소화 전 모양(최대화였으면 최대화)으로
    win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)


def _in_navigation(control) -> bool:
    """링크·단추가 왼쪽 사이드바(navigation 영역) 안에 있는지."""
    node = control
    for _ in range(30):
        get_parent = getattr(node, "GetParentControl", None)
        if not callable(get_parent):
            return False
        node = get_parent()
        if not node or getattr(node, "ControlTypeName", None) == "DocumentControl":
            return False
        if (getattr(node, "AriaRole", None) or "") in ("navigation", "complementary"):
            return True
    return False


def pick_project_chat(hwnd: int, which: str = "bottom", wait: float = 10.0):
    """프로젝트 페이지 가운데 대화 목록에서 맨 아래(또는 맨 위) 대화. (주소, 제목) 또는 None. 사이드바 대화는 뺀다."""
    auto, client = _uia()
    end = time.time() + wait
    while time.time() < end:
        doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
        found = doc.FindAll(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl)) if doc else None
        chats = []
        for i in range(found.Length if found else 0):
            control = auto.Control.CreateControlFromElement(found.GetElement(i))
            try:
                value = control.GetValuePattern().Value or ""
            except Exception:
                continue
            if "/chat/" not in value or control.BoundingRectangle.height() <= 0 or _in_navigation(control):
                continue
            chats.append((control.BoundingRectangle.top, value, control.Name or ""))
        if chats:
            top, value, title = (max if which == "bottom" else min)(chats, key=lambda x: x[0])
            return (value if "://" in value else "https://" + value.lstrip("/")), title
        dismiss_popups(hwnd)
        time.sleep(0.5)
    return None


def collect_project_chat_links(hwnd: int, include_navigation: bool = False) -> list[tuple[str, str]]:
    """프로젝트 페이지에서 화면에 보이는 대화의 (제목, URL) 목록을 읽는다.
    include_navigation=True 면 왼쪽 '최근 항목' 목록의 대화도 읽는다(어느 claude.ai 페이지에서나)."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return []
    found = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl))
    out, seen = [], set()
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            value = control.GetValuePattern().Value or ""
        except Exception:
            continue
        if ("/chat/" not in value or control.BoundingRectangle.height() <= 0
                or (not include_navigation and _in_navigation(control))):
            continue
        url = value if "://" in value else "https://" + value.lstrip("/")
        title = " ".join((control.Name or "").split())
        if title and url not in seen:
            seen.add(url)
            out.append((title, url))
    return out


UNREAD_MARK = re.compile(r"\s*읽지 않은 응답\s*$")
RUNNING_MARK = re.compile(r"\s*실행 중\s*$")   # 사이드바 제목 끝 상태 글자(답하는 중), 12-03 실화면


def recent_chat_list(links: list[tuple[str, str]], limit: int = 5) -> list[dict]:
    """(제목, 주소) 목록 → [{title, url, unread}] (주소는 정규 대화 주소, 같은 대화는 한 번). 사이드바 제목 끝
    '읽지 않은 응답'·'실행 중' 은 떼고 unread·running 으로(ISSUE-049)."""
    out, seen = [], set()
    for title, url in links:
        chat = extract_chat_url(url)
        if not chat or chat in seen:
            continue
        seen.add(chat)
        unread = bool(UNREAD_MARK.search(title))
        title = UNREAD_MARK.sub("", title)
        running = bool(RUNNING_MARK.search(title))
        out.append({"title": RUNNING_MARK.sub("", title).strip()[:100], "url": chat, "unread": unread, "running": running})
        if len(out) >= limit:
            break
    return out


def project_sidebar_chats(hwnd: int) -> list[tuple[str, str]]:
    """대화 화면에서 '지금 프로젝트'의 사이드바 대화들 (제목, 주소). 지금 프로젝트는 머리글(페이지 도구)의 프로젝트 링크,
    사이드바에서 그 프로젝트 항목(ListItem) 안에 펼쳐진 대화 링크만 — 다른 프로젝트·프로젝트 밖 대화는 뺀다.
    그 프로젝트가 사이드바에서 접혀 있으면 [] (펼치지 않음). 12-03 실화면: ListItem(프로젝트) > List > ListItem(대화)."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return []
    link_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl)
    found = doc.FindAll(4, link_cond)
    links = []
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            links.append((control, control.GetValuePattern().Value or ""))
        except Exception:
            continue
    pid = next((m.group(1) for c, v in links if (m := re.search(r"/project/([0-9a-f-]{36})", v)) and not _in_navigation(c)), "")
    if not pid:
        return []
    for control, value in links:
        if f"/project/{pid}" not in value or not _in_navigation(control):
            continue
        node = control
        for _ in range(6):
            node = node.GetParentControl()
            if not node or node.ControlTypeName == "ListItemControl":
                break
        if not node or node.ControlTypeName != "ListItemControl":
            continue
        inner = node.Element.FindAll(4, link_cond)
        out = []
        for j in range(inner.Length if inner else 0):
            c = auto.Control.CreateControlFromElement(inner.GetElement(j))
            try:
                v = c.GetValuePattern().Value or ""
            except Exception:
                continue
            if "/chat/" in v and c.BoundingRectangle.height() > 0:
                out.append((" ".join((c.Name or "").split()), v if "://" in v else "https://" + v.lstrip("/")))
        return out
    return []


def current_project(hwnd: int) -> str:
    """대화 화면 머리글(페이지 도구, 예: '소설쓰기 / 합평 녹취 정리')의 프로젝트 링크 이름 = 이 대화가 든 프로젝트.
    프로젝트 밖 대화면 ''. 읽기만(UIA). 사이드바(navigation) 링크는 뺀다 — project_sidebar_chats 와 같은 기준."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return ""
    found = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl))
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            value = control.GetValuePattern().Value or ""
        except Exception:
            continue
        if re.search(r"/project/[0-9a-f-]{36}", value) and not _in_navigation(control):
            return " ".join((control.Name or "").split())[:60]
    return ""


def recent_chats(hwnd: int) -> list[dict]:
    """창이 있는 프로젝트의 대화 목록 위쪽(최근). 프로젝트 페이지면 가운데 대화 목록, 대화 화면이면 사이드바에서
    그 프로젝트 아래 펼쳐진 대화들. 못 찾으면 [](부르는 쪽은 전에 읽은 목록을 그대로 둔다).
    읽기만(UIA, 0.2초 안팎) — 탭을 바꾸거나 누르지 않는다(ISSUE-049)."""
    return recent_chat_list(collect_project_chat_links(hwnd) or project_sidebar_chats(hwnd))


def collect_project_links(hwnd: int) -> list[tuple[str, str]]:
    """열려 있는 claude.ai 창에서 보이는 프로젝트 링크들의 (프로젝트 이름, uuid) 목록을 모은다."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return []
    found = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl))
    out, seen = [], set()
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            value = control.GetValuePattern().Value or ""
        except Exception:
            continue
        pid = extract_project_id(value)
        title = " ".join((control.Name or "").split())
        if pid and title and pid not in seen:
            seen.add(pid)
            out.append((title, pid))
    return out


_TASK_BRANCH_RE = re.compile(r"task/(T\d{1,4}(?:-[A-Za-z0-9_]+)*)", re.I)
_TASK_ID_RE = re.compile(r"\b(T\d{1,4})\b", re.I)
_REVIEW_ID_RE = re.compile(r"\b(MR)\s*!?\s*(\d+)\b|\b(PR)\s*#\s*(\d+)\b", re.I)
_WORK_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:PR\s*#?\s*(\d{1,5})|MR\s*!?\s*(\d{1,5})|(T\d{1,4})|ISSUE[-\s]*(\d{1,4}))(?!\d|[A-Za-z_])"
    r"|(?<![A-Za-z0-9_&#])#(\d{1,5})(?!\d|[A-Za-z_])",
    re.I,
)
AUTO_TITLE_COOLDOWN = 600   # 같은 대화 자동 제목 다시 붙이기는 10분에 한 번까지(ISSUE-140)


def _work_ref_key(ref: str) -> tuple[str, str]:
    if ref.startswith("#"):
        return ("PR", str(int(ref[1:])))
    if ref.upper().startswith("MR"):
        m = re.search(r"(\d+)", ref)
        return ("MR", str(int(m.group(1))) if m else ref.upper())
    if ref.upper().startswith("ISSUE-"):
        return ("ISSUE", str(int(ref.split("-", 1)[1])))
    m = re.match(r"^T(\d+)", ref, re.I)
    if m:
        return ("T", str(int(m.group(1))))
    return ("OTHER", ref.upper())


def latest_work_refs(text: str) -> list[str]:
    """마지막 답 끝부분에서 PR #293·#294·MR !80·T129·ISSUE-017 꼴 작업 번호를 최대 3개(중복 없이) 뽑는다."""
    tail = (text or "")[-1200:]
    if not tail:
        return []
    found: list[str] = []
    for m in _WORK_REF_RE.finditer(tail):
        if m.group(1):
            found.append(f"#{m.group(1)}")
        elif m.group(2):
            found.append(f"MR !{m.group(2)}")
        elif m.group(3):
            found.append(m.group(3).upper())
        elif m.group(4):
            found.append(f"ISSUE-{m.group(4)}")
        elif m.group(5):
            found.append(f"#{m.group(5)}")
    seen: set[tuple[str, str]] = set()
    picked: list[str] = []
    for ref in reversed(found):
        key = _work_ref_key(ref)
        if key in seen:
            continue
        seen.add(key)
        picked.append(ref)
        if len(picked) >= 3:
            break
    picked.reverse()
    return picked


def format_work_refs(refs: list[str], text: str = "") -> str:
    """뽑은 작업 번호 목록을 작업 칸·제목용 짧은 글('#293 검토 · #294 · ISSUE-017')로 만든다."""
    tail = (text or "")[-1200:]
    parts: list[str] = []
    for ref in refs:
        if ref.startswith("#"):
            num = re.escape(ref[1:])
            if re.search(rf"(?:PR\s*#?\s*{num}|#{num})\s*검토\b", tail, re.I):
                parts.append(f"{ref} 검토")
                continue
        elif ref.upper().startswith("MR"):
            m = re.search(r"(\d+)", ref)
            if m and re.search(rf"MR\s*!?\s*{re.escape(m.group(1))}\s*검토\b", tail, re.I):
                parts.append(f"{ref} 검토")
                continue
        parts.append(ref)
    return " · ".join(parts)


_TITLE_DONE_SUFFIX = " ✅"


def _title_has_done(title: str) -> bool:
    return (title or "").rstrip().endswith("✅")


def _strip_title_done(title: str) -> str:
    return re.sub(r"(?:\s*✅)+\s*$", "", title or "").strip()


def _apply_title_done(title: str, finished: bool) -> str:
    base = _strip_title_done(title)
    if not base:
        return ""
    return f"{base}{_TITLE_DONE_SUFFIX}" if finished else base


def last_reply_text(chat: dict | None) -> str:
    """읽은 대화에서 마지막 Claude 답(테스트 등 who 가 비어 있으면 마지막 글)의 텍스트."""
    msgs = (chat or {}).get("messages") or []
    for m in reversed(msgs):
        if isinstance(m, dict) and m.get("who") == "Claude" and str(m.get("text") or "").strip():
            return str(m.get("text") or "")
    for m in reversed(msgs):
        if isinstance(m, dict) and not m.get("who") and str(m.get("text") or "").strip():
            return str(m.get("text") or "")
    return ""


def work_display_title(chat_title: str, reply_text: str, done_keys: set | None = None) -> tuple[str, str]:
    """대화 제목 번호와 최근 답 번호가 다르면 최근 번호 중심으로 바꾼 글과 '처음 일' 원래 제목을 돌려준다.
    done_keys(작업표에서 끝난 번호 `_work_ref_key`)는 다른 번호가 함께 있으면 뺀다 — 끝난 T20 이 'T20 · T88' 로 되살아남(ISSUE-172)."""
    refs = latest_work_refs(reply_text)
    if refs and done_keys:
        refs = [r for r in refs if _work_ref_key(r) not in done_keys] or refs
    if not refs:
        return chat_title, ""
    title_keys = {_work_ref_key(r) for r in latest_work_refs(chat_title)}
    reply_keys = [_work_ref_key(r) for r in refs]
    if title_keys and all(k in title_keys for k in reply_keys):
        return chat_title, ""
    display = format_work_refs(refs, reply_text)
    return display, (chat_title if chat_title and display != chat_title else "")


def extract_task_title(messages: list[dict], prefix: str = "") -> str | None:
    """대화에서 작업·검토 번호를 찾아 제목 앞에 붙일 꼴로 돌려준다."""
    if not messages:
        return None
    task = review = None
    for msg in reversed(messages):
        text = str(msg.get("text") or "")
        if task is None and (m := _TASK_BRANCH_RE.search(text)):
            raw = m.group(1)
            head, sep, tail = raw.partition("-")
            task = head.upper() + (sep + tail if tail else "")
        elif task is None and (m := _TASK_ID_RE.search(text)):
            task = m.group(1).upper()
        if review is None and (m := _REVIEW_ID_RE.search(text)):
            review = f"{(m.group(1) or m.group(3)).upper()}{m.group(2) or m.group(4)}"
        if task and review:
            break
    if not task and not review:
        return None
    found = (f"{review} 검토" + (f" · {task}" if task else "")) if review else (task or "")
    return f"{prefix.strip()} {found}".strip() if prefix.strip() else found


def _chat_input_rect(doc, auto, client):
    """웹 페이지 안 활성 채팅 입력칸(검색창 제외, 맨 아래)의 BoundingRectangle. 없으면 None."""
    found = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.EditControl))
    candidates = []
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            if not control.IsEnabled or _aria(control, "readonly") == "true":
                continue
            rect = control.BoundingRectangle
            if rect.width() < 20 or rect.height() < 8:
                continue
        except Exception:
            continue
        label = f"{getattr(control, 'Name', '') or ''} {getattr(control, 'HelpText', '') or ''}".strip()
        if getattr(control, "AriaRole", None) == "searchbox" or re.search(r"검색|search", label, re.I):
            continue
        multiline = _aria(control, "multiline") == "true"
        candidates.append(((multiline, rect.bottom, rect.width()), rect))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def _near_last_y_range(doc, auto, client) -> tuple[int | None, int | None]:
    """마지막 메시지 그룹 위·입력칸 위쪽 범위 (min_top, max_bottom) 을 구한다(ISSUE-167).
    마지막 그룹 안의 사용량 안내와 이어서 단추는 포함하되, 앞 메시지 것은 거른다.
    입력칸 안/아래의 단추('메시지 보내기' 등)는 누르지 않는다."""
    articles = doc.FindAll(4, client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "article"))
    visible_rects, any_rects = [], []
    for i in range(articles.Length if articles else 0):
        control = auto.Control.CreateControlFromElement(articles.GetElement(i))
        try:
            rect = control.BoundingRectangle
            if rect.height() <= 0:
                continue
            any_rects.append(rect)
            if not getattr(control, "IsOffscreen", False):
                visible_rects.append(rect)
        except Exception:
            continue
    pool = visible_rects or any_rects
    last_rect = max(pool, key=lambda r: r.bottom) if pool else None
    min_top = last_rect.top if last_rect else None
    input_rect = _chat_input_rect(doc, auto, client)
    max_bottom = input_rect.top + 4 if input_rect else None
    return min_top, max_bottom


TITLE_DEFAULT_NAMES = {"", "새 대화", "new chat", "untitled"}   # Claude 가 처음 붙이기 전 이름 — 이것에서 바뀐 건 손으로 바꾼 것 아님(ISSUE-158)


def continue_button_match(name: str, names: list[str] | tuple[str, ...]) -> bool:
    """기본 이름과 같거나 '<이름>: 설명'인 이어서 단추만 맞춘다(ISSUE-167)."""
    value = str(name or "")
    if value.startswith("재시도:") and "다시 시도" in names:   # 권한 단추 등 다른 목록으로 부를 때 섞이지 않게
        return True
    return any(base != "재시도" and (value == base or value.startswith(base + ":")) for base in names if base)


def reset_time_in_label(name: str, now: datetime | None = None) -> datetime | None:
    """이름에 든 오전/오후 초기화 시각을 현재 날짜 주변에서 찾는다(못 읽으면 None)."""
    match = re.search(r"(오전|오후)\s*(\d{1,2}):(\d{2})에\s*초기화됩니다", str(name or ""))
    if not match:
        return None
    half, hour, minute = match.group(1), int(match.group(2)), int(match.group(3))
    if not 1 <= hour <= 12 or not 0 <= minute <= 59:
        return None
    hour = hour % 12 + (12 if half == "오후" else 0)
    now = now or datetime.now().astimezone()
    candidates = [now.replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=offset)
                  for offset in (-1, 0, 1)]
    return min(candidates, key=lambda candidate: abs((candidate - now).total_seconds()))


def near_last_button_names(hwnd: int, limit: int = 8) -> list[str]:
    """마지막 답 근처에서 보이는 단추 이름을 아래부터 최대 limit개 모은다(ISSUE-156)."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return []
    min_top, max_bottom = _near_last_y_range(doc, auto, client)
    button_type = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
    found = doc.FindAll(4, button_type)
    matches = []
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            rect = control.BoundingRectangle
            if (not control.IsEnabled or control.IsOffscreen or rect.width() <= 0 or rect.height() <= 0
                    or (min_top is not None and rect.top < min_top)
                    or (max_bottom is not None and rect.bottom > max_bottom)
                    or _in_navigation(control)):
                continue
            name = str(getattr(control, "Name", "") or "").strip()
            if name:
                matches.append((rect.bottom, name))
        except Exception:
            continue
    return list(dict.fromkeys(name for _bottom, name in sorted(matches, reverse=True)))[:max(0, limit)]


def _last_article(doc, auto, client):
    """화면에 보이는(없으면 아무) 마지막 메시지 그룹(role=article) 요소. 없으면 None(ISSUE-167)."""
    articles = doc.FindAll(4, client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "article"))
    best, best_visible = None, None
    for i in range(articles.Length if articles else 0):
        element = articles.GetElement(i)
        control = auto.Control.CreateControlFromElement(element)
        try:
            rect = control.BoundingRectangle
            if rect.height() <= 0:
                continue
            if best is None or rect.bottom > best[0]:
                best = (rect.bottom, element)
            if not getattr(control, "IsOffscreen", False) and (best_visible is None or rect.bottom > best_visible[0]):
                best_visible = (rect.bottom, element)
        except Exception:
            continue
    pick = best_visible or best
    return pick[1] if pick else None


def auto_click_once(hwnd: int, names: list[str], skip_if_streaming: bool = True, near_last: bool | None = None) -> str | None:
    """이름이 names 중 하나와 같은(이어서 목록이면 '<이름>: 설명'·'재시도: …' 도) 단추를 아래 것부터 누른다. 누른 이름 또는 None.
    near_last=True(기본, skip_if_streaming 과 같음)면 마지막 메시지 그룹 위~입력칸 위 범위에서만(ISSUE-125·167).
    정확한 이름은 UIA 이름 조건으로 찾고(빠름 — 20초마다 창마다 불림, ISSUE-152), 콜론 변형은 마지막 메시지 안 단추만 훑는다.
    권한 요청은 답을 쓰는 도중에 뜨므로 skip_if_streaming=False 로 부른다(ISSUE-092)."""
    if near_last is None:
        near_last = skip_if_streaming
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return None
    min_top, max_bottom = _near_last_y_range(doc, auto, client) if near_last else (None, None)
    button_type = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
    matches = []

    def consider(control, name):
        try:
            reset_at = reset_time_in_label(name)
            if reset_at and datetime.now().astimezone() < reset_at:
                return
            rect = control.BoundingRectangle
            if not control.IsEnabled or rect.width() <= 0 or rect.height() <= 0 or control.IsOffscreen:
                return
            if near_last and (_in_navigation(control) or
                              (min_top is not None and rect.top < min_top) or
                              (max_bottom is not None and rect.bottom > max_bottom)):
                return
        except Exception:
            return
        matches.append((rect.bottom, control, name))

    for name in names:
        found = doc.FindAll(4, client.CreateAndCondition(
            button_type, client.CreatePropertyCondition(auto.PropertyId.NameProperty, name)))
        for i in range(found.Length if found else 0):
            consider(auto.Control.CreateControlFromElement(found.GetElement(i)), name)
    if not matches and "다시 시도" in names:   # 이어서 목록일 때만 콜론 변형(ISSUE-167)
        scope = _last_article(doc, auto, client) if near_last else doc
        found = scope.FindAll(4, button_type) if scope else None
        for i in range(found.Length if found else 0):
            control = auto.Control.CreateControlFromElement(found.GetElement(i))
            try:
                name = str(getattr(control, "Name", "") or "")
            except Exception:
                continue
            if name not in names and continue_button_match(name, names):
                consider(control, name)
    for _bottom, control, name in sorted(matches, key=lambda item: item[0], reverse=True):
        try:
            control.GetInvokePattern().Invoke()
            return name
        except Exception:
            continue
    return None


# ───── 커넥터 권한 요청 자동 허용(ISSUE-092, 범위는 작업반장 ISSUE-017 교사 결정) ─────
# 'Claude가 gitlab에서 List merge requests을(를) 사용하려고 합니다 — 거부 / 항상 허용 / 한 번 허용' 에서 작업자가 멈춤.
ALLOW_ALWAYS_NAMES = ("항상 허용", "Always allow")
ALLOW_ONCE_NAMES = ("한 번 허용", "Allow once")
# 권한 요청을 얼마나 누를지 — 위에서 아래로 넓은 것부터(ISSUE-093). 설정 'allow_level', 옛 판은 'auto_allow'(참/거짓)
ALLOW_LEVELS = (("all", "권한 요청: 모두 허용"), ("scope", "권한 요청: 범위대로"), ("notify", "권한 요청: 알림만"))


def allow_level_of(cfg: dict) -> str:
    """설정의 권한 요청 단계. 없으면 옛 체크 칸 값으로 — 켜져 있었으면 '범위대로', 아니면 '알림만'."""
    level = cfg.get("allow_level")
    if level in dict(ALLOW_LEVELS):
        return level
    return "scope" if cfg.get("auto_allow") else "notify"


AUTOMATION_MODES = (
    ("full", "모드: 풀"),
    ("standard", "모드: 표준"),
    ("custom", "모드: 사용자 지정"),
)
MODE_PRESETS = {
    "full": {
        "pause_scan": True,
        "reply_scan": True,
        "reply_toast": True,
        "peek_bg_claude": True,
        "claude_tab_front": True,
        "auto_close_paused": True,
        "auto_restart": True,
        "maximize": True,
        "auto_click": True,
        "allow_level": "all",
        "auto_unminimize": True,
        "keep_rendering": True,
        "startup_open_claude": True,
    },
    "standard": {
        "pause_scan": True,
        "reply_scan": True,
        "reply_toast": True,
        "peek_bg_claude": False,
        "claude_tab_front": True,
        "auto_close_paused": False,
        "auto_restart": True,
        "maximize": True,
        "auto_click": False,
        "allow_level": "notify",
        "auto_unminimize": False,
        "keep_rendering": True,
        "startup_open_claude": False,
    },
}


SETTING_KEYS = tuple(MODE_PRESETS["full"]) + ("automation_mode", "idle_sec", "timer_min", "filter", "work_alert_hours", "auto_title_mode", "continue_by_typing", "one_by_one_concurrency", "shell_pair_send",
                                                "taskbar_group", "taskbar_edge_mode", "auto_resume")


def setting_changes(before: dict, after: dict) -> list[str]:
    """설정 칸 값이 바뀐 것만 '키: 앞 → 뒤' 줄로(ISSUE-100 — 설정이 되돌아가면 누가 바꿨는지 automation.log 로 보려고)."""
    return [f"{k}: {before[k]} → {after.get(k, '<없음>')}" for k in SETTING_KEYS
            if before.get(k) is not None and before[k] != after.get(k)]   # 처음 채우는 값(없음 → 기본)은 바뀜이 아님


def preset_values(mode: str) -> dict:
    """자동화 모드('full'·'standard')의 프리셋 값 사본. 없으면 빈 dict."""
    preset = MODE_PRESETS.get(mode)
    return dict(preset) if preset else {}


def mode_of(values: dict) -> str:
    """자동화 칸 값들이 프리셋과 모두 같으면 그 모드 이름, 아니면 'custom'."""
    for name, preset in MODE_PRESETS.items():
        if all(key in values and values[key] == val and isinstance(values[key], bool) == isinstance(val, bool)
               for key, val in preset.items()):
            return name
    return "custom"


def level_choice(level: str, choice: str) -> str:
    """단계에 맞춘 누를 것: '모두 허용'이면 무엇이든 '항상 허용'(앞으로도 묻지 않게 — 교사 결정 12-11), '알림만'이면 누르지 않음."""
    if level == "notify":
        return "ask"
    if level == "all":
        return "always"
    return choice
ALLOW_LABEL = {"always": "항상 허용", "once": "한 번 허용", "ask": "직접 확인"}
# 도구 이름은 영어. 실제 화면 글은 'Claude가 \ngitlab\n에서 \nList merge requests, 설명\n을(를) 사용하려고' —
# 커넥터와 '에서' 사이가 띄고, 도구 이름 뒤에 설명 풍선 이름표(', 설명')가 붙는다(12-11 164 에서 읽음)
_PERM_KO = re.compile(r"(\S{1,40}?)\s*에서\s+([^가-힣]{1,80}?)(?:\s*,\s*(?:설명|description))?\s*"
                      r"(?:을\(를\)|를\(을\)|을|를)\s*사용하려고", re.I)
# 12-20 부터 새 꼴: 'Claude가 ‘ gitlab ’의  List commits, 설명  도구를 사용하려고 합니다' — 커넥터가 둥근 따옴표 안,
# '에서' 대신 '의', '을(를)' 대신 '도구를'. 옛 꼴만 알아 '문구 못 읽음'으로 60번 못 누름(ISSUE-171)
_PERM_KO2 = re.compile(r"Claude가\s*[‘'\"“]\s*(.{1,40}?)\s*[’'\"”]\s*의\s+([^가-힣]{1,80}?)(?:\s*,\s*(?:설명|description))?\s*"
                       r"도구(?:를|을)\s*사용하려고", re.I)
_PERM_EN = re.compile(r"wants to use\s+(.{1,80}?)\s+from\s+(\S{1,40}?)[.?!\s]", re.I)
READ_TOOL_WORDS = ("list", "get", "search", "read", "fetch", "find", "view", "query", "show", "describe", "retrieve",
                   "lookup", "browse", "check", "count", "inspect", "preview", "whoami")
RISKY_TOOL_WORDS = ("delete", "remove", "destroy", "drop", "purge", "trash", "revoke", "send", "email", "mail",
                    "publish", "deploy", "release", "pay", "purchase", "transfer", "share", "invite", "permission",
                    "permissions", "secret", "secrets", "token", "tokens", "key", "keys")
RISKY_TOOL_KO = ("삭제", "지우", "보내", "발송", "공유", "결제", "배포", "권한")
WRITE_OK_CONNECTORS = ("gitlab", "github")   # 저장소 쓰기(가지·커밋·MR)는 한 번 허용 — 다른 서비스 쓰기는 직접 확인


REPO_ADD = "repo-add"   # 'Claude가 이 세션에 리포지토리를 추가하려고 합니다 — Owner · Repo · Access — 거부 / 한 번 허용'(항상 허용 없음)
_REPO_ADD = re.compile(r"(?:리포지토리를 추가하려고|wants to add a repository).{0,80}?Owner\s+(\S+)\s+Repo\s+(\S+)"
                       r"(?:\s+Access\s+(\S+))?", re.I)
REPO_OWNERS_OK = ("leechangsu2131", "changsu423", "changsu4231")   # 선생님 저장소 주인 — 이 주인 것만 한 번 허용(ISSUE-106)


def permission_prompt(text: str | None) -> tuple[str, str] | None:
    """페이지 글에서 커넥터 권한 요청 (커넥터, 도구 이름). 없으면 None.
    저장소 추가 요청은 (REPO_ADD, '주인/저장소 접근') — 12-14 176 이 이것에서 멈춤(ISSUE-106)."""
    flat = " ".join((text or "").split())
    m = _REPO_ADD.search(flat)
    if m:
        return REPO_ADD, f"{m.group(1)}/{m.group(2)} {(m.group(3) or '').lower()}".strip()
    m = _PERM_KO2.search(flat) or _PERM_KO.search(flat)
    if m:
        return m.group(1).removeprefix("Claude가").strip(), m.group(2).strip()
    m = _PERM_EN.search(flat + " ")
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return None


def permission_choice(connector: str, tool: str) -> str:
    """'always'(읽기 도구) · 'once'(GitLab·GitHub 쓰기) · 'ask'(지우기·보내기·다른 서비스 쓰기·모르는 도구)."""
    if connector == REPO_ADD:   # 선생님 저장소를 읽기·쓰기(push)로 붙이는 것만 한 번 허용, 다른 주인·관리자 권한은 직접 확인
        owner, _, access = (tool or "").partition(" ")
        return "once" if owner.split("/")[0] in REPO_OWNERS_OK and access in ("", "pull", "read", "push", "write") else "ask"
    words = re.findall(r"[a-z]+", (tool or "").lower().replace("_", " "))
    if not words or any(w in RISKY_TOOL_WORDS for w in words) or any(k in (tool or "") for k in RISKY_TOOL_KO):
        return "ask"
    if words[0] in READ_TOOL_WORDS:
        return "always"
    if (connector or "").lower() in WRITE_OK_CONNECTORS:
        return "once"
    return "ask"


STALE_PAGE_TEXTS = ("이 페이지는 최신 버전이 아닙니다", "This page is out of date")   # claude.ai 새 판 안내(ISSUE-059)
RELOAD_NAMES = ("새로고침", "Refresh", "Reload")
RELOAD_COOLDOWN = 120


def is_stale_page(text: str | None) -> bool:
    flat = " ".join((text or "").split())
    return any(p in flat for p in STALE_PAGE_TEXTS)


def click_reload_banner(hwnd: int) -> bool:
    """claude.ai '이 페이지는 최신 버전이 아닙니다 … [새로고침]' 안내의 단추를 누른다(Invoke). 안내 문구가 페이지에 있을 때만
    부른다 — 다른 '새로고침' 단추와 섞이지 않게 웹 페이지(Document) 안에서 정확히 같은 이름만."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return False
    button_type = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
    for name in RELOAD_NAMES:
        element = doc.FindFirst(4, client.CreateAndCondition(
            button_type, client.CreatePropertyCondition(auto.PropertyId.NameProperty, name)))
        if not element:
            continue
        control = auto.Control.CreateControlFromElement(element)
        rect = control.BoundingRectangle
        if not control.IsEnabled or rect.width() <= 0 or rect.height() <= 0:
            continue
        try:
            control.GetInvokePattern().Invoke()
            return True
        except Exception:
            continue
    return False


def find_clickable(hwnd: int, phrase: str):
    """창의 웹 페이지 안에서 이름이 phrase 인(없으면 phrase 가 들어간) 누를 수 있는 요소. (control, 설명) 또는 None.
    탭 줄·북마크 같은 브라우저 화면은 찾지 않는다('닫기'가 탭 닫기 단추로 잡히지 않게)."""
    auto, client = _uia()
    doc_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl)
    root = auto.ControlFromHandle(hwnd).Element.FindFirst(4, doc_cond)
    if not root:
        return None
    exact = root.FindFirst(4, client.CreatePropertyCondition(auto.PropertyId.NameProperty, phrase))
    if exact:
        control = auto.Control.CreateControlFromElement(exact)
        return control, f"{control.ControlTypeName.replace('Control', '')} '{control.Name[:40]}'"
    wanted = phrase.lower()
    for type_name in CLICKABLE_TYPES:
        cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, getattr(auto.ControlType, type_name))
        found = root.FindAll(4, cond)
        for i in range(found.Length if found else 0):
            element = found.GetElement(i)
            if wanted in (element.CurrentName or "").lower():
                control = auto.Control.CreateControlFromElement(element)
                return control, f"{type_name.replace('Control', '')} '{control.Name[:40]}'"
    return None


def press_control(control, hwnd: int) -> str:
    """Invoke → 기본 동작 → 토글·선택 → (마지막 수단) 창을 앞으로 가져와 실제 클릭. 쓴 방법을 돌려준다."""
    for how, act in (("누름", lambda: control.GetInvokePattern().Invoke()),
                     ("기본 동작", lambda: control.GetLegacyIAccessiblePattern().DoDefaultAction()),
                     ("토글", lambda: control.GetTogglePattern().Toggle()),
                     ("선택", lambda: control.GetSelectionItemPattern().Select())):
        try:
            act()
            return how
        except Exception:
            continue
    # 마지막 수단: 실제 마우스 클릭. 창이 맨 앞이고, 누를 자리가 그 창 안이며 그 자리의 창이 이 창일 때만.
    if not activate(hwnd):
        raise RuntimeError("창을 앞으로 못 가져옴")
    time.sleep(0.2)
    rect = control.BoundingRectangle
    if rect.width() <= 0 or rect.height() <= 0:
        raise RuntimeError("누를 자리가 화면에 안 보임")
    x, y = rect.xcenter(), rect.ycenter()
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    at = win32gui.WindowFromPoint((x, y))
    if not (left <= x < right and top <= y < bottom) or _user32.GetAncestor(at, 2) != hwnd:
        raise RuntimeError("누를 자리가 창 밖이거나 다른 창에 가려 있음")
    if win32gui.GetForegroundWindow() != hwnd:
        raise RuntimeError("다른 창이 앞으로 옴")
    control.Click(simulateMove=False)
    return "마우스 클릭"


# ───── 자동화: claude.ai 프로젝트 지침 일괄 바꾸기 ─────
INSTR_EDIT_BUTTON = "지침 편집"          # 프로젝트 페이지 오른쪽 '지침' 카드의 연필 단추
INSTR_FIELD = "프로젝트 지침 설정"       # 편집 창(대화상자)과 그 안 글칸의 이름
INSTR_SAVE = "지침 저장"
INSTR_CANCEL = "취소"


def _by_name(hwnd: int, name: str, control_type: str | None = None):
    auto, client = _uia()
    cond = client.CreatePropertyCondition(auto.PropertyId.NameProperty, name)
    if control_type:
        cond = client.CreateAndCondition(cond, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, getattr(auto.ControlType, control_type)))
    element = auto.ControlFromHandle(hwnd).Element.FindFirst(4, cond)
    return auto.Control.CreateControlFromElement(element) if element else None


_PROJECT_ID_RE = re.compile(r"claude\.ai/project/([A-Za-z0-9-]+)")
_CHAT_URL_RE = re.compile(r"claude\.ai/chat/([A-Za-z0-9-]+)")


def extract_chat_url(url: str | None) -> str | None:
    """claude.ai/chat/<uuid> 에서 정규 채팅 주소를 꺼낸다."""
    if not url:
        return None
    m = _CHAT_URL_RE.search(url)
    return f"https://claude.ai/chat/{m.group(1)}" if m else None


def extract_project_id(url: str | None) -> str | None:
    """claude.ai/project/<uuid> 에서 프로젝트 ID 를 꺼낸다."""
    if not url:
        return None
    m = _PROJECT_ID_RE.search(url)
    return m.group(1) if m else None


def clean_project_title(title: str) -> str:
    """창 제목·저장 목록에서 Claude 꼬리와 페이지 잔여 문구를 걷어낸다."""
    title = re.sub(r"\s*[-—]\s*Claude.*$", "", str(title or ""), flags=re.IGNORECASE).strip()
    if title.casefold() in {"페이지를 찾을 수 없습니다", "프로젝트", "claude", "새 탭"}:
        return ""
    return title


def _project_name_key(title: str) -> str:
    return "".join(clean_project_title(title).split()).casefold()


def choose_project(candidates: list[tuple[str, str]], name: str) -> tuple[tuple[str, str] | None, str]:
    """후보 (이름, 값)을 정확한 이름 우선으로 고른다. 같은 값은 한 프로젝트로 센다."""
    unique: list[tuple[str, str]] = []
    seen_values = set()
    for title, value in candidates:
        title, value = clean_project_title(title), str(value or "")
        if not title or not value or value in seen_values:
            continue
        seen_values.add(value)
        unique.append((title, value))
    want = _project_name_key(name)
    if not want:
        if len(unique) == 1:
            return unique[0], ""
        if len(unique) > 1:
            return None, "프로젝트 이름이 비어 있고 프로젝트가 여럿: " + ", ".join(x[0] for x in unique)
        return None, "못 찾음 (프로젝트 이름이 비어 있음)"
    exact = [candidate for candidate in unique if _project_name_key(candidate[0]) == want]
    if len(exact) == 1:
        return exact[0], ""
    matches = exact or [candidate for candidate in unique if want in _project_name_key(candidate[0])]
    if len(matches) == 1:
        return matches[0], ""
    if len(matches) > 1:
        return None, "프로젝트가 여럿 맞음: " + ", ".join(x[0] for x in matches) + " — 그룹 프로젝트를 정해 주세요"
    return None, f"못 찾음: {name.strip()}"


def find_saved_project(saved_map: dict[str, str] | None, name: str = "") -> tuple[tuple[str, str] | None, str]:
    """저장된 {프로젝트 이름: uuid}에서 고른 결과와 실패 까닭을 돌려준다."""
    return choose_project(list((saved_map or {}).items()), name)


def find_saved_project_id(saved_map: dict[str, str] | None, name: str = "") -> tuple[str, str] | None:
    """저장된 {프로젝트 이름: uuid} 에서 name 에 맞는 (이름, uuid) 를 찾는다."""
    result, _why = find_saved_project(saved_map, name)
    return result


def page_url(hwnd: int) -> str | None:
    """주소창 글(예: claude.ai/project/…)."""
    auto, client = _uia()
    cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.EditControl)
    element = auto.ControlFromHandle(hwnd).Element.FindFirst(4, cond)  # 첫 글칸 = 주소창
    try:
        return auto.Control.CreateControlFromElement(element).GetValuePattern().Value if element else None
    except Exception:
        return None


def open_instructions(hwnd: int, wait: float = 6.0):
    """'지침 편집'을 눌러 편집 창의 글칸을 돌려준다. 못 열면 None."""
    field = _by_name(hwnd, INSTR_FIELD, "EditControl")
    if field:
        return field
    button = None
    end = time.time() + wait
    while time.time() < end:   # 업그레이드 권유 팝업이 뜨면 페이지 나머지가 가려져 단추가 안 보인다 → 닫고 다시 찾기
        button = _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl")
        if button:
            break
        dismiss_popups(hwnd)
        time.sleep(0.5)
    if not button:
        return None
    button.GetInvokePattern().Invoke()
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.3)
        field = _by_name(hwnd, INSTR_FIELD, "EditControl")
        if field:
            return field
    return None


PROJECTS_URL = "https://claude.ai/projects"


def is_blank_page(url: str) -> bool:
    """새 탭·빈 페이지(주소창이 비었거나 chrome://newtab 등)."""
    bare = (url or "").strip().lower()
    return (not bare or bare.startswith(("chrome://newtab", "edge://newtab", "chrome://new-tab-page", "about:blank",
                                         "chrome-search://", "edge://new-tab")))


def _bare(url: str) -> str:
    return url.split("://", 1)[-1].rstrip("/")


def _addr(text: str) -> str:
    """주소창 글 비교용: 앞의 'https://' 같은 것 하나만 떼고 끝 '/' 뗌(가운데 '://' 는 그대로 — 덧붙은 주소를 같다고 보지 않게)."""
    return re.sub(r"^[a-z]+://", "", (text or "").strip(), flags=re.I).rstrip("/")


def address_text() -> str | None:
    """지금 키보드 초점이 있는 글칸(주소창)의 글. 못 읽으면 None(그때는 확인 없이 진행 — 예전과 같음)."""
    try:
        auto, _ = _uia()
        control = auto.GetFocusedControl()
        return control.GetValuePattern().Value if control else None
    except Exception:
        return None


def navigate(hwnd: int, url: str, ready=None, timeout: float = 20.0, sent: list | None = None) -> bool:
    """이 창 지금 탭을 url 로(Ctrl+L → 주소창인지 확인 → 붙여넣기 → Enter). ready() 가 참이 될 때까지 기다린다.
    Enter 를 눌렀으면(페이지가 바뀌기 시작했으면) sent 에 True 를 넣는다 — '뒤로' 횟수를 맞추려고.
    클립보드를 쓰므로 부르는 쪽에서 되돌린다."""
    for attempt in range(3):   # 막 앞으로 온 창은 Ctrl+L 이 늦게 먹을 때가 있다
        if not activate(hwnd):
            return False
        time.sleep(0.3 + 0.3 * attempt)
        press_keys([win32con.VK_CONTROL], ord("L"))
        time.sleep(0.3 + 0.3 * attempt)
        if focus_in_browser_ui(hwnd):
            break
        press_keys([], win32con.VK_ESCAPE)
    else:
        return False
    set_clipboard(url)
    for _ in range(2):   # 주소창 글을 다 고르고(Ctrl+A) 붙여 넣은 뒤 정말 그 주소만 들어갔는지 본다 — 막 뜬 창은
        if win32gui.GetForegroundWindow() != hwnd:   # Ctrl+L 의 '모두 고르기'가 풀려 원래 주소 뒤에 덧붙곤 함
            return False                             # ('claude.ai/projectshttps://claude.ai/project/…', ISSUE-063)
        press_keys([win32con.VK_CONTROL], ord("A"))
        time.sleep(0.1)
        if win32gui.GetForegroundWindow() != hwnd:
            return False
        press_ctrl_v()
        time.sleep(0.25)
        typed = address_text()
        if typed is None or _addr(typed) == _addr(url):
            break
    else:
        press_keys([], win32con.VK_ESCAPE)   # 잘못 들어간 글은 지우고 그만(엉뚱한 곳으로 가거나 검색하지 않게)
        return False
    if win32gui.GetForegroundWindow() != hwnd or not focus_in_browser_ui(hwnd):
        return False
    press_keys([], win32con.VK_RETURN)
    if sent is not None:
        sent.append(True)
    end = time.time() + timeout
    last_dismiss = 0.0
    while time.time() < end:
        time.sleep(0.4)
        if _bare(page_url(hwnd) or "") == _bare(url):
            if ready is None or ready():
                return True
            if time.time() - last_dismiss > 1.5:   # 페이지가 뜬 뒤 늦게 나타나는 팝업이 가리고 있을 수 있음
                last_dismiss = time.time()
                dismiss_popups(hwnd)
    return False


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def dismiss_popups(hwnd: int) -> list[str]:
    """페이지를 덮은 팝업(업그레이드 권유 등)을 Esc·닫기 단추로 닫아 본다. 그래도 남은 팝업 이름들을 돌려준다.
    우리가 여는 '프로젝트 지침 설정' 편집 창은 건드리지 않는다."""
    auto, client = _uia()

    def popups():
        doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
        if not doc:
            return []
        found = doc.FindAll(4, client.CreateOrCondition(
            client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "dialog"),
            client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "alertdialog")))
        out = []
        for i in range(found.Length if found else 0):
            control = auto.Control.CreateControlFromElement(found.GetElement(i))
            if control.Name != INSTR_FIELD and control.BoundingRectangle.width() > 0:
                out.append(control)
        return out

    for _ in range(3):
        current = popups()
        if not current:
            return []
        for popup in current:   # 먼저 '닫기'·'나중에' 단추(키를 누르지 않아 안전), 그래도 남으면 Esc
            buttons = popup.Element.FindAll(4, client.CreatePropertyCondition(
                auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl))
            for i in range(buttons.Length if buttons else 0):
                element = buttons.GetElement(i)
                if (element.CurrentName or "").strip().lower() in ("닫기", "close", "나중에", "not now", "x", "×"):
                    try:
                        auto.Control.CreateControlFromElement(element).GetInvokePattern().Invoke()
                    except Exception:
                        pass
                    time.sleep(0.5)
                    break
        if not popups():
            return []
        if activate(hwnd):
            press_keys([], win32con.VK_ESCAPE)
            time.sleep(0.5)
        for popup in popups():   # Esc 로 안 닫히면 그 안의 닫기 단추
            buttons = popup.Element.FindAll(4, client.CreatePropertyCondition(
                auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl))
            for i in range(buttons.Length if buttons else 0):
                element = buttons.GetElement(i)
                if (element.CurrentName or "").strip().lower() in ("닫기", "close", "x", "×", "나중에", "not now"):
                    try:
                        auto.Control.CreateControlFromElement(element).GetInvokePattern().Invoke()
                    except Exception:
                        pass
                    time.sleep(0.5)
                    break
    return [c.Name or "이름 없는 팝업" for c in popups()]


def pick_project(hwnd: int, name: str = "", wait: float = 15.0, *, with_reason: bool = False):
    """claude.ai/projects 목록에서 정확한 이름 우선으로 고른다. 왼쪽 사이드바보다 가운데 목록을 먼저 본다."""
    auto, client = _uia()
    left, _, right, _ = win32gui.GetWindowRect(hwnd)
    end = time.time() + wait
    while time.time() < end:
        doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
        found = doc.FindAll(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl)) if doc else None
        links = []
        for i in range(found.Length if found else 0):
            control = auto.Control.CreateControlFromElement(found.GetElement(i))
            try:
                value = control.GetValuePattern().Value or ""
            except Exception:
                continue
            if "/project/" not in value:
                continue
            rect = control.BoundingRectangle
            in_sidebar = rect.left < left + (right - left) * 0.2
            links.append(((in_sidebar, rect.top, rect.left), value, control.Name or ""))
        if links:
            links.sort(key=lambda x: x[0])
            selected, why = choose_project([(title, value) for _, value, title in links], name)
            if selected:
                title, value = selected
                url = value if "://" in value else "https://" + value.lstrip("/")
                return (url, title) if not with_reason else ((url, title), "")
            return (None, why) if with_reason else None
        dismiss_popups(hwnd)
        time.sleep(0.5)
    why = f"목록에서 프로젝트를 못 찾음{f' (이름: {name})' if name else ''}"
    return (None, why) if with_reason else None


def collect_project_links(hwnd: int) -> list[tuple[str, str]]:
    """열려 있는 claude.ai 창에서 보이는 프로젝트 링크들의 (프로젝트 이름, uuid) 목록을 모은다."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return []
    found = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl))
    out, seen = [], set()
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            value = control.GetValuePattern().Value or ""
        except Exception:
            continue
        pid = extract_project_id(value)
        title = " ".join((control.Name or "").split())
        if pid and title and pid not in seen:
            seen.add(pid)
            out.append((title, pid))
    return out


RENAME_MENU_NAMES = ("이름 바꾸기", "Rename")
MORE_BTN_NAMES = ("옵션 더보기", "더보기", "More options", "Chat controls", "...")
# 2026-12 claude.ai: 머리글에 "<제목>, 세션 이름 바꾸기"·"<제목>, 채팅 이름 바꾸기" 단추(계정마다 낱말이 다름),
# 옵션은 "<제목>에 대한 더 많은 옵션" — 사이드바의 다른 대화·**프로젝트**에도 같은 꼴이 있어 제목이 맞을 때만 쓴다.
RENAME_BTN_RE = re.compile(r"^(?P<t>.+),\s*(?:\S+\s+)?(?:이름 바꾸기|Rename(?:\s+\w+)?)$")
MORE_BTN_SUFFIXES = ("에 대한 더 많은 옵션",)
MORE_BTN_PREFIXES = ("More options for ",)


def pick_rename_buttons(names: list[str], known_title: str = "") -> tuple[int | None, int | None, str]:
    """대화 창 단추 이름들에서 (머리글 '이름 바꾸기' 단추 번호, 그 대화 '옵션' 단추 번호, 지금 제목)을 고른다.
    옵션 단추는 제목(이름 바꾸기 단추나 창 제목에서 안 것)과 맞는 것 중 마지막(머리글)만 — 제목을 모르면
    이름이 정확히 '옵션 더보기' 같은 것만. 다른 대화·프로젝트 메뉴(삭제가 든)를 여는 사고 방지(2026-12-02)."""
    rename_i, title = None, (known_title or "").strip()
    for i, nm in enumerate(names):
        m = RENAME_BTN_RE.match((nm or "").strip())
        if m and (not known_title or m.group("t").strip() == title):
            rename_i, title = i, m.group("t").strip()
            break
    more_i = None
    for i, nm in enumerate(names):
        nm = (nm or "").strip()
        t = next((nm[:-len(x)] for x in MORE_BTN_SUFFIXES if nm.endswith(x)), None)
        if t is None:
            t = next((nm[len(x):] for x in MORE_BTN_PREFIXES if nm.startswith(x)), None)
        if t is not None:
            if title and t.strip() == title:
                more_i = i
        elif nm in MORE_BTN_NAMES and more_i is None:
            more_i = i
    return rename_i, more_i, title


def rename_claude_chat(hwnd: int, new_title: str) -> tuple[bool, str]:
    """claude.ai/chat 창 대화 이름 바꾸기: 머리글 '<제목>, 세션 이름 바꾸기' 단추(없으면 옵션 → 이름 바꾸기)
    → 지금 제목이 든 입력칸에 새 제목 → Enter → 단추 이름으로 바뀐 것까지 확인.
    지금 제목이 든 칸을 못 찾으면 쓰지 않는다(채팅 입력칸에 넣고 Enter 로 보내 버리는 사고 방지)."""
    if not new_title or not activate(hwnd):
        return False, "창을 앞으로 가져오지 못함"
    url = page_url(hwnd) or ""
    if "claude.ai/chat/" not in url:
        return False, "claude.ai 대화(/chat/) 창이 아님"
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return False, "웹 문서를 찾지 못함"
    btn_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)

    def _buttons():
        found = doc.FindAll(4, btn_cond)
        els = [found.GetElement(i) for i in range(found.Length if found else 0)]
        return els, [(el.CurrentName or "") for el in els]

    def _press(el):
        ctl = auto.Control.CreateControlFromElement(el)
        try:
            ctl.GetInvokePattern().Invoke()
        except Exception:
            ctl.Click()
        time.sleep(0.5)

    els, names = _buttons()
    win = win_title(hwnd)
    rename_i, more_i, old_title = pick_rename_buttons(names, chat_title_from_window(win) if is_claude_title(win) else "")
    if rename_i is not None:
        _press(els[rename_i])
    else:
        item = None
        if more_i is None:
            return False, "이름 바꾸기·옵션(...) 단추를 찾지 못함(claude.ai 화면이 바뀌었나?)"
        _press(els[more_i])
        for name in RENAME_MENU_NAMES:
            el = doc.FindFirst(4, client.CreatePropertyCondition(auto.PropertyId.NameProperty, name))
            if el:
                item = el
                break
        if item is None:
            press_keys([], win32con.VK_ESCAPE)   # 열어 둔 메뉴 닫기
            return False, "'이름 바꾸기' 메뉴를 찾지 못함"
        _press(item)

    edits = doc.FindAll(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.EditControl))
    target = None
    for i in range(edits.Length if edits else 0):
        ctl = auto.Control.CreateControlFromElement(edits.GetElement(i))
        try:
            value = (ctl.GetValuePattern().Value or "").strip()
        except Exception:
            value = ""
        if value and (value == old_title or (not old_title and "\n" not in value)):
            target = ctl
            break
    if target is None:
        press_keys([], win32con.VK_ESCAPE)
        return False, "지금 제목이 든 이름 칸을 찾지 못해 쓰지 않음"
    if not focus_input(hwnd, target):
        press_keys([], win32con.VK_ESCAPE)
        return False, "이름 입력칸에 초점을 못 줌"
    old_clip = get_clipboard()
    try:
        set_clipboard(new_title)
        press_keys([win32con.VK_CONTROL], ord("A"))
        time.sleep(0.1)
        press_keys([win32con.VK_CONTROL], ord("V"))
        time.sleep(0.15)
        press_keys([], win32con.VK_RETURN)
        time.sleep(0.8)
    finally:
        set_clipboard(old_clip)
    _els, after = _buttons()
    _r, _m, now_title = pick_rename_buttons(after, "")
    if now_title and now_title != new_title.strip():
        return False, f"입력은 했지만 제목이 '{now_title}' 그대로임"
    return True, ""


def go_back(hwnd: int, original: str, count: int) -> bool:
    """우리가 옮겨 간 만큼 '뒤로'(Alt+←). 그래도 원래 주소가 아니면 원래 주소로 직접 간다."""
    if not count or not activate(hwnd):
        return False
    for _ in range(count):
        if win32gui.GetForegroundWindow() != hwnd:
            return False
        press_keys([win32con.VK_MENU], win32con.VK_LEFT)
        time.sleep(1.2)
    if _bare(page_url(hwnd) or "") == _bare(original):
        return True
    return navigate(hwnd, "https://" + _bare(original))


def close_instructions(hwnd: int, save: bool) -> bool:
    button = _by_name(hwnd, INSTR_SAVE if save else INSTR_CANCEL, "ButtonControl")
    if not button:
        return False
    button.GetInvokePattern().Invoke()
    for _ in range(40):  # 편집 창이 닫힐 때까지(저장은 몇 초 걸릴 수 있음)
        time.sleep(0.25)
        if not _by_name(hwnd, INSTR_FIELD, "EditControl"):
            return True
    return False


def field_value(field) -> str:
    return (field.GetValuePattern().Value or "").replace("\r\n", "\n")


def same_text(a: str, b: str) -> bool:
    """줄바꿈 모양·줄 끝 공백·앞뒤 빈 줄 차이는 같은 글로 본다."""
    norm = lambda t: "\n".join(line.rstrip() for line in t.replace("\r\n", "\n").split("\n")).strip()
    return norm(a) == norm(b)


def read_field(field, timeout: float = 4.0) -> str:
    """편집 창이 막 열려 글이 아직 불러와지는 중일 수 있어, 연달아 두 번 같은 값이 나올 때까지 기다려 읽는다."""
    last = field_value(field)
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.35)
        now = field_value(field)
        if now == last and (now or time.time() > end - timeout / 2):   # 빈 칸이면 조금 더 기다려 본다
            return now
        last = now
    return last


def fill_field(hwnd: int, field, text: str) -> bool:
    """글칸을 실제 키보드처럼 채운다(전체 선택 → 붙여넣기). 창이 맨 앞이고 글칸 글이 text 와 같으면 True."""
    if win32gui.GetForegroundWindow() != hwnd and not activate(hwnd):
        return False
    auto, client = _uia()
    for _ in range(10):   # 편집 창이 막 열린 참이면 초점이 늦게 들어간다 — 정말 그 글칸에 들어갔는지 확인
        try:
            field.SetFocus()
        except Exception:
            pass
        time.sleep(0.2)
        focused = auto.GetFocusedControl()
        if focused and client.CompareElements(focused.Element, field.Element):
            break
    else:
        return False
    set_clipboard(text)
    # 키를 누르기 바로 전마다 맨 앞 창을 다시 본다(그 사이 다른 창이 앞으로 오면 그 창 글이 바뀌지 않게)
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press_keys([win32con.VK_CONTROL], ord("A"))
    time.sleep(0.1)
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press_ctrl_v()
    end = time.time() + 6.0   # 긴 글은 붙여 넣은 뒤 화면에 반영되기까지 시간이 걸린다
    while time.time() < end:
        time.sleep(0.3)
        if same_text(field_value(field), text):
            return win32gui.GetForegroundWindow() == hwnd
    return False


def _aria(control, name: str) -> str | None:
    m = re.search(rf"(?:^|;){name}=([^;]*)", control.AriaProperties or "")
    return m.group(1) if m else None


def find_input(hwnd: int, hint: str = ""):
    """창의 웹 페이지에서 글을 넣을 입력칸을 고른다. (control, 설명) 또는 None.
    hint 가 있으면 이름·자리표시 글(예: '답글')에 그 낱말이 든 칸만. 없으면 '여러 줄 · 맨 아래 · 넓은' 칸
    (채팅 입력 막대)을 먼저, 검색칸은 뒤로."""
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    if not doc:
        return None
    found = doc.FindAll(4, client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty,
                                                          auto.ControlType.EditControl))
    wanted = hint.strip().lower()
    candidates = []
    for i in range(found.Length if found else 0):
        control = auto.Control.CreateControlFromElement(found.GetElement(i))
        try:
            if not control.IsEnabled or not control.IsKeyboardFocusable or _aria(control, "readonly") == "true":
                continue
            rect = control.BoundingRectangle
            if rect.width() < 20 or rect.height() < 8:
                continue
        except Exception:
            continue
        label = f"{control.Name or ''} {control.HelpText or ''}".strip()
        if wanted and wanted not in label.lower():
            continue
        is_search = (control.AriaRole == "searchbox" or re.search(r"검색|search", label, re.I) is not None)
        multiline = _aria(control, "multiline") == "true"
        candidates.append(((not is_search, multiline, rect.bottom, rect.width()), control, label))
    if not candidates:
        return None
    _, control, label = max(candidates, key=lambda c: c[0])
    return control, f"입력칸 '{label[:40] or '(이름 없음)'}'"


def read_input_draft(hwnd: int) -> str | None:
    """창 입력칸에 쓰던 글을 읽는다. 못 읽으면 None, 비었거나 자리표시 글만 있으면 '' (ISSUE-187)."""
    try:
        hit = find_input(hwnd)
        if not hit:
            return None
        control = hit[0]
        raw = control.GetValuePattern().Value
        if raw is None:
            return None
        text = " ".join(str(raw).split())
        if not text:
            return ""
        aria = str(getattr(control, "AriaProperties", "") or "")
        aria_ph = re.search(r"(?:^|;)placeholder=([^;]*)", aria)
        placeholders = set()
        for candidate in (getattr(control, "HelpText", None),
                          getattr(control, "Name", None),
                          aria_ph.group(1) if aria_ph else None):
            clean = " ".join(str(candidate or "").split())
            if clean:
                placeholders.add(clean)
        if text in placeholders:
            return ""
        return text
    except Exception:
        return None


def focus_input(hwnd: int, control) -> bool:
    """입력칸에 초점을 주고(필요하면 화면이 그 칸까지 내려감) 글 끝으로 간다. 초점이 정말 그 칸이면 True."""
    auto, client = _uia()
    for _ in range(3):   # 초점이 옮겨지는 데 시간이 걸릴 때가 있어 몇 번 확인
        try:
            control.SetFocus()
        except Exception:
            time.sleep(0.3)
            continue
        for _ in range(6):
            time.sleep(0.15)
            focused = auto.GetFocusedControl()
            if focused and client.CompareElements(focused.Element, control.Element):
                break
        else:
            continue
        break
    else:
        return False
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press_keys([win32con.VK_CONTROL], win32con.VK_END)   # 이미 쓴 글이 있으면 그 뒤에 이어서
    return True


def is_streaming(hwnd: int) -> bool:
    auto, client = _uia()
    doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
        auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
    return bool(doc and _has_visible_button(doc, auto, client, STOP_NAMES))


def set_clipboard_files(paths: list[str]) -> None:
    """탐색기 '복사'처럼 파일 목록(CF_HDROP)을 클립보드에 — 입력칸에 Ctrl+V 하면 claude.ai 가 첨부한다(ISSUE-105)."""
    import struct
    data = struct.pack("IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le")
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_HDROP, data)
    finally:
        win32clipboard.CloseClipboard()


def _req_files(req: dict) -> list[str]:
    """현황판 요청의 files(절대 경로 목록, 최대 10개) — 문자열이 아니거나 없는 파일은 attach_files 가 걸러 알린다."""
    files = req.get("files") or []
    return [str(f) for f in files if isinstance(f, str) and f.strip()][:10] if isinstance(files, list) else []


ATTACH_DONE = ("{} 삭제", "{} 추가됨", "Remove {}", "{} added")


def _chip_key(name: str) -> str:
    """첨부 칩과 파일 이름을 맞대 볼 열쇠 — 글자·숫자만. claude.ai 는 붙인 파일 이름에서 괄호 등을 빼고
    (`붙임3_(서식2)` → `붙임3_서식2`), 사진엔 `1797297606277_` 같은 숫자를 앞에 붙인다(ISSUE-107)."""
    return re.sub(r"[\W_]+", "", name or "").lower()


def chip_matches(chip: str, name: str) -> bool:
    """칩 이름(끝의 '삭제'·'추가됨' 뗀 것)이 그 파일인가 — 앞에 붙은 숫자는 봐줌."""
    c, n = _chip_key(chip), _chip_key(name)
    return bool(n) and (c == n or (c.endswith(n) and c[: len(c) - len(n)].isdigit()))


def attached_names(hwnd: int, names: list[str]) -> list[str]:
    """입력칸 위 첨부 칩이 뜬 파일 이름들('<이름> 삭제' 단추 · '<이름> 추가됨' 글).
    이름 그대로 먼저 찾고, 못 찾은 것만 칩 이름을 한 번 훑어 느슨하게 맞춘다(→ ISSUE-107)."""
    auto, _ = _uia()
    found = []
    try:
        win = auto.ControlFromHandle(hwnd)
        rest = []
        for name in names:
            for pat in ATTACH_DONE:
                if win.Control(searchDepth=45, Name=pat.format(name)).Exists(0.2, 0.1):
                    found.append(name)
                    break
            else:
                rest.append(name)
        if rest:
            chips = []
            for c, _d in auto.WalkControl(win, maxDepth=45):
                n = c.Name or ""
                for pat in ATTACH_DONE:
                    head, tail = pat.split("{}")
                    if n.startswith(head) and n.endswith(tail) and len(n) > len(head) + len(tail):
                        chips.append(n[len(head): len(n) - len(tail)])
                        break
            found += [name for name in rest if any(chip_matches(ch, name) for ch in chips)]
    except Exception:
        pass
    return found


def attach_files(hwnd: int, control, files: list[str], timeout: float = 90) -> str:
    """파일을 입력칸에 붙인다 — 파일 선택 창 없이 클립보드(CF_HDROP)+Ctrl+V. 칩이 다 뜰 때까지(올리기) 기다림.
    '' = 됨, 아니면 까닭. 컴퓨터 유스·사람 손 없이 된다(12-14 Edge 에서 확인, ISSUE-105)."""
    paths = [str(Path(f)) for f in files]
    missing = [f for f in paths if not Path(f).is_file()]
    if missing:
        return "파일이 없음: " + ", ".join(Path(f).name for f in missing)
    if not focus_input(hwnd, control) and win32gui.GetForegroundWindow() != hwnd:
        return "입력칸에 초점을 못 줌"
    set_clipboard_files(paths)
    if win32gui.GetForegroundWindow() != hwnd:
        return "창이 앞에 없음"
    press_ctrl_v()
    names = [Path(f).name for f in paths]
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1.0)
        if len(attached_names(hwnd, names)) == len(names):
            time.sleep(1.5)   # 칩이 뜬 뒤 올리기 마무리
            return ""
    got = attached_names(hwnd, names)
    return "첨부 안 됨: " + ", ".join(n for n in names if n not in got)


def type_and_send(hwnd: int, control, text: str, send: bool = True, files: list[str] | None = None) -> bool:
    """입력칸에 초점 → (files 가 있으면 먼저 첨부) → 칸 안 글을 모두 바꿔(남은 초안 지움) text 붙여넣기 → Enter.
    키마다 맨 앞 창 확인. send=False 면 붙여넣기까지만(사람이 보냄 — 맡기기 ISSUE-048)."""
    if files:
        why = attach_files(hwnd, control, files)
        if why:
            automation_log("파일 첨부", [f"실패 — {why}"])
            return False
    if not focus_input(hwnd, control):
        return False
    set_clipboard(text)
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press_keys([win32con.VK_CONTROL], ord("A"))   # 입력칸 안만 선택된다(초점이 칸에 있음)
    time.sleep(0.1)
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press_ctrl_v()
    time.sleep(0.6)
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    if send:
        press_keys([], win32con.VK_RETURN)
        return confirm_sent(hwnd)
    return True


SEND_BUTTON_NAMES = ("메시지 보내기", "Send message")


def unsent_send_button(hwnd: int):
    """보내기 단추가 아직 있으면(글이 입력칸에 남음 = 안 보내짐) 그 단추, 없으면 None. 보내면 '응답 중지'로 바뀐다."""
    auto, _ = _uia()
    try:
        win = auto.ControlFromHandle(hwnd)
        for name in SEND_BUTTON_NAMES:
            button = win.ButtonControl(searchDepth=40, Name=name)
            if button.Exists(0.3, 0.1) and button.IsEnabled:
                return button
    except Exception:
        pass
    return None


def confirm_sent(hwnd: int, wait: float = 1.5) -> bool:
    """Enter 뒤 정말 보내졌나 — 긴 글은 붙여넣기를 처리하는 동안 Enter 가 먹히지 않아 글만 남은 일(12-14 167, ISSUE-104).
    보내기 단추가 남아 있으면 그 단추를 한 번 누르고(Invoke — 창을 앞으로 안 가져옴), 그래도 남으면 실패."""
    time.sleep(wait)
    button = unsent_send_button(hwnd)
    if button is None:
        return True
    try:
        button.GetInvokePattern().Invoke()
    except Exception:
        return False
    time.sleep(wait)
    return unsent_send_button(hwnd) is None


def focus_in_browser_ui(hwnd: int) -> bool:
    """키보드 초점이 이 창의 브라우저 글칸(주소창 등)에 있고 웹 페이지 안이 아닌지(Ctrl+L 이 주소창으로 갔는지)."""
    auto, _ = _uia()
    try:
        control = auto.GetFocusedControl()
        if not control or control.ControlTypeName != "EditControl":
            return False
        if _user32.GetAncestor(control.NativeWindowHandle or hwnd, 2) != hwnd:
            return False
        node = control
        for _ in range(40):
            node = node.GetParentControl()
            if not node:
                return True
            if node.ControlTypeName == "DocumentControl":
                return False
            if node.NativeWindowHandle == hwnd:
                return True
        return False
    except Exception:
        return False


_AUTOMATION_LOG_LOCK = threading.Lock()


def automation_log(title: str, lines: list[str]) -> None:
    """자동화 결과(창별 성공·실패 까닭)를 데이터 폴더 automation.log 에 남긴다 — 실패 원인을 나중에 보려고. 페이지 글은 안 적음."""
    try:
        with _AUTOMATION_LOG_LOCK:
            with open(data_dir(SKILL) / "automation.log", "a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {title}\n" + "".join(f"  {x}\n" for x in lines))
    except OSError:
        pass
    else:
        # 읽기 스레드에서도 불리므로 순수·잠금 기반 감시기에만 전달한다.
        try:
            import failure_watch
            failure_watch.note(title, lines)
        except Exception:
            pass


_RESUME_FAILURE_LOG_LOCK = threading.Lock()
RESUME_FAILURES_MAX_BYTES = 200 * 1024
_RETRYABLE_RESUME_REASONS = (
    "입력칸에 못 넣음",
    "누를 단추 없음",
    "계속 단추 없음",
    "대화를 못 읽음",
)


def _is_retryable_resume_failure(result: str, reason: str = "", *, maybe_sent: bool = False) -> bool:
    """보내지 않은 것이 분명한 실패만 한 번 더 한다(ISSUE-187). 보냈는지 모르면 절대 False."""
    if maybe_sent:
        return False
    text = f"{result} {reason}"
    if "보냈" in text or "답 시작이 안 보임" in text or "보냄 확인 못 함" in text:
        return False
    return any(token in text for token in _RETRYABLE_RESUME_REASONS)


def _chat_tail_text(chat: dict | None, limit: int = 600) -> str:
    if not isinstance(chat, dict) or limit <= 0:
        return ""
    parts = [str(m.get("text") or "").strip() for m in (chat.get("messages") or []) if isinstance(m, dict) and m.get("text")]
    return "\n".join(parts)[-limit:]


def _append_resume_failure_log(label: str, reason: str, buttons: list[str], tail: str,
                               *, log_path: Path | None = None) -> None:
    """두 번째 실패 때 단추 이름·화면 끝 600자를 resume_failures.log 에만 남긴다(200KB 넘으면 앞을 자름, ISSUE-187)."""
    path = log_path or (data_dir(SKILL) / "resume_failures.log")
    clean_buttons = [_mask_email_short(str(b)) for b in (buttons or ())]
    clean_tail = _mask_email_short(str(tail or "")[-1200:])[-600:]
    entry = (
        f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {label} — {reason}\n"
        f"  단추: {', '.join(clean_buttons) if clean_buttons else '(없음)'}\n"
        f"  화면 끝:\n{clean_tail}\n"
    )
    try:
        with _RESUME_FAILURE_LOG_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            existing = path.read_bytes() if path.is_file() else b""
            data = existing + entry.encode("utf-8")
            if len(data) > RESUME_FAILURES_MAX_BYTES:
                data = data[-RESUME_FAILURES_MAX_BYTES:]
                while data and (data[0] & 0xC0) == 0x80:
                    data = data[1:]
            path.write_bytes(data)
    except OSError:
        pass


CONFIRM_SIGNAL_COOLDOWN = 600.0  # 같은 이슈 확인 신호는 10분에 한 번까지(ISSUE-150)
_CONFIRM_SIGNAL_LAST: dict[int, tuple[str, float]] = {}


def reset_confirm_signals() -> None:
    """시험·초기화 때 확인 신호 메모리 필터를 비운다(ISSUE-150)."""
    _CONFIRM_SIGNAL_LAST.clear()


def _mask_email_short(text: str) -> str:
    """이메일 주소는 앞부분만 남긴다(예: user@example.com → user)."""
    return re.sub(r"([\w.+-]+)@[\w.-]+\.\w+", r"\1", text)


def confirm_signal(issue: int, text: str, *, cooldown: float = CONFIRM_SIGNAL_COOLDOWN,
                   now: float | None = None) -> bool:
    """실제 확인 신호 한 줄을 automation.log 에 남긴다(ISSUE-150).
    같은 글이거나 같은 이슈 cooldown(기본 10분) 안이면 다시 쓰지 않는다. 썼으면 True."""
    issue_no = int(issue)
    clean = _mask_email_short(" ".join(str(text).splitlines())).strip()
    if not clean:
        return False
    ts = time.monotonic() if now is None else float(now)
    prev = _CONFIRM_SIGNAL_LAST.get(issue_no)
    if prev is not None:
        prev_text, prev_ts = prev
        if prev_text == clean or (cooldown > 0 and ts - prev_ts < cooldown):
            return False
    _CONFIRM_SIGNAL_LAST[issue_no] = (clean, ts)
    automation_log(f"확인 신호 — {clean} (ISSUE-{issue_no})", [])
    return True


PROCESS_STARTED = time.strftime("%H:%M:%S")


def process_note() -> str:
    """automation.log 에 붙일 '어느 프로세스·어느 코드 길에서' 한 줄(ISSUE-102)."""
    import traceback
    frames = [f.name for f in traceback.extract_stack()[:-2]][-6:]
    return (f"pid {os.getpid()} (켠 때 {PROCESS_STARTED}, 인자 {' '.join(sys.argv[1:]) or '없음'}) · "
            f"부른 길 {' > '.join(frames)}")


def write_json_atomic(path: Path, data) -> None:
    """임시 파일에 쓰고 바꿔 끼운다(쓰다가 꺼져도 원래 파일이 깨지지 않게)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def reload_and_read_instructions(hwnd: int, wait: float = 20.0) -> str | None:
    """페이지를 새로 고친 뒤(F5) 저장된 지침을 읽는다(편집 창에 남은 글이 아니라 서버에 저장된 글)."""
    if win32gui.GetForegroundWindow() != hwnd and not activate(hwnd):
        return None
    press_keys([], win32con.VK_F5)
    gone = time.time() + 5   # 옛 페이지가 사라질 때까지(안 그러면 새로 고치기 전 페이지를 읽을 수 있음)
    while time.time() < gone and _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl"):
        time.sleep(0.2)
    time.sleep(1.0)
    end = time.time() + wait
    while time.time() < end and not _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl"):
        time.sleep(0.5)
    time.sleep(0.8)
    field = open_instructions(hwnd)
    if not field:
        return None
    value = read_field(field)
    close_instructions(hwnd, save=False)
    return value


def compose_instructions(current: str, body: str, keep_lines: int) -> str:
    """지금 지침의 맨 위 keep_lines 줄은 그대로 두고, 그 아래를 body 로 바꾼다(사이에 빈 줄 하나)."""
    kept = current.replace("\r\n", "\n").split("\n")[:keep_lines]
    return "\n".join(kept).rstrip() + "\n\n" + body.replace("\r\n", "\n").strip("\n") + "\n"


def normalize_url(text: str) -> str:
    """'naver.com' → 'https://naver.com'. 이미 주소(https:, chrome:, file: …)거나 검색어(띄어쓰기)면 그대로."""
    text = text.strip()
    if (not text or " " in text or re.match(r"^[A-Za-z][\w+.-]*://", text)
            or re.match(r"(?i)^(about|chrome|edge|mailto|data|javascript):", text)):
        return text
    if re.match(r"(?i)^(localhost|127\.0\.0\.1|\d+\.\d+\.\d+\.\d+)(:\d+)?(/|$)", text):
        return "http://" + text
    return "https://" + text if "." in text else text


def describe_macro(steps: list[tuple]) -> str:
    out = []
    for step in steps:
        if step[0] == "text":
            body = step[1].replace("\n", "↵")
            out.append(f"글 '{body[:20]}{'…' if len(body) > 20 else ''}'")
        elif step[0] == "keys":
            out.append(f"[{step[3]}]")
        elif step[0] == "wait":
            out.append(f"{step[1]:g}초 대기")
        elif step[0] == "focus_input":
            out.append(f"입력칸 찾기('{step[1]}')" if step[1] else "입력칸 찾기")
        elif step[0] == "check_address":
            out.append("주소창 확인")
        else:
            out.append(str(step[0]))
    return " → ".join(out)


def capture_bits(hwnd: int):
    """PrintWindow 로 창을 찍어 (BGRA 바이트, 너비, 높이). 다른 창에 가려져 있어도 된다."""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return None
    hdc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(hdc)
    mem = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    try:
        bmp.CreateCompatibleBitmap(src, w, h)
        mem.SelectObject(bmp)
        ok = _user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)  # PW_RENDERFULLCONTENT
        bits = bmp.GetBitmapBits(True) if ok else None
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        mem.DeleteDC()
        src.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)
    return (bits, w, h) if bits else None


# ───────────────────────── 점검 모드 (GUI 없이) ─────────────────────────
def check() -> None:
    profiles = load_profiles()
    table = aumid_table(profiles)
    for browser in BROWSERS:
        print(f"{browser['label']} User Data: {browser['user_data']}")
    print(f"설정 파일: {CONFIG}")
    print(f"프로필 {len(profiles)}개")
    for key, info in profiles.items():
        print(f"  {key:16} {info['name']}   [설정 저장 이름: {info['sid']}]")
    print("열린 브라우저 창")
    for hwnd in chrome_windows():
        aumid = window_aumid(hwnd)
        key = table.get(aumid or "", "?")
        print(f"  {hwnd:>10}  {key:16} {aumid!s:32} {win32gui.GetWindowText(hwnd)[:40]}")


if __name__ == "__main__" and "--check" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    check()
    sys.exit(0)


# ───────────────────────── 화면 ─────────────────────────
import threading  # noqa: E402

import writer_lock  # noqa: E402
import work_board  # noqa: E402  같은 폴더: 작업판 상태 줄·할 일 목록(ISSUE-069)
import chat_watch  # noqa: E402  같은 폴더: 계정별 대화 기록·자동감시(ISSUE-067)  같은 폴더: 공유 설정 저장은 한 PC 만(ISSUE-066)
import work_chats  # noqa: E402  PC별 작업 대화 기록(ISSUE-131)
import usage_pause  # noqa: E402  같은 폴더: 일시 중지 문구 → 다시 쓸 시각 (pauses.json)
import work_log  # noqa: E402  같은 폴더: 작업 시간 멈출 때 work_log.csv 에 한 줄 (ISSUE-006)
from PySide6.QtCore import (QEvent, QEventLoop, QObject, QPoint, QRect, QRunnable, QSize, Qt, QThreadPool,
                            QTimer, QSettings, Signal)  # noqa: E402
from PySide6.QtGui import QBrush, QColor, QCursor, QIcon, QImage, QKeySequence, QPainter, QPixmap, QShortcut  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFrame,
    QGridLayout, QHeaderView, QLayout, QLineEdit, QTableWidget, QTableWidgetItem,
    QHBoxLayout, QInputDialog, QLabel, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QRadioButton, QScrollArea, QSizePolicy,
    QSpinBox, QSplitter, QStyle, QTabWidget,
    QStyleOptionViewItem, QStyledItemDelegate,
    QSystemTrayIcon, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

WINDOW_COL = 1
WINDOW_COL_MIN_WIDTH = 44     # 두 자리 숫자('99') + 양쪽 여백이 잘리지 않는 최소 폭
WINDOW_COL_DEFAULT_WIDTH = 48
UI_SLOW_MS = 80.0
UI_SLOW_COOLDOWN_SEC = 60.0


QUOTA_SERVICES = {"codex": ("코덱스", 3), "antigravity": ("안티그래비티", 4)}
QUOTA_COLS = {col: svc for svc, (_, col) in QUOTA_SERVICES.items()}


def is_claude_title(title: str | None) -> bool:
    """창·탭 제목이 Claude 인지 여부."""
    return bool(title and "claude" in title.lower())


def foreground_root_window() -> int:
    """포그라운드가 브라우저 자식 컨트롤이어도 최상위 창 핸들을 돌려준다."""
    foreground = win32gui.GetForegroundWindow()
    try:
        return win32gui.GetAncestor(foreground, win32con.GA_ROOT) or foreground
    except Exception:
        return foreground


def is_foreground_window(hwnd: int) -> bool:
    try:
        root = win32gui.GetAncestor(hwnd, win32con.GA_ROOT) or hwnd
    except Exception:
        root = hwnd
    return root == foreground_root_window()


def prioritize_claude_hwnds(hwnds: list[int], title_fn=None) -> list[int]:
    """여러 창이 떠 있을 때 Claude 창이 먼저 스캔되도록 정렬한다."""
    fn = title_fn or (lambda h: win32gui.GetWindowText(h))
    return sorted(hwnds, key=lambda h: 0 if is_claude_title(fn(h)) else 1)


def find_claude_tab(hwnd: int) -> str | None:
    """창 안에 열려 있는 탭 중 Claude 탭 이름을 찾는다(현재 탭 전환 없음)."""
    try:
        for tab in browser_tabs(hwnd):
            name = (tab.get("name") or "").strip()
            if is_claude_title(name):
                return name
    except Exception:
        pass
    return None


def select_claude_tab(hwnd: int) -> str | None:
    """Claude 탭 이름을 찾는다. 사용 중인 포그라운드 창은 탭 전환하지 않는다."""
    try:
        for tab in browser_tabs(hwnd):
            name = (tab.get("name") or "").strip()
            if is_claude_title(name):
                if not tab.get("selected") and tab.get("control") and not is_foreground_window(hwnd):
                    tab["control"].GetSelectionItemPattern().Select()
                return name
    except Exception:
        pass
    return None



_LSFW_LOCK = 1
_LSFW_UNLOCK = 2


TYPING_IDLE = 3   # 최근 이 초 안에 키보드·마우스 입력이 있으면(치는 중) 탭 엿보기·자동 누르기를 다음 차례로 미룬다
RESUME_WINDOW_TIMEOUT = 180.0     # 창이 뜬 뒤 이어서 기한 3분 (ISSUE-179)
RESUME_LAUNCH_TIMEOUT = 300.0     # 창이 뜨기 전 최대 대기 5분 (ISSUE-179)
RESUME_TICK_MS = 1000             # 이어 갈 창 1초 확인 타이머 (ISSUE-179)
RESUME_WAKE_FIRST_SEC = 2.0       # 창이 뜨고 2초 안에 못 읽으면 바로 깨우기 (ISSUE-179)
RESUME_WAKE_RETRY_SEC = 5.0       # 못 읽으면 5초 간격으로 기한까지 다시 깨우기 (ISSUE-179)
RESUME_WAKE_POLL_MS = 500         # 비차단 깨우기 읽기 간격 0.5초 (ISSUE-179)
RESUME_WAKE_MAX_POLLS = 16        # 0.5초 × 16 = 최대 8초 (ISSUE-179)
RESUME_REPLY_TIMEOUT = 20.0       # 입력 후 답 시작 확인 기한 20초 (ISSUE-156·179)
RESUME_FORCE_SEC = 60.0           # 소진 이어서를 누른 뒤 이 초 동안은 사람이 PC 를 써도 깨우기·입력을 바로(교사 결정 12-22, ISSUE-180)
SPARE_AFTER_SECONDS = 60.0        # 단추로 이어서 할 때 끝난 지 이만큼 넘은 창은 닫아 자리를 비움(ISSUE-190)
RESUME_QUEUE_LIMIT = 900.0        # 자리가 없어 줄 서 있는 동안은 '기한 지남'으로 치지 않는 최대 시간(ISSUE-190)
EXTRA_WINDOWS = 5                 # 비울 창이 없고 메모리가 넉넉하면 제한을 넘겨 더 여는 수(단추로 이어서 할 때만, ISSUE-190)
MEMORY_OK_PERCENT = 80            # 쓰는 메모리가 이보다 적을 때만 제한을 넘김
RESUME_RETRY_DELAY_MS = 5000      # 안 보낸 것이 분명한 첫 실패는 새로 고침 없이 5초 뒤 한 번 더(ISSUE-187)


def memory_used_percent() -> int:
    """지금 쓰는 메모리 비율(%). 못 읽으면 100(더 열지 않음)."""
    class _Mem(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"v{i}", ctypes.c_ulonglong) for i in range(7)]
    info = _Mem()
    info.length = ctypes.sizeof(info)
    return int(info.load) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)) else 100


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def _now_tick() -> int:
    return ctypes.windll.kernel32.GetTickCount()


def _last_input_tick() -> int | None:
    info = _LastInput()
    info.cbSize = ctypes.sizeof(info)
    return info.dwTime if _user32.GetLastInputInfo(ctypes.byref(info)) else None


def _ms_between(a: int, b: int) -> int:
    """GetTickCount 두 값 사이(b - a, 49일 넘김 고려)."""
    return (b - a) & 0xFFFFFFFF


def _is_ours(tick: int) -> bool:
    """그 입력이 매니저가 막 누른 키인지(마지막으로 누른 때부터 0.5초 안)."""
    t = _INJECT["tick"]   # 키 입력 시각은 우리가 적은 때보다 조금 앞서거나(0.2초) 뒤일(0.5초) 수 있음
    return t is not None and (_ms_between(t, tick) <= 500 or _ms_between(tick, t) <= 200)


def _note_user_input() -> None:
    tick = _last_input_tick()
    if tick is not None and not _is_ours(tick):
        _INJECT["user_tick"] = tick


def keep_system_awake(on: bool) -> None:
    """Windows 가 '입력 없음'으로 절전·최대 절전에 들어가지 않게(화면 끄기는 그대로). 끄면 원래대로(ISSUE-068)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except (AttributeError, OSError):
        pass


WAKE_TASK = "my-skills-chrome-profiles-wake"   # 시각 예약 2분 전에 PC 를 깨우는 Windows 작업(ISSUE-068)


def set_wake_task(when: datetime | None) -> bool:
    """작업 스케줄러에 'when 에 절전·최대 절전에서 깨우기' 작업을 등록(None 이면 지움). 관리자 권한 필요 없음.
    깨어나면 하는 일은 없음(창 없는 cmd 종료) — 매니저의 절전 막기가 그다음을 붙잡는다."""
    if when:
        ps = ("$a=New-ScheduledTaskAction -Execute 'conhost.exe' -Argument '--headless cmd.exe /c exit';"
              f"$t=New-ScheduledTaskTrigger -Once -At '{when:%Y-%m-%dT%H:%M:%S}';"
              "$s=New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;"
              f"Register-ScheduledTask -TaskName '{WAKE_TASK}' -Description 'my-skills util-chrome-profiles: wake PC for scheduled resume'"
              " -Action $a -Trigger $t -Settings $s -Force | Out-Null")
    else:
        ps = f"Unregister-ScheduledTask -TaskName '{WAKE_TASK}' -Confirm:$false -ErrorAction SilentlyContinue"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def run_in_background(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def user_idle_seconds() -> float:
    """사람이 마지막으로 키보드·마우스를 쓴 뒤 지난 초. 매니저가 스스로 누른 키(일괄 입력·주소 넣기)는 빼고 센다 —
    전에는 우리 키 때문에 '쓰는 중'으로 잡혀 자동 누르기를 건너뛰거나, 반대로 판단이 흐려졌음(ISSUE-063)."""
    now = _now_tick()
    tick = _last_input_tick()
    if tick is None:
        return 0.0
    if not _is_ours(tick):
        return _ms_between(tick, now) / 1000.0
    user = _INJECT["user_tick"]
    return _ms_between(user, now) / 1000.0 if user is not None else 3600.0


RESTORE_TITLES = ("페이지를 복원하시겠습니까?", "Restore pages?")   # Chrome·Edge 비정상 종료 뒤 뜨는 작은 창(ISSUE-047)
RESTORE_BUTTONS = ("복구", "복원", "Restore")
RESTORE_MIN_AGE = 2.5   # 작은 창이 뜬 뒤 이만큼 지나서 누름 — 막 뜬 창의 단추는 Chrome 이 무시하는데 Invoke 는 성공으로 돌아옴(12-15 164, ISSUE-108)
RESTORE_VERIFY = 8      # 누른 뒤 이만큼 지나도 작은 창이 있고 탭 수가 그대로면 안 먹은 것 → 다시 누름(탭이 늘었으면 안 누름 — ISSUE-060)


def tab_count(hwnd: int) -> int | None:
    try:
        return len(browser_tabs(hwnd))
    except Exception:
        return None


def not_reached_reason(hwnd: int, entered: bool) -> str:
    """claude.ai 로 못 갔을 때 까닭. '로그인 안 됨'은 로그인 화면을 실제로 봤을 때만 — 새 탭·복원 작은 창·창을 앞으로
    못 가져온 것을 로그인 문제로 적어 작업반장이 멀쩡한 계정을 건너뛰었음(12-15 164, ISSUE-108)."""
    url = page_url(hwnd) or ""
    if re.search(r"claude\.ai/(login|logout|magic-link)", url):
        return "claude.ai 로그인 화면이 뜸 — 이 프로필은 로그인이 필요함"
    if not entered:
        return "claude.ai 로 못 감 — 주소창 조작 실패(창을 앞으로 못 가져옴·사람이 키보드·마우스를 쓰는 중 등), 로그인 문제 아님 · 글은 안 넣음, 잠시 뒤 다시"
    return f"claude.ai 가 20초 안에 안 뜸({url[:40] or '빈 주소'}) — 로그인 문제로 단정 못 함 · 글은 안 넣음, 잠시 뒤 다시"


def restore_bubbles() -> dict[int, int]:
    """'페이지를 복원하시겠습니까?' 창들 → {딸린 브라우저 창: 그 작은 창}. 창 제목만 보므로 가볍다."""
    found: dict[int, int] = {}

    def cb(h, _):
        try:
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h).strip() in RESTORE_TITLES:
                owner = win32gui.GetWindow(h, win32con.GW_OWNER)
                if owner:
                    found[owner] = h
        except Exception:
            pass
        return True
    win32gui.EnumWindows(cb, None)
    return found


def click_restore(bubble: int) -> bool:
    """작은 창의 '복구' 단추를 누른다(UIA Invoke). 누르면 Chrome 이 그 창을 앞으로 가져오므로 쓰던 창을 되돌린다."""
    auto, _ = _uia()
    previous = win32gui.GetForegroundWindow()
    try:
        root = auto.ControlFromHandle(bubble)
        for name in RESTORE_BUTTONS:
            button = root.ButtonControl(Name=name, searchDepth=10)
            if button.Exists(0, 0):
                button.GetInvokePattern().Invoke()
                return True
        return False
    finally:
        keep_foreground(previous)


def switch_to_claude_tab(hwnd: int) -> bool:
    """보이는 탭이 claude.ai 가 아니면 그 창의 첫 Claude 탭을 고른다(되돌리지 않음 — 복원 뒤 최근 대화로 갈 때)."""
    if "claude.ai" in (page_url(hwnd) or ""):
        return True
    try:
        tab = next((t for t in browser_tabs(hwnd) if is_claude_title(t.get("name")) and t.get("control")), None)
    except Exception:
        return False
    if not tab:
        return False
    previous = win32gui.GetForegroundWindow()
    try:
        tab["control"].GetSelectionItemPattern().Select()
        time.sleep(0.6)
    except Exception:
        return False
    finally:
        keep_foreground(previous)
    return "claude.ai" in (page_url(hwnd) or "")


def has_claude_tab(hwnd: int) -> bool:
    if "claude.ai" in (page_url(hwnd) or ""):
        return True
    try:
        return any(is_claude_title(t.get("name")) for t in browser_tabs(hwnd))
    except Exception:
        return False


FRONT_AFTER = 60   # 초: 일 그룹 창에서 Claude 아닌 탭이 이만큼(창을 안 쓰는 동안) 앞에 있으면 Claude 탭을 앞으로(ISSUE-051)
LOCAL_PAGE = re.compile(r"^((https?://)?(127\.0\.0\.1|localhost)(:\d+)?(/|$)|file:)", re.I)
# 현황판 등 이 PC 페이지(주소창은 http:// 를 뗌)·내 PC 파일(file:// — 띄워 둔 수업 자료 등)은 안 바꿈(ISSUE-113)


def bring_claude_tab_front(hwnd: int) -> str | None:
    """보이는 탭이 claude.ai 가 아니면 그 창의 첫 Claude 탭을 골라 **앞에 둔다(되돌리지 않음)**, 쓰던 창은 되돌린다.
    골라서 claude.ai 가 보이면 그 탭 이름, 아니면 None."""
    tabs = browser_tabs(hwnd)
    tab = next((t for t in tabs if is_claude_title(t.get("name")) and not t.get("selected") and t.get("control")), None)
    if not tab:
        return None
    previous = win32gui.GetForegroundWindow()
    try:
        tab["control"].GetSelectionItemPattern().Select()
        time.sleep(0.4)
    finally:
        keep_foreground(previous)
    return (tab.get("name") or "").strip() if "claude.ai" in (page_url(hwnd) or "") else None


def front_due(since: dict[int, float], hwnd: int, url: str, page_kind: str, foreground: bool, now: float) -> bool:
    """Claude 탭을 앞으로 할 때인지. since 는 '앞 탭이 Claude 가 아니고 창을 안 쓰기 시작한 때'를 창마다 기억(고침)."""
    if page_kind != "other" or LOCAL_PAGE.match(url or ""):
        since.pop(hwnd, None)
        return False
    if foreground:   # 쓰는 창은 그대로 — 손을 뗀 때부터 센다
        since[hwnd] = now
        return False
    return now - since.setdefault(hwnd, now) >= FRONT_AFTER


def keep_foreground(previous: int) -> None:
    """탭 Select·단추 Invoke 는 Chrome 이 그 창을 앞으로 가져온다(시험으로 확인) → 쓰던 창을 다시 앞으로."""
    try:
        if previous and win32gui.IsWindow(previous) and win32gui.GetForegroundWindow() != previous:
            activate(previous)
    except Exception:
        pass


def run_in_claude_tab(hwnd: int, fn, need: tuple[str, ...] = ("claude.ai/chat/",)) -> tuple[bool, str]:
    """지금 보이는 탭이 need 주소가 아니면 그 창의 Claude 탭으로 잠깐 바꿔 fn() 을 하고 원래 탭·쓰던 창으로 되돌린다
    (교사 요청 2026-12-02 — 현황판을 그 창에 띄워 두었을 때 등). 사용자가 쉬고 있는지는 부르는 쪽이 먼저 본다.
    fn 은 (성공, 오류) 를 돌려준다."""
    if any(n in (page_url(hwnd) or "") for n in need):
        return fn()
    try:
        tabs = browser_tabs(hwnd)
    except Exception as exc:
        return False, f"탭을 읽지 못함({type(exc).__name__})"
    selected = next((t for t in tabs if t.get("selected") and t.get("control")), None)
    cands = [t for t in tabs if is_claude_title(t.get("name")) and not t.get("selected") and t.get("control")]
    if not cands:
        return False, "이 창에 Claude 대화 탭이 없음"
    previous = win32gui.GetForegroundWindow()
    try:
        for tab in cands:
            tab["control"].GetSelectionItemPattern().Select()
            time.sleep(0.6)
            if any(n in (page_url(hwnd) or "") for n in need):
                return fn()
        return False, "Claude 탭은 있지만 대화 화면인 탭이 없음"
    finally:
        if selected:   # 원래 보던 탭으로
            try:
                selected["control"].GetSelectionItemPattern().Select()
                time.sleep(0.2)
            except Exception:
                pass
        keep_foreground(previous)


def _read_bg_claude_tab(hwnd: int, read_replies: bool = True,
                        auto_click_names: list[str] | None = None,
                        settled: dict[int, str] | None = None) -> tuple[str | None, dict | None, str | None, str | None]:
    """현재 앞 창은 건드리지 않고, 뒤쪽 창의 Claude 탭을 잠깐 골라 읽고 원래 탭으로 돌아온다.
    탭을 고르면 Chrome 이 그 창을 앞으로 가져와 화면이 한 번 왔다갔다한다 → settled(창 → 다 읽은 탭의 대화 이름)를
    주면, 답이 끝난 것을 이미 읽은 같은 탭은 다시 고르지 않는다(ISSUE-113). 그 창을 쓰거나 탭 이름이 바뀌면 다시 읽음."""
    try:
        tabs = browser_tabs(hwnd)
    except Exception as exc:
        diag_log.record_event("background_tab_check", component="text_scanner", result="failed",
                              phase="list_tabs", error_type=type(exc).__name__)
        return None, None, None, None
    selected = next((t for t in tabs if t.get("selected") and t.get("control")), None)
    claude = next((t for t in tabs if is_claude_title(t.get("name")) and not t.get("selected") and t.get("control")), None)
    claude_count = sum(1 for tab in tabs if is_claude_title(tab.get("name")))
    if not claude:
        diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                              reason="no_inactive_claude_tab", tab_count=len(tabs), claude_tab_count=claude_count)
        return None, None, None, None
    tab_name = (claude.get("name") or "").strip()
    tab_key = chat_title_from_window(tab_name)   # 탭 이름 끝 '메모리 사용량 …' 같은 덧붙임은 뺀 대화 이름
    if settled is not None and settled.get(hwnd) == tab_key:
        diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                              reason="settled", tab_count=len(tabs), claude_tab_count=claude_count)
        return None, None, tab_name, None
    if user_idle_seconds() < TYPING_IDLE:
        diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                              reason="user_typing", tab_count=len(tabs), claude_tab_count=claude_count)
        return None, None, tab_name, None
    previous = win32gui.GetForegroundWindow()   # 끝나면 이 창을 다시 앞으로
    if is_foreground_window(hwnd):
        # 사용자가 만지는 창은 탭 선택을 바꾸지 않는다.
        diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                              reason="target_window_foreground", tab_count=len(tabs), claude_tab_count=claude_count)
        return None, None, tab_name, None
    # 잠금은 현재 포그라운드 프로세스에만 효과가 있을 수 있다. 아래 전후 확인도 함께 둔다.
    _user32.LockSetForegroundWindow(_LSFW_LOCK)
    text, chat, clicked = None, None, None
    phase = "select_tab"
    started = time.perf_counter()
    try:
        if is_foreground_window(hwnd):
            diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                                  reason="target_window_became_foreground")
            return None, None, tab_name, None
        claude["control"].GetSelectionItemPattern().Select()
        time.sleep(0.25)
        # 탭을 고르면 Chrome 이 이 창을 앞으로 가져온다(우리 때문) → 쓰던 창을 바로 되돌린다.
        # 사용자가 이 창을 쓰기 시작했는지는 '앞에 있나'가 아니라 그사이 입력이 있었나로 본다.
        keep_foreground(previous)
        phase = "page_text"
        if user_idle_seconds() < 0.6:
            diag_log.record_event("background_tab_check", component="text_scanner", result="skipped",
                                  reason="user_input_during_peek")
            return None, None, tab_name, None
        try:
            text = page_text(hwnd)
        except Exception as exc:
            diag_log.record_event("background_tab_read_error", component="text_scanner",
                                  phase="page_text", error_type=type(exc).__name__)
            text = None
        if read_replies:
            phase = "replies"
            try:
                chat = read_messages(hwnd)
            except Exception as exc:
                diag_log.record_event("background_tab_read_error", component="text_scanner",
                                      phase="replies", error_type=type(exc).__name__)
                chat = None
        clicked = None
        if auto_click_names:
            if user_idle_seconds() < TYPING_IDLE:
                diag_log.record_event("auto_click_skipped", component="text_scanner", reason="user_typing")
            else:
                try:
                    clicked = auto_click_once(hwnd, auto_click_names)
                    if clicked:   # 누르면 그 창이 앞으로 온다 → 쓰던 창을 되돌린다
                        time.sleep(0.3)
                        keep_foreground(previous)
                except Exception as exc:
                    diag_log.record_event("auto_click_error", component="text_scanner",
                                          error_type=type(exc).__name__)
    except Exception as exc:
        diag_log.record_event("background_tab_read_error", component="text_scanner",
                              phase=phase, error_type=type(exc).__name__)
    finally:
        # 탭을 고르면 Chrome 이 이 창을 앞으로 가져오므로, 먼저 쓰던 창을 앞으로 되돌린 뒤 원래 탭으로 복귀한다.
        # (되돌리기 전에 '이 창이 앞에 있다'로 보면 사용자가 만지는 줄 알고 탭 복귀를 건너뛰게 됨 — 2026-11-30 확인)
        keep_foreground(previous)
        if selected and not is_foreground_window(hwnd):
            try:
                selected["control"].GetSelectionItemPattern().Select()
                time.sleep(0.15)
                keep_foreground(previous)
            except Exception as exc:
                diag_log.record_event("background_tab_restore_error", component="text_scanner",
                                      error_type=type(exc).__name__)
        elif selected:
            diag_log.record_event("background_tab_restore_skipped", component="text_scanner",
                                  reason="target_window_became_foreground")
        _user32.LockSetForegroundWindow(_LSFW_UNLOCK)
    if settled is not None:
        # 답이 끝났고(답하는 중 아님) 제대로 그려진 읽기면 기억 — 다음부터 이 탭은 고르지 않는다.
        # 누른 단추가 있거나 가려져 빈 읽기(unpainted)면 다음에 다시 본다.
        if chat is not None and not chat.get("streaming") and not unpainted_chat(chat) and not clicked:
            settled[hwnd] = tab_key
        else:
            settled.pop(hwnd, None)
    diag_log.record_event(
        "background_tab_read", component="text_scanner",
        result="read" if text is not None or chat is not None else "empty",
        text_chars=len(text or ""), message_count=len(chat.get("messages", [])) if chat else 0,
        streaming=bool(chat.get("streaming")) if chat else False,
        elapsed_ms=max(0, int((time.perf_counter() - started) * 1000)),
    )
    return text, chat, tab_name, clicked


def read_bg_claude_tab(hwnd: int, read_replies: bool = True) -> tuple[str | None, dict | None, str | None]:
    """기존 도구·호출자 호환용: 뒤쪽 Claude 탭을 읽고 글·대화·탭 이름을 돌려준다."""
    text, chat, tab_name, _clicked = _read_bg_claude_tab(hwnd, read_replies)
    return text, chat, tab_name


# ───── 모든 프로필 어둡게(ISSUE-076) ─────
# Preferences 파일만 고치면 켤 때 계정 동기화가 되돌린다(browser.theme.color_scheme2 2→0, 2026-12-08 시험).
# 그래서 설정 > 디자인 > 모드 칸을 UI 자동화로 바꾼다 — 그러면 동기화로 다른 PC 의 같은 계정도 따라간다.
APPEARANCE_URL = "chrome://settings/appearance"   # 명령줄 주소로는 chrome:// 가 막혀 새 탭만 열린다 → 주소창에 넣는다
DARK_NAMES = ("어둡게", "dark", "다크")


def pref_color_scheme(pref_path: Path) -> int | None:
    """프로필 Preferences 의 '모드'(0 기기, 1 밝게, 2 어둡게). 값이 없으면 0, 못 읽으면 None."""
    try:
        data = json.loads(pref_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    theme = ((data.get("browser") or {}).get("theme") or {}) if isinstance(data, dict) else {}
    value = theme.get("color_scheme2") if isinstance(theme, dict) else None
    return value if isinstance(value, int) else 0


def dark_pending(profile_info: dict[str, dict]) -> list[str]:
    """아직 '어둡게'가 아닌 Chrome 프로필 키(Edge 는 설정 화면이 달라 뺀다)."""
    return [key for key, info in profile_info.items()
            if not info["browser"]["prefix"]
            and pref_color_scheme(info["browser"]["user_data"] / info["folder"] / "Preferences") != 2]


def _mode_combo(hwnd: int, wait: float = 0.5):
    auto, _client = _uia()
    combo = auto.ControlFromHandle(hwnd).ComboBoxControl(AutomationId="colorSchemeModeSelect", searchDepth=30)
    return combo if combo.Exists(wait, 0.25) else None


def _is_dark_value(combo) -> bool:
    try:
        return combo.GetValuePattern().Value.strip().casefold() in DARK_NAMES
    except Exception:
        return False


def select_dark_mode(hwnd: int) -> bool:
    """설정 > 디자인 화면이 열린 창에서 '모드'를 '어둡게'로(키보드·포커스 없이 UI 자동화만)."""
    combo = _mode_combo(hwnd)
    if combo is None:
        return False
    if _is_dark_value(combo):
        return True
    expand = combo.GetExpandCollapsePattern()
    expand.Expand()
    time.sleep(0.4)
    try:
        items = [item for lst in combo.GetChildren() for item in lst.GetChildren()]
        target = next((i for i in items if (i.Name or "").strip().casefold() in DARK_NAMES), None)
        if target is None:
            return False
        target.GetSelectionItemPattern().Select()
    finally:
        try:
            expand.Collapse()
        except Exception:
            pass
    time.sleep(0.5)
    return _is_dark_value(combo)


def make_profile_dark(exe: str, folder: str, aumids: set[str], wait: float = 12.0) -> str:
    """그 프로필에 새 창을 하나 열어 '어둡게'로 바꾸고 그 창을 닫는다. 쓰던 창·탭은 건드리지 않는다.
    꺼져 있던 프로필이 지난 창을 되살려 열었으면 그것도 닫아 원래대로(꺼진 채) 둔다. 'ok' 또는 실패 까닭."""
    def mine() -> list[int]:
        return [h for h in chrome_windows() if window_aumid(h) in aumids]

    before = set(mine())
    subprocess.Popen([exe, f"--profile-directory={folder}", "--new-window"])
    new: list[int] = []
    end = time.time() + wait
    while time.time() < end and not new:
        time.sleep(0.5)
        new = [h for h in mine() if h not in before]
    if not new:
        return "새 창이 열리지 않음"
    time.sleep(1.0)   # 꺼져 있던 프로필은 되살린 창이 조금 늦게 뜬다
    new = [h for h in mine() if h not in before]
    fg = win32gui.GetForegroundWindow()
    target = fg if fg in new else new[-1]
    try:
        if not navigate(target, APPEARANCE_URL, ready=lambda: _mode_combo(target, 0.3) is not None, timeout=10):
            return "설정 화면을 열지 못함(그새 다른 창을 눌렀거나 입력 중)"
        return "ok" if select_dark_mode(target) else "'모드' 칸을 바꾸지 못함"
    finally:
        close_window(target)
        if not before:
            time.sleep(0.8)
            for h in new:
                if h != target:
                    close_window(h)


class DarkModeWorker(QObject):
    """프로필을 하나씩 '어둡게'로(다른 스레드, 화면이 멈추지 않게). jobs: [(키, exe, 폴더, 앱 ID 들)]"""
    progress = Signal(str)
    done = Signal(object)   # {키: 'ok' 또는 실패 까닭}

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self, jobs: list[tuple[str, str, str, set[str]]]) -> None:
        if self.busy or not jobs:
            return
        self.busy = True
        threading.Thread(target=self._run, args=(list(jobs),), daemon=True).start()

    def _run(self, jobs) -> None:
        results: dict[str, str] = {}
        saved_clip = get_clipboard()   # navigate 가 클립보드에 주소를 넣는다
        try:
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                for i, (key, exe, folder, aumids) in enumerate(jobs, 1):
                    self.progress.emit(f"🌙 어둡게 바꾸는 중 {i}/{len(jobs)} — 끝날 때까지 키보드·마우스를 잠시 쉬어 주세요")
                    end = time.time() + 30   # 치는 중이면 잠깐 기다린다
                    while user_idle_seconds() < TYPING_IDLE and time.time() < end:
                        time.sleep(0.5)
                    try:
                        results[key] = make_profile_dark(exe, folder, aumids)
                    except Exception as exc:
                        results[key] = f"오류 {type(exc).__name__}"
        finally:
            if saved_clip is not None:
                try:
                    set_clipboard(saved_clip)
                except Exception:
                    pass
            self.busy = False
            self.done.emit(results)


NEW_PROFILE = Path(__file__).with_name("new_profile.py")


def startup_pending(infos: dict, url: str) -> list[str]:
    """시작 페이지에 url 이 없는 Chrome 프로필 폴더. 값은 Secure Preferences(보호된 설정)라 파일을 고쳐도
    Chrome 이 되돌린다 — 넣기는 new_profile.py --folder 가 설정 화면에서 한다(ISSUE-135)."""
    import new_profile
    out = []
    for key, info in infos.items():
        if key.startswith("edge:") or not info.get("folder"):
            continue
        have = new_profile.startup_urls(info["folder"], info["browser"]["user_data"])
        if have is None or url not in have:
            out.append(info["folder"])
    return out


def calc_quota_resume(service: str, now_dt: datetime | None = None) -> datetime:
    """서비스별 사용량 갱신 시각(코덱스 1개월, 안티그래비티 1주일)."""
    base = now_dt or datetime.now()
    if service == "codex":
        year, month = base.year, base.month + 1
        if month > 12:
            year += 1
            month = 1
        day = min(base.day, calendar.monthrange(year, month)[1])
        return base.replace(year=year, month=month, day=day)
    if service == "antigravity":
        return base + timedelta(days=7)
    raise ValueError(service)


def _lap(parts: dict, name: str, since: float) -> float:
    """parts[name] 에 since 부터 지금까지 ms 를 더하고 지금 시각을 돌려준다(느린 단계 재기)."""
    now = time.perf_counter()
    parts[name] = parts.get(name, 0.0) + (now - since) * 1000.0
    return now


def agy_login_pause_target(cur_pause_iso: str | None, left: dict | None,
                           now_dt: datetime | None = None) -> datetime | None:
    """안티그래비티 로그인 완료 화면을 봤을 때 '다 씀'으로 적을 갱신 시각, 적지 않을 거면 None(ISSUE-181).
    - 이미 다 씀 표시가 살아 있으면 None(그대로 둠).
    - util-ai-delegate 가 읽은 남은 양(quota_left)이 있고 다시 차는 날이 앞이면: 남은 % 가 0 이면 그 날로,
      남아 있으면 None — 덜 쓴 계정에 들어간 것뿐인데 '지금부터 7일'로 덮어써 날짜를 바꿨음(12-22 169 신고).
    - 아무 기록이 없을 때만 옛 짐작(지금부터 7일)."""
    base = now_dt or datetime.now()
    if quota_pause_text(cur_pause_iso, base):
        return None
    if isinstance(left, dict):
        try:
            resets = datetime.fromisoformat(str(left.get("resets")))
        except ValueError:
            resets = None
        if resets and resets > base:
            pct = left.get("left")
            return resets if isinstance(pct, (int, float)) and pct <= 0 else None
    return calc_quota_resume("antigravity", base)


def quota_pause_text(resume_iso: str | None, now_dt: datetime | None = None) -> tuple[str, str] | None:
    """갱신 시각 문자열을 (셀 표시 '⏸ MM/DD HH시', 툴팁) 로 변환. 만료되었으면 None."""
    if not resume_iso:
        return None
    try:
        resume = datetime.fromisoformat(resume_iso)
    except ValueError:
        return None
    base = now_dt or datetime.now()
    secs = (resume - base).total_seconds()
    if secs <= 0:
        return None
    days, rem = divmod(int(secs), 86400)
    hours = rem // 3600
    remain = f"{days}일 {hours}시간 남음" if days >= 1 else f"{fmt_long(secs)} 남음"
    return f"⏸ {resume:%m/%d %H시}", f"{resume:%Y-%m-%d %H:%M} 갱신 예정 ({remain})"


def antigravity_cell(qinfo: tuple[str, str] | None, left: dict | None,
                     now_dt: datetime | None = None) -> tuple[str, str] | None:
    """안티그래비티 칸: 다 씀/남음 표시 + 다시 차는 날짜(교사 12-12). left 는 util-ai-delegate 가 쓸 때마다 적는
    config 'quota_left' 값 {"left": 남은 %, "resets": 다시 차는 시각}. 둘 다 없거나 지난 값이면 None."""
    base = now_dt or datetime.now()
    if qinfo:
        return qinfo[0], "다 씀 · " + qinfo[1]
    if not isinstance(left, dict):
        return None
    try:
        resets = datetime.fromisoformat(str(left.get("resets")))
    except ValueError:
        return None
    if resets <= base:
        return None
    pct = left.get("left")
    tip = f"안티그래비티 남은 {pct}%" if isinstance(pct, (int, float)) else "안티그래비티 남음"
    return f"▶ {resets:%m/%d %H시}", f"{tip} · {resets:%Y-%m-%d %H:%M} 다시 참 (util-ai-delegate 가 쓸 때마다 최신화)"


# 안티그래비티 칸 앞 작은 네모(교사 12-12): 회색 ⏸ = 다 씀, 파랑 ▶ = 남음. 칸 바탕은 그대로 — 바탕을 칠하면 보기 싫음.
# 글자 '⏸' 는 Windows 가 파란 그림 문자로 그려 색을 못 바꾸므로 직접 그린 아이콘을 쓴다.
_AG_ICONS: dict[str, QIcon] = {}


def ag_icon(mark: str) -> QIcon:
    if mark not in _AG_ICONS:
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#8b929b" if mark == "⏸" else "#2f7de1"))
        p.drawRoundedRect(1, 1, 14, 14, 3, 3)
        p.setBrush(QColor("white"))
        if mark == "⏸":
            p.drawRect(5, 4, 2, 8)
            p.drawRect(9, 4, 2, 8)
        else:
            p.drawPolygon([QPoint(6, 4), QPoint(6, 12), QPoint(12, 8)])
        p.end()
        _AG_ICONS[mark] = QIcon(pm)
    return _AG_ICONS[mark]


def parse_quota_resume(text: str, now_dt: datetime | None = None) -> datetime | None:
    """'2026-12-06 14:00', '12/06 14시', '12/06', '3일 후', '5시간 후' 등을 datetime 으로 해석."""
    s = (text or "").strip()
    if not s:
        return None
    base = (now_dt or datetime.now()).replace(second=0, microsecond=0)
    m = re.fullmatch(r"(\d+)\s*일\s*(?:후|뒤)?", s)
    if m:
        return base + timedelta(days=int(m.group(1)))
    m = re.fullmatch(r"(\d+)\s*시간\s*(?:후|뒤)?", s)
    if m:
        return base + timedelta(hours=int(m.group(1)))
    m = re.fullmatch(r"(?:(\d{4})[./-])?(\d{1,2})[./-](\d{1,2})(?:\s+(\d{1,2})(?::(\d{1,2})|시(?:\s*(\d{1,2})분?)?)?)?", s)
    if not m:
        return None
    yr = int(m.group(1)) if m.group(1) else base.year
    mo, dy = int(m.group(2)), int(m.group(3))
    hr = int(m.group(4)) if m.group(4) is not None else base.hour
    if m.group(4) is not None:
        mi = int(m.group(5) or m.group(6) or 0)
    else:
        mi = base.minute
    try:
        dt = datetime(yr, mo, dy, hr, mi)
    except ValueError:
        return None
    if not m.group(1) and dt <= base:
        try:
            dt = dt.replace(year=yr + 1)
        except ValueError:
            return None
    return dt


def is_antigravity_auth_url(url: str | None) -> bool:
    """안티그래비티 로그인 완료 페이지 주소인지 여부."""
    return bool(url and "antigravity.google/auth-success" in url.lower())


def delegate_tracked_agy_emails() -> set[str]:
    """util-ai-delegate 가 `agy usage` 로 실제 사용량을 읽어 이 칸을 맞추는 안티그래비티 계정(이 PC).
    이런 계정은 '로그인 페이지를 봤으니 다 씀' 짐작을 하지 않는다 — 로그인만 하고 안 쓴 계정을 다 씀으로 적었음(12-12, 176)."""
    try:
        state = json.loads((data_dir("util-ai-delegate", create=False) / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    entries = state.get("agy") if isinstance(state, dict) else None
    return {str(e.get("email", "")).lower() for e in (entries or {}).values()
            if isinstance(e, dict) and e.get("email") and e.get("status") != "login"}


WORKER_COL = 2   # 작업자 · 작업 · 상태
WORK_COL = WORKER_COL
WORKER_NAME = re.compile(r"^\s*\[([^\]\s]{2,60})\]")   # 프로젝트 지침 첫 줄 '[claude-web-163] ← …'
REPO_KEYWORDS = ["막힘", "PR 올림", "합칠 준비", "합쳐짐", "그만둠", "이어서", "시작"]
WORK_STATUS = Path(__file__).resolve().parents[2] / "tools" / "work_status.py"


def worker_name_in(text: str) -> str | None:
    m = WORKER_NAME.match(text or "")
    return m.group(1) if m else None


def worker_name_from_page(text: str) -> str | None:
    """프로젝트 페이지 글에서 오른쪽 '지침' 카드 미리보기 첫 줄의 [이름]."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for i, line in enumerate(lines[:-1]):
        if line == "지침":
            return worker_name_in(lines[i + 1])
    return None


def parse_worklog(md: str) -> dict[str, str]:
    """work_status.py --md 의 '작업자 일지 마지막 줄' → {작업자 이름: 마지막 줄}."""
    out: dict[str, str] = {}
    parts = md.split("**작업자 일지 마지막 줄", 1)
    if len(parts) < 2:
        return out
    for line in parts[1].splitlines()[1:]:
        line = line.strip()
        if line.startswith("**"):
            break
        m = re.match(r"^- (.+?):\s+(.*)$", line)
        if m:
            name, text = m.group(1).strip(), m.group(2).strip()
            if text.startswith(name + ":"):
                text = text[len(name) + 1:].strip()
            out[name] = text
    return out


def short_repo(text: str) -> str:
    """'2026-11-29 21:41 T118 PR 올림 — …' → 'PR 올림 21:41'(오늘이 아니면 날짜도)."""
    keyword = next((k for k in REPO_KEYWORDS if k in text), "")
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:\s+(\d{2}):(\d{2}))?", text)
    when = ""
    if m:
        day = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        clock = f"{m.group(4)}:{m.group(5)}" if m.group(4) else ""
        when = clock if day == time.strftime("%Y-%m-%d") and clock else f"{m.group(2)}-{m.group(3)} {clock}".strip()
    return " ".join(t for t in (keyword or "일지", when) if t)


def repo_recent(line: str, hours: float = 12) -> bool:
    """일지 줄의 날짜·시각이 hours 시간 안인지(시각이 없으면 그날 안)."""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:\s+(\d{2}):(\d{2}))?", line or "")
    if not m:
        return False
    when = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 23), int(m.group(5) or 59))
    return 0 <= (datetime.now() - when).total_seconds() <= hours * 3600


REC_LABEL = {"continue": "이어서", "new": "새로", "look": "판단", "wait": "기다림"}
DONE_WORDS = ("PR 올림", "그만둠", "합쳐짐")   # 일 하나가 끝났다는 일지 → 새 채팅으로 다음 일


def repo_blocked(line: str) -> str:
    """작업자 마지막 일지 줄이 '막힘'(WORKER_GUIDE: 막히면 일지에 `막힘 — 무엇이, 해 본 것, 필요한 것`)이면
    그 까닭(앞 날짜·번호 뗀 120자), 아니면 ''. '막힘 풀림'처럼 푼 줄은 아님. 막힘은 이어받지 않으니 시각 제한 없음."""
    m = re.search(r"막힘(?!\s*(?:풀|해결))", line or "")
    if not m:
        return ""
    why = line[m.end():].lstrip(" —-:·")
    return " ".join(why.split())[:120] or "까닭 안 적음"


class RepoStatusReader(QObject):
    """work_status.py 를 다른 스레드에서 돌려 작업자별 마지막 일지를 알려 준다(인터넷으로 받지는 않음 — 지금 폴더 기준)."""
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self) -> None:
        if self.busy or not WORK_STATUS.is_file():
            return
        self.busy = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        result: dict[str, str] = {}
        try:
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            exe = Path(sys.executable)
            if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
                exe = exe.with_name("python.exe")
            out = subprocess.run([str(exe), str(WORK_STATUS), "--md"], capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=120, cwd=str(WORK_STATUS.parents[1]), env=env,
                                 creationflags=0x08000000)   # CREATE_NO_WINDOW
            result = parse_worklog(out.stdout or "")
        except Exception:
            pass
        finally:
            self.busy = False
            self.done.emit(result)


REPOS_ROOT = Path(__file__).resolve().parents[3]   # my-skills 가 놓인 폴더 — 그룹 저장소의 상대 경로 기준
MY_SKILLS_REPO = Path(__file__).resolve().parents[2]   # 기본 실행 저장소(my-skills)


def group_repo_path(text: str) -> Path:
    """그룹에 연결한 저장소 경로: 'HomePage' 처럼 이름만 적으면 my-skills 옆 폴더(PC 마다 위치가 달라도 같은 값).
    PC 마다 폴더가 다르면 ';' 로 후보를 여러 개 — 이 PC 에 git 저장소가 있는 첫 후보, 없으면 첫 후보(ISSUE-090)."""
    paths = []
    for part in text.split(";"):
        part = part.strip().strip('"')
        if part:
            p = Path(os.path.expandvars(part))
            paths.append(p if p.is_absolute() else REPOS_ROOT / p)
    if not paths:
        return REPOS_ROOT / text.strip()
    return next((p for p in paths if (p / ".git").exists()), paths[0])


SHELL_HOTKEYS = 9   # 단축키는 Ctrl+Alt+1~9 까지. 폴더는 더 많아도 되고, 10번째부터는 메뉴에서만 연다


def resolve_shell_folder(text: str) -> str:
    """명령 창 폴더를 이 PC 의 실제 폴더로(없으면 ''). 설정은 두 PC 가 같이 쓰므로 이름만·%USERPROFILE%·다른 PC 의
    사용자 폴더(C:/Users/<다른 이름>/…)로 적힌 것도 이 PC 자리로 바꿔 찾는다. ';' 로 후보 여러 개(ISSUE-189)."""
    for part in str(text or "").split(";"):
        part = part.strip().strip('"')
        if not part:
            continue
        p = Path(os.path.expandvars(part))
        tries = [p if p.is_absolute() else REPOS_ROOT / p]
        other = re.match(r"^[A-Za-z]:[\\/]Users[\\/][^\\/]+[\\/](.+)$", str(p))
        if other:
            tries.append(Path.home() / other.group(1))
            repo = re.match(r"^(?:.*[\\/])?(?:GitHub|repos)[\\/](.+)$", other.group(1), re.I)
            if repo:
                tries.append(REPOS_ROOT / repo.group(1))
        for t in tries:
            if t.is_dir():
                return str(t)
    return ""


def portable_shell_folder(folder: str) -> str:
    """고른 폴더를 다른 PC 에서도 통하는 꼴로: 저장소 모음 아래면 이름만, 내 폴더 아래면 %USERPROFILE%\\…(ISSUE-189)."""
    text = str(folder or "").strip().strip('"')
    if not text or ";" in text or "%" in text or not Path(text).is_absolute():
        return text
    for root, head in ((REPOS_ROOT, ""), (Path.home(), "%USERPROFILE%\\")):
        try:
            rest = str(Path(text).relative_to(root))
        except ValueError:
            continue
        if rest != ".":
            return head + rest
    return text


def shell_folder_name(text: str) -> str:
    """메뉴·안내에 보일 짧은 이름(마지막 폴더 이름)."""
    here = resolve_shell_folder(text)
    first = next((p.strip() for p in str(text or "").split(";") if p.strip()), "")
    return Path(here or first).name


class ShellFolderEditor(QWidget):
    """명령 창 폴더 목록 — 개수 제한 없이 더하고 빼고, 앞 아홉은 단축키도 같이 바꾼다(ISSUE-189)."""
    def __init__(self, folders: list[str], hotkeys: dict, parent=None):
        super().__init__(parent)
        self.hotkeys = {f"shell_{i}": str(hotkeys.get(f"shell_{i}") or "") for i in range(1, SHELL_HOTKEYS + 1)}
        self.rows: list[dict] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.body = QVBoxLayout()
        lay.addLayout(self.body)
        self.add_btn = QPushButton("+ 폴더 더하기")
        self.add_btn.clicked.connect(lambda: self.add_row("", browse=True))
        lay.addWidget(self.add_btn)
        for folder in folders:
            self.add_row(folder)

    def add_row(self, folder: str, browse: bool = False) -> None:
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        no, key, edit = QLabel(), QLineEdit(), QLineEdit(str(folder or ""))
        key.setFixedWidth(110)
        key.setPlaceholderText("(끔)")
        edit.setMinimumWidth(300)
        find, drop = QPushButton("찾아보기…"), QPushButton("빼기")
        for w in (no, key, edit, find, drop):
            line.addWidget(w)
        row = {"box": box, "no": no, "key": key, "edit": edit}
        find.clicked.connect(lambda: self.browse(row))
        drop.clicked.connect(lambda: self.remove_row(row))
        edit.textChanged.connect(lambda: self.mark(row))
        self.keep_keys()
        self.rows.append(row)
        self.body.addWidget(box)
        self.renumber()
        self.mark(row)
        if browse:
            self.browse(row)
            if not edit.text().strip():   # 고르지 않고 닫으면 빈 줄을 남기지 않음
                self.remove_row(row)

    def browse(self, row: dict) -> None:
        start = resolve_shell_folder(row["edit"].text()) or str(REPOS_ROOT)
        chosen = QFileDialog.getExistingDirectory(self, "명령 창에서 열 폴더 고르기", start)
        if chosen:
            row["edit"].setText(portable_shell_folder(chosen))

    def remove_row(self, row: dict) -> None:
        self.keep_keys()
        self.rows.remove(row)
        self.body.removeWidget(row["box"])
        row["box"].hide()
        row["box"].deleteLater()
        self.renumber()

    def keep_keys(self) -> None:
        for i, row in enumerate(self.rows[:SHELL_HOTKEYS], start=1):
            self.hotkeys[f"shell_{i}"] = row["key"].text().strip()

    def renumber(self) -> None:
        for i, row in enumerate(self.rows, start=1):
            row["no"].setText(f"{i}")
            has_key = i <= SHELL_HOTKEYS
            row["key"].setEnabled(has_key)
            row["key"].setText(self.hotkeys[f"shell_{i}"] if has_key else "")
            if not has_key:
                row["key"].setPlaceholderText("(메뉴에서만)")

    @staticmethod
    def mark(row: dict) -> None:
        text = row["edit"].text().strip()
        here = resolve_shell_folder(text)
        row["edit"].setStyleSheet("color: #ff6b6b" if text and not here else "")
        row["edit"].setToolTip(here or ("이 PC 에는 없는 폴더입니다 — 찾아보기로 고르세요" if text else ""))

    def folders(self) -> list[str]:
        return [portable_shell_folder(r["edit"].text()) for r in self.rows if r["edit"].text().strip()]

    def hotkey_values(self) -> dict[str, str]:
        """단축키 칸 값 — 빈 폴더 줄은 건너뛰어 폴더 번호와 맞춘다."""
        self.keep_keys()
        out = dict(self.hotkeys)
        for i, row in enumerate([r for r in self.rows if r["edit"].text().strip()][:SHELL_HOTKEYS], start=1):
            out[f"shell_{i}"] = row["key"].text().strip()
        return out


class _CodeRunSignals(QObject):
    """코드 블록 CLI 실행 스레드 완료 신호(ISSUE-121)."""
    done = Signal(object)


class TaskBoardReader(QObject):
    """그룹에 연결한 저장소의 작업표(TASKS.md)를 다른 스레드에서 읽는다(ISSUE-046). {그룹: board}."""
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self, repos: dict[str, str]) -> None:
        if self.busy or not repos:
            return
        self.busy = True
        threading.Thread(target=self._run, args=(dict(repos),), daemon=True).start()

    def _run(self, repos: dict[str, str]) -> None:
        result: dict[str, dict] = {}
        boards: dict[Path, dict] = {}
        try:
            for group, text in repos.items():
                doc = task_board.gdoc_id(text)   # 구글 문서 작업표(투자 TASKS_작업판 등) — 서비스 계정으로 읽기
                path = f"gdoc:{doc}" if doc else group_repo_path(text)
                if path not in boards:   # 같은 저장소를 쓰는 그룹은 한 번만 읽기
                    boards[path] = task_board.read_gdoc_board(doc) if doc else task_board.read_board(path)
                result[group] = boards[path]
        except Exception as e:   # 읽기 실패로 매니저가 멈추지 않게
            result = {g: {"tasks": {}, "owners": {}, "error": f"읽기 실패: {e}"} for g in repos}
        finally:
            self.busy = False
            self.done.emit(result)


class TaskDoneWorker(QObject):
    """'완료로 적기'를 뒤 스레드에서 실행해 UI 를 막지 않는다(ISSUE-138)."""
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self, group: str, repo_label: str, repo_path: Path, tids: list[str], stamp: str,
              tasks_path: str = "", expected: dict[str, str] | None = None) -> bool:
        if self.busy:
            return False
        self.busy = True
        threading.Thread(
            target=self._run,
            args=(group, repo_label, Path(repo_path), list(tids), stamp, tasks_path, dict(expected or {})),
            daemon=True,
        ).start()
        return True

    def _run(self, group: str, repo_label: str, repo_path: Path, tids: list[str], stamp: str,
             tasks_path: str, expected: dict[str, str] | None = None) -> None:
        try:
            res = task_done.mark_done(repo_path, tids, stamp, tasks_path, expected=expected)
        except Exception as exc:
            res = {"done": [], "skipped": {}, "commit": "", "error": f"{type(exc).__name__}: {exc}"}
        finally:
            self.busy = False
        self.done.emit({
            "group": group,
            "repo_label": repo_label,
            "tids": tids,
            "result": res,
        })


class BackgroundCallSignals(QObject):
    finished = Signal(object)


class BackgroundCall(QRunnable):
    """화면과 무관한 느린 조회를 스레드풀에서 돌리고 결과만 Qt 신호로 돌려준다."""

    def __init__(self, fn):
        super().__init__()
        self.signals = BackgroundCallSignals()
        self.fn = fn

    def run(self):
        started = time.perf_counter()
        try:
            result = (True, self.fn(), None)
        except Exception as exc:
            result = (False, None, exc)
        self.signals.finished.emit((*result, (time.perf_counter() - started) * 1000.0))


class TextScanner(QObject):
    """창들의 페이지 글을 다른 스레드에서 읽어 {hwnd: 글} 로 알려 준다(화면이 멈추지 않게)."""
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.busy = False
        self.read_replies = True
        self.peek_bg_claude = False
        self.skip_peek: set[int] = set()        # 이미 일시 중지 시각이 잡혀 백그라운드 탭 전환이 불필요한 창
        self.auto_click: list[str] = []          # 비어 있으면 끔
        self.allow_level = "notify"              # 커넥터 권한 요청 — all·scope·notify(ISSUE-092·093)
        self.asked_allow: set[tuple[int, str]] = set()   # (창, 도구) — '직접 확인' 알림은 한 번만
        self.last_click: dict[int, float] = {}   # hwnd → 마지막으로 누른 때
        self.last_reload: dict[int, float] = {}  # hwnd → '최신 버전 아님' 새로고침을 누른 때(ISSUE-059)
        self.chat_projects: dict[int, tuple[str, str]] = {}  # hwnd → (대화 주소, 그 대화의 프로젝트) — 주소가 바뀔 때만 다시 읽음
        self.front_hwnds: set[int] = set()       # Claude 탭을 앞에 둘 창(일 그룹, ISSUE-051)
        self.other_since: dict[int, float] = {}  # 창 → Claude 아닌 탭이 앞에 있고 창을 안 쓰기 시작한 때
        self.peek_settled: dict[int, str] = {}   # 창 → 답이 끝난 걸 읽은 뒤쪽 Claude 탭의 대화 이름(다시 안 고름, ISSUE-113)
        self._allow_log_last: dict[tuple, float] = {}  # ISSUE-157: 창·도구별 10분 기록 간격
        self.window_names: dict[int, str] = {}  # 창 → 계정 이름(화면 스레드가 스캔 시작 때 넣음, ISSUE-183)
        self._allow_chat: dict[int, str] = {}  # 스캔 중 창의 현재 대화 주소(문구 미해석 진단 중복 제거)

    def _log_allow_diagnostic(self, hwnd: int, tool: str, reason: str, detail: str = "") -> None:
        """스캔 스레드의 권한 진단을 창·도구마다 10분에 한 번 기록한다(ISSUE-157)."""
        if reason != "쓰는 중이라 미룸":   # 로그는 10분 거르기라 실패 횟수는 그 앞에서 센다. 이름은 성공 기록과 같은 계정 이름(ISSUE-183)
            try:
                import failure_watch
                failure_watch.permission_failed(self.window_names.get(hwnd, ""), reason, detail)
            except Exception:
                pass
        key = (hwnd, tool)
        now = time.monotonic()
        if now - self._allow_log_last.get(key, 0.0) < 600:
            return
        self._allow_log_last[key] = now
        title = win32gui.GetWindowText(hwnd) or f"창 {hwnd}"
        label = _mask_email_short(title).strip()[:80]
        clean = _mask_email_short(" ".join(str(detail).splitlines())).strip()
        line = f"{label} — {clean}" if clean else label
        automation_log(f"권한 요청 — {reason} (ISSUE-157)", [line])

    @staticmethod
    def _permission_allow_buttons(hwnd: int) -> list[str]:
        """권한 요청의 '허용/Allow' 단추 이름만 최대 8개 읽는다."""
        auto, client = _uia()
        doc = auto.ControlFromHandle(hwnd).Element.FindFirst(4, client.CreatePropertyCondition(
            auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl))
        if not doc:
            return []
        cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
        found = doc.FindAll(4, cond)
        out = []
        for i in range(found.Length if found else 0):
            control = auto.Control.CreateControlFromElement(found.GetElement(i))
            try:
                if not control.IsEnabled or control.IsOffscreen:
                    continue
                name = str(getattr(control, "Name", "") or "").strip()
                if name and re.search(r"허용|allow", name, re.I) and name not in out:
                    out.append(name)
                    if len(out) == 8:
                        break
            except Exception:
                continue
        return out

    def try_allow(self, hwnd: int, text: str | None) -> tuple[str, str, str] | None:
        """커넥터 권한 요청이 보이면 단계(allow_level)대로 누른다(ISSUE-092·093) → (선택, 커넥터, 도구) 또는 None.
        '직접 확인'은 누르지 않고 (창, 도구)마다 한 번만 알린다. 사람이 그 창을 쓰는 중(앞 창 + 30초 안 입력)이면 미룬다."""
        prompt = permission_prompt(text)
        if not prompt:
            tail = (text or "")[-600:]
            if re.search(r"사용하려고|허용|Allow|wants to|권한", tail, re.I):
                try:
                    buttons = self._permission_allow_buttons(hwnd)
                except Exception:
                    buttons = []
                # '모든 쿠키 허용' 같은 쿠키 띠는 권한 요청이 아님 — '문구 못 읽음'으로 세면 오류처럼 보임(12-22 10:08, ISSUE-157)
                buttons = [b for b in buttons if not re.search(r"쿠키|cookie", b, re.I)]
                if buttons:
                    found = re.search(r"사용하려고|허용|Allow|wants to|권한", tail, re.I)
                    excerpt = tail[max(0, found.start() - 80):found.end() + 80][:160] if found else tail[-160:]
                    excerpt = _mask_email_short(excerpt)
                    conversation = self._allow_chat.get(hwnd) or excerpt
                    self._log_allow_diagnostic(hwnd, f"unparsed:{conversation}", "문구 못 읽음",
                                                f"{excerpt} | 단추: {', '.join(buttons)}")
            return None
        connector, tool = prompt
        choice = level_choice(self.allow_level, permission_choice(connector, tool))
        if connector == REPO_ADD and choice == "always":   # 저장소 추가 창엔 '항상 허용'이 없다 — '모두 허용'이어도 한 번 허용
            choice = "once"
        if choice == "ask":
            if (hwnd, tool) in self.asked_allow:
                return None
            self.asked_allow.add((hwnd, tool))
            return choice, connector, tool
        # 단추는 UIA Invoke 라 포커스·키 입력을 안 뺏는다 — 앞 창이면 바로, 뒤 창만 입력 중(3초)일 때 미룸(ISSUE-180, 12-22 신고 '182 항상 허용 못누름')
        if not is_foreground_window(hwnd) and user_idle_seconds() < TYPING_IDLE:
            diag_log.record_event("auto_allow_skipped", component="text_scanner", reason="user_active")
            self._log_allow_diagnostic(hwnd, tool, "쓰는 중이라 미룸")
            return None
        previous = win32gui.GetForegroundWindow()
        try:
            pressed = auto_click_once(hwnd, list(ALLOW_ALWAYS_NAMES if choice == "always" else ALLOW_ONCE_NAMES),
                                      skip_if_streaming=False)
        except Exception as exc:
            diag_log.record_event("auto_allow_error", component="text_scanner", error_type=type(exc).__name__)
            self._log_allow_diagnostic(hwnd, tool, f"오류 {type(exc).__name__}")
            return None
        if not pressed:   # 글은 있는데 단추가 없음(이미 답했거나 접힘)
            try:
                buttons = self._permission_allow_buttons(hwnd)
            except Exception:
                buttons = []
            self._log_allow_diagnostic(hwnd, tool, "단추 못 찾음",
                                        f"단추: {', '.join(buttons)}" if buttons else "근처 단추 없음")
            return None
        if previous != hwnd:
            time.sleep(0.3)
            keep_foreground(previous)
        return choice, connector, tool

    def start(self, hwnds: list[int]) -> None:
        if self.busy or not hwnds:
            return
        self.busy = True
        threading.Thread(target=self._run, args=(list(hwnds),), daemon=True).start()

    def _run(self, hwnds: list[int]) -> None:
        out = {}
        started = time.perf_counter()
        diag_log.record_event("scan_started", component="text_scanner", target_count=len(hwnds),
                              reply_enabled=self.read_replies, peek_enabled=self.peek_bg_claude)
        try:
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                for hwnd in hwnds:
                    try:
                        url = page_url(hwnd) or ""
                    except Exception as exc:
                        url = ""
                        diag_log.record_event("active_page_read_error", component="text_scanner",
                                              phase="page_url", error_type=type(exc).__name__)
                    page_kind = "claude" if "claude.ai" in url.lower() else "other" if url else "unknown"
                    fronted = None
                    if (hwnd in self.front_hwnds and front_due(self.other_since, hwnd, url, page_kind,
                                                               is_foreground_window(hwnd), time.time())
                            and user_idle_seconds() >= TYPING_IDLE):
                        try:
                            fronted = bring_claude_tab_front(hwnd)
                        except Exception as exc:
                            diag_log.record_event("claude_tab_front_error", component="text_scanner",
                                                  error_type=type(exc).__name__)
                        diag_log.record_event("claude_tab_front", component="text_scanner",
                                              result="moved" if fronted else "no_claude_tab")
                        self.other_since.pop(hwnd, None)
                        if fronted:
                            url = page_url(hwnd) or ""
                            page_kind = "claude"
                    try:
                        text = page_text(hwnd)
                    except Exception as exc:
                        text = None
                        diag_log.record_event("active_page_read_error", component="text_scanner",
                                              phase="page_text", error_type=type(exc).__name__)
                    try:
                        chat = read_messages(hwnd) if self.read_replies else None
                    except Exception as exc:
                        chat = None
                        diag_log.record_event("active_page_read_error", component="text_scanner",
                                              phase="replies", error_type=type(exc).__name__)
                    claude_tab = find_claude_tab(hwnd) if self.read_replies else None
                    clicked = None
                    foreground = is_foreground_window(hwnd)
                    if foreground or page_kind == "claude" or hwnd in _touched_windows:
                        _touched_windows.discard(hwnd)   # 쓰는 창·앞 탭이 Claude 인 창은 뒤 탭 기억을 새로
                        self.peek_settled.pop(hwnd, None)
                    if self.peek_bg_claude and hwnd not in self.skip_peek:
                        if foreground:
                            diag_log.record_event("background_tab_check", component="text_scanner",
                                                  result="skipped", reason="target_window_foreground",
                                                  page_kind=page_kind)
                        elif page_kind == "claude":
                            diag_log.record_event("background_tab_check", component="text_scanner",
                                                  result="skipped", reason="active_page_read_available",
                                                  page_kind=page_kind)
                        else:
                            bg_text, bg_chat, bg_name, bg_clicked = _read_bg_claude_tab(
                                hwnd, read_replies=self.read_replies, auto_click_names=self.auto_click,
                                settled=self.peek_settled)
                            if bg_name:
                                claude_tab = bg_name
                            if bg_text is not None:
                                text = bg_text
                                page_kind = "claude_background"
                            if bg_chat is not None:
                                chat = bg_chat
                            clicked = bg_clicked
                    elif self.peek_bg_claude and hwnd in self.skip_peek:
                        diag_log.record_event("background_tab_check", component="text_scanner",
                                              result="skipped", reason="pause_wait", page_kind=page_kind)
                    reply_state = "unavailable" if chat is None else (
                        "streaming" if chat.get("streaming") else
                        "has_messages" if chat.get("messages") else "no_messages"
                    )
                    diag_log.record_event("active_page_scan", component="text_scanner", page_kind=page_kind,
                                          reply_state=reply_state,
                                          message_count=len(chat.get("messages", [])) if chat else 0,
                                          streaming=bool(chat.get("streaming")) if chat else False,
                                          text_chars=len(text or ""), reply_enabled=self.read_replies)
                    if self.auto_click and clicked is None:
                        if is_foreground_window(hwnd):
                            diag_log.record_event("auto_click_skipped", component="text_scanner",
                                                  reason="target_window_foreground")
                        elif hwnd in self.skip_peek:
                            diag_log.record_event("auto_click_skipped", component="text_scanner",
                                                  reason="pause_wait")
                        elif page_kind == "claude" and user_idle_seconds() < TYPING_IDLE:
                            diag_log.record_event("auto_click_skipped", component="text_scanner", reason="user_typing")
                        elif page_kind == "claude":
                            previous = win32gui.GetForegroundWindow()
                            try:
                                clicked = auto_click_once(hwnd, self.auto_click)
                            except Exception as exc:
                                diag_log.record_event("auto_click_error", component="text_scanner",
                                                      error_type=type(exc).__name__)
                            if clicked:   # 단추를 누르면 그 창이 앞으로 오므로 쓰던 창을 되돌린다
                                time.sleep(0.3)
                                keep_foreground(previous)
                    self._allow_chat[hwnd] = extract_chat_url(url) or url
                    allowed = self.try_allow(hwnd, text) if page_kind == "claude" else None
                    reloaded = False
                    if (page_kind == "claude" and is_stale_page(text) and user_idle_seconds() >= TYPING_IDLE
                            and time.time() - self.last_reload.get(hwnd, 0) >= RELOAD_COOLDOWN):
                        # '이 페이지는 최신 버전이 아닙니다' — 새로고침 안 하면 보내기·읽기가 막힘(교사 요청 2026-12-04)
                        self.last_reload[hwnd] = time.time()
                        previous = win32gui.GetForegroundWindow()
                        try:
                            reloaded = click_reload_banner(hwnd)
                        except Exception as exc:
                            diag_log.record_event("auto_click_error", component="text_scanner",
                                                  error_type=type(exc).__name__)
                        diag_log.record_event("stale_page_reload", component="text_scanner", result=bool(reloaded))
                        if reloaded and previous != hwnd:
                            time.sleep(0.3)
                            keep_foreground(previous)
                    recents = None
                    if page_kind == "claude":   # 대화 목록 위 몇 개(ISSUE-049) — 읽기만
                        try:
                            recents = recent_chats(hwnd)
                        except Exception as exc:
                            diag_log.record_event("active_page_read_error", component="text_scanner",
                                                  phase="recents", error_type=type(exc).__name__)
                    project = None
                    if page_kind == "claude" and "/chat/" in (url or ""):   # 대화가 든 프로젝트(작업 기록에 남김)
                        prev = self.chat_projects.get(hwnd)
                        if prev and prev[0] == url:
                            project = prev[1]
                        else:
                            try:
                                project = current_project(hwnd)
                                self.chat_projects[hwnd] = (url, project)
                            except Exception as exc:
                                diag_log.record_event("active_page_read_error", component="text_scanner",
                                                      phase="project", error_type=type(exc).__name__)
                    # 소진 문구는 여기(뒤 스레드)서 찾는다 — 못 찾으면 팝업까지 UIA 로 뒤지는데(dialog_pause_text) 창 9개에
                    # 약 1초라, 화면 스레드에서 하면 20초마다 매니저가 0.8~1초 굳었음(ISSUE-181 12-22 측정)
                    pause_line = None
                    if text is not None:
                        try:
                            pause_line = find_pause_line(text, hwnd if page_kind == "claude" else None)
                        except Exception as exc:
                            diag_log.record_event("active_page_read_error", component="text_scanner",
                                                  phase="pause_line", error_type=type(exc).__name__)
                    out[hwnd] = {"text": text, "chat": chat, "clicked": clicked, "allowed": allowed,
                                 "claude_tab": claude_tab, "url": url, "pause_line": pause_line,
                                 "recents": recents, "fronted": fronted, "reloaded": reloaded, "project": project}
        except Exception as exc:
            diag_log.record_event("scan_error", component="text_scanner", error_type=type(exc).__name__)
        finally:
            diag_log.record_event("scan_finished", component="text_scanner", target_count=len(out),
                                  elapsed_ms=max(0, int((time.perf_counter() - started) * 1000)))
            self.busy = False
            self.done.emit(out)


def fmt_hm(seconds: float) -> str:
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f"{hours}:{minutes:02d}"


def fmt_long(seconds: float) -> str:
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f"{hours}시간 {minutes}분" if hours else f"{minutes}분"


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Ctrl+Alt+T' → (RegisterHotKey 수식 값, 가상 키). 모르면 ValueError."""
    mod_bits = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}
    *mods, key = [p.strip().lower() for p in text.split("+")]
    bits = 0x4000  # MOD_NOREPEAT
    for m in mods:
        bits |= mod_bits[m]
    oem_keys = {"`": VK_OEM_3, "~": VK_OEM_3, "oem_3": VK_OEM_3}
    vk = SPECIAL_KEYS.get(key) or oem_keys.get(key) or (ord(key.upper()) if len(key) == 1 and key.isascii() and key.isalnum() else None)
    if not vk:
        raise ValueError(text)
    return bits, vk


def check_hotkeys(values: dict[str, str]) -> list[str]:
    """단축키 창에 적은 값 검사(ISSUE-164) → 문제 줄 목록(비면 괜찮음). 빈 값은 '끔'이라 괜찮다."""
    problems, seen = [], {}
    for name, text in values.items():
        text = str(text or "").strip()
        if not text:
            continue
        if name == "app_switch" and app_switch_spec(text):
            norm = ("hook", app_switch_spec(text))
        else:
            try:
                norm = parse_hotkey(text)
            except (ValueError, KeyError):
                problems.append(f"{name}: '{text}' 꼴을 모름 (예: Ctrl+Alt+Q)")
                continue
        if norm in seen:
            problems.append(f"{name}: '{text}' 가 {seen[norm]} 와 겹침")
        else:
            seen[norm] = name
    return problems


WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_RCONTROL = 0xA3
VK_OEM_3 = 0xC0
LLKHF_ALTDOWN = 0x20


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.wintypes.DWORD),
        ("scanCode", ctypes.wintypes.DWORD),
        ("flags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM)
try:
    _user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, ctypes.c_void_p, ctypes.wintypes.DWORD]
    _user32.SetWindowsHookExW.restype = ctypes.c_void_p
    _user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM]
    _user32.CallNextHookEx.restype = ctypes.c_ssize_t
    _user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    _user32.UnhookWindowsHookEx.restype = ctypes.wintypes.BOOL
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
except AttributeError:
    pass


VK_HANJA = 0x19
VK_RSHIFT = 0xA1
HANJA_RECENT_SEC = 1.0   # 한자 키는 누르자마자 뗌 신호가 같이 오는 키보드가 많아 '방금 눌렀음'도 누름으로 본다
_LL_MODS = {"hanja", "rctrl", "rshift", "shift"}


def app_switch_spec(text: str) -> frozenset | None:
    """저수준 훅으로 잡을 단축키면 필요한 수식 키 묶음, 아니면 None(→ RegisterHotKey 길).
    'Hanja+RShift+`'·'한자+RShift+`'·'RCtrl+Shift+`'. 한자와 오른쪽 Ctrl 은 같은 자리 키라 같은 것으로 본다(12-18 선생님 키보드)."""
    parts = [p.strip().lower() for p in str(text or "").split("+") if p.strip()]
    if len(parts) < 2:
        return None
    *mods, key = parts
    mods = {"hanja" if m in ("한자", "hanja", "rctrl") else m for m in mods}
    if key not in ("`", "~", "oem_3") or not mods <= _LL_MODS or "hanja" not in mods:
        return None
    return frozenset(mods)


def is_app_switch_key(vk: int, held: set, need: frozenset, alt: bool) -> bool:
    """눌린 수식 키(held: hanja·rshift·shift)가 need 를 채우는 ` 인지(순수 함수, ISSUE-144). Alt 같이 → 거짓."""
    if vk != VK_OEM_3 or alt or not need:
        return False
    return all(m in held for m in need)


def is_rctrl_app_switch_hotkey(text: str) -> bool:
    """저수준 훅으로 잡을 단축키인지(옛 이름 유지)."""
    return app_switch_spec(text) is not None


def _make_app_switch_hook_proc(on_trigger, need: frozenset = frozenset({"hanja", "rshift"}), key_down=None, clock=None,
                               post=None):
    # 저수준 훅은 다른 프로그램이 앞일 때 불리므로 GetKeyState(이 스레드 기준, 낡음) 대신 GetAsyncKeyState.
    # 누르고 있으면 자동 반복으로 keydown 이 계속 와 창이 번갈아 튀므로, 뗄 때까지 한 번만(반복은 삼킴).
    # post: 훅 전용 스레드에서는 Qt 타이머가 안 돌므로 신호(emit)로 화면 스레드에 넘긴다(ISSUE-144 12-22).
    held = {"down": False, "hanja_at": -1e9}
    now = clock or time.monotonic
    post = post or (lambda fn: QTimer.singleShot(0, fn))

    def _key(vk: int) -> bool:
        return bool((key_down or _user32.GetAsyncKeyState)(vk) & 0x8000)

    def _proc(n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0:
            kb = _KBDLLHOOKSTRUCT.from_address(l_param)
            if kb.vkCode == VK_HANJA and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                held["hanja_at"] = now()   # 한자 키 자체는 그대로 넘김(한자 변환 등)
            elif kb.vkCode == VK_OEM_3:
                if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    if held["down"]:
                        return 1
                    mods = set()
                    if _key(VK_RCONTROL) or _key(VK_HANJA) or now() - held["hanja_at"] <= HANJA_RECENT_SEC:
                        mods.add("hanja")
                    if _key(VK_RSHIFT):
                        mods.add("rshift")
                    if _key(VK_SHIFT):
                        mods.add("shift")
                    alt = bool((kb.flags & LLKHF_ALTDOWN) or _key(VK_MENU))
                    if is_app_switch_key(kb.vkCode, mods, need, alt):
                        held["down"] = True
                        held["hanja_at"] = -1e9
                        post(on_trigger)
                        return 1
                elif held["down"]:   # 뗌 — 그 keyup 도 삼켜 앞으로 온 창에 ` 가 가지 않게
                    held["down"] = False
                    return 1
        return _user32.CallNextHookEx(None, n_code, w_param, l_param)

    return _HOOKPROC(_proc)


def _install_keyboard_hook(proc):
    return _user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, None, 0) or None


def _uninstall_keyboard_hook(hook) -> bool:
    if not hook:
        return False
    return bool(_user32.UnhookWindowsHookEx(hook))


WM_QUIT = 0x0012
HOOK_REFRESH_MS = 120_000   # 혹시 떼였어도 2분 안에 다시 건다(떼인 것은 알 길이 없음)


class _KeyboardHookThread(threading.Thread):
    """저수준 키보드 훅을 따로 스레드에서 걸고 메시지를 돌린다(ISSUE-144 12-22).
    훅을 건 스레드가 키 입력에 LowLevelHooksTimeout(약 1초) 안에 답하지 못하면 Windows 가 알리지 않고 훅을 뗀다.
    화면 스레드에 걸면 매니저가 1초 넘게 멈출 때(12-22 하루 8번, 최대 6.4초) '매니저 앞으로' 키가 조용히 죽었음."""

    def __init__(self, proc):
        super().__init__(name="app-switch-hook", daemon=True)
        self.proc = proc
        self.hook = None
        self.tid = 0
        self._ready = threading.Event()

    def run(self):
        self.tid = _kernel32.GetCurrentThreadId()
        msg = ctypes.wintypes.MSG()
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # 이 스레드 메시지 큐를 만들어 WM_QUIT 을 받을 수 있게
        self.hook = _install_keyboard_hook(self.proc)
        self._ready.set()
        if not self.hook:
            return
        try:
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            _uninstall_keyboard_hook(self.hook)

    def start_and_wait(self, timeout: float = 2.0):
        self.start()
        self._ready.wait(timeout)
        return self.hook

    def stop(self, timeout: float = 1.0) -> None:
        if self.tid:
            _user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)
        self.join(timeout)


class _HookBridge(QObject):
    """훅 스레드 → 화면 스레드로 '눌림'을 넘기는 신호(다른 스레드에서 emit 하면 Qt 가 화면 스레드 차례로 돌림)."""
    fired = Signal()


class Popup(QLabel):
    """마우스 옆에 몇 초 떴다 사라지는 작은 안내(포커스를 빼앗지 않음)."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet("QLabel { background: #202833; color: #f0f0f0; border: 1px solid #5a6a80;"
                           " padding: 10px 14px; font-size: 13px; }")
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def show_text(self, text: str, seconds: float = 6):
        self.setText(text)
        self.adjustSize()
        pos = QCursor.pos() + QPoint(18, 18)
        screen = QApplication.screenAt(QCursor.pos())
        if screen:  # 화면 밖으로 나가지 않게
            area = screen.availableGeometry()
            pos.setX(min(pos.x(), area.right() - self.width()))
            pos.setY(min(pos.y(), area.bottom() - self.height()))
        self.move(pos)
        self.show()
        self.raise_()
        self.hide_timer.start(int(seconds * 1000))


class ReplyToast(QWidget):
    """화면 오른쪽 아래에 새 claude.ai 답변 요약을 살짝 띄우는 미니 팝업(클릭하면 해당 창 앞으로)."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("ReplyToast { background: #1e2430; border: 1px solid #5a6a80; border-radius: 6px; }"
                           " QLabel { color: #f0f2f5; }"
                           " QPushButton { background: transparent; color: #b8c2d0; border: none; padding: 2px 6px; }"
                           " QPushButton:checked { color: #ffd166; }")
        self.hwnd: int | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 10, 10)
        layout.setSpacing(6)
        top = QHBoxLayout()
        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-weight: bold; font-size: 12px; color: #9ecbff;")
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setToolTip("고정(자동 숨김 끄기)")
        self.pin_btn.toggled.connect(self._on_pin)
        close_btn = QPushButton("✕")
        close_btn.setToolTip("닫기")
        close_btn.clicked.connect(self.hide)
        top.addWidget(self.title_label, 1)
        top.addWidget(self.pin_btn)
        top.addWidget(close_btn)
        layout.addLayout(top)
        self.body_label = QLabel()
        self.body_label.setWordWrap(True)
        self.body_label.setMaximumWidth(340)
        self.body_label.setStyleSheet("font-size: 12px;")
        layout.addWidget(self.body_label)
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def _on_pin(self, pinned: bool):
        if pinned:
            self.hide_timer.stop()
        elif self.isVisible():
            self.hide_timer.start(8000)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.hwnd:
            activate(self.hwnd)
            if not self.pin_btn.isChecked():
                self.hide()

    def show_reply(self, hwnd: int, title: str, body: str, seconds: float = 8):
        self.hwnd = hwnd
        self.title_label.setText(title)
        self.body_label.setText(body or "(내용 없음)")
        self.adjustSize()
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 16, area.bottom() - self.height() - 16)
        self.show()
        self.raise_()
        if not self.pin_btn.isChecked():
            self.hide_timer.start(int(seconds * 1000))


class ProjectIdsDialog(QDialog):
    """프로필(계정)별로 기억해 둔 claude.ai 프로젝트 ID 를 보고 지우거나 바로 여는 창."""

    def __init__(self, mgr: "Manager"):
        super().__init__(mgr)
        self.mgr = mgr
        self.setWindowTitle("기억한 claude.ai 프로젝트 ID")
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("목록이나 프로젝트 페이지를 한 번 열면 프로필별로 프로젝트 ID 를 기억해 다음부터 바로 이동합니다."))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["프로필", "프로젝트 이름", "프로젝트 ID"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 210)
        self.table.setColumnWidth(1, 220)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)
        buttons = QHBoxLayout()
        scan_btn = QPushButton("열린 창에서 불러오기")
        scan_btn.setToolTip("지금 열려 있는 claude.ai 창(프로젝트 목록·사이드바·프로젝트 페이지)에서 프로젝트 이름과 ID 를 한꺼번에 읽어 저장합니다.")
        scan_btn.clicked.connect(self.scan_from_windows)
        del_btn = QPushButton("고른 항목 지우기")
        del_btn.clicked.connect(self.delete_selected)
        clear_btn = QPushButton("모두 지우기")
        clear_btn.clicked.connect(self.clear_all)
        start_url_btn = QPushButton("시작 URL로 지정")
        start_url_btn.clicked.connect(self.apply_to_start_url)
        open_btn = QPushButton("일괄 열기")
        open_btn.clicked.connect(self.open_projects)
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(scan_btn)
        buttons.addWidget(start_url_btn)
        buttons.addWidget(open_btn)
        buttons.addWidget(del_btn)
        buttons.addWidget(clear_btn)
        buttons.addStretch()
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        self.reload()

    def scan_from_windows(self):
        added = self.mgr.scan_projects_from_windows()
        self.reload()
        QMessageBox.information(self, "프로젝트 불러오기",
                                f"열린 창에서 프로젝트 {added}개를 새로 기억했습니다." if added
                                else "새로 추가된 프로젝트가 없습니다. (claude.ai/projects 목록을 연 창에서 다시 눌러 보세요)")

    def reload(self):
        self.rows_meta: list[tuple[str, str]] = []
        self.table.setRowCount(0)
        for sid, projects in self.mgr.cfg.get("project_ids", {}).items():
            if not isinstance(projects, dict):
                continue
            label = self.mgr.work_label(self.mgr.local_key(sid) or sid)
            for title, pid in projects.items():
                r = self.table.rowCount()
                self.table.insertRow(r)
                self.table.setItem(r, 0, QTableWidgetItem(label))
                self.table.setItem(r, 1, QTableWidgetItem(title))
                self.table.setItem(r, 2, QTableWidgetItem(pid))
                self.rows_meta.append((sid, title))

    def _target_rows(self) -> list[tuple[str, str, str]]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        if not rows:
            rows = list(range(len(self.rows_meta)))
        out = []
        pids = self.mgr.cfg.get("project_ids", {})
        for r in rows:
            sid, title = self.rows_meta[r]
            pid = (pids.get(sid) or {}).get(title, "")
            if pid:
                out.append((sid, title, pid))
        return out

    def apply_to_start_url(self):
        targets = self._target_rows()
        if not targets:
            return
        start_urls = self.mgr.cfg.setdefault("start_url", {})
        updated_keys: dict[str, str] = {}
        for sid, _title, pid in targets:
            key = self.mgr.local_key(sid)
            if not key or self.mgr.is_memo(key):
                continue
            url = f"https://claude.ai/project/{pid}"
            start_urls[key] = url
            updated_keys[key] = url
        if not updated_keys:
            QMessageBox.information(self, "시작 URL로 지정", "매칭되는 로컬 프로필을 찾지 못했습니다.")
            return
        self.mgr.save()
        QMessageBox.information(self, "시작 URL로 지정", f"프로필 {len(updated_keys)}개의 시작 URL 을 지정했습니다.")

    def open_projects(self):
        targets = self._target_rows()
        if not targets:
            return
        seen_keys: set[str] = set()
        opened = 0
        queued = 0
        for sid, _title, pid in targets:
            key = self.mgr.local_key(sid)
            if not key or self.mgr.is_memo(key) or key in seen_keys:
                continue
            seen_keys.add(key)
            url = f"https://claude.ai/project/{pid}"
            hwnds = [h for h, st in self.mgr.windows.items() if st["key"] == key and win32gui.IsWindow(h)]
            if hwnds:
                hwnd = prioritize_claude_hwnds(hwnds)[0]
                activate(hwnd)
                cur = page_url(hwnd) or ""
                if pid not in cur:
                    self.mgr.launch_queue.append((key, url, False))  # 이미 열린 창에 새 탭으로 열기(새 창 금지)
                    self.mgr.launch_next()
                opened += 1
            else:
                self.mgr.launch_queue.append((key, url, True))
                queued += 1
        if queued:
            self.mgr.launch_next()
        if opened + queued == 0:
            QMessageBox.information(self, "일괄 열기", "매칭되는 로컬 프로필을 찾지 못했습니다.")

    def delete_selected(self):
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        pids = self.mgr.cfg.setdefault("project_ids", {})
        for r in rows:
            sid, title = self.rows_meta[r]
            if sid in pids:
                pids[sid].pop(title, None)
                if not pids[sid]:
                    del pids[sid]
        self.mgr.save()
        self.reload()

    def clear_all(self):
        if not self.rows_meta:
            return
        if QMessageBox.question(self, "프로젝트 ID 초기화", "기억한 프로젝트 ID 를 모두 지울까요?") == QMessageBox.StandardButton.Yes:
            self.mgr.cfg["project_ids"] = {}
            self.mgr.save()
            self.reload()


class ChatSearchDialog(QDialog):
    """모든 프로필에서 대화 찾기(ISSUE-074): 낱말을 적으면 그 말이 제목·프로젝트에 든 대화와 그 대화의 프로필."""

    COLS = ["프로필", "그룹", "대화 제목", "프로젝트", "마지막으로 본 때"]

    def __init__(self, mgr: "Manager"):
        super().__init__(mgr)
        self.mgr = mgr
        self.rows: list[dict] = []
        self.setWindowTitle("모든 프로필에서 대화 찾기")
        self.resize(900, 520)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText("찾을 말 (여러 낱말은 모두 든 것만, 띄어쓰기 달라도 됨)")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.reload)
        self.query.returnPressed.connect(lambda: self.open_row(self.table.currentRow()))
        layout.addWidget(self.query)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setStretchLastSection(False)
        for col, width in enumerate((170, 110, 360, 130, 110)):
            self.table.setColumnWidth(col, width)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(lambda row, _col: self.open_row(row))
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        open_btn = QPushButton("그 프로필로 대화 열기")
        open_btn.setToolTip("더블클릭·Enter 도 됩니다. 그 계정 창이 열려 있으면 새 탭, 없으면 새 창으로 엽니다.")
        open_btn.clicked.connect(lambda: self.open_row(self.table.currentRow()))
        copy_btn = QPushButton("대화 주소 복사")
        copy_btn.clicked.connect(self.copy_url)
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.reject)
        row.addWidget(open_btn)
        row.addWidget(copy_btn)
        row.addStretch()
        row.addWidget(close_btn)
        layout.addLayout(row)
        self.reload()

    def labels(self, sid: str) -> tuple[str, str]:
        key = self.mgr.local_key(sid)
        if key:
            return self.mgr.work_label(key), self.mgr.group_of(key) or ""
        return self.mgr.work_label(sid) + " (다른 PC)", ""

    def reload(self, *_):
        self.rows = chat_watch.search_chats(self.mgr.cfg.get("chat_history", {}), self.query.text(),
                                            self.mgr.cfg.get("account_chat_lists", {}))
        self.table.setRowCount(len(self.rows))
        for i, rec in enumerate(self.rows):
            profile, group = self.labels(rec["sid"])
            seen = rec["seen"][5:16].replace("T", " ") if rec["seen"] else (f"목록: {rec['list']}" if rec["list"] else "")
            for col, text in enumerate((profile, group, rec["title"] or "(제목 없음)", rec["project"], seen)):
                cell = QTableWidgetItem(text)
                cell.setToolTip(rec["url"] or text)
                self.table.setItem(i, col, cell)
        if self.rows:
            self.table.selectRow(0)
        accounts = len({r["sid"] for r in self.rows})
        self.note.setText(f"{len(self.rows)}개 대화 · {accounts}개 프로필. 매니저가 창에서 본 대화의 제목만 들어 있습니다"
                          "(본문 검색 아님). 안 보이는 대화는 그 프로필 창을 열어 왼쪽 대화 목록이 보이면 쌓입니다.")

    def current(self, row: int) -> dict | None:
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def open_row(self, row: int):
        rec = self.current(row)
        if not rec:
            return
        key = self.mgr.local_key(rec["sid"])
        if not key or self.mgr.is_memo(key) or not rec["url"]:
            why = ("이 PC 에 없는 프로필입니다." if not key else
                   "주소를 모르는 대화입니다(이름만 적어 둔 대화)." if not rec["url"] else "메모 계정이라 창이 없습니다.")
            QMessageBox.information(self, "대화 열기", f"{why}\n프로필: {self.labels(rec['sid'])[0]}\n대화: {rec['title']}")
            return
        self.mgr.open_chat_url(key, rec["url"])
        self.mgr.statusBar().showMessage(f"{self.mgr.work_label(key)}: '{rec['title']}' 대화로 들어갑니다.", 8000)
        self.accept()

    def copy_url(self):
        rec = self.current(self.table.currentRow())
        if rec and rec["url"]:
            QApplication.clipboard().setText(rec["url"])
            self.note.setText(f"복사함: {rec['url']}")


class AccountChatListsDialog(QDialog):
    """계정마다 주제 목록을 만들고, 직접 적거나 열린 Claude 프로젝트 대화를 담는다."""

    def __init__(self, mgr: "Manager", key: str):
        super().__init__(mgr)
        self.mgr = mgr
        self.key = key
        self.sid = mgr.sid(key)
        self.setWindowTitle("계정별 대화 목록")
        self.resize(700, 440)
        self.lists = []
        for entry in mgr.cfg.get("account_chat_lists", {}).get(self.sid, []):
            if not isinstance(entry, dict):
                continue
            self.lists.append({
                "id": str(entry.get("id") or uuid.uuid4().hex),
                "name": str(entry.get("name") or "새 목록"),
                "items": [dict(item) for item in entry.get("items", []) if isinstance(item, dict)],
            })

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"계정: {mgr.work_label(key)}\n목록을 여러 개 만들고, 대화 제목을 직접 적거나 열린 프로젝트에서 가져옵니다."))
        list_row = QHBoxLayout()
        self.list_combo = QComboBox()
        self.list_combo.currentIndexChanged.connect(self.reload_items)
        add_list = QPushButton("목록 추가")
        add_list.clicked.connect(self.add_list)
        rename_list = QPushButton("목록 이름 바꾸기")
        rename_list.clicked.connect(self.rename_list)
        remove_list = QPushButton("목록 삭제")
        remove_list.clicked.connect(self.remove_list)
        list_row.addWidget(self.list_combo, 1)
        list_row.addWidget(add_list)
        list_row.addWidget(rename_list)
        list_row.addWidget(remove_list)
        layout.addLayout(list_row)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["대화 이름", "프로젝트"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 400)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda row, _col: self.open_item(row))
        layout.addWidget(self.table, 1)

        item_row = QHBoxLayout()
        open_item = QPushButton("고른 대화 열기")
        open_item.setToolTip("이 계정 창에서 그 대화로 들어갑니다(더블클릭도 됨). 이름만 적은 대화는 열린 창의 대화 목록에서 이름으로 찾습니다.")
        open_item.clicked.connect(lambda: self.open_item(self.table.currentRow()))
        add_item = QPushButton("대화 이름 직접 추가")
        add_item.clicked.connect(self.add_manual_item)
        import_items = QPushButton("열린 창에서 대화 가져오기")
        import_items.setToolTip("이 계정의 열린 claude.ai 창에서 보이는 대화 이름과 주소를 읽습니다"
                                "(프로젝트 대화 목록, 왼쪽 최근 항목, 지금 보는 대화). 탭·창을 전환하지 않습니다.")
        import_items.clicked.connect(self.import_project_chats)
        remove_items = QPushButton("고른 대화 삭제")
        remove_items.clicked.connect(self.remove_selected_items)
        item_row.addWidget(open_item)
        item_row.addWidget(add_item)
        item_row.addWidget(import_items)
        item_row.addWidget(remove_items)
        item_row.addStretch()
        layout.addLayout(item_row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("저장")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.reload_lists()

    def current_list(self) -> dict | None:
        list_id = self.list_combo.currentData()
        return next((entry for entry in self.lists if entry["id"] == list_id), None)

    def reload_lists(self, select_id: str | None = None):
        self.list_combo.blockSignals(True)
        self.list_combo.clear()
        for entry in self.lists:
            self.list_combo.addItem(entry["name"], entry["id"])
        if select_id:
            index = self.list_combo.findData(select_id)
            if index >= 0:
                self.list_combo.setCurrentIndex(index)
        self.list_combo.blockSignals(False)
        self.reload_items()

    def reload_items(self, *_):
        entry = self.current_list()
        items = entry["items"] if entry else []
        self.table.setRowCount(0)
        for data in items:
            row = self.table.rowCount()
            self.table.insertRow(row)
            title_item = QTableWidgetItem(str(data.get("title") or "이름 없음"))
            title_item.setToolTip(str(data.get("url") or "직접 입력한 대화 이름"))
            self.table.setItem(row, 0, title_item)
            self.table.setItem(row, 1, QTableWidgetItem(str(data.get("project") or "직접 입력")))

    def add_list(self):
        name, ok = QInputDialog.getText(self, "대화 목록 추가", "목록 이름:")
        name = name.strip()
        if not ok or not name:
            return
        entry = {"id": uuid.uuid4().hex, "name": name, "items": []}
        self.lists.append(entry)
        self.reload_lists(entry["id"])

    def rename_list(self):
        entry = self.current_list()
        if not entry:
            return
        name, ok = QInputDialog.getText(self, "목록 이름 바꾸기", "새 목록 이름:", text=entry["name"])
        name = name.strip()
        if ok and name:
            entry["name"] = name
            self.reload_lists(entry["id"])

    def remove_list(self):
        entry = self.current_list()
        if not entry:
            return
        self.lists.remove(entry)
        self.reload_lists()

    def add_manual_item(self):
        entry = self.current_list()
        if not entry:
            QMessageBox.information(self, "대화 이름 추가", "먼저 대화 목록을 추가하세요.")
            return
        title, ok = QInputDialog.getText(self, "대화 이름 직접 추가", "대화 이름 또는 주제:")
        title = title.strip()
        if ok and title:
            entry["items"].append({"title": title, "url": "", "project": "직접 입력"})
            self.reload_items()

    def import_project_chats(self):
        entry = self.current_list()
        if not entry:
            QMessageBox.information(self, "대화 가져오기", "먼저 대화 목록을 추가하세요.")
            return
        project_ids = self.mgr.cfg.get("project_ids", {}).get(self.sid, {})
        project_by_id = {pid: name for name, pid in project_ids.items()}
        existing_urls = {item.get("url") for item in entry["items"] if item.get("url")}
        found: list[tuple[str, str, str]] = []   # (제목, 주소, 프로젝트)
        for hwnd, state in list(self.mgr.windows.items()):
            if state.get("key") != self.key:
                continue
            url = page_url(hwnd) or ""
            pid = extract_project_id(url) if "/project/" in url else None
            if pid:
                project_name = project_by_id.get(pid, "") or "열린 프로젝트"
                found += [(title, chat_url, project_name) for title, chat_url in collect_project_chat_links(hwnd)]
        found += [(title, chat_url, "최근 항목") for title, chat_url in self.mgr.read_open_chats(self.key)]
        added = 0
        for title, chat_url, project in found:
            if chat_url in existing_urls:
                continue
            entry["items"].append({"title": title, "url": chat_url, "project": project})
            existing_urls.add(chat_url)
            added += 1
        self.reload_items()
        if added:
            QMessageBox.information(self, "대화 가져오기", f"열린 창에서 대화 {added}개를 가져왔습니다.")
        else:
            QMessageBox.information(self, "대화 가져오기",
                                    "새로 가져올 대화가 없습니다. 이 계정의 claude.ai 창을 열고 왼쪽 최근 대화 목록이나 "
                                    "프로젝트 대화 목록이 보이게 한 뒤 다시 눌러 보세요.")

    def open_item(self, row: int):
        entry = self.current_list()
        if not entry or not 0 <= row < len(entry["items"]):
            return
        item = entry["items"][row]
        title = str(item.get("title") or "")
        url = item.get("url") or self.mgr.find_chat_url(self.key, title)
        if url and not item.get("url"):
            item["url"] = url   # 찾은 주소를 붙여 둔다(저장을 누르면 남음)
            self.reload_items()
        self.mgr.open_chat_by_title(self.key, title, url)

    def remove_selected_items(self):
        entry = self.current_list()
        if not entry:
            return
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            if 0 <= row < len(entry["items"]):
                del entry["items"][row]
        self.reload_items()

    def accept(self):
        store = self.mgr.cfg.setdefault("account_chat_lists", {})
        if self.lists:
            store[self.sid] = self.lists
        else:
            store.pop(self.sid, None)
        self.mgr.save()
        super().accept()


class StartupSettingsDialog(QDialog):
    """Chrome 시작 페이지(설정 '시작 시 설정 → 특정 페이지 열기')를 여러 프로필에 넣기(ISSUE-019·135)."""

    def __init__(self, parent, scope: str, pending: int):
        super().__init__(parent)
        self.setWindowTitle("시작 페이지 일괄 설정")
        self.resize(520, 200)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"대상: {scope}"))
        layout.addWidget(QLabel("시작 페이지 주소(여러 개면 쉼표로 구분):"))
        self.urls = QLineEdit("https://claude.ai/new")
        layout.addWidget(self.urls)
        note = QLabel(f"아직 이 주소가 없는 Chrome 프로필 {pending}개에 넣습니다. 프로필마다 창을 하나 열어 설정 화면에서 "
                      "넣고 그 창만 닫습니다(하나에 10초쯤). 창이 앞으로 오고 마우스가 잠깐 움직이니 PC 를 안 쓸 때 누르세요.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QHBoxLayout()
        ok_btn = QPushButton("실행")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("취소")
        cancel_btn.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(ok_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)


class AssignDialog(QDialog):
    """맡김표 [맡기기](ISSUE-048): 창 고르기 · 대화 이름 · 첫 메시지 · 넣어 두기/바로 보내기."""

    def __init__(self, parent, group: str, item: dict, cands: list[dict], name_tpl: str, msg_tpl: str, send: bool):
        super().__init__(parent)
        self.item = item
        self.setWindowTitle(f"맡기기 — {item['key']}")
        self.resize(560, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"'{group}' 그룹의 창 하나에서 프로젝트 새 대화를 열고 첫 메시지를 넣습니다.\n"
                                "대화 주소가 생기면 아래 이름으로 대화 제목도 바꿉니다(키보드·마우스를 3초 안 쓸 때)."))
        layout.addWidget(QLabel("맡길 창(위가 추천):"))
        self.windows = QComboBox()
        for c in cands:
            self.windows.addItem(f"{c['name']} — {c['why']}" + (f" · 💬 {c['title'][:30]}" if c.get("title") else ""), c["hwnd"])
        layout.addWidget(self.windows)
        layout.addWidget(QLabel("대화 이름(틀에서 {항목}·{별칭} 을 바꿔 넣었음 — 고쳐도 됨):"))
        self.name = QLineEdit(item_links.fill(name_tpl, item))
        layout.addWidget(self.name)
        layout.addWidget(QLabel("첫 메시지:"))
        self.message = QPlainTextEdit(item_links.fill(msg_tpl, item))
        layout.addWidget(self.message, 1)
        self.send = QCheckBox("바로 보내기 (끄면 입력칸에 넣어 두기만 — 파일을 첨부하고 직접 보내세요)")
        self.send.setChecked(send)
        layout.addWidget(self.send)
        self.keep = QCheckBox("이 이름·메시지를 그룹 틀로 저장 ({항목}·{별칭} 자리로 되돌려 저장)")
        layout.addWidget(self.keep)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("맡기기")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def template(self, text: str) -> str:
        """적은 글의 항목·첫 별칭을 다시 {항목}·{별칭} 자리로(다음 항목에도 쓰게)."""
        aliases = self.item.get("aliases") or []
        if aliases:
            text = text.replace(f" ({aliases[0]})", "{별칭괄호}").replace(aliases[0], "{별칭}")
        return text.replace(self.item["key"], "{항목}")


class MarkDoneSelectDialog(QDialog):
    """접힌 칸 전체 '완료로 적기' 전 체크 목록(ISSUE-138)."""

    def __init__(self, parent, group: str, section_title: str, rows: list[tuple[str, str]]):
        super().__init__(parent)
        self.setWindowTitle(f"{group}: 완료로 적을 일 고르기")
        self.resize(520, 420)
        layout = QVBoxLayout(self)
        head = section_title or group
        layout.addWidget(QLabel(f"{head} — 완료로 바꿀 일을 고르세요 ({len(rows)}개):"))
        self.list_widget = QListWidget()
        for tid, title in rows:
            label = f"{tid} · {title[:40]}" if title else tid
            it = QListWidgetItem(label)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            it.setData(Qt.ItemDataRole.UserRole, tid)
            self.list_widget.addItem(it)
        layout.addWidget(self.list_widget, 1)
        pick_bar = QHBoxLayout()
        all_btn = QPushButton("모두 선택")
        none_btn = QPushButton("모두 해제")
        all_btn.clicked.connect(lambda: self._set_all(Qt.CheckState.Checked))
        none_btn.clicked.connect(lambda: self._set_all(Qt.CheckState.Unchecked))
        pick_bar.addWidget(all_btn)
        pick_bar.addWidget(none_btn)
        pick_bar.addStretch()
        layout.addLayout(pick_bar)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("완료로 적기…")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_all(self, state: Qt.CheckState) -> None:
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setCheckState(state)

    def selected_tids(self) -> list[str]:
        out: list[str] = []
        for i in range(self.list_widget.count()):
            it = self.list_widget.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                tid = str(it.data(Qt.ItemDataRole.UserRole) or "").strip()
                if tid:
                    out.append(tid)
        return out


class InstructionsDialog(QDialog):
    """프로젝트 지침 일괄 바꾸기: 새 글 + 남길 줄 수 + 안전 설정."""

    def __init__(self, parent, scope: str, initial_body: str = "", initial_project: str = "",
                 saved: dict[str, str] | None = None, missing_groups: list[str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("프로젝트 지침 일괄 바꾸기 (claude.ai)")
        self.resize(640, 600)
        self.saved = saved or {}
        self.missing_groups = missing_groups or []
        self.use_saved = QCheckBox("그룹마다 저장된 프로젝트 지침 쓰기 — " + ", ".join(self.saved) +
                                   (f"\n(저장 안 된 그룹 {', '.join(self.missing_groups)} 의 창은 아래 칸의 글)" if self.missing_groups else ""))
        self.use_saved.setChecked(bool(self.saved))
        self.use_saved.setVisible(bool(self.saved))
        self.body = QPlainTextEdit(initial_body)
        self.body.setPlaceholderText("새 지침 전체를 여기에 한 번 붙여 넣으세요(Ctrl+V).\n"
                                     "첫 줄이 [이름] 줄이어도 괜찮습니다 — 그 줄은 빼고, 창마다 원래 이름 줄을 남깁니다.")
        self.drop_first = QCheckBox("붙여 넣은 글의 첫 줄이 [ 로 시작하면 그 줄은 빼기")
        self.drop_first.setChecked(True)
        self.note = QLabel()
        self.note.setStyleSheet("color: gray")
        self.body.textChanged.connect(self.update_note)
        self.drop_first.toggled.connect(self.update_note)
        self.use_saved.toggled.connect(self.update_note)
        self.keep = QSpinBox()
        self.keep.setRange(1, 20)
        self.keep.setValue(1)
        self.only_bracket = QCheckBox("첫 줄이 [ 로 시작하는 창만 (작업자 이름 줄이 있는 프로젝트만)")
        self.only_bracket.setChecked(True)
        self.preview_only = QCheckBox("미리보기만 — 글칸에 넣어 확인하고 저장하지 않고 취소")
        self.project_name = QLineEdit(initial_project)
        self.project_name.setPlaceholderText("비우면: 지금 보는 프로젝트, 아니면 프로젝트 목록 맨 위")
        self.go_back = QCheckBox("끝나면 원래 보던 페이지로 돌아가기")
        self.go_back.setChecked(True)
        project_row = QHBoxLayout()
        project_row.addWidget(QLabel("프로젝트 이름에 든 낱말:"))
        project_row.addWidget(self.project_name)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("다음: 지금 지침 읽기")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        keep_row = QHBoxLayout()
        keep_row.addWidget(QLabel("지금 지침의 맨 위"))
        keep_row.addWidget(self.keep)
        keep_row.addWidget(QLabel("줄은 그대로 두고, 그 아래를 아래 글로 바꿉니다."))
        keep_row.addStretch()
        guide = QLabel(f"대상: {scope}\n각 창이 claude.ai 의 아무 페이지(채팅 등)에 있으면 됩니다 — 프로젝트 페이지가 아니면 "
                       "프로젝트 목록(claude.ai/projects)으로 가서 프로젝트를 골라 들어갑니다. claude.ai 가 아닌 창은 건너뜁니다.\n"
                       "다음을 누르면 먼저 창마다 지금 지침을 읽어 무엇이 바뀌는지 보여 주고, 한 번 더 묻습니다.")
        guide.setWordWrap(True)
        box = QVBoxLayout(self)
        box.addWidget(guide)
        box.addLayout(keep_row)
        box.addWidget(self.use_saved)
        box.addWidget(self.body)
        box.addWidget(self.note)
        box.addWidget(self.drop_first)
        box.addWidget(self.only_bracket)
        box.addWidget(self.preview_only)
        box.addLayout(project_row)
        box.addWidget(self.go_back)
        box.addWidget(buttons)
        self.update_note()
        self.body.setFocus()

    def final_body(self) -> str:
        """창마다 이름 줄 아래에 들어갈 글."""
        lines = self.body.toPlainText().replace("\r\n", "\n").strip("\n").split("\n")
        if self.drop_first.isChecked() and lines and lines[0].lstrip().startswith("["):
            lines = lines[1:]
        return "\n".join(lines).strip("\n")

    def update_note(self):
        text = self.body.toPlainText().strip()
        if self.use_saved.isChecked() and not self.missing_groups and not text:
            self.note.setText("그룹마다 저장된 지침을 씁니다 — 아래 칸은 비워 둬도 됩니다.")
            return
        if not text:
            self.note.setText("")
            return
        first = text.split("\n", 1)[0].strip()
        dropped = self.drop_first.isChecked() and first.startswith("[")
        self.note.setText((f"첫 줄 '{first[:40]}' 은 빼고 " if dropped else "") +
                          f"{len(self.final_body())}자를 넣습니다.")

    def accept(self):
        covered = self.use_saved.isChecked() and not self.missing_groups
        if not covered and not self.final_body().strip():
            QMessageBox.warning(self, "프로젝트 지침", "새 지침 글이 비어 있습니다." +
                                (f"\n저장된 지침이 없는 그룹: {', '.join(self.missing_groups)}" if self.missing_groups else ""))
            return
        super().accept()

    def strip_name_line(self, text: str) -> str:
        """저장된 지침에도 붙여 넣은 글과 같은 규칙(첫 줄 [이름] 빼기)."""
        lines = (text or "").replace("\r\n", "\n").strip("\n").split("\n")
        if self.drop_first.isChecked() and lines and lines[0].lstrip().startswith("["):
            lines = lines[1:]
        return "\n".join(lines).strip("\n")


STATE_ORDER = ["답하는 중", "내 답 필요", "보낸 뒤 대기", "끝남", "메시지 없음"]   # 트리 '작업' 칸: 여러 창이면 앞쪽(급한) 것
STATE_SHORT = {"답하는 중": "✍ 진행 중", "내 답 필요": "❓ 답 필요", "보낸 뒤 대기": "⌛ 보냄", "끝남": "✅ 대기", "메시지 없음": "💬 클로드"}
REPLY_MARK = {"답하는 중": "✍", "내 답 필요": "❓", "끝남": "✅", "보낸 뒤 대기": "⌛", "읽기 대기": "⏳"}
REPLY_COLOR = {"답하는 중": "#6aa0ff", "내 답 필요": "#ffb347", "끝남": "#7bd67b", "보낸 뒤 대기": "#bbbbbb",
               "일시 중지": "#999999", "읽기 대기": "#d4a656"}


class ReplyWindow(QDialog):
    """답글 모아보기: claude.ai 창마다 상태·마지막 답. 줄을 누르면 아래에 최근 메시지, 두 번 누르면 그 창을 앞으로."""

    def __init__(self, manager):
        super().__init__(manager)
        self.manager = manager
        self.setWindowTitle("답글 모아보기 (claude.ai)")
        self.resize(900, 640)
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint, True)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["창", "상태", "언제", "마지막 답"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 230)
        self.table.setColumnWidth(1, 100)
        self.table.setColumnWidth(2, 70)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.table.cellDoubleClicked.connect(lambda row, _c: self.bring(row))
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.only_needs = QCheckBox("내 답 필요·끝남만 보기")
        self.only_needs.toggled.connect(self._toggle_needs)
        self.only_pending = QCheckBox("읽기 대기만 보기")
        self.only_pending.toggled.connect(self._toggle_pending)
        refresh = QPushButton("지금 다시 읽기")
        refresh.clicked.connect(manager.start_scan)
        check_pending = QPushButton("대기 창 상태 확인")
        check_pending.setToolTip("본문 읽기 대기중인 창들의 Claude 탭을 확인해 상태를 즉시 읽어옵니다.")
        check_pending.clicked.connect(manager.check_pending_windows)
        bring = QPushButton("그 창 앞으로")
        bring.clicked.connect(lambda: self.bring(self.table.currentRow()))
        save = QPushButton("모아 둔 답 저장(.md)")
        save.setToolTip("데이터 폴더 replies\\날짜.md 에 덧붙인다. 화면에 학생 정보가 있으면 그대로 저장되니 주의")
        save.clicked.connect(self.save)
        top = QHBoxLayout()
        top.addWidget(self.only_needs)
        top.addWidget(self.only_pending)
        top.addStretch()
        for b in (refresh, check_pending, bring, save):
            top.addWidget(b)
        note = QLabel("20초마다 claude.ai 창의 화면 근처 메시지(맨 아래 몇 개)를 읽습니다. 글은 저장 단추를 누를 때만 파일로 남습니다.")
        note.setStyleSheet("color: gray")
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail)
        splitter.setSizes([330, 270])
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(splitter)
        box.addWidget(note)
        self.rows: list[int] = []

    def _toggle_needs(self, checked: bool):
        if checked and self.only_pending.isChecked():
            self.only_pending.blockSignals(True)
            self.only_pending.setChecked(False)
            self.only_pending.blockSignals(False)
        self.refresh()

    def _toggle_pending(self, checked: bool):
        if checked and self.only_needs.isChecked():
            self.only_needs.blockSignals(True)
            self.only_needs.setChecked(False)
            self.only_needs.blockSignals(False)
        self.refresh()

    def refresh(self):
        m = self.manager
        keep = self.rows[self.table.currentRow()] if 0 <= self.table.currentRow() < len(self.rows) else None
        order = {"내 답 필요": 0, "끝남": 1, "읽기 대기": 2, "답하는 중": 3, "보낸 뒤 대기": 4, "일시 중지": 5}
        pending_set = set(m.pending_body_windows())
        rows = [h for h in m.windows if h in m.replies or h in pending_set]
        if self.only_needs.isChecked():
            rows = [h for h in rows if h in m.replies and m.replies[h]["status"] in ("내 답 필요", "끝남")]
        elif self.only_pending.isChecked():
            rows = [h for h in rows if h in pending_set]
        rows.sort(key=lambda h: (order.get("읽기 대기" if h not in m.replies else m.replies[h]["status"], 9), m.sort_key(h)))
        self.rows = rows
        self.table.setRowCount(len(rows))
        for row, hwnd in enumerate(rows):
            if hwnd in m.replies and not (m.replies[hwnd].get("sleeping") and hwnd in pending_set):
                r = m.replies[hwnd]
                status = r["status"]
                msgs = r["chat"]["messages"]
                last = next((x for x in reversed(msgs) if x["who"] == "Claude"), None)
                when = last["when"] if last else ""
                preview = (last["text"] if last else "").replace("\n", " ")[:200]
            else:
                status = "읽기 대기"
                st = m.windows.get(hwnd, {})
                bg_tab = st.get("claude_tab") or ""
                when = ""
                if m.replies.get(hwnd, {}).get("sleeping"):
                    preview = f"💤 절전 탭 — 이전: {m.replies[hwnd]['status']}" + (f" ({bg_tab})" if bg_tab else "")
                elif bg_tab:
                    preview = f"백그라운드 클로드 탭: {bg_tab}"
                else:
                    preview = "본문 읽기 대기 (창 열림)"
            cells = [m.label(hwnd), f"{REPLY_MARK.get(status, '')} {status}".strip(), when, preview]
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if col == 1 and status in REPLY_COLOR:
                    item.setForeground(QBrush(QColor(REPLY_COLOR[status])))
                self.table.setItem(row, col, item)
        if keep in rows:
            self.table.selectRow(rows.index(keep))
        self.setWindowTitle(f"답글 모아보기 (claude.ai) — 창 {len(rows)}개 (대기 {len(pending_set)}개)")

    def show_detail(self):
        row = self.table.currentRow()
        if not (0 <= row < len(self.rows)):
            self.detail.clear()
            return
        hwnd = self.rows[row]
        r = self.manager.replies.get(hwnd)
        if not r:
            st = self.manager.windows.get(hwnd, {})
            title = win_title(hwnd) or ""
            bg_tab = st.get("claude_tab") or ""
            lines = [f"창 제목: {title}" if title else "창 열림"]
            if bg_tab:
                lines.append(f"백그라운드 클로드 탭: {bg_tab}")
            lines.append("아직 본문을 읽지 못했습니다. 위 '대기 창 상태 확인'을 누르면 상태를 즉시 읽어옵니다.")
            self.detail.setPlainText("\n".join(lines))
            return
        parts = [f"[{x['who']}] {x['when']}\n{x['text']}" for x in r["chat"]["messages"]]
        self.detail.setPlainText("\n\n".join(parts) or "(화면에 보이는 메시지가 없음)")
        self.detail.verticalScrollBar().setValue(self.detail.verticalScrollBar().maximum())

    def bring(self, row: int):
        if 0 <= row < len(self.rows):
            activate(self.rows[row])

    def save(self):
        path = self.manager.save_replies()
        QMessageBox.information(self, "답글 저장", f"저장했습니다:\n{path}" if path else "모아 둔 답이 없습니다.")


DEFAULT_NEW_PRESETS = {
    "new_auto": (
        "지시 없이 주욱 일하기 (10번 규칙)",
        "너는 프로젝트 지침 첫 줄의 이름을 쓰는 작업자야. GitLab main 의 docs/WORKER_GUIDE.md 와 CLAUDE.md 를 읽고 "
        "10번 「지시가 없을 때」 방식으로 일해줘. 멈춘 일 이어받기 → 합칠 수 있는 MR → 「대기」 일을 번호가 작은 것부터 하되, "
        "하나 끝나면 묻지 말고 다음 일로 이어서 사용량 한도나 할 일이 없을 때까지 계속해. 내 확인이 필요한 일은 기다리지 말고 "
        "준비만 하고 「선생님 결정 대기」에 적고 넘어가. 마지막에 한 번만 보고하고, 보고 시각과 「사용자가 결정하거나 해줄 일:」을 꼭 적어줘.",
    ),
    "new_takeover": (
        "멈춘 일 이어받기 (1시간 넘은 일)",
        "프로젝트 지침 첫 줄의 이름으로, docs/WORKER_GUIDE.md 의 이어받기 규칙(4번)대로 1시간 넘게 멈춘 「진행」 일이 있으면 "
        "일지와 가지를 읽고 바로 이어받아 끝까지 진행해줘. 서버·DB 는 무엇이 적용됐는지 나한테 먼저 확인해줘. "
        "마지막에 「사용자가 결정하거나 해줄 일:」을 적어줘.",
    ),
    "new_merge": (
        "검토 MR 합치기",
        "프로젝트 지침 첫 줄의 이름으로, docs/WORKER_GUIDE.md 9번을 읽고 상태가 「검토」인 MR 중 합칠 수 있는 것을 확인해 합쳐줘. "
        "서버·DB·안내서 변경이 들어 있으면 합치지 말고 알려줘. 마지막에 「사용자가 결정하거나 해줄 일:」을 적어줘.",
    ),
    "new_inspect": (
        "읽기·상황 점검만 (수정 없음)",
        "프로젝트 지침 첫 줄의 이름으로, docs/WORKER_GUIDE.md 와 docs/TASKS.md 를 읽고 지금 누가 무슨 일을 하고 있는지, "
        "1시간 넘게 멈춘 「진행」 일이 있는지 알려줘. 파일은 하나도 고치지 마. 보고 시각과 「사용자가 결정하거나 해줄 일:」을 적어줘.",
    ),
}


class GroupPromptDialog(QDialog):
    """그룹마다 '이어서 보낼 말', '새 채팅 시작 프롬프트', '프로젝트 이름·지침' 을 저장·관리한다."""

    def __init__(self, parent, groups: list[str], prompts: dict, current: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("그룹별 프로젝트 지침·프롬프트")
        self.resize(660, 620)
        self.prompts = {g: dict(prompts.get(g, {})) for g in groups}
        self.group = QComboBox()
        self.group.addItems(groups)
        self.cont = QLineEdit()
        self.cont.setPlaceholderText("비우면 '다음'")
        self.start = QPlainTextEdit()
        self.start.setPlaceholderText("새 채팅을 열 때 처음 보낼 글(이 그룹 창 모두 같은 글)")
        self.recommend = QLineEdit()
        self.recommend.setPlaceholderText("비우면 '추천하는 방식으로 진행해 주세요'")
        self.project_name = QLineEdit()
        self.project_name.setPlaceholderText("비우면: 지금 보는 프로젝트 또는 목록 맨 위 (예: 깃랩)")
        self.instructions = QPlainTextEdit()
        self.instructions.setPlaceholderText("이 그룹의 claude.ai 프로젝트에 적용할 지침을 저장해 둡니다.")
        self.shown = None
        self.group.currentTextChanged.connect(self.switch)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("그룹:"))
        row.addWidget(self.group, 1)
        box.addLayout(row)
        box.addWidget(QLabel("이어서 모드 — 가장 최근 대화에 보낼 말('계속'·'다시 시도' 단추가 있으면 그걸 먼저 누름):"))
        box.addWidget(self.cont)
        start_hdr = QHBoxLayout()
        start_hdr.addWidget(QLabel("새로 진행 모드 — 같은 프로젝트에 새 채팅을 열며 보낼 시작 프롬프트:"))
        preset_btn = QPushButton("프리셋 불러오기 ▾")
        preset_btn.clicked.connect(lambda: self._pick_preset(preset_btn))
        start_hdr.addStretch()
        start_hdr.addWidget(preset_btn)
        box.addLayout(start_hdr)
        box.addWidget(self.start)
        box.addWidget(QLabel("추천대로 진행 모드 — 선택지를 맡겼을 때 보낼 말:"))
        box.addWidget(self.recommend)
        box.addWidget(QLabel("대상 프로젝트 이름(선택):"))
        box.addWidget(self.project_name)
        box.addWidget(QLabel("저장해 둘 프로젝트 지침 (그룹 우클릭 '저장된 프로젝트 지침 적용' 에서 바로 사용):"))
        box.addWidget(self.instructions)
        box.addWidget(buttons)
        if current in groups:
            self.group.setCurrentText(current)
        self.switch(self.group.currentText())

    def _pick_preset(self, btn: QPushButton):
        menu = QMenu(self)
        for _, (label, prompt) in DEFAULT_NEW_PRESETS.items():
            menu.addAction(label, lambda p=prompt: self.start.setPlainText(p))
        menu.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def keep(self):
        if self.shown is not None:
            self.prompts[self.shown] = {
                "continue": self.cont.text().strip(),
                "new": self.start.toPlainText().strip(),
                "recommend": self.recommend.text().strip(),
                "project_name": self.project_name.text().strip(),
                "instructions": self.instructions.toPlainText().strip(),
            }

    def switch(self, group: str):
        self.keep()
        self.shown = group
        values = self.prompts.get(group, {})
        self.cont.setText(values.get("continue", ""))
        self.start.setPlainText(values.get("new", ""))
        self.recommend.setText(values.get("recommend", ""))
        self.project_name.setText(values.get("project_name", ""))
        self.instructions.setPlainText(values.get("instructions", ""))

    def accept(self):
        self.keep()
        super().accept()


DEFAULT_GOTO_URL = "https://claude.ai/projects"


class GotoDialog(QDialog):
    """사이트 이동 창: 주소(최근 주소 목록) + 방식(지금 탭 / 새 탭)."""

    def __init__(self, parent, scope: str, recent: list[str], mode: str, has_windows: bool, can_launch: bool):
        super().__init__(parent)
        self.setWindowTitle("사이트 이동")
        self.resize(520, 220)
        items = list(recent)
        if DEFAULT_GOTO_URL not in items:
            items.append(DEFAULT_GOTO_URL)
        self.url = QComboBox()
        self.url.setEditable(True)
        self.url.addItems(items)
        self.url.setCurrentText(items[0])
        self.url.lineEdit().setPlaceholderText("예: naver.com, https://www.neis.go.kr")
        self.url.lineEdit().selectAll()
        self.this_tab = QRadioButton("지금 보는 탭을 이 주소로 (창이 하나씩 앞으로 와서 주소창에 넣음)")
        self.new_tab = QRadioButton("새 탭으로 열기 (창 전환 없음 · 안 열린 프로필은 새 창으로)")
        self.this_tab.setEnabled(has_windows)
        self.new_tab.setEnabled(can_launch)
        use_new = (mode == "new" and can_launch) or not has_windows
        (self.new_tab if use_new else self.this_tab).setChecked(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("이동")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.addWidget(QLabel(f"대상: {scope}"))
        box.addWidget(self.url)
        box.addWidget(self.this_tab)
        box.addWidget(self.new_tab)
        note = QLabel("기타 브라우저 창은 '지금 탭' 방식만 되고, 주소창이 없는 창(앱 창 등)은 건너뜁니다. "
                      "지금 탭 방식은 그동안 마우스·키보드를 쓰지 마세요.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray")
        box.addWidget(note)
        box.addWidget(buttons)


class BroadcastDialog(QDialog):
    """일괄 입력 창: 글 + 특수 키 단추. 단추를 누르면 커서 자리에 {Enter} 같은 표시가 들어간다."""
    KEY_BUTTONS = ["Enter", "Shift+Enter", "Ctrl+Enter", "Tab", "Esc", "Backspace",
                   "Ctrl+A", "Ctrl+V", "Up", "Down", "F5", "대기 1"]

    def __init__(self, parent, count: int, last_text: str, mode: str = "find", hint: str = ""):
        super().__init__(parent)
        self.setWindowTitle("일괄 입력")
        self.resize(580, 500)
        self.edit = QPlainTextEdit(last_text)
        self.edit.selectAll()
        grid = QGridLayout()
        for i, name in enumerate(self.KEY_BUTTONS):
            button = QPushButton("{" + name + "}")
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, n=name: self.insert("{" + n + "}"))
            grid.addWidget(button, i // 6, i % 6)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet("color: gray")
        self.edit.textChanged.connect(self.update_preview)
        self.find_box = QRadioButton("입력칸을 찾아서 넣기 (커서가 없어도 — 보통 맨 아래 채팅 입력 막대)")
        self.at_cursor = QRadioButton("지금 커서가 있는 자리에 넣기")
        (self.at_cursor if mode == "cursor" else self.find_box).setChecked(True)
        self.hint = QLineEdit(hint)
        self.hint.setPlaceholderText("입력칸 이름에 든 낱말(예: 답글). 비우면 알아서 고름")
        self.hint.setToolTip("입력칸 이름이나 칸 안에 흐리게 보이는 글(자리표시)에 이 낱말이 든 칸만 고른다")
        self.find_box.toggled.connect(self.hint.setEnabled)
        self.hint.setEnabled(self.find_box.isChecked())
        hint_row = QHBoxLayout()
        hint_row.addSpacing(24)
        hint_row.addWidget(QLabel("칸 이름:"))
        hint_row.addWidget(self.hint)
        guide = QLabel(
            f"창 {count}개에 차례로 넣습니다. 창이 하나씩 앞으로 오니 그동안 마우스·키보드를 쓰지 마세요.\n"
            "특수 키는 중괄호로: {Enter} {Tab} {Esc} {Ctrl+A} {Shift+Enter} {F5} {Up} {대기 1.5}\n"
            "중괄호 글자 자체는 {{ }} 로 적습니다. 그냥 줄바꿈은 글 속 줄바꿈으로 들어갑니다.")
        guide.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("보내기")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.addWidget(guide)
        box.addWidget(self.find_box)
        box.addLayout(hint_row)
        box.addWidget(self.at_cursor)
        box.addWidget(self.edit)
        box.addLayout(grid)
        box.addWidget(self.preview)
        box.addWidget(buttons)
        self.update_preview()

    def insert(self, token: str):
        self.edit.insertPlainText(token)
        self.edit.setFocus()

    def update_preview(self):
        try:
            steps = parse_macro(self.edit.toPlainText())
            self.preview.setText("순서: " + (describe_macro(steps) or "(비어 있음)"))
            self.preview.setStyleSheet("color: gray")
        except ValueError as e:
            self.preview.setText(f"⚠ {e}")
            self.preview.setStyleSheet("color: #d04040")

    def accept(self):
        try:
            parse_macro(self.edit.toPlainText())
        except ValueError as e:
            QMessageBox.warning(self, "일괄 입력", str(e))
            return
        super().accept()

ROLE = Qt.ItemDataRole.UserRole
NAME_ROLE = Qt.ItemDataRole.UserRole + 1
TAG_ROLE = Qt.ItemDataRole.UserRole + 2
FOREIGN_ROLE = Qt.ItemDataRole.UserRole + 3
SCORE_ROLE = Qt.ItemDataRole.UserRole + 4   # 코덱스 칸: 0~100 수치(없으면 None, 사용 불가면 칸 글이 '×')
SPENT_ROLE = Qt.ItemDataRole.UserRole + 5   # 0열: 소진됐다 풀렸는데 아직 안 이어 감 → 이름 칸 빨간 점(ISSUE-081)
LIFTED_COLOR = QColor("#4fc1b0")
DEFAULT_HOTKEYS = {
    "show": "Ctrl+Alt+T",
    "toggle": "Ctrl+Alt+S",
    "sidebar": "Ctrl+Alt+B",
    "sidebar_view": "Ctrl+Alt+V",
    "sidebar_next": "Ctrl+Alt+PageDown",
    "sidebar_prev": "Ctrl+Alt+PageUp",
    "code_run": "Ctrl+Alt+R",
    "app_switch": "Hanja+RShift+`",
    **{f"shell_{i}": f"Ctrl+Alt+{i}" for i in range(1, 10)},   # 4~9 는 폴더를 그만큼 정했을 때만 잡음(ISSUE-189)
    "report": "Ctrl+Alt+Q",
    "close_paused": "Ctrl+Alt+W",   # 다 쓴 창(일시 중지·끝남) 한 번에 닫기(ISSUE-164·190)
    "answer": "Ctrl+Alt+A",         # 맨 위 물음 답 카드 열기(ISSUE-184)
    "assign": "Ctrl+Alt+N",         # 한 줄로 일 주기 카드 열기(ISSUE-185)
    "slot_0": "Alt+Shift+0",
    **{f"slot_{i}": f"Alt+Shift+{i}" for i in range(1, 9)},
}
HOTKEY_IDS = {
    "show": 0xB001,
    "toggle": 0xB002,
    "sidebar": 0xB003,
    "code_run": 0xB004,
    "sidebar_view": 0xB005,
    "sidebar_next": 0xB006,
    "sidebar_prev": 0xB007,
    "app_switch": 0xB008,
    "report": 0xB009,
    "shell_1": 0xB00A, "shell_2": 0xB00B, "shell_3": 0xB00C,
    **{f"shell_{i}": 0xB020 + i for i in range(4, 10)},
    "close_paused": 0xB00D,
    "answer": 0xB00E,
    "assign": 0xB00F,
    "slot_0": 0xB010,
    **{f"slot_{i}": 0xB010 + i for i in range(1, 9)},
}
SLOT_HOTKEY_BY_ID = {0xB010 + i: i for i in range(9)}
WORK_ALERT_COLOR = QColor("#ff6b6b")
DRAG = Qt.ItemFlag.ItemIsDragEnabled
DROP = Qt.ItemFlag.ItemIsDropEnabled
EDIT = Qt.ItemFlag.ItemIsEditable
ALERT_BG = QBrush(QColor("#ff9c9c"))


REPORT_KEEP_COUNT = 20
REPORT_AUTO_KEEP_COUNT = 10
REPORT_LOG_MINUTES = 30
REPORT_DIR_RE = re.compile(r"^\d{8}-\d{6}(?:-\d+)?$")
REPORT_AUTO_DIR_RE = re.compile(r"^\d{8}-\d{6}(?:-\d+)?-auto$")
REPORT_LOG_TS_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]")
REPORT_GIT_LOG_ARGS = (
    "log",
    "--since=3 days ago",
    "--format=%h %ad %s",
    "--date=format:%m-%d %H:%M",
    "--",
    "skills/util-chrome-profiles",
)


def _capture_all_screens() -> QImage | None:
    """모든 모니터를 합쳐 한 장의 QImage 로 캡처한다(UI 스레드 전용). 실패하면 None."""
    try:
        app = QApplication.instance()
        if app is None:
            return None
        screens = app.screens()
        if not screens:
            return None
        if len(screens) == 1:
            pm = screens[0].grabWindow(0)
            return None if pm.isNull() else pm.toImage()
        union = QRect()
        for scr in screens:
            union = union.united(scr.geometry())
        if union.isEmpty():
            return None
        canvas = QPixmap(union.size())
        canvas.fill(Qt.GlobalColor.black)
        painter = QPainter(canvas)
        try:
            for scr in screens:
                pm = scr.grabWindow(0)
                if not pm.isNull():
                    geom = scr.geometry()
                    painter.drawPixmap(geom.x() - union.x(), geom.y() - union.y(), pm)
        finally:
            painter.end()
        return canvas.toImage()
    except Exception:
        return None


def _visible_window_rect(hwnd: int) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """(창 전체 사각형, DWM 보이지 않는 테두리를 뺀 보이는 사각형)을 돌려준다(ISSUE-175)."""
    win_rect = tuple(win32gui.GetWindowRect(hwnd))
    try:
        frame = ctypes.wintypes.RECT()
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd,
            window_slots.DWMWA_EXTENDED_FRAME_BOUNDS,
            ctypes.byref(frame),
            ctypes.sizeof(frame),
        )
        if hr == 0 and frame.right > frame.left and frame.bottom > frame.top:
            return win_rect, (frame.left, frame.top, frame.right, frame.bottom)
    except Exception:
        pass
    return win_rect, win_rect


def _capture_foreground_window(manager_hwnd: int = 0) -> dict:
    """신고 단축키를 누른 순간의 맨 앞 창을 캡처한다. 매니저 창이면 빈 dict(ISSUE-175).

    반환: {"hwnd": int, "title": str, "image": QImage | None, "skip_reason": str}
    """
    try:
        hwnd = window_slots.foreground_window()
    except Exception:
        return {}
    if not hwnd:
        return {}
    if manager_hwnd and hwnd == manager_hwnd:
        return {}
    try:
        title = (win32gui.GetWindowText(hwnd) or "").strip()
    except Exception:
        title = ""
    if not title:
        title = "(제목 없음)"
    try:
        if win32gui.IsIconic(hwnd):
            return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "최소화됨"}
    except Exception:
        pass
    try:
        win_rect, vis_rect = _visible_window_rect(hwnd)
    except Exception as exc:
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": f"창 위치 확인 실패({type(exc).__name__})"}
    l, t, r, b = vis_rect
    if r <= l or b <= t:
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "창 크기가 없음"}
    try:
        vx = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
        vy = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
        vw = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
        vh = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
        if vw > 0 and vh > 0 and (r <= vx or l >= vx + vw or b <= vy or t >= vy + vh):
            return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "화면 밖"}
    except Exception:
        pass
    try:
        captured = capture_bits(hwnd)
    except Exception as exc:
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": f"캡처 실패({type(exc).__name__})"}
    if not captured:
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "캡처 결과 없음"}
    bits, w, h = captured
    if w <= 0 or h <= 0 or not bits:
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "캡처 결과 없음"}
    image = QImage(bits, w, h, w * 4, QImage.Format.Format_RGB32).copy()
    if image.isNull():
        return {"hwnd": hwnd, "title": title, "image": None, "skip_reason": "캡처 이미지 변환 실패"}
    # DWM 보이지 않는 테두리를 잘라내 보이는 창 사각형만 저장
    wl, wt, _wr, _wb = win_rect
    crop_x = max(0, l - wl)
    crop_y = max(0, t - wt)
    crop_w = min(w - crop_x, r - l)
    crop_h = min(h - crop_y, b - t)
    if crop_w > 0 and crop_h > 0 and (crop_x != 0 or crop_y != 0 or crop_w != w or crop_h != h):
        cropped = image.copy(crop_x, crop_y, crop_w, crop_h)
        if not cropped.isNull():
            image = cropped
    return {"hwnd": hwnd, "title": title, "image": image, "skip_reason": ""}


def _recent_text_log_lines(path: Path, cutoff: datetime) -> list[str]:
    if not path.is_file():
        return []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    kept: list[str] = []
    keep_cur = False
    for line in raw.splitlines():
        m = REPORT_LOG_TS_RE.match(line)
        if m:
            try:
                ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                keep_cur = ts >= cutoff
            except ValueError:
                keep_cur = False
        if keep_cur:
            kept.append(line)
    return kept


def _diag_event_files(diag_dir: Path) -> list[Path]:
    if not diag_dir.is_dir():
        return []

    def _sort_key(p: Path) -> tuple[int, int, str]:
        m = re.fullmatch(r"events\.(\d+)\.jsonl", p.name)
        if m:
            return (0, -int(m.group(1)), p.name)
        if p.name == "events.jsonl":
            return (1, 0, p.name)
        return (2, 0, p.name)

    files = [
        p for p in diag_dir.iterdir()
        if p.is_file() and (p.name.startswith("events.jsonl") or re.fullmatch(r"events\.\d+\.jsonl", p.name))
    ]
    return sorted(files, key=_sort_key)


def _recent_event_lines(diag_dir: Path, cutoff: datetime) -> list[str]:
    kept: list[str] = []
    for path in _diag_event_files(diag_dir):
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                ts_raw = item.get("time")
                if not isinstance(ts_raw, str):
                    continue
                ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                if ts.tzinfo is not None:
                    ts = ts.astimezone().replace(tzinfo=None)
                if ts >= cutoff:
                    kept.append(line)
            except (ValueError, TypeError):
                continue
    return kept


def _collect_recent_logs(base_dir: Path, now: datetime | None = None, minutes: int = REPORT_LOG_MINUTES) -> str:
    now_dt = now or datetime.now()
    cutoff = now_dt - timedelta(minutes=minutes)
    auto_lines = _recent_text_log_lines(base_dir / "automation.log", cutoff)
    err_lines = _recent_text_log_lines(base_dir / "error.log", cutoff)
    event_lines = _recent_event_lines(base_dir / "diagnostics", cutoff)
    parts = [
        f"=== automation.log (최근 {minutes}분) ===",
        "\n".join(auto_lines) if auto_lines else "(해당 기록 없음)",
        "",
        f"=== error.log (최근 {minutes}분) ===",
        "\n".join(err_lines) if err_lines else "(해당 기록 없음)",
        "",
        f"=== diagnostics/events.jsonl* (최근 {minutes}분) ===",
        "\n".join(event_lines) if event_lines else "(해당 기록 없음)",
        "",
    ]
    return "\n".join(parts)


def _run_git_readonly(args: list[str], cwd: Path, timeout: float = 5.0) -> str:
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _report_dir_for(reports_dir: Path, stamp: str, *, auto: bool = False) -> Path:
    suffix = "-auto" if auto else ""
    cand = reports_dir / f"{stamp}{suffix}"
    if not cand.exists():
        return cand
    i = 2
    while (reports_dir / f"{stamp}-{i}{suffix}").exists():
        i += 1
    return reports_dir / f"{stamp}-{i}{suffix}"


def _prune_old_reports(
    reports_dir: Path,
    keep: int = REPORT_KEEP_COUNT,
    keep_auto: int = REPORT_AUTO_KEEP_COUNT,
) -> list[Path]:
    if not reports_dir.is_dir():
        return []
    removed: list[Path] = []
    if keep >= 0:
        dirs = sorted(
            [p for p in reports_dir.iterdir() if p.is_dir() and REPORT_DIR_RE.fullmatch(p.name)],
            key=lambda p: p.name,
        )
        if len(dirs) > keep:
            for old in dirs[:len(dirs) - keep]:
                shutil.rmtree(old, ignore_errors=True)
                removed.append(old)
    if keep_auto >= 0:
        auto_dirs = sorted(
            [p for p in reports_dir.iterdir() if p.is_dir() and REPORT_AUTO_DIR_RE.fullmatch(p.name)],
            key=lambda p: p.name,
        )
        if len(auto_dirs) > keep_auto:
            for old in auto_dirs[:len(auto_dirs) - keep_auto]:
                shutil.rmtree(old, ignore_errors=True)
                removed.append(old)
    return removed


def write_problem_report(
    base_dir: Path,
    state_snapshot: dict,
    *,
    note: str = "",
    screen_image: QImage | None = None,
    front_image: QImage | None = None,
    front_title: str = "",
    front_skip_reason: str = "",
    writer_cfg_path: Path | None = None,
    repo_root: Path | None = None,
    now: datetime | None = None,
    keep: int = REPORT_KEEP_COUNT,
    keep_auto: int = REPORT_AUTO_KEEP_COUNT,
    auto: bool = False,
    minutes: int = REPORT_LOG_MINUTES,
) -> tuple[str, Path]:
    """문제 신고 묶음(5개 파일 + 앞 창이 매니저가 아니면 front.png)을 base_dir/reports/<YYYYMMDD-HHMMSS>/ 에 쓴다(ISSUE-151·175·183)."""
    now_dt = now or datetime.now()
    reports_dir = Path(base_dir) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = now_dt.strftime("%Y%m%d-%H%M%S")
    folder = _report_dir_for(reports_dir, stamp, auto=auto)
    folder.mkdir(parents=True, exist_ok=True)
    folder_name = folder.name

    # 1. screen.png (실패 시 건너뜀)
    if screen_image is not None and not screen_image.isNull():
        try:
            screen_image.save(str(folder / "screen.png"), "PNG")
        except Exception:
            pass

    # 1b. front.png (매니저가 아닌 맨 앞 창, ISSUE-175)
    front_saved = False
    if front_image is not None and not front_image.isNull():
        try:
            front_saved = bool(front_image.save(str(folder / "front.png"), "PNG"))
        except Exception:
            front_saved = False
            if not front_skip_reason:
                front_skip_reason = "파일 저장 실패"

    # 2. log.txt (최근 30분)
    log_text = _collect_recent_logs(Path(base_dir), now=now_dt, minutes=minutes)
    (folder / "log.txt").write_text(log_text, encoding="utf-8")

    # 3. state.json (비밀값 제외, writer.json·커밋·작업 사본 여부 포함)
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[2]
    cfg_file = Path(writer_cfg_path) if writer_cfg_path is not None else CONFIG
    writer_info = writer_lock.read_writer(writer_lock.writer_path(cfg_file))
    code_commit = _run_git_readonly(["rev-parse", "HEAD"], root)
    state_data = dict(state_snapshot)
    state_data.setdefault("captured_at", now_dt.strftime("%Y-%m-%d %H:%M:%S"))
    state_data["folder"] = f"reports/{folder_name}"
    state_data["writer"] = writer_info
    state_data["code_commit"] = code_commit
    state_data.setdefault("worktree_read_only", _is_worktree_read_only())
    (folder / "state.json").write_text(
        json.dumps(state_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 4. commits.txt (최근 3일 이 스킬 커밋)
    commits = _run_git_readonly(list(REPORT_GIT_LOG_ARGS), root)
    (folder / "commits.txt").write_text((commits + "\n") if commits else "", encoding="utf-8")

    # 5. README.txt (시각·PC 이름·선생님이 적은 한 줄·앞 창)
    clean_note = " ".join(str(note or "").splitlines()).strip()
    readme_lines = [
        f"시각: {now_dt.strftime('%Y-%m-%d %H:%M:%S')}",
        f"PC: {writer_lock.this_pc()}",
        f"메모: {clean_note or '(비어 있음)'}",
        f"폴더: reports/{folder_name}",
    ]
    clean_front_title = " ".join(str(front_title or "").splitlines()).strip()
    if front_saved:
        readme_lines.append(f"앞 창: {clean_front_title or '(제목 없음)'} (front.png)")
    elif front_skip_reason:
        suffix = f" ({clean_front_title})" if clean_front_title else ""
        readme_lines.append(f"앞 창 캡처 못 함 — {front_skip_reason}{suffix}")
    (folder / "README.txt").write_text("\n".join(readme_lines) + "\n", encoding="utf-8")

    _prune_old_reports(reports_dir, keep=keep, keep_auto=keep_auto)
    return folder_name, folder


def to_qimage(captured) -> QImage | None:
    if not captured:
        return None
    bits, w, h = captured
    image = QImage(bits, w, h, w * 4, QImage.Format.Format_RGB32).copy()
    return image.scaled(THUMB_W, THUMB_H, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


def signature(image: QImage) -> bytes:
    small = image.scaled(32, 32).convertToFormat(QImage.Format.Format_Grayscale8)
    return bytes(small.constBits())[:1024]


def difference(a: bytes, b: bytes) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / max(len(a), 1)


class ProfileNameDelegate(QStyledItemDelegate):
    """0열 왼쪽 벽에 (태그) 를 바짝 붙여 그리고, 프로필 이름은 그룹명 바로 아래 가까이 일직선으로 정렬한다."""

    NAME_START_X = 46

    def __init__(self, tree: QTreeWidget):
        super().__init__(tree)
        self.tree = tree

    def _has_any_tag(self) -> bool:
        if hasattr(self.tree, "has_any_tag"):
            return self.tree.has_any_tag()
        for i in range(self.tree.topLevelItemCount()):
            grp = self.tree.topLevelItem(i)
            for j in range(grp.childCount()):
                if grp.child(j).data(0, TAG_ROLE):
                    return True
        return False

    def paint(self, painter, option, index):
        self._paint_name(painter, option, index)
        spent = index.data(SPENT_ROLE)
        if spent:   # 소진됐다 풀림 — 이어 갈 것(ISSUE-081), 이어서 처리 중이면 노란 점(ISSUE-180)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#f5b942" if spent == "resuming" else "#ff5c5c"))
            r = option.rect
            painter.drawEllipse(QRect(r.right() - 9, r.y() + 2, 6, 6))
            painter.restore()

    def _paint_name(self, painter, option, index):
        if not index.data(ROLE) or not self._has_any_tag():
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        painter.save()
        rect = opt.rect
        tag = str(index.data(TAG_ROLE) or "").strip()
        if tag:
            tag_rect = QRect(2, rect.y(), self.NAME_START_X - 4, rect.height())
            painter.setPen(QColor("#8ab4f8"))
            tag_txt = opt.fontMetrics.elidedText(f"({tag})", Qt.TextElideMode.ElideRight, tag_rect.width())
            painter.drawText(tag_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, tag_txt)
        name_x = max(self.NAME_START_X, 20)
        name_rect = QRect(name_x, rect.y(), max(rect.right() - name_x - 4, 10), rect.height())
        color = opt.palette.highlightedText().color() if (opt.state & QStyle.StateFlag.State_Selected) else opt.palette.text().color()
        painter.setPen(color)
        name_txt = opt.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, name_rect.width())
        painter.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name_txt)
        painter.restore()


class WheelGuard(QObject):
    """눌러서 고르지 않은 선택 상자·숫자 칸은 휠로 값이 안 바뀌게 — 화면을 굴리다 지나가며 모드·권한 단계·숫자가
    바뀌고 곧바로 저장되던 문제(ISSUE-100, 교사 "설정이 저장이 안 된다, 오늘 세 번 바꿨다"). 칸을 눌러 초점이 있으면 휠도 됨."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            # 가로 스크롤 줄(_HScrollArea) 안이면 막은 휠을 가로 스크롤로 넘긴다(ISSUE-174).
            p = obj.parentWidget() if hasattr(obj, "parentWidget") else None
            while p is not None:
                if isinstance(p, _HScrollArea):
                    if p._scroll_wheel(event):
                        return True
                    break
                p = p.parentWidget()
            event.ignore()
            return True
        return False


def guard_wheel(*widgets) -> None:
    guard = WheelGuard(widgets[0])   # 첫 칸이 주인 — 함께 사라짐
    for w in widgets:
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)   # 휠로는 초점을 안 받게
        w.installEventFilter(guard)


class _WheelActivityWatch(QObject):
    """마우스 휠 움직임 시각을 기록하되 스크롤 자체는 막지 않는다(ISSUE-137 2차)."""

    def __init__(self, parent, on_wheel):
        super().__init__(parent)
        self._on_wheel = on_wheel

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            self._on_wheel()
        return False


class _FlowLayout(QLayout):
    """창이 좁아지면 단추가 다음 줄로 넘어가 최소 폭을 줄이는 흐름 배치(ISSUE-139)."""

    def __init__(self, parent=None, spacing: int = 4):
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = eff.x(), eff.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width()
            if next_x - 1 > eff.right() and line_h > 0:
                x = eff.x()
                y += line_h + self._spacing
                next_x = x + hint.width()
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x + self._spacing
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class _HScrollArea(QScrollArea):
    """가로로만 스크롤하고 세로 높이는 내용에 맞추는 설정 칸 감싸개(ISSUE-139).
    세로·가로·Shift+휠을 가로 스크롤로 바꾼다(ISSUE-174)."""

    def __init__(self, inner: QWidget, parent=None):
        super().__init__(parent)
        self.setWidget(inner)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._sync_height()
        self.viewport().installEventFilter(self)
        if inner is not None:
            self._watch_tree(inner)

    def _watch_tree(self, root: QWidget) -> None:
        if root is self.horizontalScrollBar() or root is self.verticalScrollBar():
            return
        root.installEventFilter(self)
        for child in root.findChildren(QWidget):
            if child is not self.horizontalScrollBar() and child is not self.verticalScrollBar():
                child.installEventFilter(self)

    def _scroll_wheel(self, event) -> bool:
        """가로 스크롤이 필요할 때 휠 움직임을 가로 스크롤로 바꾼다. 처리했으면 True."""
        sb = self.horizontalScrollBar()
        if sb is None or sb.maximum() <= 0:
            return False
        pd = event.pixelDelta()
        ad = event.angleDelta()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if not pd.isNull():
            if shift:
                step = pd.y() if pd.y() != 0 else pd.x()
            elif pd.x() != 0 and abs(pd.x()) >= abs(pd.y()):
                step = pd.x()
            else:
                step = pd.y()
            if step == 0:
                return False
            sb.setValue(sb.value() - step)
            event.accept()
            return True
        dx, dy = ad.x(), ad.y()
        if shift:
            delta = dy if dy != 0 else dx
        elif dx != 0 and abs(dx) >= abs(dy):
            delta = dx
        else:
            delta = dy
        if delta == 0:
            return False
        single = max(sb.singleStep(), 20)
        step = round(delta / 120.0 * single * 3)
        if step == 0:
            step = 1 if delta > 0 else -1
        sb.setValue(sb.value() - step)
        event.accept()
        return True

    def wheelEvent(self, event):
        if not self._scroll_wheel(event):
            event.ignore()

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.Type.ChildAdded:
            child = event.child()
            if isinstance(child, QWidget):
                self._watch_tree(child)
        elif etype == QEvent.Type.Wheel:
            inner = self.widget()
            if obj is self.viewport() or obj is inner or (isinstance(obj, QWidget) and inner is not None and inner.isAncestorOf(obj)):
                if isinstance(obj, (QComboBox, QSpinBox, QDoubleSpinBox)) and obj.hasFocus():
                    return False
                if self._scroll_wheel(event):
                    return True
                event.ignore()
                return False
        return super().eventFilter(obj, event)

    def _target_height(self) -> int:
        w = self.widget()
        base = w.sizeHint().height() if w else 0
        if w and self.viewport().width() < w.minimumSizeHint().width():
            sb_h = self.horizontalScrollBar().sizeHint().height()
            if sb_h <= 0:
                sb_h = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
            return base + sb_h + 2
        return base

    def _sync_height(self) -> None:
        h = self._target_height()
        if h > 0 and self.maximumHeight() != h:
            self.setFixedHeight(h)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_height()

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self._target_height())

    def sizeHint(self) -> QSize:
        w = self.widget()
        return QSize(w.sizeHint().width() if w else 0, self._target_height())


class _PowerRequestsReader(QObject):
    """관리자 작업 실행·결과 파일 읽기를 뒤 스레드에서 수행한다(ISSUE-133 2단계)."""
    done = Signal(int, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, seq: int) -> None:
        self.busy = True
        threading.Thread(
            target=self._run, args=(seq,), name="power-requests-reader", daemon=True
        ).start()

    def _run(self, seq: int) -> None:
        try:
            req_res = power.run_requests_task()
            overrides = power.read_requests_override() if req_res[0] is not None else []
        except Exception as exc:
            req_res = (None, f"잠을 막는 목록 읽기 오류: {exc}")
            overrides = []
        finally:
            self.busy = False
        try:
            self.done.emit(seq, req_res, overrides)
        except RuntimeError:
            pass


class PowerDialog(QDialog):
    """PC 전원(절전) 설정 보기·절전 시간 바꾸기 대화 상자(ISSUE-133 1·2단계)."""

    def __init__(self, parent, awake_status_fn=None):
        super().__init__(parent)
        self.setWindowTitle("전원(절전) 관리")
        self.resize(520, 540)
        self._awake_status_fn = awake_status_fn
        self._power_data: dict[str, dict[str, int | None]] = {}
        self._req_seq = 0
        self._closed = False
        self._requests_reader = _PowerRequestsReader(self)
        self._requests_reader.done.connect(self._on_requests_loaded)

        layout = QVBoxLayout(self)

        self.table = QTableWidget(len(power.POWER_SETTINGS), 2, self)
        self.table.setHorizontalHeaderLabels(["전원 연결 (AC)", "배터리 (DC)"])
        self.table.setVerticalHeaderLabels([label for _k, _s, _st, label in power.POWER_SETTINGS])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setMinimumHeight(118)
        self.table.setMaximumHeight(140)
        layout.addWidget(self.table)

        self.awake_label = QLabel()
        self.awake_label.setWordWrap(True)
        layout.addWidget(self.awake_label)

        req_hdr = QHBoxLayout()
        req_hdr.addWidget(QLabel("지금 잠을 막는 것 (powercfg /requests):"))
        req_hdr.addStretch()
        self.install_task_btn = QPushButton("관리자 작업 설치…")
        self.install_task_btn.setToolTip(
            f"작업 스케줄러에 관리자 작업({power.REQUESTS_TASK_NAME})을 한 번 등록합니다."
        )
        self.install_task_btn.clicked.connect(self.install_requests_task)
        req_hdr.addWidget(self.install_task_btn)
        layout.addLayout(req_hdr)

        self.requests_box = QPlainTextEdit()
        self.requests_box.setReadOnly(True)
        self.requests_box.setMinimumHeight(75)
        self.requests_box.setMaximumHeight(115)
        layout.addWidget(self.requests_box)

        layout.addWidget(QLabel("무시 목록 (powercfg /requestsoverride):"))
        self.override_box = QPlainTextEdit()
        self.override_box.setReadOnly(True)
        self.override_box.setMinimumHeight(60)
        self.override_box.setMaximumHeight(95)
        layout.addWidget(self.override_box)

        change_row = QHBoxLayout()
        change_row.addWidget(QLabel("절전 시간 바꾸기:"))
        self.power_source = QComboBox()
        self.power_source.addItem("전원 연결 (AC)", True)
        self.power_source.addItem("배터리 (DC)", False)
        change_row.addWidget(self.power_source)
        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(0, 9999)
        self.minutes_spin.setSuffix(" 분")
        self.minutes_spin.setToolTip("0분 = 절전 안 함")
        change_row.addWidget(self.minutes_spin)
        change_row.addWidget(QLabel("(0=안 함)"))
        self.change_btn = QPushButton("바꾸기")
        self.change_btn.clicked.connect(self.apply_standby)
        change_row.addWidget(self.change_btn)
        layout.addLayout(change_row)
        guard_wheel(self.power_source, self.minutes_spin)

        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: gray")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        bottom = QHBoxLayout()
        self.refresh_btn = QPushButton("새로고침")
        self.refresh_btn.clicked.connect(self.refresh)
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(self.refresh_btn)
        bottom.addStretch()
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        self.refresh()
        self._sync_spin_from_table()
        self.power_source.currentIndexChanged.connect(self._sync_spin_from_table)

    def done(self, result: int) -> None:
        self._closed = True
        super().done(result)

    def closeEvent(self, event) -> None:
        self._closed = True
        super().closeEvent(event)

    def _sync_spin_from_table(self):
        ac = bool(self.power_source.currentData())
        val = (self._power_data.get("standby") or {}).get("ac" if ac else "dc")
        if isinstance(val, int):
            self.minutes_spin.setValue(val)

    def _apply_requests_text(self, items: list[str] | None, note: str) -> None:
        if items is None:
            self.requests_box.setPlainText(note)
        elif not items:
            self.requests_box.setPlainText("없음 (잠을 막는 요청이 없습니다)")
        else:
            self.requests_box.setPlainText("\n".join(items))

    def _on_requests_loaded(self, seq: int, req_res, overrides) -> None:
        if self._closed or seq != self._req_seq:
            return
        self.refresh_btn.setEnabled(True)
        items, note = req_res
        self._apply_requests_text(items, note)
        if items is None:
            self.override_box.setPlainText(note)
        elif not overrides:
            self.override_box.setPlainText("없음 (무시 등록된 항목이 없습니다)")
        else:
            self.override_box.setPlainText("\n".join(overrides))
        confirm_signal(133, f"전원 대화상자(관리자 작업): 요청 {len(items) if items is not None else '미확인'} · 무시 {len(overrides) if overrides is not None else '미확인'}")

    def refresh(self):
        self._power_data = power.read_power()
        for row, (key, _sub, _setting, _label) in enumerate(power.POWER_SETTINGS):
            vals = self._power_data.get(key) or {}
            for col, kind in enumerate(("ac", "dc")):
                item = QTableWidgetItem(power.format_minutes(vals.get(kind)))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, col, item)

        awake_text = self._awake_status_fn() if callable(self._awake_status_fn) else "안 막음"
        self.awake_label.setText(f"매니저가 잠을 막는 중?: {awake_text}")

        if not power.requests_task_installed():
            self._req_seq += 1
            self.install_task_btn.setVisible(True)
            self.refresh_btn.setEnabled(True)
            items, note = power.read_requests()
            self._apply_requests_text(items, note)
            if items is None:
                self.override_box.setPlainText(power.ADMIN_REQUIRED_MSG)
            else:
                self.override_box.setPlainText("관리자 작업 설치 후 확인할 수 있습니다.")
            ac = power.format_minutes((self._power_data.get("standby") or {}).get("ac"))
            dc = power.format_minutes((self._power_data.get("standby") or {}).get("dc"))
            confirm_signal(133, f"전원 대화상자: AC {ac} · DC {dc} · 작업설치 없음 · 요청 {len(items) if items is not None else '관리자필요'}")
            return

        self.install_task_btn.setVisible(False)
        if self._requests_reader.busy:
            return
        self._req_seq += 1
        self.refresh_btn.setEnabled(False)
        self.requests_box.setPlainText("관리자 작업으로 읽는 중…")
        self.override_box.setPlainText("관리자 작업으로 읽는 중…")
        self._requests_reader.start(self._req_seq)

    def install_requests_task(self):
        answer = QMessageBox.question(
            self,
            "관리자 작업 설치",
            "잠을 막는 목록과 무시 목록을 읽으려면 작업 스케줄러에\n"
            f"관리자 권한 작업({power.REQUESTS_TASK_NAME})을 한 번 등록해야 합니다.\n\n"
            "Windows 가 관리자 허용 창(UAC)을 한 번 띄웁니다.\n"
            "계속할까요?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok, msg = power.install_requests_task()
        confirm_signal(133, f"전원 관리자 작업 설치: {'성공' if ok else '실패'}")
        if ok:
            self.status_label.setText(msg)
            self.refresh()
        else:
            self.status_label.setText(msg)
            QMessageBox.warning(self, "관리자 작업 설치 실패", msg)

    def apply_standby(self):
        ac = bool(self.power_source.currentData())
        minutes = int(self.minutes_spin.value())
        target_name = "전원 연결(AC)" if ac else "배터리(DC)"
        value_text = power.format_minutes(minutes)
        answer = QMessageBox.question(
            self,
            "절전 시간 바꾸기",
            f"절전(대기) 시간을 바꿀까요?\n\n대상: {target_name}\n새 시간: {value_text}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if power.set_standby(minutes, ac=ac):
            self.refresh()
            self._sync_spin_from_table()
            self.status_label.setText(f"바꿈: {target_name} 절전 → {value_text}")
        else:
            reason = power.last_error() or "powercfg 실행에 실패했습니다(권한 또는 설정 확인 필요)."
            QMessageBox.warning(self, "절전 시간 바꾸기 실패", f"절전 시간을 바꾸지 못했습니다.\n\n이유: {reason}")


CODEX_COL = QUOTA_SERVICES["codex"][1]
SCORE_STEP = 5   # 끌 때는 5 단위(막대가 좁아 1 단위는 맞추기 어려움), Ctrl+휠은 1 단위


class CodexScoreDelegate(QStyledItemDelegate):
    """코덱스 칸 한 줄: 왼쪽 0~100 막대(끌어서 바로 적는 스크러버), 오른쪽 갱신 날짜(ISSUE-080)."""

    @staticmethod
    def bar_rect(rect: QRect) -> QRect:
        w = max(40, min(64, rect.width() // 2))
        return QRect(rect.x() + 3, rect.y() + 3, w, max(rect.height() - 6, 8))

    @staticmethod
    def value_at(rect: QRect, x: int) -> int:
        bar = CodexScoreDelegate.bar_rect(rect)
        raw = (x - bar.x()) / max(bar.width(), 1) * 100
        return max(0, min(100, int(round(raw / SCORE_STEP)) * SCORE_STEP))

    @staticmethod
    def scrubbable(index) -> bool:
        return bool(index.siblingAtColumn(0).data(ROLE)) and index.data(Qt.ItemDataRole.DisplayRole) != "×"

    def paint(self, painter, option, index):
        if not self.scrubbable(index):
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        score = index.data(SCORE_ROLE)
        bar = self.bar_rect(opt.rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#46526a"))
        painter.setBrush(QColor("#232a37"))
        painter.drawRoundedRect(bar, 3, 3)
        if isinstance(score, int):
            fill = QRect(bar.x(), bar.y(), int(bar.width() * score / 100), bar.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#3d7bd9"))
            painter.drawRoundedRect(fill, 3, 3)
        painter.setPen(QColor("#e8ecf2") if isinstance(score, int) else QColor("#8a95a8"))
        painter.drawText(bar, Qt.AlignmentFlag.AlignCenter, str(score) if isinstance(score, int) else "–")
        if text:
            selected = bool(opt.state & QStyle.StateFlag.State_Selected)
            painter.setPen(opt.palette.highlightedText().color() if selected else opt.palette.text().color())
            date_rect = QRect(bar.right() + 6, opt.rect.y(), max(opt.rect.right() - bar.right() - 8, 4), opt.rect.height())
            painter.drawText(date_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             opt.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, date_rect.width()))
        painter.restore()


class Tree(QTreeWidget):
    def __init__(self, on_drop):
        super().__init__()
        self.on_drop = on_drop
        self.setIndentation(14)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHeaderLabels(["그룹 / 프로필", "창", "작업자 · 작업 · 상태", "코덱스", "안티그래비티"])
        self.setItemDelegateForColumn(0, ProfileNameDelegate(self))
        self.setItemDelegateForColumn(CODEX_COL, CodexScoreDelegate(self))
        self.setColumnWidth(0, 240)
        self.setColumnWidth(WINDOW_COL, WINDOW_COL_DEFAULT_WIDTH)
        self.setColumnWidth(WORK_COL, 280)
        self.setColumnWidth(3, 130)
        self.setColumnWidth(4, 105)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)  # 이름 바꾸기는 F2 로만
        root = self.invisibleRootItem()
        root.setFlags(root.flags() & ~DROP)  # 프로필은 그룹 안으로만 떨어진다.
        self.on_quota_fill = None
        self.on_score = None   # (item, 값, 끝났는지) — 코덱스 막대(ISSUE-080)
        self._scrub = None
        self._fill_drag = None
        self._fill_highlighted: list[tuple[QTreeWidgetItem, int]] = []
        self.was_selected_on_press = False
        self._has_tags: bool | None = None
        model = self.model()
        model.dataChanged.connect(self._invalidate_tag_cache)
        model.rowsInserted.connect(self._invalidate_tag_cache)
        model.rowsRemoved.connect(self._invalidate_tag_cache)
        model.modelReset.connect(self._invalidate_tag_cache)

    def _invalidate_tag_cache(self, *_):
        self._has_tags = None

    def has_any_tag(self) -> bool:
        if self._has_tags is None:
            self._has_tags = any(
                self.topLevelItem(i).child(j).data(0, TAG_ROLE)
                for i in range(self.topLevelItemCount())
                for j in range(self.topLevelItem(i).childCount())
            )
        return self._has_tags

    def _visible_profile_items(self) -> list[QTreeWidgetItem]:
        out = []
        for i in range(self.topLevelItemCount()):
            grp = self.topLevelItem(i)
            for j in range(grp.childCount()):
                ch = grp.child(j)
                if ch.data(0, ROLE):
                    out.append(ch)
        return out

    def _items_between(self, start_item: QTreeWidgetItem, end_item: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        items = self._visible_profile_items()
        if start_item not in items or end_item not in items:
            return [start_item] if start_item.data(0, ROLE) else []
        i0, i1 = items.index(start_item), items.index(end_item)
        lo, hi = min(i0, i1), max(i0, i1)
        return items[lo:hi + 1]

    def _clear_fill_highlight(self):
        for it, col in self._fill_highlighted:
            it.setBackground(col, QBrush())
        self._fill_highlighted.clear()

    def _highlight_fill(self, start_item: QTreeWidgetItem, end_item: QTreeWidgetItem, col: int):
        self._clear_fill_highlight()
        brush = QBrush(QColor("#2b4a70"))
        for it in self._items_between(start_item, end_item):
            it.setBackground(col, brush)
            self._fill_highlighted.append((it, col))

    def _score_bar_at(self, pos) -> tuple[QTreeWidgetItem | None, QRect | None]:
        """pos 가 코덱스 칸 왼쪽 막대 위면 (줄, 칸 사각형)."""
        idx = self.indexAt(pos)
        if idx.column() != CODEX_COL or not CodexScoreDelegate.scrubbable(idx):
            return None, None
        rect = self.visualRect(idx)
        return (self.itemFromIndex(idx), rect) if CodexScoreDelegate.bar_rect(rect).contains(pos) else (None, None)

    def _scrub_to(self, item: QTreeWidgetItem, rect: QRect, x: int, done: bool) -> None:
        value = CodexScoreDelegate.value_at(rect, x)
        item.setData(CODEX_COL, SCORE_ROLE, value)   # 끄는 동안 바로 보이게
        if self.on_score:
            self.on_score(item, value, done)

    def mousePressEvent(self, event):
        self.was_selected_on_press = False
        if event.button() == Qt.MouseButton.LeftButton and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            item, rect = self._score_bar_at(event.pos())
            if item is not None:   # 막대를 누르면 그 자리 값 — 끄는 동안 따라감, 선택·끌어 옮기기는 안 함
                self._scrub = (item, rect)
                self._scrub_to(item, rect, event.pos().x(), False)
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.indexAt(event.pos())
            item = self.itemFromIndex(idx)
            col = idx.column()
            if event.modifiers() == Qt.KeyboardModifier.NoModifier and item and item.data(0, ROLE):
                self.was_selected_on_press = bool(item.isSelected() and len(self.selectedItems()) == 1)
                if col in QUOTA_COLS:
                    self._fill_drag = (item, col, item)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._scrub:
            self._scrub_to(*self._scrub, event.pos().x(), False)
            return
        if self._fill_drag:
            start_item, col, _ = self._fill_drag
            cur = self.itemAt(event.pos())
            if cur and cur.data(0, ROLE):
                self._fill_drag = (start_item, col, cur)
                self._highlight_fill(start_item, cur, col)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._scrub:
            item, rect = self._scrub
            self._scrub = None
            self._scrub_to(item, rect, event.pos().x(), True)
            return
        if self._fill_drag:
            start_item, col, end_item = self._fill_drag
            self._fill_drag = None
            self._clear_fill_highlight()
            if end_item is not start_item and self.on_quota_fill:
                targets = self._items_between(start_item, end_item)
                self.on_quota_fill(start_item, targets, col)
                super().mouseReleaseEvent(event)
                return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            item, _rect = self._score_bar_at(event.position().toPoint())
            if item is not None:   # 막대 위 Ctrl+휠 = 1씩(그냥 휠은 트리 스크롤, ISSUE-099)
                cur = item.data(CODEX_COL, SCORE_ROLE)
                step = 1 if event.angleDelta().y() > 0 else -1 if event.angleDelta().y() < 0 else 0
                value = max(0, min(100, (cur if isinstance(cur, int) else 0) + step))
                item.setData(CODEX_COL, SCORE_ROLE, value)
                if self.on_score:
                    self.on_score(item, value, True)
                event.accept()
                return
        super().wheelEvent(event)

    def dropEvent(self, event):
        super().dropEvent(event)
        self.on_drop()


WINDOW_TITLE = "Chrome·Edge 프로필 매니저"


class Manager(QMainWindow):
    confirm_signal = staticmethod(confirm_signal)

    def __init__(self):
        super().__init__()
        self._worktree_read_only = _is_worktree_read_only()
        self.setWindowTitle(("[작업 사본 — 읽기 전용] " if self._worktree_read_only else "") + WINDOW_TITLE)
        if self._worktree_read_only:
            automation_log("작업 사본 매니저 — 공유 설정 읽기 전용", [str(Path(__file__).resolve())])
        self.resize(1200, 720)
        self.profile_info = load_profiles()
        self.profile_links = config_merge.load_links(PROFILE_LINKS)   # 로그인 안 한 프로필 → 사용자가 알려 준 계정(이 PC 만)
        self.profiles = {key: info["name"] for key, info in self.profile_info.items()}  # 키 → 표시 이름
        self.aumids = aumid_table(self.profile_info)
        self.config_warning = ""
        try:
            self.cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.cfg = {}
        except Exception:  # 깨진 설정은 지우지 않고 따로 남긴다(빈 설정으로 덮어써 그룹이 사라지지 않게)
            broken = CONFIG.with_name(f"config.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
            try:
                os.replace(CONFIG, broken)
            except OSError:
                pass
            self.cfg = {}
            self.config_warning = f"설정 파일이 깨져 있어 빈 설정으로 시작했습니다. 원래 파일: {broken.name}"
        self.work_chats_dir = CONFIG.parent
        self.work_chats_records = work_chats.merge_files(self.work_chats_dir)
        self._last_work_chat_write = 0.0
        self.cfg_base = copy.deepcopy(self.cfg)   # 마지막으로 읽거나 쓴 파일 내용(저장 때 '이 PC 가 바꾼 것'만 가리려고)
        self._take_own_pending()
        automation_log("설정 읽음 — 켤 때", [", ".join(f"{k}={self.cfg.get(k, '<없음>')}" for k in SETTING_KEYS)])   # ISSUE-100
        self.cfg_mtime = self.config_mtime()
        self.cfg_stamp = self._config_stamp_only()
        self._cfg_hash_cache: tuple[tuple[int, int] | None, str] | None = None
        self._writer_cache: tuple[tuple[int, int] | None, dict | None] | None = None
        self._ui_slow_logged: dict[str, float] = {}
        self._work_row_sigs: dict[int, tuple] = {}
        self._auto_title_at: dict[str, float] = {}
        self._auto_title_set: dict[str, str] = {}
        self._title_seen: dict[str, str] = {}
        self._main_tree_scroll_at: float | None = None
        self._taskbar_grouped: set[int] = set()
        self._conflict_seen: tuple = ()   # 이미 훑은 OneDrive 충돌 사본 (이름, 수정 시각)(ISSUE-065)
        self._pending_seen: tuple = ()
        self.writer_role = False          # 이 PC 가 공유 설정 저장 담당인지(ISSUE-066)
        self._mode_touched = False        # 이 프로세스에서 사람이 모드·자동화 칸을 바꿨나 — 안 바꿨으면 모드를 파일에 바꿔 쓰지 않음(ISSUE-102)
        self._awake = False               # 시각 예약 때문에 절전을 막는 중인지(ISSUE-068)
        self._wake_at: str | None = None  # 등록한 깨우기 작업 시각('' 없음, None 아직 모름)
        self._takeover_since: float | None = None
        self._writer_since: str | None = None
        self._adopt_source: dict | None = None   # 담당이 아닐 때 받아들일 병합 결과(파일에는 안 씀)
        self.check_writer(flush=False)
        self._adopt_pending = False
        self._tree_columns_dirty = False
        self.last_broadcast = ""
        self.apply_cfg_defaults()
        config_merge.apply_links(self.profile_info, self.profile_links, self.cfg["account_links"])
        self.repo_status: dict[str, str] = {}    # 작업자 이름 → 마지막 일지 줄(work_status.py)
        self.repo_reader = RepoStatusReader()
        self.repo_reader.done.connect(lambda res: self.timed("repo_done", self.on_repo_status, res))
        self.dark_worker = DarkModeWorker()   # 모든 프로필 어둡게(ISSUE-076)
        self.dark_worker.progress.connect(lambda text: self.statusBar().showMessage(text, 15000))
        self.dark_worker.done.connect(self.on_dark_done)
        self.task_boards: dict[str, dict] = {}   # 그룹 → 저장소 작업표(ISSUE-046)
        self.task_boards_ver: int = 0
        self.chat_items: dict[str, dict] = self.load_chat_items()   # 대화 주소 → 맡김표 항목
        self.board_reader = TaskBoardReader()
        self.board_reader.done.connect(lambda res: self.timed("board_done", self.on_task_boards, res))
        self._single_board_reader = TaskBoardReader()
        self._single_board_reader.done.connect(self._on_single_task_board)
        self.task_done_worker = TaskDoneWorker()
        self.task_done_worker.done.connect(self._on_task_done_finished)
        self._code_run_signals = _CodeRunSignals(self)
        self._code_run_signals.done.connect(self._on_code_run_done)
        self._code_run_thread: threading.Thread | None = None
        self.key_of_sid = {info["sid"]: key for key, info in self.profile_info.items()}
        self.reset_foreign()
        self.cfg_from_file()
        self.popup = Popup()
        self.reply_toast = ReplyToast()
        self._notices: list[tuple[str, str, float | None, bool]] = []   # 모아 띄울 알림
        self._reply_notices: list[tuple[int, str, str]] = []
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self.flush_notices)
        self.dashboard: dashboard.DashboardServer | None = None   # 현황판(켤 때 만든다)
        self._dashboard_at = 0.0
        self._state_cache: tuple[float, float, int, dict] | None = None
        self._history_cache: dict[str, tuple[tuple, dict]] = {}
        self._tab_rows_cache: dict[str, tuple[tuple, str, dict, int]] = {}
        self._last_history_ms: float = 0.0
        self.dashboard_log: list[dict] = []   # 현황판 단추를 처리한 결과(메모리에만) — 현황판·Claude Code 가 확인
        self._dashboard_seq = 0
        self.title_suggestions: dict[int, dict] = {}   # hwnd → {"title"|"error"|"busy"} (Gemini 요약 제목 제안, 메모리에만)
        self.pending_continue: dict[str, float] = {}   # 다시 열면 '계속'·'다시 시도'를 누를 프로필 키 → 기한(ISSUE-039·053·179)
        self.resume_session: dict | None = None        # ISSUE-179: 소진 이어서 묶음(병렬 열기·결과 집계)
        self._resume_opened_at: dict[str, float] = {}  # key → 창이 처음 뜬 시각(기한 3분 기준)
        self._resume_wake_at: dict[str, float] = {}    # key → 마지막 깨우기 시각(5초 간격)
        self._resume_waking: dict[int, dict] = {}      # hwnd → 비차단 깨우기 상태(QTimer)
        self._resume_read_busy: set[int] = set()       # BackgroundCall 로 읽는 중인 hwnd
        self._resume_read_jobs: set[BackgroundCall] = set()  # GC 방지
        self._resume_typing_queue: list[dict] = []     # 단추가 없어 입력이 필요한 창 대기줄(한 번에 하나)
        self._resume_typing_active: dict | None = None # 지금 입력 중인 창
        self._resume_reply_watch: dict[str, dict] = {} # key → 입력 후 답 시작 비차단 확인
        self._auto_resume_cooldown = None
        self._auto_resume_started: dict[str, float] = {}
        self._auto_resume_wait_count: int = 0
        self._auto_resume_prev_cd: dict[str, float | None] = {}
        self._slot_free_busy: bool = False
        self._slot_free_jobs: set[BackgroundCall] = set()
        self._resume_failure_jobs: set[BackgroundCall] = set()
        self.resume_timer = QTimer(self)
        self.resume_timer.setInterval(RESUME_TICK_MS)
        self.resume_timer.timeout.connect(self.resume_tick)
        self.pending_send: set[str] = set()   # 그중 중단됐던 것 — 단추가 없으면 '② 계속' 말까지 보냄
        self.pending_alive: set[str] = set()  # 다시 연 뒤 '답하는 중'을 본 계정 — 일이 살아 있으니 '계속' 말은 안 보냄(ISSUE-097)
        self.pending_woken: set[str] = set()   # (호환용 유지) 못 읽어 깨운 계정 기록
        self._paused_since: dict[int, float] = {}   # 일시 중지를 처음 본 창 → 시각(자동 닫기 기다림, ISSUE-079)
        self._close_woken: set[int] = set()   # 닫기 전 한 번 깨워 읽은 창(못 읽어 '모름'이던 것, ISSUE-082)
        self.pending_url: dict[str, str] = {}   # 열린 창을 그 대화로 옮긴 뒤 이어 갈 때 — 그 대화가 뜨기 전엔 안 누름(ISSUE-077)
        self.manual_continue: dict[str, dict] = {}   # 단추 없어 입력 안 하고 멈춘 창 — 현황판 ❓ '직접 이어서 필요'(ISSUE-125)
        self.one_by_one: dict | None = None          # '하나씩 이어서' 진행 상태(ISSUE-120)
        self._window_touched_at: dict[int, float] = {}   # hwnd → 사람이 마지막으로 그 창에서 입력한 시각
        self._last_continue_result: dict[str, tuple[str, float]] = {}   # key → (clicked|typed|none|error, 시각)
        self._continue_dispatched: set[str] = set()   # check_pending_continue → singleShot 대기 중인 계정
        self.state_log = state_log.StateLog()   # 1분마다 창별 상태, 10분마다 미리보기 모음(ISSUE-064)
        self._state_log_at = 0.0
        self._state_log_day = ""
        self._numbers_job: BackgroundCall | None = None
        self._preview_at = 0.0
        self.recent_chats: dict[str, list[dict]] = {}   # 프로필 키 → 대화 목록 위쪽 [{title,url,unread}] (ISSUE-049, 메모리에만)
        self.watch_results: dict[str, str] = {}         # sid → 자동감시 마지막 결과(ISSUE-067, 메모리)
        self.pending_assign: dict[int, dict] = {}   # 맡기기(ISSUE-048): hwnd → {item, group, title, until, url, renamed, tries}
        self.pending_idle_assign: dict[str, dict] = {}   # 닫힌 할 일 없는 계정 열어 맡기기(ISSUE-142): key → {group, item_key, title, name, deadline, confirmed_busy}
        self.pause_path = usage_pause.store_path()
        self.pauses = usage_pause.load(self.pause_path)   # {sid(또는 손으로 적은 이름): {resume, seen, text}}
        self.migrate_pause_names()
        self.scanner = TextScanner()
        self.scanner.done.connect(lambda res: self.timed("scan_done", self.on_texts, res))
        self.replies: dict[int, dict] = {}   # hwnd → {"chat", "status", "seen"} (메모리에만)
        self.reply_window = None
        self.other_group: QTreeWidgetItem | None = None
        self.windows: dict[int, dict] = {}   # hwnd → 창 상태. key = 프로필 폴더명 또는 "@앱ID"
        self._window_title_cache: dict[int, str] = {}
        self._window_title_refreshing = False
        self.capture_order: list[int] = []
        self.launch_queue: list[tuple[str, str, bool]] = []   # (프로필 키, 주소, 새 창?)
        self.solo_launch: set[str] = set()   # 하나씩 직접 연 프로필 — 이 PC 창 수 제한을 받지 않음(ISSUE-103)
        self.project_start_keys: list[str] | None = None
        self.project_start_opts: dict = {}   # 창이 준비된 뒤 finish_project_start_mode 에 넘길 것
        self.project_start_existing_hwnds: set[int] = set()
        self.building = False

        # 왼쪽: 그룹 트리
        self.tree = Tree(self.after_drop)
        self.tree.on_quota_fill = self.apply_quota_fill
        self.tree.on_score = self.on_codex_scrub
        self._score_timer = QTimer(self)   # 막대·휠로 바꾼 코덱스 수치는 손을 멈춘 뒤 한 번 저장(ISSUE-080)
        self._score_timer.setSingleShot(True)
        self._score_timer.timeout.connect(lambda: (self.save(), self.refresh_work(time.time())))
        self._inline_editor: QLineEdit | None = None
        self._inline_timer = QTimer(self)
        self._inline_timer.setSingleShot(True)
        self.tree.itemClicked.connect(self.on_tree_click)
        self.tree.itemDoubleClicked.connect(self.on_double_click)
        self.tree.itemChanged.connect(self.on_item_changed)
        self.tree.itemSelectionChanged.connect(self.apply_filter)
        self.restore_tree_columns()
        self._header_save_timer = QTimer(self)
        self._header_save_timer.setSingleShot(True)
        self._header_save_timer.timeout.connect(self.save)
        self.tree.header().sectionMoved.connect(self.on_tree_header_changed)
        self.tree.header().sectionResized.connect(self.on_tree_header_changed)
        main_wheel_watch = _WheelActivityWatch(self.tree, self._mark_main_tree_scroll)
        self.tree.installEventFilter(main_wheel_watch)
        self.tree.viewport().installEventFilter(main_wheel_watch)
        self.tree.verticalScrollBar().valueChanged.connect(self._mark_main_tree_scroll)
        self.tree.verticalScrollBar().sliderMoved.connect(self._mark_main_tree_scroll)

        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        for row in (
            (("열기 ▾", self.open_menu, "고른 프로필·그룹 열기, 또는 일시 중지가 끝난(돌아온) 계정 일괄 열기"),
             ("사이트 이동", self.go_to_site, "고른 프로필(안 고르면 열린 프로필 창 전체)을 같은 주소로 보낸다. 지금 탭을 바꾸거나 새 탭으로 연다."),
             ("💬 보내기 ▾", self.broadcast_menu, "창들에 글을 보내는 일만 모음: 직접 입력·전송, ① 새 채팅 / ② 계속 / ③ 추천대로, ✨ 추천 행동 실행 (일시 중지 창은 빼고)"),
             ("일괄 닫기 ▾", self.close_menu, "고른 프로필·전체 창 닫기, 일시 중지된 창만 닫기, 시간 다 된 창 닫기를 고른다."),
             ("탭 정리 ▾", self.tab_menu, "모든 열린 프로필 창에 탭 정리를 한꺼번에 적용합니다. 앞에 있는 창과 '모든 탭 보존' 프로필은 건너뜁니다.")),
            (("그룹 추가", self.add_group, "새 그룹. 이름은 그룹을 고르고 F2 로 바꾼다."),
             ("그룹 삭제", self.remove_group, "고른 그룹을 지우고 안의 프로필은 미분류로 옮긴다."),
             ("시작 URL", self.set_start_url, "고른 프로필들의 시작 URL 을 한 번에 바꾼다(비우면 해제)."),
             ("🛠 도구 ▾", self.automation_menu, "글을 보내지 않는 일: 현황판, 대화 들어가기·이름 바꾸기, 프로젝트 지침, 작업자 현황, 설정"),
             ("답글 모아보기", self.show_replies, "claude.ai 창마다 상태(답하는 중·끝남·내 답 필요…)와 마지막 답을 한눈에"),
             ("창 배치 ▾", self.layout_menu, "고른 창(없으면 트리에서 고른 그룹·프로필, 그것도 없으면 프로필 창 전체)을 최대화·이전 크기·최소화·바둑판 배열")),
        ):
            line = _FlowLayout(spacing=4)
            for label, slot, tip in row:
                button = QPushButton(label)
                button.setToolTip(tip)
                button.clicked.connect(slot)
                if slot == self.open_menu:
                    self.open_button = button
                line.addWidget(button)
            buttons.addLayout(line)

        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(5, 86400)
        self.idle_spin.setValue(self.cfg.get("idle_sec", 60))
        self.timer_spin = QSpinBox()
        self.timer_spin.setRange(1, 1440)
        self.timer_spin.setValue(self.cfg.get("timer_min", 10))
        self.idle_spin.valueChanged.connect(self.save)
        self.timer_spin.valueChanged.connect(self.save)
        self.filter_box = QCheckBox("트리에서 고른 것만 미리보기")
        self.filter_box.setChecked(self.cfg.get("filter", False))
        self.filter_box.toggled.connect(self.apply_filter)
        self.filter_box.toggled.connect(self.save)
        self.pause_box = QCheckBox("사용량 일시 중지 시각 찾기")
        self.pause_box.setToolTip("열린 창 페이지 끝부분에 '오후 12:10 이후 다시 제공' 같은 안내가 뜨면 그 시각을 적고 그때 알린다(20초마다 확인)")
        self.pause_box.setChecked(self.cfg.get("pause_scan", True))
        self.pause_box.toggled.connect(self.on_mode_option_changed)
        self.reply_box = QCheckBox("답글 모으기·답 끝남 알림")
        self.reply_box.setToolTip("claude.ai 창의 최근 메시지를 20초마다 읽어 '답글 모아보기'에 모으고, 답이 끝나면 알린다")
        self.reply_box.setChecked(self.cfg.get("reply_scan", True))
        self.reply_box.toggled.connect(self.on_mode_option_changed)
        self.reply_toast_box = QCheckBox("새 답글 미니 팝업")
        self.reply_toast_box.setToolTip("답이 새로 끝나면 매니저 창을 열지 않아도 화면 오른쪽 아래에 요약을 살짝 띄운다(클릭하면 해당 창 앞으로)")
        self.reply_toast_box.setChecked(self.cfg.get("reply_toast", True))
        self.reply_toast_box.toggled.connect(self.on_mode_option_changed)
        self.peek_bg_box = QCheckBox("백그라운드 Claude 탭 읽기")
        self.peek_bg_box.setToolTip("앞에 있는 Chrome 창은 건드리지 않습니다. 뒤쪽 창에서 비활성 Claude 탭을 잠깐 선택해 읽은 뒤 원래 탭으로 돌아옵니다. "
                                    "Chrome이 대상 창을 앞으로 가져오면 추가 동작을 멈춥니다.")
        self.peek_bg_box.setChecked(self.cfg.get("peek_bg_claude", False))
        self.peek_bg_box.setEnabled(True)
        self.peek_bg_box.toggled.connect(self.on_mode_option_changed)
        self.front_box = QCheckBox("Claude 탭 앞에 두기")
        self.front_box.setToolTip(f"일 그룹 창(백그라운드 Claude 탭 읽기를 켰으면 미분류 창도)에서 Claude 아닌 탭이 {FRONT_AFTER}초 넘게 "
                                  "앞에 있고 그 창을 안 쓰면 Claude 탭을 골라 앞에 둔다(되돌리지 않음) — 대화를 늘 읽을 수 있게. "
                                  "현황판·내 PC 파일(file://) 탭·쓰는 창·치는 중엔 안 함")
        self.front_box.setChecked(self.cfg.get("claude_tab_front", True))
        self.front_box.toggled.connect(self.on_mode_option_changed)
        self.auto_close_box = QCheckBox("일시 중지 창 자동 닫기")
        self.auto_close_box.setToolTip(f"토큰이 끝난(일시 중지) 창을 {AUTO_CLOSE_AFTER}초 뒤 상태를 기록하고 저절로 닫는다 — 풀리면 "
                                       "'소진된 것 모두 이어서'로 다시 연다. 일 그룹 창만(미분류·메모 제외), 보고 있는 창·치는 중엔 안 닫음")
        self.auto_close_box.setChecked(self.cfg.get("auto_close_paused", False))
        self.auto_close_box.toggled.connect(self.on_mode_option_changed)
        self.auto_restart_box = QCheckBox("새 판이면 저절로 다시 켜기")
        self.auto_restart_box.setToolTip(f"매니저 코드가 바뀌면(저장소를 받음) 1분 넘게 그대로이고 문법이 맞을 때, 사람이 {RESTART_IDLE}초 "
                                         "손을 안 쓰고 매니저가 하던 일(창 열기·이어서·맡기기·대화 상자)이 없으면 저절로 껐다 켠다. "
                                         "창 자리·최소화는 그대로, 켤 때 Claude 창 자동 열기는 안 함(ISSUE-084)")
        self.auto_restart_box.setChecked(self.cfg.get("auto_restart", True))
        self.auto_restart_box.toggled.connect(self.on_mode_option_changed)
        self.restart_button = QPushButton("🔄 다시 켜기")
        self.restart_button.setToolTip("매니저를 지금 바로 껐다 켠다 — 저장소를 받았으면 새 판으로. 창 자리·최소화는 그대로, "
                                       "켤 때 Claude 창 자동 열기는 안 함. 하던 일이 있으면 먼저 묻는다(ISSUE-086)")
        self.restart_button.clicked.connect(self.restart_now)
        self.max_box = QCheckBox("작은 창은 최대화")
        self.max_box.setToolTip(f"프로필을 최대화로 열고, 자동화(일괄 입력·지침 바꾸기·대화 들어가기) 전에 폭 {SMALL_WINDOW_WIDTH} 미만인 창만 최대화한다 "
                                "— 아주 작은 창은 페이지 모양이 달라 틀리기 쉬움. 바둑판으로 나눈 창은 그대로 둔다")
        self.max_box.setChecked(self.cfg.get("maximize", True))
        self.max_box.toggled.connect(self.on_mode_option_changed)
        self.cfg.setdefault("auto_click_names", list(AUTO_CLICK_DEFAULT))
        self.click_box = QCheckBox(self._click_box_label(self.cfg["auto_click_names"]))
        self.click_box.setToolTip("20초 감시에서 Claude 마지막 메시지 근처의 일치하는 단추("
                                  + ", ".join(self.cfg["auto_click_names"]) + ")를 누릅니다. "
                                  "앞에 있는 Chrome 창과 사용량 대기 중 프로필은 건너뜁니다. "
                                  "단추 이름은 🛠 도구 ▾ → '자동으로 누를 단추 이름'에서 바꿉니다.")
        self.click_box.setChecked(self.cfg.get("auto_click", False))
        self.click_box.setEnabled(True)
        self.click_box.toggled.connect(self.on_mode_option_changed)
        self.allow_combo = QComboBox()   # 권한 요청 단계 — 위아래로 골라 바꿈(ISSUE-093)
        for value, text in ALLOW_LEVELS:
            self.allow_combo.addItem(text, value)
        self.allow_combo.setToolTip(
            "작업자 창에 'Claude가 ○○에서 △△을(를) 사용하려고 합니다'가 뜨면 20초 감시에서(ISSUE-092·093)\n"
            "· 모두 허용: 무엇이든 '항상 허용'(지우기·보내기·다른 서비스 쓰기 포함, 앞으로도 묻지 않음)\n"
            "· 범위대로: 읽기 도구(List·Get·Search …) → 항상 허용, GitLab·GitHub 쓰기 → 한 번 허용, "
            "지우기·보내기·공유·배포·다른 서비스 쓰기·모르는 도구 → 누르지 않고 알림\n"
            "· 알림만: 누르지 않고 알림만\n"
            "선생님이 그 창을 쓰는 중이면 미룹니다. 누른 것은 automation.log '권한 요청'.")
        self.allow_combo.setCurrentIndex(self.allow_combo.findData(allow_level_of(self.cfg)))
        self.allow_combo.currentIndexChanged.connect(self.on_mode_option_changed)
        self.unminimize_box = QCheckBox("최소화된 창 자동으로 뒤에 펼쳐 두기")
        self.unminimize_box.setToolTip("최소화한 창도 10초 안에 지금 하던 작업 뒤쪽으로 다시 펼쳐, 미리보기가 늘 바뀌게 한다(앞을 가리지 않음)")
        self.unminimize_box.setChecked(self.cfg.get("auto_unminimize", False))
        self.unminimize_box.toggled.connect(self.on_mode_option_changed)
        self.render_box = QCheckBox("가려진 창도 계속 그리기")
        self.render_box.setToolTip("프로필을 열 때 Chrome·Edge 에 '가려진 창도 그리기' 실행 옵션을 붙인다. 브라우저가 처음 켜질 때만 먹으므로, "
                                   "브라우저를 모두 닫고 이 매니저로 다시 열어야 적용된다. 가려진 창이 그림을 계속 그려 CPU 를 조금 더 쓴다")
        self.render_box.setChecked(self.cfg.get("keep_rendering", True))
        self.render_box.toggled.connect(self.on_mode_option_changed)
        self.render_box.toggled.connect(lambda *_: self.update_render_hint(force=True))
        self.startup_claude_box = QCheckBox("앱 시작 때 Claude 프로필 창 열기")
        self.startup_claude_box.setToolTip(
            "다음 실행부터 이미 열려 있는 프로필은 건드리지 않고, Claude를 쓰는 것으로 기억한 닫힌 프로필을 차례로 엽니다. "
            "사용량 대기 중·스캔 제외 프로필은 건너뜁니다. 새 Chrome 창이 앞으로 올 수 있습니다. 기본은 끔.")
        self.startup_claude_box.setChecked(self.cfg.get("startup_open_claude", False))
        self.startup_claude_box.toggled.connect(self.on_mode_option_changed)
        self.side_bar_box = QCheckBox("오른쪽 세로 띠")
        self.side_bar_box.setToolTip("오른쪽에 프로필·할 일을 표시합니다. 어디서든 Ctrl+Alt+B 로 보이기·숨기기")
        from PySide6.QtCore import QSettings
        self._side_bar_settings = QSettings("MySkills", "ChromeProfilesSideBar")
        self.side_bar_box.setChecked(self._side_bar_settings.value("enabled", True, type=bool))
        self.side_bar_box.toggled.connect(self.toggle_side_bar_setting)
        self._taskbar_group_settings = QSettings("MySkills", "ChromeProfilesTaskbarGroups")
        self.taskbar_group_box = QCheckBox("작업표시줄에서 그룹별로 묶기")
        self.taskbar_group_box.setToolTip("공유 설정 — 한 PC 에서 켜면 다른 PC 매니저도 따라 켭니다(ISSUE-182)")
        # 예전엔 PC마다(레지스트리) 저장 → 켠 PC 에서만 묶였음. 공유 config.json 으로, 옛 값이 '켬'이면 옮겨 줌(ISSUE-182)
        if not isinstance(self.cfg.get("taskbar_group"), bool) and self._taskbar_group_settings.value("enabled", False, type=bool):
            self.cfg["taskbar_group"] = True
        if self.cfg.get("taskbar_edge_mode") not in ("same", "edge"):
            old_mode = self._taskbar_group_settings.value("edge_mode", "", type=str)
            if old_mode == "edge":
                self.cfg["taskbar_edge_mode"] = old_mode
        self.taskbar_group_box.setChecked(self.cfg.get("taskbar_group") is True)
        self.taskbar_group_box.toggled.connect(self.toggle_taskbar_grouping)
        self.taskbar_edge_combo = QComboBox()
        self.taskbar_edge_combo.addItem("Edge: 같은 단추", "same")
        self.taskbar_edge_combo.addItem("Edge: Edge 끼리", "edge")
        self.taskbar_edge_combo.setToolTip(
            "작업표시줄 그룹 묶기에서 Edge 창을 Chrome 과 같은 단추로 묶을지, Edge 끼리 따로 묶을지 정합니다.\n"
            "바꾸면 지금 열린 창들에 바로 다시 적용합니다."
        )
        saved_edge_mode = self.cfg.get("taskbar_edge_mode", "same")
        edge_idx = self.taskbar_edge_combo.findData(saved_edge_mode if saved_edge_mode in ("same", "edge") else "same")
        self.taskbar_edge_combo.setCurrentIndex(max(0, edge_idx))
        self.taskbar_edge_combo.currentIndexChanged.connect(self.on_taskbar_edge_mode_changed)
        self.cfg.setdefault("auto_title_mode", "off" if self.cfg.get("auto_task_title") is False else "hard")
        self.auto_task_title_box = QComboBox()
        for value, label in (("off", "대화 제목: 끔"), ("hard", "대화 제목: 알아보기 어려울 때만"),
                             ("always", "대화 제목: 늘 맞춤")):
            self.auto_task_title_box.addItem(label, value)
        title_mode = self.cfg.get("auto_title_mode")
        if title_mode not in ("off", "hard", "always"):
            title_mode = "off" if self.cfg.get("auto_task_title") is False else "hard"
        self.auto_task_title_box.setCurrentIndex(max(0, self.auto_task_title_box.findData(title_mode)))
        self.auto_task_title_box.currentIndexChanged.connect(self.save)
        self.continue_by_typing_box = QCheckBox("이어서 단추 없으면 글 입력")
        self.continue_by_typing_box.setToolTip(
            "기본은 꺼짐 — 이어서 할 때 '계속'·'다시 시도' 등 단추만 누릅니다.\n"
            "켜면 단추가 없을 때 예전처럼 그룹 설정 글('다음')을 입력칸에 넣어 보냅니다(ISSUE-125)."
        )
        self.continue_by_typing_box.setChecked(bool(self.cfg.get("continue_by_typing", False)))
        self.continue_by_typing_box.toggled.connect(self.save)

        self._mode_boxes = {
            "pause_scan": self.pause_box,
            "reply_scan": self.reply_box,
            "reply_toast": self.reply_toast_box,
            "peek_bg_claude": self.peek_bg_box,
            "claude_tab_front": self.front_box,
            "auto_close_paused": self.auto_close_box,
            "auto_restart": self.auto_restart_box,
            "maximize": self.max_box,
            "auto_click": self.click_box,
            "auto_unminimize": self.unminimize_box,
            "keep_rendering": self.render_box,
            "startup_open_claude": self.startup_claude_box,
        }
        self.mode_combo = QComboBox()   # 자동화 모드 — 풀 / 표준 / 사용자 지정(ISSUE-099)
        for value, text in AUTOMATION_MODES:
            self.mode_combo.addItem(text, value)
        self.mode_combo.setToolTip(
            "아래 자동화 설정 칸들을 한꺼번에 바꾼다(ISSUE-099)\n"
            "· 모드: 풀 — 자동화·읽기·창 관리 칸을 모두 켬(권한 요청 모두 허용)\n"
            "· 모드: 표준 — 기본값(권한 요청 알림만, 백그라운드 탭 읽기·자동 닫기·자동 클릭 등 끔)\n"
            "· 모드: 사용자 지정 — 칸을 손으로 하나라도 바꾸면 전환됨(값 유지)")
        self._sync_mode_on_load()
        self.mode_combo.currentIndexChanged.connect(self.on_mode_changed)

        self.work_spin = QDoubleSpinBox()
        self.work_spin.setRange(0, 24)
        self.work_spin.setSingleStep(0.5)
        self.work_spin.setDecimals(1)
        self.work_spin.setSpecialValueText("끔")
        self.work_spin.setValue(self.cfg.get("work_alert_hours", 5))
        self.work_spin.setToolTip("작업 시간 재기를 시작할 때 기본으로 걸 알림. 0 = 알림 없음")
        self.work_spin.valueChanged.connect(self.save)
        guard_wheel(self.mode_combo, self.allow_combo, self.idle_spin, self.timer_spin, self.work_spin, self.continue_by_typing_box, self.taskbar_edge_combo, self.auto_task_title_box)   # ISSUE-100·148

        settings = QHBoxLayout()
        settings.addWidget(self.mode_combo)
        settings.addWidget(QLabel("변화 감시(초)"))
        settings.addWidget(self.idle_spin)
        settings.addWidget(QLabel("타이머(분)"))
        settings.addWidget(self.timer_spin)
        settings.addWidget(QLabel("작업 알림(시간)"))
        settings.addWidget(self.work_spin)
        settings.addWidget(QLabel("명령 창 결과"))
        self.shell_pair_send = QComboBox()
        for value, label in (("send", "보내기"), ("paste", "넣기만"), ("off", "알림만")):
            self.shell_pair_send.addItem(label, value)
        self.shell_pair_send.setToolTip("짝지은 명령 창이 끝났을 때 결과를 그 프로필 Claude 대화에 보내기 / 넣기만 / 알림만 (ISSUE-176)")
        shell_index = max(0, self.shell_pair_send.findData(self.cfg.get("shell_pair_send", "send")))
        self.shell_pair_send.setCurrentIndex(shell_index)
        self.shell_pair_send.currentIndexChanged.connect(self.save)
        guard_wheel(self.shell_pair_send)
        settings.addWidget(self.shell_pair_send)
        settings.addStretch()

        hk = self.cfg["hotkeys"]
        help_text = QLabel("미리보기: 클릭=창 앞으로 · 드래그/Shift+클릭=여러 개 고르기 · Del=고른 창 닫기\n"
                           "Ctrl+클릭=타이머 시작/취소 · 오른쪽 클릭=변화 감시·닫기 등 · 기타 창 이름은 F2\n"
                           f"트리 오른쪽 클릭=작업 시간 재기 · 어디서든 {hk['show']}=작업 시간 보기, "
                           f"{hk['toggle']}=지금 창 프로필 시작/멈춤, {hk['report']}=문제 신고")
        help_text.setStyleSheet("color: gray")
        help_text.setWordWrap(True)
        help_text.setMinimumWidth(0)

        left = QWidget()
        self.left_panel = left
        box = QVBoxLayout(left)
        box.addLayout(buttons)
        box.addWidget(self.tree)
        checks = QGridLayout()   # 하는 일로 묶어 한 줄에 넷까지, 칸을 맞춤(ISSUE-085)
        checks.setHorizontalSpacing(14)
        checks.setVerticalSpacing(2)
        taskbar_group_row = QWidget()
        taskbar_group_layout = QHBoxLayout(taskbar_group_row)
        taskbar_group_layout.setContentsMargins(0, 0, 0, 0)
        taskbar_group_layout.setSpacing(6)
        taskbar_group_layout.addWidget(self.taskbar_group_box)
        taskbar_group_layout.addWidget(self.taskbar_edge_combo)
        for row, (title, boxes) in enumerate((
            ("읽기·알림", (self.pause_box, self.reply_box, self.reply_toast_box, self.peek_bg_box)),
            ("자동 처리", (self.auto_close_box, self.click_box, self.allow_combo, self.front_box, self.continue_by_typing_box)),
            ("창·미리보기", (self.max_box, self.unminimize_box, self.render_box, self.filter_box)),
            ("매니저", (self.startup_claude_box, self.auto_restart_box, self.restart_button, self.side_bar_box, self.auto_task_title_box, taskbar_group_row)),
        )):
            head = QLabel(title)
            head.setStyleSheet("color: gray; font-weight: bold")
            checks.addWidget(head, row, 0)
            for col, check in enumerate(boxes, 1):
                checks.addWidget(check, row, col, Qt.AlignmentFlag.AlignLeft)   # 단추가 칸 폭만큼 늘어나지 않게
        checks.setColumnStretch(5, 1)
        settings_panel = QWidget()
        settings_box = QVBoxLayout(settings_panel)
        settings_box.setContentsMargins(0, 0, 0, 0)
        settings_box.addLayout(settings)
        settings_box.addLayout(checks)
        self.settings_scroll = _HScrollArea(settings_panel)
        box.addWidget(self.settings_scroll)
        box.addWidget(help_text)

        # 오른쪽 탭: 작업·할 일·창 미리보기
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListView.ViewMode.IconMode)
        self.thumbs.setResizeMode(QListView.ResizeMode.Adjust)
        self.thumbs.setMovement(QListView.Movement.Static)
        self.thumbs.setIconSize(QSize(THUMB_W, THUMB_H))
        self.thumbs.setGridSize(QSize(THUMB_W + 20, THUMB_H + 70))
        self.thumbs.setWordWrap(True)
        self.thumbs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.thumbs.setSelectionRectVisible(True)
        self.thumbs.itemClicked.connect(self.on_thumb_click)
        self.thumbs.itemSelectionChanged.connect(self.on_thumb_selection)
        self.thumbs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self.thumb_menu)
        search_key = QShortcut(QKeySequence("Ctrl+F"), self)   # 모든 프로필에서 대화 찾기(ISSUE-074)
        search_key.activated.connect(self.search_chats)
        delete_key = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.thumbs)
        delete_key.setContext(Qt.ShortcutContext.WidgetShortcut)
        delete_key.activated.connect(self.close_selected_thumbs)

        self.thumb_count = QLabel()
        self.close_thumbs_button = QPushButton("고른 창 닫기")
        self.close_thumbs_button.clicked.connect(self.close_selected_thumbs)
        clear_button = QPushButton("고르기 해제")
        clear_button.clicked.connect(self.thumbs.clearSelection)
        thumb_bar = QHBoxLayout()
        thumb_bar.addWidget(self.thumb_count)
        thumb_bar.addStretch()
        self.overdue_button = QPushButton()
        self.overdue_button.setToolTip("작업 알림 시간이 지난 프로필·그룹의 열린 창을 한꺼번에 닫고 그 작업 시간도 멈춘다(닫기 전에 묻는다)")
        self.overdue_button.setStyleSheet("QPushButton { color: #ff8080; }")
        self.overdue_button.clicked.connect(lambda: self.close_work_windows(self.overdue_keys()))
        self.overdue_button.hide()
        thumb_bar.addWidget(self.overdue_button)
        self.pause_close_button = QPushButton()
        self.pause_close_button.setToolTip("일시 중지됐거나 답이 끝난 창을 한꺼번에 닫는다(닫기 전에 한 번 묻는다)")
        self.pause_close_button.setStyleSheet("QPushButton { color: #90c0ff; }")
        self.pause_close_button.clicked.connect(self.close_spare_windows)
        self.pause_close_button.hide()
        thumb_bar.addWidget(self.pause_close_button)
        self.restore_button = QPushButton()
        self.restore_button.setToolTip("최소화된 창은 그림이 멈춘다. 앞으로 가져오지 않고 지금 하던 작업 뒤쪽에 펼쳐 두면 미리보기가 계속 바뀐다")
        self.restore_button.clicked.connect(self.restore_minimized)
        self.restore_button.hide()
        thumb_bar.addWidget(self.restore_button)
        thumb_bar.addWidget(self.close_thumbs_button)
        thumb_bar.addWidget(clear_button)
        self.pause_summary = QLabel()   # 다시 쓸 시각 한눈에(창을 하나하나 안 봐도 되게)
        self.pause_summary.setWordWrap(True)
        self.pause_summary.setStyleSheet("QLabel { background: #2b3a55; color: #f0f0f0; padding: 6px 8px; border-radius: 4px; }")
        self.pause_summary.setToolTip("페이지 끝의 '…까지 무료 메시지를 모두 사용했습니다', '오후 6:00에 다시 제공' 같은 안내를 20초마다 읽어 적은 것")
        self.pause_summary.hide()
        self.right_tabs = QTabWidget()
        self.task_tree = QTreeWidget()
        self.task_tree.setHeaderHidden(True)
        self.task_tree.setIndentation(16)
        self.task_tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.task_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.task_tree.itemClicked.connect(self.on_task_tree_click)
        self.task_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.task_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.task_tree.customContextMenuRequested.connect(self.on_task_tree_menu)
        self._task_scroll_at: float | None = None
        self._updating_task_tree = False
        self._task_tree_sigs: list[tuple[str, int]] | None = None
        self._todo_tree_sig: int | None = None
        wheel_watch = _WheelActivityWatch(self.task_tree, self._mark_task_tree_scroll)
        self.task_tree.installEventFilter(wheel_watch)
        self.task_tree.viewport().installEventFilter(wheel_watch)
        self.task_tree.verticalScrollBar().valueChanged.connect(self._mark_task_tree_scroll)
        self.task_tree.verticalScrollBar().sliderMoved.connect(self._mark_task_tree_scroll)
        self.todo_tree = QTreeWidget()
        self.todo_tree.setHeaderHidden(True)
        self.todo_tree.setIndentation(16)
        self.todo_tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.todo_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.todo_tree.itemClicked.connect(self.on_task_tree_click)
        self.task_tab = QWidget()
        task_layout = QVBoxLayout(self.task_tab)
        task_layout.setContentsMargins(4, 4, 4, 4)
        # 작업 탭에서도 일시 중지 일괄 닫기(ISSUE-164 — 미리보기 탭에만 있어 안 보였음). 열린 일시 중지 창이 있을 때만 보임
        self.task_pause_close_button = QPushButton()
        self.task_pause_close_button.setToolTip("일시 중지됐거나 답이 끝난 창을 한꺼번에 닫는다(닫기 전에 한 번 묻는다) · 단축키 Ctrl+Alt+W")
        self.task_pause_close_button.setStyleSheet("QPushButton { color: #90c0ff; }")
        self.task_pause_close_button.clicked.connect(self.close_spare_windows)
        self.task_pause_close_button.hide()
        task_layout.addWidget(self.task_pause_close_button)
        task_layout.addWidget(self.task_tree)
        self.todo_tab = QWidget()
        todo_layout = QVBoxLayout(self.todo_tab)
        todo_layout.setContentsMargins(4, 4, 4, 4)
        todo_layout.addWidget(self.todo_tree)
        dashboard_button = QPushButton("브라우저 현황판 열기")
        dashboard_button.clicked.connect(self.open_dashboard)
        todo_layout.addWidget(dashboard_button)
        self.right_tabs.addTab(self.task_tab, "작업")
        self.right_tabs.addTab(self.todo_tab, "할 일")
        preview_page = QWidget()
        preview_layout = QVBoxLayout(preview_page)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.pause_summary)
        self.render_hint = QLabel()
        self.render_hint.setWordWrap(True)
        self.render_hint.setStyleSheet("QLabel { background: #4a3b20; color: #f0e0c0; padding: 6px 8px; border-radius: 4px; }")
        self.render_hint.hide()
        preview_layout.addWidget(self.render_hint)
        preview_layout.addLayout(thumb_bar)
        preview_layout.addWidget(self.thumbs)
        self.right_tabs.addTab(preview_page, "미리보기")
        saved_tab = QSettings("MySkills", "ChromeProfilesManager").value("right_tab", 0, type=int)
        self.right_tabs.setCurrentIndex(saved_tab if 0 <= saved_tab < self.right_tabs.count() else 0)
        self.right_tabs.currentChanged.connect(self.on_right_tab_changed)
        self.task_view_timer = QTimer(self)
        self.task_view_timer.setInterval(3000)
        self.task_view_timer.timeout.connect(lambda: self.timed("task_tab", self.refresh_task_tabs))
        self.on_right_tab_changed(self.right_tabs.currentIndex())

        right = self.right_tabs

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([500, 700])
        saved_sizes = QSettings("MySkills", "ChromeProfilesManager").value("splitter_sizes")
        if isinstance(saved_sizes, list) and len(saved_sizes) == 2:
            try:
                ints = [int(x) for x in saved_sizes]
                if all(x > 0 for x in ints):
                    splitter.setSizes(ints)
            except (TypeError, ValueError):
                pass
        self.splitter = splitter
        splitter.splitterMoved.connect(self._save_splitter_sizes)
        self.setCentralWidget(splitter)

        import taskbar_id   # 작업표시줄 단추를 스킬 실행기와 따로(ISSUE-127)
        icon = taskbar_id.make_icon(data_dir(SKILL) / "app_icon.ico")
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Chrome·Edge 프로필 매니저")
        self.tray.activated.connect(lambda *_: (self.showNormal(), self.raise_(), self.activateWindow()))
        self.tray_menu = QMenu(self)
        self.tray_menu.addAction("매니저 열기", lambda: (self.showNormal(), self.raise_(), self.activateWindow()))
        report_hk = str(self.cfg["hotkeys"].get("report") or "").strip()
        self.tray_menu.addAction(f"문제 신고 ({report_hk})" if report_hk else "문제 신고", self.make_problem_report)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()
        self._report_jobs: set[BackgroundCall] = set()

        self.build_tree()
        self.monitor()
        self.on_thumb_selection()
        self._init_answer_flow()
        from side_bar import SideBar
        self.side_bar = SideBar(self)
        if self.side_bar_box.isChecked() and QApplication.platformName() != "offscreen":   # 시험에서는 안 띄움
            self.side_bar.show()
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self._app_switch_hook = None
        self._app_switch_hook_proc = None
        self.register_hotkeys()
        try:
            _uia()
        except Exception:
            pass
        if self.config_warning:
            self.statusBar().showMessage(self.config_warning, 60000)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(lambda: self.timed("scan_start", self.start_scan))
        self.scan_timer.start(20_000)
        self.repo_timer = QTimer(self)
        self.repo_timer.timeout.connect(self.repo_reader.start)
        self.repo_timer.start(10 * 60_000)   # 저장소 현황은 10분마다
        QTimer.singleShot(5000, self.repo_reader.start)
        self.board_timer = QTimer(self)
        self.board_timer.timeout.connect(lambda: self.timed("board_start", self.read_task_boards))
        self.board_timer.start(3 * 60_000)   # 그룹 저장소 작업표는 3분마다(git fetch)
        self.unassigned_tasks_timer = QTimer(self)
        self.unassigned_tasks_timer.timeout.connect(lambda: self.timed("unassigned_cache", self.start_unassigned_tasks_refresh))
        self.unassigned_tasks_timer.start(5 * 60_000)   # 안 잡은 일 줄은 배경에서 5분마다(ISSUE-185)
        QTimer.singleShot(6000, lambda: self.timed("board_start", self.read_task_boards))
        QTimer.singleShot(3000, lambda: self.timed("scan_start", self.start_scan))
        self.monitor_timer = QTimer(self)
        self.monitor_timer.timeout.connect(lambda: self.timed("monitor", self.monitor))
        self.monitor_timer.start(1000)
        self.config_timer = QTimer(self)   # 다른 PC 가 OneDrive 설정을 바꿨는지 5초마다 본다
        self.config_timer.timeout.connect(lambda: self.timed("config_sync", self.sync_config_from_disk))
        self.config_timer.start(5000)
        self.work_chat_timer = QTimer(self)
        self.work_chat_timer.timeout.connect(lambda: self.timed("work_chats", self.reload_work_chats))
        self.work_chat_timer.start(180000)
        self.watch_timer = QTimer(self)   # 자동감시: 풀린 계정을 30초마다 본다(ISSUE-067)
        self.watch_timer.timeout.connect(lambda: self.timed("watch", self.run_watches))
        self.watch_timer.timeout.connect(lambda: self.timed("spent_schedule", self.run_spent_schedule))   # 시각 예약 열고 이어서(ISSUE-068)
        self.watch_timer.start(30000)
        self.task_failure_timer = QTimer(self)
        self.task_failure_timer.timeout.connect(lambda: run_in_background(self._check_scheduled_task_failures))
        self.task_failure_timer.start(30 * 60_000)
        QTimer.singleShot(60_000, lambda: run_in_background(self._check_scheduled_task_failures))
        self._code_changed: list[str] = []
        self._code_snapshot: dict[str, float] = {}   # 앞 차례에 본 코드 시각 — 1분 그대로여야 다시 켬(ISSUE-084)
        self._code_check_running = False
        self._auto_restarting = False
        self.code_timer = QTimer(self)   # 켠 뒤 코드가 바뀌었는지 1분마다(ISSUE-075)
        self.code_timer.timeout.connect(lambda: self.timed("code_check", self.check_code_update))
        self.code_timer.start(60_000)
        if self.clean_saved_project_titles():
            self.save()
        if self.startup_claude_box.isChecked() and "--restarted" not in sys.argv:   # 새 판으로 다시 켠 것이면 안 엶
            QTimer.singleShot(3500, self.open_startup_claude_profiles)

    def _check_scheduled_task_failures(self) -> None:
        """my-skills 예약 작업 상태를 읽기 전용으로 확인한다 (ISSUE-183)."""
        ps = r"""$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-ScheduledTask -TaskPath '\my-skills\*' | ForEach-Object { $i=Get-ScheduledTaskInfo -TaskName $_.TaskName -TaskPath $_.TaskPath; [pscustomobject]@{name=$_.TaskName;result=$i.LastTaskResult;last=$(if($i.LastRunTime){$i.LastRunTime.ToString('o')}else{''});next=$(if($i.NextRunTime){$i.NextRunTime.ToString('o')}else{''})} } | ConvertTo-Json -Compress"""
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                               text=True, encoding="utf-8", timeout=30,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0 or not r.stdout.strip():
                return
            import failure_watch
            rows = json.loads(r.stdout)
            failure_watch.check_tasks(rows if isinstance(rows, list) else [rows])
        except Exception:
            return

    def timed(self, name: str, fn, *args, **kwargs):
        """UI 스레드 콜백 실행 시간을 재고 UI_SLOW_MS(80ms) 넘으면 1분에 한 번 로그(ISSUE-139)."""
        t0 = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            ms = (time.perf_counter() - t0) * 1000.0
            if ms > UI_SLOW_MS:
                now = time.monotonic()
                log_map = self.__dict__.setdefault("_ui_slow_logged", {})
                last = log_map.get(name)
                if last is None or (now - last) >= UI_SLOW_COOLDOWN_SEC:
                    log_map[name] = now
                    automation_log("UI 멈춤", [f"{name} {ms:.1f}ms"])

    def _save_splitter_sizes(self, *_args) -> None:
        if hasattr(self, "splitter"):
            QSettings("MySkills", "ChromeProfilesManager").setValue("splitter_sizes", self.splitter.sizes())

    def _mark_main_tree_scroll(self, *_args) -> None:
        if not getattr(self, "building", False):
            self._main_tree_scroll_at = time.monotonic()

    # ───── 그룹 / 프로필 트리 ─────
    def group_item(self, name: str) -> QTreeWidgetItem:
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if not item.data(0, ROLE) and item.text(0) == name and item is not self.other_group:
                return item
        item = QTreeWidgetItem([name, "", "", "", ""])
        item.setTextAlignment(WINDOW_COL, Qt.AlignmentFlag.AlignCenter)
        item.setData(0, NAME_ROLE, name)  # 이름을 바꾸면 작업 시간을 새 이름으로 옮기려고 기억
        flags = (item.flags() | DROP) & ~DRAG
        item.setFlags(flags & ~EDIT if name == UNGROUPED else flags | EDIT)
        self.tree.addTopLevelItem(item)
        item.setExpanded(True)
        return item

    def profile_tags(self, key: str) -> list[str]:
        raw = self.cfg.get("tags", {}).get(self.sid(key), [])
        return [str(t).strip() for t in raw if str(t).strip()]

    def is_memo(self, key: str | None) -> bool:
        return bool(key and key.startswith("memo:"))

    def profile_display_name(self, folder: str) -> str:
        if self.is_memo(folder):
            return f"📝 {self.cfg.get('memo_accounts', {}).get(folder, folder)}"
        name = self.profiles.get(folder, folder)
        link = self.linked_account(folder)
        if link:
            own = self.own_account(folder)   # 브라우저 로그인 이메일 대신 연결한 Claude 계정을 보여 준다
            if own and own in name.lower():
                return re.sub(re.escape(own), lambda _m: f"🔗 {link}", name, count=1, flags=re.IGNORECASE)
            return f"{name} 🔗 {link}"
        return name

    def profile_item(self, folder: str) -> QTreeWidgetItem:
        memo = self.is_memo(folder)
        tags = self.profile_tags(folder)
        item = QTreeWidgetItem([
            self.profile_display_name(folder),
            "-" if memo else "",
            "",
            "",
            "",
        ])
        item.setTextAlignment(WINDOW_COL, Qt.AlignmentFlag.AlignCenter)
        item.setData(0, ROLE, folder)
        item.setData(0, TAG_ROLE, ", ".join(tags) if tags else "")
        tip = "크롬 프로필 없는 메모 계정" if memo else folder
        if self.needs_link(folder):
            item.setIcon(0, self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxQuestion))
            tip += "\n로그인 정보가 없어 다른 PC와 맞출 수 없습니다. 우클릭 → '계정 연결…'로 아이디를 알려 주세요."
        elif self.linked_account(folder):
            own = self.own_account(folder)
            tip += f"\n연결한 계정: {self.linked_account(folder)}"
            tip += f"\n브라우저 로그인 이메일: {own} (공유 설정 — 모든 PC 공통)" if own else " (이 PC 에만 저장)"
        item.setToolTip(0, tip + (f"\n태그: {', '.join(tags)}" if tags else ""))
        item.setFlags((item.flags() | DRAG) & ~DROP & ~EDIT)
        return item

    def build_tree(self):
        self._work_row_sigs.clear()
        self.building = True
        try:
            seen = set()
            memos = self.cfg.get("memo_accounts", {})
            for group in self.cfg.get("groups", []):
                parent = self.group_item(group["name"])
                for folder in group["profiles"]:
                    if (folder in self.profiles or folder in memos) and folder not in seen:
                        parent.addChild(self.profile_item(folder))
                        seen.add(folder)
                for sid in self.foreign["groups"].get(group["name"], []):
                    parent.addChild(self.foreign_profile_item(sid))
            for folder in self.profiles:  # 새로 생긴 프로필은 미분류로
                if folder not in seen:
                    self.group_item(UNGROUPED).addChild(self.profile_item(folder))
                    seen.add(folder)
            for folder in memos:
                if folder not in seen:
                    self.group_item(UNGROUPED).addChild(self.profile_item(folder))
        finally:
            self.building = False

    def profile_items(self) -> list[QTreeWidgetItem]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            out += [group.child(j) for j in range(group.childCount())
                    if group.child(j).data(0, FOREIGN_ROLE) is None]
        return out

    def foreign_profile_item(self, sid: str) -> QTreeWidgetItem:
        """다른 PC에만 있는 계정의 그룹 소속을 보여 주는 읽기 전용 행."""
        if sid.startswith("edge:acct:"):
            account = f"Edge · {sid[len('edge:'):]}"
        elif sid.startswith("edge:"):
            account = f"Edge · {sid[len('edge:'):]} (계정 확인 필요)"
        elif sid.startswith("acct:"):
            account = sid[len("acct:"):]
        else:
            account = sid
        item = QTreeWidgetItem([f"↗ {account} (이 PC에 없음)"])
        item.setData(0, FOREIGN_ROLE, sid)
        item.setToolTip(0, "공유 설정에 저장된 다른 PC의 계정입니다. 이 PC에 해당 브라우저 프로필이 없어 열기·자동화할 수 없습니다.\n"
                           "우클릭 → 'Claude 계정(이메일) 정하기'로 이메일을 맞추거나, 남은 옛 항목이면 지울 수 있습니다.")
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setForeground(0, QBrush(QColor("gray")))
        return item

    def after_drop(self):
        for i in reversed(range(self.tree.topLevelItemCount())):
            item = self.tree.topLevelItem(i)
            if item.data(0, ROLE):  # 그룹 밖으로 떨어진 프로필은 미분류로
                self.tree.takeTopLevelItem(i)
                self.group_item(UNGROUPED).addChild(item)
        self._taskbar_grouped.clear()
        self.update_window_counts()
        self.save()
        self.reorder_thumbs()

    def move_profiles_to_group(self, keys: list[str], group_name: str):
        """고른 프로필·메모 항목들을 지정한 그룹으로 옮긴다."""
        targets = set(keys)
        if not targets or not group_name:
            return
        dest = self.group_item(group_name)
        self.building = True
        try:
            for it in self.profile_items():
                if it.data(0, ROLE) in targets and it.parent() is not None and it.parent() is not dest:
                    it.parent().removeChild(it)
                    dest.addChild(it)
        finally:
            self.building = False
        dest.setExpanded(True)
        self._taskbar_grouped.clear()
        self.update_window_counts()
        self.save()
        self.reorder_thumbs()

    # ───── 기타 Chrome 창(다른 데이터 폴더로 띄운 Chrome, 앱 창 등) ─────
    def other_name(self, aumid: str) -> str:
        if self.cfg["aliases"].get(aumid):
            return self.cfg["aliases"][aumid]
        if aumid.endswith(".SystemProfile"):
            return "프로필 선택 창"
        for browser in BROWSERS:
            if aumid.startswith(browser["aumid"] + "."):
                rest = aumid[len(browser["aumid"]) + 1:].replace(".", " · ")
                return rest if browser["label"] == "Chrome" else f"{browser['label']} · {rest}"
        return aumid

    def refresh_other_group(self):
        """열린 기타 창을 앱 ID 별로 트리 맨 아래 '기타 Chrome 창' 그룹에 보인다."""
        keys = sorted({st["key"] for st in self.windows.values() if not st["folder"]})
        group = self.other_group
        if not keys:
            if group is not None:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(group))
                self.other_group = None
            return
        if group is None:
            group = self.other_group = QTreeWidgetItem([OTHER, "", "", "", ""])
            group.setTextAlignment(WINDOW_COL, Qt.AlignmentFlag.AlignCenter)
            group.setFlags(group.flags() & ~DROP & ~DRAG & ~EDIT)
            group.setForeground(0, QBrush(QColor("gray")))
            group.setToolTip(0, "다른 데이터 폴더로 띄운 Chrome(자동화용 등)·앱 창. 이름은 고르고 F2 로 바꾼다.")
            self.tree.addTopLevelItem(group)
            group.setExpanded(True)
        else:  # 사용자가 그룹을 새로 만들어도 늘 맨 아래에 둔다
            index = self.tree.indexOfTopLevelItem(group)
            if index != self.tree.topLevelItemCount() - 1:
                expanded = group.isExpanded()
                self.tree.takeTopLevelItem(index)
                self.tree.addTopLevelItem(group)
                group.setExpanded(expanded)
        have = {group.child(i).data(0, ROLE): group.child(i) for i in range(group.childCount())}
        for key, item in have.items():
            if key not in keys:
                group.removeChild(item)
        for key in keys:
            if key not in have:
                item = QTreeWidgetItem([self.other_name(key[1:]), "", "", "", ""])
                item.setTextAlignment(WINDOW_COL, Qt.AlignmentFlag.AlignCenter)
                item.setData(0, ROLE, key)
                item.setToolTip(0, key[1:])
                item.setFlags((item.flags() | EDIT) & ~DRAG & ~DROP)
                group.addChild(item)

    def on_item_changed(self, item, column):
        if self.building or column != 0:
            return
        key = item.data(0, ROLE)
        if key and key.startswith("@"):  # 기타 창 이름 바꾸기
            aumid, name = key[1:], item.text(0).strip()
            if name and name != self.other_name(aumid):
                self.cfg["aliases"][aumid] = name
            elif not name:
                self.cfg["aliases"].pop(aumid, None)
                self.building = True
                item.setText(0, self.other_name(aumid))
                self.building = False
            self.save()
            self.monitor()
        elif not key:  # 그룹 이름 바꾸기 → 그 그룹의 작업 시간·지침·프롬프트도 새 이름으로
            old, new = item.data(0, NAME_ROLE), item.text(0).strip()
            others = [self.tree.topLevelItem(i).text(0) for i in range(self.tree.topLevelItemCount())
                      if self.tree.topLevelItem(i) is not item and self.tree.topLevelItem(i) is not self.other_group]
            if old and new != old and (new in others or new in self.foreign["groups"] or not new):
                self.building = True
                try:
                    item.setText(0, old)
                finally:
                    self.building = False
                self.statusBar().showMessage(f"'{new}' 그룹이 이미 있거나 이름이 비어 있어 바꾸지 않았습니다.", 10000)
                return
            if new != item.text(0):
                self.building = True
                item.setText(0, new)
                self.building = False
            if old and old != new and f"group:{old}" in self.cfg["work"]:
                self.cfg["work"][f"group:{new}"] = self.cfg["work"].pop(f"group:{old}")
            if old and old != new and old in self.foreign["groups"]:  # 다른 PC 계정도 새 이름 그룹으로
                self.foreign["groups"][new] = self.foreign["groups"].pop(old)
            prompts = self.cfg.get("group_prompts", {})
            if old and old != new and old in prompts:
                prompts[new] = prompts.pop(old)
            for name in ("group_repos", "group_checklists", "group_assign"):   # 저장소 작업표·맡김표·맡기기 틀도 새 이름 그룹으로
                store = self.cfg.get(name, {})
                if old and old != new and old in store:
                    store[new] = store.pop(old)
            summary_groups = self.cfg.get("summary_groups", [])
            if old and old != new and old in summary_groups:   # 요약 허용도 새 이름 그룹으로
                self.cfg["summary_groups"] = [new if g == old else g for g in summary_groups]
            item.setData(0, NAME_ROLE, new)
            self.save()

    def rename_group(self, item: QTreeWidgetItem):
        if not item or item.data(0, ROLE) or item is self.other_group:
            return
        old = item.text(0)
        if old == UNGROUPED:
            QMessageBox.information(self, "그룹 이름 바꾸기", f"'{UNGROUPED}' 그룹 이름은 바꿀 수 없습니다.")
            return
        new, ok = QInputDialog.getText(self, "그룹 이름 바꾸기", "새 그룹 이름:", text=old)
        if not ok:
            return
        new = new.strip()
        if not new or new == old:
            return
        item.setText(0, new)

    def selected_profiles(self) -> list[str]:
        """트리에서 고른 키 목록(그룹이면 그 안 전체). 기타 창은 '@앱ID'."""
        result = []
        for item in self.tree.selectedItems():
            children = [item] if item.data(0, ROLE) else [item.child(i) for i in range(item.childCount())]
            result += [c.data(0, ROLE) for c in children
                       if c.data(0, FOREIGN_ROLE) is None and c.data(0, ROLE) not in result]
        return result

    # ───── 설정 파일 ↔ 이 PC 키 (다른 PC 와 함께 써도 계정 기준으로 맞게) ─────
    def sid(self, key: str) -> str:
        """이 PC 키 → 설정 파일에 적는 이름. 그룹("group:…")·기타 창("@…")은 그대로."""
        info = self.profile_info.get(key)
        return info["sid"] if info else key

    def local_key(self, sid: str) -> str | None:
        """설정 파일 이름 → 이 PC 키. 이 PC 에 없는 계정이면 None."""
        if sid in self.key_of_sid:
            return self.key_of_sid[sid]
        if sid in self.profile_info and (self.cfg_version < 2 or self.profile_info[sid]["sid"] == sid):
            return sid   # 예전(폴더 이름) 설정을 이 PC 에서 처음 옮길 때, 또는 로그인 안 한 프로필
        if sid.startswith(("group:", "@", "memo:")):
            return sid
        return None

    # ───── 로그인 안 한 프로필 ↔ 계정 아이디 연결 (ISSUE-033) ─────
    def needs_link(self, key: str | None) -> bool:
        """이메일을 몰라 폴더 이름으로 저장되는 프로필(PC 가 바뀌면 다른 프로필과 섞일 수 있음)."""
        info = self.profile_info.get(key or "")
        return bool(info) and info["sid"] == key

    def own_account(self, key: str) -> str:
        """브라우저에 로그인된 원래 이메일(없으면 빈 글)."""
        own = (self.profile_info.get(key) or {}).get("own_sid") or ""
        return own.split("acct:", 1)[1] if "acct:" in own else ""

    def linked_account(self, key: str) -> str:
        """연결해 바꾼 계정 이메일(바꾸지 않았으면 빈 글)."""
        info = self.profile_info.get(key) or {}
        sid = info.get("sid", "")
        return sid.split("acct:", 1)[1] if sid != info.get("own_sid", sid) and "acct:" in sid else ""

    def ask_profile_link(self, key: str) -> None:
        info = self.profile_info.get(key) or {}
        sid = info.get("sid", "")
        current = sid.split("acct:", 1)[1] if "acct:" in sid else ""
        own = self.own_account(key)
        if own:
            prompt = (f"{self.profiles.get(key, key)}\n\n브라우저 로그인 이메일: {own}\n"
                      "이 프로필에서 쓰는 Claude 계정 이메일을 적어 주세요.\n"
                      "공유 설정에 '로그인 이메일 → Claude 계정'으로 저장되어 모든 PC가 같은 계정으로 맞춰집니다.\n"
                      "빈칸이나 로그인 이메일을 적으면 로그인 이메일로 돌아갑니다.")
        else:
            prompt = (f"{self.profiles.get(key, key)}\n\n이 프로필의 아이디를 적어 주세요(Claude 계정 이메일 등).\n"
                      "로그인 안 한 프로필은 PC마다 폴더가 달라 이 PC에만 저장됩니다.\n"
                      "(모든 PC에서 맞추려면 브라우저에 로그인한 뒤 '계정(이메일) 바꾸기'를 쓰세요.)")
        text, ok = QInputDialog.getText(self, "Claude 계정(이메일) 연결", prompt, text=current)
        if ok:
            self.relink_profile(key, text.strip() or None)

    def relink_profile(self, key: str, account: str | None) -> None:
        """프로필을 계정 아이디에 잇거나(account) 연결을 푼다(None → 브라우저 로그인 이메일, 없으면 폴더 키).
        로그인한 프로필은 공유 설정 account_links(모든 PC), 로그인 안 한 프로필은 이 PC profile_links.json 에 적는다.
        공유본에 그 아이디의 그룹이 있으면 그리로 옮긴다."""
        info = self.profile_info.get(key)
        if not info:
            return
        own_sid = info.get("own_sid") or key
        new_sid = config_merge.link_sid(key, account) if account else own_sid
        if new_sid is None:
            QMessageBox.warning(self, "계정 연결", "아이디에는 빈칸 없이 이메일이나 아이디를 적어 주세요.")
            return
        other = self.key_of_sid.get(new_sid)
        if other and other != key:
            QMessageBox.warning(self, "계정 연결", f"이 PC의 다른 프로필({self.profiles.get(other, other)})이 이미 그 계정입니다.")
            return
        old_sid = info["sid"]
        if new_sid == old_sid:
            return
        self.save()   # 지금 화면 상태를 먼저 공유본과 맞춘다(cfg_base = 최신 공유본)
        email = new_sid.split("acct:", 1)[1] if new_sid != own_sid else None
        if own_sid != key:   # 로그인한 프로필: 로그인 이메일이 어느 PC 에서나 같으니 공유 설정에
            if email:
                self.cfg["account_links"][own_sid] = email
            else:
                self.cfg["account_links"].pop(own_sid, None)
        else:
            if email:
                self.profile_links[key] = email
            else:
                self.profile_links.pop(key, None)
            config_merge.save_links(PROFILE_LINKS, self.profile_links)
        info["sid"] = new_sid
        self.key_of_sid = {i["sid"]: k for k, i in self.profile_info.items()}
        base = self.cfg_base
        for name in ("start_url", "work", "quota_scores", "profile_options"):   # 공유본에 있던 그 계정 설정을 가져온다
            value = (base.get(name) or {}).get(new_sid) if isinstance(base.get(name), dict) else None
            if value is not None:
                self.cfg[name][key] = value
                self.foreign[name].pop(new_sid, None)
        for svc in QUOTA_SERVICES:
            value = ((base.get("quota_pauses") or {}).get(svc) or {}).get(new_sid)
            if value is not None:
                self.cfg["quota_pauses"][svc][key] = value
                self.foreign["quota_pauses"][svc].pop(new_sid, None)
        for name in self.SID_STORES:   # sid 로 적는 칸: 옛 이름 → 새 이름(새 이름 값이 있으면 그쪽 우선)
            store = self.cfg.get(name)
            if isinstance(store, dict) and old_sid in store:
                store.setdefault(new_sid, store.pop(old_sid))
        for name in self.SID_LISTS:
            items = self.cfg.get(name)
            if isinstance(items, list) and old_sid in items:
                renamed = [new_sid if s == old_sid else s for s in items]
                items[:] = [s for i, s in enumerate(renamed) if s not in renamed[:i]]
        if old_sid in self.pauses:
            self.pauses.setdefault(new_sid, self.pauses.pop(old_sid))
            self.save_pauses()
        dest = next((g.get("name") for g in base.get("groups") or []
                     if isinstance(g, dict) and new_sid in (g.get("profiles") or [])), None)
        for sids in self.foreign["groups"].values():
            if new_sid in sids:
                sids.remove(new_sid)
        self.rebuild_tree()
        if dest and dest != UNGROUPED:
            self.move_profiles_to_group([key], dest)
            self.statusBar().showMessage(f"{new_sid} 계정으로 연결해 '{dest}' 그룹으로 옮겼습니다.", 10000)
        else:
            self.save()
            self.statusBar().showMessage(
                f"{new_sid} 계정으로 연결했습니다." if new_sid != own_sid else "계정 연결을 풀었습니다.", 10000)

    # ───── 다른 PC 계정 행(이 PC에 없음)의 Claude 이메일 정하기·지우기 (ISSUE-043) ─────
    SID_STORES = ("pause_done", "project_ids", "group_project", "last_chat_urls", "returned_pauses", "tags", "worker_names",
                  "account_chat_lists", "closed_states", "chat_history", "watches", "work_status")
    SID_LISTS = ("returned_handled", "claude_sids", "claude_excluded")

    def rename_foreign_sid(self, old: str, new: str | None) -> None:
        """공유 설정에서 다른 PC 계정 이름(sid)을 new 로 바꾸거나(None 이면 지운다).
        new 가 이 PC 프로필 계정이면 그 프로필 설정을 우선하고 다른 PC 행은 없앤다."""
        local = self.key_of_sid.get(new) if new else None
        for name in ("start_url", "work", "quota_scores", "profile_options"):
            value = self.foreign[name].pop(old, None)
            if value is not None and new:
                (self.cfg[name] if local else self.foreign[name]).setdefault(local or new, value)
        for svc in QUOTA_SERVICES:
            value = self.foreign["quota_pauses"][svc].pop(old, None)
            if value is not None and new:
                (self.cfg["quota_pauses"][svc] if local else self.foreign["quota_pauses"][svc]).setdefault(local or new, value)
        placed = local is not None
        for sids in self.foreign["groups"].values():
            if old in sids:
                at = sids.index(old)
                sids.remove(old)
                if new and not placed and new not in sids:
                    sids.insert(at, new)
                placed = True
        for name in self.SID_STORES:
            store = self.cfg.get(name)
            if isinstance(store, dict) and old in store:
                value = store.pop(old)
                if new:
                    store.setdefault(new, value)
        for name in self.SID_LISTS:
            items = self.cfg.get(name)
            if isinstance(items, list) and old in items:
                items[:] = list(dict.fromkeys(new if s == old else s for s in items if new or s != old))
        if old in self.pauses:
            value = self.pauses.pop(old)
            if new:
                self.pauses.setdefault(new, value)
            self.save_pauses()

    def ask_foreign_link(self, sid: str) -> None:
        current = sid.split("acct:", 1)[1] if "acct:" in sid else ""
        if "acct:" in sid:
            prompt = (f"{sid}\n\n다른 PC의 이 프로필에서 쓰는 Claude 계정 이메일을 적어 주세요.\n"
                      "공유 설정에 '로그인 이메일 → Claude 계정'으로 저장되어 그 PC도 다시 켜면 같은 계정이 됩니다.")
        else:
            prompt = (f"{sid}\n\n로그인 정보 없이 폴더 이름으로만 남은 다른 PC 항목입니다.\n"
                      "이 항목(그룹·설정)을 어느 Claude 계정 이메일로 바꿀지 적어 주세요.\n"
                      "이 PC 프로필의 계정이면 그 프로필로 합쳐집니다.")
        text, ok = QInputDialog.getText(self, "Claude 계정(이메일) 정하기", prompt, text=current)
        if ok and text.strip():
            self.relink_foreign(sid, text.strip())

    def relink_foreign(self, sid: str, account: str) -> None:
        """이 PC에 없는 계정 행의 Claude 이메일을 정한다. 로그인 이메일 행이면 공유 account_links 에도 적는다."""
        new_sid = config_merge.link_sid(sid, account)
        if new_sid is None:
            QMessageBox.warning(self, "계정 연결", "아이디에는 빈칸 없이 이메일이나 아이디를 적어 주세요.")
            return
        if new_sid == sid:
            return
        self.save()   # 지금 화면 상태를 먼저 공유본과 맞춘다
        links = self.cfg["account_links"]
        if "acct:" in sid:   # 브라우저 로그인 이메일(또는 이미 바꾼 계정) 행: 원래 로그인 sid 를 찾아 공유 연결에 적는다
            own = next((k for k, v in links.items() if config_merge.link_sid(k, v) == sid), sid)
            if new_sid == own:
                links.pop(own, None)
            else:
                links[own] = new_sid.split("acct:", 1)[1]
        self.rename_foreign_sid(sid, new_sid)
        self.rebuild_tree()
        self.save()
        self.statusBar().showMessage(f"{sid} → {new_sid} (공유 설정에 저장)", 10000)

    def forget_foreign(self, sid: str) -> None:
        answer = QMessageBox.question(
            self, "공유 설정에서 지우기",
            f"{sid}\n\n다른 PC 계정 항목을 공유 설정(그룹·시작 주소·작업 시간 등)에서 지울까요?\n"
            "그 PC에 실제 프로필이 있으면 그 PC에서 다시 켤 때 미분류로 나타납니다.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.save()
        self.rename_foreign_sid(sid, None)
        self.rebuild_tree()
        self.save()

    def cfg_from_file(self):
        """파일의 sid 를 이 PC 키로 바꿔 self.cfg 에 두고, 이 PC 에 없는 계정 설정은 self.foreign 에 떼어 둔다."""
        for name in ("start_url", "work"):
            local = {}
            for sid, value in self.cfg.get(name, {}).items():
                key = self.local_key(sid)
                if key:
                    local[key] = value
                else:
                    self.foreign[name][sid] = value
            self.cfg[name] = local
        quota = self.cfg.get("quota_pauses", {})
        if not isinstance(quota, dict):
            quota = {}
        local_quota = {}
        for svc in QUOTA_SERVICES:
            svc_local = {}
            for sid, value in (quota.get(svc) or {}).items():
                key = self.local_key(sid)
                if key:
                    svc_local[key] = value
                else:
                    self.foreign["quota_pauses"][svc][sid] = value
            local_quota[svc] = svc_local
        self.cfg["quota_pauses"] = local_quota
        local_scores = {}
        for sid, value in (self.cfg.get("quota_scores") or {}).items():
            key = self.local_key(sid)
            if key:
                local_scores[key] = value
            else:
                self.foreign["quota_scores"][sid] = value
        self.cfg["quota_scores"] = local_scores
        local_options = {}
        saved_options = self.cfg.get("profile_options")
        if not isinstance(saved_options, dict):
            saved_options = {}
        for sid, value in saved_options.items():
            key = self.local_key(sid)
            if key:
                local_options[key] = value if isinstance(value, dict) else {}
            else:
                self.foreign["profile_options"][sid] = value
        self.cfg["profile_options"] = local_options
        groups = []
        for group in self.cfg.get("groups", []):
            mine, others = [], []
            for sid in group.get("profiles", []):
                key = self.local_key(sid)
                (mine if key else others).append(key or sid)
            groups.append({"name": group["name"], "profiles": mine})
            if others:
                self.foreign["groups"][group["name"]] = others
        self.cfg["groups"] = groups

    def cfg_to_file(self) -> dict:
        out = dict(self.cfg)
        out["groups"] = [{"name": g["name"],
                          "profiles": [self.sid(k) for k in g["profiles"]] + self.foreign["groups"].get(g["name"], [])}
                         for g in self.cfg["groups"]]
        names = {g["name"] for g in self.cfg["groups"]}
        out["groups"] += [{"name": n, "profiles": sids} for n, sids in self.foreign["groups"].items() if n not in names]
        for name in ("start_url", "work"):
            out[name] = {**self.foreign[name], **{self.sid(k): v for k, v in self.cfg[name].items()}}
        out["quota_pauses"] = {
            svc: {**self.foreign["quota_pauses"][svc], **{self.sid(k): v for k, v in self.cfg["quota_pauses"][svc].items()}}
            for svc in QUOTA_SERVICES
        }
        out["quota_scores"] = {
            **self.foreign["quota_scores"],
            **{self.sid(k): v for k, v in self.cfg.get("quota_scores", {}).items()},
        }
        out["profile_options"] = {
            **self.foreign["profile_options"],
            **{self.sid(k): v for k, v in self.cfg.get("profile_options", {}).items()},
        }
        out["id_version"] = 2   # 2 = 계정(이메일) 기준
        return out

    def migrate_pause_names(self):
        """pauses.json 의 예전 폴더 이름을 sid 로."""
        changed = False
        for name in list(self.pauses):
            key = self.local_key(name)
            if key and self.sid(key) != name and self.sid(key) not in self.pauses:
                self.pauses[self.sid(key)] = self.pauses.pop(name)
                changed = True
        for name in list(self.cfg["pause_done"]):
            key = self.local_key(name)
            if key and self.sid(key) != name:
                self.cfg["pause_done"][self.sid(key)] = self.cfg["pause_done"].pop(name)
        if changed:
            self.save_pauses()

    def tree_columns_state(self) -> dict:
        """현재 트리 열 순서(시각 순서의 논리 인덱스)와 너비를 반환한다."""
        header = self.tree.header()
        count = header.count()
        return {
            "version": 2,
            "order": [header.logicalIndex(v) for v in range(count)],
            "widths": [self.tree.columnWidth(c) for c in range(count)],
        }

    def restore_tree_columns(self):
        """저장된 트리 열 순서와 너비를 복원한다."""
        state = self.cfg.get("tree_columns")
        if not isinstance(state, dict) or state.get("version") != 2:
            self.cfg["tree_columns"] = self.tree_columns_state()
            return
        header = self.tree.header()
        count = header.count()
        order = state.get("order")
        if isinstance(order, list):
            seen: set[int] = set()
            desired: list[int] = []
            for idx in order:
                if isinstance(idx, int) and 0 <= idx < count and idx not in seen:
                    seen.add(idx)
                    desired.append(idx)
            for idx in range(count):
                if idx not in seen:
                    desired.append(idx)
            for visual_pos, logical_idx in enumerate(desired):
                cur_visual = header.visualIndex(logical_idx)
                if cur_visual != visual_pos:
                    header.moveSection(cur_visual, visual_pos)
        widths = state.get("widths")
        if isinstance(widths, list):
            for col, w in enumerate(widths[:count]):
                if isinstance(w, int) and w > 0:
                    if col == WINDOW_COL and w < WINDOW_COL_MIN_WIDTH:
                        w = WINDOW_COL_MIN_WIDTH
                    self.tree.setColumnWidth(col, w)

    def on_tree_header_changed(self, *_):
        if not self.building:
            if self.tree.columnWidth(WINDOW_COL) < WINDOW_COL_MIN_WIDTH:
                prev = self.building
                self.building = True
                try:
                    self.tree.setColumnWidth(WINDOW_COL, WINDOW_COL_MIN_WIDTH)
                finally:
                    self.building = prev
            self._tree_columns_dirty = True
            self._header_save_timer.start(300)

    # ───── 공유 설정 저장: 이 PC 가 바꾼 것만 반영 (ISSUE-033) ─────
    def apply_cfg_defaults(self):
        """설정에 없을 수 있는 칸을 채운다(시작할 때와 다른 PC 설정을 받아들일 때)."""
        self.cfg.pop("last_broadcast", None)   # 예전 판: 일괄 입력 글 전체를 저장하던 것 지움(이제 메모리에만)
        self.cfg_version = int(self.cfg.get("id_version", 1) or 1)
        for name in ("start_url", "aliases", "work", "hotkeys", "pause_done", "project_ids", "last_chat_urls",
                     "returned_pauses", "tags", "worker_names", "memo_accounts", "quota_pauses", "quota_scores",
                     "account_chat_lists", "profile_options", "closed_states", "account_links",
                     "group_repos", "group_checklists", "group_assign", "chat_history", "watches",
                     "work_status", "todo_items", "pending_applied", "auto_title_done", "manual_title_chats"):
            # work_status: {sid: {doing, done, next, blocked, at}} 작업자 상태 줄 / todo_items: {id: 할 일} (ISSUE-069)
            # chat_history: {sid: {대화 주소: {title, project, first, seen, status}}} / watches: {sid: {url, title, since, fired, last}} (ISSUE-067)
            # group_assign: {그룹: {name, message, send}} 맡기기 틀(ISSUE-048)
            # group_repos: {그룹: 저장소 경로(이름만 적으면 my-skills 옆 폴더)} / group_checklists: {그룹: [맡김표 항목]} (ISSUE-046)
            # account_links: {브라우저 로그인 sid: Claude 계정 이메일} — 모든 PC 공통(ISSUE-043)
            # closed_states: {sid: 일시 중지로 닫을 때 상태(ISSUE-039)} / start_url·aliases: 시작 주소·기타 창 이름 / work: 작업 시간 {프로필 키 또는 "group:이름": {...}}
            # pause_done: 이미 알린 일시 중지 줄 / project_ids: {sid: {프로젝트이름: uuid}} / group_project: {sid: {group,id,title}} / tags: {sid: [태그]}
            # worker_names: {sid: "claude-web-163"} / memo_accounts: {"memo:1": "이메일/메모"}
            # account_chat_lists: {sid: [...]} / profile_options: 계정별 미지원 서비스·모든 탭 보존
            if not isinstance(self.cfg.get(name), dict):
                self.cfg[name] = {}
        for name in ("returned_handled", "claude_excluded", "summary_groups"):   # 이미 열었거나 비운 sid / 클로드 스캔 제외 sid / 요약 허용 그룹
            if not isinstance(self.cfg.get(name), list):
                self.cfg[name] = []
        for name, default in DEFAULT_HOTKEYS.items():
            self.cfg["hotkeys"].setdefault(name, default)
        for svc in QUOTA_SERVICES:
            if not isinstance(self.cfg["quota_pauses"].get(svc), dict):
                self.cfg["quota_pauses"][svc] = {}
        self.cfg.setdefault("auto_click_names", list(AUTO_CLICK_DEFAULT))
        self.cfg.setdefault("auto_task_title", True)
        self.cfg.setdefault("slot_grid", window_slots.DEFAULT_GRID)
        self.cfg.setdefault("code_run_cli", code_run.DEFAULT_CLI)
        self.cfg.setdefault("continue_by_typing", False)
        self.cfg.setdefault("auto_resume", True)
        self.cfg.setdefault("one_by_one_concurrency", 1)
        self.cfg.setdefault("shell_pair_send", "send")
        if not isinstance(self.cfg.get("shell_folders"), list):
            self.cfg["shell_folders"] = []

    def reset_foreign(self):
        self.foreign = {"groups": {}, "start_url": {}, "work": {},
                        "quota_pauses": {svc: {} for svc in QUOTA_SERVICES}, "quota_scores": {},
                        "profile_options": {}}   # 이 PC 에 없는 계정 설정(지우지 않고 그대로 저장)

    def _config_stat(self) -> tuple[float, int, int] | None:
        try:
            st = CONFIG.stat()
            return (st.st_mtime, st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _config_stamp_only(self) -> tuple[int, int] | None:
        st = self._config_stat()
        return (st[1], st[2]) if st else None

    def _record_config_stat(self) -> None:
        st = self._config_stat()
        if st is None:
            self.cfg_mtime = None
            self.cfg_stamp = None
        else:
            self.cfg_mtime = st[0]
            self.cfg_stamp = (st[1], st[2])

    def _config_file_hash(self) -> str:
        stamp = self._config_stamp_only()
        cached = getattr(self, "_cfg_hash_cache", None)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        digest = writer_lock.file_hash(CONFIG)
        self._cfg_hash_cache = (stamp, digest)
        return digest

    def config_mtime(self) -> float | None:
        try:
            return CONFIG.stat().st_mtime
        except OSError:
            return None

    def _take_own_pending(self) -> None:
        """'읽기만'이던 이 PC 가 꺼지기 전에 pending 파일로 넘긴 변경을, 켤 때 메모리에 이어받는다(ISSUE-188).
        안 하면 '이어서 했음' 표시·적어 둔 일이 되돌아가고, 첫 저장이 그 파일을 덮어써 아주 사라진다."""
        if self._worktree_read_only or not self.cfg:
            return
        me = writer_lock.this_pc()
        item = writer_lock.read_pending(writer_lock.pending_path(CONFIG, me))
        if not item or item["at"] <= str((self.cfg.get("pending_applied") or {}).get(me, "")):
            return
        self.cfg = config_merge.merge_config(item["base"], item["ours"], copy.deepcopy(self.cfg))
        automation_log("켤 때 이 PC 의 밀린 변경 이어받음", [f"{item['at']} (ISSUE-188)"])

    def write_config(self, ours: dict) -> None:
        """저장 직전 파일을 다시 읽어, 이 PC 가 바꾼 것만 얹어 쓴다. 다른 PC 변경이 섞이면 화면에도 받아들인다."""
        _guard_shared_write(CONFIG)
        readonly = _is_worktree_read_only()
        if readonly:
            automation_log("작업 사본 매니저 — 공유 설정 읽기 전용", [str(Path(__file__).resolve())])
            return
        disk = config_merge.read_json(CONFIG) if CONFIG.exists() else {}
        if disk is None:   # OneDrive 가 쓰는 중일 수 있어 한 번 더
            time.sleep(0.2)
            disk = config_merge.read_json(CONFIG) if CONFIG.exists() else {}
        merged = config_merge.merge_config(self.cfg_base, ours, disk)
        self.check_writer(flush=False)   # 그 사이 다른 PC 가 넘겨받았으면 쓰지 않게
        if not self.writer_role:   # 저장 담당이 아니면 config.json 은 안 쓰고, 바꾼 것은 이 PC 전용 pending 파일로 넘긴다(ISSUE-066·112)
            if isinstance(disk, dict):   # 디스크를 못 읽었으면 넘기지 않음 — 빈 base 로 적으면 담당 설정을 통째로 덮음
                path = writer_lock.pending_path(CONFIG, writer_lock.this_pc())
                if merged == disk:   # 내 변경이 이미 공유 설정에 들어감
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
                else:
                    changes = config_merge.changed_paths(disk, merged)
                    previous = writer_lock.read_pending(path)
                    if changes and (not previous
                                    or config_merge.changed_paths(previous["base"], previous["ours"]) != changes):
                        try:
                            _guard_shared_write(path)
                            writer_lock.write_pending(path, writer_lock.this_pc(), copy.deepcopy(disk), copy.deepcopy(merged))
                        except OSError:
                            pass
            if isinstance(disk, dict):
                self.cfg_base = copy.deepcopy(disk)
            self._record_config_stat()
            if merged != ours and not self._adopt_pending:
                self._adopt_source = copy.deepcopy(merged)
                self._adopt_pending = True
                QTimer.singleShot(0, self.adopt_config)
            return
        if merged != disk:
            changes = important_changes(disk if isinstance(disk, dict) else {}, merged, self._mode_boxes.keys())
            if changes:   # 누가 무엇을 썼는지(ISSUE-153) — 실제로 쓰는 결과와 디스크를 비교
                automation_log("설정 파일 씀 — 중요 값", changes + [process_note()])
            if isinstance(disk, dict) and disk.get("automation_mode") not in (None, merged.get("automation_mode")):
                automation_log("설정 모드를 공유 파일에 바꿔 씀", [   # 다음에 또 바뀌면 누가 썼는지 바로 보이게(ISSUE-102)
                    f"{disk.get('automation_mode')} → {merged.get('automation_mode')}", process_note()])
            write_json_atomic(CONFIG, merged)
            try:   # 다음 담당이 '내 마지막 저장이 내려왔는지' 알아보게 지문을 적는다
                _guard_shared_write(writer_lock.writer_path(CONFIG))
                writer_lock.write_writer(writer_lock.writer_path(CONFIG), writer_lock.this_pc(),
                                         self._config_file_hash(), since=self._writer_since)
            except OSError:
                pass
        self.cfg_base = copy.deepcopy(merged)
        self._record_config_stat()
        self._taskbar_grouped = set()   # 그룹·순서가 바뀌었을 수 있으니 작업표시줄 묶음은 다음 틱에 다시 붙임(ISSUE-139)
        if merged != ours and not self._adopt_pending:
            self._adopt_pending = True
            QTimer.singleShot(0, self.adopt_config)   # 지금 하던 일(메뉴 처리 등)이 끝난 뒤 바꾼다

    def absorb_conflict_copies(self) -> bool:
        """OneDrive 충돌 사본(config-<PC>-N.json)에만 남은 소진 기록을 주워 온다(ISSUE-065). 사본 목록이 바뀌었을 때만 읽는다.
        주워 왔으면 저장하고 True."""
        copies = config_merge.conflict_copies(CONFIG)
        seen = []
        for path in copies:
            try:
                seen.append((path.name, path.stat().st_mtime))
            except OSError:
                pass
        if tuple(seen) == self._conflict_seen:
            return False
        self._conflict_seen = tuple(seen)
        merged, changed = config_merge.absorb_conflict_closed(self.cfg.get("closed_states"), copies)
        if not changed:
            return False
        self.cfg["closed_states"] = merged
        revived = [f"{self.short_name(sid)} — {CLOSE_STATE_LABEL[merged[sid]['state']]} · 닫은 시각 {merged[sid].get('at', '')}"
                   for sid in changed if live_close_record(merged[sid])]
        if revived:   # '다시 열림' 표시만 맞춘 것은 적지 않는다
            automation_log("충돌 사본에서 소진 기록 되살림", revived)
        self.save()
        return True

    # ───── 공유 설정 저장 담당은 한 PC 만 (ISSUE-066) ─────
    def absorb_pending_files(self) -> bool:
        """읽기만 PC 가 남긴 pending-<PC>.json 을 PC 마다 한 번만 공유 설정 파일에 합친다(ISSUE-112).
        합치기는 파일끼리(base·ours·디스크 모두 파일 형식) 하고 config.json 에 쓴다 — 메모리·화면은 다음 5초 점검의
        save()→write_config 가 다른 PC 변경처럼 받아들인다(self.cfg 에 직접 섞으면 save() 가 그룹·설정 칸을 화면에서 다시 만들어 덮음).
        남의 파일은 지우지 않고(그 PC 만 씀), 이 PC 자신의 파일(꺼지기 전 읽기만이던 이 PC 프로세스가 남긴 것)은 합친 뒤 지운다."""
        if not self.writer_role:
            return False
        files = writer_lock.pending_files(CONFIG)
        seen = []
        for path in files:
            try:
                seen.append((path.name, path.stat().st_mtime))
            except OSError:
                pass
        if tuple(seen) == self._pending_seen:
            return False
        disk = config_merge.read_json(CONFIG) if CONFIG.exists() else {}
        if not isinstance(disk, dict):   # OneDrive 가 쓰는 중 — 다음 점검에 다시
            return False
        self._pending_seen = tuple(seen)
        me = writer_lock.this_pc()
        own_path = writer_lock.pending_path(CONFIG, me)
        cutoff = datetime.now() - timedelta(days=writer_lock.PENDING_MAX_DAYS)
        applied = dict(disk.get("pending_applied") or {})
        out, merged_pcs, own_done = disk, [], False
        for path in files:
            item = writer_lock.read_pending(path)
            if not item:
                continue
            pc, at = item["pc"], item["at"]
            try:
                stamp = datetime.fromisoformat(at)
            except ValueError:
                continue
            if at <= str(applied.get(pc, "")):   # 이미 합침 — 다시 합치면 그 뒤 담당이 바꾼 값을 되돌림
                own_done = own_done or path == own_path
                continue
            if pc != me and stamp < cutoff:
                continue
            before = out
            out = config_merge.merge_config(item["base"], item["ours"], before)
            applied[pc] = at
            merged_pcs.append((pc, at, [key for key in out if out.get(key) != before.get(key)][:6]))
            own_done = own_done or path == own_path
        if merged_pcs:
            out["pending_applied"] = applied
            self.check_writer(flush=False)   # 그 사이 다른 PC 가 넘겨받았으면 쓰지 않게
            if not self.writer_role:
                self._pending_seen = ()
                return False
            write_json_atomic(CONFIG, out)
            try:
                _guard_shared_write(writer_lock.writer_path(CONFIG))
                writer_lock.write_writer(writer_lock.writer_path(CONFIG), me,
                                         writer_lock.file_hash(CONFIG), since=self._writer_since)
            except OSError:
                pass
            for pc, at, keys in merged_pcs:
                automation_log("읽기만 PC 변경 합침", [pc, at, *keys])
        if own_done:
            try:
                own_path.unlink(missing_ok=True)
            except OSError:
                pass
        return bool(merged_pcs)

    def check_writer(self, flush: bool = True) -> None:
        """writer.json 을 보고 이 PC 가 저장 담당인지 정한다. 사람이 이 PC 를 쓰기 시작하면 넘겨받고,
        flush 면 읽기만 하던 동안 바뀐 것을 바로 합쳐 저장한다."""
        path = writer_lock.writer_path(CONFIG)
        try:
            wst = path.stat()
            w_exists = True
            w_stamp: tuple[int, int] | None = (wst.st_mtime_ns, wst.st_size)
        except OSError:
            w_exists = False
            w_stamp = None
        wcache = getattr(self, "_writer_cache", None)
        if wcache is not None and wcache[0] == w_stamp and w_stamp is not None:
            writer = wcache[1]
        else:
            writer = writer_lock.read_writer(path) if w_exists else None
            self._writer_cache = (w_stamp, writer) if (w_stamp is not None and writer is not None) else None
        if writer is None and w_exists:   # OneDrive 가 쓰는 중 — 이번 차례는 그대로
            return
        me = writer_lock.this_pc()
        idle = user_idle_seconds()
        need_hash = (writer is None) or (writer.get("pc") != me and idle <= writer_lock.TAKEOVER_INPUT_SEC)
        local_hash = self._config_file_hash() if need_hash else ""
        waited = time.time() - self._takeover_since if self._takeover_since else 0.0
        verdict = writer_lock.decide(writer, w_exists, me, idle, local_hash, waited)
        was = self.writer_role
        if verdict == "wait":   # 앞 담당의 마지막 저장이 아직 안 내려옴
            if self._takeover_since is None:
                self._takeover_since = time.time()
                self.statusBar().showMessage(f"이 PC 로 설정 저장을 넘겨받는 중 — {writer['pc']} 의 마지막 저장이 "
                                             "OneDrive 로 내려오기를 기다립니다(최대 3분).", 15000)
            self.writer_role = False
            return
        self._takeover_since = None
        if verdict == "take":
            self._writer_since = datetime.now().isoformat(timespec="seconds")
            try:
                _guard_shared_write(path)
                writer_lock.write_writer(path, me, local_hash or self._config_file_hash(), since=self._writer_since)
                self._writer_cache = None
            except OSError:
                return
            self.writer_role = True
            automation_log("설정 저장 담당 넘겨받음", [f"{(writer or {}).get('pc') or '(처음)'} → {me}"
                                                + (" — 앞 PC 마지막 저장이 3분 넘게 안 내려와 그냥 넘겨받음"
                                                   if waited >= writer_lock.SYNC_WAIT_SEC else "")])
        else:
            self.writer_role = verdict == "writer"
            if self.writer_role and not self._writer_since:
                self._writer_since = (writer or {}).get("since")
        if was and not self.writer_role:
            automation_log("설정 저장 담당 넘김", [f"{me} → {(writer or {}).get('pc', '')} — 이 PC 는 읽기만"])
        self._writer_note = "" if self.writer_role else f"설정 읽기만(저장 담당: {(writer or {}).get('pc', '다른 PC')})"
        self.refresh_title()
        if flush and was != self.writer_role:
            self.statusBar().showMessage("이 PC 가 공유 설정 저장을 맡았습니다." if self.writer_role else
                                         f"공유 설정 저장은 {(writer or {}).get('pc', '다른 PC')} 가 맡고 있어 이 PC 는 읽기만 합니다.",
                                         10000)
            if self.writer_role:
                self.save()   # 이 PC 자신의 pending 파일은 여기서 지우지 않음 — 저절로 다시 켜진 프로세스면 메모리에 없으니 absorb_pending_files 가 합친 뒤 지움(ISSUE-112)
                self._check_line_up_unsure()

    def refresh_title(self) -> None:
        notes = [n for n in (getattr(self, "_code_note", ""), getattr(self, "_writer_note", "")) if n]
        title = " — ".join([WINDOW_TITLE] + notes)
        if self.windowTitle() != title:
            self.setWindowTitle(("[작업 사본 — 읽기 전용] " if self._worktree_read_only else "") + title)

    def check_code_update(self) -> None:
        """켠 뒤 코드가 바뀌었으면(저장소를 받음) 창 제목에 '새 판 있음'을 띄우고 한 번 알린다(ISSUE-075).
        예전 판이 며칠씩 돌며 새 규칙을 모른 채 공유 설정을 저장한 일이 있어서(12-04~12-08)."""
        if self._code_check_running:
            return
        self._code_check_running = True
        job = BackgroundCall(lambda: code_update.changed_since(CODE_AT_START))
        self._code_check_job = job
        job.signals.finished.connect(self._code_check_finished)
        QThreadPool.globalInstance().start(job)

    def _code_check_finished(self, outcome: tuple[bool, object, Exception | None, float]) -> None:
        self._code_check_running = False
        self._code_check_job = None
        ok, changed, error, elapsed_ms = outcome
        if not ok:
            automation_log("코드 변경 확인 실패", [f"{type(error).__name__} ({elapsed_ms:.1f}ms)"])
            return
        if elapsed_ms > UI_SLOW_MS:
            automation_log("code_check background git", [f"{elapsed_ms:.1f}ms"])
        self.timed("code_check", self._apply_code_update, changed)

    def _apply_code_update(self, changed: list[str]) -> None:
        """git 결과만 화면 스레드에서 반영한다."""
        if changed and changed == self._code_changed:
            self.try_auto_restart()
            return
        if not changed:
            return
        first = not self._code_changed
        self._code_changed = changed
        self._code_note = "🔄 새 판 있음 — 다시 켜 주세요"
        self.restart_button.setText("🔄 새 판으로 다시 켜기")
        self.refresh_title()
        names = ", ".join(changed[:4]) + (f" 외 {len(changed) - 4}개" if len(changed) > 4 else "")
        self.statusBar().showMessage(f"매니저 코드가 바뀌었습니다({names}). 다시 켜야 새 판으로 돕니다.", 60000)
        if first:
            automation_log("새 판 있음", [f"켠 뒤 바뀐 코드: {names}"])
            self.notify("🔄 매니저 새 판", "코드가 바뀌었습니다. " + (
                "손을 안 쓸 때 저절로 다시 켭니다." if self.auto_restart_box.isChecked() else
                "매니저를 껐다가 다시 켜 주세요(그전까지는 예전 판으로 돕니다)."), 15)
        self.try_auto_restart()

    def restart_blocker(self) -> str:
        """지금 새 판으로 다시 켜면 안 되는 까닭('' = 켜도 됨, ISSUE-084)."""
        if not self.auto_restart_box.isChecked():
            return "꺼 둠"
        stamps = code_update.code_stamps()
        stable = stamps == self._code_snapshot
        self._code_snapshot = stamps
        if not stable:
            return "코드가 바뀌는 중"
        broken = code_update.broken_files()
        if broken:
            return "문법 오류 " + ", ".join(broken[:3])
        if user_idle_seconds() < RESTART_IDLE:
            return "사용 중"
        if (self.building or QApplication.activeModalWidget() or QApplication.activePopupWidget()
                or any(isinstance(w, QProgressDialog) and w.isVisible() for w in QApplication.topLevelWidgets())):
            return "대화 상자·진행 창"
        if self.busy_work():
            return "하던 일"
        return ""

    def busy_work(self) -> bool:
        """매니저가 하던 일(창 열기·이어서·보내기·맡기기·대화 옮기기·프로젝트 시작)이 남아 있나 — 다시 켜면 끊긴다."""
        return bool(self.launch_queue or self.pending_continue or self.pending_send or self.pending_assign
                    or self.pending_url or self.project_start_keys or getattr(self, "pending_idle_assign", None)
                    or getattr(self, "_assign_queue", None) or getattr(self, "_assign_sending", False)
                    or getattr(self, "resume_session", None) or getattr(self, "_resume_typing_queue", None)
                    or getattr(self, "_resume_typing_active", None) or getattr(self, "_resume_reply_watch", None))

    def restart_now(self, *_) -> None:
        """'🔄 다시 켜기' 단추: 지금 바로 껐다 켠다 — 저장소를 받았으면 새 판으로(ISSUE-086).
        문법 오류가 있으면 새 판이 못 떠 매니저가 사라지므로 안 켜고, 하던 일이 있으면 묻는다."""
        broken = code_update.broken_files()
        if broken:
            QMessageBox.warning(self, "다시 켜기", "코드에 문법 오류가 있어 지금 다시 켜면 매니저가 안 뜹니다.\n"
                                "고치는 중이면 조금 뒤에 다시 누르세요.\n\n" + "\n".join(broken[:5]))
            return
        if self.busy_work() and QMessageBox.question(
                self, "다시 켜기", "매니저가 하던 일(창 열기·이어서·보내기 등)이 남아 있어 다시 켜면 끊깁니다.\n그래도 다시 켤까요?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.auto_restart(manual=True)

    def try_auto_restart(self) -> None:
        reason = self.restart_blocker()
        if reason:
            if reason not in ("꺼 둠", "코드가 바뀌는 중", "사용 중"):
                self.statusBar().showMessage(f"🔄 새 판으로 다시 켜기를 미룸 — {reason}", 20000)
            return
        self.auto_restart()

    def auto_restart(self, manual: bool = False) -> None:
        """새 판으로 다시 켠다: 새 프로세스를 띄우고(앞 판이 끝나길 기다림) 이 판은 저장 뒤 끈다(ISSUE-084).
        manual=True(단추, ISSUE-086)면 사람이 앞에 있으니 끌 때 설정 저장 담당을 넘겨받는다(closeEvent)."""
        state = "hidden" if not self.isVisible() else "min" if self.isMinimized() else "max" if self.isMaximized() else "normal"
        geo = self.normalGeometry() if self.isMaximized() or self.isMinimized() else self.geometry()
        rect = (geo.x(), geo.y(), geo.width(), geo.height()) if geo.width() > 0 else None
        script = str(Path(__file__).resolve())
        args = [sys.executable, script] + code_update.restart_args(sys.argv[1:], os.getpid(), rect, state)
        if hasattr(self, "_save_send_queue"):
            self._flush_assign_to_todo()
            self._save_send_queue()
        try:
            subprocess.Popen(args, cwd=str(Path(script).parent), close_fds=True,
                             creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        except OSError as exc:
            self.statusBar().showMessage(f"🔄 새 판으로 다시 켜지 못했습니다 — {exc}", 30000)
            return
        changed = f"바뀐 코드: {', '.join(self._code_changed[:6])}" if self._code_changed else "코드 바뀜 없음"
        automation_log("단추로 다시 켜기" if manual else "새 판으로 저절로 다시 켜기", [changed])
        self._auto_restarting = not manual
        self._manual_restarting = bool(manual)
        self.close()
        QApplication.quit()

    def sync_config_from_disk(self) -> None:
        """다른 PC(OneDrive)가 설정 파일을 바꿨으면 합쳐서 받아들인다."""
        if self.building or self._adopt_pending:
            return
        self.check_writer()
        if self.absorb_conflict_copies():
            return
        if self.absorb_pending_files():
            return
        st = self._config_stat()
        if st is None:
            return
        mtime, mtime_ns, size = st
        if mtime == self.cfg_mtime and (mtime_ns, size) == getattr(self, "cfg_stamp", None):
            return
        self.save()

    def adopt_config(self) -> None:
        """병합된 설정(self.cfg_base)을 메모리·화면에 들인다."""
        busy = (self._inline_editor is not None or QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or QApplication.activePopupWidget() is not None or QApplication.activeModalWidget() is not None)
        if busy:   # 끌어 옮기는 중·메뉴·대화상자가 열려 있으면 조금 뒤에
            QTimer.singleShot(2000, self.adopt_config)
            return
        self._adopt_pending = False
        before = self.cfg_to_file()
        settings_before = {k: self.cfg.get(k) for k in SETTING_KEYS}
        source, self._adopt_source = (self._adopt_source if self._adopt_source is not None else self.cfg_base), None
        self.cfg = copy.deepcopy(source)
        self.apply_cfg_defaults()
        self.cfg_version = 2
        relinked = config_merge.apply_links(self.profile_info, self.profile_links, self.cfg["account_links"])
        if relinked:   # 다른 PC 가 '로그인 이메일 → Claude 계정'을 바꿈(ISSUE-043)
            self.key_of_sid = {i["sid"]: k for k, i in self.profile_info.items()}
            renamed = False
            for old_sid, new_sid in relinked.values():
                if old_sid in self.pauses:
                    self.pauses.setdefault(new_sid, self.pauses.pop(old_sid))
                    renamed = True
            if renamed:
                self.save_pauses()
        self.reset_foreign()
        self.cfg_from_file()
        self.apply_widget_settings()
        changed = setting_changes(settings_before, self.cfg)
        old_excluded = set(before.get("claude_excluded") or [])
        new_excluded = set(self.cfg.get("claude_excluded") or [])
        changed += [f"+{sid[:12]}" for sid in sorted(new_excluded-old_excluded)]
        changed += [f"−{sid[:12]}" for sid in sorted(old_excluded-new_excluded)]
        if changed:   # 다른 PC·맡기기(util-ai-delegate) 등 바깥에서 파일을 바꿔 화면 값이 바뀜
            automation_log("설정 바뀜 — 설정 파일에서 받아들임", changed + [f"쓴 곳(writer.json): {writer_lock.read_writer(writer_lock.writer_path(CONFIG))}"])
        after = self.cfg_to_file()
        tree_keys = ("groups", "tags", "memo_accounts", "start_url", "profile_options", "quota_pauses", "quota_scores",
                     "quota_left")
        if relinked or any(before.get(k) != after.get(k) for k in tree_keys):
            self.rebuild_tree()
            if self.dashboard and self.dashboard.running:
                self.dashboard.set_state(self.dashboard_state())
            if hasattr(self, "side_bar") and self.side_bar.isVisible():
                self.side_bar.refresh()
        self.statusBar().showMessage("다른 PC에서 바꾼 공유 설정을 받아들였습니다.", 8000)

    def automation_mode(self) -> str:
        """자동화 모드 칸의 값: full·standard·custom(ISSUE-099)."""
        return self.mode_combo.currentData() or "custom"

    def mode_widget_values(self) -> dict:
        """현재 화면의 자동화 모드 대상 칸 값."""
        values = {name: box.isChecked() for name, box in self._mode_boxes.items()}
        values["allow_level"] = self.allow_level()
        return values

    def _apply_preset_to_widgets(self, mode: str) -> None:
        preset = preset_values(mode)
        if not preset:
            return
        prev = self.building
        self.building = True
        try:
            for name, box in self._mode_boxes.items():
                if name in preset and box.isChecked() != preset[name]:
                    box.setChecked(preset[name])
            if "allow_level" in preset:
                level = self.allow_combo.findData(preset["allow_level"])
                if level >= 0 and self.allow_combo.currentIndex() != level:
                    self.allow_combo.setCurrentIndex(level)
        finally:
            self.building = prev

    def _sync_mode_on_load(self) -> None:
        """설정의 automation_mode 가 풀/표준이면 칸에 적용하고, 없으면 지금 칸 값으로 모드를 가린다."""
        saved_mode = self.cfg.get("automation_mode")
        if saved_mode in MODE_PRESETS:
            self._apply_preset_to_widgets(saved_mode)
            self.cfg.update(preset_values(saved_mode))
            target_mode = saved_mode
        elif saved_mode == "custom":
            target_mode = "custom"
        else:
            target_mode = mode_of(self.mode_widget_values())
        idx = self.mode_combo.findData(target_mode)
        if idx >= 0 and self.mode_combo.currentIndex() != idx:
            prev = self.building
            self.building = True
            try:
                self.mode_combo.setCurrentIndex(idx)
            finally:
                self.building = prev
        self.scanner.allow_level = self.allow_level()

    def on_mode_changed(self, *_):
        if self.building:
            return
        self._mode_touched = True
        mode = self.automation_mode()
        if mode in MODE_PRESETS:
            self._apply_preset_to_widgets(mode)
        self.scanner.allow_level = self.allow_level()
        self.save()

    def on_mode_option_changed(self, *_):
        if self.building:
            return
        self._mode_touched = True
        self.scanner.allow_level = self.allow_level()
        detected = mode_of(self.mode_widget_values())
        idx = self.mode_combo.findData(detected)
        if idx >= 0 and self.mode_combo.currentIndex() != idx:
            prev = self.building
            self.building = True
            try:
                self.mode_combo.setCurrentIndex(idx)
            finally:
                self.building = prev
        self.save()

    def apply_widget_settings(self) -> None:
        """설정 값을 화면의 선택 상자·숫자 칸에 맞춘다(저장할 때 옛 화면 값으로 되돌리지 않게)."""
        spins = {"idle_sec": self.idle_spin, "timer_min": self.timer_spin, "work_alert_hours": self.work_spin}
        boxes = {"filter": self.filter_box,
                 "continue_by_typing": self.continue_by_typing_box, **self._mode_boxes}
        self.building = True
        try:
            for name, spin in spins.items():
                value = self.cfg.get(name)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and spin.value() != value:
                    spin.setValue(value)
            for name, box in boxes.items():
                value = self.cfg.get(name)
                if isinstance(value, bool) and box.isChecked() != value:
                    box.setChecked(value)
            level = self.allow_combo.findData(allow_level_of(self.cfg))
            if level >= 0 and self.allow_combo.currentIndex() != level:
                self.allow_combo.setCurrentIndex(level)
            title_mode = self.cfg.get("auto_title_mode")
            if title_mode not in ("off", "hard", "always"):
                title_mode = "off" if self.cfg.get("auto_task_title") is False else "hard"
            title_idx = self.auto_task_title_box.findData(title_mode)
            if title_idx >= 0 and self.auto_task_title_box.currentIndex() != title_idx:
                self.auto_task_title_box.setCurrentIndex(title_idx)
            shell_idx = self.shell_pair_send.findData(self.cfg.get("shell_pair_send", "send"))
            if shell_idx >= 0 and self.shell_pair_send.currentIndex() != shell_idx:
                self.shell_pair_send.setCurrentIndex(shell_idx)
            if hasattr(self, "taskbar_group_box"):   # 다른 PC 에서 바꾼 작업표시줄 묶기도 따라감(ISSUE-182)
                edge_idx = self.taskbar_edge_combo.findData(self.cfg.get("taskbar_edge_mode"))
                if edge_idx >= 0 and self.taskbar_edge_combo.currentIndex() != edge_idx:
                    self.taskbar_edge_combo.setCurrentIndex(edge_idx)
                tb = self.cfg.get("taskbar_group")
                if isinstance(tb, bool) and self.taskbar_group_box.isChecked() != tb:
                    self.taskbar_group_box.setChecked(tb)
            self._sync_mode_on_load()
            if isinstance(self.cfg.get("tree_columns"), dict):
                self.restore_tree_columns()
        finally:
            self.building = False
        self._tree_columns_dirty = False

    def rebuild_tree(self) -> None:
        """그룹 트리를 설정대로 다시 그린다. 펼침·선택·스크롤 위치는 유지."""
        expanded = {}
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            expanded[item.text(0)] = item.isExpanded()
        selected = {it.data(0, ROLE) or ("group", it.text(0)) for it in self.tree.selectedItems()}
        scroll = self.tree.verticalScrollBar().value()
        self.building = True
        try:
            self.tree.clear()
            self.other_group = None
        finally:
            self.building = False
        self.build_tree()
        self.building = True
        try:
            for i in range(self.tree.topLevelItemCount()):
                group = self.tree.topLevelItem(i)
                group.setExpanded(expanded.get(group.text(0), True))
                if ("group", group.text(0)) in selected:
                    group.setSelected(True)
                for j in range(group.childCount()):
                    child = group.child(j)
                    if child.data(0, ROLE) in selected:
                        child.setSelected(True)
        finally:
            self.building = False
        self.tree.verticalScrollBar().setValue(scroll)
        self.update_window_counts()
        self.monitor()
        self.reorder_thumbs()

    def save(self, *_):
        if self.building:
            return
        if getattr(self, "_defer_save", False):   # 20초 읽기 처리 중 — 끝에서 한 번만(ISSUE-181)
            self._save_pending = True
            return
        if _is_worktree_read_only():
            automation_log("작업 사본 매니저 — 저장 건너뜀(읽기 전용)", [str(Path(__file__).resolve())])
            return
        settings_before = {k: self.cfg.get(k) for k in SETTING_KEYS}
        groups = []
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            if group is self.other_group:
                continue
            folders = [group.child(j).data(0, ROLE) for j in range(group.childCount())
                       if group.child(j).data(0, FOREIGN_ROLE) is None]
            groups.append({"name": group.text(0), "profiles": folders})
        self.cfg.update(groups=groups, idle_sec=self.idle_spin.value(),
                        timer_min=self.timer_spin.value(), filter=self.filter_box.isChecked(),
                        work_alert_hours=self.work_spin.value(), pause_scan=self.pause_box.isChecked(),
                        reply_scan=self.reply_box.isChecked(), reply_toast=self.reply_toast_box.isChecked(),
                        peek_bg_claude=self.peek_bg_box.isChecked(), claude_tab_front=self.front_box.isChecked(),
                        auto_close_paused=self.auto_close_box.isChecked(), maximize=self.max_box.isChecked(),
                        auto_restart=self.auto_restart_box.isChecked(),
                        auto_click=self.click_box.isChecked(), allow_level=self.allow_level(),
                        auto_allow=self.allow_level() != "notify",   # 옛 판 매니저(다른 PC)가 읽는 값
                        auto_unminimize=self.unminimize_box.isChecked(),
                        keep_rendering=self.render_box.isChecked(),
                        startup_open_claude=self.startup_claude_box.isChecked(),
                        auto_title_mode=self.auto_task_title_box.currentData(),
                        continue_by_typing=self.continue_by_typing_box.isChecked(),
                        automation_mode=self.automation_mode(),
                        shell_pair_send=self.shell_pair_send.currentData())
        self.keep_mode_unless_touched()
        changed = setting_changes(settings_before, self.cfg)
        if changed:
            automation_log("설정 바뀜 — 이 PC 화면에서", changed)
        if self._tree_columns_dirty:   # 열 너비는 PC 마다 다를 수 있어 사용자가 바꿨을 때만 적는다
            self.cfg["tree_columns"] = self.tree_columns_state()
            self._tree_columns_dirty = False
        self.write_config(self.cfg_to_file())

    def keep_mode_unless_touched(self) -> None:
        """사람이 이 프로세스 화면에서 모드·자동화 칸을 바꾸지 않았는데 모드가 파일과 달라졌으면 파일 값으로 되돌린다(ISSUE-102).
        새 판을 깔면 풀 → 표준으로 바뀐 일이 두 번 — 어디서 바뀌든 사람 손이 아니면 공유 설정에 밀어 넣지 않는다."""
        base_mode = self.cfg_base.get("automation_mode")
        if self._mode_touched or base_mode is None or self.cfg.get("automation_mode") == base_mode:
            return
        automation_log("설정 모드 바뀜 막음 — 사람이 안 바꿨는데 파일과 다름", [
            f"{base_mode} → {self.cfg.get('automation_mode')} (파일 값 {base_mode} 그대로 둠)", process_note()])
        for key in (*MODE_PRESETS["full"], "automation_mode", "allow_level", "auto_allow"):
            if key in self.cfg_base:
                self.cfg[key] = self.cfg_base[key]
        QTimer.singleShot(0, self.apply_widget_settings)   # 화면 칸도 파일 값으로

    def add_group(self, *_):
        name, ok = QInputDialog.getText(self, "그룹 추가", "그룹 이름:")
        if ok and name.strip():
            self.group_item(name.strip())
            self.save()

    def remove_group(self, *_):
        groups = [it for it in self.tree.selectedItems() if not it.data(0, ROLE)
                  and it.text(0) != UNGROUPED and it is not self.other_group]
        for group in groups:
            children = group.takeChildren()
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(group))
            self.group_item(UNGROUPED).addChildren(children)
            self.cfg["work"].pop(f"group:{group.text(0)}", None)   # 그 그룹 작업 시간도 끝
            others = self.foreign["groups"].pop(group.text(0), [])  # 다른 PC 계정도 미분류로
            if others:
                self.foreign["groups"].setdefault(UNGROUPED, []).extend(others)
        if groups:
            self.update_window_counts()
            self.save()

    def move_group_order(self, name: str, where: str) -> bool:
        """그룹 줄 순서와 cfg['groups'] 를 함께 바꾸고 저장한다(ISSUE-136)."""
        current = self.group_names()
        wanted = reorder(current, name, where)
        if wanted == current:
            return False
        self.building = True
        try:
            items: dict[str, QTreeWidgetItem] = {}
            expanded: dict[str, bool] = {}
            selected: dict[str, bool] = {}
            for i in reversed(range(self.tree.topLevelItemCount())):
                it = self.tree.topLevelItem(i)
                if it is self.other_group:
                    continue
                gname = it.text(0)
                expanded[gname] = it.isExpanded()
                selected[gname] = it.isSelected()
                items[gname] = self.tree.takeTopLevelItem(i)
            for idx, gname in enumerate(wanted):
                it = items[gname]
                self.tree.insertTopLevelItem(idx, it)
                it.setExpanded(expanded.get(gname, True))
                it.setSelected(selected.get(gname, False))
        finally:
            self.building = False
        self.save()
        self.reorder_thumbs()
        self._state_cache = None
        if self.dashboard and self.dashboard.running:
            self.dashboard.set_state(self.dashboard_state())
        if hasattr(self, "side_bar") and self.side_bar.isVisible():
            self.side_bar.refresh()
        return True

    def move_profile_order(self, key: str, target_key: str, where: str) -> bool:
        """프로필 줄을 target_key 앞('before')/뒤('after')로 옮기고 트리 순서 저장 길을 탄다(ISSUE-173)."""
        if where not in ("before", "after") or not key or not target_key or key == target_key:
            return False
        items = {it.data(0, ROLE): it for it in self.profile_items()}
        src, dst = items.get(key), items.get(target_key)
        if src is None or dst is None:
            return False
        src_parent, dst_parent = src.parent(), dst.parent()
        if (src_parent is None or dst_parent is None
                or src_parent is self.other_group or dst_parent is self.other_group):
            return False
        before_order = list(self.profile_order())
        same_group = src_parent is dst_parent
        src_group, dst_group = src_parent.text(0), dst_parent.text(0)
        self.building = True
        try:
            src_parent.removeChild(src)
            dst_idx = dst_parent.indexOfChild(dst)
            insert_idx = dst_idx if where == "before" else dst_idx + 1
            dst_parent.insertChild(insert_idx, src)
        finally:
            self.building = False
        after_order = list(self.profile_order())
        order_changed = after_order != before_order
        if not order_changed and same_group:
            return False
        if not same_group:
            dst_parent.setExpanded(True)
        self.after_drop()
        self._state_cache = None
        if self.dashboard and self.dashboard.running:
            self.dashboard.set_state(self.dashboard_state())
        if hasattr(self, "side_bar") and self.side_bar.isVisible():
            self.side_bar.refresh()
        src_label = self.work_label(key)
        dst_label = self.work_label(target_key)
        pos_ko = "앞" if where == "before" else "뒤"
        automation_log(
            f"띠 끌어 놓기 — {src_label} → {dst_label} {pos_ko} (ISSUE-173)",
            [] if same_group else [f"그룹 이동: {src_group} → {dst_group}"],
        )
        if order_changed:
            confirm_signal(173, f"띠 끌어 놓기: {src_label} 자리 바뀜")
        return True

    def set_start_url(self, *_):
        folders = [k for k in self.selected_profiles() if not k.startswith("@")]
        if not folders:
            return
        url, ok = QInputDialog.getText(self, "시작 URL", f"프로필 {len(folders)}개의 시작 URL (비우면 해제):")
        if not ok:
            return
        url = url.strip()
        for folder in folders:
            if url:
                self.cfg["start_url"][folder] = url
            else:
                self.cfg["start_url"].pop(folder, None)
        self.save()

    def profile_option(self, key: str, name: str, default=False):
        return self.cfg.get("profile_options", {}).get(key, {}).get(name, default)

    def service_unavailable(self, key: str, service: str) -> bool:
        services = self.profile_option(key, "unavailable_services", [])
        return isinstance(services, (list, tuple, set)) and service in services

    def keep_all_tabs(self, key: str) -> bool:
        return bool(self.profile_option(key, "keep_all_tabs", False))

    def set_profile_option(self, keys: list[str], name: str, value):
        options = self.cfg.setdefault("profile_options", {})
        for key in keys:
            current = options.setdefault(key, {})
            if name == "unavailable_services":
                service, unavailable = value
                services = set(current.get(name, []))
                services.add(service) if unavailable else services.discard(service)
                current[name] = sorted(s for s in services if s in QUOTA_SERVICES)
                if not current[name]:
                    current.pop(name, None)
            else:
                if value:
                    current[name] = bool(value)
                else:
                    current.pop(name, None)
            if not current:
                options.pop(key, None)
        self.save()
        self.refresh_work(time.time())

    def set_service_unavailable(self, keys: list[str], service: str, unavailable: bool):
        if service not in QUOTA_SERVICES:
            return
        self.set_profile_option(keys, "unavailable_services", (service, unavailable))

    def set_keep_all_tabs(self, keys: list[str], keep: bool):
        self.set_profile_option(keys, "keep_all_tabs", keep)

    def set_quota_pause(self, keys: list[str], service: str, active: bool, resume_dt: datetime | None = None):
        keys = [key for key in keys if not self.service_unavailable(key, service)]
        if not keys:
            return
        store = self.cfg["quota_pauses"][service]
        now_dt = datetime.now()
        target_dt = resume_dt or calc_quota_resume(service, now_dt)
        resume_iso = target_dt.isoformat(timespec="minutes") if active else None
        for key in keys:
            if active and resume_iso:
                store[key] = resume_iso
            else:
                store.pop(key, None)
        self.save()
        self.refresh_work(time.time())

    def set_codex_score(self, keys: list[str], value: int | None = None):
        """계정별 코덱스 수치를 0~100으로 적거나 지운다."""
        keys = list(dict.fromkeys(key for key in keys if key and (key in self.profile_info or self.is_memo(key))))
        if not keys:
            return
        store = self.cfg.setdefault("quota_scores", {})
        if value is None:
            current = next((store.get(key) for key in keys if isinstance(store.get(key), int)), 0)
            value, ok = QInputDialog.getInt(self, "코덱스 수치", f"계정 {len(keys)}개의 코덱스 수치 (0~100):",
                                            int(current), 0, 100, 1)
            if not ok:
                return
        value = max(0, min(100, int(value)))
        for key in keys:
            store[key] = value
        self.save()
        self.refresh_work(time.time())

    def on_codex_scrub(self, item: QTreeWidgetItem, value: int, done: bool) -> None:
        """코덱스 막대를 누르거나 끌거나 휠을 굴림(ISSUE-080). 여러 줄을 골라 두고 그중 하나를 끌면 고른 줄 모두."""
        key = item.data(0, ROLE)
        if not key:
            return
        selected = [it for it in self.tree.selectedItems() if it.data(0, ROLE)]
        items = selected if (item.isSelected() and len(selected) > 1) else [item]
        for it in items:
            it.setData(CODEX_COL, SCORE_ROLE, value)
        self.statusBar().showMessage(f"코덱스 수치 {value}" + (f" — {len(items)}개 계정" if len(items) > 1 else ""), 3000)
        if done:
            store = self.cfg.setdefault("quota_scores", {})
            for it in items:
                store[it.data(0, ROLE)] = value
            self._score_timer.start(700)

    def clear_codex_score(self, keys: list[str]):
        store = self.cfg.setdefault("quota_scores", {})
        for key in keys:
            store.pop(key, None)
        self.save()
        self.refresh_work(time.time())

    def edit_quota_pause(self, keys: list[str], service: str):
        svc_name, _ = QUOTA_SERVICES[service]
        store = self.cfg["quota_pauses"][service]
        now_dt = datetime.now()
        cur_iso = next((store.get(k) for k in keys if quota_pause_text(store.get(k), now_dt)), None)
        default_dt = datetime.fromisoformat(cur_iso) if cur_iso else calc_quota_resume(service, now_dt)
        text, ok = QInputDialog.getText(
            self, f"{svc_name} 갱신 일시 수정",
            f"갱신 날짜·시간을 입력하세요 (비우고 확인하면 해제)\n"
            f"예: {default_dt:%Y-%m-%d %H:%M}, 12/06 14시, 12/06, 3일 후, 5시간 후",
            text=f"{default_dt:%Y-%m-%d %H:%M}",
        )
        if not ok:
            return
        if not text.strip():
            self.set_quota_pause(keys, service, False)
            return
        parsed = parse_quota_resume(text, now_dt)
        if not parsed or parsed <= now_dt:
            QMessageBox.information(self, f"{svc_name} 갱신 일시", "날짜·시간을 못 읽었거나 이미 지난 시각입니다.")
            return
        self.set_quota_pause(keys, service, True, resume_dt=parsed)

    def toggle_quota_pause(self, keys: list[str], service: str):
        store = self.cfg["quota_pauses"][service]
        now_dt = datetime.now()
        any_active = any(quota_pause_text(store.get(k), now_dt) for k in keys)
        self.set_quota_pause(keys, service, not any_active)

    def apply_quota_fill(self, start_item: QTreeWidgetItem, targets: list[QTreeWidgetItem], col: int):
        """구글 시트처럼 드래그한 프로필들의 코덱스/안티그래비티 칸에 시작 칸의 값(또는 해제)을 일괄 복사한다."""
        service = QUOTA_COLS.get(col)
        start_key = start_item.data(0, ROLE) if start_item else None
        if not service or not start_key:
            return
        if self.service_unavailable(start_key, service):
            self.statusBar().showMessage("사용 불가로 표시된 서비스는 갱신 시각을 복사하지 않습니다.", 8000)
            return
        keys = [it.data(0, ROLE) for it in targets if it.data(0, ROLE)]
        if not keys:
            return
        now_dt = datetime.now()
        cur_iso = self.cfg["quota_pauses"][service].get(start_key)
        if cur_iso and quota_pause_text(cur_iso, now_dt):
            self.set_quota_pause(keys, service, True, resume_dt=datetime.fromisoformat(cur_iso))
            msg = f"{QUOTA_SERVICES[service][0]} 일시({datetime.fromisoformat(cur_iso):%m/%d %H시})를 {len(keys)}개 프로필에 일괄 적용했습니다."
        else:
            self.set_quota_pause(keys, service, False)
            msg = f"{QUOTA_SERVICES[service][0]} 표시를 {len(keys)}개 프로필에서 일괄 해제했습니다."
        if service == "codex":
            scores = self.cfg.setdefault("quota_scores", {})
            score = scores.get(start_key)
            for key in keys:
                if isinstance(score, int):
                    scores[key] = score
                else:
                    scores.pop(key, None)
            self.save()
            if isinstance(score, int):
                msg += f" 코덱스 수치 {score}도 함께 복사했습니다."
        self.statusBar().showMessage(msg, 8000)

    def _close_inline_editor(self):
        ed = getattr(self, "_inline_editor", None)
        if ed is not None:
            self._inline_editor = None
            ed.deleteLater()

    def open_inline_quota_edit(self, item: QTreeWidgetItem, column: int):
        """탐색기 이름 바꾸기처럼 칸 위에서 바로 날짜·시간을 입력해 수정한다."""
        key = item.data(0, ROLE)
        service = QUOTA_COLS.get(column)
        if not key or not service:
            return
        self._close_inline_editor()
        now_dt = datetime.now()
        cur_iso = self.cfg["quota_pauses"][service].get(key)
        if cur_iso and quota_pause_text(cur_iso, now_dt):
            default_dt = datetime.fromisoformat(cur_iso)
        else:
            default_dt = calc_quota_resume(service, now_dt)
        rect = self.tree.visualItemRect(item)
        x = self.tree.columnViewportPosition(column)
        w = max(self.tree.columnWidth(column), 110)
        ed = QLineEdit(self.tree.viewport())
        ed.setGeometry(x, rect.y(), w, rect.height())
        ed.setText(f"{default_dt:%m/%d %H시}")
        ed.setToolTip("예: 12/06 14시, 2026-12-06 14:00, 3일 후, 5시간 후 (비우고 Enter = 해제, Esc = 취소)")
        ed.selectAll()
        ed.show()
        ed.setFocus()
        self._inline_editor = ed

        def _commit():
            if self._inline_editor is not ed:
                return
            txt = ed.text().strip()
            self._close_inline_editor()
            if not txt:
                self.set_quota_pause([key], service, False)
                return
            parsed = parse_quota_resume(txt, datetime.now())
            if not parsed or parsed <= datetime.now():
                self.statusBar().showMessage("날짜·시간을 못 읽었거나 이미 지난 시각입니다.", 6000)
                return
            self.set_quota_pause([key], service, True, resume_dt=parsed)

        orig_key_press = ed.keyPressEvent

        def _key_press(ev):
            if ev.key() == Qt.Key.Key_Escape:
                self._close_inline_editor()
                return
            orig_key_press(ev)

        ed.keyPressEvent = _key_press
        ed.returnPressed.connect(_commit)
        ed.editingFinished.connect(self._close_inline_editor)

    def on_tree_click(self, item, column):
        key = item.data(0, ROLE)
        if not key or column not in QUOTA_COLS:
            return
        mods = QApplication.keyboardModifiers()
        if mods & Qt.KeyboardModifier.AltModifier:
            selected = self.selected_profiles()
            targets = selected if (item.isSelected() and len(selected) > 1) else [key]
            self.toggle_quota_pause(targets, QUOTA_COLS[column])
            return
        if mods == Qt.KeyboardModifier.NoModifier and self.tree.was_selected_on_press:
            try:
                self._inline_timer.timeout.disconnect()
            except Exception:
                pass
            self._inline_timer.timeout.connect(lambda it=item, c=column: self.open_inline_quota_edit(it, c))
            self._inline_timer.start(220)

    def add_memo_account(self, *_, group: str | None = None):
        """크롬 프로필 없이 이메일·메모만으로 코덱스/안티그래비티 사용기간을 관리할 항목을 추가한다."""
        text, ok = QInputDialog.getText(
            self, "메모 계정 추가",
            "크롬 프로필 없는 계정(이메일 또는 이름)을 입력하세요\n(여러 개를 한꺼번에 넣으려면 쉼표로 구분):",
        )
        if not ok or not text.strip():
            return
        names = [n.strip() for n in text.split(",") if n.strip()]
        if not names:
            return
        target_group = group
        if not target_group:
            sel = self.tree.selectedItems()
            if sel:
                it = sel[0]
                target_group = it.parent().text(0) if it.data(0, ROLE) and it.parent() else (
                    it.text(0) if not it.data(0, ROLE) and it is not self.other_group else None)
        parent = self.group_item(target_group or UNGROUPED)
        memos = self.cfg.setdefault("memo_accounts", {})
        self.building = True
        try:
            for nm in names:
                idx = 1
                while f"memo:{idx}" in memos:
                    idx += 1
                mkey = f"memo:{idx}"
                memos[mkey] = nm
                parent.addChild(self.profile_item(mkey))
        finally:
            self.building = False
        self.save()
        self.refresh_work(time.time())

    def edit_memo_account(self, key: str):
        if not self.is_memo(key):
            return
        cur = self.cfg.get("memo_accounts", {}).get(key, "")
        text, ok = QInputDialog.getText(self, "메모 계정 이름 수정", "이메일 또는 메모 이름:", text=cur)
        if not ok or not text.strip():
            return
        self.cfg["memo_accounts"][key] = text.strip()
        self.save()
        self.refresh_work(time.time())

    def remove_memo_accounts(self, keys: list[str]):
        mkeys = [k for k in keys if self.is_memo(k)]
        if not mkeys:
            return
        if QMessageBox.question(self, "메모 계정 삭제", f"고른 메모 계정 {len(mkeys)}개를 지울까요?") != QMessageBox.StandardButton.Yes:
            return
        memos = self.cfg.get("memo_accounts", {})
        for k in mkeys:
            memos.pop(k, None)
            for svc in QUOTA_SERVICES:
                self.cfg["quota_pauses"][svc].pop(k, None)
            self.cfg.get("quota_scores", {}).pop(k, None)
            self.cfg.get("account_chat_lists", {}).pop(k, None)
            self.cfg.get("tags", {}).pop(k, None)
        self.building = True
        try:
            for it in self.profile_items():
                if it.data(0, ROLE) in mkeys and it.parent():
                    it.parent().removeChild(it)
        finally:
            self.building = False
        self.save()

    # ───── 창 열기 ─────
    def on_double_click(self, item, column):
        self._inline_timer.stop()
        key = item.data(0, ROLE)
        if not key:
            return
        if self.is_memo(key):
            self.edit_memo_account(key)
            return
        self.open_profiles([key])

    def open_menu(self, *_):
        selected = [k for k in self.selected_profiles() if not self.is_memo(k)]
        returned = self.returned_targets()
        menu = QMenu(self)
        act_open = menu.addAction(
            f"고른 프로필 열기 ({len(selected)}개)" if selected else "고른 프로필 열기",
            lambda ks=selected: self.open_profiles(ks, force_new=False),
        )
        act_open.setEnabled(bool(selected))
        act_new = menu.addAction(
            f"고른 프로필 새 창으로 열기 ({len(selected)}개)" if selected else "고른 프로필 새 창으로 열기",
            lambda ks=selected: self.open_profiles(ks, force_new=True),
        )
        act_new.setEnabled(bool(selected))
        act_recent = menu.addAction(
            f"열고 최근 대화로 ({len(selected)}개)" if selected else "열고 최근 대화로",
            lambda ks=selected: self.open_and_enter_recent(ks),
        )
        act_recent.setToolTip("고른 프로필을 열고 각자 Claude 프로젝트의 가장 최근 대화로 들어갑니다(탭은 닫지 않음).")
        act_recent.setEnabled(bool(selected))
        act_project = menu.addAction(
            f"저장 프로젝트 최근 대화로 열기 + 탭 정리 ({len(selected)}개)" if selected
            else "저장 프로젝트 최근 대화로 열기 + 탭 정리",
            lambda ks=selected: self.open_project_start_mode(ks),
        )
        act_project.setEnabled(bool(selected))
        menu.addSeparator()
        act_ret = menu.addAction(
            f"▶ 대기 없는 계정 일괄 열기 ({len(returned)}개)",
            self.open_returned_accounts,
        )
        act_ret.setEnabled(bool(returned))
        n_spent = self.spent_count()
        act_spent = menu.addAction(f"▶ 소진된 것 모두 이어서 ({n_spent}개)", self.resume_spent)
        act_spent.setToolTip("토큰이 끝났다가 풀린 계정 모두 — 어느 PC 에서 어떻게 닫았든. 닫힌 것은 그 대화로 열고 열린 창은 그 자리에서 "
                             "'계속'·'다시 시도' 등 단추를 누릅니다(없으면 기본은 입력 없이 '직접 이어서 필요' 알림).")
        act_spent.setEnabled(bool(n_spent))
        if self.one_by_one:
            cur = min(self.one_by_one["done"] + 1, self.one_by_one["total"])
            menu.addAction(f"⏹ 하나씩 이어서 멈추기 ({cur}/{self.one_by_one['total']})", self.stop_one_by_one)
        else:
            act_one = menu.addAction(f"▶ 하나씩 이어서 ({n_spent}개)", self.start_one_by_one)
            act_one.setToolTip("안 쓰는 창을 닫고, 풀린 계정을 한 번에 하나씩 열어 단추만 누른 뒤 답이 오면 닫고 다음 계정으로 넘어갑니다(ISSUE-120).")
            act_one.setEnabled(bool(n_spent))
        sched = self.spent_schedule()
        menu.addAction(f"⏰ 예약 취소 ({sched['date'][5:]} {sched['time']}부터 자동)" if sched else "⏰ 소진 풀린 것 시각 예약…",
                       (lambda: self.set_spent_schedule("")) if sched else self.ask_spent_schedule)
        menu.addSeparator()
        menu.addAction(f"🐢 이 PC: {self.pc_limits_text()} — 바꾸기…", self.set_pc_limits)
        button = self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if isinstance(button, QPushButton) else QCursor.pos())

    def open_selected(self, *_):
        self.open_profiles(self.selected_profiles())

    def open_profiles(self, folders, force_new: bool | None = None):
        if force_new is None:
            force_new = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        for folder in folders:
            if self.is_memo(folder):
                continue
            existing = [h for h, st in self.windows.items() if st["key"] == folder]
            if folder.startswith("@"):  # 기타 창은 새로 띄울 수 없어 앞으로만
                if existing:
                    activate(prioritize_claude_hwnds(existing)[0])
            elif existing and not force_new:
                activate(prioritize_claude_hwnds(existing)[0])
            elif any(q[0] == folder for q in self.launch_queue) or \
                    time.time() - self.__dict__.get("_launched_key_at", {}).get(folder, 0) < 20:
                pass   # 이미 줄 서 있거나 방금 띄움(창이 목록에 잡히기 전) — 여러 번 눌러도 창 하나(ISSUE-103)
            else:
                self.launch_queue.append((folder, self.cfg["start_url"].get(folder, ""), True))
            if len(folders) == 1 and any(q[0] == folder for q in self.launch_queue):
                self.solo_launch.add(folder)   # 하나만 직접 열기는 창 수 제한 없이(교사 결정 12-14, ISSUE-103)
        self.launch_next()

    def startup_claude_targets(self, now_dt: datetime | None = None) -> list[tuple[str, str]]:
        """앱 시작 때 열 Claude 프로필과 주소를 고른다. 기존 창·대기·제외 프로필은 빼고 계산만 한다."""
        now_dt = now_dt or datetime.now()
        open_keys = {st.get("key") for st in self.windows.values()} | {key for key, _url, _new in self.launch_queue}
        claude_sids = set(self.cfg.get("claude_sids", []))
        project_ids = self.cfg.get("project_ids", {})
        last_urls = self.cfg.get("last_chat_urls", {})
        excluded = set(self.cfg.get("claude_excluded", []))
        targets = []
        for key in self.profile_info:
            if self.is_memo(key) or key in open_keys:
                continue
            sid = self.sid(key)
            known_claude = sid in claude_sids or bool(project_ids.get(sid)) or bool(last_urls.get(sid))
            if not known_claude or sid in excluded or self.is_hard_pause(key):
                continue
            resume = self.pause_of(key)
            if resume and resume > now_dt:
                continue
            url = extract_chat_url(last_urls.get(sid)) or DEFAULT_GOTO_URL
            targets.append((key, url))
        return targets

    def open_startup_claude_profiles(self):
        """선택 설정을 켠 경우 Claude 계정의 닫힌 프로필 창을 순서대로 연다.
        이 PC 의 '켤 때 자동으로 열 창 수'(pc_limits startup_open, ISSUE-101)가 0 이면 안 열고, n 이면 앞의 n개만."""
        cap = self.pc_limit("startup_open", -1)
        if cap == 0:
            confirm_signal(101, "켤 때 열기: 제한 0 · 안 엶")
            self.statusBar().showMessage("이 PC 는 켤 때 Claude 창을 저절로 열지 않습니다 (🐢 이 PC 창 수 제한에서 바꿈).", 10000)
            return
        targets = self.startup_claude_targets()
        if not targets:
            self.statusBar().showMessage("시작할 Claude 프로필 창이 없습니다 (열려 있음·대기 중·Claude 미사용 계정 제외).", 10000)
            return
        skipped = 0
        if cap > 0 and len(targets) > cap:
            targets, skipped = targets[:int(cap)], len(targets) - int(cap)
        self.launch_queue.extend((key, url, True) for key, url in targets)
        confirm_signal(101, f"켤 때 열기: 제한 {cap} · 열기 {len(targets)} · 건너뜀 {skipped}")
        self.statusBar().showMessage(f"Claude 프로필 창 {len(targets)}개를 차례로 여는 중입니다…" +
                                     (f" (이 PC 제한으로 {skipped}개는 안 엶)" if skipped else ""), 10000)
        self.launch_next()

    def open_project_start_mode(self, folders):
        """각 프로필의 첫 저장 프로젝트를 새 창으로 열고 최근 대화만 남긴다."""
        if self.project_start_keys:
            QMessageBox.information(self, "프로젝트 시작 모드", "앞서 연 프로젝트 창이 준비 중입니다.")
            return
        plans, skipped = [], []
        for key in folders:
            if self.is_memo(key) or key not in self.profile_info:
                continue
            saved, why = self.default_project_of(key)
            if not saved:
                skipped.append(f"{self.profiles.get(key, key)} ({why})")
                continue
            title, pid = saved
            plans.append((key, title, pid))
        if not plans:
            QMessageBox.information(self, "프로젝트 시작 모드",
                                    "저장된 프로젝트가 있는 프로필이 없습니다.\n" + "\n".join(skipped[:10]))
            return
        lines = [f"• {self.profiles.get(key, key)} → {title} (최근 대화)" +
                 (" · 모든 탭 보존" if self.keep_all_tabs(key) else "")
                 for key, title, _pid in plans[:12]]
        if len(plans) > 12:
            lines.append(f"… 외 {len(plans) - 12}개")
        if skipped:
            lines.extend(["", "건너뜀:", *skipped[:8]])
        answer = QMessageBox.question(
            self, "프로젝트 시작 모드",
            f"저장 프로젝트가 있는 프로필 {len(plans)}개를 각각 새 창으로 열고,\n"
            "프로젝트의 최근 대화로 들어간 뒤 각 창의 다른 탭을 닫을까요?\n\n" + "\n".join(lines) +
            "\n\n창이 차례로 앞으로 올 수 있습니다. 작업 중 마우스·키보드를 쓰지 마세요.\n"
            "탭 닫기는 대화로 이동한 뒤 창별 탭 수를 다시 확인합니다. '모든 탭 보존' 프로필은 탭을 닫지 않습니다.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        keys = [key for key, _title, _pid in plans]
        self.project_start_keys = keys
        self.project_start_opts = {}
        self.project_start_existing_hwnds = set(self.windows)
        for key, _title, pid in plans:
            self.launch_queue.append((key, f"https://claude.ai/project/{pid}", True))
        self.launch_next()

    def open_and_enter_recent(self, folders) -> None:
        """고른 프로필을 열고 각 창을 Claude 프로젝트의 가장 최근 대화(대화 목록 맨 위)로 옮긴다 — 한 번에.
        이미 claude.ai 창이 열린 프로필은 그 창을 쓰고, 없으면 새 창(저장 프로젝트가 있으면 그 프로젝트,
        없으면 프로젝트 목록 → 맨 위 프로젝트)으로 연다. 다른 탭은 닫지 않는다."""
        if self.project_start_keys:
            QMessageBox.information(self, "열고 최근 대화로", "앞서 연 창이 준비 중입니다. 잠시 뒤 다시 해 주세요.")
            return
        keys = [k for k in folders if not self.is_memo(k) and k in self.profile_info]
        if not keys:
            QMessageBox.information(self, "열고 최근 대화로", "열 프로필을 트리에서 골라 주세요.")
            return
        ready, launch = [], []
        for key in keys:
            claude = [h for h, st in self.windows.items()
                      if st["key"] == key and "claude.ai" in (page_url(h) or "")]
            if claude:
                ready.append(prioritize_claude_hwnds(claude)[0])
            else:
                launch.append(key)
        lines = ([f"• {self.profiles.get(k, k)} — 열린 창 사용" for k in keys if k not in launch] +
                 [f"• {self.profiles.get(k, k)} — 새 창" for k in launch])
        answer = QMessageBox.question(
            self, "열고 최근 대화로",
            f"프로필 {len(keys)}개를 열고 각자 Claude 프로젝트의 가장 최근 대화(대화 목록 맨 위)로 들어갈까요?\n"
            "저장 프로젝트가 있으면 그 프로젝트, 없으면 프로젝트 목록 맨 위(최근에 쓴) 프로젝트입니다. 다른 탭은 닫지 않습니다.\n\n" +
            "\n".join(lines[:14]) + (f"\n… 외 {len(lines) - 14}개" if len(lines) > 14 else "") +
            "\n\n창이 차례로 앞으로 올 수 있습니다. 끝날 때까지 마우스·키보드를 쓰지 마세요.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not launch:
            self.enter_project_chat("top", targets=ready, project_name="", allow_foreground_targets=True)
            return
        self.project_start_opts = {"close": False, "need": "claude.ai", "extra": ready, "delay": 6000,
                                   "title": "열고 최근 대화로"}
        self.project_start_existing_hwnds = set(self.windows)
        launch_ready = []
        for key in launch:
            saved, why = self.default_project_of(key)
            if not saved and ("여럿" in why or "여러" in why):
                automation_log("열고 최근 대화로 건너뜀", [f"{self.profiles.get(key, key)} — {why}"])
                continue
            launch_ready.append(key)
            self.launch_queue.append((key, f"https://claude.ai/project/{saved[1]}" if saved else DEFAULT_GOTO_URL, True))
        self.project_start_keys = launch_ready
        if not launch_ready:
            self.finish_project_start_mode([], close=False, need="claude.ai", extra=ready, title="열고 최근 대화로")
            return
        self.statusBar().showMessage(f"프로필 {len(launch_ready)}개를 여는 중… 준비되면 최근 대화로 들어갑니다.", 15000)
        self.launch_next()

    # ───── Chrome 비정상 종료 뒤 '페이지를 복원하시겠습니까?' → 복구 자동 누르기 (ISSUE-047) ─────
    def check_restore_bubbles(self, now: float) -> None:
        """프로필 창에 복원 작은 창이 있으면, 사용자가 TYPING_IDLE 초 쉬고 있을 때 '복구'를 누른다(작은 창마다 3번까지)."""
        if now - getattr(self, "_restore_at", 0.0) < 2 or not self.cfg.get("auto_restore", True):
            return
        self._restore_at = now
        bubbles = {o: b for o, b in restore_bubbles().items() if o in self.windows and self.windows[o].get("folder")}
        for owner, bubble in bubbles.items():
            if self.restore_due(owner, bubble, now) and user_idle_seconds() >= TYPING_IDLE:
                self.press_restore(owner, bubble, now)

    def restore_due(self, owner: int, bubble: int, now: float) -> bool:
        """이 복원 작은 창의 '복구'를 지금 눌러야 하나(작은 창마다 3번까지).
        막 뜬 작은 창은 RESTORE_MIN_AGE 초 기다림 — 바로 누르면 Chrome 이 무시하는데 성공으로 보여, 작은 창이 30분 넘게
        남고 그 창 자동화가 '로그인 안 됨'으로 실패했음(12-15 164, ISSUE-108). 누른 작은 창이 아직 보이면: 탭이 늘었으면
        복구된 것(작은 창만 늦게 닫힘 — 다시 누르면 같은 탭이 두 벌, ISSUE-060), 탭 수가 그대로면 안 먹은 것 → 다시."""
        tried = self.__dict__.setdefault("_restore_tried", {})
        seen = self.__dict__.setdefault("_restore_seen", {})
        seen.setdefault(bubble, now)
        st = self.windows[owner]
        if tried.get(bubble, 0) >= 3 or now - seen[bubble] < RESTORE_MIN_AGE:
            return False
        if st.get("restore_bubble") == bubble:   # 이미 누른 작은 창
            if now - st.get("restored_at", now) < RESTORE_VERIFY:
                return False
            before, count = st.get("restore_tabs"), tab_count(owner)
            if before is None or count is None or count != before:
                tried[bubble] = 3   # 탭이 늘었음(복구됨) 또는 모름 → 더 안 누름
                return False
            return True
        return now - st.get("restored_at", float("-inf")) >= 60   # 방금 복구한 창에 새로 뜬 작은 창은 다시 안 누름

    def press_restore(self, owner: int, bubble: int, now: float) -> bool:
        tried = self.__dict__.setdefault("_restore_tried", {})
        tried[bubble] = tried.get(bubble, 0) + 1
        again = self.windows[owner].get("restore_bubble") == bubble
        tabs = tab_count(owner)
        try:
            ok = click_restore(bubble)
        except Exception as exc:
            ok = False
            diag_log.record_event("restore_click", component="restore", result="failed", error_type=type(exc).__name__)
        if ok:
            automation_log("페이지 복원 작은 창 → 복구" + (" (앞서 누른 것이 안 먹어 다시)" if again else ""), [self.label(owner)])
            self.windows[owner].update(restored_at=now, restore_bubble=bubble, restore_tabs=tabs)
            self.notify(f"↺ {self.label(owner)}", "Chrome 이 제대로 종료되지 않아 '복구'를 눌러 이전 탭을 되살렸습니다.")
            self.statusBar().showMessage(f"{self.label(owner)}: 페이지 복구를 눌렀습니다", 10000)
        return ok

    def settle_restore(self, hwnd: int, wait: float = 6.0) -> None:
        """자동화(맡기기·대화 옮기기) 전에: 이 창에 복원 작은 창이 있으면 '복구'를 눌러 치운다(되살아난 탭은 그대로).
        '새 탭 + 복원 작은 창'은 로그인 안 됨이 아니다 — 복구하거나 claude.ai 로 가면 로그인돼 있음(12-15 164, ISSUE-108)."""
        if hwnd not in self.windows or not self.cfg.get("auto_restore", True):
            return
        end = time.time() + wait
        while time.time() < end:
            bubble = restore_bubbles().get(hwnd)
            if not bubble:
                return
            now = time.time()
            if self.restore_due(hwnd, bubble, now):
                self.press_restore(hwnd, bubble, now)
            time.sleep(0.5)

    def finish_project_start_mode(self, keys, attempt=0, close: bool = True, need: str = "claude.ai/project/",
                                  extra: list[int] | tuple = (), title: str = "프로젝트 시작 모드"):
        """새 Chrome 창이 준비되면 각 최근 대화로 이동한다(close 면 다른 탭도 정리). extra = 이미 열려 있던 대상 창.
        비정상 종료로 '새 탭 + 복원 작은 창'이 뜬 창은: 복구(check_restore_bubbles) 뒤 되살아난 Claude 탭으로 바꿔 들어가고,
        Claude 탭이 없으면 그 프로필에 프로젝트 주소를 새 탭으로 한 번 더 연다(ISSUE-047)."""
        self.sync_windows(time.time())
        targets = [h for h in extra if h in self.windows]
        waiting = []
        bubbles = restore_bubbles()
        reopened = self.__dict__.setdefault("_start_reopened", set())
        for key in keys:
            new = [h for h, st in self.windows.items()
                   if h not in self.project_start_existing_hwnds and st.get("key") == key]
            candidates = [h for h in new if need in (page_url(h) or "")]
            if not candidates and need == "claude.ai":   # 복원된 창: 보이는 탭이 '새 탭'이어도 Claude 탭이 있으면 그 탭으로
                candidates = [h for h in new if h not in bubbles and has_claude_tab(h) and switch_to_claude_tab(h)]
            if candidates:
                targets.append(prioritize_claude_hwnds(candidates)[0])
                continue
            waiting.append(key)
            restored = [h for h in new if h not in bubbles and self.windows[h].get("restored_at")]
            if restored and key not in reopened and attempt >= 3:   # 복구했는데 Claude 탭이 없음 → 주소를 새 탭으로
                reopened.add(key)
                saved, why = self.default_project_of(key)
                if not saved and ("여럿" in why or "여러" in why):
                    automation_log("복구 뒤 프로젝트 열기 건너뜀", [f"{self.profiles.get(key, key)} — {why}"])
                else:
                    self.launch_queue.append((key, f"https://claude.ai/project/{saved[1]}" if saved else DEFAULT_GOTO_URL, False))
                    self.launch_next()
        if waiting and attempt < (25 if any(self.windows.get(h, {}).get("key") in waiting for h in bubbles) or reopened else 15):
            QTimer.singleShot(2000, lambda: self.finish_project_start_mode(
                keys, attempt + 1, close=close, need=need, extra=extra, title=title))
            return
        if targets:
            self.enter_project_chat("top", targets=targets, close_other_tabs=close, project_name="",
                                    allow_foreground_targets=True)
        if waiting:
            labels = [self.profiles.get(key, key) for key in waiting]
            QMessageBox.information(self, title,
                                    "아래 프로필은 Claude 창이 준비되지 않아 건너뛰었습니다:\n" + "\n".join(labels[:12]))

    def pc_limit(self, name: str, default: float) -> float:
        """이 PC 에만 쓰는 제한(ISSUE-098) — 공유 설정 'pc_limits' 아래 PC 이름별로 둔다(학교 PC 는 램이 적음)."""
        value = ((self.cfg.get("pc_limits") or {}).get(writer_lock.this_pc()) or {}).get(name)
        return value if isinstance(value, (int, float)) else default

    def set_pc_limits(self, *_):
        pc = writer_lock.this_pc()
        most, ok = QInputDialog.getInt(
            self, "이 PC 창 수 제한", f"[{pc}] 동시에 열어 둘 크롬 창 수 최대 (0 = 제한 없음)\n"
            "이만큼 열려 있으면 '이어서'·일괄 열기의 새 창은 하나가 닫힐 때까지 줄 서서 기다립니다.",
            int(self.pc_limit("max_windows", 0)), 0, 60, 1)
        if not ok:
            return
        gap, ok = QInputDialog.getDouble(
            self, "이 PC 창 수 제한", f"[{pc}] 새 창을 띄우는 간격(초) — 늘리면 CPU 가 한꺼번에 몰리지 않습니다 (기본 0.4)",
            float(self.pc_limit("launch_gap", 0.4)), 0.4, 60.0, 1)
        if not ok:
            return
        start, ok = QInputDialog.getInt(
            self, "이 PC 창 수 제한", f"[{pc}] 매니저를 켤 때(아침 시작 등) 저절로 열 Claude 창 수\n"
            "0 = 열지 않음 · -1 = 공유 설정('앱 시작 때 Claude 프로필 창 열기')대로 모두",
            int(self.pc_limit("startup_open", -1)), -1, 60, 1)
        if not ok:
            return
        self.cfg.setdefault("pc_limits", {})[pc] = {"max_windows": most, "launch_gap": gap, "startup_open": start}
        self.save()
        self.statusBar().showMessage(f"{pc}: {self.pc_limits_text()}", 8000)
        self.launch_next()

    def pc_limits_text(self) -> str:
        """이 PC 제한을 한 줄로 — '열기 ▾' 메뉴와 상태 줄에 보인다(ISSUE-101: 설정 메뉴 깊이 있어 못 찾음)."""
        most, start = int(self.pc_limit("max_windows", 0)), int(self.pc_limit("startup_open", -1))
        return (f"창 최대 {f'{most}개' if most else '제한 없음'} · 간격 {self.pc_limit('launch_gap', 0.4):g}초 · 켤 때 자동 열기 " +
                ("안 함" if start == 0 else f"{start}개까지" if start > 0 else "공유 설정대로"))

    def launch_next(self):
        """대기열 (프로필 키, 주소, 새 창?) 을 0.4초 간격으로 하나씩 띄운다(한꺼번에 띄우면 버벅임).
        새 창이 아니면 그 프로필의 마지막 창에 새 탭으로 열린다(창이 없으면 새 창).
        브라우저가 꺼져 있으면 첫 창이 뜰 때까지(최대 COLD_START_WAIT 초) 같은 브라우저의 나머지는 기다린다 — 켜지는 중에
        들어온 다른 프로필 요청을 Chrome 이 버려 소진 8개 중 첫 하나만 뜬 일(ISSUE-091). 다른 브라우저 것은 먼저 띄운다."""
        if not self.launch_queue:
            self.schedule_project_start()
            return
        cold = self.__dict__.setdefault("_cold_until", {})   # 브라우저 exe 이름 → 첫 창을 기다리는 기한
        now = time.time()
        for name in [n for n, until in cold.items() if now >= until or browser_has_window(n)]:
            cold.pop(name)
        idx = next((i for i, q in enumerate(self.launch_queue)
                    if os.path.basename(str(self.profile_info[q[0]]["exe"])).lower() not in cold), None)
        if idx is None:   # 남은 것이 모두 켜지는 중인 브라우저 것 — 1초 뒤 다시
            if not self.__dict__.get("_cold_retry"):
                self._cold_retry = True
                QTimer.singleShot(1000, lambda: (setattr(self, "_cold_retry", False), self.launch_next()))
            return
        most = int(self.pc_limit("max_windows", 0))
        recent = [t for t in self.__dict__.get("_launched_at", []) if time.time() - t < 20]
        solos = [i for i, q in enumerate(self.launch_queue) if q[0] in self.solo_launch
                 and os.path.basename(str(self.profile_info[q[0]]["exe"])).lower() not in cold]
        if solos:   # 하나씩 직접 연 것은 먼저, 창 수 제한 없이 — 제한은 일괄 열기만(교사 결정 12-14, ISSUE-103)
            idx = solos[0]
            confirm_signal(103, f"직접 열기 제한 예외: 현재 창 {len(self.windows)} · 제한 {most} · 대기 {len(self.launch_queue)}")
        elif most and self.launch_queue[idx][2] and len(self.windows) + len(recent) >= most + self._extra_windows(idx):   # 새 창만 센다(탭은 그대로)
            tabs = [i for i, q in enumerate(self.launch_queue) if not q[2]]
            if tabs:   # 창이 꽉 찼으면 새 탭 요청 먼저
                idx = tabs[0]
            else:
                self._make_room_for_resume()
                if not self.__dict__.get("_limit_retry"):
                    self._limit_retry = True
                    self.statusBar().showMessage(f"창 {most}개 제한 — 남은 {len(self.launch_queue)}개는 창이 닫히면 엽니다", 10000)
                    QTimer.singleShot(10_000, lambda: (setattr(self, "_limit_retry", False), self.launch_next()))
                return
        key, url, new_window = self.launch_queue.pop(idx)
        self.solo_launch.discard(key)
        if new_window:
            self._launched_at = [t for t in self.__dict__.get("_launched_at", []) if time.time() - t < 20] + [time.time()]
            self.__dict__.setdefault("_launched_key_at", {})[key] = time.time()
        if key in self.pending_continue and key not in self._resume_opened_at:   # 줄 서서 기다린 만큼 대기 기한 갱신(창 뜬 뒤 3분은 _resume_mark_opened)
            self.pending_continue[key] = time.time() + RESUME_LAUNCH_TIMEOUT
        info = self.profile_info[key]
        exe_name = os.path.basename(str(info["exe"])).lower()
        if not browser_has_window(exe_name):
            cold[exe_name] = now + COLD_START_WAIT
        args = [info["exe"], f"--profile-directory={info['folder']}"]
        if self.render_box.isChecked():
            args += RENDER_FLAGS   # 브라우저가 이미 켜져 있으면 무시되고, 새로 켜질 때 먹는다
        if new_window:
            args.append("--new-window")
            if self.max_box.isChecked():
                args.append("--start-maximized")
        if url:
            args.append(url)
        subprocess.Popen(args)
        QTimer.singleShot(5000, lambda: self.update_render_hint(force=True))   # 새로 켜졌으면 안내를 다시 본다
        if self.launch_queue:
            QTimer.singleShot(int(self.pc_limit("launch_gap", 0.4) * 1000), self.launch_next)
        else:   # 마지막 창을 띄웠으면 '열고 최근 대화로'·프로젝트 시작 마무리를 예약(전에는 다음 열기 때까지 안 돼
            self.schedule_project_start()   # '앞선 창이 준비 중'으로 막힘 — 교사 보고 2026-12-04, ISSUE-060)

    def _resume_waiting_keys(self) -> list[str]:
        """단추로 한 이어서 가운데 창 자리가 없어 줄 서 있는 계정."""
        session = self.resume_session
        if not session or session.get("auto"):
            return []
        return [q[0] for q in self.launch_queue if q[2] and q[0] in self.pending_continue]

    def _extra_windows(self, idx: int) -> int:
        """비울 창이 없을 때 제한을 넘겨 열 수 — 단추로 이어서 하는 계정만, 메모리가 넉넉할 때(ISSUE-190)."""
        if not self.__dict__.get("_room_empty") or self.launch_queue[idx][0] not in self._resume_waiting_keys():
            return 0
        return EXTRA_WINDOWS if memory_used_percent() < MEMORY_OK_PERCENT else 0

    def _make_room_for_resume(self) -> None:
        """창이 꽉 차 이어서 할 계정이 기다리면 다 쓴 창(일시 중지·끝남)을 그만큼 닫고 바로 다음 창을 연다(ISSUE-190)."""
        keys = self._resume_waiting_keys()
        if not keys or getattr(self, "_slot_free_busy", False):
            return
        most = int(self.pc_limit("max_windows", 0))
        recent = [t for t in self.__dict__.get("_launched_at", []) if time.time() - t < 20]
        need = min(len(keys), max(1, len(self.windows) + len(recent) + len(keys) - most))

        def done(closed: list[int]) -> None:
            self._room_empty = not closed
            if closed:
                self.statusBar().showMessage(f"다 쓴 창 {len(closed)}개를 닫고 이어서 엽니다 — 기다리는 계정 {len(keys)}개", 10000)
            if closed or memory_used_percent() < MEMORY_OK_PERCENT:
                QTimer.singleShot(1500, self.launch_next)

        self._free_slots(need, on_done=done, hurry=True)

    def schedule_project_start(self) -> None:
        if self.project_start_keys:
            keys, self.project_start_keys = self.project_start_keys, None
            opts = dict(self.project_start_opts)
            delay = opts.pop("delay", 12000)
            QTimer.singleShot(delay, lambda ks=keys, o=opts: self.finish_project_start_mode(ks, **o))

    # ───── 미리보기 / 감시 / 알림 ─────
    def label(self, hwnd: int) -> str:
        st = self.windows.get(hwnd)
        if not st:
            return "닫힌 창"
        return self.profiles[st["folder"]] if st["folder"] else f"기타 · {self.other_name(st['aumid'])}"

    def profile_order(self) -> dict[str, int]:
        return {item.data(0, ROLE): i for i, item in enumerate(self.profile_items())}

    def sort_key(self, hwnd: int, order: dict[str, int] | None = None):
        if order is None:
            order = self.profile_order()
        return (order.get(self.windows[hwnd]["key"], 10_000), hwnd)

    def reorder_thumbs(self):
        """미리보기를 트리 순서(그룹 → 프로필)대로 늘어놓는다."""
        order = self.profile_order()
        wanted = sorted(self.windows, key=lambda h: self.sort_key(h, order))
        current = [self.thumbs.item(i).data(ROLE) for i in range(self.thumbs.count())]
        if wanted == current:
            return
        while self.thumbs.count():
            self.thumbs.takeItem(0)
        for hwnd in wanted:
            self.thumbs.addItem(self.windows[hwnd]["item"])
        self.apply_filter()

    def apply_filter(self):
        chosen = set(self.selected_profiles()) if self.filter_box.isChecked() else set()
        for st in self.windows.values():
            st["item"].setHidden(bool(chosen) and st["key"] not in chosen)

    def update_window_counts(self) -> None:
        """창 목록이 바뀔 때만 프로필·그룹(미분류·기타 포함)의 '창' 칸 숫자를 고친다(ISSUE-139)."""
        counts: dict[str, int] = {}
        for st in self.windows.values():
            counts[st["key"]] = counts.get(st["key"], 0) + 1
        self.building = True
        try:
            for i in range(self.tree.topLevelItemCount()):
                group = self.tree.topLevelItem(i)
                group_total = 0
                for j in range(group.childCount()):
                    child = group.child(j)
                    if child.data(0, FOREIGN_ROLE) is not None:
                        continue
                    key = child.data(0, ROLE)
                    if self.is_memo(key):
                        if child.text(WINDOW_COL) != "-":
                            child.setText(WINDOW_COL, "-")
                        continue
                    n = counts.get(key, 0)
                    group_total += n
                    txt = str(n) if n else ""
                    if child.text(WINDOW_COL) != txt:
                        child.setText(WINDOW_COL, txt)
                gtxt = str(group_total) if group_total else ""
                if group.text(WINDOW_COL) != gtxt:
                    group.setText(WINDOW_COL, gtxt)
            group_cnt = self.tree.topLevelItemCount()
            sum_total = sum(int(self.tree.topLevelItem(i).text(WINDOW_COL) or 0) for i in range(group_cnt))
            confirm_signal(139, f"트리 창 칸: 창 {len(self.windows)} · 그룹 {group_cnt} · 합계 {sum_total} (눈으로: 나눔 막대·스크롤 렉)")
        finally:
            self.building = False

    def sync_windows(self, now: float) -> bool:
        live = chrome_windows()
        changed = False
        live_set = set(live)
        for hwnd in [h for h in self.windows if h not in live_set]:  # 닫힌 창
            self.thumbs.takeItem(self.thumbs.row(self.windows.pop(hwnd)["item"]))
            self._window_title_cache.pop(hwnd, None)
            self._taskbar_grouped.discard(hwnd)
            if hasattr(self, "_taskbar_group_kinds"):
                self._taskbar_group_kinds.pop(hwnd, None)
            changed = True
        for hwnd in live:
            if hwnd in self.windows:
                continue
            aumid = window_aumid(hwnd)
            if not aumid:
                continue  # 앱 ID 가 아직 안 붙은 막 뜬 창은 다음 차례에
            folder = self.aumids.get(aumid)
            item = QListWidgetItem()
            item.setData(ROLE, hwnd)
            item.setSizeHint(QSize(THUMB_W + 16, THUMB_H + 64))
            self.windows[hwnd] = {"folder": folder, "aumid": aumid, "key": folder or f"@{aumid}",
                                  "item": item, "sig": None, "last_change": now, "watch": False,
                                  "alerted": False, "deadline": None,
                                  "text_watch": [], "text_seen": set()}   # 글자 감시: 찾을 글, 지금 보이는 것
            changed = True
        if self.taskbar_group_box.isChecked():
            grouped_any = False
            self._taskbar_batch = True
            try:
                for hwnd in live:
                    if hwnd not in self._taskbar_grouped:
                        self.attach_taskbar_group(hwnd)
                        self._taskbar_grouped.add(hwnd)
                        grouped_any = True
            finally:
                self._taskbar_batch = False
            if grouped_any:
                self._log_taskbar_group_signal()
        if changed:
            self.building = True
            try:
                self.refresh_other_group()
            finally:
                self.building = False
            self.reorder_thumbs()
            self.update_window_counts()
        return changed

    def taskbar_edge_mode(self) -> str:
        mode = self.taskbar_edge_combo.currentData() if hasattr(self, "taskbar_edge_combo") else None
        if mode not in ("same", "edge"):
            mode = (getattr(self, "cfg", None) or {}).get("taskbar_edge_mode")
        return mode if mode in ("same", "edge") else "same"

    def _log_taskbar_group_signal(self) -> None:
        kinds = getattr(self, "_taskbar_group_kinds", None) or {}
        if not kinds:
            return
        groups_seen = {g for g, _k in kinds.values() if g}
        chrome_cnt = sum(1 for _g, k in kinds.values() if k == "chrome")
        edge_cnt = sum(1 for _g, k in kinds.values() if k == "edge")
        other_cnt = sum(1 for _g, k in kinds.values() if k == "other")
        confirm_signal(
            148,
            f"작업표시줄 묶음: 그룹 {len(groups_seen)} · Chrome {chrome_cnt} · Edge {edge_cnt} · 기타 {other_cnt} "
            f"· mode {self.taskbar_edge_mode()} (눈으로: 흰 아이콘 없음)",
        )

    def attach_taskbar_group(self, hwnd: int) -> None:
        """그룹 프로필(Chrome·Edge)·미분류(한 단추)·기타 브라우저 창에 작업표시줄 그룹 앱 ID 를 지정한다. 제외는 안 건드림."""
        import taskbar_id
        kinds = self.__dict__.setdefault("_taskbar_group_kinds", {})
        aumid = window_aumid(hwnd)  # 원래 ID 속성을 우선해 그룹을 다시 찾지 않는다.
        if not aumid:
            return
        key = self.aumids.get(aumid)
        if not key:
            if aumid.startswith("MySkills."):
                return
            st = self.windows.get(hwnd)
            if st is not None and (st.get("folder") is not None or not str(st.get("key") or "").startswith("@")):
                return
            icon = data_dir(SKILL) / "group_icons" / "other.ico"
            taskbar_id.make_icon(icon, taskbar_id.OTHER_LETTER, taskbar_id.OTHER_COLOR)
            taskbar_id.mark_other(hwnd, icon)
            kinds[hwnd] = ("", "other")
            if not getattr(self, "_taskbar_batch", False):
                self._log_taskbar_group_signal()
            return
        if key not in self.profile_info or self.is_claude_excluded(key):
            return
        info = self.profile_info[key]
        is_edge = key.startswith("edge:") or bool(info.get("browser", {}).get("prefix"))
        browser_env = info.get("browser", {}).get("env")
        if browser_env and os.environ.get(browser_env):
            return
        group = self.group_of_key(key)
        groups = self.cfg.get("groups") or []
        number = next((i + 1 for i, row in enumerate(groups) if row.get("name") == group), 0)
        ungrouped = not number or group == UNGROUPED   # 미분류도 한 단추로(선생님 12-19), 제외는 위에서 이미 빠짐
        tag = "Ungrouped" if ungrouped else str(number)
        if ungrouped:
            group = UNGROUPED
            group_keys = [k for k in self.profile_info
                          if (self.group_of_key(k) or UNGROUPED) == UNGROUPED and not self.is_claude_excluded(k)] or [key]
        else:
            group_keys = [k for k in self.group_profile_keys(group) if k in self.profile_info]
        chrome_keys = [k for k in group_keys if not (k.startswith("edge:") or self.profile_info[k].get("browser", {}).get("prefix"))]
        edge_keys = [k for k in group_keys if k.startswith("edge:") or self.profile_info[k].get("browser", {}).get("prefix")]
        edge_mode = self.taskbar_edge_mode()
        if is_edge and edge_mode == "edge":
            app_id = f"MySkills.Group.{tag}.Edge"
            display_name = f"{group} (Edge)"
            first_key = edge_keys[0] if edge_keys else key
        else:
            app_id = f"MySkills.Group.{tag}"
            display_name = group
            first_key = chrome_keys[0] if chrome_keys else (edge_keys[0] if edge_keys else key)
        first_info = self.profile_info[first_key]
        exe = first_info.get("exe") or first_info.get("browser", {}).get("exe", "chrome.exe")
        first_folder = first_info.get("folder", first_key)
        command = f'"{exe}" --profile-directory="{first_folder}"'
        colors = ["#4285f4", "#34a853", "#fbbc04", "#ea4335", "#a142f4", "#00acc1"]
        if ungrouped:
            icon = data_dir(SKILL) / "group_icons" / "ungrouped.ico"
            taskbar_id.make_icon(icon, "미", "#8d6e63")
        else:
            icon = data_dir(SKILL) / "group_icons" / f"{number}.ico"
            taskbar_id.make_icon(icon, group[:1] or "G", colors[(number - 1) % len(colors)])
        taskbar_id.mark_group(hwnd, display_name, number, command, icon, app_id=app_id)
        kinds[hwnd] = (group, "edge" if is_edge else "chrome")
        if not getattr(self, "_taskbar_batch", False):
            self._log_taskbar_group_signal()

    def on_taskbar_edge_mode_changed(self, *_) -> None:
        mode = self.taskbar_edge_combo.currentData()
        if mode not in ("same", "edge"):
            return
        self._taskbar_group_settings.setValue("edge_mode", mode)
        if self.cfg.get("taskbar_edge_mode") != mode:   # 공유 설정(ISSUE-182)
            self.cfg["taskbar_edge_mode"] = mode
            self.save()
        self._taskbar_grouped.clear()
        if hasattr(self, "_taskbar_group_kinds"):
            self._taskbar_group_kinds.clear()
        if self.taskbar_group_box.isChecked():
            self._taskbar_batch = True
            try:
                for hwnd in list(self.windows):
                    self.attach_taskbar_group(hwnd)
                    self._taskbar_grouped.add(hwnd)
            finally:
                self._taskbar_batch = False
            self._log_taskbar_group_signal()

    def toggle_taskbar_grouping(self, enabled: bool) -> None:
        import taskbar_id
        self._taskbar_group_settings.setValue("enabled", enabled)
        cfg = getattr(self, "cfg", None)
        if isinstance(cfg, dict) and cfg.get("taskbar_group") is not bool(enabled):   # 공유 설정(ISSUE-182)
            cfg["taskbar_group"] = bool(enabled)
            if hasattr(self, "save"):
                self.save()   # 다른 PC 설정을 받아들이는 중(building)이면 save 가 알아서 건너뜀
        self._taskbar_grouped.clear()
        if hasattr(self, "_taskbar_group_kinds"):
            self._taskbar_group_kinds.clear()
        if enabled:
            self._taskbar_batch = True
            try:
                for hwnd in list(self.windows):
                    self.attach_taskbar_group(hwnd)
                    self._taskbar_grouped.add(hwnd)
            finally:
                self._taskbar_batch = False
            self._log_taskbar_group_signal()
        else:
            for hwnd in list(self.windows):
                taskbar_id.restore_window(hwnd)

    def capture_some(self, now: float):
        """창을 돌아가며 찍는다. 한 번에 CAPTURE_BUDGET 초까지만."""
        preview_visible = hasattr(self, "right_tabs") and self.right_tabs.currentIndex() == 2
        if not preview_visible and not any(st["watch"] for st in self.windows.values()):
            return
        self.capture_order = [h for h in self.capture_order if h in self.windows]
        self.capture_order += [h for h in self.windows if h not in self.capture_order]
        started = time.perf_counter()
        done = 0
        while done < len(self.capture_order) and time.perf_counter() - started < CAPTURE_BUDGET:
            hwnd = self.capture_order.pop(0)
            self.capture_order.append(hwnd)
            done += 1
            st = self.windows[hwnd]
            if (not preview_visible and not st["watch"]) or win32gui.IsIconic(hwnd) or st["item"].isHidden():
                continue  # 최소화된 창은 마지막 화면 유지, 미리보기 탭이 꺼져 있으면 감시 창만 찍음
            try:
                image = to_qimage(capture_bits(hwnd))
            except Exception:
                image = None
            if image is None:
                continue
            st["item"].setIcon(QIcon(QPixmap.fromImage(image)))
            sig = signature(image)
            if st["sig"] is None or difference(sig, st["sig"]) > CHANGE_THRESHOLD:
                st["last_change"] = now
                st["alerted"] = False
            st["sig"] = sig

    def update_render_hint(self, force: bool = False):
        if not force and time.time() - getattr(self, "last_render_check", 0) < 600:   # 확인에 0.6초쯤 걸려 10분마다
            return
        self.last_render_check = time.time()
        if not self.render_box.isChecked():
            self.render_hint.hide()
            return
        info = browser_main_info()
        self.browser_info = info
        missing = [name for name, i in info.items() if not i["flags"]]
        self.render_missing = missing   # 현황판 맨 위 안내(ISSUE-058)
        if missing:
            self.render_hint.setText(render_note(info))
            self.render_hint.show()
        else:
            self.render_hint.hide()

    def restore_minimized(self, *_):
        hwnds = [h for h in self.windows if win32gui.IsIconic(h)]
        for hwnd in hwnds:
            restore_behind(hwnd)
        self.statusBar().showMessage(f"최소화된 창 {len(hwnds)}개를 뒤쪽에 펼쳤습니다 — 이제 미리보기가 계속 바뀝니다.", 10000)

    def update_minimized(self):
        minimized = [h for h in self.windows if win32gui.IsIconic(h)]
        if minimized and self.unminimize_box.isChecked() and time.time() - getattr(self, "last_unminimize", 0) > 10:
            self.last_unminimize = time.time()
            for hwnd in minimized:
                restore_behind(hwnd)
            minimized = []
        if minimized:
            txt = f"🗕 최소화된 창 펼치기 ({len(minimized)})"
            if self.restore_button.text() != txt:
                self.restore_button.setText(txt)
            if self.restore_button.isHidden():
                self.restore_button.show()
        elif not self.restore_button.isHidden():
            self.restore_button.hide()

    def monitor(self):
        tick_started = time.perf_counter()
        now = time.time()
        self.sync_windows(now)
        self._request_window_titles()
        sync_ms = (time.perf_counter() - tick_started) * 1000.0
        fg = foreground_root_window()
        if fg in self.windows and user_idle_seconds() < TYPING_IDLE:
            _touched_windows.add(fg)   # 사람이 그 창을 씀 — 뒤 Claude 탭에 새 글을 보냈을 수 있다(ISSUE-113)
            self._window_touched_at[fg] = now
        for h in [h for h in self._window_touched_at if h not in self.windows]:
            self._window_touched_at.pop(h, None)
        last_scroll = getattr(self, "_main_tree_scroll_at", None)
        scrolling_tree = last_scroll is not None and (time.monotonic() - last_scroll) < 1.5
        if not scrolling_tree:
            self.capture_some(now)
            self.refresh_work(now)
        capture_work_ms = (time.perf_counter() - tick_started) * 1000.0 - sync_ms
        now_dt = datetime.now()
        self.check_pauses(now_dt)
        self.auto_close_paused(now)
        self.step_one_by_one(now)
        self.update_pause_summary(now_dt)
        self.update_minimized()
        self.update_render_hint()
        for key, deadline in list(self.pending_continue.items()):   # 창이 끝내 안 뜨거나 기한 지난 '이어서'는 알리고 치움
            if now > deadline:
                self._expire_pending_continue(key, "창이 안 뜨거나 대화를 못 읽음")
        self.check_restore_bubbles(now)
        self._auto_report_new_failures(now_dt)
        self.log_state(now)
        if self.dashboard and self.dashboard.running:
            self.handle_dashboard_actions()
            if now - self._dashboard_at >= 2:
                self._dashboard_at = now
                self.dashboard.set_state(self.dashboard_state())
                self.dashboard.set_chats(self.dashboard_chats())
        idle_limit = self.idle_spin.value()
        for hwnd, st in self.windows.items():
            lines = [self.label(hwnd), self._window_title_cache.get(hwnd, "")[:34]]
            status = []
            if st["watch"]:
                idle = int(now - st["last_change"])
                status.append(f"감시 · 변화 없음 {idle}초")
                if idle >= idle_limit and not st["alerted"]:
                    st["alerted"] = True
                    self.alert(hwnd, f"{idle_limit}초 동안 화면 변화가 없습니다.")
            if st["deadline"]:
                remaining = int(st["deadline"] - now)
                if remaining <= 0:
                    st["deadline"] = None
                    self.alert(hwnd, f"{self.timer_spin.value()}분 타이머가 끝났습니다.")
                else:
                    status.append(f"타이머 {remaining // 60}:{remaining % 60:02d}")
            work = self.cfg["work"].get(st["key"])
            if work:
                status.append(f"작업 {fmt_hm(now - work['start'])}")
            if win32gui.IsIconic(hwnd):
                status.append("🗕 최소화 — 그림 멈춤")
            reply_info = self.replies.get(hwnd, {})
            reply = reply_info.get("status")
            if reply in REPLY_MARK:
                mark = f"{REPLY_MARK[reply]} {reply}"
                status.append(f"💤 {mark}" if reply_info.get("sleeping") else mark)
            pause = self.pause_text(st["key"], now_dt)
            if pause:
                status.append(pause)
            if st["text_watch"]:
                status.append("글자 감시" + (" ●" if st["text_seen"] else ""))
            if status:
                lines.append(" · ".join(status))
            new_text = "\n".join(lines)
            if st["item"].text() != new_text:
                st["item"].setText(new_text)
        elapsed_ms = (time.perf_counter() - tick_started) * 1000.0
        if elapsed_ms > UI_SLOW_MS:
            automation_log("monitor 단계", [f"{elapsed_ms:.1f}ms (창 동기화 {sync_ms:.1f}ms, 캡처·작업 {capture_work_ms:.1f}ms, 나머지 {elapsed_ms - sync_ms - capture_work_ms:.1f}ms)"])

    def _request_window_titles(self) -> None:
        """창 제목 조회는 창 프로세스 응답을 기다릴 수 있어 스레드풀에서 읽는다."""
        if self._window_title_refreshing:
            return
        hwnds = tuple(self.windows)
        if not hwnds:
            return
        self._window_title_refreshing = True
        job = BackgroundCall(lambda: {hwnd: win_title(hwnd) for hwnd in hwnds})
        self._window_title_job = job
        job.signals.finished.connect(self._window_titles_finished)
        QThreadPool.globalInstance().start(job)

    def _window_titles_finished(self, outcome: tuple[bool, object, Exception | None, float]) -> None:
        self._window_title_refreshing = False
        self._window_title_job = None
        ok, titles, error, elapsed_ms = outcome
        if not ok:
            automation_log("창 제목 읽기 실패", [f"{type(error).__name__} ({elapsed_ms:.1f}ms)"])
            return
        if elapsed_ms > UI_SLOW_MS:
            automation_log("창 제목 백그라운드 읽기", [f"{len(titles)}개 {elapsed_ms:.1f}ms"])
        for hwnd, title in titles.items():
            if hwnd in self.windows and self._window_title_cache.get(hwnd) != title:
                self._window_title_cache[hwnd] = title

    def alert(self, hwnd: int, message: str):
        st = self.windows[hwnd]
        st["item"].setBackground(ALERT_BG)
        self.notify(self.label(hwnd), message, beep=True)

    # ───── 알림 모아 띄우기: 짧은 사이에 여러 개 오면 한 번만 (ISSUE-034) ─────
    NOTICE_GATHER_MS = 1500
    NOTICE_MAX_LINES = 8

    def notify(self, title: str, message: str, popup_seconds: float | None = None, beep: bool = False) -> None:
        """트레이 알림(+선택: 마우스 옆 팝업, 삐 소리)을 잠깐 모았다가 한 번에 띄운다."""
        self._notices.append((title, message, popup_seconds, beep))
        self._start_notice_timer()

    def notify_reply(self, hwnd: int, title: str, body: str) -> None:
        """답변 미니 팝업도 모았다가 한 번에(여러 개면 목록으로)."""
        self._reply_notices.append((hwnd, title, body))
        self._start_notice_timer()

    def _start_notice_timer(self) -> None:
        if not self._notice_timer.isActive():   # 첫 알림부터 잰다(계속 미뤄지지 않게)
            self._notice_timer.start(self.NOTICE_GATHER_MS)

    def flush_notices(self) -> None:
        notices, self._notices = self._notices, []
        replies, self._reply_notices = self._reply_notices, []
        if len(notices) == 1:
            title, message, seconds, beep = notices[0]
            self.tray.showMessage(title, message)
            if seconds:
                self.popup.show_text(f"{title}\n{message}", seconds)
        elif notices:
            lines = [f"{title} — {message.splitlines()[0] if message else ''}" for title, message, _, _ in notices]
            if len(lines) > self.NOTICE_MAX_LINES:
                lines = lines[:self.NOTICE_MAX_LINES] + [f"… 외 {len(lines) - self.NOTICE_MAX_LINES}개"]
            head = f"🔔 알림 {len(notices)}개"
            self.tray.showMessage(head, "\n".join(lines))
            seconds = max((s for _, _, s, _ in notices if s), default=0)
            if seconds:
                self.popup.show_text(head + "\n" + "\n".join(lines), max(seconds, 10))
        if any(beep for *_, beep in notices):
            QApplication.beep()   # 여러 개여도 한 번만
        if len(replies) == 1:
            self.reply_toast.show_reply(*replies[0])
        elif replies:
            lines = [f"• {title.removeprefix('💬 ')}" for _, title, _ in replies]
            if len(lines) > self.NOTICE_MAX_LINES:
                lines = lines[:self.NOTICE_MAX_LINES] + [f"… 외 {len(lines) - self.NOTICE_MAX_LINES}개"]
            hwnd = replies[-1][0]   # 누르면 가장 최근 답변 창으로
            self.reply_toast.show_reply(hwnd, f"💬 답변 {len(replies)}개", "\n".join(lines), seconds=12)

    def on_thumb_click(self, item):
        hwnd = item.data(ROLE)
        if hwnd not in self.windows:
            return
        item.setBackground(QBrush())
        modifiers = QApplication.keyboardModifiers()
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            return  # Shift+클릭은 고르기만
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            self.toggle_timer([hwnd])
        else:
            activate(hwnd)

    def selected_thumbs(self) -> list[int]:
        return [it.data(ROLE) for it in self.thumbs.selectedItems()
                if it.data(ROLE) in self.windows and not it.isHidden()]

    def on_thumb_selection(self):
        n = len(self.selected_thumbs())
        self.thumb_count.setText(f"고른 창 {n}개" if n else "미리보기를 드래그해 여러 개 고를 수 있습니다")
        self.close_thumbs_button.setEnabled(bool(n))

    def toggle_timer(self, hwnds: list[int], on: bool | None = None):
        for hwnd in hwnds:
            st = self.windows[hwnd]
            start = (not st["deadline"]) if on is None else on
            st["deadline"] = time.time() + self.timer_spin.value() * 60 if start else None
        self.monitor()

    def toggle_watch(self, hwnds: list[int], on: bool | None = None):
        for hwnd in hwnds:
            st = self.windows[hwnd]
            st["watch"] = (not st["watch"]) if on is None else on
            st["last_change"] = time.time()
            st["alerted"] = False
        self.monitor()

    def thumb_menu(self, pos):
        item = self.thumbs.itemAt(pos)
        if not item or item.data(ROLE) not in self.windows:
            return
        if not item.isSelected():  # 고른 묶음 밖을 누르면 그 창 하나만
            self.thumbs.clearSelection()
            item.setSelected(True)
        hwnds = self.selected_thumbs()
        idle, minutes = self.idle_spin.value(), self.timer_spin.value()
        menu = QMenu(self)
        if len(hwnds) == 1:
            hwnd = hwnds[0]
            st = self.windows[hwnd]
            menu.addAction("창 앞으로", lambda: activate(hwnd))
            if st.get("chat_url") and st.get("key"):
                menu.addAction("이 대화를 작업으로", lambda h=hwnd: self.set_work_chat(h))
            menu.addAction(f"변화 감시 {'끄기' if st['watch'] else '켜기'} ({idle}초)",
                           lambda: self.toggle_watch(hwnds))
            menu.addAction(f"타이머 {'취소' if st['deadline'] else '시작'} ({minutes}분)",
                           lambda: self.toggle_timer(hwnds))
            wkey = st["key"]
            if wkey in self.cfg["work"]:
                menu.addAction(f"작업 시간 멈춤 ({fmt_long(time.time() - self.cfg['work'][wkey]['start'])} 지남)",
                               lambda: self.stop_work(wkey))
            else:
                menu.addAction("이 프로필 작업 시간 재기 시작", lambda: self.start_work(wkey))
            if self.sid(wkey) in self.pauses:
                menu.addAction(f"다시 쓸 시각 지우기 ({self.pause_text(wkey, datetime.now())})",
                               lambda: self.clear_pause(wkey))
            else:
                menu.addAction("다시 쓸 시각 직접 적기…", lambda: self.set_pause_by_hand(wkey))
            menu.addAction("이 창에 입력", lambda: self.broadcast(targets=hwnds))
            menu.addAction("이 창 사이트 이동", lambda: self.go_to_site(targets=hwnds))
            menu.addAction("글자 감시…" + (" (켜짐)" if st["text_watch"] else ""), lambda: self.set_text_watch(hwnds))
            menu.addAction("문구 찾아 누르기…", lambda: self.click_phrase(hwnds))
            menu.addAction("프로젝트 지침 바꾸기(claude.ai)…", lambda: self.replace_instructions(targets=hwnds))
            menu.addAction("프로젝트 맨 아래 대화로 들어가기", lambda: self.enter_project_chat("bottom", targets=hwnds))
            menu.addAction("지금 대화 이름 바꾸기…", lambda: self.rename_current_chats(targets=hwnds))
            menu.addAction("창 최대화", lambda: [maximize(h) for h in hwnds])
            tab_sub = menu.addMenu("탭 정리")
            for mode, name in TAB_MODES.items():
                tab_sub.addAction(f"{name} 닫기", lambda m=mode: self.close_tabs_bulk(m, targets=hwnds))
        else:
            n = len(hwnds)
            menu.addAction(f"변화 감시 켜기 ({n}개, {idle}초)", lambda: self.toggle_watch(hwnds, True))
            menu.addAction(f"변화 감시 끄기 ({n}개)", lambda: self.toggle_watch(hwnds, False))
            menu.addAction(f"타이머 시작 ({n}개, {minutes}분)", lambda: self.toggle_timer(hwnds, True))
            menu.addAction(f"타이머 취소 ({n}개)", lambda: self.toggle_timer(hwnds, False))
            menu.addAction(f"고른 창 {n}개에 일괄 입력", lambda: self.broadcast(targets=hwnds))
            menu.addAction(f"고른 창 {n}개 사이트 이동", lambda: self.go_to_site(targets=hwnds))
            menu.addAction(f"고른 창 {n}개 글자 감시…", lambda: self.set_text_watch(hwnds))
            menu.addAction(f"고른 창 {n}개에서 문구 찾아 누르기…", lambda: self.click_phrase(hwnds))
            menu.addAction(f"고른 창 {n}개 프로젝트 지침 일괄 바꾸기(claude.ai)…",
                           lambda: self.replace_instructions(targets=hwnds))
            menu.addAction(f"고른 창 {n}개 프로젝트 맨 아래 대화로 들어가기",
                           lambda: self.enter_project_chat("bottom", targets=hwnds))
            menu.addAction(f"고른 창 {n}개 대화 이름 하나씩 바꾸기…", lambda: self.rename_current_chats(targets=hwnds))
            menu.addAction(f"고른 창 {n}개 최대화", lambda: [maximize(h) for h in hwnds])
            menu.addAction(f"고른 창 {n}개 바둑판 배열", lambda: self.arrange("tile", hwnds))
            tab_sub = menu.addMenu(f"고른 창 {n}개 탭 정리")
            for mode, name in TAB_MODES.items():
                tab_sub.addAction(f"{name} 닫기", lambda m=mode: self.close_tabs_bulk(m, targets=hwnds))
        menu.addAction("알림 표시 지우기",
                       lambda: [self.windows[h]["item"].setBackground(QBrush()) for h in hwnds if h in self.windows])
        menu.addSeparator()
        menu.addAction("이 창 닫기" if len(hwnds) == 1 else f"고른 창 {len(hwnds)}개 닫기",
                       lambda: self.close_selected_thumbs(ask=len(hwnds) > 1))
        menu.exec(self.thumbs.viewport().mapToGlobal(pos))

    # ───── 일괄 닫기 ─────
    def confirm_close(self, targets: list[int], scope: str, notes: dict[int, str] | None = None) -> bool:
        """확인 뒤 닫는다. 닫았으면 True. notes 가 있으면 창 이름 옆에 붙여 보여 준다."""
        if not targets:
            QMessageBox.information(self, "닫기", "닫을 창이 없습니다.")
            return False
        ordered = sorted(targets, key=self.sort_key)
        names = [self.label(h) + (f" — {notes[h]}" if notes and notes.get(h) else "") for h in ordered]
        counted = {n: names.count(n) for n in dict.fromkeys(names)}
        lines = [f"{n} ×{c}" if c > 1 else n for n, c in counted.items()]
        shown = "\n".join(lines[:12]) + (f"\n… 외 {len(lines) - 12}개" if len(lines) > 12 else "")
        answer = QMessageBox.question(
            self, "닫기", f"{scope} {len(targets)}개를 닫을까요?\n\n{shown}\n\n"
                          "(닫은 탭은 그 프로필 창에서 Ctrl+Shift+T 로 되살릴 수 있습니다)")
        if answer == QMessageBox.StandardButton.Yes:
            self.close_now(targets)
            return True
        return False

    def close_now(self, targets: list[int]) -> None:
        labels = {hwnd: self.label(hwnd) for hwnd in targets}
        mons = {hwnd: monitor_of(hwnd) for hwnd in targets}   # 닫히기 전에 어느 모니터였는지
        for hwnd in targets:
            close_window(hwnd)
        self.statusBar().showMessage(f"창 {len(targets)}개에 닫기를 보냈습니다.", 10000)
        QTimer.singleShot(CLOSE_CHECK_MS, lambda: self.report_unclosed(labels, mons))

    def report_unclosed(self, labels: dict[int, str], mons: dict[int, int | None]) -> None:
        """닫기를 보낸 뒤에도 남은 창을 알린다(어느 모니터인지·떠 있는 확인 창 제목 포함) — 원인 찾기용."""
        left = [h for h in labels if window_alive(h)]
        diag_log.record_event("bulk_close_check", component="manager", target_count=len(labels), left_count=len(left),
                              dialog_count=sum(len(owned_popup_titles(h)) for h in left))   # 글 없는 숫자만 남음(diagnostic_log)
        if not left:
            return
        lines = []
        for h in left:
            popups = owned_popup_titles(h)
            mon = mons.get(h)
            lines.append(labels[h] + (f" [모니터 {mon + 1}]" if mon is not None else "")
                         + (f" — '{popups[0]}' 창이 떠 있음" if popups else ""))
        self.statusBar().showMessage(f"창 {len(left)}개가 아직 안 닫혔습니다: " + "; ".join(lines[:4])
                                     + (f" 외 {len(lines) - 4}개" if len(lines) > 4 else ""), 30000)

    def close_menu(self, *_):
        """왼쪽 '일괄 닫기 ▾': 일반 일괄 닫기 / 일시 중지 창만 닫기 / 시간 다 된 창 닫기."""
        menu = QMenu(self)
        chosen = set(self.selected_profiles())
        if chosen:
            normal_count = sum(1 for st in self.windows.values() if st["key"] in chosen)
            normal_label = f"고른 프로필 창 닫기 ({normal_count}개)"
        else:
            normal_count = sum(1 for st in self.windows.values() if st["folder"])
            normal_label = f"모든 프로필 창 닫기 ({normal_count}개)"
        menu.addAction(normal_label, self.close_windows)
        paused = self.paused_windows()
        menu.addAction("🧹 다 쓴 창 한 번에 닫기 (일시 중지·끝남)…", self.close_spare_windows)
        pause_act = menu.addAction(f"⏸ 일시 중지된 창만 닫기 ({len(paused)}개)", self.close_paused_windows)
        pause_act.setEnabled(bool(paused))
        overdue = self.overdue_keys()
        if overdue:
            overdue_count = sum(len(self.work_windows(k)) for k in overdue)
            menu.addAction(f"⏱ 시간 다 된 창 닫기 ({overdue_count}개)", lambda: self.close_work_windows(overdue))
        button = self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if hasattr(button, "mapToGlobal") else self.cursor().pos())

    def close_windows(self, *_):
        """왼쪽 '일괄 닫기': 트리에서 고른 프로필·그룹 기준."""
        chosen = set(self.selected_profiles())
        if chosen:
            targets = [h for h, st in self.windows.items() if st["key"] in chosen]
        else:  # 아무것도 안 고르면 프로필 창 전체(기타 창 제외)
            targets = [h for h, st in self.windows.items() if st["folder"]]
        self.confirm_close(targets, "고른 프로필의 창" if chosen else "모든 프로필 창")

    def close_selected_thumbs(self, *_, ask: bool = True):
        """오른쪽 미리보기에서 고른 창 닫기(Del 키, 버튼, 오른쪽 클릭)."""
        targets = self.selected_thumbs()
        if ask or len(targets) > 1:
            self.confirm_close(targets, "고른 창")
        elif targets:
            self.close_now(targets)

    # ───── 일괄 입력 ─────
    def broadcast_menu(self, *_):
        menu = QMenu(self)
        menu.addAction("직접 입력·전송…", self.broadcast)
        menu.addSeparator()
        menu.addAction("① 새 채팅 — 그룹 프롬프트 (일시 중지 제외)", lambda: self.run_group_mode("new"))
        sub = menu.addMenu("① 새 채팅 프리셋 — 일시 중지 제외")
        for key, (label, _) in DEFAULT_NEW_PRESETS.items():
            sub.addAction(label, lambda m=key: self.run_group_mode(m))
        menu.addAction("② 계속 진행 — 최근 대화 (일시 중지 제외)", lambda: self.run_group_mode("continue"))
        menu.addAction("⚡ 이어서 할 창만 골라 계속 진행 (이어서 추천만)", lambda: self.run_recommended(only_actions=("continue",)))
        menu.addAction("③ 추천대로 진행 — 선택지 맡긴 창 (일시 중지 제외)", lambda: self.run_group_mode("recommend"))
        menu.addSeparator()
        menu.addAction("✨ 추천 행동 실행 (이어서·새로만)", self.run_recommended)
        button = self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if isinstance(button, QPushButton) else QCursor.pos())

    def broadcast(self, *_, targets: list[int] | None = None):
        if targets is None:
            chosen = set(self.selected_profiles())
            targets = [h for h in sorted(self.windows, key=self.sort_key)
                       if (not chosen or self.windows[h]["key"] in chosen)]
        targets = [h for h in targets if h in self.windows]
        if not targets:
            QMessageBox.information(self, "일괄 입력", "열려 있는 대상 창이 없습니다.")
            return
        dialog = BroadcastDialog(self, len(targets), self.last_broadcast,
                                 self.cfg.get("input_mode", "find"), self.cfg.get("input_hint", ""))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        text = dialog.edit.toPlainText()
        steps = parse_macro(text)
        if not steps:
            return
        self.last_broadcast = text   # 이 창이 켜져 있는 동안만 기억(파일에 남기지 않음)
        self.cfg["input_mode"] = "find" if dialog.find_box.isChecked() else "cursor"
        self.cfg["input_hint"] = dialog.hint.text().strip()
        self.save()
        if dialog.find_box.isChecked():  # 창마다 먼저 입력칸을 찾아 초점을 준다
            steps = [("focus_input", self.cfg["input_hint"])] + steps
        if any(s[0] == "keys" and s[2] == win32con.VK_RETURN for s in steps):
            answer = QMessageBox.question(
                self, "일괄 입력",
                f"Enter 가 들어 있어 창 {len(targets)}개에서 보내기·제출이 될 수 있습니다.\n\n"
                f"순서: {describe_macro(steps)}\n\n진행할까요?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.run_steps(targets, steps, "넣었습니다")

    def progress(self, title: str, total: int) -> QProgressDialog:
        dialog = QProgressDialog(title, "멈추기", 0, max(total, 1), self)
        dialog.setWindowTitle("진행 중")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setValue(0)
        QApplication.processEvents()
        return dialog

    @staticmethod
    def pump(dialog: QProgressDialog, value: int | None = None) -> bool:
        """화면을 살려 두고(응답 없음 방지) '멈추기'를 눌렀는지 본다. 계속해도 되면 True.
        value 가 있으면(다음 창으로 넘어가기 전) 사람이 키보드·마우스를 쓰는 중이면 손 뗄 때까지(TYPING_IDLE 초) 기다린다 —
        치는 중에 창을 넘기지 않게(교사 요청 2026-12-04, ISSUE-063). 기다리는 동안에도 '멈추기'로 그만둘 수 있다."""
        if value is not None:
            dialog.setValue(value)
            label = dialog.labelText()
            while user_idle_seconds() < TYPING_IDLE and not dialog.wasCanceled():
                dialog.setLabelText("키보드·마우스를 쓰는 중이라 기다립니다 — 손을 떼면 이어서 합니다 (그만두려면 '멈추기')")
                QApplication.processEvents()
                time.sleep(0.2)
            dialog.setLabelText(label)
        QApplication.processEvents()
        return not dialog.wasCanceled()

    def run_steps(self, targets: list[int], steps: list[tuple], verb: str) -> None:
        """창을 하나씩 앞으로 가져와 steps(글·특수 키·대기·주소창 확인)를 차례로 보낸다.
        키를 누르기 바로 전마다 맨 앞 창을 확인하고, 아니면 그 창은 거기서 멈춘다."""
        targets = [h for h in targets if h in self.windows and win32gui.IsWindow(h)]  # 그새 닫힌 창 빼기
        old_clip = get_clipboard()
        failed, stopped, no_address, no_input = [], [], [], []
        done, cancelled = 0, False
        progress = self.progress(f"창 {len(targets)}개에 차례로 넣는 중… (멈추려면 '멈추기')", len(targets))
        try:
            for index, hwnd in enumerate(targets):
                if not self.pump(progress, index):
                    cancelled = True
                    break
                label = self.label(hwnd)
                if not win32gui.IsWindow(hwnd) or not activate(hwnd):  # 엉뚱한 창에 넣지 않게 건너뛴다
                    failed.append(label)
                    continue
                if self.max_box.isChecked():
                    maximize(hwnd, only_small=True)
                time.sleep(0.25)
                ok = True
                for step in steps:
                    if win32gui.GetForegroundWindow() != hwnd:  # 중간에 다른 창이 앞으로 오면 그 창은 멈춤
                        stopped.append(label)
                        ok = False
                        break
                    if step[0] == "text":
                        set_clipboard(step[1])
                        if win32gui.GetForegroundWindow() != hwnd:
                            stopped.append(label)
                            ok = False
                            break
                        press_ctrl_v()
                        time.sleep(0.2)
                    elif step[0] == "keys":
                        press_keys(step[1], step[2])
                        time.sleep(0.1)
                    elif step[0] == "focus_input":
                        hit = None
                        for _ in range(3):   # 막 앞으로 온 창은 페이지 정보가 늦게 잡힐 때가 있어 몇 번 찾아본다
                            try:
                                hit = find_input(hwnd, step[1])
                            except Exception:
                                hit = None
                            if hit:
                                break
                            time.sleep(0.4)
                        if not hit or not focus_input(hwnd, hit[0]):  # 칸을 못 찾으면 그 창은 아무것도 안 넣음
                            no_input.append(label)
                            ok = False
                            break
                    elif step[0] == "check_address":
                        time.sleep(0.15)
                        if not focus_in_browser_ui(hwnd):  # 주소창이 없는 창(앱 창 등): 페이지 칸에 주소가 들어가지 않게
                            no_address.append(label)
                            ok = False
                            break
                    elif step[0] == "wait":
                        end = time.time() + step[1]
                        while time.time() < end and not cancelled:
                            time.sleep(0.1)
                            cancelled = not self.pump(progress)
                        if cancelled:
                            ok = False
                            break
                if ok:
                    done += 1
                time.sleep(0.15)
                if cancelled:
                    break
        finally:
            if progress is not None:
                progress.close()
                time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            if progress is not None:
                activate(int(self.winId()))
        note = ""
        if failed:
            note += f" / 앞으로 못 가져와 건너뜀: {', '.join(failed)}"
        if stopped:
            note += f" / 도중에 다른 창이 앞에 와서 멈춤: {', '.join(stopped)}"
        if no_address:
            note += f" / 주소창이 없어 건너뜀: {', '.join(no_address)}"
        if no_input:
            note += f" / 입력칸을 못 찾아 건너뜀: {', '.join(no_input)}"
        if cancelled:
            note += " / 멈추기로 중단"
        self.statusBar().showMessage(f"{done}개 창에 {verb}.{note}", 20000)

    # ───── 페이지 글: 사용량 일시 중지 시각 · 글자 감시 · 문구 찾아 누르기 ─────
    def set_profile_tags(self, keys: list[str]):
        if not keys:
            return
        cur = ", ".join(self.profile_tags(keys[0]))
        text, ok = QInputDialog.getText(
            self, "프로필 태그 설정",
            f"프로필 {len(keys)}개 이름 왼쪽에 붙일 태그(여러 개면 쉼표로, 비우면 해제)\n예: 투자, 수업",
            text=cur,
        )
        if not ok:
            return
        tags = [t.strip() for t in text.split(",") if t.strip()]
        store = self.cfg.setdefault("tags", {})
        for key in keys:
            sid = self.sid(key)
            if tags:
                store[sid] = list(tags)
            else:
                store.pop(sid, None)
        self.save()
        self.refresh_work(time.time())

    def select_by_tag(self, tag: str):
        self.tree.clearSelection()
        for item in self.profile_items():
            key = item.data(0, ROLE)
            if key and tag in self.profile_tags(key):
                item.setSelected(True)

    def front_target(self, key: str | None) -> bool:
        """Claude 탭을 앞에 둘 프로필: 일 그룹(미분류·기타 아님)에 있고 메모·Claude 제외가 아닌 것(ISSUE-051)."""
        if not key or self.is_memo(key) or self.is_claude_excluded(key):
            return False
        return self.group_of(key) not in (None, UNGROUPED)

    def is_claude_excluded(self, key: str | None) -> bool:
        if not key:
            return False
        return self.sid(key) in self.cfg.get("claude_excluded", [])

    def set_claude_excluded(self, keys: list[str], excluded: bool):
        lst = self.cfg.setdefault("claude_excluded", [])
        changed = []
        for key in keys:
            sid = self.sid(key)
            if excluded and sid not in lst:
                lst.append(sid)
                changed.append(f"+{sid[:12]}")
            elif not excluded and sid in lst:
                lst.remove(sid)
                changed.append(f"−{sid[:12]}")
        if changed:
            automation_log("스캔 제외 바뀜 — 이 PC 화면에서", changed)
        self.save()
        self.refresh_work(time.time())

    def allow_level(self) -> str:
        """권한 요청 단계 칸의 값: all·scope·notify(ISSUE-093)."""
        return self.allow_combo.currentData() or "notify"

    def start_scan(self):
        self.scanner.read_replies = self.reply_box.isChecked()
        self.scanner.peek_bg_claude = self.peek_bg_box.isChecked()
        self.scanner.auto_click = list(self.cfg["auto_click_names"]) if self.click_box.isChecked() else []
        self.scanner.allow_level = self.allow_level()
        if (self.pause_box.isChecked() or self.reply_box.isChecked() or self.click_box.isChecked()
                or self.allow_level() != "notify" or self.peek_bg_box.isChecked()):
            hwnds = [h for h, st in self.windows.items() if not self.is_claude_excluded(st["key"])]
        else:
            hwnds = [h for h, st in self.windows.items() if st["text_watch"] and not self.is_claude_excluded(st["key"])]
        now_dt = datetime.now()
        self.scanner.skip_peek = {
            h for h in hwnds
            if (p := self.pause_of(self.windows[h]["key"])) and p > now_dt
        }
        # Claude 탭 앞에 두기: 일 그룹 창 + 뒤 탭 읽기를 켰으면 그 대상 창 모두(교사 요청 2026-12-16 — 손 뗀 뒤 한 번 바꿔 두면
        # 20초마다 뒤 탭을 고르며 창이 왔다갔다하지 않음, ISSUE-113). 메모 계정은 빼고, Claude 제외는 hwnds 에서 이미 빠짐.
        self.scanner.front_hwnds = {
            h for h in hwnds if self.front_box.isChecked() and (
                self.front_target(self.windows[h]["key"])
                or (self.peek_bg_box.isChecked() and not self.is_memo(self.windows[h]["key"])))}
        hwnds = prioritize_claude_hwnds(hwnds)
        diag_log.record_event("scan_requested", component="manager", target_count=len(hwnds),
                              reply_enabled=self.reply_box.isChecked(), pause_enabled=self.pause_box.isChecked(),
                              peek_enabled=self.peek_bg_box.isChecked(), auto_click=bool(self.scanner.auto_click))
        self.scanner.window_names = {h: self.label(h) for h in hwnds if h in self.windows}
        self.scanner.start(hwnds)

    def save_pauses(self):
        write_json_atomic(self.pause_path, self.pauses)
        self.pause_mtime = self.pause_path.stat().st_mtime

    def reload_pauses(self, force: bool = False):
        """다른 곳(usage_pause.py --text 등)에서 고친 것을 놓치지 않게 파일이 바뀌었으면 다시 읽는다."""
        try:
            mtime = self.pause_path.stat().st_mtime
        except OSError:
            mtime = None
        if force or mtime != getattr(self, "pause_mtime", None):
            if mtime is None:
                self.pauses = {}
                self.pause_mtime = None
                return
            try:
                loaded = json.loads(self.pause_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return   # 쓰기 중 충돌 등으로 일시 읽기 실패 시 기존 pauses 유지
            if isinstance(loaded, dict):
                self.pauses = {k: v for k, v in loaded.items() if isinstance(v, dict)}
                self.pause_mtime = mtime

    def pause_entry(self, key: str) -> dict | None:
        entry = self.pauses.get(self.sid(key))
        return entry if isinstance(entry, dict) else None

    def is_hard_pause(self, key: str) -> bool:
        entry = self.pause_entry(key)
        return bool(entry) and not usage_pause.is_warn_entry(entry)

    def pause_of(self, key: str) -> datetime | None:
        try:
            return datetime.fromisoformat(self.pauses[self.sid(key)]["resume"])
        except (KeyError, ValueError):
            return None

    def record_pause(self, key: str, line: str, announce: bool = True) -> datetime | None:
        sid = self.sid(key)
        resume = usage_pause.record(self.pause_path, sid, line)
        self.reload_pauses(force=True)
        handled = self.cfg.setdefault("returned_handled", [])
        if resume and sid in handled:
            handled.remove(sid)
            self.save()
        if resume and announce:
            label = self.work_label(key)
            entry = self.pause_entry(key)
            if usage_pause.is_warn_entry(entry):
                pct = entry.get("pct") if entry else None
                pct_txt = f"{pct}% " if pct else ""
                message = f"사용량 {pct_txt}도달 — {resume:%H:%M} 초기화 예정입니다."
                self.notify(f"⚠ {label}", message, 8)
            elif entry and entry.get("no_time"):
                message = "사용량 소진(풀림 시각 안 나옴) — '소진된 것 모두 이어서' 목록에 넣었습니다."
            else:
                message = f"{resume:%H:%M} 부터 다시 쓸 수 있습니다 — 그때 알려 드릴게요."
                self.notify(f"⏸ {label}", message, 8)
        return resume

    def on_texts(self, results: dict):
        """다른 스레드가 읽어 온 페이지 글 처리(이 함수는 화면 스레드에서 돈다).
        처리 중 생기는 설정 저장(창마다 대화 목록·작업 상태·프로젝트 ID…)은 모아 끝에서 한 번만 한다 — 174KB 설정을
        OneDrive 에 창마다 여러 번 쓰면 '이력' 단계가 0.1~1초 굳었음(ISSUE-181)."""
        self._defer_save, self._save_pending = True, False
        try:
            self._on_texts(results)
        finally:
            self._defer_save = False
            if self._save_pending:
                self._save_pending = False
                save_started = time.perf_counter()
                self.save()
                save_ms = (time.perf_counter() - save_started) * 1000.0
                if save_ms > UI_SLOW_MS:
                    automation_log("scan_done 단계", [f"모아 저장 {save_ms:.1f}ms (ISSUE-181)"])

    def _on_texts(self, results: dict):
        started = time.perf_counter()
        parts: dict[str, float] = {}   # 단계별 ms(창 모두 합) — 어디서 느린지(ISSUE-181)
        self._scan_urls_now: dict[int, str | None] = {}   # 이 처리 동안만 remember_claude 가 씀
        save_last_chat_urls = False
        for hwnd, result in results.items():
            st = self.windows.get(hwnd)
            if not st or not result:
                continue
            lap = time.perf_counter()
            if result.get("clicked"):
                message = f"'{result['clicked']}' 단추를 자동으로 눌렀습니다."
                self.notify(f"🖱 {self.label(hwnd)}", message)
                self.statusBar().showMessage(f"{self.label(hwnd)}: {message}", 15000)
            if result.get("allowed"):   # 커넥터 권한 요청(ISSUE-092)
                choice, connector, tool = result["allowed"]
                line = f"{self.label(hwnd)} — {connector} · {tool} → {ALLOW_LABEL[choice]}"
                if choice == "ask":
                    only_notify = self.allow_level() == "notify"
                    automation_log("권한 요청 — 직접 확인", [line + (" ('알림만'으로 둠)" if only_notify
                                                                  else " (지우기·보내기·다른 서비스 쓰기·모르는 도구)")])
                    self.notify(f"🔐 {self.label(hwnd)}", f"{connector} · {tool} 권한 요청 — "
                                + ("'알림만'으로 두셔서 직접 눌러 주세요." if only_notify
                                   else "자동 허용 범위 밖이라 직접 눌러 주세요."), 15)
                else:
                    automation_log("권한 요청 자동 허용", [line])
                    self.statusBar().showMessage(f"🔐 {line}", 15000)
                self.dashboard_note(hwnd, f"🔐 {line}")
            if result.get("reloaded"):
                automation_log("최신 버전 아님 → 새로고침", [self.label(hwnd)])
                self.dashboard_note(hwnd, f"🔄 {self.label(hwnd)}: '최신 버전이 아닙니다' 안내 → 새로고침 눌렀습니다")
            lap = _lap(parts, '알림·허용', lap)
            st["claude_tab"] = result.get("claude_tab")
            self._scan_urls_now[hwnd] = result.get("url")   # 뒤 스레드가 읽은 주소 — 화면 스레드에서 주소창 UIA 를 다시 읽지 않게(ISSUE-181)
            if result.get("fronted"):
                self.dashboard_note(hwnd, f"⇥ {self.label(hwnd)}: Claude 탭을 앞으로 — '{result['fronted'][:40]}'")
            text = result.get("text")
            found_name = worker_name_from_page(text or "")
            if found_name and st["folder"]:
                self.set_worker_name(st["key"], found_name)
            lap = _lap(parts, '작업자 이름', lap)
            if self.reply_box.isChecked():
                self.update_reply(hwnd, result.get("chat"), has_text=bool((text or "").strip()))
                self.check_stalled_wake(hwnd)
            lap = _lap(parts, '답 갱신', lap)
            key = st["key"]
            if st["folder"] and ((result.get("chat") or {}).get("messages")):
                self.drop_stale_close_record(key, result.get("chat"), st.get("chat_url") or "")
            if key and (result.get("chat") or {}).get("streaming"):
                self.note_returned_worked(key)
            lap = _lap(parts, '닫힘 기록', lap)
            chat_url = extract_chat_url(result.get("url"))
            st["chat_url"] = chat_url   # 현황판에서 이 창이 대화 창인지 보려고(주소창을 다시 읽지 않게)
            if self.pending_continue:
                self.check_pending_continue(hwnd)
            if self.one_by_one:
                self.step_one_by_one()
            lap = _lap(parts, '이어서·하나씩', lap)
            self.note_chat_items(hwnd, chat_url)
            lap = _lap(parts, '대화 항목', lap)
            if result.get("recents") and key:
                self.note_recent_chats(key, result["recents"])
            lap = _lap(parts, '최근 대화', lap)
            if key and st["folder"]:
                self.note_history(hwnd, key, result.get("url"), chat_url, result.get("recents") or [],
                                  result.get("project"), result.get("chat"))
            lap = _lap(parts, '이력', lap)
            if self.pending_assign:
                self.check_pending_assign(hwnd)
            if chat_url and key:
                sid = self.sid(key)
                if self.cfg["last_chat_urls"].get(sid) != chat_url:
                    self.cfg["last_chat_urls"][sid] = chat_url
                    save_last_chat_urls = True
            lap = _lap(parts, '맡기기·주소', lap)
            if (is_antigravity_auth_url(result.get("url")) and key
                    and self.sid(key).removeprefix("acct:").lower() not in delegate_tracked_agy_emails()):
                now_dt = datetime.now()
                cur_ag = self.cfg["quota_pauses"]["antigravity"].get(key)
                left = ((self.cfg.get("quota_left") or {}).get("antigravity") or {}).get(self.sid(key))
                resume_dt = agy_login_pause_target(cur_ag, left, now_dt)
                if resume_dt:
                    self.set_quota_pause([key], "antigravity", True, resume_dt)
                    self.notify(f"🔐 {self.work_label(key)}",
                                f"안티그래비티 로그인 감지 — {resume_dt:%m/%d %H시} 갱신으로 기록했습니다.")
                    self.statusBar().showMessage(
                        f"{self.work_label(key)}: 안티그래비티 로그인 감지 → {resume_dt:%m/%d %H시} 갱신 기록", 10000)
                    automation_log("안티그래비티 로그인 감지 (ISSUE-181)",
                                   [f"{self.work_label(key)} — 다 씀 · {resume_dt:%m/%d %H:%M} 갱신으로 적음"])
                elif (not quota_pause_text(cur_ag, now_dt) and isinstance(left, dict)
                      and key not in self.__dict__.setdefault("_agy_login_noted", set())):
                    self._agy_login_noted.add(key)
                    automation_log("안티그래비티 로그인 감지 (ISSUE-181)",
                                   [f"{self.work_label(key)} — 남은 {left.get('left')}% 기록이 있어 날짜 안 바꿈"])
                    confirm_signal(181, f"안티그래비티 로그인 — 남은 양 기록 있어 날짜 그대로: {self.work_label(key)}")
            lap = _lap(parts, '안티그래비티', lap)
            if text is None:
                continue
            if self.pause_box.isChecked():
                # 20초 읽기는 뒤 스레드가 찾아 둔 값(pause_line)을 씀 — 여기서 찾으면 팝업 UIA 탐색에 화면이 굳음(ISSUE-181)
                line = result["pause_line"] if "pause_line" in result else find_pause_line(text, hwnd)
                norm = " ".join(line.split())[:120] if line else None
                sid = self.sid(key)
                cur_entry = self.pauses.get(sid) or {}
                already = cur_entry.get("text")
                if line and norm != already and not is_pause_done_recent(self.cfg["pause_done"].get(sid), norm):
                    new_kind, _ = usage_pause.classify_usage(line)
                    # 이미 완전 일시 중지가 기록되어 있으면 90% 경고 문구로 덮어쓰지 않음
                    if not (cur_entry and not usage_pause.is_warn_entry(cur_entry) and new_kind == "warn"):
                        now_dt = datetime.now()
                        cand = usage_pause.find_resume(line, now_dt)
                        if cand is None and usage_pause.is_no_time_spent(line):   # 시각 없는 소진 안내 — 지금 풀림으로(ISSUE-180)
                            cand = now_dt
                        # 5시간 한도 등 이미 지난 시각("오후 5:50까지"를 18:52에 읽음)이 내일로 넘어가 12시간 초과로 잡히면 지난 배너로 무시
                        if cand and cand - now_dt <= timedelta(hours=12):
                            if self.record_pause(key, line) and self.is_hard_pause(key):
                                self.note_spent(hwnd)
            lap = _lap(parts, '소진 문구', lap)
            if st["text_watch"]:
                lowered = text.lower()
                now_seen = {p for p in st["text_watch"] if p.lower() in lowered}
                for phrase in now_seen - st["text_seen"]:  # 새로 나타난 것만 알림
                    self.alert(hwnd, f"'{phrase}' 글자가 보입니다.")
                st["text_seen"] = now_seen
            _lap(parts, "글자 감시", lap)
        self._scan_urls_now = {}
        save_ms = 0.0
        if save_last_chat_urls:
            save_started = time.perf_counter()
            self.save()
            save_ms = (time.perf_counter() - save_started) * 1000.0
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        if elapsed_ms > UI_SLOW_MS:
            top = " · ".join(f"{k} {v:.0f}" for k, v in sorted(parts.items(), key=lambda kv: -kv[1])[:5])
            automation_log("scan_done 단계", [f"{elapsed_ms:.1f}ms (창 {len(results)}개, save {save_ms:.1f}ms, 처리 {elapsed_ms - save_ms:.1f}ms)"
                                              + (f" | {top}" if top else "")])

    # ───── 답글 모으기 ─────
    def check_stalled_wake(self, hwnd: int) -> None:
        """'답하는 중'인데 화면이 STALL_MIN 분 넘게 그대로면 손 안 쓸 때 그 창을 잠깐 앞으로 가져와 다시 읽는다 — 가려진
        창은 답이 끝나도 화면이 안 바뀌다가 보이면 그려짐(교사 보고 2026-12-04, ISSUE-061). 창마다 15분에 한 번.
        보여도 그대로면 ⏸ 칸 '먹통'으로 남는다(ISSUE-055)."""
        st = self.windows.get(hwnd) or {}
        reply = self.replies.get(hwnd) or {}
        if (reply.get("status") != "답하는 중" or not st.get("chat_url")
                or time.time() - st.get("stall_wake_at", 0) < 15 * 60):
            return
        still = chat_still_minutes(reply.get("chat"), int((time.time() - reply.get("still_since", time.time())) // 60))
        if still < STALL_MIN:
            return
        st["stall_wake_at"] = time.time()
        self.when_idle(hwnd, lambda h=hwnd, m=still: self.wake_stalled(h, m))

    def wake_stalled(self, hwnd: int, still_min: int) -> None:
        """잠깐 앞으로 가져와 보이게 해서 다시 읽는다 — 가려진 창은 Chrome 이 화면을 안 고쳐 끝난 답도 '응답 중'으로
        남아 있다가 보이면 그려짐(교사 확인 2026-12-04: "새로고침이 아니라 내가 화면을 보면 나온다"). 새로고침은 안 함 —
        보여도 '답하는 중'이면 정말 도는 중이므로 그대로(오래되면 ⏸ '먹통', ISSUE-055)."""
        label = self.label(hwnd)
        if "claude.ai/chat/" not in (page_url(hwnd) or ""):   # 그사이 다른 탭·페이지로 바뀜
            return
        previous = win32gui.GetForegroundWindow()
        how = ""
        try:
            before = (self.replies.get(hwnd) or {}).get("sig")
            if activate(hwnd):
                for _ in range(8):   # 보이고 나서 그려지기까지 최대 4초
                    time.sleep(0.5)
                    QApplication.processEvents()
                    chat = read_messages(hwnd)
                    if chat is not None and not chat["streaming"]:
                        break
                if chat is not None:
                    self.update_reply(hwnd, chat)
                    if not chat["streaming"] or (self.replies.get(hwnd) or {}).get("sig") != before:
                        how = "앞으로 가져와 다시 읽음"
            if not how:
                how = "보여도 그대로 — 정말 도는 중"
        except Exception as exc:
            how = f"오류 {type(exc).__name__}"
        finally:
            keep_foreground(previous)
        automation_log("오래 '답하는 중' → 앞으로 가져와 다시 읽기", [f"{label} — {still_min}분째 그대로 · {how}"])
        self.dashboard_note(hwnd, f"👁 {label}: {still_min}분째 '답하는 중' 그대로 → {how}")

    def update_reply(self, hwnd: int, chat: dict | None, has_text: bool = True):
        prev = self.replies.get(hwnd)
        if chat is None:
            if prev and is_claude_title(win_title(hwnd)):
                prev["sleeping"] = True
                if self.reply_window and self.reply_window.isVisible():
                    self.reply_window.refresh()
                return
            self.replies.pop(hwnd, None)
            return
        if prev and ((not chat["messages"] and not chat["streaming"] and not has_text and prev.get("status") in STATE_ORDER[:4])
                     or (unpainted_chat(chat) and (prev.get("chat") or {}).get("messages"))):
            prev["sleeping"] = True   # 안 그려진 창의 빈 읽기로 앞서 읽은 대화를 덮지 않음(ISSUE-082)
            if self.reply_window and self.reply_window.isVisible():
                self.reply_window.refresh()
            return
        st = self.windows[hwnd]
        status = reply_status(chat, paused=self.is_hard_pause(st["key"]))
        prev_dict = prev or {}
        before = prev_dict.get("status")
        before_text = prev_dict.get("last_text", "")
        last = chat["messages"][-1]["text"] if chat["messages"] else ""
        if before != status:
            diag_log.record_event("reply_status_change", component="reply_monitor",
                                  previous_state=reply_state_code(before), reply_state=reply_state_code(status),
                                  message_count=len(chat["messages"]), streaming=bool(chat["streaming"]))
        now = time.time()
        sig = (len(chat["messages"]), last, chat.get("stream_sig", ""), status)
        still_since = prev_dict.get("still_since", now) if prev_dict.get("sig") == sig else now   # 화면이 그대로인 때부터
        self.replies[hwnd] = {"chat": chat, "status": status, "last_text": last, "seen": now, "sleeping": False,
                              "sig": sig, "still_since": still_since}
        if not chat.get("streaming"):
            self.note_work_status(st["key"], chat, st.get("chat_url") or "")
        self.remember_claude(hwnd)
        if not chat.get("streaming"):
            self.maybe_auto_task_title(hwnd, chat)
        finished_now = before == "답하는 중" and status in ("끝남", "내 답 필요")
        new_answer = (before is not None and last and last != before_text
                      and status in ("끝남", "내 답 필요")
                      and chat["messages"][-1].get("who") == "Claude")
        if finished_now or new_answer:   # 답이 막 끝나거나 새 답글이 올라옴
            label = self.label(hwnd)
            message = ("질문으로 끝났어요 — 답이 필요해요." if status == "내 답 필요" else "답이 끝났어요.") + \
                      (f"\n{last[-80:]}" if last else "")
            self.notify(f"💬 {label}", message)
            if self.reply_toast_box.isChecked():
                snippet = last[-180:] if len(last) > 180 else last
                self.notify_reply(hwnd, f"💬 {label} · {status}", snippet)
        if self.reply_window and self.reply_window.isVisible():
            self.reply_window.refresh()

    def note_work_status(self, key: str, chat: dict, url: str = "") -> None:
        """마지막 Claude 답의 [상태] 줄을 작업판 기록에(바뀐 것만). 맡긴 일이 '끝낸 것'에 보이면 할 일을 끝으로(ISSUE-069)."""
        says = [m for m in chat.get("messages", []) if m.get("who") == "Claude"]
        status = work_board.parse_status(str(says[-1].get("text", ""))) if says else None
        if not status:
            return
        sid = self.sid(key)
        store = self.cfg.setdefault("work_status", {})
        old = store.get(sid) if isinstance(store.get(sid), dict) else {}
        if all(old.get(f, "") == status[f] for f in work_board.FIELDS) and old.get("url", "") == url:
            return
        store[sid] = {**status, "url": url, "at": datetime.now().isoformat(timespec="minutes")}
        done = work_board.auto_done(self.cfg.setdefault("todo_items", {}), sid, status)
        if done:
            automation_log("할 일 끝(상태 줄)", [f"{self.short_name(sid)} — {self.cfg['todo_items'][t]['text'][:60]}" for t in done])
        self.save()
        self._dashboard_at = 0.0
        self._state_cache = None

    def pending_body_windows(self) -> list[int]:
        """본문 읽기 대기중이거나 절전 탭이라 새 상태 확인이 필요한 열린 Claude 관련 창 목록."""
        claude_sids = set(self.cfg.get("claude_sids", []))
        out = []
        for hwnd, st in self.windows.items():
            if not st.get("folder") or self.is_claude_excluded(st["key"]):
                continue
            r = self.replies.get(hwnd)
            if r and not r.get("sleeping"):
                continue
            if r and r.get("sleeping"):
                out.append(hwnd)
                continue
            if is_claude_title(win_title(hwnd)) or st.get("claude_tab") or self.sid(st["key"]) in claude_sids:
                out.append(hwnd)
        return sorted(out, key=self.sort_key)

    def check_pending_windows(self, *_):
        """본문 읽기 대기중인 창들의 Claude 탭을 확인해 본문·답글·일시 중지 상태를 한 번에 읽어온다."""
        pending = self.pending_body_windows()
        if not pending:
            QMessageBox.information(self, "대기 창 상태 확인", "본문 읽기 대기중인 창이 없습니다.")
            return
        names = [f"• {self.label(h)}" + (f" (탭: {self.windows[h]['claude_tab']})" if self.windows[h].get("claude_tab") else "")
                 for h in pending[:15]]
        if len(pending) > 15:
            names.append(f"… 외 {len(pending) - 15}개")
        if QMessageBox.question(
                self, "대기 창 상태 확인",
                f"본문 읽기 대기중인 창 {len(pending)}개의 Claude 탭 상태를 지금 확인할까요?\n\n" +
                "\n".join(names) +
                "\n\n백그라운드 Claude 탭이 있는 창은 잠깐 탭을 읽어 상태를 갱신합니다.") != QMessageBox.StandardButton.Yes:
            return
        if not self.reply_box.isChecked():
            self.reply_box.setChecked(True)
        out = {}
        progress = self.progress(f"대기 창 {len(pending)}개 상태 확인 중…", len(pending))
        try:
            for idx, hwnd in enumerate(pending):
                if not self.pump(progress, idx):
                    break
                if not win32gui.IsWindow(hwnd):
                    continue
                url = page_url(hwnd) or ""
                text = page_text(hwnd)
                chat = read_messages(hwnd)
                claude_tab = find_claude_tab(hwnd)
                if chat is None and not is_foreground_window(hwnd):
                    bg_text, bg_chat, bg_name, _ = _read_bg_claude_tab(hwnd, read_replies=True, auto_click_names=[])
                    if bg_name:
                        claude_tab = bg_name
                    if bg_text is not None:
                        text = bg_text
                    if bg_chat is not None:
                        chat = bg_chat
                out[hwnd] = {"text": text, "chat": chat, "clicked": None, "claude_tab": claude_tab, "url": url}
        finally:
            progress.close()
        if out:
            self.on_texts(out)
        read_ok = sum(1 for v in out.values() if v.get("chat") is not None)
        still_pending = len(out) - read_ok
        if self.reply_window and self.reply_window.isVisible():
            self.reply_window.refresh()
        QMessageBox.information(
            self, "대기 창 상태 확인",
            f"확인 완료: {read_ok}개 읽음" + (f", {still_pending}개는 아직 본문 없음/대기" if still_pending else "") + ".")

    def show_replies(self, *_):
        if not self.reply_box.isChecked():
            self.reply_box.setChecked(True)
        if self.reply_window is None:
            self.reply_window = ReplyWindow(self)
        self.reply_window.refresh()
        self.reply_window.show()
        self.reply_window.raise_()
        self.reply_window.activateWindow()
        self.start_scan()

    def save_replies(self) -> Path | None:
        """모아 둔 최근 메시지를 data_dir/replies/날짜.md 에 덧붙인다(단추를 눌렀을 때만)."""
        rows = [(h, r) for h, r in self.replies.items() if h in self.windows and r["chat"]["messages"]]
        if not rows:
            return None
        folder = data_dir(SKILL, "replies")
        path = folder / f"{time.strftime('%Y-%m-%d')}.md"
        lines = [f"\n# {time.strftime('%H:%M')} 모아 둔 답글\n"]
        for hwnd, r in sorted(rows, key=lambda x: self.sort_key(x[0])):
            lines.append(f"## {self.label(hwnd)} — {r['status']}\n")
            for msg in r["chat"]["messages"]:
                lines.append(f"**{msg['who']}** {msg['when']}\n\n{msg['text']}\n")
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path

    def check_pauses(self, now_dt: datetime):
        self.reload_pauses()
        for name, resume, ok in usage_pause.due(self.pauses, now_dt):
            if not ok:
                continue
            label = self.work_label(self.local_key(name) or name)
            message = f"{resume:%H:%M} 이 됐습니다. 이제 다시 쓸 수 있어요."
            closed = self.cfg.get("closed_states", {}).get(name)
            if live_close_record(closed):   # 소진으로 닫아 둔 계정(ISSUE-052)
                message += (f" 닫아 둔 대화{' ' + repr(closed['title']) if closed.get('title') else ''} — "
                            "현황판 맨 위나 '열기 ▾ → 소진된 것 모두 이어서'로 한꺼번에.")
            self.notify(f"▶ {label}", message, 15, beep=True)
            for st in self.windows.values():
                if self.sid(st["key"]) == name:
                    st["item"].setBackground(ALERT_BG)
            entry = self.pauses[name]
            if not usage_pause.is_warn_entry(entry):
                self.cfg["returned_pauses"][name] = {
                    "url": self.cfg["last_chat_urls"].get(name, ""),
                    "at": now_dt.isoformat(timespec="minutes"),
                }
            self.cfg["pause_done"][name] = {
                "text": entry.get("text", ""),
                "until": (now_dt + timedelta(hours=2)).isoformat(timespec="minutes"),
            }
            # 다시 돌아온 계정은 returned_handled 에서 제거해 다음 일괄 열기에 포함되게 함
            handled = self.cfg.setdefault("returned_handled", [])
            if name in handled:
                handled.remove(name)
            del self.pauses[name]
            self.save_pauses()
            self.save()

    def returned_targets(self, now_dt: datetime | None = None) -> list[tuple[str, str, str]]:
        """일시 중지 대기가 끝났거나 없는 로컬 프로필 중 지금 창이 닫혀 있는 목록 [(sid, key, target_url)].

        단순 기준: 로컬 프로필 전체를 보고,
          - pauses 에 없거나
          - pauses 에 있더라도 resume 이 이미 지났으면
        열기 대상으로 잡는다.
        """
        now_dt = now_dt or datetime.now()
        open_keys = {st["key"] for st in self.windows.values()} | {q[0] for q in self.launch_queue}
        out, seen = [], set()

        for key in self.profile_info:
            if self.is_memo(key) or key in open_keys:
                continue
            sid = self.sid(key)
            if sid in seen:
                continue
            # 일시중지 중이고 아직 시간이 남아 있으면 제외
            entry = self.pauses.get(sid)
            if entry:
                try:
                    resume = datetime.fromisoformat(entry.get("resume", ""))
                    if resume > now_dt:
                        continue          # 아직 대기 중
                except (ValueError, TypeError):
                    pass                  # resume 파싱 실패 → 열기 허용
            url = (self.cfg["last_chat_urls"].get(sid, "")
                   or self.cfg["start_url"].get(key, "")
                   or DEFAULT_GOTO_URL)
            seen.add(sid)
            out.append((sid, key, url))
        return out

    def open_returned_accounts(self, *_):
        """일시 중지 대기가 없거나 끝난 계정들을 저장된 마지막 채팅 URL 로 한꺼번에 연다."""
        targets = self.returned_targets()
        if not targets:
            self.update_pause_summary(datetime.now())
            return
        def line(sid, key, url):
            record = self.closed_state(key)
            if not record:
                return f"• {self.short_name(sid)} → {url}"
            title = f" '{record['title']}'" if record.get("title") else ""
            return f"• {self.short_name(sid)} — 닫을 때 {CLOSE_STATE_LABEL[record['state']]}{title}"
        # 중단됐던 것을 먼저 보이게
        targets.sort(key=lambda t: CLOSE_STATE_ORDER.index((self.closed_state(t[1]) or {"state": "unknown"})["state"]))
        lines = [line(*t) for t in targets[:12]]
        if len(targets) > 12:
            lines.append(f"… 외 {len(targets) - 12}개")
        interrupted = [t for t in targets if (self.closed_state(t[1]) or {}).get("state") == "interrupted"]
        box = QMessageBox(self)
        box.setWindowTitle("일괄 열기")
        box.setText(f"일시 중지가 없거나 끝난 계정 {len(targets)}개를 저장된 채팅으로 열까요?\n\n" + "\n".join(lines) +
                    (f"\n\n중단됨 {len(interrupted)}개: '열고 이어서'를 누르면 창이 뜬 뒤 그 대화에서 "
                     "'계속' 단추를 누르거나 이어서 할 말(그룹 설정, 없으면 '다음')을 한 번 보냅니다. 소진으로 닫았던 다른 창도 "
                     "'계속'·'다시 시도' 단추가 보이면 누릅니다." if interrupted else ""))
        resume_btn = box.addButton(f"열고 중단된 {len(interrupted)}개는 이어서", QMessageBox.ButtonRole.AcceptRole) \
            if interrupted else None
        open_btn = box.addButton("열기만", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked not in (open_btn, resume_btn) or clicked is None:
            return
        self.resume_accounts([(key, url) for _, key, url in targets], continue_interrupted=clicked is resume_btn)
        self.update_pause_summary(datetime.now())

    # ───── 작업자 이름표 · 저장소 현황 ─────
    def set_worker_name(self, key: str, name: str | None) -> None:
        names = self.cfg.setdefault("worker_names", {})
        sid = self.sid(key)
        if name and names.get(sid) != name:
            names[sid] = name
            self.save()
        elif not name and sid in names:
            names.pop(sid)
            self.save()

    def worker_name(self, key: str | None) -> str | None:
        return self.cfg.get("worker_names", {}).get(self.sid(key)) if key else None

    def on_repo_status(self, result: dict):
        if result:
            self.repo_status = result

    # ───── 그룹 저장소 작업표 · 맡김표 (ISSUE-046): 대화를 요약하지 않고 저장소 기록만 비춘다 ─────
    def read_task_boards(self, *_):
        repos = {g: r for g, r in self.cfg.get("group_repos", {}).items() if r and g in self.group_names()}
        if repos:
            self.board_reader.start(repos)

    def on_task_boards(self, result: dict):
        self.task_boards = result or {}
        self.task_boards_ver += 1
        self._dashboard_at = 0.0
        self._state_cache = None

    def read_task_board(self, group: str) -> None:
        """완료로 적기 직후 해당 그룹 작업표만 바로 다시 읽는다(ISSUE-138)."""
        repo_text = self.cfg.get("group_repos", {}).get(group, "")
        if repo_text and group in self.group_names():
            self._single_board_reader.start({group: repo_text})

    def _on_single_task_board(self, result: dict) -> None:
        if result:
            self.task_boards.update(result)
            self.task_boards_ver += 1
            self._dashboard_at = 0.0
            self._state_cache = None
            self._task_scroll_at = None
            if self.isVisible() and self.right_tabs.currentIndex() in (0, 1):
                self.refresh_task_tabs()

    def edit_group_repo(self, group: str) -> None:
        repos = self.cfg.setdefault("group_repos", {})
        text, ok = QInputDialog.getText(
            self, f"{group}: 저장소 작업표 연결",
            "이 그룹 작업자들이 함께 쓰는 git 저장소 폴더.\n"
            "my-skills 옆 폴더면 이름만(예: HomePage) — 모든 PC 가 같은 값을 씁니다. 비우면 연결 끊기.\n"
            "PC 마다 폴더가 다르면 ; 로 여러 개(예: %USERPROFILE%\\Documents\\obsidian-vault;D:\\vault) — 이 PC 에 있는 것을 씀.\n"
            "현황판 카드에 작업자가 맡은 번호(T59 …)와 맡김표가 나옵니다(3분마다 git fetch, 읽기만).\n"
            "구글 문서 작업표면 문서 주소(docs.google.com/document/d/…) — 중앙 .env 서비스 계정에 '뷰어'로 공유해 두세요.",
            text=repos.get(group, ""))
        if not ok:
            return
        text = text.strip()
        if text and not task_board.gdoc_id(text) and not (group_repo_path(text) / ".git").exists():
            QMessageBox.warning(self, "저장소 작업표", f"이 PC 에서 git 저장소를 찾지 못했습니다:\n{group_repo_path(text)}\n"
                                "그래도 저장합니다(다른 PC 에만 있을 수 있음).")
        if text:
            repos[group] = text
        else:
            repos.pop(group, None)
            self.task_boards.pop(group, None)
            self.task_boards_ver += 1
            self._state_cache = None
        self.save()
        self.read_task_boards()

    def edit_group_checklist(self, group: str) -> None:
        lists = self.cfg.setdefault("group_checklists", {})
        text, ok = QInputDialog.getMultiLineText(
            self, f"{group}: 맡김표 항목",
            "맡길 일의 이름을 한 줄에 하나씩 — 무엇이든(시험 id, T 번호, 기능 이름…). 별칭은 '키 = 별칭, 별칭'.\n"
            "예: math-3-2-5-perf = 수학 무게\n"
            "현황판이 대화(제목 > 내 메시지 > Claude 답)와 저장소 작업표에서 그 이름을 찾아\n"
            "❗ 아무도 안 맡음 / ⚠ 두 곳에서 맡음 / 📝 대화엔 있는데 작업표엔 없음 을 알려 줍니다(요약 없이 글자만 찾음).",
            "\n".join(lists.get(group, [])))
        if not ok:
            return
        items = item_links.parse_items([ln[:200] for ln in text.splitlines()])
        if items:
            lists[group] = [it["key"] + (" = " + ", ".join(it["aliases"]) if it["aliases"] else "") for it in items]
        else:
            lists.pop(group, None)
        self.save()
        self._dashboard_at = 0.0
        self._state_cache = None

    def done_work_keys(self, group: str | None) -> set:
        """그 그룹 작업표에서 끝난 번호들(`_work_ref_key` 꼴). task_boards_ver 가 바뀔 때만 다시 셈(ISSUE-172)."""
        board = self.task_boards.get(group) if group else None
        if not board or board.get("error"):
            return set()
        cache = self.__dict__.setdefault("_done_keys_cache", {})
        hit = cache.get(group)
        if hit and hit[0] == self.task_boards_ver:
            return hit[1]
        keys = {_work_ref_key(str(no)) for no, t in (board.get("tasks") or {}).items()
                if task_board.is_done(str((t or {}).get("status") or ""))}
        cache[group] = (self.task_boards_ver, keys)
        return keys

    def board_card_extras(self, group: str, cards: list[dict], todo: list[dict]) -> dict:
        """카드마다 맡은 번호, 그룹 맡김표(항목 → 📝 대화들 + 📋 저장소 일), 이상한 줄은 '내가 할 일'에.
        저장소가 없는 그룹도 맡김표가 있으면 대화만으로 돈다(item_links)."""
        board = self.task_boards.get(group)
        items = item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, []))
        out: dict = {}
        if board and board.get("error"):
            out["board_error"] = board["error"]
            board = None
        if board:
            for c in cards:
                c["tasks"] = [task_board.task_label(t) for t in task_board.worker_tasks(board, c["worker"], c["name"])]
        if not items:
            return out
        board_rows = task_board.checklist(board, [i["key"] for i in items]) if board else None
        open_by_url = {st.get("chat_url"): (h, st["key"]) for h, st in self.windows.items() if st.get("chat_url")}
        rows = item_links.rows(items, getattr(self, "chat_items", {}), group, board_rows)
        for row in rows:
            for t in row["tasks"]:
                card = next((c for c in cards if t["owner"] and task_board.same_worker(t["owner"], c["worker"], c["name"])), None)
                t["who"] = card["name"] if card else task_board.short_owner(t["owner"])
                t["chat_title"] = card["chat_title"] if card else ""
                t["key"], t["hwnd"] = (card["key"], card["hwnd"]) if card else ("", 0)
            for ch in row["chats"]:
                ch["hwnd"], ch["pkey"] = open_by_url.get(ch["url"], (0, ""))
            waiting = [(h, p) for h, p in getattr(self, "pending_assign", {}).items()
                       if p["item"] == row["key"] and p["group"] == group and not p["url"] and h in self.windows]
            for h, p in waiting:   # 맡기기(ISSUE-048): 대화 주소가 생기기 전에도 맡긴 창을 보여 준다
                row["chats"].insert(0, {"url": "", "name": self.profiles.get(self.windows[h]["key"], "").partition(" (")[0],
                                        "title": p["title"], "at": "", "how": "맡기기", "hwnd": h,
                                        "pkey": self.windows[h]["key"],
                                        "status": "보냄 — 대화 여는 중" if p["sent"] else "첨부·보내기 기다림"})
            if waiting and row["flag"] == "none":
                row["flag"] = ""
            where = lambda: "·".join(dict.fromkeys(  # noqa: E731
                [f"{t['id']}({t['who']})" for t in row["tasks"] if not t["done"]] + [f"💬{c['name']}" for c in row["chats"]]))
            if row["flag"] == "none":
                todo.append({"text": f"❗ {group}: {row['key']} — 아무도 안 맡았어요(대화·작업표 모두 없음)", "key": "", "hwnd": 0,
                             "assign": {"group": group, "item": row["key"]}})
            elif row["flag"] == "dup":
                todo.append({"text": f"⚠ {group}: {row['key']} — 두 곳에서 맡음 {where()} → 하나로 정리", "key": "", "hwnd": 0})
            elif row["flag"] == "no_task":
                todo.append({"text": f"📝 {group}: {row['key']} — 대화({where()})엔 있는데 저장소 작업표엔 없어요", "key": "", "hwnd": 0})
        out["checklist"] = rows
        return out

    # ───── 대화가 맡은 항목 기억 (ISSUE-046 2단계): 이 PC 데이터 폴더 chat_items.json ─────
    def load_chat_items(self) -> dict:
        try:
            data = json.loads(CHAT_ITEMS.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def note_chat_items(self, hwnd: int, chat_url: str | None) -> None:
        """대화 창 하나에서 맡김표 항목을 찾아 주소별로 기억(글자 찾기만, 대화 글은 저장 안 함)."""
        st = self.windows.get(hwnd)
        reply = self.replies.get(hwnd)
        if not (st and chat_url and reply and st.get("key")):
            return
        group = self.group_of_key(st["key"])
        items = item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, [])) if group else []
        if not items:
            return
        title = win_title(hwnd)
        title = chat_title_from_window(title) if is_claude_title(title) else ""
        keys, how = item_links.chat_items(title, (reply.get("chat") or {}).get("messages") or [], items)
        if not keys and chat_url not in self.chat_items:
            return
        old = self.chat_items.get(chat_url) or {}
        if not keys and old.get("how") == "맡기기":   # 맡기기로 묶은 대화는 글에서 못 찾아도 그 항목 그대로
            keys, how = list(old.get("keys") or []), "맡기기"
        entry = {"keys": keys, "how": how, "status": reply.get("status", ""), "title": title[:80], "group": group,
                 "name": self.profiles.get(st["key"], st["key"]).partition(" (")[0]}
        if item_links.remember(self.chat_items, chat_url, entry):
            self.save_chat_items()

    def note_recent_chats(self, key: str, recents: list[dict]) -> None:
        """창 대화 목록 위쪽을 프로필별로 기억하고(창을 닫아도 매니저를 끄기 전까지 카드에 남음), 대화 이름에
        맡김표 항목이 있으면 열어 보지 않은 대화도 맡김표에 묶는다(대화 이름 기준 관리, ISSUE-049)."""
        sid = self.sid(key)
        work_url = (self.work_chats_records.get(sid) or {}).get("url")
        history = self.cfg.get("chat_history", {}).get(sid, {}) or {}
        recents = sorted(recents, key=lambda r: str((history.get(r.get("url")) or {}).get("seen") or ""), reverse=True)
        recents.sort(key=lambda r: r.get("url") != work_url)
        if self.recent_chats.get(key) != recents:
            self.recent_chats[key] = recents
            self._dashboard_at = 0.0
        group = self.group_of_key(key)
        items = item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, [])) if group else []
        if not items:
            return
        name = self.profiles.get(key, key).partition(" (")[0]
        changed = False
        for r in recents:
            keys, _ = item_links.chat_items(r["title"], [], items)
            old = self.chat_items.get(r["url"])
            if not keys or (old and old.get("how") != "목록 제목"):   # 대화를 직접 읽은 기록이 있으면 그쪽이 우선
                continue
            entry = {"keys": keys, "how": "목록 제목", "status": (old or {}).get("status", ""), "title": r["title"][:80],
                     "group": group, "name": name}
            changed |= item_links.remember(self.chat_items, r["url"], entry)
        if changed:
            self.save_chat_items()

    def recommend_action(self, hwnd: int, _warned: bool = False) -> tuple[str, str]:
        """창 하나의 추천 행동과 까닭. ('continue'|'new'|'look'|'wait'|'', 까닭). ''는 아직 모름(claude 창이 아니거나 못 읽음)."""
        st = self.windows.get(hwnd)
        if not st or not st["folder"]:
            return "", ""
        key = st["key"]
        if self.is_hard_pause(key) or self.is_claude_excluded(key):
            return "wait", "일시 중지·제외 프로필"
        resume = self.pause_of(key)
        if resume and not _warned:   # 완전 일시 중지는 위에서 걸렀으니 90% 같은 경고 — 멈춘 게 아님, 답에 맞는 추천 + 경고(ISSUE-087)
            rec, why = self.recommend_action(hwnd, _warned=True)
            pct = (self.pause_entry(key) or {}).get("pct")
            return rec, (f"{why} · " if why else "") + f"⚠ 사용량 {pct or '?'}% — {resume:%H:%M} 초기화, 큰 일은 그 뒤에"
        r = self.replies.get(hwnd)
        if not r:
            return "", ""
        status = r["status"]
        if status in ("답하는 중", "보낸 뒤 대기", "일시 중지"):
            return "wait", status
        if status == "내 답 필요":
            return "look", "질문으로 끝남 — 직접 보거나 '③ 추천대로'"
        name = self.worker_name(key)
        line = self.repo_status.get(name, "") if name else ""
        if repo_blocked(line):   # 일지에 막힘 — '계속'을 보내도 못 풂, 교사가 볼 일
            return "look", f"일지 막힘 — {repo_blocked(line)[:40]}"
        if status == "메시지 없음":
            return "new", "열린 대화가 없음"
        if line and any(w in line for w in DONE_WORDS) and repo_recent(line):
            return "new", f"일지 '{short_repo(line)}' — 일 하나 끝남, 새 채팅으로 다음 일"
        f_state, f_note = reply_finish_state(last_reply_text(r.get("chat")))
        if f_state == "finished":
            return "new", f"✅ 시킨 일 끝남 — {f_note}"
        return "continue", "끝나고 기다리는 중"

    def _tick_hwnds(self, key: str) -> list[int]:
        tc = getattr(self, "_tick_cache", None)
        if tc is not None:
            return tc["hwnds"].get(key, ())
        return prioritize_claude_hwnds([h for h, st in self.windows.items() if st.get("key") == key])

    def _tick_title(self, hwnd: int) -> str:
        tc = getattr(self, "_tick_cache", None)
        if tc is not None and hwnd in tc["titles"]:
            return tc["titles"][hwnd]
        return win_title(hwnd)

    def key_recommend(self, key: str) -> tuple[str, str]:
        """프로필 키의 창들 중 가장 할 일이 분명한 추천(이어서·새로 > 판단 > 기다림)."""
        tc = getattr(self, "_tick_cache", None)
        if tc is not None and key in tc["rec"]:
            return tc["rec"][key]
        best = ("", "")
        order = {"new": 0, "continue": 0, "look": 1, "wait": 2, "": 3}
        for hwnd in self._tick_hwnds(key):
            rec = self.recommend_action(hwnd)
            if order[rec[0]] < order[best[0]]:
                best = rec
        if tc is not None:
            tc["rec"][key] = best
        return best

    # ───── 현황판 (ISSUE-030 ①): 이 PC 안에서만 열리는 웹 페이지 ─────
    def start_dashboard_server(self, *_) -> None:
        """현황판 서버만 켠다(브라우저 탭은 안 엶). 매니저를 켜면 저절로 — 삼국지 군영·dashboard.py 같은 같은 PC 도구가
        현황판을 안 열어도 창 상태·맡기기·창 앞으로 등을 쓸 수 있게(ISSUE-073). 이미 켜져 있으면 그대로."""
        if self.dashboard and self.dashboard.running:
            return
        try:
            port = int(os.environ.get("UTIL_CHROME_PROFILES__DASHBOARD_PORT") or 8765)
        except ValueError:
            port = 8765
        try:
            self.dashboard = dashboard.DashboardServer(port, info_path=dashboard.INFO_PATH)
            self.dashboard.start()
            self.dashboard.set_state(self.dashboard_state())
            self.dashboard.set_chats(self.dashboard_chats())
            self._dashboard_at = time.time()
        except Exception as exc:   # 못 켜도 매니저는 그대로 — 현황판 열기를 누르면 다시 시도
            automation_log("현황판 서버 자동 시작 실패", [type(exc).__name__])

    def open_dashboard(self, *_):
        self.start_dashboard_server()
        if not (self.dashboard and self.dashboard.running):
            self.statusBar().showMessage("현황판 서버를 켜지 못했습니다(automation.log 참고)", 10000)
            return
        self.dashboard.set_state(self.dashboard_state())
        self.dashboard.set_chats(self.dashboard_chats())
        self._dashboard_at = time.time()
        key = self.dashboard_profile()
        if key:   # '🚫 제외' 계정 창에 새 탭으로(창이 없으면 새 창) — Claude 창 읽기·탭 앞에 두기와 안 엉킴
            self.launch_queue.append((key, self.dashboard.url, False))
            if len(self.launch_queue) == 1:
                self.launch_next()
            where = f" — {self.profiles.get(key, key).partition(' (')[0]} 프로필"
        else:
            import webbrowser
            webbrowser.open(self.dashboard.url)
            where = " — 기본 브라우저(🚫 제외 계정이 없음)"
        self.statusBar().showMessage(f"현황판을 열었습니다: {self.dashboard.url.split('?')[0]}{where} (F11 = 전체 화면)", 10000)

    def dashboard_profile(self) -> str | None:
        """현황판을 띄울 프로필: 작업 상태가 '🚫 제외'(클로드 스캔·자동화 제외)인 계정 — 창이 열린 것 먼저, 그다음 트리 순서.
        Claude 일 창에 띄우면 탭 앞에 두기·20초 읽기와 엉키므로 Claude 를 안 쓰는 계정을 쓴다(교사 요청 2026-12-03)."""
        keys = [item.data(0, ROLE) for item in self.profile_items()]
        keys = [k for k in keys if k and k in self.profile_info and not self.is_memo(k) and self.is_claude_excluded(k)
                and self.profile_info[k].get("exe")]
        open_keys = {st["key"] for st in self.windows.values()}
        return next((k for k in keys if k in open_keys), keys[0] if keys else None)

    def recent_dashboard_state(self, max_age: float = 2.0) -> dict:
        """최근에 만든 dashboard_state 를 max_age 초 동안 재사용(작업 탭·세로 띠 3초 갱신 렉 완화)."""
        cached = getattr(self, "_state_cache", None)
        boards = getattr(self, "task_boards", None)
        sig = (
            getattr(self, "task_boards_ver", 0),
            id(boards),
            len(boards) if boards is not None else 0,
            len(getattr(self, "windows", ())),
            self.__dict__.get("dashboard_state"),
        )
        if (cached is not None and (time.monotonic() - cached[0]) < max_age
                and (cached[1] == 0.0 or getattr(self, "_dashboard_at", 0.0) != 0.0)
                and cached[2] == sig):
            self._last_history_ms = 0.0
            return cached[3]
        state = self.dashboard_state()
        self._state_cache = (time.monotonic(), getattr(self, "_dashboard_at", 0.0), sig, state)
        return state

    def dashboard_state(self) -> dict:
        """현황판에 보낼 내용: 그룹별 카드 + 맨 위 '내가 할 일'. 매니저가 이미 가진 정보만 쓴다."""
        now_dt = datetime.now()
        groups, todo = [], []
        group_keys_map: dict[str, set[str]] = {}
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            if group is self.other_group:
                continue
            gname = group.text(0)
            gkeys: set[str] = set()
            cards = []
            for j in range(group.childCount()):
                item = group.child(j)
                key = item.data(0, ROLE)
                if (not key or item.data(0, FOREIGN_ROLE) is not None or self.is_memo(key)
                        or key not in self.profile_info or self.is_claude_excluded(key)):
                    continue
                gkeys.add(key)
                cards.append(self.dashboard_card(key, now_dt, todo, group_name=gname))
            group_keys_map[gname] = gkeys
            groups.append({"name": gname, "cards": cards, "repo": self.cfg.get("group_repos", {}).get(gname, ""),
                           "board": self.board_summary(gname),
                           **self.board_card_extras(gname, cards, todo)})
        spent = [r for _k, _u, r in self.spent_targets(now_dt)] + [r for _k, _h, _u, r in self.spent_open_targets(now_dt)]
        if spent:   # 소진됐다가 풀린 계정(ISSUE-052·077) — 닫힌 것·열린 창 모두 한꺼번에 이어서
            n_int = sum(1 for r in spent if r["state"] == "interrupted")
            todo.insert(0, {"text": f"▶ 소진됐다 풀린 {len(spent)}개"
                                    + (f"(작업 중 멈춘 것 {n_int}개)" if n_int else "") + " — 한꺼번에 이어서",
                            "key": "", "hwnd": 0, "resume_all": len(spent)})
        if self.one_by_one:
            cur = min(self.one_by_one["done"] + 1, self.one_by_one["total"])
            todo.insert(0, {"text": f"▶ 하나씩 이어서 {cur}/{self.one_by_one['total']} 진행 중",
                            "key": "", "hwnd": 0, "stop_one_by_one": True})
        missing = getattr(self, "render_missing", []) if self.render_box.isChecked() else []
        watch_rows = [{"key": c["key"], "name": c["name"], "title": c["watch"]["title"], "note": c["watch"]["note"]}
                      for g in groups for c in g["cards"] if c.get("watch")]
        todos = self.cfg.setdefault("todo_items", {})
        if work_board.prune(todos, now_dt):
            self.save()
        names = {self.sid(c["key"]): (c.get("worker") or c["name"]) for g in groups for c in g["cards"]}
        todo_rows = self.task_rows(work_board.todo_view(todos, names, now_dt), groups, todos)
        cand_groups = {r["group"] for r in todo_rows if r["state"] in ("todo", "doing")}
        cands = {}
        for gname in cand_groups:
            if gname:
                pool = [self.assign_windows(gname, group_keys=group_keys_map.get(gname))]
            else:
                pool = [self.assign_windows(g["name"], group_keys=group_keys_map.get(g["name"])) for g in groups]
            cands[gname] = [{"hwnd": w["hwnd"], "name": self.label(w["hwnd"]), "url": self.windows[w["hwnd"]].get("chat_url") or "",
                             "why": w.get("why", "")}
                            for ws in pool for w in ws if w["hwnd"] in self.windows]
        result = {"updated": now_dt.strftime("%H:%M:%S"), "groups": groups, "todo": todo, "log": list(self.dashboard_log),
                  "watches": watch_rows,
                  "todos": todo_rows, "todo_cands": cands, "unlinked": self.unlinked_chats(groups, todos), "group_names": [g["name"] for g in groups],
                  "task_history": self.board_task_history(groups, todos, names, now_dt),
                  "status_hint": work_board.STATUS_HINT, "ask_status": work_board.ASK_STATUS,
                  "spent": len(spent), "auto_close": self.auto_close_box.isChecked(),
                  "spent_schedule": (lambda sc: f"{sc['date'][5:]} {sc['time']}" + (" · PC 안 잠듦" if self._awake else "")
                                     if sc else "")(self.spent_schedule(now_dt)),
                  "render_note": render_note(getattr(self, "browser_info", {})) if missing else ""}
        boards = getattr(self, "task_boards", None)
        sig = (
            getattr(self, "task_boards_ver", 0),
            id(boards),
            len(boards) if boards is not None else 0,
            len(getattr(self, "windows", ())),
            self.__dict__.get("dashboard_state"),
        )
        self._state_cache = (time.monotonic(), getattr(self, "_dashboard_at", 0.0), sig, result)
        return result

    def log_state(self, now: float) -> None:
        """상태 기록(ISSUE-064): 1분마다 창별 상태(바뀐 것만, 10분마다 전부), 10분마다 미리보기 모음 그림. 실패해도 매니저는 그대로."""
        if now - self._state_log_at < 60:
            return
        self._state_log_at = now
        try:
            extra = {h: {"min": bool(win32gui.IsIconic(h)), "front": is_foreground_window(h)} for h in self.windows}
            top = {"idle": int(min(user_idle_seconds(), 99999)),
                   "browsers": {n: ("그리기 켬" if i["flags"] else f"그리기 꺼짐 · {i['since']} {i['how']}".strip())
                                for n, i in getattr(self, "browser_info", {}).items()}}
            self.state_log.write(state_log.rows_from_state(self.dashboard_state(), extra), top, now)
            today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
            if getattr(self, "_state_log_day", "") != today and getattr(self, "_numbers_job", None) is None:
                self._state_log_day = today
                yesterday = (datetime.fromtimestamp(now).date() - timedelta(days=1)).strftime("%Y-%m-%d")
                self._write_daily_numbers_bg(yesterday)
            if now - self._preview_at >= 600:
                self._preview_at = now
                self.save_preview_grid()
        except Exception as exc:
            diag_log.record_event("state_log_error", component="state_log", error_type=type(exc).__name__)

    def _write_daily_numbers_bg(self, target_date: str) -> None:
        """날짜가 바뀐 첫 번에 어제 하루 숫자를 배경에서 state/numbers.csv 에 덧붙인다(ISSUE-183)."""
        if getattr(self, "_numbers_job", None) is not None:
            return
        root = self.state_log.dir()
        job = BackgroundCall(lambda: state_log.append_daily_numbers_csv(root, target_date))
        self._numbers_job = job
        job.signals.finished.connect(self._on_daily_numbers_written)
        QThreadPool.globalInstance().start(job)

    def _on_daily_numbers_written(self, outcome: tuple[bool, object, Exception | None, float]) -> None:
        self._numbers_job = None
        ok, row, error, _elapsed_ms = outcome
        if not ok:
            diag_log.record_event("state_log_error", component="state_log", error_type=type(error).__name__)
            return
        if isinstance(row, dict):
            confirm_signal(183, f"하루 숫자 적음: {row['date']} {row['run']:.2f} {row['ask']:.2f} {row['done']:.2f}")

    def save_preview_grid(self) -> None:
        """지금 미리보기들을 한 장(JPEG)으로 — 창 이름·상태 글과 함께. 24시간 지난 것은 StateLog.prune 이 지움."""
        items = [(h, st) for h, st in self.windows.items() if st.get("folder") and not st["item"].isHidden()]
        if not items:
            return
        tw, th, lh, cols = 320, 180, 34, 5
        rows = (len(items) + cols - 1) // cols
        canvas = QImage(cols * tw, rows * (th + lh), QImage.Format.Format_RGB32)
        canvas.fill(QColor("#202020"))
        painter = QPainter(canvas)
        try:
            painter.setPen(QColor("#e0e0e0"))
            for i, (h, st) in enumerate(sorted(items, key=lambda x: self.sort_key(x[0]))):
                x, y = (i % cols) * tw, (i // cols) * (th + lh)
                pix = st["item"].icon().pixmap(tw, th)
                if not pix.isNull():
                    painter.drawPixmap(x + (tw - pix.width()) // 2, y, pix)
                status = (self.replies.get(h) or {}).get("status", "")
                text = self.label(h)[:30] + "\n" + f"{(win_title(h) or '')[:34]} {status}"
                painter.drawText(QRect(x + 4, y + th, tw - 8, lh), int(Qt.AlignmentFlag.AlignLeft), text)
        finally:
            painter.end()
        d = self.state_log.dir() / "previews"
        d.mkdir(parents=True, exist_ok=True)
        canvas.save(str(d / f"{datetime.now():%Y%m%d-%H%M}.jpg"), "JPG", 60)

    def dashboard_chats(self) -> dict[int, dict]:
        """현황판에서 카드를 펼칠 때 보여 줄 창별 최근 대화(20초 읽기로 이미 읽어 둔 것, 메모리에만)."""
        out = {}
        for hwnd, reply in self.replies.items():
            if hwnd not in self.windows:
                continue
            messages = ((reply or {}).get("chat") or {}).get("messages") or []
            out[hwnd] = {"status": reply.get("status", ""),
                         "messages": [{"who": m.get("who", ""), "text": str(m.get("text") or ""),
                                       "when": m.get("when", "")} for m in messages]}
        return out

    def is_claude_window(self, hwnd: int) -> bool:
        """Claude 를 쓰는 창인지(대화 주소를 읽었거나 제목이 Claude) — 글을 못 읽어도 알 수 있는 것만."""
        st = self.windows.get(hwnd) or {}
        return bool(st.get("chat_url") or st.get("claude_tab") or is_claude_title(win_title(hwnd)))

    def dashboard_card(self, key: str, now_dt: datetime, todo: list[dict], group_name: str | None = None) -> dict:
        order = {"new": 0, "continue": 0, "look": 1, "wait": 2, "": 3}
        hwnds = [h for h, st in self.windows.items() if st["key"] == key]
        hwnd, rec = 0, ("", "")
        if hwnds:   # 할 일이 가장 분명한 창, 같으면 답글을 읽은 창
            hwnd = min(hwnds, key=lambda h: (order[self.recommend_action(h)[0]], h not in self.replies))
            rec = self.recommend_action(hwnd)
        reply = self.replies.get(hwnd) if hwnd else None
        status = (reply or {}).get("status", "")
        claude_says = [m for m in ((reply or {}).get("chat") or {}).get("messages", []) if m.get("who") == "Claude"]
        last = " ".join(str(claude_says[-1].get("text", "")).split())[-200:] if claude_says else ""
        worker = self.worker_name(key) or ""
        line = self.repo_status.get(worker, "") if worker else ""
        name = self.profiles.get(key, key).partition(" (")[0]
        who = worker or name
        chat_title = ""
        if hwnd and self.windows[hwnd].get("chat_url"):
            title = win_title(hwnd)
            chat_title = chat_title_from_window(title) if is_claude_title(title) else ""
        other = self.viewing_other(hwnd) if hwnd else None
        if other:   # 확인차 옛 대화를 보는 중 — 카드는 작업 대화 기준(ISSUE-131), 보는 대화는 옆에 흐리게
            status, last, chat_title, reply = other["status"], "", other["title"] or chat_title, None
        if status == "내 답 필요":
            todo.append({"text": f"❓ {who}: 질문으로 끝남 — 답이 필요해요(카드에서 바로 답 보내기)", "key": key, "hwnd": hwnd,
                         "bundle": "ask", "who": who})   # 현황판은 한 줄에 이름만 모아 보임(ISSUE-078)
        msgs = ((reply or {}).get("chat") or {}).get("messages", []) if reply else []
        if key in self.manual_continue:
            if status == "답하는 중" or (msgs and msgs[-1].get("who") == "Claude"):
                self.manual_continue.pop(key, None)
            else:
                todo.append({"text": f"❓ {who}: 직접 이어서 필요 — 누를 단추가 없음", "key": key, "hwnd": hwnd})
        blocked = repo_blocked(line)
        if blocked:
            todo.append({"text": f"🚧 {who}: 일지 막힘 — {blocked[:80]}", "key": key, "hwnd": hwnd})
        resume = self.pause_of(key)
        if resume and self.is_hard_pause(key) and 0 <= (resume - now_dt).total_seconds() <= 30 * 60:
            todo.append({"text": f"⏸ {who}: {resume:%H:%M} 에 풀림 → 그때 이어서", "key": key, "hwnd": hwnd})
        sid = self.sid(key)
        closed = self.closed_state(key) if not hwnds else None
        still_paused = bool(resume and resume > now_dt) or bool(closed and self.spent_waiting(key, now_dt))
        can_resume = bool(closed and not still_paused)   # 소진으로 닫았다가 풀림(ISSUE-052) — 할 일은 모아서 한 줄
        if can_resume:
            pass
        elif (sid in self.cfg.get("returned_pauses", {}) and sid not in self.cfg.get("returned_handled", [])
              and status != "답하는 중" and not still_paused):   # 답하는 중이면 이미 다시 일함, 또 멈췄으면 ⏸ 칸에
            todo.append({"text": f"▶ {who}: 다시 쓸 수 있어요(일괄 열기로 이어서)", "key": key, "hwnd": hwnd,
                         "bundle": "returned", "who": who})
        hard = resume if (resume and self.is_hard_pause(key)) else None
        if closed and not hard:   # 일시 중지 기록이 없어도 닫을 때 적어 둔 풀리는 시각이 남았으면 그 시각(ISSUE-057)
            hard = self.spent_waiting(key, now_dt)
        returned = sid in self.cfg.get("returned_pauses", {}) and sid not in self.cfg.get("returned_handled", [])
        kind, kind_note = work_kind(bool(hwnds), status, (reply or {}).get("chat"), hard,
                                    closed["state"] if closed else None, now_dt, returned,
                                    chat_still_minutes((reply or {}).get("chat"),
                                                       int((time.time() - (reply or {}).get("still_since", time.time())) // 60)))
        if (not kind or kind == "idle") and hwnds and not reply and not other and self.is_claude_window(hwnd):   # 가려져 못 읽는 Claude 창
            kind, kind_note = "unread", "못 읽음 — 다른 창에 가려져 Chrome 이 페이지를 안 그림, [창 앞으로]로 확인"
        if blocked and kind in ("done", "idle"):   # 막힘은 교사가 풀 일 → ❓ 칸
            kind, kind_note = "ask", "🚧 일지 막힘"
        if key in self.manual_continue and status != "답하는 중" and not hard:
            kind, kind_note = "ask", "직접 이어서 필요 — 누를 단추 없음"
        chat_url = self.windows[hwnd].get("chat_url") or "" if hwnd else ""
        if other:
            chat_url = other["url"]
            kind_note = " · ".join(x for x in (kind_note, f"👁 보는 중: {other['viewing'][:30]}") if x)
        reply_text = last_reply_text((reply or {}).get("chat")) if not other else ""
        done_keys = self.done_work_keys(group_name or self.group_of(key))
        display_title, first_title = work_display_title(chat_title, reply_text, done_keys) if (not other and reply_text) else (chat_title, "")
        ask_text = extract_ask_sentence(reply_text) if kind == "ask" and status == "내 답 필요" and reply_text else ""
        f_state, f_note = reply_finish_state(reply_text) if (kind == "done" and status == "끝남" and reply_text) else ("", "")
        finished = f_state == "finished"
        finish_note = f_note if finished else ""
        cmds = self.card_commands(hwnd, reply) if hwnd and reply and status != "답하는 중" else []
        merge_req = bool(status != "답하는 중" and (reply_text or cmds) and work_board.is_merge_request(reply_text, cmds))
        return {
            "kind": kind, "kind_note": kind_note, "blocked": blocked, "viewing": other["viewing"] if other else "",
            "chat_url": chat_url, "can_reply": bool(chat_url) and status != "답하는 중" and not other,
            "commands": cmds, "merge_request": merge_req,
            "key": key, "sid": sid, "recent": self.card_recent(sid), "hwnd": hwnd, "role": self.worker_role(key), "open": bool(hwnds), "name": name, "worker": worker,
            "chat_title": display_title, "first_title": first_title, "ask_text": ask_text,
            "finished": finished, "finish_note": finish_note,
            "is_chat": bool(hwnd and self.windows[hwnd].get("chat_url")),
            "recents": [{**r, "current": bool(hwnd) and r["url"] == self.windows[hwnd].get("chat_url")}
                        for r in getattr(self, "recent_chats", {}).get(key, [])[:3]],
            "can_suggest": bool(hwnd and self.windows[hwnd].get("chat_url")) and self.summary_allowed(key, group=group_name),
            "suggestion": dict(self.title_suggestions.get(hwnd) or {}),
            "closed": ({"state": closed["state"], "label": CLOSE_STATE_LABEL[closed["state"]],
                        "title": closed.get("title", ""), "at": str(closed.get("at", ""))[11:16]} if closed else None),
            "can_resume": can_resume,
            "watch": ({"title": self.cfg["watches"][sid].get("title", ""), "url": self.cfg["watches"][sid].get("url", ""),
                       "note": self.watch_note(key, now_dt)} if isinstance(self.cfg.get("watches", {}).get(sid), dict) else None),
            "menu": self.card_menu(key),
            "work": self.card_work(sid, display_title, last, closed),
            "status": status, "last": last, "pause": self.pause_text(key, now_dt) or "",
            "repo": short_repo(line) if line else "", "rec": rec[0],
            "rec_label": REC_LABEL.get(rec[0], ""), "rec_reason": rec[1],
        }

    def card_work(self, sid: str, chat_title: str, last: str, closed: dict | None) -> dict:
        """작업판 한 줄(ISSUE-069): 상태 줄이 있으면 그것, 없으면 대화 제목·마지막 답 첫 문장으로 대신."""
        w = self.cfg.get("work_status", {}).get(sid)
        if isinstance(w, dict) and any(w.get(f) for f in work_board.FIELDS):
            return {**{f: w.get(f, "") for f in work_board.FIELDS},
                    "at": str(w.get("at", ""))[5:16].replace("T", " "), "own": True}
        guess = _SENTENCE_SPLIT_RE.split(last.strip(), maxsplit=1)[0][:100] if last else ""
        return {"doing": chat_title or (closed or {}).get("title", ""), "done": "", "next": "", "blocked": "",
                "guess": guess, "at": "", "own": False}

    def group_repo(self, key: str) -> Path | None:
        """프로필 그룹에 연결한 저장소(이 PC 의 폴더). 구글 문서 작업표·연결 없음이면 None."""
        text = self.cfg.get("group_repos", {}).get(self.group_of_key(key) or "", "")
        if not text or task_board.gdoc_id(text):
            return None
        return group_repo_path(text)

    def card_commands(self, hwnd: int, reply: dict | None) -> list[dict]:
        """명령 대기함(ISSUE-030 ②): 그 창 마지막 Claude 답의 `python x.py …` 와 실행 가능 여부."""
        says = [m for m in ((reply or {}).get("chat") or {}).get("messages", []) if m.get("who") == "Claude"]
        cmds = command_queue.extract_commands(str(says[-1].get("text", ""))) if says else []
        if not cmds:
            return []
        repo = self.group_repo(self.windows[hwnd]["key"]) if hwnd in self.windows else None
        out = []
        for cmd in cmds:
            argv, why = command_queue.check_command(cmd, repo)
            out.append({"cmd": cmd, "ok": bool(argv), "why": why})
        return out

    def reply_from_dashboard(self, hwnd: int, text: str, url: str, files: list[str] | None = None, send: bool = True) -> bool:
        """현황판 카드에서 쓴 답을 그 대화에 보낸다(ISSUE-030 ①·ISSUE-013 ③). 쓸 때 보던 대화(url)와 지금 대화가
        다르거나 답하는 중이면 보내지 않는다. 창이 잠깐 앞으로 왔다가 쓰던 창(현황판)으로 돌아간다.
        send=False 면 입력칸에 넣기만 하고 보내기 단추는 누르지 않는다(ISSUE-176)."""
        label = self.label(hwnd)

        def go():
            if extract_chat_url(page_url(hwnd) or "") != url:
                return False, "그 창이 다른 대화로 바뀜 — 현황판을 새로 보고 다시"
            dismiss_popups(hwnd)
            if is_streaming(hwnd):
                return False, "답하는 중"
            if win32gui.GetForegroundWindow() != hwnd and not activate(hwnd):
                return False, "창을 앞으로 가져오지 못함"
            hit = find_input(hwnd)
            if not hit or not type_and_send(hwnd, hit[0], text, send=send, files=files):
                return False, "입력칸에 못 넣음" + (" (파일 첨부 — automation.log '파일 첨부')" if files else "")
            return True, ""
        previous = win32gui.GetForegroundWindow()
        old_clip = get_clipboard()
        try:
            ok, err = run_in_claude_tab(hwnd, go)
        except Exception as exc:   # 화면 자동화 실패는 결과 줄로만
            ok, err = False, type(exc).__name__
        finally:
            time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            keep_foreground(previous)
        automation_log("현황판 답 보내기", [f"{'성공' if ok else '실패'} {label} — {len(text)}자"
                                         + ("" if send else " · 넣기만")
                                         + (f" · 파일 {len(files)}개" if files else "")
                                         + (f" ({err})" if err else "")])
        self._last_reply_logged = True
        self._last_reply_error = "" if ok else str(err or "")
        if ok and send:
            self.set_work_chat(hwnd)
            self.mark_chat_active_for_title(url, hwnd)
        self.dashboard_note(hwnd, f"✉ {label}: " + (("답을 보냈습니다" if send else "입력칸에 넣었습니다") if ok else f"보내지 못했습니다 — {err}"))
        return bool(ok)

    def run_command_from_dashboard(self, hwnd: int, cmd: str) -> None:
        """명령 대기함 [실행]: 그 창 지금 답에 아직 있는 명령인지·허용 목록인지 다시 보고, 매니저 창에서 확인 → 실행 →
        결과를 보여 주고 '대화에 붙여 보내기'를 고르면 그 대화로 보낸다. 자동 실행 없음."""
        st = self.windows.get(hwnd)
        if not st:
            return self.dashboard_note(hwnd, "🧰 그 창이 지금 목록에 없습니다")
        label = self.label(hwnd)
        if cmd not in [c["cmd"] for c in self.card_commands(hwnd, self.replies.get(hwnd))]:
            return self.dashboard_note(hwnd, f"🧰 {label}: 그 명령이 지금 답에 없습니다(답이 바뀜)")
        repo = self.group_repo(st["key"])
        argv, why = command_queue.check_command(cmd, repo)
        if not argv:
            return self.dashboard_note(hwnd, f"🧰 {label}: 실행 안 함 — {why}")
        self.showNormal()
        self.raise_()
        self.activateWindow()
        box = QMessageBox(self)
        box.setWindowTitle("명령 대기함 — 실행할까요?")
        box.setText(f"{label} 의 Claude 답에 있던 명령입니다.\n\n저장소: {repo}\n$ {cmd}\n\n"
                    "PC 에서 실제로 실행됩니다(셸 없이, 5분 제한). 내용을 확인하고 누르세요.")
        dry = box.addButton("--dry-run 붙여 먼저", QMessageBox.ButtonRole.AcceptRole) if command_queue.has_dry_run(argv) else None
        run = box.addButton("그대로 실행", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(dry or run)
        box.exec()
        if box.clickedButton() not in (dry, run) or box.clickedButton() is None:
            return self.dashboard_note(hwnd, f"🧰 {label}: 실행 취소")
        if box.clickedButton() is dry:
            argv, cmd = argv + ["--dry-run"], cmd + " --dry-run"
        progress = self.progress(f"🧰 실행 중: {cmd[:80]}", 1)
        result: dict = {}
        worker = threading.Thread(target=lambda: result.update(zip(("code", "out"), command_queue.run_command(argv, repo))),
                                  daemon=True)
        worker.start()
        while worker.is_alive():   # 화면이 멈추지 않게(멈추기는 못 함 — 5분이면 끝남)
            QApplication.processEvents()
            worker.join(0.1)
        progress.close()
        code, out = result.get("code"), result.get("out", "")
        automation_log("명령 대기함", [f"{label} $ {cmd} → {'시간 초과' if code is None else code} ({len(out)}자)"])
        msg = command_queue.result_message(cmd, code, out)
        show = QMessageBox(self)
        show.setWindowTitle("명령 대기함 — 결과")
        show.setText(f"$ {cmd}\n{'시간 초과' if code is None else f'종료 코드 {code}'}\n\n" + out.strip()[-1500:])
        send = show.addButton("대화에 붙여 보내기", QMessageBox.ButtonRole.AcceptRole) if st.get("chat_url") else None
        show.addButton("닫기", QMessageBox.ButtonRole.RejectRole)
        show.exec()
        self.dashboard_note(hwnd, f"🧰 {label}: {cmd[:60]} → {'시간 초과' if code is None else f'종료 {code}'}")
        if send and show.clickedButton() is send:
            self.reply_from_dashboard(hwnd, msg, st["chat_url"])

    SHELL_PAIR_WAIT_SEC = 300.0   # 대화 주소 없음·답하는 중일 때 최대 5분 기다린 뒤 포기(ISSUE-176)

    def find_shell_pair_target(self, profile: str) -> int | None:
        """명령 창 짝 프로필(이름·번호)에 맞는 열린 창을 고른다. 정확히 같음 → 포함 순, Claude 창 먼저."""
        needle = str(profile or "").strip().lower()
        if not needle:
            return None
        exact, partial = [], []
        for h, st in self.windows.items():
            key = str(st.get("key") or "")
            info_name = str(self.profile_info.get(key, {}).get("name", "")) if hasattr(self, "profile_info") else ""
            names = [info_name, str(self.profiles.get(key, "")), str(self.profile_display_name(key)), key]
            norm = [n.strip().lower() for n in names if n and n.strip()]
            if needle in norm:
                exact.append(h)
            elif any(needle in n for n in norm):
                partial.append(h)
        matches = exact or partial
        return prioritize_claude_hwnds(matches)[0] if matches else None

    def _deliver_shell_done(self, hwnd: int, profile: str, cmd: str, code: int, body: str, send: bool, deadline: float) -> None:
        """명령 창 결과를 짝 창에 전달한다. 사용 중이면 when_idle, 대화 없음·답하는 중이면 1초마다 최대 5분."""
        if hwnd not in self.windows:
            automation_log("명령 창 끝 알림 포기", [f"[{profile}] {cmd[:40]} 코드 {code} → 창 닫힘 (ISSUE-176)"])
            return
        if time.monotonic() >= deadline:
            automation_log("명령 창 끝 알림 포기", [f"[{profile}] {cmd[:40]} 코드 {code} → 5분 초과 (ISSUE-176)"])
            return
        if user_idle_seconds() < TYPING_IDLE:
            self.when_idle(
                hwnd,
                lambda h=hwnd, p=profile, c=cmd, cd=code, b=body, s=send, d=deadline:
                self._deliver_shell_done(h, p, c, cd, b, s, d),
            )
            return
        url = extract_chat_url(page_url(hwnd) or "")
        if not url or is_streaming(hwnd):
            QTimer.singleShot(
                1000,
                lambda h=hwnd, p=profile, c=cmd, cd=code, b=body, s=send, d=deadline:
                self._deliver_shell_done(h, p, c, cd, b, s, d),
            )
            return
        ok = bool(self.reply_from_dashboard(hwnd, body, url, send=send))
        outcome = ("보냄" if send else "넣기만") if ok else "실패"
        automation_log("명령 창 끝 알림", [f"[{profile}] {cmd[:40]} 코드 {code} → {outcome} (ISSUE-176)"])
        if ok and send:
            confirm_signal(176, f"명령 창 결과 보냄: {profile}")

    def handle_dashboard_actions(self) -> None:
        """현황판 단추(서버 스레드가 대기열에 넣은 것)를 화면 스레드에서 처리."""
        while True:
            try:
                req = self.dashboard.actions.get_nowait()
            except queue.Empty:
                return
            action, key, hwnd = req["action"], req["key"], req["hwnd"]
            if action == "shell_done":
                profile = str(req.get("profile") or "")[:80]
                cmd = " ".join(str(req.get("cmd") or "").split())[:2000]
                try:
                    code = int(req.get("code", 0))
                except (TypeError, ValueError):
                    code = 0
                title = f"{'✔' if code == 0 else '✖'} [{profile}] 명령 끝: {cmd[:40]} (코드 {code})"
                mode = self.cfg.get("shell_pair_send", "send")
                if mode not in ("send", "paste", "off"):
                    mode = "send"
                target = self.find_shell_pair_target(profile)
                body = f"명령: {cmd}\n종료 코드: {code}\n출력(끝 부분):\n{str(req.get('output') or '')[-4000:]}"
                self.notify("명령 창", title)
                if not target or mode == "off":
                    outcome = "창 없음" if not target else "알림만"
                    automation_log("명령 창 끝 알림", [f"[{profile}] {cmd[:40]} 코드 {code} → {outcome} (ISSUE-176)"])
                else:
                    deadline = time.monotonic() + self.SHELL_PAIR_WAIT_SEC
                    self._deliver_shell_done(target, profile, cmd, code, body, mode == "send", deadline)
                continue
            if action == "focus" and hwnd in self.windows:
                activate(hwnd)
            elif action == "open" and key in self.profile_info and not self.is_memo(key):
                self.open_profiles([key])
            elif action == "rename" and hwnd in self.windows and req.get("title"):
                self.dashboard_note(hwnd, f"✎ {self.label(hwnd)}: 이름 바꾸기 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작", done=False)
                self.when_idle(hwnd, lambda h=hwnd, t=req["title"], u=req.get("url", ""): self.rename_chat_from_dashboard(h, t, u, manual=True))
            elif action == "enter" and hwnd in self.windows:
                self.dashboard_note(hwnd, f"↪ {self.label(hwnd)}: 최근 대화로 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작", done=False)
                self.when_idle(hwnd, lambda h=hwnd: self.enter_chat_from_dashboard(h))
            elif action == "goto" and hwnd in self.windows and req.get("url"):
                self.dashboard_note(hwnd, f"↪ {self.label(hwnd)}: 그 대화로 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작", done=False)
                self.when_idle(hwnd, lambda h=hwnd, u=req["url"]: self.goto_chat_from_dashboard(h, u))
            elif action in ("rename", "enter", "goto"):
                self.dashboard_note(hwnd, f"{action}: 그 창이 지금 목록에 없습니다(닫혔거나 번호가 바뀜)")
            elif action == "resume" and key in self.profile_info and not self.is_memo(key):
                if self.spent_waiting(key):
                    self.notify(f"⏸ {self.work_label(key)}", f"아직 대기시간이 안 돌아와({self.spent_waiting(key):%H:%M} 풀림) 열지 않았습니다.")
                else:
                    url = (self.closed_state(key) or {}).get("url") or self.cfg["last_chat_urls"].get(self.sid(key), "")
                    self.resume_accounts([(key, url or DEFAULT_GOTO_URL)], continue_interrupted=True)
                self._dashboard_at = 0.0
            elif action == "watch" and key in self.profile_info and req.get("url"):
                self.set_watch(key, req["url"], req.get("title", ""))
                self.dashboard_note(0, f"👁 {self.work_label(key)}: 자동감시 — {req.get('title') or req['url']}")
                self._dashboard_at = 0.0
            elif action == "unwatch" and key in self.profile_info:
                if self.cfg.get("watches", {}).pop(self.sid(key), None):
                    automation_log("자동감시 끔", [self.work_label(key)])
                    self.watch_results.pop(self.sid(key), None)
                    self.save()
                self._dashboard_at = 0.0
            elif action == "bookmark" and key in self.profile_info and req.get("url"):
                lists = self.cfg.setdefault("account_chat_lists", {}).setdefault(self.sid(key), [])
                rec = (self.cfg.get("chat_history", {}).get(self.sid(key)) or {}).get(req["url"]) or {}
                added = chat_watch.toggle_bookmark(lists, req["url"], req.get("title") or rec.get("title", ""), rec.get("project", ""))
                self.save()
                self.dashboard_note(0, f"⭐ {self.work_label(key)}: 북마크 " + ("넣음" if added else "뺌") + f" — {req.get('title') or ''}")
                self._dashboard_at = 0.0
            elif action == "open_chat" and key in self.profile_info and req.get("url"):
                open_hwnds = [h for h, st in self.windows.items() if st["key"] == key]
                if open_hwnds:
                    h = prioritize_claude_hwnds(open_hwnds)[0]
                    self.when_idle(h, lambda h=h, u=req["url"]: self.goto_chat_from_dashboard(h, u))
                else:
                    self.open_chat_url(key, req["url"])
            elif action == "refresh_chats" and key in self.profile_info:
                n = self.refresh_chat_lists(key)
                self.dashboard_note(0, f"↻ {self.work_label(key)}: 대화 목록 다시 읽음 ({n}개)")
                self._dashboard_at = 0.0
            elif action == "todo_add" and req.get("text"):
                item = work_board.add_todo(self.cfg.setdefault("todo_items", {}), req["text"], req.get("group", ""))
                self.save()
                self.dashboard_note(0, f"📋 할 일 더함 — {item['text'][:60]}")
            elif action == "todo_set" and req.get("id"):
                if work_board.set_state(self.cfg.setdefault("todo_items", {}), req["id"], req.get("state", "")):
                    self.save()
            elif action == "todo_adopt" and key in self.profile_info and req.get("url"):   # 등록 안 된 대화 → 작업(ISSUE-071)
                items = self.cfg.setdefault("todo_items", {})
                if not work_board.task_of_url(items, req["url"]):
                    work_board.add_todo(items, req.get("title") or "(제목 없음)", self.group_of_key(key) or "")
                    tid = list(items)[-1]
                    work_board.set_state(items, tid, "doing", sid=self.sid(key))
                    work_board.link_chat(items, tid, self.sid(key), req["url"])
                    self.save()
                    self.dashboard_note(0, f"🗂 작업으로 등록 — {req.get('title') or req['url']}")
            elif action == "todo_assign" and req.get("id"):
                self.assign_todo(req["id"], hwnd, req.get("mode", "new"))
            elif action == "spent_schedule":
                self.dashboard_note(0, self.set_spent_schedule(req.get("time", "")))
            elif action == "auto_close":
                self.auto_close_box.setChecked(bool(req.get("on")))   # toggled → save(공유 설정)
                self.dashboard_note(0, "⏸ 일시 중지 창 자동 닫기 " + ("켬 — 토큰 끝난 창은 1분 뒤 기록하고 닫습니다" if req.get("on") else "끔"))
            elif action == "resume_all":
                n = self.resume_spent(confirm=False)
                self.dashboard_note(0, f"▶ 소진된 {n}개를 이어서 — 닫힌 것은 창이 차례로 뜹니다" if n else "▶ 풀린 소진 계정이 없습니다")
                self._dashboard_at = 0.0
            elif action == "one_by_one":
                n = self.start_one_by_one(confirm=False)
                self.dashboard_note(0, f"▶ 하나씩 이어서 시작 ({n}개)" if n else "▶ 풀린 소진 계정이 없습니다")
                self._dashboard_at = 0.0
            elif action == "stop_one_by_one":
                self.stop_one_by_one()
                self.dashboard_note(0, "⏹ 하나씩 이어서를 멈췄습니다")
                self._dashboard_at = 0.0
            elif action == "reply" and hwnd in self.windows and req.get("text") and req.get("url"):
                self.dashboard_note(hwnd, f"✉ {self.label(hwnd)}: 답 보내기 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작", done=False)
                self.when_idle(hwnd, lambda h=hwnd, t=req["text"], u=req["url"], f=_req_files(req): self.reply_from_dashboard(h, t, u, f))
            elif action == "run_cmd" and req.get("cmd"):
                QTimer.singleShot(0, lambda h=hwnd, c=req["cmd"]: self.run_command_from_dashboard(h, c))
            elif action == "new_chat" and hwnd in self.windows and req.get("text"):   # 작업반장 — 새 대화로 맡기기(ISSUE-094)
                group = self.group_of_key(self.windows[hwnd]["key"]) or ""
                project = req.get("project")
                explicit_ambiguous = False
                sid = self.sid(self.windows[hwnd]["key"])
                why = ""
                if project:   # 총괄이 지정한 프로젝트가 그룹 고정보다 먼저(ISSUE-110 '보고서 작성')
                    _picked, why = find_saved_project(
                        self.cfg.get("project_ids", {}).get(sid, {}), project)
                    explicit_ambiguous = not _picked and ("여럿" in why or "여러" in why)
                else:
                    project, why = self.assign_project_of(hwnd, group)
                if explicit_ambiguous or not project:
                    note = f"📌 새 대화 건너뜀 — {why}"
                    self.dashboard_note(hwnd, note)
                    automation_log("새 대화 건너뜀", [f"{self.label(hwnd)} — {why}"])
                    continue
                title = req.get("title") or " ".join(req["text"].split())[:40]
                self.dashboard_note(hwnd, f"📌 {self.label(hwnd)}: 새 대화로 맡기기 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작",
                                    done=False)
                self.when_idle(hwnd, lambda h=hwnd, g=group, t=title, m=req["text"], p=project, f=_req_files(req):
                               self.run_assign(h, g, t, t, m, True, project=p, files=f))
            elif action in ("reply", "run_cmd", "new_chat"):
                self.dashboard_note(hwnd, f"{action}: 그 창이 지금 목록에 없습니다(닫혔거나 번호가 바뀜)")
            elif action == "suggest" and hwnd in self.windows:
                self.request_title_suggestion(hwnd)
                self._dashboard_at = 0.0
            elif action == "dismiss":
                self.title_suggestions.pop(hwnd, None)
                self._dashboard_at = 0.0
            elif action == "assign" and req.get("group") and req.get("item"):
                self.showNormal()
                self.raise_()
                self.activateWindow()   # 창을 고르고 메시지를 넣으므로 매니저 창에서 확인
                QTimer.singleShot(0, lambda g=req["group"], i=req["item"]: self.assign_item(g, i))
            elif action == "recommend" and hwnd in self.windows:
                self.showNormal()
                self.raise_()
                self.activateWindow()   # 메시지를 실제로 보내므로 매니저 창에서 한 번 더 확인
                QTimer.singleShot(0, lambda h=hwnd: self.run_recommended(targets=[h]))
            elif action == "move_group" and req.get("group"):
                target_key = key if key in self.profile_info else self.local_key(key)
                if not target_key:
                    try:
                        fresh = load_profiles()
                    except Exception:
                        fresh = {}
                    fresh_sids = {info["sid"]: k for k, info in fresh.items()}
                    cand = key if key in fresh else fresh_sids.get(key)
                    if cand:
                        for k, info in fresh.items():
                            self.profile_info.setdefault(k, info)
                        self.profiles = {k: info["name"] for k, info in self.profile_info.items()}
                        self.aumids = aumid_table(self.profile_info)
                        self.key_of_sid = {info["sid"]: k for k, info in self.profile_info.items()}
                        self.rebuild_tree()
                        target_key = cand
                if target_key and target_key in self.profile_info and not self.is_memo(target_key):
                    self.move_profiles_to_group([target_key], req["group"])
                    self.dashboard_note(0, f"📁 {self.work_label(target_key)}: '{req['group']}' 그룹으로 옮김")
                    self._dashboard_at = 0.0
                else:
                    self.dashboard_note(0, f"move_group: 프로필을 찾지 못했습니다 ({key})")
            elif action == "pin_group_project" and req.get("sid") and req.get("title"):
                sid = req["sid"]
                key = self.key_of_sid.get(sid)
                group = self.group_of(key) if key else None
                projects = self.cfg.get("project_ids", {}).get(sid, {})
                picked, why = find_saved_project(projects, req["title"])
                if not key or not group:
                    note = f"그룹 프로젝트 고정 실패 — 계정의 현재 그룹을 찾지 못함 ({sid})"
                elif not picked:
                    note = f"그룹 프로젝트 고정 실패 — {why}"
                else:
                    self.pin_group_project(sid, group, picked[0], picked[1])
                    note = f"📌 {self.profiles.get(key, key)} / {group}: '{picked[0]}' 프로젝트 고정"
                automation_log("현황판 그룹 프로젝트 고정", [note])
                self.dashboard_note(0, note)
            elif action == "problem_report":
                self.dashboard_note(0, "문제 신고 묶음을 만드는 중입니다… (ISSUE-151)", done=False)
                self.make_problem_report(note=str(req.get("note") or ""), ask=False)

    def dashboard_note(self, hwnd: int, text: str, done: bool = True) -> None:
        """현황판 단추 처리 결과를 남긴다(최근 20개, 메모리에만). 트레이 알림을 못 보는 Claude Code 도 state 로 확인."""
        self._dashboard_seq += 1
        self.dashboard_log = (self.dashboard_log + [{"seq": self._dashboard_seq, "at": datetime.now().strftime("%H:%M:%S"),
                                                      "hwnd": hwnd, "text": text, "done": done}])[-20:]
        self._dashboard_at = 0.0

    def when_idle(self, hwnd: int, fn, tries: int = 0, idle_seconds: int = TYPING_IDLE) -> None:
        """사용자가 키보드·마우스를 TYPING_IDLE 초 안 쓰면 fn() (화면 스레드에서 1초마다 확인, 최대 60초)."""
        if hwnd not in self.windows:
            self.dashboard_note(hwnd, "그 창이 닫혀 하지 않았습니다")
            automation_log("유휴 대기 건너뜀", [f"hwnd={hwnd} — 창 닫힘"])
        elif user_idle_seconds() >= idle_seconds:
            fn()
        elif tries < 60:
            QTimer.singleShot(1000, lambda: self.when_idle(hwnd, fn, tries + 1, idle_seconds))
        else:
            label = self.label(hwnd)
            self.dashboard_note(hwnd, f"{label}: 1분 동안 계속 사용 중이라 하지 않았습니다 — 다시 눌러 주세요")
            automation_log("유휴 대기 건너뜀", [f"{label} — 1분 동안 사용 중"])

    def enter_chat_from_dashboard(self, hwnd: int) -> None:
        """현황판 [최근 대화로]: 그 창 하나를 프로젝트 대화 목록 맨 위(가장 최근) 대화로. 다른 탭은 닫지 않는다.
        지금 탭이 claude.ai 가 아니면(현황판을 그 창에 띄운 경우 등) Claude 탭으로 바꿔 하고 원래 탭으로 되돌린다."""
        result = {}

        def go():
            self.enter_project_chat("top", targets=[hwnd], project_name="", allow_foreground_targets=True)
            result["url"] = page_url(hwnd) or ""
            return True, ""
        try:
            ok, err = run_in_claude_tab(hwnd, go, need=("claude.ai",))
        except Exception as exc:   # 화면 자동화 실패는 결과 줄로만
            ok, err = False, type(exc).__name__
        if not ok:
            self.dashboard_note(hwnd, f"↪ {self.label(hwnd)}: 들어가지 못했습니다 — {err}")
            return
        self.dashboard_note(hwnd, f"↪ {self.label(hwnd)}: " + ("대화로 들어갔습니다" if "/chat/" in result.get("url", "")
                                                               else "대화 화면이 아닙니다 — 창을 직접 확인해 주세요"))

    # ───── 맡기기 (ISSUE-048): 맡김표 ❗ 항목 → 빈 창의 프로젝트 새 대화 → 첫 메시지 → 대화 이름 ─────
    def task_rows(self, rows: list[dict], groups: list[dict], items: dict) -> list[dict]:
        """작업 기준 현황(ISSUE-071): 할 일 줄마다 지금 맡은 작업자 카드의 상태·상태 줄(그 작업 대화일 때)을 붙인다."""
        by_sid = {self.sid(c["key"]): c for g in groups for c in g["cards"]}
        status = self.cfg.get("work_status", {})
        for r in rows:
            item = items.get(r["id"]) or {}
            urls = {c.get("url") for c in item.get("chats") or [] if isinstance(c, dict)}
            card = by_sid.get(item.get("sid", "")) if r["state"] == "doing" else None
            ws = status.get(item.get("sid", "")) if card else None
            mine = isinstance(ws, dict) and (not ws.get("url") or ws.get("url") in urls)
            on_task = bool(card and card.get("chat_url") and card["chat_url"] in urls)
            r.update(kind=(card or {}).get("kind", ""), kind_note=(card or {}).get("kind_note", ""),
                     key=(card or {}).get("key", ""), hwnd=(card or {}).get("hwnd", 0), open=bool((card or {}).get("open")),
                     news=(ws.get("done", "") if mine else ((card or {}).get("work") or {}).get("guess", "") if on_task else ""),
                     next=ws.get("next", "") if mine else "", blocked=ws.get("blocked", "") if mine else "",
                     doing=ws.get("doing", "") if mine else "", own=bool(mine),
                     at=str(ws.get("at", ""))[5:16].replace("T", " ") if mine else "",
                     elsewhere=bool(card and card.get("open") and card.get("chat_url") and urls and not on_task),
                     chat_url=card["chat_url"] if on_task else "", can_reply=bool(on_task and card.get("can_reply")))
        return rows

    def unlinked_chats(self, groups: list[dict], items: dict) -> list[dict]:
        """열린 대화 중 어느 작업에도 안 묶인 것(ISSUE-071) — [작업으로 등록]."""
        out = []
        for g in groups:
            for c in g["cards"]:
                url = extract_chat_url(c.get("chat_url") or "")
                if url and not work_board.task_of_url(items, url):
                    out.append({"key": c["key"], "hwnd": c["hwnd"], "name": c.get("worker") or c["name"], "group": g["name"],
                                "title": c.get("chat_title") or "", "url": url, "kind": c.get("kind", "")})
        return out

    def assign_todo(self, tid: str, hwnd: int, mode: str) -> None:
        """할 일을 그 창에 맡긴다(ISSUE-069): mode new = 그룹 프로젝트에 새 대화(맡기기와 같은 길), here = 지금 대화에 보냄.
        글 끝에 상태 줄 부탁을 붙인다. 사람이 키보드·마우스를 안 쓸 때 시작."""
        item = self.cfg.get("todo_items", {}).get(tid)
        if not isinstance(item, dict) or hwnd not in self.windows:
            self.dashboard_note(0, "📋 맡기지 못함 — 그 할 일이나 창이 없습니다(닫혔거나 번호가 바뀜)")
            return
        key = self.windows[hwnd]["key"]
        handoff = ""
        if item.get("state") == "doing" and item.get("sid") and item["sid"] != self.sid(key):   # 다른 계정이 이어받음(소진 등)
            ws = self.cfg.get("work_status", {}).get(item["sid"]) or {}
            handoff = (f"\n\n(다른 작업자가 하던 일을 이어받습니다 — 앞 작업자 상태: 끝낸 것 {ws.get('done') or '모름'}"
                       f" / 다음 {ws.get('next') or '모름'}" + (f" / 앞 대화 {item['chats'][-1]['url']}" if item.get("chats") else "")
                       + ". 저장소·작업표가 있으면 거기서 이어서.)")
        message = f"{item['text']}{handoff}\n\n{work_board.STATUS_HINT}"
        url = self.windows[hwnd].get("chat_url") or ""
        if mode == "here" and not url:
            self.dashboard_note(hwnd, f"📋 {self.label(hwnd)}: 지금 대화가 없어 새 대화로 맡깁니다")
            mode = "new"
        work_board.set_state(self.cfg["todo_items"], tid, "doing", sid=self.sid(key))
        if mode == "here":
            work_board.link_chat(self.cfg["todo_items"], tid, self.sid(key), extract_chat_url(url) or url)
        else:
            item["await"] = {"hwnd": hwnd, "before": extract_chat_url(url) or ""}   # 새 대화 주소가 생기면 묶음
        self.save()
        automation_log("할 일 맡김", [f"{self.label(hwnd)} — {item['text'][:80]} ({'지금 대화' if mode == 'here' else '새 대화'})"])
        self.dashboard_note(hwnd, f"📋 {self.label(hwnd)}: '{item['text'][:40]}' 맡김 — 키보드·마우스를 {TYPING_IDLE}초 안 쓰면 시작",
                            done=False)
        if mode == "here":
            self.when_idle(hwnd, lambda h=hwnd, t=message, u=url: self.reply_from_dashboard(h, t, u))
        else:
            group = item.get("group") or self.group_of_key(key) or ""
            self.when_idle(hwnd, lambda h=hwnd, g=group, t=item["text"]: self.run_assign(h, g, t[:40], t[:100], message, True))

    def assign_windows(self, group: str, group_keys: set[str] | None = None) -> list[dict]:
        """그룹의 열린 claude 창들을 맡길 만한 순서로(item_links.assign_candidates)."""
        wins = []
        for hwnd, st in self.windows.items():
            key = st.get("key")
            in_group = (key in group_keys) if group_keys is not None else (self.group_of_key(key) == group)
            if not (st.get("folder") and key and in_group) or self.is_claude_excluded(key):
                continue
            reply = self.replies.get(hwnd) or {}
            entry = self.chat_items.get(st.get("chat_url") or "") or {}
            title = win_title(hwnd)
            wins.append({"hwnd": hwnd, "key": key, "name": self.label(hwnd), "status": reply.get("status", ""),
                         "rec": self.recommend_action(hwnd)[0], "items": list(entry.get("keys") or []),
                         "title": chat_title_from_window(title) if st.get("chat_url") and is_claude_title(title) else "",
                         "paused": bool(self.is_hard_pause(key) or (self.pause_of(key) and self.pause_of(key) > datetime.now()))})
        return item_links.assign_candidates(wins)

    @staticmethod
    def _idle_ts(value) -> float:
        if isinstance(value, (int, float)):
            return float(value)
        if not value:
            return 0.0
        try:
            return datetime.fromisoformat(str(value)).timestamp()
        except (TypeError, ValueError):
            return 0.0

    def _idle_experience_score(self, key: str, hwnds: list[int], item_key: str, title: str) -> tuple[int, int, int]:
        """작업 번호·제목 낱말이 최근 대화 제목에 들었는지 (없음=1/있음=0, -번호일치, -낱말일치)."""
        key_low = item_key.strip().lower()
        words = [w.lower() for w in re.findall(r"[0-9A-Za-z가-힣_-]{2,}", f"{item_key} {title}")]
        tokens = list(dict.fromkeys(([key_low] if key_low else []) + words))
        if not tokens:
            return (1, 0, 0)
        sid = self.sid(key)
        titles: list[str] = []
        for r in getattr(self, "recent_chats", {}).get(key) or []:
            if isinstance(r, dict) and r.get("title"):
                titles.append(str(r["title"]))
        for rec in (self.cfg.get("chat_history", {}).get(sid) or {}).values():
            if isinstance(rec, dict) and rec.get("title"):
                titles.append(str(rec["title"]))
        work_rec = getattr(self, "work_chats_records", {}).get(sid) or {}
        if isinstance(work_rec, dict) and work_rec.get("title"):
            titles.append(str(work_rec["title"]))
        for h in hwnds:
            wt = win_title(h)
            if is_claude_title(wt):
                ct = chat_title_from_window(wt)
                if ct:
                    titles.append(ct)
            elif wt:
                titles.append(wt)
        blob = " ".join(titles).lower()
        key_hit = 1 if key_low and key_low in blob else 0
        word_hits = sum(1 for tok in tokens if tok in blob)
        return (0 if (key_hit or word_hits) else 1, -key_hit, -word_hits)

    def _idle_last_activity(self, key: str, hwnds: list[int]) -> float:
        """계정의 마지막 활동 시각(epoch 초). 기록 없으면 0.0(가장 오래 쉼)."""
        sid = self.sid(key)
        stamps: list[float] = []
        work_rec = getattr(self, "work_chats_records", {}).get(sid) or {}
        if isinstance(work_rec, dict):
            stamps.append(self._idle_ts(work_rec.get("active_at")))
        for rec in (self.cfg.get("chat_history", {}).get(sid) or {}).values():
            if isinstance(rec, dict):
                stamps.append(self._idle_ts(rec.get("seen")))
        closed = (self.cfg.get("closed_states") or {}).get(sid) or {}
        if isinstance(closed, dict):
            stamps.append(self._idle_ts(closed.get("at")))
        for h in hwnds:
            rep = self.replies.get(h) or {}
            stamps.append(self._idle_ts(rep.get("seen")))
            stamps.append(self._idle_ts(rep.get("still_since")))
        return max(stamps, default=0.0)

    def idle_accounts(self, group: str, item_key: str = "", title: str = "") -> list[dict]:
        """그 그룹에서 지금 할 일 없는 계정 목록(추천 순, ISSUE-142).
        일시 중지·사용량 대기·질문으로 끝난 창(❓)·답하는 중은 빼고, 열린 끝남 > 닫힘, 경험 낱말 우선, 오래 쉰 순."""
        now_dt = datetime.now()
        rows: list[tuple[tuple, dict]] = []
        for idx, key in enumerate(self.group_profile_keys(group)):
            if not key or self.is_memo(key) or self.is_claude_excluded(key):
                continue
            if self.is_hard_pause(key):
                continue
            resume = self.pause_of(key)
            if resume and resume > now_dt:
                continue
            hwnds = prioritize_claude_hwnds([h for h, st in self.windows.items() if st.get("key") == key])
            open_ = bool(hwnds)
            if open_:
                rec, _ = self.key_recommend(key)
                statuses = {(self.replies.get(h) or {}).get("status", "") for h in hwnds}
                if rec in ("wait", "look") or (statuses & {"답하는 중", "보낸 뒤 대기", "일시 중지", "내 답 필요"}):
                    continue
                hwnd = hwnds[0]
                # 'new' = 일이 끝남(일지·ISSUE-141 끝맺음), 'continue' = 답이 멈춰 기다림 — 하던 일이 남았을 수 있어 뒤로
                done_rank = 0 if rec == "new" else 1
                why = "끝남 — 새 대화로" if rec == "new" else "멈춰 기다림 — 하던 일 남았는지 확인"
            else:
                hwnd = 0
                done_rank = 2
                why = "창 닫힘 — 열어서"
            name = self.worker_name(key) or self.profiles.get(key, key).partition(" (")[0] or key
            exp = self._idle_experience_score(key, hwnds, item_key, title)
            last_ts = self._idle_last_activity(key, hwnds)
            sort_key = (done_rank, *exp, last_ts, idx)
            rows.append((sort_key, {"key": key, "name": name, "open": open_, "hwnd": hwnd, "why": why}))
        rows.sort(key=lambda pair: pair[0])
        return [item for _sort, item in rows]

    def pick_and_assign(self, group: str) -> None:
        """그룹 우클릭 '맡김표 항목 맡기기…': 항목을 고르면 assign_item(현황판 없이도). ❗ 항목이 위."""
        items = item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, []))
        state = {r["key"]: r["flag"] for r in item_links.rows(items, self.chat_items, group, None)}
        keys = sorted((i["key"] for i in items), key=lambda k: state.get(k) != "none")
        labels = [("❗ " if state.get(k) == "none" else "   ") + k for k in keys]
        choice, ok = QInputDialog.getItem(self, "맡기기", "맡길 항목(❗ = 아직 아무 대화도 안 맡음, 저장소 작업표는 현황판에서):",
                                          labels, 0, False)
        if ok and choice:
            self.assign_item(group, keys[labels.index(choice)])

    def _pending_assign_busy(self, group: str, item_key: str) -> list[int]:
        return [h for h, p in self.pending_assign.items() if p["item"] == item_key and p["group"] == group]

    def _confirm_assign_if_busy(self, group: str, item_key: str) -> bool:
        busy = self._pending_assign_busy(group, item_key)
        if busy and QMessageBox.question(self, "맡기기", f"'{item_key}' 은(는) 방금 {self.label(busy[0])} 에 맡기는 중입니다. 또 맡길까요?") \
                != QMessageBox.StandardButton.Yes:
            return False
        return True

    def assign_item(self, group: str, item_key: str, fallback_item: dict | None = None,
                    target_hwnd: int | None = None, confirm_busy: bool = True) -> None:
        items = {i["key"]: i for i in item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, []))}
        item = items.get(item_key) or fallback_item
        if not item:
            QMessageBox.information(self, "맡기기", f"'{group}' 맡김표에 '{item_key}' 항목이 없습니다.")
            return
        if confirm_busy and not self._confirm_assign_if_busy(group, item_key):
            return
        if target_hwnd is not None:
            if target_hwnd not in self.windows:
                QMessageBox.information(self, "맡기기", "고른 창이 닫혔습니다.")
                return
            cands = [c for c in self.assign_windows(group) if c["hwnd"] == target_hwnd]
            if not cands:
                cands = [{"hwnd": target_hwnd, "name": self.label(target_hwnd), "why": "끝남 — 새 대화로", "title": ""}]
        else:
            cands = self.assign_windows(group)
            if not cands:
                QMessageBox.information(self, "맡기기", f"'{group}' 그룹에 맡길 수 있는 열린 창이 없습니다\n"
                                        "(답하는 중·일시 중지 창은 뺍니다). 그룹 창을 먼저 열어 주세요.")
                return
        tpl = self.cfg.setdefault("group_assign", {}).get(group, {})
        dlg = AssignDialog(self, group, item, cands, tpl.get("name") or item_links.ASSIGN_NAME,
                           tpl.get("message") or item_links.ASSIGN_MESSAGE, bool(tpl.get("send")))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        hwnd = dlg.windows.currentData()
        title = " ".join(dlg.name.text().split())[:100]
        message = dlg.message.toPlainText().strip()
        send = dlg.send.isChecked()
        if not message or hwnd not in self.windows:
            QMessageBox.information(self, "맡기기", "첫 메시지가 비었거나 그 창이 닫혔습니다.")
            return
        saved = {**tpl, "send": send}
        if dlg.keep.isChecked():
            saved.update(name=dlg.template(title), message=dlg.template(message))
        if saved != tpl:
            self.cfg["group_assign"][group] = saved
            self.save()
        self.run_assign(hwnd, group, item_key, title, message, send)

    def assign_project_of(self, hwnd: int, group: str) -> tuple[str | None, str]:
        """new_chat 대상: 그룹 고정 → 그룹 이름 → 유일한 저장 프로젝트. 모호하면 이유를 돌려준다."""
        st = self.windows.get(hwnd)
        if not st:
            return None, "창 프로필을 찾지 못함"
        sid = self.sid(st["key"])
        pinned = self.group_project_of(sid, group)
        if pinned:
            return pinned[1], ""
        name = clean_project_title(self.cfg.get("group_prompts", {}).get(group, {}).get("project_name", ""))
        saved_map = self.cfg.get("project_ids", {}).get(sid, {})
        saved, why = find_saved_project(saved_map, name)
        if saved:
            return saved[0], ""
        if "여럿" in why or "여러" in why:
            return None, why
        # 그룹 이름이 그 계정에 없으면 그 계정이 일하던 프로젝트(ISSUE-095)
        return chat_watch.work_project(self.cfg.get("chat_history", {}).get(sid), self.cfg.get("last_chat_urls", {}).get(sid),
                                       name, list(saved_map)) or name, ""

    def run_assign(self, hwnd: int, group: str, item_key: str, title: str, message: str, send: bool,
                   project: str | None = None, files: list[str] | None = None) -> None:
        """그 창을 그룹 프로젝트 페이지로 → 입력칸에 첫 메시지(send 면 보냄). 대화 주소가 생기면 check_pending_assign 이 이름을 바꾼다.
        project 를 주면 그룹 프로젝트 이름 대신 그 프로젝트로(작업반장 new_chat, ISSUE-095)."""
        label = self.label(hwnd)
        self._last_assign_ok = None
        self._last_assign_error = ""
        self._last_assign_logged = False
        if project is not None:
            pname = clean_project_title(project)
        else:
            pname, project_why = self.assign_project_of(hwnd, group)
            if pname is None:
                self._last_assign_ok = False
                self._last_assign_error = f"{project_why} · 글은 안 넣음"
                self._last_assign_logged = True
                self.dashboard_note(hwnd, f"새 대화 건너뜀 — {project_why}")
                automation_log("새 대화 건너뜀", [f"{self.label(hwnd)} — {project_why}"])
                return
        before = self.windows[hwnd].get("chat_url") or ""   # 맡기기 전에 보던 대화 — 새 대화로 잘못 잡지 않게
        old_clip = get_clipboard()
        progress = self.progress(f"{label}: 새 대화 열고 첫 메시지 넣는 중…", 1)
        why = ""
        try:
            self.pump(progress, 0)
            url, why = self.reach_project(hwnd, pname, {}, force_list=not bool(pname), group=group)
            if not url and "글은 안 넣음" not in why:   # 입력칸 전에 멈춤 — 작업반장이 같은 초안을 다시 보낼 수 있게(ISSUE-108)
                why += " · 글은 안 넣음"
            if url:
                hit = find_input(hwnd)
                for _ in range(16):   # 프로젝트 페이지가 늦게 뜨면 입력칸이 아직 없다 — 8초까지 기다림(ISSUE-096)
                    if hit:
                        break
                    dismiss_popups(hwnd)
                    time.sleep(0.5)
                    hit = find_input(hwnd)
                if not hit:
                    why = f"프로젝트 입력칸을 못 찾음({(page_url(hwnd) or '')[:60]})"
                elif not type_and_send(hwnd, hit[0], message, send=send, files=files):
                    why = "프로젝트 입력칸에 글을 못 넣음" + (" (파일 첨부 — automation.log '파일 첨부')" if files else "")
        except Exception as exc:   # 화면 자동화 실패는 알림으로만
            why = f"오류 {type(exc).__name__}"
        finally:
            progress.close()
            time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
        automation_log("맡기기", [f"{'실패' if why else '성공'} {label} — {item_key}" + (f" · 파일 {len(files)}개" if files else "")
                                + (f" ({why})" if why else "")])
        self._last_assign_logged = True
        if why:
            self._last_assign_ok = False
            self._last_assign_error = why
            self.notify(f"📌 {label}", f"'{item_key}' 을(를) 맡기지 못했습니다: {why}")
            self.dashboard_note(hwnd, f"📌 {label}: '{item_key}' 맡기지 못함 — {why}")
            return
        self._last_assign_ok = True
        self._last_assign_error = ""
        if send:
            self.set_work_chat(hwnd)
        self.pending_assign[hwnd] = {"item": item_key, "group": group, "title": title, "sent": send,
                                     "until": time.time() + (15 if send else 60) * 60, "url": "", "seen": 0.0,
                                     "tries": 0, "busy": 0.0, "before": before}
        if send:
            note = f"'{item_key}' 첫 메시지를 보냈습니다 — 답이 시작되면 대화 이름을 '{title}'(으)로 바꿉니다."
        else:
            activate(hwnd)   # 첨부하고 보낼 수 있게 그 창을 앞에 둔다
            note = f"'{item_key}' 첫 메시지를 넣어 두었습니다 — 파일을 첨부하고 직접 보내 주세요(1시간 안에 보내면 이름 '{title}')."
        self.notify(f"📌 {label}", note)
        self.dashboard_note(hwnd, f"📌 {label}: {note}")

    def check_pending_assign(self, hwnd: int) -> None:
        """맡긴 창에 대화 주소가 생기면 그 대화를 항목에 묶고(chat_items), 답이 시작된 뒤 이름을 바꾼다.
        claude.ai 가 첫 답 뒤 제목을 스스로 지어 덮을 수 있어, 이름이 다르면 3번까지 다시 바꾼다."""
        p = self.pending_assign.get(hwnd)
        st = self.windows.get(hwnd)
        now = time.time()
        if not p or not st or now - p["busy"] < 90:   # 이름 바꾸기를 기다리는 중(손 안 쓸 때까지 최대 1분)
            if p and not st:
                self.pending_assign.pop(hwnd, None)
            return
        url = st.get("chat_url") or ""
        if not p["url"]:
            if now > p["until"]:
                self.pending_assign.pop(hwnd, None)
                self.dashboard_note(hwnd, f"📌 {self.label(hwnd)}: '{p['item']}' 대화가 시작되지 않아 기다리기를 그만둠")
                return
            if not url or url == p.get("before"):   # 아직 새 대화가 아님(읽기가 옮기기 전 화면일 수 있음)
                return
            p.update(url=url, seen=now, until=now + 10 * 60)
            entry = {"keys": [p["item"]], "how": "맡기기", "status": "", "title": p["title"], "group": p["group"],
                     "name": self.profiles.get(st["key"], st["key"]).partition(" (")[0]}
            if item_links.remember(self.chat_items, url, entry):
                self.save_chat_items()
            al_info = p.get("assign_line")
            if isinstance(al_info, dict) and not al_info.get("confirmed"):
                al_info["confirmed"] = True
                al_name = str(al_info.get("name") or entry.get("name") or "")
                self._confirm_assign_line(al_name, float(al_info.get("started_at", now)), now)
                tid = str(al_info.get("todo_id") or "")
                if tid and isinstance(self.cfg.get("todo_items"), dict) and tid in self.cfg["todo_items"]:
                    work_board.link_chat(self.cfg["todo_items"], tid, self.sid(st["key"]), extract_chat_url(url) or url)
                    self.save()
        elif url and url != p["url"]:   # 다른 대화로 옮겨 갔으면 그만
            self.pending_assign.pop(hwnd, None)
            return
        title = win_title(hwnd)
        current = chat_title_from_window(title) if is_claude_title(title) else ""
        if p["tries"] and current == p["title"]:
            if now - p["seen"] > 3 * 60:   # 바꾼 이름이 3분 넘게 그대로면 끝
                self.pending_assign.pop(hwnd, None)
            return
        status = (self.replies.get(hwnd) or {}).get("status", "")
        if p["tries"] >= 3 or now > p["until"]:
            self.pending_assign.pop(hwnd, None)
            if current != p["title"]:
                self.dashboard_note(hwnd, f"📌 {self.label(hwnd)}: 대화 이름을 '{p['title']}'(으)로 맞추지 못함 — 카드 ✎ 로 바꿔 주세요")
            return
        if status in ("답하는 중", "보낸 뒤 대기") and now - p["seen"] < 90:
            return   # 첫 답이 나오는 중 — claude.ai 가 제목을 지은 뒤에 바꿔야 덮이지 않는다
        p["busy"] = now
        p["tries"] += 1

        def go(h=hwnd, t=p["title"]):
            try:
                self.rename_chat_from_dashboard(h, t)
            finally:
                if h in self.pending_assign:
                    self.pending_assign[h].update(busy=0.0, seen=time.time())
        self.when_idle(hwnd, go)

    def save_chat_items(self) -> None:
        try:
            CHAT_ITEMS.parent.mkdir(parents=True, exist_ok=True)
            CHAT_ITEMS.write_text(json.dumps(self.chat_items, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
        self._dashboard_at = 0.0

    @staticmethod
    def open_chat_in_tab(hwnd: int, url: str) -> tuple[bool, str]:
        """지금 탭을 그 대화로(이미 그 대화면 그대로). 주소창에 붙여넣기라 클립보드는 되돌린다."""
        if extract_chat_url(page_url(hwnd)) == url:
            return True, ""
        old_clip = get_clipboard()
        try:
            ok = navigate(hwnd, url, ready=lambda: extract_chat_url(page_url(hwnd)) == url and find_input(hwnd) is not None)
        finally:
            if old_clip is not None:
                set_clipboard(old_clip)
        if not ok:
            return False, "그 대화로 가지 못함"
        time.sleep(1.5)   # 머리글 단추가 다 뜨도록
        return True, ""

    def goto_chat_from_dashboard(self, hwnd: int, url: str) -> None:
        """현황판 카드 대화 목록 [가기](ISSUE-049): 그 창을 그 대화로. 지금 탭이 Claude 가 아니면 Claude 탭에서."""
        try:
            ok, err = run_in_claude_tab(hwnd, lambda: self.open_chat_in_tab(hwnd, url), need=("claude.ai",))
        except Exception as exc:
            ok, err = False, type(exc).__name__
        self.dashboard_note(hwnd, f"↪ {self.label(hwnd)}: " + ("그 대화로 갔습니다" if ok else f"가지 못했습니다 — {err}"))

    def rename_chat_from_dashboard(self, hwnd: int, title: str, url: str = "", *, automatic: bool = False, manual: bool = False) -> None:
        """현황판에서 고친 대화 이름을 claude.ai 에도 적용하고, 계정별 대화 목록 이름도 맞춘다(ISSUE-036).
        url 이 있으면(카드 대화 목록의 다른 대화, ISSUE-049) 먼저 그 대화로 가서 바꾼다 — 창은 그 대화에 남는다."""
        chat_url = {}

        def do():
            if url:
                moved, why = self.open_chat_in_tab(hwnd, url)
                if not moved:
                    return False, why
            chat_url["u"] = page_url(hwnd)
            return rename_claude_chat(hwnd, title)
        try:   # 지금 탭이 대화가 아니면 Claude 대화 탭으로 잠깐 바꿔서(ISSUE-042)
            ok, err = run_in_claude_tab(hwnd, do, need=("claude.ai",) if url else ("claude.ai/chat/",))
        except Exception as exc:
            ok, err = False, type(exc).__name__
        if ok:
            self.rename_saved_chat(self.windows.get(hwnd, {}).get("key"), chat_url.get("u"), title)
            if automatic and chat_url.get("u"):
                u = extract_chat_url(chat_url["u"]) or chat_url["u"]
                self.__dict__.setdefault("_auto_title_set", {})[u] = title
                ref_sig = " · ".join(latest_work_refs(title))
                if _title_has_done(title):
                    self.cfg.setdefault("auto_title_done", {})[u] = f"{ref_sig} ✅".strip()
                    confirm_signal(141, f"끝난 계정 제목 ✅ 붙임: {ref_sig or title[:24]}", cooldown=0)
                elif ref_sig:
                    self.cfg.setdefault("auto_title_done", {})[u] = ref_sig
                else:
                    self.cfg.setdefault("auto_title_done", {})[u] = True
                confirm_signal(130, f"대화 제목 자동 변경: {ref_sig or '표시'} (길이 {len(title)})")
                automation_log("자동 제목 변경", [f"성공 {self.label(hwnd)} → {title}"])
            if manual and (chat_url.get("u") or url):
                u = extract_chat_url(chat_url.get("u") or url) or (chat_url.get("u") or url)
                self.cfg.setdefault("manual_title_chats", {})[u] = True
            if automatic or manual:
                self.save()
            self.title_suggestions.pop(hwnd, None)
            self.notify(f"✎ {self.label(hwnd)}", f"대화 이름을 '{title}'(으)로 바꿨습니다.")
            self.dashboard_note(hwnd, f"✎ {self.label(hwnd)}: '{title}'(으)로 바꿨습니다")
        else:
            if automatic:
                automation_log("자동 제목 변경", [f"실패 {self.label(hwnd)} → {title} ({err})"])
            self.notify(f"✎ {self.label(hwnd)}", f"대화 이름을 바꾸지 못했습니다: {err}")
            self.dashboard_note(hwnd, f"✎ {self.label(hwnd)}: 바꾸지 못했습니다 — {err}")
        if self.dashboard and self.dashboard.running:
            self._dashboard_at = 0.0   # 다음 감시 때 바로 새 이름으로

    def run_recommended(self, *_, targets: list[int] | None = None, only_actions: tuple[str, ...] = ("continue", "new")):
        """추천 행동 실행: '이어서' 창은 ② 계속, '새로' 창은 ① 새 채팅으로 한 번에. '판단'·'기다림'은 건드리지 않음."""
        windows, scope = self.target_windows(targets)
        windows = [h for h in windows if self.windows[h]["folder"]]
        plan = {h: self.recommend_action(h) for h in windows}
        cont = [h for h in windows if plan[h][0] == "continue" and "continue" in only_actions]
        new = [h for h in windows if plan[h][0] == "new" and "new" in only_actions]
        skipped_new = [h for h in windows if plan[h][0] == "new" and "new" not in only_actions]
        look = [h for h in windows if plan[h][0] == "look"]
        wait = [h for h in windows if plan[h][0] == "wait"]
        unknown = [h for h in windows if not plan[h][0]]
        who = lambda h: self.worker_name(self.windows[h]["key"]) or self.label(h)
        skipped = (f"새로 {len(skipped_new)}" if skipped_new else "",
                   f"판단 {len(look)}(직접 보거나 ③ 추천대로)" if look else "",
                   f"기다림 {len(wait)}" if wait else "", f"아직 모름 {len(unknown)}" if unknown else "")
        skipped_text = " · ".join(t for t in skipped if t)
        title = "이어서 할 창만 계속 진행" if only_actions == ("continue",) else "추천 행동 실행"
        if not cont and not new:
            QMessageBox.information(self, title, f"{scope}: 지금 보낼 창이 없습니다.\n{skipped_text}")
            return
        lines = [f"{who(h)} → {REC_LABEL[plan[h][0]]} ({plan[h][1]})" for h in cont + new]
        summary_parts = ([f"이어서 {len(cont)}개"] if cont else []) + ([f"새로 {len(new)}개"] if new else [])
        if QMessageBox.question(self, title,
                                f"{scope}\n{' · '.join(summary_parts)}를 진행합니다.\n\n" + "\n".join(lines[:20]) +
                                (f"\n… 외 {len(lines) - 20}개" if len(lines) > 20 else "") +
                                (f"\n\n건드리지 않음: {skipped_text}" if skipped_text else "") +
                                "\n\n메시지가 실제로 보내집니다. 그동안 마우스·키보드를 쓰지 마세요.") != QMessageBox.StandardButton.Yes:
            return
        done, failed = [], []
        for mode, hwnds in (("continue", cont), ("new", new)):
            if hwnds:
                d, f = self.run_group_mode(mode, hwnds, quiet=True) or ([], [])
                done += [f"[{REC_LABEL[mode]}] {x}" for x in d]
                failed += [f"[{REC_LABEL[mode]}] {x}" for x in f]
        QMessageBox.information(self, title, f"{len(done)}개 창 처리.\n\n" + "\n".join(done[:20]) +
                                (f"\n\n안 된 곳:\n" + "\n".join(failed) if failed else "") +
                                (f"\n\n건드리지 않음: {skipped_text}" if skipped_text else ""))

    def worker_role(self, key: str | None) -> dict:
        """공유 설정 worker_roles 의 그 계정 역할 {role, tag, topics}(ISSUE-118). 없으면 {}."""
        if not key or key.startswith("group:"):
            return {}
        row = (self.cfg.get("worker_roles") or {}).get(self.sid(key))
        return row if isinstance(row, dict) else {}

    def worker_column(self, item: QTreeWidgetItem) -> tuple[str, str, bool]:
        """'작업자 · 저장소' 칸: 프로필은 '이름 · PR 올림 21:41', 그룹은 '작업자 n명'. (글, 말풍선, 막힘?)"""
        key = item.data(0, ROLE)
        if not key:
            if item is self.other_group:
                return "", "", False
            names = [self.worker_name(item.child(i).data(0, ROLE)) for i in range(item.childCount())]
            names = [n for n in names if n]
            blocked = [n for n in names if "막힘" in self.repo_status.get(n, "")]
            text = f"작업자 {len(names)}명" + (f" · 막힘 {len(blocked)}" if blocked else "") if names else ""
            recs: dict[str, int] = {}
            for i in range(item.childCount()):
                action = self.key_recommend(item.child(i).data(0, ROLE))[0]
                if action in ("new", "continue", "look"):
                    recs[action] = recs.get(action, 0) + 1
            rec_text = " · ".join(f"{REC_LABEL[a]} {recs[a]}" for a in ("new", "continue", "look") if recs.get(a))
            if rec_text:
                text = " ".join(t for t in (text, "→ " + rec_text) if t)
            return text, ", ".join(names), bool(blocked)
        from side_bar import short_name
        worker = self.worker_name(key)
        name = short_name(worker or self.profile_display_name(key))
        action, why = self.key_recommend(key)
        arrow = f"→ {REC_LABEL[action]}" if action in ("new", "continue", "look") else ""
        rec_tip = f"\n추천: {REC_LABEL[action]} — {why}" if action else ""
        line = self.repo_status.get(worker or "", "")
        short = short_repo(line) if line else ""
        hwnds = self._tick_hwnds(key)
        title = ""
        other = None
        active_hwnd = 0
        if hwnds:
            h = active_hwnd = hwnds[0]
            other = self.viewing_other(h)   # 옛 대화를 보는 중이면 작업 대화 제목(ISSUE-131)
            wt = self._tick_title(h)
            title = other["title"] if other and other["title"] else (
                chat_title_from_window(wt) if is_claude_title(wt) else "")
        recents = getattr(self, "recent_chats", {}).get(key, [])[:3]
        if not title and recents:
            title = str(recents[0].get("title") or "")
        title = " ".join(title.split())
        display_title, first_title, ask_text, finish_note = title, "", "", ""
        if active_hwnd and not other:
            reply = self.replies.get(active_hwnd)
            reply_text = last_reply_text((reply or {}).get("chat"))
            if reply_text:
                display_title, first_title = work_display_title(title, reply_text, self.done_work_keys(self.group_of(key)))
                r_status = (reply or {}).get("status")
                if r_status == "내 답 필요":
                    ask_text = extract_ask_sentence(reply_text)
                elif r_status == "끝남":
                    f_state, f_note = reply_finish_state(reply_text)
                    if f_state == "finished":
                        finish_note = f_note
        role = self.worker_role(key)
        if role.get("tag"):   # 역할·전문 주제 꼬리표(ISSUE-118)
            name = f"{name} {role['tag']}"
        text = f"{name} │ {display_title}" if display_title else " · ".join(t for t in (name, short) if t)
        if arrow:
            text += f" {arrow}"
        tip_lines = [line or f"{worker or name} — 일지 없음(아직 저장소 일 안 함)"]
        if ask_text:
            tip_lines.append(f"물음: {ask_text}")
        if finish_note:
            tip_lines.append(f"끝남: {finish_note}")
        if first_title:
            tip_lines.append(f"처음 일: {first_title}")
        if role:
            tip_lines.append(f"역할: {role.get('role', '')}" + (f" · 전문: {', '.join(role['topics'])}" if role.get("topics") else ""))
        if recents:
            tip_lines.append("최근 대화:\n" + "\n".join(str(r.get("title") or "") for r in recents if r.get("title")))
        if action:
            tip_lines.append(f"추천: {REC_LABEL[action]} — {why}")
        return text, "\n".join(tip_lines), "막힘" in line

    def ask_worker_name(self, key: str):
        name, ok = QInputDialog.getText(self, "작업자 이름", "이 프로필의 작업자 이름(프로젝트 지침 첫 줄 [ ] 안, 비우면 지움):",
                                        text=self.worker_name(key) or "")
        if ok:
            self.set_worker_name(key, name.strip() or None)

    def read_worker_names(self, *_, targets: list[int] | None = None):
        """고른 claude.ai 창마다 프로젝트 지침 첫 줄의 [이름]을 읽어 기억(읽기만 — 바꾸지 않음). 끝나면 원래 페이지로."""
        windows, _scope = self.target_windows(targets)
        windows = [h for h in windows if self.windows[h]["folder"]]
        if not windows:
            QMessageBox.information(self, "작업자 이름", "대상 창이 없습니다.")
            return
        moved: dict[int, list] = {}
        old_clip = get_clipboard()
        found, failed = [], []
        progress = self.progress(f"창 {len(windows)}개의 작업자 이름을 읽는 중… (멈추려면 '멈추기')", len(windows))
        try:
            for index, hwnd in enumerate(windows):
                if not self.pump(progress, index):
                    break
                label = self.label(hwnd)
                try:
                    group = self.group_of(self.windows[hwnd]["key"]) or UNGROUPED
                    url, why = self.reach_project(hwnd, "", moved, group=group)
                    if not url:
                        failed.append(f"{label} — {why}")
                        continue
                    field = open_instructions(hwnd)
                    if not field:
                        failed.append(f"{label} — '지침 편집'을 못 엶")
                        continue
                    first = read_field(field).split("\n", 1)[0]
                    close_instructions(hwnd, save=False)
                    name = worker_name_in(first)
                    if name:
                        self.set_worker_name(self.windows[hwnd]["key"], name)
                        found.append(f"{label} → {name}")
                    else:
                        failed.append(f"{label} — 지침 첫 줄에 [이름]이 없음")
                except Exception as e:
                    failed.append(f"{label} — 오류 {e.__class__.__name__}")
        finally:
            progress.close()
            for hwnd, (original, count) in moved.items():
                try:
                    if win32gui.IsWindow(hwnd):
                        go_back(hwnd, original, count)
                except Exception:
                    pass
            time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            activate(int(self.winId()))
        automation_log("작업자 이름 읽어 오기", [f"성공 {x}" for x in found] + [f"실패 {x}" for x in failed])
        QMessageBox.information(self, "작업자 이름", f"{len(found)}개 창의 이름을 읽었습니다.\n\n" + "\n".join(found[:20]) +
                                (f"\n\n안 된 곳:\n" + "\n".join(failed) if failed else ""))

    def short_name(self, sid: str) -> str:
        """요약 줄에 쓸 짧은 이름: 작업자 이름(claude-web-163)을 알면 그것, 아니면 '소연', '262a173', 'Edge 개인' 처럼."""
        if self.cfg.get("worker_names", {}).get(sid):
            return self.cfg["worker_names"][sid]
        key = self.local_key(sid)
        info = self.profile_info.get(key) if key else None
        if not info:
            return self.work_label(sid)
        full = info["name"]
        prefix = "Edge " if full.startswith("Edge · ") else ""
        full = full.replace("Edge · ", "")
        name, _, rest = full.partition(" (")
        email = rest.rstrip(")")
        if ("." in name or not name) and "@" in email:   # 'sc.gyo6.net' 처럼 이름이 도메인이면 이메일 앞부분
            name = email.split("@")[0]
        return prefix + name

    def paused_windows(self, now_dt: datetime | None = None) -> list[int]:
        """완전 사용량 일시 중지 중인 프로필의 열린 창 목록(90% 등 경고 제외, 트리 순서)."""
        if not self.pauses or not self.windows:
            return []
        now_dt = now_dt or datetime.now()
        result = []
        for hwnd, st in self.windows.items():
            key = st["key"]
            resume = self.pause_of(key)
            if resume and resume > now_dt and self.is_hard_pause(key):
                result.append(hwnd)
        if len(result) > 1:
            order = self.profile_order()
            result.sort(key=lambda h: self.sort_key(h, order))
        return result

    def auto_close_paused(self, now: float) -> None:
        """'일시 중지 창 자동 닫기'(ISSUE-079): 일시 중지를 본 지 AUTO_CLOSE_AFTER 초 지난 창을 상태 기록 뒤 닫는다.
        일 그룹 창만(미분류 = 개인 브라우징·메모·Claude 제외 빼고), 지금 앞에 있는 창·사람이 치는 중·이어서 기다리는 계정은 미룸."""
        paused = set(self.paused_windows()) if self.auto_close_box.isChecked() else set()
        for hwnd in list(self._paused_since):
            if hwnd not in paused:
                self._paused_since.pop(hwnd)
        self._close_woken &= paused
        if not paused:
            return
        for hwnd in paused:
            self._paused_since.setdefault(hwnd, now)
        if user_idle_seconds() < TYPING_IDLE:
            return
        fg = win32gui.GetForegroundWindow()
        targets = [h for h in sorted(paused, key=self.sort_key)
                   if now - self._paused_since[h] >= AUTO_CLOSE_AFTER and h != fg
                   and self.front_target(self.windows[h]["key"]) and self.windows[h]["key"] not in self.pending_continue]
        if not targets:
            return
        states = {h: self.window_close_record(h) for h in targets}
        blind = [h for h in targets if self.needs_close_wake(h, states[h])]
        if blind:   # 못 읽어 '모름'이 될 창은 닫기 전에 한 번 깨워 읽고, 다음 차례에 닫는다(ISSUE-082) — 한 번에 하나
            self.wake_for_close(blind[0])
            targets = [h for h in targets if h not in blind]
            if not targets:
                return
            states = {h: states[h] for h in targets}
        lines = [f"{self.label(h)} — {CLOSE_STATE_LABEL[r['state']]}" + (f" · {r['title']}" if r["title"] else "")
                 + (f" · {r['resume'][11:]} 풀림" if r["resume"] else "") + f" ({r['how']})" for h, r in states.items()]
        self.remember_close_states(states)
        automation_log("일시 중지 자동 닫기", lines)
        self.close_now(targets)
        for h in targets:
            self._paused_since.pop(h, None)
        self.notify("⏸ 자동 닫기", f"토큰 끝난 창 {len(targets)}개를 기록하고 닫았습니다 — 풀리면 '소진된 것 모두 이어서'.", 8)
        self.dashboard_note(0, f"⏸ 토큰 끝난 창 {len(targets)}개 자동 닫기: " + ", ".join(self.label(h) for h in targets))

    def close_paused_by_hotkey(self) -> None:
        """단축키(Ctrl+Alt+W): 다 쓴 창을 한 번에 닫기(ISSUE-164·190). 일 그룹 창이 없으면 매니저를 끌어오지 않고 작은 안내만."""
        hard = self.paused_windows()
        targets = [h for h, st in self.windows.items() if h in hard or self.front_target(st["key"])]
        confirm_signal(164, f"일시 중지 닫기 단축키: 대상 {len(targets)}")
        if not targets:
            self.popup.show_text("닫을 창이 없습니다.", 3)
            return
        self.show_manager()   # 닫기 전에 묻는 창이 다른 창 뒤에 숨지 않게
        self.close_spare_windows()

    def spare_count(self, now_dt: datetime | None = None) -> int:
        """단추에 보일 다 쓴 창 수. 자주 불리므로 이미 매겨 둔 상태만 본다 — 정확한 목록은 누를 때 spare_candidates 가 고른다(ISSUE-190)."""
        paused = set(self.paused_windows(now_dt))
        done = sum(1 for h, r in self.replies.items() if r.get("status") == "끝남" and h not in paused
                   and h in self.windows and self.front_target(self.windows[h]["key"]))
        return len(paused) + done

    def spare_candidates(self) -> tuple[list[int], list[int], dict[str, int]]:
        """(일시 중지 창, 끝난 창, 남길 창 수 {까닭: 수}) — 이미 읽어 둔 상태로. 끝난 창은 일 그룹만(ISSUE-190)."""
        now = time.time()
        paused = [h for h in self.paused_windows() if h in self.windows and not self.is_resuming(self.windows[h]["key"])]
        finished, kept = [], {}
        for h, st in self.windows.items():
            if h in paused or not self.front_target(st["key"]):
                continue
            info = {**self._window_slot_info(h, now), "foreground": False}
            if auto_resume.windows_to_close([info], 1, now, -1.0):
                finished.append(h)
                continue
            why = ("일하는 중" if info["streaming"] or info["pending_reply"] else "질문" if info["finish_state"] == "asking"
                   else "다음 일 기다림" if info["queued"] else "못 읽음")
            kept[why] = kept.get(why, 0) + 1
        return paused, finished, kept

    def close_spare_windows(self, *_) -> None:
        """다 쓴 창(일시 중지·끝남)을 한 번에 닫는다. 쓰던 글이 있는지는 배경에서 읽고 나서 묻는다(ISSUE-190)."""
        if self.__dict__.get("_spare_busy"):
            return
        paused, finished, _kept = self.spare_candidates()
        self._spare_busy = True
        self.statusBar().showMessage("닫을 창을 확인하는 중…", 5000)

        def read() -> dict[int, str | None]:
            try:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    return {h: read_input_draft(h) for h in paused + finished}
            except Exception:
                return {}

        job = BackgroundCall(read)
        self._spare_job = job
        job.signals.finished.connect(self._ask_close_spare)
        QThreadPool.globalInstance().start(job)

    def _ask_close_spare(self, payload: tuple) -> None:
        ok, drafts, _err, _ms = payload
        drafts = drafts if ok and isinstance(drafts, dict) else {}
        try:
            paused, finished, kept = self.spare_candidates()   # 읽는 사이 바뀐 것은 다시 본다
            writing = [h for h in paused + finished if drafts.get(h)]
            unsure = [h for h in finished if drafts.get(h) is None]
            spare = [h for h in paused + finished if h not in writing and h not in unsure]
            if writing:
                kept["쓰던 글 있음"] = len(writing)
            if unsure:
                kept["못 읽음"] = kept.get("못 읽음", 0) + len(unsure)
            every = [h for h, st in self.windows.items() if h in paused or self.front_target(st["key"])]
            pick = self._ask_close_choice(spare, every, kept)
            targets = [h for h in {"spare": spare, "all": every}.get(pick, []) if h in self.windows]
            if not targets:
                return
            hard = set(self.paused_windows())
            states = {h: self.window_close_record(h, fresh=False) for h in targets if h in hard}
            if states:   # 일시 중지 창은 풀리면 이어 갈 수 있게 상태를 적고 닫음
                self.remember_close_states(states)
            automation_log("창 한 번에 닫기 (ISSUE-190)", [("다 쓴 창" if pick == "spare" else "일 그룹 창 모두") + f" {len(targets)}개"]
                           + [self.label(h) for h in targets])
            self.close_now(targets)
            confirm_signal(190, f"창 한 번에 닫음: {len(targets)}개", cooldown=0)
        finally:
            self._spare_busy = False
            self._spare_job = None

    def _ask_close_choice(self, spare: list[int], every: list[int], kept: dict[str, int]) -> str:
        """한 번 묻는다 → 'spare'(Enter) / 'all' / ''."""
        names = [self.label(h) for h in sorted(spare, key=self.sort_key)]
        shown = "\n".join(names[:14]) + (f"\n… 외 {len(names) - 14}개" if len(names) > 14 else "")
        box = QMessageBox(self)
        box.setWindowTitle("창 한 번에 닫기")
        box.setText(f"다 쓴 창 {len(spare)}개를 닫을까요?" if spare else "다 쓴 창이 없습니다.")
        box.setInformativeText((shown + "\n\n" if shown else "")
                               + ("남겨 두는 창: " + " · ".join(f"{k} {n}" for k, n in kept.items()) + "\n" if kept else "")
                               + "(대화는 claude.ai 에 그대로 남습니다)")
        main = box.addButton(f"다 쓴 창 {len(spare)}개 닫기", QMessageBox.ButtonRole.AcceptRole) if spare else None
        whole = (box.addButton(f"일 그룹 창 모두 {len(every)}개 닫기", QMessageBox.ButtonRole.DestructiveRole)
                 if len(every) > len(spare) else None)
        cancel = box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(main or cancel)
        box.setEscapeButton(cancel)
        box.exec()
        hit = box.clickedButton()
        return "spare" if main is not None and hit is main else "all" if whole is not None and hit is whole else ""

    def close_paused_windows(self, *_):
        """사용량이 일시 중지된 프로필의 열린 창을 확인 뒤 한꺼번에 닫는다."""
        targets = self.paused_windows()
        if not targets:
            QMessageBox.information(self, "일시 중지 일괄 닫기", "닫을 일시 중지 창이 없습니다.")
            return
        states = {h: self.window_close_record(h) for h in targets}   # 닫기 전에 읽어 둠
        blind = [h for h in targets if self.needs_close_wake(h, states[h])]
        if blind:   # 사람이 누른 일이라 못 읽은 창은 바로 하나씩 깨워 읽는다(ISSUE-082)
            self.statusBar().showMessage(f"못 읽은 창 {len(blind)}개를 잠깐씩 앞으로 가져와 읽는 중…", 10000)
            for h in blind:
                self.wake_for_close(h)
                states[h] = self.window_close_record(h)
        notes = {h: CLOSE_STATE_LABEL[r["state"]] for h, r in states.items()}
        lines = [f"{self.label(h)} — {notes[h]}" + (f" · {r['title']}" if r["title"] else "") + f" ({r['how']})"
                 for h, r in states.items()]   # 창이 닫히기 전에 이름을 적어 둠
        if self.confirm_close(targets, "사용량 일시 중지된 창", notes):
            self.remember_close_states(states)
            automation_log("일시 중지 일괄 닫기", lines)

    def needs_close_wake(self, hwnd: int, record: dict) -> bool:
        """닫기 전에 깨워 읽을 창: 대화 창인데 글을 못 읽어 '모름'이고, 이어받을 앞 기록도 '모름'·없음이며, 아직 안 깨운 것(ISSUE-082)."""
        if record["state"] != "unknown" or hwnd in self._close_woken or not (self.windows.get(hwnd) or {}).get("chat_url"):
            return False
        old = self.closed_state(self.windows[hwnd]["key"])
        return not old or old.get("state") == "unknown"

    def wake_for_close(self, hwnd: int) -> None:
        """가려져 안 그려진 창을 잠깐 앞으로 → 그려지면 읽기 → 쓰던 창을 다시 앞으로(ISSUE-082, 깨우기는 ISSUE-056 과 같음).
        창마다 한 번만 — 그래도 못 읽으면 '모름'으로 닫는다."""
        self._close_woken.add(hwnd)
        label = self.label(hwnd)
        previous = win32gui.GetForegroundWindow()
        chat, err = None, ""
        try:
            if activate(hwnd):
                for _ in range(16):   # 그려지고 접근성 트리가 채워지기까지 최대 8초
                    time.sleep(0.5)
                    QApplication.processEvents()
                    chat = read_messages(hwnd)
                    if chat is not None and (chat["messages"] or chat["streaming"]):
                        break
            else:
                err = "창을 앞으로 못 가져옴"
            if chat is not None:
                self.update_reply(hwnd, chat)
        except Exception as exc:   # 화면 자동화 실패는 로그로만
            err = f"오류 {type(exc).__name__}"
        finally:
            keep_foreground(previous)
        got = bool(chat and (chat["messages"] or chat["streaming"]))
        automation_log("닫기 전 깨워 읽기", [f"{label} — " + (err or (f"메시지 {len(chat['messages'])}개 읽음" if got
                                                                   else "앞으로 가져와도 못 읽음"))])

    # ───── 일시 중지로 닫을 때 상태 기억 → 풀리면 중단된 것만 바로 이어서 (ISSUE-039) ─────
    def window_close_record(self, hwnd: int, fresh: bool = True) -> dict:
        st = self.windows.get(hwnd, {})
        reply = self.replies.get(hwnd) or {}
        chat, how = reply.get("chat"), "20초 읽기"
        if fresh and not (chat or {}).get("messages") and not (chat or {}).get("streaming"):
            # 아직 못 읽은 창(켠 직후·읽기 꺼짐 등)이면 지금 한 번 읽는다 — 보이는 탭만, 탭은 안 바꿈(ISSUE-050 뒤)
            try:
                fresh = read_messages(hwnd)
            except Exception:
                fresh = None
            chat, how = (fresh, "닫기 직전 읽기") if fresh and (fresh["messages"] or fresh["streaming"]) else (
                chat, "읽은 대화 없음" if fresh is None else "안 그려져 못 읽음" if unpainted_chat(fresh) else "대화 비어 있음")
        elif reply.get("sleeping"):
            how = "앞서 읽은 대화(지금은 안 그려짐)"
        sid = self.sid(st.get("key", ""))
        title = win_title(hwnd)
        last = [m for m in (chat or {}).get("messages", []) if m.get("who") == "Claude"]
        return {
            "state": close_state(chat),
            "url": st.get("chat_url") or self.cfg["last_chat_urls"].get(sid, ""),
            "title": chat_title_from_window(title) if is_claude_title(title) else "",
            "last": " ".join(str(last[-1].get("text") or "").split())[-120:] if last else "",
            "at": datetime.now().isoformat(timespec="minutes"),
            "how": how,
            "resume": (lambda r: r.isoformat(timespec="minutes") if r else "")(self.pause_of(st.get("key", ""))),
            "group": self.group_of_key(st.get("key")) or "",
            "pc": writer_lock.this_pc(),   # 자동감시는 닫은 PC 만 다시 연다(ISSUE-067)
        }

    # ───── 계정별 대화 기록·북마크·자동감시 (ISSUE-067) ─────
    def project_name_of(self, key: str, page: str | None) -> str:
        pid = extract_project_id(page) if page and "/project/" in page else None
        if not pid:
            return ""
        names = {v: n for n, v in self.cfg.get("project_ids", {}).get(self.sid(key), {}).items()}
        return names.get(pid, "")

    def mark_chat_active_for_title(self, url: str | None, hwnd: int | None = None) -> None:
        """기존 대화에 새 일을 보내면 이전 답의 끝남 표지(✅)를 무효화해 다음 자동 제목 때 떼게 한다."""
        norm = extract_chat_url(url or "") or (url or "")
        if not norm or norm in self.cfg.get("manual_title_chats", {}):
            return
        prev_reply = last_reply_text(((self.replies.get(hwnd) or {}).get("chat")) if hwnd else None)
        self.__dict__.setdefault("_sent_after_done", {})[norm] = prev_reply

    def schedule_auto_chat_title(self, hwnd: int, url: str, title: str) -> None:
        mode = self.cfg.get("auto_title_mode")
        if mode not in ("off", "hard", "always"):
            mode = "off" if self.cfg.get("auto_task_title") is False else "hard"
        if mode == "off" or not url:
            return
        norm_url = extract_chat_url(url) or url
        if norm_url in self.cfg.get("manual_title_chats", {}):
            return
        refs = latest_work_refs(title)
        want_done = _title_has_done(title)
        done_map = self.cfg.setdefault("auto_title_done", {})
        prev_done = done_map.get(norm_url)
        prev_has_done = isinstance(prev_done, str) and _title_has_done(prev_done)
        raw_title = win_title(hwnd)
        current = chat_title_from_window(raw_title) if is_claude_title(raw_title) else ""
        # 실제 창 제목 끝 ✅ 와 원하는 상태가 다르면(예: 이전 변경이 유휴 대기 시간 초과·실패) prev_done 에 막히지 않고 재시도(ISSUE-141)
        done_mismatch = bool(current) and _title_has_done(current) != want_done
        if not done_mismatch:
            if isinstance(prev_done, str) and refs and prev_has_done == want_done:
                prev_keys = {_work_ref_key(r) for r in latest_work_refs(prev_done)}
                if prev_keys and all(_work_ref_key(r) in prev_keys for r in refs):
                    return
            elif isinstance(prev_done, str) and not refs and prev_has_done == want_done and prev_done == ("✅" if want_done else ""):
                return
        cooldowns = self.__dict__.setdefault("_auto_title_at", {})
        now = time.time()
        if norm_url in cooldowns and now - cooldowns[norm_url] < AUTO_TITLE_COOLDOWN:
            return
        cooldowns[norm_url] = now

        def _apply(h=hwnd, t=title, u=norm_url):
            cur_url = extract_chat_url((self.windows.get(h) or {}).get("chat_url") or "")
            if cur_url not in ("", u):
                automation_log("자동 제목 변경", [f"건너뜀 {self.label(h)} → {t} (대화 바뀜)"])
                return
            self.rename_chat_from_dashboard(h, t, automatic=True)

        self.when_idle(hwnd, _apply, idle_seconds=10)

    def maybe_auto_task_title(self, hwnd: int, chat: dict) -> None:
        """20초 읽기에서 본문 번호와 끝맺음(✅)을 제목에 맞춘다. 바뀌면 10분에 한 번까지 다시 붙인다."""
        mode = self.cfg.get("auto_title_mode")
        if mode not in ("off", "hard", "always"):
            mode = "off" if self.cfg.get("auto_task_title") is False else "hard"
        st = self.windows.get(hwnd) or {}
        url = extract_chat_url(st.get("chat_url") or "")
        if not url:
            return
        raw_window_title = win_title(hwnd)
        current = chat_title_from_window(raw_window_title) if is_claude_title(raw_window_title) else ""
        seen = self.__dict__.setdefault("_title_seen", {})
        pending = self.__dict__.setdefault("_title_change_pending", {})
        defaults = TITLE_DEFAULT_NAMES
        norm = lambda s: " ".join(_strip_title_done(s or "").split()).casefold()
        auto_set = self.__dict__.setdefault("_auto_title_set", {})
        previous = seen.get(url)
        if current and norm(current) not in defaults:
            changed = previous is not None and norm(previous) != norm(current)
            by_manager = norm(auto_set.get(url, "")) == norm(current)
            if changed and norm(previous) not in defaults and not by_manager \
                    and url not in self.cfg.get("manual_title_chats", {}):
                # 탭을 옮기는 순간 창 제목이 늦게 바뀌는 수가 있어 같은 새 제목을 두 번 연달아 볼 때만(ISSUE-158)
                if pending.get(url) == norm(current):
                    pending.pop(url, None)
                    seen[url] = current
                    self.cfg.setdefault("manual_title_chats", {})[url] = True
                    self.save()
                    automation_log("자동 제목 — 선생님이 바꾼 이름 지킴 (ISSUE-158)", [f"{self.label(hwnd)} — {current[:50]}"])
                    confirm_signal(158, "선생님 제목 변경 지킴")
                    return
                pending[url] = norm(current)
                return   # 한 번 더 볼 때까지 자동 제목도 건드리지 않음
            else:
                pending.pop(url, None)
                seen[url] = current
        if mode == "off" or url in self.cfg.get("manual_title_chats", {}):
            return
        if not current:   # 창 제목을 못 읽음(앞 탭이 Claude 아님) — 지금 이름을 모르면 바꾸지 않는다(ISSUE-158)
            return
        done_map = self.cfg.setdefault("auto_title_done", {})
        done_val = done_map.get(url)
        msgs = chat.get("messages") or []
        last_text = last_reply_text(chat)
        sent_cache = self.__dict__.setdefault("_sent_after_done", {})
        if msgs and isinstance(msgs[-1], dict) and msgs[-1].get("who") == "나":
            is_finished = False
        elif url in sent_cache and last_text == sent_cache[url]:
            is_finished = False
        else:
            sent_cache.pop(url, None)
            is_finished = reply_finish_state(last_text)[0] == "finished"
        cur_has_done = _title_has_done(current)
        cur_base = _strip_title_done(current)
        refs = latest_work_refs(last_text)
        if mode == "hard":
            if not refs or re.search(r"(?:\bT\d+\b|\bMR\s*!?\s*\d+\b|\bPR\s*#?\s*\d+\b|\bISSUE-\d+\b)", cur_base, re.I):
                return
            if cur_base.casefold() not in defaults and len(cur_base) > 6:
                return
            prefix = " · ".join(refs)
            target = prefix if cur_base.casefold() in defaults else f"{prefix} · {cur_base}"
            if target != current:
                self.schedule_auto_chat_title(hwnd, url, target)
            return
        if not refs:
            if done_val is None:
                marker = extract_task_title(msgs)
                if marker:
                    if re.match(r"^(?:T\d+|MR\s*!?\s*\d+|PR\s*#?\s*\d+)\b", cur_base, re.I):
                        ref_sig = " · ".join(latest_work_refs(cur_base))
                        if is_finished and not cur_has_done:
                            self.schedule_auto_chat_title(hwnd, url, _apply_title_done(cur_base, True))
                            return
                        if not is_finished and cur_has_done:
                            self.schedule_auto_chat_title(hwnd, url, cur_base)
                            return
                        done_map[url] = (f"{ref_sig} ✅" if (ref_sig and cur_has_done) else (ref_sig or True))
                        self.save()
                        return
                    target = _apply_title_done(f"{marker} {cur_base}".strip(), is_finished)
                    if target:
                        self.schedule_auto_chat_title(hwnd, url, target)
                    return
            if is_finished and cur_base and not cur_has_done:
                self.schedule_auto_chat_title(hwnd, url, _apply_title_done(cur_base, True))
            elif not is_finished and cur_base and cur_has_done:
                self.schedule_auto_chat_title(hwnd, url, cur_base)
            return
        reply_keys = [_work_ref_key(r) for r in refs]
        title_refs = latest_work_refs(cur_base)
        title_keys = {_work_ref_key(r) for r in title_refs}
        if mode == "always" and refs and title_refs and not set(reply_keys).issubset(title_keys):
            description = _WORK_REF_RE.sub("", cur_base)
            description = re.sub(r"[ ·|]+", " ", description).strip(" .·|-")
            formatted = format_work_refs(refs, last_text)
            base = f"{formatted} · {description}" if description else formatted
            target = _apply_title_done(base, is_finished)
            if target != current:
                self.schedule_auto_chat_title(hwnd, url, target)
            return
        if done_val is None:
            if re.match(r"^(?:T\d+|MR\s*!?\s*\d+|PR\s*#?\s*\d+|ISSUE[-\s]*\d+|#\d+)\b", cur_base, re.I):
                ref_sig = " · ".join(title_refs)
                if is_finished and not cur_has_done and cur_base:
                    self.schedule_auto_chat_title(hwnd, url, _apply_title_done(cur_base, True))
                    return
                if not is_finished and cur_has_done and cur_base:
                    self.schedule_auto_chat_title(hwnd, url, cur_base)
                    return
                done_map[url] = (f"{ref_sig} ✅" if (ref_sig and cur_has_done) else (ref_sig or True))
                self.save()
                return
            if all(k[0] in ("T", "MR", "PR") for k in reply_keys) and len(reply_keys) <= 2 and not any(r.startswith("#") for r in refs):
                marker = extract_task_title(msgs) or format_work_refs(refs, last_text)
            else:
                marker = format_work_refs(refs, last_text)
            target = _apply_title_done(f"{marker} {cur_base}".strip(), is_finished)
            if target:
                self.schedule_auto_chat_title(hwnd, url, target)
            return
        refs_match = False
        if done_val is True:
            if title_keys and all(k in title_keys for k in reply_keys):
                refs_match = True
                if cur_has_done == is_finished:
                    ref_sig = " · ".join(title_refs)
                    done_map[url] = f"{ref_sig} ✅" if (ref_sig and cur_has_done) else ref_sig
                    self.save()
                    return
        elif isinstance(done_val, str):
            done_keys = {_work_ref_key(r) for r in latest_work_refs(done_val)}
            if done_keys and all(k in done_keys for k in reply_keys):
                refs_match = True
                if cur_has_done == is_finished:
                    return
        if refs_match:
            target = _apply_title_done(cur_base, is_finished)
        else:
            formatted = format_work_refs(refs, last_text)
            description = _WORK_REF_RE.sub("", cur_base)
            description = re.sub(r"[ ·|]+", " ", description).strip(" .·|-")
            base = f"{formatted} · {description}" if description else formatted
            target = _apply_title_done(base, is_finished)
        if target and target != current:
            ask_flag = "있음" if extract_ask_sentence(last_text) else "없음"
            confirm_signal(140, f"번호 변경 따라감: {' · '.join(refs)} · 물음 {ask_flag}")
            self.schedule_auto_chat_title(hwnd, url, target)

    def link_todo_chats(self, hwnd: int, key: str, chat_url: str | None) -> None:
        """새 대화로 맡긴 창의 대화 주소가 바뀌면 그 대화를 작업에 묶는다(ISSUE-071)."""
        items = self.cfg.get("todo_items", {})
        url = extract_chat_url(chat_url or "")
        if not url:
            return
        changed = False
        for tid, item in items.items():
            wait = item.get("await") if isinstance(item, dict) else None
            if isinstance(wait, dict) and wait.get("hwnd") == hwnd and url != wait.get("before"):
                changed |= work_board.link_chat(items, tid, self.sid(key), url)
                item.pop("await", None)
                changed = True
                title_prefix = extract_task_title([{"text": f"{tid} {item.get('text', '')}"}])
                if title_prefix:
                    description = re.sub(r"^(?:T\d+|MR\s*!?\s*\d+|PR\s*#\s*\d+)\s*", "", str(item.get("text", "")), flags=re.I)
                    self.schedule_auto_chat_title(hwnd, url, f"{title_prefix} {description}".strip())
        if changed:
            self.save()
            self._dashboard_at = 0.0

    def note_history(self, hwnd: int, key: str, page: str | None, chat_url: str | None, recents: list[dict],
                     chat_project: str | None = None, chat: dict | None = None) -> None:
        """창에서 읽은 대화(지금 대화 + 목록 위쪽)를 계정 작업 기록에 쌓는다. 바뀐 게 있으면 저장(같은 대화는 30분에 한 번).
        chat_project = 대화 화면 머리글의 프로젝트 이름(current_project). 대화 화면의 목록은 그 프로젝트 사이드바만
        읽으므로(project_sidebar_chats) 목록 대화도 같은 프로젝트다."""
        self.link_todo_chats(hwnd, key, chat_url)
        # 대화 열기만으로는 작업 대화를 바꾸지 않는다. 답하는 중이거나 답 글 수/길이가 늘었을 때만 활동.
        if chat_url and key and (not self.is_memo(key)):
            sid = self.sid(key)
            messages = (chat or {}).get("messages") or []
            # 마지막 글만 본다 — 옛 대화를 열고 위로 굴려 앞 글이 더 읽혀도(글 수·총 길이 늘어남) 활동이 아님
            last = messages[-1] if messages and isinstance(messages[-1], dict) else {}
            fingerprint = (str(last.get("who") or ""), str(last.get("text") or ""))
            fingerprints = getattr(self, "_work_chat_fingerprints", None)
            if fingerprints is None:
                fingerprints = self._work_chat_fingerprints = {}
            old_fp = fingerprints.get(chat_url)
            status = (self.replies.get(hwnd) or {}).get("status", "")
            grew = old_fp is not None and fingerprint != old_fp and fingerprint[1] and (
                fingerprint[1].startswith(old_fp[1])          # 마지막 답이 길어짐(쓰는 중)
                or any(isinstance(m, dict) and (str(m.get("who") or ""), str(m.get("text") or "")) == old_fp
                       for m in messages[:-1]))              # 예전 마지막 글 뒤에 새 글
            now_dt = datetime.now().astimezone()
            # 활동 시각: 지금 쓰는 중·새 글이면 지금, 아니면 화면에 적힌 마지막 메시지 시각('5분 전'·'3일 전', 넉넉히 옛쪽).
            # 옛 대화를 열어 보기만 하면 그 시각이 지금 작업 대화보다 이르므로 바뀌지 않는다. 켜자마자·다른 PC 에서도 같은 기준.
            at = now_dt if (status == "답하는 중" or grew) else work_chats.last_activity(messages, now_dt)
            fingerprints[chat_url] = fingerprint
            if at and work_chats.is_newer(self.work_chats_records.get(sid), chat_url, at):
                rec_title = chat_title_from_window(win_title(hwnd)) if is_claude_title(win_title(hwnd)) else ""
                old_rec = self.work_chats_records.get(sid) or {}
                if not rec_title and old_rec.get("url") == chat_url:
                    rec_title = str(old_rec.get("title") or "")
                self.work_chats_records[sid] = {"url": chat_url, "title": rec_title,
                    "active_at": at.isoformat(timespec="seconds"), "pc": writer_lock.this_pc()}
                self.write_work_chats()
        chats = [{"url": r["url"], "title": r.get("title", "")} for r in recents if r.get("url")]
        if chat_url:
            title = win_title(hwnd)
            chats.append({"url": chat_url, "title": chat_title_from_window(title) if is_claude_title(title) else "",
                          "status": (self.replies.get(hwnd) or {}).get("status", "")})
        project = self.project_name_of(key, page) or (chat_project if chat_url else "") or ""
        history = self.cfg.setdefault("chat_history", {})
        sid = self.sid(key)
        if project or not chat_url:   # 프로젝트 화면이면 목록 대화는 그 프로젝트
            changed = chat_watch.note_chats(history, sid, chats, project)
        else:   # 대화 화면인데 프로젝트 밖 대화(머리글에 프로젝트 링크 없음)이거나 못 읽음 — 아는 값은 그대로 둔다
            changed = chat_watch.note_chats(history, sid, chats)
        if changed:
            self.save()

    def set_work_chat(self, hwnd: int) -> None:
        """현재 창의 대화를 계정 작업 대화로 지정한다(ISSUE-131)."""
        st = self.windows.get(hwnd) or {}
        url, key = st.get("chat_url"), st.get("key")
        if not url or not key:
            return
        sid = self.sid(key)
        title = chat_title_from_window(win_title(hwnd)) if is_claude_title(win_title(hwnd)) else ""
        self.work_chats_records[sid] = {"url": url, "title": title,
            "active_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "pc": writer_lock.this_pc()}
        self.write_work_chats()
        self._dashboard_at = 0.0

    def write_work_chats(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_work_chat_write < 30:
            return
        work_chats.write_own(self.work_chats_dir, self.work_chats_records)
        self._last_work_chat_write = now

    def reload_work_chats(self) -> None:
        # 30초 묶음 쓰기로 아직 파일에 안 간 이 PC 기록이 지워지지 않게 메모리 쪽과 합친다(늦은 것)
        self.work_chats_records = work_chats.merge_rows(work_chats.merge_files(self.work_chats_dir),
                                                        self.work_chats_records)
        self._dashboard_at = 0.0

    def viewing_other(self, hwnd: int) -> dict | None:
        """창이 작업 대화가 아닌 다른 대화를 보고 있으면 작업 대화 {url, title, status, viewing}(ISSUE-131).
        선생님이 확인차 옛 대화를 열어도 띠·트리·현황판은 작업 대화의 제목·마지막으로 본 상태를 보인다."""
        st = self.windows.get(hwnd) or {}
        url, key = st.get("chat_url"), st.get("key")
        if not url or not key or self.is_memo(key):
            return None
        sid = self.sid(key)
        work = self.work_chats_records.get(sid) or {}
        if not work.get("url") or work["url"] == url:
            return None
        history = self.cfg.get("chat_history", {}).get(sid) or {}
        rec = history.get(work["url"]) or {}
        seen = history.get(url) or {}
        viewing = str(seen.get("title") or (chat_title_from_window(win_title(hwnd)) if is_claude_title(win_title(hwnd)) else ""))
        seeing = viewing or "다른 대화"
        confirm_signal(131, f"다른 대화 보는 중 작업 대화 유지: {str(rec.get('status') or '상태 없음')}")
        return {"url": work["url"], "title": str(rec.get("title") or work.get("title") or ""),
                "status": str(rec.get("status") or ""), "viewing": seeing}

    def watch_lift(self, key: str, now_dt: datetime) -> datetime | None:
        """그 계정이 일시 중지·소진에서 풀린 시각(아직 안 풀렸거나 멈춘 적 없으면 None)."""
        open_ = any(st["key"] == key for st in self.windows.values())
        closed = self.closed_state(key) if not open_ else None
        if closed:
            if self.spent_waiting(key, now_dt):
                return None
            for field in ("resume", "at"):
                try:
                    return datetime.fromisoformat(str(closed.get(field) or ""))
                except ValueError:
                    continue
            return None
        resume = self.pause_of(key)
        if resume:
            return resume if resume <= now_dt else None
        sid = self.sid(key)
        returned = self.cfg.get("returned_pauses", {}).get(sid)
        if isinstance(returned, dict) and sid not in self.cfg.get("returned_handled", []):
            try:
                return datetime.fromisoformat(str(returned.get("at") or ""))
            except ValueError:
                return None
        return None

    def run_watches(self) -> None:
        """자동감시: 감시하는 대화의 계정이 풀렸으면 2분 뒤 그 대화로 가서 이어서. 창이 없으면 닫은 PC 만,
        사람이 그 PC 를 1분 안에 썼으면 다음 차례로."""
        now_dt = datetime.now()
        changed = False
        for sid, w in list(self.cfg.get("watches", {}).items()):
            key = self.local_key(sid)
            if not key or not isinstance(w, dict) or not w.get("url") or key in self.pending_continue:
                continue
            lift = self.watch_lift(key, now_dt)
            if not chat_watch.watch_due(lift, str(w.get("fired") or ""), now_dt):
                continue
            hwnds = [h for h, st in self.windows.items() if st["key"] == key]
            label = self.work_label(key)
            if hwnds:
                hwnd = prioritize_claude_hwnds(hwnds)[0]
                self.pending_continue[key] = time.time() + 300
                self.pending_woken.discard(key)
                if self.windows[hwnd].get("chat_url") != w["url"]:
                    self.when_idle(hwnd, lambda h=hwnd, u=w["url"]: self.goto_chat_from_dashboard(h, u))
                handled = self.cfg.setdefault("returned_handled", [])
                if sid not in handled:
                    handled.append(sid)
                note = "그 창에서 이어서"
            else:
                closed = self.closed_state(key)
                if closed and closed.get("pc") and closed["pc"] != writer_lock.this_pc():
                    continue   # 다른 PC 가 닫은 계정 — 그 PC 가 연다
                if user_idle_seconds() < writer_lock.TAKEOVER_INPUT_SEC:
                    continue   # 사람이 이 PC 를 쓰는 중 — 창이 튀어나오지 않게 다음 차례로
                self.resume_accounts([(key, w["url"])], continue_interrupted=True, url_first=True)
                note = "창을 열고 이어서"
            w["fired"] = lift.isoformat(timespec="minutes")
            w["last"] = f"{now_dt:%H:%M} {note}"
            self.watch_results[sid] = f"{now_dt:%H:%M} {note}…"
            automation_log("자동감시 실행", [f"{label} — {w.get('title') or w['url']} · {lift:%H:%M} 풀림 → {note}"])
            changed = True
        if changed:
            self.save()
            self._dashboard_at = 0.0

    def note_watch_result(self, hwnd: int, text: str) -> None:
        key = (self.windows.get(hwnd) or {}).get("key")
        sid = self.sid(key) if key else ""
        if sid and sid in self.cfg.get("watches", {}):
            self.watch_results[sid] = f"{datetime.now():%H:%M} {text}"
            self._dashboard_at = 0.0

    def watch_note(self, key: str, now_dt: datetime) -> str:
        sid = self.sid(key)
        if key in self.pending_continue:
            return "▶ 이어서 하는 중"
        future = self.spent_waiting(key, now_dt) or (lambda r: r if r and r > now_dt else None)(self.pause_of(key))
        if future:
            return chat_watch.watch_wait_note(future)
        return self.watch_results.get(sid) or (self.cfg["watches"][sid].get("last") or "") or chat_watch.watch_wait_note(None)

    def card_menu(self, key: str) -> dict:
        sid = self.sid(key)
        watch = self.cfg.get("watches", {}).get(sid) or {}
        return chat_watch.menu_tree(self.cfg.get("chat_history", {}).get(sid),
                                    list(self.cfg.get("project_ids", {}).get(sid, {})),
                                    chat_watch.bookmarks(self.cfg.get("account_chat_lists", {}).get(sid)),
                                    watch.get("url", ""))

    def set_watch(self, key: str, url: str, title: str) -> None:
        sid = self.sid(key)
        old = self.cfg.setdefault("watches", {}).get(sid) or {}
        record = (self.cfg.get("chat_history", {}).get(sid) or {}).get(url) or {}
        self.cfg["watches"][sid] = {"url": url, "title": title or record.get("title", ""),
                                    "since": datetime.now().isoformat(timespec="minutes"),
                                    "fired": old.get("fired", "") if old.get("url") == url else ""}
        self.watch_results.pop(sid, None)
        automation_log("자동감시 켬", [f"{self.work_label(key)} — {title or url}"])
        self.save()

    def refresh_chat_lists(self, key: str) -> int:
        """그 계정 열린 창의 대화 목록(사이드바·프로젝트 목록·지금 대화)을 다시 읽어 기록에 더한다."""
        found = self.read_open_chats(key)
        for hwnd, st in list(self.windows.items()):
            if st.get("key") == key:
                page = page_url(hwnd) or ""
                project = self.project_name_of(key, page)
                if project:
                    chat_watch.note_chats(self.cfg.setdefault("chat_history", {}), self.sid(key),
                                          [{"url": u, "title": t} for t, u in collect_project_chat_links(hwnd)], project)
        chat_watch.note_chats(self.cfg.setdefault("chat_history", {}), self.sid(key),
                              [{"url": u, "title": t} for t, u in found])
        self.save()
        return len(found)

    # ───── 소진으로 닫은 계정 → 풀리면 한꺼번에 열고 이어서 (ISSUE-052) ─────
    def recently_tried(self, record: dict, now_dt: datetime) -> bool:
        """'이어서'를 방금(10분 안) 시도한 기록 — 창이 뜨는 중이거나 막 실패한 것을 거듭 열지 않게(ISSUE-077)."""
        try:
            return now_dt - datetime.fromisoformat(str(record.get("tried") or "")) < timedelta(minutes=SPENT_RETRY_MIN)
        except ValueError:
            return False

    def spent_targets(self, now_dt: datetime | None = None) -> list[tuple[str, str, dict]]:
        """소진 기록이 살아 있고(closed_states — 일시 중지 일괄 닫기 또는 소진 감지, ISSUE-077) 지금 이 PC 에서 닫혀 있으며
        일시 중지가 풀린 계정 [(key, 주소, 기록)]. 어느 PC 에서 닫았든 같다. 중단됨 → 질문 → 끝남 → 모름 순."""
        now_dt = now_dt or datetime.now()
        open_keys = {st["key"] for st in self.windows.values()} | {q[0] for q in self.launch_queue}
        open_sids = {self.sid(k) for k in open_keys}
        out, seen = [], set()
        for key in self.profile_info:
            sid = self.sid(key)
            record = self.closed_state(key)
            if not record or sid in seen or sid in open_sids or self.is_memo(key) or key in open_keys:
                continue
            if self.spent_waiting(key, now_dt) or self.recently_tried(record, now_dt):   # 대기시간이 돌아온 것만(교사 2026-12-04)
                continue
            seen.add(sid)
            url = record.get("url") or self.cfg["last_chat_urls"].get(sid, "") or DEFAULT_GOTO_URL
            out.append((key, url, record))
        out.sort(key=lambda t: CLOSE_STATE_ORDER.index(t[2]["state"]))
        return out

    def spent_open_targets(self, now_dt: datetime | None = None) -> list[tuple[str, int, str, dict]]:
        """소진 기록이 살아 있는데 이 PC 에 창이 열려 있고 풀린 계정 [(key, 창, 주소, 기록)] — 그 자리에서 이어 갈 것(ISSUE-077).
        '계속'을 눌렀거나 일이 이어진 것을 봤으면 기록이 '다시 열림'이 되어 여기서 빠진다."""
        now_dt = now_dt or datetime.now()
        by_key: dict[str, list[int]] = {}
        for hwnd, st in self.windows.items():
            by_key.setdefault(st["key"], []).append(hwnd)
        out, seen = [], set()
        for key, hwnds in by_key.items():
            sid = self.sid(key)
            record = self.closed_state(key)
            if (not record or sid in seen or self.is_memo(key) or key in self.pending_continue
                    or self.spent_waiting(key, now_dt) or self.recently_tried(record, now_dt)):
                continue
            seen.add(sid)
            out.append((key, prioritize_claude_hwnds(hwnds)[0], record.get("url") or "", record))
        out.sort(key=lambda t: CLOSE_STATE_ORDER.index(t[3]["state"]))
        return out

    def spent_count(self, now_dt: datetime | None = None) -> int:
        return len(self.spent_targets(now_dt)) + len(self.spent_open_targets(now_dt))

    def spent_waiting(self, key: str, now_dt: datetime | None = None) -> datetime | None:
        """소진 계정이 아직 기다리는 중이면 풀리는 시각. 지금 일시 중지 기록(pauses.json)과 닫을 때 적어 둔 풀리는 시각
        (closed_states.resume) 중 늦은 것 — 한쪽 기록이 지워지거나 다른 PC 와 엇갈려도 대기 중인 계정을 열지 않게."""
        now_dt = now_dt or datetime.now()
        times = [self.pause_of(key)]
        try:
            times.append(datetime.fromisoformat(str((self.closed_state(key) or {}).get("resume") or "")))
        except ValueError:
            pass
        later = max((t for t in times if t), default=None)
        return later if later and later > now_dt else None

    def resume_spent(self, confirm: bool = True, *, only: set[str] | None = None, auto: bool = False) -> int:
        """소진됐다가 풀린 계정을 한꺼번에 이어 간다 — 닫힌 것은 그 대화로 열고, 열린 창은 그 자리에서(ISSUE-077).
        '계속'·'다시 시도' 단추를 누르고, 중단됐던 것은 단추가 없으면 '계속' 말을 한 번."""
        targets, opened = self.spent_targets(), self.spent_open_targets()
        if only is not None:
            targets = [row for row in targets if row[0] in only]
            opened = [row for row in opened if row[0] in only]
        if not targets and not opened:
            self.statusBar().showMessage("풀린 소진 계정이 없습니다(아직 일시 중지 중이거나 이미 이어서 함).", 8000)
            return 0
        rows = ([(k, r, "닫힘") for k, _u, r in targets] + [(k, r, "열린 창") for k, _h, _u, r in opened])
        if confirm:
            lines = [f"• {self.short_name(self.sid(k))} ({where}) — {CLOSE_STATE_LABEL[r['state']]}"
                     + (f" '{r['title']}'" if r.get("title") else "") for k, r, where in rows[:14]]
            if len(rows) > 14:
                lines.append(f"… 외 {len(rows) - 14}개")
            n_int = sum(1 for _k, r, _w in rows if r["state"] == "interrupted")
            answer = QMessageBox.question(
                self, "소진된 것 모두 이어서",
                f"소진됐다가 풀린 계정 {len(rows)}개를 이어서 할까요? 닫힌 것은 그 대화로 열고, 열린 창은 그 자리에서.\n\n"
                + "\n".join(lines)
                + "\n\n그 대화의 '계속'·'다시 시도' 등 단추를 누릅니다."
                + (f" 단추가 없으면 중단됨 {n_int}개에만 '계속'(그룹 설정, 없으면 '다음')을 한 번 보냅니다."
                   if n_int and self.cfg.get("continue_by_typing", False)
                   else " 단추가 없으면 입력하지 않고 '직접 이어서 필요'로 알립니다."))
            if answer != QMessageBox.StandardButton.Yes:
                return 0
        automation_log("소진된 것 모두 이어서", [f"{self.short_name(self.sid(k))} ({where}) — {CLOSE_STATE_LABEL[r['state']]}"
                                             + (f" · {r['title']}" if r.get("title") else "") for k, r, where in rows])
        if opened:
            self.continue_spent_open(opened, auto=auto)
        if targets:
            self.resume_accounts([(k, u) for k, u, _r in targets], continue_interrupted=True, force=not auto, auto=auto)
        self.update_pause_summary(datetime.now())
        return len(rows)

    # ───── 하나씩 이어서 모드: 안 쓰는 창 닫고 한 계정씩 단추만 눌러 답이 오면 닫고 다음 (ISSUE-120) ─────
    def one_by_one_idle_windows(self, now: float | None = None) -> list[int]:
        """시작할 때 닫을 '일 안 하는 창': Claude 작업 계정(claude_sids)이 Claude 를 띄운 창만 · 답하는 중·❓ 내 답 필요 아님 ·
        🚫 제외·메모 아님 · 맨 앞 창 아님 · 사람이 30초 안에 만지지 않음. 선생님 개인 창·일반 웹 창은 닫지 않는다(총괄 검토 12-18)."""
        now = time.time() if now is None else now
        claude_sids = set(self.cfg.get("claude_sids", []))
        out = []
        for hwnd in sorted(self.windows, key=self.sort_key):
            st = self.windows[hwnd]
            key = st.get("key")
            if not st.get("folder") or not key or self.is_claude_excluded(key) or self.is_memo(key):
                continue
            if self.sid(key) not in claude_sids or not self.is_claude_window(hwnd):
                continue
            if (self.replies.get(hwnd) or {}).get("status") in ("답하는 중", "내 답 필요"):
                continue
            if is_foreground_window(hwnd):
                continue
            if now - self._window_touched_at.get(hwnd, 0.0) < 30:
                continue
            out.append(hwnd)
        return out

    def start_one_by_one(self, confirm: bool = True) -> int:
        """안 쓰는 창을 닫고 풀린 소진 계정을 한 번에 1개씩(설정으로 2~3) 단추만 눌러 이어 간다(ISSUE-120)."""
        if self.one_by_one:
            self.statusBar().showMessage("이미 '하나씩 이어서'가 진행 중입니다.", 8000)
            return 0
        opened = self.spent_open_targets()
        targets = self.spent_targets()
        by_sid: dict[str, tuple[str, str, dict]] = {}
        for k, _h, u, r in opened:
            by_sid.setdefault(self.sid(k), (k, r.get("url") or u or DEFAULT_GOTO_URL, r))
        for k, u, r in targets:
            by_sid.setdefault(self.sid(k), (k, u or DEFAULT_GOTO_URL, r))
        queue = sorted(by_sid.values(), key=lambda item: CLOSE_STATE_ORDER.index(item[2]["state"]))
        if not queue:
            self.statusBar().showMessage("풀린 소진 계정이 없습니다(하나씩 이어서 대상 없음).", 8000)
            return 0
        idle_hwnds = self.one_by_one_idle_windows()
        if confirm:
            lines = [f"• {self.short_name(self.sid(k))} — {CLOSE_STATE_LABEL[r['state']]}"
                     + (f" '{r['title']}'" if r.get("title") else "") for k, _u, r in queue[:14]]
            if len(queue) > 14:
                lines.append(f"… 외 {len(queue) - 14}개")
            answer = QMessageBox.question(
                self, "하나씩 이어서",
                f"안 쓰는 창 {len(idle_hwnds)}개를 닫고, 풀린 계정 {len(queue)}개를 한 번에 하나씩 이어서 할까요?\n\n"
                + (("닫을 창: " + ", ".join(self.label(h) for h in idle_hwnds[:12])
                    + (f" 외 {len(idle_hwnds) - 12}개" if len(idle_hwnds) > 12 else "") + "\n\n") if idle_hwnds else "")
                + "\n".join(lines)
                + "\n\n1단계 단추 길('계속'·'다시 시도' 등)만 누르고 글자는 입력하지 않습니다. 답이 끝나면 창을 닫고 다음 계정으로 넘어갑니다.")
            if answer != QMessageBox.StandardButton.Yes:
                return 0
        if idle_hwnds:
            paused_states = {}
            for h in idle_hwnds:
                k = self.windows[h]["key"]
                if self.is_hard_pause(k) or (self.replies.get(h) or {}).get("status") == "일시 중지" or self.closed_state(k):
                    paused_states[h] = self.window_close_record(h)
            if paused_states:
                self.remember_close_states(paused_states)
            automation_log("하나씩 이어서 — 안 쓰는 창 닫기", [f"{self.label(h)}" for h in idle_hwnds])
            self.close_now(idle_hwnds)
        conc = max(1, min(3, int(self.cfg.get("one_by_one_concurrency", 1) or 1)))
        total = len(queue)
        self.one_by_one = {
            "queue": queue,
            "total": total,
            "done": 0,
            "active": {},
            "closing": set(idle_hwnds),
            "concurrency": conc,
            "started_at": time.time(),
        }
        automation_log("하나씩 이어서 시작", [f"총 {total}개 (동시 {conc}개) · 안 쓰는 창 {len(idle_hwnds)}개 닫음"])
        self.step_one_by_one()
        self.update_pause_summary(datetime.now())
        self._dashboard_at = 0.0
        return total

    def stop_one_by_one(self) -> None:
        if not self.one_by_one:
            return
        done, total = self.one_by_one["done"], self.one_by_one["total"]
        self.one_by_one = None
        self._continue_dispatched.clear()
        automation_log("하나씩 이어서 멈춤", [f"{done}/{total} 처리 후 멈춤"])
        self.statusBar().showMessage(f"하나씩 이어서 멈춤 ({done}/{total})", 8000)
        self.update_pause_summary(datetime.now())
        self._dashboard_at = 0.0

    def _wake_one_by_one(self, hwnd: int) -> None:
        if not self.one_by_one or hwnd not in self.windows:
            return
        previous = win32gui.GetForegroundWindow()
        chat = None
        try:
            if activate(hwnd):
                for _ in range(16):
                    time.sleep(0.5)
                    QApplication.processEvents()
                    chat = read_messages(hwnd)
                    if chat is not None and (chat["messages"] or chat["streaming"]):
                        break
            if chat is not None:
                self.update_reply(hwnd, chat)
        except Exception:
            pass
        finally:
            keep_foreground(previous)
        if self.one_by_one:
            self.step_one_by_one()

    def _close_one_by_one_window(self, hwnd: int, reason: str, record_spent: bool = False) -> None:
        if hwnd not in self.windows:
            return
        if record_spent:
            self.note_spent(hwnd)
        else:
            rec = self.window_close_record(hwnd, fresh=False)
            if self.needs_close_wake(hwnd, rec):
                self.wake_for_close(hwnd)
        automation_log("하나씩 이어서 — 창 닫기", [f"{self.label(hwnd)} — {reason}"])
        self.close_now([hwnd])
        if self.one_by_one:
            self.one_by_one["closing"].add(hwnd)

    def _finish_one_by_one(self, key: str, reason: str) -> None:
        state = self.one_by_one
        if not state:
            return
        if state["active"].pop(key, None) is not None:
            self._continue_dispatched.discard(key)
            state["done"] += 1
            automation_log("하나씩 이어서 — 계정 끝", [f"{self.work_label(key)} — {reason} ({state['done']}/{state['total']})"])
            self._dashboard_at = 0.0

    def step_one_by_one(self, now: float | None = None) -> None:
        """'하나씩 이어서' 진행 한 걸음 — 열린 계정 답이 끝나면 닫고 다음 계정을 연다(ISSUE-120)."""
        state = self.one_by_one
        if not state:
            return
        now = time.time() if now is None else now
        state["closing"] &= set(self.windows)
        for key, info in list(state["active"].items()):
            hwnds = [h for h, st in self.windows.items() if st.get("key") == key and h not in state["closing"]]
            if info.get("hwnd") and info["hwnd"] not in self.windows:
                self._finish_one_by_one(key, "창 닫힘")
                continue
            if now - info["started_at"] >= 1800:   # 한 계정 최대 30분(ISSUE-120)
                if hwnds:
                    self._close_one_by_one_window(hwnds[0], "30분 초과")
                self._finish_one_by_one(key, "30분 초과")
                continue
            if not hwnds:
                if key not in self.pending_continue and not any(q[0] == key for q in self.launch_queue) and now - info["started_at"] >= 10:
                    self._finish_one_by_one(key, "창이 안 뜸")
                continue
            hwnd = prioritize_claude_hwnds(hwnds)[0]
            info["hwnd"] = hwnd
            if self.is_hard_pause(key):
                self._close_one_by_one_window(hwnd, "다시 소진됨", record_spent=True)
                self._finish_one_by_one(key, "다시 소진됨")
                continue
            reply = self.replies.get(hwnd) or {}
            status = reply.get("status", "")
            if info["phase"] == "opening":
                if status == "답하는 중":
                    self.pending_continue.pop(key, None)
                    self.pending_send.discard(key)
                    self.pending_woken.discard(key)
                    self.pending_url.pop(key, None)
                    self.spent_handled(hwnd)
                    info["phase"] = "waiting"
                    info["pressed_at"] = now
                    info["before_sig"] = (status, reply.get("last_text", ""))
                    continue
                if key in self.pending_continue or key in self._continue_dispatched:
                    continue
                res, res_at = self._last_continue_result.get(key, ("none", now))
                if key in self.manual_continue or res in ("none", "error"):
                    self._close_one_by_one_window(hwnd, "단추 없음(건너뜀)")
                    self._finish_one_by_one(key, "단추 없음(건너뜀)")
                else:
                    info["phase"] = "waiting"
                    info["pressed_at"] = min(res_at, now)
                    info["before_sig"] = (status, reply.get("last_text", ""))
            elif info["phase"] == "waiting":
                seen = reply.get("seen")
                sig = (status, reply.get("last_text", ""))
                fresh = (seen is not None and seen > info["pressed_at"]) or (seen is None and sig != info.get("before_sig"))
                if not fresh:
                    if now - info["pressed_at"] >= 40 and not info["woken"]:
                        info["woken"] = True
                        self.when_idle(hwnd, lambda h=hwnd: self._wake_one_by_one(h))
                    continue
                if status == "일시 중지":
                    self._close_one_by_one_window(hwnd, "다시 소진됨", record_spent=True)
                    self._finish_one_by_one(key, "다시 소진됨")
                elif status in ("끝남", "내 답 필요"):
                    self._close_one_by_one_window(hwnd, status)
                    self._finish_one_by_one(key, status)
                elif status == "보낸 뒤 대기":
                    if (unpainted_chat(reply.get("chat")) or reply.get("sleeping")) and not info["woken"] and now - info["pressed_at"] >= 20:
                        info["woken"] = True
                        self.when_idle(hwnd, lambda h=hwnd: self._wake_one_by_one(h))
                    elif now - info["pressed_at"] >= 60:
                        self._close_one_by_one_window(hwnd, "중단됨")
                        self._finish_one_by_one(key, "중단됨")

        while len(state["active"]) < state["concurrency"] and state["queue"]:
            key, url, record = state["queue"][0]
            if any(self.windows.get(h, {}).get("key") == key for h in state["closing"]):
                break   # 방금 닫기 보낸 같은 계정 창이 목록에서 빠진 뒤 연다
            state["queue"].pop(0)
            if self.is_hard_pause(key):
                state["done"] += 1
                automation_log("하나씩 이어서 — 건너뜀", [f"{self.work_label(key)} — 아직 일시 중지 중"])
                continue
            existing = [h for h, st in self.windows.items() if st.get("key") == key and h not in state["closing"]]
            self._last_continue_result.pop(key, None)
            self._continue_dispatched.discard(key)
            state["active"][key] = {
                "url": url, "hwnd": existing[0] if existing else None, "phase": "opening",
                "started_at": now, "pressed_at": 0.0, "woken": False, "before_sig": None,
            }
            if existing:
                self.continue_spent_open([(key, prioritize_claude_hwnds(existing)[0], url, record)])
            else:
                self.resume_accounts([(key, url)], continue_interrupted=True)

        if not state["queue"] and not state["active"]:
            total = state["total"]
            self.one_by_one = None
            automation_log("하나씩 이어서 완료", [f"총 {total}개 처리"])
            self.notify("▶ 하나씩 이어서 완료", f"{total}개 계정을 하나씩 확인했습니다.")
            self.statusBar().showMessage(f"하나씩 이어서 완료 ({total}개)", 10000)
        else:
            cur = min(state["done"] + 1, state["total"])
            self.statusBar().showMessage(f"▶ 하나씩 이어서 {cur}/{state['total']} 진행 중…", 10000)
        self.update_pause_summary(datetime.now())
    def spent_schedule(self, now_dt: datetime | None = None) -> dict | None:
        """살아 있는 예약 {date, time} — 날짜가 지났으면 None."""
        s = self.cfg.get("spent_schedule")
        today = (now_dt or datetime.now()).date().isoformat()
        if (isinstance(s, dict) and str(s.get("date") or "") >= today
                and re.fullmatch(r"\d\d:\d\d", str(s.get("time") or ""))):
            return s
        return None

    def set_spent_schedule(self, hhmm: str, now_dt: datetime | None = None) -> str:
        """hhmm='14:00' 이면 예약(이미 지난 시각이면 내일), '' 이면 취소. 공유 설정이라 어느 PC 에서 걸어도 같다."""
        now_dt = now_dt or datetime.now()
        if not hhmm:
            self.cfg.pop("spent_schedule", None)
            note = "⏰ 예약 취소"
        else:
            day = now_dt.date() if hhmm >= now_dt.strftime("%H:%M") else now_dt.date() + timedelta(days=1)
            self.cfg["spent_schedule"] = {"date": day.isoformat(), "time": hhmm}
            note = f"⏰ {day:%m-%d} {hhmm}부터 그날 풀리는 소진 계정을 저절로 열고 이어서"
        automation_log("소진 풀린 것 시각 예약", [note])
        self.save()
        self._dashboard_at = 0.0
        self._state_cache = None
        return note

    def ask_spent_schedule(self) -> None:
        text, ok = QInputDialog.getText(self, "소진 풀린 것 시각 예약",
                                        "몇 시부터 저절로 열고 이어서 할까요? (예: 14:00)\n"
                                        "그 시각부터 그날 안에 풀리는 것을, 키보드·마우스를 1분 안 쓸 때 엽니다.", text="14:00")
        m = re.fullmatch(r"(\d{1,2}):?(\d{2})", text.strip()) if ok else None
        if m and int(m[1]) < 24 and int(m[2]) < 60:
            self.statusBar().showMessage(self.set_spent_schedule(f"{int(m[1]):02d}:{m[2]}"), 10000)
        elif ok:
            self.statusBar().showMessage("14:00 처럼 적어 주세요.", 8000)

    def sync_wake_task(self, s: dict | None, now_dt: datetime) -> None:
        """예약 2분 전에 이 PC 를 깨우는 작업을 맞춘다 — 예약이 있으면 등록, 없거나 지났으면 지움.
        어느 PC 가 그때 저장 담당일지 몰라 매니저가 켜진 PC 마다 등록(담당이 아닌 PC 는 깨었다가 다시 잠든다)."""
        want = None
        if s:
            when = datetime.fromisoformat(f"{s['date']}T{s['time']}") - timedelta(minutes=2)
            want = when if when > now_dt else None
        key = want.isoformat(timespec="minutes") if want else ""
        if key == self._wake_at:
            return
        before, self._wake_at = self._wake_at, key

        def work(w=want):
            ok = set_wake_task(w)
            if w or before:
                automation_log("시각 예약 깨우기", [(f"⏰ {w:%m-%d %H:%M} 에 PC 깨우기 등록" if w else "⏰ PC 깨우기 작업 지움")
                                                + ("" if ok else " — 실패(작업 스케줄러)")])
        run_in_background(work)

    def run_spent_schedule(self) -> None:
        """예약 시각이 지났으면 풀린 소진 계정을 연다 — 저장 담당 PC(지금 사람이 쓰는 PC)만, 사람이 1분 손 뗐을 때.
        연 계정은 닫을 때 기록이 '다시 열림'이 되어 다시 안 연다. 그날 안에 늦게 풀리는 것도 풀리는 대로."""
        now_dt = datetime.now()
        s = self.spent_schedule(now_dt)
        # 예약이 있고 닫아 둔 소진 계정이 남아 있는 동안은 PC 가 잠들지 않게 — 12-05 14:00 예약이 09:22 절전으로 안 된 일
        self.sync_wake_task(s, now_dt)
        awake = bool(s) and self.writer_role and any(self.closed_state(k) for k in self.profile_info if not self.is_memo(k))
        if awake != self._awake:
            self._awake = awake
            keep_system_awake(awake)
            automation_log("시각 예약 절전 막기", ["⏰ 예약을 기다리는 동안 PC 가 잠들지 않게 함(화면은 꺼짐)" if awake
                                               else "⏰ 기다릴 것이 없어 절전 막기 풂"])
        scheduled = bool(s and s["date"] == now_dt.date().isoformat() and now_dt.strftime("%H:%M") >= s["time"]
                         and self.writer_role and user_idle_seconds() >= writer_lock.TAKEOVER_INPUT_SEC
                         and self.spent_count(now_dt))
        if scheduled:
            n = self.resume_spent(confirm=False)
            if n:
                automation_log("시각 예약 실행", [f"⏰ {s['time']} 예약 — 소진된 {n}개 이어서"])
                self.dashboard_note(0, f"⏰ {s['time']} 예약: 소진된 {n}개를 이어서 — 닫힌 것은 창이 차례로 뜹니다")
                self._dashboard_at = 0.0
        else:
            n = 0
        if not scheduled:
            self._run_auto_resume(now_dt.timestamp())

    def _auto_resume_busy(self, now: float) -> bool:
        return bool(
            self.resume_session or self.pending_continue or self.launch_queue
            or self._resume_reply_watch or self._resume_typing_queue or self._resume_typing_active
            or getattr(self, "_reply_sending", False) or self._reply_queue_busy(now)
            or getattr(self, "_assign_sending", False) or getattr(self, "_assign_queue", None)
            or (getattr(self, "_assign_timer", None) and self._assign_timer.isActive())
            or self.one_by_one
        )

    def _auto_resume_handoff(self, key: str, record: dict) -> str:
        group = self.group_of_key(key)
        if not group or group == UNGROUPED:
            return ""
        status = self.cfg.get("work_status") or {}
        own = status.get(self.sid(key)) if isinstance(status, dict) else None
        texts = []
        if isinstance(own, dict):   # '끝낸 것' 의 번호는 하던 일이 아니다
            texts.extend(str(own.get(field) or "") for field in work_board.FIELDS if field != "done")
        task_no = next((work_board._extract_task_no(text) for text in texts
                        if work_board._extract_task_no(text)), None)
        if not task_no:
            task_no = work_board._extract_task_no(str(record.get("title") or ""))
        spent_at = record.get("closed") or record.get("at")
        try:
            spent_ts = datetime.fromisoformat(str(spent_at)).timestamp()
        except (TypeError, ValueError):
            spent_ts = None
        if not task_no or spent_ts is None:
            return ""
        task_key = f"{group}:{task_no}"
        claims = []
        for sid, item in status.items():
            if not isinstance(item, dict) or sid == self.sid(key):
                continue
            other_key = self.local_key(sid)
            if not other_key or self.group_of_key(other_key) != group:
                continue
            their_key = next((work_board._extract_task_no(str(item.get(field) or ""))
                              for field in work_board.FIELDS
                              if work_board._extract_task_no(str(item.get(field) or ""))), None)
            if their_key == task_no:
                try:
                    at = datetime.fromisoformat(str(item.get("at") or "")).timestamp()
                except (TypeError, ValueError):
                    continue
                claims.append({"sid": sid, "task_key": task_key, "at": at})
        return auto_resume.handed_off(task_key, self.sid(key), spent_ts, claims)

    def _run_auto_resume(self, now: float) -> int:
        """이미 읽은 메모리 상태만 보고 풀린 계정을 저절로 이어 간다. 화면 스레드에서 파일/UIA를 읽지 않는다."""
        try:
            if self._auto_resume_cooldown is None:
                cooldown = auto_resume.Cooldown()
                path = state_log.state_dir() / "auto_resume.json"
                try:
                    cooldown.load(json.loads(path.read_text(encoding="utf-8")), now)
                except (OSError, ValueError, TypeError):
                    cooldown.load({}, now)
                self._auto_resume_cooldown = cooldown
                self._auto_resume_path = path
            candidates = self.spent_targets(datetime.fromtimestamp(now)) + self.spent_open_targets(datetime.fromtimestamp(now))
            eligible = []
            for row in candidates:
                key, record = row[0], row[-1]
                if record.get("state") not in ("interrupted", "unknown"):
                    continue
                if not self.group_of_key(key) or self.group_of_key(key) == UNGROUPED or self.is_memo(key) or self.is_claude_excluded(key):
                    continue
                if len(row) == 4 and (self.replies.get(row[1]) or {}).get("status") == "답하는 중":
                    continue
                eligible.append((key, record))
            ok, _why = auto_resume.should_run(
                self.cfg.get("auto_resume", True), self.writer_role, user_idle_seconds(), len(eligible),
                self._auto_resume_busy(now), writer_lock.TAKEOVER_INPUT_SEC,
            )
            if not ok:
                return 0
            targets = []
            handed = []
            for key, record in eligible:
                sid = self.sid(key)
                if not self._auto_resume_cooldown.ok(sid, now):
                    continue
                who = self._auto_resume_handoff(key, record)
                if who:
                    self.mark_close_record_opened(key)
                    handed.append((key, who))
                    continue
                targets.append((key, record))
            if handed:
                self.save()
                automation_log("손뗌 (ISSUE-187)", [f"{self.short_name(self.sid(key))} — {self.short_name(sid)} 가 이어받음"
                                                    for key, sid in handed])
            if not targets:
                return 0
            shut = {row[0] for row in candidates if len(row) == 3}
            waiting = [t for t in targets if t[0] in shut]
            need = auto_resume.slots_needed(int(self.pc_limit("max_windows", 0)),
                                            len(self.windows) + len(self.launch_queue), len(waiting))
            if need:   # 자리가 있는 만큼만 — 나머지는 기록·쿨다운 없이 자리를 비우고 다음 차례에
                late = {key for key, _r in waiting[len(waiting) - min(need, len(waiting)):]}
                targets = [t for t in targets if t[0] not in late]
                self._free_slots(need, now=now, on_done=lambda closed, n=len(late): self._note_auto_resume_wait(n - len(closed)))
            else:
                self._note_auto_resume_wait(0)
            if not targets:
                return 0
            self._auto_resume_prev_cd = {}
            for key, _record in targets:
                sid = self.sid(key)
                self._auto_resume_prev_cd[sid] = self._auto_resume_cooldown._last.get(sid)
                self._auto_resume_cooldown.note(sid, now)
            write_json_atomic(self._auto_resume_path, self._auto_resume_cooldown.dump())
            for key, _record in targets:
                self._auto_resume_started[key] = now
            names = [self.short_name(self.sid(key)) for key, _record in targets]
            automation_log("저절로 이어서 (ISSUE-187)", names)
            return self.resume_spent(confirm=False, only={key for key, _record in targets}, auto=True)
        except Exception as exc:
            diag_log.record_event("auto_resume_error", component="manager", error_type=type(exc).__name__)
            return 0

    def _unmark_auto_resume_deferred(self, keys: list[str]) -> None:
        """자리 없음으로 미룬 계정은 쿨다운·시작 시각 기록을 되돌려 다음 차례에 다시 보게 한다(ISSUE-187)."""
        if not keys:
            return
        prev_map = getattr(self, "_auto_resume_prev_cd", None) or {}
        cd = getattr(self, "_auto_resume_cooldown", None)
        changed = False
        for key in keys:
            self._auto_resume_started.pop(key, None)
            if cd is None:
                continue
            sid = str(self.sid(key) or "").strip()
            if not sid:
                continue
            if sid in prev_map:
                old = prev_map.pop(sid)
                if old is None:
                    if cd._last.pop(sid, None) is not None:
                        changed = True
                else:
                    cd._last[sid] = old
                    changed = True
            elif cd._last.pop(sid, None) is not None:
                changed = True
        if changed and getattr(self, "_auto_resume_path", None):
            try:
                write_json_atomic(self._auto_resume_path, cd.dump())
            except OSError:
                pass

    def _note_auto_resume_wait(self, count: int) -> None:
        n = max(0, int(count))
        prev = getattr(self, "_auto_resume_wait_count", 0)
        self._auto_resume_wait_count = n
        if n != prev and n > 0:
            automation_log(f"저절로 이어서 — 자리 없음 {n}개 기다림 (ISSUE-187)", [])

    def _window_slot_info(self, hwnd: int, now: float, *, draft: str | None = "") -> dict:
        """창 하나를 자리 비우기 판단(auto_resume.windows_to_close) 입력으로 바꾼다(ISSUE-187)."""
        st = self.windows.get(hwnd) or {}
        key = str(st.get("key") or "").strip()
        if not key:
            return {"hwnd": hwnd, "work_group": False}
        work_group = bool(self.front_target(key))
        reply = self.replies.get(hwnd) or {}
        chat = reply.get("chat") or {}
        messages = chat.get("messages") or []
        streaming = bool(chat.get("streaming") or reply.get("status") == "답하는 중")
        last_msg = messages[-1] if messages else None
        last_claude = str(last_msg.get("text") or "") if (isinstance(last_msg, dict) and last_msg.get("who") == "Claude") else ""
        if streaming:
            finish_state = ""
        elif reply.get("status") == "내 답 필요":
            finish_state = "asking"
        elif last_claude:
            finish_state = reply_finish_state(last_claude)[0]
        else:
            finish_state = ""
        finished_at = reply.get("still_since")
        foreground = is_foreground_window(hwnd)
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        sid = str(self.sid(key) or "").strip()
        queued = bool(isinstance(todos, dict) and sid and line_up.counts(todos).get(sid, 0) > 0)
        if not queued:
            for job in getattr(self, "_assign_queue", None) or ():
                if str(job.get("who_key") or "").strip() == key:
                    queued = True
                    break
        if not queued:
            for meta in (getattr(self, "_assign_queue_urls", None) or {}).values():
                if isinstance(meta, dict) and str(meta.get("key") or "").strip() == key:
                    queued = True
                    break
        pending_reply = False
        rq = getattr(self, "send_queue", None)
        raw_url = str(st.get("chat_url") or "").strip()
        win_url = extract_chat_url(raw_url) or raw_url
        if rq is not None:
            sending_url = str(getattr(rq, "_sending_url", "") or "").strip()
            if sending_url and win_url and sending_url == win_url:
                pending_reply = True
            if not pending_reply:
                for it in getattr(rq, "_items", ()):
                    it_key = str(getattr(it, "key", "") or "").strip()
                    it_url = str(getattr(it, "url", "") or "").strip()
                    if (it_key and it_key == key) or (it_url and win_url and it_url == win_url):
                        pending_reply = True
                        break
        if not pending_reply:
            pending_reply = (
                self.is_resuming(key)
                or bool(self.resume_session and key in self.resume_session.get("active", ()))
                or key in getattr(self, "_continue_dispatched", ())
                or key in getattr(self, "pending_url", ())
                or hwnd in getattr(self, "_resume_waking", ())
            )
        return {
            "hwnd": hwnd,
            "work_group": work_group,
            "finish_state": finish_state,
            "finished_at": finished_at,
            "foreground": foreground,
            "draft": draft,
            "queued": queued,
            "pending_reply": pending_reply,
            "streaming": streaming,
        }

    def _spare_paused(self) -> list[int]:
        """지금 닫아도 되는 일시 중지 창 — 닫을 때 상태를 못 읽어 '모름'이 될 창·이어서 중·앞 창은 뺀다(ISSUE-190)."""
        return [h for h in self.paused_windows()
                if h in self.windows and self.front_target(self.windows[h]["key"]) and not is_foreground_window(h)
                and not self.is_resuming(self.windows[h]["key"])
                and not self.needs_close_wake(h, self.window_close_record(h, fresh=False))]

    def _free_slots(self, need: int, *, now: float | None = None, on_done=None, hurry: bool = False) -> list[int]:
        """자리가 모자랄 때 일 그룹의 끝난 창을 오래된 순으로 골라 입력칸을 백그라운드에서 읽은 뒤 닫는다(ISSUE-187).
        hurry = 선생님이 단추로 이어서 하는 중 — 일시 중지 창부터, 끝난 지 1분만 넘어도 닫고 손 뗌을 기다리지 않는다(ISSUE-190)."""
        if need <= 0:
            if on_done is not None:
                on_done([])
            return []
        if getattr(self, "_slot_free_busy", False):
            return []
        ts = time.time() if now is None else float(now)
        prelim = [self._window_slot_info(h, ts, draft="") for h in list(self.windows)]
        paused = self._spare_paused() if hurry else []
        candidate_hwnds = paused + [h for h in auto_resume.windows_to_close(
            prelim, len(prelim), ts, SPARE_AFTER_SECONDS if hurry else auto_resume.CLOSE_AFTER_SECONDS) if h not in paused]
        if not candidate_hwnds:
            if on_done is not None:
                on_done([])
            return []
        self._slot_free_busy = True
        result_holder: list[int] = []

        def _read() -> dict[int, str | None]:
            def _do() -> dict[int, str | None]:
                drafts: dict[int, str | None] = {}
                ok_count = 0
                for h in candidate_hwnds:
                    draft = read_input_draft(h)
                    drafts[h] = draft
                    if draft == "" or (draft is None and h in paused):   # 일시 중지 화면은 입력칸이 없을 수 있음
                        ok_count += 1
                        if ok_count >= need:
                            break
                return drafts

            try:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    return _do()
            except Exception:
                return _do()

        job = BackgroundCall(_read)
        jobs = self.__dict__.setdefault("_slot_free_jobs", set())
        jobs.add(job)
        job.signals.finished.connect(
            lambda payload, j=job, n=need, cb=on_done, holder=result_holder: self._on_free_slots_read(j, payload, n, cb, holder, hurry)
        )
        QThreadPool.globalInstance().start(job)
        return list(result_holder)

    def _on_free_slots_read(self, job: BackgroundCall, payload: tuple, need: int, on_done, result_holder: list[int],
                            hurry: bool = False) -> None:
        self._slot_free_busy = False
        getattr(self, "_slot_free_jobs", set()).discard(job)
        ok, drafts, _err, _ms = payload
        if not ok or not isinstance(drafts, dict):
            if on_done is not None:
                on_done([])
            return
        if not hurry and user_idle_seconds() < writer_lock.TAKEOVER_INPUT_SEC:
            if on_done is not None:
                on_done([])
            return
        now = time.time()
        paused = [h for h in (self._spare_paused() if hurry else []) if h in drafts and not drafts[h]][:need]
        refreshed = [
            self._window_slot_info(h, now, draft=draft)
            for h, draft in drafts.items()
            if h in self.windows
        ]
        finished = auto_resume.windows_to_close([w for w in refreshed if w["hwnd"] not in paused], need - len(paused), now,
                                                SPARE_AFTER_SECONDS if hurry else auto_resume.CLOSE_AFTER_SECONDS)
        to_close = paused + finished
        if to_close:
            close_names = {h: self.label(h) for h in to_close}
            if paused:   # 풀리면 다시 이어 갈 수 있게 닫기 전에 상태를 적음
                self.remember_close_states({h: self.window_close_record(h, fresh=False) for h in paused})
            self.close_now(to_close)
            for h in to_close:
                confirm_signal(187, f"끝난 창 닫아 자리 비움: {close_names[h]}", cooldown=0)
            result_holder.extend(to_close)
        if on_done is not None:
            on_done(to_close)

    def drop_stale_close_record(self, key: str, chat: dict | None = None, chat_url: str = "") -> None:
        """그 계정 창을 (이어서 열기가 아닌 다른 방법으로) 다시 열어 **일을 이어 갔으면** 닫을 때 기록은 지난 것 — '다시 열림'.
        일을 이어 간 표시: Claude 가 답하는 중이거나, 닫을 때 그 대화의 마지막 답이 바뀜. 다른 일로 잠깐 켜서 보기만 하고
        끄면 기록을 남겨 둔다(교사 2026-12-06 "다른 할 거 있어서 다시 켰다가 내가 끄니 까먹는 것 같다").
        닫은 직후 도착한 읽기 결과로 방금 기록을 지우지 않게 3분은 둔다."""
        record = self.closed_state(key)
        if not record or not chat:
            return
        try:
            age = (datetime.now() - datetime.fromisoformat(str(record.get("at")))).total_seconds()
        except ValueError:
            age = 1e9
        says = [m for m in chat.get("messages", []) if m.get("who") == "Claude"]
        last = " ".join(str(says[-1].get("text") or "").split())[-120:] if says else ""
        here = extract_chat_url(chat_url)
        same_chat = bool(here) and here == extract_chat_url(str(record.get("url") or ""))
        if self.spent_waiting(key):   # 아직 일시 중지 중 — 일을 이어 갔을 리 없다. 토큰이 끝나며 잘린 답의 마지막 모습을
            if same_chat and last and last != record.get("last") and not chat.get("streaming"):   # 적어 두어 풀린 뒤 '바뀜'으로 오인하지 않게(ISSUE-077)
                record["last"] = last
                self.save()
            return
        worked = bool(chat.get("streaming")) or bool(same_chat and record.get("last") and last and last != record["last"])
        if age > 180 and worked:
            self.mark_close_record_opened(key)
            self.save()

    def remember_close_states(self, states: dict[int, dict]) -> None:
        best: dict[str, dict] = {}   # 같은 계정 창이 여럿이면 '중단됨' 쪽을 남김
        for hwnd, record in states.items():
            key = self.windows.get(hwnd, {}).get("key")
            if not key:
                continue
            sid = self.sid(key)
            if sid not in best or CLOSE_STATE_ORDER.index(record["state"]) < CLOSE_STATE_ORDER.index(best[sid]["state"]):
                best[sid] = record
        for sid, record in best.items():   # 다시 닫았는데 이번엔 대화를 못 읽었으면 앞 기록의 대화·상태를 이어받음(12-05 171)
            old = self.cfg.get("closed_states", {}).get(sid)
            if live_close_record(old) and record["state"] == "unknown" and not record.get("last"):
                best[sid] = {**record, "state": old.get("state", "unknown"), "url": old.get("url") or record["url"],
                             "title": old.get("title") or record["title"], "last": old.get("last", ""),
                             "how": f"{record['how']} → 앞 기록 이어받음"}
        self.cfg.setdefault("closed_states", {}).update(best)
        n = sum(1 for r in states.values() if r["state"] == "interrupted")
        self.save()
        if n:
            self.statusBar().showMessage(f"닫은 창 중 {n}개는 작업 중 중단됨으로 기억했습니다 — 풀리면 '열기'에서 바로 이어서 시킬 수 있어요.", 15000)

    def note_spent(self, hwnd: int) -> None:
        """토큰이 끝난(일시 중지) 것을 본 순간 그 계정에 소진 기록을 남긴다 — '일시 중지 일괄 닫기'가 아니라 X·Chrome 끄기·
        다른 PC 에서 닫아도 풀린 뒤 '이어서'에서 빠지지 않게(ISSUE-077). 이미 살아 있는 기록이 있으면 풀리는 시각만 고친다."""
        key = (self.windows.get(hwnd) or {}).get("key")
        if not key or self.is_memo(key) or self.is_claude_excluded(key):
            return
        sid = self.sid(key)
        resume = self.pause_of(key)
        old = self.closed_state(key)
        if old:
            if resume and old.get("resume") != resume.isoformat(timespec="minutes"):
                old["resume"] = resume.isoformat(timespec="minutes")
                self.save()
            return
        record = {**self.window_close_record(hwnd, fresh=False), "how": "소진 감지"}
        self.cfg.setdefault("closed_states", {})[sid] = record
        automation_log("소진 기록", [f"{self.label(hwnd)} — {CLOSE_STATE_LABEL[record['state']]}"
                                     + (f" · {record['title']}" if record["title"] else "")
                                     + (f" · {record['resume'][11:]} 풀림" if record["resume"] else "")])
        self.save()

    def note_returned_worked(self, key: str) -> None:
        """한도가 풀린 뒤 Claude 가 답하는 것을 봤으면 '다시 쓸 수 있어요' 표시를 치운다 — 다시 일하는 계정이
        '내가 할 일'에 계속 남아 목록이 길어지던 것(ISSUE-078). 아직 일시 중지 중이면 그대로."""
        sid = self.sid(key)
        handled = self.cfg.setdefault("returned_handled", [])
        if sid in self.cfg.get("returned_pauses", {}) and sid not in handled and not self.pause_of(key):
            handled.append(sid)
            self.save()

    def spent_handled(self, hwnd: int) -> None:
        """이어 가기 단계를 마친 계정 — 소진 기록에 '다시 열림'을 적어 목록에서 뺀다(ISSUE-077)."""
        key = (self.windows.get(hwnd) or {}).get("key")
        if key and self.closed_state(key):
            self.mark_close_record_opened(key)
            self.save()

    def closed_state(self, key: str) -> dict | None:
        record = self.cfg.get("closed_states", {}).get(self.sid(key))
        return record if live_close_record(record) else None

    def mark_close_record_opened(self, key: str) -> None:
        """소진 기록을 지우지 않고 '다시 열림' 시각을 적는다 — OneDrive 가 옛 파일을 되돌려도 늦은 쪽이 이기게(ISSUE-065)."""
        record = self.cfg.get("closed_states", {}).get(self.sid(key))
        if isinstance(record, dict) and not record.get("opened"):
            record["opened"] = datetime.now().isoformat(timespec="minutes")

    def _resume_hwnd_for(self, key: str) -> int | None:
        hwnds = [h for h, st in self.windows.items() if st.get("key") == key]
        if not hwnds:
            return None
        return prioritize_claude_hwnds(hwnds)[0]

    def _resume_item(self, key: str) -> dict | None:
        session = self.resume_session
        if not session:
            return None
        return session["items"].get(key)

    def _resume_label(self, key: str, hwnd: int | None = None) -> str:
        if hwnd is not None and hwnd in self.windows:
            return self.label(hwnd)
        return self.profiles.get(key, self.work_label(key))

    @staticmethod
    def _fmt_resume_sec(req_at: float | None, ts: float | None) -> str:
        if req_at is None or ts is None:
            return "-"
        return f"{max(0.0, ts - req_at):.0f}초"

    def _resume_user_blocks(self) -> bool:
        """사람이 입력 중이라 깨우기·입력을 미룰까 — 소진 이어서를 누른 뒤 1분 안이면 미루지 않는다(ISSUE-180)."""
        if time.time() < getattr(self, "_resume_force_until", 0.0):
            return False
        return user_idle_seconds() < TYPING_IDLE

    def is_resuming(self, key: str | None) -> bool:
        """소진 이어서가 그 계정을 처리하는 중인가(트리 '⏳ 이어서 중' 표시, ISSUE-180)."""
        if not key:
            return False
        if key in self.pending_continue or key in self._resume_reply_watch:
            return True
        if self._resume_typing_active and self._resume_typing_active.get("key") == key:
            return True
        return any(it.get("key") == key for it in self._resume_typing_queue)

    def _ensure_resume_timer(self) -> None:
        timer = getattr(self, "resume_timer", None)
        if timer is None:
            return
        need = bool(
            self.pending_continue
            or self._resume_reply_watch
            or self._resume_typing_queue
            or self._resume_typing_active
            or self._resume_waking
            or (self.resume_session and self.resume_session.get("active"))
        )
        if need:
            if not timer.isActive():
                timer.start()
        elif timer.isActive():
            timer.stop()

    def _start_resume_session(self, keys: list[str], *, url_first: bool = False, force: bool = True,
                              auto: bool = False,
                              urls: dict[str, str] | None = None,
                              queued_items: list[tuple[str, str]] | None = None,
                              active_keys: list[str] | None = None,
                              opened_now: dict[str, float] | None = None) -> dict:
        now = time.time()
        if force:
            self._resume_force_until = now + RESUME_FORCE_SEC   # 누른 뒤 1분은 입력 중이어도 바로(ISSUE-180)
        session = self.resume_session
        if not session:
            session = {
                "started_at": now,
                "total": 0,
                "queue": [],
                "active": set(),
                "items": {},
                "counts": {"ok": 0, "none": 0, "fail": 0},
                "url_first": url_first,
                "auto": bool(auto),
            }
            self.resume_session = session
            self._room_empty = False
        else:
            if url_first:
                session["url_first"] = True
            if force:
                session["auto"] = False
            elif auto:
                session["auto"] = True
        for key in keys:
            existing = session["items"].get(key)
            clean_url = extract_chat_url(str((urls or {}).get(key) or "")) or str((urls or {}).get(key) or "").strip()
            if existing is None:
                session["items"][key] = {
                    "req_at": now,
                    "opened_at": (opened_now or {}).get(key),
                    "read_at": None,
                    "acted_at": None,
                    "done": False,
                    "result": "",
                    "url": clean_url,
                    "retried": False,
                    "retry_pending": False,
                }
                session["total"] += 1
            elif existing.get("done"):
                session["items"][key] = {
                    "req_at": now,
                    "opened_at": (opened_now or {}).get(key),
                    "read_at": None,
                    "acted_at": None,
                    "done": False,
                    "result": "",
                    "url": clean_url,
                    "retried": False,
                    "retry_pending": False,
                }
            else:
                if opened_now and key in opened_now and existing.get("opened_at") is None:
                    existing["opened_at"] = opened_now[key]
                if clean_url and not existing.get("url"):
                    existing["url"] = clean_url
        if queued_items:
            session["queue"].extend(queued_items)
        if active_keys:
            session["active"].update(active_keys)
        return session

    def _resume_mark_opened(self, key: str, now: float | None = None, *, reset_deadline: bool = True) -> None:
        ts = time.time() if now is None else now
        if key not in self._resume_opened_at:
            self._resume_opened_at[key] = ts
            if reset_deadline and key in self.pending_continue:
                self.pending_continue[key] = ts + RESUME_WINDOW_TIMEOUT
        item = self._resume_item(key)
        if item and item.get("opened_at") is None:
            item["opened_at"] = self._resume_opened_at[key]

    def _resume_mark_read(self, key: str, now: float | None = None) -> None:
        item = self._resume_item(key)
        if item and item.get("read_at") is None:
            item["read_at"] = time.time() if now is None else now

    def _resume_mark_acted(self, key: str, now: float | None = None) -> None:
        item = self._resume_item(key)
        if item and item.get("acted_at") is None:
            item["acted_at"] = time.time() if now is None else now

    def _resume_cleanup_key(self, key: str) -> None:
        self.pending_continue.pop(key, None)
        self.pending_send.discard(key)
        self.pending_alive.discard(key)
        self.pending_woken.discard(key)
        self.pending_url.pop(key, None)
        self._continue_dispatched.discard(key)
        self._resume_opened_at.pop(key, None)
        self._resume_wake_at.pop(key, None)
        self._resume_reply_watch.pop(key, None)
        self._resume_typing_queue = [it for it in self._resume_typing_queue if it.get("key") != key]
        if self._resume_typing_active and self._resume_typing_active.get("key") == key:
            self._resume_typing_active = None
        for hwnd, wake in list(self._resume_waking.items()):
            if wake.get("key") == key:
                self._finish_wake(hwnd, None, "기한 지남")

    def _expire_pending_continue(self, key: str, reason: str = "기한 지남") -> None:
        hwnd = self._resume_hwnd_for(key)
        label = self._resume_label(key, hwnd)
        in_session = bool(self.resume_session and key in self.resume_session.get("active", ()))
        if in_session:
            self._resume_finish(key, "기한 지남", label=label, reason=reason, maybe_sent=False,
                                send=(key in self.pending_send))
        else:
            self._resume_cleanup_key(key)
            automation_log("소진으로 연 창 이어서 못 함 (ISSUE-156)", [f"{label} — {reason}"])
            self.notify(f"▶ {label}", "다시 연 창이 안 떠서 '계속'·'다시 시도'를 못 눌렀습니다. 직접 눌러 주세요.")
            self._ensure_resume_timer()

    def _resume_retry_window_ok(self, key: str, hwnd: int | None, expected_url: str = "") -> bool:
        if hwnd is None or hwnd not in self.windows:
            return False
        reply = self.replies.get(hwnd) or {}
        chat = reply.get("chat") or {}
        if reply.get("status") == "답하는 중" or chat.get("streaming"):
            return False
        exp = extract_chat_url(str(expected_url or "").strip())
        cur = extract_chat_url(str((self.windows.get(hwnd) or {}).get("chat_url") or "").strip())
        if exp and cur and cur != exp:
            return False
        return True

    def _can_retry_resume(self, key: str, result: str, reason: str = "", *, maybe_sent: bool = False) -> bool:
        session = self.resume_session
        if not session:
            return False
        item = session.get("items", {}).get(key)
        if not item or item.get("done") or item.get("retried"):
            return False
        if not _is_retryable_resume_failure(result, reason, maybe_sent=maybe_sent):
            return False
        hwnd = self._resume_hwnd_for(key)
        expected_url = str(item.get("url") or (self.closed_state(key) or {}).get("url") or "")
        return self._resume_retry_window_ok(key, hwnd, expected_url)

    def _start_resume_retry(self, key: str) -> None:
        session = self.resume_session
        if not session or key not in session.get("active", ()):
            return
        item = session.get("items", {}).get(key)
        if not item or item.get("done") or not item.get("retry_pending"):
            return
        item["retry_pending"] = False
        hwnd = self._resume_hwnd_for(key)
        if hwnd is None or hwnd not in self.windows:
            self._resume_finish(key, "실패", label=self._resume_label(key, None), reason="창이 닫힘", maybe_sent=False)
            return
        reply = self.replies.get(hwnd) or {}
        chat = reply.get("chat") or {}
        if reply.get("status") == "답하는 중" or chat.get("streaming"):
            self._resume_finish(key, "이미 답하는 중", label=self._resume_label(key, hwnd))
            return
        exp = extract_chat_url(str(item.get("retry_url") or item.get("url") or "").strip())
        cur = extract_chat_url(str((self.windows.get(hwnd) or {}).get("chat_url") or "").strip())
        if exp and cur and cur != exp:
            self._resume_finish(key, "실패", label=self._resume_label(key, hwnd), reason="다른 대화로 바뀜", maybe_sent=False)
            return
        now = time.time()
        self.pending_continue[key] = now + RESUME_WINDOW_TIMEOUT
        self._resume_opened_at[key] = now
        self._resume_wake_at.pop(key, None)
        self.pending_woken.discard(key)
        self.pending_url.pop(key, None)
        self._continue_dispatched.discard(key)
        if item.get("retry_send"):
            self.pending_send.add(key)
        else:
            self.pending_send.discard(key)
        self._dispatch_resume_read(hwnd)
        self._ensure_resume_timer()

    def _log_resume_failure_detail(self, key: str, hwnd: int | None, label: str, reason: str) -> None:
        """두 번째 실패 때 단추 이름과 화면 끝 600자를 resume_failures.log 에만 남긴다(ISSUE-187)."""
        tail = _chat_tail_text((self.replies.get(hwnd) or {}).get("chat") if hwnd is not None else None, 600)
        if hwnd is None or hwnd not in self.windows:
            _append_resume_failure_log(label, reason, [], tail)
            return

        def _collect() -> list[str]:
            def _do() -> list[str]:
                try:
                    return near_last_button_names(hwnd, 8)
                except Exception:
                    return []

            try:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    return _do()
            except Exception:
                return _do()

        job = BackgroundCall(_collect)
        jobs = self.__dict__.setdefault("_resume_failure_jobs", set())
        jobs.add(job)

        def _done(payload: tuple, j=job, lbl=label, rsn=reason, t=tail) -> None:
            getattr(self, "_resume_failure_jobs", set()).discard(j)
            ok, names, _err, _ms = payload
            _append_resume_failure_log(lbl, rsn, names if ok and isinstance(names, list) else [], t)

        job.signals.finished.connect(_done)
        QThreadPool.globalInstance().start(job)

    def _resume_open_next(self) -> None:
        session = self.resume_session
        if not session or not session.get("queue"):
            return
        most = int(self.pc_limit("max_windows", 0))
        is_auto = bool(session.get("auto"))
        opened_any = False
        while session["queue"]:
            if is_auto:
                if auto_resume.slots_needed(most, len(self.windows) + len(self.launch_queue), 1) > 0:
                    break
            elif most > 0 and len(session["active"]) >= most:
                break
            key, url = session["queue"].pop(0)
            record = self.closed_state(key)
            target_url = url if session.get("url_first") and url else (record or {}).get("url") or url
            self.launch_queue.append((key, target_url, True))
            if record:
                now = time.time()
                self.pending_continue[key] = now + RESUME_LAUNCH_TIMEOUT
                self.pending_woken.discard(key)
                self.pending_send.discard(key)
                self.pending_alive.discard(key)
                self.pending_url.pop(key, None)
                self._resume_opened_at.pop(key, None)
                self._resume_wake_at.pop(key, None)
                if record.get("state") == "interrupted":
                    self.pending_send.add(key)
                session["active"].add(key)
                item = session["items"].get(key)
                if item:
                    item["req_at"] = item.get("req_at") or now
                    item["url"] = extract_chat_url(str(target_url or "")) or str(target_url or "").strip()
            else:
                session["items"].pop(key, None)
            opened_any = True
        if opened_any:
            self._ensure_resume_timer()
            self.launch_next()

    def _resume_finish(self, key: str, result: str, *, label: str = "", reason: str = "",
                       maybe_sent: bool = False, send: bool | None = None) -> None:
        """한 계정의 소진 이어서 결과를 기록하고 초과 대기 창이 있으면 다음 창을 연다(ISSUE-179·187)."""
        session = self.resume_session
        item = session["items"].get(key) if session else None
        hwnd = self._resume_hwnd_for(key)
        if not label:
            label = self._resume_label(key, hwnd)
        log_label = self._failure_name(key, label)
        is_ok = result in ("단추 누름", "보냄 확인")
        is_none = result in ("이어 갈 것 없음", "이미 답하는 중")
        already_retried = bool(item and item.get("retried"))
        expected_url = str((item or {}).get("url") or (self.closed_state(key) or {}).get("url") or "")
        if (not is_ok and not is_none and session is not None and item is not None
                and not item.get("done") and not already_retried
                and _is_retryable_resume_failure(result, reason, maybe_sent=maybe_sent)
                and self._resume_retry_window_ok(key, hwnd, expected_url)):
            item["retried"] = True
            item["retry_pending"] = True
            item["retry_hwnd"] = hwnd
            item["retry_url"] = expected_url
            item["retry_send"] = bool(send) if send is not None else bool(
                (key in self.pending_send) or ((self.closed_state(key) or {}).get("state") == "interrupted")
            )
            self._resume_cleanup_key(key)
            automation_log("이어서 한 번 더 (ISSUE-187)", [f"{log_label} — {reason or result}"])
            QTimer.singleShot(RESUME_RETRY_DELAY_MS, lambda k=key: self._start_resume_retry(k))
            self._ensure_resume_timer()
            return
        if item is not None:
            item["retry_pending"] = False
        was_active = bool(session and key in session.get("active", ()))
        if session:
            session["active"].discard(key)
        self._resume_cleanup_key(key)
        if result == "기한 지남":
            detail = f"{log_label} — 기한 지남" + (f"({reason})" if reason else "")
            automation_log("소진으로 연 창 이어서 못 함 (ISSUE-156)", [detail])
            self.notify(f"▶ {label}", "다시 연 창에서 기한 안에 이어 가지 못했습니다. 직접 눌러 주세요.")
        if item and not item.get("done"):
            now = time.time()
            item["done"] = True
            item["result"] = result
            req_at = item.get("req_at", now)
            o_s = self._fmt_resume_sec(req_at, item.get("opened_at"))
            r_s = self._fmt_resume_sec(req_at, item.get("read_at"))
            a_s = self._fmt_resume_sec(req_at, item.get("acted_at"))
            automation_log(
                f"소진 이어서 — {log_label}: 열림 {o_s} · 읽힘 {r_s} · 누름/입력 {a_s} → {result} (ISSUE-179)",
                [],
            )
            if is_ok:
                elapsed = int(round(max(0.0, now - req_at)))
                confirm_signal(179, f"소진 이어서 한 창 {elapsed}초 · {log_label}", cooldown=0)
                auto_started = self._auto_resume_started.pop(key, None)
                if auto_started is not None:
                    record = self.closed_state(key) or {}
                    try:
                        released = datetime.fromisoformat(str(record.get("resume") or "")).timestamp()
                        waited = f"{max(0, int((now - released) // 60))}분"
                    except (TypeError, ValueError):
                        waited = "?분"
                    confirm_signal(187, f"저절로 이어서: {log_label} 풀린 뒤 {waited}", cooldown=0)
                session["counts"]["ok"] += 1
            elif is_none:
                self._auto_resume_started.pop(key, None)
                session["counts"]["none"] += 1
            else:
                self._auto_resume_started.pop(key, None)
                session["counts"]["fail"] += 1
                if already_retried:
                    self._log_resume_failure_detail(key, hwnd, log_label, reason or result)
        elif was_active and session:
            if is_ok:
                session["counts"]["ok"] += 1
            elif is_none:
                session["counts"]["none"] += 1
            else:
                session["counts"]["fail"] += 1
                if already_retried:
                    self._log_resume_failure_detail(key, hwnd, log_label, reason or result)
        if session and session.get("queue"):
            self._resume_open_next()
        if session and not session.get("active") and not session.get("queue"):
            c = session["counts"]
            total_s = int(round(max(0.0, time.time() - session["started_at"])))
            automation_log(
                f"소진 이어서 끝 — 성공 {c['ok']} · 이어 갈 것 없음 {c['none']} · 못 함 {c['fail']} · 전체 {total_s}초 (ISSUE-179)",
                [],
            )
            self.resume_session = None
        self._ensure_resume_timer()

    def resume_accounts(self, items: list[tuple[str, str]], continue_interrupted: bool, url_first: bool = False,
                        *, force: bool = True, auto: bool = False) -> None:
        """[(key, url)] 를 pc_limits 안에서 한꺼번에 열고, 창이 뜨고 준비된 순서대로 바로 이어 간다(ISSUE-053·179).
        넘치는 계정은 한 창이 끝날 때마다 다음 것을 연다. 저절로 이어서(auto=True)는 열린 모든 창 + launch_queue 로 제한을 세고
        자리가 모자라면 끝난 일 그룹 창을 비우며, 그래도 모자란 계정은 기록·쿨다운 없이 미룬다(ISSUE-187)."""
        if not items:
            return
        if continue_interrupted:
            now = time.time()
            now_s = datetime.now().isoformat(timespec="minutes")
            most = int(self.pc_limit("max_windows", 0))
            if auto:
                open_count = len(self.windows) + len(self.launch_queue)
                need = auto_resume.slots_needed(most, open_count, len(items))
                slots = max(0, len(items) - need)
                launch_now = list(items[:slots])
                deferred = list(items[slots:])
                overflow: list[tuple[str, str]] = []
                if deferred:
                    self._unmark_auto_resume_deferred([k for k, _u in deferred])
                    self._free_slots(
                        need,
                        now=now,
                        on_done=lambda closed, w=len(deferred): self._note_auto_resume_wait(max(0, w - len(closed))),
                    )
                else:
                    self._note_auto_resume_wait(0)
                if not launch_now:
                    self._ensure_resume_timer()
                    return
                session_items = launch_now
            else:
                session_items = items
                deferred = []
            item_urls = {
                k: extract_chat_url(str((url if url_first and url else (self.closed_state(k) or {}).get("url") or url) or ""))
                or str((url if url_first and url else (self.closed_state(k) or {}).get("url") or url) or "").strip()
                for k, url in session_items
            }
            session = self._start_resume_session([k for k, _u in session_items], url_first=url_first, force=force,
                                                 auto=auto, urls=item_urls)
            if not auto:
                if most > 0:
                    slots = max(0, most - len(session["active"]))
                    if len(items) == 1:
                        slots = max(slots, 1)   # 한 계정만 직접 이어서(ISSUE-103)
                else:
                    slots = len(items)
                launch_now = list(items[:slots])
                overflow = list(items[slots:])
                for key, _url in overflow:
                    record = self.closed_state(key)
                    if record:
                        record["tried"] = now_s
                if overflow:
                    session["queue"].extend(overflow)
            for key, url in launch_now:
                record = self.closed_state(key)
                target_url = url if url_first and url else (record or {}).get("url") or url
                self.launch_queue.append((key, target_url, True))
                if not auto and len(items) == 1:   # 한 계정만 이어서(현황판 [이어서] 등)는 창 수 제한 없이(ISSUE-103)
                    self.solo_launch.add(key)
                if record:
                    self.pending_continue[key] = now + RESUME_LAUNCH_TIMEOUT
                    self.pending_woken.discard(key)
                    self.pending_send.discard(key)
                    self.pending_alive.discard(key)
                    self.pending_url.pop(key, None)
                    self._resume_opened_at.pop(key, None)
                    self._resume_wake_at.pop(key, None)
                    if record.get("state") == "interrupted":
                        self.pending_send.add(key)
                    session["active"].add(key)
                    record["tried"] = now_s
                else:
                    session["items"].pop(key, None)
            if not session["active"] and not session["queue"]:
                self.resume_session = None
            self.save()
            self._ensure_resume_timer()
            self.launch_next()
            return
        for key, url in items:
            record = self.closed_state(key)
            self.launch_queue.append((key, url if url_first and url else (record or {}).get("url") or url, True))
            if len(items) == 1:
                self.solo_launch.add(key)
            if record:
                record["tried"] = datetime.now().isoformat(timespec="minutes")
        self.save()
        self.launch_next()

    def continue_spent_open(self, items: list[tuple[str, int, str, dict]], *, auto: bool = False) -> None:
        """이미 열려 있는 소진 계정 창 [(key, hwnd, 주소, 기록)] 을 그 자리에서 이어 간다 — 다른 대화에 있으면 그 대화로 옮긴 뒤
        '계속'·'다시 시도' 단추, 중단됐던 것은 단추가 없으면 '계속' 말을 한 번(ISSUE-077·179)."""
        now = time.time()
        now_s = datetime.now().isoformat(timespec="minutes")
        opened_now = {key: now for key, _h, _u, _r in items}
        item_urls = {key: extract_chat_url(str(url or "")) or str(url or "").strip() for key, _h, url, _r in items}
        session = self._start_resume_session([key for key, _h, _u, _r in items], opened_now=opened_now,
                                             force=not auto, auto=auto, urls=item_urls)
        for key, hwnd, url, record in items:
            self.pending_continue[key] = now + RESUME_WINDOW_TIMEOUT
            self._resume_opened_at[key] = now
            self._resume_wake_at.pop(key, None)
            self.pending_woken.discard(key)
            session["active"].add(key)
            if record["state"] == "interrupted":
                self.pending_send.add(key)
            if url and extract_chat_url(url) and self.windows.get(hwnd, {}).get("chat_url") != extract_chat_url(url):
                self.pending_url[key] = extract_chat_url(url)
                self.when_idle(hwnd, lambda h=hwnd, u=url: self.goto_chat_from_dashboard(h, u))
            record["tried"] = now_s
        self.save()
        self._ensure_resume_timer()

    def _should_wake_resume(self, key: str, now: float) -> bool:
        opened_at = self._resume_opened_at.get(key)
        if opened_at is None:
            return False
        if now - opened_at < RESUME_WAKE_FIRST_SEC:
            return False
        last_wake = self._resume_wake_at.get(key)
        if last_wake is not None and now - last_wake < RESUME_WAKE_RETRY_SEC:
            return False
        return True

    def _resume_needs_wake(self, hwnd: int) -> bool:
        reply = self.replies.get(hwnd) or {}
        status = reply.get("status")
        if status == "답하는 중":
            return False
        if not status or reply.get("sleeping") or unpainted_chat(reply.get("chat")):
            return True
        return False

    def _dispatch_resume_read(self, hwnd: int) -> None:
        if hwnd in self._resume_read_busy or hwnd in self._resume_waking or hwnd not in self.windows:
            return
        self._resume_read_busy.add(hwnd)

        def _read() -> tuple[str, dict | None]:
            def _do() -> tuple[str, dict | None]:
                try:
                    url = extract_chat_url(page_url(hwnd) or "")
                except Exception:
                    url = ""
                try:
                    chat = read_messages(hwnd)
                except Exception:
                    chat = None
                return url, chat

            try:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    return _do()
            except Exception:
                return _do()

        job = BackgroundCall(_read)
        self._resume_read_jobs.add(job)
        job.signals.finished.connect(
            lambda payload, h=hwnd, j=job: self._on_resume_read_done(h, j, payload)
        )
        QThreadPool.globalInstance().start(job)

    def _on_resume_read_done(self, hwnd: int, job: BackgroundCall, payload: tuple) -> None:
        self._resume_read_busy.discard(hwnd)
        self._resume_read_jobs.discard(job)
        ok, data, _err, _ms = payload
        if not ok or hwnd not in self.windows:
            return
        url, chat = data if isinstance(data, tuple) and len(data) == 2 else ("", None)
        if url:
            self.windows[hwnd]["chat_url"] = url
        if chat is not None:
            self.update_reply(hwnd, chat)
        key = (self.windows.get(hwnd) or {}).get("key")
        if key in self._resume_reply_watch:
            self._check_resume_reply_watch(time.time())
        if key in self.pending_continue:
            self.check_pending_continue(hwnd, now=True)

    def resume_tick(self, now: float | None = None) -> None:
        """1초 확인 타이머: 이어 갈 창을 20초 스캔 없이 바로 읽고, 못 읽으면 2초 뒤부터 5초 간격으로 깨운다(ISSUE-179)."""
        now = time.time() if now is None else now
        if self._resume_reply_watch:
            self._check_resume_reply_watch(now)
        if self._resume_typing_queue and self._resume_typing_active is None:
            self._process_resume_typing_queue()
        for key in list(self.pending_continue):
            deadline = self.pending_continue.get(key)
            if deadline is None:
                continue
            hwnd = self._resume_hwnd_for(key)
            if hwnd is not None:
                self._resume_mark_opened(key, now, reset_deadline=True)
                deadline = self.pending_continue.get(key, deadline)
            if now > deadline:
                item = self._resume_item(key) or {}
                queued = any(q[0] == key for q in self.launch_queue)
                if queued and now - float(item.get("req_at") or 0) < RESUME_QUEUE_LIMIT:
                    continue   # 아직 열지도 않음 — 창 자리를 기다리는 중(12-22 13시에 11개가 이렇게 '기한 지남', ISSUE-190)
                if queued:   # 뒤늦게 창만 뜨고 이어지지 않는 일이 없게 줄에서도 뺌(소진 목록에는 남음)
                    self.launch_queue[:] = [q for q in self.launch_queue if q[0] != key]
                self._expire_pending_continue(key, "창 자리가 안 남" if queued else "창이 안 뜨거나 대화를 못 읽음")
                continue
            if hwnd is None or key in self._continue_dispatched:
                continue
            if self.pending_url.get(key) and self.windows.get(hwnd, {}).get("chat_url") != self.pending_url[key]:
                self._dispatch_resume_read(hwnd)
                continue
            reply = self.replies.get(hwnd) or {}
            st = self.windows.get(hwnd) or {}
            if (st.get("chat_url") and reply.get("status") not in (None, "", "답하는 중")
                    and not reply.get("sleeping") and not unpainted_chat(reply.get("chat"))):
                self.check_pending_continue(hwnd, now=True)
                continue
            self._dispatch_resume_read(hwnd)
            if hwnd not in self._resume_waking and self._resume_needs_wake(hwnd) and self._should_wake_resume(key, now):
                self.wake_and_continue(hwnd)
        self._ensure_resume_timer()

    def check_pending_continue(self, hwnd: int, now: bool = False) -> None:
        """다시 연 창에서 대화를 읽었으면 중단됐던 작업을 이어 시킨다 — 계정마다 한 번만.
        못 읽는 창(주소 유무 무관)은 창이 뜬 뒤 2초부터 5초 간격으로 기한까지 깨워 읽는다(ISSUE-056·179)."""
        st = self.windows.get(hwnd) or {}
        key = st.get("key")
        deadline = self.pending_continue.get(key)
        if deadline is None:
            return
        cur = time.time()
        if cur > deadline:
            self._expire_pending_continue(key, "대화를 못 읽음")
            return
        if key not in self._resume_opened_at:
            self._resume_mark_opened(key, cur, reset_deadline=True)
        reply = self.replies.get(hwnd) or {}
        if reply.get("status") == "답하는 중":
            self.pending_alive.add(key)   # 다시 연 뒤 답을 쓰고 있음 — 일이 살아 있으니 끝난 뒤 '계속' 말은 안 보냄(ISSUE-097)
        if self._resume_needs_wake(hwnd):
            if hwnd not in self._resume_waking and self._should_wake_resume(key, cur):
                self.wake_and_continue(hwnd)
            return
        if not st.get("chat_url") or reply.get("status") in (None, "", "답하는 중"):
            return   # 아직 대화가 안 떴거나 읽기 전 / 답하는 중
        if self.pending_url.get(key) and st.get("chat_url") != self.pending_url[key]:
            return   # 열린 창을 그 대화로 옮기는 중 — 지금 보이는 다른 대화에 누르지 않게(ISSUE-077)
        self._resume_mark_read(key, cur)
        self.pending_continue.pop(key, None)
        self.pending_woken.discard(key)
        self.pending_url.pop(key, None)
        # 닫을 때 '중단됨' 기록은 짐작일 수 있다('읽은 대화 없음 → 앞 기록 이어받음'). 다시 연 뒤 답을 쓰는 것을 봤으면
        # 일이 이어진 것이라 말은 보내지 않고 단추만 본다. 지금 화면이 내 메시지로 끝났으면(답 없음) 보낸다.
        alive = key in self.pending_alive
        send = (key in self.pending_send and not alive) or close_state(reply.get("chat")) == "interrupted"
        if alive and not send:
            confirm_signal(97, "다시 연 창 답하는 중 유지 — '다음' 안 보냄")
        self.pending_send.discard(key)
        self.pending_alive.discard(key)
        if now:   # 깨운 창·1초 타이머에서 준비된 창은 바로(단추는 그려진 페이지에서만 보임)
            self.continue_interrupted(hwnd, send=send)
        else:
            if key:
                self._continue_dispatched.add(key)
            QTimer.singleShot(0, lambda h=hwnd, s=send: self.continue_interrupted(h, send=s))

    def wake_and_continue(self, hwnd: int) -> None:
        """가려져 못 읽는 다시 연 창: 잠깐 앞으로 → QTimer 로 0.5초마다 읽기(최대 8초) → 이어 가기 → 쓰던 창 복귀(ISSUE-056·179)."""
        st = self.windows.get(hwnd)
        key = st.get("key") if st else None
        if not st or key not in self.pending_continue or hwnd in self._resume_waking:
            return
        if self._resume_user_blocks():
            return   # 사람이 3초 안에 입력 중이면 이번 차례만 건너뜀(TYPING_IDLE 원칙, 누른 뒤 1분은 예외 — ISSUE-180)
        self._resume_wake_at[key] = time.time()
        label = self.label(hwnd)
        previous = win32gui.GetForegroundWindow()
        if not activate(hwnd):
            keep_foreground(previous)
            automation_log("소진으로 연 창 깨워 읽기 (ISSUE-179)", [f"{label} — 창을 앞으로 못 가져옴"])
            return
        timer = QTimer(self)
        timer.setInterval(RESUME_WAKE_POLL_MS)
        state = {
            "key": key,
            "label": label,
            "previous": previous,
            "polls": 0,
            "timer": timer,
            "done": False,
        }
        self._resume_waking[hwnd] = state
        timer.timeout.connect(lambda h=hwnd: self._wake_poll_tick(h))
        timer.start()
        self._ensure_resume_timer()

    def _wake_poll_tick(self, hwnd: int) -> None:
        state = self._resume_waking.get(hwnd)
        if not state or state.get("done"):
            return
        state["polls"] += 1
        chat, err = None, ""
        try:
            if hwnd not in self.windows or state["key"] not in self.pending_continue:
                self._finish_wake(hwnd, None, "중단됨")
                return
            url = extract_chat_url(page_url(hwnd) or "")
            if url:
                self.windows[hwnd]["chat_url"] = url
            chat = read_messages(hwnd)
        except Exception as exc:
            err = f"오류 {type(exc).__name__}"
        if chat is not None and (chat.get("messages") or chat.get("streaming")):
            self._finish_wake(hwnd, chat, "")
            return
        if err or state["polls"] >= RESUME_WAKE_MAX_POLLS:
            self._finish_wake(hwnd, chat, err or "앞으로 가져와도 못 읽음")

    def _finish_wake(self, hwnd: int, chat: dict | None, err: str) -> None:
        state = self._resume_waking.pop(hwnd, None)
        if not state or state.get("done"):
            return
        state["done"] = True
        timer = state.get("timer")
        if timer is not None:
            timer.stop()
            timer.deleteLater()
        try:
            if chat is not None and hwnd in self.windows:
                self.update_reply(hwnd, chat)
                self.check_pending_continue(hwnd, now=True)
        except Exception as exc:
            err = f"오류 {type(exc).__name__}"
        finally:
            keep_foreground(state["previous"])
        msg = err or ("읽고 이어 감" if chat is not None else "앞으로 가져와도 못 읽음")
        automation_log("소진으로 연 창 깨워 읽기 (ISSUE-179)", [f"{state['label']} — {msg}"])
        self._ensure_resume_timer()

    @staticmethod
    def _click_box_label(names: list[str]) -> str:
        if len(names) <= 2:
            return "'" + "'·'".join(names) + "' 백그라운드 자동 클릭"
        return f"'{names[0]}'·'{names[1]}' 등 {len(names)}종 백그라운드 자동 클릭"

    def continue_button_names(self) -> list[str]:
        """이어서 할 때 누를 단추 이름 — 사용자 목록 + 기본 단추(ISSUE-125)."""
        return list(dict.fromkeys([*(self.cfg.get("auto_click_names") or []), *AUTO_CLICK_DEFAULT]))

    def mark_manual_continue(self, hwnd: int) -> None:
        key = (self.windows.get(hwnd) or {}).get("key")
        if key:
            self.manual_continue[key] = {"hwnd": hwnd, "at": time.time(),
                                         "chat_url": self.windows[hwnd].get("chat_url") or ""}
            self._dashboard_at = 0.0

    def clear_manual_continue(self, hwnd: int) -> None:
        key = (self.windows.get(hwnd) or {}).get("key")
        if key and self.manual_continue.pop(key, None) is not None:
            self._dashboard_at = 0.0

    def _watch_resume_reply(self, key: str, hwnd: int, label: str, before_count: int, sent_text: str,
                            *, in_session: bool, one_by_one_active: bool) -> None:
        """보낸 뒤 답 시작 확인을 UI 를 막지 않고 1초 타이머에서 본다(ISSUE-156·179)."""
        self._resume_reply_watch[key] = {
            "hwnd": hwnd,
            "label": label,
            "before_count": before_count,
            "sent_text": sent_text,
            "deadline": time.time() + RESUME_REPLY_TIMEOUT,
            "in_session": in_session,
            "one_by_one_active": one_by_one_active,
        }
        self._ensure_resume_timer()

    def _resume_reply_started(self, hwnd: int, before_count: int) -> bool:
        reply = self.replies.get(hwnd) or {}
        chat = reply.get("chat") or {}
        if reply.get("status") == "답하는 중" or chat.get("streaming"):
            return True
        if len(chat.get("messages") or []) > before_count + 1:
            return True
        try:
            if is_streaming(hwnd):
                return True
        except Exception:
            pass
        return False

    def _check_resume_reply_watch(self, now: float | None = None) -> None:
        cur = time.time() if now is None else now
        for key, watch in list(self._resume_reply_watch.items()):
            hwnd = watch["hwnd"]
            label = watch["label"]
            sent_text = watch["sent_text"]
            if hwnd not in self.windows:
                self._resume_reply_watch.pop(key, None)
                if watch.get("in_session"):
                    self._resume_finish(key, "실패", label=label, reason="보낸 뒤 창이 닫힘", maybe_sent=True)
                continue
            if self._resume_reply_started(hwnd, watch["before_count"]):
                self._resume_reply_watch.pop(key, None)
                automation_log("② 계속 일괄 진행", [f"성공 {label} — '{sent_text}' 보냄 · 답 시작 확인 (ISSUE-156)"])
                self._last_continue_result[key] = ("clicked", cur)
                if watch.get("in_session"):
                    self._resume_finish(key, "보냄 확인", label=label)
                if watch.get("one_by_one_active"):
                    QTimer.singleShot(0, self.step_one_by_one)
                continue
            if cur > watch["deadline"]:
                self._resume_reply_watch.pop(key, None)
                automation_log("② 계속 일괄 진행", [f"실패 {label} — '{sent_text}' 보냈는데 답 시작이 안 보임 (ISSUE-156)"])
                self._last_continue_result[key] = ("error", cur)
                if watch.get("in_session"):
                    self._resume_finish(key, "실패", label=label, reason="보냈는데 답 시작이 안 보임", maybe_sent=True)
                if watch.get("one_by_one_active"):
                    QTimer.singleShot(0, self.step_one_by_one)
                continue
            self._dispatch_resume_read(hwnd)

    def _enqueue_resume_typing(self, key: str, hwnd: int, label: str, before_count: int) -> None:
        if (self._resume_typing_active and self._resume_typing_active.get("key") == key) or any(
            it.get("key") == key for it in self._resume_typing_queue
        ):
            return
        self._resume_typing_queue.append({
            "key": key,
            "hwnd": hwnd,
            "label": label,
            "before_count": before_count,
        })
        self._ensure_resume_timer()
        self._process_resume_typing_queue()

    def _process_resume_typing_queue(self) -> None:
        if self._resume_typing_active is not None:
            return
        while self._resume_typing_queue:
            item = self._resume_typing_queue[0]
            key = item["key"]
            hwnd = item["hwnd"]
            if hwnd not in self.windows:
                self._resume_typing_queue.pop(0)
                if self.resume_session and key in self.resume_session.get("active", ()):
                    self._resume_finish(key, "실패", label=item["label"])
                continue
            if self.resume_session and self._resume_user_blocks():
                self._ensure_resume_timer()
                return   # 사람이 치는 중이면 입력 줄을 미룬다(TYPING_IDLE 원칙)
            self._resume_typing_queue.pop(0)
            self._resume_typing_active = item
            try:
                self._run_resume_typing(item)
            finally:
                if self._resume_typing_active is item:
                    self._resume_typing_active = None
            if self._resume_typing_queue:
                QTimer.singleShot(0, self._process_resume_typing_queue)
            self._ensure_resume_timer()
            return

    def _resume_already_settled(self, key: str, hwnd: int) -> str:
        """'중단됨' 기록이지만 그 뒤 일이 끝났거나 물음으로 끝난 대화면 그 까닭 — '다음'을 치지 않는다(ISSUE-188).
        닫을 때와 마지막 답이 같으면 정말 끊긴 것이니 ''(이어서 보냄)."""
        chat = (self.replies.get(hwnd) or {}).get("chat") or {}
        messages = chat.get("messages") or []
        if chat.get("streaming") or not messages or messages[-1].get("who") != "Claude":
            return ""
        text = str(messages[-1].get("text") or "")
        seen = str((self.closed_state(key) or {}).get("last") or "")
        if seen and " ".join(text.split())[-120:] == seen:
            return ""
        return {"finished": "그 뒤 일이 끝남", "asking": "물음에 답을 기다림"}.get(reply_finish_state(text)[0], "")

    def _run_resume_typing(self, item: dict) -> None:
        key = item["key"]
        hwnd = item["hwnd"]
        label = item["label"]
        before_count = item["before_count"]
        in_session = bool(self.resume_session and key in self.resume_session.get("active", ()))
        settled = self._resume_already_settled(key, hwnd)
        if settled:
            self._resume_mark_acted(key)
            self.spent_handled(hwnd)
            self._last_continue_result[key] = ("none", time.time())
            automation_log("이어서 — 글 안 보냄", [f"{label} — {settled} (ISSUE-188)"])
            if in_session:
                self._resume_finish(key, "이어 갈 것 없음", label=label)
            return
        done, failed = (self.run_group_mode("continue", [hwnd], quiet=True,
                                             buttons_only=False,
                                             interrupted_typing={hwnd})
                        or ([], []))
        self._resume_mark_acted(key)
        if done:
            self.spent_handled(hwnd)
            self.clear_manual_continue(hwnd)
        need_manual = any("누를 단추 없음" in f for f in failed)
        typed = bool(done and any(" 보냄" in row for row in done))
        button_clicked = bool(done and any("누름" in row for row in done))
        already_streaming = bool(done and any("답하는 중" in row for row in done))
        button_missing = need_manual or any("계속 단추 없음" in f for f in failed)
        if button_missing:
            try:
                names = near_last_button_names(hwnd, 8)
            except Exception:
                names = []
            line = f"{label} — " + (", ".join(_mask_email_short(n) for n in names) if names else "단추 이름을 읽지 못함")
            automation_log("소진으로 연 창 근처 단추 (ISSUE-156)", [line])
        if typed:
            group = self.group_of(key) or UNGROUPED
            sent_text = (self.cfg.get("group_prompts", {}).get(group, {}).get("continue") or "다음")
            self._last_continue_result[key] = ("clicked", time.time())
            self.note_watch_result(hwnd, "'계속' 보냄")
            self.notify(f"▶ {label}", f"중단됐던 작업을 이어서 시켰습니다: {done[0]}")
            self._watch_resume_reply(key, hwnd, label, before_count, sent_text,
                                     in_session=in_session, one_by_one_active=False)
            self._check_resume_reply_watch()
            return
        if already_streaming:
            self._last_continue_result[key] = ("none", time.time())
            if in_session:
                self._resume_finish(key, "이어 갈 것 없음", label=label)
            return
        fail_reason = failed[0] if failed else "대상 아님"
        if need_manual:
            if in_session and self._can_retry_resume(key, "실패", fail_reason, maybe_sent=False):
                self._resume_finish(key, "실패", label=label, reason=fail_reason, maybe_sent=False, send=True)
                return
            self._last_continue_result[key] = ("none", time.time())
            self.mark_manual_continue(hwnd)
            self.note_watch_result(hwnd, "누를 단추 없음(입력 안 함)")
            self.notify(f"▶ {label}", f"직접 이어서 필요 — {fail_reason}")
            if in_session:
                self._resume_finish(key, "실패", label=label, reason=fail_reason, maybe_sent=False, send=True)
            return
        if not button_clicked and in_session and self._can_retry_resume(key, "실패", fail_reason, maybe_sent=False):
            self._resume_finish(key, "실패", label=label, reason=fail_reason, maybe_sent=False, send=True)
            return
        res = "clicked" if button_clicked else "error"
        self._last_continue_result[key] = (res, time.time())
        self.note_watch_result(hwnd, "'계속' 보냄" if done else f"이어서 못 함 — {fail_reason}")
        if done:
            self.notify(f"▶ {label}", f"중단됐던 작업을 이어서 시켰습니다: {done[0]}")
        else:
            self.notify(f"▶ {label}", f"이어서 시키지 못했습니다: {fail_reason}")
        if in_session:
            self._resume_finish(key, "단추 누름" if button_clicked else "실패", label=label,
                                reason="" if button_clicked else fail_reason, maybe_sent=False, send=True)

    def continue_interrupted(self, hwnd: int, send: bool = True) -> None:
        """다시 연 창 이어 가기. send=False(질문·끝남으로 닫았던 것)면 말은 안 보내고 '계속'·'다시 시도' 단추만
        있으면 누른다 — 토큰이 끝나며 남은 단추(교사 요청 2026-12-03, ISSUE-053).
        ISSUE-179: 단추 누르기(UIA Invoke)는 포커스 없이 바로 실행하고, 단추가 없어 입력이 필요한 창만
        입력 줄(_resume_typing_queue)에 한 번에 하나씩 세운다. 답 시작 확인은 1초 타이머에서 비차단으로 본다."""
        if hwnd not in self.windows:
            return
        key = (self.windows.get(hwnd) or {}).get("key")
        try:
            label = self.label(hwnd)
            session_active = bool(key and self.resume_session and key in self.resume_session.get("active", ()))
            one_by_one_active = bool(self.one_by_one and key and key in self.one_by_one["active"])
            if not send:
                try:
                    clicked = auto_click_once(hwnd, self.continue_button_names())
                except Exception:
                    clicked = None
                if key:
                    self._resume_mark_acted(key)
                if clicked:
                    self.clear_manual_continue(hwnd)
                    self.notify(f"▶ {label}", f"다시 연 대화에서 '{clicked}' 눌렀습니다.")
                no_work = "이어 갈 것 없음(질문·끝난 대화) (ISSUE-156)"
                automation_log("소진으로 연 창 단추", [f"{label} — " + (f"'{clicked}' 누름" if clicked else no_work)])
                self.note_watch_result(hwnd, f"'{clicked}' 누름" if clicked else no_work)
                self.spent_handled(hwnd)
                if key:
                    self._last_continue_result[key] = ("clicked" if clicked else "none", time.time())
                if session_active:
                    self._resume_finish(key, "단추 누름" if clicked else "이어 갈 것 없음", label=label)
                if one_by_one_active:
                    QTimer.singleShot(0, self.step_one_by_one)
                return
            before_count = len(((self.replies.get(hwnd) or {}).get("chat") or {}).get("messages") or [])
            if session_active and not one_by_one_active:
                try:
                    cur_url = page_url(hwnd) or ""
                except Exception:
                    cur_url = (self.windows.get(hwnd) or {}).get("chat_url") or ""
                if "claude.ai/chat/" in cur_url:
                    try:
                        dismiss_popups(hwnd)
                    except Exception:
                        pass
                    try:
                        streaming_now = is_streaming(hwnd)
                    except Exception:
                        streaming_now = False
                    if streaming_now:
                        self._resume_mark_acted(key)
                        self._resume_finish(key, "이어 갈 것 없음", label=label)
                        return
                    try:
                        clicked = auto_click_once(hwnd, self.continue_button_names())
                    except Exception:
                        clicked = None
                    if clicked:
                        self._resume_mark_acted(key)
                        self.clear_manual_continue(hwnd)
                        self.spent_handled(hwnd)
                        self.mark_chat_active_for_title(cur_url, hwnd)
                        automation_log("소진으로 연 창 단추", [f"{label} — '{clicked}' 누름"])
                        automation_log("② 계속 일괄 진행", [f"성공 {label} — '{clicked}' 누름"])
                        self.note_watch_result(hwnd, f"'{clicked}' 누름")
                        self._last_continue_result[key] = ("clicked", time.time())
                        self.notify(f"▶ {label}", f"중단됐던 작업을 이어서 시켰습니다: {label} — '{clicked}' 누름")
                        self._resume_finish(key, "단추 누름", label=label)
                        return
                # 단추가 없거나 아직 안 보임 → 입력 줄에 한 번에 하나씩(포커스·클립보드 보호)
                self._enqueue_resume_typing(key, hwnd, label, before_count)
                return
            force_interrupted_typing = one_by_one_active
            done, failed = (self.run_group_mode("continue", [hwnd], quiet=True,
                                                 buttons_only=one_by_one_active,
                                                 interrupted_typing={hwnd} if force_interrupted_typing else None)
                            or ([], []))
            if done:   # 못 보냈으면 기록을 남겨 다음 '이어서'에 다시(ISSUE-077)
                self.spent_handled(hwnd)
                self.clear_manual_continue(hwnd)
            need_manual = any("누를 단추 없음" in f for f in failed)
            typed = bool(done and any(" 보냄" in row for row in done))
            if typed and force_interrupted_typing:
                group = self.group_of(key) or UNGROUPED
                sent_text = (self.cfg.get("group_prompts", {}).get(group, {}).get("continue") or "다음")
                self._last_continue_result[key] = ("clicked", time.time())
                self.note_watch_result(hwnd, "'계속' 보냄")
                self.notify(f"▶ {label}", f"중단됐던 작업을 이어서 시켰습니다: {done[0]}")
                self._watch_resume_reply(key, hwnd, label, before_count, sent_text,
                                         in_session=False, one_by_one_active=True)
                self._check_resume_reply_watch()
                return
            button_missing = need_manual or (force_interrupted_typing and any("계속 단추 없음" in f for f in failed))
            if button_missing and force_interrupted_typing:
                try:
                    names = near_last_button_names(hwnd, 8)
                except Exception:
                    names = []
                line = f"{label} — " + (", ".join(_mask_email_short(n) for n in names) if names else "단추 이름을 읽지 못함")
                automation_log("소진으로 연 창 근처 단추 (ISSUE-156)", [line])
            if key:
                res = "none" if need_manual else ("clicked" if done else "error")
                self._last_continue_result[key] = (res, time.time())
            if need_manual:
                self.mark_manual_continue(hwnd)
                self.note_watch_result(hwnd, "누를 단추 없음(입력 안 함)")
                self.notify(f"▶ {label}", f"직접 이어서 필요 — {failed[0]}")
                if one_by_one_active:
                    QTimer.singleShot(0, self.step_one_by_one)
                return
            self.note_watch_result(hwnd, "'계속' 보냄" if done else f"이어서 못 함 — {failed[0] if failed else '대상 아님'}")
            if done:
                self.notify(f"▶ {label}", f"중단됐던 작업을 이어서 시켰습니다: {done[0]}")
            else:
                self.notify(f"▶ {label}", f"이어서 시키지 못했습니다: {failed[0] if failed else '대상 아님'}")
            if one_by_one_active:
                QTimer.singleShot(0, self.step_one_by_one)
        finally:
            if key:
                self._continue_dispatched.discard(key)

    def update_pause_summary(self, now_dt: datetime):
        spare = self.spare_count(now_dt)
        hotkey = str(self.cfg["hotkeys"].get("close_paused") or "").strip()
        for btn in (self.pause_close_button, self.task_pause_close_button):
            if spare:
                txt = f"🧹 다 쓴 창 닫기 ({spare})" + (f"  {hotkey}" if hotkey else "")
                if btn.text() != txt:
                    btn.setText(txt)
                if btn.isHidden():
                    btn.show()
            elif not btn.isHidden():
                btn.hide()
        returned = self.returned_targets(now_dt)
        if self.one_by_one:
            cur = min(self.one_by_one["done"] + 1, self.one_by_one["total"])
            open_txt = f"열기 (▶ {cur}/{self.one_by_one['total']}) ▾"
        else:
            open_txt = f"열기 (▶{len(returned)}) ▾" if returned else "열기 ▾"
        if self.open_button.text() != open_txt:
            self.open_button.setText(open_txt)
        rows = [(name, resume) for name, resume, ok in usage_pause.due(self.pauses, now_dt) if not ok]
        if not rows:
            if not self.pause_summary.isHidden():
                self.pause_summary.hide()
            if self.tray.toolTip() != "Chrome·Edge 프로필 매니저":
                self.tray.setToolTip("Chrome·Edge 프로필 매니저")
            return
        by_time: dict[datetime, list[str]] = {}
        has_hard = False
        for name, resume in rows:
            entry = self.pauses.get(name)
            is_warn = usage_pause.is_warn_entry(entry)
            if not is_warn:
                has_hard = True
            tag = f"{self.short_name(name)}(⚠{entry.get('pct')}%)" if (is_warn and entry.get("pct")) else (
                f"{self.short_name(name)}(⚠)" if is_warn else self.short_name(name))
            by_time.setdefault(resume, []).append(tag)
        parts = []
        for resume, names in sorted(by_time.items()):
            shown = "·".join(names[:4]) + (f" 외 {len(names) - 4}" if len(names) > 4 else "")
            parts.append(f"{resume:%H:%M} ({fmt_long((resume - now_dt).total_seconds())}): {shown}")
        prefix = "⏸ 다시 쓸 시각 — " if has_hard else "⚠ 사용량 초기화 — "
        text = prefix + "  │  ".join(parts)
        if self.pause_summary.text() != text:
            self.pause_summary.setText(text)
        if self.pause_summary.isHidden():
            self.pause_summary.show()
        if self.tray.toolTip() != text[:120]:
            self.tray.setToolTip(text[:120])

    def pause_short(self, key: str, now_dt: datetime) -> str | None:
        resume = self.pause_of(key)
        if not resume:
            return None
        entry = self.pause_entry(key)
        if usage_pause.is_warn_entry(entry):
            pct = entry.get("pct") if entry else None
            return f"⚠{pct}% {resume:%H:%M}" if pct else f"⚠{resume:%H:%M}"
        return f"⏸{resume:%H:%M}"

    def spent_mark(self, key: str, now_dt: datetime) -> tuple[str, str, bool] | None:
        """매니저 '작업·상태' 칸의 소진 표시(ISSUE-081): (짧은 글, 말풍선, 풀렸는지). 이어 갈 때까지 남는다 —
        멈춘 동안 '⏸09:20 「대화」', 풀린 뒤 '↺04:34 소진→09:20 풀림 「대화」'."""
        rec = self.closed_state(key)
        if not rec:
            return None
        at, resume = str(rec.get("at") or "")[11:16], str(rec.get("resume") or "")[11:16]
        title = str(rec.get("title") or "")
        quoted = f" 「{title[:24]}」" if title else ""
        state = CLOSE_STATE_LABEL.get(rec.get("state"), "")
        waiting = self.spent_waiting(key, now_dt)
        if waiting:
            return (f"⏸{waiting:%H:%M}{quoted}",
                    f"{at} 토큰이 끝나 멈춘 대화: {title or '(제목 모름)'} — {state}, {waiting:%H:%M} 풀림", False)
        return (f"↺{at} 소진→{resume} 풀림{quoted}" if resume else f"↺{at} 소진·풀림{quoted}",
                f"{at}에 토큰이 끝나 멈췄던 대화: {title or '(제목 모름)'} — {state}" + (f", {resume} 풀림" if resume else "")
                + "\n아직 이어서 안 함 → 열기 ▾ → '소진된 것 모두 이어서'(이어 가면 표시가 사라짐)", True)

    BOARD_OPEN_HEADS = ("진행", "MR중", "막힘", "검토", "대기")   # 작업반장에게 보일 남은 일(이 차례로)

    def board_summary(self, group: str) -> dict | None:
        """그룹 작업표 요약(작업반장용, ISSUE-089): 상태별 개수 + 남은 일(진행·MR중·막힘·검토·대기) 짧게.
        저장소·구글 문서를 새로 읽지 않고 매니저가 이미 읽어 둔 task_boards 만 쓴다."""
        board = getattr(self, "task_boards", {}).get(group)
        if not board:
            return None
        if board.get("error"):
            return {"error": board["error"], "counts": {}, "open": []}
        tasks = list((board.get("tasks") or {}).values())
        counts: dict[str, int] = {}
        for t in tasks:
            head = task_board.status_head(t["status"])
            counts[head] = counts.get(head, 0) + 1
        rank = {h: i for i, h in enumerate(self.BOARD_OPEN_HEADS)}
        open_rows = sorted((t for t in tasks if task_board.status_head(t["status"]) in rank),
                           key=lambda t: rank[task_board.status_head(t["status"])])
        owners = board.get("owners") or {}
        return {"error": "", "counts": counts, "open": [
            {"id": t["id"], "status": t["status"][:40], "worker": (owners.get(t["id"]) or [t.get("worker", "")])[0],
             "text": _MULTI_WS_RE.sub(" ", t["text"])[:140]} for t in open_rows[:20]]}

    def board_task_history(self, groups: list[dict], todos: dict | None = None,
                           names: dict[str, str] | None = None, now_dt: datetime | None = None) -> list[dict]:
        """그룹(저장소)별 작업 이력(ISSUE-119 1단계): 이미 읽은 task_boards·매니저 대화 묶음만 쓴다."""
        th0 = time.perf_counter()
        boards = getattr(self, "task_boards", {}) or {}
        if not boards:
            self._last_history_ms = 0.0
            return []
        names = names or {}
        todos = todos or {}
        chat_items = getattr(self, "chat_items", {}) or {}
        boards_ver = getattr(self, "task_boards_ver", 0)
        ref_dt = now_dt or datetime.now()
        now_key = ref_dt.strftime("%Y-%m-%d %H:%M")
        cache = getattr(self, "_history_cache", None)
        if cache is None:
            cache = {}
            self._history_cache = cache
        out: list[dict] = []
        for g in groups:
            gname = g.get("name", "")
            board = boards.get(gname)
            if not board:
                continue
            if board.get("error"):
                out.append({"group": gname, "error": board["error"], "rows": [], "older_done": 0, "days": 5})
                continue
            raw_tasks = board.get("tasks") or {}
            todo_pairs: list[tuple[str, str]] = []
            for item in todos.values():
                if not isinstance(item, dict) or (item.get("group") and item.get("group") != gname):
                    continue
                tids = _BOARD_TID_RE.findall(item.get("text") or "")
                if not tids:
                    continue
                sids = [c.get("sid", "") for c in (item.get("chats") or ()) if isinstance(c, dict) and c.get("sid")]
                if item.get("sid"):
                    sids.append(item["sid"])
                for sid in sids:
                    who = names.get(sid) or sid.split(":")[-1].split("@")[0]
                    for t_raw in tids:
                        todo_pairs.append((t_raw.upper(), who))
            chat_pairs: list[tuple[str, str]] = []
            for entry in chat_items.values():
                if not isinstance(entry, dict) or (entry.get("group") and entry.get("group") != gname):
                    continue
                who = str(entry.get("name") or "")
                for k in entry.get("keys") or ():
                    chat_pairs.append((str(k).upper(), who))
            cards = g.get("cards") or []
            card_pairs: list[tuple[str, str]] = []
            card_meta_sig = []
            for c in cards:
                who = c.get("worker") or c.get("name") or ""
                card_meta_sig.append((c.get("key"), int(c.get("hwnd") or 0), bool(c.get("open")), who))
                for label in [*(c.get("tasks") or ()), c.get("chat_title") or ""]:
                    for t_raw in _BOARD_TID_RE.findall(str(label)):
                        card_pairs.append((t_raw.upper(), who))

            cache_key = (
                boards_ver, id(board), len(raw_tasks), len(board.get("merges") or ()),
                len(board.get("worklog") or ()), tuple(todo_pairs), tuple(chat_pairs),
                (tuple(card_meta_sig), tuple(card_pairs)), now_key,
            )
            cached = cache.get(gname)
            if cached is not None and cached[0] == cache_key:
                out.append(cached[1])
                continue

            done_dates = board.get("done_dates") or {}
            tasks = {tid: ({**t, "done_at": done_dates[tid]} if tid in done_dates and "done_at" not in t else dict(t))
                     for tid, t in raw_tasks.items()}
            by_upper = {tid.upper(): tid for tid in tasks}
            chats_by_tid: dict[str, list[str]] = {}

            def add_chat_worker(tid_raw: str, who: str) -> None:
                tid = by_upper.get(tid_raw.upper())
                if tid and who:
                    lst = chats_by_tid.setdefault(tid, [])
                    if who not in lst:
                        lst.append(who)

            for t_up, who in todo_pairs:
                add_chat_worker(t_up, who)
            for t_up, who in chat_pairs:
                add_chat_worker(t_up, who)
            for t_up, who in card_pairs:
                add_chat_worker(t_up, who)

            res = task_board.task_history(
                tasks, board.get("merges"), board.get("worklog"),
                now=ref_dt, days=5, chats=chats_by_tid,
            )
            for r in res["rows"]:
                card = next((c for c in cards if r["worker"] and
                             task_board.same_worker(r["worker"], c.get("worker", ""), c.get("name", ""))), None)
                if card and card.get("open") and card.get("hwnd"):
                    r.update(key=card["key"], hwnd=card["hwnd"], open=True)
            entry_out = {"group": gname, "error": "", **res}
            cache[gname] = (cache_key, entry_out)
            out.append(entry_out)
        self._last_history_ms = (time.perf_counter() - th0) * 1000.0
        rows_cnt = sum(len(x.get("rows") or ()) for x in out)
        older_cnt = sum(int(x.get("older_done") or 0) for x in out)
        deps_cnt = sum(len((r.get("deps") or r.get("trail") or ())) for x in out for r in (x.get("rows") or ()))
        if out:
            confirm_signal(119, f"작업 이력 표: 그룹 {len(out)} · 줄 {rows_cnt} · 지난 완료 {older_cnt} · 선행·이력 {deps_cnt}")
        return out

    def card_recent(self, sid: str) -> dict | None:
        """그 계정이 마지막으로 연 대화(공유 설정 — 닫힌 계정·다른 PC 것도): 현황판·작업반장용(ISSUE-087)."""
        work = self.work_chats_records.get(sid) or {}
        url = work.get("url") or self.cfg.get("last_chat_urls", {}).get(sid)
        if not url:
            return None
        rec = (self.cfg.get("chat_history", {}).get(sid) or {}).get(url) or {}
        title = rec.get("title") or (work.get("title") if work.get("url") == url else "")
        return {"url": url, "title": str(title or ""), "project": str(rec.get("project") or ""),
                "status": str(rec.get("status") or ""), "seen": str(rec.get("seen") or "")}

    def recent_chat_mark(self, key: str) -> tuple[str, str] | None:
        """매니저 '작업·상태' 칸의 최근 대화(소진 표시가 없을 때, ISSUE-083): (짧은 글, 말풍선).
        그 계정이 마지막으로 연 대화(last_chat_urls — 공유 설정이라 닫힌 계정·다른 PC 것도)의 제목을 대화 기록에서 찾는다."""
        sid = self.sid(key)
        work = self.work_chats_records.get(sid) or {}
        url = work.get("url") or self.cfg.get("last_chat_urls", {}).get(sid)
        if not url:
            return None
        rec = (self.cfg.get("chat_history", {}).get(sid) or {}).get(url) or {}
        title = str(rec.get("title") or "")
        if not title:   # 기록에 제목이 아직 없으면 열린 창 제목에서
            for hwnd in self._tick_hwnds(key):
                st = self.windows.get(hwnd) or {}
                if st.get("chat_url") == url:
                    wt = self._tick_title(hwnd)
                    if is_claude_title(wt):
                        title = chat_title_from_window(wt)
                        break
        if not title:
            return None
        project = str(rec.get("project") or "")
        seen = str(rec.get("seen") or "")
        tip = f"최근 대화: {title}" + (f" (프로젝트 {project})" if project else "") + (
            f" · {seen[5:10].replace('-', '/')} {seen[11:16]} 봄" if len(seen) >= 16 else "")
        return f"「{title[:18].rstrip()}{'…' if len(title) > 18 else ''}」", tip

    def viewing_chat_mark(self, key: str) -> str:
        sid = self.sid(key)
        active_url = (self.work_chats_records.get(sid) or {}).get("url")
        if not active_url:   # 아직 작업 대화를 모르면 '보는 중'이라 할 수 없음
            return ""
        for hwnd in self._tick_hwnds(key):
            st = self.windows.get(hwnd) or {}
            url = st.get("chat_url")
            if not url or url == active_url:
                continue
            rec = (self.cfg.get("chat_history", {}).get(sid) or {}).get(url) or {}
            title = str(rec.get("title") or chat_title_from_window(self._tick_title(hwnd)) or "다른 대화")
            return f"👁 보는 중: {title[:20]}{'…' if len(title) > 20 else ''}"
        return ""

    def pause_text(self, key: str, now_dt: datetime) -> str | None:
        resume = self.pause_of(key)
        if not resume:
            return None
        entry = self.pause_entry(key)
        remain = fmt_long((resume - now_dt).total_seconds())
        if usage_pause.is_warn_entry(entry):
            pct = entry.get("pct") if entry else None
            pct_txt = f"{pct}% 사용 · " if pct else ""
            return f"⚠ {pct_txt}{resume:%H:%M} 초기화 ({remain})"
        return f"⏸ {resume:%H:%M}까지 ({remain})"

    def set_pause_by_hand(self, key: str):
        text, ok = QInputDialog.getText(self, "다시 쓸 시각 적기",
                                        "창에 뜬 안내를 붙여 넣거나 시각만 적으세요\n(예: 오후 12:10 / 2시간 후 / 3:30 PM):")
        if not ok or not text.strip():
            return
        line = text if usage_pause.PAUSE_WORDS.search(text) else f"다시 사용 {text}"
        if not self.record_pause(key, line):
            QMessageBox.information(self, "다시 쓸 시각", "시각을 못 읽었어요. '오후 12:10', '14:20', '2시간 후' 처럼 적어 주세요.")

    def clear_pause(self, key: str):
        self.reload_pauses(force=True)
        name = self.sid(key)
        if name in self.pauses:
            self.cfg["pause_done"][name] = {
                "text": self.pauses[name].get("text", ""),
                "until": (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes"),
            }
            # 수동으로 일시중지를 지워도 returned_handled 에서 제거해 일괄 열기에 포함되게 함
            handled = self.cfg.setdefault("returned_handled", [])
            if name in handled:
                handled.remove(name)
            del self.pauses[name]
            self.save_pauses()
            self.save()

    def set_text_watch(self, hwnds: list[int]):
        current = ", ".join(self.windows[hwnds[0]]["text_watch"])
        text, ok = QInputDialog.getText(
            self, "글자 감시", f"창 {len(hwnds)}개에서 이 글이 나타나면 알립니다(여러 개는 쉼표로, 비우면 끔).\n"
                             "20초마다 지금 보이는 탭의 페이지 글을 확인합니다.", text=current)
        if not ok:
            return
        phrases = [p.strip() for p in text.split(",") if p.strip()]
        for hwnd in hwnds:
            self.windows[hwnd]["text_watch"] = phrases
            self.windows[hwnd]["text_seen"] = set()
        if phrases:
            self.start_scan()

    def click_phrase(self, hwnds: list[int]):
        phrase, ok = QInputDialog.getText(
            self, "문구 찾아 누르기",
            f"창 {len(hwnds)}개에서 이 글이 적힌 단추·링크를 찾아 누릅니다.\n(먼저 찾은 것을 보여 주고 한 번 더 묻습니다)",
            text=self.cfg.get("last_click", ""))
        phrase = phrase.strip()
        if not ok or not phrase:
            return
        self.cfg["last_click"] = phrase
        self.save()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        found, missing = [], []
        try:
            for hwnd in hwnds:
                try:
                    hit = find_clickable(hwnd, phrase)
                except Exception:
                    hit = None
                (found.append((hwnd, *hit)) if hit else missing.append(self.label(hwnd)))
        finally:
            QApplication.restoreOverrideCursor()
        if not found:
            QMessageBox.information(self, "문구 찾아 누르기", f"'{phrase}' 단추·링크를 찾지 못했습니다.")
            return
        lines = [f"{self.label(h)} — {desc}" for h, _, desc in found][:12]
        note = f"\n\n못 찾음: {', '.join(missing)}" if missing else ""
        if QMessageBox.question(self, "문구 찾아 누르기",
                                f"찾았습니다. 누를까요?\n\n" + "\n".join(lines) + note) != QMessageBox.StandardButton.Yes:
            return
        done = []
        for hwnd, control, _ in found:
            try:
                done.append(press_control(control, hwnd))
            except Exception:
                missing.append(self.label(hwnd))
        self.statusBar().showMessage(f"'{phrase}' {len(done)}곳을 눌렀습니다." +
                                     (f" / 못 누름·못 찾음: {', '.join(missing)}" if missing else ""), 15000)

    # ───── 작업 시간 ─────
    def work_key(self, item: QTreeWidgetItem) -> str | None:
        if item is None or item is self.other_group:
            return None
        return item.data(0, ROLE) or f"group:{item.text(0)}"

    def work_label(self, wkey: str) -> str:
        if wkey.startswith("group:"):
            return f"그룹 {wkey[6:]}"
        if self.is_memo(wkey):
            return self.cfg.get("memo_accounts", {}).get(wkey, wkey)
        if wkey.startswith("@"):
            return f"기타 · {self.other_name(wkey[1:])}"
        if "acct:" in wkey and wkey not in self.profiles:   # 이 PC 에 없는 계정
            return wkey.replace("edge:acct:", "Edge · ").replace("acct:", "")
        return self.profiles.get(wkey, wkey)

    def group_of(self, key: str) -> str | None:
        for item in self.profile_items():
            if item.data(0, ROLE) == key and item.parent() and item.parent() is not self.other_group:
                return item.parent().text(0)
        return None

    def start_work(self, wkey: str, alert_hours: float | None = None):
        hours = self.work_spin.value() if alert_hours is None else alert_hours
        self.cfg["work"][wkey] = {"start": time.time(), "alert_min": round(hours * 60), "alerted": False}
        self.save()
        self.refresh_work(time.time())
        alert = f"\n{fmt_long(hours * 3600)} 뒤에 알립니다." if hours else ""
        self.popup.show_text(f"⏱ {self.work_label(wkey)}\n작업 시간 재기 시작 ({time.strftime('%H:%M')}){alert}")

    def stop_work(self, wkey: str):
        work = self.cfg["work"].pop(wkey, None)
        self.save()
        self.refresh_work(time.time())
        if work:
            try:   # 기록이 안 남아도 멈추는 일은 그대로(이름·그룹만 남기고 창 글자는 남기지 않음)
                group = wkey[6:] if wkey.startswith("group:") else (self.group_of(wkey) or "")
                work_log.append(work_log.store_path(), self.work_label(wkey), group, work["start"], time.time())
            except Exception:
                pass
            self.popup.show_text(f"⏹ {self.work_label(wkey)}\n{fmt_long(time.time() - work['start'])} 작업하고 멈췄습니다.")

    def set_work_alert(self, wkey: str, hours: float):
        work = self.cfg["work"].get(wkey)
        if work:
            work.update(alert_min=round(hours * 60), alerted=False)
            self.save()
            self.refresh_work(time.time())

    def ask_alert_hours(self) -> float | None:
        hours, ok = QInputDialog.getDouble(self, "작업 알림", "몇 시간 뒤에 알릴까요? (0 = 알림 없음)",
                                           self.work_spin.value() or 5, 0, 24, 1)
        return hours if ok else None

    def work_text(self, wkey: str, now: float) -> str:
        work = self.cfg["work"][wkey]
        text = f"{self.work_label(wkey)}: {fmt_long(now - work['start'])} (시작 {time.strftime('%H:%M', time.localtime(work['start']))})"
        if work.get("alert_min"):
            left = work["alert_min"] * 60 - (now - work["start"])
            text += f" · 알림 {fmt_hm(work['alert_min'] * 60)}" + (" 지남" if left <= 0 else f"까지 {fmt_long(left)}")
        return text

    def overdue_keys(self, now: float | None = None) -> list[str]:
        """알림 시간이 지난 작업(프로필·그룹·기타 창 키)."""
        now = now or time.time()
        return [k for k, w in self.cfg["work"].items()
                if w.get("alert_min") and now - w["start"] >= w["alert_min"] * 60]

    def work_windows(self, wkey: str) -> list[int]:
        """작업 키에 딸린 열린 창: 프로필이면 그 프로필 창, 그룹이면 그 그룹 안 모든 프로필 창."""
        if wkey.startswith("group:"):
            name = wkey[6:]
            keys = set()
            for i in range(self.tree.topLevelItemCount()):
                group = self.tree.topLevelItem(i)
                if group is not self.other_group and group.text(0) == name:
                    keys = {group.child(j).data(0, ROLE) for j in range(group.childCount())}
        else:
            keys = {wkey}
        return [h for h in sorted(self.windows, key=self.sort_key) if self.windows[h]["key"] in keys]

    def close_work_windows(self, wkeys: list[str]):
        """작업들의 열린 창을 확인 뒤 닫고, 그 작업 시간도 멈춘다."""
        now = time.time()
        wkeys = [k for k in wkeys if k in self.cfg["work"]]
        targets, lines = [], []
        for wkey in wkeys:
            hwnds = [h for h in self.work_windows(wkey) if h not in targets]
            targets += hwnds
            lines.append(f"{self.work_label(wkey)} — {fmt_long(now - self.cfg['work'][wkey]['start'])} 작업, 창 {len(hwnds)}개")
        if not wkeys:
            QMessageBox.information(self, "작업 시간", "시간이 다 된 작업이 없습니다.")
            return
        message = ("이 작업들의 열린 창을 닫고 작업 시간도 멈출까요?\n\n" + "\n".join(lines[:12]) +
                   (f"\n… 외 {len(lines) - 12}개" if len(lines) > 12 else "") +
                   f"\n\n닫을 창 모두 {len(targets)}개 (닫은 탭은 그 프로필 창에서 Ctrl+Shift+T 로 되살릴 수 있습니다)")
        if QMessageBox.question(self, "작업 시간 다 된 창 닫기", message) != QMessageBox.StandardButton.Yes:
            return
        self.close_now(targets)
        for wkey in wkeys:
            self.cfg["work"].pop(wkey, None)
        self.save()
        self.refresh_work(time.time())
        self.statusBar().showMessage(f"작업 {len(wkeys)}개를 멈추고 창 {len(targets)}개에 닫기를 보냈습니다.", 15000)

    def key_states(self, key: str) -> list[str]:
        """프로필(또는 기타 창) 키의 열린 창들 답글 상태(클로드 창 우선, 일시 중지는 ⏸ 시각으로 따로 보임)."""
        tc = getattr(self, "_tick_cache", None)
        if tc is not None and key in tc["states"]:
            return tc["states"][key]
        hwnds = self._tick_hwnds(key)
        out = []
        for h in hwnds:
            if h not in self.replies:
                continue
            other = self.viewing_other(h)   # 옛 대화를 보는 중이면 작업 대화의 마지막 상태(ISSUE-131)
            status = other["status"] if other else self.replies[h]["status"]
            if status in STATE_SHORT:
                out.append(status)
        if tc is not None:
            tc["states"][key] = out
        return out

    def column_state(self, item: QTreeWidgetItem, wkey: str | None) -> tuple[str, str]:
        """'작업' 칸에 붙일 상태 글과 말풍선. 프로필: 가장 급한 상태 하나, 그룹: 상태별 개수."""
        if not wkey:
            return "", ""
        if self.is_memo(wkey):
            return "📝 메모", "크롬 프로필 없는 메모 계정 (코덱스·안티그래비티 사용기간 기록용)"
        if not wkey.startswith("group:") and self.is_claude_excluded(wkey):
            return "🚫 제외", "클로드 스캔·자동화 제외 프로필"
        if wkey.startswith("group:"):
            counts: dict[str, int] = {}
            paused = 0
            for i in range(item.childCount()):
                key = item.child(i).data(0, ROLE)
                states = self.key_states(key)
                if states:
                    top = min(states, key=STATE_ORDER.index)
                    counts[top] = counts.get(top, 0) + 1
                if self.pause_of(key) and self.is_hard_pause(key):
                    paused += 1
            parts = [f"{STATE_SHORT[s][0]}{counts[s]}" for s in STATE_ORDER if counts.get(s)]
            if paused:
                parts.append(f"⏸{paused}")
            tip = ", ".join(f"{STATE_SHORT[s]} {counts[s]}" for s in STATE_ORDER if counts.get(s))
            return " ".join(parts), (tip + (f", ⏸ 못 씀 {paused}" if paused else "")).strip(", ")
        states = self.key_states(wkey)
        hwnds = self._tick_hwnds(wkey)
        bg_tabs = [self.windows[h]["claude_tab"] for h in hwnds if self.windows[h].get("claude_tab")]
        if not states:
            if any(is_claude_title(self._tick_title(h)) for h in hwnds):
                return "💬 클로드", "클로드 창 열림 (메시지 없음 또는 본문 읽기 대기)"
            if bg_tabs:
                return "💬 클로드(탭)", f"백그라운드 클로드 탭: {bg_tabs[0]}"
            return "", ""
        top = min(states, key=STATE_ORDER.index)
        sleeping = any(self.replies.get(h, {}).get("sleeping") and self.replies.get(h, {}).get("status") == top for h in hwnds)
        short = f"💤 {STATE_SHORT[top]}" if sleeping else STATE_SHORT[top]
        tip = f"창 {len(states)}개: " + ", ".join(STATE_SHORT[s] for s in states) if len(states) > 1 else STATE_SHORT[top]
        if sleeping:
            tip += "\n💤 절전 탭 — 이전 상태 유지"
        if bg_tabs:
            tip += f"\n백그라운드 클로드 탭: {bg_tabs[0]}"
        return short, tip

    def check_quota_pauses(self, now_dt: datetime) -> None:
        """코덱스·안티그래비티 갱신 시각이 지난 표시를 지우고 알린다."""
        changed = False
        for svc, (label, _) in QUOTA_SERVICES.items():
            store = self.cfg["quota_pauses"][svc]
            for key in list(store):
                if self.service_unavailable(key, svc):
                    continue
                if quota_pause_text(store.get(key), now_dt) is None:
                    del store[key]
                    changed = True
                    who = self.work_label(key)
                    message = f"{label} 사용량 갱신 시각이 되었습니다."
                    self.notify(f"▶ {who}", message, 10)
        if changed:
            self.save()

    def refresh_work(self, now: float):
        """트리 '작업' 칸과 코덱스·안티그래비티 칸을 고치고, 정한 시간이 지난 작업은 한 번 알린다."""
        from side_bar import KIND
        status_colors = {icon: color for icon, _label, color in KIND.values()}
        work = self.cfg["work"]
        for wkey, w in work.items():
            if w.get("alert_min") and not w.get("alerted") and now - w["start"] >= w["alert_min"] * 60:
                w["alerted"] = True
                self.save()
                message = f"작업 시작한 지 {fmt_long(now - w['start'])} 지났습니다."
                self.notify(f"⏱ {self.work_label(wkey)}", message, 15, beep=True)
        now_dt = datetime.now()
        self.check_quota_pauses(now_dt)
        overdue = self.overdue_keys(now)
        if overdue:
            count = sum(len(self.work_windows(k)) for k in overdue)
            ov_txt = f"⏱ 시간 다 된 창 닫기 ({count})"
            if self.overdue_button.text() != ov_txt:
                self.overdue_button.setText(ov_txt)
            if self.overdue_button.isHidden():
                self.overdue_button.show()
        elif not self.overdue_button.isHidden():
            self.overdue_button.hide()

        win_titles = {h: win_title(h) for h in self.windows}
        hwnds_by_key: dict[str, list[int]] = {}
        for h, st in self.windows.items():
            hwnds_by_key.setdefault(st["key"], []).append(h)
        for hs in hwnds_by_key.values():
            if len(hs) > 1:
                hs.sort(key=lambda h: 0 if is_claude_title(win_titles[h]) else 1)

        row_sigs = self.__dict__.setdefault("_work_row_sigs", {})
        self._tick_cache = {"titles": win_titles, "hwnds": hwnds_by_key, "states": {}, "rec": {}}
        self.building = True
        try:
            items = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
            for item in items + self.profile_items():
                wkey = self.work_key(item)
                w = work.get(wkey) if wkey else None
                pause = self.pause_text(wkey, now_dt) if wkey and not wkey.startswith("group:") else None
                pause_badge = self.pause_short(wkey, now_dt) if pause else None
                profile = bool(wkey and not wkey.startswith("group:") and item.data(0, ROLE))
                mark = self.spent_mark(wkey, now_dt) if profile and not self.is_memo(wkey) else None
                if mark and (not pause_badge or pause_badge.startswith("⏸")):   # 멈춘 대화 이름까지(ISSUE-081)
                    pause_badge = mark[0]
                recent = self.recent_chat_mark(wkey) if profile and not mark and not self.is_memo(wkey) else None
                viewing = self.viewing_chat_mark(wkey) if profile and not self.is_memo(wkey) else ""
                state, state_tip = self.column_state(item, wkey)
                worker_text, worker_tip, blocked = self.worker_column(item)
                status_icon = state.split(" ", 1)[0] if state else "💤"
                if pause_badge and pause_badge.startswith("⏸"):
                    status_icon = "⏸"
                work_col_txt = " · ".join(t for t in (f"{status_icon} {worker_text}", fmt_hm(now - w["start"]) if w else "",
                                                      state, pause_badge or "", recent[0] if recent else "", viewing) if t)
                work_col_tip = "\n".join(t for t in (worker_tip, self.work_text(wkey, now) if w else "", state_tip,
                                                     pause or "", mark[1] if mark else "",
                                                     recent[1] if recent else "", viewing) if t)
                lifted = bool(mark and mark[2])   # 소진됐다 풀렸는데 아직 안 이어 감 — 청록 글 + 이름 칸 빨간 점
                if lifted and self.is_resuming(item.data(0, ROLE)):   # 이어서 처리 중 — 빨간 점 대신 노란 점(ISSUE-180)
                    lifted = "resuming"
                    work_col_tip += "\n⏳ 이어서 중 — 창을 읽고 단추를 누르거나 '계속'을 입력하는 중"
                fg_key = ("alert" if (w and w.get("alerted")) or blocked else
                          "lifted" if lifted else
                          status_icon if status_icon in status_colors else "")

                key = item.data(0, ROLE)
                col0_txt: str | None = None
                tag_str: str | None = None
                quota_entries: list[tuple[str, int, bool, object, str, str, str]] = []
                if key:
                    if key in self.profiles or self.is_memo(key):
                        tags = self.profile_tags(key)
                        col0_txt = self.profile_display_name(key)
                        tag_str = ", ".join(tags) if tags else ""
                    for svc, (svc_name, col) in QUOTA_SERVICES.items():
                        unavailable = bool(wkey and self.service_unavailable(wkey, svc))
                        qinfo = quota_pause_text(self.cfg["quota_pauses"][svc].get(wkey), now_dt) if wkey and not unavailable else None
                        if svc == "codex" and not unavailable:
                            score = self.cfg.get("quota_scores", {}).get(wkey)
                            scrubbing = self.tree._scrub is not None and self.tree._scrub[0] is item
                            score_val = None if scrubbing else (score if isinstance(score, int) else None)
                            tips = [f"코덱스 수치: {score}/100" if isinstance(score, int) else "코덱스 수치 없음"]
                            if qinfo:
                                tips.append(qinfo[1])
                            tips.append("왼쪽 막대를 누르거나 끌면 0~100(5씩), 막대 위 Ctrl+휠은 1씩. 여러 줄을 고르고 끌면 모두. "
                                        "Alt+클릭은 갱신 일시 표시")
                            quota_entries.append((svc, col, unavailable, (scrubbing, score_val), qinfo[0] if qinfo else "", "\n".join(tips), ""))
                        else:
                            if svc == "antigravity" and not unavailable and wkey:
                                left = ((self.cfg.get("quota_left") or {}).get("antigravity") or {}).get(self.sid(wkey))
                                qinfo = antigravity_cell(qinfo, left, now_dt) or qinfo
                            ag_mark = qinfo[0][:1] if svc == "antigravity" and qinfo and not unavailable else ""
                            icon_key = ag_mark if ag_mark in ("⏸", "▶") else ""
                            qtxt = qinfo[0][1:].strip() if icon_key else ("×" if unavailable else qinfo[0] if qinfo else "")
                            qtip = (f"{svc_name} 계정 사용 불가 (프로필 메뉴에서 변경)" if unavailable else
                                    qinfo[1] if qinfo else f"{svc_name}: Alt+클릭으로 다 씀 표시")
                            quota_entries.append((svc, col, unavailable, None, qtxt, qtip, icon_key))

                new_sig = (work_col_txt, work_col_tip, fg_key, lifted, col0_txt, tag_str, tuple(quota_entries))
                if row_sigs.get(id(item)) == new_sig:
                    continue
                row_sigs[id(item)] = new_sig

                if item.text(WORK_COL) != work_col_txt:
                    item.setText(WORK_COL, work_col_txt)
                if item.toolTip(WORK_COL) != work_col_tip:
                    item.setToolTip(WORK_COL, work_col_tip)
                item.setForeground(WORK_COL, QBrush(WORK_ALERT_COLOR) if fg_key == "alert" else
                                   QBrush(LIFTED_COLOR) if fg_key == "lifted" else
                                   QBrush(QColor(status_colors[fg_key])) if fg_key in status_colors else QBrush())
                if profile and (item.data(0, SPENT_ROLE) or False) != lifted:
                    item.setData(0, SPENT_ROLE, lifted)
                if key:
                    if col0_txt is not None:
                        if item.text(0) != col0_txt:
                            item.setText(0, col0_txt)
                        if (item.data(0, TAG_ROLE) or "") != tag_str:
                            item.setData(0, TAG_ROLE, tag_str)
                    for svc, col, unavailable, score_pair, qtxt, qtip, icon_key in quota_entries:
                        if svc == "codex" and not unavailable:
                            scrubbing, score_val = score_pair
                            if not scrubbing and item.data(col, SCORE_ROLE) != score_val:
                                item.setData(col, SCORE_ROLE, score_val)
                        if item.text(col) != qtxt:
                            item.setText(col, qtxt)
                        if svc == "antigravity":
                            item.setIcon(col, ag_icon(icon_key) if icon_key else QIcon())
                        if item.toolTip(col) != qtip:
                            item.setToolTip(col, qtip)
                        item.setForeground(col, QBrush(QColor("#9099a3")) if unavailable else QBrush())
        finally:
            self._tick_cache = None
            self.building = False

    def tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is not None and item.data(0, FOREIGN_ROLE) is not None:   # 다른 PC 계정 행(이 PC에 없음)
            sid = item.data(0, FOREIGN_ROLE)
            menu = QMenu(self)
            menu.addAction("Claude 계정(이메일) 정하기… (공유 설정 — 모든 PC)", lambda: self.ask_foreign_link(sid))
            menu.addAction("공유 설정에서 이 항목 지우기…", lambda: self.forget_foreign(sid))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        wkey = self.work_key(item)
        if not wkey:
            return
        menu = QMenu(self)
        now = time.time()
        if wkey in self.cfg["work"]:
            info = menu.addAction(self.work_text(wkey, now))
            info.setEnabled(False)
            menu.addAction("작업 시간 멈춤", lambda: self.stop_work(wkey))
            menu.addAction("이 작업의 창 모두 닫고 작업 시간 멈춤", lambda: self.close_work_windows([wkey]))
            menu.addAction("0부터 다시 재기", lambda: self.start_work(wkey, self.cfg["work"][wkey].get("alert_min", 0) / 60))
            sub = menu.addMenu("알림 바꾸기")
        else:
            hours = self.work_spin.value()
            menu.addAction(f"작업 시간 재기 시작" + (f" ({fmt_long(hours * 3600)} 뒤 알림)" if hours else ""),
                           lambda: self.start_work(wkey))
            sub = menu.addMenu("작업 시간 재기 시작 + 알림")
        apply = (lambda h: self.set_work_alert(wkey, h)) if wkey in self.cfg["work"] else (lambda h: self.start_work(wkey, h))
        for hours in (1, 2, 3, 4, 5, 6, 8):
            sub.addAction(f"{hours}시간 뒤", lambda h=hours: apply(h))
        sub.addAction("알림 없음", lambda: apply(0))
        sub.addAction("직접 입력…", lambda: (lambda h: h is not None and apply(h))(self.ask_alert_hours()))
        selected_items = self.tree.selectedItems()
        selected_keys = self.selected_profiles()
        if len(selected_items) > 1 and selected_keys:
            launchable = [k for k in selected_keys if k in self.profile_info]
            open_hwnds = [h for h in sorted(self.windows, key=self.sort_key)
                          if self.windows[h]["key"] in set(selected_keys)]
            menu.addSeparator()
            if launchable:
                menu.addAction(f"고른 프로필 {len(launchable)}개 열기",
                               lambda keys=launchable: self.open_profiles(keys))
                menu.addAction(f"고른 프로필 {len(launchable)}개 열고 최근 대화로",
                               lambda keys=launchable: self.open_and_enter_recent(keys))
            close_act = menu.addAction(
                f"고른 프로필 창 닫기 ({len(open_hwnds)}개)",
                lambda hwnds=open_hwnds, n=len(selected_keys): self.confirm_close(hwnds, f"고른 프로필 {n}개의 창"),
            )
            close_act.setEnabled(bool(open_hwnds))
            menu.addSeparator()
            for svc, (svc_name, _) in QUOTA_SERVICES.items():
                period = "1달" if svc == "codex" else "1주"
                menu.addAction(f"고른 프로필 {svc_name} 다 씀 ({period})",
                               lambda s=svc, ks=selected_keys: self.set_quota_pause(ks, s, True))
                menu.addAction(f"고른 프로필 {svc_name} 갱신 일시 수정…",
                               lambda s=svc, ks=selected_keys: self.edit_quota_pause(ks, s))
                all_unavailable = all(self.service_unavailable(k, svc) for k in selected_keys)
                menu.addAction(
                    f"고른 프로필 {svc_name} 사용 가능 표시" if all_unavailable
                    else f"고른 프로필 {svc_name} 사용 불가 표시 (×)",
                    lambda s=svc, ks=selected_keys, off=all_unavailable:
                        self.set_service_unavailable(ks, s, not off),
                )
                if any(self.cfg["quota_pauses"][svc].get(k) for k in selected_keys):
                    menu.addAction(f"고른 프로필 {svc_name} 표시 해제",
                                   lambda s=svc, ks=selected_keys: self.set_quota_pause(ks, s, False))
            menu.addAction("고른 프로필 코덱스 수치 입력…", lambda ks=selected_keys: self.set_codex_score(ks))
            menu.addSeparator()
            any_incl = any(not self.is_claude_excluded(k) for k in selected_keys)
            menu.addAction(
                "고른 프로필 클로드 스캔 제외" if any_incl else "고른 프로필 클로드 스캔 포함",
                lambda ks=selected_keys, ex=any_incl: self.set_claude_excluded(ks, ex),
            )
            all_keep_tabs = all(self.keep_all_tabs(k) for k in selected_keys)
            menu.addAction(
                "고른 프로필 모든 탭 보존 해제" if all_keep_tabs else "고른 프로필 모든 탭 보존",
                lambda ks=selected_keys, off=all_keep_tabs: self.set_keep_all_tabs(ks, not off),
            )
            menu.addAction("고른 프로필 태그 설정…", lambda ks=selected_keys: self.set_profile_tags(ks))
            move_sub = menu.addMenu("그룹으로 옮기기")
            for i in range(self.tree.topLevelItemCount()):
                grp = self.tree.topLevelItem(i)
                if grp is not self.other_group and not grp.data(0, ROLE):
                    gname = grp.text(0)
                    move_sub.addAction(gname, lambda ks=selected_keys, gn=gname: self.move_profiles_to_group(ks, gn))
        elif item.data(0, ROLE):
            key = item.data(0, ROLE)
            if key in self.profile_info and not self.is_memo(key):
                menu.addAction("그룹 프로젝트 정하기…", lambda k=key: self.choose_group_project(k))
            hwnds = [h for h in sorted(self.windows, key=self.sort_key) if self.windows[h]["key"] == key]
            menu.addSeparator()
            if self.is_memo(key):
                menu.addAction("메모 이름·이메일 수정…", lambda k=key: self.edit_memo_account(k))
                menu.addAction("메모 계정 삭제", lambda k=key: self.remove_memo_accounts([k]))
            else:
                menu.addAction("열기", lambda k=key: self.open_profiles([k]))
                menu.addAction("열고 최근 대화로", lambda k=key: self.open_and_enter_recent([k]))
                shell_sub = menu.addMenu("짝 명령 창 열기")
                shell_folders = list(self.cfg.get("shell_folders") or [])
                for idx, folder in enumerate(shell_folders):
                    if folder:
                        shell_sub.addAction(f"{idx + 1}. {shell_folder_name(folder)}",
                                            lambda i=idx, k=key: self.open_shell_folder(i, profile_key=k))
                shell_sub.addSeparator()
                shell_sub.addAction("폴더 더하기·바꾸기…", self.set_shell_folders)
                menu.addAction("작업자 이름…" + (f" ({self.worker_name(key)})" if self.worker_name(key) else ""),
                               lambda k=key: self.ask_worker_name(k))
                close_act = menu.addAction(
                    f"이 프로필 창 닫기 ({len(hwnds)}개)",
                    lambda hs=hwnds: self.confirm_close(hs, "이 프로필의 창"),
                )
                close_act.setEnabled(bool(hwnds))
                if self.needs_link(key):
                    menu.addAction("❓ 계정 연결… (다른 PC와 같은 그룹으로)", lambda k=key: self.ask_profile_link(k))
                else:   # 로그인 이메일이 Claude 계정과 다르면 바꾼다 — 공유 설정에 저장돼 모든 PC 공통(ISSUE-043)
                    link, own = self.linked_account(key), self.own_account(key)
                    menu.addAction(f"Claude 계정(이메일) 바꾸기… ({link or own or key})",
                                   lambda k=key: self.ask_profile_link(k))
                    if link:
                        menu.addAction(f"계정 연결 해제 (로그인 이메일 {own}로)" if own else "계정 연결 해제",
                                       lambda k=key: self.relink_profile(k, None))
            move_sub = menu.addMenu("그룹으로 옮기기")
            cur_grp = item.parent().text(0) if item.parent() else ""
            for i in range(self.tree.topLevelItemCount()):
                grp = self.tree.topLevelItem(i)
                if grp is not self.other_group and not grp.data(0, ROLE):
                    gname = grp.text(0)
                    act = move_sub.addAction(gname, lambda k=key, gn=gname: self.move_profiles_to_group([k], gn))
                    act.setEnabled(gname != cur_grp)
            menu.addSeparator()
            score = self.cfg.get("quota_scores", {}).get(key)
            menu.addAction("코덱스 수치 입력…", lambda k=key: self.set_codex_score([k]))
            if isinstance(score, int):
                menu.addAction("코덱스 수치 지우기", lambda k=key: self.clear_codex_score([k]))
            if not self.is_memo(key):
                chat_sub = menu.addMenu("대화로 들어가기")
                chats = self.saved_chats(key)
                for list_name, chat in chats[:30]:
                    title = str(chat.get("title") or "")
                    if title:
                        label = f"{title}  · {list_name}" if list_name else title
                        chat_sub.addAction(label, lambda k=key, t=title, u=chat.get("url") or None:
                                           self.open_chat_by_title(k, t, u))
                if chats:
                    chat_sub.addSeparator()
                chat_sub.addAction("대화 이름으로 찾아 들어가기…", lambda k=key: self.ask_open_chat(k))
            menu.addAction("계정별 대화 목록 관리…", lambda k=key: self.manage_account_chat_lists(k))
            for svc, (svc_name, _) in QUOTA_SERVICES.items():
                unavailable = self.service_unavailable(key, svc)
                if not unavailable:
                    period = "1달" if svc == "codex" else "1주"
                    active = bool(quota_pause_text(self.cfg["quota_pauses"][svc].get(key), datetime.now()))
                    menu.addAction(
                        f"{svc_name} 표시 해제" if active else f"{svc_name} 다 씀 ({period})",
                        lambda s=svc, k=key, act=active: self.set_quota_pause([k], s, not act),
                    )
                    menu.addAction(
                        f"{svc_name} 갱신 일시 수정…",
                        lambda s=svc, k=key: self.edit_quota_pause([k], s),
                    )
                menu.addAction(
                    f"{svc_name} 사용 가능 표시" if unavailable else f"{svc_name} 사용 불가 표시 (×)",
                    lambda s=svc, k=key, un=not unavailable: self.set_service_unavailable([k], s, un),
                )
            keep_tabs = self.keep_all_tabs(key)
            menu.addAction("모든 탭 보존 해제" if keep_tabs else "모든 탭 보존 (탭 정리에서 제외)",
                           lambda k=key, keep=not keep_tabs: self.set_keep_all_tabs([k], keep))
            excluded = self.is_claude_excluded(key)
            menu.addSeparator()
            menu.addAction(
                "클로드 스캔·자동화 다시 포함" if excluded else "클로드 안 쓰는 프로필 (스캔 제외)",
                lambda k=key, ex=not excluded: self.set_claude_excluded([k], ex),
            )
            menu.addAction("태그 설정…", lambda k=key: self.set_profile_tags([k]))
            for tag in self.profile_tags(key):
                menu.addAction(f"'{tag}' 태그 프로필 모두 고르기", lambda t=tag: self.select_by_tag(t))
        elif item is not self.other_group:   # 그룹
            group = item.text(0)
            menu.addSeparator()
            ren_act = menu.addAction("그룹 이름 바꾸기… (F2)", lambda it=item: self.rename_group(it))
            ren_act.setEnabled(group != UNGROUPED)
            order_sub = menu.addMenu("그룹 순서")
            names = self.group_names()
            idx = names.index(group) if group in names else -1
            for where, label, enabled in (
                ("up", "위로", idx > 0),
                ("down", "아래로", 0 <= idx < len(names) - 1),
                ("top", "맨 위로", idx > 0),
                ("bottom", "맨 아래로", 0 <= idx < len(names) - 1),
            ):
                act = order_sub.addAction(label, lambda g=group, w=where: self.move_group_order(g, w))
                act.setEnabled(enabled)
            menu.addAction("이 그룹에 메모 계정 추가… (크롬 없는 ChatGPT 등)", lambda g=group: self.add_memo_account(group=g))
            from side_bar import add_group_window_actions
            add_group_window_actions(menu, self, group)
            menu.addSeparator()
            menu.addAction("이 그룹: ① 새 채팅 (프롬프트)",
                           lambda g=group: self.run_group_mode("new", targets=self.work_windows(f"group:{g}")))
            menu.addAction("이 그룹: ② 계속 진행 (최근 대화)",
                           lambda g=group: self.run_group_mode("continue", targets=self.work_windows(f"group:{g}")))
            menu.addAction("이 그룹: ③ 추천대로 진행",
                           lambda g=group: self.run_group_mode("recommend", targets=self.work_windows(f"group:{g}")))
            menu.addAction("이 그룹: 추천 행동 실행 (이어서·새로만)",
                           lambda g=group: self.run_recommended(targets=self.work_windows(f"group:{g}")))
            menu.addAction("이 그룹 지침·프롬프트 설정…", lambda g=group: self.edit_group_prompts(current=g))
            summary_on = group in self.cfg.get("summary_groups", [])
            summary_act = menu.addAction("대화 요약 제목 허용 (Gemini로 보냄)",
                                         lambda g=group, on=summary_on: self.set_summary_group(g, not on))
            summary_act.setCheckable(True)
            summary_act.setChecked(summary_on)
            menu.addAction("이 그룹에 저장된 프로젝트 지침 적용…", lambda g=group: self.apply_group_instructions(g))
            repo_text = self.cfg.get("group_repos", {}).get(group, "")
            menu.addAction(f"저장소 작업표 연결… ({repo_text or '없음'})", lambda g=group: self.edit_group_repo(g))
            n_check = len(self.cfg.get("group_checklists", {}).get(group, []))
            menu.addAction(f"맡김표 항목… ({n_check}개)", lambda g=group: self.edit_group_checklist(g))
            if n_check:
                menu.addAction("맡김표 항목 맡기기…", lambda g=group: self.pick_and_assign(g))
            menu.addSeparator()
            menu.addAction("이 그룹 창 바둑판 배열", lambda: self.arrange("tile", self.work_windows(f"group:{group}")))
            menu.addAction("이 그룹 창 최대화", lambda: self.arrange("max", self.work_windows(f"group:{group}")))
            menu.addAction("이 그룹 창 최소화", lambda: self.arrange("min", self.work_windows(f"group:{group}")))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def toggle_side_bar_setting(self, enabled: bool) -> None:
        self._side_bar_settings.setValue("enabled", enabled)
        if not hasattr(self, "side_bar"):
            return
        if enabled:
            self.side_bar.show()
        else:
            self.side_bar.hide()  # hideEvent 에서 ABM_REMOVE

    def side_bar_icon(self, key: str):
        """띠 줄에 쓸 트리 항목 아이콘(프로필 번호 사진)."""
        for it in self.profile_items():
            if it.data(0, ROLE) == key:
                return it.icon(0)
        return None

    def on_right_tab_changed(self, index: int) -> None:
        QSettings("MySkills", "ChromeProfilesManager").setValue("right_tab", index)
        tab_name = self.right_tabs.tabText(index) if hasattr(self, "right_tabs") and 0 <= index < self.right_tabs.count() else str(index)
        confirm_signal(129, f"오른쪽 탭 전환: {tab_name} · 창 {len(self.windows)} (눈으로: 열 배치·시작 URL 숨김)")
        if index in (0, 1) and self.isVisible():
            self.refresh_task_tabs()
            self.task_view_timer.start()
        else:
            self.task_view_timer.stop()

    def on_task_tree_click(self, item: QTreeWidgetItem, _column: int) -> None:
        target = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(target, dict) and (target.get("key") or target.get("hwnd")):
            self.side_bar_activate({"key": target.get("key", ""), "hwnd": target.get("hwnd", 0)})
        elif isinstance(target, dict) and target.get("section"):
            item.setExpanded(not item.isExpanded())

    def assign_task_row(self, group: str, item_key: str, title: str = "",
                        target_hwnd: int | None = None, confirm_busy: bool = True) -> None:
        """작업 탭 '❗ 안 잡음' 줄 우클릭 맡기기: 맡김표 항목이면 그대로, 아니면 작업 번호/제목으로 AssignDialog."""
        checklist = item_links.parse_items(self.cfg.get("group_checklists", {}).get(group, []))
        matched = next((i["key"] for i in checklist if i["key"] in (item_key, title)), "")
        kwargs = {}
        if target_hwnd is not None:
            kwargs["target_hwnd"] = target_hwnd
        if not confirm_busy:
            kwargs["confirm_busy"] = False
        if matched:
            self.assign_item(group, matched, **kwargs)
        else:
            aliases = [title] if title and title != item_key else []
            self.assign_item(group, item_key, fallback_item={"key": item_key, "aliases": aliases}, **kwargs)

    def assign_to_idle_account(self, group: str, item_key: str, title: str, cand: dict) -> None:
        """할 일 없는 계정(열린 끝남 또는 닫힘)에게 작업을 맡긴다(ISSUE-142)."""
        key = str(cand.get("key") or "").strip()
        if not key:
            return
        hwnd = int(cand.get("hwnd") or 0)
        if hwnd not in self.windows:
            open_hwnds = prioritize_claude_hwnds([h for h, st in self.windows.items() if st.get("key") == key])
            hwnd = open_hwnds[0] if open_hwnds else 0
        if hwnd:
            self.assign_task_row(group, item_key, title, target_hwnd=hwnd)
            return
        had_busy = bool(self._pending_assign_busy(group, item_key))
        if not self._confirm_assign_if_busy(group, item_key):
            return
        name = str(cand.get("name") or self.worker_name(key) or self.profiles.get(key, key).partition(" (")[0] or key)
        already = key in self.pending_idle_assign
        self.pending_idle_assign[key] = {
            "group": group, "item_key": item_key, "title": title, "name": name,
            "deadline": time.time() + 60.0, "confirmed_busy": had_busy,
        }
        self.statusBar().showMessage(f"{name}: 창을 여는 중… 뜨면 '{item_key}' 맡기기 창을 띄웁니다.", 15000)
        self.open_profiles([key])
        if not already:
            QTimer.singleShot(1000, lambda k=key: self._check_pending_idle_assign(k))

    def _check_pending_idle_assign(self, key: str) -> None:
        info = self.pending_idle_assign.get(key)
        if not info:
            return
        hwnds = [h for h, st in self.windows.items() if st.get("key") == key]
        if not hwnds and chrome_windows():
            self.sync_windows(time.time())
            hwnds = [h for h, st in self.windows.items() if st.get("key") == key]
        if hwnds:
            self.pending_idle_assign.pop(key, None)
            hwnd = prioritize_claude_hwnds(hwnds)[0]
            self.assign_task_row(
                info["group"], info["item_key"], info["title"],
                target_hwnd=hwnd, confirm_busy=not info.get("confirmed_busy"),
            )
            return
        if time.time() > info["deadline"]:
            self.pending_idle_assign.pop(key, None)
            self.statusBar().showMessage(f"{info['name']}: 창이 안 떠 못 맡김 ({info['item_key']})", 10000)
            automation_log("맡기기", [f"실패 {info['name']} — {info['item_key']} (창이 안 떠 못 맡김)"])
            return
        QTimer.singleShot(1000, lambda k=key: self._check_pending_idle_assign(k))

    def _task_item_group(self, item: QTreeWidgetItem) -> str:
        cur = item
        while cur is not None:
            data = cur.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and data.get("group"):
                return str(data["group"])
            skey = cur.data(0, Qt.ItemDataRole.UserRole + 1)
            if isinstance(skey, str) and ":" in skey:
                return skey.split(":", 1)[1]
            if cur.parent() is None:
                return cur.text(0).strip().split("  ", 1)[0].strip()
            cur = cur.parent()
        return ""

    def _task_item_info(self, item: QTreeWidgetItem) -> tuple[str, str] | None:
        if item.parent() is None or item.childCount() > 0:
            return None
        parent = item.parent()
        pdata = parent.data(0, Qt.ItemDataRole.UserRole) if parent else None
        pskey = parent.data(0, Qt.ItemDataRole.UserRole + 1) if parent else None
        if isinstance(pdata, dict) and pdata.get("section") in ("done", "idle"):
            return None
        if isinstance(pskey, str) and (pskey.startswith("done:") or pskey.startswith("idle:")):
            return None
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, dict):
            if data.get("done") or data.get("section") in ("done", "idle"):
                return None
            st = str(data.get("state") or "")
            if st and task_board.is_done(st):
                return None
        raw_text = item.text(0).strip()
        if " · ✅ " in raw_text or raw_text.startswith("✅") or raw_text.startswith("…"):
            return None

        tid = ""
        if isinstance(data, dict):
            tid = str(data.get("no") or data.get("id") or data.get("tid") or "").strip()
            if not tid:
                ak = str(data.get("assign_key") or "").strip()
                if ak and (re.fullmatch(r"T\d+(?:-\d+)?", ak, re.I) or (
                    re.fullmatch(r"[A-Z]{1,2}\d+(?:-\d+)?", ak, re.I)
                    and (raw_text == ak or raw_text.startswith(f"{ak} ·"))
                )):
                    tid = ak
        if not tid:
            m = re.search(r"\b(T\d+(?:-\d+)?)\b", raw_text)
            tid = m.group(1).upper() if m else ""
        if not tid:
            return None

        title = ""
        if isinstance(data, dict):
            title = str(data.get("assign_title") or data.get("title") or "").strip()
        if not title:
            parts = [p.strip() for p in raw_text.split(" · ")]
            if len(parts) > 1 and parts[0].upper() == tid.upper():
                title = parts[1]
            else:
                title = raw_text
        return tid, title

    def _task_section_rows(self, item: QTreeWidgetItem) -> list[tuple[str, str]]:
        if item.parent() is None or item.childCount() == 0:
            return []
        data = item.data(0, Qt.ItemDataRole.UserRole)
        skey = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if isinstance(data, dict) and data.get("section") in ("done", "idle"):
            return []
        if isinstance(skey, str) and (skey.startswith("done:") or skey.startswith("idle:")):
            return []
        rows: list[tuple[str, str]] = []
        seen: set[str] = set()
        for i in range(item.childCount()):
            info = self._task_item_info(item.child(i))
            if info and info[0] not in seen:
                seen.add(info[0])
                rows.append(info)
        return rows

    def _mark_done_repo(self, group: str) -> tuple[str, Path] | None:
        repo_text = str(self.cfg.get("group_repos", {}).get(group, "") or "").strip()
        if not repo_text or task_board.gdoc_id(repo_text):
            return None
        repo_path = group_repo_path(repo_text)
        return (repo_path.name or repo_text), repo_path

    def confirm_and_mark_done(self, group: str, tids: list[str]) -> None:
        repo_info = self._mark_done_repo(group)
        if not repo_info or not tids:
            return
        repo_label, repo_path = repo_info
        if not (repo_path / ".git").exists():
            QMessageBox.warning(self, "완료로 적기", f"이 PC 에서 git 저장소를 찾지 못했습니다:\n{repo_path}")
            return
        if self.task_done_worker.busy:
            self.statusBar().showMessage("이미 '완료로 적기'를 올리는 중입니다…", 5000)
            return
        stamp = datetime.now().strftime("%m-%d %H:%M")
        new_status = f"완료(선생님 확인 {stamp})"
        clean_tids = list(dict.fromkeys(str(t).strip() for t in tids if str(t).strip()))
        msg = "\n".join([
            f"저장소: {repo_label}",
            f"대상 ({len(clean_tids)}개): {', '.join(clean_tids)}",
            f"새 상태: {new_status}",
            "",
            "저장소 main 에 바로 올립니다. 진행할까요?",
        ])
        ans = QMessageBox.question(
            self, "완료로 적기", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.statusBar().showMessage(f"완료로 적기 올리는 중… ({'·'.join(clean_tids)})", 15000)
        # 선생님이 본 상태(마지막으로 읽은 작업표) — 그사이 누가 잡거나 바꿨으면 그 번호는 건너뜀
        seen = ((getattr(self, "task_boards", {}) or {}).get(group) or {}).get("tasks") or {}
        expected = {tid: str(seen[tid].get("status", "")) for tid in clean_tids if isinstance(seen.get(tid), dict)}
        self.task_done_worker.start(group, repo_label, repo_path, clean_tids, stamp, expected=expected)

    def mark_section_tasks_done(self, group: str, rows: list[tuple[str, str]], section_title: str = "") -> None:
        if not rows:
            return
        dlg = MarkDoneSelectDialog(self, group, section_title, rows)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            tids = dlg.selected_tids()
            if tids:
                self.confirm_and_mark_done(group, tids)

    def _on_task_done_finished(self, payload: dict) -> None:
        group = str(payload.get("group") or "")
        repo_label = str(payload.get("repo_label") or "")
        tids = list(payload.get("tids") or [])
        res = payload.get("result") or {}
        done_list = list(res.get("done") or [])
        skipped = dict(res.get("skipped") or {})
        commit = str(res.get("commit") or "")[:7]
        error = str(res.get("error") or "")

        parts: list[str] = []
        if done_list:
            part = f"✔ {'·'.join(done_list)} 완료로 적음"
            if commit:
                part += f" ({commit})"
            parts.append(part)
        if skipped:
            for tid, reason in skipped.items():
                r_text = str(reason or "")
                if "이미 끝난" in r_text or "이미 완료" in r_text:
                    parts.append(f"{tid} 은 이미 완료 — 바꿀 것 없음")
                else:
                    parts.append(f"{tid} 건너뜀 — {r_text}")
        if error:
            parts.append(f"실패 — {error}")
        summary = " · ".join(parts) or "바꿀 것 없음"

        self.statusBar().showMessage(summary, 10000)
        self.notify(f"완료로 적기 ({repo_label})" if repo_label else "완료로 적기", summary, popup_seconds=6)

        log_lines = [f"저장소: {repo_label} ({group})", f"요청: {', '.join(tids)}"]
        if done_list:
            log_lines.append(f"완료: {'·'.join(done_list)} · 커밋 {commit or '-'}")
        if skipped:
            log_lines.append("건너뜀: " + ", ".join(f"{tid}({reason})" for tid, reason in skipped.items()))
        if error:
            log_lines.append(f"오류: {error}")
        automation_log("완료로 적기 (ISSUE-175)", log_lines)

        if done_list or skipped:
            # 이미 끝난 일도 작업 탭에서 바로 '끝남' 칸으로 가도록 즉시 갱신하고 다시 읽는다(ISSUE-175)
            self._task_scroll_at = None
            self.read_task_board(group)
            self._dashboard_at = 0.0
            self._state_cache = None
            if self.isVisible() and self.right_tabs.currentIndex() in (0, 1):
                self.refresh_task_tabs()

    def on_task_tree_menu(self, pos) -> None:
        item = self.task_tree.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        target = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(target, dict) and target.get("unassigned"):
            group = target.get("group") or ""
            assign_key = target.get("assign_key") or ""
            assign_title = target.get("assign_title", "")
            if group and assign_key:
                menu.addAction("맡기기…", lambda g=group, k=assign_key, t=assign_title:
                               self.assign_task_row(g, k, t))
                idle_menu = menu.addMenu("🙋 할 일 없는 계정에게 시키기")
                idle_cands = self.idle_accounts(group, assign_key, assign_title)
                if idle_cands:
                    first = idle_cands[0]
                    idle_menu.addAction(
                        f"아무나 (추천: {first['name']} — {first['why']})",
                        lambda g=group, k=assign_key, t=assign_title, c=first:
                        self.assign_to_idle_account(g, k, t, c),
                    )
                    idle_menu.addSeparator()
                    for cand in idle_cands:
                        idle_menu.addAction(
                            f"{cand['name']} — {cand['why']}",
                            lambda g=group, k=assign_key, t=assign_title, c=cand:
                            self.assign_to_idle_account(g, k, t, c),
                        )
                else:
                    empty_act = idle_menu.addAction("할 일 없는 계정 없음 — 미분류 계정 준비는 다음 단계(ISSUE-142 2단계)")
                    empty_act.setEnabled(False)

        group = self._task_item_group(item)
        if group and self._mark_done_repo(group):
            sec_rows = self._task_section_rows(item)
            if sec_rows:
                menu.addAction(
                    "✅ 이 칸 모두 완료로 적기…",
                    lambda g=group, rows=sec_rows, title=item.text(0): self.mark_section_tasks_done(g, rows, title),
                )
            else:
                clicked_info = self._task_item_info(item)
                if clicked_info:
                    sel = self.task_tree.selectedItems()
                    pool = sel if item in sel else [item]
                    tids: list[str] = []
                    seen: set[str] = set()
                    for it in pool:
                        if self._task_item_group(it) != group:
                            continue
                        info = self._task_item_info(it)
                        if info and info[0] not in seen:
                            seen.add(info[0])
                            tids.append(info[0])
                    if clicked_info[0] not in seen:
                        tids.append(clicked_info[0])
                    if tids:
                        menu.addAction(
                            "✅ 완료로 적기…",
                            lambda g=group, ids=tids: self.confirm_and_mark_done(g, ids),
                        )

        if not menu.isEmpty():
            menu.exec(self.task_tree.viewport().mapToGlobal(pos))

    def _mark_task_tree_scroll(self, *_args) -> None:
        if not getattr(self, "_updating_task_tree", False):
            self._task_scroll_at = time.monotonic()

    def _task_tree_build_group(self, root: QTreeWidgetItem, gname: str, data: dict,
                               expanded: dict[str, bool], state_role: int) -> None:
        for row in data["open"]:
            child = QTreeWidgetItem([row["text"]])
            if row.get("color"):
                child.setForeground(0, QBrush(QColor(row["color"])))
            child.setToolTip(0, row["tooltip"])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "key": row.get("key", ""), "hwnd": row.get("hwnd", 0),
                "group": gname, "unassigned": bool(row.get("unassigned")),
                "assign_key": row.get("assign_key", ""), "assign_title": row.get("assign_title", ""),
            })
            root.addChild(child)
        t_check = data.get("teacher_check", [])
        t_decide = data.get("teacher_decide", data.get("teacher", []))
        pc_only = data.get("pc_only", [])
        for sec_key, sec_title, sec_color, rows in (
            ("teacher_check", f"🧪 합침·실제 확인만 {len(t_check)}개", work_board.TAB_LEGEND["teacher_check"][2], t_check),
            ("teacher_decide", f"👀 선생님 결정·처리 {len(t_decide)}개", work_board.TAB_LEGEND["teacher_decide"][2], t_decide),
            ("proposal", f"💡 제안 {len(data['proposal'])}개", work_board.TAB_LEGEND["proposal"][2], data["proposal"]),
            ("hold", f"⏸ 보류 {len(data['hold'])}개", work_board.TAB_LEGEND["hold"][2], data["hold"]),
            ("pc_only", f"💻 교사 PC 에서 할 일 {len(pc_only)}개", work_board.TAB_LEGEND["pc_only"][2], pc_only),
        ):
            if not rows:
                continue
            sec_node = QTreeWidgetItem([sec_title])
            sec_node.setForeground(0, QBrush(QColor(sec_color)))
            sec_node.setToolTip(0, work_board.legend_tooltip_html([sec_key]))
            sec_node.setData(0, Qt.ItemDataRole.UserRole, {"section": sec_key})
            sec_node.setData(0, state_role, f"{sec_key}:{gname}")
            for srow in rows:
                schild = QTreeWidgetItem([srow["text"]])
                schild.setForeground(0, QBrush(QColor("#89939e")))
                schild.setToolTip(0, srow.get("tooltip") or srow["text"])
                schild.setData(0, Qt.ItemDataRole.UserRole, {"key": srow.get("key", ""), "hwnd": srow.get("hwnd", 0)})
                sec_node.addChild(schild)
            root.addChild(sec_node)
            sec_node.setExpanded(expanded.get(f"{sec_key}:{gname}", False))
        if data["done"] or data["older_done"]:
            done_node = QTreeWidgetItem([f"✅ 끝남 {len(data['done'])}개"])
            done_node.setForeground(0, QBrush(QColor(work_board.TAB_LEGEND["done"][2])))
            done_node.setToolTip(0, work_board.legend_tooltip_html(["done"]))
            done_node.setData(0, Qt.ItemDataRole.UserRole, {"section": "done"})
            done_node.setData(0, state_role, f"done:{gname}")
            for drow in data["done"]:
                dchild = QTreeWidgetItem([drow["text"]])
                dchild.setForeground(0, QBrush(QColor("#76808b")))
                dchild.setToolTip(0, drow.get("tooltip") or work_board.row_tooltip_html("done", [drow["text"]]))
                dchild.setData(0, Qt.ItemDataRole.UserRole, {"key": drow.get("key", ""), "hwnd": drow.get("hwnd", 0)})
                done_node.addChild(dchild)
            if data["older_done"]:
                older_item = QTreeWidgetItem([f"… 더 지난 {data['older_done']}개"])
                older_item.setForeground(0, QBrush(QColor("#76808b")))
                older_item.setData(0, Qt.ItemDataRole.UserRole, {})
                done_node.addChild(older_item)
            root.addChild(done_node)
            done_node.setExpanded(expanded.get(f"done:{gname}", False))
        if data["idle_cards"]:
            idle_names = [c["name"] for c in data["idle_cards"] if c.get("name")]
            shown = "·".join(idle_names[:6]) + (f" 외 {len(idle_names) - 6}" if len(idle_names) > 6 else "")
            idle_title = f"💤 일 없는 계정 {len(data['idle_cards'])}개" + (f" — {shown}" if shown else "")
            idle_node = QTreeWidgetItem([idle_title])
            idle_node.setForeground(0, QBrush(QColor(work_board.TAB_LEGEND["idle"][2])))
            idle_node.setToolTip(0, work_board.legend_tooltip_html(["idle"]))
            idle_node.setData(0, Qt.ItemDataRole.UserRole, {"section": "idle"})
            idle_node.setData(0, state_role, f"idle:{gname}")
            for icard in data["idle_cards"]:
                ichild = QTreeWidgetItem([icard["name"]])
                ichild.setForeground(0, QBrush(QColor("#76808b")))
                ichild.setToolTip(0, work_board.row_tooltip_html("idle", [f"{icard['name']} — 누르면 프로필 열기"]))
                ichild.setData(0, Qt.ItemDataRole.UserRole, {"key": icard["key"], "hwnd": icard.get("hwnd", 0)})
                idle_node.addChild(ichild)
            root.addChild(idle_node)
            idle_node.setExpanded(expanded.get(f"idle:{gname}", False))

    def refresh_task_tabs(self) -> None:
        """이미 읽은 현황판 자료만 Qt 목록으로 그린다. 활성 탭에서만 3초마다 호출."""
        if not self.isVisible() or self.right_tabs.currentIndex() not in (0, 1):
            self.task_view_timer.stop()
            return
        last_scroll = getattr(self, "_task_scroll_at", None)
        if last_scroll is not None and (time.monotonic() - last_scroll) < 1.5:
            return
        t0 = time.perf_counter()
        state = self.recent_dashboard_state()
        t_state = time.perf_counter()
        state_ms = (t_state - t0) * 1000.0
        hist_ms = float(getattr(self, "_last_history_ms", 0.0))
        state_role = Qt.ItemDataRole.UserRole + 1
        history_by_group = {h.get("group", ""): h for h in (state.get("task_history") or []) if isinstance(h, dict)}
        now_dt = datetime.now()
        now_min = (now_dt.year, now_dt.month, now_dt.day, now_dt.hour, now_dt.minute)
        todos = state.get("todos") or []
        boards_ver = getattr(self, "task_boards_ver", 0)
        tab_cache = getattr(self, "_tab_rows_cache", None)
        if tab_cache is None:
            tab_cache = {}
            self._tab_rows_cache = tab_cache

        todos_common_sig: list[tuple] = []
        todos_group_sig: dict[str, list[tuple]] = {}
        for r in todos:
            if not isinstance(r, dict):
                continue
            rsig = (
                r.get("id"), r.get("text"), r.get("doing"), r.get("state"), r.get("who"),
                r.get("key"), r.get("sid"), int(r.get("hwnd") or 0), r.get("kind"),
                r.get("blocked"), r.get("news"), r.get("next"), r.get("finished"),
                r.get("when"), r.get("at"), bool(r.get("own")), bool(r.get("commands")),
                tuple(r.get("trail") or ()),
            )
            if "group" in r:
                todos_group_sig.setdefault(r["group"], []).append(rsig)
            else:
                todos_common_sig.append(rsig)
        todos_common_t = tuple(todos_common_sig)

        rows_ms = 0.0
        sig_ms = 0.0
        group_entries: list[tuple[str, str, str, dict, int]] = []
        for group in state.get("groups", []):
            gname = group.get("name", "")
            hist = history_by_group.get(gname)
            card_sig = tuple(
                (c.get("key"), c.get("sid"), int(c.get("hwnd") or 0),
                 c.get("worker"), c.get("name"), c.get("kind"), c.get("kind_note"),
                 c.get("chat_title"), c.get("blocked"), c.get("status"),
                 tuple(c.get("tasks") or ()), (c.get("closed") or {}).get("state"),
                 c.get("pause"), bool(c.get("commands")), bool(c.get("merge_request")), bool(c.get("finished")),
                 (lambda w: (w.get("doing"), w.get("next"), w.get("blocked"), w.get("guess")))(c.get("work") or {}))
                for c in (group.get("cards") or ())
                if isinstance(c, dict)
            )
            if hist is None:
                hist_sig = None
            else:
                hist_sig = (
                    boards_ver, int(hist.get("older_done") or 0), hist.get("error", ""),
                    tuple(
                        (r.get("id"), r.get("title"), r.get("status"), r.get("status_head"),
                         r.get("grade"), bool(r.get("done")), r.get("done_at"), r.get("worker"), r.get("last_news"),
                         tuple(r.get("locked_by") or ()), tuple(r.get("merge_refs") or ()),
                         (r.get("merge") or {}).get("kind"), (r.get("merge") or {}).get("number"),
                         (r.get("merge") or {}).get("at"), (r.get("merge") or {}).get("merger"),
                         tuple((r.get("merge") or {}).get("authors") or ()),
                         tuple(r.get("trail") or ()), r.get("key"), int(r.get("hwnd") or 0))
                        for r in (hist.get("rows") or ())
                        if isinstance(r, dict)
                    ),
                )
            todo_sig = (todos_common_t, tuple(todos_group_sig.get(gname, ())))
            cache_key = (boards_ver, card_sig, todo_sig, hist_sig, now_min)
            cached = tab_cache.get(gname)
            if cached is not None and cached[0] == cache_key:
                _ck, root_title, root_tip, data, gsig = cached
            else:
                tr0 = time.perf_counter()
                data = work_board.task_tab_rows(group, todos, hist, now=now_dt)
                tr1 = time.perf_counter()
                rows_ms += (tr1 - tr0) * 1000.0
                icon_counts: dict[str, int] = {}
                for row in data["open"]:
                    icon_counts[row["icon"]] = icon_counts.get(row["icon"], 0) + 1
                open_parts = [f"{ic}{icon_counts[ic]}" for ic in ("❓", "🔍", "🔀", "⌨", "⏸", "✍", "❗", "🔒", "📋", "…") if icon_counts.get(ic)]
                extra_parts = [f"{ic}{cnt}" for ic, cnt in (
                    ("🧪", len(data["teacher_check"])),
                    ("👀", len(data["teacher_decide"])),
                    ("💡", len(data["proposal"])),
                    ("⏸", len(data["hold"])),
                    ("💻", len(data.get("pc_only", []))),
                    ("✅", len(data["done"])),
                    ("💤", len(data["idle_cards"])),
                ) if cnt]
                summary = " · ".join(x for x in (" ".join(open_parts), " ".join(extra_parts)) if x)
                root_title = f"{gname}  {summary}" if summary else gname
                open_kinds_present = {row.get("kind") for row in data["open"] if row.get("kind")}
                present_kinds = [k for k in ("ask", "review", "merge", "commands", "stopped", "run",
                                            "unassigned", "locked", "other", "unread")
                                 if k in open_kinds_present]
                for sk, lst in (
                    ("teacher_check", data["teacher_check"]),
                    ("teacher_decide", data["teacher_decide"]),
                    ("proposal", data["proposal"]),
                    ("hold", data["hold"]),
                    ("pc_only", data.get("pc_only", ())),
                    ("done", data["done"]),
                    ("idle", data["idle_cards"]),
                ):
                    if lst:
                        present_kinds.append(sk)
                root_tip = work_board.legend_tooltip_html(present_kinds)
                gsig = hash((
                    gname, root_title, root_tip,
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0),
                           bool(r.get("unassigned")), r.get("assign_key", ""), r.get("assign_title", "")) for r in data["open"]),
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0))
                          for r in data["teacher_check"]),
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0))
                          for r in data["teacher_decide"]),
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0))
                          for r in data["proposal"]),
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0))
                          for r in data["hold"]),
                    tuple((r["text"], r.get("color", ""), r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0))
                          for r in data.get("pc_only", ())),
                    (tuple((r["text"], r.get("tooltip", ""), r.get("key", ""), int(r.get("hwnd") or 0)) for r in data["done"]), int(data["older_done"])),
                    tuple((c["name"], c.get("key", ""), int(c.get("hwnd") or 0)) for c in data["idle_cards"]),
                ))
                sig_ms += (time.perf_counter() - tr1) * 1000.0
                tab_cache[gname] = (cache_key, root_title, root_tip, data, gsig)
            group_entries.append((gname, root_title, root_tip, data, gsig))

        t_tree0 = time.perf_counter()
        new_sigs = [(gname, gsig) for gname, _rt, _tip, _d, gsig in group_entries]
        prev_sigs = getattr(self, "_task_tree_sigs", None)
        changed_groups = 0
        if new_sigs != prev_sigs:
            same_groups = (
                prev_sigs is not None
                and len(prev_sigs) == len(new_sigs)
                and [g for g, _ in prev_sigs] == [g for g, _ in new_sigs]
                and self.task_tree.topLevelItemCount() == len(new_sigs)
            )
            self._updating_task_tree = True
            self.task_tree.setUpdatesEnabled(False)
            try:
                scroll = self.task_tree.verticalScrollBar().value()
                if same_groups:
                    for idx, (gname, root_title, root_tip, data, gsig) in enumerate(group_entries):
                        if prev_sigs[idx][1] == gsig:
                            continue
                        changed_groups += 1
                        root = self.task_tree.topLevelItem(idx)
                        was_expanded = root.isExpanded()
                        expanded: dict[str, bool] = {}
                        for j in range(root.childCount()):
                            sub = root.child(j)
                            skey = sub.data(0, state_role)
                            if skey:
                                expanded[skey] = sub.isExpanded()
                        root.setText(0, root_title)
                        root.setToolTip(0, root_tip)
                        root.takeChildren()
                        self._task_tree_build_group(root, gname, data, expanded, state_role)
                        root.setExpanded(was_expanded)
                else:
                    changed_groups = len(group_entries)
                    expanded = {}
                    for i in range(self.task_tree.topLevelItemCount()):
                        top = self.task_tree.topLevelItem(i)
                        gkey = top.data(0, state_role) or top.text(0)
                        expanded[gkey] = top.isExpanded()
                        for j in range(top.childCount()):
                            sub = top.child(j)
                            skey = sub.data(0, state_role)
                            if skey:
                                expanded[skey] = sub.isExpanded()
                    self.task_tree.clear()
                    for gname, root_title, root_tip, data, _gsig in group_entries:
                        root = QTreeWidgetItem([root_title])
                        root.setToolTip(0, root_tip)
                        root.setData(0, Qt.ItemDataRole.UserRole, {})
                        root.setData(0, state_role, f"group:{gname}")
                        self.task_tree.addTopLevelItem(root)
                        self._task_tree_build_group(root, gname, data, expanded, state_role)
                        root.setExpanded(expanded.get(f"group:{gname}", True))
                self.task_tree.verticalScrollBar().setValue(scroll)
            finally:
                self.task_tree.setUpdatesEnabled(True)
                self._updating_task_tree = False
            self._task_tree_sigs = new_sigs

        buckets = [("내가 할 일", list(state.get("todo") or [])), ("⏸ 멈춤", []), ("❓ 내 답 필요", []), ("✅ 끝남", [])]
        action_keys = {row.get("key") for row in buckets[0][1] if row.get("key")}
        for group in state.get("groups", []):
            for card in group.get("cards", []):
                if card.get("key") in action_keys:
                    continue
                kind = card.get("kind")
                if kind in ("paused", "stopped"):
                    buckets[1][1].append({"text": f"{card.get('name', '')} · {card.get('pause', '')}", **card})
                elif kind == "ask":
                    buckets[2][1].append({"text": f"{card.get('name', '')} · {card.get('kind_note', '')}", **card})
                elif kind == "done":
                    buckets[3][1].append({"text": f"{card.get('name', '')} · {card.get('chat_title', '')}", **card})
        todo_buckets: list[tuple[str, list[tuple[str, str, int, str]]]] = []
        bucket_map: dict[str, list[tuple[str, str, int, str]]] = {}
        for title, rows in buckets:
            entries = [
                (" ".join(str(r.get("text", "")).split()), str(r.get("key") or ""), int(r.get("hwnd") or 0), str(r.get("text", "")))
                for r in rows
            ]
            todo_buckets.append((title, entries))
            bucket_map[title] = entries
        for row in todos:
            if row.get("state") == "done":
                bucket = buckets[3][0]
            elif row.get("state") == "doing":
                bucket = buckets[2][0] if row.get("kind") == "ask" else buckets[1][0] if row.get("kind") in ("paused", "stopped") else buckets[0][0]
            else:
                bucket = buckets[0][0]
            bucket_map[bucket].append((
                f"{row.get('id', '')} · {row.get('text', '')}",
                str(row.get("key") or ""),
                int(row.get("hwnd") or 0),
                str(row.get("doing") or row.get("next") or row.get("text", "")),
            ))
        todo_sig = hash(tuple((t, tuple(e)) for t, e in todo_buckets))
        if todo_sig != getattr(self, "_todo_tree_sig", None):
            self.todo_tree.setUpdatesEnabled(False)
            try:
                self.todo_tree.clear()
                for title, entries in todo_buckets:
                    root = QTreeWidgetItem([title])
                    self.todo_tree.addTopLevelItem(root)
                    for text, key, hwnd, tip in entries:
                        child = QTreeWidgetItem([text])
                        child.setData(0, Qt.ItemDataRole.UserRole, {"key": key, "hwnd": hwnd})
                        child.setToolTip(0, tip)
                        root.addChild(child)
                    root.setExpanded(True)
            finally:
                self.todo_tree.setUpdatesEnabled(True)
            self._todo_tree_sig = todo_sig

        t_end = time.perf_counter()
        tree_ms = (t_end - t_tree0) * 1000.0
        elapsed_ms = (t_end - t0) * 1000.0
        if group_entries:
            unassigned_cnt = sum(1 for _gn, _rt, _tip, d, _gs in group_entries for r in d["open"] if r.get("unassigned"))
            done_cnt = sum(len(d["done"]) for _gn, _rt, _tip, d, _gs in group_entries)
            check_cnt = sum(len(d["teacher_check"]) for _gn, _rt, _tip, d, _gs in group_entries)
            decide_cnt = sum(len(d["teacher_decide"]) for _gn, _rt, _tip, d, _gs in group_entries)
            pc_cnt = sum(len(d.get("pc_only", ())) for _gn, _rt, _tip, d, _gs in group_entries)
            merge_cnt = sum(1 for _gn, _rt, _tip, d, _gs in group_entries for r in d["open"] if r.get("kind") == "merge")
            idle_cnt = sum(len(d["idle_cards"]) for _gn, _rt, _tip, d, _gs in group_entries)
            finished_cnt = sum(
                1 for g in state.get("groups", []) for c in (g.get("cards") or ())
                if isinstance(c, dict) and c.get("finished")
            )
            header_ok = True
            for _gn, rt, _tip, d, _gs in group_entries:
                expected_open = len(d["open"])
                if expected_open:
                    body = rt.split("  ", 1)[1] if "  " in rt else ""
                    open_seg = body.split(" · ", 1)[0]
                    m_open = re.findall(r"(?:❓|🔍|🔀|⌨|⏸|✍|❗|🔒|📋|…)(\d+)", open_seg)
                    if sum(int(x) for x in m_open) != expected_open:
                        header_ok = False
                for ic, expected_cnt in (
                    ("🧪", len(d["teacher_check"])),
                    ("👀", len(d["teacher_decide"])),
                    ("💡", len(d["proposal"])),
                    ("⏸", len(d["hold"])),
                    ("💻", len(d.get("pc_only", ()))),
                    ("✅", len(d["done"])),
                    ("💤", len(d["idle_cards"])),
                ):
                    if expected_cnt and f"{ic}{expected_cnt}" not in rt:
                        header_ok = False
            confirm_signal(137, f"작업 탭 갱신: 그룹 {len(group_entries)} · 안잡음 {unassigned_cnt} · 끝남 {done_cnt} · 확인 {check_cnt} · {elapsed_ms:.0f}ms")
            confirm_signal(141, f"끝난 계정 표시: 끝남카드 {finished_cnt} · 일없음 {idle_cnt} (눈으로: 추천 새로·제목 끝 ✅)")
            confirm_signal(143, f"작업 탭 머리줄=칸: {'일치' if header_ok else '불일치'} · 그룹 {len(group_entries)} · 💻{pc_cnt} 👀{decide_cnt} 🔀{merge_cnt} (눈으로: 색 풍선)")
        if elapsed_ms > 50.0:
            automation_log(
                "작업 탭 계산 느림",
                [f"{elapsed_ms:.1f}ms (그룹 {len(group_entries)}개, 갱신 {changed_groups}개 | "
                 f"state {state_ms:.1f} / history {hist_ms:.1f} / rows {rows_ms:.1f} / sig {sig_ms:.1f} / tree {tree_ms:.1f}ms)"],
            )

    def key_of_short_name(self, name: str) -> str | None:
        """실패 알림의 짧은 이름('187', '직장' 등) → 이 PC 계정 키. 없으면 None (ISSUE-183)."""
        target = str(name or "").strip()
        if not target:
            return None
        from failure_watch import who
        from side_bar import short_name as _sb_short_name
        target_cf = target.casefold()
        for key in getattr(self, "profile_info", {}):
            if self.is_memo(key):
                continue
            sid = self.sid(key)
            candidates = (
                who(getattr(self, "profiles", {}).get(key) or ""),   # 실패 기록과 같은 셈
                self.short_name(sid),
                _sb_short_name(self.cfg.get("worker_names", {}).get(sid) or self.profile_display_name(key)),
            )
            if any(str(c or "").strip().casefold() == target_cf for c in candidates):
                return key
        return None

    def side_bar_activate(self, item: dict) -> None:
        """띠 클릭은 현황판과 같은 focus/open 처리를 쓴다."""
        hwnd, key = int(item.get("hwnd") or 0), item.get("key") or ""
        if hwnd and hwnd in self.windows:
            activate(hwnd)
        elif key in self.profile_info and not self.is_memo(key):
            self.open_profiles([key])
        else:
            self.open_dashboard()

    # ───── 띠에서 바로 답하기 · 보낼 줄(ISSUE-184) ─────
    def _init_answer_flow(self, *, now: float | None = None) -> None:
        self.ask_since: dict[str, float] = {}
        self.ask_snoozed: dict[str, float] = {}
        self._queued_questions: dict[str, str] = {}
        self._restore_deadlines: dict[str, float] = {}
        self._last_reply_error = ""
        self._last_reply_logged = False
        self.answer_card = None
        self.send_queue = self._load_send_queue(now=now)
        self.send_queue_timer = QTimer(self)
        self.send_queue_timer.setInterval(1000)
        self.send_queue_timer.timeout.connect(self._pump_send_queue)
        self._reply_sending = False
        self._ensure_assign_line_state()
        self._check_line_up_unsure()
        self._init_brief_rows()
        if self.send_queue.waiting_urls():
            self.send_queue_timer.start()

    def _send_queue_path(self) -> Path:
        return data_dir(SKILL) / "send_queue.json"

    def _load_send_queue(self, *, now: float | None = None):
        from send_queue import RESTORE_CONFIRM_SECONDS, SendQueue
        ts = time.time() if now is None else float(now)
        path = self._send_queue_path()
        raw = None
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:   # 못 읽었으면 지우지 않고 옆에 남긴다 — 쓴 답이 들어 있다(ISSUE-188)
                kept = path.with_name(f"send_queue.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
                automation_log("보낼 답 읽기", [f"실패 — {type(exc).__name__} · 원래 파일은 {kept.name} (ISSUE-188)"])
                try:
                    os.replace(path, kept)
                except OSError:
                    pass
            else:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
        queue = SendQueue.from_json(raw, ts)
        waiting = queue.waiting_urls()
        waiting_set = set(waiting)
        questions = raw.get("questions") if isinstance(raw, dict) else None
        if isinstance(questions, dict):
            self._queued_questions = {
                str(u): str(q) for u, q in questions.items() if str(u) in waiting_set
            }
        self._restore_deadlines = {
            u: ts + RESTORE_CONFIRM_SECONDS for u in waiting
        }
        return queue

    def _save_send_queue(self) -> None:
        queue = getattr(self, "send_queue", None)
        if queue is None:
            return
        path = self._send_queue_path()
        try:
            data = queue.to_json()
            if not data.get("items") and not data.get("failed"):
                path.unlink(missing_ok=True)
                return
            waiting = set(queue.waiting_urls())
            questions = getattr(self, "_queued_questions", {})
            payload = {
                **data,
                "questions": {u: q for u, q in questions.items() if u in waiting},
            }
            write_json_atomic(path, payload)
        except OSError as exc:   # 이대로 꺼지면 쓴 답이 사라지니 띠에 보인다(ISSUE-188)
            self._note_reply_failure("보낼 답 저장", type(exc).__name__)

    def _failure_name(self, key: str, name: str = "") -> str:
        """실패 기록에 쓸 이름 — '성공' 로그(label = 프로필 이름)와 같아야 성공했을 때 붉은 줄이 지워진다."""
        from failure_watch import who
        profile = str((getattr(self, "profiles", None) or {}).get(key) or "").strip()
        return who(profile) if profile else (str(name or "").strip() or str(key or ""))

    def _note_reply_failure(self, name: str, why: str) -> None:
        try:
            import failure_watch
            label = str(name or "").strip() or "이름 모름"
            reason = str(why or "").strip()
            line = f"실패 {label} — {reason}" if reason else f"실패 {label}"
            failure_watch.note("현황판 답 보내기", [line])
        except Exception:
            pass

    def _refresh_side_bar_if_visible(self) -> None:
        sb = getattr(self, "side_bar", None)
        if sb is not None and sb.isVisible():
            sb.refresh()

    def _read_answer_state(self) -> dict:
        if hasattr(self, "recent_dashboard_state"):
            return self.recent_dashboard_state()
        return self.dashboard_state()

    def sync_ask_since(self, groups: list[dict] | None, now: float | None = None) -> dict[str, float]:
        ts = time.time() if now is None else float(now)
        ask_since = getattr(self, "ask_since", None)
        if ask_since is None:
            ask_since = {}
            self.ask_since = ask_since
        active_urls: set[str] = set()
        for group in groups or ():
            if group.get("name") == UNGROUPED:
                continue
            for card in group.get("cards", ()):
                if card.get("kind") == "ask" and card.get("open"):
                    url = str(card.get("chat_url") or "").strip()
                    if url:
                        active_urls.add(url)
                        ask_since.setdefault(url, ts)
        for url in list(ask_since):
            if url not in active_urls:
                del ask_since[url]
        snoozed = getattr(self, "ask_snoozed", None)
        if isinstance(snoozed, dict):
            for url, until in list(snoozed.items()):
                if float(until) <= ts:
                    del snoozed[url]
        return ask_since

    def _recommend_text_for_group(self, group_name: str) -> str:
        values = (getattr(self, "cfg", None) or {}).get("group_prompts", {}).get(group_name or UNGROUPED, {})
        return str(values.get("recommend") or "").strip() or "추천하는 방식으로 진행해 주세요"

    def _find_card_by_url(self, groups: list[dict] | None, url: str) -> dict | None:
        target = str(url or "").strip()
        if not target:
            return None
        for group in groups or ():
            if group.get("name") == UNGROUPED:
                continue
            for card in group.get("cards", ()):
                if str(card.get("chat_url") or "").strip() == target:
                    return card
        return None

    def _build_answer_item(self, url: str | None = None, state: dict | None = None) -> dict | None:
        from side_bar import ask_rows
        st = self._read_answer_state() if state is None else state
        groups = st.get("groups", [])
        now = time.time()
        since = self.sync_ask_since(groups, now=now)
        queue = getattr(self, "send_queue", None)
        waiting = queue.waiting_urls() if queue is not None else ()
        snoozed = getattr(self, "ask_snoozed", None) or {}
        rows, _ = ask_rows(groups, waiting, snoozed, since, now=now, limit=10_000)
        target = None
        if url is not None:   # '' 는 주소를 못 읽은 줄 — 맨 위 다른 물음을 대신 열지 않는다
            clean_url = str(url).strip()
            target = next((r for r in rows if clean_url and r["url"] == clean_url), None)
        else:
            target = next((r for r in rows if r["url"] and not r["waiting"]), None)
        if target is None:
            return None
        hwnd = int(target.get("hwnd") or 0)
        reply_text = last_reply_text((getattr(self, "replies", {}).get(hwnd) or {}).get("chat"))
        item = {
            **target,
            "reply_text": reply_text,
            "recommend_text": self._recommend_text_for_group(target["group"]),
        }
        if queue is not None and target["url"]:
            failed = queue.take_failed(target["url"])
            if failed is not None:
                item["draft"] = failed.text
                self._save_send_queue()
        return item

    def _send_assign_from_card(self, plan: dict) -> bool:
        res = self.assign_line_send(plan)
        if res.get("ok"):
            self._last_assign_reject_why = ""
            self._refresh_side_bar_if_visible()
            return True
        why = str(res.get("why") or "").strip()
        self._last_assign_reject_why = why
        card = getattr(self, "answer_card", None)
        if card is not None and hasattr(card, "set_assign_error"):
            card.set_assign_error(why)
        return False

    def _ensure_answer_card(self):
        card = getattr(self, "answer_card", None)
        if card is None:
            from answer_card import AnswerCard
            card = AnswerCard(
                side_bar=getattr(self, "side_bar", None),
                on_send=self._enqueue_answer,
                on_open=lambda it: self.side_bar_activate(it),
                on_later=self._snooze_answer,
                on_next=lambda: self._build_answer_item(None),
                on_assign=self._send_assign_from_card,
                on_assign_context=self.assign_context,
            )
            self.answer_card = card
        return card

    def open_answer_card(self, url: str | None = None) -> None:
        card = self._ensure_answer_card()
        item = self._build_answer_item(url)
        card.show_item(item)

    def open_assign_card(self, prefill: str = "") -> None:
        card = self._ensure_answer_card()
        card.show_assign(prefill=prefill)

    def _enqueue_answer(self, item: dict, text: str, *, now: float | None = None) -> bool:
        queue = getattr(self, "send_queue", None)
        if queue is None:
            return False
        url = str(item.get("url") or "").strip()
        hwnd = int(item.get("hwnd") or 0)
        key = str(item.get("key") or "")
        name = str(item.get("name") or "")
        ts = time.time() if now is None else float(now)
        if not queue.add(url, hwnd, key, name, text, ts):
            return False
        if not hasattr(self, "_queued_questions"):
            self._queued_questions = {}
        self._queued_questions[url] = str(item.get("reply_text") or "")
        self._save_send_queue()
        timer = getattr(self, "send_queue_timer", None)
        if timer is not None and not timer.isActive():
            timer.start()
        self._refresh_side_bar_if_visible()
        return True

    def _snooze_answer(self, item: dict, *, now: float | None = None) -> None:
        url = str(item.get("url") or "").strip()
        if not url:
            return
        if not hasattr(self, "ask_snoozed"):
            self.ask_snoozed = {}
        ts = time.time() if now is None else float(now)
        self.ask_snoozed[url] = ts + 30 * 60
        self._refresh_side_bar_if_visible()

    def _pump_send_queue(self, *, now: float | None = None, idle_seconds: float | None = None) -> None:
        queue = getattr(self, "send_queue", None)
        timer = getattr(self, "send_queue_timer", None)
        if queue is None:
            if timer is not None:
                timer.stop()
            return
        ts = time.time() if now is None else float(now)
        questions = getattr(self, "_queued_questions", {})
        restore_deadlines = getattr(self, "_restore_deadlines", None)
        if restore_deadlines is None:
            restore_deadlines = {}
            self._restore_deadlines = restore_deadlines
        changed = False
        expired = queue.expire(ts)
        if expired:
            changed = True
            assign_urls = getattr(self, "_assign_queue_urls", {})
            for exp in expired:
                questions.pop(exp.url, None)
                restore_deadlines.pop(exp.url, None)
                exp_meta = assign_urls.pop(exp.url, None) if isinstance(assign_urls, dict) else None
                if exp_meta is not None:
                    self._return_assign_to_todo(exp_meta)
                    self._note_assign_failure(exp.name, exp.why or "20분 넘음",
                                              item_key=exp_meta.get("item_key", ""),
                                              message=exp_meta.get("raw_message", ""))
                else:
                    self._note_reply_failure(self._failure_name(exp.key, exp.name), exp.why or "20분 넘음")
        state = None
        if restore_deadlines:
            state = self._read_answer_state()
            groups = state.get("groups", [])
            windows = getattr(self, "windows", {})
            waiting_set = set(queue.waiting_urls())
            for r_url in list(restore_deadlines):
                if r_url not in waiting_set:
                    restore_deadlines.pop(r_url, None)
                    continue
                card_row = self._find_card_by_url(groups, r_url)
                live_hwnd = int(card_row.get("hwnd") or 0) if card_row else 0
                is_open = bool(card_row and card_row.get("open") and live_hwnd and live_hwnd in windows)
                if is_open:
                    if card_row.get("kind") != "ask":
                        failed = queue.fail_now(r_url, "물음이 바뀜", ts)
                        questions.pop(r_url, None)
                        restore_deadlines.pop(r_url, None)
                        if failed is not None:
                            self._note_reply_failure(self._failure_name(failed.key, failed.name), failed.why)
                        changed = True
                        continue
                    expected_q = questions.get(r_url)
                    current_q = last_reply_text((getattr(self, "replies", {}).get(live_hwnd) or {}).get("chat"))
                    if expected_q and not current_q:
                        pass  # 아직 대화를 못 읽었음 → 90초까지 확인 대기
                    elif expected_q and current_q != expected_q:
                        failed = queue.fail_now(r_url, "물음이 바뀜", ts)
                        questions.pop(r_url, None)
                        restore_deadlines.pop(r_url, None)
                        if failed is not None:
                            self._note_reply_failure(self._failure_name(failed.key, failed.name), failed.why)
                        changed = True
                        continue
                    else:
                        restore_deadlines.pop(r_url, None)
                        continue
                if ts >= restore_deadlines[r_url]:
                    failed = queue.fail_now(r_url, "90초 안에 확인되지 않음", ts)
                    questions.pop(r_url, None)
                    restore_deadlines.pop(r_url, None)
                    if failed is not None:
                        self._note_reply_failure(self._failure_name(failed.key, failed.name), failed.why)
                    changed = True
        if getattr(self, "_assign_sending", False):
            return
        idle = user_idle_seconds() if idle_seconds is None else float(idle_seconds)
        card = getattr(self, "answer_card", None)
        composing = bool(card.is_composing()) if card is not None else False
        item = queue.next_ready(ts, idle, composing, skip_urls=frozenset(restore_deadlines))
        if item is None:
            if changed:
                self._save_send_queue()
                self._refresh_side_bar_if_visible()
            if timer is not None and not queue.waiting_urls():
                timer.stop()
            return
        assign_urls = getattr(self, "_assign_queue_urls", {})
        assign_meta = assign_urls.get(item.url) if isinstance(assign_urls, dict) else None
        windows = getattr(self, "windows", {})
        skip_reason = ""
        live_hwnd = 0
        if assign_meta is not None:
            target_key = str(assign_meta.get("key") or item.key or "").strip()
            if target_key:
                title_cache = getattr(self, "_window_title_cache", {})
                cand_hwnds = prioritize_claude_hwnds(
                    [h for h, st in windows.items() if st.get("key") == target_key],
                    title_fn=lambda h: title_cache.get(h, ""),
                )
                live_hwnd = cand_hwnds[0] if cand_hwnds else 0
            if not live_hwnd or live_hwnd not in windows:
                skip_reason = "창이 닫힘"
        else:
            if state is None:
                state = self._read_answer_state()
            card_row = self._find_card_by_url(state.get("groups", []), item.url)
            live_hwnd = int(card_row.get("hwnd") or 0) if card_row else 0
            if card_row is None or not card_row.get("open") or not live_hwnd or live_hwnd not in windows:
                skip_reason = "창이 닫힘"
            elif card_row.get("kind") != "ask":
                skip_reason = "물음이 바뀜"
            else:
                expected_q = questions.get(item.url)
                current_q = last_reply_text((getattr(self, "replies", {}).get(live_hwnd) or {}).get("chat"))
                if expected_q is not None and current_q != expected_q:
                    skip_reason = "물음이 바뀜"
        if skip_reason:
            queue.fail_now(item.url, skip_reason, ts)
            questions.pop(item.url, None)
            if assign_meta is not None:
                assign_urls.pop(item.url, None)
                self._return_assign_to_todo(assign_meta)
                self._note_assign_failure(item.name, skip_reason, item_key=assign_meta.get("item_key", ""),
                                          message=assign_meta.get("raw_message", ""))
            else:
                self._note_reply_failure(self._failure_name(item.key, item.name), skip_reason)
            self._save_send_queue()
            if timer is not None and not queue.waiting_urls():
                timer.stop()
            self._refresh_side_bar_if_visible()
            return
        self._last_reply_error = ""
        self._last_reply_logged = False
        self._reply_sending = True
        send_exc = None
        try:
            blocked = self._prepare_assign_window(live_hwnd, item.url) if assign_meta is not None else ""
            if blocked:
                ok, self._last_reply_error = False, blocked
            else:
                ok = bool(self.reply_from_dashboard(live_hwnd, item.text, item.url))
        except Exception as exc:
            send_exc = exc
            ok = False
        finally:
            self._reply_sending = False
        err = "" if ok else (getattr(self, "_last_reply_error", "") or ("보냈는지 확인 못 함" if assign_meta is not None else "보내기 실패"))
        if send_exc is not None and assign_meta is not None:
            err = "보냈는지 확인 못 함"
        if ok or "답하는 중" in err or "앞으로 가져오지 못함" in err:   # 글을 넣기 전에 멈춘 것만 다시 한다
            result = queue.done(item.url, ok, err, ts)
        else:   # 글이 이미 들어갔거나 보내졌을 수 있음 — 다시 하면 두 번 간다
            queue.fail_now(item.url, err, ts)
            result = "failed"
        if result == "sent":
            questions.pop(item.url, None)
            if assign_meta is not None:
                assign_urls.pop(item.url, None)
                tid = str(assign_meta.get("todo_id") or "")
                if tid and isinstance(self.cfg.get("todo_items"), dict) and tid in self.cfg["todo_items"]:
                    work_board.link_chat(self.cfg["todo_items"], tid, self.sid(item.key), item.url)
                    self.save()
                self._confirm_assign_line(item.name, float(assign_meta.get("added_at", item.added_at)), ts)
                self._persist_assign_waiting()
            else:
                self.ask_snoozed[item.url] = ts + 60   # 창 상태를 다시 읽기 전까지 같은 물음이 또 뜨지 않게
                elapsed = max(0, int(round(ts - item.added_at)))
                confirm_signal(184, f"띠에서 답 보냄: {item.name} 누른 뒤 {elapsed}초", cooldown=0)
        elif result == "failed":
            questions.pop(item.url, None)
            if assign_meta is not None:
                assign_urls.pop(item.url, None)
                reason = err if ("글은 안 넣음" in err or err in ("창이 닫힘",)) else "보냈는지 확인 못 함"
                self._return_assign_to_todo(assign_meta)
                self._note_assign_failure(item.name, reason, item_key=assign_meta.get("item_key", ""),
                                          message=assign_meta.get("raw_message", ""))
            elif not getattr(self, "_last_reply_logged", False):
                self._note_reply_failure(self._failure_name(item.key, item.name), err)
        self._save_send_queue()
        if timer is not None and not queue.waiting_urls():
            timer.stop()
        self._refresh_side_bar_if_visible()

    # ───── 한 줄로 일 지정하기: 재료 모으기 · 확인 창 없이 맡기기 (ISSUE-185) ─────
    ASSIGN_OPEN_TIMEOUT = 120.0
    ASSIGN_UNKNOWN_REASON = "보냈는지 확인 못 함"

    def _ensure_assign_line_state(self) -> None:
        if not hasattr(self, "_assign_queue"):
            self._assign_queue = []
        if not hasattr(self, "_assign_sending"):
            self._assign_sending = False
        if not hasattr(self, "_reply_sending"):
            self._reply_sending = False
        if not hasattr(self, "_assign_queue_urls"):
            self._assign_queue_urls = {}
        if not getattr(self, "_assign_waiting_loaded", False):
            self._assign_waiting_loaded = True
            self._restore_assign_waiting()
        if not hasattr(self, "_last_assign_group"):
            self._last_assign_group = ""
        if not hasattr(self, "_unassigned_tasks_cache"):
            self._unassigned_tasks_cache = []
        if not hasattr(self, "_unassigned_tasks_refreshing"):
            self._unassigned_tasks_refreshing = False
        if not hasattr(self, "_assign_timer"):
            self._assign_timer = QTimer(self)
            self._assign_timer.setInterval(1000)
            self._assign_timer.timeout.connect(self._pump_assign_queue)
        if not hasattr(self, "_line_up_watch"):
            self._line_up_watch = line_up.FinishWatch()
        if not hasattr(self, "_line_up_checked_unsure"):
            self._line_up_checked_unsure = False
        if not hasattr(self, "_line_up_timer"):
            self._line_up_timer = QTimer(self)
            self._line_up_timer.setInterval(5000)
            self._line_up_timer.timeout.connect(self._pump_line_up)
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if isinstance(todos, dict) and line_up.counts(todos) and not self._line_up_timer.isActive():
            self._line_up_timer.start()

    def cached_unassigned_tasks(self) -> list[dict]:
        """배경에서 5분마다 셈해 둔 안 잡은 일 목록(띠 3초 갱신 전용, task_tab_rows 호출 없음, ISSUE-185)."""
        return list(getattr(self, "_unassigned_tasks_cache", None) or ())

    def start_unassigned_tasks_refresh(self) -> bool:
        """work_board.task_tab_rows 를 배경 스레드에서 돌려 안 잡은 일 캐시만 갱신한다(ISSUE-185)."""
        if getattr(self, "_unassigned_tasks_refreshing", False):
            return False
        state = self.recent_dashboard_state() if hasattr(self, "recent_dashboard_state") else {}
        if not isinstance(state, dict):
            return False
        groups_snap = [
            {
                "name": str(g.get("name") or ""),
                "cards": [dict(c) for c in (g.get("cards") or ()) if isinstance(c, dict)],
            }
            for g in (state.get("groups") or ())
            if isinstance(g, dict)
        ]
        todos_snap = [dict(t) for t in (state.get("todos") or ()) if isinstance(t, dict)]
        hist_snap: dict[str, dict] = {}
        for h in (state.get("task_history") or ()):
            if not isinstance(h, dict):
                continue
            gname = str(h.get("group") or "")
            hist_snap[gname] = {
                "group": gname,
                "rows": [dict(r) for r in (h.get("rows") or ()) if isinstance(r, dict)],
                "pr_map": dict(h.get("pr_map") or {}),
                "older_done": int(h.get("older_done") or 0),
            }
        now_dt = datetime.now()
        self._unassigned_tasks_refreshing = True

        def _work() -> None:
            try:
                found: list[dict] = []
                for g in groups_snap:
                    gname = g["name"]
                    data = work_board.task_tab_rows(g, todos_snap, hist_snap.get(gname), now=now_dt)
                    for row in (data.get("open") or ()):
                        if not isinstance(row, dict) or not row.get("unassigned"):
                            continue
                        found.append({
                            "group": gname,
                            "no": str(row.get("no") or ""),
                            "title": str(row.get("title") or row.get("assign_title") or ""),
                            "assign_key": str(row.get("assign_key") or ""),
                            "assign_title": str(row.get("assign_title") or ""),
                        })
                self._unassigned_tasks_cache = found
            except Exception:
                pass
            finally:
                self._unassigned_tasks_refreshing = False

        run_in_background(_work)
        return True

    def _reply_queue_busy(self, ts: float) -> bool:
        if getattr(self, "_reply_sending", False):
            return True
        rq = getattr(self, "send_queue", None)
        if rq is None:
            return False
        if getattr(rq, "_sending_url", None):
            return True
        skip = frozenset(getattr(self, "_restore_deadlines", None) or ())
        for it in getattr(rq, "_items", ()):
            if it.url not in skip and ts >= float(getattr(it, "ready_at", 0.0)):
                return True
        return False

    def _note_assign_failure(self, name: str, why: str, *, item_key: str = "", message: str = "") -> None:
        label = str(name or "").strip() or "이름 모름"
        reason = str(why or "").strip() or self.ASSIGN_UNKNOWN_REASON
        tag = item_key or message[:30]
        detail = f"{tag} ({reason})" if tag else reason
        line = f"실패 {label} — {detail}"
        try:
            import failure_watch
            failure_watch.note("맡기기", [line])
        except Exception:
            pass
        try:
            automation_log("맡기기", [f"{line} (ISSUE-185)"])
        except Exception:
            pass
        if hasattr(self, "dashboard_note"):
            self.dashboard_note(0, f"📌 {label}: 맡기지 못함 — {detail}")
        self._last_assign_failure_reason = reason

    def _return_assign_to_todo(self, job: dict) -> str:
        raw_message = str(job.get("raw_message") or job.get("full") or job.get("text") or job.get("message") or "")   # 선생님이 쓴 글 먼저(덧붙임 문구 없이)
        if not raw_message.strip():
            return ""
        group = str(job.get("group") or "").strip()
        todos = self.cfg.setdefault("todo_items", {})
        tid = str(job.get("todo_id") or "").strip()
        if tid and tid in todos:
            work_board.set_state(todos, tid, "todo")
        else:
            before = set(todos)
            work_board.add_todo(todos, raw_message, group)
            tid = next((k for k in todos if k not in before), "")
            job["todo_id"] = tid
            todo_item = todos.get(tid)
            if isinstance(todo_item, dict) and raw_message != str(todo_item.get("text") or ""):
                todo_item["full"] = raw_message
        if hasattr(self, "save"):
            self.save()
        if not getattr(self, "_restoring_assign_waiting", False):
            self._persist_assign_waiting()
        return tid

    def _assign_waiting_path(self) -> Path:
        return state_log.state_dir() / "assign_waiting.json"

    def _assign_waiting_items(self) -> list[dict]:
        items = [dict(job) for job in (getattr(self, "_assign_queue", None) or ()) if isinstance(job, dict)]
        rq = getattr(self, "send_queue", None)
        send_items = {it.url: it for it in getattr(rq, "_items", ())} if rq is not None else {}
        for url, meta in (getattr(self, "_assign_queue_urls", None) or {}).items():
            item = send_items.get(url)
            full = str(getattr(item, "text", "") or "")
            items.append({**dict(meta), "chat_url": url, "full": full, "text": full})
        return items

    def _persist_assign_waiting(self) -> None:
        """아직 보내지 못한 맡김 글을 변경 때만 원자적으로 남긴다."""
        items = self._assign_waiting_items()
        encoded = json.dumps(items, ensure_ascii=False, sort_keys=True)
        if getattr(self, "_assign_waiting_encoded", None) == encoded:
            return
        path = self._assign_waiting_path()
        try:
            if items:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
                with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(encoded + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path)
            else:
                path.unlink(missing_ok=True)
            self._assign_waiting_encoded = encoded
        except OSError as exc:
            diag_log.record_event("assign_waiting_write_failed", component="manager", error_type=type(exc).__name__)

    def _restore_assign_waiting(self) -> None:
        """갑자기 꺼지기 전 남은 맡김 글은 재전송 없이 적어 둔 일로 옮긴다."""
        path = self._assign_waiting_path()
        if not path.exists():
            self._assign_waiting_encoded = "[]"
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, list) or any(not isinstance(item, dict) for item in raw):
                raise ValueError("invalid assign waiting data")
        except (OSError, ValueError) as exc:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            broken = path.with_name(f"{path.name}.broken-{stamp}")
            try:
                os.replace(path, broken)
            except OSError:
                pass
            diag_log.record_event("assign_waiting_read_failed", component="manager", error_type=type(exc).__name__)
            self._assign_waiting_encoded = "[]"
            return
        rq = getattr(self, "send_queue", None)
        urls = getattr(self, "_assign_queue_urls", {})
        self._restoring_assign_waiting = True
        try:
            for item in raw:
                url = str(item.get("chat_url") or "").strip()
                message = str(item.get("full") or item.get("text") or "")
                if url and rq is not None:
                    rq._items[:] = [entry for entry in rq._items if entry.url != url]
                    urls.pop(url, None)
                item["full"] = message
                self._return_assign_to_todo(item)
        finally:
            self._restoring_assign_waiting = False
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            diag_log.record_event("assign_waiting_clear_failed", component="manager", error_type=type(exc).__name__)
        self._assign_waiting_encoded = "[]"

    def _flush_assign_to_todo(self) -> None:
        """매니저가 꺼질 때 아직 안 보낸 일을 '적어 둔 일'로 되돌린다 — 줄은 메모리에만 있어 그대로 두면 사라진다."""
        jobs = list(getattr(self, "_assign_queue", None) or ())
        if jobs:
            self._assign_queue.clear()
        rq = getattr(self, "send_queue", None)
        urls = getattr(self, "_assign_queue_urls", None) or {}
        for url, meta in list(urls.items()):
            if rq is not None and rq.fail_now(url, "매니저 꺼짐", time.time()) is not None:
                rq.take_failed(url)
                jobs.append(meta)
        urls.clear()
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        self._restoring_assign_waiting = True
        try:
            for job in jobs:
                tid = str(job.get("todo_id") or "").strip()
                if tid and isinstance(todos, dict) and str((todos.get(tid) or {}).get("queue_sid") or "").strip():
                    continue
                self._return_assign_to_todo(job)
        finally:
            self._restoring_assign_waiting = False
        self._persist_assign_waiting()

    def _prepare_assign_window(self, hwnd: int, url: str = "") -> str:
        """맡기기 전에 창을 살핀다. '' = 넣어도 됨, '답하는 중' = 나중에, 그 밖 = 못 하는 까닭(글은 안 넣음).
        url 이 있으면 그 대화로 먼저 옮긴다 — 그 계정이 다른 대화를 보고 있거나 방금 연 창이 보통이다."""
        try:
            if is_streaming(hwnd):   # 일하는 창을 다른 대화로 옮기지 않는다
                return "답하는 중"
            if url and extract_chat_url(page_url(hwnd) or "") != url:
                ok, err = run_in_claude_tab(hwnd, lambda: self.open_chat_in_tab(hwnd, url), need=("claude.ai",))
                if not ok:
                    return f"{err or '그 대화로 가지 못함'} · 글은 안 넣음"
        except Exception as exc:
            return f"창을 읽지 못함({type(exc).__name__}) · 글은 안 넣음"
        return ""

    def _confirm_assign_line(self, name: str, started_at: float, now: float) -> None:
        elapsed = max(0, int(round(now - started_at)))
        confirm_signal(185, f"한 줄로 맡김: {name} · 누른 뒤 {elapsed}초", cooldown=0)

    def assign_context(self) -> dict:
        """assign_line.plan 용 context 를 이미 메모리에 있는 자료만으로 만든다 (파일·바깥 명령·task_tab_rows 금지)."""
        now_dt = datetime.now()
        now_ts = now_dt.timestamp()
        groups = list(self.group_names())
        title_cache = getattr(self, "_window_title_cache", None) or {}
        windows = getattr(self, "windows", None) or {}
        replies = getattr(self, "replies", None) or {}
        recent_map = getattr(self, "recent_chats", None) or {}
        work_recs = getattr(self, "work_chats_records", None) or {}
        chat_hist = (getattr(self, "cfg", None) or {}).get("chat_history") or {}
        chat_items_map = getattr(self, "chat_items", None) or {}
        profiles = getattr(self, "profiles", None) or {}
        rec_order = {"new": 0, "continue": 0, "look": 1, "wait": 2, "": 3}

        todos_map = (getattr(self, "cfg", None) or {}).get("todo_items")
        queue_counts = line_up.counts(todos_map) if isinstance(todos_map, dict) else {}
        accounts: list[dict] = []
        chats: list[dict] = []
        seen_chats: set[tuple[str, str]] = set()

        def _add_chat(key: str, group: str, title: str, url: str) -> None:
            u = str(url or "").strip()
            t = str(title or "").strip()
            if not u or not t:
                return
            pair = (key, u)
            if pair in seen_chats:
                return
            seen_chats.add(pair)
            chats.append({"key": key, "group": group, "title": t, "url": u})

        for group in groups:
            for key in self.group_profile_keys(group):
                if not key or self.is_memo(key) or self.is_claude_excluded(key):
                    continue
                hwnds = prioritize_claude_hwnds(
                    [h for h, st in windows.items() if st.get("key") == key],
                    title_fn=lambda h: title_cache.get(h, ""),
                )
                open_ = bool(hwnds)
                hard_paused = bool(self.is_hard_pause(key))
                resume = self.pause_of(key)
                soft_paused = bool(resume and resume > now_dt)
                free_at = resume.timestamp() if soft_paused else None
                if hard_paused or soft_paused:
                    state = "paused"
                elif open_:
                    rec = ("", "")
                    for h in hwnds:
                        cand_rec = self.recommend_action(h)
                        if rec_order.get(cand_rec[0], 3) < rec_order.get(rec[0], 3):
                            rec = cand_rec
                    statuses = {(replies.get(h) or {}).get("status", "") for h in hwnds}
                    if "내 답 필요" in statuses or rec[0] == "look":
                        state = "ask"
                    elif rec[0] == "wait" or bool(statuses & {"답하는 중", "보낸 뒤 대기"}):
                        state = "run"
                    elif "일시 중지" in statuses:
                        state = "paused"
                    else:
                        state = "idle"
                else:
                    state = "idle"

                sid = self.sid(key)
                role = self.worker_role(key) or {}
                raw_topics = role.get("topics") or []
                if isinstance(raw_topics, str):
                    topics = [t.strip() for t in re.split(r"[,，]", raw_topics) if t.strip()]
                else:
                    topics = [str(t).strip() for t in raw_topics if str(t).strip()]

                titles: list[str] = []
                seen_titles: set[str] = set()

                def _add_title(t: object) -> None:
                    clean = str(t or "").strip()
                    if clean and clean not in seen_titles:
                        seen_titles.add(clean)
                        titles.append(clean)

                for r in recent_map.get(key) or ():
                    if isinstance(r, dict):
                        _add_title(r.get("title"))
                        _add_chat(key, group, r.get("title") or "", r.get("url") or "")
                hist_for_sid = chat_hist.get(sid) or {}
                if isinstance(hist_for_sid, dict):
                    for u, rec_item in hist_for_sid.items():
                        if isinstance(rec_item, dict):
                            _add_title(rec_item.get("title"))
                            _add_chat(key, group, rec_item.get("title") or "", rec_item.get("url") or u)
                work_rec = work_recs.get(sid) or {}
                if isinstance(work_rec, dict):
                    _add_title(work_rec.get("title"))
                    _add_chat(key, group, work_rec.get("title") or "", work_rec.get("url") or "")
                short_prof = str(profiles.get(key) or "").partition(" (")[0].strip()
                wname = self.worker_name(key) or ""
                for h in hwnds:
                    st = windows.get(h) or {}
                    wt = str(title_cache.get(h) or "")
                    ct = chat_title_from_window(wt) if (wt and is_claude_title(wt)) else wt
                    _add_title(ct)
                    u = str(st.get("chat_url") or "").strip()
                    if u:
                        item_entry = chat_items_map.get(u) or {}
                        chat_t = ct or str(item_entry.get("title") or "")
                        _add_title(chat_t)
                        _add_chat(key, group, chat_t, u)
                if isinstance(chat_items_map, dict):
                    for u, entry in chat_items_map.items():
                        if not isinstance(entry, dict):
                            continue
                        eg = str(entry.get("group") or "").strip()
                        en = str(entry.get("name") or "").strip()
                        if eg == group and en and en in (key, wname, short_prof):
                            _add_title(entry.get("title"))
                            _add_chat(key, group, entry.get("title") or "", u)

                name = wname or short_prof or key
                idle_since = self._idle_last_activity(key, hwnds)
                accounts.append({
                    "key": key,
                    "name": name,
                    "group": group,
                    "topics": topics,
                    "titles": titles,
                    "idle_since": idle_since,
                    "state": state,
                    "free_at": free_at,
                    "open": open_,
                    "queue_count": queue_counts.get(sid, 0),
                })

        last_group = str(
            getattr(self, "_last_assign_group", "")
            or (getattr(self, "cfg", None) or {}).get("last_assign_group")
            or ""
        ).strip()
        return {
            "accounts": accounts,
            "groups": groups,
            "chats": chats,
            "last_group": last_group,
            "now": now_ts,
        }

    def assign_line_send(self, plan: dict, *, now: float | None = None) -> dict:
        """한 줄 계획(assign_line.plan)을 AssignDialog 없이 실행한다 (ISSUE-185)."""
        self._ensure_assign_line_state()
        if not isinstance(plan, dict):
            return {"ok": False, "status": "invalid", "why": "계획 없음"}
        raw_message = str(plan.get("message") or "").strip()
        if not raw_message:
            return {"ok": False, "status": "invalid", "why": "글이 비어 있음"}
        mode = str(plan.get("mode") or "send").strip() or "send"
        group = str(plan.get("group") or "").strip()
        item_key = str(plan.get("item_key") or "").strip()
        title = " ".join(str(plan.get("title") or raw_message).split())[:100]
        where = str(plan.get("where") or "").strip()
        chat_url = str(plan.get("chat_url") or "").strip()
        who_key = str(plan.get("who_key") or "").strip()
        who_name = str(plan.get("who") or "").strip()
        ts = time.time() if now is None else float(now)

        if mode == "later":
            todos = self.cfg.setdefault("todo_items", {})
            before = set(todos)
            work_board.add_todo(todos, raw_message, group)
            tid = next((k for k in todos if k not in before), "")
            if hasattr(self, "save"):
                self.save()
            try:
                automation_log("한 줄 할 일 적음", [f"{group or '그룹 없음'} — {raw_message[:80]} (ISSUE-185)"])
            except Exception:
                pass
            if hasattr(self, "dashboard_note"):
                self.dashboard_note(0, f"📌 나중에 할 일로 적음 — {raw_message[:40]}")
            return {"ok": True, "status": "saved", "mode": "later", "todo_id": tid, "message": raw_message}

        if not who_key:
            return {"ok": False, "status": "no_account", "why": "계정 키 없음"}

        if mode == "line_up":
            sid = str(self.sid(who_key) or "").strip()
            if not sid:
                return {"ok": False, "status": "no_account", "why": "계정이 비어 있음"}
            todos = self.cfg.setdefault("todo_items", {})
            added = line_up.add(todos, sid, raw_message, group, now=datetime.fromtimestamp(ts))
            if not added.get("ok"):
                return {"ok": False, "status": "line_up_rejected", "why": str(added.get("why") or "차례에 넣지 못함")}
            label_name = self._failure_name(who_key, who_name)
            if group:
                self._last_assign_group = group
            if hasattr(self, "save"):
                self.save()
            try:
                automation_log("다음 차례로 넣음", [f"{label_name} · {added['no']}번째 — {raw_message[:80]} (ISSUE-186)"])
            except Exception:
                pass
            if hasattr(self, "dashboard_note"):
                self.dashboard_note(0, f"📌 {label_name} 다음 차례로 ({added['no']}번째) — {raw_message[:40]}")
            if not self._line_up_timer.isActive():
                self._line_up_timer.start()
            self._refresh_side_bar_if_visible()
            return {
                "ok": True, "status": "lined_up", "mode": "line_up",
                "who_key": who_key, "name": label_name, "todo_id": added["tid"],
                "no": added["no"], "message": raw_message,
            }

        if where == "하던 대화" and not chat_url:
            return {"ok": False, "status": "no_url", "why": "대화 주소 없음"}

        label_name = self._failure_name(who_key, who_name)
        full_message = item_links.compose_assign_message(raw_message, work_board.STATUS_HINT)
        if group:
            self._last_assign_group = group

        title_cache = getattr(self, "_window_title_cache", None) or {}
        windows = getattr(self, "windows", None) or {}
        hwnds = prioritize_claude_hwnds(
            [h for h, st in windows.items() if st.get("key") == who_key],
            title_fn=lambda h: title_cache.get(h, ""),
        )
        live_hwnd = hwnds[0] if hwnds else 0

        if mode == "send" and where == "하던 대화" and live_hwnd:
            rq = getattr(self, "send_queue", None)
            if rq is None:
                return {"ok": False, "status": "no_queue", "why": "보내기 줄 없음"}
            if not rq.add(chat_url, live_hwnd, who_key, label_name, full_message, ts):
                return {"ok": False, "status": "duplicate", "why": "이미 보내는 줄에 있음"}
            self._assign_queue_urls[chat_url] = {
                "key": who_key,
                "name": label_name,
                "group": group,
                "item_key": item_key,
                "title": title,
                "raw_message": raw_message,
                "full": full_message,
                "added_at": ts,
                "todo_id": "",
            }
            self._persist_assign_waiting()
            if hasattr(self, "_save_send_queue"):
                self._save_send_queue()
            rq_timer = getattr(self, "send_queue_timer", None)
            if rq_timer is not None and not rq_timer.isActive():
                rq_timer.start()
            self._refresh_side_bar_if_visible()
            return {
                "ok": True, "status": "queued_reply", "mode": mode,
                "who_key": who_key, "name": label_name, "chat_url": chat_url,
                "opening": False, "message": full_message,
            }

        opening = False
        todo_id = ""
        if not live_hwnd:
            opening = True
            todos = self.cfg.setdefault("todo_items", {})
            before = set(todos)
            work_board.add_todo(todos, raw_message, group)
            todo_id = next((k for k in todos if k not in before), "")
            if todo_id:
                work_board.set_state(todos, todo_id, "doing", sid=self.sid(who_key))
            if hasattr(self, "save"):
                self.save()
            self.open_profiles([who_key])

        job = {
            "who_key": who_key,
            "name": label_name,
            "group": group,
            "where": where,
            "chat_url": chat_url,
            "item_key": item_key,
            "title": title,
            "raw_message": raw_message,
            "message": full_message,
            "mode": mode,
            "added_at": ts,
            "ready_at": ts,
            "deadline": ts + self.ASSIGN_OPEN_TIMEOUT,
            "opening": opening,
            "todo_id": todo_id,
        }
        self._assign_queue.append(job)
        self._persist_assign_waiting()
        if not self._assign_timer.isActive():
            self._assign_timer.start()
        return {
            "ok": True, "status": "queued", "mode": mode,
            "who_key": who_key, "name": label_name, "chat_url": chat_url,
            "opening": opening, "todo_id": todo_id, "message": full_message,
        }

    def _pump_assign_queue(self, *, now: float | None = None, idle_seconds: float | None = None) -> None:
        self._ensure_assign_line_state()
        queue = self._assign_queue
        timer = self._assign_timer
        if not queue:
            if timer.isActive():
                timer.stop()
            return
        ts = time.time() if now is None else float(now)
        windows = getattr(self, "windows", None) or {}
        title_cache = getattr(self, "_window_title_cache", None) or {}

        # 닫힌 계정 열기 2분 시간 초과 먼저 확인 (글을 잃지 않고 todo_items 로 되돌림)
        remaining: list[dict] = []
        for job in queue:
            who_key = str(job.get("who_key") or "").strip()
            has_win = bool(who_key and any(st.get("key") == who_key for st in windows.values()))
            if not has_win and ts >= float(job.get("deadline", 0.0)):
                self._return_assign_to_todo(job)
                self._note_assign_failure(
                    job.get("name", ""),
                    "2분 안에 창이 안 열림",
                    item_key=job.get("item_key", ""),
                    message=job.get("raw_message", ""),
                )
            else:
                remaining.append(job)
        queue[:] = remaining
        self._persist_assign_waiting()
        if not queue:
            if timer.isActive():
                timer.stop()
            return

        if getattr(self, "_assign_sending", False) or self._reply_queue_busy(ts):
            return
        from send_queue import IDLE_SECONDS, STREAMING_RETRY_SECONDS
        idle = user_idle_seconds() if idle_seconds is None else float(idle_seconds)
        card = getattr(self, "answer_card", None)
        composing = bool(card.is_composing()) if card is not None else False
        if idle < IDLE_SECONDS or composing:
            return

        pick_idx = -1
        live_hwnd = 0
        for idx, job in enumerate(queue):
            if ts < float(job.get("ready_at", 0.0)):
                continue
            who_key = str(job.get("who_key") or "").strip()
            if not who_key:
                continue
            hwnds = prioritize_claude_hwnds(
                [h for h, st in windows.items() if st.get("key") == who_key],
                title_fn=lambda h: title_cache.get(h, ""),
            )
            if hwnds:
                pick_idx = idx
                live_hwnd = hwnds[0]
                break
        if pick_idx < 0:
            return

        job = queue.pop(pick_idx)
        name = str(job.get("name") or job.get("who_key") or "")
        mode = str(job.get("mode") or "send")
        where = str(job.get("where") or "")
        chat_url = str(job.get("chat_url") or "").strip()
        group = str(job.get("group") or "")
        item_key = str(job.get("item_key") or "")
        title = str(job.get("title") or "")
        full_message = str(job.get("message") or "")
        raw_message = str(job.get("raw_message") or "")

        # 닫혀 있던 계정의 '하던 대화 잇기'는 열리면 184 SendQueue 로 넘긴다
        if mode == "send" and where == "하던 대화" and chat_url:
            rq = getattr(self, "send_queue", None)
            if rq is not None and rq.add(chat_url, live_hwnd, job["who_key"], name, full_message, ts):
                self._assign_queue_urls[chat_url] = {
                    "key": job["who_key"],
                    "name": name,
                    "group": group,
                    "item_key": item_key,
                    "title": title,
                    "raw_message": raw_message,
                    "full": full_message,
                    "added_at": float(job.get("added_at", ts)),
                    "todo_id": str(job.get("todo_id") or ""),
                }
                self._persist_assign_waiting()
                if hasattr(self, "_save_send_queue"):
                    self._save_send_queue()
                rq_timer = getattr(self, "send_queue_timer", None)
                if rq_timer is not None and not rq_timer.isActive():
                    rq_timer.start()
            elif rq is None:
                self._return_assign_to_todo(job)
                self._note_assign_failure(name, "보내기 줄 없음", item_key=item_key, message=raw_message)
            if not queue and timer.isActive():
                timer.stop()
            return

        before_url = str((windows.get(live_hwnd) or {}).get("chat_url") or "")
        send = (mode == "send")
        self._assign_sending = True
        exc_raised = None
        try:
            blocked = self._prepare_assign_window(live_hwnd, chat_url if where == "하던 대화" else "")
            if blocked:
                self._last_assign_ok = False
                self._last_assign_error = blocked
            elif where == "하던 대화" and chat_url:
                self._last_reply_error = ""
                self._last_reply_logged = False
                ok = bool(self.reply_from_dashboard(live_hwnd, full_message, chat_url, send=False))
                self._last_assign_ok = ok
                self._last_assign_error = "" if ok else str(getattr(self, "_last_reply_error", "") or self.ASSIGN_UNKNOWN_REASON)
                if ok:
                    activate(live_hwnd)
            else:
                self._last_assign_ok = None
                self._last_assign_error = ""
                self._last_assign_logged = False
                self.run_assign(live_hwnd, group, item_key, title, full_message, send)
        except Exception as exc:
            exc_raised = exc
        finally:
            self._assign_sending = False

        if exc_raised is not None or self._last_assign_ok is None:
            self._return_assign_to_todo(job)
            self._note_assign_failure(name, self.ASSIGN_UNKNOWN_REASON, item_key=item_key, message=raw_message)
        elif self._last_assign_ok is True:
            if send:
                after_url = str((windows.get(live_hwnd) or {}).get("chat_url") or "")
                pending = getattr(self, "pending_assign", None)
                if after_url and after_url != before_url:
                    self._confirm_assign_line(name, float(job.get("added_at", ts)), ts)
                    tid = str(job.get("todo_id") or "")
                    if tid and isinstance(self.cfg.get("todo_items"), dict) and tid in self.cfg["todo_items"]:
                        work_board.link_chat(self.cfg["todo_items"], tid, self.sid(job["who_key"]), extract_chat_url(after_url) or after_url)
                        if hasattr(self, "save"):
                            self.save()
                    if isinstance(pending, dict) and live_hwnd in pending:
                        pending[live_hwnd]["assign_line"] = {
                            "name": name, "started_at": float(job.get("added_at", ts)),
                            "todo_id": str(job.get("todo_id") or ""), "confirmed": True,
                        }
                elif isinstance(pending, dict) and live_hwnd in pending:
                    pending[live_hwnd]["assign_line"] = {
                        "name": name, "started_at": float(job.get("added_at", ts)),
                        "todo_id": str(job.get("todo_id") or ""), "confirmed": False,
                    }
        else:
            err = str(self._last_assign_error or "")
            if ("답하는 중" in err or "앞으로 가져오지 못함" in err) and ts < float(job.get("added_at", ts)) + 20 * 60:
                job["ready_at"] = ts + (STREAMING_RETRY_SECONDS if "답하는 중" in err else 0.0)
                queue.insert(0, job)
            else:
                reason = err if ("글은 안 넣음" in err or "답하는 중" in err) else self.ASSIGN_UNKNOWN_REASON
                self._return_assign_to_todo(job)
                self._note_assign_failure(name, reason, item_key=item_key, message=raw_message)

        if not queue and timer.isActive():
            timer.stop()
        self._persist_assign_waiting()

    def _resolve_key_of_sid(self, sid: str) -> str:
        s = str(sid or "").strip()
        if not s:
            return ""
        if hasattr(self, "key_of_sid") and hasattr(self, "profile_info") and hasattr(self, "cfg_version"):
            found = self.local_key(s)
            if found:
                return str(found)
        for k in (getattr(self, "profiles", None) or {}):
            if self.sid(k) == s:
                return str(k)
        return ""

    def _account_queue_busy(self, key: str) -> bool:
        """답 보내기 줄·맡기기 줄에 그 계정 것이 있는지(대기·재시도 포함, ISSUE-186)."""
        k = str(key or "").strip()
        if not k:
            return True
        rq = getattr(self, "send_queue", None)
        if rq is not None:
            for it in getattr(rq, "_items", ()):
                if str(getattr(it, "key", "") or "").strip() == k:
                    return True
        for job in getattr(self, "_assign_queue", None) or ():
            if str(job.get("who_key") or "").strip() == k:
                return True
        for meta in (getattr(self, "_assign_queue_urls", None) or {}).values():
            if isinstance(meta, dict) and str(meta.get("key") or "").strip() == k:
                return True
        return False

    def _check_line_up_unsure(self) -> list[str]:
        """켤 때 한 번 저장 담당이면 queue_wait 가 남은 차례를 실패 줄로 알린다(ISSUE-186)."""
        self._ensure_assign_line_state()
        if getattr(self, "_line_up_checked_unsure", False):
            return []
        if not getattr(self, "writer_role", False):
            return []
        self._line_up_checked_unsure = True
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if not isinstance(todos, dict):
            return []
        tids = line_up.unsure(todos)
        if not tids:
            return []
        if hasattr(self, "save"):
            self.save()
        for tid in tids:
            item = todos.get(tid) or {}
            sid = str(item.get("sid") or "").strip()
            key = self._resolve_key_of_sid(sid)
            name = self._failure_name(key, sid)
            raw_message = str(item.get("full") or item.get("text") or "").strip()
            self._note_assign_failure(name, self.ASSIGN_UNKNOWN_REASON, message=raw_message)
        return tids

    def _reply_line_up_state(self, reply: dict) -> tuple[str, str]:
        """이미 읽어 둔 self.replies[hwnd] 에서 (state, sig) 만 꺼낸다(창을 새로 읽지 않음, ISSUE-186)."""
        if not isinstance(reply, dict) or reply.get("sleeping"):
            return "", ""
        chat = reply.get("chat") if isinstance(reply.get("chat"), dict) else None
        status = str(reply.get("status") or "").strip()
        msgs = (chat or {}).get("messages") or []
        last_who = str(msgs[-1].get("who") or "") if msgs and isinstance(msgs[-1], dict) else ""
        if (chat and chat.get("streaming")) or status in ("답하는 중", "보낸 뒤 대기") or (last_who and last_who != "Claude"):
            state = "midway"
        elif status == "내 답 필요":
            state = "asking"
        elif status == "일시 중지":
            state = ""
        else:
            last_text = last_reply_text(chat) if chat else str(reply.get("last_text") or "")
            state, _why = reply_finish_state(last_text)
        raw_sig = reply.get("sig")
        if raw_sig:
            sig = str(raw_sig).strip()
        else:
            last_for_sig = last_reply_text(chat) if chat else str(reply.get("last_text") or "")
            sig = f"{len(msgs)}|{last_for_sig}|{status}" if (msgs or last_for_sig) else ""
        return state, sig

    LINE_UP_FRESH_SECONDS = 90.0   # 이보다 오래전에 읽은 '끝남'만 믿고 보내지 않는다

    def _pump_line_up(self, *, now: float | None = None, idle_seconds: float | None = None) -> None:
        """차례에 선 일을 조건이 모두 맞을 때 하나씩 지금 보고 있는 대화에 이어 보낸다(ISSUE-186)."""
        self._ensure_assign_line_state()
        timer = self._line_up_timer
        if not getattr(self, "writer_role", False):
            return
        self._check_line_up_unsure()
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if not isinstance(todos, dict):
            if timer.isActive():
                timer.stop()
            return
        queued_counts = line_up.counts(todos)
        if not queued_counts:
            if timer.isActive():
                timer.stop()
            return

        ts = time.time() if now is None else float(now)
        now_dt = datetime.fromtimestamp(ts)
        watch = self._line_up_watch
        windows = getattr(self, "windows", None) or {}
        title_cache = getattr(self, "_window_title_cache", None) or {}
        replies = getattr(self, "replies", None) or {}
        rq = getattr(self, "send_queue", None)

        from send_queue import IDLE_SECONDS
        idle = user_idle_seconds() if idle_seconds is None else float(idle_seconds)
        card = getattr(self, "answer_card", None)
        composing = bool(card.is_composing()) if card is not None else False
        global_busy = (
            getattr(self, "_assign_sending", False)
            or getattr(self, "_reply_sending", False)
            or bool(rq is not None and getattr(rq, "_sending_url", None))
        )
        can_send = (not global_busy) and idle >= IDLE_SECONDS and (not composing)

        for sid in list(queued_counts):
            key = self._resolve_key_of_sid(sid)
            if not key:
                watch.reset(sid)
                continue
            hard_paused = bool(self.is_hard_pause(key))
            resume = self.pause_of(key)
            soft_paused = bool(resume and resume > now_dt)
            if hard_paused or soft_paused:
                watch.reset(sid)
                continue
            hwnds = prioritize_claude_hwnds(
                [h for h, st in windows.items() if st.get("key") == key],
                title_fn=lambda h: title_cache.get(h, ""),
            )
            if not hwnds:
                watch.reset(sid)
                continue
            live_hwnd = hwnds[0]
            raw_url = str((windows.get(live_hwnd) or {}).get("chat_url") or "").strip()
            url = extract_chat_url(raw_url) or raw_url
            if not url:
                watch.reset(sid)
                continue
            state, sig = self._reply_line_up_state(replies.get(live_hwnd))
            seen = float((replies.get(live_hwnd) or {}).get("seen") or 0.0)   # 창을 실제로 읽은 때 — 같은 옛 값을 두 번 본 것은 '두 번 읽음'이 아니다
            if not watch.note(sid, url, sig, state, seen) or ts - seen > self.LINE_UP_FRESH_SECONDS:
                continue
            if not can_send or self._account_queue_busy(key):
                continue
            tid = line_up.next_to_send(todos, sid, sig)
            if not tid:
                continue
            item = todos.get(tid)
            if not isinstance(item, dict):
                continue
            raw_message = str(item.get("full") or item.get("text") or "").strip()
            if not raw_message:
                continue
            full_message = item_links.compose_assign_message(raw_message, work_board.STATUS_HINT)
            label_name = self._failure_name(key)

            if not line_up.begin(todos, tid, sig, now=now_dt):
                continue
            if hasattr(self, "save"):
                self.save()

            self._assign_sending = True
            self._last_reply_error = ""
            self._last_reply_logged = False
            exc_raised = None
            ok = False
            try:
                ok = bool(self.reply_from_dashboard(live_hwnd, full_message, url))
            except Exception as exc:
                exc_raised = exc
            finally:
                self._assign_sending = False

            if exc_raised is None and ok:
                line_up.confirm(todos, tid)
                work_board.link_chat(todos, tid, sid, url, now=now_dt)
                if hasattr(self, "save"):
                    self.save()
                watch.reset(sid)
                left = len(line_up.rows(todos, sid))
                confirm_signal(186, f"다음 차례 보냄: {label_name} · 남은 {left}", cooldown=0)
                try:
                    automation_log("다음 차례 보냄", [f"{label_name} · 남은 {left} — {raw_message[:80]} (ISSUE-186)"])
                except Exception:
                    pass
                self._refresh_side_bar_if_visible()
            else:
                err = str(getattr(self, "_last_reply_error", "") or "").strip()
                if exc_raised is None and ("답하는 중" in err or "앞으로 가져오지 못함" in err):
                    verdict = line_up.fail(todos, tid)
                    if hasattr(self, "save"):
                        self.save()
                    watch.reset(sid)
                    if verdict == "stop":
                        self._note_assign_failure(label_name, err, message=raw_message)
                else:
                    # 보냈는지 모르는 실패: 다시 보내지 않고 doing 그대로, queue_wait 만 푼다
                    item.pop("queue_wait", None)
                    item.pop("queue_sid", None)
                    item.pop("queue_no", None)
                    line_up._renumber(todos, sid)
                    if hasattr(self, "save"):
                        self.save()
                    watch.reset(sid)
                    self._note_assign_failure(label_name, self.ASSIGN_UNKNOWN_REASON, message=raw_message)
                self._refresh_side_bar_if_visible()
            break

        if not line_up.counts(todos) and timer.isActive():
            timer.stop()

    # ───── 지시서를 띠에서 맡기기 (ISSUE-186 2부) ─────
    BRIEF_FIRST_SCAN_MS = 8000

    def _init_brief_rows(self) -> None:
        self._brief_cache = brief_rows.BriefCache(
            data_dir("util-ai-delegate") / "prompts", Path(__file__).with_name("ISSUES.md"), Path(__file__).parent,
            on_done=lambda row: confirm_signal(186, brief_rows.done_text(row), cooldown=0))
        self._brief_timer = QTimer(self)
        self._brief_timer.setInterval(60_000)
        self._brief_timer.timeout.connect(self.start_brief_scan)
        self._brief_timer.start()
        QTimer.singleShot(self.BRIEF_FIRST_SCAN_MS, self, self.start_brief_scan)

    def start_brief_scan(self) -> None:
        """파일·git 읽기는 배경에서. 띠는 제 새로 고침 때 캐시만 본다."""
        cache = self._brief_cache

        def work() -> None:
            try:
                cache.scan()
            except Exception as exc:   # 조용히 죽으면 띠에 지시서가 안 보이는 까닭을 알 수 없다
                automation_log("지시서 읽기", [f"실패 — {type(exc).__name__}: {str(exc)[:100]} (ISSUE-186)"])
        run_in_background(work)

    def brief_sheet_rows(self) -> list[dict]:
        cache = getattr(self, "_brief_cache", None)
        return cache.snapshot() if cache is not None else []

    def activate_brief(self, row: dict) -> None:
        def confirm(text: str) -> bool:
            return QMessageBox.question(self, "지시서 맡기기", text) == QMessageBox.StandardButton.Yes
        cache = self._brief_cache
        if brief_rows.activate(row, cache.repo, cache.running, confirm, QApplication.clipboard().setText,
                               lambda text: self.statusBar().showMessage(text, 15000)):
            QTimer.singleShot(3000, self, self.start_brief_scan)

    def line_up_rows(self, key: str) -> list[dict]:
        """계정 key 의 남은 줄 세우기 차례 목록(번호 순, ISSUE-186)."""
        k = str(key or "").strip()
        if not k:
            return []
        sid = str(self.sid(k) or "").strip()
        if not sid:
            return []
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if not isinstance(todos, dict):
            return []
        out: list[dict] = []
        for tid, item in line_up.rows(todos, sid):
            raw = str(item.get("full") or item.get("text") or "").strip()
            one_line = " ".join(raw.split())
            out.append({
                "tid": tid,
                "no": int(item.get("queue_no") or (len(out) + 1)),
                "text": one_line,
                "short": one_line[:40],
                "group": str(item.get("group") or "").strip(),
            })
        return out

    def _show_line_up_status(self, message: str, timeout_ms: int = 8000) -> None:
        bar = self.statusBar() if hasattr(self, "statusBar") else None
        if bar is not None and hasattr(bar, "showMessage"):
            bar.showMessage(message, timeout_ms)

    def line_up_remove(self, tid: str) -> bool:
        """차례에서 빼고 '적어 둔 일' 로 되돌린 뒤 저장·띠 새로 고침(ISSUE-186)."""
        tid_clean = str(tid or "").strip()
        if not tid_clean:
            return False
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if not isinstance(todos, dict):
            return False
        if not line_up.remove(todos, tid_clean):
            return False
        if hasattr(self, "save"):
            self.save()
        if not line_up.counts(todos):
            timer = getattr(self, "_line_up_timer", None)
            if timer is not None and timer.isActive():
                timer.stop()
        self._refresh_side_bar_if_visible()
        return True

    def line_up_move(self, tid: str, key: str) -> dict:
        """차례의 일을 다른 계정으로 옮긴다. 거절되면 상태 줄에 까닭(ISSUE-186)."""
        tid_clean = str(tid or "").strip()
        target_key = str(key or "").strip()
        if not tid_clean or not target_key:
            why = "옮길 일 또는 계정이 비어 있음"
            self._show_line_up_status(why)
            return {"ok": False, "why": why}
        target_sid = str(self.sid(target_key) or "").strip()
        if not target_sid:
            why = "계정이 비어 있음"
            self._show_line_up_status(why)
            return {"ok": False, "why": why}
        todos = (getattr(self, "cfg", None) or {}).get("todo_items")
        if not isinstance(todos, dict):
            why = "차례에 없는 일"
            self._show_line_up_status(why)
            return {"ok": False, "why": why}
        prev_sid = str((todos.get(tid_clean) or {}).get("queue_sid") or "").strip()
        res = line_up.move(todos, tid_clean, target_sid)
        if not res.get("ok"):
            why = str(res.get("why") or "차례를 옮기지 못함")
            self._show_line_up_status(why)
            return res
        if prev_sid != target_sid:
            if hasattr(self, "save"):
                self.save()
            timer = getattr(self, "_line_up_timer", None)
            if timer is not None and not timer.isActive() and line_up.counts(todos):
                timer.start()
            self._refresh_side_bar_if_visible()
        return res

    # ───── 어디서든 쓰는 단축키(RegisterHotKey · 저수준 훅) ─────
    def _uninstall_app_switch_hook(self) -> None:
        thread = getattr(self, "_app_switch_thread", None)
        if thread:
            thread.stop()   # 훅은 그 스레드가 끝나면서 뗀다
        self._app_switch_thread = None
        self._app_switch_hook = None
        self._app_switch_hook_proc = None

    def _install_app_switch_hook(self, need: frozenset | None = None) -> bool:
        """'매니저 앞으로' 키 훅을 전용 스레드에 건다(화면 멈춤에 떼이지 않게, ISSUE-144 12-22)."""
        self._uninstall_app_switch_hook()
        if not hasattr(self, "_hook_bridge"):
            self._hook_bridge = _HookBridge(self)
            self._hook_bridge.fired.connect(self.switch_app_focus)
        self._app_switch_need = need or frozenset({"hanja", "rshift"})
        proc = _make_app_switch_hook_proc(self._hook_bridge.fired.emit, self._app_switch_need,
                                          post=lambda fn: fn())
        thread = _KeyboardHookThread(proc)
        hook = thread.start_and_wait()
        if not hook:
            thread.stop()
            return False
        self._app_switch_thread = thread
        self._app_switch_hook_proc = proc
        self._app_switch_hook = hook
        if not hasattr(self, "_hook_refresh_timer"):
            # 떼인 것을 알 방법이 없어(Windows 가 알리지 않음) 2분마다 새로 건다
            self._hook_refresh_timer = QTimer(self)
            self._hook_refresh_timer.setInterval(HOOK_REFRESH_MS)
            self._hook_refresh_timer.timeout.connect(self._refresh_app_switch_hook)
        self._hook_refresh_timer.start()
        return True

    def _refresh_app_switch_hook(self) -> None:
        if getattr(self, "_app_switch_thread", None):
            if not self._install_app_switch_hook(self._app_switch_need):
                automation_log("단축키 등록 실패", ["'매니저 앞으로' 키 훅을 다시 걸지 못함 (ISSUE-144)"])
        elif hasattr(self, "_hook_refresh_timer"):
            self._hook_refresh_timer.stop()

    def is_manager_foreground(self) -> bool:
        return not self.isMinimized() and is_foreground_window(int(self.winId()))

    def show_manager(self) -> None:
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        activate(int(self.winId()))

    def switch_app_focus(self) -> None:
        """매니저를 앞으로(ISSUE-144). 12-18 선생님 "단축키는 하나씩 — 한자 시프트 물결은 매니저만":
        VS Code 로 돌아가는 쪽은 넣지 않음(VS Code 쪽 키는 따로 정할 때 `recent_vscode_window` 를 쓰면 됨)."""
        self.show_manager()
        confirm_signal(144, "매니저 앞으로")

    def unregister_hotkeys(self) -> None:
        self._uninstall_app_switch_hook()
        for hid in HOTKEY_IDS.values():
            _user32.UnregisterHotKey(int(self.winId()), hid)

    def apply_hotkeys(self, values: dict[str, str]) -> list[str]:
        """단축키 값을 바꿔 저장하고 다시 잡는다 → 문제 줄(있으면 아무것도 안 바꿈)."""
        problems = check_hotkeys({**self.cfg["hotkeys"], **values})
        if problems:
            return problems
        self.unregister_hotkeys()
        self.cfg["hotkeys"].update({k: str(v or "").strip() for k, v in values.items()})
        self.save()
        self.register_hotkeys()
        automation_log("단축키 바꿈 (ISSUE-164)", [f"{k} = {v or '(끔)'}" for k, v in values.items()])
        confirm_signal(164, f"단축키 창에서 {len(values)}개 저장")   # Alt 안내 창은 띄울 때마다 cfg 를 읽음
        return []

    def edit_hotkeys(self, *_) -> None:
        """🛠 도구 → ⌨ 단축키 보기·바꾸기(ISSUE-164, 선생님 "도구 설정에 단축키 메뉴가 있고 보이면 좋겠다")."""
        from side_bar import HOTKEY_LABELS, _display_hotkey
        dlg = QDialog(self)
        dlg.setWindowTitle("⌨ 단축키 보기·바꾸기")
        lay = QVBoxLayout(dlg)
        tip = QLabel("어디서든 누르는 단축키입니다. 빈칸 = 끔. 꼴 예: Ctrl+Alt+Q · Ctrl+Alt+PageDown\n"
                     "'매니저 앞으로'만 Hanja+RShift+` 꼴(한자 키 + 오른쪽 Shift + ~)을 씁니다. Alt 를 꾹 누르면 띠 옆에 이 목록이 뜹니다.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        grid = QGridLayout()
        edits: dict[str, QLineEdit] = {}
        labels = {n: t for n, t in HOTKEY_LABELS.items() if not n.startswith("shell_")}   # 폴더 단축키는 아래 폴더 목록에서
        for r, (name, label) in enumerate(labels.items()):
            grid.addWidget(QLabel(label), r, 0)
            edit = QLineEdit(str(self.cfg["hotkeys"].get(name) or ""))
            edit.setPlaceholderText("(끔)")
            edit.setToolTip(f"지금: {_display_hotkey(str(self.cfg['hotkeys'].get(name) or '')) or '끔'} · 기본: {DEFAULT_HOTKEYS.get(name, '')}")
            grid.addWidget(edit, r, 1)
            edits[name] = edit
        r = len(labels)
        grid.addWidget(QLabel("맨 앞 창을 칸으로"), r, 0)
        grid.addWidget(QLabel("Alt+Shift+0~8 (설정 파일 slot_0~8)"), r, 1)
        grid.addWidget(QLabel("모든 프로필에서 대화 찾기"), r + 1, 0)
        grid.addWidget(QLabel("Ctrl+F (매니저 안에서만)"), r + 1, 1)
        lay.addLayout(grid)
        lay.addWidget(QLabel("명령 창(PowerShell)으로 열 폴더 — 원하는 만큼 더하세요"))
        shells = ShellFolderEditor(list(self.cfg.get("shell_folders") or []), self.cfg["hotkeys"])
        lay.addWidget(shells)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        reset = buttons.addButton("기본값으로", QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(lambda: [e.setText(DEFAULT_HOTKEYS.get(n, "")) for n, e in edits.items()])
        lay.addWidget(buttons)

        def _save():
            problems = self.save_shell_folders(shells, {n: e.text() for n, e in edits.items()})
            if problems:
                QMessageBox.warning(dlg, "단축키", "저장하지 않았습니다:\n" + "\n".join(problems))
                return
            dlg.accept()

        buttons.accepted.connect(_save)
        buttons.rejected.connect(dlg.reject)
        dlg.exec()

    def save_shell_folders(self, editor: ShellFolderEditor, hotkeys: dict[str, str] | None = None) -> list[str]:
        """폴더 목록과 단축키를 함께 저장하고 다시 잡는다 → 문제 줄(있으면 아무것도 안 바꿈, ISSUE-189)."""
        before, folders = list(self.cfg.get("shell_folders") or []), editor.folders()
        self.cfg["shell_folders"] = folders   # 단축키를 다시 잡을 때 개수를 본다
        problems = self.apply_hotkeys({**(hotkeys or {}), **editor.hotkey_values()})
        if problems:
            self.cfg["shell_folders"] = before
            return problems
        if folders != before:
            automation_log("명령 창 폴더 정함", [f"{i}={p}" for i, p in enumerate(folders, start=1)] or ["(없음)"])
        return []

    def set_shell_folders(self) -> None:
        """명령 창 단축키와 프로필 우클릭에서 열 폴더를 원하는 만큼 정한다(ISSUE-176·189)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("명령 창 폴더 정하기")
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel("단축키 · 폴더 (붉은 글씨 = 이 PC 에 없는 폴더)"))
        editor = ShellFolderEditor(list(self.cfg.get("shell_folders") or []), self.cfg["hotkeys"])
        layout.addWidget(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)

        def _save():
            problems = self.save_shell_folders(editor)
            if problems:
                QMessageBox.warning(dlg, "명령 창 폴더", "저장하지 않았습니다:\n" + "\n".join(problems))
                return
            dlg.accept()

        buttons.accepted.connect(_save)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        dlg.exec()

    def open_shell_folder(self, index: int, profile_key: str | None = None):
        folders = list(self.cfg.get("shell_folders") or [])
        while len(folders) <= index:
            folders.append("")
        folder = resolve_shell_folder(folders[index])
        if not folder:
            what = f"'{shell_folder_name(folders[index])}' 폴더가 이 PC 에 없습니다 — " if folders[index] else ""
            folder = QFileDialog.getExistingDirectory(self, f"{what}명령 창 폴더 {index + 1} 정하기", str(REPOS_ROOT))
            if not folder:
                return
            # 다른 PC 에서 쓰는 주소는 지우지 않고 뒤에 이 PC 것을 덧붙인다(설정은 두 PC 가 같이 씀)
            folders[index] = ";".join(p for p in (folders[index], portable_shell_folder(folder)) if p)
            self.cfg["shell_folders"] = folders
            self.save()
        key = profile_key if profile_key is not None else self.foreground_key()
        profile = ""
        if key:
            profile = str(self.profile_info.get(key, {}).get("name") or self.profiles.get(key) or key)
        env = os.environ.copy()
        env["MYSKILLS_PAIR"] = profile
        wt = shutil.which("wt.exe") or shutil.which("wt")
        if wt:
            subprocess.Popen([wt, "-d", folder], env=env)
        else:
            escaped = folder.replace("'", "''")
            subprocess.Popen(["powershell.exe", "-NoExit", "-Command", f"Set-Location -LiteralPath '{escaped}'"], env=env)
        automation_log("짝 명령 창 열기", [f"폴더 {index + 1} · {profile or '짝 없음'} (ISSUE-176)"])

    def register_hotkeys(self):
        self._uninstall_app_switch_hook()
        hwnd = int(self.winId())
        failed = []
        for name, hid in HOTKEY_IDS.items():
            text = str(self.cfg["hotkeys"].get(name) or "").strip()
            if not text:
                continue
            if name.startswith("shell_") and int(name[6:]) > max(3, len(self.cfg.get("shell_folders") or [])):
                continue   # 정하지 않은 폴더의 키는 다른 프로그램이 쓰게 둠(ISSUE-189)
            if name == "app_switch" and app_switch_spec(text):
                if not self._install_app_switch_hook(app_switch_spec(text)):
                    failed.append(f"{name}={text}")
                continue
            try:
                mods, vk = parse_hotkey(text)
                if not _user32.RegisterHotKey(hwnd, hid, mods, vk):
                    failed.append(f"{name}={text}")
            except (ValueError, KeyError):
                failed.append(f"{name}={text}")
        if failed:
            msg = (f"단축키를 못 잡았습니다(다른 프로그램이 쓰는 중이거나 형식 오류): {', '.join(failed)}"
                   " — config.json 의 hotkeys 에서 바꿀 수 있습니다")
            automation_log("단축키 등록 실패", [msg])
            self.statusBar().showMessage(msg, 30000)

    def nativeEvent(self, event_type, message):
        kind = event_type.data() if hasattr(event_type, "data") else event_type
        if bytes(kind) == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam in HOTKEY_IDS.values():  # WM_HOTKEY
                QTimer.singleShot(0, lambda w=msg.wParam: self.on_hotkey(w))
                return True, 0
        return super().nativeEvent(event_type, message)

    def foreground_key(self) -> str | None:
        """지금 맨 앞 창이 Chrome·Edge 창이면 그 프로필 키."""
        fg = _user32.GetAncestor(win32gui.GetForegroundWindow(), 2)  # GA_ROOT
        if fg and fg not in self.windows:
            self.sync_windows(time.time())
        st = self.windows.get(fg)
        return st["key"] if st else None

    def on_hotkey(self, hid: int):
        shell_ids = [HOTKEY_IDS[f"shell_{i}"] for i in range(1, SHELL_HOTKEYS + 1)]
        if hid in shell_ids:
            self.open_shell_folder(shell_ids.index(hid))
            return
        if hid == HOTKEY_IDS["app_switch"]:
            self.switch_app_focus()
            return
        if hid in SLOT_HOTKEY_BY_ID:
            slot = SLOT_HOTKEY_BY_ID[hid]
            ok = window_slots.move_foreground_to_slot(
                slot,
                self.cfg.get("slot_grid", window_slots.DEFAULT_GRID),
            )
            confirm_signal(122, f"창 자리 {slot} {'이동' if ok else '실패'} (눈으로: 모니터 칸·최대화)")
            return
        if hid == HOTKEY_IDS["report"]:
            # sync_windows 기다리기 전에 단축키를 누른 순간의 앞 창을 바로 잡는다(ISSUE-175)
            self.make_problem_report()
            return
        if hid == HOTKEY_IDS["close_paused"]:   # 일시 중지 창 일괄 닫기(ISSUE-164)
            self.close_paused_by_hotkey()
            return
        if hid == HOTKEY_IDS["answer"]:   # 맨 위 물음 답 카드 열기(ISSUE-184)
            self.open_answer_card()
            return
        if hid == HOTKEY_IDS["assign"]:   # 한 줄로 일 주기 카드 열기(ISSUE-185)
            self.open_assign_card()
            return
        now = time.time()
        key = self.foreground_key()
        if hid == HOTKEY_IDS["sidebar"]:   # 체크 칸과 함께 바뀌게(toggle_side_bar_setting 이 보이기·숨기기·저장)
            self.side_bar_box.setChecked(not self.side_bar.isVisible())
            return
        if hid in (HOTKEY_IDS["sidebar_view"], HOTKEY_IDS["sidebar_next"], HOTKEY_IDS["sidebar_prev"]):
            if not self.side_bar.isVisible():
                if not self.side_bar_box.isChecked():
                    self.side_bar_box.setChecked(True)
                else:
                    self.side_bar.show()
            if hid == HOTKEY_IDS["sidebar_view"]:
                self.side_bar.toggle_view_mode()
            elif hid == HOTKEY_IDS["sidebar_next"]:
                self.side_bar.move_group(1)
            else:
                self.side_bar.move_group(-1)
            return
        if hid == HOTKEY_IDS["code_run"]:
            self.run_foreground_code_block()
            return
        if hid == HOTKEY_IDS["toggle"]:
            if not key:
                self.popup.show_text("Chrome·Edge 창을 앞에 두고 누르세요.\n그 창 프로필의 작업 시간을 시작하거나 멈춥니다.", 4)
            elif key in self.cfg["work"]:
                self.stop_work(key)
            else:
                self.start_work(key)
            return
        lines = []
        if key:
            group = self.group_of(key)
            mine = [k for k in (key, f"group:{group}" if group else None) if k and k in self.cfg["work"]]
            lines.append(f"지금 창: {self.work_label(key)}")
            lines += [f"  ⏱ {self.work_text(k, now)}" for k in mine] or ["  (재고 있는 작업 시간 없음)"]
        others = [k for k in sorted(self.cfg["work"], key=lambda k: self.cfg["work"][k]["start"])
                  if not (key and k in (key, f"group:{self.group_of(key)}"))]
        if others:
            lines.append("재고 있는 작업:" if not lines else "\n다른 작업:")
            lines += [f"  ⏱ {self.work_text(k, now)}" for k in others]
        if self.pauses:
            now_dt = datetime.now()
            lines.append("\n다시 쓸 시각:" if lines else "다시 쓸 시각:")
            for name, resume, ok in usage_pause.due(self.pauses, now_dt):
                left = "지금 가능" if ok else f"{fmt_long((resume - now_dt).total_seconds())} 남음"
                lines.append(f"  {'▶' if ok else '⏸'} {self.work_label(self.local_key(name) or name)}  {resume:%H:%M} ({left})")
        if not lines:
            lines = ["재고 있는 작업 시간이 없습니다.",
                     f"Chrome 창에서 {self.cfg['hotkeys']['toggle']} 또는 매니저 트리 오른쪽 클릭으로 시작합니다."]
        self.popup.show_text("\n".join(lines), 8)

    # ───── 단축키로 마지막 답 코드 블록 실행 (ISSUE-121) ─────
    def _foreground_hwnd(self) -> int:
        raw = win32gui.GetForegroundWindow()
        try:
            fg = _user32.GetAncestor(raw, 2) or raw
        except Exception:
            fg = raw
        if fg and fg not in self.windows:
            self.sync_windows(time.time())
        return fg

    def read_last_code_blocks(self, hwnd: int) -> list[dict]:
        """마지막 Claude 답의 코드 블록 목록([{'lang', 'code'}])을 읽는다."""
        try:
            chat = read_messages(hwnd)
        except Exception:
            chat = None
        if not chat:
            chat = (self.replies.get(hwnd) or {}).get("chat")
        says = [m for m in (chat or {}).get("messages", []) if m.get("who") == "Claude"]
        if says:
            last = says[-1]
            blocks = last.get("code_blocks") or last.get("blocks")
            if isinstance(blocks, list) and blocks:
                return [b for b in blocks if isinstance(b, dict) and str(b.get("code") or "").strip()]
            fenced = code_run.extract_fenced_blocks(str(last.get("text") or ""))
            if fenced:
                return fenced
        try:
            auto, client = _uia()
            doc = auto.ControlFromHandle(hwnd).Element.FindFirst(
                4, client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.DocumentControl)
            )
            return code_run.extract_uia_code_blocks(doc, auto, client, STREAMING_NAMES)
        except Exception:
            return []

    def run_foreground_code_block(self) -> None:
        if self._code_run_thread and self._code_run_thread.is_alive():
            self.popup.show_text("이미 코드 블록을 실행 중입니다.", 4)
            return
        fg = self._foreground_hwnd()
        st = self.windows.get(fg)
        if not st:
            self.popup.show_text("매니저가 아는 Claude 창을 앞에 두고 누르세요.", 4)
            return
        is_claude = bool(st.get("chat_url") or is_claude_title(win_title(fg)))
        if not is_claude:
            try:
                is_claude = "claude.ai" in (page_url(fg) or "")
            except Exception:
                is_claude = False
        if not is_claude:
            self.popup.show_text("Claude 창을 앞에 두고 누르세요.", 4)
            return

        block = code_run.pick_block(self.read_last_code_blocks(fg))
        if not block:
            self.popup.show_text("코드 블록 없음", 4)
            automation_log("코드 블록 실행", [f"{self.label(fg)} — 코드 블록 없음"])
            return

        repo = self.group_repo(st["key"]) or MY_SKILLS_REPO
        prompt = code_run.build_prompt(block["code"], block.get("lang", ""), repo)
        argv = code_run.cli_argv(self.cfg, prompt)
        cli_label = code_run.cli_display_name(argv, prompt)
        dangers = code_run.danger_words(block["code"])

        dlg = code_run.make_preview_dialog(self, block, repo, cli_label, dangers)
        dlg.raise_()
        dlg.activateWindow()
        if dlg.exec() != QDialog.DialogCode.Accepted:
            automation_log("코드 블록 실행 취소", [f"{self.label(fg)} ({cli_label})"])
            return

        chat_url = st.get("chat_url") or ""
        if not chat_url:
            try:
                chat_url = extract_chat_url(page_url(fg) or "") or ""
            except Exception:
                chat_url = ""
        label = self.label(fg)
        self.statusBar().showMessage(f"⚙ 코드 블록 실행 중: {cli_label} ({repo})", 10000)
        self.popup.show_text(f"⚙ 실행 중: {cli_label}\n위치: {repo}", 4)

        def worker():
            code, out = code_run.run_cli(argv, repo, input_text=prompt)   # 지시문은 표준 입력으로
            self._code_run_signals.done.emit({
                "hwnd": fg, "label": label, "chat_url": chat_url,
                "cli_label": cli_label, "repo": repo, "code": code, "out": out,
            })

        self._code_run_thread = threading.Thread(target=worker, name="code-run-cli", daemon=True)
        self._code_run_thread.start()

    def _on_code_run_done(self, payload: dict) -> None:
        hwnd = payload["hwnd"]
        label = payload["label"]
        chat_url = payload["chat_url"]
        cli_label = payload["cli_label"]
        repo = payload["repo"]
        code = payload["code"]
        out = payload["out"]
        status = "시간 초과" if code is None else f"종료 {code}"
        automation_log("코드 블록 실행", [f"{label} ({cli_label}) → {status} ({len(out)}자)"])
        self.statusBar().showMessage(f"코드 블록 실행 끝: {label} → {status}", 10000)
        res_dlg = code_run.make_result_dialog(self, label, cli_label, repo, code, out, can_send=bool(chat_url))
        res_dlg.raise_()
        res_dlg.activateWindow()
        if res_dlg.exec() == QDialog.DialogCode.Accepted and getattr(res_dlg, "send_requested", False) and chat_url:
            msg = code_run.result_message(cli_label, repo, code, out)
            self.reply_from_dashboard(hwnd, msg, chat_url)

    # ───── 자동화 ─────
    def layout_menu(self, *_, targets: list[int] | None = None, anchor=None):
        menu = QMenu(self)
        menu.addAction("전체화면(최대화)", lambda: self.arrange("max", targets))
        menu.addAction("이전 크기로", lambda: self.arrange("restore", targets))
        menu.addAction("최소화", lambda: self.arrange("min", targets))
        menu.addSeparator()
        menu.addAction("바둑판 배열 — 자동(창 수에 맞게)", lambda: self.arrange("tile", targets))
        for n in sorted(LAYOUTS):
            cols, rows = LAYOUTS[n]
            menu.addAction(f"{n}분할 ({cols}×{rows})", lambda k=n: self.arrange("tile", targets, k))
        button = anchor or self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if isinstance(button, QPushButton) else QCursor.pos())

    def arrange(self, how: str, targets: list[int] | None = None, slots: int | None = None):
        windows, scope = self.target_windows(targets)
        windows = [h for h in windows if win32gui.IsWindow(h)]
        if not windows:
            QMessageBox.information(self, "창 배치", "대상 창이 없습니다.")
            return
        if how == "max":
            for hwnd in windows:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWMAXIMIZED if win32gui.IsIconic(hwnd) else win32con.SW_MAXIMIZE)
            note = "최대화"
        elif how == "restore":
            for hwnd in windows:
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            note = "이전 크기로"
        elif how == "min":
            for hwnd in windows:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWMINNOACTIVE)
            note = "최소화"
        else:
            used = tile_windows(windows, slots)
            note = f"{used}칸 바둑판 배열" + (f"(창이 더 많아 겹침)" if len(windows) > used else "")
        activate(int(self.winId()))
        self.statusBar().showMessage(f"{scope}: {note}", 10000)

    def automation_menu(self, *_):
        """🛠 도구 ▾ — 글을 보내지 않는 일. 글을 보내는 일(① 새 채팅·② 계속·③ 추천대로·✨)은 💬 보내기 ▾ 에만 둔다."""
        menu = QMenu(self)
        menu.addAction("📊 현황판 열기 (브라우저, 이 PC 안에서만)", self.open_dashboard)
        menu.addAction("답글 모아보기", self.show_replies)
        menu.addAction("⌨ 단축키 보기·바꾸기…", self.edit_hotkeys)   # ISSUE-164 — ⚙ 설정 안에 묻지 않고 바로 보이게
        menu.addSeparator()
        sub = menu.addMenu("↪ 대화로 들어가기")
        sub.addAction("🔎 모든 프로필에서 대화 찾기… (Ctrl+F)", self.search_chats)
        sub.addAction("프로젝트 대화 목록 맨 위(가장 최근) 대화로", lambda: self.enter_project_chat("top"))
        sub.addAction("프로젝트 대화 목록 맨 아래 대화로", lambda: self.enter_project_chat("bottom"))
        sub = menu.addMenu("✎ 대화 이름")
        sub.addAction("지금 대화 이름 바꾸기(직접 적기)…", self.rename_current_chats)
        sub.addAction("현재 작업 이름(T19 등)으로 대화 제목 바꾸기…", self.rename_chats_by_task)
        sub = menu.addMenu("📄 프로젝트 지침")
        sub.addAction("프로젝트 지침 일괄 바꾸기 (claude.ai, 맨 위 이름 줄은 두고)…", self.replace_instructions)
        sub.addAction("그룹별 지침·프롬프트 설정…", self.edit_group_prompts)
        sub.addAction("기억한 프로젝트 ID 관리…", self.manage_project_ids)
        sub = menu.addMenu("👷 작업자 현황")
        sub.addAction("작업자 이름 읽어 오기 (고른 창의 프로젝트 지침 첫 줄 [이름])", self.read_worker_names)
        sub.addAction("작업자 저장소 현황 지금 다시 읽기", self.repo_reader.start)
        sub.addAction("⏳ 본문 읽기 대기 창 상태 확인…", self.check_pending_windows)
        menu.addSeparator()
        sub = menu.addMenu("⚙ 설정")
        sub.addAction("자동으로 누를 단추 이름…", self.set_auto_click_names)
        sub.addAction("명령 창 폴더 정하기…", self.set_shell_folders)
        act_typing = sub.addAction("이어서 단추 없으면 글 입력 (기본 끔)")
        act_typing.setCheckable(True)
        act_typing.setChecked(self.continue_by_typing_box.isChecked())
        act_typing.toggled.connect(self.continue_by_typing_box.setChecked)
        act_auto_resume = sub.addAction("풀리면 저절로 이어서")
        act_auto_resume.setCheckable(True)
        act_auto_resume.setChecked(self.cfg.get("auto_resume", True))
        act_auto_resume.toggled.connect(self.set_auto_resume)
        sub.addAction("시작 페이지 일괄 설정(claude.ai)…", self.open_startup_settings)
        sub.addAction("🌙 모든 Chrome 프로필 어둡게 (고른 프로필이 있으면 그것만)…", self.make_profiles_dark)
        sub.addAction("메모 계정 추가… (크롬 프로필 없는 ChatGPT 등)", self.add_memo_account)
        sub.addAction("🐢 이 PC 창 수 제한 (램·CPU 아끼기)…", self.set_pc_limits)
        sub.addAction("진단 로그 폴더 열기", self.open_diagnostic_folder)
        menu.addAction("💤 전원(절전) 관리…", self.manage_power)
        menu.addAction("문제 신고…", self.make_problem_report)
        button = self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if button else QCursor.pos())

    def power_awake_status(self, now_dt: datetime | None = None) -> str:
        """매니저가 지금 keep_system_awake 로 PC 잠을 막고 있는지와 그 까닭."""
        if not getattr(self, "_awake", False):
            return "안 막음"
        now_dt = now_dt or datetime.now()
        s = self.spent_schedule(now_dt)
        if s:
            try:
                target = datetime.fromisoformat(f"{s['date']}T{s['time']}")
                rem = int((target - now_dt).total_seconds() // 60)
                if rem > 0:
                    return f"막는 중 (시각 예약 {s['time']}, {rem}분 남음)"
                return f"막는 중 (시각 예약 {s['time']}, 실행 대기 중)"
            except ValueError:
                pass
        return "막는 중 (시각 예약 대기)"

    def manage_power(self, *_):
        dlg = PowerDialog(self, awake_status_fn=self.power_awake_status)
        dlg.exec()

    def set_auto_resume(self, enabled: bool) -> None:
        before = bool(self.cfg.get("auto_resume", True))
        self.cfg["auto_resume"] = bool(enabled)
        if before != bool(enabled):
            automation_log("설정 바뀜 — 이 PC 화면에서", [f"auto_resume: {before} → {bool(enabled)}"])
        self.save()

    def _problem_report_snapshot(self, now_dt: datetime) -> dict:
        """UI 스레드에서 안전하게 상태 스냅샷을 떠 둔다(비밀값 제외, ISSUE-151)."""
        return {
            "captured_at": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": self.automation_mode(),
            "automation": self.mode_widget_values(),
            "allow_level": self.allow_level(),
            "claude_excluded_count": len(self.cfg.get("claude_excluded") or []),
            "group_count": len(self.cfg.get("groups") or []),
            "process_note": process_note(),
            "worktree_read_only": _is_worktree_read_only(),
        }

    def _auto_report_new_failures(self, now_dt: datetime | None = None) -> list[str]:
        """실패가 새로 active 가 될 때 기능마다 하루 한 번 조용히 기록 묶음을 만든다(화면 스레드 전용, ISSUE-183)."""
        triggered: list[str] = []
        try:
            import failure_watch
            now_dt = now_dt or datetime.now()
            today = now_dt.strftime("%Y-%m-%d")
            items = failure_watch.active(now_dt.timestamp())
            seen = self.__dict__.setdefault("_seen_active_failure_ids", set())
            import state_log
            days_path = state_log.state_dir() / "auto_report_days.json"   # 다시 켜도 하루 한 번
            if "_auto_report_days" not in self.__dict__:
                saved = config_merge.read_json(days_path) if days_path.exists() else None
                self._auto_report_days = saved if isinstance(saved, dict) else {}
            reported_day = self._auto_report_days
            current_ids: set[str] = set()
            for item in items:
                feature = str(item.get("feature") or "실패")
                names = item.get("names") or []
                name = next((str(n) for n in names if n), "이름 모름")
                item_id = str(item.get("id") or f"{feature}:{name}")
                current_ids.add(item_id)
                if item_id in seen or reported_day.get(feature) == today:
                    continue
                reported_day[feature] = today
                write_json_atomic(days_path, reported_day)
                note = f"자동: {feature} {name}"
                self.make_problem_report(note=note, ask=False, quiet=True, now=now_dt)
                triggered.append(note)
            self._seen_active_failure_ids = current_ids
        except Exception as exc:
            diag_log.record_event("auto_report_error", component="failure_watch", error_type=type(exc).__name__)
        return triggered

    def _finish_problem_report(self, folder_name: str, folder: Path, note: str,
                               front_title: str = "", on_done=None, quiet: bool = False) -> None:
        clean_note = " ".join(str(note or "").splitlines()).strip()
        msg = f"문제 신고 묶음 저장 — reports/{folder_name}"
        automation_log(
            "문제 신고 자동 (ISSUE-183)" if quiet else "문제 신고 (ISSUE-151)",
            [str(folder), clean_note or "(비어 있음)"],
        )
        if not quiet:
            confirm_signal(151, f"문제 신고 묶음 {folder_name}", cooldown=0)
            if (Path(folder) / "front.png").is_file():
                short_title = " ".join(str(front_title or "").splitlines()).strip()[:20] or "(제목 없음)"
                confirm_signal(175, f"신고 앞 창 캡처: {short_title}")
            self.tray.showMessage("문제 신고", msg)
            self.statusBar().showMessage(f"{msg} (ISSUE-151)", 15000)
            self.dashboard_note(0, f"{msg} (ISSUE-151)")
        if callable(on_done):
            on_done(folder_name, folder)

    def _ask_report_note(self) -> str:
        """신고 글을 받는다. Esc·X 로 닫아도 쓴 글은 버리지 않고, 쓰는 도중 꺼져도 다음 신고 창에 되살린다(ISSUE-189)."""
        import state_log
        draft = state_log.state_dir() / "report_draft.txt"

        def keep(text: str) -> None:
            try:
                draft.parent.mkdir(parents=True, exist_ok=True)
                draft.write_text(text, encoding="utf-8")
            except OSError:
                pass

        dlg = QInputDialog(self)
        dlg.setWindowTitle("문제 신고")
        dlg.setLabelText("무엇이 이상했나요? (비워도 됨 · 닫아도 쓴 글은 저장됩니다)")
        dlg.resize(520, dlg.sizeHint().height())
        try:
            dlg.setTextValue(draft.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        dlg.textValueChanged.connect(keep)
        dlg.exec()
        text = dlg.textValue()
        dlg.deleteLater()
        try:
            draft.unlink(missing_ok=True)
        except OSError:
            pass
        return text

    def make_problem_report(self, *_, note: str | None = None, ask: bool = True,
                            sync: bool = False, now: datetime | None = None, on_done=None,
                            quiet: bool = False):
        """현재 화면·앞 창·최근 30분 기록·상태·최근 3일 커밋을 data_dir/reports/<시각>/ 에 묶는다(ISSUE-151·175·183)."""
        # 신고 입력 창(QInputDialog)이 뜨기 전에 맨 앞 창과 전체 화면을 먼저 잡는다(ISSUE-175).
        try:
            mgr_hwnd = int(self.winId())
        except Exception:
            mgr_hwnd = 0
        front_info = _capture_foreground_window(mgr_hwnd)
        front_image = front_info.get("image")
        front_title = str(front_info.get("title") or "")
        front_skip_reason = str(front_info.get("skip_reason") or "")
        screen_image = _capture_all_screens()

        if not quiet and ask and note is None:
            note = self._ask_report_note()   # 취소해도 묶음은 만들고, 쓴 글도 남긴다
        clean_note = " ".join(str(note or "").splitlines()).strip()
        is_auto = bool(quiet) or clean_note.startswith("자동:")
        now_dt = now or datetime.now()
        snapshot = self._problem_report_snapshot(now_dt)
        base_dir = data_dir(SKILL)
        writer_cfg_path = CONFIG

        def _work():
            return write_problem_report(
                base_dir,
                snapshot,
                note=clean_note,
                screen_image=screen_image,
                front_image=front_image,
                front_title=front_title,
                front_skip_reason=front_skip_reason,
                writer_cfg_path=writer_cfg_path,
                now=now_dt,
                auto=is_auto,
            )

        if sync:
            folder_name, folder = _work()
            self._finish_problem_report(
                folder_name, folder, clean_note,
                front_title=front_title, on_done=on_done, quiet=quiet,
            )
            return folder

        job = BackgroundCall(_work)
        if not hasattr(self, "_report_jobs"):
            self._report_jobs = set()
        self._report_jobs.add(job)

        def _on_finished(outcome: tuple[bool, object, Exception | None, float]) -> None:
            self._report_jobs.discard(job)
            ok, result, error, elapsed_ms = outcome
            if not ok:
                err_msg = f"문제 신고 묶음 저장 실패 — {type(error).__name__} ({elapsed_ms:.1f}ms)"
                automation_log(
                    "문제 신고 자동 실패 (ISSUE-183)" if quiet else "문제 신고 실패 (ISSUE-151)",
                    [err_msg],
                )
                if not quiet:
                    self.statusBar().showMessage(err_msg, 15000)
                    self.dashboard_note(0, err_msg)
                return
            folder_name, folder = result
            self._finish_problem_report(
                folder_name, folder, clean_note,
                front_title=front_title, on_done=on_done, quiet=quiet,
            )

        job.signals.finished.connect(_on_finished)
        QThreadPool.globalInstance().start(job)
        return None

    def open_diagnostic_folder(self):
        folder = diag_log.log_path().parent
        folder.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(folder))
        except OSError as exc:
            diag_log.record_event("open_log_folder_error", component="manager", error_type=type(exc).__name__)
            self.statusBar().showMessage("진단 로그 폴더를 열지 못했습니다.", 10000)

    def replace_instructions(self, *_, targets: list[int] | None = None,
                             initial_body: str = "", initial_project: str = ""):
        windows, scope = self.target_windows(targets)
        if not windows:
            QMessageBox.information(self, "프로젝트 지침", "대상 창이 없습니다.")
            return
        prompts = self.cfg.get("group_prompts", {})
        group_of = {h: self.group_of(self.windows[h]["key"]) or UNGROUPED for h in windows if h in self.windows}
        saved = {g: (prompts.get(g, {}).get("instructions") or "").strip() for g in dict.fromkeys(group_of.values())}
        missing = [g for g, text in saved.items() if not text]
        saved = {g: text for g, text in saved.items() if text}
        dialog = InstructionsDialog(self, scope, initial_body=initial_body, initial_project=initial_project,
                                    saved=saved, missing_groups=missing if saved else [])
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        typed, keep = dialog.final_body(), dialog.keep.value()
        only_bracket, preview_only = dialog.only_bracket.isChecked(), dialog.preview_only.isChecked()
        typed_project, want_back = dialog.project_name.text().strip(), dialog.go_back.isChecked()
        if dialog.use_saved.isChecked() and saved:   # 창마다 자기 그룹의 저장된 지침·프로젝트 이름
            body, project_name = {}, {}
            for h in windows:
                g = group_of.get(h, UNGROUPED)
                if g in saved:
                    body[h] = dialog.strip_name_line(saved[g])
                    project_name[h] = typed_project or (prompts.get(g, {}).get("project_name") or "").strip()
                elif typed:
                    body[h], project_name[h] = typed, typed_project
            windows = [h for h in windows if h in body]
        else:
            body, project_name = typed, typed_project
        moved: dict[int, list] = {}   # hwnd → [원래 주소, 옮겨 간 횟수]
        old_clip = get_clipboard()
        try:
            self.run_replace_instructions(windows, body, keep, only_bracket, preview_only, project_name, moved)
        finally:
            back_failed = []
            if want_back:
                for hwnd, (original, count) in moved.items():
                    try:
                        if win32gui.IsWindow(hwnd) and not go_back(hwnd, original, count):
                            back_failed.append(self.label(hwnd))
                    except Exception:
                        back_failed.append(self.label(hwnd))
            time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            activate(int(self.winId()))
            if back_failed:
                self.statusBar().showMessage(f"원래 페이지로 못 돌아간 창: {', '.join(back_failed)}", 20000)

    def enter_project_chat(self, which: str = "bottom", targets: list[int] | None = None,
                           close_other_tabs: bool = False, project_name: str | None = None,
                           allow_foreground_targets: bool = False):
        """프로젝트 대화 목록 맨 위/아래로 들어간다. 요청하면 현재 대화 탭 외에는 확인 뒤 닫는다."""
        windows, scope = self.target_windows(targets)
        windows = [h for h in windows if "claude.ai" in (page_url(h) or "") or is_blank_page(page_url(h) or "")
                   or self.sid(self.windows[h]["key"]) in self.cfg.get("claude_sids", [])]
        if not windows:
            QMessageBox.information(self, "대화 들어가기", "claude.ai 창(또는 빈 새 탭)이 없습니다.")
            return
        where = "맨 아래" if which == "bottom" else "맨 위"
        close_plan = {}
        preflight_skipped = []
        if close_other_tabs:
            try:
                import uiautomation  # noqa: F401
            except ImportError:
                QMessageBox.warning(self, "대화 들어가기", "uiautomation 패키지가 없어 탭을 정리할 수 없습니다.")
                return
            safe_windows = []
            for hwnd in windows:
                if is_foreground_window(hwnd) and not allow_foreground_targets:
                    preflight_skipped.append(f"{self.label(hwnd)} — 사용 중인 맨 앞 창이라 건너뜀")
                    continue
                try:
                    tabs = browser_tabs(hwnd)
                except Exception:
                    preflight_skipped.append(f"{self.label(hwnd)} — 탭을 읽지 못해 건너뜀")
                    continue
                active = active_claude_tab(tabs)
                if self.keep_all_tabs(self.windows[hwnd]["key"]):
                    preflight_skipped.append(f"{self.label(hwnd)} — 모든 탭 보존 설정")
                    safe_windows.append(hwnd)
                elif active:
                    index, _tab = active
                    close_plan[hwnd] = (index, [t["name"] for i, t in enumerate(tabs) if i != index])
                    safe_windows.append(hwnd)
                else:
                    preflight_skipped.append(f"{self.label(hwnd)} — 선택된 Claude 탭을 확인하지 못해 건너뜀")
            windows = safe_windows
            if not windows:
                QMessageBox.information(self, "대화 들어가기",
                                        "선택된 Claude 탭을 확인할 수 있는 창이 없습니다.\n" +
                                        "\n".join(preflight_skipped[:10]))
                return
            count = sum(len(names) for _index, names in close_plan.values())
            preview = "\n".join(
                f"• {self.label(h)} — " +
                (f"{len(close_plan[h][1])}개 탭 닫기" if h in close_plan else "모든 탭 보존")
                for h in windows[:12]
            )
            answer = QMessageBox.question(
                self, "최근 대화로 이동하고 탭 정리",
                f"창 {len(windows)}개에서 각 Claude 탭을 프로젝트 최근 대화로 옮기고,\n"
                f"다른 탭 {count}개를 닫을까요?\n\n{preview}\n\n"
                "창이 차례로 앞으로 올 수 있습니다. 작업 중 마우스·키보드를 쓰지 마세요.\n"
                "대화 이동 후 탭 구성이 달라졌거나 선택된 탭이 Claude가 아니면 그 창의 탭은 닫지 않습니다.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        if project_name is None:
            name, ok = QInputDialog.getText(
                self, "대화 들어가기",
                f"claude.ai 창 {len(windows)}개를 각자 프로젝트의 대화 목록 {where} 대화로 옮깁니다.\n"
                "프로젝트 페이지가 아닌 창은 프로젝트 목록에서 고릅니다 — 프로젝트 이름에 든 낱말(비우면 지금 프로젝트 또는 목록 맨 위):",
                text=self.cfg.get("chat_project_name", ""))
            if not ok:
                return
            name = name.strip()
            self.cfg["chat_project_name"] = name
            self.save()
        else:
            name = project_name.strip()
        old_clip = get_clipboard()
        done, failed = [], list(preflight_skipped)
        closed_tabs = 0
        failed_tabs = 0
        progress = self.progress(f"창 {len(windows)}개를 대화로 옮기는 중… (멈추려면 '멈추기')", len(windows))
        try:
            for index, hwnd in enumerate(windows):
                if not self.pump(progress, index):
                    break
                label = self.label(hwnd)
                try:
                    group = self.group_of(self.windows[hwnd]["key"]) or UNGROUPED
                    url, why = self.reach_project(hwnd, name, {}, group=group)
                    if not url:
                        failed.append(f"{label} — {why}")
                        continue
                    target = pick_project_chat(hwnd, which)
                    if not target:
                        failed.append(f"{label} — 프로젝트에 대화가 없음")
                        continue
                    chat_url, title = target
                    if navigate(hwnd, chat_url):
                        done.append(f"{label} → {title[:30]}")
                        if close_other_tabs and hwnd in close_plan:
                            try:
                                fresh = browser_tabs(hwnd)
                                active = active_claude_tab(fresh)
                                expected_index, expected_others = close_plan[hwnd]
                                current_others = [t["name"] for i, t in enumerate(fresh) if i != expected_index]
                                if (active and active[0] == expected_index and current_others == expected_others):
                                    closed, could_not_close = close_tabs([t for i, t in enumerate(fresh) if i != active[0]])
                                    closed_tabs += closed
                                    failed_tabs += could_not_close
                                else:
                                    failed.append(f"{label} — 탭 구성이 달라 탭 정리는 건너뜀")
                            except Exception:
                                failed.append(f"{label} — 탭을 다시 읽지 못해 정리는 건너뜀")
                    else:
                        failed.append(f"{label} — '{title[:20]}' 대화로 못 감")
                except Exception as e:
                    failed.append(f"{label} — 오류 {e.__class__.__name__}")
        finally:
            if progress is not None:
                progress.close()
                time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            if progress is not None:
                activate(int(self.winId()))
        automation_log(f"대화 들어가기({which})", [f"성공 {x}" for x in done] + [f"실패 {x}" for x in failed])
        suffix = (f"\n닫은 다른 탭: {closed_tabs}개" +
                  (f" / 닫지 못함: {failed_tabs}개" if failed_tabs else "")) if close_other_tabs else ""
        QMessageBox.information(self, "대화 들어가기", f"{len(done)}개 창을 옮겼습니다.{suffix}\n\n" + "\n".join(done[:15]) +
                                (f"\n\n안 된 곳:\n" + "\n".join(failed) if failed else ""))

    def group_names(self) -> list[str]:
        return [self.tree.topLevelItem(i).text(0) for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i) is not self.other_group]

    def group_profile_keys(self, name: str) -> list[str]:
        """그 그룹 안 이 PC 에 있는 프로필 키 목록(트리 순서, 다른 PC 회색 줄·메모 제외)."""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if not item.data(0, ROLE) and item is not self.other_group and item.text(0) == name:
                return [
                    k for k in (
                        item.child(j).data(0, ROLE)
                        for j in range(item.childCount())
                        if item.child(j).data(0, FOREIGN_ROLE) is None
                    )
                    if k and not self.is_memo(k)
                ]
        return []

    def edit_group_prompts(self, *_, current: str | None = None) -> bool:
        dialog = GroupPromptDialog(self, self.group_names(), self.cfg.get("group_prompts", {}), current)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        self.cfg["group_prompts"] = {g: v for g, v in dialog.prompts.items() if any(v.values())}
        self.save()
        return True

    def apply_group_instructions(self, group: str):
        values = self.cfg.get("group_prompts", {}).get(group, {})
        body = (values.get("instructions") or "").strip()
        if not body:
            QMessageBox.information(self, "그룹 프로젝트 지침", f"그룹 '{group}'에 저장된 프로젝트 지침이 없습니다.\n먼저 지침을 적어 주세요.")
            if not self.edit_group_prompts(current=group):
                return
            values = self.cfg.get("group_prompts", {}).get(group, {})
            body = (values.get("instructions") or "").strip()
            if not body:
                return
        self.replace_instructions(targets=self.work_windows(f"group:{group}"),
                                  initial_body=body, initial_project=values.get("project_name", ""))

    def run_group_mode(self, mode: str, targets: list[int] | None = None, quiet: bool = False,
                       buttons_only: bool = False, interrupted_typing: set[int] | None = None):
        """일시 중지·제외 프로필을 건너뛰고 3가지 일괄 진행:
        mode='new': 그룹 설정 프로젝트에서 새 채팅을 열어 시작 프롬프트 붙여넣기+전송
        mode='continue': 기존 프로젝트의 가장 최근 대화에서 '계속'·'다시 시도' 또는 이어서 보낼 말
        mode='recommend': 선택지를 맡긴('내 답 필요' 또는 대기) 대화에 추천대로 진행."""
        windows, scope = self.target_windows(targets)
        windows = [h for h in windows if self.windows[h]["folder"]
                   and not self.is_hard_pause(self.windows[h]["key"])
                   and not self.is_claude_excluded(self.windows[h]["key"])]
        if mode == "recommend":
            need_reply = [h for h in windows if self.replies.get(h, {}).get("status") == "내 답 필요"]
            if need_reply:
                windows = need_reply
            else:
                windows = [h for h in windows if self.replies.get(h, {}).get("status") != "답하는 중"]
        if not windows:
            if quiet:
                return [], []
            QMessageBox.information(self, "일괄 진행", "진행할 대상 창이 없습니다(일시 중지·제외 창은 건너뜁니다).")
            return
        prompts = self.cfg.get("group_prompts", {})
        group_of = {h: self.group_of(self.windows[h]["key"]) or UNGROUPED for h in windows}
        text_of, project_of = {}, {}
        for h in windows:
            values = prompts.get(group_of[h], {})
            project_of[h] = values.get("project_name", "")
            if mode == "continue":
                text_of[h] = values.get("continue") or "다음"
            elif mode == "recommend":
                text_of[h] = values.get("recommend") or "추천하는 방식으로 진행해 주세요"
            elif mode in DEFAULT_NEW_PRESETS:
                text_of[h] = DEFAULT_NEW_PRESETS[mode][1]
            else:
                text_of[h] = values.get("new", "")
        missing = sorted({group_of[h] for h in windows if not text_of[h]})
        if missing and quiet:   # 추천 행동 실행 중: 프롬프트 없는 그룹 창은 실패로 알리고 나머지만
            failed_missing = [f"{self.label(h)} — '{group_of[h]}' 그룹 시작 프롬프트 없음" for h in windows if not text_of[h]]
            windows = [h for h in windows if text_of[h]]
            if not windows:
                return [], failed_missing
        else:
            failed_missing = []
        if missing and not quiet:
            QMessageBox.information(self, "새로 진행", f"시작 프롬프트가 없는 그룹: {', '.join(missing)}\n먼저 적어 주세요.")
            if self.edit_group_prompts(current=missing[0]):
                self.run_group_mode(mode, targets)
            return
        counts: dict[str, int] = {}
        for h in windows:
            counts[group_of[h]] = counts.get(group_of[h], 0) + 1
        lines = [f"{g} — 창 {n}개: " + text_of[next(h for h in windows if group_of[h] == g)].replace("\n", " ")[:60]
                 for g, n in counts.items()]
        is_new_mode = mode == "new" or mode in DEFAULT_NEW_PRESETS
        titles = {"new": "① 새 채팅 일괄 진행", "continue": "② 계속 일괄 진행", "recommend": "③ 추천대로 일괄 진행",
                  **{k: f"① {lbl}" for k, (lbl, _) in DEFAULT_NEW_PRESETS.items()}}
        interrupted_typing = interrupted_typing or set()
        by_typing = False if buttons_only else bool(self.cfg.get("continue_by_typing", False))
        whats = {
            "new": "그룹 설정 프로젝트에서 새 채팅을 열며 시작 프롬프트를 보냅니다.",
            "continue": ("기존 프로젝트의 가장 최근 대화로 들어가 '" + "'·'".join(self.continue_button_names())
                         + "' 단추가 있으면 누르고, "
                         + ("없으면 아래 말을 보냅니다." if by_typing else "없으면 입력하지 않고 '직접 이어서 필요'로 알립니다.")),
            "recommend": "선택지를 맡긴 대화에 추천대로 진행하도록 아래 말을 보냅니다.",
            **{k: f"그룹 설정 프로젝트에서 '{lbl}' 프롬프트로 새 채팅을 엽니다." for k, (lbl, _) in DEFAULT_NEW_PRESETS.items()},
        }
        if not quiet and QMessageBox.question(self, titles.get(mode, "일괄 진행"),
                                f"{scope} (일시 중지 제외 {len(windows)}개)\n{whats[mode]}\n\n" + "\n".join(lines) +
                                ("\n\n메시지가 실제로 보내집니다. 창이 하나씩 앞으로 오니 그동안 마우스·키보드를 쓰지 마세요."
                                 if (mode != "continue" or by_typing) else "")) \
                != QMessageBox.StandardButton.Yes:
            return
        old_clip = get_clipboard() if (mode != "continue" or by_typing or interrupted_typing) else None
        done, failed = [], []
        progress = None if (quiet and (buttons_only or interrupted_typing)) else self.progress(
            f"창 {len(windows)}개 진행 중… (멈추려면 '멈추기')", len(windows))
        try:
            for index, hwnd in enumerate(windows):
                if progress is not None and not self.pump(progress, index):
                    break
                label = self.label(hwnd)
                allow_typing = by_typing or (mode == "continue" and hwnd in interrupted_typing)
                try:
                    cur_url = page_url(hwnd) or ""
                    if mode == "recommend" and "claude.ai/chat/" in cur_url:
                        dismiss_popups(hwnd)
                        if is_streaming(hwnd):
                            done.append(f"{label} — 답하는 중이라 그대로 둠")
                            continue
                        hit = find_input(hwnd)
                        if hit and type_and_send(hwnd, hit[0], text_of[hwnd]):
                            self.mark_chat_active_for_title(cur_url, hwnd)
                            done.append(f"{label} — 추천대로 보냄")
                        else:
                            failed.append(f"{label} — 입력칸에 못 넣음")
                        continue
                    if mode == "continue" and "claude.ai/chat/" in cur_url:
                        # 이미 claude.ai/chat/ 에 들어가 있으면 프로젝트로 나갔다 오지 않고 바로 진행
                        dismiss_popups(hwnd)
                        if is_streaming(hwnd):
                            done.append(f"{label} — 답하는 중이라 그대로 둠")
                            continue
                        clicked = auto_click_once(hwnd, self.continue_button_names())
                        if clicked:
                            self.clear_manual_continue(hwnd)
                            self.mark_chat_active_for_title(cur_url, hwnd)
                            done.append(f"{label} — '{clicked}' 누름")
                            continue
                        if not allow_typing:
                            self.mark_manual_continue(hwnd)
                            failed.append(f"{label} — 누를 단추 없음(입력 안 함)")
                            continue
                        hit = find_input(hwnd)
                        if hit and type_and_send(hwnd, hit[0], text_of[hwnd]):
                            self.clear_manual_continue(hwnd)
                            self.mark_chat_active_for_title(cur_url, hwnd)
                            done.append(f"{label} — '{text_of[hwnd][:20]}' 보냄")
                        else:
                            failed.append(f"{label} — 입력칸에 못 넣음 (계속 단추 없음)" if allow_typing
                                          else f"{label} — 입력칸에 못 넣음")
                        continue
                    pname = project_of[hwnd]
                    group = self.group_of(self.windows[hwnd]["key"]) or UNGROUPED
                    url, why = self.reach_project(hwnd, pname, {}, force_list=not bool(pname), group=group)
                    if not url:
                        failed.append(f"{label} — {why}")
                        continue
                    if is_new_mode:
                        hit = find_input(hwnd)
                        if not hit or not type_and_send(hwnd, hit[0], text_of[hwnd]):
                            failed.append(f"{label} — 프로젝트 입력칸에 못 넣음")
                            continue
                        end = time.time() + 15
                        while time.time() < end and "claude.ai/chat/" not in (page_url(hwnd) or ""):
                            time.sleep(0.5)
                        ok = "claude.ai/chat/" in (page_url(hwnd) or "")
                        (done if ok else failed).append(f"{label} — " + ("새 채팅 시작" if ok else "보냈지만 새 채팅으로 안 넘어감(확인 필요)"))
                        continue
                    chat = pick_project_chat(hwnd, "top")   # 프로젝트 대화 목록 맨 위 = 가장 최근
                    if not chat:
                        failed.append(f"{label} — 프로젝트에 대화가 없음(새로 진행 모드를 쓰세요)")
                        continue
                    if chat[0].rstrip("/") != (page_url(hwnd) or "").rstrip("/"):
                        if not navigate(hwnd, chat[0], ready=lambda h=hwnd: find_input(h) is not None):
                            failed.append(f"{label} — '{chat[1][:20]}' 대화로 못 감")
                            continue
                        time.sleep(1.5)   # 메시지·단추가 다 뜨도록
                    dismiss_popups(hwnd)
                    if is_streaming(hwnd):
                        done.append(f"{label} — 답하는 중이라 그대로 둠")
                        continue
                    if mode == "continue":
                        clicked = auto_click_once(hwnd, self.continue_button_names())
                        if clicked:
                            self.clear_manual_continue(hwnd)
                            self.mark_chat_active_for_title(chat[0], hwnd)
                            done.append(f"{label} — '{clicked}' 누름")
                            continue
                        if not allow_typing:
                            self.mark_manual_continue(hwnd)
                            failed.append(f"{label} — 누를 단추 없음(입력 안 함)")
                            continue
                    hit = find_input(hwnd)
                    if hit and type_and_send(hwnd, hit[0], text_of[hwnd]):
                        if mode == "continue":
                            self.clear_manual_continue(hwnd)
                        self.mark_chat_active_for_title(chat[0], hwnd)
                        done.append(f"{label} — '{text_of[hwnd][:20]}' 보냄 ({chat[1][:20]})")
                    else:
                        failed.append(f"{label} — 입력칸에 못 넣음" + (" (계속 단추 없음)" if mode == "continue" and allow_typing else ""))
                except Exception as e:
                    failed.append(f"{label} — 오류 {e.__class__.__name__}")
        finally:
            if progress is not None:
                progress.close()
                time.sleep(0.2)
            if old_clip is not None:
                set_clipboard(old_clip)
            if progress is not None:
                activate(int(self.winId()))
        failed += failed_missing
        automation_log(titles.get(mode, mode),
                       [f"성공 {x}" for x in done] + [f"실패 {x}" for x in failed])
        if quiet:
            return done, failed
        if mode == "continue" and any("누를 단추 없음" in f for f in failed):
            self.notify("▶ 이어서", "직접 이어서 필요: " + ", ".join(f for f in failed if "누를 단추 없음" in f)[:120])
        QMessageBox.information(self, "그룹 진행", f"{len(done)}개 창 처리.\n\n" + "\n".join(done[:15]) +
                                (f"\n\n안 된 곳:\n" + "\n".join(failed) if failed else ""))

    def set_auto_click_names(self, *_):
        text, ok = QInputDialog.getText(
            self, "자동으로 누를 단추 이름",
            "쉼표로 여러 개. 이름이 정확히 같은 단추만 누릅니다(예: 계속, 다시 시도).\n"
            "답마다 붙는 '재시도'·'편집' 같은 단추 이름은 넣지 마세요 — 답을 다시 쓰게 됩니다.",
            text=", ".join(self.cfg["auto_click_names"]))
        if not ok:
            return
        names = [n.strip() for n in text.split(",") if n.strip()]
        risky = [n for n in names if n in ("재시도", "편집", "복사", "삭제", "보내기", "메시지 보내기")]
        if risky and QMessageBox.question(self, "자동으로 누를 단추 이름",
                                          f"{', '.join(risky)} 은(는) 답마다 있거나 되돌리기 어려운 단추입니다. 그래도 넣을까요?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.cfg["auto_click_names"] = names or list(AUTO_CLICK_DEFAULT)
        self.click_box.setText(self._click_box_label(self.cfg["auto_click_names"]))
        self.save()

    def startup_scope(self) -> list[str]:
        """고른 프로필, 없으면 Claude 작업 계정(claude_sids)만 — 미배정(메모·Codex)·제외·엣지는 빼고."""
        keys = self.selected_profiles()
        if not keys:
            sids = set(self.cfg.get("claude_sids", []))
            keys = [k for k in self.profile_info if self.sid(k) in sids
                    and not self.is_claude_excluded(k) and not self.is_memo(k)]
        return [k for k in keys if k in self.profile_info and not k.startswith("edge:")]

    def open_startup_settings(self, *_):
        title = "시작 페이지 설정"
        keys = self.startup_scope()
        infos = {k: self.profile_info[k] for k in keys}
        dlg = StartupSettingsDialog(self, f"{'고른' if self.selected_profiles() else 'Claude 작업'} 프로필 {len(keys)}개",
                                    len(startup_pending(infos, "https://claude.ai/new")))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        urls = ",".join(u.strip() for u in dlg.urls.text().split(",") if u.strip())
        if not urls:
            QMessageBox.information(self, title, "시작 페이지 주소를 입력해 주세요.")
            return
        folders = sorted({f for u in urls.split(",") for f in startup_pending(infos, u)})
        if not folders:
            QMessageBox.information(self, title, "모두 이미 그 주소가 시작 페이지에 있습니다.")
            return
        args = [str(Path(sys.executable).with_name("python.exe") if Path(sys.executable).name.lower() == "pythonw.exe"
                    else sys.executable), str(NEW_PROFILE), "--startup-url", urls]
        for f in folders:
            args += ["--folder", f]
        log = data_dir(SKILL) / "startup_pages.log"
        try:
            with open(log, "w", encoding="utf-8") as fh:
                subprocess.Popen(args, stdout=fh, stderr=subprocess.STDOUT, cwd=str(NEW_PROFILE.parent),
                                 env=dict(os.environ, PYTHONIOENCODING="utf-8"), creationflags=0x08000000)
        except OSError as exc:
            QMessageBox.warning(self, title, f"시작 못 함: {exc}")
            return
        automation_log("시작 페이지", [f"넣기 시작 — {len(folders)}개({', '.join(folders)}), 결과는 {log.name}"])
        QMessageBox.information(self, title, f"{len(folders)}개 프로필에 넣는 중입니다(하나에 10초쯤).\n결과: {log}")

    def make_profiles_dark(self, *_):
        """설정 > 디자인 > 모드를 '어둡게'로. 이미 어두운 프로필은 건너뛴다(ISSUE-076)."""
        title = "모든 프로필 어둡게"
        if self.dark_worker.busy:
            QMessageBox.information(self, title, "지금 바꾸는 중입니다. 끝나면 결과를 알려 드립니다.")
            return
        scope = [k for k in (self.selected_profiles() or list(self.profile_info)) if k in self.profile_info]
        pending = dark_pending({k: self.profile_info[k] for k in scope})
        edge = sum(1 for k in scope if self.profile_info[k]["browser"]["prefix"])
        edge_note = f"(Edge {edge}개는 설정 화면이 달라 따로 바꿔 주세요.)" if edge else ""
        if not pending:
            QMessageBox.information(self, title, "\n".join(filter(None, [
                "Chrome 프로필이 모두 이미 '어둡게'입니다.", edge_note])))
            return
        names = [f"· {self.work_label(k)}" for k in pending[:12]] + (["…"] if len(pending) > 12 else [])
        text = "\n".join([
            f"Chrome 프로필 {len(pending)}개를 '어둡게'로 바꿉니다.", *names, "",
            "프로필마다 새 창을 하나 열어 설정 > 디자인 > 모드를 바꾸고 그 창만 닫습니다(쓰던 탭은 그대로).",
            "계정 동기화로 다른 PC 의 같은 계정도 따라 바뀝니다.", edge_note,
            f"약 {len(pending) * 6}초 동안 키보드·마우스를 쉬어 주세요. 시작할까요?"])
        if QMessageBox.question(self, title, text) != QMessageBox.StandardButton.Yes:
            return
        jobs = []
        for key in pending:
            info = self.profile_info[key]
            aumids = {a for a, k in self.aumids.items() if k == key}
            jobs.append((key, info["exe"], info["folder"], aumids))
        self.dark_worker.start(jobs)

    def on_dark_done(self, results: dict) -> None:
        QTimer.singleShot(3000, lambda r=dict(results): self.report_dark(r))   # Chrome 이 Preferences 에 적을 때까지

    def report_dark(self, results: dict) -> None:
        def pref(k):
            return self.profile_info[k]["browser"]["user_data"] / self.profile_info[k]["folder"] / "Preferences"
        ok = [k for k in results if pref_color_scheme(pref(k)) == 2]
        failed = [(k, results[k] if results[k] != "ok" else "바꿨는데 파일에 안 남음") for k in results if k not in ok]
        lines = [f"'어둡게'로 바꿈: {len(ok)}개"]
        if failed:
            lines.append(f"못 바꿈: {len(failed)}개 — 메뉴를 한 번 더 누르면 남은 것만 다시 합니다.")
            lines += [f"· {self.work_label(k)}: {why}" for k, why in failed]
        automation_log("모든 프로필 어둡게", lines)
        QMessageBox.information(self, "모든 프로필 어둡게", "\n".join(lines))

    def manage_project_ids(self, *_):
        ProjectIdsDialog(self).exec()

    def manage_account_chat_lists(self, key: str):
        AccountChatListsDialog(self, key).exec()

    def search_chats(self, *_):
        """모든 프로필에서 대화 제목으로 찾기(ISSUE-074)."""
        ChatSearchDialog(self).exec()

    # ───── 대화 이름으로 들어가기 (ISSUE-034) ─────
    def saved_chats(self, key: str) -> list[tuple[str, dict]]:
        """이 계정의 대화 목록에 담긴 (목록 이름, 대화 항목) 들."""
        out = []
        for entry in self.cfg.get("account_chat_lists", {}).get(self.sid(key), []):
            if isinstance(entry, dict):
                out += [(str(entry.get("name") or ""), item) for item in entry.get("items", []) if isinstance(item, dict)]
        return out

    def read_open_chats(self, key: str) -> list[tuple[str, str]]:
        """이 계정의 열린 claude.ai 창에서 보이는 대화 (제목, 주소). 왼쪽 최근 항목·프로젝트 목록·지금 대화 포함."""
        out, seen = [], set()
        for hwnd, st in list(self.windows.items()):
            if st.get("key") != key or not win32gui.IsWindow(hwnd):
                continue
            url = page_url(hwnd) or ""
            if "claude.ai" not in url:
                continue
            current = extract_chat_url(url)
            if current and current not in seen:   # 지금 보고 있는 대화: 창 제목이 곧 대화 이름
                title = chat_title_from_window(win_title(hwnd))
                if title:
                    seen.add(current)
                    out.append((title, current))
            try:
                links = collect_project_chat_links(hwnd, include_navigation=True)
            except Exception:
                links = []
            for title, chat_url in links:
                if chat_url not in seen:
                    seen.add(chat_url)
                    out.append((title, chat_url))
        return out

    @staticmethod
    def match_chat(title: str, chats: list[tuple[str, str]]) -> str | None:
        """대화 이름으로 주소를 찾는다. 똑같은 이름 우선, 없으면 이름이 들어 있는 것 하나."""
        want = " ".join(title.split()).casefold()
        if not want:
            return None
        names = [(" ".join(t.split()).casefold(), u) for t, u in chats]
        exact = [u for t, u in names if t == want]
        if exact:
            return exact[0]
        partial = [u for t, u in names if want in t]
        return partial[0] if partial else None

    def find_chat_url(self, key: str, title: str) -> str | None:
        saved = [(str(item.get("title") or ""), item.get("url")) for _, item in self.saved_chats(key) if item.get("url")]
        return self.match_chat(title, saved) or self.match_chat(title, self.read_open_chats(key))

    def remember_chat_url(self, key: str, title: str, url: str) -> None:
        """이름만 적어 둔 대화에 찾은 주소를 붙여 둔다(다음엔 바로 열리게)."""
        changed = False
        for _, item in self.saved_chats(key):
            if not item.get("url") and " ".join(str(item.get("title") or "").split()).casefold() == " ".join(title.split()).casefold():
                item["url"] = url
                changed = True
        if changed:
            self.save()

    def open_chat_url(self, key: str, url: str) -> None:
        """그 계정 창에서 대화를 연다(이미 열린 창이 있으면 새 탭, 없으면 새 창)."""
        hwnds = [h for h, st in self.windows.items() if st["key"] == key and win32gui.IsWindow(h)]
        if hwnds:
            hwnd = prioritize_claude_hwnds(hwnds)[0]
            if extract_chat_url(page_url(hwnd)) == extract_chat_url(url):
                activate(hwnd)
                return
            self.launch_queue.append((key, url, False))
        else:
            self.launch_queue.append((key, url, True))
            self.solo_launch.add(key)   # 대화 하나 열기는 창 수 제한 없이(ISSUE-103)
        self.launch_next()

    def open_chat_by_title(self, key: str, title: str, url: str | None = None) -> bool:
        url = url or self.find_chat_url(key, title)
        if url:
            self.remember_chat_url(key, title, url)
            self.open_chat_url(key, url)
            self.statusBar().showMessage(f"{self.work_label(key)}: '{title}' 대화로 들어갑니다.", 8000)
            return True
        box = QMessageBox(self)
        box.setWindowTitle("대화 찾기")
        box.setText(f"'{title}' 대화를 찾지 못했습니다.\n\n이 계정의 claude.ai 창을 열고 왼쪽 최근 대화 목록이 "
                    "보이게 한 뒤 다시 해 보세요. 오래된 대화는 '모든 채팅'(최근 항목) 화면에서 보입니다.")
        recents = box.addButton("이 계정으로 최근 항목 열기", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("닫기", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is recents:
            self.open_chat_url(key, "https://claude.ai/recents")
        return False

    def ask_open_chat(self, key: str) -> None:
        """대화 이름을 고르거나 적어서 들어간다(저장한 목록 + 열린 창에서 읽은 대화)."""
        names = [str(item.get("title") or "") for _, item in self.saved_chats(key)]
        names += [t for t, _ in self.read_open_chats(key)]
        names = [n for i, n in enumerate(names) if n and n not in names[:i]]
        title, ok = QInputDialog.getItem(self, "대화 이름으로 들어가기",
                                         f"{self.work_label(key)}\n대화 이름을 고르거나 적으세요(일부만 적어도 됨):",
                                         names, 0, True)
        if ok and title.strip():
            self.open_chat_by_title(key, title.strip())

    def scan_projects_from_windows(self) -> int:
        """열려 있는 claude.ai 창들에서 프로젝트 이름·ID 를 한꺼번에 읽어 기억한다."""
        added = 0
        for hwnd, st in list(self.windows.items()):
            if not st.get("folder"):
                continue
            sid = self.sid(st["key"])
            before = dict(self.cfg.get("project_ids", {}).get(sid, {}))
            self.remember_claude(hwnd)
            for title, pid in collect_project_links(hwnd):
                self.save_project_id(st["key"], title, pid)
            after = self.cfg.get("project_ids", {}).get(sid, {})
            added += sum(1 for k, v in after.items() if before.get(k) != v)
        return added

    def rename_chats_by_task(self, *_, targets: list[int] | None = None):
        """열린 claude.ai/chat 창 본문에서 작업 ID(T19 등)를 찾아 대화 제목을 바꾼다."""
        windows, scope = self.target_windows(targets)
        if not windows:
            QMessageBox.information(self, "대화 제목 바꾸기", "대상 창이 없습니다.")
            return
        prefix, ok = QInputDialog.getText(
            self, "작업 이름으로 대화 제목 바꾸기",
            f"대상: {scope}\n제목 앞에 붙일 말(선택, 비우면 본문에서 찾은 T19 등만 사용):",
        )
        if not ok:
            return
        plan: list[tuple[int, str]] = []
        skipped: list[str] = []
        for hwnd in windows:
            label = self.label(hwnd)
            chat = self.replies.get(hwnd, {}).get("chat") or read_messages(hwnd)
            new_title = extract_task_title((chat or {}).get("messages", []), prefix=prefix)
            if not new_title:
                skipped.append(f"{label} (작업 ID 없음)")
                continue
            plan.append((hwnd, new_title))
        if not plan:
            QMessageBox.information(self, "대화 제목 바꾸기", "작업 이름(T19 등)을 찾은 창이 없습니다.\n" + "\n".join(skipped[:8]))
            return
        preview = "\n".join(f"• {self.label(h)} → '{t}'" for h, t in plan[:12])
        if len(plan) > 12:
            preview += f"\n… 외 {len(plan) - 12}개"
        if QMessageBox.question(self, "대화 제목 바꾸기 확인", f"아래 {len(plan)}개 창의 대화 제목을 바꿀까요?\n\n{preview}") != QMessageBox.StandardButton.Yes:
            return
        done, failed = 0, list(skipped)
        for hwnd, title in plan:
            ok_ren, err = rename_claude_chat(hwnd, title)
            if ok_ren:
                done += 1
            else:
                failed.append(f"{self.label(hwnd)} ({err})")
        QMessageBox.information(
            self, "대화 제목 바꾸기 완료",
            f"{done}개 창의 대화 제목을 바꿨습니다." + (f"\n\n건너뛴 창:\n" + "\n".join(failed[:10]) if failed else ""),
        )

    # ───── 지금 대화 이름을 내가 정한 이름으로 바꾸기 (ISSUE-035) ─────
    def suggest_chat_title(self, hwnd: int) -> str:
        """새 이름 칸에 미리 넣어 둘 말. '요약 허용' 그룹이면 Gemini 요약 제목, 아니면(또는 실패하면) 지금 대화 이름."""
        current = chat_title_from_window(win_title(hwnd))
        key = self.windows.get(hwnd, {}).get("key")
        if not self.summary_allowed(key):
            return current
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            title, reason = chat_summary.suggest_title(self.chat_messages(hwnd), timeout=8)
        finally:
            QApplication.restoreOverrideCursor()
        if not title:
            self.statusBar().showMessage(f"요약 제목을 못 받아 지금 이름을 넣었습니다: {reason}", 10000)
        return title or current

    # ───── 대화 요약 제목 (Gemini 무료 키, ISSUE-037) ─────
    def group_of_key(self, key: str | None) -> str | None:
        for item in self.profile_items():
            if item.data(0, ROLE) == key and item.parent() is not None:
                return item.parent().text(0)
        return None

    def summary_allowed(self, key: str | None, group: str | None = None) -> bool:
        """대화 글을 Gemini(구글 서버)로 보내도 되는지: 그 프로필 그룹에 '요약 허용'을 켰을 때만."""
        groups = self.cfg.get("summary_groups", [])
        if not groups or not key or self.is_memo(key) or key not in self.profile_info:
            return False
        return (group if group is not None else self.group_of_key(key)) in groups

    def set_summary_group(self, group: str, allowed: bool) -> None:
        groups = [g for g in self.cfg.get("summary_groups", []) if g != group]
        if allowed:
            if QMessageBox.question(
                    self, "대화 요약 허용",
                    f"'{group}' 그룹 대화의 최근 몇 개 메시지를 Google Gemini(무료 키)로 보내 제목을 제안받습니다.\n"
                    "무료 등급은 보낸 글을 구글이 서비스 개선에 쓸 수 있습니다. 이메일·전화번호는 가린 뒤 보냅니다.\n\n"
                    "학생·학부모 정보가 나오는 대화가 있는 그룹이면 켜지 마세요. 켤까요?") != QMessageBox.StandardButton.Yes:
                return
            groups.append(group)
        self.cfg["summary_groups"] = groups
        self.save()

    def chat_messages(self, hwnd: int) -> list[dict]:
        chat = (self.replies.get(hwnd) or {}).get("chat")
        if not chat:
            try:
                chat = read_messages(hwnd)
            except Exception:
                chat = None
        return list((chat or {}).get("messages") or [])

    def request_title_suggestion(self, hwnd: int) -> None:
        """현황판 '요약 제안': 글은 지금 읽고, Gemini 호출은 뒤에서(매니저가 멈추지 않게). 결과는 다음 갱신 때 카드에."""
        key = self.windows.get(hwnd, {}).get("key")
        if not self.summary_allowed(key):
            self.title_suggestions[hwnd] = {"error": "이 그룹은 요약 허용이 꺼져 있음(그룹 우클릭에서 켬)"}
            return
        if self.title_suggestions.get(hwnd, {}).get("busy"):
            return
        messages = self.chat_messages(hwnd)
        self.title_suggestions[hwnd] = {"busy": True}

        def work():
            title, reason = chat_summary.suggest_title(messages)
            self.title_suggestions[hwnd] = {"title": title} if title else {"error": reason}
            self._dashboard_at = 0.0
        threading.Thread(target=work, name="chat-title-summary", daemon=True).start()

    def rename_current_chats(self, *_, targets: list[int] | None = None):
        """고른 창(없으면 열린 창)의 지금 대화 이름을 하나씩 물어 바꾼다."""
        windows, scope = self.target_windows(targets)
        chats = [h for h in windows if extract_chat_url(page_url(h))]
        if not chats:
            QMessageBox.information(self, "대화 이름 바꾸기",
                                    f"대상({scope})에 claude.ai 대화(/chat/) 창이 없습니다.\n대화를 연 창을 고르고 다시 해 보세요.")
            return
        plan: list[tuple[int, str]] = []
        for i, hwnd in enumerate(chats, 1):
            current = chat_title_from_window(win_title(hwnd))
            count = f" ({i}/{len(chats)})" if len(chats) > 1 else ""
            text, ok = QInputDialog.getText(
                self, "대화 이름 바꾸기",
                f"{self.label(hwnd)}{count}\n지금 이름: {current or '(모름)'}\n\n새 이름"
                + ("(취소하면 이 창은 건너뜀)" if len(chats) > 1 else "") + ":",
                text=self.suggest_chat_title(hwnd))
            new_title = " ".join(text.split())
            if ok and new_title and new_title != current:
                plan.append((hwnd, new_title))
        done, failed = 0, []
        for hwnd, title in plan:
            ok_ren, err = rename_claude_chat(hwnd, title)
            if ok_ren:
                done += 1
                self.rename_saved_chat(self.windows.get(hwnd, {}).get("key"), page_url(hwnd), title)
            else:
                failed.append(f"{self.label(hwnd)} ({err})")
        if failed:
            QMessageBox.warning(self, "대화 이름 바꾸기",
                                f"{done}개를 바꿨습니다.\n\n바꾸지 못한 창:\n" + "\n".join(failed[:10]))
        elif done:
            self.statusBar().showMessage(f"대화 {done}개의 이름을 바꿨습니다.", 10000)

    def rename_saved_chat(self, key: str | None, url: str | None, title: str) -> None:
        """계정별 대화 목록에 같은 대화가 있으면 이름도 맞춘다(대화로 들어가기에서 새 이름으로 보이게)."""
        chat = extract_chat_url(url)
        if not key or not chat:
            return
        changed = False
        for _, item in self.saved_chats(key):
            if extract_chat_url(item.get("url")) == chat and item.get("title") != title:
                item["title"] = title
                changed = True
        if changed:
            self.save()

    def clean_saved_project_titles(self) -> bool:
        """계정별 저장 프로젝트 이름에서 찌꺼기를 정리한다. 값은 ID로 비교한다."""
        changed = False
        for sid, projects in (self.cfg.get("project_ids") or {}).items():
            if not isinstance(projects, dict):
                continue
            for old_title, pid in list(projects.items()):
                title = clean_project_title(old_title)
                if title == old_title:
                    continue
                if not title:
                    projects.pop(old_title, None)
                    changed = True
                elif title in projects:
                    if projects[title] == pid:
                        projects.pop(old_title, None)
                        changed = True
                else:
                    projects[title] = projects.pop(old_title)
                    changed = True
        return changed

    def group_project_of(self, key_or_sid: str, group: str) -> tuple[str, str] | None:
        """계정의 현재 그룹과 일치하는 그룹 고정 프로젝트를 돌려준다."""
        sid = self.sid(key_or_sid) if key_or_sid in self.profile_info else key_or_sid
        record = (self.cfg.get("group_project") or {}).get(sid)
        if not isinstance(record, dict) or record.get("group") != group:
            return None
        pid, title = str(record.get("id") or ""), clean_project_title(record.get("title") or "")
        return (pid, title) if pid and title else None

    def default_project_of(self, key: str) -> tuple[tuple[str, str] | None, str]:
        """시작 때도 그룹 고정 프로젝트를 먼저, 없으면 저장 목록의 유일한 프로젝트를 쓴다."""
        sid = self.sid(key)
        group = self.group_of(key) or UNGROUPED
        pinned = self.group_project_of(sid, group)
        if pinned:
            return (pinned[1], pinned[0]), ""
        saved_map = self.cfg.get("project_ids", {}).get(sid, {})
        result, why = find_saved_project(saved_map, "")
        if result or not ("여럿" in why or "여러" in why):
            return result, why
        # 여는 것만 하는 길이라 건너뛰지 않고 그룹 이름 → 그 계정이 일하던 프로젝트 순으로(ISSUE-095·147)
        name = clean_project_title(self.cfg.get("group_prompts", {}).get(group, {}).get("project_name", ""))
        for candidate in (name, chat_watch.work_project(self.cfg.get("chat_history", {}).get(sid),
                                                       self.cfg.get("last_chat_urls", {}).get(sid), "",
                                                       list(saved_map))):
            if candidate:
                found, _ = find_saved_project(saved_map, candidate)
                if found:
                    return found, ""
        return None, why

    def pin_for(self, sid: str, group: str | None, name: str = "") -> tuple[str, str] | None:
        """그룹 고정 프로젝트를 쓸지: 이름이 없거나, 그룹 프로젝트 이름·고정 이름과 같을 때만.
        다른 이름을 직접 주면(총괄 지정·선생님 입력) 그 이름이 먼저."""
        pinned = self.group_project_of(sid, group) if sid and group else None
        if not pinned:
            return None
        want = _project_name_key(name)
        if not want:
            return pinned
        group_name = (self.cfg.get("group_prompts", {}).get(group, {}) or {}).get("project_name", "")
        return pinned if want in (_project_name_key(group_name), _project_name_key(pinned[1])) else None

    def pin_group_project(self, key_or_sid: str, group: str, title: str, project_id: str) -> bool:
        sid = self.sid(key_or_sid) if key_or_sid in self.profile_info else key_or_sid
        title = clean_project_title(title)
        project_id = str(project_id or "")
        if not sid or not group or not title or not project_id:
            return False
        record = {"group": group, "id": project_id, "title": title}
        store = self.cfg.setdefault("group_project", {})
        if store.get(sid) == record:
            return False
        store[sid] = record
        self.save()
        confirm_signal(147, f"그룹 프로젝트 고정: {group} · {title[:20]}")
        return True

    def choose_group_project(self, key: str) -> None:
        sid = self.sid(key)
        group = self.group_of(key) or ""
        projects = self.cfg.get("project_ids", {}).get(sid, {})
        choices = []
        for title, pid in projects.items() if isinstance(projects, dict) else []:
            clean = clean_project_title(title)
            if clean and pid and clean not in choices:
                choices.append(clean)
        if not group:
            QMessageBox.information(self, "그룹 프로젝트", "이 프로필의 그룹을 먼저 정해 주세요.")
            return
        current = self.group_project_of(sid, group)
        if current and current[1] in choices:
            choices.remove(current[1])
            choices.insert(0, current[1])
        if not choices:
            QMessageBox.information(self, "그룹 프로젝트", "저장된 프로젝트가 없습니다.")
            return
        title, ok = QInputDialog.getItem(self, "그룹 프로젝트 정하기", f"{group} 그룹 프로젝트:", choices, 0, False)
        if not ok:
            return
        picked, why = find_saved_project(projects, title)
        if not picked:
            QMessageBox.information(self, "그룹 프로젝트", why)
            return
        self.pin_group_project(sid, group, picked[0], picked[1])
        self.statusBar().showMessage(f"{self.profiles.get(key, key)} — {group}: '{picked[0]}' 프로젝트 고정", 10000)

    def save_project_id(self, key: str, title: str, url_or_id: str) -> None:
        pid = extract_project_id(url_or_id) or (url_or_id if re.fullmatch(r"[A-Za-z0-9-]+", url_or_id or "") else None)
        title = clean_project_title(title)
        if not pid or not title:
            return
        sid = self.sid(key)
        store = self.cfg.setdefault("project_ids", {}).setdefault(sid, {})
        if store.get(title) != pid:
            store[title] = pid
            self.save()

    def remember_claude(self, hwnd: int, url: str | None = None):
        """이 창 프로필이 claude.ai 를 쓰는 프로필임을 기억(다른 사이트에 있어도 자동화 때 claude.ai 를 열어 줄지 판단)."""
        st = self.windows.get(hwnd)
        if not st or not st["folder"]:
            return
        sids = self.cfg.setdefault("claude_sids", [])
        sid = self.sid(st["key"])
        changed = False
        if sid not in sids:
            sids.append(sid)
            changed = True
        # 20초 읽기 처리 중이면 뒤 스레드가 읽어 온 주소를 씀. 그 밖(이동 직후 등)만 주소창 UIA — 창마다 수십~수백 ms 라
        # 20초마다 13개 창을 화면 스레드에서 읽으면 매니저가 굳었음(ISSUE-181)
        scanned = getattr(self, "_scan_urls_now", {})
        if url is None and hwnd in scanned:
            url = scanned[hwnd]
        url = (url if url is not None else page_url(hwnd)) or ""
        pid = extract_project_id(url)
        if pid:
            title = win_title(hwnd)
            for suffix in (" - Chrome", " - Microsoft​ Edge", " - Microsoft Edge"):
                if title.endswith(suffix):
                    title = title[:-len(suffix)].strip()
            title = clean_project_title(title)
            if title:
                store = self.cfg.setdefault("project_ids", {}).setdefault(sid, {})
                if store.get(title) != pid:
                    store[title] = pid
                    changed = True
        if changed:
            self.save()

    def project_title_for_url(self, hwnd: int, url: str) -> str:
        pid = extract_project_id(url)
        st = self.windows.get(hwnd)
        sid = self.sid(st["key"]) if st else ""
        projects = self.cfg.get("project_ids", {}).get(sid, {})
        for title, saved_id in projects.items() if isinstance(projects, dict) else []:
            if saved_id == pid:
                return clean_project_title(title)
        group = self.group_of(st["key"]) if st else None
        pinned = self.group_project_of(sid, group) if sid and group else None
        if pinned and pinned[0] == pid:
            return pinned[1]
        return clean_project_title(win_title(hwnd))

    def reach_project(self, hwnd: int, name: str, moved: dict, force_list: bool = False,
                      group: str | None = None) -> tuple[str | None, str]:
        """그룹 고정 → 저장 이름 → 프로젝트 목록 순서로 모호하지 않은 프로젝트에 들어간다."""
        self.settle_restore(hwnd)   # 비정상 종료 뒤 '새 탭 + 복원 작은 창' — 먼저 복구(ISSUE-108)
        url = page_url(hwnd) or ""
        if "claude.ai" not in url and not is_blank_page(url):
            for _ in range(10):   # 아직 페이지가 뜨는 중일 수 있어 5초까지 기다려 본다
                time.sleep(0.5)
                url = page_url(hwnd) or ""
                if "claude.ai" in url or is_blank_page(url):
                    break
        if "claude.ai" not in url:
            st = self.windows.get(hwnd)
            used_claude = bool(st) and self.sid(st["key"]) in self.cfg.get("claude_sids", [])
            if not is_blank_page(url) and not used_claude:
                return None, "claude.ai 창이 아님(이 프로필은 claude.ai 를 쓴 적이 없어 건드리지 않음)"
            if self.max_box.isChecked():
                maximize(hwnd, only_small=True)
            if not is_blank_page(url):   # 다른 사이트였으면 끝나고 돌아올 수 있게 기록(빈 새 탭은 기록 안 함 — 클로드에 그대로 둠)
                moved.setdefault(hwnd, [url, 0])
            sent: list = []
            ok = navigate(hwnd, PROJECTS_URL, sent=sent)
            if not ok and not sent:   # 주소를 넣지도 못함(창을 앞으로 못 가져옴 등) — 한 번 더
                time.sleep(1.5)
                ok = navigate(hwnd, PROJECTS_URL, sent=sent)
            if hwnd in moved:
                moved[hwnd][1] += len(sent)
            if not ok:
                return None, not_reached_reason(hwnd, bool(sent))
            url = page_url(hwnd) or ""
        self.remember_claude(hwnd)
        if self.max_box.isChecked():
            maximize(hwnd, only_small=True)
        left = dismiss_popups(hwnd)
        if left:
            return None, f"팝업이 떠 있어 못 함: {', '.join(left)[:40]}"
        st = self.windows.get(hwnd)
        sid = self.sid(st["key"]) if st else ""
        saved_map = self.cfg.get("project_ids", {}).get(sid, {}) if sid else {}
        fixed = self.pin_for(sid, group, name)
        wanted = clean_project_title(name)
        selected = (fixed[1], fixed[0]) if fixed else None
        if not selected and not wanted and "claude.ai/project/" in url and not force_list:
            return url, ""   # 이름 없는 요청은 고정이 없을 때 현재 프로젝트 페이지를 유지
        if not selected and saved_map and (wanted or not force_list):
            selected, why = find_saved_project(saved_map, wanted)
            if not selected and ("여럿" in why or "여러" in why):
                return None, why
        if selected:
            saved_title, saved_pid = selected
            direct_url = f"https://claude.ai/project/{saved_pid}"
            if f"/project/{saved_pid}" in url and _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl"):
                return url, ""
            record = moved.setdefault(hwnd, [url, 0])
            sent: list = []
            ok = navigate(hwnd, direct_url, sent=sent,
                          ready=lambda: _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl"))
            record[1] += len(sent)
            if ok and not dismiss_popups(hwnd):
                return page_url(hwnd) or direct_url, ""
            if fixed:
                return None, f"고정한 '{saved_title}' 프로젝트로 못 감"
            saved_map.pop(saved_title, None)  # 무효 ID만 정리하고 목록에서 다시 고른다
            self.save()
        record = moved.setdefault(hwnd, [url, 0])
        sent: list = []
        ok = navigate(hwnd, PROJECTS_URL, sent=sent)
        record[1] += len(sent)
        if not ok:
            return None, "프로젝트 목록으로 못 감"
        target, why = pick_project(hwnd, wanted, with_reason=True)
        if not target:
            return None, why
        project_url, title = target
        if st:
            self.save_project_id(st["key"], title, project_url)
        sent = []
        ok = navigate(hwnd, project_url, sent=sent,
                      ready=lambda: _by_name(hwnd, INSTR_EDIT_BUTTON, "ButtonControl"))
        record[1] += len(sent)
        if not ok:
            return None, f"'{title}' 프로젝트로 못 감(지침 카드가 안 보임)"
        if dismiss_popups(hwnd):
            return None, "프로젝트 페이지에 팝업이 떠 있어 못 함"
        return page_url(hwnd) or "", ""

    def run_replace_instructions(self, windows, body, keep, only_bracket, preview_only, project_name, moved):
        """body·project_name 은 모든 창 같은 글(str) 또는 창마다 다른 글({hwnd: 글}, 그룹별 저장된 지침)."""
        body_for = (lambda h: body[h]) if isinstance(body, dict) else (lambda h: body)
        project_for = (lambda h: project_name.get(h, "")) if isinstance(project_name, dict) else (lambda h: project_name)
        # 1) 읽기: 창마다 프로젝트로 가서 편집 창을 열어 지금 지침을 읽고 취소로 닫는다(바꾸지 않음)
        plans, skipped = [], []
        progress = self.progress(f"창 {len(windows)}개의 프로젝트 지침을 읽는 중… (멈추려면 '멈추기')", len(windows))
        try:
            for index, hwnd in enumerate(windows):
                if not self.pump(progress, index):
                    return
                label = self.label(hwnd)
                try:
                    group = self.group_of(self.windows[hwnd]["key"]) or UNGROUPED
                    url, why = self.reach_project(hwnd, project_for(hwnd), moved, group=group)
                    if not url:
                        skipped.append(f"{label} — {why}")
                        continue
                    project_title = self.project_title_for_url(hwnd, url)
                    field = open_instructions(hwnd)
                    if not field:
                        skipped.append(f"{label} — '지침 편집'을 못 엶")
                        continue
                    current = read_field(field)
                    close_instructions(hwnd, save=False)
                except Exception as e:
                    skipped.append(f"{label} — 읽기 오류 {e.__class__.__name__}")
                    continue
                first = current.split("\n", 1)[0].strip()
                if worker_name_in(first) and self.windows.get(hwnd, {}).get("folder"):
                    self.set_worker_name(self.windows[hwnd]["key"], worker_name_in(first))
                if only_bracket and not first.startswith("["):
                    skipped.append(f"{label} — 첫 줄이 [ 로 시작하지 않음: {first[:30]}")
                    continue
                current_body = current.replace("\r\n", "\n").split("\n", 1)[1] if "\n" in current else ""
                group_prompts = self.cfg.get("group_prompts", {})
                own_lines = (group_prompts.get(group, {}).get("instructions") or "").replace("\r\n", "\n").split("\n", 1)
                own_body = own_lines[1] if len(own_lines) > 1 else ""
                wrong_group = next((other for other, prompt in group_prompts.items()
                                    if other != group and isinstance(prompt, dict)
                                    and same_text(current_body, (prompt.get("instructions") or "").replace("\r\n", "\n").split("\n", 1)[-1])
                                    and not same_text(current_body, own_body)), None)
                if wrong_group:
                    skipped.append(f"{label} — ⚠ 다른 그룹({wrong_group}) 지침이 들어 있는 프로젝트 — 그룹 프로젝트를 확인하세요")
                    confirm_signal(147, f"그룹 프로젝트 겹침 건너뜀: {group}≠{wrong_group}")
                    continue
                new = compose_instructions(current, body_for(hwnd), keep)
                if same_text(new, current):
                    skipped.append(f"{label} — 이미 같은 지침")
                    continue
                plans.append((hwnd, label, current, new, url, project_title))
        finally:
            progress.close()
        if not plans:
            automation_log("프로젝트 지침 — 바꿀 창 없음", [f"건너뜀 {x}" for x in skipped])
            QMessageBox.information(self, "프로젝트 지침", "바꿀 창이 없습니다.\n\n" + "\n".join(skipped[:15]))
            return
        lines = [f"{label}\n    프로젝트: {project_title}\n    남김: {current.split(chr(10), 1)[0][:50]}\n    {len(current)}자 → {len(new)}자"
                 for _, label, current, new, _url, project_title in plans]
        what = "미리보기(글칸에 넣고 확인한 뒤 취소, 저장 안 함)" if preview_only else "바꾸고 '지침 저장'"
        message = (f"창 {len(plans)}개의 프로젝트 지침을 {what} 할까요?\n\n" + "\n".join(lines[:10]) +
                   (f"\n… 외 {len(lines) - 10}개" if len(lines) > 10 else "") +
                   (f"\n\n건너뜀:\n" + "\n".join(skipped[:10]) if skipped else "") +
                   "\n\n창이 하나씩 앞으로 와서 글칸에 붙여 넣습니다. 그동안 마우스·키보드를 쓰지 마세요.")
        if QMessageBox.question(self, "프로젝트 지침", message) != QMessageBox.StandardButton.Yes:
            return

        # 2) 바꾸기: 페이지·지금 지침이 1단계와 같은지 다시 확인 → 글칸 전체 선택 → 붙여넣기 → 글칸 확인
        #    → 저장(또는 원래 글로 되돌리고 취소) → 새로 고쳐 다시 읽어 확인
        done, failed = [], []
        progress = self.progress(f"창 {len(plans)}개의 지침을 바꾸는 중… (멈추려면 '멈추기')", len(plans))
        try:
            for index, (hwnd, label, current, new, url, project_title) in enumerate(plans):
                if not self.pump(progress, index):
                    failed.append("(멈추기로 나머지는 안 함)")
                    break
                try:
                    if not win32gui.IsWindow(hwnd):
                        failed.append(f"{label} — 창이 닫힘")
                        continue
                    if (page_url(hwnd) or "") != url:
                        failed.append(f"{label} — 그새 다른 페이지로 바뀜, 건너뜀")
                        continue
                    field = open_instructions(hwnd)
                    if not field:
                        failed.append(f"{label} — 편집 창을 못 엶")
                        continue
                    now_text = read_field(field)
                    if not same_text(now_text, current):   # 글이 늦게 불러와졌을 수 있어 한 번 더
                        dismiss_popups(hwnd)
                        time.sleep(1.0)
                        now_text = read_field(field, timeout=6.0)
                    if not same_text(now_text, current):
                        close_instructions(hwnd, save=False)
                        a = current.replace("\r\n", "\n").split("\n")
                        b = now_text.replace("\r\n", "\n").split("\n")
                        first_diff = next((i + 1 for i, (x, y) in enumerate(zip(a, b)) if x.rstrip() != y.rstrip()),
                                          min(len(a), len(b)) + 1)
                        failed.append(f"{label} — 지침이 1단계에서 읽은 것과 달라 건너뜀(1단계 {len(current)}자, 지금 {len(now_text)}자, "
                                      f"{first_diff}번째 줄부터 다름 — 이 창만 골라 다시 해 주세요)")
                        continue
                    if not activate(hwnd):
                        close_instructions(hwnd, save=False)
                        failed.append(f"{label} — 창을 앞으로 못 가져옴")
                        continue
                    time.sleep(0.2)
                    ok = fill_field(hwnd, field, new)
                    if not ok or preview_only:
                        if preview_only and ok:
                            time.sleep(0.8)  # 눈으로 볼 틈
                        # claude.ai 는 취소해도 쓴 글이 그 페이지에 남아 있다가 다음 저장 때 들어갈 수 있어, 원래 글로 되돌리고 취소
                        restored = same_text(field_value(field), current) or fill_field(hwnd, field, current)
                        close_instructions(hwnd, save=False)
                        if ok:
                            done.append(label if restored else f"{label} (원래 글 되돌리기 확인 못 함 — 그 창은 새로 고침 권장)")
                        else:
                            failed.append(f"{label} — 글칸에 제대로 안 들어가서 원래대로 두고 취소함(저장 안 함)"
                                          + ("" if restored else " — 그 창은 새로 고침 권장"))
                        continue
                    if not close_instructions(hwnd, save=True):
                        failed.append(f"{label} — '지침 저장' 뒤 편집 창이 안 닫힘(확인 필요)")
                        continue
                    saved = reload_and_read_instructions(hwnd)
                    if saved is not None and same_text(saved, new):
                        done.append(label)
                        st = self.windows.get(hwnd)
                        group = self.group_of(st["key"]) if st else None
                        pid = extract_project_id(url)
                        if st and group and pid:
                            self.pin_group_project(st["key"], group, project_title, pid)
                    else:
                        failed.append(f"{label} — 저장 뒤 새로 고쳐 읽은 글이 다름(확인 필요)")
                except Exception as e:
                    failed.append(f"{label} — 오류 {e.__class__.__name__}")
        finally:
            progress.close()   # 클립보드 되돌리기·원래 페이지로 돌아가기는 replace_instructions 가 한다
        automation_log("프로젝트 지침" + (" 미리보기" if preview_only else " 바꾸기"),
                       [f"성공 {x}" for x in done] + [f"실패 {x}" for x in failed] + [f"건너뜀 {x}" for x in skipped])
        verb = "미리보기했습니다(저장 안 함)" if preview_only else "바꾸고 저장해 확인했습니다"
        QMessageBox.information(self, "프로젝트 지침",
                                f"{len(done)}개 창의 지침을 {verb}." +
                                (f"\n\n안 된 곳:\n" + "\n".join(failed) if failed else ""))

    # ───── 탭 정리 ─────
    def tab_menu(self, *_):
        menu = QMenu(self)
        for mode, name in TAB_MODES.items():
            menu.addAction(f"모든 열린 프로필 창에서 {name} 닫기",
                           lambda m=mode: self.close_tabs_bulk(m, all_profiles=True))
        menu.addSeparator()
        menu.addAction("클로드 탭으로 전환 (열린 창)", lambda: self.switch_claude_tabs_bulk())
        menu.addAction("프로젝트 최근 대화로 이동 후 다른 탭 닫기",
                       lambda: self.enter_project_chat("top", close_other_tabs=True))
        button = self.sender()
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()) if button else self.cursor().pos())

    def switch_claude_tabs_bulk(self, targets: list[int] | None = None):
        windows, _ = self.target_windows(targets)
        if not windows:
            QMessageBox.information(self, "클로드 탭 전환", "대상 창이 없습니다.")
            return
        protected = [h for h in windows if is_foreground_window(h)]
        windows = [h for h in windows if h not in protected]
        switched = 0
        for hwnd in windows:
            if select_claude_tab(hwnd):
                switched += 1
        skipped = f" / 사용 중인 맨 앞 창 {len(protected)}개는 건너뜀" if protected else ""
        self.statusBar().showMessage(f"창 {len(windows)}개 중 {switched}개에서 클로드 탭을 선택했습니다.{skipped}", 10000)
        if switched:
            self.start_scan()

    def target_windows(self, targets: list[int] | None) -> tuple[list[int], str]:
        """미리보기에서 고른 창 → 트리에서 고른 프로필의 창 → 열린 프로필 창 전체(기타 창 제외)."""
        if targets is not None:
            windows = [h for h in targets if h in self.windows]
            return windows, f"고른 창 {len(windows)}개"
        chosen = set(self.selected_profiles())
        ordered = sorted(self.windows, key=self.sort_key)
        if chosen:
            windows = [h for h in ordered if self.windows[h]["key"] in chosen]
            return windows, f"고른 프로필의 창 {len(windows)}개"
        windows = [h for h in ordered if self.windows[h]["folder"]]
        return windows, f"열린 프로필 창 전체 {len(windows)}개"

    def close_tabs_bulk(self, mode: str, targets: list[int] | None = None, all_profiles: bool = False):
        if all_profiles:
            windows = [h for h in sorted(self.windows, key=self.sort_key) if self.windows[h]["folder"]]
            scope = f"열린 프로필 창 전체 {len(windows)}개"
        else:
            windows, scope = self.target_windows(targets)
        if not windows:
            QMessageBox.information(self, "탭 정리", "대상 창이 없습니다.")
            return
        foreground = [h for h in windows if is_foreground_window(h)]
        protected = [h for h in windows if self.keep_all_tabs(self.windows[h]["key"])]
        protected += [h for h in foreground if h not in protected]
        windows = [h for h in windows if h not in protected]
        if not windows:
            QMessageBox.information(self, "탭 정리", "선택한 창이 사용 중이거나 '모든 탭 보존' 설정이라 탭을 닫지 않았습니다.")
            return
        try:
            import uiautomation  # noqa: F401
        except ImportError:
            QMessageBox.warning(self, "탭 정리", "uiautomation 패키지가 없습니다.\n실행.bat 으로 다시 켜면 설치됩니다.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        plan, unreadable = [], []
        try:
            for hwnd in windows:
                try:
                    found = tabs_to_close(browser_tabs(hwnd), mode)
                except Exception:
                    unreadable.append(self.label(hwnd))
                    continue
                if found:
                    plan.append((hwnd, found))
        finally:
            QApplication.restoreOverrideCursor()
        total = sum(len(found) for _, found in plan)
        name = TAB_MODES[mode]
        if not total:
            note = f"\n(탭을 못 읽은 창: {', '.join(unreadable)})" if unreadable else ""
            QMessageBox.information(self, "탭 정리", f"{scope}에서 닫을 {name}이 없습니다.{note}")
            return
        lines = [f"{self.label(h)} — {len(found)}개" for h, found in plan]
        if protected:
            lines.append(f"건너뜀(사용 중 또는 모든 탭 보존): {', '.join(self.label(h) for h in protected[:8])}")
        shown = "\n".join(lines[:12]) + (f"\n… 외 {len(lines) - 12}개 창" if len(lines) > 12 else "")
        answer = QMessageBox.question(
            self, "탭 정리",
            f"{scope}에서 지금 보는 탭 기준 {name} {total}개를 닫을까요?\n\n{shown}\n\n"
            "사용 중인 맨 앞 창과 '모든 탭 보존' 프로필은 닫지 않습니다.\n"
            "(닫은 탭은 그 창에서 Ctrl+Shift+T 로 되살릴 수 있습니다)")
        if answer != QMessageBox.StandardButton.Yes:
            return
        closed = failed = 0
        changed = []
        for hwnd, found in plan:
            try:
                fresh = tabs_to_close(browser_tabs(hwnd), mode)
            except Exception:
                fresh = []
            if [t["name"] for t in fresh] != [t["name"] for t in found]:   # 그새 탭을 바꿨으면 그 창은 안 닫음
                changed.append(self.label(hwnd))
                continue
            c, f = close_tabs(fresh)
            closed, failed = closed + c, failed + f
        if changed:
            unreadable += [f"{n}(그새 탭이 바뀌어 건너뜀)" for n in changed]
        note = f" / 못 닫음 {failed}개" if failed else ""
        note += f" / 탭을 못 읽은 창: {', '.join(unreadable)}" if unreadable else ""
        self.statusBar().showMessage(f"{name} {closed}개를 닫았습니다.{note}", 15000)

    # ───── 사이트 이동 ─────
    def go_to_site(self, *_, targets: list[int] | None = None):
        """targets(미리보기에서 고른 창)가 없으면 트리 기준: 고른 프로필, 안 고르면 열린 프로필 창 전체."""
        if targets is not None:
            windows = [h for h in targets if h in self.windows]
            keys = list(dict.fromkeys(self.windows[h]["key"] for h in windows))
            scope = f"고른 창 {len(windows)}개"
        else:
            chosen = self.selected_profiles()
            if chosen:
                windows = [h for h in sorted(self.windows, key=self.sort_key) if self.windows[h]["key"] in chosen]
                keys = chosen
                scope = f"고른 프로필 {len(keys)}개 (열린 창 {len(windows)}개)"
            else:
                windows = [h for h in sorted(self.windows, key=self.sort_key) if self.windows[h]["folder"]]
                keys = list(dict.fromkeys(self.windows[h]["key"] for h in windows))
                scope = f"열린 프로필 창 전체 {len(windows)}개"
        launchable = [k for k in keys if k in self.profile_info]
        if not windows and not launchable:
            QMessageBox.information(self, "사이트 이동", "대상이 없습니다.")
            return
        dialog = GotoDialog(self, scope, self.cfg.get("recent_urls", []),
                            self.cfg.get("goto_mode", "tab"), bool(windows), bool(launchable))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        url = normalize_url(dialog.url.currentText())
        if not url:
            return
        mode = "new" if dialog.new_tab.isChecked() else "tab"
        self.cfg["recent_urls"] = [url] + [u for u in self.cfg.get("recent_urls", []) if u != url][:9]
        self.cfg["goto_mode"] = mode
        self.save()
        if mode == "new":
            for key in launchable:
                self.launch_queue.append((key, url, False))
            self.launch_next()
            skipped = len(keys) - len(launchable)
            note = f" / 기타 창 {skipped}개는 새 탭으로 열 수 없어 건너뜀" if skipped else ""
            self.statusBar().showMessage(f"프로필 {len(launchable)}개에 새 탭으로 엽니다.{note}", 15000)
        else:
            steps = [("keys", [win32con.VK_CONTROL], ord("L"), "Ctrl+L"), ("check_address",), ("text", url),
                     ("keys", [], win32con.VK_RETURN, "Enter")]
            self.run_steps(windows, steps, "주소를 넣었습니다")

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "right_tabs") and self.right_tabs.currentIndex() in (0, 1):
            self.refresh_task_tabs()
            self.task_view_timer.start()

    def hideEvent(self, event):
        if hasattr(self, "task_view_timer"):
            self.task_view_timer.stop()
        super().hideEvent(event)

    def _mark_user_close(self) -> None:
        if (not getattr(self, "_keep_alive_started", False)
                or getattr(self, "_auto_restarting", False)
                or getattr(self, "_manual_restarting", False)
                or getattr(self, "_windows_shutdown_pending", False)):
            return
        try:
            keep_alive.mark_closed_by_user(keep_alive.marker_path())
        except Exception as exc:
            diag_log.record_event("manager_marker_close_failed", component="manager", error_type=type(exc).__name__)

    def closeEvent(self, event):
        self._mark_user_close()
        if hasattr(self, "task_view_timer"):
            self.task_view_timer.stop()
        if hasattr(self, "resume_timer"):
            self.resume_timer.stop()
        for _wake in list(getattr(self, "_resume_waking", {}).values()):
            _t = _wake.get("timer")
            if _t is not None:
                _t.stop()
        if hasattr(self, "send_queue_timer"):
            self.send_queue_timer.stop()
        if hasattr(self, "_assign_timer"):
            self._assign_timer.stop()
        if hasattr(self, "_line_up_timer"):
            self._line_up_timer.stop()
        if hasattr(self, "_brief_timer"):
            self._brief_timer.stop()
        self._flush_assign_to_todo()
        if hasattr(self, "_save_send_queue"):
            self._save_send_queue()
        if getattr(self, "answer_card", None) is not None:
            self.answer_card.close()
        if hasattr(self, "side_bar"):
            self.side_bar.close()  # ABM_REMOVE 전에 매니저가 끝나도 자리 반환
        if not self._auto_restarting:   # 저절로 다시 켤 때는 사람이 앞에 있다고 보지 않음 — 담당은 그대로(ISSUE-084)
            self.check_writer()   # 끄는 사람이 이 PC 앞에 있으니 담당을 넘겨받아 저장(ISSUE-066)
        self.save()
        self.write_work_chats(force=True)
        import taskbar_id
        for hwnd in list(self.windows):
            taskbar_id.restore_window(hwnd)
        if self.dashboard:
            self.dashboard.stop()
        self._uninstall_app_switch_hook()
        for hid in HOTKEY_IDS.values():
            _user32.UnregisterHotKey(int(self.winId()), hid)
        self.popup.hide()
        self.tray.hide()
        super().closeEvent(event)


def main():
    import taskbar_id
    own_ok = bool(taskbar_id.use_own_button())     # QApplication 전에 — pythonw 로 도는 스킬 실행기와 한 단추로 묶이지 않게(ISSUE-127)
    app = QApplication(sys.argv)

    def windows_shutdown_requested(session_manager):
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, Manager):
                widget._windows_shutdown_pending = True
                QTimer.singleShot(120_000, lambda w=widget: setattr(w, "_windows_shutdown_pending", False))

    app.commitDataRequest.connect(windows_shutdown_requested)

    def log_exception(kind, value, tb):  # pythonw 는 콘솔이 없어 오류가 안 보이므로 파일과 상태 표시줄에 남긴다
        import traceback
        text = "".join(traceback.format_exception(kind, value, tb))
        diag_log.record_event("uncaught_exception", component="app", error_type=kind.__name__)
        try:
            with open(data_dir(SKILL) / "error.log", "a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n{text}")
        except OSError:
            pass
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, Manager):
                widget.statusBar().showMessage(f"오류가 있었습니다: {value} — error.log 에 적음", 30000)

    sys.excepthook = log_exception
    old_pid = code_update.arg_value(sys.argv, "--wait-pid")
    if old_pid and old_pid.isdigit():   # 새 판으로 다시 켠 것: 앞 판이 끝나길 기다림(ISSUE-084)
        code_update.wait_for_exit(int(old_pid))
    window = Manager()
    try:
        keep_alive.mark_started(keep_alive.marker_path())
        window._keep_alive_started = True
    except Exception as exc:
        diag_log.record_event("manager_marker_start_failed", component="manager", error_type=type(exc).__name__)
    geo = code_update.arg_value(sys.argv, "--geometry")
    if geo and len(geo.split(",")) == 4 and all(v.lstrip("-").isdigit() for v in geo.split(",")):
        window.setGeometry(*(int(v) for v in geo.split(",")))
    state = code_update.arg_value(sys.argv, "--window-state")
    if state:   # 다시 켠 창은 쓰던 창을 가리거나 앞으로 뺏지 않게
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    if state == "min":
        window.showMinimized()
    elif state == "max":
        window.showMaximized()
    elif state != "hidden":
        window.show()
    QTimer.singleShot(3000, window.start_dashboard_server)   # 현황판 서버는 늘 켜 둠(탭은 안 엶, ISSUE-073)
    mark_ok = taskbar_id.mark_window(int(window.winId()), __file__, data_dir(SKILL) / "app_icon.ico")
    confirm_signal(127, f"작업표시줄 독립 단추: use_own={own_ok} · mark={bool(mark_ok)} (눈으로: Python 묶임 없이 따로)")
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:  # pythonw 는 콘솔이 없어 오류가 안 보이므로 창과 파일로 남긴다
        import traceback
        diag_log.record_event("startup_exception", component="app", error_type=sys.exc_info()[0].__name__)
        log = data_dir(SKILL) / "error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        _user32.MessageBoxW(0, f"시작하지 못했습니다.\n\n{traceback.format_exc()[-800:]}\n\n기록: {log}",
                            "Chrome·Edge 프로필 매니저", 0x10)
        raise
