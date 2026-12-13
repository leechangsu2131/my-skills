"""메일함에서 OpenAI(ChatGPT) 로그인 코드(6자리)를 IMAP 으로 꺼낸다 — 사람이 웹메일 열어 보던 단계 대신(12-13 녹화).

python mail_code.py <로그인 이메일> [--since 초전] [--wait 초]
코드만 한 줄 출력(부르는 쪽이 그대로 입력란에 넣음). 못 찾으면 종료 코드 1, 이 메일은 IMAP 불가면 2.

비밀값은 중앙 .env(OneDrive 96. 인증)에서만 읽는다. 키 이름(이메일 'yi2131@nate.com' → 'YI2131_NATE_COM'):
  UTIL_AI_DELEGATE__MAIL_<키>     코드가 오는 메일함 주소(다르면, 예: 학교 메일을 네이버로 전달해 둔 경우)
  UTIL_AI_DELEGATE__MAILPW_<키>   그 메일함 IMAP 비밀번호(2단계 인증이면 앱 비밀번호). 없으면 PW_<키>
메일함 쪽 키는 '메일함 주소'로 만든다(MAIL_ 로 바꿨으면 바뀐 주소의 키).
"""
from __future__ import annotations

import argparse
import email
import email.header
import email.utils
import imaplib
import re
import sys
import time
from datetime import datetime, timedelta, timezone

IMAP_HOSTS = {
    "naver.com": "imap.naver.com",
    "nate.com": "imap.nate.com",
    "gmail.com": "imap.gmail.com",
    "daum.net": "imap.daum.net",
    "hanmail.net": "imap.daum.net",
    "hotmail.com": "outlook.office365.com",
    "outlook.com": "outlook.office365.com",
    "live.com": "outlook.office365.com",
}
# 학교 메일(gyo6.net)은 IMAP 이 없다 → 목록에 없음(웹메일 자동화는 따로).
CODE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


def key(address):
    return re.sub(r"[^A-Z0-9]", "_", address.upper())


def _setting(name, vals):
    """대소문자 가리지 않음 — 교사가 'PW_lee2131m_NAVER_COM' 처럼 아이디를 소문자로 적는다(12-13)."""
    want = {name.upper(), ("UTIL_AI_DELEGATE__" + name).upper()}
    return next((v for k, v in vals.items() if k.upper() in want and v), "")


def mailbox_for(login_email, vals):
    """(메일함 주소, IMAP 서버, 비밀번호) — 서버가 없으면 None."""
    box = _setting("MAIL_" + key(login_email), vals) or login_email
    domain = box.split("@")[-1].lower()
    host = IMAP_HOSTS.get(domain)
    pw = _setting("MAILPW_" + key(box), vals) or _setting("PW_" + key(box), vals)
    return box, host, pw


def _decode(value):
    out = []
    for part, enc in email.header.decode_header(value or ""):
        out.append(part.decode(enc or "utf-8", "replace") if isinstance(part, bytes) else part)
    return "".join(out)


