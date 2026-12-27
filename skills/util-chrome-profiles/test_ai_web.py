import unittest
from unittest import mock

import ai_web
import gemini_web as g


class FakeTab:
    def __init__(self, url="https://accounts.google.com/v3/signin/challenge/pwd", body="", email="school-test@example.invalid"):
        self.url, self.body, self.email = url, body, email
        self.password = ""
        self.inserts = []

    def js(self, expression, **kwargs):
        if expression == "location.href":
            return self.url
        if "document.body?.innerText" in expression:
            return self.body
        if "?.value" in expression and "Passwd" in expression:
            return self.password
        if "input[name=\"Passwd\"]" in expression or "input[name=Passwd]" in expression:
            return True
        if "#identifierId" in expression:
            return False
        if "data-identifier" in expression:
            return self.email
        if "value.length" in expression:
            return len(self.password)
        return False

    def call(self, method, params=None):
        if method == "Input.insertText":
            self.inserts.append(params["text"])
            self.password = params["text"]


class DeepSeekTab:
    def __init__(self, clears, icon="ARROW"):
        self.clears, self.icon, self.keys, self.value = clears, icon, [], "질문"

    def js(self, expression, **kwargs):
        if expression == ai_web.DEEPSEEK_SEND_ICON:
            return self.icon
        if "selector:" in expression:
            return {"selector": "textarea", "value": self.value}
        return None

    def call(self, method, params=None):
        self.keys.append(params["type"])
        if self.clears:
            self.value = ""


