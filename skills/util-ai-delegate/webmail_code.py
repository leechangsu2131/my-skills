"""웹메일에서 OpenAI(ChatGPT) 로그인 코드를 꺼낸다 — IMAP 이 안 되는 메일(교육넷 gyo6.net, 핫메일) (12-13 녹화).

메일 전용 크롬(my-skills-data/util-ai-delegate/mail-browser — 평소 크롬과 따로, 로그인이 남음)을 새 창으로 열고
받은편지함에서 'ChatGPT·OpenAI + code' 메일을 찾는다. uiautomation 이 있는 Python(C:\\Python313)에서 돈다.

- prepare(주소): 로그인을 시작하기 **전에** 받은편지함을 열고 코드 메일 수를 세어 둔다.
- wait_code(주소): 그 수보다 많아지면 맨 위(가장 새) 메일의 코드. 제목·미리보기에 없으면 열어서 본문에서 찾는다.
교육넷은 로그인이 금방 풀리므로 녹화한 순서대로 다시 로그인한다:
  loginForm.do(아이디 입력·비밀번호 입력 → 로그인) → '다음에 변경'(비밀번호 바꾸라는 화면) → 웹메일.
핫메일은 '로그인 상태 유지'로 남아 있다. 풀리면 2단계 코드(다른 메일)가 필요해 사람에게 맡긴다(NEED_LOGIN).
비밀번호는 중앙 .env 에서만 읽고 출력하지 않는다.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import uiautomation as auto

import quiet_window

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
import naver_login  # noqa: E402

GYO6 = {"inbox": "https://webmail.gyo6.net/mainFrame.crd", "host": "webmail.gyo6.net",
        "login": "https://www.gyo6.net/po/main/loginForm.do", "row": "DataItemControl"}
OUTLOOK = {"inbox": "https://outlook.live.com/mail/0/", "host": "outlook.live.com", "row": "ListItemControl"}
# 네이버: 2단계 인증을 못 켜 IMAP 앱 비밀번호가 없다(12-13) → 웹메일. 한 브라우저에 네이버 계정 하나만 → 계정마다 따로 창.
NAVER = {"inbox": "https://mail.naver.com/v2/folders/0/all", "host": "mail.naver.com", "row": ("ListItemControl", "DataItemControl"),
         "own_profile": True}
SITES = {"gyo6.net": GYO6, "hotmail.com": OUTLOOK, "outlook.com": OUTLOOK, "live.com": OUTLOOK, "naver.com": NAVER}
SENDER = re.compile(r"ChatGPT|OpenAI", re.I)
CODE_WORD = re.compile(r"code|코드", re.I)
SIX = re.compile(r"(?<!\d)(\d{6})(?!\d)")
BASE = {}      # 주소 → prepare 때 코드 메일 수
SEEN_ROWS = {} # 주소 → prepare 때 코드 메일 줄 글(시각 포함) — 핫메일은 목록이 일부만 그려져 수가 안 늘 수 있다(12-13)
OPENED = []    # 우리가 연 창 — 끝나면 닫는다
BLOCKED = set()  # 보호조치로 막힌 주소 — 창을 다시 열거나 로그인을 거듭하지 않는다
TRIED = {}     # 네이버 자동 로그인을 해 본 주소 → 단추를 누른 시각(결과를 적으면 0)
TOLD = set()   # 네이버 로그인을 사람에게 부탁한 주소 — 창을 거듭 앞으로 꺼내지 않는다
DONE = set()   # 이미 한 단계(페이지 주소별) — 같은 화면에서 거듭 누르지 않게


def site_for(address):
    domain = (address or "").split("@")[-1].lower()
    return next((v for k, v in SITES.items() if domain == k or domain.endswith("." + k)), None)


CURRENT = {"address": ""}   # 지금 다루는 메일 주소 — 창 고르기·프로필 폴더


def _profile_name(address):
    """교육넷·핫메일은 'mail-browser' 하나, 네이버는 계정마다 'mailbrowser-<아이디>'."""
    site = site_for(address)
    if site and site.get("own_profile"):
        return "mailbrowser-" + re.sub(r"[^a-z0-9]", "", address.split("@")[0].lower())
    return "mail-browser"


def _profile_dir():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
    from skill_env import data_dir
    return data_dir("util-ai-delegate", _profile_name(CURRENT["address"]))


def _mail_windows():
    """지금 주소의 메일 전용 크롬 창. 창의 AppUserModelID 에 프로필 폴더 이름(하이픈 빠짐)이 들어 있다."""
    import login_clicker as lc
    want = _profile_name(CURRENT["address"]).replace("-", "").lower()
    out = []
    for w in auto.GetRootControl().GetChildren():
        if not w.ClassName.startswith("Chrome_WidgetWin"):
            continue
        parts = lc._aumid(w.NativeWindowHandle).lower().replace("-", "").split(".")
        if want in parts:
            out.append(w)
    return out


def open_for_login(address):
    """처음 한 번: 그 메일 전용 창을 열어 사람이 로그인(로그인 상태 유지)하게."""
    CURRENT["address"] = address
    _open(site_for(address)["inbox"])
    for hwnd in OPENED:
        quiet_window.reveal(hwnd)
    OPENED.clear()   # 사람이 쓸 창 — 닫지 않는다


def _open(url):
    chrome = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe"
    before = {w.NativeWindowHandle for w in _mail_windows()}
    want = _profile_name(CURRENT["address"]).replace("-", "").lower()
    import login_clicker as lc
    caught = quiet_window.catch(lambda h: want in lc._aumid(h).lower().replace("-", "").split("."), 10)   # 안 보이게(ISSUE-120)
    subprocess.Popen([str(chrome) if chrome.is_file() else "chrome", f"--user-data-dir={_profile_dir()}",
                      "--no-first-run", "--hide-crash-restore-bubble", "--new-window", url])
    if caught.wait(12):
        OPENED.extend(caught.found)
        return
    for _ in range(20):
        time.sleep(0.5)
        new = [w for w in _mail_windows() if w.NativeWindowHandle not in before]
        if new:
            OPENED.extend(w.NativeWindowHandle for w in new)
            return


def _docs():
    """(창, 문서, 주소) — 메일 전용 크롬 창의 보이는 문서들(틀 안 문서 포함)."""
    import login_clicker as lc
    for w in _mail_windows():
        quiet_window.keep(w.NativeWindowHandle)
        docs = [d for d, _ in auto.WalkControl(w, maxDepth=14) if d.ControlTypeName == "DocumentControl"]
        if not any(lc._doc_url(d) for d in docs):   # 뒤에 있어 안 그려진 창 → 앞으로
            lc._bring_front(w.NativeWindowHandle)
            time.sleep(1.5)
            docs = [d for d, _ in auto.WalkControl(w, maxDepth=14) if d.ControlTypeName == "DocumentControl"]
        for d in docs:
            url = lc._doc_url(d)
            if url:
                yield w, d, url


def _host(url):
    """주소의 호스트+경로만 — 로그인 주소 뒤 '?url=…mail.naver.com' 을 받은편지함으로 착각하지 않게(12-13)."""
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    return parts.netloc + parts.path


def _name(c):
    try:
        return c.Name or ""
    except Exception:   # 화면이 바뀌는 중 사라진 요소(COM 오류)
        return ""


def _named(doc, depth=40):
    try:
        return [c for c, _ in auto.WalkControl(doc, maxDepth=depth) if _name(c).strip()]
    except Exception:
        return []


def _press(c):
    for pid, act in ((auto.PatternId.InvokePattern, "Invoke"), (auto.PatternId.SelectionItemPattern, "Select")):
        try:
            p = c.GetPattern(pid)
            if p:
                getattr(p, act)()
                return True
        except Exception as exc:
            if "-2147220991" in str(exc):   # 눌리고 페이지가 바뀌며 나는 오류 = 눌림
                return True
    try:   # 진짜 마우스 — 안 보이게 잘라 둔 창이면 그 자리의 다른 창이 눌리므로 먼저 앞으로
        quiet_window.reveal(c.GetTopLevelControl().NativeWindowHandle)
        c.Click(simulateMove=False, waitTime=0.3)
        return True
    except Exception:
        return False


def _gyo6_login(address, vals, ctrls, url):
    """교육넷 로그인 화면 하나를 처리. 했으면 True."""
    import mail_code
    if "loginForm.do" in url and url not in DONE:
        ident = mail_code._setting("MAILID_" + mail_code.key(address), vals) or address.split("@")[0]
        pw = mail_code._setting("MAILPW_" + mail_code.key(address), vals) or mail_code._setting("PW_" + mail_code.key(address), vals)
        if not pw:
            print(f"NEED_LOGIN .env 에 PW_{mail_code.key(address)} 가 없어 교육넷에 직접 로그인하세요", flush=True)
            DONE.add(url)
            return False
        box_id = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "아이디" in _name(c)), None)
        box_pw = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "비밀번호" in _name(c)), None)
        if not box_id or not box_pw:
            return False
        after = ctrls[ctrls.index(box_pw):]
        button = next((c for c in after if c.ControlTypeName in ("HyperlinkControl", "ButtonControl") and _name(c).strip() == "로그인"), None)
        if not button:
            return False
        box_id.GetPattern(auto.PatternId.ValuePattern).SetValue(ident)
        box_pw.GetPattern(auto.PatternId.ValuePattern).SetValue(pw)
        DONE.add(url)
        print("교육넷 로그인", flush=True)
        return _press(button)
    if "requestPasswdChg" in url:   # '비밀번호를 바꾸세요' — 녹화대로 '다음에 변경'
        later = next((c for c in ctrls if c.ControlTypeName in ("HyperlinkControl", "ButtonControl") and "다음에 변경" in _name(c)), None)
        return bool(later and _press(later))
    if "gyo6.net/po/main/index.do" in url and "index" not in DONE:
        mail = next((c for c in ctrls if c.ControlTypeName == "HyperlinkControl" and "웹메일" in _name(c)), None)
        if mail:
            DONE.add("index")
            return _press(mail)
    return False


def _gyo6_list(w):
    """왼쪽 '받은메일함'을 눌러 목록으로(메일을 연 채면 목록이 없다, 12-13). 새로고침도 된다."""
    for d, _ in auto.WalkControl(w, maxDepth=14):
        if d.ControlTypeName != "DocumentControl":
            continue
        link = next((c for c in _named(d) if c.ControlTypeName == "HyperlinkControl" and _name(c).strip() == "받은메일함"), None)
        if link:
            _press(link)
            time.sleep(2.5)
            return True
    return False


def _naver_login(address, vals, ctrls):
    """네이버 로그인 화면(녹화: 아이디·비밀번호 → 로그인). 로그인 유지가 자주 풀린다(12-13 lee2131m).
    한 번만 누르고, 계정이 잠기지 않게 횟수는 _shared/naver_login.py 가 묶는다(ISSUE-123). 못 하면 False."""
    pw = _mail_pw(address, vals)
    box_id = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "아이디" in _name(c)), None)
    box_pw = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "비밀번호" in _name(c)), None)
    button = next((c for c in ctrls if c.ControlTypeName == "ButtonControl" and _name(c).strip() == "로그인"), None)
    if not (pw and box_id and box_pw and button):
        return False
    rest = naver_login.blocked(address, pw)
    if rest:
        print(f"네이버 자동 로그인을 쉬는 중: {rest}", flush=True)
        return False
    box_id.GetPattern(auto.PatternId.ValuePattern).SetValue(address.split("@")[0])
    box_pw.GetPattern(auto.PatternId.ValuePattern).SetValue(pw)
    keep = next((c for c in ctrls if c.ControlTypeName == "CheckBoxControl" and "로그인 상태 유지" in _name(c)), None)
    try:
        if keep and keep.GetTogglePattern().ToggleState == 0:
            keep.GetTogglePattern().Toggle()
    except Exception:
        pass
    try:
        naver_login.start(address, pw)
    except OSError as exc:
        print(f"네이버 자동 로그인을 안 함: 기록을 못 남김({type(exc).__name__})", flush=True)
        return False
    print("네이버 로그인", flush=True)
    return _press(button)


def _mail_pw(address, vals):
    import mail_code
    return mail_code._setting("MAILPW_" + mail_code.key(address), vals) or mail_code._setting("PW_" + mail_code.key(address), vals)


def _naver_result(address, vals, ok, why=""):
    """자동 로그인 결과를 한 번만 적는다."""
    if TRIED.get(address):
        TRIED[address] = 0
        naver_login.finish(address, _mail_pw(address, vals), ok, why)


def _inbox(address, vals, seconds=90):
    """받은편지함이 보일 때까지 로그인 등을 처리. 받은편지함 창 또는 None."""
    CURRENT["address"] = address
    site = site_for(address)
    if address in BLOCKED:
        return None
    if not any(site["host"] in _host(url) or (address in TOLD and "nid.naver.com" in url) for _, _, url in _docs()):
        _open(site["inbox"])
    told = False
    seen_login = 0
    end = time.time() + seconds
    while time.time() < end:
        for w, doc, full in list(_docs()):
            url = _host(full)
            ctrls = _named(doc, 30)
            text = " ".join(_name(c) for c in ctrls[:400])
            if site is GYO6:
                if "webmail.gyo6.net" in url and "로그인이 필요합니다" in text and "opened-login" not in DONE:
                    DONE.add("opened-login")
                    _open(GYO6["login"])
                    break
                if "www.gyo6.net" in url and _gyo6_login(address, vals, ctrls, url):
                    time.sleep(2)
                    break
                if "webmail.gyo6.net/main" in url and "받은메일함" in text:
                    _gyo6_list(w)
                    return w
            elif site is NAVER:
                if "nid.naver.com" in url:   # 로그인 유지면 잠깐 거쳐 가는 화면 — 10초 넘게 머물 때만 알린다(12-13)
                    seen_login = seen_login or time.time()
                    if address not in TRIED and time.time() - seen_login > 4:
                        TRIED[address] = time.time() if _naver_login(address, vals, ctrls) else 0
                        if TRIED[address]:
                            time.sleep(4)
                            break
                if "nid.naver.com" in url and "보호하고 있습니다" in text:   # 본인 휴대전화 확인이라 사람만 풀 수 있다(12-25)
                    print(f"NEED_LOGIN 네이버({address.split('@')[0]}) 아이디가 보호조치됨 — 열린 창에서 '보호조치 해제'(휴대전화 확인)를 해 주세요", flush=True)
                    quiet_window.reveal(w.NativeWindowHandle)
                    OPENED[:] = [h for h in OPENED if h != w.NativeWindowHandle]   # 사람이 쓸 창 — 닫지 않는다
                    BLOCKED.add(address)
                    _naver_result(address, vals, False, naver_login.problem(text))
                    return None
                why = naver_login.problem(text) if TRIED.get(address) else ""
                late = time.time() - (TRIED.get(address) or seen_login) > (20 if TRIED.get(address) else 10)
                if "nid.naver.com" in url and address not in TOLD and (why or late):   # 못 했거나 막힘 → 창을 꺼내 사람에게
                    _naver_result(address, vals, False, why or "로그인 뒤 화면이 넘어가지 않음")
                    TOLD.add(address)
                    quiet_window.reveal(w.NativeWindowHandle)
                    OPENED[:] = [h for h in OPENED if h != w.NativeWindowHandle]   # 사람이 로그인하는 중 — 닫지 않는다
                    print(f"NEED_LOGIN 네이버({address.split('@')[0]}) 로그인이 풀림 — 메일 전용 창에서 로그인(로그인 상태 유지)해 주세요", flush=True)
                if "mail.naver.com" in url and any(c.ControlTypeName in NAVER["row"] for c in ctrls):
                    _naver_result(address, vals, True)
                    if address in TOLD and w.NativeWindowHandle not in OPENED:   # 로그인이 끝난 창 — 다 쓰면 닫는다
                        OPENED.append(w.NativeWindowHandle)
                    return w
            else:
                if ("login.live.com" in url or "login.microsoftonline.com" in url) and not told:
                    told = True
                    quiet_window.reveal(w.NativeWindowHandle)
                    print("NEED_LOGIN 핫메일 로그인이 풀림 — 메일 전용 창에서 로그인(로그인 상태 유지)해 주세요", flush=True)
                if "outlook.live.com/mail" in url and any(c.ControlTypeName == "ListItemControl" for c in ctrls):
                    # ChatGPT 메일은 '중요'가 아닌 '다른 전자 메일' 탭으로 간다(12-13) → 그 탭으로
                    other = next((c for c in ctrls if c.ControlTypeName in ("ButtonControl", "TabItemControl")
                                  and _name(c).startswith(("다른 전자 메일", "Other"))), None)
                    if other and "outlook-other" not in DONE:
                        DONE.add("outlook-other")
                        _press(other)
                        time.sleep(3)
                    return w
        time.sleep(2)
    return None


def _front(w):
    """창을 앞으로 — 뒤에 있으면 Chrome 이 내용을 안 그려 목록이 비어 보인다(12-13 lee2131: 0통으로 셈)."""
    import login_clicker as lc
    try:
        lc._bring_front(w.NativeWindowHandle)
        time.sleep(1.2)
    except Exception:
        pass


def _rows(w, site, front=True):
    """받은편지함의 코드 메일 줄(위가 새것)."""
    if front:
        _front(w)
    out = []
    for d, _ in auto.WalkControl(w, maxDepth=14):
        if d.ControlTypeName != "DocumentControl":
            continue
        for c in _named(d):
            name = _name(c)
            rows = site["row"] if isinstance(site["row"], tuple) else (site["row"],)
            if c.ControlTypeName in rows and SENDER.search(name) and CODE_WORD.search(name):
                out.append(c)
    return out


def _code_from_text(text):
    found = re.search(r"(?:code|코드)\D{0,120}?(?<!\d)(\d{6})(?!\d)", text, re.I | re.S)
    return found.group(1) if found else None


def _read(w, row):
    """메일 한 통을 열어 본문에서 코드."""
    link = next((c for c, _ in auto.WalkControl(row, maxDepth=6) if c.ControlTypeName == "HyperlinkControl"
                 and CODE_WORD.search(_name(c) or "")), None)
    _press(link or row)
    for _ in range(10):
        time.sleep(1)
        texts = []
        for d, _ in auto.WalkControl(w, maxDepth=14):
            if d.ControlTypeName == "DocumentControl":
                texts += [_name(c) for c in _named(d)]
        alone = [t.strip() for t in texts if SIX.fullmatch(t.strip())]
        code = _code_from_text(" ".join(texts)) if not alone else alone[0]
        if code:
            return code
    return None


def prepare(address, vals):
    CURRENT["address"] = address
    site = site_for(address)
    if not site:
        return False
    w = _inbox(address, vals)
    if not w:   # 가끔 첫 창이 안 그려진 채 끝난다(12-13 makemusicals) — 새 창으로 한 번 더
        close()
        w = _inbox(address, vals, 60)
    count = None
    if w:   # 목록이 다 그려질 때까지(탭 바꾼 직후엔 0) — 두 번 같으면 확정
        for _ in range(8):
            time.sleep(2)
            now = len(_rows(w, site))
            if now == count and now > 0:
                break
            count = now
    BASE[address] = count
    SEEN_ROWS[address] = {_name(r) for r in _rows(w, site, front=False)} if w else set()
    print(f"웹메일 준비: {address.split('@')[-1]} 코드 메일 {BASE[address]}통", flush=True)
    return w is not None


def wait_code(address, vals, wait=120):
    """(코드, 사유)."""
    CURRENT["address"] = address
    site = site_for(address)
    try:
        w = _inbox(address, vals)
        if not w:
            return None, f"{address}: 웹메일 받은편지함을 못 엶(로그인 확인)"
        base = BASE.get(address)
        if base is None:   # 미리 못 셌다(12-13 makemusicals) — 맨 위가 옛 코드일 수 있으니 지금 것을 기준으로 새 메일을 기다린다
            now = _rows(w, site)
            base = len(now)
            SEEN_ROWS[address] = {_name(r) for r in now}
            print(f"웹메일: 미리 못 세어 지금 {base}통을 기준으로 새 메일을 기다림", flush=True)
        end = time.time() + wait
        last_refresh = time.time()
        while time.time() < end:
            rows = _rows(w, site)
            seen = SEEN_ROWS.get(address) or set()
            fresh = [r for r in rows if _name(r) not in seen] if seen else []
            top = fresh[0] if fresh else (rows[0] if rows and len(rows) > base else None)
            if top is not None:
                code = _code_from_text(_name(top)) or _read(w, top)
                if code:
                    return code, ""
            if site is GYO6 and time.time() - last_refresh > 8:   # 교육넷은 새 메일이 저절로 안 보인다 → 받은메일함 다시 누름
                last_refresh = time.time()
                _front(w)
                _gyo6_list(w)
            time.sleep(3)
        return None, f"{address}: {wait}초 동안 웹메일에 새 코드 메일이 안 보임"
    finally:
        close()


def close():
    for w in _mail_windows():
        if w.NativeWindowHandle in OPENED:
            try:
                w.GetWindowPattern().Close()
            except Exception:
                pass
    OPENED.clear()
