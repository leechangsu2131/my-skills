"""대리 확인(ISSUE-008): 9222 Chrome 의 '내 탭' 하나에서 화면을 태블릿·휴대폰 크기로 흉내 내 열고,
필요하면 교사 구글 로그인을 누르고, 화면 사진·글·오류를 남긴다 — 선생님의 '실기기 확인 ⏳'을 작업반장이 대신 본다.

- 9222 Chrome 은 선생님 Chrome(기본 폴더)과 따로인 폴더라(Chrome 136+ 는 기본 폴더 원격 조종을 막음) 구글 로그인을 한 번 해 둬야 한다.
- 남의 탭(나이스·에듀파인)은 건드리지 않는다 — 탭 id 를 data_dir/look_tab.txt 에 두고 그 탭만(docs/knowhow/neis.md §1).
- 쓰기 단추(제출·삭제·보내기 …)는 --write 없이는 안 누른다. 쓰기 확인은 시험 표시를 붙이고 바로 지운다(교사 결정 2026-12-10).
- 화면 글·사진에는 학생 이름이 보일 수 있다 — 사진은 data_dir 에만, 보고에는 옮겨 적지 않는다.
"""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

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
TEACHER_LOGIN = "Google로 교사 로그인"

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


def teacher_login(t, url: str, account: str = "", wait: float = 2.0) -> tuple[list[str], list[str]]:
    """'Google로 교사 로그인'을 누른다. account 가 있으면 계정 고르기를 띄워 그 계정을 고른다(ISSUE-008).
    돌려줌: (한 것, 경고)."""
    did, warn = ["교사 로그인 누름"], []
    if account:
        t.call("Fetch.enable", {"patterns": [{"urlPattern": "*auth/v1/authorize*", "requestStage": "Request"}]})
    # 누르기는 조금 뒤에 — 식의 답이 먼저 오고, 그다음 로그인 주소 요청을 잡는다
    t.js(f"setTimeout(() => {{ {click_js(TEACHER_LOGIN)}; }}, 300); true")
    if account:
        paused = _wait_event(t, "Fetch.requestPaused", 15)
        if paused:
            t.call("Fetch.continueRequest", {"requestId": paused["requestId"],
                                             "url": with_select_account(paused["request"]["url"])})
        t.call("Fetch.disable")
        if not paused:
            warn.append("로그인 주소를 못 잡음 — 계정을 못 고르고 기본 계정으로 들어갔을 수 있음")
    end, picked, agreed = time.time() + 45, False, False
    while time.time() < end:
        time.sleep(2)
        try:
            here = t.js("location.href")
        except Exception:
            continue
        if "accounts.google.com" in here:
            if account and not picked and (got := t.js(pick_account_js(account))):
                did.append(f"구글 계정 …{got} 고름")
                picked = True
            elif not agreed and t.js(click_js("계속")):   # 처음 쓰는 계정의 '앱에 로그인' 확인(선생님 앱)
                did.append("구글 '계속' 누름")
                agreed = True
            continue
        if "supabase" not in here and "#access_token" not in here:
            break
    t.wait_ready(extra=wait)
    host = t.js("location.host")
    if "accounts.google.com" in host:
        warn.append(f"구글 화면에서 멈춤 — 9222 Chrome 에 {('…' + account) if account else '그'} 계정 로그인이 안 되어 있을 수 있음")
    elif hw := host_warning(url, t.js("location.href")):
        warn.append(hw)
    elif account and account not in (t.js("document.body.innerText") or ""):
        warn.append(f"들어간 계정이 …{account} 가 아닌 듯 — 화면의 메일을 볼 것")
    return did, warn


def look(url: str, device: str = "tablet", teacher: bool = False, clicks: list[str] | None = None,
         write: bool = False, wait: float = 2.0, out_dir: Path | None = None, tab_file: Path | None = None,
         account: str = "") -> dict:
    """화면 하나를 열어 본 결과: 주소·제목·글·오류·가로 넘침·사진 경로·경고."""
    blocked = [c for c in clicks or [] if is_write(c) and not write]
    if blocked:
        raise ValueError(f"쓰기 단추로 보임: {', '.join(blocked)} — 시험 계정·시험 표시로 할 때만 --write")
    if not chrome_up():
        raise NoChrome("9222 Chrome 이 꺼져 있습니다 — my-skills\\skills\\admin-edufine\\launch_chrome.bat 로 켜세요"
                       "(프로필 %LOCALAPPDATA%\\my-skills\\chrome-9222 — 구글 0828·1427 로그인이 남아 있음)")
    from cdp_tab import Tab   # _shared — foreman 이 sys.path 에 넣어 둠
    t = Tab.open_or_new(tab_file, "about:blank", "") if tab_file else Tab.new("about:blank")
    w, h, dpr, mobile, ua = DEVICES[device]
    t.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": dpr, "mobile": mobile})
    t.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5 if mobile else 1})
    if ua:   # 흉내는 이 연결(세션)에만 걸리고 연결을 끊으면 풀린다
        t.call("Emulation.setUserAgentOverride", {"userAgent": ua})
    t.call("Page.addScriptToEvaluateOnNewDocument", {"source": CATCH_ERRORS})
    t.goto(url, extra=wait)
    warn, did = [], []
    if teacher and t.js(f"[...document.querySelectorAll('button')].some(b => b.offsetParent && b.innerText.includes({json.dumps(TEACHER_LOGIN)}))"):
        d, w_ = teacher_login(t, url, account, wait)
        did += d
        warn += w_
    for label in clicks or []:
        got = t.js(click_js(label))
        did.append(f"「{got}」 누름" if got else f"「{label}」 못 찾음")
        t.pump(wait)
    info = t.js("""({url: location.href.replace(/#.*$/, ''), title: document.title,
        text: (document.body ? document.body.innerText : '').replace(/\\n{3,}/g, '\\n\\n').slice(0, 1500),
        over: document.documentElement.scrollWidth - innerWidth, errs: window.__lookErr || []})""")
    out_dir = Path(out_dir or ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    shot = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{device}.png"
    t.screenshot(shot)
    t.ws.close()   # 탭은 다음에 다시 쓰게 남김(흉내는 연결이 끊기며 풀림)
    return {**info, "shot": str(shot), "did": did, "warn": warn, "dialogs": t.dialogs, "device": device}


def report(r: dict) -> str:
    lines = [f"# 대리 확인 — {r['device']} · {r['url']}", f"- 제목: {r['title']}"]
    lines += [f"- 한 것: {d}" for d in r["did"]]
    lines += [f"- ⚠ {w}" for w in r["warn"]]
    lines += [f"- 알림창: {d}" for d in r["dialogs"]]
    lines.append(f"- 화면 오류: {len(r['errs'])}건" + "".join(f"\n  - {e}" for e in r["errs"]))
    if r["over"] > 1:
        lines.append(f"- 가로로 {r['over']}px 넘침")
    lines += [f"- 사진: {r['shot']}", "", "```화면 글(앞 1500자 — 학생 이름은 보고에 옮기지 않음)", r["text"], "```"]
    return "\n".join(lines)
