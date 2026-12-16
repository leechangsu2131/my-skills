import unittest

from gemini_web import classify_error, extract_csv_response, login_required, make_web_prompt


class GeminiWebPureTests(unittest.TestCase):
    def test_prompt_changes_file_instruction_and_keeps_rest(self):
        result = make_web_prompt("파일을 열어 보라.\n문항을 판독하라.")
        self.assertEqual(result, "붙인 그림만 판독하라. 다른 파일을 열거나 만들지 마라.\n문항을 판독하라.\n")

    def test_prompt_rejects_empty(self):
        with self.assertRaises(ValueError):
            make_web_prompt(" \n")

    def test_csv_fence_removed_without_flattening(self):
        self.assertEqual(extract_csv_response("```csv\na,b\n1,2\n```"), "a,b\n1,2")

    def test_unfenced_response_preserved(self):
        self.assertEqual(extract_csv_response("a,b\r\n1,2"), "a,b\n1,2")

    def test_known_error_screens(self):
        self.assertIn("로그인", classify_error("Please sign in to continue"))
        self.assertIn("한도", classify_error("You've reached your limit"))
        self.assertIn("거부", classify_error("Failed to upload file"))
        self.assertIsNone(classify_error("응답이 완료되었습니다"))

    def test_login_screen_is_detected_before_composer_lookup(self):
        self.assertTrue(login_required("https://accounts.google.com/", ""))
        self.assertTrue(login_required("https://gemini.google.com/app", "로그인하여 계속"))
        self.assertFalse(login_required("https://gemini.google.com/app", "응답이 완료되었습니다"))


if __name__ == "__main__":
    unittest.main()
