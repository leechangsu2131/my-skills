"""NotebookLM 에 파일을 조용히 더하거나 현재 노트북 상태를 읽는다."""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import websocket


HOME_URL = "https://notebooklm.google.com/"
PORTS = range(9222, 9301)


class CDP:
    def __init__(self, url: str, timeout: float = 15):
        self.ws = websocket.create_connection(url, timeout=timeout, suppress_origin=True)
        self.seq = 0

    def close(self) -> None:
        self.ws.close()

    def call(self, method: str, params: dict | None = None) -> dict:
        self.seq += 1
        ident = self.seq
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == ident:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expression: str) -> Any:
        result = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        if result.get("exceptionDetails"):
            raise RuntimeError("NotebookLM 화면을 읽지 못했습니다.")
        return result.get("result", {}).get("value")


def _json_url(port: int, endpoint: str) -> Any:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/{endpoint}", timeout=1.2) as response:
        return json.loads(response.read().decode("utf-8"))


def _new_background_tab(port: int) -> tuple[str, CDP]:
    browser = CDP(_json_url(port, "version")["webSocketDebuggerUrl"])
    try:
        target = browser.call("Target.createTarget", {"url": HOME_URL, "background": True})["targetId"]
    finally:
        browser.close()
    for _ in range(40):
        for item in _json_url(port, "list"):
            if item.get("id") == target and item.get("type") == "page":
                client = CDP(item["webSocketDebuggerUrl"])
                client.call("Page.enable")
                client.call("Runtime.enable")
                return target, client
        time.sleep(0.2)
    raise RuntimeError("새 NotebookLM 탭을 찾지 못했습니다.")


def _close_target(port: int, target: str) -> None:
    browser = CDP(_json_url(port, "version")["webSocketDebuggerUrl"])
    try:
        browser.call("Target.closeTarget", {"targetId": target})
    finally:
        browser.close()


def _wait_page(client: CDP, seconds: int = 30) -> None:
    for _ in range(seconds):
        info = client.js("({ready:document.readyState, text:(document.body?.innerText||'').length})")
        if info and info["ready"] == "complete" and info["text"] > 30:
            return
        time.sleep(1)
    raise RuntimeError("NotebookLM 화면이 준비되지 않았습니다.")


def _account(client: CDP) -> str:
    return client.js("(() => { const a=document.querySelector('a[href*=\\\"SignOutOptions\\\"]'); return a?.getAttribute('aria-label')||''; })()") or ""


def _account_matches(actual: str, expected: str) -> bool:
    return actual.strip().casefold() == expected.casefold() or expected.casefold() in actual.casefold()


def _find_target(client: CDP, title: str) -> dict | None:
    return client.js("""(title => {
      const links=[...document.querySelectorAll('a[href]')];
      const link=links.find(a => (a.innerText||'').trim()===title || (a.getAttribute('aria-label')||'').trim()===title);
      if(link) return {href:link.href, text:(link.innerText||'').trim()};
      const cards=[...document.querySelectorAll('[role=button],button')];
      const card=cards.find(e => (e.innerText||'').trim()===title);
      return card ? {text:title} : null;
    })(""" + json.dumps(title, ensure_ascii=False) + ")")


def _go_to_title(client: CDP, title: str) -> str:
    target = _find_target(client, title)
    for _ in range(15):
        if target:
            break
        time.sleep(1)
        target = _find_target(client, title)
    if not target:
        return ""
    if target.get("href"):
        client.js("location.href=" + json.dumps(target["href"]))
    else:
        client.js("""(title => { const e=[...document.querySelectorAll('[role=button],button')].find(x=>(x.innerText||'').trim()===title); e?.click(); })(""" + json.dumps(title, ensure_ascii=False) + ")")
    for _ in range(30):
        time.sleep(1)
        url = client.js("location.href")
        if "/notebook/" in (url or ""):
            return url
    raise RuntimeError("노트북을 열지 못했습니다.")


