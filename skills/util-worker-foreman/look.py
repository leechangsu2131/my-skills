"""대리 확인(ISSUE-008): 9222 Chrome 의 '내 탭' 하나에서 화면을 태블릿·휴대폰 크기로 흉내 내 열고,
필요하면 교사 구글 로그인을 누르고, 화면 사진·글·오류를 남긴다 — 선생님의 '실기기 확인 ⏳'을 작업반장이 대신 본다.

- 9222 Chrome 은 선생님 Chrome(기본 폴더)과 따로인 폴더라(Chrome 136+ 는 기본 폴더 원격 조종을 막음) 구글 로그인을 한 번 해 둬야 한다.
- 남의 탭(나이스·에듀파인)은 건드리지 않는다 — 탭 id 를 data_dir/look_tab.txt 에 두고 그 탭만(docs/knowhow/neis.md §1).
- 쓰기 단추(제출·삭제·보내기 …)는 --write 없이는 안 누른다. 쓰기 확인은 시험 표시를 붙이고 바로 지운다(교사 결정 2026-12-10).
- 화면 글·사진에는 학생 이름이 보일 수 있다 — 사진은 data_dir 에만, 보고에는 옮겨 적지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from quiet_window import quiet_windows

CDP_HTTP = "http://127.0.0.1:9222"

# 기기 흉내: (가로, 세로, 화면 배율, 모바일, 사용자 에이전트)
DEVICES = {
    "tablet": (800, 1280, 2, True,
               "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"),
    "phone": (390, 844, 3, True,
              "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"),
    "desktop": (1366, 900, 1, False, ""),
}
# 누르면 서버·학생 화면이 바뀌는 단추 낱말('배포 관리' 같은 제목은 걸리지 않게 하는 말로)
WRITE_WORDS = ("제출", "삭제", "지우기", "보내기", "배포하기", "저장", "승인", "반려", "거절", "공개하기", "출력 완료",
               "올리기", "알리기", "수업방 열기", "시작")
# 진짜 학생 화면을 바로 바꾸는 단추 — --write 로도 안 누름(시험 기간 공개 스위치 등, ISSUE-009)
NEVER_WORDS = ("미배포", "시험 배포", "완전 배포", "배포하기", "공개", "수업방 열기", "수업방 닫기", "알리기", "공지")
STUDENT_REPORT_BTNS = ("선생님께 알리기", "문제 알리기")
TEACHER_LOGIN = "Google로 교사 로그인"
TEACHER_ACCOUNT = "0828"   # 어느 PC 든 교사 로그인은 이 계정 — 구글 계정이 여럿이면 고르기 화면에서 고름(ISSUE-060)
TEACHER_LOGINS = (TEACHER_LOGIN, "구글 교사 로그인")


def is_never(label: str, student: bool = False) -> bool:
    for w in NEVER_WORDS:
        if w in label:
            if w == "알리기" and student and any(ok in label for ok in STUDENT_REPORT_BTNS):
                continue
            return True
    return False

# 페이지 시작 때 심는 오류 모음 — cdp_tab 은 이벤트를 버리므로 페이지 안에 모아 둔다
CATCH_ERRORS = """(() => { if (window.__lookErr) return; window.__lookErr = [];
  const add = (k, m) => window.__lookErr.length < 20 && window.__lookErr.push(k + ': ' + String(m).slice(0, 200));
  addEventListener('error', e => { const el = e.target && e.target.tagName ? e.target : null;
    add(el ? '파일 못 읽음' : '오류', el ? el.tagName.toLowerCase() + ' ' + (el.currentSrc || el.src || el.href || '(주소 없음)') : (e.message || e)); }, true);
  addEventListener('unhandledrejection', e => add('약속 실패', e.reason && (e.reason.message || e.reason)));
  const ce = console.error.bind(console); console.error = (...a) => { add('콘솔', a.join(' ')); ce(...a); };
})();"""


class NoChrome(RuntimeError):
    pass


def chrome_up(http: str = CDP_HTTP) -> bool:
    try:
        urllib.request.urlopen(http + "/json/version", timeout=3).read()
        return True
    except OSError:
        return False


def start_9222(timeout: float = 20.0) -> bool:
    """꺼진 9222 Chrome 을 정해 둔 폴더로 켠다(ISSUE-020) — 켜졌으면 True.
    ISSUE-011 의 실패는 '이미 켜진 같은 폴더 Chrome 에 넘기기'였고, 꺼져 있을 때 새로 켜는 것은 넘길 상대가 없어 다르다.
    셸이 끝나도 살아 있게 따로 떼어 띄운다. 이미 떠 있으면 아무것도 안 한다(같은 9222 를 두 Chrome 이 잡지 않게 — knowhow/neis.md §1)."""
    if chrome_up():
        return True
    udd = Path(os.environ.get("LOCALAPPDATA", "")) / "my-skills" / "chrome-9222"
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    made: list = []
    with quiet_windows(lambda: getattr(made[0], "pid", 0) if made else 0):   # 선생님 화면 뒤에서(ISSUE-062)
        try:
            made.append(subprocess.Popen([str(CHROME_EXE), "--remote-debugging-port=9222", f"--user-data-dir={udd}",
                                          "--profile-directory=Default", "about:blank"],
                                         creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, close_fds=True))
        except OSError:
            return False
        end = time.time() + timeout
        while time.time() < end:
            if chrome_up():
                return True
            time.sleep(0.5)
    return False


def chrome_9222_pid() -> int:
    """9222 를 잡은 Chrome 의 프로세스 번호 — 그 Chrome 의 새 창만 뒤로 보내려고. 모르면 0(아무 창도 안 건드림)."""
    try:
        info = browser_call("SystemInfo.getProcessInfo", timeout=5).get("processInfo") or []
        return int(next((p["id"] for p in info if p.get("type") == "browser"), 0))
    except Exception:
        return 0


def is_write(label: str) -> bool:
    return any(w in label for w in WRITE_WORDS)


def click_js(label: str) -> str:
    """보이는 단추·링크 가운데 글자가 label 을 품은 첫 것을 누르는 식. 누른 글자(없으면 '')를 돌려준다."""
    return ("(() => { const want = " + json.dumps(label) + ";"
            " const el = [...document.querySelectorAll('button,a,[role=button],summary,label')]"
            ".find(b => b.offsetParent && (b.innerText || '').includes(want));"
            " if (!el) return ''; el.scrollIntoView({block: 'center'}); el.click();"   # 사진에 누른 곳이 보이게
            " return (el.innerText || '').trim().slice(0, 60); })()")


def host_warning(asked: str, landed: str) -> str:
    """로그인 뒤 다른 주소로 떨어졌으면 경고(GitLab 주소 교사 로그인이 Vercel 첫 화면으로 가던 일, ISSUE-008)."""
    a, b = urlparse(asked), urlparse(landed)
    if a.netloc != b.netloc or a.path != b.path:
        return f"로그인 뒤 다른 곳으로 감: {b.netloc}{b.path} (연 주소는 {a.netloc}{a.path}) — 로그인 돌아오기 주소 문제일 수 있음"
    return ""


def _wait_event(t, method: str, timeout: float) -> dict | None:
    """cdp_tab 은 이벤트를 버리므로 이 연결의 웹소켓에서 직접 기다린다(알림창은 cdp_tab 처리대로)."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            m = json.loads(t.ws.recv(timeout=max(0.1, end - time.time())))
        except TimeoutError:
            return None
        if m.get("method") == method:
            return m.get("params") or {}
        t._handle_event(m)
    return None


