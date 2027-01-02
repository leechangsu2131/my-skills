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

    def current_model(self, hwnd):
        return self.model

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

    def click_send(self, hwnd, on_press=lambda: None):
        on_press()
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


PROJECT_ID = "12345678-1234-1234-1234-123456789abc"
PROJECT_URL = "https://claude.ai/project/" + PROJECT_ID


class TimelineScreen(FakeScreen):
    """보낸 뒤 흐른 시간에 따라 글과 멈춤 단추가 바뀐다. (초, 글, 단추) — 초가 None 이면 끝까지."""

    def __init__(self, steps):
        super().__init__()
        self.steps = steps
        self.began = None

    def response(self, hwnd, before, prompt):
        if self.began is None:
            self.began = self.clock.now
        elapsed = self.clock.now - self.began
        for seconds, text, busy in self.steps:
            if seconds is None or elapsed < seconds:
                return text, [], busy
            elapsed -= seconds


class Node:
    def __init__(self, name="", kind="GroupControl", children=(), offscreen=False):
        self.Name, self.ControlTypeName, self.IsOffscreen = name, kind, offscreen
        self.children = list(children)

    def GetChildren(self):
        return self.children


class StreamingScreen(FakeScreen):
    """답 읽기는 진짜 Native 코드를 쓰고 화면 나무만 가짜. until 초 뒤 스트리밍 표시가 사라지고 글이 바뀐다."""

    response = cw.Native.response
    message_articles = cw.Native.message_articles

    def __init__(self, name="현재 스트리밍 중인 메시지", *, offscreen=False, until=None):
        super().__init__()
        self.streaming_name, self.offscreen, self.until = name, offscreen, until
        self.began = self.clock = None
        self.auto = SimpleNamespace(ControlFromHandle=lambda hwnd: self.tree())

    def done(self):
        if self.until is None:
            return False
        self.began = self.clock.now if self.began is None else self.began
        return self.clock.now - self.began >= self.until

    def tree(self):
        done = self.done()
        text = Node("최종 보고" if done else "중간 글", "TextControl")
        nodes = [Node("2개 메시지 중 2번째", children=[text])]
        if self.streaming_name and not done:
            nodes.append(Node(self.streaming_name, offscreen=self.offscreen))
        return Node(children=nodes)

    def read_retry(self, hwnd, kinds=None):
        return []


class NameTimeline(StreamingScreen):
    """흐른 시간에 따라 (초, 글, 스트리밍 이름, 멈춤 단추). 초가 None 이면 끝까지."""

    def __init__(self, steps):
        super().__init__()
        self.steps = steps

    def step(self):
        self.began = self.clock.now if self.began is None else self.began
        elapsed = self.clock.now - self.began
        for seconds, text, name, stop in self.steps:
            if seconds is None or elapsed < seconds:
                return text, name, stop
            elapsed -= seconds

    def tree(self):
        text, name, _ = self.step()
        nodes = [Node("2개 메시지 중 2번째", children=[Node(text, "TextControl")])]
        if name:
            nodes.append(Node(self.streaming_name))
        return Node(children=nodes)

    def read_retry(self, hwnd, kinds=None):
        return [Node("응답 중지", "ButtonControl")] if self.step()[2] else []


