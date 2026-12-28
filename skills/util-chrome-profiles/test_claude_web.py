from __future__ import annotations

import sys
import tempfile
import unittest
from types import SimpleNamespace
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_web as cw


class Box:
    def __init__(self, text=""):
        self.text = text


class FakeScreen:
    def __init__(self, *, answer="답입니다", status=(), login=False, model="모델: Sonnet · 노력: 최대",
                 bad_reread=False, send_stuck=False, response_busy=False, login_after_send=False,
                 can_select_max=False):
        self.box = Box()
        self.answer = answer
        self.status = list(status)
        self.login = login
        self.model = model
        self.bad_reread = bad_reread
        self.send_stuck = send_stuck
        self.response_busy = response_busy
        self.login_after_send = login_after_send
        self.can_select_max = can_select_max
        self.sent = 0
        self.closed = []
        self.reads = 0
        self.url = "https://claude.ai/new"
        self.controls_before = [type("C", (), {"ControlTypeName": "TextControl", "Name": "옛 대화 목록"})()]

    def launch(self, profile, url):
        self.profile, self.launched_url = profile, url
        return 88, 777

    def page_url(self, hwnd):
        if self.login:
            return "https://claude.ai/login"
        return self.url

    def composer(self, hwnd):
        return None if self.login else self.box

    def choose_max(self, hwnd):
        if self.can_select_max and "최대" not in self.model:
            self.model = "모델: Sonnet · 노력: 최대"
        return self.model

    def model_label(self, hwnd):
        return self.model

    def value(self, box):
        if self.bad_reread and self.sent == 0 and box.text:
            return box.text[:-1]
        return box.text

    def set_value(self, box, text):
        box.text = text

    def foreground_action(self, hwnd, action):
        action()
        return .05

    def read_retry(self, hwnd, kinds=None):
        return self.controls_before

    def click_send(self, hwnd):
        self.sent += 1
        if self.login_after_send:
            self.login = True
        if not self.send_stuck:
            self.box.text = ""
            self.url = "https://claude.ai/chat/new-id"
        return .05

    def status_lines(self, hwnd):
        return self.status

    def response(self, hwnd, before, prompt):
        self.reads += 1
        return self.answer, ["https://example.test/source"], self.response_busy

    def close(self, hwnd):
        self.closed.append(hwnd)


