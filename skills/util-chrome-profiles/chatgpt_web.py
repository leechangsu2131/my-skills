"""ChatGPT 웹 CDP 자동화(그림 생성·저장). 화면·키보드·마우스·클립보드 API는 사용하지 않는다."""
from __future__ import annotations

import argparse
import base64
import email
import hashlib
import imaplib
import io
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import shared_json

PORT = 9224
BASE = f"http://127.0.0.1:{PORT}"
CHATGPT = "https://chatgpt.com/"
CHATGPT_IMAGES = "https://chatgpt.com/images/"
DEFAULT_TIMEOUT = 600


def _real_home(env: dict[str, str] | None = None) -> Path:
    """util-ai-delegate 등이 USERPROFILE 을 덮어쓴 경우에도 실제 Windows 사용자 폴더를 찾는다."""
    source = os.environ if env is None else env
    homedrive = source.get("HOMEDRIVE", "")
    homepath = source.get("HOMEPATH", "")
    if homedrive and homepath:
        candidate = Path(homedrive + homepath)
        if candidate.is_dir():
            return candidate
    local = source.get("LOCALAPPDATA", "")
    if local:
        local_path = Path(local)
        if local_path.name.lower() == "local" and local_path.parent.name.lower() == "appdata":
            return local_path.parent.parent
    return Path.home()


def _chrome_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """Chrome 136+ 원격 디버깅이 거부되지 않도록 USERPROFILE/HOME 을 실제 홈으로 맞춘다."""
    out = dict(os.environ if env is None else env)
    real = _real_home(out)
    out["USERPROFILE"] = str(real)
    if "HOME" in out or os.name != "nt":
        out["HOME"] = str(real)
    return out


DATA_DIR = (Path(os.environ["MY_SKILLS_DATA_DIR"]) if os.environ.get("MY_SKILLS_DATA_DIR")   # 시험이 진짜 한도 기록에 쓰지 않게(ISSUE-235)
            else _real_home() / "Documents" / "my-skills-data") / "util-chrome-profiles"
DEBUG_DIR = DATA_DIR / "chatgpt-debug"
QUOTA_PATH = DATA_DIR / "chatgpt-quota.json"
HISTORY_PATH = DATA_DIR / "chatgpt-image-history.json"
START_TIMEOUT = 30.0
MIN_GENERATED_DIM = 256
MIN_GENERATED_BYTES = 10_000


class ChatGPTWebError(RuntimeError):
    """명확한 사용자용 종료 오류."""

    exit_code = 2


class LoginRequiredError(ChatGPTWebError):
    """로그인이 필요할 때."""

    exit_code = 3


class RateLimitError(ChatGPTWebError):
    """사용량 한도에 걸렸을 때."""

    exit_code = 4

    def __init__(self, message: str, *, raw_text: str = "", account: str = "") -> None:
        super().__init__(message)
        self.raw_text = raw_text or message
        self.account = account


class GenerationFailedError(ChatGPTWebError):
    """그림 생성이나 저장에 실패했을 때."""

    exit_code = 2


_ERROR_RULES = (
    (
        "login",
        r"(log\s*in to continue|sign\s*in to continue|session expired|"
        r"로그인하여 계속|다시 로그인|로그인이 필요|사용하려면 로그인하세요|무료로 회원가입)",
        "ChatGPT에 로그인되어 있지 않습니다. `python chatgpt_web.py login`으로 로그인하세요.",
    ),
    (
        "limit",
        r"(이미지\s*(?<!\d)0\s*장|(?<!\d)0\s*장을\s*더\s*생성|사용량[이가]?\s*재설정|"
        r"업그레이드해\s*더\s*많이\s*생성|"
        r"(?<!\d)0\s+(?:more\s+)?images?\s+(?:remaining|left)|"
        r"can\s+generate\s+(?<!\d)0\s+(?:more\s+)?images?|no\s+(?:more\s+)?images?\s+(?:remaining|left)|"
        r"(?:usage|image|rate|daily)?\s*limit\s+resets?|usage\s+resets?\s+(?:at|in|on)|"
        r"upgrade\s+to\s+generate\s+more|"
        r"you.ve\s+reached.*limit|reached.*image.*limit|image.*generation.*limit|"
        r"usage\s+limit|rate\s+limit|limit\s+reached|daily\s+limit|"
        r"사용량\s*한도|생성\s*한도|일일\s*한도|한도에\s*도달|한도를\s*초과|"
        r"try\s+again\s+later|나중에\s*다시\s*시도|잠시\s*후\s*다시\s*시도|too\s+many\s+requests)",
        "ChatGPT 사용량 한도에 걸렸습니다.",
    ),
    (
        "failed",
        r"(unable to generate|couldn.t generate|could not generate|failed to generate|"
        r"content policy|violate.*policy|정책을 위반|생성할 수 없|만들 수 없|생성에 실패|"
        r"something went wrong|문제가 발생했습니다|오류가 발생했습니다|network error|네트워크 오류)",
        "ChatGPT 그림 생성에 실패했습니다.",
    ),
)


def _extract_error_snippet(text: str, pattern: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines() if ln.strip()]
    for idx, line in enumerate(lines):
        if re.search(pattern, line.casefold()):
            snippet = line
            if idx + 1 < len(lines) and re.search(
                r"(재설정|오전|오후|기다리|업그레이드|reset|wait|until|\bam\b|\bpm\b|upgrade|\d{1,2}:\d{2}|시|분|hours?|minutes?|mins?)",
                lines[idx + 1],
                re.I,
            ):
                snippet = f"{snippet} {lines[idx + 1]}"
            return snippet[:240]
    collapsed = re.sub(r"\s+", " ", text or "").strip()
    return collapsed[:240]


def classify_error_kind(text: str) -> tuple[str, str] | None:
    """화면·응답 문구에서 (종류, 한 줄 안내)를 판별한다."""
    low = re.sub(r"\s+", " ", text or "").casefold()
    if not low.strip():
        return None
    for kind, pattern, message in _ERROR_RULES:
        if re.search(pattern, low):
            if kind in ("limit", "failed"):
                snippet = _extract_error_snippet(text, pattern)
                if snippet:
                    return kind, f"{message} ({snippet})"
            return kind, message
    return None


def classify_error(text: str) -> str | None:
    found = classify_error_kind(text)
    return found[1] if found else None


def _raise_for_text(text: str) -> None:
    found = classify_error_kind(text)
    if not found:
        return
    kind, message = found
    if kind == "login":
        raise LoginRequiredError(message)
    if kind == "limit":
        raise RateLimitError(message, raw_text=text)
    raise GenerationFailedError(message)


def strip_prompt_text(text: str, prompt: str = "") -> str:
    """대화 본문에서 사용자 지시문 원문을 빼 오판을 막는다."""
    raw = text or ""
    clean_prompt = (prompt or "").strip()
    if not raw or not clean_prompt:
        return raw
    norm_prompt = re.sub(r"\s+", " ", clean_prompt)
    out = raw.replace(clean_prompt, " ")
    if norm_prompt != clean_prompt:
        out = re.sub(re.escape(norm_prompt), " ", out)
    for line in clean_prompt.splitlines():
        ln = line.strip()
        if len(ln) >= 6:
            out = out.replace(ln, " ")
    return out


def check_page_errors(notice_text: str, assistant_text: str = "", prompt: str = "") -> None:
    """입력칸 둘레·알림 영역과 어시스턴트 답글(지시문 제외)에서만 한도·로그인·실패 문구를 판별한다."""
    clean_notice = strip_prompt_text(notice_text, prompt)
    if clean_notice.strip():
        _raise_for_text(clean_notice)
    clean_assistant = strip_prompt_text(assistant_text, prompt)
    if clean_assistant.strip():
        _raise_for_text(clean_assistant)


def is_conversation_started(url: str, user_turns: int, assistant_turns: int, busy: bool) -> bool:
    """보내기 뒤 새 대화 주소(/c/...)나 메시지 말풍선·생성 진행이 시작됐는지 본다."""
    low_url = (url or "").casefold()
    return ("/c/" in low_url) or (user_turns > 0) or (assistant_turns > 0) or bool(busy)


