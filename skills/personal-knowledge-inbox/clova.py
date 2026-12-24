"""클로바 노트(웹)를 전용 크롬으로 다룬다 — 녹음 올리기, 받아쓰기 상태 보기, 받아쓴 글 가져오기.

- 전용 크롬 프로필: data_dir()/chrome_clova, 원격 디버깅 포트 9224(나이스·에듀파인 9222, 하이클래스 9223 과 안 겹침).
  로그인이 풀려 있으면 중앙 .env 의 PERSONAL_KNOWLEDGE_INBOX__NAVER_ID·NAVER_PW 로 한 번 로그인해 본다(교사 요청 2026-12-22).
  사람처럼 글자를 하나씩 치고 '로그인 상태 유지'를 켠다. 자동입력 방지 문자·2단계 인증·틀린 비밀번호가 나오면 멈추고
  6시간 동안 다시 시도하지 않는다(거듭 틀리면 네이버가 막음 — util-ai-delegate 웹메일 로그인 경험). 비밀번호는 출력하지 않는다.
  키가 없으면 예전처럼 사람이 `python collect.py clova-login` 창에서 로그인.
- 계정이 여럿이면(NAVER_ID_2·NAVER_PW_2 …) 계정마다 프로필(chrome_clova_2 …)과 포트(PORTS)를 따로 쓴다 — 같은 포트면 앞 계정 크롬에 붙어 버린다.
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
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "cdp_tab.py").is_file())))
import cdp_tab  # noqa: E402

PORT = 9224
PORTS = (9224, 9226, 9228, 9230)   # 계정 1, 2, 3, 4
HOME = "https://clovanote.naver.com/"
API = "https://clovanote-api.naver.com/v2/w/{ws}"
LOGIN_URL = "https://nid.naver.com/nidlogin.login?mode=form&url=" + urllib.parse.quote(HOME, safe="")
RETRY_HOURS = 6   # 자동 로그인이 막히면 이만큼 쉬었다가 다시


class ClovaError(RuntimeError):
    pass


class NeedLogin(ClovaError):
    pass


def chrome_exe() -> str:
    for c in (os.environ.get("PERSONAL_KNOWLEDGE_INBOX__CHROME") or os.environ.get("CHROME", ""),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
        if c and Path(c).is_file():
            return c
    raise ClovaError("크롬을 못 찾았어요(.env PERSONAL_KNOWLEDGE_INBOX__CHROME 에 chrome.exe 경로).")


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
    KEEP = ("Page.fileChooserOpened", "Network.requestWillBeSent")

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


def login_problem(text: str) -> str:
    """로그인 화면 글 → 사람이 봐야 할 이유('' 이면 아직 모름)."""
    if "자동입력 방지" in text or "자동입력방지" in text:
        return "자동입력 방지 문자가 나옴"
    if "잘못 입력" in text or "일치하지 않" in text:
        return "아이디·비밀번호가 맞지 않음"
    if "2단계" in text or "새로운 기기" in text or "본인 확인" in text or "인증번호" in text:
        return "2단계 인증·본인 확인이 필요함"
    return ""


class Clova:
    def __init__(self, profile: Path, log=print, login: tuple[str, str] | None = None, port: int = PORT):
        self.profile, self.log, self.port = profile, log, port
        self.login = login if login and all(login) else None
        self.launched = None
        self.t: _Tab | None = None
        self.ws = ""
        self.headers: dict = {}

    # ── 열고 닫기 ──
    def open(self) -> "Clova":
        cdp_tab.CDP_HTTP = f"http://127.0.0.1:{self.port}"
        if not _up(self.port):
            self.profile.mkdir(parents=True, exist_ok=True)
            self.launched = subprocess.Popen([chrome_exe(), "--remote-debugging-address=127.0.0.1", f"--remote-debugging-port={self.port}",
                                              f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
                                              "--window-size=1280,1000", HOME])
            end = time.time() + 30
            while not _up(self.port):
                if time.time() > end:
                    raise ClovaError("전용 크롬이 뜨지 않았어요.")
                time.sleep(1)
        tabs = [t for t in cdp_tab.list_tabs() if "clovanote.naver.com" in t.get("url", "") or "nid.naver.com" in t.get("url", "")]
        self.t = _Tab(tabs[0]["id"]) if tabs else _Tab(cdp_tab.Tab.new(HOME, background=False).target_id)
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
        return self

    # ── 자동 로그인 ──
    def _fail_file(self) -> Path:
        return self.profile.parent / f"clova_login_fail{self.profile.name.removeprefix('chrome_clova')}.json"   # 계정마다 따로 쉼

    def _type(self, selector: str, value: str) -> None:
        self.t.js(f"document.querySelector({json.dumps(selector)}).focus()", await_promise=False)
        for ch in value:  # 사람처럼 한 글자씩(값을 한꺼번에 넣으면 자동입력 방지 문자가 잘 붙음)
            self.t.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": ch, "text": ch, "unmodifiedText": ch})
            self.t.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": ch})
            time.sleep(random.uniform(0.06, 0.18))

    def _auto_login(self, wait: float = 25) -> str:
        """.env 아이디·비밀번호로 한 번 로그인 → 로그인 뒤 주소. 막히면 NeedLogin(이유)."""
        fail = self._fail_file()
        try:
            last = json.loads(fail.read_text(encoding="utf-8"))
            if time.time() - last.get("at", 0) < RETRY_HOURS * 3600:
                raise NeedLogin(f"자동 로그인이 막혀 쉬는 중({last.get('why', '')}) — 사람이 python collect.py clova-login 창에서 로그인")
        except (OSError, ValueError):
            pass
        t = self.t
        t.call("Page.navigate", {"url": LOGIN_URL})
        t.wait_ready(extra=2)
        if not t.js("!!(document.querySelector('#id') && document.querySelector('#pw'))", await_promise=False):
            return self._login_failed("로그인 화면 모양이 바뀜(#id·#pw 없음)")
        self.log("  네이버 자동 로그인 중…")
        self._type("#id", self.login[0])
        self._type("#pw", self.login[1])
        t.js("(() => { const k = document.querySelector('#loginStay, #keep, input[name=nvlong]'); if (k && !k.checked) k.click(); })()",
             await_promise=False)
        xy = t.js("(() => { const b = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && (e.innerText.trim() === '로그인' || /^loginBtn/.test(e.id) || e.id === 'log.login'));"
                  " if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()",
                  await_promise=False)
        if not xy:
            return self._login_failed("로그인 단추를 못 찾음")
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
                fail.unlink(missing_ok=True)
                self.log("  네이버 자동 로그인 성공")
                t.wait_ready(extra=2)
                return href
            if "clovanote.naver.com" in href and "nid.naver.com" not in href:
                t.wait_ready(extra=3)
                href = t.js("location.href", await_promise=False) or ""
                if "/w/" in href:
                    fail.unlink(missing_ok=True)
                    return href
            why = login_problem(t.js("document.body ? document.body.innerText.slice(0, 3000) : ''", await_promise=False) or "")
            if why:
                return self._login_failed(why)
        return self._login_failed("로그인 뒤 화면이 넘어가지 않음")

    def _login_failed(self, why: str) -> str:
        self._fail_file().write_text(json.dumps({"at": time.time(), "why": why}, ensure_ascii=False), encoding="utf-8")
        raise NeedLogin(f"자동 로그인 실패: {why} — 사람이 python collect.py clova-login 창에서 로그인(6시간 동안 다시 안 함)")

    def close(self) -> None:
        if self.launched:  # 내가 띄운 크롬만 닫는다
            try:
                self.t.call("Browser.close", session=False, timeout=5)
            except Exception:  # noqa: BLE001
                self.launched.terminate()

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

    def upload(self, audio: Path, wait: float = 900) -> str:
        """녹음 하나를 새 노트로 올리고 받아쓰기를 시작시킨다 → 노트 id."""
        t = self.t
        t.goto(HOME, extra=3)
        if not self._click("새 노트"):
            raise ClovaError("'새 노트' 단추를 못 찾았어요(화면이 바뀌었을 수 있음).")
        t.pump(3)
        t.js("(() => { const d = document.querySelector('.MuiDialog-root'); if (d) { const b = d.querySelector('button'); if (b) b.click(); } })()",
             await_promise=False)  # 처음 한 번 뜨는 안내 창
        t.pump(1)
        t.events.clear()
        t.call("Network.enable")
        t.call("Page.setInterceptFileChooserDialog", {"enabled": True})
        try:
            if not self._click("파일 첨부"):
                raise ClovaError("'파일 첨부' 단추를 못 찾았어요(화면이 바뀌었을 수 있음).")
            end, chose, started = time.time() + wait, False, False
            while time.time() < end and not started:
                m = t.next_event()
                if not m:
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
