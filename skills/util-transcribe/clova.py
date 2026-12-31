"""클로바 노트(웹)를 전용 크롬으로 다룬다 — 녹음 올리기, 받아쓰기 상태 보기, 받아쓴 글 가져오기.

- 전용 크롬 프로필: data_dir()/chrome_clova, 원격 디버깅 포트 9224(나이스·에듀파인 9222, 하이클래스 9223 과 안 겹침).
  로그인이 풀려 있으면 중앙 .env 의 계정 모음 NAVER_1_ID·NAVER_1_PW 로 한 번 로그인해 본다(교사 요청 2026-12-22).
  사람처럼 글자를 하나씩 치고 '로그인 상태 유지'를 켠다. 계정이 잠기지 않게 횟수는 _shared/naver_login.py 가 묶는다
  (하루 2번, 막히면 24시간 쉼 — 웹메일 로그인·다른 PC 와 함께 셈, ISSUE-016). 비밀번호는 출력하지 않는다.
  키가 없으면 예전처럼 사람이 `python collect.py clova-login` 창에서 로그인.
- 계정이 여럿이면(PERSONAL_KNOWLEDGE_INBOX__NAVER=1,2,3) 계정마다 프로필(chrome_clova_2 …)과 포트(PORTS)를 따로 쓴다 — 같은 포트면 앞 계정 크롬에 붙어 버린다.
- 데이터는 화면이 쓰는 clovanote-api.naver.com/v2 를 화면 안에서 fetch 로 부른다(쿠키 + 화면이 붙이는 note-* 머리말을 받아 씀).
- 올리기는 사람이 하듯: '새 노트' → '파일 첨부'를 실제 마우스 신호로 누르고, 파일 고르기 창을 가로채 파일을 넣는다
  (프로그램 클릭·숨은 입력 칸에 바로 넣기는 화면이 무시함 — 2026-12-06 확인).
"""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "cdp_tab.py").is_file())))
import cdp_tab  # noqa: E402
import naver_login  # noqa: E402

PORT = 9224
PORTS = (9224, 9226, 9228, 9230)   # 계정 1, 2, 3, 4
HOME = "https://clovanote.naver.com/"
API = "https://clovanote-api.naver.com/v2/w/{ws}"
LOGIN_URL = "https://nid.naver.com/nidlogin.login?mode=form&url=" + urllib.parse.quote(HOME, safe="")


class ClovaError(RuntimeError):
    pass


class NeedLogin(ClovaError):
    pass


def _quiet_window():
    """창을 화면 안 가리고 다루는 도구(util-ai-delegate). 못 쓰는 PC 면 None — 예전처럼 창이 그냥 뜬다."""
    folder = str(Path(__file__).resolve().parents[1] / "util-ai-delegate")
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        import quiet_window
    except ImportError:
        return None
    return quiet_window if quiet_window.qv is not None else None


def _port_pid(port: int) -> int:
    try:
        rows = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=5).stdout.splitlines()
        for row in rows:
            cols = row.split()
            if len(cols) >= 5 and cols[0].upper() == "TCP" and cols[1].endswith(f":{port}") and cols[3].upper() == "LISTENING":
                return int(cols[4])
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return 0


def _window_pid(hwnd: int) -> int:
    try:
        import win32process
        return win32process.GetWindowThreadProcessId(hwnd)[1]
    except ImportError:
        return 0


