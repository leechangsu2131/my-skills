"""Gemini 웹 CDP 자동화. 화면·키보드·마우스·클립보드 API는 사용하지 않는다."""
from __future__ import annotations

import argparse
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
DEFAULT_TIMEOUT = 600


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


def profile_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "my-skills" / "chrome-gemini"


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
        self.seq = 0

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

    def js(self, expression: str):
        result = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
        if result.get("exceptionDetails"):
            raise GeminiWebError("Gemini 페이지 동작 중 오류가 발생했습니다.")
        return result.get("result", {}).get("value")


def _account_url(account: str) -> str:
    # Google account picker supports /u/N; named account mapping can be added without credentials.
    if account.isdigit():
        return f"{GEMINI}u/{account}/app"
    return f"{GEMINI}app"


def ask(account: str, files: Iterable[str | Path], prompt: str, *, timeout: float = DEFAULT_TIMEOUT) -> str:
    paths = [Path(item).expanduser().resolve() for item in files]
    if not paths or any(not item.is_file() for item in paths):
        raise GeminiWebError("첨부 파일이 없거나 찾을 수 없습니다.")
    if not prompt.strip():
        raise GeminiWebError("지시문이 비어 있습니다.")
    try:
        start_chrome()
        req = urllib.request.Request(BASE + "/json/new?" + urllib.parse.quote(_account_url(account), safe=":/?=&"), method="PUT")
        with urllib.request.urlopen(req, timeout=10) as r:
            target = json.loads(r.read())
    except OSError as exc:
        raise GeminiWebError(f"전용 Chrome 탭을 열지 못했습니다: {exc}") from exc
    tab = CDP(target["webSocketDebuggerUrl"])
    try:
        tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        tab.call("Page.enable")
        tab.call("Runtime.enable")
        tab.call("DOM.enable")
        # Wait for Gemini editor and attach all files through the file input DOM node.
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            body = tab.js("document.body?.innerText || ''") or ""
            error = classify_error(body)
            if error:
                raise GeminiWebError(error)
            ready = tab.js("!!document.querySelector('textarea, [contenteditable=true]')")
            if ready:
                break
            time.sleep(.5)
        else:
            raise GeminiWebError("Gemini 입력칸을 찾지 못했습니다. 로그인 또는 접근 제한 화면입니다.")
        tab.js("(() => {const b=[...document.querySelectorAll('button,[role=button]')].find(x=>/attach|add files|upload|파일 추가|파일 첨부/i.test((x.getAttribute('aria-label')||'')+' '+(x.getAttribute('title')||'')+' '+(x.innerText||''))); if(b)b.click()})()")
        node = None
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not node:
            obj = tab.call("Runtime.evaluate", {"expression": "document.querySelector('input[type=file]')", "returnByValue": False})
            node_obj = obj.get("result", {}).get("objectId")
            if node_obj:
                node = tab.call("DOM.requestNode", {"objectId": node_obj}).get("nodeId")
            if not node:
                time.sleep(.4)
        if not node:
            raise GeminiWebError("Gemini 파일 첨부 입력칸을 찾지 못했습니다.")
        tab.call("DOM.setFileInputFiles", {"nodeId": node, "files": [str(p) for p in paths]})
        tab.js("new Promise(r=>setTimeout(r,1200))")
        attached = tab.js("Array.from(document.querySelectorAll('body *')).map(e=>e.innerText||'').filter(t=>t).join('\\n')") or ""
        if any(p.name not in attached for p in paths):
            raise GeminiWebError(classify_error(attached) or "Gemini 입력칸에서 첨부 파일을 확인하지 못했습니다.")
        baseline = tab.js("document.body?.innerText || ''") or ""
        tab.js("(() => {let e=document.querySelector('[contenteditable=true]'); if(e){e.focus(); e.innerText=" + json.dumps(prompt) + "; e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:null}));} else {e=document.querySelector('textarea'); e.value=" + json.dumps(prompt) + "; e.dispatchEvent(new Event('input',{bubbles:true}));}})()")
        send = tab.js("(() => {const b=[...document.querySelectorAll('button')].find(x=>/send|보내기/i.test(x.getAttribute('aria-label')||x.innerText)); if(b){b.click();return true}return false})()")
        if not send:
            raise GeminiWebError("Gemini 보내기 단추를 찾지 못했습니다.")
        end = time.monotonic() + timeout
        prior, stable = "", None
        while time.monotonic() < end:
            body = tab.js("document.body?.innerText || ''") or ""
            if error := classify_error(body):
                raise GeminiWebError(error)
            busy = tab.js("!!document.querySelector('[aria-label*=Stop],[aria-label*=중지]')")
            if body != baseline and body != prior:
                prior, stable = body, time.monotonic()
            elif body != baseline and stable and not busy and time.monotonic() - stable > 3:
                # Preserve rendered code-block text with newlines when available.
                answer = tab.js("(() => {const a=[...document.querySelectorAll('model-response, .model-response-text, [data-message-author-role=assistant]')]; return a.length?a[a.length-1].innerText:document.body.innerText})()")
                return str(answer or prior).strip()
            time.sleep(.8)
        raise GeminiWebError(f"{timeout:g}초 안에 Gemini 응답이 끝나지 않았습니다.")
    finally:
        tab.ws.close()
        try:
            urllib.request.urlopen(urllib.request.Request(BASE + "/json/close/" + target["id"], method="PUT"), timeout=3).close()
        except OSError:
            pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Gemini 웹 CDP 자동화")
    subs = parser.add_subparsers(dest="cmd", required=True)
    login = subs.add_parser("login", help="전용 Chrome을 앞에 띄워 한 번 수동 로그인")
    login.add_argument("--account", help="로그인할 메일 앞부분(안내용)")
    askp = subs.add_parser("ask")
    askp.add_argument("--account", required=True, help="메일 앞부분 또는 다중 로그인 순번(0, 1, …)")
    askp.add_argument("--file", action="append", required=True)
    askp.add_argument("--prompt-file", required=True)
    askp.add_argument("--out", required=True)
    askp.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "login":
            start_chrome(visible=True, url=GEMINI)
            print(f"전용 Chrome이 열렸습니다. 브라우저에서 {args.account or '사용할'} Google 계정으로 직접 로그인하세요. 프로필: {profile_dir()}")
            return 0
        prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig")
        answer = ask(args.account, args.file, prompt, timeout=args.timeout)
        Path(args.out).write_text(answer.rstrip() + "\n", encoding="utf-8")
        print(answer)
        return 0
    except (GeminiWebError, OSError, ValueError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
