"""안 쓰는 프로그램을 보수적으로 찾아 정리한다 (ISSUE-271)."""
from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import json
import os
import re
import secrets
import socket
import sys
import time
import urllib.request
from urllib.parse import urlsplit
from dataclasses import dataclass, field
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

try:
    sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents
                                if (p / "_shared" / "skill_env.py").is_file())))
    from skill_env import data_dir
except (StopIteration, ImportError):
    data_dir = None


@dataclass
class Process:
    pid: int
    created: float
    name: str
    cmdline: str = ""
    ppid: int = 0
    mb: float = 0.0
    cpu: float = 0.0
    cpu_delta: float = 0.0
    window: bool = False
    connections: list[tuple[str, int, str]] = field(default_factory=list)
    description: str = ""


@dataclass
class Snapshot:
    processes: list[Process]
    taken: float = field(default_factory=time.time)
    error: str = ""


@dataclass
class Item:
    kind: str
    name: str
    pids: tuple[tuple[int, float], ...]
    mb: float
    hours: float
    why: str
    action: str
    ports: tuple[int, ...] = ()
    user_data: str = ""
    key: str = ""
    tool_always: bool = False


class Usage:
    def __init__(self, path: Path | None = None):
        base = data_dir("util-chrome-profiles") if path is None and data_dir else Path.home() / "Documents" / "my-skills-data" / "util-chrome-profiles"
        self.path = path or base / "app_usage.json"
        self.last: dict[str, float] = {}
        self.clock = 0.0
        self._last_note: float | None = None
        self.started: float | None = None
        self.saved_at: dict[str, float] = {}

    def note(self, exe: str, now: float, active: bool = True) -> None:
        key = Path(exe).name.casefold()
        if not key:
            return
        if self._last_note is not None and active:
            self.clock += min(30.0, max(0.0, float(now) - self._last_note))
        self.last[key] = self.clock
        self.saved_at[key] = time.time()
        self._last_note = float(now)
        self.started = self.clock

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        now = time.time()
        self.saved_at = {name: stamp for name, stamp in self.saved_at.items() if now - stamp <= 30 * 86400}
        if len(self.saved_at) > 300:
            self.saved_at = dict(sorted(self.saved_at.items(), key=lambda row: row[1])[-300:])
        self.last = {name: stamp for name, stamp in self.last.items() if name in self.saved_at}
        temporary.write_text(json.dumps({"clock": self.clock, "last": self.last,
                                         "saved_at": self.saved_at}, ensure_ascii=True), encoding="utf-8")
        os.replace(temporary, self.path)

    def seen(self, exe: str) -> float:
        key = Path(exe).name.casefold()
        if key not in self.last:
            self.last[key] = self.clock
        self.saved_at[key] = time.time()
        return self.last[key]

    def load(self) -> None:
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(obj, dict) or "clock" not in obj or
                    not isinstance(obj.get("last"), dict) or not isinstance(obj.get("saved_at"), dict)):
                raise ValueError("old usage format")
            self.clock = max(0.0, float(obj["clock"]))
            self.last = {str(k).casefold(): float(v) for k, v in obj["last"].items()}
            self.saved_at = {str(k).casefold(): float(v) for k, v in obj["saved_at"].items()}
        except (OSError, ValueError, TypeError, AttributeError):
            self.clock = 0.0
            self.last = {}
            self.saved_at = {}
        self._last_note = None
        self.started = None

    def foreground_exe(self) -> str | None:
        if sys.platform != "win32":
            return None
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return psutil.Process(pid.value).name() if psutil else None
        except Exception:
            return None


def _window_pids() -> set[int]:
    if sys.platform != "win32":
        return set()
    found: set[int] = set()
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    excluded = {"applicationframehost.exe", "textinputhost.exe", "startmenuexperiencehost.exe",
                "shellexperiencehost.exe", "searchhost.exe", "lockapp.exe", "systemsettings.exe",
                "phoneexperiencehost.exe"}

    def visit(hwnd: int, _arg: int) -> bool:
        if not _real_window(hwnd):
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            if psutil and psutil.Process(pid.value).name().casefold() in excluded:
                return True
        except Exception:
            return True
        if pid.value:
            found.add(pid.value)
        return True

    user32.EnumWindows(callback(visit), 0)
    return found