def start_timeout_message(notice_text: str = "", composer_has_text: bool = False) -> str:
    """보내기 후 대화가 시작되지 않았을 때 원인 요약 메시지를 만든다."""
    snippet = re.sub(r"\s+", " ", notice_text or "").strip()[:200]
    if snippet:
        return f"보내기 후 대화가 시작되지 않았습니다: {snippet}"
    if composer_has_text:
        return "보내기 후 대화가 시작되지 않았습니다(입력칸에 글이 남아 있음, 새 대화 주소·내 메시지 말풍선 없음)."
    return "보내기 후 대화가 시작되지 않았습니다(새 대화 주소·내 메시지 말풍선 없음)."


_COLLECT_NOTICE_JS = """(() => {
    const parts = [];
    const seen = new Set();
    const seenNodes = new Set();
    const skipSel = '#prompt-textarea, [contenteditable="true"], textarea, [data-message-author-role="user"], nav, aside, script, style';
    const addText = (root) => {
        if (!root || seen.has(root)) return;
        seen.add(root);
        const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
        let buf = [];
        let node;
        while ((node = w.nextNode())) {
            if (seenNodes.has(node)) continue;
            const p = node.parentElement;
            if (!p || p.closest(skipSel)) continue;
            seenNodes.add(node);
            const t = (node.nodeValue || '').trim();
            if (t) buf.push(t);
        }
        const joined = buf.join(' ').replace(/\\s+/g, ' ').trim();
        if (joined) parts.push(joined);
    };
    const input = [...document.querySelectorAll('#prompt-textarea, [contenteditable="true"], textarea')]
        .find(e => e.getBoundingClientRect().width > 0);
    const form = input ? (input.closest('form') || input.parentElement) : null;
    if (form) {
        addText(form);
        if (form.nextElementSibling) addText(form.nextElementSibling);
        if (form.previousElementSibling) addText(form.previousElementSibling);
        let cur = form.parentElement;
        for (let depth = 0; depth < 20 && cur && cur !== document.body && cur.tagName !== 'MAIN'; depth++) {
            if (cur.querySelector('[data-message-author-role], article')) break;
            const bigImgs = [...cur.querySelectorAll('img')].filter(i => (i.naturalWidth || 0) >= 120);
            if (bigImgs.length > 0) break;
            addText(cur);
            for (const sib of [cur.previousElementSibling, cur.nextElementSibling]) {
                if (!sib || sib.querySelector('[data-message-author-role], article')) continue;
                const sibImgs = [...sib.querySelectorAll('img')].filter(i => (i.naturalWidth || 0) >= 120);
                if (sibImgs.length === 0 && (sib.innerText || '').length < 600) {
                    addText(sib);
                }
            }
            cur = cur.parentElement;
        }
    }
    for (const el of document.querySelectorAll('[role="alert"], [role="status"], [data-testid*="toast"], [class*="toast"], [class*="error"], [class*="limit"]')) {
        if (el.closest(skipSel)) continue;
        addText(el);
    }
    return parts.join('\\n');
})()"""


def login_required(
    url: str,
    text: str,
    *,
    has_session: bool | None = None,
    has_login_button: bool = False,
) -> bool:
    """ChatGPT 입력칸을 쓰기 전에 로그인 화면·비로그인 상태인지 판정한다."""
    low_url = (url or "").casefold()
    if "auth.openai.com" in low_url or "accounts.google.com" in low_url:
        return True
    if has_session is False or has_login_button:
        return True
    norm = re.sub(r"\s+", " ", text or "")
    if re.search(
        r"(log\s*in or sign\s*up|sign\s*up for free|log\s*in to get|"
        r"로그인 또는 회원가입|무료로 회원가입|로그인해 저장된|사용하려면 로그인하세요|"
        r"로그인하여 계속|다시 로그인)",
        norm,
        re.I,
    ):
        return True
    return False


def profile_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or (_real_home() / "AppData" / "Local")) / "my-skills" / "chrome-chatgpt"


def _chrome() -> Path:
    candidates = (
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    )
    for path in candidates:
        if path.is_file():
            return path
    raise ChatGPTWebError("Chrome 실행 파일을 찾지 못했습니다.")


