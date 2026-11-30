"""작업공간 API는 일정 읽기와 새 정적 파일만 제공한다."""
import http.client
import json
import pathlib
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assistant_server as app  # noqa: E402


class WorkspaceHttpTest(unittest.TestCase):
    def setUp(self):
        self._saved = (app.load_config, app.fetch_schedule)
        app.load_config = lambda: {"schedule_backend": "legacy", "periods": [{"no": 1, "start": "09:00", "end": "09:40"}]}
        app.fetch_schedule = lambda _cfg, day: ([{"period": 1, "subject": "국어", "title": day.isoformat()}], "fake")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        app.load_config, app.fetch_schedule = self._saved

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def test_range_returns_only_requested_days_and_lesson_fields(self):
        status, content_type, payload = self.get("/api/workspace-schedule?start=2026-11-30&end=2026-12-01")
        data = json.loads(payload.decode("utf-8"))
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(list(data["days"]), ["2026-11-30", "2026-12-01"])
        self.assertEqual(data["days"]["2026-12-01"][0]["title"], "2026-12-01")

    def test_invalid_or_oversized_range_is_a_client_error(self):
        status, _, payload = self.get("/api/workspace-schedule?start=2026-01-01&end=2026-02-12")
        self.assertEqual(status, 400)
        self.assertIn("42", json.loads(payload.decode("utf-8"))["message"])

    def test_new_workspace_assets_are_served(self):
        for path, content_type, marker in (("/workspace.js", "javascript", "workspaceMonthGrid"),
                                           ("/workspace.css", "text/css", "workspace-home-grid")):
            status, actual_type, payload = self.get(path)
            self.assertEqual(status, 200)
            self.assertIn(content_type, actual_type)
            self.assertIn(marker.encode("utf-8"), payload)

    def test_index_loads_the_new_workspace_files(self):
        status, content_type, payload = self.get("/")
        html = payload.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertIn('href="/workspace.css"', html)
        self.assertIn('src="/workspace.js"', html)

    def test_main_app_window_uses_the_full_primary_display(self):
        with mock.patch.object(app, "chrome_path", return_value="chrome.exe"), \
                mock.patch.object(app, "monitor_rects", return_value=[(0, 0, 1920, 1080, True)]), \
                mock.patch.object(app, "_is_windows", return_value=False), \
                mock.patch.object(app.subprocess, "Popen") as popen:
            app.open_window("http://127.0.0.1:5180/", "left", {})
        args = popen.call_args.args[0]
        self.assertIn("--window-size=1920,1080", args)
        self.assertIn("--window-position=0,0", args)


if __name__ == "__main__":
    unittest.main()
