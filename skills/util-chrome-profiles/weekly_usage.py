"""클로드 웹 주간 사용량(ISSUE-292, T304) — 매니저가 이미 읽은 글에서 쓴 %와 초기화 시각만 뽑아 적는다.

읽는 글 두 가지(화면을 더 읽거나 사용량 화면을 열지 않는다):
    「주간 한도의 77%를 사용했습니다」                 → 쓴 77%
    「주간 메시지 한도에 도달했습니다. 한도는 12월 27일 오전 10:00에 초기화됩니다.」 → 쓴 100%, 초기화 시각

적는 곳: pauses.json 과 같은 공유 폴더의 weekly_usage.json — {계정 키: {pct, read_at, reset, least?}}. 대화 글은 안 적는다.
least 는 '90% 이상'처럼 아래 끝만 아는 값(남은 양은 '10% 이하').
reset 은 안내에서 **실제로 읽은** 시각만 적는다. 지난 뒤의 7일 뒤 시각은 볼 때마다 셈하고 '추정'으로 표시한다.

보는 법: python weekly_usage.py <weekly_usage.json 경로>
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from functools import reduce
from pathlib import Path
from urllib.parse import urlsplit

import atomic_file
import usage_pause

FILE_NAME = "weekly_usage.json"
WEEK = timedelta(days=7)
SOON = timedelta(hours=48)
MAX_AHEAD = timedelta(days=8)   # 주간 초기화는 7일 안 — 더 먼 날짜는 옛 안내가 다음 해로 넘어간 것
TAIL_CHARS, TAIL_LINES = 6000, 60   # 안내는 입력칸 근처에 뜬다. 화면 스레드에서 도니 끝부분만 본다

# 줄 **전체**가 안내 꼴일 때만 읽는다. 대화 속 인용·설명은 앞뒤에 다른 말이 붙는다 — 애매하면 안 적는다
_WHEN = (r"\d{1,2}월\s*\d{1,2}일(?:\s*\([월화수목금토일]\))?\s*(?:오전|오후)\s*"
         r"\d{1,2}(?::\d{2}|\s*시(?:\s*\d{1,2}\s*분)?)")
_STAMP = r"(?:\d{1,2}월\s*\d{1,2}일\s*)?(?:(?:오전|오후)\s*\d{1,2}:\d{2}\s*)?"   # 앞에 붙는 것은 시각·날짜뿐
_NOTICE = rf"(?:업그레이드|(?:한도는\s*)?{_WHEN}에\s*초기화(?:됩니다)?\.?)"            # 뒤에 붙는 것은 정해진 안내뿐
_PCT_LINE = re.compile(rf"{_STAMP}주간\s*한도의\s*(?P<pct>\d{{1,3}})\s*%를\s*사용했습니다\.?(?:\s*[·∙|]\s*{_NOTICE})*")
# '주간 사용량 제한의 90% 이상 사용됨 · …에 초기화(업그레이드)' — **추정, 진짜 글은 못 봄**. 5시간 안내의 틀을 옮긴 것
_LEAST_LINE = re.compile(
    rf"{_STAMP}주간\s*사용량\s*제한의\s*(?P<pct>\d{{1,3}})\s*%\s*이상\s*사용됨\s*·\s*"
    rf"(?P<when>{_WHEN}|(?:오전|오후)\s*\d{{1,2}}:\d{{2}})에\s*초기화\s*(?:업그레이드)?")
_LIMIT_LINE = re.compile(
    r"(?:업그레이드하고\s*계속\s*채팅하기\s*[—–-]?\s*)?주간\s*(?:메시지\s*|사용량\s*)?한도에\s*도달했습니다\."
    rf"\s*한도는\s*{_WHEN}에\s*초기화(?:됩니다|되며)\.?"
    r"(?:,?\s*또는\s*업그레이드하여\s*더\s*높은\s*한도를\s*이용하실\s*수\s*있습니다\.?)?")

_last_seen: dict[tuple[str, str], tuple] = {}   # 같은 값을 다시 읽으면 파일도 안 연다
_unreadable: set[str] = set()                   # '못 읽음'을 이미 로그에 남긴 파일


def parse(text: str | None, pause_line: str | None = None, now: datetime | None = None) -> tuple | None:
    """글에서 (쓴 %, 초기화 시각 또는 None). '이상' 꼴이면 뒤에 True. 안내 줄이 없으면 None. 인용·설명 속 문구는 안 믿는다(줄 전체 꼴만)."""
    now = now or datetime.now()
    lines = [pause_line.strip()] if pause_line and "주간" in pause_line else []
    if text and "주간" in text[-TAIL_CHARS:]:
        tail = [ln.strip() for ln in text[-TAIL_CHARS:].splitlines() if ln.strip()]
        lines += tail[-TAIL_LINES:]
    found = None
    for i, line in enumerate(lines):
        if len(line) >= 300:
            continue
        for joined in (line, " ".join(lines[i:i + 2])):   # 한도 안내는 두 줄로 넘어가기도 한다
            if _LIMIT_LINE.fullmatch(joined):
                reset = _reset_in(joined, now)
                if reset:   # 지난 날짜는 지금 한도라고 볼 근거가 없다
                    return 100, reset
        m = _LEAST_LINE.fullmatch(line)
        if m and 0 <= int(m.group("pct")) <= 100:
            when = m.group("when")
            reset = _reset_in(when + "에 초기화", now)
            if reset or "월" not in when:   # 적힌 날짜가 지났으면 옛 안내. 시각만 있으면 초기화는 모름
                found = (int(m.group("pct")), reset, True)
        m = _PCT_LINE.fullmatch(line)
        if m and 0 <= int(m.group("pct")) <= 100:
            found = (int(m.group("pct")), _reset_in(line, now))   # 아래쪽(나중) 줄이 이긴다
    return found


def _reset_in(line: str, now: datetime) -> datetime | None:
    if not usage_pause.has_date(line):
        return None
    reset = usage_pause.find_resume(line, now)
    return reset if reset and reset - now <= MAX_AHEAD else None


def _time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _valid_until(read_at: datetime, reset: datetime | None) -> datetime:
    """read_at 에 읽은 % 가 언제까지 맞나 — 그 뒤 첫 초기화. 초기화를 모르면 7일."""
    if not reset:
        return read_at + WEEK
    while reset <= read_at:
        reset += WEEK
    return reset


def _same_week(older: dict, newer: dict) -> bool:
    read_at, later = _time(older["read_at"]), _time(newer["read_at"])
    old_reset, new_reset = _time(older.get("reset")), _time(newer.get("reset"))
    if new_reset and read_at < new_reset - WEEK:
        return False
    return later < _valid_until(read_at, old_reset or new_reset)


def combine(a: dict | None, b: dict) -> dict:
    """두 기록을 하나로 — 적을 때와 두 PC 를 합칠 때 모두 이 규칙.
    같은 주: 높은 값(같으면 먼저 읽은 것). 쓴 양은 줄지 않는다.
    다른 주: 새로 읽은 쪽. 다만 초기화 시각 없이 똑같은 % 면 열어 둔 옛 창으로 보고 앞 기록."""
    if not isinstance(a, dict) or not _time(a.get("read_at")):
        return b
    older, newer = sorted((a, b), key=_order)
    if _same_week(older, newer):
        win = newer if newer["pct"] > older["pct"] else older
    else:
        stale = newer["pct"] == older["pct"] and newer.get("reset") in (None, older.get("reset"))
        win = older if stale else newer
    resets = [e["reset"] for e in (older, newer) if _time(e.get("reset"))]
    out = {"pct": win["pct"], "read_at": win["read_at"], "reset": max(resets) if resets else None}
    if win.get("least"):
        out["least"] = True
    return out


def _order(entry: dict) -> tuple:
    return (_time(entry["read_at"]), entry["pct"], entry.get("reset") or "", bool(entry.get("least")))


def _read(path: Path) -> dict | None:
    """없으면 {}, 있는데 못 읽으면 None('비었음'이 아니라 '모름' — 덮어쓰지 않는다)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load(path: Path) -> dict:
    """계정 키 → {pct, read_at, reset}. OneDrive 충돌 사본(weekly_usage-<PC>.json)도 합쳐 읽는다."""
    found: dict[str, list] = {}
    for p in [path, *path.parent.glob(f"{path.stem}-*{path.suffix}")]:
        for key, entry in (_read(p) or {}).items():
            if isinstance(entry, dict) and _time(entry.get("read_at")) and isinstance(entry.get("pct"), int):
                found.setdefault(key, []).append(entry)
    # 읽은 시각 순으로 접는다 — 파일이 셋 이상이어도 파일 순서와 상관없이 같은 결과
    return {key: reduce(combine, sorted(entries, key=_order), None) for key, entries in found.items()}


