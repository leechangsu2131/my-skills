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

    def test_limit_detection_korean_english_and_prompt_false_positive_guard(self):
        ko = "이미지 0장을 더 생성할 수 있습니다.\n사용량이 재설정되는 오후 2:58까지 기다리거나 업그레이드해 더 많이 생성하세요."
        kind_ko, msg_ko = chatgpt_web.classify_error_kind(ko)
        self.assertEqual(kind_ko, "limit")
        self.assertIn("오후 2:58", msg_ko)

        en = "You can generate 0 more images.\nLimit resets at 2:58 PM or upgrade to generate more."
        kind_en, msg_en = chatgpt_web.classify_error_kind(en)
        self.assertEqual(kind_en, "limit")
        self.assertIn("2:58 PM", msg_en)

        # 넓은 단어(limit, 한도)가 지시문·본문에 들어 있어도 오판하지 않는다
        self.assertIsNone(chatgpt_web.classify_error_kind("속도 limit 표지판과 카드 한도 설명 일러스트"))
        # 지시문 원문에 포함된 문구는 대화 본문 검사에서 제외한다
        chatgpt_web.check_page_errors(
            "",
            assistant_text="지시문 확인: You've reached your limit 스타일로 그려 드립니다.",
            prompt="You've reached your limit 스타일로 그려 드립니다.",
        )
        with self.assertRaises(chatgpt_web.RateLimitError) as ctx:
            chatgpt_web.check_page_errors(ko, prompt="속도 limit 표지판")
        self.assertIn("오후 2:58", str(ctx.exception))
        self.assertIn("오후 2:58", ctx.exception.raw_text)

    def test_conversation_start_and_short_timeout(self):
        self.assertFalse(chatgpt_web.is_conversation_started("https://chatgpt.com/images/", 0, 0, False))
        self.assertTrue(chatgpt_web.is_conversation_started("https://chatgpt.com/c/1234", 0, 0, False))
        self.assertTrue(chatgpt_web.is_conversation_started("https://chatgpt.com/images/", 1, 0, False))
        self.assertTrue(chatgpt_web.is_conversation_started("https://chatgpt.com/images/", 0, 0, True))
        self.assertIn("원인 문구", chatgpt_web.start_timeout_message("원인 문구", True))

        class FakeTab:
            def __init__(self, states):
                self.states = list(states)
                self.ws = mock.MagicMock()

            def call(self, method, params=None):
                return {"data": ""}

            def js(self, expr, **kwargs):
                if "turnsCount" in expr:
                    return self.states.pop(0) if self.states else {
                        "url": "https://chatgpt.com/images/",
                        "busy": False,
                        "assistantText": "",
                        "noticeText": "",
                        "userTurnsCount": 0,
                        "turnsCount": 0,
                        "composerHasText": True,
                        "best": None,
                    }
                if expr.strip() == "location.href":
                    return "https://chatgpt.com/images/"
                if "document.readyState" in expr:
                    return "complete"
                if "/api/auth/session" in expr:
                    return {"ok": True, "email": "yi2131@nate.com", "hasToken": True}
                if "로그인|Log in" in expr:
                    return False
                if "createTreeWalker" in expr:
                    return ""
                if "querySelectorAll('#prompt-textarea" in expr and "focus()" not in expr:
                    return True
                if "querySelectorAll('img')" in expr:
                    return []
                if "el.focus()" in expr:
                    return True
                if "send-button" in expr:
                    return True
                return ""

        fake_tab = FakeTab([])
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = b'{"id":"t1","webSocketDebuggerUrl":"ws://127.0.0.1:9224/x"}'

        with (
            mock.patch.object(chatgpt_web, "start_chrome", return_value=False),
            mock.patch.object(chatgpt_web.urllib.request, "urlopen", return_value=fake_resp),
            mock.patch.object(chatgpt_web, "CDP", return_value=fake_tab),
            mock.patch.object(chatgpt_web, "START_TIMEOUT", 0.05),
            mock.patch.object(chatgpt_web.time, "sleep"),
            mock.patch.object(chatgpt_web, "_save_debug", return_value=None),
        ):
            with self.assertRaises(chatgpt_web.GenerationFailedError) as ctx:
                chatgpt_web.generate_image("사과 그림", Path("out.png"), timeout=10)
            self.assertIn("대화가 시작되지 않았습니다", str(ctx.exception))

        # 한도 안내 문구가 입력칸 둘레에 있으면 보내기 전 즉시 RateLimitError(코드 4)
        class LimitTab(FakeTab):
            def js(self, expr, **kwargs):
                if "createTreeWalker" in expr and "turnsCount" not in expr:
                    return "이미지 0장을 더 생성할 수 있습니다. 사용량이 재설정되는 오후 2:58까지 기다리거나 업그레이드해 더 많이 생성하세요."
                return super().js(expr, **kwargs)

        with (
            mock.patch.object(chatgpt_web, "start_chrome", return_value=False),
            mock.patch.object(chatgpt_web.urllib.request, "urlopen", return_value=fake_resp),
            mock.patch.object(chatgpt_web, "CDP", return_value=LimitTab([])),
            mock.patch.object(chatgpt_web, "_save_debug", return_value=None),
        ):
            with self.assertRaises(chatgpt_web.RateLimitError) as ctx:
                chatgpt_web.generate_image("사과 그림", Path("out.png"), timeout=10)
            self.assertEqual(ctx.exception.exit_code, 4)
            self.assertIn("오후 2:58", str(ctx.exception))

    def test_select_generated_image_excludes_gallery_sidebar_and_requires_chat_url(self):
        cands = [
            # 꽃과 벌 견본 그림처럼 assistant 밖의 /images 인기 모음 그림
            {"src": "https://cdn.example/flower.png", "w": 1024, "h": 737, "inAssistant": False, "inExcluded": False},
            # 사이드바/제외 영역
            {"src": "https://cdn.example/side.png", "w": 1024, "h": 1024, "inAssistant": True, "inExcluded": True},
            # 보내기 전 기준선에 있던 그림
            {"src": "https://cdn.example/base.png", "w": 1024, "h": 1024, "inAssistant": True, "inExcluded": False},
            # 너무 작은 아이콘
            {"src": "https://cdn.example/small.png", "w": 128, "h": 128, "inAssistant": True, "inExcluded": False},
            # 정상 생성 그림
            {"src": "https://cdn.example/gen.png", "w": 1024, "h": 1024, "inAssistant": True, "inExcluded": False},
        ]
        # 대화 주소(/c/...)로 바뀌기 전이면 어떤 그림도 고르지 않는다
        self.assertIsNone(
            chatgpt_web.select_generated_image(
                cands,
                url="https://chatgpt.com/images/",
                baseline_srcs={"https://cdn.example/base.png"},
            )
        )
        picked = chatgpt_web.select_generated_image(
            cands,
            url="https://chatgpt.com/c/69412345-abcd",
            baseline_srcs={"https://cdn.example/base.png"},
        )
        self.assertIsNotNone(picked)
        self.assertEqual(picked["src"], "https://cdn.example/gen.png")

    def test_validate_downloaded_image_rejects_small_and_duplicates(self):
        import tempfile
        from PIL import Image

        # 512x512 비압축 패턴 이미지(>10KB) 생성
        img = Image.new("RGB", (512, 512))
        px = img.load()
        for y in range(512):
            for x in range(512):
                px[x, y] = ((x * 7 + y * 13) % 256, (x * 3 ^ y * 11) % 256, (x + y * 5) % 256)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        valid_png = buf.getvalue()
        self.assertGreaterEqual(len(valid_png), chatgpt_web.MIN_GENERATED_BYTES)

        with tempfile.TemporaryDirectory() as td:
            hist = Path(td) / "history.json"
            # 너무 작은 바이트
            with self.assertRaises(chatgpt_web.GenerationFailedError):
                chatgpt_web.validate_downloaded_image(_minimal_png(512, 512), "https://cdn.example/1.png", history_path=hist)

            # 정상 이미지 검증 후 기록
            fmt, w, h, digest = chatgpt_web.validate_downloaded_image(
                valid_png, "https://cdn.example/1.png", history_path=hist
            )
            self.assertEqual((fmt, w, h), ("PNG", 512, 512))
            chatgpt_web._record_image_history("https://cdn.example/1.png", digest, history_path=hist)

            # 같은 주소 재사용 거부
            other_buf = io.BytesIO()
            Image.new("RGB", (512, 512), (10, 20, 30)).save(other_buf, format="PNG")
            other_big = valid_png[:-4] + b"\x00\x00\x00\x00"  # 주소 중복 확인용
            with self.assertRaises(chatgpt_web.GenerationFailedError):
                chatgpt_web.validate_downloaded_image(other_big, "https://cdn.example/1.png", history_path=hist)

            # 주소는 달라도 같은 바이트(해시) 재사용 거부
            with self.assertRaises(chatgpt_web.GenerationFailedError):
                chatgpt_web.validate_downloaded_image(valid_png, "https://cdn.example/2.png", history_path=hist)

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
