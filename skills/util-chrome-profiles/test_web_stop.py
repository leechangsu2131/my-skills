from datetime import datetime
from contextlib import contextmanager, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

import web_stop


SEOUL = ZoneInfo("Asia/Seoul")


class WebStopTests(unittest.TestCase):
    def test_stop_date_reads_screen_and_unknown_date_falls_back_seven_days(self):
        now = datetime(2026, 12, 27, 10, 0, tzinfo=SEOUL)
        self.assertEqual(web_stop.parse_until("suspended until 2027-01-03 14:24", now=now), datetime(2027, 1, 3, 14, 24, tzinfo=SEOUL))
        self.assertEqual(web_stop.parse_until("날짜 없음", now=now), datetime(2027, 1, 3, 10, 0, tzinfo=SEOUL))

    def test_site_stop_is_shared_and_expires_by_datetime(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            until = datetime(2027, 1, 3, 14, 24, tzinfo=SEOUL)
            web_stop.stop_until("deepseek", "계정 정지 안내", until, file=file)
            self.assertIn("2027-01-03 14:24", web_stop.blocked("deepseek", now=datetime(2027, 1, 1, tzinfo=SEOUL), file=file))
            self.assertIsNone(web_stop.blocked("grok", now=datetime(2027, 1, 1, tzinfo=SEOUL), file=file))
            self.assertIsNone(web_stop.blocked("deepseek", now=until, file=file))

    def test_human_check_stops_until_next_midnight(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            until = web_stop.human_check("deepseek", now=datetime(2026, 12, 27, 14, 24, tzinfo=SEOUL), file=file)
            self.assertEqual(until, datetime(2026, 12, 28, 0, 0, tzinfo=SEOUL))
            self.assertIn("사람 확인", web_stop.blocked("deepseek", now=datetime(2026, 12, 27, 14, 24, tzinfo=SEOUL), file=file))
            self.assertIn("사람 확인", web_stop.blocked("deepseek", now=datetime(2026, 12, 27, 23, 59, tzinfo=SEOUL), file=file))

    def test_repeat_question_only_blocks_same_site_same_day_unless_again_is_used_by_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            now = datetime(2026, 12, 27, 14, 24, tzinfo=SEOUL)
            web_stop.record_failed("deepseek", "질문 A", now=now, file=file)
            self.assertTrue(web_stop.repeat_blocked("deepseek", "질문 A", now=now, file=file))
            self.assertFalse(web_stop.repeat_blocked("grok", "질문 A", now=now, file=file))
            self.assertFalse(web_stop.repeat_blocked("deepseek", "질문 B", now=now, file=file))
            self.assertFalse(web_stop.repeat_blocked("deepseek", "질문 A", now=datetime(2026, 12, 28, tzinfo=SEOUL), file=file))
            web_stop.record_success("deepseek", "질문 A", file=file)
            self.assertFalse(web_stop.repeat_blocked("deepseek", "질문 A", now=now, file=file))


    def test_english_suspension_date_from_real_notice(self):
        text = "Due to violation of user policies, your account has been suspended until January 3, 2027 14:24. If you have any questions, please Contact us."
        self.assertEqual(web_stop.parse_until(text).isoformat(timespec="minutes"), "2027-01-03T14:24+09:00")
        self.assertEqual(web_stop.screen_notice(text)[0], "suspended")
        self.assertEqual(web_stop.screen_notice("Please verify you’re human to continue.")[0], "human")

    def test_corrupt_file_stays_blocked_on_repeated_reads_then_expires(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            file.write_text("{broken", encoding="utf-8")
            now = datetime(2027, 1, 2, 12, tzinfo=SEOUL)
            for _ in range(3):
                self.assertIsNotNone(web_stop.blocked("deepseek", now=now, file=file))
            saved = json.loads(file.read_text(encoding="utf-8"))
            self.assertTrue(any(item["site"] == "*" for item in saved["stops"]))
            self.assertIsNone(web_stop.blocked("deepseek", now=datetime(2027, 1, 3, tzinfo=SEOUL), file=file))

    def test_read_only_broken_repeat_check_does_not_move_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            file.write_text("{broken", encoding="utf-8")
            self.assertTrue(web_stop.repeat_blocked("deepseek", "private prompt", file=file))
            self.assertEqual(file.read_text(encoding="utf-8"), "{broken")

    def test_write_functions_warn_without_recording_prompt_and_never_save_internal_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "web-stops.json"
            file.write_text("{broken", encoding="utf-8")
            web_stop.stop_until("deepseek", "사람 확인", datetime(2027, 1, 3, tzinfo=SEOUL), file=file)
            data = json.loads(file.read_text(encoding="utf-8"))
            self.assertNotIn("_broken", data)
            self.assertTrue(any(item["site"] == "*" for item in data["stops"]))

            @contextmanager
            def fail_lock(_path):
                raise PermissionError("locked")
                yield

            stderr = io.StringIO()
            with mock.patch.object(web_stop.shared_json, "lock", fail_lock), redirect_stderr(stderr):
                web_stop.stop_until("deepseek", "사람 확인", datetime(2027, 1, 3, tzinfo=SEOUL), file=file)
                web_stop.record_failed("deepseek", "secret prompt", file=file)
                web_stop.record_success("deepseek", "secret prompt", file=file)
            output = stderr.getvalue()
            self.assertEqual(output.count("웹 정지 기록 저장 실패"), 3)
            self.assertIn("deepseek", output)
            self.assertNotIn("secret prompt", output)

if __name__ == "__main__":
    unittest.main()
