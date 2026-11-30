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


class LessonAnalysisHttpTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def test_analysis_assets_are_served_and_loaded_by_index(self):
        for path, marker in (("/workspace_lesson_analysis.js", "복기 녹음 시작"),
                             ("/workspace_lesson_analysis.css", "lesson-analysis-card")):
            status, _, payload = self.get(path)
            self.assertEqual(status, 200)
            self.assertIn(marker.encode("utf-8"), payload)
        status, _, payload = self.get("/")
        self.assertEqual(status, 200)
        html = payload.decode("utf-8")
        self.assertIn('href="/workspace_lesson_analysis.css"', html)
        self.assertIn('src="/workspace_lesson_analysis.js"', html)

    def test_local_analysis_endpoint_calls_service_and_returns_result(self):
        body = {
            "record_key": "lesson-123", "audio_mime": "audio/wav",
            "audio_base64": "YXVkaW8=", "teacher_only_confirmed": True,
        }
        expected = {"status": "success", "analysis": "가짜 분석", "model": "gemini-test"}
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        with mock.patch.object(app.lesson_analysis_api, "analyze", return_value=expected) as analyze:
            conn.request("POST", "/api/lesson-analysis", json.dumps(body).encode("utf-8"),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
        self.assertEqual(response.status, 200)
        self.assertEqual(payload, expected)
        analyze.assert_called_once_with(body)

    def test_oversized_request_is_rejected_before_body_read(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.putrequest("POST", "/api/lesson-analysis")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(app.lesson_analysis_api.MAX_INBOUND_BYTES + 1))
        conn.endheaders()
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        self.assertEqual(response.status, 413)
        self.assertIn("3분", payload["message"])


if __name__ == "__main__":
    unittest.main()