def _request(path: str, data: dict | None = None, timeout: float = 2.0, method: str | None = None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def start_chrome(*, visible: bool = False, url: str = "about:blank", timeout: float = 20) -> bool:
    """전용 Chrome(9224)이 떠 있지 않으면 띄운다. 새로 띄웠으면 True."""
    try:
        _request("/json/version", timeout=0.6)
        return False
    except OSError:
        pass
    pdir = profile_dir()
    pdir.mkdir(parents=True, exist_ok=True)
    args = [
        str(_chrome()),
        f"--remote-debugging-port={PORT}",
        "--remote-debugging-address=127.0.0.1",
        f"--user-data-dir={pdir}",
        "--profile-directory=Default",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        url,
    ]
    if not visible:
        args[1:1] = ["--window-position=-32000,-32000", "--window-size=1280,900"]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(
        args,
        creationflags=flags,
        env=_chrome_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            _request("/json/version", timeout=0.6)
            return True
        except OSError:
            time.sleep(0.25)
    raise ChatGPTWebError(f"전용 Chrome({PORT})을 시작하지 못했습니다.")


class CDP:
    def __init__(self, ws_url: str, timeout: float = 15):
        try:
            import websocket
        except ImportError as exc:
            raise ChatGPTWebError("CDP 연결에 websocket-client가 필요합니다: python -m pip install websocket-client") from exc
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
                    raise ChatGPTWebError(f"CDP {method}: {message['error'].get('message', '오류')}")
                return message.get("result", {})
            if "method" in message:
                self.events.append(message)

    def js(self, expression: str, *, user_gesture: bool = False):
        params = {"expression": expression, "awaitPromise": True, "returnByValue": True}
        if user_gesture:
            params["userGesture"] = True
        result = self.call("Runtime.evaluate", params)
        if result.get("exceptionDetails"):
            raise ChatGPTWebError("ChatGPT 페이지 동작 중 오류가 발생했습니다.")
        return result.get("result", {}).get("value")


def _save_debug(tab: CDP, stage: str) -> Path | None:
    """실패 시 CDP 탭 그림만 데이터 폴더에 저장한다."""
    try:
        result = tab.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        path = DEBUG_DIR / f"chatgpt-{time.strftime('%Y%m%d-%H%M%S')}-{stage}.png"
        path.write_bytes(base64.b64decode(result["data"]))
        return path
    except (OSError, KeyError, ChatGPTWebError):
        return None


def _session_info(tab: CDP) -> dict:
    try:
        raw = tab.js(
            """(async () => {
                try {
                    const r = await fetch('/api/auth/session', {credentials: 'include'});
                    const d = await r.json();
                    return {ok: r.ok, email: d?.user?.email || '', name: d?.user?.name || '', hasToken: !!d?.accessToken};
                } catch (e) {
                    return {ok: false, email: '', name: '', hasToken: false};
                }
            })()"""
        )
        return raw if isinstance(raw, dict) else {}
    except ChatGPTWebError:
        return {}


def _has_login_button(tab: CDP) -> bool:
    try:
        return bool(
            tab.js(
                """(() => !![...document.querySelectorAll('button,a')].find(x => {
                    const r = x.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && /^(로그인|Log in)$/i.test((x.innerText || '').trim());
                }))()"""
            )
        )
    except ChatGPTWebError:
        return False


def select_generated_image(
    candidates: list[dict],
    *,
    url: str,
    baseline_srcs: set[str] | None = None,
) -> dict | None:
    """새 대화(/c/...)의 assistant 메시지 안에서 새로 생성된 고해상도 그림 후보만 고른다."""
    if "/c/" not in (url or "").casefold():
        return None
    base = baseline_srcs or set()
    valid: list[dict] = []
    for item in candidates or []:
        if not isinstance(item, dict):
            continue
        src = str(item.get("src") or "").strip()
        raw_src = str(item.get("rawSrc") or "").strip()
        alt = str(item.get("alt") or "")
        if not src or src in base or (raw_src and raw_src in base):
            continue
        if not item.get("inAssistant") or item.get("inExcluded"):
            continue
        if src.casefold().startswith("data:image/svg"):
            continue
        if re.search(r"(avatar|profile|favicon|emoji|logo|/images-app/promptworks/)", f"{src} {alt}", re.I):
            continue
        w = int(item.get("w") or 0)
        h = int(item.get("h") or 0)
        if w < MIN_GENERATED_DIM or h < MIN_GENERATED_DIM:
            continue
        valid.append({**item, "src": src, "w": w, "h": h, "area": w * h})
    if not valid:
        return None
    valid.sort(key=lambda c: c["area"], reverse=True)
    return valid[0]


def _load_image_history(history_path: Path = HISTORY_PATH) -> dict[str, list[str]]:
    if not history_path:
        return {"urls": [], "hashes": []}
    data, status = shared_json.read(history_path, {"urls": [], "hashes": []}, valid=lambda v: isinstance(v, dict) and isinstance(v.get("urls", []), list) and isinstance(v.get("hashes", []), list))
    if status == "failed":
        raise OSError(f"그림 기록을 읽지 못함: {history_path}")
    try:
        urls = [str(u) for u in (data.get("urls") or []) if isinstance(u, str)]
        hashes = [str(h) for h in (data.get("hashes") or []) if isinstance(h, str)]
        return {"urls": urls[-200:], "hashes": hashes[-200:]}
    except (ValueError, TypeError):
        return {"urls": [], "hashes": []}


def _record_image_history(src: str, digest: str, history_path: Path = HISTORY_PATH) -> None:
    if not history_path:
        return
    try:
        with shared_json.lock(history_path):
            history = _load_image_history(history_path)
            if src and src not in history["urls"]:
                history["urls"].append(src)
                history["urls"] = history["urls"][-200:]
            if digest and digest not in history["hashes"]:
                history["hashes"].append(digest)
                history["hashes"] = history["hashes"][-200:]
            shared_json.write(history_path, json.dumps(history, ensure_ascii=False, indent=2))
    except OSError as exc:
        print(f"그림 기록을 저장하지 못했습니다: {exc}")
        return


def validate_downloaded_image(
    data: bytes,
    src: str = "",
    *,
    history_path: Path | None = HISTORY_PATH,
) -> tuple[str, int, int, str]:
    """내려받은 그림이 최소 크기·해상도를 만족하고 이전 실행과 겹치지 않는지 검증한다."""
    if not data or len(data) < MIN_GENERATED_BYTES:
        raise GenerationFailedError(
            f"생성된 그림 크기가 너무 작습니다({len(data) if data else 0} bytes < {MIN_GENERATED_BYTES} bytes)."
        )
    fmt, width, height = inspect_image_bytes(data)
    if width < MIN_GENERATED_DIM or height < MIN_GENERATED_DIM:
        raise GenerationFailedError(
            f"생성된 그림 해상도가 너무 작습니다({width}x{height} < {MIN_GENERATED_DIM}px)."
        )
    digest = hashlib.sha256(data).hexdigest()
    if history_path is not None:
        try:
            history = _load_image_history(history_path)
        except OSError as exc:
            print(f"그림 기록을 읽지 못했습니다: {type(exc).__name__}")
            history = {"urls": [], "hashes": []}
        if src and src in history["urls"]:
            raise GenerationFailedError("새로 생성된 그림이 아니라 이전 실행과 같은 그림 주소입니다.")
        if digest in history["hashes"]:
            raise GenerationFailedError("새로 생성된 그림이 아니라 이전 실행과 동일한 그림 파일입니다.")
    return fmt, width, height, digest


def resolve_out_path(out: str | Path) -> Path:
    raw = str(out or "").strip()
    if not raw:
        raise ValueError("저장할 파일 경로가 비어 있습니다.")
    path = Path(raw).expanduser().resolve()
    if path.exists() and path.is_dir():
        raise ValueError(f"저장 경로가 폴더입니다: {path}")
    return path


def inspect_image_bytes(data: bytes) -> tuple[str, int, int]:
    """그림 바이트의 (형식, 가로, 세로)를 읽는다. 그림이 아니거나 손상되면 GenerationFailedError."""
    if not data or len(data) < 24:
        raise GenerationFailedError("받은 그림 데이터가 비어 있거나 너무 작습니다.")
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        if width <= 0 or height <= 0:
            raise GenerationFailedError("PNG 크기가 올바르지 않습니다.")
        return "PNG", width, height
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "UNKNOWN").upper()
            return fmt, int(img.width), int(img.height)
    except Exception as exc:
        raise GenerationFailedError(f"올바른 그림 파일이 아닙니다: {exc}") from exc


def save_image_bytes(data: bytes, out: str | Path) -> tuple[Path, int, int, int]:
    """그림 바이트를 검사해 저장한다(.png 면 PNG 로 변환). (경로, 바이트, 가로, 세로) 반환."""
    out_path = resolve_out_path(out)
    fmt, width, height = inspect_image_bytes(data)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".png" and fmt != "PNG":
        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as img:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                payload = buf.getvalue()
            fmt, width, height = inspect_image_bytes(payload)
        except Exception as exc:
            raise GenerationFailedError(f"PNG 변환에 실패했습니다: {exc}") from exc
    else:
        payload = data
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, out_path)
    return out_path, len(payload), width, height


def _delegate_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "util-ai-delegate"


def _load_mail_code():
    d = str(_delegate_dir())
    if d not in sys.path:
        sys.path.insert(0, d)
    import mail_code

    return mail_code


def account_matches(current_email: str, target_account: str) -> bool:
    """현재 로그인된 이메일이 지정한 계정(이메일 또는 앞부분)과 같은지 확인한다."""
    tgt = (target_account or "").strip().casefold()
    if not tgt:
        return True
    cur = (current_email or "").strip().casefold()
    if not cur:
        return False
    if "@" in tgt:
        return cur == tgt
    return cur.split("@", 1)[0] == tgt