class AIWebTests(unittest.TestCase):
    def test_site_controls_read_exact_pressed_state(self):
        self.assertTrue(ai_web.reasoning_enabled({"t": "Think", "s": "true"}))
        self.assertFalse(ai_web.reasoning_enabled({"t": "Think", "s": "false"}))
        self.assertFalse(ai_web.reasoning_needs_click({"t": "Think", "s": "true"}))
        self.assertTrue(ai_web.reasoning_needs_click({"t": "Think", "s": "false"}))

    def test_wrong_account_is_blocked(self):
        with mock.patch.object(ai_web, "account_matches", return_value=False):
            with self.assertRaisesRegex(g.GeminiWebError, "보내지 않았습니다"):
                ai_web.require_account(object(), "chatgpt")

    def test_transient_thinking_text_is_not_complete_answer(self):
        self.assertFalse(ai_web.answer_complete(True, True, 20))
        self.assertFalse(ai_web.answer_complete(False, True, 2.9))

    def test_limit_and_one_line_difficulty_are_errors(self):
        self.assertEqual(ai_web.response_error("", "You've reached your usage limit.", "질문"), "You've reached your usage limit.")
        self.assertEqual(ai_web.response_error("요청을 처리하는 데 어려움이 있습니다", "", "질문"), "요청을 처리하는 데 어려움이 있습니다")

    def test_unavailable_mode_is_written_honestly(self):
        self.assertEqual(ai_web.response_error("정상 답", "", "질문"), None)

    def test_prompt_comparison_ignores_line_endings_and_blank_lines(self):
        prompt = "표 한 줄\n" + ("가" * 4000) + "\n\n"
        self.assertTrue(ai_web.prompt_matches(prompt.replace("\n", "\r\n"), prompt))
        self.assertTrue(ai_web.prompt_matches(prompt.rstrip(), prompt))

    def test_chatgpt_answer_fallback_survives_sidebar_changes(self):
        body = "최근 대화 제목이 바뀜\n내가 한 말:\n질문\nChatGPT 답변:\n| 답 |\n최신 응답"
        self.assertEqual(ai_web.body_answer(body, "옛 사이드바", "질문"), "| 답 |")

    def test_login_route_over_ten_seconds_is_detected(self):
        since, expired = ai_web.login_wait_state("https://chat.deepseek.com/sign_in", None, 100)
        self.assertEqual(since, 100)
        self.assertFalse(expired)
        self.assertEqual(ai_web.login_wait_state("https://chat.deepseek.com/sign_in", since, 110), (100, False))
        self.assertEqual(ai_web.login_wait_state("https://chat.deepseek.com/sign_in", since, 110.1), (100, True))

    def test_brief_login_route_resets_and_keeps_waiting(self):
        since, expired = ai_web.login_wait_state("https://chat.deepseek.com/login", None, 100)
        self.assertFalse(expired)
        self.assertEqual(ai_web.login_wait_state("https://chat.deepseek.com/chat/s/abc", since, 104), (None, False))
        self.assertEqual(ai_web.login_wait_state("https://chat.deepseek.com/auth/", None, 105), (105, False))

    def test_login_words_in_answer_do_not_trigger_route_check(self):
        answer = "로그인 문제를 해결하려면 로그인 버튼을 누르세요."
        self.assertIsNone(ai_web.login_path("https://chat.deepseek.com/chat/s/abc"))
        self.assertEqual(ai_web.response_timeout("https://chat.deepseek.com/chat/s/abc", answer), f"마지막 경로: /chat/s/… · 답 글자 수: {len(answer)}")

    def test_response_timeout_reports_only_path_and_answer_length(self):
        detail = ai_web.response_timeout("https://chat.deepseek.com/sign_in?conversation_id=secret", "답 로그인")
        self.assertEqual(detail, "마지막 경로: /sign_in · 답 글자 수: 5")
        self.assertNotIn("secret", detail)

    def test_long_prompt_changed_by_screen_still_finds_answer(self):
        body = "새 사이드바\n내가 한 말:\n물음\n첫째\nChatGPT 답변:\n긴 답\n최신 응답\nThink"
        self.assertEqual(ai_web.body_answer(body, "옛 사이드바", "# 물음\n\n- 첫째"), "긴 답")
        self.assertEqual(ai_web.body_answer("새 사이드바\n내가 한 말:\n물음", "옛 사이드바", "# 물음"), "")

    def test_two_step_waits_instead_of_becoming_failure(self):
        self.assertTrue(ai_web.is_two_step("https://accounts.google.com/challenge/dp", "휴대전화에서 예를 누르세요"))
        self.assertEqual(ai_web.google_step(FakeTab("https://accounts.google.com/challenge/dp", "휴대전화에서 예를 누르세요"), "school-test@example.invalid", "unused", set()), "휴대전화 확인 기다림")

    def test_password_is_entered_once(self):
        tab, done = FakeTab(body="school-test@example.invalid"), set()
        self.assertEqual(ai_web.google_step(tab, tab.email, "fake-test-password", done), "비밀번호 넣음")
        self.assertEqual(ai_web.google_step(tab, tab.email, "fake-test-password", done), "비밀번호 화면")
        self.assertEqual(tab.inserts, ["fake-test-password"])

    def test_different_account_password_screen_is_not_filled(self):
        tab = FakeTab(body="other-test@example.invalid", email="other-test@example.invalid")
        with self.assertRaisesRegex(g.GeminiWebError, "계정이 다릅니다"):
            ai_web.google_step(tab, "school-test@example.invalid", "fake-test-password", set())
        self.assertEqual(tab.inserts, [])

    def test_captcha_stops(self):
        tab = FakeTab(url="https://accounts.google.com/signin/v2/challenge/recaptcha", body="보안 문자를 입력하세요")
        with self.assertRaisesRegex(g.GeminiWebError, "CAPTCHA"):
            ai_web.google_step(tab, "school-test@example.invalid", "unused", set())

    def test_prompt_must_match_before_send(self):
        self.assertTrue(ai_web.prompt_matches("질문\n표", "질문\n표"))
        self.assertTrue(ai_web.prompt_matches("질문\n표", "질문\n표\n"))
        self.assertFalse(ai_web.prompt_matches("질문 표", "질문\n표"))

    def test_answer_completion_requires_idle_stability(self):
        self.assertFalse(ai_web.answer_complete(True, True, 8))
        self.assertFalse(ai_web.answer_complete(False, True, 2.9))
        self.assertTrue(ai_web.answer_complete(False, True, 3))
        self.assertFalse(ai_web.answer_complete(False, False, 8))

    def test_limit_message_is_preserved(self):
        line = "You've reached your usage limit. Try again later."
        self.assertEqual(ai_web.limit_text("안내\n" + line + "\n다른 글"), line)
        self.assertIsNone(ai_web.limit_text("성장의 한도는?\n전력의 한도가 온다", "성장의 한도는?", "전력의 한도가 온다"))

    def test_answer_removes_site_heading_and_keeps_table(self):
        self.assertEqual(ai_web.clean_answer("Grok\n\n| 1+1 | 2 |", "grok"), "| 1+1 | 2 |")

    def test_deepseek_send_waits_until_box_is_empty(self):
        tab = DeepSeekTab(clears=True)
        self.assertEqual(ai_web.send_deepseek(tab), "ARROW")
        self.assertEqual(tab.keys, ["keyDown", "keyUp"])

    def test_deepseek_send_stops_when_button_is_missing(self):
        tab = DeepSeekTab(clears=True, icon="")
        with self.assertRaisesRegex(g.GeminiWebError, "보내기 단추"):
            ai_web.send_deepseek(tab)
        self.assertEqual(tab.keys, [])

    def test_deepseek_send_reports_text_left_in_box(self):
        with mock.patch.object(ai_web.time, "monotonic", side_effect=[0, 1, 11]), mock.patch.object(ai_web.time, "sleep"):
            with self.assertRaisesRegex(g.GeminiWebError, "보내지지 않았습니다"):
                ai_web.send_deepseek(DeepSeekTab(clears=False))

    def test_deepseek_answer_is_not_the_thinking_text(self):
        self.assertIn("ds-assistant-message-main-content", ai_web.DEEPSEEK_ANSWER)
        self.assertNotIn("ds-markdown", ai_web.DEEPSEEK_ANSWER)

    def test_human_check_stops_after_five_seconds_and_ignores_prompt_words(self):
        body = "질문에 넣은 verify you are human\nPlease verify you're human to continue.\n아래는 답의 일부"
        line = ai_web.deepseek_human_check_line(body, "질문에 넣은 verify you are human", "아래는 답의 일부")
        self.assertEqual(line, "Please verify you're human to continue.")
        since, ready, alert = ai_web.human_check_state(line, None, 100, False)
        self.assertEqual((since, ready, alert), (100, False, False))
        since, ready, alert = ai_web.human_check_state(line, since, 104.9, False)
        self.assertFalse(ready)
        self.assertFalse(alert)
        since, ready, alert = ai_web.human_check_state(line, since, 105, False)
        self.assertTrue(ready)
        self.assertTrue(alert)
        self.assertEqual(ai_web.human_check_state("", since, 116, True), (None, False, False))

    def test_screen_stop_ignores_same_words_inside_question_or_answer(self):
        phrase = "Please verify you're human to continue."
        self.assertIsNone(ai_web.screen_stop_line(phrase, phrase, ""))
        self.assertIsNone(ai_web.screen_stop_line(phrase, "", phrase))
        self.assertEqual(ai_web.screen_stop_line("toast\n" + phrase, "질문", "답"), ("human", phrase))

    def test_suspension_notice_is_classified_from_screen(self):
        notice = "Due to violation of user policies, your account has been suspended until 2027-01-03 14:24."
        self.assertEqual(ai_web.screen_stop_line(notice, "질문", "답"), ("suspended", notice))

    def test_active_stop_prevents_opening_ask_and_login_windows(self):
        with mock.patch.object(ai_web.web_stop, "blocked", return_value="deepseek stop"), \
                mock.patch.object(ai_web, "open_background") as opened:
            with self.assertRaisesRegex(g.GeminiWebError, "deepseek stop"):
                ai_web.ask("deepseek", "질문", "unused.md")
            with self.assertRaisesRegex(g.GeminiWebError, "deepseek stop"):
                ai_web.ask("deepseek", "질문", "unused.md", again=True)
            with self.assertRaisesRegex(g.GeminiWebError, "deepseek stop"):
                ai_web.login("deepseek")
        opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
