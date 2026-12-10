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


def look(url: str, device: str = "tablet", teacher: bool = False, clicks: list[str] | None = None,
         write: bool = False, wait: float = 2.0, out_dir: Path | None = None, tab_file: Path | None = None) -> dict:
    """화면 하나를 열어 본 결과: 주소·제목·글·오류·가로 넘침·사진 경로·경고."""
    blocked = [c for c in clicks or [] if is_write(c) and not write]
    if blocked:
        raise ValueError(f"쓰기 단추로 보임: {', '.join(blocked)} — 시험 계정·시험 표시로 할 때만 --write")
    if not chrome_up():
        raise NoChrome("9222 Chrome 이 꺼져 있습니다 — my-skills\\skills\\admin-neis-bot\\launch_chrome_clean_9222.bat 로 켜고, "
                       "처음이면 그 창에서 구글(교사 계정) 로그인을 한 번 해 두세요")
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
        t.js(click_js(TEACHER_LOGIN))
        did.append("교사 로그인 누름")
        end = time.time() + 40
        while time.time() < end:
            time.sleep(2)
            try:
                here = t.js("location.href")
                if "google.com" not in here and "supabase" not in here and "#access_token" not in here:
                    break
            except Exception:
                pass
        t.wait_ready(extra=wait)
        if "accounts.google.com" in t.js("location.host"):
            warn.append("구글 로그인 화면에서 멈춤 — 9222 Chrome 에 그 계정 로그인이 안 되어 있거나 계정을 골라야 함")
        elif (hw := host_warning(url, t.js("location.href"))):
            warn.append(hw)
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