def _file_description(path: str) -> str:
    if sys.platform != "win32" or not path:
        return ""
    try:
        version = ctypes.windll.version
        ignored = ctypes.c_ulong(0)
        size = version.GetFileVersionInfoSizeW(path, ctypes.byref(ignored))
        if not size:
            return ""
        data = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(path, 0, size, data):
            return ""
        pointer = ctypes.c_void_p()
        length = ctypes.c_uint()
        if not version.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(pointer), ctypes.byref(length)):
            return ""
        translations = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ushort))
        for offset in range(0, length.value // 2, 2):
            language, codepage = translations[offset], translations[offset + 1]
            query = f"\\StringFileInfo\\{language:04x}{codepage:04x}\\FileDescription"
            if version.VerQueryValueW(data, query, ctypes.byref(pointer), ctypes.byref(length)) and pointer.value:
                return ctypes.wstring_at(pointer.value).strip()
    except Exception:
        return ""
    return ""


def _is_target_name(name: str) -> bool:
    stem = Path(name).stem.casefold()
    return stem in {"chrome", "msedge", "java", "python", "pythonw", "pytest"}


def read_snapshot(sample_sec: float = 2.0, target_pid: int | None = None, usage: Usage | None = None) -> Snapshot:
    """모든 프로세스는 이름만 훑고 필요한 것만 자세히 읽는다."""
    if psutil is None:
        return Snapshot([], error="psutil을 불러오지 못해 프로세스를 읽지 못했습니다.")
    windows = _window_pids()
    available: dict[int, tuple[object, str]] = {}
    if target_pid is not None:
        try:
            proc = psutil.Process(target_pid)
            available[proc.pid] = (proc, proc.name())
        except (psutil.Error, OSError, TypeError, ValueError):
            return Snapshot([])
    else:
        for proc in psutil.process_iter():
            try:
                available[proc.pid] = (proc, proc.name())
            except (psutil.Error, OSError, TypeError, ValueError):
                continue
    roots: set[int] = {target_pid} if target_pid is not None else set()
    cmdlines: dict[int, str] = {}
    if target_pid is not None:
        try:
            cmdlines[target_pid] = " ".join(available[target_pid][0].cmdline())
        except (psutil.Error, OSError):
            return Snapshot([])
    for pid, (proc, name) in available.items():
        if target_pid is not None:
            continue
        if pid not in windows and not _is_target_name(name):
            continue
        if pid in windows:
            roots.add(pid)
            if Path(name).stem.casefold() not in {"chrome", "msedge"}:
                continue
        try:
            cmdline = " ".join(proc.cmdline())
        except (psutil.Error, OSError):
            continue
        stem = Path(name).stem.casefold()
        if stem in {"chrome", "msedge"} and ("--type=" in cmdline.casefold() or
                                               _normal_user_data(cmdline, stem) or
                                               not all(_tool_args(cmdline))):
            continue
        if stem in {"python", "pythonw"} and not re.search(r"(?:^|\s)-m\s+pytest(?:\s|$)", cmdline, re.I):
            continue
        if stem == "java" and not re.search(r"org\.gradle|kotlin-daemon|KotlinCompileDaemon", cmdline, re.I):
            continue
        cmdlines[pid] = cmdline
        roots.add(pid)
    detail_pids = set(roots)
    memory_pids: set[int] = set()
    cpu_pids: set[int] = set()
    for pid in roots:
        proc = available[pid][0]
        try:
            children = proc.children(recursive=True)
            name_stem = Path(available[pid][1]).stem.casefold()
            seen_at = usage.last.get(available[pid][1].casefold()) if usage else None
            memory_needed = (target_pid is not None or
                             name_stem in {"chrome", "msedge", "java", "python", "pythonw", "pytest"} or
                             usage is None or
                              (pid in windows and seen_at is not None and usage.clock - seen_at >= 3600))
            if memory_needed:
                memory_pids.add(pid)
                memory_pids.update(child.pid for child in children)
            if pid not in windows and name_stem in {"java", "python", "pythonw", "pytest"}:
                cpu_pids.add(pid)
                cpu_pids.update(child.pid for child in children)
            for child in children:
                detail_pids.add(child.pid)
        except (psutil.Error, OSError):
            pass
    if target_pid is not None:
        try:
            target = available[target_pid][0]
            for child in target.children(recursive=True):
                try:
                    available[child.pid] = (child, child.name())
                    detail_pids.add(child.pid)
                except (psutil.Error, OSError):
                    continue
        except (psutil.Error, OSError):
            pass
    for pid in tuple(roots):
        entry = available.get(pid)
        if entry is None:
            continue
        proc = entry[0]
        seen = {pid}
        try:
            parent_pid = proc.ppid()
            while parent_pid and parent_pid not in seen:
                seen.add(parent_pid)
                parent = psutil.Process(parent_pid)
                available[parent_pid] = (parent, parent.name())
                detail_pids.add(parent_pid)
                parent_pid = parent.ppid()
        except (psutil.Error, OSError):
            pass

    def read_details(pids: set[int], include_cpu: bool) -> dict[int, Process]:
        result: dict[int, Process] = {}
        for pid in pids:
            entry = available.get(pid)
            if entry is None:
                continue
            proc, name = entry
            try:
                with proc.oneshot():
                    ppid = proc.ppid()
                    created = proc.create_time()
                    cmd = cmdlines.get(pid, "")
                    memory = 0.0
                    if pid in memory_pids:
                        info = proc.memory_info()
                        memory = getattr(info, "private", None) or info.rss
                    cpu = 0.0
                    if include_cpu and pid in cpu_pids:
                        times = proc.cpu_times()
                        cpu = times.user + times.system
                    description = ""
                    if pid in windows and sys.platform == "win32":
                        try:
                            description = _file_description(proc.exe())
                        except (psutil.Error, OSError):
                            pass
                    result[pid] = Process(pid, created, name, cmd, ppid, memory / 1048576,
                                          cpu, 0.0, pid in windows, [], description)
            except (psutil.Error, OSError, TypeError, ValueError):
                continue
        return result

    first = read_details(detail_pids, True)
    started = time.monotonic()
    time.sleep(max(0.0, sample_sec))
    second_cpu: dict[int, float] = {}
    for pid in cpu_pids:
        entry = available.get(pid)
        if entry is None:
            continue
        proc = entry[0]
        try:
            with proc.oneshot():
                times = proc.cpu_times()
                second_cpu[pid] = times.user + times.system
        except (psutil.Error, OSError, TypeError, ValueError):
            continue
    elapsed = time.monotonic() - started
    for pid, proc in first.items():
        current_cpu = second_cpu.get(pid)
        if pid in cpu_pids and current_cpu is not None and elapsed >= 1.0:
            proc.cpu_delta = max(0.0, current_cpu - proc.cpu)
            proc.cpu = current_cpu
        else:
            proc.cpu_delta = -1.0
    try:
        for conn in psutil.net_connections(kind="inet"):
            if conn.status != psutil.CONN_ESTABLISHED or not conn.laddr:
                continue
            if conn.pid in first and conn.pid != os.getpid():
                first[conn.pid].connections.append((conn.laddr.ip, int(conn.laddr.port), conn.status))
    except (psutil.Error, OSError):
        for proc in first.values():
            proc.connections.append(("?", 0, "UNKNOWN"))
    return Snapshot(list(first.values()))


_SAFE = {"onedrive", "googledrivefs", "kakaotalk", "code", "windowsterminal", "powershell", "pwsh", "cmd", "bash", "claude", "codex", "antigravity", "node", "explorer", "taskmgr", "services", "svchost", "nssm"}
_SYS = {"system", "system idle process", "registry", "smss", "csrss", "wininit", "winlogon", "lsass", "fontdrvhost", "dwm", "securityhealthservice", "ctfmon"}
_WINDOWLESS_SAFE = {"applicationframehost", "textinputhost", "startmenuexperiencehost", "shellexperiencehost", "searchhost", "lockapp", "systemsettings", "phoneexperiencehost"}


def _parent_map(procs: list[Process]) -> dict[int, Process]:
    return {p.pid: p for p in procs}


def _ours(p: Process, by_pid: dict[int, Process]) -> bool:
    pid = os.getpid()
    seen = {p.pid}
    current = p
    while True:
        if current.pid == pid:
            return True
        parent = by_pid.get(current.ppid)
        if parent is None or parent.pid in seen or parent.created > current.created:
            return False
        seen.add(parent.pid)
        current = parent


def _blocked(p: Process, by_pid: dict[int, Process], ours: set[int]) -> bool:
    exe = Path(p.name).stem.casefold()
    if exe in _SAFE or exe in _SYS or exe in _WINDOWLESS_SAFE or p.pid in ours or _ours(p, by_pid):
        return True
    if exe in {"chrome", "msedge"}:
        return ("--type=" in p.cmdline.casefold() or _normal_user_data(p.cmdline, exe) or
                not all(_tool_args(p.cmdline)))
    current = p
    seen = {p.pid}
    while current.ppid:
        parent = by_pid.get(current.ppid)
        if parent is None or parent.pid in seen or parent.created > current.created:
            break
        if Path(parent.name).stem.casefold() in {"services", "svchost", "nssm"}:
            return True
        seen.add(parent.pid)
        current = parent
    return False


def _tool_args(cmd: str) -> tuple[int | None, str | None]:
    port = re.search(r'--remote-debugging-port(?:=|\s+)(?:"?(\d+))', cmd, re.I)
    folder = re.search(r'--user-data-dir(?:=|\s+)(?:"([^"]+)"|(.+?)(?=\s+(?:--|about:|https?://|file:)|$))', cmd, re.I)
    value = (folder.group(1) or folder.group(2)).strip().strip('"') if folder else None
    return (int(port.group(1)) if port else None, value)


def _normal_user_data(cmd: str, exe: str) -> bool:
    _port_value, folder = _tool_args(cmd)
    if not folder:
        return False
    normalized = os.path.normcase(os.path.normpath(folder)).replace("/", "\\").rstrip("\\")
    normalized = re.sub(r"\\+", r"\\", normalized)
    suffix = "\\google\\chrome\\user data" if exe == "chrome" else "\\microsoft\\edge\\user data"
    return normalized.endswith(suffix) or normalized == suffix.lstrip("\\")


def _tabs(port: int) -> list[dict] | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
            value = json.loads(response.read().decode("utf-8"))
        return value if isinstance(value, list) else None
    except Exception:
        return None


def _port(p: Process) -> int | None:
    port, folder = _tool_args(p.cmdline)
    if port:
        return port
    if not folder:
        return None
    try:
        first_line = (Path(folder) / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0].strip()
        return int(first_line) if first_line.isdigit() else None
    except (OSError, IndexError):
        return None


def _item_key(p: Process, port: int | None = None) -> str:
    if port is None:
        port = _port(p)
    if port is None:
        return Path(p.name).name.casefold()
    _port_value, folder = _tool_args(p.cmdline)
    path = Path(folder or "")
    leaf = path.name.casefold()
    common = {"chrome_profile", "profile", "user data", "userdata", "chrome"}
    if leaf in common and path.parent.name:
        leaf = f"{path.parent.name.casefold()}\\{leaf}"
    return f"tool:{leaf or port}"


def load_prefs() -> dict[str, str]:
    base = data_dir("util-chrome-profiles") if data_dir else Path.home() / "Documents" / "my-skills-data" / "util-chrome-profiles"
    try:
        value = json.loads((base / "tidy_prefs.json").read_text(encoding="utf-8"))
        return {str(key): str(pref).casefold() for key, pref in value.items()
                if pref in {"always", "never"}} if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def set_pref(key: str, value: str) -> None:
    if value not in {"always", "never", ""}:
        raise ValueError("설정은 always, never, 빈 문자열만 가능합니다")
    base = data_dir("util-chrome-profiles") if data_dir else Path.home() / "Documents" / "my-skills-data" / "util-chrome-profiles"
    path = base / "tidy_prefs.json"
    prefs = load_prefs()
    if value:
        prefs[key] = value
    else:
        prefs.pop(key, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(prefs, ensure_ascii=True), encoding="utf-8")
    os.replace(temporary, path)


def _children(p: Process, by_pid: dict[int, Process]) -> list[Process]:
    found = [p]
    included = {p.pid}
    while True:
        next_items = [q for q in by_pid.values() if q.pid not in included and q.ppid in included
                      and q.created >= by_pid[q.ppid].created]
        if not next_items:
            return found
        for child in next_items:
            included.add(child.pid)
            found.append(child)


def _gradle_client(p: Process) -> bool:
    text = p.cmdline.casefold()
    return ("org.gradle.launcher.daemon" not in text and
            any(token in text for token in ("org.gradle.wrapper.gradlewrappermain", "gradle-wrapper.jar",
                                            "org.gradle.launcher.gradlemain")))


def _hours_label(hours: float) -> str:
    if hours > 24:
        days = max(1, int(hours // 24))
        return f"{days}일째"
    return f"{hours:.1f}시간"


def judge(snapshot: Snapshot, now: float, usage: Usage, prefs: dict[str, str], short: bool = False) -> list[Item]:
    processes = snapshot.processes
    by_pid = _parent_map(processes)
    ours = {os.getpid()}
    output: list[Item] = []
    for proc in processes:
        exe = Path(proc.name).name.casefold()
        stem = Path(exe).stem
        key = _item_key(proc)
        pref = prefs.get(key, prefs.get(exe, "")).casefold()
        if pref == "never" or _blocked(proc, by_pid, ours):
            continue
        age_hours = max(0.0, (now - proc.created) / 3600)
        kind = ""
        reason = ""
        action = "window"
        port = _port(proc)
        if stem in {"chrome", "msedge"}:
            if port is None or any(c[2] == "UNKNOWN" for c in proc.connections):
                continue
            tabs = _tabs(port)
            if tabs is None:
                continue
            pages = sum(1 for tab in tabs if tab.get("type") == "page")
            if any(c[1] == port and c[2] == "ESTABLISHED" for c in proc.connections):
                continue
            if pref == "always" and age_hours >= 2:
                kind, reason, action = "auto", f"늘 닫기로 설정 · {_hours_label(age_hours)}", "cdp"
            elif pages == 0 and age_hours >= 1 / 6:
                kind, reason, action = "auto", f"탭 없이 {_hours_label(age_hours)}", "cdp"
            elif pages and proc.window and age_hours >= 2:
                kind, reason, action = "ask", f"탭 {pages}개·연결 없이 {_hours_label(age_hours)}", "cdp"
            if kind:
                tool_always = pref == "always"
                if tool_always:
                    kind = "auto"
                label = _tool_label(proc, port)
                tree_mb = sum(child.mb for child in _children(proc, by_pid))
                output.append(Item(kind, label, ((proc.pid, proc.created),), tree_mb,
                                   age_hours, reason, action, (port,), _tool_args(proc.cmdline)[1] or "", key,
                                   tool_always))
            continue

        is_test = stem == "pytest" or (stem in {"python", "pythonw"} and re.search(r"(?:^|\s)-m\s+pytest(?:\s|$)", proc.cmdline, re.I))
        if stem in {"python", "pythonw"} and not is_test:
            continue
        descendants = _children(proc, by_pid)
        tree_cpu_known = all(item.cpu_delta >= 0 for item in descendants)
        tree_cpu = sum(item.cpu_delta for item in descendants)
        tree_mb = sum(item.mb for item in descendants)
        has_test_child = any(q.pid != proc.pid and (Path(q.name).stem == "pytest" or
                           re.search(r"(?:^|\s)-m\s+pytest(?:\s|$)|pytest\.exe", q.cmdline, re.I))
                             for q in descendants)
        gradle_running = any(_gradle_client(q) for q in processes)
        if is_test and age_hours >= 2 and tree_cpu_known and tree_cpu < .05 and not has_test_child:
            parent = by_pid.get(proc.ppid)
            if parent and parent.created <= proc.created:
                continue
            kind, reason, action = "auto", "부모 없이 2시간 넘게 CPU 변화 없음", "terminate"
        elif stem == "java" and re.search(r"org\.gradle\.launcher\.daemon|kotlin-daemon|KotlinCompileDaemon", proc.cmdline, re.I) and age_hours >= .5 and proc.cpu_delta >= 0 and proc.cpu_delta < .05 and not gradle_running:
            kind, reason, action = "auto", "빌드 데몬이 30분 넘게 CPU 변화 없음", "terminate"
        elif proc.window and stem != "java":
            seen_at = usage.seen(exe)
            idle = usage.clock - seen_at >= 4 * 3600
            front = (usage.foreground_exe() or "").casefold() == exe
            always_idle = usage.clock - seen_at >= 3600
            if pref != "always" and age_hours >= 4 and tree_mb > 150 and idle:
                kind = "ask"
                reason = "4시간 넘게 사용하지 않음"
            if pref == "always" and short and tree_mb > 150 and always_idle and not front:
                kind = "auto"
                reason = "늘 닫기로 설정 · 1시간 넘게 사용하지 않음"
        if kind and pref == "always" and not proc.window:
            kind = "auto"
        if kind:
            name = proc.description or ("남은 시험 프로그램" if is_test else "안드로이드 빌드 도구" if stem == "java" else Path(exe).stem)
            output.append(Item(kind, name, ((proc.pid, proc.created),), tree_mb,
                               age_hours, reason, action, key=key))
    return output


def _tool_label(proc: Process, port: int) -> str:
    folder = (_tool_args(proc.cmdline)[1] or "").casefold()
    if "musicclasshelper" in folder:
        return "음악 수업 도우미용 크롬"
    if "chrome-9222" in folder or port == 9222:
        return "업무포털용 크롬(9222)"
    if "chrome-ai-chat" in folder:
        return "웹 AI 부르기용 크롬"
    if "chrome-gemini" in folder or port == 9223:
        return "Gemini 웹 AI 부르기용 크롬"
    return f"도구가 쓰던 크롬({port})"


def _browser_close(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as response:
            value = json.loads(response.read().decode("utf-8"))
        ws_url = value.get("webSocketDebuggerUrl") if isinstance(value, dict) else None
    except Exception:
        return False
    if not ws_url:
        return False
    try:
        _websocket_send(ws_url, json.dumps({"id": 1, "method": "Browser.close"}))
        return True
    except (OSError, ValueError, TimeoutError):
        return False


def _websocket_send(url: str, message: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "ws" or not parsed.hostname:
        raise ValueError("지원하지 않는 CDP WebSocket 주소")
    port = parsed.port or 80
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
    expected = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()).decode("ascii")
    with socket.create_connection((parsed.hostname, port), timeout=3) as connection:
        connection.settimeout(3)
        request = (f"GET {path} HTTP/1.1\r\nHost: {parsed.hostname}:{port}\r\n"
                   f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                   "Sec-WebSocket-Version: 13\r\n\r\n")
        connection.sendall(request.encode("ascii"))
        response = bytearray()
        while b"\r\n\r\n" not in response and len(response) < 16384:
            part = connection.recv(4096)
            if not part:
                raise OSError("CDP WebSocket 응답이 끊겼습니다")
            response.extend(part)
        header = bytes(response).split(b"\r\n\r\n", 1)[0].decode("latin1")
        if not header.startswith("HTTP/1.1 101") or f"Sec-WebSocket-Accept: {expected}".casefold() not in header.casefold():
            raise OSError("CDP WebSocket 연결을 거절했습니다")
        payload = message.encode("utf-8")
        mask = secrets.token_bytes(4)
        length = len(payload)
        if length < 126:
            frame_header = bytes((0x81, 0x80 | length))
        elif length < 65536:
            frame_header = bytes((0x81, 0xFE)) + length.to_bytes(2, "big")
        else:
            frame_header = bytes((0x81, 0xFF)) + length.to_bytes(8, "big")
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        connection.sendall(frame_header + mask + masked)


def _same_and_safe(item: Item, snap: Snapshot, now: float, usage: Usage, prefs: dict[str, str], approved: bool = False) -> Process | None:
    candidates = {(proc.pid, proc.created): proc for proc in snap.processes}
    for identity in item.pids:
        proc = candidates.get(identity)
        if proc is None or (item.key and _item_key(proc) != item.key):
            continue
        if _blocked(proc, _parent_map(snap.processes), {os.getpid()}):
            return None
        if item.action == "cdp":
            port = _port(proc)
            tabs = _tabs(port) if port else None
            if port not in item.ports or tabs is None:
                return None
            if item.kind == "auto" and not item.tool_always and any(tab.get("type") == "page" for tab in tabs):
                return None
            if any(conn[2] == "UNKNOWN" or (conn[1] == port and conn[2] == "ESTABLISHED") for conn in proc.connections):
                return None
            return proc
        fresh = judge(snap, now, usage, prefs, short=item.kind == "auto" and prefs.get(item.key, "") == "always")
        if any(found.pids == item.pids and found.key == item.key and
               (found.kind == "auto" or (approved and item.kind == "ask" and found.kind == "ask")) for found in fresh):
            return proc
    return None


def close(item: Item, usage: Usage | None = None, prefs: dict[str, str] | None = None, approved: bool = False) -> tuple[bool, str]:
    usage = usage or Usage()
    prefs = prefs or {}
    if item.kind == "ask" and not approved:
        return False, "선택 확인이 없어 남김"
    if item.kind not in {"auto", "ask"}:
        return False, "닫을 수 없는 항목"
    process_key = item.key or (Path(item.name).name.casefold())
    if prefs.get(process_key, prefs.get(Path(process_key).stem, "")).casefold() == "never":
        return False, "never 설정이라 남김"
    target_pid = None
    if item.action != "terminate" and item.pids:
        target_pid = item.pids[0][0]
    snap = read_snapshot(2.0, target_pid=target_pid, usage=usage)
    fresh = _same_and_safe(item, snap, time.time(), usage, prefs, approved)
    if fresh is None:
        return False, "다시 확인한 정보가 달라 남김"
    if item.action == "cdp":
        if not _browser_close(item.ports[0]):
            return False, "CDP 닫기 요청 실패"
    elif item.action == "window":
        if sys.platform != "win32" or not fresh.window:
            return False, "창을 확인하지 못해 남김"
        handles = _window_handles_for_pid(fresh.pid)
        for hwnd in handles:
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
        if not handles:
            return False, "창을 확인하지 못해 남김"
    elif item.action == "terminate":
        try:
            psutil.Process(fresh.pid).terminate()
        except Exception:
            return False, "종료 요청 실패"
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            if not psutil or not psutil.pid_exists(fresh.pid) or abs(psutil.Process(fresh.pid).create_time() - fresh.created) > .01:
                return True, "종료 확인"
        except Exception:
            return True, "종료 확인"
        time.sleep(.2)
    return False, "10초 안에 사라지지 않음"


def _window_handles_for_pid(target_pid: int) -> set[int]:
    result: set[int] = set()
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def visit(hwnd: int, _arg: int) -> bool:
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == target_pid and _real_window(hwnd):
            result.add(hwnd)
        return True

    user32.EnumWindows(callback(visit), 0)
    return result


def _real_window(hwnd: int) -> bool:
    user32 = ctypes.windll.user32
    if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):
        return False
    title_length = user32.GetWindowTextLengthW(hwnd)
    if user32.GetWindowLongW(hwnd, -20) & 0x80 or title_length <= 0:
        return False
    title = ctypes.create_unicode_buffer(title_length + 1)
    user32.GetWindowTextW(hwnd, title, len(title))
    if not title.value.strip():
        return False
    cloaked = ctypes.c_int(0)
    return not (ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value)


def _display(items: list[Item]) -> None:
    for item in items:
        print(f"[{item.kind}] {item.key} · {item.name} · {item.mb:.0f}MB · {_hours_label(item.hours)} · {item.why}")
    if not items:
        print("정리할 항목 없음")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--close", action="store_true")
    parser.add_argument("--pick", action="append", default=[])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--short", action="store_true")
    args = parser.parse_args(argv)
    usage = Usage()
    usage.load()
    prefs = load_prefs()
    started = time.monotonic()
    snapshot = read_snapshot(usage=usage)
    items = judge(snapshot, time.time(), usage, prefs, short=args.short or bool(args.pick))
    closed: list[dict[str, object]] = []
    failed: list[dict[str, str]] = []
    if args.close or args.pick:
        selected = [item for item in items if (args.close and item.kind == "auto") or item.key in args.pick]
        for item in selected:
            ok, reason = close(item, usage, prefs, approved=item.key in args.pick)
            result = {"key": item.key, "name": item.name, "mb": round(item.mb, 1)}
            if ok:
                closed.append(result)
            else:
                failed.append({"key": item.key, "name": item.name, "why": reason})
    elapsed = time.monotonic() - started
    if args.json:
        value = {"items": [{"key": item.key, "kind": item.kind, "name": item.name,
                            "mb": round(item.mb, 1), "hours": round(item.hours, 2), "why": item.why}
                           for item in items], "windows": sorted({p.name.casefold() for p in snapshot.processes if p.window}),
                 "closed": closed, "failed": failed, "error": snapshot.error}
        print(json.dumps(value, ensure_ascii=True))
    else:
        _display(items)
        if snapshot.error:
            print(snapshot.error)
        if closed or failed:
            print(f"닫음 {len(closed)}개 · 실패 {len(failed)}개")
            for item in closed:
                print(f"닫음: {item['name']}")
            for item in failed:
                print(f"남김: {item['name']} — {item['why']}")
        print(f"걸린 시간: {elapsed:.2f}초")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
