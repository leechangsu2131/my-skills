"""Public Supabase settings needed by the browser-based teacher lounge."""
from __future__ import annotations

import base64
import json
from urllib.parse import urlsplit

CAPACITY = 30
RETENTION_DAYS = 7
POLL_SECONDS = 15


def public_config(env: dict[str, str]) -> dict:
    """Return only the Supabase URL and publishable/anon key; never a server key."""
    url = (env.get("SUPABASE_URL") or env.get("NEXT_PUBLIC_SUPABASE_URL") or "").strip().rstrip("/")
    anon_key = (env.get("SUPABASE_ANON_KEY") or env.get("NEXT_PUBLIC_SUPABASE_ANON_KEY") or "").strip()
    result = {
        "status": "success", "configured": False,
        "capacity": CAPACITY, "retention_days": RETENTION_DAYS, "poll_seconds": POLL_SECONDS,
    }
    if not url or not anon_key:
        result["message"] = "중앙 환경 파일에 Supabase URL과 익명 키가 필요해요."
        return result
    try:
        parsed = urlsplit(url)
        valid_host = bool(parsed.hostname) and not parsed.username and not parsed.password
        valid_scheme = parsed.scheme == "https" or (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
        )
        valid_path = parsed.path in {"", "/"} and not parsed.query and not parsed.fragment
    except ValueError:
        valid_host = valid_scheme = valid_path = False
    if not (valid_host and valid_scheme and valid_path):
        result["message"] = "Supabase 주소가 올바른 HTTPS 주소인지 확인해 주세요."
        return result
    if not _is_public_key(anon_key):
        result["message"] = "브라우저용 Supabase 익명 키가 필요해요. 서비스 키는 사용할 수 없어요."
        return result
    result.update({"configured": True, "supabase_url": url, "anon_key": anon_key})
    return result


def _is_public_key(key: str) -> bool:
    """Fail closed if a secret key or service-role JWT was put under an anon-key name."""
    if key.startswith("sb_secret_"):
        return False
    parts = key.split(".")
    if len(parts) != 3:
        return True
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    except (ValueError, UnicodeError, json.JSONDecodeError):
        return True
    if not isinstance(claims, dict):
        return False
    return claims.get("role") == "anon"