def chrome_exe() -> str:
    for c in (os.environ.get("PERSONAL_KNOWLEDGE_INBOX__CHROME") or os.environ.get("CHROME", ""),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
        if c and Path(c).is_file():
            return c
    raise ClovaError("크롬을 못 찾았어요(.env PERSONAL_KNOWLEDGE_INBOX__CHROME 에 chrome.exe 경로).")


def chrome_launch_args(quiet) -> list[str]:
    """예약 실행은 처음부터 화면 밖에 두고, CDP 작업 중 가림으로 멈추지 않게 연다."""
    args = ["--window-size=1100,850", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"]
    if quiet:
        args.append("--window-position=-32000,-32000")
    return args


def reveal_window(quiet, hwnd: int) -> None:
    """로그인용 창을 주 화면의 작업 영역 안에 놓고 앞으로 보인다."""
    import win32api
    import win32con
    mon = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0), win32con.MONITOR_DEFAULTTOPRIMARY))
    left, top, right, bottom = mon["Work"]
    width, height = min(1100, right - left), min(850, bottom - top)
    quiet.win32gui.SetWindowPos(hwnd, 0, left + max(0, (right - left - width) // 2),
                                top + max(0, (bottom - top - height) // 2), width, height,
                                quiet.win32con.SWP_NOACTIVATE | quiet.win32con.SWP_NOZORDER)
    quiet.reveal(hwnd)


def _up(port: int = PORT) -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2)
        return True
    except OSError:
        return False


def block_lines(blocks: list[dict]) -> list[str]:
    """받아쓴 글 조각 → '[분:초] 참석자 N: 글' 줄."""
    out = []
    for b in blocks:
        text = (b.get("text") or "").strip()
        if not text:
            continue
        sec = int(b.get("start") or 0) // 1000
        stamp = f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"
        who = (b.get("sttLabel") or b.get("speakerId") or "").strip()
        out.append(f"[{stamp}] 참석자 {who}: {text}" if who else f"[{stamp}] {text}")
    return out


def kst_day(utc: str) -> str:
    """'2027-01-07T15:00:00.000Z' → '2027-01-08'(한국 날짜)."""
    try:
        return (datetime.fromisoformat(utc[:19]) + timedelta(hours=9)).strftime("%Y-%m-%d")
    except ValueError:
        return ""


class _Tab(cdp_tab.Tab):
    """cdp_tab.Tab 은 응답을 기다리는 동안 온 이벤트를 버린다 → 필요한 것은 모아 둔다."""
    KEEP = ("Page.fileChooserOpened", "Network.requestWillBeSent", "Network.responseReceived", "Network.loadingFailed")

    def __init__(self, *a, **kw):
        self.events: list[dict] = []
        super().__init__(*a, **kw)

    def _handle_event(self, m: dict) -> bool:
        if m.get("method") in self.KEEP:
            self.events.append(m)
        return super()._handle_event(m)

    def next_event(self, timeout: float = 1.0) -> dict | None:
        if self.events:
            return self.events.pop(0)
        try:
            m = json.loads(self.ws.recv(timeout=timeout))
        except TimeoutError:
            return None
        if m.get("method") == "Page.javascriptDialogOpening":
            super()._handle_event(m)
            return None
        return m


class Clova:
    def __init__(self, profile: Path, log=print, login: tuple[str, str] | None = None, port: int = PORT):
        self.profile, self.log, self.port = profile, log, port
        self.login = login if login and all(login) else None
        self.launched = None
        self.t: _Tab | None = None
        self.ws = ""
        self.headers: dict = {}
        self._window_guard_stop: threading.Event | None = None
        self._window_guard_thread: threading.Thread | None = None

    # ── 열고 닫기 ──
    def open(self) -> "Clova":
        cdp_tab.CDP_HTTP = f"http://127.0.0.1:{self.port}"
        quiet = _quiet_window()
        if not _up(self.port):
            self._clear_crashed_profile_marker()
            self.profile.mkdir(parents=True, exist_ok=True)
            caught = quiet.catch(lambda h: bool(self.launched and _window_pid(h) == self.launched.pid), 30) if quiet else None
            args = [chrome_exe(), "--remote-debugging-address=127.0.0.1", f"--remote-debugging-port={self.port}",
                    f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
                    *chrome_launch_args(quiet)]
            self.launched = subprocess.Popen([*args, HOME])
            if quiet:
                self._window_guard_stop = threading.Event()
                self._window_guard_thread = threading.Thread(
                    target=self._watch_process_windows,
                    args=(quiet, self.launched.pid, self._window_guard_stop), daemon=True,
                )
                self._window_guard_thread.start()
            end = time.time() + 30
            while not _up(self.port):
                if time.time() > end:
                    raise ClovaError("전용 크롬이 뜨지 않았어요.")
                time.sleep(1)
            hwnd = self._hwnd(quiet) if quiet else 0
            if hwnd:
                quiet.win32gui.SetWindowPos(hwnd, 0, -32000, -32000, 1100, 850,
                                            quiet.win32con.SWP_NOACTIVATE | quiet.win32con.SWP_NOZORDER)
            if caught:
                caught.wait(2)
            self._hide_process_windows(quiet)
        tabs = [t for t in cdp_tab.list_tabs() if "clovanote.naver.com" in t.get("url", "") or "nid.naver.com" in t.get("url", "")]
        tab_id = tabs[0]["id"] if tabs else cdp_tab.Tab.new(HOME).target_id
        hwnd = self._hwnd(quiet) if quiet else 0
        if hwnd:
            quiet.win32gui.SetWindowPos(hwnd, 0, -32000, -32000, 1100, 850,
                                        quiet.win32con.SWP_NOACTIVATE | quiet.win32con.SWP_NOZORDER)
        try:
            self.t = _Tab(tab_id, attach_timeout=6)
        except TimeoutError:   # 다른 탭 뒤에서 잠든 탭
            self._wake(tab_id, quiet, hwnd)
            self.t = _Tab(tab_id)
        self.t.call("Page.navigate", {"url": HOME})
        self.t.wait_ready(extra=3)
        href = self.t.js("location.href", await_promise=False) or ""
        m = re.search(r"/w/([^/?#]+)", href)
        if ("nid.naver.com" in href or not m) and self.login:
            href = self._auto_login()
            m = re.search(r"/w/([^/?#]+)", href)
        if "nid.naver.com" in href or not m:
            raise NeedLogin("클로바 노트 전용 크롬에 네이버 로그인이 필요해요: python collect.py clova-login")
        self.ws = m.group(1)
        self._grab_headers()
        self._hide_process_windows(quiet)
        return self

    def _hide_process_windows(self, quiet, pid: int | None = None) -> None:
        """초기화 중 Chrome 이 만드는 소유 팝업도 화면 밖에 둔다."""
        pid = pid or (self.launched.pid if self.launched else 0)
        if not quiet or not pid:
            return

        def move(hwnd, _):
            try:
                if not quiet.win32gui.IsWindowVisible(hwnd) or _window_pid(hwnd) != pid:
                    return
                left, top, right, bottom = quiet.win32gui.GetWindowRect(hwnd)
                quiet.win32gui.SetWindowPos(
                    hwnd, 0, -32000, -32000, right - left, bottom - top,
                    quiet.win32con.SWP_NOACTIVATE | quiet.win32con.SWP_NOZORDER,
                )
            except Exception:  # noqa: BLE001 — 창이 사라지는 순간일 수 있음
                pass

        quiet.win32gui.EnumWindows(move, None)

    def _clear_crashed_profile_marker(self) -> None:
        """전용 프로필의 이전 강제 종료 표시가 복원 팝업을 띄우지 않게 한다."""
        prefs = self.profile / "Default" / "Preferences"
        if not prefs.is_file():
            return
        try:
            data = json.loads(prefs.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        profile = data.get("profile")
        if not isinstance(profile, dict) or profile.get("exit_type") != "Crashed":
            return
        profile["exit_type"] = "Normal"
        temp = prefs.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temp.replace(prefs)
        except OSError:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

    def _watch_process_windows(self, quiet, pid: int, stop: threading.Event) -> None:
        """Chrome 시작 중 늦게 생기는 소유 창도 화면 밖에 둔다."""
        end = time.monotonic() + 30
        while not stop.is_set() and time.monotonic() < end:
            self._hide_process_windows(quiet, pid)
            time.sleep(0.005)

    def _stop_window_guard(self) -> None:
        if self._window_guard_stop:
            self._window_guard_stop.set()
        if self._window_guard_thread and self._window_guard_thread is not threading.current_thread():
            self._window_guard_thread.join(timeout=0.5)

    def _hwnd(self, quiet) -> int:
        """이 전용 크롬의 창(못 찾으면 0)."""
        pid = self.launched.pid if self.launched else _port_pid(self.port)
        return next((h for h in quiet._chrome_hwnds() if pid and _window_pid(h) == pid), 0)

    def _wake(self, tab_id: str, quiet, hwnd: int) -> None:
        """잠든 탭을 깨운다. 그때 창이 앞으로 나오면 바로 쓰던 창으로 되돌린다."""
        before = quiet.win32gui.GetForegroundWindow() if quiet else 0
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/activate/{tab_id}", timeout=5).read()
        except OSError:
            pass
        if not hwnd or before == hwnd:   # 사람이 이 창을 쓰는 중이면 그대로 둔다
            return
        for _ in range(25):   # 조금 늦게 앞으로 나오기도 한다
            if before and quiet.win32gui.GetForegroundWindow() == hwnd:
                quiet.bring_front(before)
            time.sleep(0.02)
        quiet.draw(hwnd)

    def reveal(self) -> None:
        """사람이 로그인할 창을 앞으로."""
        self._stop_window_guard()
        quiet = _quiet_window()
        hwnd = self._hwnd(quiet) if quiet else 0
        if hwnd:
            reveal_window(quiet, hwnd)

    # ── 자동 로그인 ──
    def _type(self, selector: str, value: str) -> None:
        self.t.js(f"document.querySelector({json.dumps(selector)}).focus()", await_promise=False)
        for ch in value:  # 사람처럼 한 글자씩(값을 한꺼번에 넣으면 자동입력 방지 문자가 잘 붙음)
            self.t.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": ch, "text": ch, "unmodifiedText": ch})
            self.t.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": ch})
            time.sleep(random.uniform(0.06, 0.18))

    def _auto_login(self, wait: float = 25) -> str:
        """.env 아이디·비밀번호로 한 번 로그인 → 로그인 뒤 주소. 막히면 NeedLogin(이유)."""
        rest = naver_login.blocked(*self.login)
        if rest:
            raise NeedLogin(f"자동 로그인을 쉬는 중: {rest}. 급하면 사람이 python collect.py clova-login 창에서 로그인")
        t = self.t
        t.call("Page.navigate", {"url": LOGIN_URL})
        t.wait_ready(extra=2)
        if not t.js("!!(document.querySelector('#id') && document.querySelector('#pw'))", await_promise=False):
            raise NeedLogin("로그인 화면 모양이 바뀜(#id·#pw 없음)")   # 누르기 전이라 횟수에 안 넣음
        self.log("  네이버 자동 로그인 중…")
        self._type("#id", self.login[0])
        self._type("#pw", self.login[1])
        t.js("(() => { const k = document.querySelector('#loginStay, #keep, input[name=nvlong]'); if (k && !k.checked) k.click(); })()",
             await_promise=False)
        xy = t.js("(() => { const b = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && (e.innerText.trim() === '로그인' || /^loginBtn/.test(e.id) || e.id === 'log.login'));"
                  " if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()",
                  await_promise=False)
        if not xy:
            raise NeedLogin("로그인 단추를 못 찾음")
        naver_login.start(*self.login)
        for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
            t.call("Input.dispatchMouseEvent", {"type": typ, "x": xy[0], "y": xy[1], "button": "left", "clickCount": 1})
        end = time.time() + wait
        while time.time() < end:
            time.sleep(1.5)
            try:
                href = t.js("location.href", await_promise=False) or ""
            except Exception:  # noqa: BLE001 — 화면이 넘어가는 중
                continue
            if "clovanote.naver.com/w/" in href:
                naver_login.finish(*self.login, ok=True)
                self.log("  네이버 자동 로그인 성공")
                t.wait_ready(extra=2)
                return href
            if "clovanote.naver.com" in href and "nid.naver.com" not in href:
                t.wait_ready(extra=3)
                href = t.js("location.href", await_promise=False) or ""
                if "/w/" in href:
                    naver_login.finish(*self.login, ok=True)
                    return href
            why = naver_login.problem(t.js("document.body ? document.body.innerText.slice(0, 3000) : ''", await_promise=False) or "")
            if why:
                return self._login_failed(why)
        return self._login_failed("로그인 뒤 화면이 넘어가지 않음")

    def _login_failed(self, why: str) -> str:
        naver_login.finish(*self.login, ok=False, why=why)
        raise NeedLogin(f"자동 로그인 실패: {why} — 사람이 python collect.py clova-login 창에서 로그인(저절로는 24시간 쉼)")

    def close(self) -> None:
        self._stop_window_guard()
        if self.launched:  # 내가 띄운 크롬만 닫는다
            try:
                self.t.call("Browser.close", session=False, timeout=5)
            except Exception:  # noqa: BLE001
                self.launched.terminate()
        elif quiet := _quiet_window():   # 붙어 쓴 창은 원래 모양으로
            quiet.restore_all()

    def _grab_headers(self) -> None:
        """화면이 API 에 붙이는 note-* 머리말(세션·기기 id)을 한 번 받아 둔다."""
        t = self.t
        t.events.clear()
        t.call("Network.enable")
        t.call("Page.reload")
        end = time.time() + 20
        while time.time() < end and not self.headers:
            m = t.next_event()
            if m and m.get("method") == "Network.requestWillBeSent":
                h = m["params"]["request"]["headers"]
                if "note-session-id" in h:
                    self.headers = {k: v for k, v in h.items() if k.lower().startswith("note-")}
        t.call("Network.disable")
        if not self.headers:
            raise ClovaError("클로바 노트 화면 머리말을 못 받았어요(화면이 바뀌었을 수 있음).")

    # ── API ──
    def get(self, path: str) -> dict:
        url = API.format(ws=self.ws) + path
        r = self.t.js(f"fetch({json.dumps(url)}, {{credentials: 'include', headers: {json.dumps(self.headers)}}}).then(r => r.json())")
        if not isinstance(r, dict) or "contents" not in r:
            raise ClovaError(f"API 응답 이상: {str(r)[:120]}")
        return r["contents"]

    def recent_notes(self) -> list[dict]:
        return self.get("/home/notes").get("homeRecentNoteList") or []

    def remaining(self) -> tuple[float, str]:
        """(이번 달 남은 받아쓰기 분, 다시 채워지는 날) — 화면 왼쪽 '잔여 변환 시간'과 같은 값(API 는 초)."""
        q = self.get("/workspace/user-info/quota/recognition")
        return sum(r.get("remain") or 0 for r in q.get("recognition") or []) / 60, kst_day(q.get("refreshDate") or "")

    def note(self, note_id: str) -> dict:
        return self.get(f"/notes/{note_id}")

    def status(self, info: dict) -> str:
        """DONE | FAIL | 진행 중 상태 글."""
        rec = (info.get("recognitionStatus") or {}).get("status", "")
        if rec == "DONE":
            return "DONE"
        if rec in ("FAIL", "ERROR") or info.get("noteStatus") in ("FAIL", "ERROR"):
            return "FAIL"
        return rec or info.get("noteStatus") or "?"

    def transcript(self, note_id: str) -> tuple[str, str]:
        """(상태, 받아쓴 글). 상태가 DONE 일 때만 글이 있다."""
        d = self.note(note_id)
        info = d.get("noteInfo") or {}
        st = self.status(info)
        if st != "DONE":
            return st, ""
        lines = block_lines((d.get("script") or {}).get("blockList") or [])
        head = [f"# {info.get('noteName', '')}", f"녹음 시각: {info.get('audioStartDate', '')} · 길이: {round((info.get('audioDuration') or 0) / 60000)}분", ""]
        return "DONE", "\n".join(head + lines) + "\n"

    # ── 올리기 ──
    def _click(self, text: str) -> bool:
        xy = self.t.js("(() => { const b = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === %s);"
                       " if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()"
                       % json.dumps(text), await_promise=False)
        if not xy:
            return False
        for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.t.call("Input.dispatchMouseEvent", {"type": typ, "x": xy[0], "y": xy[1], "button": "left", "clickCount": 1})
        return True

    def _button_present(self, text: str) -> bool:
        return bool(self.t.js("(() => { const b = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === %s);"
                              " return !!(b && b.getClientRects().length && !b.disabled); })()"
                              % json.dumps(text), await_promise=False))

    def upload(self, audio: Path, wait: float = 900) -> str:
        """녹음 하나를 새 노트로 올리고 받아쓰기를 시작시킨다 → 노트 id."""
        t = self.t
        t.goto(HOME, extra=3)
        ready_until = time.time() + 15
        while time.time() < ready_until and not self._button_present("새 노트"):
            t.pump(0.25)
        if not self._button_present("새 노트"):
            raise ClovaError("홈 화면은 열렸지만 '새 노트' 단추가 나타나지 않았어요(화면이 준비되지 않음).")
        tabs_before = ({tab.get("id") for tab in cdp_tab.list_tabs()} if hasattr(t, "target_id") else None)
        t.events.clear()
        t.call("Network.enable")
        t.js("window.__clovaNewNoteClickCount = 0; window.__clovaNewNoteClickProbe = e => {"
             "if ((e.target.closest('button')?.innerText || '').trim() === '새 노트') window.__clovaNewNoteClickCount++; };"
             "document.addEventListener('click', window.__clovaNewNoteClickProbe, true)", await_promise=False)
        if not self._click("새 노트"):
            t.js("document.removeEventListener('click', window.__clovaNewNoteClickProbe, true)", await_promise=False)
            t.call("Network.disable")
            raise ClovaError("'새 노트' 단추를 확인한 뒤 누르려 했지만 사라졌어요(화면이 바뀜).")
        attach_until = time.time() + 8
        while time.time() < attach_until and not self._button_present("파일 첨부"):
            t.pump(0.25)
        click_events = t.js("window.__clovaNewNoteClickCount || 0", await_promise=False)
        t.js("document.removeEventListener('click', window.__clovaNewNoteClickProbe, true)", await_promise=False)
        if not self._button_present("파일 첨부"):
            href = t.js("location.pathname", await_promise=False) or "주소 확인 실패"
            try:
                tabs_after = {tab.get("id") for tab in cdp_tab.list_tabs()} if tabs_before is not None else None
                new_tabs = len(tabs_after - tabs_before) if tabs_after is not None else "확인 안 함"
            except Exception:  # noqa: BLE001 — 실패한 탭 조회도 오류에 남긴다
                new_tabs = "확인 실패"
            requests = [event.get("params", {}) for event in t.events
                        if event.get("method") == "Network.requestWillBeSent"]
            action_requests = [event for event in requests
                               if not event.get("request", {}).get("url", "").split("?")[0].endswith("/home/notes")]
            request_ids = {event.get("requestId") for event in action_requests}
            statuses = [str(event.get("response", {}).get("status")) for event in t.events
                        if event.get("method") == "Network.responseReceived"
                        and event.get("params", {}).get("requestId") in request_ids]
            failures = [event.get("params", {}).get("errorText", "") for event in t.events
                        if event.get("method") == "Network.loadingFailed"
                        and event.get("params", {}).get("requestId") in request_ids]
            t.call("Network.disable")
            request_detail = (f"DOM 클릭 이벤트 {click_events}건, 새 기능 요청 {len(action_requests)}건, "
                              f"응답 상태 {','.join(statuses) or '없음'}, "
                              f"실패 {','.join(failures) or '없음'}")
            raise ClovaError(f"'새 노트'를 눌렀지만 '파일 첨부'가 나타나지 않았어요(주소 {href}, 새 탭 {new_tabs}개; {request_detail}).")
        dialog = t.js("(() => [...document.querySelectorAll('.MuiDialog-root,[role=dialog]')]"
                       ".filter(d => d.getClientRects().length).map(d => (d.innerText || '').trim()).filter(Boolean).join('\\n'))()",
                      await_promise=False) or ""
        if dialog:
            t.call("Network.disable")
            raise ClovaError(f"클로바 안내 창이 떠 있어 멈췄어요(단추는 누르지 않음): {dialog[:250]}")
        t.events.clear()
        t.call("Page.setInterceptFileChooserDialog", {"enabled": True})
        try:
            if not self._click("파일 첨부"):
                raise ClovaError("'파일 첨부' 단추를 못 찾았어요(화면이 바뀌었을 수 있음).")
            before = self._upload_visible_lines()
            end, chose, started = time.time() + wait, False, False
            while time.time() < end:
                m = t.next_event()
                if not m:
                    if chose:
                        message = "" if started else self._upload_error_text(before)
                        if message:
                            raise ClovaError(message[:300])
                        href = t.js("location.href", await_promise=False) or ""
                        if started and re.search(r"note-detail/([^/?#]+)", href):
                            break
                    if not chose and time.time() > end - wait + 15:
                        raise ClovaError("파일 고르기 창이 열리지 않았어요.")
                    continue
                if m.get("method") == "Page.fileChooserOpened" and not chose:
                    t.call("DOM.setFileInputFiles", {"backendNodeId": m["params"]["backendNodeId"], "files": [str(audio)]})
                    chose = True
                elif m.get("method") == "Network.requestWillBeSent":
                    r = m["params"]["request"]
                    if r["method"] == "POST" and r["url"].split("?")[0].endswith("/recognition"):
                        started = True
        finally:
            t.call("Page.setInterceptFileChooserDialog", {"enabled": False})
            t.call("Network.disable")
        href = t.js("location.href", await_promise=False) or ""
        m = re.search(r"note-detail/([^/?#]+)", href)
        if not started or not m:
            raise ClovaError("올리기가 끝나지 않았어요(시간 초과 또는 화면 변화).")
        return m.group(1)

    def _upload_visible_lines(self) -> list[str]:
        """업로드 전 화면에서 보이는 줄을 기록하되 노트 목록은 제외한다."""
        script = """(() => {
          const visible = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
          const excluded = [...document.querySelectorAll('nav, aside, [role=list], [role=tree], [class*=note-list], [class*=NoteList], [class*=sidebar]')]
            .filter(visible);
          for (const a of document.querySelectorAll('a[href*="note-detail/"]')) {
            let row = a;
            for (let i = 0; i < 3 && row && row !== document.body; i++, row = row.parentElement) excluded.push(row);
          }
          const insideExcluded = e => excluded.some(x => x === e || x.contains(e));
          const out = [], walker = document.createTreeWalker(document.body || document, NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) {
            const node = walker.currentNode, parent = node.parentElement;
            if (!parent || insideExcluded(parent) || !visible(parent)) continue;
            const line = (node.nodeValue || '').trim();
            if (line) out.push(line);
          }
          return out;
        })()"""
        text = self.t.js(script, await_promise=False) or ""
        if isinstance(text, list):
            return list(dict.fromkeys(str(part).strip() for part in text if str(part).strip()))
        return list(dict.fromkeys(part.strip() for part in str(text).splitlines() if part.strip()))

    def _upload_error_text(self, before: list[str] | None = None) -> str:
        """고른 뒤 새로 나타난 알림·거절 줄만 그대로 반환한다."""
        lines = self._upload_visible_lines()
        old = set(before or [])
        alerts = self.t.js("(() => { const hidden = [...document.querySelectorAll('nav, aside, [role=list], [role=tree], [class*=note-list], [class*=NoteList], [class*=sidebar]')]; for (const a of document.querySelectorAll('a[href*=\"note-detail/\"]')) { let row = a; for (let i = 0; i < 3 && row && row !== document.body; i++, row = row.parentElement) hidden.push(row); } return [...document.querySelectorAll('[role=alert], [role=status], .MuiSnackbar-root, [class*=toast]')].filter(e => (e.offsetWidth || e.offsetHeight || e.getClientRects().length) && !hidden.some(x => x === e || x.contains(e))).map(e => (e.innerText || e.textContent || '').trim()).filter(Boolean).join('\\n'); })()", await_promise=False) or ""
        candidates = list(dict.fromkeys([*(s.strip() for s in str(alerts).splitlines() if s.strip() and s.strip() not in old), *(line for line in lines if line not in old)]))
        for line in candidates:
            if line and any(word in line for word in
                    ("지원하지", "업로드할 수", "파일 크기", "파일 길이", "파일 형식", "오류", "실패", "제한")):
                return line
        return ""