def _body(msg):
    texts = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() in ("text/plain", "text/html"):
            try:
                texts.append(part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace"))
            except (AttributeError, LookupError):
                pass
    return re.sub(r"<[^>]+>", " ", " ".join(texts))


def code_in(msg):
    """OpenAI 가 보낸 메일이면 그 안의 6자리 코드. 제목에 있으면 제목 것(본문엔 다른 숫자가 섞임)."""
    sender = _decode(msg.get("From", "")).lower()
    if "openai" not in sender and "chatgpt" not in sender:
        return None
    for text in (_decode(msg.get("Subject", "")), _body(msg)):
        found = CODE.search(text)
        if found:
            return found.group(1)
    return None


def fetch(host, user, password, since):
    """since(UTC) 뒤에 받은 OpenAI 메일 중 가장 새 코드."""
    with imaplib.IMAP4_SSL(host, 993, timeout=30) as imap:
        imap.login(user.split("@")[0] if user.lower().endswith("@naver.com") else user, password)  # 네이버는 아이디만
        imap.select("INBOX", readonly=True)
        day = (since - timedelta(days=1)).strftime("%d-%b-%Y")
        _, data = imap.search(None, "SINCE", day)
        ids = data[0].split()[-30:]
        for num in reversed(ids):
            _, parts = imap.fetch(num, "(RFC822)")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if not raw:
                continue
            msg = email.message_from_bytes(raw)
            when = email.utils.parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
            if when and when.tzinfo and when < since:
                continue
            code = code_in(msg)
            if code:
                return code
    return None


PLAN = {}   # 로그인 이메일 → 'imap' 또는 웹메일 주소 (prepare 가 정함)


def _imap_works(box, host, pw):
    try:
        with imaplib.IMAP4_SSL(host, 993, timeout=20) as imap:
            imap.login(box.split("@")[0] if box.lower().endswith("@naver.com") else box, pw)
        return True
    except (imaplib.IMAP4.error, OSError):
        return False


def web_address(login_email, vals):
    """웹메일로 읽을 주소 — 로그인 이메일 자체가 웹메일로 되면 그것(전달 설정보다 먼저), 아니면 전달받는 메일함."""
    import importlib.util
    if not importlib.util.find_spec("uiautomation"):
        return None
    import webmail_code
    box = mailbox_for(login_email, vals)[0]
    return next((a for a in (login_email, box) if webmail_code.site_for(a)), None)


def prepare(login_email, vals):
    """로그인 시작 전에 한 번: IMAP 이 되면 IMAP, 아니면 웹메일 받은편지함을 열고 코드 메일 수를 세어 둔다."""
    box, host, pw = mailbox_for(login_email, vals)
    if host and pw and _imap_works(box, host, pw):
        PLAN[login_email] = "imap"
        return
    web = web_address(login_email, vals)
    if web:
        import webmail_code
        PLAN[login_email] = web
        webmail_code.prepare(web, vals)


def wait_code(login_email, vals, since, wait=120):
    """코드가 올 때까지 몇 초마다 본다. (코드, 사유) — 코드가 없으면 사유."""
    plan = PLAN.get(login_email)
    box, host, pw = mailbox_for(login_email, vals)
    reason = ""
    if plan != "imap" and plan:
        import webmail_code
        return webmail_code.wait_code(plan, vals, wait)
    if not host:
        reason = f"{box}: IMAP 으로 못 읽는 메일"
    elif not pw:
        reason = f"{box}: .env 에 MAILPW_{key(box)} (또는 PW_{key(box)}) 가 없음"
    else:
        end = time.time() + wait
        while True:
            try:
                code = fetch(host, box, pw, since)
            except imaplib.IMAP4.error as exc:
                if "EOF" in str(exc) and time.time() < end:   # 네이트가 가끔 연결을 끊는다(12-13) — 잠시 뒤 다시
                    time.sleep(5)
                    continue
                reason = f"{box}: IMAP 로그인 실패({str(exc)[:60]})"
                break
            except OSError as exc:
                if time.time() < end:
                    time.sleep(5)
                    continue
                reason = f"{box}: 연결 실패({exc})"
                break
            if code:
                return code, ""
            if time.time() > end:
                return None, f"{box}: {wait}초 동안 OpenAI 코드 메일이 안 옴"
            time.sleep(5)
    web = web_address(login_email, vals)   # prepare 없이 불렸거나 IMAP 이 안 됨 → 웹메일
    if web:
        import webmail_code
        return webmail_code.wait_code(web, vals, wait)
    return None, reason


def _env():
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "_shared"))
    from skill_env import env_values
    return env_values("util-ai-delegate")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("email")
    ap.add_argument("--since", type=int, default=600, help="몇 초 전부터 온 메일(기본 10분)")
    ap.add_argument("--wait", type=int, default=0)
    a = ap.parse_args(argv)
    since = datetime.now(timezone.utc) - timedelta(seconds=a.since)
    code, why = wait_code(a.email, _env(), since, a.wait)
    if code:
        print(code)
        return 0
    print(why, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