def _snapshot(client: CDP) -> dict:
    return client.js("""(() => ({
      title: (document.querySelector('input.title-input')?.value || document.title || '').trim(),
      body: document.body?.innerText || '',
      sources: [...document.querySelectorAll('.single-source-container,[class*=source-title]')]
        .map(e=>(e.innerText||'').trim()).filter(Boolean),
      spinners: document.querySelectorAll('mat-spinner,mat-progress-spinner,mat-progress-bar,[role=progressbar]').length
    }))()""")


def _set_title(client: CDP, title: str) -> bool:
    value = client.js("""(title => { const i=document.querySelector('input.title-input'); if(!i) return ''; const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(i,title); i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true})); i.blur(); return i.value; })(""" + json.dumps(title, ensure_ascii=False) + ")")
    return value == title


def _share_is_restricted(client: CDP) -> bool:
    client.js("document.querySelector('button[aria-label=\\\"노트북 공유\\\"]')?.click()")
    time.sleep(0.8)
    text = client.js("[...document.querySelectorAll('[role=dialog],mat-dialog-container,.cdk-overlay-pane')].map(e=>e.innerText||'').join('\\n')") or ""
    restricted = "제한됨" in text
    client.js("""(() => { const d=[...document.querySelectorAll('[role=dialog],mat-dialog-container')].find(e=>(e.innerText||'').includes('공유')); const b=d&&[...d.querySelectorAll('button')].find(x=>/닫기|Close|취소/.test((x.getAttribute('aria-label')||'')+' '+(x.innerText||''))); b?.click(); })()""")
    return restricted


def _file_inputs(client: CDP, files: list[Path]) -> None:
    # UI 의 파일 선택 단추를 열지 않고, NotebookLM 화면의 file input 에 경로만 전달한다.
    node = client.call("DOM.getDocument", {"depth": -1, "pierce": True})["root"]["nodeId"]
    found = client.call("DOM.querySelectorAll", {"nodeId": node, "selector": "input[type=file]"}).get("nodeIds", [])
    if not found:
        client.js("""(() => { const b=[...document.querySelectorAll('button')].find(x=>(x.innerText||'').includes('출처 추가')||(x.innerText||'').includes('소스 추가')); b?.click(); })()""")
        time.sleep(0.5)
        node = client.call("DOM.getDocument", {"depth": -1, "pierce": True})["root"]["nodeId"]
        found = client.call("DOM.querySelectorAll", {"nodeId": node, "selector": "input[type=file]"}).get("nodeIds", [])
    if not found:
        client.js("""(() => { const b=[...document.querySelectorAll('button')].find(x=>(x.innerText||'').includes('파일 업로드')); b?.click(); })()""")
        time.sleep(0.5)
        node = client.call("DOM.getDocument", {"depth": -1, "pierce": True})["root"]["nodeId"]
        found = client.call("DOM.querySelectorAll", {"nodeId": node, "selector": "input[type=file]"}).get("nodeIds", [])
    if not found:
        raise RuntimeError("파일 입력 칸을 찾지 못했습니다. 마우스 조작 없이 안전하게 올릴 수 없어 멈췄습니다.")
    client.call("DOM.setFileInputFiles", {"nodeId": found[-1], "files": [str(p.resolve()) for p in files]})


def _wait_sources(client: CDP, names: list[str], timeout: int = 240) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snap = _snapshot(client)
        body = snap["body"]
        if any(word in body for word in ("업로드 실패", "지원되지 않는", "Upload failed", "Unsupported")):
            raise RuntimeError("NotebookLM 이 소스 업로드 오류를 표시했습니다.")
        if all(name in body for name in names) and snap["spinners"] == 0:
            return snap
        time.sleep(2)
    raise RuntimeError("업로드한 모든 소스가 읽힘 상태가 되기 전에 시간이 끝났습니다.")


