"""ChatGPT(Codex) 브라우저 로그인 단추를 대신 누른다 — UI Automation(uiautomation 패키지 필요).

python login_clicker.py <이메일> [--seconds 180]
OpenAI 로그인 → 'Google 계정으로 계속하기' → 구글 계정 고르기(그 이메일) → 동의 '계속' → Codex '계속'.
전화번호 확인이 나오면 넘길 수 없으므로 종료 코드 2로 끝낸다. 구글 비밀번호 화면이면 환경 변수
LOGIN_CLICKER_PASSWORD 로 채우고, 없으면 종료 코드 3. --profile 을 주면 그 크롬 프로필 창에서만 누른다.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import uiautomation as auto

GOOGLE_BUTTONS = ("Google 계정으로 계속", "Continue with Google")
CONTINUE = ("계속", "Continue", "허용", "Allow")
PHONE = ("전화번호", "휴대전화 번호 확인", "전화 번호를 확인", "phone number", "Verify your phone")
DONE = ("로그인했습니다", "Signed in", "successfully", "성공", "닫아도")


def _aumid(hwnd):
    """창의 작업표시줄 앱 ID — Chrome 은 프로필마다 'Chrome.UserData.Profile23', 기본 프로필은 'Chrome'."""
    try:
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or "")
    except Exception:
        return ""


PROFILE_ID = ""  # main 에서 채움: 이 프로필 창에서만 누른다(다른 프로필에 남은 옛 로그인 탭을 누르면 계정이 뒤섞임)


def _pages():
    for w in auto.GetRootControl().GetChildren():
        if not w.ClassName.startswith("Chrome_WidgetWin"):
            continue
        if PROFILE_ID and _aumid(w.NativeWindowHandle) != PROFILE_ID:
            continue
        try:
            w.SetActive()  # 뒤에 있거나 최소화된 창은 페이지 접근성이 안 보인다
        except Exception:
            pass
        # 창 안에 문서가 여럿(측면 패널 등) — 주소가 있는 문서만 본다.
        for doc, _ in auto.WalkControl(w, maxDepth=12):
            if doc.ControlTypeName != "DocumentControl":
                continue
            vp = doc.GetPattern(auto.PatternId.ValuePattern)
            url = (vp.Value if vp else "") or ""
            if any(k in url for k in ("openai.com", "accounts.google.com", "localhost:1455", "127.0.0.1:1455")):
                yield w, doc, url


def _controls(doc):
    out = []
    for c, _ in auto.WalkControl(doc, maxDepth=30):
        if c.Name and c.Name.strip():
            out.append(c)
    return out


def _click(c, why):
    try:
        # 마우스 클릭은 창이 뒤에 있으면 안 눌린다 → 접근성 Invoke 먼저, 안 되면 클릭.
        pattern = c.GetPattern(auto.PatternId.InvokePattern)
        if pattern:
            pattern.Invoke()
        else:
            c.Click(simulateMove=False, waitTime=0.3)
        print(f"눌렀음: {why} — {c.Name[:40]!r}", flush=True)
        return True
    except Exception as exc:  # 창이 사라지는 등
        print(f"누르기 실패: {why} ({exc})", flush=True)
        return False


def step(email):
    """한 번 훑어 할 일이 있으면 한다. 'phone' / 'done' / 'clicked' / None."""
    for w, doc, url in _pages():
        ctrls = _controls(doc)
        text = " ".join(c.Name for c in ctrls)
        if any(k.lower() in text.lower() for k in PHONE):
            return "phone"
        if "1455" in url or ("openai.com" in url and any(k in text for k in DONE) and "log-in" not in url):
            return "done"
        buttons = [c for c in ctrls if c.ControlTypeName in ("ButtonControl", "HyperlinkControl", "ListItemControl")]
        if "openai.com/log-in" in url or "openai.com/sign" in url:
            for c in buttons:
                if any(k in c.Name for k in GOOGLE_BUTTONS):
                    w.SetActive()
                    return "clicked" if _click(c, "Google 로 계속") else None
        if "accounts.google.com" in url and "challenge/pwd" in url:
            # 구글 비밀번호 화면: 환경 변수 LOGIN_CLICKER_PASSWORD(부르는 쪽이 중앙 .env 에서 넘김)로 채운다. 값은 출력하지 않는다.
            password = os.environ.get("LOGIN_CLICKER_PASSWORD", "")
            if not password:
                return "need_password"
            box = next((c for c in ctrls if c.ControlTypeName == "EditControl"), None)
            nxt = next((c for c in buttons if c.Name.strip() in ("다음", "Next")), None)
            if box and nxt:
                w.SetActive()
                vp = box.GetPattern(auto.PatternId.ValuePattern)
                if vp:
                    vp.SetValue(password)
                else:
                    box.Click(simulateMove=False)
                    auto.SendKeys(password, interval=0.01, waitTime=0.1)
                return "clicked" if _click(nxt, "비밀번호 넣고 다음") else None
        if "accounts.google.com" in url:
            for c in buttons:  # 동의 화면에도 이메일이 보이므로 '계속'을 먼저
                if c.Name.strip() in CONTINUE:
                    w.SetActive()
                    return "clicked" if _click(c, "구글 동의 계속") else None
            # 계정 고르기 화면: 이메일이 적힌 링크(Invoke 됨)를 먼저, 없으면 목록 칸
            picks = sorted((c for c in ctrls if email.lower() in c.Name.lower()),
                           key=lambda c: ("HyperlinkControl", "ButtonControl", "ListItemControl", "TextControl").index(c.ControlTypeName)
                           if c.ControlTypeName in ("HyperlinkControl", "ButtonControl", "ListItemControl", "TextControl") else 9)
            for c in picks[:1]:
                if c.ControlTypeName in ("ButtonControl", "HyperlinkControl", "ListItemControl", "TextControl"):
                    w.SetActive()
                    return "clicked" if _click(c, "구글 계정 고르기") else None
        for c in buttons:  # 동의·Codex '계속'
            if c.Name.strip() in CONTINUE:
                w.SetActive()
                return "clicked" if _click(c, "계속") else None
    return None


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("email")
    ap.add_argument("--profile", default="", help="크롬 프로필 폴더(예: 'Profile 23', 'Default') — 주면 그 창만")
    ap.add_argument("--seconds", type=int, default=180)
    a = ap.parse_args(argv)
    global PROFILE_ID
    if a.profile:
        PROFILE_ID = "Chrome" if a.profile == "Default" else "Chrome.UserData." + a.profile.replace(" ", "")
    end = time.time() + a.seconds
    while time.time() < end:
        result = step(a.email)
        if result == "phone":
            print("전화번호 확인 화면 — 이 계정은 자동으로 못 넘김", flush=True)
            return 2
        if result == "done":
            return 0
        if result == "need_password":
            print("구글 비밀번호 화면 — .env 에 비밀번호가 없어 멈춤", flush=True)
            return 3
        time.sleep(2 if result == "clicked" else 1.5)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