class Clock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class ClaudeWebTests(unittest.TestCase):
    @staticmethod
    def button(name, calls):
        def invoke():
            calls.append(name)
        return SimpleNamespace(ControlTypeName="ButtonControl", Name=name,
                               GetInvokePattern=lambda: SimpleNamespace(Invoke=invoke))

    def test_new_feature_notice_invokes_only_its_close_button(self):
        calls = []
        controls = [
            self.button("닫기", calls),  # 제목 줄
            SimpleNamespace(ControlTypeName="TextControl", Name="신규"),
            self.button("사용해 보기", calls),
            self.button("닫기", calls),  # 안내 창
            self.button("닫기", calls),  # 탭
        ]
        native = SimpleNamespace(
            read_retry=lambda hwnd, kinds: controls,
            foreground_action=lambda hwnd, action: action(),
        )
        self.assertTrue(cw.Native.dismiss_announcement(native, 1))
        self.assertEqual(calls, ["닫기"])

    def test_choose_max_dismisses_notice_only_once_while_waiting(self):
        calls = []
        controls = [
            SimpleNamespace(ControlTypeName="TextControl", Name="신규"),
            self.button("사용해 보기", calls),
            self.button("닫기", calls),
        ]
        labels = iter(("", "", "모델: Sonnet · 노력: 최대"))
        native = SimpleNamespace(
            model_label=lambda hwnd: next(labels),
            read_retry=lambda hwnd, kinds: controls,
            foreground_action=lambda hwnd, action: action(),
        )
        native.dismiss_announcement = lambda hwnd: cw.Native.dismiss_announcement(native, hwnd)
        with patch.object(cw.time, "monotonic", side_effect=(0, 1, 2, 3, 4)), \
                patch.object(cw.time, "sleep", return_value=None):
            result = cw.Native.choose_max(native, 1)
        self.assertEqual(result, "모델: Sonnet · 노력: 최대")
        self.assertEqual(calls, ["닫기"])

    def test_notice_without_try_button_does_not_invoke_close(self):
        calls = []
        controls = [
            SimpleNamespace(ControlTypeName="TextControl", Name="신규"),
            self.button("닫기", calls),
        ]
        native = SimpleNamespace(
            read_retry=lambda hwnd, kinds: controls,
            foreground_action=lambda hwnd, action: action(),
        )
        self.assertFalse(cw.Native.dismiss_announcement(native, 1))
        self.assertEqual(calls, [])

    def test_max_effort_name_with_usage_note(self):
        for name in ("최대", " 최대 ", "최대 사용량 3.5× 이상"):
            self.assertTrue(cw.is_max_effort(name))
        for name in ("", "중간", "엑스트라", "최대화", "노력 최대"):
            self.assertFalse(cw.is_max_effort(name))

    def test_no_new_feature_notice_does_not_invoke_close(self):
        calls = []
        controls = [self.button("사용해 보기", calls), self.button("닫기", calls)]
        native = SimpleNamespace(
            read_retry=lambda hwnd, kinds: controls,
            foreground_action=lambda hwnd, action: action(),
        )
        self.assertFalse(cw.Native.dismiss_announcement(native, 1))
        self.assertEqual(calls, [])

    def test_missing_model_error_includes_visible_text_prefix(self):
        ticks = iter(range(100, 1000))
        controls = [
            SimpleNamespace(ControlTypeName="TextControl", Name="페이지 제목"),
            SimpleNamespace(ControlTypeName="TextControl", Name="안내 글" * 100),
        ]
        native = SimpleNamespace(
            model_label=lambda hwnd: "",
            dismiss_announcement=lambda hwnd: False,
            read_retry=lambda hwnd, kinds=None: controls,
        )
        with patch.object(cw.time, "monotonic", lambda: next(ticks)), \
                patch.object(cw.time, "sleep", lambda seconds: None):
            with self.assertRaises(cw.ClaudeWebError) as caught:
                cw.Native.choose_max(native, 1)
        error = str(caught.exception)
        visible = error.split("화면 글: ", 1)[1]
        self.assertTrue(visible.startswith("페이지 제목\n안내 글"))
        self.assertEqual(len(visible), 200)

    def test_response_skips_element_that_disappears(self):
        class Gone:
            ControlTypeName = "TextControl"

            @property
            def Name(self):
                raise RuntimeError("COMError: element vanished")

        native = SimpleNamespace(
            read_retry=lambda hwnd: [Gone(), SimpleNamespace(ControlTypeName="TextControl", Name="답 한 줄")],
            message_articles=lambda hwnd: [],
        )
        self.assertEqual(cw.Native.response(native, 1, set(), "질문"), ("답 한 줄", [], True))

    def test_answer_read_retries_after_one_whole_failure(self):
        screen = FakeScreen()
        original = screen.response
        attempts = []

        def flaky_response(hwnd, before, prompt):
            attempts.append(1)
            if len(attempts) == 1:
                raise cw.ClaudeWebError("화면을 읽지 못했습니다: COMError")
            return original(hwnd, before, prompt)

        screen.response = flaky_response
        result, saved = self.run_fake(screen)
        self.assertIn("답입니다", result)
        self.assertIn("답입니다", saved)
        self.assertGreaterEqual(len(attempts), 4)
        self.assertEqual(screen.sent, 1)

    def test_answer_read_failure_over_two_minutes_reports_url_and_no_resend(self):
        screen = FakeScreen()

        def failed_response(hwnd, before, prompt):
            raise cw.ClaudeWebError("화면을 읽지 못했습니다: COMError")

        screen.response = failed_response
        result, _ = self.run_fake(screen, timeout=180)
        self.assertIn("대화 주소: https://claude.ai/chat/new-id", result)
        self.assertIn("질문은 이미 갔습니다. 다시 보내지 마세요.", result)
        self.assertEqual(screen.sent, 1)

    def run_fake(self, screen, *, trial=False, timeout=20):
        clock = Clock()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(cw.time, "monotonic", clock.monotonic), \
                patch.object(cw.time, "sleep", clock.sleep), \
                patch.object(cw.web_stop, "blocked", return_value=None), \
                patch.object(cw.web_stop, "repeat_blocked", return_value=False), \
                patch.object(cw.web_stop, "record_failed"), \
                patch.object(cw.web_stop, "record_success"), \
                patch.object(cw.web_stop, "human_check", return_value=datetime(2027, 1, 3, 14, 24, tzinfo=ZoneInfo("Asia/Seoul"))), \
                patch.object(cw.web_stop, "account_stop", return_value=datetime(2027, 1, 3, 14, 24, tzinfo=ZoneInfo("Asia/Seoul"))):
            out = str(Path(tmp) / "answer.md")
            try:
                result = cw.run_ask("Profile 1", "두 줄\n질문입니다", out, timeout=timeout, trial=trial, native=screen)
                return result, Path(out).read_text(encoding="utf-8") if Path(out).exists() else ""
            except cw.ClaudeWebError as exc:
                return str(exc), Path(out).read_text(encoding="utf-8") if Path(out).exists() else ""

    def test_prompt_compare_ignores_whitespace_only(self):
        self.assertTrue(cw.prompt_matches("A\r\n B", "A B"))
        self.assertFalse(cw.prompt_matches("A B!", "A B"))

    def test_answer_lines_keep_duplicate_numbers_and_prompt_words(self):
        result = cw.new_answer_lines(
            ["20", "15%", "어도비", "20", "질문에 있던 낱말"],
            {"20"}, "어도비 15% 질문에 있던 낱말",
        )
        self.assertEqual(result, ["20", "15%", "어도비", "20", "질문에 있던 낱말"])

    def test_last_article_keeps_all_lines_and_falls_back_unfiltered(self):
        answer, fallback = cw.last_message_text([
            ("10개 메시지 중 9번째", ["지난 답"]),
            ("10개 메시지 중 10번째", ["20", "15%", "어도비", "20"]),
        ], ["side nav"])
        self.assertEqual(answer, "20\n15%\n어도비\n20")
        self.assertFalse(fallback)
        answer, fallback = cw.last_message_text([], ["질문 낱말", "20", "20"])
        self.assertEqual(answer, "질문 낱말\n20\n20")
        self.assertTrue(fallback)

    def test_partial_output_is_marked_incomplete_then_finalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "answer.md")
            partial = cw.write_answer(out, "모델", "url", "답 중간", [], incomplete=True)
            self.assertTrue(partial.startswith("미완성\n"))
            final = cw.write_answer(out, "모델", "url", "답 끝", [], incomplete=False)
            self.assertFalse(final.startswith("미완성\n"))

    def test_login_path_needs_ten_seconds_and_resets(self):
        since, expired = cw.login_wait_state("https://claude.ai/login", None, 4)
        self.assertEqual(since, 4)
        self.assertFalse(expired)
        self.assertTrue(cw.login_wait_state("https://claude.ai/login", since, 14)[1])
        self.assertTrue(cw.login_wait_state("https://claude.ai/sign_in", 4, 14)[1])
        self.assertEqual(cw.login_wait_state("https://claude.ai/new", since, 14), (None, False))

    def test_answer_stops_after_three_same_reads_without_stop_button(self):
        self.assertFalse(cw.answer_complete(False, 2))
        self.assertTrue(cw.answer_complete(False, 3))
        self.assertFalse(cw.answer_complete(True, 3))

    def test_trial_inserts_and_clears_without_sending_then_closes_own_window(self):
        screen = FakeScreen()
        result, saved = self.run_fake(screen, trial=True)
        self.assertIn("시험 완료", result)
        self.assertEqual(screen.sent, 0)
        self.assertEqual(screen.box.text, "")
        self.assertEqual(screen.closed, [88])
        self.assertEqual(saved, "")

    def test_trial_fake_screen_handles_prompt_over_6000_characters(self):
        screen = FakeScreen()
        clock = Clock()
        long_prompt = "가" * 6001
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(cw.time, "monotonic", clock.monotonic), \
                patch.object(cw.time, "sleep", clock.sleep), \
                patch.object(cw.web_stop, "blocked", return_value=None), \
                patch.object(cw.web_stop, "repeat_blocked", return_value=False):
            result = cw.run_ask("Profile 1", long_prompt, str(Path(tmp) / "out.md"), trial=True, native=screen)
        self.assertIn("6001자", result)
        self.assertEqual(screen.sent, 0)
        self.assertEqual(screen.box.text, "")

    def test_success_saves_model_url_answer_and_links(self):
        screen = FakeScreen()
        result, saved = self.run_fake(screen)
        self.assertIn("결과", result) if False else self.assertIn("답입니다", result)
        self.assertIn("모델·노력: 모델: Sonnet · 노력: 최대", saved)
        self.assertIn("https://claude.ai/chat/new-id", saved)
        self.assertIn("https://example.test/source", saved)
        self.assertEqual(screen.sent, 1)
        self.assertEqual(screen.closed, [])
        self.assertFalse(saved.startswith("미완성\n"))

    def test_mismatched_reread_does_not_send(self):
        screen = FakeScreen(bad_reread=True)
        result, _ = self.run_fake(screen)
        self.assertIn("달라 보내지 않았습니다", result)
        self.assertEqual(screen.sent, 0)

    def test_uia_set_failure_stops_before_send(self):
        screen = FakeScreen()
        def fail_action(hwnd, action):
            raise cw.ClaudeWebError("UIA 조작에 실패했습니다: COM busy")
        screen.foreground_action = fail_action
        result, _ = self.run_fake(screen, trial=True)
        self.assertIn("UIA 조작에 실패", result)
        self.assertEqual(screen.sent, 0)
        self.assertEqual(screen.closed, [88])

    def test_max_effort_must_be_confirmed_before_insert(self):
        screen = FakeScreen(model="모델: Sonnet · 노력: 높음")
        result, _ = self.run_fake(screen)
        self.assertIn("노력 '최대'를 확인하지 못해", result)
        self.assertEqual(screen.sent, 0)
        self.assertEqual(screen.box.text, "")

    def test_max_effort_can_be_selected_and_rechecked(self):
        screen = FakeScreen(model="모델: Sonnet · 노력: 높음", can_select_max=True)
        result, _ = self.run_fake(screen, trial=True)
        self.assertIn("시험 완료", result)
        self.assertEqual(screen.sent, 0)

    def test_login_before_composer_waits_ten_seconds_then_stops(self):
        screen = FakeScreen(login=True)
        result, _ = self.run_fake(screen)
        self.assertIn("로그인 화면이 10초 넘게", result)
        self.assertEqual(screen.sent, 0)

    def test_limit_only_comes_from_status_and_stops_after_single_send(self):
        screen = FakeScreen(answer="사용량 제한에 도달", status=["사용량 제한에 도달"])
        result, _ = self.run_fake(screen)
        self.assertIn("사용량 제한에 도달", result)
        self.assertEqual(screen.sent, 1)

    def test_answer_text_limit_phrase_is_not_status_limit(self):
        screen = FakeScreen(answer="질문에서 '사용량 제한에 도달'이라고 가정하겠습니다.")
        result, saved = self.run_fake(screen)
        self.assertIn("가정하겠습니다", result)
        self.assertIn("사용량 제한에 도달", saved)

    def test_send_state_unclear_does_not_retry(self):
        screen = FakeScreen(send_stuck=True)
        result, _ = self.run_fake(screen)
        self.assertIn("다시 보내지 말고", result)
        self.assertEqual(screen.sent, 1)

    def test_login_timeout_after_send_does_not_retry(self):
        screen = FakeScreen(login_after_send=True)
        result, _ = self.run_fake(screen, timeout=12)
        self.assertIn("로그인 화면이 10초 넘게", result)
        self.assertEqual(screen.sent, 1)

    def test_busy_state_blocks_stability_completion(self):
        screen = FakeScreen(response_busy=True)
        result, _ = self.run_fake(screen, timeout=2)
        self.assertIn("시간 초과", result)
        self.assertEqual(screen.sent, 1)

    def test_active_site_stop_returns_before_launch(self):
        screen = FakeScreen()
        with patch.object(cw.web_stop, "blocked", return_value="deepseek: 계정 정지 안내 — 2027-01-03 14:24까지"):
            with self.assertRaisesRegex(cw.ClaudeWebError, "정지 안내"):
                cw.run_ask("Profile 1", "질문", "unused.md", native=screen)
        self.assertFalse(hasattr(screen, "launched_url"))

    def test_message_limit_with_reset_time_stops_before_model_selection(self):
        screen = FakeScreen(status=["메시지 한도에 도달했습니다. 초기화 시각 14:24"])
        result, _ = self.run_fake(screen)
        self.assertIn("메시지 한도에 도달했습니다", result)
        self.assertIn("14:24", result)
        self.assertEqual(screen.sent, 0)

    def test_human_check_and_suspension_screen_end_after_send(self):
        screen = FakeScreen(status=["Please verify you're human to continue."])
        result, _ = self.run_fake(screen)
        self.assertIn("사람 확인 안내", result)
        self.assertEqual(screen.sent, 1)
        suspended = FakeScreen(status=["Due to violation of user policies, your account has been suspended until 2027-01-03 14:24."])
        result, _ = self.run_fake(suspended)
        self.assertIn("2027-01-03 14:24", result)
        self.assertEqual(suspended.sent, 1)


if __name__ == "__main__":
    unittest.main()
