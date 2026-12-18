# -*- coding: utf-8 -*-
"""작업용 크롬(9222)의 AIEP 로그인을 확인하고, 풀려 있으면 .env 의 AIEP_ID·AIEP_PW 로 로그인한다.

작업자에게 AIEP 일을 맡기기 전에 총괄이 한 번 부른다(작업자는 여전히 로그인하지 않고 NEED_LOGIN 으로 멈춘다).
내 전용 탭을 백그라운드로 열어 확인·로그인한 뒤 그 탭만 닫는다. 다른 탭은 건드리지 않는다.
계정 값은 화면·기록에 찍지 않는다.

    python aiep_login.py        → ALREADY / LOGGED_IN / NO_CREDENTIALS / FAILED: <화면 글>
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


def _type_into(tab: Tab, selector: str, text: str) -> None:
    """사람이 칸을 눌러 입력하듯: 칸에 포커스 → 비우기 → Input.insertText."""
    tab.js(f"(e=>{{e.focus();e.select&&e.select();}})(document.querySelector({json.dumps(selector)}))")
    tab.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Backspace", "code": "Backspace",
                                        "windowsVirtualKeyCode": 8})
    tab.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace",
                                        "windowsVirtualKeyCode": 8})
    tab.call("Input.insertText", {"text": text})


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
        _type_into(tab, id_sel, uid)
        _type_into(tab, "input[type=password]", pw)
        clicked = _click(tab, "[...document.querySelectorAll('button,input[type=submit]')]"
                              ".find(b=>(b.innerText||b.value||'').trim()==='로그인')")
        if not clicked:
            tab.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter",
                                                "windowsVirtualKeyCode": 13, "text": "\r"})
            tab.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter",
                                                "windowsVirtualKeyCode": 13})
        url = _wait_url(tab, lambda u: LOGIN_HOST not in u and "aiep-courseware.gbe.kr" in u, 30)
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