def record(path: Path, key: str, pct: int, reset: datetime | None = None, now: datetime | None = None,
           least: bool = False) -> dict | None:
    """읽은 값을 적는다. 바뀐 게 없으면 쓰지 않고 None, 썼으면 그 기록."""
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    data = _read(path)
    if data is None:
        raise ValueError(f"{path.name} 을 지금 못 읽어 안 씀")
    old = data.get(key)
    if not (isinstance(old, dict) and _time(old.get("read_at")) and isinstance(old.get("pct"), int)):
        old = None
    seen = {"pct": pct, "read_at": now.isoformat(timespec="minutes"),
            "reset": reset.isoformat(timespec="minutes") if reset else None}
    if least:
        seen["least"] = True
    entry = combine(old, seen)
    if entry == old:
        return None
    data[key] = entry
    atomic_file.write_text(path, json.dumps(data, ensure_ascii=False, indent=1))
    return entry


def _is_claude(url) -> bool:
    """호스트가 claude.ai 인가. 주소창 글은 'claude.ai/chat/…' 처럼 앞부분이 빠지기도 한다."""
    url = str(url or "").strip()
    if not url:
        return False
    parts = urlsplit(url if "://" in url else "https://" + url)
    return parts.scheme in ("http", "https") and parts.hostname in ("claude.ai", "www.claude.ai")


