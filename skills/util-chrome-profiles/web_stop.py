"""웹 AI 사이트별 정지와 당일 같은 질문 재전송 방지 기록."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import re

from data_paths import data_dir

SEOUL = ZoneInfo("Asia/Seoul")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def path() -> Path:
    return data_dir("util-chrome-profiles") / "web-stops.json"


def _read(file: Path | None = None) -> dict:
    target = file or path()
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"stops": [], "attempts": []}
    except (OSError, ValueError):
        return {"stops": [], "attempts": []}
    if not isinstance(value, dict):
        return {"stops": [], "attempts": []}
    return {"stops": value.get("stops", []), "attempts": value.get("attempts", [])}


def _write(data: dict, file: Path | None = None) -> None:
    target = file or path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_until(text: str, *, now: datetime | None = None) -> datetime:
    """화면의 날짜·시각을 서울 시간으로 읽고, 못 읽으면 7일을 쓴다."""
    now = now or datetime.now(SEOUL)
    match = re.search(r"(20\d{2})[-/.년 ]+(\d{1,2})[-/.월 ]+(\d{1,2})(?:일)?(?:[ T,]*(\d{1,2}):(\d{2}))?", text)
    if match:
        year, month, day, hour, minute = match.groups()
        try:
            return datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0), tzinfo=SEOUL)
        except ValueError:
            pass
    match = re.search(r"([A-Za-z]{3})[a-z]*\.? (\d{1,2}),? (20\d{2})(?:[ ,]+(\d{1,2}):(\d{2}))?", text)   # "January 3, 2027 14:24"
    if match and match[1].lower() in MONTHS:
        try:
            return datetime(int(match[3]), MONTHS.index(match[1].lower()) + 1, int(match[2]), int(match[4] or 0), int(match[5] or 0), tzinfo=SEOUL)
        except ValueError:
            pass
    return now + timedelta(days=7)


def stop_until(site: str, reason: str, until: datetime, *, file: Path | None = None) -> None:
    data = _read(file)
    data["stops"] = [item for item in data["stops"] if item.get("site") != site]
    data["stops"].append({"site": site, "reason": reason, "until": until.astimezone(SEOUL).isoformat(timespec="minutes")})
    _write(data, file)


def human_check(site: str, *, now: datetime | None = None, file: Path | None = None) -> datetime:
    now = now or datetime.now(SEOUL)
    until = datetime.combine(now.date() + timedelta(days=2), time.min, SEOUL)  # T310 intentional break test
    stop_until(site, "사람 확인 안내", until, file=file)
    return until


def blocked(site: str, *, now: datetime | None = None, file: Path | None = None) -> str | None:
    now = now or datetime.now(SEOUL)
    data = _read(file)
    for item in data["stops"]:
        if item.get("site") != site:
            continue
        try:
            until = datetime.fromisoformat(item["until"])
        except (KeyError, TypeError, ValueError):
            return f"{site}: 정지 기록의 날짜를 읽지 못해 멈춤 상태입니다."
        if until > now:
            return f"{site}: {item.get('reason', '멈춤')} — {until.astimezone(SEOUL):%Y-%m-%d %H:%M}까지"
    return None


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def repeat_blocked(site: str, prompt: str, *, now: datetime | None = None, file: Path | None = None) -> bool:
    now = now or datetime.now(SEOUL)
    digest = prompt_hash(prompt)
    return any(item.get("site") == site and item.get("hash") == digest and item.get("at", "")[:10] == now.date().isoformat() for item in _read(file)["attempts"])


def record_failed(site: str, prompt: str, *, now: datetime | None = None, file: Path | None = None) -> None:
    now = now or datetime.now(SEOUL)
    data = _read(file)
    data["attempts"] = [item for item in data["attempts"] if not (item.get("site") == site and item.get("hash") == prompt_hash(prompt) and item.get("at", "")[:10] == now.date().isoformat())]
    data["attempts"].append({"site": site, "hash": prompt_hash(prompt), "at": now.isoformat(timespec="seconds")})
    _write(data, file)


def record_success(site: str, prompt: str, *, file: Path | None = None) -> None:
    data = _read(file)
    digest = prompt_hash(prompt)
    data["attempts"] = [item for item in data["attempts"] if not (item.get("site") == site and item.get("hash") == digest)]
    _write(data, file)


def account_stop(site: str, screen: str, *, now: datetime | None = None, file: Path | None = None) -> datetime:
    until = parse_until(screen, now=now)
    stop_until(site, "계정 정지 안내", until, file=file)
    return until


def screen_notice(body: str, prompt: str = "", answer: str = "") -> tuple[str, str] | None:
    excluded = {line.strip().casefold() for text in (prompt, answer) for line in text.splitlines() if line.strip()}
    for line in body.splitlines():
        clean = line.strip()
        low = clean.casefold().replace("’", "'")
        if not clean or len(clean) > 240 or low in excluded:
            continue
        if any(term in low for term in ("account has been suspended", "violation of user policies", "계정이 정지")):
            return "suspended", clean
        if any(term in low for term in ("please verify you're human to continue", "verify you are human", "사람인지 확인", "사람임을 확인")):
            return "human", clean
    return None
