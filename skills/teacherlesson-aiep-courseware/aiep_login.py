# -*- coding: utf-8 -*-
"""작업용 크롬(9222)의 AIEP 로그인을 확인하고, 풀려 있으면 .env 의 AIEP_ID·AIEP_PW 로 로그인한다.

작업자에게 AIEP 일을 맡기기 전에 총괄이 한 번 부른다(작업자는 여전히 로그인하지 않고 NEED_LOGIN 으로 멈춘다).
내 전용 탭을 백그라운드로 열어 확인·로그인한 뒤 그 탭만 닫는다. 다른 탭은 건드리지 않는다.
계정 값은 화면·기록에 찍지 않는다.

    python aiep_login.py        → ALREADY / LOGGED_IN / NO_CREDENTIALS / SESSION_ELSEWHERE / FAILED: <화면 글>
    python aiep_login.py --takeover  → 다른 곳에 남은 접속을 끊고 새로 로그인(선생님이 그러라고 한 때만)
종료 코드: 로그인 상태면 0, 아니면 1.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

_HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(next(p / "_shared" for p in _HERE.parents if (p / "_shared" / "cdp_tab.py").is_file())))
from cdp_tab import Tab  # noqa: E402
from skill_env import env_values  # noqa: E402

CHECK_URL = "https://aiep-courseware.gbe.kr/course/list?my=true"
LOGIN_HOST = "aiep-auth.gbe.kr/login"


def _wait_url(tab: Tab, pred, timeout: float) -> str:
    end = time.time() + timeout
    url = ""
    while time.time() < end:
        url = tab.js("location.href") or ""
        if pred(url):
            return url
        time.sleep(0.5)
    return url


def _type_into(tab: Tab, selector: str, text: str) -> bool:
    """사람이 칸을 눌러 입력하듯: 칸에 포커스 → 비우기 → Input.insertText. 칸 값이 text 와 같으면 True.

    크롬에 저장된 아이디는 첫 키 입력 때에야 칸 값으로 나타나므로(그 전엔 빈 값) 키를 누른 뒤 한 번 더 비운다(ISSUE-003).
    """
    tab.js(f"(e=>{{e.focus();e.select&&e.select();}})(document.querySelector({json.dumps(selector)}))")
    tab.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Backspace", "code": "Backspace",
                                        "windowsVirtualKeyCode": 8})
    tab.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace",
                                        "windowsVirtualKeyCode": 8})
    tab.js("(e=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,'');"
           "e.dispatchEvent(new Event('input',{bubbles:true}));e.focus();})"
           f"(document.querySelector({json.dumps(selector)}))")
    tab.call("Input.insertText", {"text": text})
    time.sleep(0.3)
    return tab.js(f"document.querySelector({json.dumps(selector)}).value") == text


def _click(tab: Tab, js_elem: str) -> bool:
    box = tab.js(f"(()=>{{const e={js_elem}; if(!e) return null; e.scrollIntoView({{block:'center'}});"
                 "const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];})()")
    if not box:
        return False
    x, y = box
    for t in ("mousePressed", "mouseReleased"):
        tab.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1})
    return True


def main() -> int:
    env = env_values()
    uid, pw = env.get("AIEP_ID", ""), env.get("AIEP_PW", "")
    tab = Tab.new(CHECK_URL)
    try:
        tab.wait_ready()
        url = _wait_url(tab, lambda u: "aiep-courseware.gbe.kr" in u or LOGIN_HOST in u, 20)
        time.sleep(1.5)  # 로그인 화면으로 넘어가는 리다이렉트를 기다림
        url = tab.js("location.href") or url
        if LOGIN_HOST not in url:
            print("ALREADY")
            return 0
        if not uid or not pw:
            print("NO_CREDENTIALS (.env 에 AIEP_ID·AIEP_PW 없음)")
            return 1
        _wait_url(tab, lambda u: bool(tab.js("!!document.querySelector('input[type=password]')")), 15)
        id_sel = "input:not([type=password]):not([type=hidden]):not([type=checkbox])"
        if not (_type_into(tab, id_sel, uid) and _type_into(tab, "input[type=password]", pw)):
            print("FAILED: 아이디·비밀번호 칸에 값이 그대로 안 들어감 — 로그인을 누르지 않음")
            return 1
        clicked = _click(tab, "[...document.querySelectorAll('button,input[type=submit]')]"
                              ".find(b=>(b.innerText||b.value||'').trim()==='로그인')")
        if not clicked:
            tab.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter",
                                                "windowsVirtualKeyCode": 13, "text": "\r"})
            tab.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter",
                                                "windowsVirtualKeyCode": 13})
        done = lambda u: LOGIN_HOST not in u and "aiep-courseware.gbe.kr" in u  # noqa: E731
        asked = "document.body.innerText.includes('기존에 로그인 되어있는 계정')"
        url = _wait_url(tab, lambda u: done(u) or bool(tab.js(asked)), 30)
        if not done(url) and tab.js(asked):
            if "--takeover" not in sys.argv[1:]:
                print("SESSION_ELSEWHERE (다른 곳에 접속이 남음 — 끊어도 되면 --takeover)")
                return 1
            if not _click(tab, "[...document.querySelectorAll('button')]"
                               ".find(b=>b.innerText.trim()==='새로 로그인' && b.offsetParent)"):
                print("FAILED: '새로 로그인' 단추를 못 찾음")
                return 1
            url = _wait_url(tab, done, 30)
        if LOGIN_HOST in url or "aiep-courseware.gbe.kr" not in url:
            msg = (tab.js("document.body.innerText.slice(0,300)") or "").replace("\n", " / ")
            print(f"FAILED: {msg}")
            return 1
        print("LOGGED_IN")
        return 0
    finally:
        tab.close()


if __name__ == "__main__":
    sys.exit(main())
