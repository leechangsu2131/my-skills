"""말로 고친 '되돌리기' 카드가 폰 화면을 새로 고쳐도 남는지 (ISSUE-013). 가짜 서버, 브라우저가 없으면 건너뜀."""
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

WEB = Path(__file__).resolve().parents[1] / "web"
STATE = {"title": "시험 회의", "code": "123456", "agendas": ["안건"], "current": 0, "ended": False, "items": [], "heard": []}


class Fake(SimpleHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = json.dumps(STATE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture
def url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Fake, directory=str(WEB)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://localhost:{server.server_port}/"
    server.shutdown()


def test_undo_card_survives_reload_and_stays_dismissed(url):
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as exc:
            pytest.skip(f"브라우저 없음: {exc}")
        page = browser.new_page()
        page.goto(url)
        page.evaluate("localStorage.setItem('mt_me', JSON.stringify({id: 'a', host: 'b', title: '시험 회의', seq: 0}))")

        def open_meeting():
            page.reload()
            page.click("#resume")
            page.wait_for_selector("#meet:not(.hidden)")

        open_meeting()
        page.evaluate("fixes.unshift({id: 'x', kind: 'decision', text: '체험학습은 22일'}); drawFixes()")
        open_meeting()
        assert "체험학습은 22일" in page.inner_text("#fixed")
        page.click("#fixed >> text=맞아요")
        open_meeting()
        assert page.inner_text("#fixed") == ""

        # 다른 회의에는 앞 회의의 카드가 나오지 않는다
        page.evaluate("fixes.unshift({id: 'x', kind: 'decision', text: '체험학습은 22일'}); drawFixes()")
        page.evaluate("localStorage.setItem('mt_me', JSON.stringify({id: 'c', host: 'd', title: '새 회의', seq: 0}))")
        open_meeting()
        assert page.inner_text("#fixed") == ""
        browser.close()