def run(args: argparse.Namespace) -> int:
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    sys_path = str(repo / "skills" / "_shared")
    if sys_path not in os.sys.path:
        os.sys.path.insert(0, sys_path)
    from skill_env import load_env
    load_env()
    account = (os.environ.get(args.account_env, "") or getattr(args, "account", "")).strip()
    if not account:
        raise RuntimeError(f"계정 환경변수 {args.account_env} 가 비었습니다.")
    files = [Path(value).expanduser().resolve() for value in args.files]
    if not args.check:
        if not files or any(not path.is_file() for path in files):
            raise RuntimeError("올릴 파일 경로를 확인해 주세요.")
    elif files:
        raise RuntimeError("--check 는 파일을 받지 않습니다.")

    chosen: tuple[int, str, CDP] | None = None
    open_ports = []
    with ThreadPoolExecutor(max_workers=32) as pool:
        futures = {pool.submit(_json_url, port, "version"): port for port in PORTS}
        for future in as_completed(futures):
            try:
                future.result()
                open_ports.append(futures[future])
            except Exception:
                pass
    for port in sorted(open_ports):
        target = ""
        client = None
        try:
            target, client = _new_background_tab(port)
            _wait_page(client)
            actual = _account(client)
            if _account_matches(actual, account):
                chosen = (port, target, client)
                break
            client.close()
            _close_target(port, target)
        except Exception:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
            if target:
                try:
                    _close_target(port, target)
                except Exception:
                    pass
            continue
    if not chosen:
        raise RuntimeError("계정이 일치하는 CDP 연결을 찾지 못했습니다.")

    port, target, client = chosen
    try:
        _wait_page(client)
        url = _go_to_title(client, args.title)
        if not url:
            if args.check:
                raise RuntimeError("지정한 노트북을 찾지 못했습니다.")
            client.js("""(() => { const b=[...document.querySelectorAll('button')].find(x=>/새 노트북|Create new notebook/i.test((x.innerText||'')+' '+(x.getAttribute('aria-label')||''))); b?.click(); })()""")
            for _ in range(30):
                time.sleep(1)
                url = client.js("location.href")
                if "/notebook/" in (url or ""):
                    break
            if "/notebook/" not in (url or ""):
                raise RuntimeError("새 노트북을 열지 못했습니다.")
            title_box = client.js("""(title => { const i=document.querySelector('input.title-input'); if(!i) return ''; const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(i,title); i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true})); i.blur(); return i.value; })(""" + json.dumps(args.title, ensure_ascii=False) + ")")
            if title_box != args.title:
                raise RuntimeError("새 노트북의 제목을 안전하게 지정하지 못했습니다.")

        snap = _snapshot(client)
        if snap["title"] != args.title:
            raise RuntimeError("열린 노트북 제목이 요청한 이름과 다릅니다.")
        if not _share_is_restricted(client):
            raise RuntimeError("노트북 공유가 '제한됨'이 아니어서 멈췄습니다.")
        if args.check:
            if len(snap["sources"]) != 4 or snap["spinners"]:
                raise RuntimeError(f"읽기 확인 실패: 소스 {len(snap['sources'])}개, 진행 중 {snap['spinners']}개")
            print(json.dumps({"account": "일치", "notebook": "있음", "sources": len(snap["sources"]), "restricted": True}, ensure_ascii=False))
            return 0
        existing = set(snap["sources"])
        collisions = [path.name for path in files if any(path.name == s or path.name in s for s in existing)]
        if collisions:
            raise RuntimeError("같은 이름의 소스가 이미 있습니다: " + ", ".join(collisions))
        _file_inputs(client, files)
        _wait_sources(client, [path.name for path in files])
        if _snapshot(client)["title"] != args.title and not _set_title(client, args.title):
            raise RuntimeError("소스 읽힘 뒤 노트북 제목을 다시 확인하지 못했습니다.")
        if not _share_is_restricted(client):
            raise RuntimeError("업로드 뒤 공유 상태가 '제한됨'이 아니어서 중단했습니다.")
        print(f"올림 완료: {len(files)}개, 읽힘 확인, 공유 제한됨\n{url}")
        return 0
    finally:
        client.close()
        try:
            _close_target(port, target)
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--account-env", required=True, help="중앙 .env 에 있는 계정 환경변수 이름")
    parser.add_argument("--account", help="환경변수가 없을 때 이번 실행에서만 쓸 계정 주소")
    parser.add_argument("--check", action="store_true", help="실제 노트북을 읽기만 확인")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"멈춤: {exc}", file=os.sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
