"""뒤에서 도는 AI 작업 창이 막혔는지 판정하는 순수 함수·상태기계 (ISSUE-202 조각 1).

- 표준 라이브러리만 쓴다(Qt·win32·시계 호출 없음). 시각은 모두 인자 `now`(초)로 받는다.
- 모르는 단추는 누르지 않는다. 이 파일은 판정만 한다.
- 실제 상태 낱말 출처:
  - chrome_profiles.py `reply_status` (930~943줄): "답하는 중", "일시 중지", "메시지 없음", "보낸 뒤 대기", "내 답 필요", "끝남"
  - chrome_profiles.py `CLOSE_STATE_LABEL` (946줄): "답 받음"
  - chrome_profiles.py `REPLY_MARK` (5387줄): "답하는 중", "내 답 필요", "끝남", "보낸 뒤 대기", "읽기 대기"
  - side_bar.py `KIND` (32~33줄): "소진"(stopped), "답하는 중"(run), "끝남"(done)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
import re
from urllib.parse import urlsplit

# 판정 기준 상수
CONFIRM_STREAK = 2            # 한 번 튄 값으로는 판정하지 않음(연달아 본 횟수)
START_TIMEOUT_SEC = 120.0     # 보낸 뒤 시작 안 함 기준(초)
FREEZE_TIMEOUT_SEC = 600.0    # 답하는 중 글이 그대로면 멈춤 기준(초)
UNREAD_TIMEOUT_SEC = 180.0    # 글이 None 인 채 못 읽음 기준(초)
SEEN_TTL_SEC = 7 * 24 * 3600  # 같은 유형을 다시 새 유형으로 볼 때까지(7일)
SEEN_MAX_ITEMS = 200          # SeenKinds 최대 개수
MAX_BUTTON_LEN = 30           # 기다리는 단추 이름 최대 길이

# 매니저 실제 상태 낱말
STATUS_STREAMING = "답하는 중"
DONE_STATUSES = frozenset({"끝남", "답 받음", "내 답 필요", "소진", "일시 중지"})

# 막힘 종류(앞에 있을수록 먼저 보고한다)
KIND_STRANGE = "모르는 화면"
KIND_LOGIN = "로그인 풀림"
KIND_HUMAN = "사람 확인"
KIND_NEVER_STARTED = "시작 안 함"
KIND_FROZEN = "멈춤"
KIND_UNREAD = "못 읽음"
KIND_CLOSED = "창 닫힘"

# 단추 판별 규칙
# 낱말이 들어 있기만 하면 안 된다 — 왼쪽 목록 '깃허브 연결 확인 추가 옵션', 진행 줄 '작업자 이름을 확인하는 중' 도 단추다(12-24 창 29개 실측)
_CHOICE_RE = re.compile(
    r"(?:(?:항상|모두|한 번만?|이번만|이번 한 번만?|이 대화에서|이 세션에서)\s*)*"
    r"(?:허용|거부|거절|승인|동의|계속|확인|수락)(?:하기|함|안 함|하고 계속(?:하기)?)?"
    r"|(?:(?:always|yes,?|no,?|don.t)\s+)*(?:allow|deny|decline|approve|accept|continue|confirm|authorize)"
    r"(?:\s+(?:once|always|all|access|anyway|for this (?:chat|session)))?", re.I)
_REFUSE = frozenset({"거부", "거절", "취소", "건너뛰기", "나중에", "아니요", "deny", "decline", "cancel", "skip", "not now", "no"})
_NUDGE = frozenset({"나중에", "건너뛰기", "not now", "skip"})   # 이것만 있으면 권하는 안내다 — 일을 막지 않는다(12-24 창 168)
# 거절 단추 옆의 '고를 것' — 단추 이름은 말로 끝나거나(한국어) 말로 시작한다(영어). 이름 가운데에 낱말이 든
# 생각 요약 단추('Checking whether to allow it'·'… 확인함')는 아니다(ISSUE-298)
_WAIT_KO_RE = re.compile(r"(?:허용|거부|승인|동의|계속|확인|수락)(?:하기| 안 함|하고 계속(?:하기)?)?$")
_WAIT_EN_RE = re.compile(r"^(?:(?:always|yes,?|no,?|don.t)\s+)*(?:allow|deny|approve|accept|continue|confirm|authorize)\b", re.I)
_EXCLUDE_SUBSTRINGS = (
    "쿠키",
    "cookie",
    "추가 옵션",
    "이름 바꾸기",
    "모든 도구에 대한 권한",
    "응답 중지",
    "stop response",
    "stop generating",
    "메시지 보내기",
    "send message",
    "보내기",
    "복사",
    "재시도",
    "다시 시도",
    "copy",
    "retry",
)
_SETTINGS_SEGMENTS = frozenset({"settings", "customize"})
_SETTINGS_TEXT = "항상 허용 승인 필요 차단됨"
_LOGIN_SEGMENTS = frozenset({"login", "onboarding", "logout"})
_HUMAN_PHRASES = ("사람인지 확인", "verify you are human")

# 민감 값·가변 값 정리용 정규식
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_REPO_PAIR_RE = re.compile(r"\b[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\b")
_REPO_LABEL_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_.-])(?:repo|repository|저장소)\s*[:=]?\s*[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?"
)
_NUM_RE = re.compile(r"\d+")
_WS_RE = re.compile(r"\s+")


def _norm_ws(text: str) -> str:
    return _WS_RE.sub(" ", str(text or "")).strip()


def _text_hash(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8", errors="replace"), digest_size=16).hexdigest()


def _scrub_emails(text: str) -> str:
    return _norm_ws(_EMAIL_RE.sub("", text))


def _url_parts(url: str) -> tuple[str, list[str]]:
    raw = str(url or "").strip()
    if not raw:
        return "", []
    parts = urlsplit(raw if "://" in raw else f"//{raw}")   # 주소창 글에는 https:// 가 없다('claude.ai/chat/…')
    host = (parts.hostname or "").lower()
    segments = [seg.lower() for seg in parts.path.split("/") if seg]
    return host, segments


def _is_settings_screen(url: str, text: str | None) -> bool:
    _, segments = _url_parts(url)
    if any(seg in _SETTINGS_SEGMENTS for seg in segments):
        return True
    if text is not None and _SETTINGS_TEXT in _norm_ws(text):
        return True
    return False


def _is_login_url(url: str) -> bool:
    host, segments = _url_parts(url)
    if host == "accounts.google.com" or host.endswith(".accounts.google.com"):
        return True
    if segments and segments[0] != "chat" and any(seg in _LOGIN_SEGMENTS for seg in segments):
        return True
    return False


def _is_chat_url(url: str) -> bool:
    _, segments = _url_parts(url)
    return bool(segments) and segments[0] == "chat"


def _is_human_check(url: str, text: str | None) -> bool:
    if text is None or _is_chat_url(url):
        return False
    low = _norm_ws(text).casefold()
    return any(phrase in low for phrase in _HUMAN_PHRASES)


def strange_buttons(buttons: list[str] | tuple[str, ...]) -> list[str]:
    """답을 기다리는 짧은 단추만 고른다. 순서 유지, 중복 제거.
    이름 전체가 고르는 말('한 번 허용')이거나, 거절 단추와 나란히 있으면서 고르는 말이 든 것('취소' 옆 'Authorize app')."""
    labels: list[str] = []
    for raw in buttons or ():
        clean = _norm_ws(raw)
        low = clean.casefold()
        if (not clean or len(clean) > MAX_BUTTON_LEN or clean.endswith("중")
                or any(ex in low for ex in _EXCLUDE_SUBSTRINGS) or low in {x.casefold() for x in labels}):
            continue
        labels.append(clean)
    refusing = any(x.casefold() in _REFUSE for x in labels)
    found = [x for x in labels if _CHOICE_RE.fullmatch(x) or (refusing and (
        x.casefold() in _REFUSE or _WAIT_KO_RE.search(x) or _WAIT_EN_RE.search(x)))]
    return [] if all(x.casefold() in _NUDGE for x in found) else found


@dataclass
class Snapshot:
    url: str = ""
    status: str = ""
    text: str | None = None
    buttons: list[str] = field(default_factory=list)
    known_prompt: bool = False
    alive: bool = True


def _normalize_button_for_sig(label: str) -> str:
    s = _EMAIL_RE.sub(" ", str(label or ""))
    s = _REPO_PAIR_RE.sub(" ", s)
    s = _REPO_LABEL_RE.sub(" ", s)
    s = _NUM_RE.sub(" ", s)
    s = _norm_ws(s).casefold()
    return _norm_ws(s.strip(":,-_/|()[]"))


def signature(kind: str, url: str, buttons: list[str] | tuple[str, ...]) -> str:
    """같은 막힘 유형이면 같은 값을 돌려준다(주소: 호스트+첫 마디, 단추: 숫자·메일·저장소 제거)."""
    host, segments = _url_parts(url)
    first_seg = segments[0] if segments else ""
    url_part = f"{host}/{first_seg}" if (host or first_seg) else ""
    norm_buttons = sorted({
        norm for b in (buttons or ())
        if (norm := _normalize_button_for_sig(b))
    })
    return f"{str(kind or '').strip()}|{url_part}|{','.join(norm_buttons)}"


def _why_for_strange(buttons: list[str]) -> str:
    cleaned = [c for b in buttons[:3] if (c := _scrub_emails(b))]
    if cleaned:
        return f"처음 보는 선택 화면에서 기다리는 중 ({', '.join(cleaned)})"
    return "처음 보는 선택 화면에서 기다리는 중"


class Watch:
    """맡긴 창 하나가 막혔는지 판정한다."""

    def __init__(self, name: str, sent_at: float) -> None:
        self.name = str(name or "")
        self.sent_at = float(sent_at)
        self.done: bool = False

        # 한 번 튄 값으로 판정하지 않기 위한 연속 상태
        self._strange_key: tuple[str, ...] = ()
        self._strange_streak: int = 0
        self._strange_since: float | None = None

        self._login_streak: int = 0
        self._login_since: float | None = None

        self._human_streak: int = 0
        self._human_since: float | None = None

        self._closed_streak: int = 0
        self._closed_since: float | None = None

        # 시간 기반 상태(글 원문은 보관하지 않고 해시만 둔다)
        self._ever_streaming: bool = False
        self._base_hash: str | None = None
        self._text_changed: bool = False

        self._stream_hash: str | None = None
        self._stream_hash_since: float | None = None

        self._last_read_at: float | None = None

    def _result(
        self,
        kind: str,
        why: str,
        url: str,
        buttons: list[str],
        since: float,
    ) -> dict:
        return {
            "kind": kind,
            "why": why,
            "buttons": list(buttons),
            "sig": signature(kind, url, buttons),
            "since": float(since),
        }

    def update(self, snap: Snapshot, now: float) -> dict | None:
        ts = float(now)
        status = str(snap.status or "").strip()
        if self.done or status in DONE_STATUSES:
            self.done = True
            return None

        url = str(snap.url or "")
        text = snap.text
        streaming = status == STATUS_STREAMING
        if streaming:
            self._ever_streaming = True

        # 1. 모르는 화면
        found_strange: list[str] = []
        if not snap.known_prompt and not _is_settings_screen(url, text):
            found_strange = strange_buttons(snap.buttons)
        if found_strange:
            key = (*found_strange, _text_hash(text or ""))   # 글이 움직이면 아직 멈춘 것이 아님
            if key == self._strange_key:
                self._strange_streak += 1
            else:
                self._strange_key = key
                self._strange_streak = 1
                self._strange_since = ts
        else:
            self._strange_key = ()
            self._strange_streak = 0
            self._strange_since = None

        # 2. 로그인 풀림
        if _is_login_url(url):
            if self._login_streak == 0:
                self._login_since = ts
            self._login_streak += 1
        else:
            self._login_streak = 0
            self._login_since = None

        # 3. 사람 확인
        if _is_human_check(url, text):
            if self._human_streak == 0:
                self._human_since = ts
            self._human_streak += 1
        else:
            self._human_streak = 0
            self._human_since = None

        # 4·5·6. 시작 안 함 / 멈춤 / 못 읽음 (글 해시만 보관)
        if text is not None:
            digest = _text_hash(text)
            self._last_read_at = ts
            if self._base_hash is None:
                self._base_hash = digest
            elif digest != self._base_hash:
                self._text_changed = True

            if streaming:
                if digest != self._stream_hash:
                    self._stream_hash = digest
                    self._stream_hash_since = ts
            else:
                self._stream_hash = None
                self._stream_hash_since = None
        else:
            self._stream_hash = None
            self._stream_hash_since = None

        # 7. 창 닫힘
        if not snap.alive:
            if self._closed_streak == 0:
                self._closed_since = ts
            self._closed_streak += 1
        else:
            self._closed_streak = 0
            self._closed_since = None

        # 우선순위 순서대로 하나만 반환
        if self._strange_streak >= CONFIRM_STREAK and self._strange_since is not None:
            return self._result(
                KIND_STRANGE,
                _why_for_strange(found_strange),
                url,
                found_strange,
                self._strange_since,
            )

        if self._login_streak >= CONFIRM_STREAK and self._login_since is not None:
            return self._result(
                KIND_LOGIN,
                "로그인이 풀린 화면입니다",
                url,
                [],
                self._login_since,
            )

        if self._human_streak >= CONFIRM_STREAK and self._human_since is not None:
            return self._result(
                KIND_HUMAN,
                "사람 확인 화면에서 멈춰 있습니다",
                url,
                [],
                self._human_since,
            )

        if (
            text is not None
            and not self._ever_streaming
            and not self._text_changed
            and (ts - self.sent_at) >= START_TIMEOUT_SEC
        ):
            return self._result(
                KIND_NEVER_STARTED,
                "보낸 뒤 응답을 시작하지 않았습니다",
                url,
                [],
                self.sent_at,
            )

        if (
            streaming
            and text is not None
            and self._stream_hash_since is not None
            and (ts - self._stream_hash_since) >= FREEZE_TIMEOUT_SEC
        ):
            return self._result(
                KIND_FROZEN,
                "답하는 중 화면이 오래 그대로입니다",
                url,
                [],
                self._stream_hash_since,
            )

        unread_since = self._last_read_at if self._last_read_at is not None else self.sent_at
        if text is None and (ts - unread_since) >= UNREAD_TIMEOUT_SEC:
            return self._result(
                KIND_UNREAD,
                "창 내용을 오래 읽지 못하고 있습니다",
                url,
                [],
                unread_since,
            )

        if self._closed_streak >= CONFIRM_STREAK and self._closed_since is not None:
            return self._result(
                KIND_CLOSED,
                "작업이 끝나기 전에 창이 닫혔습니다",
                url,
                [],
                self._closed_since,
            )

        return None


class SeenKinds:
    """본 적 있는 막힘 유형과 마지막으로 본 시각을 기억한다(파일 쓰기는 하지 않음)."""

    def __init__(self, items: dict[str, float] | None = None) -> None:
        self._seen: dict[str, float] = {}
        if items:
            self._seen.update(items)
            self._trim()

    def _trim(self) -> None:
        if len(self._seen) <= SEEN_MAX_ITEMS:
            return
        newest = sorted(self._seen.items(), key=lambda kv: kv[1], reverse=True)[:SEEN_MAX_ITEMS]
        self._seen = dict(newest)

    def is_new(self, sig: str, now: float) -> bool:
        key = str(sig or "")
        if not key:
            return False
        ts = float(now)
        if not math.isfinite(ts):
            return False
        prev = self._seen.get(key)
        fresh = prev is None or (ts - prev) >= SEEN_TTL_SEC
        self._seen[key] = ts
        self._trim()
        return fresh

    def to_dict(self) -> dict[str, float]:
        self._trim()
        return dict(self._seen)

    @classmethod
    def from_dict(cls, data: object) -> SeenKinds:
        if not isinstance(data, dict):
            return cls()
        clean: dict[str, float] = {}
        for k, v in data.items():
            if not isinstance(k, str) or not k:
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            ts = float(v)
            if not math.isfinite(ts):
                continue
            clean[k] = ts
        return cls(clean)
