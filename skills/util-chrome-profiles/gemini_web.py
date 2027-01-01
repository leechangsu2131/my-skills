"""Gemini 웹 CDP 자동화. 화면·키보드·마우스·클립보드 API는 사용하지 않는다."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Iterable

PORT = 9223
BASE = f"http://127.0.0.1:{PORT}"
GEMINI = "https://gemini.google.com/"
ADD_SESSION_URL = "https://accounts.google.com/AddSession?continue=" + urllib.parse.quote(GEMINI, safe="")
DEFAULT_TIMEOUT = 600
DEBUG_DIR = (Path.home() / "Documents" / "my-skills-data" / "classmanage-exam-grader"
             / "answer_sheet_trials" / "llm-trial" / "debug")
_SHARED_DIR = Path(__file__).resolve().parent.parent / "_shared"
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))
import skill_env  # noqa: E402
import web_stop


class GeminiWebError(RuntimeError):
    """명확한 사용자용 종료 오류."""


def make_web_prompt(source: str) -> str:
    lines = source.replace("\r\n", "\n").split("\n")
    if not any(line.strip() for line in lines):
        raise ValueError("지시문이 비어 있습니다.")
    for i, line in enumerate(lines):
        if line.strip():
            lines[i] = "붙인 그림만 판독하라. 다른 파일을 열거나 만들지 마라."
            break
    return "\n".join(lines).strip() + "\n"


def extract_csv_response(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    match = re.search(r"```(?:csv)?\s*\n(.*?)\n```", text, re.I | re.S)
    return match.group(1).strip() if match else text


def classify_error(text: str) -> str | None:
    low = re.sub(r"\s+", " ", text).casefold()
    for pattern, message in (
        (r"(sign in|로그인하여|로그인 필요|로그인하세요|로그인해 주세요)", "Gemini에 로그인되어 있지 않습니다. `python gemini_web.py login`으로 로그인하세요."),
        (r"(you.ve reached your limit|limit reached|사용량 한도|한도에 도달|요청 한도|try again later|나중에 다시 시도)", "Gemini 사용량 한도에 걸렸습니다."),
        (r"(couldn.t upload|failed to upload|upload failed|파일을 업로드할 수 없|업로드에 실패|지원하지 않는 파일|file type not supported)", "Gemini가 파일을 거부했거나 업로드에 실패했습니다."),
        (r"(something went wrong|문제가 발생했습니다|오류가 발생했습니다)", "Gemini 페이지에서 오류가 발생했습니다."),
    ):
        if re.search(pattern, low):
            return message
    return None


def login_required(url: str, text: str) -> bool:
    """Gemini 입력칸을 찾기 전에 로그인 화면인지 판정한다."""
    if "accounts.google.com" in (url or "").casefold():
        return True
    return bool(re.search(
        r"(sign in to continue|sign in with google|로그인하여 계속|로그인하고 계속|로그인 필요|로그인하세요|로그인해 주세요)",
        re.sub(r"\s+", " ", text or ""), re.I))


def _prompt_matches(actual: str, expected: str) -> bool:
    """입력칸 앞뒤가 요청한 글과 같은지 공백·줄바꿈을 무시해 확인한다."""
    actual = re.sub(r"\s+", "", actual or "")
    expected = re.sub(r"\s+", "", expected or "")
    if len(actual) < len(expected):
        return False
    return actual[:60] == expected[:60] and actual[-60:] == expected[-60:]


def _verify_prompt(actual: str, expected: str) -> None:
    if not _prompt_matches(actual, expected):
        raise GeminiWebError("Gemini 입력칸 글이 요청한 질문과 달라 보내지 않았습니다.")


def _short_error_answer(text: str) -> str | None:
    """답 전체가 짧은 오류 문구 하나일 때만 본문에서 제외한 오류를 복구한다."""
    compact = re.sub(r"\s+", " ", text or "").strip()
    if len(compact) > 180:
        return None
    if re.match(r"(오류가 발생한 것 같습니다|요청을 처리하는 데 어려움이 있습니다)", compact):   # 12-26·12-27 에 이 한 줄만 주고 성공으로 끝남
        return "Gemini가 답 대신 오류 한 줄만 주었습니다."
    if re.fullmatch(
        r"(?:something went wrong|문제가 발생했습니다|오류가 발생했습니다|"
        r"you've reached your limit|you.ve reached your limit|limit reached|"
        r"사용량 한도에 빨리 도달(?:했습니다)?|사용량 한도|한도에 도달|요청 한도|"
        r"try again later|나중에 다시 시도(?:해 주세요|하세요)?|"
        r"sign in to continue|로그인하여 계속)(?:[.!。])?",
        compact,
        re.I,
    ):
        return classify_error(compact)
    return None


# 복제한 본문의 innerText 는 숨은 글·스크립트까지 읽는다(실제 화면 426자 → 12,624자). 눈에 보이는 글만 모은다.
_ERROR_TEXT_JS = "(() => {const skip='textarea,input,[contenteditable=true],user-query,model-response,.model-response-text,[data-message-author-role],script,style,template,noscript';if(!document.body)return '';const out=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);while(w.nextNode()){const p=w.currentNode.parentElement;if(p&&!p.closest(skip)&&p.checkVisibility({visibilityProperty:true}))out.push(w.currentNode.data)}return out.join(' ')})()"


def _page_error(tab: "CDP", url: str = "") -> str | None:
    """작성·질문·답 영역을 제외한 화면만 로그인/오류 판정에 쓴다."""
    text = str(tab.js(_ERROR_TEXT_JS) or "")
    if login_required(url, text):
        return "로그인이 필요합니다. `python gemini_web.py login`으로 로그인하세요."
    return classify_error(text)


def _save_debug(tab: "CDP", stage: str) -> Path | None:
    """실패 시 CDP 탭 그림만 데이터 폴더에 저장한다."""
    try:
        result = tab.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        path = DEBUG_DIR / f"gemini-{time.strftime('%Y%m%d-%H%M%S')}-{stage}.png"
        path.write_bytes(base64.b64decode(result["data"]))
        return path
    except (OSError, KeyError, GeminiWebError):
        return None


def profile_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "my-skills" / "chrome-gemini"


def accounts_map_path() -> Path:
    return profile_dir().parent / "chrome-gemini-accounts.json"


def load_accounts_map(path: Path | None = None) -> dict[str, dict[str, str]]:
    target = path or accounts_map_path()
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    accounts = data.get("accounts") if isinstance(data, dict) else None
    if not isinstance(accounts, dict):
        return {}
    result: dict[str, dict[str, str]] = {}
    for key, val in accounts.items():
        if isinstance(val, dict) and str(val.get("index", "")).isdigit():
            result[str(key).casefold()] = {
                "email": str(val.get("email", "")),
                "index": str(val["index"]),
            }
    return result


def save_accounts_map(mapping: dict[str, dict[str, str]], path: Path | None = None) -> Path:
    target = path or accounts_map_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"accounts": dict(sorted(mapping.items(), key=lambda kv: int(kv[1]["index"])))}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def resolve_account_index(account: str, mapping: dict[str, dict[str, str]] | None = None) -> str:
    cleaned = account.strip()
    if cleaned.isdigit():
        return cleaned
    data = load_accounts_map() if mapping is None else mapping
    prefix = cleaned.split("@")[0].casefold()
    if prefix in data:
        return str(data[prefix]["index"])
    for entry in data.values():
        if entry.get("email", "").casefold() == cleaned.casefold():
            return str(entry["index"])
    raise GeminiWebError(
        f"계정 '{account}'의 u/N 번호를 찾지 못했습니다. `python gemini_web.py login --account {prefix}`를 먼저 실행하세요."
    )


def google_env_path() -> Path | None:
    given = os.environ.get("GOOGLE_WALLPAPER_ENV") or skill_env.env_values().get("GOOGLE_WALLPAPER_ENV")
    if given:
        return Path(os.path.expandvars(given))
    central = skill_env.central_env_path()
    return central.parent / "google.env" if central else None


def _central_google_account(account: str) -> tuple[str, str] | None:
    """중앙 .env 맨 위 '계정 모음'(GOOGLE_1_ID·GOOGLE_1_PW)에서 찾는다."""
    vals, want = skill_env.env_values("util-chrome-profiles"), account.strip().casefold()
    for key, email in vals.items():
        m = re.fullmatch(r"GOOGLE_(\d+)_ID", key)
        if m and email and want in (m[1], email.casefold(), email.casefold().split("@")[0]) and vals.get(f"GOOGLE_{m[1]}_PW"):
            return email, vals[f"GOOGLE_{m[1]}_PW"]
    return None


def lookup_google_account(account: str, env_path: Path | None = None) -> tuple[str, str]:
    """계정 모음(.env) 먼저, 없으면 학교 계정 파일(google.env)."""
    if env_path is None and (found := _central_google_account(account)):
        return found
    path = env_path or google_env_path()
    if not path or not path.is_file():
        raise GeminiWebError("google.env를 찾지 못했습니다.")
    vals: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            vals[key.strip()] = value.strip().strip('"').strip("'")
    target = account.strip().casefold()
    target_prefix = target.split("@")[0]
    for key, email in vals.items():
        m = re.fullmatch(r"GOOGLE_WALLPAPER_ACCOUNT_(\d+)_EMAIL", key)
        if not m:
            continue
        idx = m.group(1)
        alias = vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{idx}_ALIAS", "").casefold()
        email_low = email.casefold()
        email_prefix = email_low.split("@")[0]
        if target in (email_low, email_prefix, alias) or target_prefix == email_prefix:
            pw = vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{idx}_PASSWORD", "")
            if not pw:
                raise GeminiWebError(f"google.env에서 계정 '{account}'의 비밀번호를 찾지 못했습니다.")
            return email, pw
    raise GeminiWebError(f"google.env에서 계정 '{account}'를 찾지 못했습니다.")


def detect_login_block(url: str, body: str) -> str | None:
    text = re.sub(r"\s+", " ", body or "").casefold()
    low_url = (url or "").casefold()
    if "recaptcha" in low_url or re.search(r"(captcha|보안 문자|문자 입력|들리는 대로|i.?m not a robot|로봇이 아닙니다)", text):
        return "Google 보안 문자(CAPTCHA)가 표시되어 중단합니다."
    if re.search(r"(잘못된 비밀번호|wrong password|비밀번호가 잘못)", text):
        return "Google 계정 비밀번호가 맞지 않습니다."
    if re.search(r"(전화번호를 입력|전화번호 확인|휴대전화 번호 확인|휴대전화를 확인|verify your phone|2-step|2단계 인증|본인 확인|본인임을 인증|passkey|패스키|보안 코드|인증 코드|확인 코드)", text):
        return "Google 본인 확인(전화번호·2단계 인증)이 필요해 중단합니다."
    if re.search(r"(로그인할 수 없|couldn.t sign you in|couldn’t sign you in|계정을 찾을 수 없|couldn.t find your google account)", text):
        return "Google에서 로그인을 허용하지 않았습니다(추가 확인 필요)."
    return None


def parse_gemini_email_from_labels(labels: Iterable[str]) -> str | None:
    for label in labels:
        m = re.search(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", label or "")
        if m:
            return m.group(1).casefold()
    return None


def parse_u_index_from_url(url: str) -> str | None:
    m = re.search(r"/u/(\d+)(?:/|$|\?)", url or "")
    return m.group(1) if m else None


def next_consent_label(url: str, button_texts: Iterable[str]) -> str | None:
    """첫 사용 동의(Gemini와 채팅하기 -> Gemini 사용 -> 확인) 단계의 다음 단추 이름을 고른다."""
    if "gemini.google.com" not in (url or "").casefold():
        return None
    texts = [re.sub(r"\s+", " ", t or "").strip() for t in button_texts if (t or "").strip()]
    # 뒤에 깔린 'Gemini와 채팅하기'가 DOM에 남아 있어도 모달의 '확인' -> 'Gemini 사용'을 먼저 고른다.
    for target in (
        "확인",
        "동의",
        "I agree",
        "Accept",
        "Gemini 사용",
        "Use Gemini",
        "Gemini와 채팅하기",
        "Gemini와 대화하기",
        "Chat with Gemini",
    ):
        for t in texts:
            if t == target or target in t:
                return target
    return None


def _chrome() -> Path:
    candidates = (Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
                  Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe")
    for path in candidates:
        if path.is_file():
            return path
    raise GeminiWebError("Chrome 실행 파일을 찾지 못했습니다.")


def _request(path: str, data: dict | None = None, timeout: float = 4):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def start_chrome(*, visible: bool = False, url: str = "about:blank", timeout: float = 20) -> None:
    try:
        _request("/json/version")
        return
    except OSError:
        pass
    args = [str(_chrome()), f"--remote-debugging-port={PORT}", "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={profile_dir()}", "--profile-directory=Default", "--no-first-run", "--no-default-browser-check",
            "--new-window", url]
    if not visible:
        args[1:1] = ["--window-position=-32000,-32000", "--window-size=1100,850"]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(args, creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            _request("/json/version")
            return
        except OSError:
            time.sleep(.25)
    raise GeminiWebError("전용 Chrome(9223)을 시작하지 못했습니다.")


class CDP:
    def __init__(self, ws_url: str, timeout: float = 10):
        try:
            import websocket
        except ImportError as exc:
            raise GeminiWebError("CDP 연결에 websocket-client가 필요합니다: python -m pip install websocket-client") from exc
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True)
        self.timeout = timeout
        self.seq = 0
        self.events: list[dict] = []

    def call(self, method: str, params: dict | None = None) -> dict:
        self.seq += 1
        ident = self.seq
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == ident:
                if "error" in message:
                    raise GeminiWebError(f"CDP {method}: {message['error'].get('message', '오류')}")
                return message.get("result", {})
            if "method" in message:
                self.events.append(message)

    def wait_event(self, method: str, timeout: float = 10) -> dict | None:
        end = time.monotonic() + timeout
        try:
            while time.monotonic() < end:
                for index, event in enumerate(self.events):
                    if event.get("method") == method:
                        return self.events.pop(index).get("params", {})
                self.ws.settimeout(max(.1, end - time.monotonic()))
                try:
                    message = json.loads(self.ws.recv())
                except Exception:
                    return None
                if message.get("method") == method:
                    return message.get("params", {})
                if "method" in message:
                    self.events.append(message)
            return None
        finally:
            self.ws.settimeout(self.timeout)

    def js(self, expression: str, *, user_gesture: bool = False):
        params = {"expression": expression, "awaitPromise": True, "returnByValue": True}
        if user_gesture:
            params["userGesture"] = True
        result = self.call("Runtime.evaluate", params)
        if result.get("exceptionDetails"):
            raise GeminiWebError("Gemini 페이지 동작 중 오류가 발생했습니다.")
        return result.get("result", {}).get("value")


def _account_url(account: str, mapping: dict[str, dict[str, str]] | None = None) -> str:
    idx = resolve_account_index(account, mapping)
    return f"{GEMINI}u/{idx}/app"


def _open_tab(url: str) -> tuple[dict, CDP]:
    start_chrome()
    req = urllib.request.Request(BASE + "/json/new?" + urllib.parse.quote(url, safe=":/?=&%"), method="PUT")
    with urllib.request.urlopen(req, timeout=10) as r:
        target = json.loads(r.read())
    tab = CDP(target["webSocketDebuggerUrl"])
    tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
    tab.call("Page.enable")
    tab.call("Runtime.enable")
    tab.call("DOM.enable")
    return target, tab


def _close_tab(target: dict, tab: CDP) -> None:
    try:
        tab.ws.close()
    except Exception:
        pass
    try:
        urllib.request.urlopen(urllib.request.Request(BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
    except OSError:
        pass


def _click_text_button(tab: CDP, label: str) -> bool:
    return bool(tab.js(
        "((target) => {"
        "const norm = s => (s || '').replace(/\\s+/g, ' ').trim();"
        "const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };"
        "const els = [...document.querySelectorAll('button, a, [role=button]')].filter(vis);"
        "const exact = els.find(el => norm(el.innerText) === target || norm(el.getAttribute('aria-label')) === target);"
        "const partial = exact || els.find(el => norm(el.innerText).includes(target) || norm(el.getAttribute('aria-label')).includes(target));"
        "if (!partial) return false;"
        "partial.click();"
        "return true;"
        "})(" + json.dumps(label) + ")",
        user_gesture=True,
    ))


def _visible_button_texts(tab: CDP) -> list[str]:
    vals = tab.js(
        "(() => [...document.querySelectorAll('button, a, [role=button]')]"
        ".filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })"
        ".map(el => (el.innerText || el.getAttribute('aria-label') || '').trim())"
        ".filter(Boolean))()"
    )
    return list(vals) if isinstance(vals, list) else []


def accept_first_use_consent(tab: CDP) -> bool:
    """Gemini 첫 사용 동의 화면이면 다음 단추를 한 번 누른다."""
    url = tab.js("location.href") or ""
    label = next_consent_label(url, _visible_button_texts(tab))
    if not label:
        return False
    return _click_text_button(tab, label)


def _read_account_email(tab: CDP) -> str | None:
    labels = tab.js(
        "(() => [...document.querySelectorAll('a[aria-label], button[aria-label]')]"
        ".map(x => x.getAttribute('aria-label') || '')"
        ".filter(x => x.includes('@')))()"
    )
    return parse_gemini_email_from_labels(labels or [])


def probe_accounts(max_index: int = 8) -> dict[str, dict[str, str]]:
    """9223 Chrome의 u/0..u/N 계정을 확인해 json에 저장한다."""
    start_chrome()
    target, tab = _open_tab("about:blank")
    found: dict[str, dict[str, str]] = {}
    seen_emails: set[str] = set()
    try:
        for idx in range(max_index):
            tab.call("Page.navigate", {"url": "about:blank"})
            blank_end = time.monotonic() + 5
            while time.monotonic() < blank_end:
                if (tab.js("location.href") or "") == "about:blank":
                    break
                time.sleep(0.05)
            tab.call("Page.navigate", {"url": f"{GEMINI}u/{idx}/app"})
            deadline = time.monotonic() + 20
            resolved_url = ""
            email = None
            while time.monotonic() < deadline:
                resolved_url = tab.js("location.href") or ""
                if resolved_url == "about:blank":
                    time.sleep(0.2)
                    continue
                body = tab.js("document.body?.innerText || ''") or ""
                if login_required(resolved_url, body):
                    email = None
                    break
                if "gemini.google.com" in resolved_url:
                    email = _read_account_email(tab)
                    if email:
                        break
                    if accept_first_use_consent(tab):
                        time.sleep(1.0)
                        continue
                time.sleep(0.5)
            actual_idx = parse_u_index_from_url(resolved_url)
            if not email or actual_idx is None:
                break
            if idx > 0 and (actual_idx == "0" or email in seen_emails):
                break
            seen_emails.add(email)
            prefix = email.split("@")[0].casefold()
            found[prefix] = {"email": email, "index": actual_idx}
        save_accounts_map(found)
        return found
    finally:
        _close_tab(target, tab)


def login_account(account: str, *, timeout: float = 120) -> dict[str, str]:
    """google.env 계정으로 9223 Chrome에 구글 다중 로그인을 추가하고 u/N 짝을 기록한다."""
    if blocked := web_stop.blocked("gemini"):
        raise GeminiWebError(blocked)
    email, password = lookup_google_account(account)
    prefix = email.split("@")[0].casefold()
    existing = probe_accounts()
    if prefix in existing:
        return existing[prefix]

    target, tab = _open_tab(ADD_SESSION_URL)
    email_sent = False
    password_sent = False
    consent_clicks = 0
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            url = tab.js("location.href") or ""
            body = tab.js("document.body?.innerText || ''") or ""
            block = detect_login_block(url, body)
            if block:
                shot = _save_debug(tab, f"login-block-{prefix}")
                suffix = f" 진단 그림: {shot}" if shot else ""
                raise GeminiWebError(f"[{prefix}] {block}{suffix}")

            if "gemini.google.com" in url.casefold() and "accounts.google.com" not in url.casefold():
                # 첫 사용 동의가 있으면 3번까지 넘겨 u/N 유지 확인
                if consent_clicks < 5 and not tab.js("!!document.querySelector('textarea, [contenteditable=true]')"):
                    if accept_first_use_consent(tab):
                        consent_clicks += 1
                        time.sleep(1.0)
                        continue
                break

            if "accounts.google.com" in url.casefold():
                # 계정 선택 화면이 먼저 뜨면 '다른 계정 사용' 클릭
                has_email = tab.js(
                    "(() => { const el = document.querySelector('input[type=email], #identifierId');"
                    "if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()"
                )
                has_pw = tab.js(
                    "(() => { const el = document.querySelector('input[type=password], input[name=Passwd]');"
                    "if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()"
                )
                if has_email and not email_sent:
                    tab.js(
                        "(() => { const el = document.querySelector('input[type=email], #identifierId');"
                        "el.focus(); el.value = ''; el.dispatchEvent(new Event('input', {bubbles: true})); })()"
                    )
                    tab.call("Input.insertText", {"text": email})
                    typed = tab.js("document.querySelector('input[type=email], #identifierId')?.value || ''")
                    if typed == email:
                        email_sent = True
                        tab.js("document.querySelector('#identifierNext button, #identifierNext')?.click()", user_gesture=True)
                        time.sleep(1.2)
                        continue
                elif has_pw and not password_sent:
                    tab.js(
                        "(() => { const el = document.querySelector('input[type=password], input[name=Passwd]');"
                        "el.focus(); el.value = ''; el.dispatchEvent(new Event('input', {bubbles: true})); })()"
                    )
                    tab.call("Input.insertText", {"text": password})
                    pw_len = tab.js("document.querySelector('input[type=password], input[name=Passwd]')?.value?.length || 0")
                    if pw_len == len(password):
                        password_sent = True
                        tab.js("document.querySelector('#passwordNext button, #passwordNext')?.click()", user_gesture=True)
                        time.sleep(1.5)
                        continue
                elif not has_email and not has_pw:
                    # 계정 선택 화면에 '로그아웃됨'으로 남은 같은 계정이 있으면 그 줄(div role=link)을 누른다
                    if not email_sent and tab.js(
                        "((em) => { const el = [...document.querySelectorAll('[data-identifier]')]"
                        ".find(e => (e.getAttribute('data-identifier') || '').toLowerCase() === em);"
                        "if (!el) return false; el.click(); return true; })(" + json.dumps(email.casefold()) + ")",
                        user_gesture=True,
                    ):
                        email_sent = True
                        time.sleep(1.5)
                        continue
                    for btn_label in ("다른 계정 사용", "Use another account", "이해했습니다", "I understand", "계속", "Continue", "확인", "Confirm", "나중에", "Not now"):
                        if _click_text_button(tab, btn_label):
                            time.sleep(1.0)
                            break
            else:
                # Google Workspace 안내 페이지(gds.google.com 등) 처리
                for btn_label in ("이해했습니다", "I understand", "계속", "Continue", "확인", "Confirm", "나중에", "Not now"):
                    if _click_text_button(tab, btn_label):
                        time.sleep(1.0)
                        break
            time.sleep(0.6)
        else:
            shot = _save_debug(tab, f"login-timeout-{prefix}")
            suffix = f" 진단 그림: {shot}" if shot else ""
            raise GeminiWebError(f"[{prefix}] {timeout:g}초 안에 로그인이 끝나지 않았습니다.{suffix}")
    finally:
        _close_tab(target, tab)

    mapping = probe_accounts()
    if prefix not in mapping:
        raise GeminiWebError(f"[{prefix}] 로그인 후 u/N 번호를 확인하지 못했습니다.")
    return mapping[prefix]


def _attach_files(tab: CDP, paths: list[Path]) -> None:
    """입력칸에 파일을 붙이고 붙은 것을 확인한다."""
    tab.call("Page.setInterceptFileChooserDialog", {"enabled": True})
    try:
        find_and_click = "(() => {const b=[...document.querySelectorAll('button,[role=button]')].find(x=>/attach|add files|upload|업로드|파일 추가|파일 첨부|첨부/i.test((x.getAttribute('aria-label')||'')+' '+(x.getAttribute('title')||'')+' '+(x.innerText||''))); if(!b)return false;b.click();return true})()"
        button_deadline = time.monotonic() + 10   # 입력칸이 먼저 뜨고 단추 설명은 늦게 붙는 일이 있다
        while not (opened := tab.js(find_and_click, user_gesture=True)) and time.monotonic() < button_deadline:
            time.sleep(.5)
        if not opened:
            shot = _save_debug(tab, "add-menu-missing")
            raise GeminiWebError(f"Gemini 파일 추가 단추를 찾지 못했습니다.{f' 진단 그림: {shot}' if shot else ''}")
        tab.js("new Promise(r=>setTimeout(r,500))")
        want_image = all(p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"} for p in paths)
        triggered = tab.js(
            "(() => {"
            "const xs=[...document.querySelectorAll('input[type=file]')];"
            f"const i=xs.find(x=>(x.accept||'').includes('image')==={str(want_image).lower()})||xs[0];"
            "if(i){i.click();return 'input'}"
            "const es=[...document.querySelectorAll('button,[role=menuitem],[role=button]')]"
            ".filter(x=>/upload file|file upload|파일 업로드|파일 올리기/i.test((x.getAttribute('aria-label')||'')+' '+(x.innerText||'')))"
            ".filter(x=>{const r=x.getBoundingClientRect();return r.width>0&&r.height>0;});"
            "const e=es.find(x=>(x.innerText||'').trim())||es[es.length-1];"
            "if(!e)return '';"
            "e.click();return 'menu'"
            "})()",
            user_gesture=True,
        )
        if not triggered:
            shot = _save_debug(tab, "upload-menu-missing")
            raise GeminiWebError(f"Gemini '파일 업로드' 메뉴를 찾지 못했습니다.{f' 진단 그림: {shot}' if shot else ''}")
        event = tab.wait_event("Page.fileChooserOpened", timeout=15)
        if not event or not event.get("backendNodeId"):
            shot = _save_debug(tab, "file-chooser-timeout")
            raise GeminiWebError(f"파일 선택 이벤트를 받지 못했습니다.{f' 진단 그림: {shot}' if shot else ''}")
        tab.call("DOM.setFileInputFiles", {"backendNodeId": event["backendNodeId"], "files": [str(p) for p in paths]})
    finally:
        tab.call("Page.setInterceptFileChooserDialog", {"enabled": False})
    attach_deadline = time.monotonic() + 12
    while time.monotonic() < attach_deadline:
        previews = tab.js(
            "(() => {"
            "const p=document.querySelectorAll('uploader-file-preview').length;"
            "if(p) return p;"
            "return document.querySelectorAll('[aria-label*=\"첨부파일 삭제\"],[aria-label*=\"Remove\"]').length;"
            "})()"
        ) or 0
        attached = tab.js("document.body?.innerText || ''") or ""
        if error := classify_error(attached):
            raise GeminiWebError(error)
        if previews >= len(paths) or all(p.name in attached for p in paths):
            break
        time.sleep(0.5)
    else:
        shot = _save_debug(tab, "attach-verify-failed")
        raise GeminiWebError(f"Gemini 입력칸에서 첨부 파일을 확인하지 못했습니다.{f' 진단 그림: {shot}' if shot else ''}")


def _mode_prefix() -> str:
    return "모드 선택 도구 열기"


def _mode_label(tab: CDP) -> str:
    prefix = _mode_prefix()
    return str(tab.js("((p)=>[...document.querySelectorAll('button[aria-label]')].find(e=>(e.getAttribute('aria-label')||'').startsWith(p))?.getAttribute('aria-label')||'')(" + json.dumps(prefix) + ")") or "")


def _click_exact_text(tab: CDP, label: str) -> bool:
    return bool(tab.js("((target)=>{const es=[...document.querySelectorAll('button,[role=button],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0});const e=es.find(x=>(x.innerText||x.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim()===target);if(!e)return false;e.click();return true})(" + json.dumps(label) + ")", user_gesture=True))


def _select_gemini_think_max(tab: CDP) -> tuple[str, str]:
    prefix = _mode_prefix()
    if not _mode_label(tab):
        raise GeminiWebError("제미나이 모드 고르기 단추가 없습니다(무료 계정일 수 있음).")
    def open_menu():
        return bool(tab.js("((p)=>{const e=[...document.querySelectorAll('button[aria-label]')].find(x=>(x.getAttribute('aria-label')||'').startsWith(p));if(!e)return false;e.click();return true})(" + json.dumps(prefix) + ")", user_gesture=True))
    def choose(label_prefix: str):
        labels = tab.js("(() => [...document.querySelectorAll('button,[role=button],[role=menuitem],[role=menuitemradio]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0}).map(e=>(e.innerText||e.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim()))()") or []
        label = next((x for x in labels if x.startswith(label_prefix)), None)
        if not label or not _click_exact_text(tab, label):
            raise GeminiWebError("제미나이 모드 항목을 못 찾았습니다.")
    deep = "심층 분석"
    level = "사고 수준"
    high = "높음 매우 철저함"
    current = _mode_label(tab)
    if "Neon" not in current:
        open_menu(); time.sleep(.25); choose(deep)
    time.sleep(.25)
    open_menu(); time.sleep(.25)
    selected_deep = tab.js("((p)=>[...document.querySelectorAll('[role=menuitemradio]')].some(e=>(e.innerText||'').startsWith(p)&&e.getAttribute('aria-checked')==='true'))(" + json.dumps(deep) + ")")
    if not selected_deep:
        raise GeminiWebError("제미나이 심층 분석이 켜졌는지 확인하지 못했습니다.")
    choose(level); time.sleep(.25); choose(high)
    time.sleep(.25)
    open_menu(); time.sleep(.25); choose(level); time.sleep(.25)
    current = _mode_label(tab)
    if "Neon" not in current or "높음" not in current:
        raise GeminiWebError(f"제미나이 생각 수준이 '높음'인지 확인하지 못했습니다: {current}")
    open_menu()
    return current, prefix


def _enable_gemini_search_if_mode_stays(tab: CDP, trigger: str, expected: str) -> str:
    tools_label = "업로드 및 도구"
    if not _click_text_button(tab, tools_label):
        return "구글 검색 못 켬: 도구 메뉴 없음"
    time.sleep(.25)
    labels = tab.js("(() => [...document.querySelectorAll('button,[role=button],[role=menuitemcheckbox]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0}).map(e=>(e.innerText||e.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim()))()") or []
    google = "Google 검색"
    label = next((x for x in labels if x.startswith(google)), None)
    if not label or not _click_exact_text(tab, label):
        return "구글 검색 못 켬: 항목 없음"
    time.sleep(.3)
    actual = _mode_label(tab)
    if "심층 분석" in actual and "높음" in actual:
        return "구글 검색 켬"
    if _click_text_button(tab, tools_label):
        time.sleep(.2)
        _click_exact_text(tab, label)
    return "구글 검색 끔(켜면 생각 수준이 풀림)"


def ask(account: str, files: Iterable[str | Path], prompt: str, *, timeout: float = DEFAULT_TIMEOUT, think: str | None = None, again: bool = False) -> str:
    paths = [Path(item).expanduser().resolve() for item in files]
    if any(not item.is_file() for item in paths):   # 파일 없이 글만 보내도 됨(ISSUE-210)
        raise GeminiWebError("첨부 파일이 없거나 찾을 수 없습니다.")
    if not prompt.strip():
        raise GeminiWebError("지시문이 비어 있습니다.")
    if blocked := web_stop.blocked("gemini"):
        raise GeminiWebError(blocked)
    files = list(files)   # 같은 지시문에 파일만 바꿔 보내는 일이 있어 파일 내용까지 합쳐 '같은 질문'을 가린다
    ask_key = prompt + "".join(hashlib.sha256(Path(f).expanduser().read_bytes()).hexdigest() for f in files if Path(f).expanduser().is_file())
    if not again and web_stop.repeat_blocked("gemini", ask_key):
        raise GeminiWebError("gemini: 같은 질문을 오늘 이미 보낸 뒤 답을 못 받았습니다. 까닭을 먼저 확인하고 --again 을 붙입니다.")
    mapping = load_accounts_map()
    if not account.strip().isdigit():
        try:
            resolve_account_index(account, mapping)
        except GeminiWebError:
            mapping = probe_accounts()
    account_url = _account_url(account, mapping)
    try:
        start_chrome()
        req = urllib.request.Request(BASE + "/json/new?" + urllib.parse.quote(account_url, safe=":/?=&"), method="PUT")
        with urllib.request.urlopen(req, timeout=10) as r:
            target = json.loads(r.read())
    except OSError as exc:
        raise GeminiWebError(f"전용 Chrome 탭을 열지 못했습니다: {exc}") from exc
    tab = CDP(target["webSocketDebuggerUrl"])
    sent = False
    human_since = None
    try:
        tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        tab.call("Page.enable")
        tab.call("Runtime.enable")
        tab.call("DOM.enable")
        # Check authentication before probing composer controls.
        deadline = time.monotonic() + 60
        consent_waited = False
        while time.monotonic() < deadline:
            url = tab.js("location.href") or ""
            error = _page_error(tab, url)
            if error and error.startswith("로그인이 필요합니다"):
                shot = _save_debug(tab, "login-required")
                suffix = f" 진단 그림: {shot}" if shot else ""
                raise GeminiWebError(error + suffix)
            if error:
                raise GeminiWebError(error)
            ready = tab.js("!!document.querySelector('textarea, [contenteditable=true]')")
            if ready:
                break
            if accept_first_use_consent(tab):
                consent_waited = True
                time.sleep(1.0)
                continue
            time.sleep(.5 if not consent_waited else .8)
        else:
            shot = _save_debug(tab, "composer-timeout")
            suffix = f" 진단 그림: {shot}" if shot else ""
            raise GeminiWebError("Gemini 입력칸을 찾지 못했습니다." + suffix)
        mode_line = ""
        if think == "max":
            time.sleep(9)
            mode_line, mode_trigger = _select_gemini_think_max(tab)
            search_line = _enable_gemini_search_if_mode_stays(tab, mode_trigger, mode_line)
            mode_line = f"{mode_line} | {search_line}"
        if paths:
            _attach_files(tab, paths)
        baseline = tab.js("document.body?.innerText || ''") or ""
        if (stop := web_stop.screen_notice(str(tab.js(_ERROR_TEXT_JS) or ""), prompt)) and stop[0] == "suspended":   # 넣기 전에 본다
            until = web_stop.account_stop("gemini", stop[1])
            raise GeminiWebError(f"gemini: 계정 정지 안내 — {until:%Y-%m-%d %H:%M}까지. 보내지 않았습니다.")
        tab.js("(() => {let e=document.querySelector('[contenteditable=true]'); if(e){e.focus(); e.innerText=" + json.dumps(prompt) + "; e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:null}));} else {e=document.querySelector('textarea'); e.value=" + json.dumps(prompt) + "; e.dispatchEvent(new Event('input',{bubbles:true}));}})()")
        entered = tab.js("(() => {const e=document.querySelector('[contenteditable=true],textarea');return e?(e.value??e.innerText??e.textContent??''):''})()") or ""
        _verify_prompt(str(entered), prompt)
        send = tab.js("(() => {const b=[...document.querySelectorAll('button')].find(x=>/send|보내기/i.test(x.getAttribute('aria-label')||x.innerText)); if(b){b.click();return true}return false})()")
        if not send:
            raise GeminiWebError("Gemini 보내기 단추를 찾지 못했습니다.")
        sent = True
        end = time.monotonic() + timeout
        prior, stable = "", None
        while time.monotonic() < end:
            body = tab.js("document.body?.innerText || ''") or ""
            error = _page_error(tab)
            if error:
                raise GeminiWebError(error)
            short_answer = tab.js("(() => {const a=[...document.querySelectorAll('model-response,.model-response-text,[data-message-author-role=assistant]')];return a.length?a[a.length-1].innerText:''})()") or ""
            notice = web_stop.screen_notice(str(body), prompt, str(short_answer))
            if notice:
                kind, line = notice
                if kind == "suspended":
                    until = web_stop.account_stop("gemini", line)
                    raise GeminiWebError(f"gemini: 계정 정지 안내 — {until:%Y-%m-%d %H:%M}까지")
                human_since = time.monotonic() if human_since is None else human_since
                if time.monotonic() - human_since >= 5:
                    until = web_stop.human_check("gemini")
                    raise GeminiWebError(f"gemini: 사람 확인 안내 — {until:%Y-%m-%d %H:%M}까지")
            else:
                human_since = None
            if error := _short_error_answer(str(short_answer)):
                raise GeminiWebError(error)
            busy = tab.js("!!document.querySelector('[aria-label*=Stop],[aria-label*=중지]')")
            if body != baseline and body != prior:
                prior, stable = body, time.monotonic()
            elif body != baseline and stable and not busy and time.monotonic() - stable > 3:
                # Preserve rendered code-block text with newlines when available.
                answer = tab.js("(() => {const a=[...document.querySelectorAll('model-response, .model-response-text, [data-message-author-role=assistant]')]; return a.length?a[a.length-1].innerText:document.body.innerText})()")
                answer = str(answer or prior).strip()
                web_stop.record_success("gemini", ask_key)
                return f"생각 방식: {mode_line}\n\n{answer}" if mode_line else answer
            time.sleep(.8)
        raise GeminiWebError(f"{timeout:g}초 안에 Gemini 응답이 끝나지 않았습니다.")
    except GeminiWebError as exc:
        if sent:
            web_stop.record_failed("gemini", ask_key)
        if "진단 그림:" in str(exc):
            raise
        shot = _save_debug(tab, "failure")
        detail = f" 진단 그림: {shot}" if shot else ""
        raise GeminiWebError(f"{exc}{detail}") from exc
    except OSError:
        if sent:
            web_stop.record_failed("gemini", ask_key)
        raise
    finally:
        tab.ws.close()
        try:
            urllib.request.urlopen(urllib.request.Request(BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
        except OSError:
            pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Gemini 웹 CDP 자동화")
    subs = parser.add_subparsers(dest="cmd", required=True)
    login = subs.add_parser("login", help="전용 Chrome Google 로그인 화면 열기")
    login.add_argument("--account", help="로그인할 메일 앞부분(안내용)")
    askp = subs.add_parser("ask")
    askp.add_argument("--account", required=True, help="메일 앞부분 또는 다중 로그인 순번(0, 1, …)")
    askp.add_argument("--file", action="append", default=[], help="붙일 파일(여러 번 가능, 없으면 글만 보냄)")
    askp.add_argument("--prompt-file", required=True)
    askp.add_argument("--out", required=True)
    askp.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    askp.add_argument("--think", choices=("max",), help="Deep Analysis and highest reasoning level")
    askp.add_argument("--again", action="store_true", help="까닭을 확인한 뒤 같은 질문을 다시 보냄")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "login":
            if blocked := web_stop.blocked("gemini"):
                print(blocked)
                return 2
            if args.account:
                info = login_account(args.account)
                print(f"로그인 확인: {info['email']} -> u/{info['index']} (기록: {accounts_map_path()})")
            else:
                start_chrome(visible=True, url=GEMINI)
                print(f"전용 Chrome이 열렸습니다. 브라우저에서 사용할 Google 계정으로 직접 로그인하세요. 프로필: {profile_dir()}")
            return 0
        prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
        answer = ask(args.account, args.file, prompt, timeout=args.timeout, think=args.think, again=args.again)
        Path(args.out).write_text(answer.rstrip() + "\n", encoding="utf-8")
        print(answer)
        return 0
    except (GeminiWebError, OSError, ValueError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
