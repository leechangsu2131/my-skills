"""라운지 설정은 공개 Supabase 값만 전달하고 SQL은 정원·보관 제한을 둔다."""
import pathlib
import sys
import unittest
import base64
import json

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import lounge  # noqa: E402


class LoungeConfigTest(unittest.TestCase):
    def test_public_config_returns_only_anon_key_and_limits(self):
        result = lounge.public_config({
            "SUPABASE_URL": "https://project.supabase.co/",
            "SUPABASE_ANON_KEY": "public-anon-test",
            "SUPABASE_SERVICE_ROLE_KEY": "server-secret-test",
        })
        self.assertTrue(result["configured"])
        self.assertEqual(result["supabase_url"], "https://project.supabase.co")
        self.assertEqual(result["anon_key"], "public-anon-test")
        self.assertEqual(result["capacity"], 30)
        self.assertEqual(result["retention_days"], 7)
        self.assertNotIn("SUPABASE_SERVICE_ROLE_KEY", result)
        self.assertNotIn("server-secret-test", repr(result))

    def test_public_config_accepts_explicit_public_key_fallback_only(self):
        result = lounge.public_config({
            "NEXT_PUBLIC_SUPABASE_URL": "https://project.supabase.co",
            "NEXT_PUBLIC_SUPABASE_ANON_KEY": "browser-anon-test",
            "SUPABASE_SERVICE_ROLE_KEY": "server-secret-test",
        })
        self.assertTrue(result["configured"])
        self.assertEqual(result["anon_key"], "browser-anon-test")

    def test_missing_or_unsafe_config_does_not_leak_keys(self):
        missing = lounge.public_config({"SUPABASE_SERVICE_ROLE_KEY": "server-secret-test"})
        self.assertFalse(missing["configured"])
        self.assertNotIn("server-secret-test", repr(missing))
        unsafe = lounge.public_config({"SUPABASE_URL": "http://example.com", "SUPABASE_ANON_KEY": "public"})
        self.assertFalse(unsafe["configured"])

    def test_service_role_keys_never_become_browser_config(self):
        def jwt(role):
            payload = base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).decode().rstrip("=")
            return f"header.{payload}.signature"

        for key in ("sb_secret_test", jwt("service_role"), jwt("authenticated")):
            result = lounge.public_config({"SUPABASE_URL": "https://project.supabase.co", "SUPABASE_ANON_KEY": key})
            self.assertFalse(result["configured"])
            self.assertNotIn(key, repr(result))

    def test_sql_has_member_rls_capacity_rate_and_retention_guards(self):
        sql = (ROOT / "sql" / "teacher_lounge.sql").read_text(encoding="utf-8").lower()
        self.assertIn("enable row level security", sql)
        self.assertIn("provider', '') <> 'google'", sql)
        self.assertIn("member_count >= 30", sql)
        self.assertIn("interval '2 seconds'", sql)
        self.assertIn("interval '7 days'", sql)
        self.assertIn("cron.schedule", sql)
        self.assertIn("grant select on table public.teacher_lounge_messages to authenticated", sql)
        self.assertIn("revoke all on table public.teacher_lounge_messages from public, anon, authenticated", sql)


if __name__ == "__main__":
    unittest.main()
