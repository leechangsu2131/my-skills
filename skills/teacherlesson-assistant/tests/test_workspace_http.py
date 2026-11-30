"""작업공간 API는 일정 읽기와 새 정적 파일만 제공한다."""
import http.client
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assistant_server as app  # noqa: E402


class WorkspaceHttpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._saved = (app.load_config, app.fetch_schedule, app.DATA, app.ROSTER_PATH, app._PHONE_SHARE)
        app.load_config = lambda: {"schedule_backend": "legacy", "periods": [{"no": 1, "start": "09:00", "end": "09:40"}]}
        app.fetch_schedule = lambda _cfg, day: ([{"period": 1, "subject": "국어", "title": day.isoformat()}], "fake")
        app.DATA = pathlib.Path(self._tmp.name)
        app.ROSTER_PATH = app.DATA / "roster.txt"
        app._PHONE_SHARE = None
        app.ROSTER_PATH.write_text("학생A\n", encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        app.load_config, app.fetch_schedule, app.DATA, app.ROSTER_PATH, app._PHONE_SHARE = self._saved
        self._tmp.cleanup()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def post(self, path, body, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.request("POST", path, json.dumps(body, ensure_ascii=False).encode("utf-8"),
                     {"Content-Type": "application/json", **(headers or {})})
        response = conn.getresponse()
        return response.status, response.read()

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
                                           ("/workspace_features.js", "javascript", "attendanceForm"),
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
        self.assertIn('src="/workspace_features.js"', html)
        self.assertIn('src="/workspace.js"', html)
        self.assertIn('src="/workspace_lounge.js"', html)
        self.assertIn('href="/workspace_lounge.css"', html)

    def test_lounge_config_exposes_only_public_supabase_values(self):
        with mock.patch.object(app, "env_values", return_value={}), mock.patch.dict(app.os.environ, {
            "SUPABASE_URL": "https://project.supabase.co",
            "SUPABASE_ANON_KEY": "public-anon-test",
            "SUPABASE_SERVICE_ROLE_KEY": "server-secret-test",
        }):
            status, _, payload = self.get("/api/lounge-config")
        text = payload.decode("utf-8")
        data = json.loads(text)
        self.assertEqual(status, 200)
        self.assertTrue(data["configured"])
        self.assertEqual(data["anon_key"], "public-anon-test")
        self.assertNotIn("server-secret-test", text)

    def test_lounge_static_assets_and_setup_guide_are_served(self):
        for path, marker in (("/workspace_lounge.js", "join_teacher_lounge"),
                             ("/workspace_lounge.css", "lounge-chat-card"),
                             ("/lounge-setup", "Supabase Auth")):
            status, _, payload = self.get(path)
            self.assertEqual(status, 200)
            self.assertIn(marker.encode("utf-8"), payload)

    def test_attendance_api_saves_only_to_local_data_directory(self):
        body = {"date": "2026-11-30", "period": "2", "student_no": "1", "kind": "지각", "note": "버스 지연"}
        status, payload = self.post("/api/attendance", body)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload.decode("utf-8"))["entry"]["student_name"], "학생A")
        status, _, payload = self.get("/api/attendance?date=2026-11-30")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload.decode("utf-8"))["entries"][0]["kind"], "지각")
        self.assertTrue((app.DATA / "attendance" / "2026-11-30.json").is_file())

    def test_attendance_api_rejects_foreign_host_and_bad_date(self):
        status, payload = self.post("/api/attendance", {"date": "2026-11-30", "kind": "출석", "student_name": "학생A"},
                                    {"Host": "example.com"})
        self.assertEqual(status, 403)
        status, payload = self.post("/api/attendance", {"date": "bad", "kind": "출석", "student_name": "학생A"})
        self.assertEqual(status, 400)
        self.assertIn("날짜", json.loads(payload.decode("utf-8"))["message"])

    def test_phone_share_api_is_local_and_lists_received_photos(self):
        class FakeShare:
            def status(self):
                return {"status": "success", "active": False}

            def start(self):
                return {"status": "success", "active": True, "url": "http://192.168.1.5:43210/phone", "code": "12345678"}

            def stop(self):
                return {"status": "success", "active": False, "stopped": True}

        app._PHONE_SHARE = FakeShare()
        status, payload = self.post("/api/phone-share/start", {})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload.decode("utf-8"))["code"], "12345678")

        photo_root = app.DATA / "phone_photos" / "2026-11-30"
        photo_root.mkdir(parents=True)
        (photo_root / "120000_abcd123456.jpg").write_bytes(b"\xff\xd8\xfffake")
        status, _, payload = self.get("/api/phone-photos?date=2026-11-30")
        self.assertEqual(status, 200)
        photo = json.loads(payload.decode("utf-8"))["items"][0]
        self.assertNotIn("학생", photo["name"])
        status, content_type, payload = self.get("/api/phone-photo?date=2026-11-30&name=" + photo["name"])
        self.assertEqual(status, 200)
        self.assertIn("image/jpeg", content_type)
        self.assertEqual(payload, b"\xff\xd8\xfffake")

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
