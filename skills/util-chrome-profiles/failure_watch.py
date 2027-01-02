"""자동 처리 실패를 스레드 안전하게 모아 둔다 (ISSUE-183)."""
from __future__ import annotations
import re
import threading
import time
from datetime import datetime

_LOCK = threading.RLock()
_ITEMS: dict[tuple[str, str], dict] = {}
_LAST_HIT: dict[tuple[str, str, str], float] = {}
_TTL = 12 * 60 * 60
# 처음 보는 이름('이 도메인에서 항상 허용')도 센다. '허용 도메인 보기' 같은 것은 아님
_ALLOW_BUTTON = re.compile(r"허용(?:하기)?$|^(?:always\s+)?allow\b", re.I)

def reset() -> None:
    with _LOCK:
        _ITEMS.clear(); _LAST_HIT.clear()

def who(line: str) -> str:
    """로그 줄이나 프로필 이름 → 메일 없는 짧은 이름. 매니저도 이 함수로 계정을 되찾는다(key_of_short_name)."""
    line = re.sub(r"^(?:실패\s+|성공\s+)", "", line.strip())
    line = re.sub(r"^(Edge|기타) · ", r"\1 ", line)   # ' · ' 에서 자르면 엣지 계정이 모두 'Edge' 하나로 뭉침
    line = re.split(r"\s+[—·→]", line, maxsplit=1)[0]
    line = re.sub(r"\s*\([^()]*@[^()]*\)", "", line)
    line = re.sub(r"\s+\([^()]*\)$", "", line)
    return line.strip() or "이름 모름"

def _hit(feature, name, success, text, now):
    name = who(name); key = (feature, name)
    if success:
        _ITEMS.pop(key, None)
        if feature in ("답 보내기", "맡기기"):
            _ITEMS.pop(("유휴 대기", name), None)
        return
    stamp = (feature, name, text)
    if now - _LAST_HIT.get(stamp, float('-inf')) < 60: return
    _LAST_HIT[stamp] = now
    item = _ITEMS.get(key)
    if item is None or now - item["since"] >= _TTL:
        item = {"id": f"{feature}:{name}:{int(now)}", "feature": feature, "text": text, "names": [name], "count": 0, "since": now}
        _ITEMS[key] = item
    item["count"] += 1

def _resume_text(line: str) -> str:
    return "로그인 풀림" if "로그인 풀림" in line else "이어서 못 함"   # 까닭이 분명하면 그대로(ISSUE-206)

def note(title: str, lines: list[str], now: float | None = None) -> None:
    now = time.time() if now is None else float(now); hits = []
    if title == "권한 요청 자동 허용":
        hits.extend(("권한 허용", x, True, "") for x in lines)
    elif title.startswith("소진 이어서 — "):
        m = re.match(r"소진 이어서 — (.*?):", title)
        if m and "자리 기다림" not in title:
            success = "이어 갈 것 없음" in title or "단추 누름" in title or "보냄 확인" in title
            hits.append(("이어서", m.group(1), success, _resume_text(title)))
    elif title.startswith("소진으로 연 창 이어서 못 함"):
        hits.extend(("이어서", x, False, _resume_text(x)) for x in lines)
    elif title in ("현황판 답 보내기", "맡기기"):
        feature = "답 보내기" if title == "현황판 답 보내기" else "맡기기"
        for x in lines:
            if title == "현황판 답 보내기" and x.startswith("실패 ") and "(답하는 중)" in x:
                continue   # 30초 뒤 다시 보낼 것은 실패로 띄우지 않음(ISSUE-184)
            if x.startswith(("성공 ", "실패 ")): hits.append((feature, x, x.startswith("성공 "), f"{feature} 실패"))
    elif title == "유휴 대기 건너뜀":
        hits.extend(("유휴 대기", x, False, "유휴 대기 건너뜀") for x in lines if "1분 동안 사용 중" in x)
    with _LOCK:
        for feature, name, success, text in hits: _hit(feature, name, success, text, now)

def permission_failed(name: str, reason: str, detail: str = "", now: float | None = None) -> None:
    """권한 허용 실패 한 번. 로그의 '권한 요청 — …' 은 이름이 창 제목이라 여기로 계정 이름을 직접 받는다.
    '문구 못 읽음' 은 실제 허용 단추가 보일 때만 센다(대화 글 속 '허용' 낱말은 실패가 아님, 12-22 20:55)."""
    if not name:
        return
    buttons = str(detail).rpartition("단추:")[2] if "단추:" in str(detail) else ""
    waiting = any(_ALLOW_BUTTON.search(b.strip()) for b in buttons.split(","))
    if reason == "문구 못 읽음" and not waiting:
        return
    with _LOCK:   # 허용 단추가 실제로 보이면 선생님이 누를 것이 있다는 말로(ISSUE-298)
        _hit("권한 허용", name, False, "허용을 기다림" if waiting else "권한 허용 실패",
             time.time() if now is None else float(now))

def check_tasks(rows: list[dict], now: float | None = None) -> None:
    now = time.time() if now is None else float(now)
    with _LOCK:
        for row in rows:
            name = str(row.get("name", "이름 모름")); result = row.get("result")
            overdue = False
            if not row.get("next"):   # 앞으로 돌 일이 없는 한 번짜리가 하루 넘게 지남 — 날마다 알릴 것이 아니다
                try:
                    if now - datetime.fromisoformat(str(row.get("last"))).timestamp() > 86400: continue
                except (TypeError, ValueError, OSError): pass
            try: overdue = now - datetime.fromisoformat(str(row.get("next"))).timestamp() > 3600
            except (TypeError, ValueError, OSError): pass
            _hit("예약 작업", name, result in (0, 267011, 267009) and not overdue, "예약 작업 실패", now)

def active(now: float | None = None) -> list[dict]:
    now = time.time() if now is None else float(now)
    with _LOCK:
        for key, item in list(_ITEMS.items()):
            if now - item["since"] >= _TTL: del _ITEMS[key]
        return [dict(x) for x in _ITEMS.values() if x["feature"] != "권한 허용" or x["count"] >= 2]   # 권한은 2번부터

def acknowledge(item_id: str) -> bool:
    with _LOCK:
        for key, item in list(_ITEMS.items()):
            if item["id"] == item_id:
                del _ITEMS[key]
                return True
    return False


def stuck(name: str, why: str, *, recovered: bool = False, new: bool = True, now: float | None = None) -> None:
    """ISSUE-202 막힘 줄은 창별 감시기가 직접 갱신한다. new=False 면 이미 있는 줄만 고친다('알았음'으로 지운 것은 그대로)."""
    name = who(name)
    key = ("막힘", name)
    with _LOCK:
        if recovered:
            _ITEMS.pop(key, None)
            return
        ts = time.time() if now is None else float(now)
        item = _ITEMS.get(key)
        if item is None:
            if not new:
                return
            item = {"id": f"막힘:{name}:{int(ts)}", "feature": "막힘", "text": str(why),
                    "names": [name], "count": 0, "since": ts}
            _ITEMS[key] = item
        item["text"] = str(why)
        item["count"] = max(1, int(item.get("count") or 0))
