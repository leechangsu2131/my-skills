"""ChatGPT(Codex)·Antigravity 브라우저 로그인 단추를 대신 누른다 — UI Automation(uiautomation 패키지 필요).

python login_clicker.py <이메일> [--seconds 180]
OpenAI 로그인 → 'Google 계정으로 계속하기' → 구글 계정 고르기(그 이메일) → 동의 '계속' → Codex '계속'.
Antigravity: 구글 계정 고르기 → 동의 → antigravity.google/oauth-callback 주소를 'CALLBACK <주소>' 로 출력하고 끝.
전화번호 확인이 나오면 넘길 수 없으므로 종료 코드 2로 끝낸다. 구글 비밀번호 화면이면 환경 변수
LOGIN_CLICKER_PASSWORD 로 채우고, 없으면 종료 코드 3. --profile 을 주면 그 크롬 프로필 창에서만 누른다.
--memo: 구글 아닌 메모 계정(게스트 창) — 녹화해 둔 사람 절차(recipes/openai_email_login.json)를 그대로:
이메일 → 계속, 비밀번호 → 계속, 메일로 온 코드(mail_code.py 가 IMAP 으로 꺼냄) → 계속. 코드를 못 꺼내면
'NEED_CODE 사유' 를 출력하고 사람이 코드를 넣을 때까지 기다린다.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
import threading
import time

import uiautomation as auto

import quiet_window

GOOGLE_BUTTONS = ("Google 계정으로 계속", "Continue with Google")
CONTINUE = ("계속", "Continue", "허용", "Allow")
# 구글 '앱 확인'(signin/oauth/v3/firstparty/nativeapp, Antigravity): '취소' / '로그인' 단추 (12-12)
GOOGLE_CONFIRM = CONTINUE + ("로그인", "Sign in")
PHONE = ("전화번호", "휴대전화 번호 확인", "전화 번호를 확인", "phone number", "Verify your phone")
DONE = ("로그인했습니다", "Signed in", "successfully", "성공", "닫아도")


def _aumid(hwnd):
    """창의 원래 작업표시줄 앱 ID — Chrome 은 프로필마다 'Chrome.UserData.Profile23', 기본 프로필은 'Chrome'.
    크롬 프로필 매니저가 묶음용으로 바꿔 둔 창(MySkills.*)은 창에 보관된 원래 값을 읽는다 — 안 그러면
    우리가 연 메일·로그인 창을 못 찾는다(ISSUE-119)."""
    try:
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.GetPropW.argtypes, u.GetPropW.restype = [ctypes.c_void_p, ctypes.c_wchar_p], ctypes.c_void_p
        k.GlobalGetAtomNameW.argtypes = [ctypes.c_ushort, ctypes.c_wchar_p, ctypes.c_int]
        atom = u.GetPropW(int(hwnd), "MySkills.OrigAppId")
        buf = ctypes.create_unicode_buffer(512)
        if atom and k.GlobalGetAtomNameW(int(atom), buf, len(buf)) and buf.value:
            return buf.value
    except Exception:
        pass
    try:
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or "")
    except Exception:
        return ""


LAST_CLICK = None  # 같은 곳 헛누름 세기용
OLD_WINDOWS = set()  # --profile 일 때 시작 순간 그 프로필의 창들 — 새로 열린 로그인 창만 본다(12-12)
STALE = set()  # 시작 전부터 열려 있던 Antigravity 콜백 탭의 옛 코드
SEEN = set()  # 본 주소(물음표 앞) — 시간이 다 됐을 때 무엇을 봤는지 알려 준다
PROFILE_ID = ""  # main 에서 채움: 이 프로필 창에서만 누른다(다른 프로필에 남은 옛 로그인 탭을 누르면 계정이 뒤섞임)


FRONTED = {}  # 창 → 마지막으로 앞으로 가져온 시각


def _doc_url(doc):
    try:
        vp = doc.GetPattern(auto.PatternId.ValuePattern)
        return (vp.Value if vp else "") or ""
    except Exception:
        return ""


def _bring_front(hwnd):
    """그리게만 하면 되므로 되도록 안 보이게(ISSUE-120), 안 될 때만 앞으로."""
    if not quiet_window.draw(hwnd):
        quiet_window.bring_front(hwnd)


def _pages():
    for w in auto.GetRootControl().GetChildren():
        if not w.ClassName.startswith("Chrome_WidgetWin"):
            continue
        if PROFILE_ID and _aumid(w.NativeWindowHandle) != PROFILE_ID:
            continue
        if w.NativeWindowHandle in OLD_WINDOWS:   # 시작 전부터 있던 창(옛 로그인·작업자 대화)은 건드리지 않는다
            continue
        quiet_window.keep(w.NativeWindowHandle)
        docs = [d for d, _ in auto.WalkControl(w, maxDepth=12) if d.ControlTypeName == "DocumentControl"]
        if not any(_doc_url(d) for d in docs) and time.time() - FRONTED.get(w.NativeWindowHandle, 0) > 8:
            # 뒤에 있거나 최소화된 창은 Chrome 이 페이지를 안 그려 접근성에 안 보인다 → 앞으로(8초에 한 번).
            # SetActive 만으로는 Windows 포그라운드 제한에 막힌다 — 입력 스레드를 잠시 잇는다(12-12 개인 계정 5개 실패)
            FRONTED[w.NativeWindowHandle] = time.time()
            _bring_front(w.NativeWindowHandle)
            time.sleep(1.5)
            docs = [d for d, _ in auto.WalkControl(w, maxDepth=12) if d.ControlTypeName == "DocumentControl"]
        # 창 안에 문서가 여럿(측면 패널 등) — 주소가 있는 문서만 본다.
        for doc in docs:
            if doc.ControlTypeName != "DocumentControl":
                continue
            vp = doc.GetPattern(auto.PatternId.ValuePattern)
            url = (vp.Value if vp else "") or ""
            if url:
                SEEN.add(url.split("?")[0][:80])
            if any(k in url for k in LOGIN_HOSTS):
                yield w, doc, url


def _controls(doc):
    out = []
    for c, _ in auto.WalkControl(doc, maxDepth=30):
        if c.Name and c.Name.strip():
            out.append(c)
    return out


def _click(c, why):
    global LAST_CLICK
    try:
        name = c.Name[:40]  # 누른 뒤엔 페이지가 바뀌어 요소를 못 읽는다 — 미리 읽어 둔다
    except Exception:
        return False
    try:
        # 마우스 클릭은 창이 뒤에 있으면 안 눌린다 → 접근성 Invoke 먼저, 안 되면 클릭.
        pattern = c.GetPattern(auto.PatternId.InvokePattern)
        if pattern:
            pattern.Invoke()
        else:   # 진짜 마우스 — 안 보이게 잘라 둔 창이면 그 자리의 다른 창이 눌리므로 먼저 앞으로
            quiet_window.reveal(c.GetTopLevelControl().NativeWindowHandle)
            c.Click(simulateMove=False, waitTime=0.3)
        print(f"눌렀음: {why} — {name!r}", flush=True)
        LAST_CLICK = (why, name)
        return True
    except Exception as exc:  # 창이 사라지는 등
        if "-2147220991" in str(exc):  # '이벤트에서 가입자를 불러낼 수 없음' — 눌리고 페이지가 바뀌며 나는 오류(12-12)
            print(f"눌렀음(페이지 넘어감): {why} — {name!r}", flush=True)
            LAST_CLICK = (why, name)
            return True
        print(f"누르기 실패: {why} ({exc})", flush=True)
        return False


MEMO = False
STARTED = None      # 클리커 시작 시각(UTC) — 이보다 먼저 온 코드 메일은 옛것
CODE_STATE = {}     # 'tried': 코드 꺼내기를 이미 했음(못 꺼냈으면 사람 몫)
FILLS = {}          # 페이지별 채운 횟수


def _fill(w, box, text, url):
    """입력란 채우기 — 접근성 SetValue 만. 키보드로 치면 사람이 쓰던 다른 창에 글자가 들어갈 수 있다(12-13).
    OpenAI 입력란은 SetValue 로 넘어가는 것을 확인(12-13 이메일 화면). 값은 출력하지 않는다."""
    FILLS[url] = FILLS.get(url, 0) + 1
    vp = box.GetPattern(auto.PatternId.ValuePattern)
    if vp:
        vp.SetValue(text)


def _memo_step(w, ctrls, url, email):
    """메모 계정 OpenAI 로그인 화면 하나. 처리했으면 결과, 이 화면이 아니면 False."""
    if "auth.openai.com" not in url and "openai.com/log-in" not in url:
        return False
    edits = [c for c in ctrls if c.ControlTypeName == "EditControl"]
    if any(k in c.Name for c in ctrls for k in ("시도가 너무 많습니다", "Too many")):
        return "wrong"   # 12-13 makemusicals: 옛 코드를 거듭 넣어 막힘
    if FILLS.get(url) and any(k in c.Name for c in ctrls for k in ("올바르지 않습니다", "Incorrect email", "Wrong email", "잘못된 코드", "Incorrect code", "유효하지 않", "invalid", "Invalid")):
        return "wrong"   # 다시 넣으면 계정이 잠길 수 있다 — 바로 멈춤(12-13 lee2131 8번 거듭 넣음)
    nxt = next((c for c in ctrls if c.ControlTypeName == "ButtonControl" and c.Name.strip() in ("계속", "Continue")), None)
    if "email-verification" in url:
        box = next((c for c in edits if any(k in c.Name for k in ("코드", "Code", "code"))), edits[0] if edits else None)
        if not box or not nxt:
            return None
        if not CODE_STATE.get("tried"):
            CODE_STATE["tried"] = True
            import mail_code
            print("메일함에서 코드 찾는 중…", flush=True)
            code, why = mail_code.wait_code(email, mail_code._env(), STARTED, wait=120)
            if not code:
                print(f"NEED_CODE {why} — 메일에서 코드를 보고 창에 직접 넣으세요(기다림)", flush=True)
                quiet_window.reveal(w.NativeWindowHandle)
            CODE_STATE["code"] = code
        if not CODE_STATE.get("code"):
            return None   # 사람이 넣는 중 — 기다린다
        if CODE_STATE.get("pressed"):   # 코드는 한 번만 넣는다. 15초 지나도 이 화면이면 틀린 코드로 보고 멈춤(12-13)
            return "wrong" if time.time() - CODE_STATE["pressed"] > 15 else None
        CODE_STATE["pressed"] = time.time()
        _fill(w, box, CODE_STATE["code"], url)
        return "clicked" if _click(nxt, "메일 코드 넣고 계속") else None
    if "password" in url:
        password = os.environ.get("LOGIN_CLICKER_PASSWORD", "")
        if not password:   # 메모 계정은 사람이 넣으면 되므로 끊지 않고 기다린다
            if not CODE_STATE.get("pw_told"):
                CODE_STATE["pw_told"] = True
                print("NEED_PASSWORD .env 에 이 계정 비밀번호가 없음 — 창에 직접 넣으세요(기다림)", flush=True)
                quiet_window.reveal(w.NativeWindowHandle)
            return None
        box = next((c for c in edits if any(k in c.Name for k in ("비밀번호", "Password"))), edits[0] if edits else None)
        if box and nxt:
            _fill(w, box, password, url)
            return "clicked" if _click(nxt, "비밀번호 넣고 계속") else None
        return None
    if "log-in" in url or "sign" in url:
        box = next((c for c in edits if any(k in c.Name for k in ("이메일", "Email", "email"))), edits[0] if edits else None)
        if box and nxt:
            _fill(w, box, email, url)
            return "clicked" if _click(nxt, "이메일 넣고 계속") else None
    return None


def step(email):
    """한 번 훑어 할 일이 있으면 한다. 'phone' / 'done' / 'clicked' / None."""
    for w, doc, url in _pages():
        ctrls = _controls(doc)
        if "antigravity.google/oauth-callback" in url:
            # Antigravity(`agy login --no-browser`): 주소창에선 code 가 지워지고 화면에 '4/0…' 코드가 글자로 보인다(12-12).
            # 부르는 쪽(delegate.py)이 그 코드를 agy 표준 입력에 붙여 넣는다.
            code = next((c.Name.strip() for c in ctrls if c.ControlTypeName == "TextControl"
                         and c.Name.strip().startswith("4/") and " " not in c.Name.strip()), "")
            if email is None:  # 시작 때 한 번: 전에 열린 탭의 옛 코드는 기억해 두고 쓰지 않는다
                STALE.add(code)
                continue
            if code and code not in STALE:
                print(f"CALLBACK {code}", flush=True)
                return "done"
            continue
        if email is None:
            continue
        text = " ".join(c.Name for c in ctrls)
        if any(k.lower() in text.lower() for k in PHONE):
            return "phone"
        if "1455" in url or ("openai.com" in url and any(k in text for k in DONE) and "log-in" not in url):
            return "done"
        if MEMO:
            result = _memo_step(w, ctrls, url, email)
            if result is not False:
                return result
            continue   # 메모 계정은 구글 화면을 누르지 않는다
        buttons = [c for c in ctrls if c.ControlTypeName in ("ButtonControl", "HyperlinkControl", "ListItemControl")]
        if "openai.com/log-in" in url or "openai.com/sign" in url:
            for c in buttons:
                if any(k in c.Name for k in GOOGLE_BUTTONS):
                    _bring_front(w.NativeWindowHandle)
                    return "clicked" if _click(c, "Google 로 계속") else None
        if "accounts.google.com" in url and "challenge/pwd" in url:
            # 구글 비밀번호 화면: 환경 변수 LOGIN_CLICKER_PASSWORD(부르는 쪽이 중앙 .env 에서 넘김)로 채운다. 값은 출력하지 않는다.
            password = os.environ.get("LOGIN_CLICKER_PASSWORD", "")
            if not password:
                return "need_password"
            box = next((c for c in ctrls if c.ControlTypeName == "EditControl"), None)
            nxt = next((c for c in buttons if c.Name.strip() in ("다음", "Next")), None)
            if box and nxt:
                _bring_front(w.NativeWindowHandle)
                vp = box.GetPattern(auto.PatternId.ValuePattern)
                if vp:
                    vp.SetValue(password)
                else:
                    quiet_window.reveal(w.NativeWindowHandle)
                    box.Click(simulateMove=False)
                    auto.SendKeys(password, interval=0.01, waitTime=0.1)
                return "clicked" if _click(nxt, "비밀번호 넣고 다음") else None
        if "accounts.google.com" in url:
            for c in buttons:  # 동의·앱 확인 화면에도 이메일이 보이므로 '계속'·'로그인'을 먼저
                if c.Name.strip() in GOOGLE_CONFIRM:
                    _bring_front(w.NativeWindowHandle)
                    return "clicked" if _click(c, "구글 동의 계속") else None
            # 계정 고르기 화면: 이메일이 적힌 링크(Invoke 됨)를 먼저, 없으면 목록 칸
            picks = sorted((c for c in ctrls if email.lower() in c.Name.lower()),
                           key=lambda c: ("HyperlinkControl", "ButtonControl", "ListItemControl", "TextControl").index(c.ControlTypeName)
                           if c.ControlTypeName in ("HyperlinkControl", "ButtonControl", "ListItemControl", "TextControl") else 9)
            for c in picks[:1]:
                if c.ControlTypeName in ("ButtonControl", "HyperlinkControl", "ListItemControl", "TextControl"):
                    _bring_front(w.NativeWindowHandle)
                    return "clicked" if _click(c, "구글 계정 고르기") else None
        for c in buttons:  # 동의·Codex '계속'
            if c.Name.strip() in CONTINUE:
                _bring_front(w.NativeWindowHandle)
                return "clicked" if _click(c, "계속") else None
    return None


STOP = threading.Event()   # 부르는 쪽(delegate)이 로그인이 끝났다고 알림
LOGIN_HOSTS = ("openai.com", "accounts.google.com", "localhost:1455", "127.0.0.1:1455", "antigravity.google")


def _watch_parent():
    """부르는 쪽이 표준 입력을 닫으면(끝났거나 꺼졌으면) 정리하고 끝낸다 — 바로 죽이면 잘라 둔 창이 점으로 남는다."""
    sys.stdin.read()
    STOP.set()
    time.sleep(8)   # 큰 줄기가 메일을 기다리는 중이면 못 듣는다 → 모양만 되돌리고 끝
    quiet_window.restore_all()
    os._exit(0)


def _clean_up(caught, code):
    """우리가 연 창을 닫는다. 로그인 화면이 아니거나, 못 끝냈는데 사람이 보고 있는 창은 둔다."""
    try:
        mail = sys.modules.get("webmail_code")
        if mail:
            mail.close()
        front = ctypes.windll.user32.GetForegroundWindow()
        for w in auto.GetRootControl().GetChildren():
            hwnd = w.NativeWindowHandle
            if hwnd not in caught or (code != 0 and hwnd == front):
                continue
            urls = [u for u in (_doc_url(d) for d, _ in auto.WalkControl(w, maxDepth=12) if d.ControlTypeName == "DocumentControl") if u]
            if urls and all(any(k in u.split("?")[0] for k in LOGIN_HOSTS) for u in urls):
                w.GetWindowPattern().Close()
    except Exception as exc:
        print(f"창 정리 건너뜀: {type(exc).__name__}", flush=True)
    finally:
        quiet_window.restore_all()


def main(argv=None):
    caught = []
    code = 1
    try:
        code = _main(argv, caught)
        return code
    finally:
        _clean_up(caught[0].found if caught else [], code)


def _main(argv, caught):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("email")
    ap.add_argument("--profile", default="", help="크롬 프로필 폴더(예: 'Profile 23', 'Default') — 주면 그 창만")
    ap.add_argument("--seconds", type=int, default=180)
    ap.add_argument("--memo", action="store_true", help="구글 아닌 메모 계정: 이메일·비밀번호·메일 코드로 로그인")
    ap.add_argument("--parent", action="store_true", help="delegate 가 부를 때: 표준 입력이 닫히면 정리하고 끝")
    a = ap.parse_args(argv)
    if a.parent:
        threading.Thread(target=_watch_parent, daemon=True).start()
    global PROFILE_ID, MEMO, STARTED
    from datetime import datetime, timedelta, timezone
    MEMO = a.memo
    STARTED = datetime.now(timezone.utc) - timedelta(seconds=60)
    if a.profile:
        PROFILE_ID = "Chrome" if a.profile == "Default" else "Chrome.UserData." + a.profile.replace(" ", "")
    if PROFILE_ID:   # 부르는 쪽이 로그인 링크를 새 창으로 열기 전에 지금 창들을 기억
        OLD_WINDOWS.update(w.NativeWindowHandle for w in auto.GetRootControl().GetChildren()
                           if w.ClassName.startswith("Chrome_WidgetWin") and _aumid(w.NativeWindowHandle) == PROFILE_ID)
    if MEMO:   # 게스트 창은 프로필 구분이 없다 → 지금 있는 크롬 창 전부를 옛것으로(12-13: 옛 게스트 창의 '틀림' 글자를 보고 멈춤)
        OLD_WINDOWS.update(w.NativeWindowHandle for w in auto.GetRootControl().GetChildren()
                           if w.ClassName.startswith("Chrome_WidgetWin"))
    if MEMO:   # 코드 메일을 어디서 읽을지 정하고, 웹메일이면 받은편지함을 미리 열어 코드 메일 수를 세어 둔다(그보다 늘면 새 메일)
        try:
            import mail_code
            mail_code.prepare(a.email, mail_code._env())
        except Exception as exc:
            print(f"메일함 준비 실패: {type(exc).__name__} {str(exc)[:80]}", flush=True)
    mine = PROFILE_ID or ("Chrome.UserData.GuestProfile" if MEMO else "")
    if mine:   # 곧 부르는 쪽이 여는 로그인 창을 잡아 안 보이게(ISSUE-120)
        caught.append(quiet_window.catch(lambda h: _aumid(h) == mine))
    print("READY", flush=True)
    try:
        step(None)  # 옛 콜백 코드만 모은다(아무것도 누르지 않음)
    except Exception as exc:  # 창이 바뀌는 중(COM -2147220991) — 옛 코드 모으기는 건너뛰어도 됨(12-13 yi2131 에서 죽음)
        print(f"처음 훑기 건너뜀: {type(exc).__name__}", flush=True)
    end = time.time() + a.seconds
    last, same = None, 0
    while time.time() < end:
        if STOP.is_set():
            return 0
        try:
            result = step(a.email)
        except Exception as exc:  # 화면이 바뀌는 중 요소가 사라짐(COM 오류) — 다음 번에 다시 본다 (12-12 162 에서 죽음)
            print(f"다시 봄: {type(exc).__name__}", flush=True)
            result = None
        if result == "clicked":
            same = same + 1 if LAST_CLICK == last else 0
            last = LAST_CLICK
            if same >= 6:  # 같은 곳만 헛누름 = 모르는 화면 (12-12 앱 확인 화면에서 5분 헛돎)
                print(f"같은 곳만 거듭 누름({last!r}) — 모르는 화면이라 멈춤", flush=True)
                return 4
        if result == "wrong":
            print("비밀번호(또는 코드)가 틀렸다고 나옴 — 계정 잠김 막으려 멈춤. .env 값 확인", flush=True)
            return 5
        if result == "phone":
            print("전화번호 확인 화면 — 이 계정은 자동으로 못 넘김", flush=True)
            return 2
        if result == "done":
            return 0
        if result == "need_password":
            print("비밀번호 화면 — .env 에 비밀번호가 없어 멈춤", flush=True)
            return 3
        time.sleep(2 if result == "clicked" else 1.5)
    new = [w for w in auto.GetRootControl().GetChildren() if w.ClassName.startswith("Chrome_WidgetWin")
           and (not PROFILE_ID or _aumid(w.NativeWindowHandle) == PROFILE_ID) and w.NativeWindowHandle not in OLD_WINDOWS]
    print(f"{a.seconds}초 동안 아는 화면을 못 찾음 — 새 창 {len(new)}개 ({', '.join(w.Name[:40] for w in new) or '없음'}), "
          f"읽힌 주소: {', '.join(sorted(SEEN)) or '없음(페이지가 안 그려짐 — 창이 가려졌거나 최소화)'}", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
