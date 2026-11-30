import base64
import io
import json
import struct
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
sys.path.insert(0, str(SKILL))

import lesson_analysis_api as analysis


def wav(seconds=1):
    samples = 16_000 * seconds
    payload = bytearray(44 + samples * 2)
    payload[:4] = b"RIFF"
    struct.pack_into("<I", payload, 4, len(payload) - 8)
    payload[8:16] = b"WAVEfmt "
    struct.pack_into("<IHHIIHH", payload, 16, 16, 1, 1, 16_000, 32_000, 2, 16)
    payload[36:40] = b"data"
    struct.pack_into("<I", payload, 40, len(payload) - 44)
    return bytes(payload)


def body(audio=None, **updates):
    raw = audio or wav()
    result = {
        "teacher_only_confirmed": True,
        "record_key": "lesson-123",
        "audio_mime": "audio/wav",
        "audio_base64": base64.b64encode(raw).decode("ascii"),
    }
    result.update(updates)
    return result


class FakeResponse(io.BytesIO):
    def close(self):
        super().close()


class LessonAnalysisTests(unittest.TestCase):
    def test_consent_required_before_loading_guide(self):
        loaded = []
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "교사 전용"):
            analysis.analyze(body(teacher_only_confirmed=False), env={},
                             pdf_loader=lambda key: loaded.append(key))
        self.assertEqual(loaded, [])

    def test_invalid_audio_and_path_are_rejected(self):
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "WAV"):
            analysis.analyze(body(audio=b"not-a-wav"), env={})
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "차시"):
            analysis.analyze(body(record_key="../private"), env={})

    def test_requires_audio_wav_and_limits_duration(self):
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "WAV"):
            analysis.analyze(body(audio_mime="audio/webm"), env={})
        with mock.patch.object(analysis, "MAX_AUDIO_SECONDS", 0.5):
            with self.assertRaisesRegex(analysis.LessonAnalysisError, "3분"):
                analysis.analyze(body(), env={})

    def test_success_sends_only_inline_audio_and_matching_pdf(self):
        raw_audio = wav()
        raw_pdf = b"%PDF-1.4 sample lesson guide"
        captured = {}

        def request(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse(json.dumps({"candidates": [{"content": {"parts": [{"text": "분석 결과"}]}}]}).encode())

        result = analysis.analyze(body(), env={"GEMINI_API_KEY": "test-secret", "GEMINI_MODEL": "gemini-test"},
                                  pdf_loader=lambda key: raw_pdf, requester=request)
        request_obj = captured["request"]
        headers = {key.lower(): value for key, value in request_obj.header_items()}
        payload = json.loads(request_obj.data.decode("utf-8"))
        parts = payload["contents"][0]["parts"]
        self.assertEqual(result, {"status": "success", "analysis": "분석 결과", "model": "gemini-test"})
        self.assertEqual(headers["x-goog-api-key"], "test-secret")
        self.assertNotIn("test-secret", request_obj.full_url)
        self.assertEqual(captured["timeout"], 150)
        self.assertEqual(base64.b64decode(parts[1]["inlineData"]["data"]), raw_audio)
        self.assertEqual(parts[1]["inlineData"]["mimeType"], "audio/wav")
        self.assertEqual(base64.b64decode(parts[2]["inlineData"]["data"]), raw_pdf)
        self.assertEqual(parts[2]["inlineData"]["mimeType"], "application/pdf")
        self.assertNotIn("test-secret", json.dumps(result))

    def test_no_key_or_guide_stops_without_request(self):
        called = []
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "API 키"):
            analysis.analyze(body(), env={}, pdf_loader=lambda key: called.append(key))
        self.assertEqual(called, [])
        with self.assertRaisesRegex(analysis.LessonAnalysisError, "지도서 PDF"):
            analysis.analyze(body(), env={"GEMINI_API_KEY": "fake"},
                             pdf_loader=lambda key: (_ for _ in ()).throw(FileNotFoundError()))

    def test_oversize_request_stops_before_google(self):
        called = []
        with mock.patch.object(analysis, "MAX_GEMINI_BODY_BYTES", 100):
            with self.assertRaisesRegex(analysis.LessonAnalysisError, "자료가 커서"):
                analysis.analyze(body(), env={"GEMINI_API_KEY": "fake"},
                                 pdf_loader=lambda key: b"%PDF-1.4 guide",
                                 requester=lambda *a, **k: called.append(True))
        self.assertEqual(called, [])

    def test_http_error_is_redacted(self):
        def fail(*args, **kwargs):
            raise urllib.error.HTTPError("https://example.invalid", 429, "quota", {}, io.BytesIO(b"private error"))
        with self.assertRaises(analysis.LessonAnalysisError) as caught:
            analysis.analyze(body(), env={"GEMINI_API_KEY": "private-key"},
                             pdf_loader=lambda key: b"%PDF-1.4 guide", requester=fail)
        self.assertIn("사용량", str(caught.exception))
        self.assertNotIn("private-key", str(caught.exception))
        self.assertNotIn("private error", str(caught.exception))

    def test_redirects_are_refused_and_malformed_response_is_safe(self):
        handler = analysis._NoRedirect()
        self.assertIsNone(handler.redirect_request(mock.Mock(), None, 302, "Found", {},
                                                   "https://attacker.invalid/collect"))

        def malformed(*args, **kwargs):
            return FakeResponse(json.dumps({"candidates": [{"content": None}]}).encode())

        with self.assertRaisesRegex(analysis.LessonAnalysisError, "결과를 돌려주지"):
            analysis.analyze(body(), env={"GEMINI_API_KEY": "test-secret"},
                             pdf_loader=lambda key: b"%PDF-1.4 guide", requester=malformed)


if __name__ == "__main__":
    unittest.main()
