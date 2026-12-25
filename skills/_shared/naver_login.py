"""네이버 자동 로그인 횟수 묶기 — 여러 스킬·여러 PC 가 같은 계정에 거듭 로그인해 잠기지 않게 (2026-12-25).

로그인하는 코드는 각 스킬에 있고(클로바 clova.py, 웹메일 webmail_code.py) 여기는 '지금 해도 되나'만 정한다.
- 로그인 단추를 누르기 직전에 blocked() 가 빈 글자인지 보고 start(), 끝나면 finish().
- 한 계정에 24시간 동안 DAY_MAX 번까지. 한 번 막히면(끝을 모르는 것 포함) 24시간 쉼. 비밀번호가 틀렸으면 바꿀 때까지 쉼.
- 비밀번호를 바꾸면 처음부터 다시 센다 — 보호조치를 풀고 비밀번호를 바꾼 뒤에는 바로 된다.
- 기록은 중앙 .env 옆 naver_login/<아이디>.json (OneDrive 로 PC 끼리 함께 봄). 비밀번호는 안 적는다.
- 해외 로그인 차단·IP 보안·2단계 인증 같은 보안 설정은 누르지 않는다(교사 2026-12-25). 누르는 것은 '로그인'과 '로그인 상태 유지'뿐.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from skill_env import central_env_path

DAY = 24 * 3600
DAY_MAX = 2
WRONG = "아이디·비밀번호가 맞지 않음"


def _file(user: str) -> Path:
    env = central_env_path()
    if not env:
        raise OSError("중앙 .env 를 못 찾음")
    return env.parent / "naver_login" / f"{_id(user)}.json"


def _id(user: str) -> str:
    return user.split("@")[0].strip().lower()


def _mark(user: str, pw: str) -> str:
    """비밀번호가 바뀌었는지만 알아보는 표시."""
    return hashlib.sha256(f"{_id(user)}\n{pw}".encode()).hexdigest()[:8]


def _tries(user: str, pw: str) -> list[dict]:
    """이 비밀번호로 해 본 기록(옛것부터)."""
    try:
        rows = json.loads(_file(user).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [r for r in rows if r.get("pw") == _mark(user, pw)]


def _save(user: str, rows: list[dict]) -> None:
    f = _file(user)
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(rows[-10:], ensure_ascii=False, indent=1), encoding="utf-8")


def blocked(user: str, pw: str) -> str:
    """지금 자동 로그인을 하면 안 되는 이유. 해도 되면 ''."""
    try:
        rows = _tries(user, pw)
    except (OSError, ValueError) as exc:
        return f"로그인 기록을 못 읽음({type(exc).__name__})"
    if not rows:
        return ""
    last = rows[-1]
    if last.get("why") == WRONG:
        return f"{WRONG} — .env 비밀번호를 고치면 다시 함"
    recent = [r for r in rows if time.time() - r["at"] < DAY]
    if recent and not last.get("ok"):
        return f"지난번에 막힘({last.get('why') or '끝을 모름'}) — {_when(last['at'])} 뒤 다시 함"
    if len(recent) >= DAY_MAX:
        return f"하루 {DAY_MAX}번을 다 씀 — {_when(recent[-DAY_MAX]['at'])} 뒤 다시 함"
    return ""


def _when(at: float) -> str:
    return time.strftime("%m-%d %H:%M", time.localtime(at + DAY))


def start(user: str, pw: str) -> None:
    """로그인 단추를 누르기 직전. 여기서 못 적으면 예외 — 누르지 않는다."""
    _save(user, _tries(user, pw) + [{"at": time.time(), "pw": _mark(user, pw), "ok": False, "why": ""}])


def finish(user: str, pw: str, ok: bool, why: str = "") -> None:
    try:
        rows = _tries(user, pw)
        if rows:
            rows[-1].update(ok=ok, why=why)
            _save(user, rows)
    except (OSError, ValueError):
        pass   # '끝을 모름'으로 남아 24시간 쉼


def problem(text: str) -> str:
    """로그인 뒤 화면 글 → 사람이 봐야 할 이유('' 이면 아직 모름)."""
    if "보호하고 있습니다" in text:
        return "아이디가 보호조치됨"
    if "자동입력 방지" in text or "자동입력방지" in text:
        return "자동입력 방지 문자가 나옴"
    if "잘못 입력" in text or "일치하지 않" in text:
        return WRONG
    if "2단계" in text or "새로운 기기" in text or "본인 확인" in text or "인증번호" in text:
        return "2단계 인증·본인 확인이 필요함"
    return ""