def parse_reset_time(text: str, *, now: datetime | None = None) -> datetime:
    """한도 안내 문구에서 다시 찰 시각(로컬 타임존)을 읽는다. 못 읽으면 1시간 뒤."""
    cur = now or datetime.now().astimezone()
    if cur.tzinfo is None:
        cur = cur.astimezone()
    raw = re.sub(r"\s+", " ", text or "").strip()

    # 1. 상대 시간: "2시간 30분 후", "45분 후", "in 2 hours 15 minutes"
    rel_ko = re.search(r"(?:(\d+)\s*시간)?\s*(?:(\d+)\s*분)?\s*(?:후|뒤)", raw)
    if rel_ko and (rel_ko.group(1) or rel_ko.group(2)):
        hrs = int(rel_ko.group(1) or 0)
        mins = int(rel_ko.group(2) or 0)
        if hrs or mins:
            return cur + timedelta(hours=hrs, minutes=mins)

    rel_en = re.search(
        r"\bin\s+(?:(\d+)\s*hours?)?\s*(?:and\s+)?(?:(\d+)\s*(?:minutes?|mins?))?",
        raw,
        re.I,
    )
    if rel_en and (rel_en.group(1) or rel_en.group(2)):
        hrs = int(rel_en.group(1) or 0)
        mins = int(rel_en.group(2) or 0)
        if hrs or mins:
            return cur + timedelta(hours=hrs, minutes=mins)

    is_tomorrow = bool(re.search(r"(내일|tomorrow)", raw, re.I))

    # 2. 한국어 오전/오후 시각: "오후 2:58", "오전 9시 5분", "14:30"
    m_ko = re.search(r"(오전|오후)\s*(\d{1,2})\s*(?::|시)\s*(\d{1,2})?\s*분?", raw)
    if m_ko:
        ampm, h_str, min_str = m_ko.group(1), m_ko.group(2), m_ko.group(3)
        hour = int(h_str) % 12
        if ampm == "오후":
            hour += 12
        minute = int(min_str or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            target = cur.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if is_tomorrow or target <= cur:
                target += timedelta(days=1)
            return target

    # 3. 영어 AM/PM 시각: "2:58 PM", "12:00 AM", "3 PM"
    m_en = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(AM|PM)\b", raw, re.I)
    if m_en:
        hour = int(m_en.group(1)) % 12
        if m_en.group(3).upper() == "PM":
            hour += 12
        minute = int(m_en.group(2) or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            target = cur.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if is_tomorrow or target <= cur:
                target += timedelta(days=1)
            return target

    # 4. 24시간 HH:MM
    m_24 = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", raw)
    if m_24:
        hour, minute = int(m_24.group(1)), int(m_24.group(2))
        target = cur.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if is_tomorrow or target <= cur:
            target += timedelta(days=1)
        return target

    return cur + timedelta(hours=1)


def _load_quota(quota_path: Path = QUOTA_PATH) -> dict[str, dict]:
    if not quota_path:
        return {}
    data, status = shared_json.read(quota_path, {}, valid=lambda v: isinstance(v, dict))
    if status == "failed":
        raise OSError(f"계정 한도 기록을 읽지 못함: {quota_path}")
    try:
        accts = data.get("accounts") if isinstance(data, dict) else {}
        return dict(accts) if isinstance(accts, dict) else {}
    except (ValueError, TypeError):
        return {}


def _save_quota(accounts_map: dict[str, dict], quota_path: Path = QUOTA_PATH) -> None:
    if not quota_path:
        return
    shared_json.write(quota_path, json.dumps({"accounts": accounts_map}, ensure_ascii=False, indent=2))


def _quota_entry_for(account: str, accounts_map: dict[str, dict]) -> dict | None:
    low = (account or "").strip().casefold()
    if not low:
        return None
    if low in accounts_map:
        return accounts_map[low]
    if "@" not in low:
        for k, v in accounts_map.items():
            if k.casefold().split("@", 1)[0] == low:
                return v
    else:
        head = low.split("@", 1)[0]
        if head in accounts_map:
            return accounts_map[head]
    return None


def quota_reset_for(
    account: str,
    *,
    quota_path: Path = QUOTA_PATH,
    now: datetime | None = None,
) -> datetime | None:
    """계정이 아직 한도 대기 중이면 다시 찰 시각을, 쓸 수 있으면 None 을 돌려준다."""
    cur = now or datetime.now().astimezone()
    if cur.tzinfo is None:
        cur = cur.astimezone()
    try:
        entry = _quota_entry_for(account, _load_quota(quota_path))
    except OSError:
        return None
    if not isinstance(entry, dict):
        return None
    raw_ts = entry.get("reset_at")
    if not raw_ts:
        return None
    try:
        reset_dt = datetime.fromisoformat(str(raw_ts))
        if reset_dt.tzinfo is None:
            reset_dt = reset_dt.replace(tzinfo=cur.tzinfo)
    except ValueError:
        return None
    return reset_dt if cur < reset_dt else None


def record_account_quota(
    account: str,
    raw_text: str,
    *,
    quota_path: Path = QUOTA_PATH,
    now: datetime | None = None,
) -> datetime | None:
    """한도에 걸린 계정의 다시 찰 시각을 quota 파일에 기록한다."""
    key = (account or "").strip().casefold()
    if not key or not quota_path:
        return None
    cur = now or datetime.now().astimezone()
    if cur.tzinfo is None:
        cur = cur.astimezone()
    reset_dt = parse_reset_time(raw_text, now=cur)
    try:
        with shared_json.lock(quota_path):
            accounts_map = _load_quota(quota_path)
            accounts_map[key] = {
                "reset_at": reset_dt.isoformat(),
                "raw": re.sub(r"\s+", " ", raw_text or "").strip()[:240],
                "updated_at": cur.isoformat(),
            }
            _save_quota(accounts_map, quota_path)
    except OSError as exc:
        print(f"계정 한도 기록을 저장하지 못했습니다: {exc}")
    return reset_dt


def _memo_candidates(account_hint: str = "") -> list[str]:
    """공유 config.json 과 로컬 config.json 에서 메모 계정 이메일 후보를 모은다."""
    emails: list[str] = []
    candidates = [
        _real_home() / "Documents" / "my-skills-data" / "util-chrome-profiles" / "config.json",
    ]
    for var in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer"):
        base = os.environ.get(var)
        if base:
            candidates.insert(0, Path(base) / "95. 개인" / "my-skills-data" / "util-chrome-profiles" / "config.json")
    for cfg in candidates:
        if cfg.is_file():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                memo = data.get("memo_accounts")
                if isinstance(memo, dict):
                    for v in memo.values():
                        if isinstance(v, str) and "@" in v and v not in emails:
                            emails.append(v)
                elif isinstance(memo, list):
                    for item in memo:
                        val = item.get("email") if isinstance(item, dict) else item
                        if isinstance(val, str) and "@" in val and val not in emails:
                            emails.append(val)
            except (OSError, ValueError):
                pass
    if account_hint:
        low = account_hint.strip().casefold()
        if "@" in low:
            return [account_hint.strip()]
        exact_head = [em for em in emails if em.split("@", 1)[0].casefold() == low]
        if exact_head:
            return exact_head
        return [em for em in emails if em.casefold().startswith(low)]
    return emails


def resolve_account_list(accounts_spec: str) -> list[str]:
    """--accounts 문자열(쉼표 구분 또는 'memo')을 순서대로 계정 목록으로 푼다."""
    raw = (accounts_spec or "").strip()
    if not raw:
        return []
    if raw.casefold() == "memo":
        memo = _memo_candidates()
        if not memo:
            raise ChatGPTWebError("크롬 프로필 매니저 config.json 에서 메모 계정(memo_accounts)을 찾지 못했습니다.")
        return memo
    out: list[str] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if token.casefold() == "memo":
            for em in _memo_candidates():
                if em not in out:
                    out.append(em)
            continue
        matched = _memo_candidates(token)
        resolved = matched[0] if len(matched) == 1 else token
        if resolved not in out:
            out.append(resolved)
    return out


def _pick_imap_memo(account_hint: str = "") -> tuple[str, dict] | tuple[None, dict]:
    mail_code = _load_mail_code()
    vals = mail_code._env()
    candidates = _memo_candidates(account_hint)
    for em in candidates:
        box, host, mail_pw = mail_code.mailbox_for(em, vals)
        if host and mail_pw and mail_code._imap_works(box, host, mail_pw):
            return em, vals
    if account_hint and "@" in account_hint:
        return account_hint.strip(), vals
    return (candidates[0], vals) if candidates else (None, vals)


def _fetch_openai_code_imap(email_addr: str, vals: dict, since: datetime, wait: int = 90) -> tuple[str | None, str]:
    """Nate IMAP 은 (RFC822) 로 본문을 주지 않아 (BODY.PEEK[]) 를 쓴다."""
    mail_code = _load_mail_code()
    box, host, mail_pw = mail_code.mailbox_for(email_addr, vals)
    if not host:
        return None, f"{box}: IMAP 미지원 메일함"
    if not mail_pw:
        return None, f"{box}: .env 에 메일 비밀번호 없음"
    end = time.monotonic() + wait
    while True:
        try:
            with imaplib.IMAP4_SSL(host, 993, timeout=20) as imap:
                user = box.split("@")[0] if box.lower().endswith("@naver.com") else box
                imap.login(user, mail_pw)
                imap.select("INBOX", readonly=True)
                day = (since - timedelta(days=1)).strftime("%d-%b-%Y")
                _, data = imap.search(None, "SINCE", day)
                ids = data[0].split()[-20:]
                for num in reversed(ids):
                    _, parts = imap.fetch(num, "(BODY.PEEK[])")
                    raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                    if not raw:
                        continue
                    msg = email.message_from_bytes(raw)
                    when = email.utils.parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
                    if when and when.tzinfo and when < since:
                        continue
                    code = mail_code.code_in(msg)
                    if code:
                        return code, ""
        except (imaplib.IMAP4.error, OSError) as exc:
            if time.monotonic() >= end:
                return None, f"{box}: IMAP 오류({type(exc).__name__})"
        if time.monotonic() >= end:
            return None, f"{box}: {wait}초 안에 인증 코드 메일이 안 옴"
        time.sleep(3)


def _click_button_by_text(tab: CDP, pattern: str) -> bool:
    return bool(
        tab.js(
            f"""(() => {{
                const re = new RegExp({json.dumps(pattern)}, 'i');
                const b = [...document.querySelectorAll('button,a,[role=button]')].find(x => {{
                    const r = x.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && re.test((x.innerText || x.getAttribute('aria-label') || '').trim());
                }});
                if (!b) return false;
                b.click();
                return true;
            }})()""",
            user_gesture=True,
        )
    )


def _insert_into_input(tab: CDP, selector: str, value: str) -> bool:
    focused = tab.js(
        f"""(() => {{
            const el = [...document.querySelectorAll({json.dumps(selector)})].find(x => {{
                if (x.type === 'hidden' || x.readOnly) return false;   // 코드 화면 맨 위 이메일 칸은 읽기 전용
                const r = x.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            }});
            if (!el) return false;
            el.focus();
            el.value = '';
            return true;
        }})()""",
        user_gesture=True,
    )
    if not focused:
        return False
    tab.call("Input.insertText", {"text": value})
    return True


def _pick_saved_or_other_account(tab: CDP, account_hint: str = "") -> str:
    """ChatGPT '다시 만나 반갑습니다' 창: 기억된 카드가 요청 계정이면 그것, 아니면 '다른 계정으로 로그인'."""
    return tab.js(
        f"""(() => {{
            const hint = {json.dumps((account_hint or "").casefold())};
            const vis = x => {{ const r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0; }};
            const btns = [...document.querySelectorAll('button, [role=button], a')].filter(vis);
            if (hint) {{
                const m = btns.find(x => (x.innerText || '').toLowerCase().includes(hint));
                if (m) {{ m.click(); return 'matched'; }}
            }}
            const other = btns.find(x => /(다른 계정으로 로그인|Log in with another account|Use another account)/i.test((x.innerText || '').trim()));
            if (other) {{ other.click(); return 'other'; }}
            return '';
        }})()""",
        user_gesture=True,
    ) or ""


def _try_google_login(tab: CDP, account_hint: str = "") -> tuple[bool, str]:
    """전용 프로필에 이미 로그인된 Google 계정이 있으면 Google 로 계속하기를 시도한다."""
    # '다시 만나 반갑습니다'(앞 계정 기억) 창이면 같은 계정 카드나 '다른 계정으로 로그인'을 먼저 누른다
    clicked = False
    end_btn = time.monotonic() + 12
    while time.monotonic() < end_btn:
        if _click_button_by_text(tab, r"(Google 계정으로 계속|Continue with Google)"):
            clicked = True
            break
        _pick_saved_or_other_account(tab, account_hint)
        time.sleep(1.0)
    if not clicked:
        return False, "Google 로 계속하기 단추를 찾지 못했습니다"
    end = time.monotonic() + 30
    while time.monotonic() < end:
        time.sleep(1.2)
        try:
            url = tab.js("location.href") or ""
            text = tab.js("document.body?.innerText || ''") or ""
        except ChatGPTWebError:
            continue
        if "chatgpt.com" in url and "auth.openai.com" not in url and not _has_login_button(tab):
            sess = _session_info(tab)
            if sess.get("hasToken") or sess.get("email"):
                return True, ""
        if "accounts.google.com" in url:
            if re.search(r"(전화번호|휴대전화|phone number|verify|비밀번호 입력|Enter your password|Sign in)", text, re.I):
                if re.search(r"(이메일 또는 휴대전화|Email or phone|비밀번호 입력|Enter your password|전화번호|phone)", text, re.I):
                    return False, "Google 로그인(계정/비밀번호/본인확인)이 필요합니다"
            # Try clicking matching saved Google account or consent button
            if account_hint:
                # 계정 고르기: 실제 눌리는 칸은 [data-identifier](role=link). 바깥 li 를 누르면 안 넘어간다
                tab.js(
                    f"""(() => {{
                        const hint = {json.dumps(account_hint.casefold())};
                        const ok = v => {{ v = (v || '').toLowerCase(); return hint.includes('@') ? v === hint : v.split('@')[0] === hint; }};
                        const el = [...document.querySelectorAll('[data-identifier]')].find(x => ok(x.getAttribute('data-identifier')));
                        if (el) el.click();
                    }})()""",
                    user_gesture=True,
                )
            _click_button_by_text(tab, r"^(계속|Continue|허용|Allow)$")
        if "auth.openai.com" in url:
            _click_button_by_text(tab, r"^(계속|Continue)$")
    return False, "Google 로그인 시간 초과"


def _try_memo_login(tab: CDP, email_addr: str, vals: dict) -> tuple[bool, str]:
    """util-ai-delegate 메모 계정 녹화 절차(recipes/openai_email_login.json)를 CDP 로 재사용한다."""
    mail_code = _load_mail_code()
    pw = (
        mail_code._setting("PW_" + mail_code.key(email_addr), vals)
        or mail_code._setting("PW", vals)
    )
    box, host, mail_pw = mail_code.mailbox_for(email_addr, vals)
    imap_ok = bool(host and mail_pw and mail_code._imap_works(box, host, mail_pw))
    started = datetime.now(timezone.utc) - timedelta(seconds=15)

    # Open login modal if on chatgpt.com landing
    if _has_login_button(tab):
        _click_button_by_text(tab, r"^(로그인|Log in)$")

    email_submitted = False
    wait_email_end = time.monotonic() + 15
    while time.monotonic() < wait_email_end:
        if _insert_into_input(tab, "input[type=email], input[name=email], input[name=login_hint]", email_addr):
            time.sleep(0.4)
            if not _click_button_by_text(tab, r"^(계속|Continue)$"):
                return False, "이메일 계속 단추를 찾지 못했습니다"
            email_submitted = True
            break
        # "다시 만나 반갑습니다 / 계속하려면 계정을 선택하세요" 모달 처리
        picked_saved = tab.js(
            f"""(() => {{
                const target = {json.dumps(email_addr.casefold())};
                const btns = [...document.querySelectorAll('button, [role=button], a')];
                const match = btns.find(x => {{
                    const r = x.getBoundingClientRect();
                    const txt = (x.innerText || '').toLowerCase();
                    return r.width > 0 && r.height > 0 && txt.includes(target);
                }});
                if (match) {{
                    match.click();
                    return 'matched';
                }}
                const other = btns.find(x => {{
                    const r = x.getBoundingClientRect();
                    const txt = (x.innerText || '').trim();
                    return r.width > 0 && r.height > 0 && /(다른 계정으로 로그인|Log in with another account|Use another account)/i.test(txt);
                }});
                if (other) {{
                    other.click();
                    return 'other';
                }}
                return '';
            }})()""",
            user_gesture=True,
        )
        if picked_saved == "matched":
            email_submitted = True
            break
        time.sleep(0.5)
    if not email_submitted:
        return False, "이메일 입력칸을 찾지 못했습니다"

    did_pw = False
    did_code = False
    end = time.monotonic() + 120
    while time.monotonic() < end:
        time.sleep(1.5)
        try:
            url = tab.js("location.href") or ""
            text = tab.js("document.body?.innerText || ''") or ""
        except ChatGPTWebError:
            continue
        if re.search(r"(시도가 너무 많습니다|Too many|전화번호|휴대전화 번호|phone number|captcha|verify you are human)", text, re.I):
            return False, "보안/전화번호 확인 또는 시도 횟수 제한이 떴습니다"
        if re.search(r"(올바르지 않습니다|Incorrect|Wrong email|잘못된 코드|Invalid code|유효하지 않)", text, re.I):
            return False, "이메일·비밀번호 또는 인증 코드가 올바르지 않습니다"
        if "chatgpt.com" in url and "auth.openai.com" not in url and not _has_login_button(tab):
            sess = _session_info(tab)
            if sess.get("hasToken") or sess.get("email"):
                return True, ""
        has_pw_box = tab.js(
            "!![...document.querySelectorAll('input[type=password],input[name=password]')].find(x=>x.getBoundingClientRect().width>0)"
        )
        if has_pw_box and not did_pw:
            if not pw:
                return False, ".env 에 ChatGPT 비밀번호가 없습니다"
            did_pw = True
            _insert_into_input(tab, "input[type=password], input[name=password]", pw)
            time.sleep(0.4)
            _click_button_by_text(tab, r"^(계속|Continue)$")
            continue
        if ("email-verification" in url or "인증 코드" in text or "verification code" in text.lower()) and not did_code:
            if not imap_ok and pw and not did_pw:
                if _click_button_by_text(tab, r"^(비밀번호로 계속하기|Continue with password)$"):
                    continue
            has_code_box = tab.js(
                "!![...document.querySelectorAll('input')].find(x=>x.type!=='hidden'&&x.getBoundingClientRect().width>0)"
            )
            if has_code_box:
                did_code = True
                code, why = _fetch_openai_code_imap(email_addr, vals, started, wait=30)
                if not code and _click_button_by_text(tab, r"(이메일 다시 보내기|Resend email)"):
                    code, why = _fetch_openai_code_imap(email_addr, vals, started, wait=60)
                if not code and pw and not did_pw and _click_button_by_text(tab, r"^(비밀번호로 계속하기|Continue with password)$"):
                    did_code = False
                    continue
                if not code:
                    return False, why or "인증 코드를 받지 못했습니다"
                _insert_into_input(tab, "input[name=code], input[type=text], input[inputmode=numeric], input", code)
                time.sleep(0.4)
                _click_button_by_text(tab, r"^(계속|Continue)$")
    return False, "로그인 완료 대기 시간 초과"


def _logout_current_session(tab: CDP) -> None:
    """현재 ChatGPT/OpenAI 세션을 CDP 쿠키·스토리지 정리로 로그아웃한다."""
    try:
        tab.call("Network.enable")
        cookies = tab.call("Network.getAllCookies").get("cookies", [])
        for c in cookies:
            domain = str(c.get("domain") or "").casefold()
            if "chatgpt.com" in domain or "openai.com" in domain:
                tab.call(
                    "Network.deleteCookies",
                    {
                        "name": c["name"],
                        "domain": c["domain"],
                        "path": c.get("path", "/"),
                    },
                )
    except ChatGPTWebError:
        pass
    try:
        tab.js("try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}")
    except ChatGPTWebError:
        pass
    tab.call("Page.navigate", {"url": CHATGPT})
    end = time.monotonic() + 20
    while time.monotonic() < end:
        time.sleep(0.5)
        try:
            url = tab.js("location.href") or ""
            ready_state = tab.js("document.readyState") or ""
            if "auth.openai.com" in url or _has_login_button(tab):
                return
            if "chatgpt.com" in url and ready_state == "complete":
                sess = _session_info(tab)
                if not sess.get("hasToken") and not sess.get("email"):
                    return
        except ChatGPTWebError:
            continue


def login(*, account: str = "", use_google: bool = False, visible: bool = False) -> str:
    """전용 Chrome(9224) 으로 chatgpt.com 로그인 상태를 확인하고, 필요 시 자동 로그인한다."""
    started_here = start_chrome(visible=visible, url=CHATGPT)
    req = urllib.request.Request(BASE + "/json/new?" + urllib.parse.quote(CHATGPT, safe=":/?=&"), method="PUT")
    with urllib.request.urlopen(req, timeout=10) as r:
        target = json.loads(r.read())
    tab = CDP(target["webSocketDebuggerUrl"])
    logged_in_ok = False
    try:
        tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        tab.call("Page.enable")
        tab.call("Runtime.enable")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            url = tab.js("location.href") or ""
            body = tab.js("document.body?.innerText || ''") or ""
            sess = _session_info(tab)
            if sess.get("hasToken") or (sess.get("email") and not _has_login_button(tab)):
                email_shown = sess.get("email", "")
                head = email_shown.split("@")[0] if "@" in email_shown else (sess.get("name") or "계정")
                if not account or account_matches(email_shown, account):
                    logged_in_ok = True
                    return f"이미 로그인됨: {head}"
                _logout_current_session(tab)
                break
            if _has_login_button(tab) or "auth.openai.com" in url or len(body.strip()) > 30:
                break
            time.sleep(0.5)

        if use_google:
            if _has_login_button(tab):
                _click_button_by_text(tab, r"^(로그인|Log in)$")
                time.sleep(1.5)
            ok, reason = _try_google_login(tab, account)
        else:
            memo_email, vals = _pick_imap_memo(account)
            if memo_email:
                ok, reason = _try_memo_login(tab, memo_email, vals)
            else:
                if _has_login_button(tab):
                    _click_button_by_text(tab, r"^(로그인|Log in)$")
                    time.sleep(1.5)
                ok, reason = _try_google_login(tab, account)

        if not ok:
            _save_debug(tab, "login-needed")
            raise LoginRequiredError(f"NEED_LOGIN: {reason}")
        time.sleep(2.5)
        sess = _session_info(tab)
        email_shown = sess.get("email", "")
        if account and email_shown and not account_matches(email_shown, account):
            _save_debug(tab, "login-mismatch")
            raise LoginRequiredError("NEED_LOGIN: 요청한 계정과 다른 계정으로 로그인되었습니다")
        head = email_shown.split("@")[0] if "@" in email_shown else (sess.get("name") or "계정")
        logged_in_ok = True
        return f"로그인 완료: {head}"
    finally:
        try:
            if started_here and logged_in_ok:
                tab.call("Browser.close")
        except Exception:
            pass
        try:
            tab.ws.close()
        except Exception:
            pass
        if not (started_here and logged_in_ok):
            try:
                urllib.request.urlopen(urllib.request.Request(BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
            except OSError:
                pass


def generate_image(
    prompt: str,
    out: str | Path,
    timeout: float = DEFAULT_TIMEOUT,
    *,
    history_path: Path | None = HISTORY_PATH,
    quota_path: Path | None = QUOTA_PATH,
) -> Path:
    """새 대화에서 그림 지시문을 보내고, 완성된 원본 해상도 그림을 PNG 로 저장한다."""
    if not (prompt or "").strip():
        raise ValueError("지시문이 비어 있습니다.")
    out_path = resolve_out_path(out)
    try:
        start_chrome()
        req = urllib.request.Request(BASE + "/json/new?" + urllib.parse.quote(CHATGPT_IMAGES, safe=":/?=&"), method="PUT")
        with urllib.request.urlopen(req, timeout=10) as r:
            target = json.loads(r.read())
    except OSError as exc:
        raise ChatGPTWebError(f"전용 Chrome 탭을 열지 못했습니다: {exc}") from exc

    tab = CDP(target["webSocketDebuggerUrl"], timeout=20)
    current_email = ""
    try:
        tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        tab.call("Page.enable")
        tab.call("Runtime.enable")

        # 1. 인증 및 입력칸 확인
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            url = tab.js("location.href") or ""
            ready_state = tab.js("document.readyState") or ""
            body = tab.js("document.body?.innerText || ''") or ""
            sess = _session_info(tab) if "chatgpt.com" in url else {}
            if sess.get("email"):
                current_email = str(sess["email"])
            has_sess = bool(sess.get("hasToken") or sess.get("email"))
            sess_known_empty = False if (sess.get("ok") and not has_sess and ready_state == "complete") else None
            has_login_btn = _has_login_button(tab)
            if "auth.openai.com" in url or "accounts.google.com" in url:
                shot = _save_debug(tab, "login-required")
                raise LoginRequiredError(
                    "ChatGPT에 로그인되어 있지 않습니다. `python chatgpt_web.py login`으로 로그인하세요."
                    + (f" 진단 그림: {shot}" if shot else "")
                )
            if "chatgpt.com" in url and ready_state == "complete" and login_required(
                url, body, has_session=(True if has_sess else sess_known_empty), has_login_button=has_login_btn
            ):
                shot = _save_debug(tab, "login-required")
                raise LoginRequiredError(
                    "ChatGPT에 로그인되어 있지 않습니다. `python chatgpt_web.py login`으로 로그인하세요."
                    + (f" 진단 그림: {shot}" if shot else "")
                )
            notice = tab.js(_COLLECT_NOTICE_JS) or ""
            check_page_errors(notice, prompt=prompt)
            ready = tab.js(
                "!![...document.querySelectorAll('#prompt-textarea, [contenteditable=true], textarea')].find(e=>e.getBoundingClientRect().width>0)"
            )
            if ready and has_sess:
                break
            time.sleep(0.5)
        else:
            shot = _save_debug(tab, "composer-timeout")
            raise ChatGPTWebError("ChatGPT 그림 입력칸을 찾지 못했습니다." + (f" 진단 그림: {shot}" if shot else ""))

        # 2. 기준선(기존 템플릿 썸네일 등) 기록 — 절대 템플릿 그림을 고르지 않기 위함
        baseline_srcs = set(
            tab.js("[...document.querySelectorAll('img')].flatMap(i => [i.currentSrc || '', i.src || '']).filter(Boolean)") or []
        )

        # 3. 지시문 입력 (CDP Input.insertText, 화면·클립보드 조작 없음)
        focused = tab.js(
            """(() => {
                const el = [...document.querySelectorAll('#prompt-textarea, [contenteditable=true], textarea')].find(e => e.getBoundingClientRect().width > 0);
                if (!el) return false;
                el.focus();
                if (el.tagName === 'TEXTAREA') {
                    el.value = '';
                } else {
                    const sel = window.getSelection();
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    sel.removeAllRanges();
                    sel.addRange(range);
                }
                return true;
            })()""",
            user_gesture=True,
        )
        if not focused:
            raise ChatGPTWebError("ChatGPT 입력칸에 초점을 주지 못했습니다.")
        tab.call("Input.insertText", {"text": prompt.strip()})
        time.sleep(0.6)
        check_page_errors(tab.js(_COLLECT_NOTICE_JS) or "", prompt=prompt)

        # 4. 보내기 단추 누르기
        sent = tab.js(
            """(() => {
                const selectors = [
                    '[data-testid="send-button"]',
                    'button[aria-label*="메시지 보내기"]',
                    'button[aria-label*="보내기"]',
                    'button[aria-label*="Send"]',
                    'form button[type="submit"]',
                ];
                for (const sel of selectors) {
                    const b = [...document.querySelectorAll(sel)].find(x => {
                        const r = x.getBoundingClientRect();
                        return r.width > 0 && r.height > 0 && !x.disabled;
                    });
                    if (b) { b.click(); return true; }
                }
                return false;
            })()""",
            user_gesture=True,
        )
        if not sent:
            shot = _save_debug(tab, "send-missing")
            raise ChatGPTWebError("ChatGPT 보내기 단추를 찾지 못했습니다." + (f" 진단 그림: {shot}" if shot else ""))

        # 5. 생성 완료 대기 (흐린 미리보기·스트리밍 중 썸네일 제외)
        end = time.monotonic() + timeout
        start_deadline = time.monotonic() + min(timeout, START_TIMEOUT)
        started_chat = False
        last_candidate: tuple[str, int, int] | None = None
        stable_since: float | None = None
        idle_without_image_since: float | None = None

        while time.monotonic() < end:
            state = tab.js(
                """((collectNotice) => {
                    const stopBtn = !![...document.querySelectorAll(
                        '[data-testid="stop-button"], button[aria-label*="중지"], button[aria-label*="Stop"]'
                    )].find(x => x.getBoundingClientRect().width > 0);
                    const userTurns = [...document.querySelectorAll('[data-message-author-role="user"]')];
                    const assistantTurns = [...document.querySelectorAll('[data-message-author-role="assistant"]')];
                    const turns = assistantTurns.length
                        ? assistantTurns
                        : [...document.querySelectorAll('article')].filter(a => !a.querySelector('[data-message-author-role="user"]') && !(a.innerText || '').startsWith('나의 말'));
                    let assistantText = turns.map(t => t.innerText || '').join('\\n');
                    if (!assistantText && location.href.includes('/c/')) {
                        const mainEl = document.querySelector('main');
                        if (mainEl) {
                            const w = document.createTreeWalker(mainEl, NodeFilter.SHOW_TEXT);
                            const buf = [];
                            let node;
                            while ((node = w.nextNode())) {
                                const p = node.parentElement;
                                if (!p || p.closest('form, nav, aside, header, #prompt-textarea, [contenteditable="true"], textarea, [data-message-author-role="user"], script, style')) continue;
                                const t = (node.nodeValue || '').trim();
                                if (t) buf.push(t);
                            }
                            assistantText = buf.join('\\n');
                        }
                    }
                    const noticeText = collectNotice();
                    const inputEl = [...document.querySelectorAll('#prompt-textarea, [contenteditable="true"], textarea')]
                        .find(e => e.getBoundingClientRect().width > 0);
                    const composerHasText = !!(inputEl && (inputEl.value || inputEl.innerText || '').trim());
                    const generatingText = /(이미지 생성 중|Creating image|Getting started|이미지를 생성하고|Generating image)/i.test(assistantText);

                    const candidates = [...document.querySelectorAll('img')]
                        .filter(img => {
                            if (!img.complete || img.naturalWidth <= 0 || img.naturalHeight <= 0) return false;
                            const st = getComputedStyle(img);
                            if (st.display === 'none' || st.visibility === 'hidden') return false;
                            if ((st.filter || '').includes('blur(')) return false;
                            if (parseFloat(st.opacity || '1') < 0.9) return false;
                            return true;
                        })
                        .map(img => ({
                            src: img.currentSrc || img.src || '',
                            rawSrc: img.src || '',
                            alt: img.alt || '',
                            w: img.naturalWidth,
                            h: img.naturalHeight,
                            inAssistant: !!img.closest('[data-message-author-role="assistant"], [data-testid="generated-image-preview"], [data-testid="generated-image-gallery"]'),
                            inExcluded: !!img.closest('nav, aside, header, [data-testid*="sidebar"], [data-testid*="explore"], [data-testid*="template"], [data-message-author-role="user"]'),
                        }));

                    return {
                        url: location.href,
                        busy: stopBtn || generatingText,
                        assistantText,
                        noticeText,
                        userTurnsCount: userTurns.length,
                        turnsCount: turns.length,
                        composerHasText,
                        candidates,
                    };
                })(() => """ + _COLLECT_NOTICE_JS + ")"
            )
            if not isinstance(state, dict):
                time.sleep(1.0)
                continue

            check_page_errors(state.get("noticeText", ""), state.get("assistantText", ""), prompt=prompt)

            best = select_generated_image(
                state.get("candidates") or ([] if state.get("best") is None else [state["best"]]),
                url=state.get("url", ""),
                baseline_srcs=baseline_srcs,
            )
            busy = bool(state.get("busy"))
            if is_conversation_started(
                state.get("url", ""),
                int(state.get("userTurnsCount", 0) or 0),
                int(state.get("turnsCount", 0) or 0),
                busy,
            ):
                started_chat = True
            elif not started_chat and time.monotonic() >= start_deadline:
                body_text = tab.js(
                    "(() => {"
                    "const clone = document.body ? document.body.cloneNode(true) : null;"
                    "if (!clone) return '';"
                    "for (const el of clone.querySelectorAll('textarea, [contenteditable=\"true\"], #prompt-textarea, script, style')) el.remove();"
                    "return clone.innerText || '';"
                    "})()"
                )
                if isinstance(body_text, str) and body_text.strip():
                    clean_body = strip_prompt_text(body_text, prompt)
                    found = classify_error_kind(clean_body)
                    if found and found[0] == "limit":
                        raise RateLimitError(found[1], raw_text=clean_body, account=current_email)
                raise GenerationFailedError(
                    start_timeout_message(state.get("noticeText", ""), bool(state.get("composerHasText")))
                )
            if best and not busy:
                cand = (best["src"], int(best["w"]), int(best["h"]))
                if cand != last_candidate:
                    last_candidate = cand
                    stable_since = time.monotonic()
                elif stable_since and (time.monotonic() - stable_since >= 2.5):
                    # 6. 페이지 안에서 fetch(..., {credentials:'include'}) -> base64 로 원본 받기
                    b64 = tab.js(
                        f"""(async () => {{
                            const src = {json.dumps(best["src"])};
                            if (src.startsWith('data:')) {{
                                const idx = src.indexOf(',');
                                return idx >= 0 ? src.slice(idx + 1) : '';
                            }}
                            let resp;
                            try {{
                                resp = await fetch(src, {{credentials: 'include'}});
                                if (!resp.ok) throw new Error('status ' + resp.status);
                            }} catch (e) {{
                                resp = await fetch(src);
                                if (!resp.ok) throw new Error('status ' + resp.status);
                            }}
                            const buf = await resp.arrayBuffer();
                            const bytes = new Uint8Array(buf);
                            let bin = '';
                            const chunk = 0x8000;
                            for (let i = 0; i < bytes.length; i += chunk) {{
                                bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
                            }}
                            return btoa(bin);
                        }})()"""
                    )
                    if not b64:
                        raise GenerationFailedError("생성된 그림 데이터를 가져오지 못했습니다.")
                    raw_bytes = base64.b64decode(b64)
                    _, _, _, digest = validate_downloaded_image(
                        raw_bytes, best["src"], history_path=history_path
                    )
                    saved_path, size_bytes, px_w, px_h = save_image_bytes(raw_bytes, out_path)
                    if history_path is not None:
                        _record_image_history(best["src"], digest, history_path=history_path)
                    return saved_path
                idle_without_image_since = None
            else:
                last_candidate = None
                stable_since = None
                if not busy and state.get("turnsCount", 0) > 0 and (state.get("assistantText") or "").strip():
                    if idle_without_image_since is None:
                        idle_without_image_since = time.monotonic()
                    elif time.monotonic() - idle_without_image_since > 15:
                        snippet = re.sub(r"\s+", " ", state["assistantText"]).strip()[:120]
                        raise GenerationFailedError(f"그림이 생성되지 않았습니다: {snippet}")
                else:
                    idle_without_image_since = None
            time.sleep(1.0)

        raise GenerationFailedError(f"{timeout:g}초 안에 그림 생성이 끝나지 않았습니다.")
    except RateLimitError as exc:
        if current_email and quota_path is not None:
            record_account_quota(current_email, exc.raw_text, quota_path=quota_path)
        shot = _save_debug(tab, "failure") if "진단 그림:" not in str(exc) else None
        detail = f" 진단 그림: {shot}" if shot else ""
        raise RateLimitError(f"{exc}{detail}", raw_text=exc.raw_text, account=current_email) from exc
    except ChatGPTWebError as exc:
        if "진단 그림:" in str(exc):
            raise
        shot = _save_debug(tab, "failure")
        detail = f" 진단 그림: {shot}" if shot else ""
        raise type(exc)(f"{exc}{detail}") from exc
    finally:
        try:
            tab.ws.close()
        except Exception:
            pass
        try:
            urllib.request.urlopen(urllib.request.Request(BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
        except OSError:
            pass


def generate_image_with_accounts(
    prompt: str,
    out: str | Path,
    accounts: str | list[str],
    timeout: float = DEFAULT_TIMEOUT,
    *,
    quota_path: Path = QUOTA_PATH,
    history_path: Path | None = HISTORY_PATH,
    now: datetime | None = None,
) -> tuple[Path, str]:
    """여러 계정을 순서대로 시도하며 한도(코드 4)인 계정은 건너뛰고 다음 계정으로 전환한다."""
    account_list = resolve_account_list(accounts) if isinstance(accounts, str) else [a.strip() for a in accounts if a.strip()]
    if not account_list:
        raise ValueError("시도할 계정 목록이 비어 있습니다.")

    cur_now = now or datetime.now().astimezone()
    if cur_now.tzinfo is None:
        cur_now = cur_now.astimezone()

    skipped_resets: list[tuple[str, datetime]] = []
    eligible: list[str] = []
    for acct in account_list:
        reset_dt = quota_reset_for(acct, quota_path=quota_path, now=cur_now)
        if reset_dt is not None:
            skipped_resets.append((acct, reset_dt))
        else:
            eligible.append(acct)

    if not eligible:
        earliest_acct, earliest_dt = min(skipped_resets, key=lambda pair: pair[1])
        head = earliest_acct.split("@", 1)[0]
        raise RateLimitError(
            f"지정한 모든 계정이 한도 대기 중입니다({len(skipped_resets)}개 건너뜀, 가장 빠른 재설정: {head} {earliest_dt.strftime('%m-%d %H:%M')}).",
            account=earliest_acct,
        )

    last_rate_error: RateLimitError | None = None
    last_login_error: LoginRequiredError | None = None
    for idx, acct in enumerate(eligible):
        head = acct.split("@", 1)[0]
        try:
            login(account=acct)
        except LoginRequiredError as exc:
            last_login_error = exc
            if idx + 1 < len(eligible):
                print(f"계정 로그인 건너뜀({head}): 다음 계정 시도", file=sys.stderr)
                continue
            break

        try:
            saved = generate_image(
                prompt,
                out,
                timeout=timeout,
                history_path=history_path,
                quota_path=quota_path,
            )
            return saved, acct
        except RateLimitError as exc:
            record_account_quota(acct, exc.raw_text, quota_path=quota_path, now=cur_now)
            if exc.account and exc.account.casefold() != acct.casefold():
                record_account_quota(exc.account, exc.raw_text, quota_path=quota_path, now=cur_now)
            last_rate_error = exc
            if idx + 1 < len(eligible):
                print(f"사용량 한도 도달({head}): 다음 계정으로 전환합니다.", file=sys.stderr)
                continue

    if last_rate_error is not None:
        raise last_rate_error
    if last_login_error is not None:
        raise last_login_error
    raise RateLimitError("사용 가능한 계정이 없습니다.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ChatGPT 웹 CDP 그림 생성")
    subs = parser.add_subparsers(dest="cmd", required=True)

    login_p = subs.add_parser("login", help="전용 Chrome ChatGPT 로그인 확인 및 자동 로그인")
    login_p.add_argument("--account", default="", help="로그인할 메일 또는 앞부분(선택)")
    login_p.add_argument("--google", action="store_true", help="Google 로 계속하기 사용")
    login_p.add_argument("--visible", action="store_true", help="창을 화면에 띄워 열기")

    img_p = subs.add_parser("image", help="새 대화에서 그림 생성 후 PNG 저장")
    img_p.add_argument("--prompt-file", required=True, help="UTF-8 그림 지시문 파일")
    img_p.add_argument("--out", required=True, help="저장할 PNG 파일 경로")
    img_p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="대기 제한(초)")
    img_p.add_argument("--accounts", default="", help="한도 시 바꿀 계정 목록(쉼표 구분 또는 memo)")

    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        if args.cmd == "login":
            msg = login(account=args.account, use_google=args.google, visible=args.visible)
            print(msg)
            return 0
        prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
        if args.accounts:
            saved, used_acct = generate_image_with_accounts(
                prompt, args.out, accounts=args.accounts, timeout=args.timeout
            )
            used_head = used_acct.split("@", 1)[0]
        else:
            saved = generate_image(prompt, args.out, timeout=args.timeout)
            used_head = ""
        fmt, width, height = inspect_image_bytes(saved.read_bytes())
        size_bytes = saved.stat().st_size
        acct_note = f" [계정: {used_head}]" if used_head else ""
        print(f"저장 완료: {saved} ({size_bytes} bytes, {width}x{height}, {fmt}){acct_note}")
        return 0
    except LoginRequiredError as exc:
        msg = str(exc)
        print(msg if msg.startswith("NEED_LOGIN:") else f"NEED_LOGIN: {msg}", file=sys.stderr if not msg.startswith("NEED_LOGIN:") else sys.stdout)
        return exc.exit_code
    except ChatGPTWebError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return exc.exit_code
    except (OSError, ValueError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
