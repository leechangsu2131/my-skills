"""AI 웹 창의 '사용량 일시 중지' 문구에서 다시 쓸 수 있는 시각을 읽고 적어 둔다(ISSUE-005).

    python usage_pause.py --text "일시 중지됨: 무료 사용량은 오후 12:10 이후 다시 제공됩니다. 그때 계속하세요." --name claude-web-3
    python usage_pause.py --list          # 적어 둔 것: 이름 · 다시 쓸 시각 · 남은 시간 (지난 것은 '지금 가능')
    python usage_pause.py --clear claude-web-3

- 읽는 것: "오후 12:10 이후 다시 제공", "12:10 PM 이후", "resets at 3pm", "try again after 12:10 PM", "2시간 후", "in 3 hours" 같은 꼴.
  시각이 지금보다 앞이면 다음 날로 본다.
- 적는 곳: 데이터 폴더 `내 문서\\my-skills-data\\util-chrome-profiles\\pauses.json` — {이름: {"resume": ISO 시각, "seen": 본 시각, "text": 문구 앞 120자}}.
  앱(chrome_profiles.py)이 창 글자를 읽어(ISSUE-004 의 UI 자동화) 이 함수를 부르고, 미리보기에 '⏸ 12:10' 표시·그 시각에 알림을 주는 것은 ISSUE-005.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

LOAD_FAILED = False

import atomic_file
import shared_json
from config_path import shared_file_path

PAUSE_WORDS = re.compile(r"일시\s*중지|사용량|한도|초기화|limit|usage|try again|다시 (제공|사용|시도)|resets?"
                         r"|무료\s*메시지|메시지를?\s*(모두\s*)?(사용|소진)|사용할\s*수\s*없|out of (free )?messages", re.I)

_PCT = re.compile(r"(?<!\d)(\d{1,2})\s*%")
_HARD_PAUSE = re.compile(r"일시\s*중지|모두\s*(사용|소진)|한도(에)?\s*도달|사용할\s*수\s*없"
                         r"|out of (free )?messages|limit reached|exceeded", re.I)

_KO = re.compile(r"(오전|오후)\s*(\d{1,2})(?:\s*[:시]\s*(\d{1,2}))?\s*분?")
_KO24 = re.compile(r"(?<![\d:])(\d{1,2})\s*시(?!간)(?:\s*(\d{1,2})\s*분)?\s*(?:까지|에|이후|부터)")  # '18시까지', '6시 30분에'
_EN = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?\b", re.I)
_24 = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d:])")
_REL_KO = re.compile(r"(\d+)\s*시간(?:\s*(\d+)\s*분)?\s*(?:후|뒤)|(\d+)\s*분\s*(?:후|뒤)")
_REL_EN = re.compile(r"in\s+(\d+)\s*(hours?|hrs?|minutes?|mins?)", re.I)

_MONTHS = {name.lower(): i for i, name in enumerate(("January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"), 1)}
_DATE_KO = r"(?P<ko_month>\d{1,2})\s*월\s*(?P<ko_day>\d{1,2})\s*일"
_DATE_NUM = r"(?<![\d/])(?P<num_month>\d{1,2})/(?P<num_day>\d{1,2})"
_DATE_EN = r"\b(?P<en_month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?P<en_day>\d{1,2})(?:st|nd|rd|th)?"
_DATE_TIME = re.compile(
    rf"(?:{_DATE_KO}|{_DATE_NUM}|{_DATE_EN})(?:\s*\(?[월화수목금토일](?:요일)?\)?)?(?:\s*,?\s*(?:at\s+)?)(?P<clock>(?:오전|오후)\s*\d{{1,2}}(?:\s*[:시]\s*\d{{1,2}})?\s*분?|\d{{1,2}}\s*시(?:\s*\d{{1,2}}\s*분)?|\d{{1,2}}:\d{{2}}|\d{{1,2}}(?::\d{{2}})?\s*[ap]m)", re.I)
_DATE_ONLY = re.compile(rf"{_DATE_KO}|{_DATE_EN}", re.I)   # '3/5 사용' 같은 수는 날짜로 보지 않는다


def _at(now: datetime, hour: int, minute: int) -> datetime | None:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    t = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)  # 이미 지난 시각이면 내일


def _dated_at(match: re.Match, now: datetime) -> datetime | None:
    if match.group("ko_month") is not None:
        month, day = int(match.group("ko_month")), int(match.group("ko_day"))
    elif match.group("num_month") is not None:
        month, day = int(match.group("num_month")), int(match.group("num_day"))
    else:
        month = next(n for name, n in _MONTHS.items() if name.startswith(match.group("en_month").lower()))
        day = int(match.group("en_day"))
    clock = match.group("clock")
    ko = _KO.fullmatch(clock)
    if ko:
        hour, minute = int(ko.group(2)) % 12, int(ko.group(3) or 0)
        hour += 12 if ko.group(1) == "오후" else 0
    else:
        en = _EN.fullmatch(clock)
        if en:
            hour, minute = int(en.group(1)) % 12, int(en.group(2) or 0)
            hour += 12 if en.group(3).lower() == "p" else 0
        else:
            h24 = _KO24.fullmatch(clock)
            if h24:
                hour, minute = int(h24.group(1)), int(h24.group(2) or 0)
            else:
                hm = _24.fullmatch(clock)
                if hm:
                    hour, minute = int(hm.group(1)), int(hm.group(2))
                else:
                    return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    try:
        candidate = now.replace(month=month, day=day, hour=hour, minute=minute, second=0, microsecond=0)
    except ValueError:
        return None
    if candidate < now - timedelta(days=183):
        try:
            candidate = candidate.replace(year=now.year + 1)
        except ValueError:
            return None
    return candidate if candidate > now else None


def has_date(text: str) -> bool:
    """날짜와 시각이 한 덩어리로 이어진 안내 문구인가."""
    return bool(text and _DATE_TIME.search(text))


def when_text(resume: datetime, now: datetime) -> str:
    """사용자에게 보여 줄 풀림 시각(오늘은 기존 표기 유지)."""
    if resume.date() == now.date():
        return f"{resume:%H:%M}"
    if resume.date() == now.date() + timedelta(days=1):
        return f"내일 {resume:%H:%M}"
    return f"{resume:%m/%d %H:%M}"


def find_resume(text: str, now: datetime | None = None) -> datetime | None:
    """문구에서 다시 쓸 수 있는 시각. 일시 중지·한도 문구가 아니거나 시각이 없으면 None."""
    now = now or datetime.now()
    if not text or not PAUSE_WORDS.search(text):
        return None
    dated = _DATE_TIME.search(text)
    if dated:
        return _dated_at(dated, now)
    if _DATE_ONLY.search(text):  # 날짜만 있거나 날짜와 시각 사이에 다른 말이 낀 경우
        return None
    m = _KO.search(text)
    if m:
        h, mi = int(m.group(2)) % 12, int(m.group(3) or 0)
        return _at(now, h + (12 if m.group(1) == "오후" else 0), mi)
    m = _EN.search(text)
    if m:
        h, mi = int(m.group(1)) % 12, int(m.group(2) or 0)
        return _at(now, h + (12 if m.group(3).lower() == "p" else 0), mi)
    m = _KO24.search(text)
    if m:
        return _at(now, int(m.group(1)), int(m.group(2) or 0))
    m = _REL_KO.search(text)
    if m:
        mins = int(m.group(1) or 0) * 60 + int(m.group(2) or 0) if m.group(1) else int(m.group(3))
        return (now + timedelta(minutes=mins)).replace(second=0, microsecond=0)
    m = _REL_EN.search(text)
    if m:
        n = int(m.group(1))
        mins = n * 60 if m.group(2).lower().startswith("h") else n
        return (now + timedelta(minutes=mins)).replace(second=0, microsecond=0)
    m = _24.search(text)
    if m:
        return _at(now, int(m.group(1)), int(m.group(2)))
    return None


# ---------- 적어 두기 ----------

def store_path() -> Path:
    sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents
                                if (p / "_shared" / "skill_env.py").is_file())))
    from skill_env import data_dir, load_env
    load_env(skill="util-chrome-profiles")
    return shared_file_path("pauses.json", data_dir("util-chrome-profiles"))


def load(path: Path) -> dict:
    global LOAD_FAILED
    value, status = shared_json.read(path, {}, seconds=.3, valid=lambda v: isinstance(v, dict))
    LOAD_FAILED = status == "failed"
    return value if status != "failed" else {}


def classify_usage(text: str) -> tuple[str, int | None]:
    """90% 등 100% 미만 경고인지('warn', pct) 완전 일시 중지인지('pause', None) 나눈다."""
    if text and not _HARD_PAUSE.search(text):
        m = _PCT.search(text)
        if m:
            pct = int(m.group(1))
            if 1 <= pct < 100:
                return "warn", pct
    return "pause", None


def is_warn_entry(entry: dict | None) -> bool:
    if not isinstance(entry, dict):
        return False
    if "kind" in entry:
        return entry["kind"] == "warn"
    return classify_usage(entry.get("text", ""))[0] == "warn"


# 풀림 시각 없이 '계속' 단추만 있는 소진 안내(12-22 신고 '창수 계정 소진되었는데 모름', ISSUE-180):
# '무료 사용량이 소진되어 일시 중지되었습니다. 계속하면 Claude가 멈춘 지점부터 이어서 진행합니다. [계속]'
NO_TIME_SPENT = re.compile(r"사용량이?\s*(?:모두\s*)?소진되어\s*일시\s*중지|계속하면\s*Claude\s*가?\s*멈춘\s*지점부터"
                           r"|usage\s+(?:has\s+been\s+)?(?:exhausted|used\s+up).{0,40}paused", re.I)


def is_no_time_spent(text: str) -> bool:
    """풀림 시각 없는 소진 안내인가 — 시각을 모르니 '지금 풀림'으로 적어 소진 목록·이어서에 넣는다(ISSUE-180)."""
    if not text or len(text) > 200 or any(q in text for q in ('`', '"', "'", "“", "‘")):   # 대화 속 인용(작업자 글)은 빼고 짧은 안내만
        return False
    return not has_date(text) and bool(NO_TIME_SPENT.search(text)) and find_resume(text) is None


def record(path: Path, name: str, text: str, now: datetime | None = None) -> datetime | None:
    """문구에서 시각을 찾으면 적고 그 시각을 돌려준다. 못 찾으면 아무것도 안 적음.
    시각 없는 소진 안내(NO_TIME_SPENT)는 지금 시각으로 적고 'no_time' 표시(ISSUE-180)."""
    now = now or datetime.now()
    deadline = shared_json.time.monotonic() + .3
    resume = find_resume(text, now)
    no_time = resume is None and is_no_time_spent(text)
    if no_time:
        resume = now.replace(second=0, microsecond=0)
    if resume is None:
        return None
    global LOAD_FAILED
    data, status = shared_json.read(path, {}, seconds=max(0, deadline - shared_json.time.monotonic()), valid=lambda v: isinstance(v, dict))
    if status == "failed":
        LOAD_FAILED = True
        return None
    kind, pct = classify_usage(text)
    entry = {"resume": resume.isoformat(timespec="minutes"), "seen": now.isoformat(timespec="minutes"),
             "text": " ".join(text.split())[:120], "kind": kind}
    if pct is not None:
        entry["pct"] = pct
    if no_time:
        entry["no_time"] = True
    data[name] = entry
    end = deadline
    stage = Path(tempfile.gettempdir()) / f"pauses-{os.getpid()}-{id(data)}.json"
    try:
        while True:
            try:
                atomic_file.write_text(stage, json.dumps(data, ensure_ascii=False, indent=1))
                os.replace(stage, path)
                break
            except PermissionError:
                if shared_json.time.monotonic() >= end:
                    return None
                shared_json.time.sleep(shared_json.random.uniform(.005, .03))
    except OSError:
        return None
    finally:
        try:
            stage.unlink(missing_ok=True)
        except OSError:
            pass
    LOAD_FAILED = False
    return resume


def due(data: dict, now: datetime | None = None) -> list[tuple[str, datetime, bool]]:
    """(이름, 다시 쓸 시각, 지금 가능한지) — 빠른 시각부터."""
    now = now or datetime.now()
    out = []
    for name, v in data.items():
        try:
            t = datetime.fromisoformat(v["resume"])
        except (KeyError, ValueError):
            continue
        out.append((name, t, t <= now))
    return sorted(out, key=lambda x: x[1])


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="AI 웹 창 사용량 일시 중지 시각 적기")
    ap.add_argument("--text", help="창에 뜬 문구")
    ap.add_argument("--name", default="창", help="어느 창·작업자인지(예: claude-web-3)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--clear")
    a = ap.parse_args(argv)
    path = store_path()
    if a.text:
        t = record(path, a.name, a.text)
        if t is None:
            print("다시 쓸 시각을 못 찾았어요.")
            return 1
        print(f"⏸ {a.name}: {t:%m-%d %H:%M} 부터 다시 쓸 수 있어요 — 적어 둠")
    if a.clear:
        data, status = shared_json.read(path, {}, seconds=.3, valid=lambda v: isinstance(v, dict))
        if status == "failed":
            print("일시 중지 기록을 읽지 못해 지우지 않았어요.")
            return 1
        data.pop(a.clear, None)
        try:
            shared_json.write(path, json.dumps(data, ensure_ascii=False, indent=1), seconds=.3)
        except OSError:
            print("일시 중지 기록을 저장하지 못했어요.")
            return 1
    if a.list or not (a.text or a.clear):
        now = datetime.now()
        rows = due(load(path), now)
        if not rows:
            print("적어 둔 일시 중지가 없어요.")
        for name, t, ok in rows:
            left = "지금 가능" if ok else f"{int((t - now).total_seconds() // 60)}분 남음"
            print(f"{'▶' if ok else '⏸'} {name}  {t:%m-%d %H:%M}  ({left})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
