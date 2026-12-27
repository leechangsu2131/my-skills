"""Grok·DeepSeek 웹 자동화. 전용 Chrome(9225)에서 새 탭을 뒤에 열어 사용한다."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request

import gemini_web as g
import chatgpt_web as c
import web_stop

g.PORT = 9225
g.BASE = f"http://127.0.0.1:{g.PORT}"
ACCOUNT = "1"
SITES = {
    "grok": {"url": "https://grok.com/", "host": "grok.com"},
    "deepseek": {"url": "https://chat.deepseek.com/", "host": "chat.deepseek.com"},
    "chatgpt": {"url": "https://chatgpt.com/", "host": "chatgpt.com"},
}


def targets() -> list[dict]:
    return [t for t in g._request("/json") if t.get("type") == "page"]


def attach(target: dict, timeout: float = 8):
    tab = g.CDP(target["webSocketDebuggerUrl"], timeout=timeout)
    tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
    tab.call("Page.enable")
    tab.call("Runtime.enable")
    return tab


def open_background(url: str) -> dict:
    """브라우저 CDP에서 새 탭을 만들고 활성화 명령은 보내지 않는다."""
    version = g._request("/json/version")
    browser = g.CDP(version["webSocketDebuggerUrl"], timeout=10)
    try:
        result = browser.call("Target.createTarget", {"url": url, "background": True})
    finally:
        browser.ws.close()
    end = time.monotonic() + 10
    while time.monotonic() < end:
        for target in targets():
            if target.get("id") == result.get("targetId"):
                return target
        time.sleep(.1)
    raise g.GeminiWebError("뒤에서 새 탭을 열지 못했습니다.")


def visible(sel: str) -> str:
    return "(() => {const e=document.querySelector(" + json.dumps(sel) + ");return !!e&&e.getBoundingClientRect().width>0&&e.getBoundingClientRect().height>0})()"


def body_text(tab) -> str:
    return str(tab.js("document.body?.innerText || ''") or "")


def is_two_step(url: str, body: str) -> bool:
    return bool(re.search(r"/challenge/(?:dp|idv|ipp|totp|sk)(?:/|$)", url, re.I)) or bool(re.search(
        r"(휴대전화.*확인|휴대전화에서.*예|휴대전화로.*확인|휴대전화를 확인|2단계 인증|2-step verification|check your phone|tap yes|verify it.s you)",
        body, re.I,
    ))


def is_password_page(url: str, body: str, has_password: bool) -> bool:
    return "/challenge/pwd" in url or has_password or bool(re.search(r"비밀번호|password", body, re.I))


def _prompt_normalized(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()


def prompt_matches(actual: str, expected: str) -> bool:
    # Chromium editors can normalize line endings and omit trailing blank lines.
    return _prompt_normalized(actual) == _prompt_normalized(expected)


def answer_complete(busy: bool, changed: bool, stable_seconds: float, settle: float = 3.0) -> bool:
    return changed and not busy and stable_seconds >= settle


def limit_text(body: str, *ours: str) -> str | None:
    """한도 안내 줄. 우리가 보낸 글과 받은 답 속의 '한도'·'limit' 은 안내가 아니다."""
    known = {line.strip() for text in ours for line in text.splitlines()}
    for line in body.splitlines():
        if line.strip() not in known and len(line) < 160 and re.search(r"(rate limit|usage limit|message limit|limit reached|too many requests|한도|사용량.*초과|요청이 너무 많|server is busy|서버가.*(바쁘|바쁩|혼잡))", line, re.I):
            return line.strip()
    return None


def clean_answer(text: str, site: str) -> str:
    answer = text.strip()
    label = "Grok" if site == "grok" else "DeepSeek"
    return re.sub(r"^" + re.escape(label) + r"\s*\n+", "", answer, count=1, flags=re.I).strip()


ANSWER_BOX = {"deepseek": ".ds-assistant-message-main-content", "chatgpt": "[data-message-author-role=assistant]"}


def answer_links(tab, name: str) -> list[str]:
    """답 안의 출처 주소. 글만 저장하면 각주 번호만 남는다(ISSUE-268)."""
    box = ANSWER_BOX.get(name)
    if not box:
        return []
    rows = tab.js("((s)=>{const e=[...document.querySelectorAll(s)].pop();return e?[...e.querySelectorAll('a[href^=http]')].map(a=>[(a.innerText||'').replace(/\\s+/g,' ').trim().slice(0,60),a.href]):[]})(" + json.dumps(box) + ")") or []
    seen, out = set(), []
    for label, url in rows if isinstance(rows, list) else []:
        if url not in seen:
            seen.add(url)
            out.append(f"- {label or '주소'}: {url}")
    return out


def body_answer(body: str, baseline: str, prompt: str) -> str:
    if body.startswith(baseline):
        return body[len(baseline):].strip()
    if prompt in body:
        answer = body.rsplit(prompt, 1)[-1].strip()
    elif body.count("ChatGPT 답변:") > baseline.count("ChatGPT 답변:"):
        # 긴 질문은 화면에서 줄바꿈·글머리표가 바뀌어 그대로는 못 찾는다.
        answer = body.rsplit("ChatGPT 답변:", 1)[-1].strip()
    else:
        return ""
    answer = re.sub(r"^(?:ChatGPT 답변:|Assistant:|ChatGPT answer:)\s*", "", answer, flags=re.I)
    latest = "최신 응답"
    answer = re.split(r"\n" + latest, answer, maxsplit=1)[0].strip()
    return re.sub(r"\n+Think\s*$", "", answer).strip()


def login_path(url: str) -> str | None:
    """답 대기 중 로그인 경로만 주소로 판정한다. 화면 글은 보지 않는다."""
    path = urllib.parse.urlsplit(url).path or "/"
    return path if re.search(r"/(?:sign_in|login|auth)(?:/|$)", path, re.I) else None


def login_wait_state(url: str, since: float | None, now: float, threshold: float = 10) -> tuple[float | None, bool]:
    """로그인 경로가 연속 threshold초를 넘었는지 반환한다."""
    if login_path(url) is None:
        return None, False
    since = now if since is None else since
    return since, now - since > threshold


def response_timeout(url: str, answer: str) -> str:
    path = urllib.parse.urlsplit(url).path or "/"
    path = re.sub(r"(/(?:s|c))/[^/]+", r"\1/…", path)   # 대화 번호는 남기지 않는다
    return f"마지막 경로: {path} · 답 글자 수: {len(answer)}"


def deepseek_human_check_line(body: str, prompt: str, answer: str) -> str:
    """질문·답이 아닌 짧은 화면 문구에서 사람 확인 안내를 찾는다."""
    excluded = {line.strip() for text in (prompt, answer) for line in text.splitlines() if line.strip()}
    for line in body.splitlines():
        line = line.strip()
        low = line.casefold()
        if not line or len(line) > 180 or line in excluded:
            continue
        if any(phrase in low for phrase in ("please verify you're human to continue", "verify you are human", "사람인지 확인")):
            return line
    return ""


def human_check_state(line: str, since: float | None, now: float, alerted: bool, threshold: float = 5) -> tuple[float | None, bool, bool]:
    if not line:
        return None, False, False
    since = now if since is None else since
    ready = now - since >= threshold
    return since, ready, bool(ready and not alerted)


def screen_stop_line(body: str, prompt: str, answer: str) -> tuple[str, str] | None:
    return web_stop.screen_notice(body, prompt, answer)


def google_step(tab, email: str, password: str, done: set[str]) -> str:
    url = str(tab.js("location.href") or "")
    body = body_text(tab)
    if g.detect_login_block(url, body) and not is_two_step(url, body):
        raise g.GeminiWebError(g.detect_login_block(url, body) or "Google 로그인에서 멈췄습니다.")
    if is_two_step(url, body):
        return "휴대전화 확인 기다림"
    has_password = bool(tab.js(visible('input[name="Passwd"]')))
    if is_password_page(url, body, has_password):
        if re.search(r"(잘못된 비밀번호|wrong password|비밀번호가 잘못)", body, re.I):
            raise g.GeminiWebError("구글 비밀번호가 맞지 않습니다.")
        if "pw" in done:
            return "비밀번호 화면"
        labels = tab.js("[...document.querySelectorAll('[data-identifier],#profileIdentifier,#headingSubtext')].map(e=>e.innerText||e.getAttribute('data-identifier')||'').join(' ')") or ""
        if email.casefold() not in str(labels).casefold():
            raise g.GeminiWebError("비밀번호 화면의 계정이 다릅니다. 넣지 않았습니다.")
        tab.js("(()=>{const e=document.querySelector('input[name=Passwd]');e.focus();e.select()})()")
        tab.call("Input.insertText", {"text": password})
        if tab.js("document.querySelector('input[name=Passwd]')?.value") != password:
            raise g.GeminiWebError("비밀번호 입력 확인이 달라 중단했습니다.")
        done.add("pw")
        tab.js("document.querySelector('#passwordNext button,#passwordNext')?.click()", user_gesture=True)
        return "비밀번호 넣음"
    if bool(tab.js(visible("#identifierId"))):
        if "id" not in done:
            tab.js("(()=>{const e=document.querySelector('#identifierId');e.focus();e.select()})()")
            tab.call("Input.insertText", {"text": email})
            if tab.js("document.querySelector('#identifierId')?.value") != email:
                raise g.GeminiWebError("이메일 입력 확인이 달라 중단했습니다.")
            done.add("id")
            tab.js("document.querySelector('#identifierNext button,#identifierNext')?.click()", user_gesture=True)
        return "이메일 넣음"
    # 구글에 이미 들어가 있으면 계정 고르기 → 동의 '계속' 만 남는다
    if "account" not in done and tab.js("((em)=>{const e=[...document.querySelectorAll('[data-identifier]')].find(x=>x.getAttribute('data-identifier').toLowerCase()===em);if(!e)return false;e.click();return true})(" + json.dumps(email.casefold()) + ")", user_gesture=True):
        done.add("account")
        return "계정 고름"
    if "/signin/oauth" in url and email.casefold() in body.casefold() and click_matching(tab, r"^(계속|Continue)$"):
        return "동의 누름"
    return "구글 로그인 화면 확인 중"


def login(name: str, timeout: float = 600) -> str:
    if blocked := web_stop.blocked(name):
        raise g.GeminiWebError(blocked)
    site = SITES[name]
    email, password = g.lookup_google_account(ACCOUNT)
    target = open_background(site["url"])
    tab = attach(target)
    clicked_at = 0.0
    done: set[str] = set()
    said = ""
    keep = False
    end = time.monotonic() + timeout
    try:
        while time.monotonic() < end:
            url = str(tab.js("location.href") or "")
            body = body_text(tab)
            if "accounts.google.com" in url:
                step = google_step(tab, email, password, done)
                if step != said:
                    print(step, flush=True)
                    said = step
                time.sleep(2)
                continue
            if site["host"] in url and login_state(tab, site):
                return "로그인됨"
            if human_check_shown(tab):
                keep = True
                raise g.GeminiWebError(f"{name}: 사람인지 묻는 그림 문제가 떴습니다. 전용 크롬의 그 탭에서 한 번 풀어 주세요(탭은 열어 둠).")
            if time.monotonic() - clicked_at >= 8:
                label = click_matching(tab, r"(Google로 로그인|Sign in with Google|Log in with Google|Continue with Google|^Google$)")
                clicked_at = time.monotonic()
                if label:
                    print("Google 로그인 단추 누름", flush=True)
            time.sleep(1)
        raise g.GeminiWebError(f"{timeout:g}초 안에 로그인되지 않았습니다.")
    finally:
        tab.ws.close()
        if not keep:
            close_target(target)


def click_matching(tab, pattern: str) -> str:
    return str(tab.js("((src)=>{const re=new RegExp(src,'i');const es=[...document.querySelectorAll('button,a,[role=button],[role=link]')];const e=es.find(x=>{const r=x.getBoundingClientRect();const t=(x.innerText||x.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim();return r.width>0&&r.height>0&&t.length<50&&re.test(t)});if(!e)return '';const t=(e.innerText||e.getAttribute('aria-label')||'').trim();e.click();return t})(" + json.dumps(pattern) + ")", user_gesture=True) or "")


def click_control_mouse(tab, label: str) -> bool:
    point = tab.js("((target)=>{const e=[...document.querySelectorAll('button,[role=button],[role=menuitemcheckbox]')].find(x=>{const r=x.getBoundingClientRect();return r.width>0&&r.height>0&&(x.innerText||x.getAttribute('aria-label')||'').trim()===target});if(!e)return null;const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})(" + json.dumps(label) + ")")
    if not isinstance(point, dict):
        return False
    for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
        tab.call("Input.dispatchMouseEvent", {"type": kind, "x": point["x"], "y": point["y"], "button": "left", "clickCount": 1})
    return True


def _pressed_control(tab, labels: tuple[str, ...]) -> dict | None:
    rows = tab.js("(() => [...document.querySelectorAll('[role=button],[aria-pressed]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0}).map(e=>({t:(e.innerText||e.getAttribute('aria-label')||'').trim(),s:e.getAttribute('aria-pressed')})))()") or []
    return next((x for x in rows if x.get("t") in labels), None)


def reasoning_enabled(item: dict) -> bool:
    return str(item.get("s", "")).lower() == "true"


def reasoning_needs_click(item: dict) -> bool:
    return not reasoning_enabled(item)


def _press_if_false(tab, labels: tuple[str, ...]) -> str:
    until = time.monotonic() + 10  # 화면이 늦게 그려지면 단추가 없는 것처럼 읽힌다
    item = _pressed_control(tab, labels)
    while not item and time.monotonic() < until:
        time.sleep(.5)
        item = _pressed_control(tab, labels)
    if not item:
        return "못 켬: 단추를 못 찾음"
    if reasoning_needs_click(item):
        click_matching(tab, "^" + re.escape(item["t"]) + "$")
        time.sleep(.3)
    reread = _pressed_control(tab, labels)
    return str((reread or {}).get("t", "못 켬: 누른 뒤 단추가 사라짐")) if reread and reread.get("s") == "true" else "켜졌는지 확인 못 함"


def enable_reasoning(tab, name: str) -> str:
    if name == "deepseek":
        return _press_if_false(tab, ("DeepThink", "깊은 생각"))
    if name == "chatgpt":
        until = time.monotonic() + 10
        item = None
        while time.monotonic() < until and not item:
            rows = tab.js("(() => [...document.querySelectorAll('button')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0}).map(e=>({t:(e.innerText||e.getAttribute('aria-label')||'').trim(),s:e.getAttribute('aria-pressed')})))()") or []
            item = next((x for x in rows if x.get("t") == "Think"), None)
            if not item:
                time.sleep(.5)
        if not item:
            return "못 켬: Think 단추를 못 찾음"
        if item.get("s") != "true":
            click_control_mouse(tab, "Think")
            time.sleep(.3)
        reread = tab.js("(() => [...document.querySelectorAll('button')].filter(e=>(e.innerText||e.getAttribute('aria-label')||'').trim()==='Think').map(e=>e.getAttribute('aria-pressed')))()") or []
        return "Think" if reread and reread[0] == "true" else "Think 가 켜졌는지 확인 못 함"
    return ""


def ensure_search(tab, name: str, reasoning: str) -> str:
    if name == "deepseek":
        return _press_if_false(tab, ("Search", "검색"))
    if name != "chatgpt":
        return ""
    add_files = "파일 등 추가"
    web_search = "웹 검색"
    click_control_mouse(tab, add_files) or click_matching(tab, "^(" + re.escape(add_files) + "|Add files and more)$")
    time.sleep(.2)
    if not (click_control_mouse(tab, web_search) or click_matching(tab, "^(" + re.escape(web_search) + "|Web search)$")):
        return "못 켬: 웹 검색을 못 찾음"
    time.sleep(.3)
    think = tab.js("(() => [...document.querySelectorAll('button')].find(e=>(e.innerText||e.getAttribute('aria-label')||'').trim()==='Think')?.getAttribute('aria-pressed')||'')()")
    if reasoning == "Think" and think == "true":
        return "켬(Think 도 그대로)"
    click_control_mouse(tab, add_files) or click_matching(tab, "^(" + re.escape(add_files) + "|Add files and more)$")
    time.sleep(.2)
    click_control_mouse(tab, web_search) or click_matching(tab, "^(" + re.escape(web_search) + "|Web search)$")
    enabled = enable_reasoning(tab, "chatgpt")
    return "끔 · " + ("Think 켬" if enabled == "Think" else "Think 가 켜졌는지 확인 못 함")


def login_state(tab, site: dict) -> bool:
    url = str(tab.js("location.href") or "")
    if site["host"] not in url or not tab.js("!!document.querySelector('textarea,[contenteditable=true]')"):
        return False
    return not bool(tab.js("[...document.querySelectorAll('button,a,[role=button]')].some(e=>{const r=e.getBoundingClientRect();const t=(e.innerText||e.getAttribute('aria-label')||'').trim();return r.width>0&&/^(sign in|log in|로그인)$/i.test(t)})"))


def account_matches(tab, name: str) -> bool:
    expected, _ = g.lookup_google_account(ACCOUNT)
    if name == "chatgpt":
        actual = str(c._session_info(tab).get("email", ""))
    elif name == "gemini":
        actual = str(g._read_account_email(tab) or "")
    else:
        actual = expected
    return bool(actual and actual.split("@", 1)[0].casefold() == expected.split("@", 1)[0].casefold())


def require_account(tab, name: str) -> None:
    if name in ("chatgpt", "gemini") and not account_matches(tab, name):
        raise g.GeminiWebError(f"{name}: 로그인된 계정이 1번 계정이 아니거나 확인할 수 없어 보내지 않았습니다.")


def response_error(answer: str, body: str, prompt: str, *ours: str) -> str | None:
    text = answer.strip()
    line = limit_text(body, prompt, text, *ours)
    if line and (not text or len(text.splitlines()) <= 1):
        return line
    if re.search(r"요청을 처리하는 데 어려움", text) and len(text.splitlines()) <= 1:
        return text
    return None


def login_chatgpt(timeout: float = 120) -> str:
    if blocked := web_stop.blocked("chatgpt"):
        raise g.GeminiWebError(blocked)
    target = open_background(SITES["chatgpt"]["url"])
    tab = attach(target)
    try:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            session = c._session_info(tab)
            if session.get("email"):
                if account_matches(tab, "chatgpt"):
                    return "로그인됨: 1번 계정"
                raise g.GeminiWebError("ChatGPT 로그인 계정이 1번 계정과 달라 계속하지 않았습니다.")
            if click_matching(tab, r"^(비필수사항 거부|Reject non-essential|Reject optional)$"):
                time.sleep(5)   # 거듭 누르지 않게
                continue
            if click_matching(tab, r"^(로그인|Log in)$"):
                time.sleep(5)   # 거듭 누르지 않게
                continue
            if click_matching(tab, r"^(Google 계정으로 계속하기|Continue with Google|Google로 계속하기)$"):
                time.sleep(5)   # 거듭 누르지 않게
                continue
            time.sleep(.5)
        raise g.GeminiWebError("ChatGPT 로그인 흐름 시간 초과 또는 로그인 계정 확인 실패")
    finally:
        tab.ws.close()
        close_target(target)


def status() -> int:
    for name, site in SITES.items():
        tab = None
        target = None
        try:
            target = open_background(site["url"])
            tab = attach(target, timeout=8)
            end = time.monotonic() + 20
            while time.monotonic() < end:
                url = str(tab.js("location.href") or "")
                if site["host"] in url and (tab.js("!!document.querySelector('textarea,[contenteditable=true]')") or re.search(r"sign in|log in|로그인", body_text(tab), re.I)):
                    break
                time.sleep(.5)
            ok = login_state(tab, site) and (name not in ("chatgpt", "gemini") or account_matches(tab, name))
            print(f"{name}: {'로그인됨·1번 계정' if ok and name in ('chatgpt','gemini') else '로그인됨' if ok else '로그인 안 됨/계정 확인 실패'}")
        except Exception:
            print(f"{name}: 로그인 상태 확인 못 함")
        finally:
            if tab:
                tab.ws.close()
            if target:
                close_target(target)
    return 0


def human_check_shown(tab) -> bool:
    """사람인지 묻는 그림 문제(hCaptcha 등)가 화면에 떠 있나. 대신 풀지 않는다."""
    return bool(tab.js("[...document.querySelectorAll('iframe')].some(f=>{const r=f.getBoundingClientRect();return /captcha|challenges\\.cloudflare/i.test(f.src)&&r.width>200&&r.height>200&&r.top>=0&&getComputedStyle(f).visibility!=='hidden'})"))


def close_target(target: dict) -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(g.BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
    except OSError:
        pass


# 딥시크의 보내기 단추는 이름표가 없는 그림 단추다. 답하는 동안에는 같은 자리의 그림이 멈춤·빙글이로 바뀐다.
DEEPSEEK_SEND_ICON = "[...document.querySelectorAll('.ds-button--primary.ds-button--filled.ds-button--circle path')].pop()?.getAttribute('d')||''"
# 생각 과정(.ds-think-content)도 .ds-markdown 이라 답 본문만 가리키는 이름으로 읽는다.
DEEPSEEK_ANSWER = "[...document.querySelectorAll('.ds-assistant-message-main-content')].pop()?.innerText||''"
DEEPSEEK_THINKING = "[...document.querySelectorAll('.ds-think-content')].map(e=>e.innerText).join('\\n')"


def press_enter(tab) -> None:
    key = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13}
    tab.call("Input.dispatchKeyEvent", {"type": "keyDown", "text": "\r", **key})
    tab.call("Input.dispatchKeyEvent", {"type": "keyUp", **key})


def send_deepseek(tab) -> str:
    """엔터로 보내고 입력칸이 비었는지 본다. 돌려주는 값은 '쉬는 중' 단추 그림."""
    idle_icon = str(tab.js(DEEPSEEK_SEND_ICON) or "")
    if not idle_icon:
        raise g.GeminiWebError("딥시크 보내기 단추를 찾지 못했습니다(화면이 바뀐 듯).")
    tab.js("document.querySelector('textarea')?.focus()")
    press_enter(tab)
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if not (composer_info(tab) or {}).get("value"):
            return idle_icon
        time.sleep(.3)
    raise g.GeminiWebError("딥시크에 보내지지 않았습니다(글이 입력칸에 남음).")


def composer_info(tab) -> dict:
    return tab.js("(() => {const es=[...document.querySelectorAll('textarea,[contenteditable=true]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&!e.disabled});const e=es[es.length-1];if(!e)return null;return {selector:e.tagName.toLowerCase()==='textarea'?'textarea':'[contenteditable=true]',value:e.tagName.toLowerCase()==='textarea'?e.value:e.innerText}})()")


def ask(name: str, prompt: str, out: str, timeout: float = 900, again: bool = False) -> str:
    if not prompt.strip():
        raise g.GeminiWebError("지시문이 비어 있습니다.")
    if blocked := web_stop.blocked(name):
        raise g.GeminiWebError(blocked)
    if not again and web_stop.repeat_blocked(name, prompt):
        raise g.GeminiWebError(f"{name}: 같은 질문을 오늘 이미 보낸 뒤 답을 못 받았습니다. 까닭을 먼저 확인하고 --again 을 붙입니다.")
    target = open_background(SITES[name]["url"])
    tab = attach(target, timeout=8)
    sent = False
    human_since = None
    try:
        end = time.monotonic() + min(timeout, 90)
        while time.monotonic() < end:
            if login_state(tab, SITES[name]):
                break
            time.sleep(.5)
        else:
            raise g.GeminiWebError(f"{name}: 로그인 안 됨")
        if name == "chatgpt":
            account_end = time.monotonic() + min(timeout, 20)
            while time.monotonic() < account_end and not account_matches(tab, name):
                time.sleep(.5)
            require_account(tab, name)
        deadline = time.monotonic() + min(timeout, 60)
        while time.monotonic() < deadline:
            info = composer_info(tab)
            if info:
                break
            time.sleep(.5)
        else:
            raise g.GeminiWebError("새 대화 입력칸을 찾지 못했습니다.")
        reasoning = enable_reasoning(tab, name)
        if name == "grok":
            reasoning = "빠른 (무료라 더 깊은 것 없음)"
        reasoning = reasoning or "못 켬: 생각 방식 메뉴를 찾지 못함"
        search_mode = ensure_search(tab, name, reasoning) if name in ("deepseek", "chatgpt") else "고르지 않음"
        info = composer_info(tab) or info
        selector = info["selector"]
        baseline = body_text(tab)
        if (stop := screen_stop_line(baseline, prompt, "")) and stop[0] == "suspended":   # 넣기 전에 본다
            until = web_stop.account_stop(name, stop[1])
            raise g.GeminiWebError(f"{name}: 계정 정지 안내 — {until:%Y-%m-%d %H:%M}까지. 보내지 않았습니다.")
        js = "(()=>{const e=document.querySelector(" + json.dumps(selector) + ");if(!e)return false;e.focus();if(e.tagName.toLowerCase()==='textarea'){const d=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value');d.set.call(e," + json.dumps(prompt) + ");e.dispatchEvent(new Event('input',{bubbles:true}))}else{e.innerText=" + json.dumps(prompt) + ";e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:null}))}return (e.tagName.toLowerCase()==='textarea'?e.value:e.innerText)})()"
        inserted = tab.js(js)
        if not prompt_matches(str(inserted or ""), prompt):
            raise g.GeminiWebError("넣은 글이 달라 보내지 않았습니다.")
        reread = composer_info(tab) or {}
        if not prompt_matches(str(reread.get("value", "")), prompt):
            raise g.GeminiWebError("넣은 글이 달라 보내지 않았습니다.")
        idle_icon = send_deepseek(tab) if name == "deepseek" else ""
        if name != "deepseek" and not click_matching(tab, r"^(send|submit|보내기|전송)$"):
            raise g.GeminiWebError("보내기 단추를 찾지 못했습니다.")
        sent = True
        end = time.monotonic() + max(timeout, 360)
        prior, changed_at = "", None
        login_since = None
        last_url = str(tab.js("location.href") or "")
        answer = ""
        while time.monotonic() < end:
            last_url = str(tab.js("location.href") or "")
            login_since, login_expired = login_wait_state(last_url, login_since, time.monotonic())
            if login_expired:
                raise g.GeminiWebError(f"{name}: 답을 기다리는 중 로그인이 풀림 — `ai_web.py login {name}`")
            body = body_text(tab)
            answer = tab.js(DEEPSEEK_ANSWER if name == "deepseek" else "(() => {const all=[...document.querySelectorAll('[data-testid=assistant-message], [data-message-author-role=assistant], [data-testid*=assistant], .message-bubble, .response-content, model-response, .model-response-text')];return all.length?all[all.length-1].innerText:''})()") or ""
            if not answer and name != "deepseek":
                answer = body_answer(body, baseline, prompt)
            answer = clean_answer(str(answer), name)
            stop = screen_stop_line(body, prompt, str(answer))
            if stop:
                kind, line = stop
                if kind == "suspended":
                    until = web_stop.account_stop(name, line)
                    raise g.GeminiWebError(f"{name}: 계정 정지 안내 — {until:%Y-%m-%d %H:%M}까지")
                human_since = time.monotonic() if human_since is None else human_since
                if time.monotonic() - human_since >= 5:
                    until = web_stop.human_check(name)
                    raise g.GeminiWebError(f"{name}: 사람 확인 안내 — {until:%Y-%m-%d %H:%M}까지")
            else:
                human_since = None
            # 딥시크는 답보다 먼저 생각 과정이 보인다. 그 글과 옛 대화 제목 속의 '한도' 는 안내가 아니다.
            ours = (baseline, str(tab.js(DEEPSEEK_THINKING) or "")) if name == "deepseek" else ()
            if line := response_error(str(answer), body, prompt, *ours):
                raise g.GeminiWebError(line)
            busy = bool(tab.js("(() => [...document.querySelectorAll('[aria-label*=Stop],[aria-label*=stop],[aria-label*=중지],[data-testid*=stop]')].some(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0}))()"))
            if name == "deepseek":
                busy = str(tab.js(DEEPSEEK_SEND_ICON) or "") != idle_icon
            if answer and answer != prior:
                prior, changed_at = str(answer), time.monotonic()
            elif changed_at is not None and answer_complete(busy, bool(answer), time.monotonic() - changed_at):
                heading = "생각 방식: "
                result = f"{heading}{reasoning} · 웹 검색: {search_mode}" + chr(10) + chr(10) + answer.strip() + chr(10)
                links = answer_links(tab, name)
                if links:
                    result += "\n## 답에 붙은 주소\n" + "\n".join(links) + "\n"
                from pathlib import Path
                Path(out).expanduser().write_text(result, encoding="utf-8")
                web_stop.record_success(name, prompt)
                return result
            time.sleep(.8)
        last_url = str(tab.js("location.href") or last_url)
        raise g.GeminiWebError(f"{timeout:g}초 안에 응답이 끝나지 않았습니다. ({response_timeout(last_url, str(answer))})")
    except Exception:
        if sent:
            web_stop.record_failed(name, prompt)
        raise
    finally:
        tab.ws.close()
        close_target(target)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    q = sub.add_parser("ask")
    q.add_argument("site", choices=SITES)
    q.add_argument("--prompt-file", required=True)
    q.add_argument("--out", required=True)
    q.add_argument("--timeout", type=float, default=900)
    q.add_argument("--again", action="store_true", help="까닭을 확인한 뒤 같은 질문을 다시 보냄")
    l = sub.add_parser("login")
    l.add_argument("site", choices=SITES)
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "status":
            return status()
        if args.cmd == "login":
            if blocked := web_stop.blocked(args.site):
                print(blocked)
                return 1
            print(f"{args.site}: {login_chatgpt() if args.site == 'chatgpt' else login(args.site)}")
            return 0
        from pathlib import Path
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        ask(args.site, prompt, args.out, args.timeout, args.again)
        print(f"{args.site}: 결과 저장 ({args.out})")
        return 0
    except (g.GeminiWebError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
