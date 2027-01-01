"""클로드 웹 주간 사용량(ISSUE-292, T304) — 매니저가 이미 읽은 글에서 쓴 %와 초기화 시각만 뽑아 적는다.

읽는 글 두 가지(화면을 더 읽거나 사용량 화면을 열지 않는다):
    「주간 한도의 77%를 사용했습니다」                 → 쓴 77%
    「주간 메시지 한도에 도달했습니다. 한도는 12월 27일 오전 10:00에 초기화됩니다.」 → 쓴 100%, 초기화 시각

적는 곳: pauses.json 과 같은 공유 폴더의 weekly_usage.json — {계정 키: {pct, read_at, reset}}. 대화 글은 안 적는다.
reset 은 안내에서 **실제로 읽은** 시각만 적는다. 지난 뒤의 7일 뒤 시각은 볼 때마다 셈하고 '추정'으로 표시한다.

보는 법: python weekly_usage.py <weekly_usage.json 경로>
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import atomic_file
import usage_pause

FILE_NAME = "weekly_usage.json"
WEEK = timedelta(days=7)
SOON = timedelta(hours=48)
MAX_AHEAD = timedelta(days=8)   # 주간 초기화는 7일 안 — 더 먼 날짜는 옛 안내가 다음 해로 넘어간 것
TAIL_CHARS, TAIL_LINES = 6000, 60   # 안내는 입력칸 근처에 뜬다. 화면 스레드에서 도니 끝부분만 본다

_BAN = r"주간\s*한도의\s*(?P<pct>\d{1,3})\s*%를\s*사용했습니다\.?"
_REST = r"(?:\s*[·∙|]?\s*(?:업그레이드.{0,60}|.{0,40}초기화.{0,20}))?"
_PCT_LINE = re.compile(rf"^{_BAN}{_REST}$")
_PCT_AFTER_CLOCK = re.compile(rf"(?:오전|오후)\s*\d{{1,2}}:\d{{2}}\s+{_BAN}$")   # 답 끝 시각 뒤에 붙어 읽힌 꼴
_LIMIT_LINE = re.compile(r"^(?:업그레이드하고\s*계속\s*채팅하기\s*[—–-]?\s*)?주간\s*(?:메시지\s*|사용량\s*)?한도에\s*도달했습니다")

_last_seen: dict[tuple[str, str], tuple] = {}   # 같은 값을 다시 읽으면 파일도 안 연다


def parse(text: str | None, pause_line: str | None = None, now: datetime | None = None) -> tuple[int, datetime | None] | None:
    """글에서 (쓴 %, 초기화 시각 또는 None). 안내 줄이 없으면 None. 인용·설명 속 문구는 안 믿는다(줄 전체 꼴만)."""
    now = now or datetime.now()
    lines = [pause_line.strip()] if pause_line and "주간" in pause_line else []
    if text and "주간" in text[-TAIL_CHARS:]:
        tail = [ln.strip() for ln in text[-TAIL_CHARS:].splitlines() if ln.strip()]
        lines += tail[-TAIL_LINES:]
    found = None
    for i, line in enumerate(lines):
        if len(line) >= 300:
            continue
        if _LIMIT_LINE.match(line):
            reset = _reset_in(line, now) or (_reset_in(" ".join(lines[i:i + 2]), now) if i + 1 < len(lines) else None)
            if reset:   # 지난 날짜·시각 없는 줄은 지금 한도라고 볼 근거가 없다
                return 100, reset
            continue
        m = _PCT_LINE.match(line) or _PCT_AFTER_CLOCK.search(line)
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


def _merged_entry(old: dict | None, new: dict) -> dict:
    """두 기록(두 PC) — 읽은 시각이 더 새로운 쪽. 초기화 시각은 더 늦게 읽힌 것을 남긴다."""
    if not isinstance(old, dict) or not _time(old.get("read_at")):
        return new
    keep = new if (new.get("read_at") or "") >= old["read_at"] else old
    resets = [r for r in (old.get("reset"), new.get("reset")) if _time(r)]
    return {**keep, "reset": max(resets) if resets else None}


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
    out: dict = {}
    for p in [path, *sorted(path.parent.glob(f"{path.stem}-*{path.suffix}"))]:
        for key, entry in (_read(p) or {}).items():
            if isinstance(entry, dict) and _time(entry.get("read_at")):
                out[key] = _merged_entry(out.get(key), entry)
    return out


def record(path: Path, key: str, pct: int, reset: datetime | None = None, now: datetime | None = None) -> dict | None:
    """읽은 값을 적는다. 바뀐 게 없으면 쓰지 않고 None, 썼으면 그 기록."""
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    data = _read(path)
    if data is None:
        raise ValueError(f"{path.name} 을 지금 못 읽어 안 씀")
    old = data.get(key) if isinstance(data.get(key), dict) else None
    read_at = _time((old or {}).get("read_at"))
    entry = {"pct": pct, "read_at": now.isoformat(timespec="minutes"),
             "reset": reset.isoformat(timespec="minutes") if reset else None}
    if old and read_at:
        if read_at > now:   # 다른 PC 가 더 새로 읽었다
            return None
        old_reset = _time(old.get("reset"))
        entry["reset"] = entry["reset"] or old.get("reset")
        same_week = now < _valid_until(read_at, old_reset or reset) and not (reset and read_at < reset - WEEK)
        if same_week and isinstance(old.get("pct"), int) and pct <= old["pct"]:
            # 같은 주에 쓴 양은 줄지 않는다 — 안 고쳐진 옛 창을 읽은 것. 값이 같으면 처음 읽은 시각을 둔다
            entry["pct"], entry["read_at"] = old["pct"], old["read_at"]
        elif not same_week and pct == old.get("pct") and reset is None:
            return None   # 초기화가 지났는데 똑같은 % — 열어 둔 창의 지난주 안내
    if entry == old:
        return None
    data[key] = entry
    atomic_file.write_text(path, json.dumps(data, ensure_ascii=False, indent=1))
    return entry


def note(pause_path: Path, key: str, result: dict) -> dict | None:
    """매니저가 창 하나를 읽은 결과를 넘기는 자리. 새로 적었을 때만 기록을 돌려준다. 실패해도 매니저를 안 멈춘다."""
    try:
        url = result.get("url") or ""
        if url and "claude.ai" not in url:
            return None
        found = parse(result.get("text"), result.get("pause_line"))
        if not found:
            return None
        path = Path(pause_path).with_name(FILE_NAME)
        if _last_seen.get((str(path), key)) == found:
            return None
        entry = record(path, key, *found)
        _last_seen[(str(path), key)] = found
        return entry
    except (OSError, ValueError, TypeError):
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
    return {"pct": pct, "read_at": read_at, "reset": reset, "estimated": estimated}


def left_if_soon(v: dict, now: datetime) -> int | None:
    """48시간 안에 초기화되고 남은 양을 알 때만 남은 %. 그 밖(모름·다 씀 포함)은 None."""
    if v["pct"] is None or v["pct"] >= 100 or not v["reset"] or v["reset"] - now > SOON:
        return None
    return 100 - v["pct"]


def label(v: dict) -> str:
    text = f"주간 {100 - v['pct']}% 남음({v['read_at']:%m-%d %H:%M} 읽음)" if v["pct"] is not None else "주간 모름"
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