def with_select_account(url: str) -> str:
    """구글로 가는 로그인 주소에 '계정 고르기'를 붙인다(Supabase 는 모르는 값을 구글에 넘김). 이미 있으면 그대로."""
    return url if "prompt=" in url else url + ("&" if "?" in url else "?") + "prompt=select_account"


def pick_account_js(account: str) -> str:
    """구글 계정 고르기 화면에서 account(메일 일부, 예: 1427)가 든 줄을 누르는 식. 누른 메일 끝 4글자(없으면 '')."""
    return ("(() => { const want = " + json.dumps(account) + ";"
            " const el = [...document.querySelectorAll('[data-identifier],[data-email]')]"
            ".find(e => (e.getAttribute('data-identifier') || e.getAttribute('data-email') || '').includes(want));"
            " if (!el) return ''; el.click(); const m = el.getAttribute('data-identifier') || el.getAttribute('data-email');"
            " return m.split('@')[0].slice(-4); })()")


def follow_google(t, account: str, wait: float, timeout: float = 45) -> list[str]:
    """구글 로그인을 거쳐 사이트로 돌아올 때까지: 계정 고르기 화면이면 account 가 든 계정, 처음 쓰는 계정의
    '계속'(선생님 앱에 로그인 확인)을 누른다. 구글로 가지 않았으면 곧 끝난다. 돌려줌: 한 것."""
    did, end, picked, agreed, went = [], time.time() + timeout, False, False, False
    while time.time() < end:
        time.sleep(2)
        try:
            here = t.js("location.href")
        except Exception:
            continue
        if "accounts.google.com" in here:
            went = True
            if account and not picked and (got := t.js(pick_account_js(account))):
                did.append(f"구글 계정 …{got} 고름")
                picked = True
            elif not agreed and t.js(click_js("계속")):
                did.append("구글 '계속' 누름")
                agreed = True
            continue
        if "supabase" in here or "#access_token" in here:
            went = True
            continue
        if went or time.time() > end - timeout + 4:   # 구글에 다녀왔거나, 4초 안에 안 갔으면 끝
            break
    t.wait_ready(extra=wait)
    return did


