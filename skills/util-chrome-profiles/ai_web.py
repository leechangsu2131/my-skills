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

g.PORT = 9225
g.BASE = f"http://127.0.0.1:{g.PORT}"
ACCOUNT = "1"
SITES = {
    "grok": {"url": "https://grok.com/", "host": "grok.com"},
    "deepseek": {"url": "https://chat.deepseek.com/", "host": "chat.deepseek.com"},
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


def prompt_matches(actual: str, expected: str) -> bool:
    # contenteditable.innerText omits one terminal line break in Chromium.
    return actual == expected or (expected.endswith("\n") and actual == expected[:-1])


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


def enable_reasoning(tab) -> str:
    return str(tab.js("((src)=>{const re=new RegExp(src,'i');const e=[...document.querySelectorAll('button,[role=button],[aria-pressed]')].find(x=>{const r=x.getBoundingClientRect();return r.width>0&&r.height>0&&re.test((x.innerText||x.getAttribute('aria-label')||'').trim())});if(!e)return '';const label=(e.innerText||e.getAttribute('aria-label')||'').trim();const state=(e.getAttribute('aria-pressed')||e.getAttribute('data-state')||'').toLowerCase();const checked=e.getAttribute('aria-checked')==='true'||!!e.querySelector('input:checked');if(state==='true'||state==='on'||state==='checked'||checked||/selected|active/i.test(e.className))return label+' (이미 켜짐)';e.click();return label+' (켬)'})(" + json.dumps(r"(DeepThink|Deep Think|Think harder|Reasoning|가장 깊게 생각|깊게 생각|깊은 생각)") + ")", user_gesture=True) or "")


def login_state(tab, site: dict) -> bool:
    url = str(tab.js("location.href") or "")
    if site["host"] not in url or not tab.js("!!document.querySelector('textarea,[contenteditable=true]')"):
        return False
    return not bool(tab.js("[...document.querySelectorAll('button,a,[role=button]')].some(e=>{const r=e.getBoundingClientRect();const t=(e.innerText||e.getAttribute('aria-label')||'').trim();return r.width>0&&/^(sign in|log in|로그인)$/i.test(t)})"))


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
            print(f"{name}: {'로그인됨' if login_state(tab, site) else '로그인 안 됨'}")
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


def ask(name: str, prompt: str, out: str, timeout: float = 900) -> str:
    if not prompt.strip():
        raise g.GeminiWebError("지시문이 비어 있습니다.")
    target = open_background(SITES[name]["url"])
    tab = attach(target, timeout=8)
    try:
        end = time.monotonic() + min(timeout, 90)
        while time.monotonic() < end:
            if login_state(tab, SITES[name]):
                break
            time.sleep(.5)
        else:
            raise g.GeminiWebError(f"{name}: 로그인 안 됨")
        deadline = time.monotonic() + min(timeout, 60)
        while time.monotonic() < deadline:
            info = composer_info(tab)
            if info:
                break
            time.sleep(.5)
        else:
            raise g.GeminiWebError("새 대화 입력칸을 찾지 못했습니다.")
        reasoning = enable_reasoning(tab)
        reasoning = reasoning or "사용 가능한 생각 방식 단추 없음"
        selector = info["selector"]
        baseline = body_text(tab)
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
        end = time.monotonic() + timeout
        prior, changed_at = "", None
        while time.monotonic() < end:
            body = body_text(tab)
            answer = tab.js(DEEPSEEK_ANSWER if name == "deepseek" else "(() => {const all=[...document.querySelectorAll('[data-testid=assistant-message], [data-message-author-role=assistant], [data-testid*=assistant], .message-bubble, .response-content')];return all.length?all[all.length-1].innerText:''})()") or ""
            if not answer and name != "deepseek":
                answer = body[len(baseline):].strip() if body.startswith(baseline) else ""
            answer = clean_answer(str(answer), name)
            # 딥시크는 답보다 먼저 생각 과정이 보인다. 그 글과 옛 대화 제목 속의 '한도' 는 안내가 아니다.
            ours = (baseline, str(tab.js(DEEPSEEK_THINKING) or "")) if name == "deepseek" else ()
            if (line := limit_text(body, prompt, answer, *ours)) and not answer:
                raise g.GeminiWebError(line)
            busy = bool(tab.js("!!document.querySelector('[aria-label*=Stop],[aria-label*=stop],[aria-label*=중지],[data-testid*=stop]')"))
            if name == "deepseek":
                busy = str(tab.js(DEEPSEEK_SEND_ICON) or "") != idle_icon
            if answer and answer != prior:
                prior, changed_at = str(answer), time.monotonic()
            elif changed_at is not None and answer_complete(busy, bool(answer), time.monotonic() - changed_at):
                result = f"생각 방식: {reasoning}\n\n{answer.strip()}\n"
                from pathlib import Path
                Path(out).expanduser().write_text(result, encoding="utf-8")
                return result
            time.sleep(.8)
        raise g.GeminiWebError(f"{timeout:g}초 안에 응답이 끝나지 않았습니다.")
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
    l = sub.add_parser("login")
    l.add_argument("site", choices=SITES)
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "status":
            return status()
        if args.cmd == "login":
            print(f"{args.site}: {login(args.site)}")
            return 0
        from pathlib import Path
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        ask(args.site, prompt, args.out, args.timeout)
        print(f"{args.site}: 결과 저장 ({args.out})")
        return 0
    except (g.GeminiWebError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