class ProjectScreen(FakeScreen):
    """프로젝트 화면을 여는 창. shown 은 실제로 뜨는 주소, chat_delay 는 보낸 뒤 주소가 바뀌기까지 읽는 횟수."""

    def __init__(self, shown=PROJECT_URL, chat_delay=0):
        super().__init__()
        self.url = shown
        self.start = shown
        self.chat_delay = chat_delay

    def page_url(self, hwnd):
        if self.sent and self.chat_delay > 0:
            self.chat_delay -= 1
            return self.start
        return self.url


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

    def run_fake(self, screen, *, trial=False, timeout=300, **kwargs):
        clock = Clock()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(cw.time, "monotonic", clock.monotonic), \
                patch.object(cw.time, "sleep", clock.sleep), \
                patch.object(cw.web_stop, "blocked", return_value=None), \
                patch.object(cw.web_stop, "repeat_blocked", return_value=False), \
                patch.object(cw.web_stop, "record_failed") as self.failed, \
                patch.object(cw.web_stop, "record_success"), \
                patch.object(cw.web_stop, "human_check", return_value=datetime(2027, 1, 3, 14, 24, tzinfo=ZoneInfo("Asia/Seoul"))), \
                patch.object(cw.web_stop, "account_stop", return_value=datetime(2027, 1, 3, 14, 24, tzinfo=ZoneInfo("Asia/Seoul"))):
            out = str(Path(tmp) / "answer.md")
            try:
                result = cw.run_ask("Profile 1", "두 줄\n질문입니다", out, timeout=timeout, trial=trial, native=screen, **kwargs)
                return result, Path(out).read_text(encoding="utf-8") if Path(out).exists() else ""
            except cw.ClaudeWebError as exc:
                return str(exc), Path(out).read_text(encoding="utf-8") if Path(out).exists() else ""

    def test_current_model_reads_label_without_opening_menu(self):
        native = SimpleNamespace(model_label=lambda hwnd: "모델: Sonnet · 노력: 높음")
        self.assertEqual(cw.Native.current_model(native, 1), "모델: Sonnet · 노력: 높음")

    def test_without_think_keeps_window_setting(self):
        screen = FakeScreen(model="모델: Sonnet · 노력: 높음", can_select_max=True)
        result, saved = self.run_fake(screen)
        self.assertEqual(screen.sent, 1)
        self.assertEqual(screen.model, "모델: Sonnet · 노력: 높음")
        self.assertIn("노력: 높음", saved)

    def test_cli_passes_think_and_project_only_when_written(self):
        seen = []
        def fake_run(*args, **kwargs):
            seen.append((args, kwargs))
            return ""
        with tempfile.TemporaryDirectory() as tmp, patch.object(cw, "run_ask", fake_run), \
                patch("builtins.print"):
            prompt = Path(tmp) / "q.md"
            prompt.write_text("질문", encoding="utf-8")
            base = ["ask", "--profile", "Profile 1", "--prompt-file", str(prompt), "--out", "a.md"]
            cw.main(base)
            cw.main(base + ["--think", "max", "--project", PROJECT_ID])
        self.assertIsNone(seen[0][0][3])
        self.assertIsNone(seen[0][1]["project"])
        self.assertEqual(seen[1][0][3], "max")
        self.assertEqual(seen[1][1]["project"], PROJECT_ID)

    def test_pause_without_stop_button_is_not_the_end(self):
        """조사 중간: 멈춤 단추 없이 글이 30초 그대로였다가 이어진다."""
        screen = TimelineScreen([(30, "조사를 시작합니다", False), (10, "찾는 중", True), (None, "최종 보고", False)])
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)
        self.assertNotIn("아직 끝나지 않음", saved)

    def test_stop_button_coming_back_restarts_the_quiet_wait(self):
        """잠깐 단추가 안 보였다가(두 번 읽기) 다시 나타나면, 앞에 센 것은 버린다."""
        screen = TimelineScreen([(2, "중간 글", False), (100, "중간 글", True), (3, "중간 글", False),
                                 (20, "중간 글", True), (None, "최종 보고", False)])
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)

    def test_unfinished_answer_is_reported_and_saved_as_partial(self):
        screen = FakeScreen(answer="중간 글", response_busy=True)
        result, saved = self.run_fake(screen, timeout=100)
        self.assertIn("아직 끝나지 않음", result)
        self.assertIn("https://claude.ai/chat/new-id", result)
        self.assertIn("다시 보내지 마세요", result)
        self.assertTrue(saved.startswith("미완성\n아직 끝나지 않음 — 아래는 중간 글입니다\n"))
        self.assertIn("중간 글", saved)
        self.assertEqual(screen.sent, 1)

    def test_quiet_shorter_than_settle_at_timeout_is_unfinished(self):
        screen = FakeScreen(answer="중간 글")
        result, saved = self.run_fake(screen, timeout=20)
        self.assertIn("아직 끝나지 않음", result)
        self.assertIn("아래는 중간 글입니다", saved)

    def test_project_opens_project_page_and_sends_there(self):
        for value in (PROJECT_ID, PROJECT_URL, PROJECT_URL + "/"):
            screen = ProjectScreen()
            result, saved = self.run_fake(screen, project=value)
            self.assertEqual(screen.launched_url, PROJECT_URL)
            self.assertEqual(screen.sent, 1, result)
            self.assertIn("https://claude.ai/chat/new-id", saved)

    def test_project_page_without_scheme_and_slow_chat_address(self):
        screen = ProjectScreen(shown="claude.ai/project/" + PROJECT_ID, chat_delay=3)
        result, saved = self.run_fake(screen, project=PROJECT_ID)
        self.assertEqual(screen.sent, 1)
        self.assertIn("claude.ai/chat/new-id", saved)

    def test_project_not_reached_stops_before_send(self):
        for shown in ("https://claude.ai/new", "https://claude.ai/projects",
                      "https://claude.ai/project/99999999-9999-9999-9999-999999999999"):
            screen = ProjectScreen(shown=shown)
            result, _ = self.run_fake(screen, project=PROJECT_ID)
            self.assertIn("프로젝트 화면", result)
            self.assertEqual(screen.sent, 0)
            self.assertEqual(screen.box.text, "")

    def test_project_left_while_inserting_stops_before_send(self):
        screen = ProjectScreen()
        original = screen.set_value

        def set_then_leave(box, text):
            original(box, text)
            screen.url = "https://claude.ai/new"

        screen.set_value = set_then_leave
        result, _ = self.run_fake(screen, project=PROJECT_ID)
        self.assertIn("프로젝트 화면", result)
        self.assertEqual(screen.sent, 0)

    def test_project_name_is_refused_before_opening_a_window(self):
        screen = ProjectScreen()
        result, _ = self.run_fake(screen, project="깃허브")
        self.assertIn("프로젝트 주소", result)
        self.assertFalse(hasattr(screen, "launched_url"))

    def assert_maybe_sent(self, result):
        self.assertIn("다시 보내지 마세요", result)
        self.failed.assert_called_once_with("claude", "두 줄\n질문입니다")

    def test_error_returning_to_front_after_press_is_recorded(self):
        screen = FakeScreen()
        press = screen.click_send

        def press_then_fail(hwnd, on_press=lambda: None):
            press(hwnd, on_press)
            raise cw.ClaudeWebError("앞 창으로 돌아오지 못했습니다.")

        screen.click_send = press_then_fail
        result, _ = self.run_fake(screen)
        self.assertIn("앞 창으로 돌아오지 못했습니다", result)
        self.assert_maybe_sent(result)
        self.assertEqual(screen.sent, 1)

    def test_any_error_after_press_is_recorded(self):
        screen = FakeScreen()
        value = screen.value

        def gone_after_send(box):
            if screen.sent:
                raise RuntimeError("COMError")
            return value(box)

        screen.value = gone_after_send
        result, _ = self.run_fake(screen)
        self.assertIn("COMError", result)
        self.assert_maybe_sent(result)

    def test_error_before_press_is_not_recorded(self):
        screen = FakeScreen()

        def no_button(hwnd, on_press=lambda: None):
            raise cw.ClaudeWebError("보내기 단추를 찾지 못했습니다. 질문은 칸에 남아 있습니다.")

        screen.click_send = no_button
        result, _ = self.run_fake(screen)
        self.assertNotIn("다시 보내지 마세요", result)
        self.failed.assert_not_called()

    def test_click_send_marks_just_before_invoke(self):
        order = []

        def invoke():
            order.append("누름")
            raise RuntimeError("COMError")

        button = SimpleNamespace(Name="메시지 보내기", IsEnabled=True,
                                 GetInvokePattern=lambda: SimpleNamespace(Invoke=invoke))
        native = SimpleNamespace(read_retry=lambda hwnd, kinds: [button],
                                 foreground_action=lambda hwnd, action: action())
        with self.assertRaises(RuntimeError):
            cw.Native.click_send(native, 1, lambda: order.append("보냈을 수 있음"))
        self.assertEqual(order, ["보냈을 수 있음", "누름"])

    def test_streaming_article_counts_as_running(self):
        for name in ("현재 스트리밍 중인 메시지", "Streaming message"):
            screen = StreamingScreen(name)
            self.assertTrue(screen.response(1, set(), "질문")[2])
            screen.streaming_name = ""
            self.assertFalse(screen.response(1, set(), "질문")[2])
        self.assertFalse(StreamingScreen(offscreen=True).response(1, set(), "질문")[2])

    def test_streaming_without_stop_button_is_not_the_end(self):
        """멈춤 단추 없이 글이 100초 그대로여도 스트리밍 이름이 보이면 끝이 아니다."""
        screen = StreamingScreen(until=100)
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)

    def test_leftover_streaming_name_ends_after_ten_quiet_minutes(self):
        screen = NameTimeline([(None, "다 된 답", True, False)])
        result, saved = self.run_timeline(screen)
        self.assertNotIn("아직 끝나지 않음", saved)
        self.assertIn("다 된 답", saved)
        self.assertGreaterEqual(screen.clock.now - screen.began, cw.STREAMING_SETTLE_SECONDS)
        self.assertLess(screen.clock.now - screen.began, cw.STREAMING_SETTLE_SECONDS + 5)

    def test_five_minute_pause_with_streaming_name_continues(self):
        screen = NameTimeline([(300, "중간 글", True, False), (None, "최종 보고", False, False)])
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)

    def test_name_gone_still_waits_a_minute(self):
        """5분 멈춘 뒤 이름이 잠깐 사라져도 바로 끝내지 않는다."""
        screen = NameTimeline([(300, "중간 글", True, False), (30, "중간 글", False, False),
                               (None, "최종 보고", False, False)])
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)

    def test_stop_button_is_running_however_long(self):
        screen = NameTimeline([(900, "중간 글", True, True), (None, "최종 보고", False, False)])
        result, saved = self.run_timeline(screen)
        self.assertIn("최종 보고", saved)

    def run_timeline(self, screen):
        clock = Clock()
        screen.clock = clock
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(cw.time, "monotonic", clock.monotonic), \
                patch.object(cw.time, "sleep", clock.sleep), \
                patch.object(cw.web_stop, "blocked", return_value=None), \
                patch.object(cw.web_stop, "repeat_blocked", return_value=False), \
                patch.object(cw.web_stop, "record_failed"), \
                patch.object(cw.web_stop, "record_success"):
            out = Path(tmp) / "answer.md"
            result = cw.run_ask("Profile 1", "두 줄\n질문입니다", str(out), native=screen)
            return result, out.read_text(encoding="utf-8")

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
        quiet = cw.SETTLE_SECONDS
        self.assertFalse(cw.answer_complete(False, 2, quiet))
        self.assertTrue(cw.answer_complete(False, 3, quiet))
        self.assertFalse(cw.answer_complete(True, 3, quiet))
        self.assertFalse(cw.answer_complete(False, 3, quiet - 1))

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
        result, _ = self.run_fake(screen, think="max")
        self.assertIn("노력 '최대'를 확인하지 못해", result)
        self.assertEqual(screen.sent, 0)
        self.assertEqual(screen.box.text, "")

    def test_max_effort_can_be_selected_and_rechecked(self):
        screen = FakeScreen(model="모델: Sonnet · 노력: 높음", can_select_max=True)
        result, _ = self.run_fake(screen, trial=True, think="max")
        self.assertIn("시험 완료", result)
        self.assertEqual(screen.model, "모델: Sonnet · 노력: 최대")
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
