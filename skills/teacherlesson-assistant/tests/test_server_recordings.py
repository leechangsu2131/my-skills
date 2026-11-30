"""assistant_server.py 의 녹음 재생(GET /api/recording/…, 구간 요청)·내보내기(GET /api/recording-export/…) 시험.

진짜 로컬 서버를 임시 폴더로 띄운다(내 문서의 실제 녹음은 건드리지 않음). 변환(ffmpeg)은 가짜.
실행: skills/teacherlesson-assistant 에서  python -m pytest tests/test_server_recordings.py
"""
import http.client
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import assistant_server as app  # noqa: E402
import audio_export  # noqa: E402

DAY = "2026-11-30"
DATA = bytes(range(256)) * 4  # 1024 바이트, 어디를 잘라도 값으로 위치를 알 수 있음


class RecordingServerBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self._tmp.name)
        self._saved = app.SESSIONS
        app.SESSIONS = root / "sessions"
        (app.SESSIONS / DAY).mkdir(parents=True)
        (app.SESSIONS / DAY / "rec1.webm").write_bytes(DATA)
        (app.SESSIONS / DAY / "rec2.mp4").write_bytes(DATA)
        (app.SESSIONS / DAY / "notes.txt").write_text("x", encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        app.SESSIONS = self._saved
        self._tmp.cleanup()

    def get(self, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        conn.request("GET", path, headers=headers or {})
        res = conn.getresponse()
        data = res.read()
        out = (res.status, dict((k.lower(), v) for k, v in res.getheaders()), data)
        conn.close()
        return out


class RecordingPlayTest(RecordingServerBase):
    def test_full_file(self):
        status, h, data = self.get(f"/api/recording/{DAY}/rec1.webm")
        self.assertEqual(status, 200)
        self.assertEqual(data, DATA)
        self.assertEqual(h["content-type"], "audio/webm")
        self.assertEqual(h["accept-ranges"], "bytes")
        self.assertEqual(h["content-length"], "1024")
        self.assertNotIn("content-range", h)

    def test_mp4_content_type(self):
        _, h, _ = self.get(f"/api/recording/{DAY}/rec2.mp4")
        self.assertEqual(h["content-type"], "audio/mp4")

    def test_range_middle(self):
        status, h, data = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(data, DATA[10:20])
        self.assertEqual(h["content-range"], "bytes 10-19/1024")
        self.assertEqual(h["content-length"], "10")

    def test_range_open_ended(self):
        status, h, data = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": "bytes=1000-"})
        self.assertEqual(status, 206)
        self.assertEqual(data, DATA[1000:])
        self.assertEqual(h["content-range"], "bytes 1000-1023/1024")

    def test_range_suffix_is_last_bytes(self):
        status, h, data = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": "bytes=-5"})
        self.assertEqual(status, 206)
        self.assertEqual(data, DATA[-5:])
        self.assertEqual(h["content-range"], "bytes 1019-1023/1024")

    def test_range_end_past_file_is_clamped(self):
        status, h, data = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": "bytes=1020-5000"})
        self.assertEqual(status, 206)
        self.assertEqual(data, DATA[1020:])
        self.assertEqual(h["content-range"], "bytes 1020-1023/1024")

    def test_bad_ranges_give_416(self):
        for rng in ("bytes=2000-", "bytes=20-10", "bytes=abc-def", "bytes=5"):
            status, h, _ = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": rng})
            self.assertEqual(status, 416, rng)
            self.assertEqual(h["content-range"], "bytes */1024", rng)

    def test_non_bytes_range_is_ignored(self):
        status, _, data = self.get(f"/api/recording/{DAY}/rec1.webm", {"Range": "items=1-2"})
        self.assertEqual((status, data), (200, DATA))

    def test_bad_day_is_400_and_bad_names_are_404(self):
        self.assertEqual(self.get("/api/recording/not-a-date/rec1.webm")[0], 400)
        self.assertEqual(self.get(f"/api/recording/{DAY}/notes.txt")[0], 404)  # 녹음 확장자가 아님
        self.assertEqual(self.get(f"/api/recording/{DAY}/nope.webm")[0], 404)  # 없는 파일
        self.assertEqual(self.get(f"/api/recording/{DAY}/..%2Fsessions%2Frec1.webm")[0], 404)  # 폴더 벗어나기
        self.assertEqual(self.get(f"/api/recording/{DAY}")[0], 404)  # 조각 수가 모자람

    def test_other_site_origin_is_refused(self):
        status, _, _ = self.get(f"/api/recording/{DAY}/rec1.webm", {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)


class RecordingExportTest(RecordingServerBase):
    def setUp(self):
        super().setUp()
        self._cfg = mock.patch.object(app, "load_config", lambda: {})
        self._cfg.start()
        self.addCleanup(self._cfg.stop)

    def msg(self, data):
        return json.loads(data.decode("utf-8"))["message"]

    def test_bad_address_and_format(self):
        self.assertEqual(self.get(f"/api/recording-export/{DAY}")[0], 404)
        status, _, data = self.get(f"/api/recording-export/{DAY}/rec1.webm?format=wav")
        self.assertEqual(status, 400)
        self.assertIn("mp3 또는 m4a", self.msg(data))

    def test_lookup_errors_pass_through(self):
        self.assertEqual(self.get(f"/api/recording-export/bad/rec1.webm")[0], 400)
        self.assertEqual(self.get(f"/api/recording-export/{DAY}/nope.webm")[0], 404)

    def test_still_recording_is_409_and_does_not_convert(self):
        with mock.patch.object(audio_export, "is_still_recording", return_value=True), \
                mock.patch.object(audio_export, "convert") as conv:
            status, _, data = self.get(f"/api/recording-export/{DAY}/rec1.webm")
        self.assertEqual(status, 409)
        self.assertIn("녹음 중", self.msg(data))
        conv.assert_not_called()

    def test_ffmpeg_missing_is_501_and_export_error_is_500(self):
        with mock.patch.object(audio_export, "is_still_recording", return_value=False), \
                mock.patch.object(audio_export, "find_ffmpeg", return_value=None):
            with mock.patch.object(audio_export, "convert", side_effect=audio_export.FfmpegMissing("ffmpeg 없음")):
                status, _, data = self.get(f"/api/recording-export/{DAY}/rec1.webm")
                self.assertEqual((status, self.msg(data)), (501, "ffmpeg 없음"))
            with mock.patch.object(audio_export, "convert", side_effect=audio_export.ExportError("변환 실패")):
                status, _, data = self.get(f"/api/recording-export/{DAY}/rec1.webm?format=m4a")
                self.assertEqual((status, self.msg(data)), (500, "변환 실패"))

    def test_success_downloads_converted_file_with_korean_safe_name(self):
        out = pathlib.Path(self._tmp.name) / "converted.mp3"
        out.write_bytes(b"MP3DATA")
        with mock.patch.object(audio_export, "is_still_recording", return_value=False), \
                mock.patch.object(audio_export, "find_ffmpeg", return_value="ffmpeg"), \
                mock.patch.object(audio_export, "convert", return_value=out) as conv:
            status, h, data = self.get(f"/api/recording-export/{DAY}/rec1.webm")
        self.assertEqual((status, data), (200, b"MP3DATA"))
        self.assertEqual(h["content-type"], audio_export.FORMATS["mp3"]["mime"])
        self.assertIn("filename*=UTF-8''rec1.mp3", h["content-disposition"])
        self.assertEqual(conv.call_args.args[1], "mp3")  # format 를 안 주면 mp3
        self.assertEqual(conv.call_args.args[0].name, "rec1.webm")  # 원본을 변환(원본은 그대로)
        self.assertEqual((app.SESSIONS / DAY / "rec1.webm").read_bytes(), DATA)


if __name__ == "__main__":
    unittest.main()
