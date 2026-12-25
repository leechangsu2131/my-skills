"""클로바 노트(웹)를 전용 크롬으로 다룬다 — 녹음 올리기, 받아쓰기 상태 보기, 받아쓴 글 가져오기.

- 전용 크롬 프로필: data_dir()/chrome_clova, 원격 디버깅 포트 9224(나이스·에듀파인 9222, 하이클래스 9223 과 안 겹침).
  네이버 로그인은 사람만 한다(`python collect.py clova-login`). 풀려 있으면 창만 띄우고 NeedLogin —
  아이디·비밀번호를 대신 넣던 코드는 계정이 잠겨 없앴다(ISSUE-016). 되살리지 않는다.
- 계정이 여럿이면(PERSONAL_KNOWLEDGE_INBOX__NAVER=1,2,3) 계정마다 프로필(chrome_clova_2 …)과 포트(PORTS)를 따로 쓴다 — 같은 포트면 앞 계정 크롬에 붙어 버린다.
- 데이터는 화면이 쓰는 clovanote-api.naver.com/v2 를 화면 안에서 fetch 로 부른다(쿠키 + 화면이 붙이는 note-* 머리말을 받아 씀).
- 올리기는 사람이 하듯: '새 노트' → '파일 첨부'를 실제 마우스 신호로 누르고, 파일 고르기 창을 가로채 파일을 넣는다
  (프로그램 클릭·숨은 입력 칸에 바로 넣기는 화면이 무시함 — 2026-12-06 확인).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "cdp_tab.py").is_file())))
import cdp_tab  # noqa: E402

PORT = 9224
PORTS = (9224, 9226, 9228, 9230)   # 계정 1, 2, 3, 4
HOME = "https://clovanote.naver.com/"
API = "https://clovanote-api.naver.com/v2/w/{ws}"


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


class Clova:
    def __init__(self, profile: Path, log=print, port: int = PORT):
        self.profile, self.log, self.port = profile, log, port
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
        if "nid.naver.com" in href or not m:
            raise NeedLogin(f"클로바 노트 전용 크롬에 네이버 로그인이 필요해요: python collect.py clova-login {PORTS.index(self.port) + 1 if self.port in PORTS else 1}")
        self.ws = m.group(1)
        self._grab_headers()
        return self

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