def note(pause_path: Path, key: str, result: dict, log=None, now: datetime | None = None) -> dict | None:
    """매니저가 창 하나를 읽은 결과를 넘기는 자리. 새로 적었을 때만 기록을 돌려준다. 실패해도 매니저를 안 멈춘다.
    key 는 'acct:이메일'·'edge:acct:이메일'만 — 이메일을 모르는 프로필은 폴더 이름이라 다른 PC 의 다른 계정과 섞인다."""
    try:
        if not str(key).startswith(("acct:", "edge:acct:")) or not _is_claude(result.get("url")):
            return None
        now = now or datetime.now()
        found = parse(result.get("text"), result.get("pause_line"), now)
        if not found:
            return None
        path = Path(pause_path).with_name(FILE_NAME)
        last = _last_seen.get((str(path), key))
        if last == found:
            return None
        if _read(path) is None:
            if str(path) not in _unreadable and log:
                log(f"주간 사용량 파일을 못 읽어 안 적음: {path.name} (ISSUE-292)", [])
            _unreadable.add(str(path))
            return None
        _unreadable.discard(str(path))
        entry = record(path, key, found[0], found[1], now, *found[2:])
        _last_seen[(str(path), key)] = found
        return entry
    except (OSError, ValueError, TypeError, KeyError):
        return None   # 못 적으면 _last_seen 에 안 남아 다음 읽기에 다시 해 본다


def view(entry: dict | None, now: datetime | None = None) -> dict:
    """지금 기준 {pct(모르면 None), read_at, reset(모르면 None), estimated}. 초기화가 지난 % 는 버리고 7일 뒤를 추정."""
    now = now or datetime.now()
    entry = entry if isinstance(entry, dict) else {}
    read_at, reset = _time(entry.get("read_at")), _time(entry.get("reset"))
    pct = entry.get("pct") if isinstance(entry.get("pct"), int) else None
    if not read_at or (pct is not None and now >= _valid_until(read_at, reset)):
        pct = None
    estimated = False
    while reset and reset <= now:
        reset, estimated = reset + WEEK, True
    return {"pct": pct, "read_at": read_at, "reset": reset, "estimated": estimated, "least": bool(entry.get("least"))}


def left_if_soon(v: dict, now: datetime) -> int | None:
    """48시간 안에 초기화되고 남은 양을 알 때만 남은 %. 그 밖(모름·다 씀 포함)은 None."""
    if v["pct"] is None or v["pct"] >= 100 or not v["reset"] or v["reset"] - now > SOON:
        return None
    return 100 - v["pct"]


def label(v: dict) -> str:
    bound = " 이하" if v.get("least") else ""
    text = f"주간 {100 - v['pct']}%{bound} 남음({v['read_at']:%m-%d %H:%M} 읽음)" if v["pct"] is not None else "주간 모름"
    if v["reset"]:
        text += f" · {v['reset']:%m-%d %H:%M} 초기화" + ("(추정)" if v["estimated"] else "")
    return text


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    rows = load(Path(sys.argv[1]))
    for name, item in sorted(rows.items()):
        print(f"{name}: {label(view(item))}")
    if not rows:
        print("적어 둔 주간 사용량이 없어요.")
