import io
import struct
import unittest
from pathlib import Path
from unittest import mock

import chatgpt_web


def _minimal_png(width: int = 12, height: int = 8) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), (240, 200, 120)).save(buf, format="PNG")
    return buf.getvalue()


def _minimal_webp(width: int = 16, height: int = 10) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), (100, 180, 220)).save(buf, format="WEBP")
    return buf.getvalue()


class ChatGPTWebPureTests(unittest.TestCase):
    def test_port_and_profile_dir(self):
        self.assertEqual(chatgpt_web.PORT, 9224)
        self.assertEqual(chatgpt_web.profile_dir().parts[-2:], ("my-skills", "chrome-chatgpt"))

    def test_login_required_detection(self):
        self.assertTrue(chatgpt_web.login_required("https://auth.openai.com/log-in", ""))
        self.assertTrue(chatgpt_web.login_required("https://accounts.google.com/v3/signin", ""))
        self.assertTrue(chatgpt_web.login_required("https://chatgpt.com/", "", has_session=False))
        self.assertTrue(chatgpt_web.login_required("https://chatgpt.com/", "", has_login_button=True))
        self.assertTrue(chatgpt_web.login_required("https://chatgpt.com/", "로그인 또는 회원가입\n무료로 회원가입"))
        self.assertFalse(chatgpt_web.login_required("https://chatgpt.com/images/", "새 이미지 설명", has_session=True))

    def test_error_classification_and_subclasses(self):
        self.assertEqual(chatgpt_web.classify_error_kind("You've reached your image limit")[0], "limit")
        self.assertEqual(chatgpt_web.classify_error_kind("이미지 생성 한도에 도달했습니다")[0], "limit")
        self.assertEqual(chatgpt_web.classify_error_kind("Please try again later")[0], "limit")
        self.assertEqual(chatgpt_web.classify_error_kind("사용하려면 로그인하세요")[0], "login")
        self.assertEqual(chatgpt_web.classify_error_kind("Unable to generate image due to content policy")[0], "failed")
        self.assertIsNone(chatgpt_web.classify_error_kind("이미지가 성공적으로 만들어졌습니다"))

        with self.assertRaises(chatgpt_web.RateLimitError):
            chatgpt_web._raise_for_text("You've reached your limit")
        with self.assertRaises(chatgpt_web.LoginRequiredError):
            chatgpt_web._raise_for_text("Please log in to continue")
        with self.assertRaises(chatgpt_web.GenerationFailedError):
            chatgpt_web._raise_for_text("Something went wrong")

    def test_resolve_out_path_and_save_png(self):
        with self.assertRaises(ValueError):
            chatgpt_web.resolve_out_path("  ")

        import tempfile

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(ValueError):
                chatgpt_web.resolve_out_path(root)

            png_target = root / "nested" / "out.png"
            saved, size, w, h = chatgpt_web.save_image_bytes(_minimal_png(20, 10), png_target)
            self.assertEqual(saved, png_target.resolve())
            self.assertTrue(saved.is_file())
            self.assertGreater(size, 0)
            self.assertEqual((w, h), (20, 10))
            self.assertEqual(saved.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

            # WebP payload saved to .png should convert to PNG automatically
            converted_target = root / "nested2" / "converted.png"
            saved2, _, w2, h2 = chatgpt_web.save_image_bytes(_minimal_webp(24, 14), converted_target)
            self.assertEqual((w2, h2), (24, 14))
            self.assertEqual(saved2.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            fmt, pw, ph = chatgpt_web.inspect_image_bytes(saved2.read_bytes())
            self.assertEqual((fmt, pw, ph), ("PNG", 24, 14))

    def test_inspect_image_bytes_rejects_invalid(self):
        with self.assertRaises(chatgpt_web.GenerationFailedError):
            chatgpt_web.inspect_image_bytes(b"")
        with self.assertRaises(chatgpt_web.GenerationFailedError):
            chatgpt_web.inspect_image_bytes(b"<html>not an image</html>" * 5)
        # Valid IHDR dimensions
        bad_ihdr = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 0, 10) + b"\x08\x02\x00\x00\x00"
        with self.assertRaises(chatgpt_web.GenerationFailedError):
            chatgpt_web.inspect_image_bytes(bad_ihdr)

    def test_chrome_env_restores_real_home(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            real_home = Path(td) / "realuser"
            real_home.mkdir()
            env = {
                "HOMEDRIVE": real_home.drive,
                "HOMEPATH": str(real_home)[len(real_home.drive):],
                "USERPROFILE": str(Path(td) / "fake_agy_home"),
                "HOME": str(Path(td) / "fake_agy_home"),
                "LOCALAPPDATA": str(real_home / "AppData" / "Local"),
            }
            fixed = chatgpt_web._chrome_env(env)
            self.assertEqual(Path(fixed["USERPROFILE"]), real_home)
            self.assertEqual(Path(fixed["HOME"]), real_home)

    def test_generate_image_rejects_empty_prompt(self):
        with self.assertRaises(ValueError):
            chatgpt_web.generate_image("  \n ", "out.png")

    def test_cli_exit_codes_for_errors(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            pfile = Path(td) / "p.txt"
            pfile.write_text("사과 그림", encoding="utf-8")
            with mock.patch.object(chatgpt_web, "generate_image", side_effect=chatgpt_web.RateLimitError("한도")):
                rc = chatgpt_web.main(["image", "--prompt-file", str(pfile), "--out", str(Path(td) / "a.png")])
                self.assertEqual(rc, 4)
            with mock.patch.object(chatgpt_web, "generate_image", side_effect=chatgpt_web.LoginRequiredError("로그인 필요")):
                rc = chatgpt_web.main(["image", "--prompt-file", str(pfile), "--out", str(Path(td) / "a.png")])
                self.assertEqual(rc, 3)
            with mock.patch.object(chatgpt_web, "generate_image", side_effect=chatgpt_web.GenerationFailedError("생성 실패")):
                rc = chatgpt_web.main(["image", "--prompt-file", str(pfile), "--out", str(Path(td) / "a.png")])
                self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
