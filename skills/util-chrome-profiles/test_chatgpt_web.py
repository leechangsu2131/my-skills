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

        # 보낸 뒤 대화가 안 생기고 noticeText 가 비어 있어도 화면 본문 한도 글로 코드 4
        class BodyFallbackLimitTab(FakeTab):
            def js(self, expr, **kwargs):
                if "cloneNode(true)" in expr:
                    return "이미지 0장을 더 생성할 수 있습니다. 사용량이 재설정되는 오후 3:10까지 기다리거나 업그레이드해 더 많이 생성하세요."
                return super().js(expr, **kwargs)

        with (
            mock.patch.object(chatgpt_web, "start_chrome", return_value=False),
            mock.patch.object(chatgpt_web.urllib.request, "urlopen", return_value=fake_resp),
            mock.patch.object(chatgpt_web, "CDP", return_value=BodyFallbackLimitTab([])),
            mock.patch.object(chatgpt_web, "START_TIMEOUT", 0.05),
            mock.patch.object(chatgpt_web.time, "sleep"),
            mock.patch.object(chatgpt_web, "_save_debug", return_value=None),
        ):
            with self.assertRaises(chatgpt_web.RateLimitError) as ctx:
                chatgpt_web.generate_image("사과 그림", Path("out.png"), timeout=10)
            self.assertEqual(ctx.exception.exit_code, 4)
            self.assertIn("오후 3:10", str(ctx.exception))

        # 10겹 이상 감싼 입력칸 바깥 한도 글도 _COLLECT_NOTICE_JS 가 읽도록 조상 순회를 포함한다
        self.assertIn("cur.parentElement", chatgpt_web._COLLECT_NOTICE_JS)
        self.assertIn("seenNodes", chatgpt_web._COLLECT_NOTICE_JS)

    def test_select_generated_image_excludes_gallery_sidebar_and_requires_chat_url(self):
        cands = [
            # 꽃과 벌 견본 그림처럼 assistant 밖의 /images 인기 모음 그림
            {"src": "https://persistent.oaistatic.com/images-app/promptworks/2026-10-16/flower.png", "w": 1024, "h": 737, "inAssistant": False, "inExcluded": False},
            # 설령 inAssistant로 오인돼도 promptworks 견본 주소는 제외
            {"src": "https://persistent.oaistatic.com/images-app/promptworks/2026-10-16/flower2.png", "w": 1024, "h": 737, "inAssistant": True, "inExcluded": False},
            # 사이드바/제외 영역
            {"src": "https://cdn.example/side.png", "w": 1024, "h": 1024, "inAssistant": True, "inExcluded": True},
            # 보내기 전 기준선에 있던 그림
            {"src": "https://cdn.example/base.png", "w": 1024, "h": 1024, "inAssistant": True, "inExcluded": False},
            # 너무 작은 아이콘
            {"src": "https://cdn.example/small.png", "w": 128, "h": 128, "inAssistant": True, "inExcluded": False},
            # 정상 생성 그림 (generated-image-preview / assistant)
            {"src": "blob:https://chatgpt.com/99bd1027-044b-41c7-8e83-32151b5e5ed2", "alt": "생성된 이미지 1", "w": 1733, "h": 908, "inAssistant": True, "inExcluded": False},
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
        self.assertEqual(picked["src"], "blob:https://chatgpt.com/99bd1027-044b-41c7-8e83-32151b5e5ed2")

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

    def test_read_only_history_failures_keep_download_and_quota_flow_running(self):
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buf, format="PNG")
        old_min_bytes, old_min_dim = chatgpt_web.MIN_GENERATED_BYTES, chatgpt_web.MIN_GENERATED_DIM
        chatgpt_web.MIN_GENERATED_BYTES, chatgpt_web.MIN_GENERATED_DIM = 1, 1
        try:
            with mock.patch.object(chatgpt_web.shared_json, "read", side_effect=PermissionError("locked")):
                result = chatgpt_web.validate_downloaded_image(buf.getvalue(), "", history_path=Path("unreadable.json"))
                self.assertEqual(result[0:3], ("PNG", 8, 8))
                self.assertIsNone(chatgpt_web.quota_reset_for("a@example.com", quota_path=Path("unreadable.json")))
        finally:
            chatgpt_web.MIN_GENERATED_BYTES, chatgpt_web.MIN_GENERATED_DIM = old_min_bytes, old_min_dim

    def test_account_order_skipping_and_quota_persistence(self):
        import json
        import tempfile
        from datetime import datetime, timedelta, timezone

        tz = timezone(timedelta(hours=9))
        now = datetime(2026, 12, 16, 15, 10, tzinfo=tz)

        # 한국어/영어 시각 파싱: 15:10 기준 "오후 2:58" 은 다음 날 14:58
        dt_ko = chatgpt_web.parse_reset_time("사용량이 재설정되는 오후 2:58까지", now=now)
        self.assertEqual(dt_ko, datetime(2026, 12, 17, 14, 58, tzinfo=tz))
        dt_same = chatgpt_web.parse_reset_time(
            "Limit resets at 4:15 PM",
            now=datetime(2026, 12, 16, 10, 0, tzinfo=tz),
        )
        self.assertEqual(dt_same, datetime(2026, 12, 16, 16, 15, tzinfo=tz))

        self.assertTrue(chatgpt_web.account_matches("yi2131@nate.com", "yi2131"))
        self.assertFalse(chatgpt_web.account_matches("yi2131@nate.com", "lee2131m"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            quota_path = root / "chatgpt-quota.json"
            # a@x.com 은 아직 재설정 전이라 건너뛰어야 함
            chatgpt_web.record_account_quota(
                "a@x.com",
                "사용량이 재설정되는 오후 5:00까지",
                quota_path=quota_path,
                now=now,
            )

            login_calls = []
            gen_calls = []

            def fake_login(*, account="", **kwargs):
                login_calls.append(account)
                return f"로그인 완료: {account}"

            def fake_gen(prompt, out, timeout=600, **kwargs):
                current = login_calls[-1]
                gen_calls.append(current)
                if current == "b@x.com":
                    raise chatgpt_web.RateLimitError(
                        "ChatGPT 사용량 한도에 걸렸습니다.",
                        raw_text="사용량이 재설정되는 오후 6:30까지",
                        account="b@x.com",
                    )
                p = Path(out)
                p.write_bytes(_minimal_png())
                return p

            with (
                mock.patch.object(chatgpt_web, "login", side_effect=fake_login),
                mock.patch.object(chatgpt_web, "generate_image", side_effect=fake_gen),
            ):
                saved, used = chatgpt_web.generate_image_with_accounts(
                    "사과 그림",
                    root / "out.png",
                    ["a@x.com", "b@x.com", "c@x.com"],
                    quota_path=quota_path,
                    history_path=None,
                    now=now,
                )
                self.assertEqual(used, "c@x.com")
                self.assertTrue(saved.is_file())
                self.assertEqual(login_calls, ["b@x.com", "c@x.com"])
                self.assertEqual(gen_calls, ["b@x.com", "c@x.com"])

            saved_quota = json.loads(quota_path.read_text(encoding="utf-8"))
            self.assertIn("b@x.com", saved_quota["accounts"])
            self.assertIsNotNone(chatgpt_web.quota_reset_for("b@x.com", quota_path=quota_path, now=now))

            # 모든 계정이 대기 중이면 login 도 부르지 않고 바로 코드 4
            chatgpt_web.record_account_quota("c@x.com", "오후 7:00까지", quota_path=quota_path, now=now)
            with mock.patch.object(chatgpt_web, "login") as m_login:
                with self.assertRaises(chatgpt_web.RateLimitError):
                    chatgpt_web.generate_image_with_accounts(
                        "사과 그림",
                        root / "out2.png",
                        ["a@x.com", "b@x.com", "c@x.com"],
                        quota_path=quota_path,
                        now=now,
                    )
                m_login.assert_not_called()

    def test_login_switches_account_when_different_from_current(self):
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = b'{"id":"t1","webSocketDebuggerUrl":"ws://127.0.0.1:9224/x"}'

        class SwitchTab:
            def __init__(self):
                self.logged_in_email = "yi2131@nate.com"
                self.ws = mock.MagicMock()

            def call(self, method, params=None):
                return {}

            def js(self, expr, **kwargs):
                if "location.href" in expr:
                    return "https://chatgpt.com/"
                if "document.readyState" in expr:
                    return "complete"
                if "/api/auth/session" in expr:
                    return {"ok": True, "email": self.logged_in_email, "hasToken": bool(self.logged_in_email)}
                if "로그인|Log in" in expr:
                    return not bool(self.logged_in_email)
                return ""

        tab = SwitchTab()

        def fake_logout(t):
            t.logged_in_email = ""

        def fake_memo_login(t, email_addr, vals):
            t.logged_in_email = email_addr
            return True, ""

        with (
            mock.patch.object(chatgpt_web, "start_chrome", return_value=False),
            mock.patch.object(chatgpt_web.urllib.request, "urlopen", return_value=fake_resp),
            mock.patch.object(chatgpt_web, "CDP", return_value=tab),
            mock.patch.object(chatgpt_web, "_logout_current_session", side_effect=fake_logout) as m_out,
            mock.patch.object(chatgpt_web, "_pick_imap_memo", return_value=("lee2131m@naver.com", {})),
            mock.patch.object(chatgpt_web, "_try_memo_login", side_effect=fake_memo_login),
            mock.patch.object(chatgpt_web.time, "sleep"),
        ):
            # 같은 계정이면 로그아웃 안 함
            same_msg = chatgpt_web.login(account="yi2131")
            self.assertEqual(same_msg, "이미 로그인됨: yi2131")
            m_out.assert_not_called()

            # 다른 계정이면 로그아웃 후 재로그인
            switched_msg = chatgpt_web.login(account="lee2131m")
            self.assertEqual(switched_msg, "로그인 완료: lee2131m")
            m_out.assert_called_once()

    def test_memo_candidates_does_not_fallback_on_unknown_hint(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            cfg = fake_home / "Documents" / "my-skills-data" / "util-chrome-profiles" / "config.json"
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text(
                json.dumps({"memo_accounts": {"memo:1": "yi2131@nate.com", "memo:2": "lee2131m@naver.com"}}),
                encoding="utf-8",
            )
            with (
                mock.patch.object(chatgpt_web, "_real_home", return_value=fake_home),
                mock.patch.dict(chatgpt_web.os.environ, {}, clear=True),
            ):
                self.assertEqual(chatgpt_web._memo_candidates("yi2131"), ["yi2131@nate.com"])
                self.assertEqual(chatgpt_web._memo_candidates("unknown"), [])
                self.assertEqual(
                    chatgpt_web.resolve_account_list("memo"),
                    ["yi2131@nate.com", "lee2131m@naver.com"],
                )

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
