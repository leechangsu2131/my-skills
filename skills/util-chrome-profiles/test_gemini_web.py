import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from gemini_web import (
    GeminiWebError,
    classify_error,
    detect_login_block,
    extract_csv_response,
    load_accounts_map,
    login_required,
    lookup_google_account,
    make_web_prompt,
    next_consent_label,
    parse_gemini_email_from_labels,
    parse_u_index_from_url,
    resolve_account_index,
    save_accounts_map,
)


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

    def test_accounts_map_roundtrip_and_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "accounts.json"
            mapping = {
                "student-a": {"email": "student-a@example.invalid", "index": "0"},
                "student-b": {"email": "student-b@example.invalid", "index": "1"},
            }
            save_accounts_map(mapping, path)
            loaded = load_accounts_map(path)
            self.assertEqual(loaded, mapping)
            self.assertEqual(resolve_account_index("0", loaded), "0")
            self.assertEqual(resolve_account_index("student-b", loaded), "1")
            self.assertEqual(resolve_account_index("student-b@example.invalid", loaded), "1")
            with self.assertRaises(GeminiWebError):
                resolve_account_index("262a199", loaded)

    def test_lookup_google_account_by_prefix_and_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "google.env"
            env_path.write_text(
                "GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=시험계정\n"
                "GOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=school-test@example.invalid\n"
                "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=secret-value\n",
                encoding="utf-8",
            )
            self.assertEqual(lookup_google_account("school-test", env_path), ("school-test@example.invalid", "secret-value"))
            self.assertEqual(lookup_google_account("school-test@example.invalid", env_path), ("school-test@example.invalid", "secret-value"))
            with self.assertRaises(GeminiWebError):
                lookup_google_account("262a999", env_path)

    def test_lookup_google_account_collection_first_and_school_fallback(self):
        with patch("skill_env.env_values", return_value={
            "GOOGLE_1_ID": "private-test@example.invalid",
            "GOOGLE_1_PW": "fake-test-password",
            "GOOGLE_2_ID": "unused@example.invalid",
            "GOOGLE_2_PW": "unused-test-password",
        }):
            self.assertEqual(lookup_google_account("1"), ("private-test@example.invalid", "fake-test-password"))
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "google.env"
            env_path.write_text(
                "GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학교시험\n"
                "GOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=school-test@example.invalid\n"
                "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=fake-school-password\n",
                encoding="utf-8",
            )
            self.assertEqual(lookup_google_account("학교시험", env_path), ("school-test@example.invalid", "fake-school-password"))

    def test_detect_login_block(self):
        self.assertIn("CAPTCHA", detect_login_block("https://accounts.google.com/", "보안 문자를 입력하세요"))
        self.assertIn("본인 확인", detect_login_block("https://accounts.google.com/", "전화번호로 본인임을 인증하세요"))
        self.assertIn("비밀번호", detect_login_block("https://accounts.google.com/", "잘못된 비밀번호입니다"))
        self.assertIsNone(detect_login_block("https://accounts.google.com/", "이메일 또는 휴대전화"))

    def test_parse_email_and_u_index_and_consent(self):
        self.assertEqual(
            parse_gemini_email_from_labels(["Google 계정: student-a\n(student-a@example.invalid)"]),
            "student-a@example.invalid",
        )
        self.assertEqual(parse_u_index_from_url("https://gemini.google.com/u/2/app"), "2")
        self.assertIsNone(parse_u_index_from_url("https://gemini.google.com/app"))
        self.assertEqual(next_consent_label("https://gemini.google.com/u/1/", ["Gemini와 채팅하기", "도움말"]), "Gemini와 채팅하기")
        self.assertEqual(next_consent_label("https://gemini.google.com/u/1/", ["Gemini와 채팅하기", "Gemini 사용", "나중에"]), "Gemini 사용")
        self.assertEqual(next_consent_label("https://gemini.google.com/u/1/", ["Gemini와 채팅하기", "Gemini 사용", "확인"]), "확인")
        self.assertIsNone(next_consent_label("https://accounts.google.com/", ["확인"]))


if __name__ == "__main__":
    unittest.main()
