"""띠에서 바로 보낼 답 줄 세우기 (ISSUE-184).

- Qt·win32 를 부르지 않는 순수 코드. 시각은 모두 인자 `now`(초 단위 float) 로 받는다.
- 직접 쓴 답은 손을 3초, 시킨 일(`quiet_urls`)은 20초 뗐고 답 카드에 글을 쓰는 중이 아닐 때만 넣은 순서대로 하나씩 내보낸다.
- 넣은 지 30분이 지나면 `failed` 로 옮기며 글은 잃지 않는다.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace

IDLE_SECONDS = 3.0
QUIET_IDLE_SECONDS = 20.0   # 시킨 일(ISSUE-202) — 매니저 QUIET_IDLE 과 같게
EXPIRE_SECONDS = 30 * 60
RESTORE_CONFIRM_SECONDS = 90.0
STREAMING_RETRY_SECONDS = 30.0
MAX_FAILURES = 2
INTERRUPTED_TRIES = 4        # 글을 넣기 전에 선생님이 끼어든 것 — 실패가 아니라 조금 더 기다린다(ISSUE-207)


@dataclass
class SendItem:
    url: str
    hwnd: int
    key: str
    name: str
    text: str
    added_at: float
    ready_at: float = 0.0
    attempts: int = 0
    why: str = ""
    failed_at: float | None = None


def _item_from_dict(raw: object, fallback_now: float) -> SendItem | None:
    if not isinstance(raw, dict):
        return None
    url = str(raw.get("url") or "").strip()
    text = str(raw.get("text") or "")
    if not url or not text.strip():
        return None
    try:
        hwnd = int(raw.get("hwnd") or 0)
        added_at = float(raw.get("added_at", fallback_now))
        ready_at = float(raw.get("ready_at", added_at))
        attempts = int(raw.get("attempts") or 0)
        failed_raw = raw.get("failed_at")
        failed_at = float(failed_raw) if failed_raw is not None else None
    except (TypeError, ValueError):
        return None
    return SendItem(
        url=url,
        hwnd=hwnd,
        key=str(raw.get("key") or ""),
        name=str(raw.get("name") or ""),
        text=text,
        added_at=added_at,
        ready_at=ready_at,
        attempts=max(0, attempts),
        why=str(raw.get("why") or ""),
        failed_at=failed_at,
    )


class SendQueue:
    """보낼 답 대기줄(대화 주소 단위 중복 방지·재시도·30분 만료·글 보존)."""

    def __init__(self) -> None:
        self._items: list[SendItem] = []
        self._failed: dict[str, SendItem] = {}
        self._sending_url: str | None = None

    def add(self, url: str, hwnd: int, key: str, name: str, text: str, now: float) -> bool:
        """대기줄에 넣는다. 같은 url 이 이미 기다리거나 글/주소가 비면 False."""
        clean_url = str(url or "").strip()
        raw_text = str(text or "")
        if not clean_url or not raw_text.strip():
            return False
        if any(item.url == clean_url for item in self._items):
            return False
        ts = float(now)
        self._items.append(SendItem(
            url=clean_url,
            hwnd=int(hwnd or 0),
            key=str(key or ""),
            name=str(name or ""),
            text=raw_text,
            added_at=ts,
            ready_at=ts,
        ))
        return True

    def next_ready(
        self,
        now: float,
        idle_seconds: float,
        composing: bool,
        skip_urls: set[str] | frozenset[str] = (),
        quiet_urls: set[str] | frozenset[str] = (),
    ) -> SendItem | None:
        """지금 보낼 항목 하나 또는 None. 3초 유휴·작성 중 아님·진행 중 없음일 때만."""
        ts = float(now)
        self.expire(ts)
        if self._sending_url is not None:
            return None
        if float(idle_seconds) < IDLE_SECONDS or composing:
            return None
        for item in self._items:
            if item.url in skip_urls or (item.url in quiet_urls and float(idle_seconds) < QUIET_IDLE_SECONDS):
                continue
            if ts >= item.ready_at:
                self._sending_url = item.url
                return replace(item)
        return None

    def done(self, url: str, ok: bool, why: str = "", now: float = 0.0) -> str:
        """보내기 결과 반영: 'sent' / 'retry' / 'failed' / 'missing'."""
        clean_url = str(url or "").strip()
        if self._sending_url == clean_url:
            self._sending_url = None
        idx = next((i for i, item in enumerate(self._items) if item.url == clean_url), -1)
        if idx < 0:
            return "missing"
        if ok:
            self._items.pop(idx)
            return "sent"
        item = self._items[idx]
        ts = float(now)
        reason = str(why or "")
        item.why = reason
        if "답하는 중" in reason:
            item.ready_at = ts + STREAMING_RETRY_SECONDS
            return "retry"
        item.attempts += 1
        interrupted = "다른 창으로 넘어감" in reason
        if item.attempts >= (INTERRUPTED_TRIES if interrupted else MAX_FAILURES):
            item.failed_at = ts
            self._failed[item.url] = self._items.pop(idx)
            return "failed"
        item.ready_at = ts + (STREAMING_RETRY_SECONDS if interrupted else 0.0)   # 바로 또 창을 앞으로 가져오지 않게
        return "retry"

    def fail_now(self, url: str, why: str = "", now: float = 0.0) -> SendItem | None:
        """재시도 없이 바로 failed 로 옮기고 글은 보존한다(물음이 바뀜·창 닫힘 등)."""
        clean_url = str(url or "").strip()
        if self._sending_url == clean_url:
            self._sending_url = None
        idx = next((i for i, item in enumerate(self._items) if item.url == clean_url), -1)
        if idx < 0:
            return None
        item = self._items.pop(idx)
        item.why = str(why or "")
        item.failed_at = float(now)
        self._failed[item.url] = item
        return replace(item)

    def expire(self, now: float) -> list[SendItem]:
        """넣은 지 30분 이상 지난 항목을 failed 로 옮기고 글은 보존한다."""
        ts = float(now)
        kept: list[SendItem] = []
        expired: list[SendItem] = []
        for item in self._items:
            if ts - item.added_at >= EXPIRE_SECONDS:
                if self._sending_url == item.url:
                    self._sending_url = None
                item.why = "30분 넘음" if not item.why else f"{item.why} (30분 넘음)"
                item.failed_at = ts
                self._failed[item.url] = item
                expired.append(replace(item))
            else:
                kept.append(item)
        self._items = kept
        return expired

    def take_failed(self, url: str) -> SendItem | None:
        """failed 로 옮겨진 항목을 꺼내 돌려준다(글 되살리기)."""
        return self._failed.pop(str(url or "").strip(), None)

    def waiting_urls(self) -> list[str]:
        """대기 중(보내는 중 포함)인 대화 주소 목록을 넣은 순서대로."""
        return [item.url for item in self._items]

    def to_json(self) -> dict:
        """JSON 으로 저장 가능한 dict 로 바꾼다(진행 중 표시는 저장하지 않음)."""
        return {
            "items": [asdict(item) for item in self._items],
            "failed": {url: asdict(item) for url, item in self._failed.items()},
        }

    @classmethod
    def from_json(cls, data: object, now: float) -> "SendQueue":
        """저장한 dict 에서 되살린다. 넣은 지 30분 넘은 것은 failed 로 옮긴다."""
        queue = cls()
        if not isinstance(data, dict):
            return queue
        ts = float(now)
        seen: set[str] = set()
        raw_items = data.get("items")
        if isinstance(raw_items, list):
            for raw in raw_items:
                item = _item_from_dict(raw, ts)
                if item is None or item.url in seen:
                    continue
                seen.add(item.url)
                queue._items.append(item)
        raw_failed = data.get("failed")
        if isinstance(raw_failed, dict):
            for key, raw in raw_failed.items():
                item = _item_from_dict(raw, ts)
                if item is not None:
                    queue._failed[str(key or item.url).strip() or item.url] = item
        elif isinstance(raw_failed, list):
            for raw in raw_failed:
                item = _item_from_dict(raw, ts)
                if item is not None:
                    queue._failed[item.url] = item
        queue.expire(ts)
        return queue
