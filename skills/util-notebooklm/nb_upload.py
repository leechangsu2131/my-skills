"""NotebookLM 에 파일을 조용히 더하거나 현재 노트북 상태를 읽는다."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import websocket


HOME_URL = "https://notebook.google.com/"
PORTS = range(9222, 9301)


class CDP:
    def __init__(self, url: str, timeout: float = 20):
        self.ws = websocket.create_connection(url, timeout=timeout, suppress_origin=True)
        self.seq = 0

    def close(self) -> None:
        self.ws.close()

    def call(self, method: str, params: dict | None = None, timeout: float = 20.0) -> dict:
        self.seq += 1
        ident = self.seq
        self.ws.settimeout(timeout)
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == ident:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"CDP {method} 응답 시간이 끝났습니다.")

    def call_and_wait_event(
        self, method: str, params: dict | None, event_name: str, timeout: float = 10.0
    ) -> tuple[dict, dict | None]:
        """명령을 보내고 응답과 지정한 CDP 이벤트를 함께 기다린다."""
        self.seq += 1
        ident = self.seq
        self.ws.settimeout(timeout)
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
        deadline = time.monotonic() + timeout
        result: dict | None = None
        event: dict | None = None
        while time.monotonic() < deadline and (result is None or event is None):
            try:
                msg = json.loads(self.ws.recv())
            except Exception:
                break
            if msg.get("id") == ident:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                result = msg.get("result", {})
            elif msg.get("method") == event_name:
                event = msg.get("params", {})
        if result is None:
            raise TimeoutError(f"CDP {method} 응답 시간이 끝났습니다.")
        return result, event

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
                client.call("DOM.enable")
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


def _account_value(account_env: str, account: str | None = None) -> str:
    """전체 환경변수명과 load_env()가 펼친 끝 이름을 모두 읽는다."""
    names = [account_env]
    if "__" in account_env:
        names.append(account_env.rsplit("__", 1)[1])
    return next((os.environ.get(key, "").strip() for key in names if os.environ.get(key, "").strip()), "") or (account or "").strip()


def _list_home_cards(client: CDP) -> list[dict]:
    """홈 화면 카드에서 날짜·소스 수·아이콘을 뺀 제목 칸과 링크만 모은다."""
    cards = client.js("""(() => {
      const seen = new Set();
      const out = [];
      const readTitle = (root, link) => {
        const titleEl = root?.querySelector('.project-button-title, [class*="project-button-title"]');
        if (titleEl && (titleEl.innerText || '').trim()) return titleEl.innerText.trim();
        const labelled = link?.getAttribute('aria-labelledby') || '';
        if (labelled) {
          const id = labelled.split(/\\s+/).find(s => s.endsWith('-title')) || labelled.split(/\\s+/)[0];
          const el = id ? document.getElementById(id) : null;
          if (el && (el.innerText || '').trim()) return el.innerText.trim();
        }
        const aria = (link?.getAttribute('aria-label') || '').trim();
        if (aria) return aria;
        return '';
      };
      const nodes = [...document.querySelectorAll('project-button, mat-card.project-button-card')];
      for (const node of nodes) {
        const link = node.querySelector('a[href*="/notebook/"]');
        const href = link ? link.href : '';
        if (href && seen.has(href)) continue;
        const title = readTitle(node, link);
        if (!title && !href) continue;
        if (href) seen.add(href);
        out.push({title, href});
      }
      if (!out.length) {
        for (const link of document.querySelectorAll('a[href*="/notebook/"]')) {
          const href = link.href || '';
          if (seen.has(href)) continue;
          const card = link.closest('project-button, mat-card, [data-testid="notebook-card"]') || link.parentElement;
          const title = readTitle(card, link) || (link.innerText || '').trim();
          if (href) seen.add(href);
          if (title || href) out.push({title, href});
        }
      }
      return out;
    })()""")
    return cards or []


def _find_target(client: CDP, title: str) -> dict | None:
    """홈 화면 카드의 제목 칸만 견줘 정확히 하나일 때 반환하고, 둘 이상이면 멈춘다."""
    cards = _list_home_cards(client)
    matches = [card for card in cards if (card.get("title") or "").strip() == title.strip()]
    if len(matches) > 1:
        urls = ", ".join(m.get("href", "(주소 없음)") for m in matches)
        raise RuntimeError(f"같은 제목('{title}')의 노트북이 {len(matches)}개 있어 멈췄습니다: {urls}")
    return matches[0] if matches else None


def _go_to_title(client: CDP, title: str) -> tuple[str, list[str]]:
    seen_titles: list[str] = []
    target = None
    for _ in range(15):
        cards = _list_home_cards(client)
        if cards:
            seen_titles = [c.get("title", "") for c in cards if c.get("title")]
        target = _find_target(client, title)
        if target:
            break
        time.sleep(1)
    if not target:
        return "", seen_titles
    href = target.get("href") or ""
    if href:
        client.js("location.href=" + json.dumps(href))
    else:
        client.js("""(title => {
          const el = [...document.querySelectorAll('.project-button-title, [class*="project-button-title"]')]
            .find(x => (x.innerText || '').trim() === title);
          const link = el?.closest('project-button, mat-card')?.querySelector('a[href*="/notebook/"]');
          (link || el)?.click();
        })(""" + json.dumps(title, ensure_ascii=False) + ")")
    for _ in range(30):
        time.sleep(1)
        url = client.js("location.href")
        if "/notebook/" in (url or ""):
            _wait_notebook_ready(client)
            return url, seen_titles
    raise RuntimeError("노트북을 열지 못했습니다.")


def _wait_notebook_ready(client: CDP, seconds: int = 20) -> None:
    for _ in range(seconds):
        ready = client.js("""(() => {
          const hasTitle = Boolean(document.querySelector('input.title-input'));
          const hasBtns = Boolean(document.querySelector('button[aria-label="노트북 공유"], button[aria-label="출처 추가"]'));
          return document.readyState === 'complete' && (hasTitle || hasBtns);
        })()""")
        if ready:
            time.sleep(0.8)
            return
        time.sleep(0.5)


def _open_sources_tab(client: CDP) -> None:
    client.js("""(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.innerText || '').trim() === 'Sources');
      if (b) b.click();
    })()""")
    time.sleep(0.8)


def _snapshot(client: CDP) -> dict:
    return client.js("""(() => {
      const containers = [...document.querySelectorAll('.single-source-container')];
      const sources = containers.map(c => {
        const t = c.querySelector('.source-title, [class*="source-title"]');
        return ((t && t.innerText) || c.innerText || '').trim().replace(/\\s+/g, ' ');
      }).filter(Boolean);
      return {
        title: (document.querySelector('input.title-input')?.value || '').trim(),
        docTitle: (document.title || '').trim(),
        body: document.body?.innerText || '',
        sources,
        spinners: document.querySelectorAll('mat-spinner,mat-progress-spinner,mat-progress-bar,[role=progressbar]').length
      };
    })()""")


def _set_title(client: CDP, title: str) -> bool:
    """백그라운드 탭을 한 프레임 그린 뒤 CDP 직접 입력으로 제목을 바꾸고 서버 반영(document.title)까지 확인한다."""
    cur = client.js("({v:(document.querySelector('input.title-input')?.value||'').trim(), dt:(document.title||'').trim()})") or {}
    if cur.get("v") == title and title in cur.get("dt", ""):
        return True
    rect = client.js("""(() => {
      const i = document.querySelector('input.title-input');
      if (!i) return null;
      const r = i.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return null;
      return {x: r.left + r.width / 2, y: r.top + r.height / 2};
    })()""")
    if not rect:
        return False
    client.call("Page.captureScreenshot", {"format": "png"})
    time.sleep(0.2)
    rect = client.js("""(() => {
      const i = document.querySelector('input.title-input');
      if (!i) return null;
      const r = i.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return null;
      return {x: r.left + r.width / 2, y: r.top + r.height / 2};
    })()""")
    if not rect:
        return False
    client.call(
        "Input.dispatchMouseEvent",
        {"type": "mousePressed", "x": rect["x"], "y": rect["y"], "button": "left", "clickCount": 1},
    )
    client.call(
        "Input.dispatchMouseEvent",
        {"type": "mouseReleased", "x": rect["x"], "y": rect["y"], "button": "left", "clickCount": 1},
    )
    time.sleep(0.25)
    client.js("document.querySelector('input.title-input')?.select()")
    client.call("Input.insertText", {"text": title})
    client.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
    client.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
    client.js("document.querySelector('input.title-input')?.blur()")
    for _ in range(20):
        time.sleep(0.5)
        state = client.js("({v:(document.querySelector('input.title-input')?.value||'').trim(), dt:(document.title||'').trim()})") or {}
        if state.get("v") == title and title in state.get("dt", ""):
            return True
    return False


def _share_is_restricted(client: CDP) -> bool:
    opened = client.js("""(() => {
      const b = document.querySelector('button[aria-label="노트북 공유"]');
      if (!b) return false;
      b.click();
      return true;
    })()""")
    if not opened:
        raise RuntimeError("노트북 공유 단추를 찾지 못했습니다.")
    text = ""
    for _ in range(12):
        time.sleep(0.5)
        text = client.js("[...document.querySelectorAll('[role=dialog],mat-dialog-container,.cdk-overlay-pane')].map(e=>e.innerText||'').join('\\n')") or ""
        if "공유" in text and ("제한됨" in text or "링크가 있는 모든" in text or "액세스" in text):
            break
    restricted = "제한됨" in text
    closed = client.js("""(() => {
      const d = [...document.querySelectorAll('[role=dialog],mat-dialog-container')].find(e => (e.innerText || '').includes('공유'));
      const b = d && [...d.querySelectorAll('button')].find(x => /닫기|Close|취소/.test((x.getAttribute('aria-label') || '') + ' ' + (x.innerText || '')));
      if (b) { b.click(); return true; }
      return false;
    })()""")
    if not closed:
        client.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        client.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
    time.sleep(0.5)
    return restricted


def _upload_button_rect(client: CDP) -> dict | None:
    return client.js("""(() => {
      const btn = document.querySelector('button[xapscottyuploadertrigger]') ||
        [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('파일 업로드'));
      if (!btn) return null;
      const r = btn.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return null;
      return {x: r.left + r.width / 2, y: r.top + r.height / 2};
    })()""")


def _open_add_source_modal(client: CDP) -> dict:
    rect = _upload_button_rect(client)
    if rect:
        return rect
    clicked = client.js("""(() => {
      const b = document.querySelector('button[aria-label="출처 추가"]') ||
        [...document.querySelectorAll('button')].find(x => (x.innerText || '').includes('소스 추가') || (x.innerText || '').includes('출처 추가'));
      if (!b) return false;
      b.click();
      return true;
    })()""")
    if not clicked:
        raise RuntimeError("'소스 추가' 단추를 찾지 못했습니다.")
    for _ in range(15):
        time.sleep(0.4)
        rect = _upload_button_rect(client)
        if rect:
            return rect
    raise RuntimeError("'파일 업로드' 단추를 찾지 못했습니다.")


def _click_upload_and_set_files(client: CDP, files: list[Path]) -> None:
    """Page.setInterceptFileChooserDialog + 탭 안 CDP 클릭 + DOM.setFileInputFiles 로 올린다."""
    file_strs = [str(p.resolve()) for p in files]

    def open_chooser() -> dict:
        _open_add_source_modal(client)
        # 백그라운드 탭(visibilityState=hidden)은 한 프레임 그리고 모달이 자리 잡은 뒤 좌표를 읽어야 hit-test 된다.
        time.sleep(0.8)
        client.call("Page.captureScreenshot", {"format": "png"})
        time.sleep(0.5)
        rect = _upload_button_rect(client)
        if not rect:
            raise RuntimeError("'파일 업로드' 단추 좌표를 다시 읽지 못했습니다.")
        client.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": rect["x"], "y": rect["y"], "button": "left", "clickCount": 1},
        )
        _, event = client.call_and_wait_event(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": rect["x"], "y": rect["y"], "button": "left", "clickCount": 1},
            "Page.fileChooserOpened",
            timeout=8.0,
        )
        if not event or "backendNodeId" not in event:
            raise RuntimeError("파일 선택 창 이벤트(Page.fileChooserOpened)가 오지 않아 멈췄습니다.")
        return event

    client.call("Page.setInterceptFileChooserDialog", {"enabled": True})
    try:
        event = open_chooser()
        mode = event.get("mode", "selectSingle")
        if mode == "selectMultiple":
            client.call("DOM.setFileInputFiles", {"backendNodeId": event["backendNodeId"], "files": file_strs})
            return
        client.call("DOM.setFileInputFiles", {"backendNodeId": event["backendNodeId"], "files": [file_strs[0]]})
        for fpath in file_strs[1:]:
            time.sleep(2.0)
            e2 = open_chooser()
            client.call("DOM.setFileInputFiles", {"backendNodeId": e2["backendNodeId"], "files": [fpath]})
    finally:
        try:
            client.call("Page.setInterceptFileChooserDialog", {"enabled": False})
        except Exception:
            pass


def _wait_sources(client: CDP, names: list[str], expected_total: int, timeout: int = 240) -> dict:
    time.sleep(2.0)
    _open_sources_tab(client)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snap = _snapshot(client)
        body = snap["body"]
        if any(word in body for word in ("업로드 실패", "지원되지 않는", "Upload failed", "Unsupported")):
            raise RuntimeError("NotebookLM 이 소스 업로드 오류를 표시했습니다.")
        source_joined = "\n".join(snap["sources"])
        found_all = all(name in source_joined or name in body for name in names)
        if found_all and len(snap["sources"]) >= expected_total and snap["spinners"] == 0:
            return snap
        time.sleep(2)
    raise RuntimeError("업로드한 모든 소스가 읽힘 상태가 되기 전에 시간이 끝났습니다.")


def _source_name_count(snapshot: dict, name: str) -> int:
    return sum(1 for source in snapshot.get("sources", []) if source.strip() == name)


def _named_source_identities(client: CDP, name: str) -> list[str]:
    """업로드 전 카드의 고유 DOM 식별자를 기록해, 뒤에 추가된 카드와 구분한다."""
    cards = client.js("""(name => [...document.querySelectorAll('.single-source-container')].filter(c => {
      const t = c.querySelector('.source-title, [class*="source-title"]');
      return ((t && t.innerText) || '').trim().replace(/\\s+/g, ' ') === name;
    }).map(c => c.getAttribute('data-source-id') || c.getAttribute('id') || '').filter(Boolean))(""" + json.dumps(name, ensure_ascii=False) + ")") or []
    return [str(value) for value in cards]


def _source_text_key(value: str) -> str:
    lines = []
    for line in value.splitlines():
        line = line.strip()
        if not line or line == "---":
            continue
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^[-*]\s+", "", line)
        lines.append(line)
    return "\n".join(lines)


def _source_body_matches(client: CDP, name: str, identity: str, expected: str) -> bool:
    """소스 미리보기에서 새 파일 본문 전체를 읽을 수 있을 때만 True."""
    rect = client.js("""((name, identity) => {
      const c = [...document.querySelectorAll('.single-source-container')].find(c => {
        const t = c.querySelector('.source-title, [class*="source-title"]');
        return ((t && t.innerText) || '').trim().replace(/\\s+/g, ' ') === name &&
          (c.getAttribute('data-source-id') || c.getAttribute('id') || '') === identity;
      });
      const e = c?.querySelector('.source-title, [class*="source-title"]');
      const r = e?.getBoundingClientRect();
      return r && r.width && r.height ? {x:r.left+r.width/2,y:r.top+r.height/2} : null;
    })(""" + json.dumps(name, ensure_ascii=False) + "," + json.dumps(identity, ensure_ascii=False) + ")")
    if not rect or not _click_visible_rect(client, """(() => __RECT__)()""".replace("__RECT__", json.dumps(rect))):
        return False
    expected_key = _source_text_key(expected)
    if not expected_key:
        return False
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        text = client.js("document.body?.innerText || ''") or ""
        if expected_key in _source_text_key(text):
            return True
        time.sleep(0.5)
    return False


def _click_visible_rect(client: CDP, rect_expression: str) -> bool:
    client.call("Page.captureScreenshot", {"format": "png"})
    time.sleep(0.5)
    rect = client.js(rect_expression)
    if not rect:
        return False
    for event in ("mousePressed", "mouseReleased"):
        client.call("Input.dispatchMouseEvent", {"type": event, "x": rect["x"], "y": rect["y"], "button": "left", "clickCount": 1})
    return True


def _remove_one_named_source(client: CDP, name: str, expected_total: int, old_identity: str) -> dict:
    """업로드 전에 기록한 옛 카드의 고유 ID만 제거하고 남은 이름을 다시 읽는다."""
    menu_rect = """(name => {
      const cards = [...document.querySelectorAll('.single-source-container')];
      const matches = cards.filter(c => {
        const t = c.querySelector('.source-title, [class*="source-title"]');
        return ((t && t.innerText) || '').trim().replace(/\\s+/g, ' ') === name &&
          (c.getAttribute('data-source-id') || c.getAttribute('id') || '') === __OLD_ID__;
      });
      if (matches.length !== 1) return null;
      const r = matches[0].querySelector('[data-testid="source-item-more-button"]')?.getBoundingClientRect();
      return r && r.width && r.height ? {x:r.left+r.width/2,y:r.top+r.height/2} : null;
    })(__SOURCE_NAME__)"""
    menu_rect = menu_rect.replace("__OLD_ID__", json.dumps(old_identity, ensure_ascii=False)).replace(
        "__SOURCE_NAME__", json.dumps(name, ensure_ascii=False)
    )
    if not _click_visible_rect(client, menu_rect):
        raise RuntimeError(f"옛 소스 '{name}'를 정확히 골라 제거할 수 없어 남겼습니다.")
    time.sleep(0.25)
    remove_rect = """(() => {const e=document.querySelector('[data-testid="source-item-remove"]');const r=e?.getBoundingClientRect();return r&&r.width&&r.height?{x:r.left+r.width/2,y:r.top+r.height/2}:null})()"""
    if not _click_visible_rect(client, remove_rect):
        raise RuntimeError(f"옛 소스 '{name}' 삭제 항목을 찾지 못해 남겼습니다.")
    native_dialog = False
    try:
        client.call("Page.handleJavaScriptDialog", {"accept": True}, timeout=2)
        native_dialog = True
    except Exception:
        pass
    if not native_dialog:
        confirm_click = """(() => {
          const d = [...document.querySelectorAll('mat-dialog-container')].find(e =>
            (e.innerText||'').includes(__SOURCE_NAME__) && (e.innerText||'').includes('영구적으로 삭제')
          );
          const b = d && [...d.querySelectorAll('button')].find(e => (e.innerText||'').trim() === '삭제');
          if (!b) return false; b.click(); return true;
        })()""".replace("__SOURCE_NAME__", json.dumps(name, ensure_ascii=False))
        confirmed = False
        for _ in range(10):
            confirmed = bool(client.js(confirm_click))
            if confirmed:
                break
            time.sleep(0.2)
        if not confirmed:
            raise RuntimeError(f"옛 소스 '{name}' 삭제 확인 단추를 못 눌러 남겼습니다.")
    # let the removal save before refreshing; reloading directly after the modal click can
    # cancel the in-flight request in a hidden tab.
    time.sleep(3)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        snap = _snapshot(client)
        if len(snap["sources"]) == expected_total and _source_name_count(snap, name) == 1 and snap["spinners"] == 0:
            return snap
        time.sleep(1)
    client.call("Page.reload")
    _wait_notebook_ready(client)
    _open_sources_tab(client)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        snap = _snapshot(client)
        if len(snap["sources"]) == expected_total and _source_name_count(snap, name) == 1 and snap["spinners"] == 0:
            return snap
        time.sleep(1)
    raise RuntimeError(f"옛 소스 '{name}' 제거 뒤 읽기 확인이 안 되어 중단했습니다.")


def _create_notebook(client: CDP, title: str) -> str:
    old_url = client.js("location.href") or ""
    clicked = client.js("""(() => {
      const b = document.querySelector('button[aria-label="새 노트북"]') ||
        [...document.querySelectorAll('button')].find(x => /새 노트북|Create new notebook/i.test((x.innerText || '') + ' ' + (x.getAttribute('aria-label') || '')));
      if (!b) return false;
      b.click();
      return true;
    })()""")
    if not clicked:
        raise RuntimeError("'새 노트북' 단추를 찾지 못했습니다.")
    for _ in range(30):
        time.sleep(1)
        url = client.js("location.href") or ""
        if url != old_url and "/notebook/" in url:
            _wait_notebook_ready(client)
            if not _set_title(client, title):
                raise RuntimeError("새 노트북의 제목을 안전하게 지정하지 못했습니다.")
            return url
    raise RuntimeError("새 노트북을 열지 못했습니다.")


def _ensure_title_after_upload(client: CDP, title: str) -> None:
    snap = _snapshot(client)
    doc_title = snap.get("docTitle", title)
    if snap["title"] != title or (doc_title and title not in doc_title):
        if not _set_title(client, title):
            # 뒤에 숨은 탭은 서버에 반영된 제목을 늦게 보인다. 새로 읽어 맞으면 성공이다(ISSUE-006).
            client.call("Page.reload")
            time.sleep(2)
            _wait_notebook_ready(client)
            again = _snapshot(client)
            if again["title"] == title and title in again.get("docTitle", title):
                return
            cur = client.js("({v:(document.querySelector('input.title-input')?.value||'').trim(), dt:(document.title||'').trim()})") or {}
            raise RuntimeError(
                f"소스 읽힘 뒤 노트북 제목을 '{title}'(으)로 다시 지정하지 못했습니다 "
                f"(이전: title={snap['title']!r}, docTitle={doc_title!r}; "
                f"현재: title={cur.get('v')!r}, docTitle={cur.get('dt')!r})."
            )
        time.sleep(1.5)
        after = _snapshot(client)
        after_doc = after.get("docTitle", title)
        if after["title"] != title or (after_doc and title not in after_doc):
            raise RuntimeError(f"소스 읽힘 뒤 노트북 제목 확인 실패: '{after['title']}' / '{after_doc}'")


def run(args: argparse.Namespace) -> int:
    repo = Path(__file__).resolve().parents[2]
    sys_path = str(repo / "skills" / "_shared")
    if sys_path not in os.sys.path:
        os.sys.path.insert(0, sys_path)
    from skill_env import load_env

    env_path = load_env()
    # load_env() flattens skill-scoped keys (UTIL_NOTEBOOKLM__ACCOUNT → ACCOUNT).
    # Keep accepting the explicitly requested environment key for existing callers,
    # and also check its flattened suffix for any --account-env value.
    account = _account_value(args.account_env, getattr(args, "account", None))
    account_env_name = args.account_env.rsplit("__", 1)[-1]
    if not account:
        location = str(env_path) if env_path else "%OneDriveCommercial%\\96. 인증\\.env (또는 %OneDrive% 아래 같은 자리)"
        raise RuntimeError(
            f"계정 설정이 비었습니다. 중앙 .env의 {args.account_env}=<로그인 계정> 줄을 확인하세요: {location} "
            f"(load_env()는 이 값을 {account_env_name} 이름으로도 읽습니다)."
        )
    create = bool(getattr(args, "create", False))
    expect_sources = getattr(args, "expect_sources", None)
    if args.check and create:
        raise RuntimeError("--check 와 --create 는 함께 쓸 수 없습니다.")
    files = [Path(value).expanduser().resolve() for value in args.files]
    duplicate_names = sorted({path.name for path in files if sum(1 for other in files if other.name == path.name) > 1})
    if duplicate_names:
        raise RuntimeError("올릴 파일 이름이 서로 겹칩니다: " + ", ".join(duplicate_names))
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
        url, seen_titles = _go_to_title(client, args.title)
        created = False
        if not url:
            if not create:
                preview = ", ".join(seen_titles[:25]) if seen_titles else "(없음)"
                raise RuntimeError(f"지정한 노트북('{args.title}')을 찾지 못했습니다. 홈에서 본 제목: {preview}")
            url = _create_notebook(client, args.title)
            created = True

        _open_sources_tab(client)
        snap = _snapshot(client)
        if snap["title"] != args.title:
            raise RuntimeError(f"열린 노트북 제목('{snap['title']}')이 요청한 이름('{args.title}')과 다릅니다.")
        if not _share_is_restricted(client):
            raise RuntimeError("노트북 공유가 '제한됨'이 아니어서 멈췄습니다.")
        if args.check:
            if snap["spinners"]:
                raise RuntimeError(f"읽기 확인 실패: 소스 {len(snap['sources'])}개, 진행 중 {snap['spinners']}개")
            if expect_sources is not None and len(snap["sources"]) != expect_sources:
                raise RuntimeError(
                    f"읽기 확인 실패: 소스 {len(snap['sources'])}개 (기대 {expect_sources}개), 진행 중 {snap['spinners']}개"
                )
            print(
                json.dumps(
                    {
                        "account": "일치",
                        "notebook": "있음",
                        "title": snap["title"],
                        "url": url,
                        "sources": len(snap["sources"]),
                        "source_names": snap["sources"],
                        "restricted": True,
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        before_count = len(snap["sources"])
        existing = set(snap["sources"])
        collisions = [path.name for path in files if any(path.name == s or path.name in s for s in existing)]
        replace = bool(getattr(args, "replace", False))
        replace_names = [path.name for path in files if _source_name_count(snap, path.name)] if replace else []
        if replace:
            multiple_old = [name for name in replace_names if _source_name_count(snap, name) != 1]
            if multiple_old:
                raise RuntimeError("같은 이름의 기존 소스가 하나가 아니어서 바꾸지 않습니다: " + ", ".join(multiple_old))
            old_identities = {name: _named_source_identities(client, name) for name in replace_names}
            unidentified = [name for name, ids in old_identities.items() if len(ids) != 1 or len(set(ids)) != 1]
            if unidentified:
                raise RuntimeError("기존 소스 카드를 고유하게 가릴 수 없어 아무것도 지우지 않습니다: " + ", ".join(unidentified))
        unsafe = [name for name in collisions if name not in replace_names]
        if unsafe:
            raise RuntimeError("같은 이름의 소스가 이미 있습니다: " + ", ".join(unsafe))
        _click_upload_and_set_files(client, files)
        after_snap = _wait_sources(client, [path.name for path in files], expected_total=before_count + len(files))
        if replace:
            # 소스 총수 증가와 각 요청 이름의 중복을 모두 읽은 뒤에만 옛 소스를 건드린다.
            for path in files:
                old_count = _source_name_count(snap, path.name)
                now_count = _source_name_count(after_snap, path.name)
                if old_count and now_count < old_count + 1:
                    raise RuntimeError(f"새 소스 '{path.name}' 읽힘을 확인하지 못해 옛것을 남겼습니다.")
                if now_count < 1:
                    raise RuntimeError(f"새 소스 '{path.name}'가 목록에 없어 옛것을 남겼습니다.")
            for path in files:
                if _source_name_count(snap, path.name):
                    identities = _named_source_identities(client, path.name)
                    old_identity = old_identities[path.name][0]
                    new_identities = [value for value in identities if value != old_identity]
                    if len(new_identities) != 1:
                        raise RuntimeError(f"새 소스 '{path.name}' 카드를 정확히 하나 고르지 못해 두 소스 모두 남겼습니다.")
                    expected_text = path.read_text(encoding="utf-8")
                    if not _source_body_matches(client, path.name, new_identities[0], expected_text):
                        raise RuntimeError(f"새 소스 '{path.name}' 본문 전체가 파일과 같은지 확인하지 못해 옛 소스를 남겼습니다.")
                    after_snap = _remove_one_named_source(client, path.name, len(after_snap["sources"]) - 1, old_identities[path.name][0])
                    remaining_ids = _named_source_identities(client, path.name)
                    if remaining_ids != new_identities or not _source_body_matches(client, path.name, remaining_ids[0], expected_text):
                        raise RuntimeError(f"'{path.name}' 교체 뒤 남은 본문이 파일과 같은지 확인하지 못했습니다.")
        # 새 노트북은 파일을 다 읽은 뒤 제목이 자동으로 바뀔 수 있으므로 다시 확인·지정한다.
        _ensure_title_after_upload(client, args.title)
        if not _share_is_restricted(client):
            raise RuntimeError("업로드 뒤 공유 상태가 '제한됨'이 아니어서 중단했습니다.")
        action = "새 노트북 생성 후 올림 완료" if created else "올림 완료"
        print(f"{action}: {len(files)}개(전체 {len(after_snap['sources'])}개), 읽힘 확인, 공유 제한됨\n{url}")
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
    parser.add_argument("--create", action="store_true", help="노트북이 없을 때만 새로 만든다")
    parser.add_argument("--check", action="store_true", help="실제 노트북을 읽기만 확인")
    parser.add_argument("--expect-sources", type=int, default=None, help="--check 때 기대하는 소스 개수(없으면 개수만 알림)")
    parser.add_argument("--replace", action="store_true", help="같은 이름의 새 소스를 읽힘 확인한 뒤에만 기존 소스 하나를 제거")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"멈춤: {exc}", file=os.sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