def teacher_login(t, url: str, account: str = "", wait: float = 2.0, choose: bool = True) -> tuple[list[str], list[str]]:
    """'Google로 교사 로그인'을 누른다. account 가 있으면 계정 고르기를 띄워 그 계정을 고른다(ISSUE-008).
    돌려줌: (한 것, 경고)."""
    did, warn = ["교사 로그인 누름"], []
    if account and choose:
        t.call("Fetch.enable", {"patterns": [{"urlPattern": "*auth/v1/authorize*", "requestStage": "Request"}]})
    # 누르기는 조금 뒤에 — 식의 답이 먼저 오고, 그다음 로그인 주소 요청을 잡는다
    login_btn = next((lbl for lbl in TEACHER_LOGINS if t.js(f"[...document.querySelectorAll('button')].some(b => b.offsetParent && b.innerText.includes({json.dumps(lbl)}))")), TEACHER_LOGIN)
    t.js(f"setTimeout(() => {{ {click_js(login_btn)}; }}, 300); true")
    if account and choose:
        paused = _wait_event(t, "Fetch.requestPaused", 15)
        if paused:
            t.call("Fetch.continueRequest", {"requestId": paused["requestId"],
                                             "url": with_select_account(paused["request"]["url"])})
        t.call("Fetch.disable")
        if not paused:
            warn.append("로그인 주소를 못 잡음 — 계정을 못 고르고 기본 계정으로 들어갔을 수 있음")
    did += follow_google(t, account or TEACHER_ACCOUNT, wait)
    host = t.js("location.host")
    if "accounts.google.com" in host:
        warn.append(f"구글 화면에서 멈춤 — 9222 Chrome 에 {('…' + account) if account else '그'} 계정 로그인이 안 되어 있을 수 있음")
    elif hw := host_warning(url, t.js("location.href")):
        warn.append(hw)
    elif account and account not in (t.js("document.body.innerText") or ""):
        warn.append(f"들어간 계정이 …{account} 가 아닌 듯 — 화면의 메일을 볼 것")
    return did, warn


CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
NOT_TEACHER = "교사 계정이 아니에요"


def chrome_9222_dir() -> Path:
    """9222 를 잡은 Chrome 의 프로필 폴더(명령줄의 --user-data-dir). 못 찾으면 정해 둔 곳(admin-edufine ISSUE-014)."""
    import subprocess
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object "
                              "{ $_.CommandLine -match 'remote-debugging-port=9222' -and $_.CommandLine -notmatch '--type=' }"
                              " | Select-Object -First 1).CommandLine"], capture_output=True, text=True, timeout=20).stdout
        m = re.search(r'--user-data-dir="?([^"]+?)"?(\s--|\s*$)', out.strip())
        if m:
            return Path(m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    return Path(os.environ.get("LOCALAPPDATA", "")) / "my-skills" / "chrome-9222"


def profile_of(local_state: dict, account: str) -> str:
    """Local State 의 프로필 가운데 로그인 메일에 account 가 든 것의 폴더 이름(없으면 '')."""
    for folder, info in ((local_state.get("profile") or {}).get("info_cache") or {}).items():
        if account and account in str(info.get("user_name") or ""):
            return folder
    return ""


def browser_call(method: str, params: dict | None = None, timeout: float = 15) -> dict:
    """탭이 아니라 브라우저에 CDP 명령 하나."""
    from cdp_tab import _browser_ws
    from websockets.sync.client import connect
    with connect(_browser_ws(), max_size=64 * 1024 * 1024, open_timeout=10) as ws:
        ws.send(json.dumps({"id": 1, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            m = json.loads(ws.recv(timeout=max(0.1, end - time.time())))
            if m.get("id") == 1:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})
    raise TimeoutError(method)


def context_folder(ctx: str) -> str:
    """CDP 브라우저 컨텍스트가 어느 프로필 폴더인지 — 그 컨텍스트에 chrome://version 을 잠깐 열어 '프로필 경로'를 읽음."""
    from cdp_tab import Tab
    tid = browser_call("Target.createTarget", {"url": "chrome://version", "browserContextId": ctx, "background": True})["targetId"]
    t = Tab(tid, attach_timeout=8)
    try:
        t.wait_ready(extra=0.2, timeout=10)
        path = t.js("(document.getElementById('profile_path') || {}).innerText || ''") or ""
    finally:
        t.close()
    return Path(path.strip()).name


def open_by_cdp(folder: str, url: str, cache_file: Path | None = None) -> str:
    """그 프로필 창이 이미 떠 있으면 CDP 만으로 그 컨텍스트에 새 탭(탭 id), 없으면 ''.
    실행 파일을 새로 띄우지 못하는 셸(Antigravity — 새 chrome.exe 가 기존 Chrome 에 못 넘기고 멈춤)에서도 되게(ISSUE-011).
    컨텍스트↔폴더 짝은 Chrome 을 켤 때마다 바뀌므로 브라우저 주소(켤 때마다 다름)와 함께 cache_file 에."""
    from cdp_tab import _browser_ws
    pages = [t for t in browser_call("Target.getTargets")["targetInfos"] if t["type"] == "page" and t.get("browserContextId")]
    key = _browser_ws()
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file and cache_file.is_file() else {}
    except ValueError:
        cache = {}
    known = cache.get(key, {}) if isinstance(cache.get(key), dict) else {}
    for ctx in dict.fromkeys(t["browserContextId"] for t in pages):
        if ctx not in known:
            try:
                known[ctx] = context_folder(ctx)
            except Exception:
                continue
        if known[ctx] == folder:
            break
    else:
        ctx = ""
    if cache_file:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps({key: known}, ensure_ascii=False), encoding="utf-8")
    if not ctx:
        return ""
    return browser_call("Target.createTarget", {"url": url, "browserContextId": ctx, "background": True})["targetId"]


def open_in_profile(udd: Path, folder: str, url: str, timeout: float = 20) -> str:
    """그 프로필 창이 없을 때: 실행 파일 --profile-directory 로 9222 Chrome 에 그 프로필 창을 열고 탭 id 를 찾는다.
    CDP 의 새 탭은 떠 있는 프로필에만 열려서(ISSUE-008)."""
    import subprocess
    import uuid
    mark = f"look={uuid.uuid4().hex[:8]}"
    marked = url + ("&" if "?" in url else "?") + mark
    pid = chrome_9222_pid()
    with quiet_windows(lambda: pid):   # 새 프로필 창이 선생님 화면 앞에 안 나오게(ISSUE-062)
        p = subprocess.Popen([str(CHROME_EXE), f"--user-data-dir={udd}", f"--profile-directory={folder}", marked])
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(1)
            for t in json.loads(urllib.request.urlopen(CDP_HTTP + "/json/list", timeout=5).read()):
                if mark in t.get("url", ""):
                    return t["id"]
    if p.poll() is None:   # 기존 Chrome 에 못 넘기고 남은 내 chrome.exe 만 정리
        p.kill()
    raise NoChrome(f"9222 Chrome 에 {folder} 프로필 창이 없고, 이 셸에서는 Chrome 을 새로 띄워 그 창을 열지 못했습니다"
                   f"(Antigravity 등). Claude Code·선생님 터미널에서 같은 look 을 한 번 돌리면 그 프로필에 작업반장 탭이 생기고, "
                   f"그 탭을 닫지 않는 동안은 어디서든 CDP 로 열립니다(ISSUE-011)")


def own_tab(account: str, url: str, tab_file: Path):
    """내 탭(있으면 다시 씀)과, 그 계정만 든 프로필에 열었는지. 새 탭은 늘 프로필을 정해 연다 —
    CDP 새 탭은 선생님이 마지막으로 쓴 프로필 창에 열려 1427 프로필에 교사 탭이 생기던 일(ISSUE-009).
    account 가 든 프로필이 있으면 그것, 없으면 Default(0828 은 Default 에 웹 로그인)."""
    from cdp_tab import Tab, list_tabs
    udd = chrome_9222_dir()
    try:
        folder = profile_of(json.loads((udd / "Local State").read_text(encoding="utf-8")), account) if account else ""
    except (OSError, ValueError):
        folder = ""
    in_profile = bool(folder)
    folder = folder or "Default"
    if tab_file.is_file():   # 파일: "탭id 프로필" — 프로필이 다르면(옛 판이 엉뚱한 프로필에 연 탭) 새로 연다
        tid, _, was = tab_file.read_text().strip().partition(" ")
        if was == folder and any(t["id"] == tid for t in list_tabs()):
            try:
                return Tab(tid, attach_timeout=8), in_profile
            except Exception:
                pass
    try:
        tid = open_by_cdp(folder, url, tab_file.parent / "look_contexts.json")
    except Exception:   # CDP 길이 막혀도 실행 파일 길로
        tid = ""
    tid = tid or open_in_profile(udd, folder, url)
    tab_file.parent.mkdir(parents=True, exist_ok=True)
    tab_file.write_text(f"{tid} {folder}")
    return Tab(tid), in_profile


def find_snippets(full_text: str, finds: list[str] | None, context: int = 2) -> list[tuple[str, str]]:
    """화면 글 전체에서 finds 각 낱말이 든 줄과 앞뒤 context 줄을 뽑아 돌려준다."""
    if not finds or not full_text:
        return []
    lines = full_text.splitlines()
    out = []
    for q in finds:
        idxs = [i for i, ln in enumerate(lines) if q in ln]
        if not idxs:
            out.append((q, "(없음)"))
            continue
        chunks = []
        for i in idxs[:5]:
            s, e = max(0, i - context), min(len(lines), i + context + 1)
            chunks.append("\n".join(lines[s:e]))
        out.append((q, "\n---\n".join(chunks)))
    return out


def look(url: str, device: str = "tablet", teacher: bool = False, clicks: list[str] | None = None,
         write: bool = False, wait: float = 2.0, out_dir: Path | None = None, tab_file: Path | None = None,
         account: str = "", finds: list[str] | None = None, student: bool | None = None) -> dict:
    """화면 하나를 열어 본 결과: 주소·제목·글·오류·가로 넘침·사진 경로·경고."""
    is_student = bool(account) if student is None else student
    never = [c for c in clicks or [] if is_never(c, student=is_student)]
    if never:
        raise ValueError(f"진짜 학생 화면을 바꾸는 단추: {', '.join(never)} — 대리 확인에서는 안 누름(선생님 체크리스트로)")
    blocked = [c for c in clicks or [] if is_write(c) and not write]
    if blocked:
        raise ValueError(f"쓰기 단추로 보임: {', '.join(blocked)} — 시험 계정·시험 표시로 할 때만 --write")
    if not chrome_up() and not start_9222():
        raise NoChrome("9222 Chrome 이 꺼져 있고 켜지도 못했습니다 — my-skills\\skills\\admin-edufine\\launch_chrome.bat 로 켜세요"
                       "(프로필 %LOCALAPPDATA%\\my-skills\\chrome-9222 — 0828 은 Default 프로필, 1427 은 Profile 3)")
    from cdp_tab import Tab   # _shared — foreman 이 sys.path 에 넣어 둠
    # in_profile: 그 계정만 든 프로필이면 계정 고르기가 필요 없음
    t, in_profile = own_tab(account, url, tab_file) if tab_file else (Tab.new("about:blank"), False)
    w, h, dpr, mobile, ua = DEVICES[device]
    t.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": dpr, "mobile": mobile})
    t.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5 if mobile else 1})
    if ua:   # 흉내는 이 연결(세션)에만 걸리고 연결을 끊으면 풀린다
        t.call("Emulation.setUserAgentOverride", {"userAgent": ua})
    t.call("Page.addScriptToEvaluateOnNewDocument", {"source": CATCH_ERRORS})
    t.goto(url, extra=wait)
    warn, did = [], []
    if teacher and t.js(f"[...document.querySelectorAll('button')].some(b => b.offsetParent && {json.dumps(list(TEACHER_LOGINS))}.some(w => b.innerText.includes(w)))"):
        d, w_ = teacher_login(t, url, account, wait, choose=not in_profile)
        did += d
        warn += w_
    if NOT_TEACHER in (t.js("document.body.innerText") or ""):
        warn.append(f"홈페이지가 '{NOT_TEACHER}' — 이 구글 계정에 홈페이지 교사 권한이 없음")
    for label in clicks or []:
        got = t.js(click_js(label))
        did.append(f"「{got}」 누름" if got else f"「{label}」 못 찾음")
        t.pump(wait)
        try:   # 그 단추가 구글 로그인으로 보냈으면(학생 '구글로 들어가기' 등) 계정을 골라 돌아올 때까지
            if re.search(r"accounts\.google\.com|supabase\.co|#access_token", t.js("location.href")):
                did += follow_google(t, account, wait)
        except Exception:
            t.wait_ready(extra=wait)
    info = t.js("""({url: location.host.endsWith('google.com') ? location.origin + location.pathname : location.href.replace(/#.*$/, ''),
        title: document.title,
        text: (document.body ? document.body.innerText : '').replace(/\\n{3,}/g, '\\n\\n').slice(0, 1500),
        full: """ + ("(document.body ? document.body.innerText : '').replace(/\\n{3,}/g, '\\n\\n')" if finds else "''") + """,
        over: document.documentElement.scrollWidth - innerWidth, errs: window.__lookErr || []})""")
    matches = find_snippets(info.pop("full", ""), finds)
    out_dir = Path(out_dir or ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    shot = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{device}.png"
    try:   # Vercel 로그인이 걸린 MR 미리보기 주소에서 60초 멈춘 일(ISSUE-009) — 20초면 넘어감
        data = t.call("Page.captureScreenshot", {"format": "png"}, timeout=20)["data"]
        shot.write_bytes(__import__("base64").b64decode(data))
    except Exception:
        try:   # 3D 화면 등에서 PNG 가 시간 초과하면 jpeg + optimizeForSpeed 로 한 번 더
            shot = shot.with_suffix(".jpg")
            data = t.call("Page.captureScreenshot", {"format": "jpeg", "quality": 80, "optimizeForSpeed": True}, timeout=20)["data"]
            shot.write_bytes(__import__("base64").b64decode(data))
        except Exception as exc:
            warn.append(f"사진 못 찍음({type(exc).__name__}) — 로그인 화면에 막혔을 수 있음")
            shot = Path("(없음)")
    if "vercel.com" in (info.get("url") or "") or "Vercel" in (info.get("title") or ""):
        warn.append("Vercel 로그인 화면 — MR 미리보기 주소는 Vercel 로그인에 막혀 못 봄. 운영 주소(homepage-one-khaki-31.vercel.app)로")
    try:   # 본 뒤 빈 화면으로 — 학생 탭이 열린 수업방에 '수업 화면 공유 중'으로 남던 일(ISSUE-011). 로그인은 탭에 남음
        t.call("Page.navigate", {"url": "about:blank"}, timeout=10)
    except Exception:
        pass
    t.ws.close()   # 탭은 닫지 않음 — 그 프로필 창이 떠 있어야 다음에 CDP 로 열림(흉내는 연결이 끊기며 풀림)
    return {**info, "shot": str(shot), "did": did, "warn": warn, "dialogs": t.dialogs, "device": device, "matches": matches}


def mask_names(text: str) -> str:
    """'N번 이름'·'N번' 다음 줄의 이름을 ○○ 로 — 명단 카드·안 낸 사람 줄에서 학생 이름이 화면 글로 새던 일(ISSUE-009).
    게시판·이야기방의 글쓴이처럼 번호가 붙지 않은 이름은 못 가린다 — 그래서 보고에는 화면 글을 옮기지 않는다."""
    text = re.sub(r"(\d+번)[ \t]+[가-힣]{2,4}(?![가-힣])", r"\1 ○○", text)
    return re.sub(r"(^|\n)(\d+번)\n[ \t]*[●○•]?[ \t]*[가-힣]{2,4}(?=\n|$)", r"\1\2\n○○", text)


def _clean_utf8(s: str) -> str:
    """JS slice(0, 1500) 가 UTF-16 서로게이트 쌍을 반으로 잘라 생긴 홀로 서로게이트(\\ud83d 등)를 제거한다."""
    return s.encode("utf-8", "replace").decode("utf-8")


def report(r: dict) -> str:
    lines = [f"# 대리 확인 — {r['device']} · {r['url']}", f"- 제목: {r['title']}"]
    lines += [f"- 한 것: {d}" for d in r["did"]]
    lines += [f"- ⚠ {w}" for w in r["warn"]]
    lines += [f"- 알림창: {d}" for d in r["dialogs"]]
    lines.append(f"- 화면 오류: {len(r['errs'])}건" + "".join(f"\n  - {e}" for e in r["errs"]))
    if r["over"] > 1:
        lines.append(f"- 가로로 {r['over']}px 넘침")
    lines += [f"- 사진: {r['shot']}", "",
              "```화면 글(앞 1500자 — 'N번 이름'은 가림, 게시판 글쓴이 등은 못 가리니 보고에 옮기지 않음)",
              mask_names(r["text"]), "```"]
    for q, snippet in r.get("matches") or []:
        lines += ["", f"```찾은 글: {q}", mask_names(snippet), "```"]
    return _clean_utf8("\n".join(lines))
