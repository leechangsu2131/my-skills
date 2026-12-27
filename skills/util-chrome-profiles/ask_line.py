"""세로줄 '답할 것' 줄의 짧은 글 — 할 일(합칠까요·정하기·돌리기·전하기·확인)을 맨 앞에 (ISSUE-233).

줄은 스무 글자쯤에서 잘리는데 '이미 드라이브에 저장되니 결과를 붙이…'처럼 물음의 앞머리만 보여 무엇을 하라는지 몰랐다.
글을 새로 짓지 않고, 답에 있는 말에서 할 일을 가려 앞에 놓기만 한다. 온전한 물음은 풍선 도움말과 답 카드에 그대로 있다.
"""
from __future__ import annotations

import functools
import re

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_MERGE_RE = re.compile(r"((?:MR|PR)?\s*[!#]\s*\d+)?[^.?!\n]{0,20}?(?:합칠까요|합쳐도\s*(?:될까요|되나요|되는지|괜찮)|병합할까요|머지할까요)")
_TELL_RE = re.compile(r"(?:claude-web-)?(\d{3,4})\s*(?:세션|대화|창)?\s*(?:에게|께|에)?\s*[“\"「]([^”\"」]{2,80})[”\"」]")
_DECIDE_RE = re.compile(r"\s*(?:을|를)?\s*(?:정해|골라|선택해|결정해)\s*(?:주세요|주시면)|\s*(?:을|를)?\s*(?:정하시면|고르시면|결정하시면)")
_LOOK_RE = re.compile(r"\s*(?:을|를)?\s*(?:확인해|봐|살펴봐)\s*주(?:세요|시면)")
_TRY_RE = re.compile(r"[어아여해러려워와켜]$")   # '찍어 봐 주세요' — 보는 것이 아니라 해 보는 것(ISSUE-239, 187)
_OFFER_RE = re.compile(r"원하시면,?\s*(\S.{5,})")   # 안 해도 되는 제안 — '원하시면'부터가 할 말(ISSUE-239, 161)
_STATUS_NEXT_RE = re.compile(r"^\[상태\].*?/\s*다음:\s*(?!없음)(.{4,}?)\s*(?:/\s*막힘:|$)")   # 보고 줄뿐이면 '다음'이 할 일(ISSUE-239, 160)
_PLACE_RE = re.compile(r"^.{2,60}?(?:에서|열어)\s+(?=\S.{5,})")   # '시트 … 행 점검 기록에서 ' — 어디서 하는지는 풍선에
_LEAD_RE = re.compile(r"^(?:\((?:먼저|선생님[^)]*)\)|선생님(?:이|께서)?|그리고|또|다만|혹시)\s*")


# '해주실 일' · '교사가 정할 것은 두 가지입니다.' · '아직 남은 일 (선생님이 확인하실 것)' — 그 아래 • 목록이 할 일이다
_TODO_HEAD_RE = re.compile(r"^(?!\s*[•◦\-*])(?=.*(?:교사|선생님|사용자|주실|하실))(?=.{3,45}$).*(?:할|하실|주실|해줄|정할)\s*(?:일|것)|^\s*(?:결정해|골라|정해)\s*주세요\s*$")
_SAVED_PLUGIN_RE = re.compile(
    r"(?:플러그인/|스킬/)([^\s/]+)\s+(?:업데이트됨|저장됨|추가됨).*?"
    r"(?:위 카드에서\s*\1\s*수정안을 확인해 주세요\.).*?저장을 누르셔야 반영됩니다\.\s*$", re.S
)


def saved_card_finished(text: str) -> bool:
    """저장 완료 카드 안내만 끝났고 뒤에 새 물음은 없는 답인지."""
    cleaned = str(text or "").strip()
    if not _SAVED_PLUGIN_RE.search(cleaned):
        return False
    tail = cleaned[_SAVED_PLUGIN_RE.search(cleaned).end():]
    return not re.search(r"[^\n.!?]*\?", tail)


@functools.lru_cache(maxsize=512)
def todo_items(full: str) -> tuple[str, ...]:
    """목록까지 온전한 답에서 선생님 할 일 목록(맨 끝 묶음). 그런 묶음이 없으면 ()."""
    lines = [ln.strip() for ln in str(full or "")[-4000:].splitlines()]
    for i in range(len(lines) - 1, -1, -1):
        if not _TODO_HEAD_RE.search(lines[i]):
            continue
        items = []
        for line in lines[i + 1:]:
            if not line.startswith("•"):
                if line:
                    break
                continue
            item = _clean(line.lstrip("•").split("◦")[0])
            if item and not item.startswith("없"):
                items.append(item)
        if items:
            return tuple(items)
    return ()


def _clean(text: str) -> str:
    text = _LEAD_RE.sub("", " ".join(text.split()).strip(" ·:,-*`"))
    return text.strip(" ·:,-*`")


def _object(sentence: str, end: int) -> str:
    """할 일 말 앞의 무엇 — 자리를 알리는 말('…에서')은 뺀다."""
    head = _clean(sentence[:end])
    return _clean(_PLACE_RE.sub("", head, count=1))


@functools.lru_cache(maxsize=512)
def short_ask(ask: str, commands: int = 0) -> str:
    """물음 글 → '정하기: 1월 11일 재점검을 3월 판단과 합칠지'. 무엇을 하라는지 못 가리면 글 그대로."""
    ask = " ".join(str(ask or "").split())
    if commands:
        return f"명령 {commands}개 돌리기" if commands > 1 else "명령 돌리기"
    if not ask:
        return ""
    if re.search(r"돌렸(?:어|습니다|다고)[”\"」]?(?:라고)?", ask):
        return "명령 돌리고 알려 주기"
    m = _STATUS_NEXT_RE.search(ask)
    if m:
        return m.group(1).strip(" .")
    m = _TELL_RE.search(ask)
    if m:
        return f"{m.group(1)}에게 전하기: {_clean(m.group(2))}"
    m = _MERGE_RE.search(ask)
    if m:
        return _clean(f"합칠까요? {(m.group(1) or '').strip()}")
    for sentence in reversed([s for s in _SENTENCE_RE.split(ask) if s.strip()]):
        for word, pattern in (("정하기", _DECIDE_RE), ("확인", _LOOK_RE)):
            m = pattern.search(sentence)
            if m and word == "확인" and m.group(0).split()[0] == "봐" and _TRY_RE.search(sentence[:m.start()]):
                return f"{_clean(sentence[:m.start()])} 보기"   # 어디서 하는지까지 있어야 뜻이 통한다
            what = _object(sentence, m.start()) if m else ""
            if len(what) >= 4:
                return f"{word}: {what}"
    m = _OFFER_RE.search(ask)
    return f"원하시면: {_clean(m.group(1))}" if m else _clean(ask)


def line(full: str, ask: str, commands: int = 0) -> str:
    """세로줄 한 줄 — 할 일 목록이 있으면 첫 것과 남은 수('합칠까요? #293 외 1')."""
    if saved_card_finished(full) or saved_card_finished(ask):
        return ""
    items = todo_items(full)
    return line_of(items) if items else short_ask(ask, commands)


def line_of(items) -> str:
    """할 일 여럿 → 첫 것 한 줄 + '외 N'."""
    raw = re.sub(r"(?:\s|\n)+(?:DIFF|COPY|편집|복사)\s*$", "", str(items[0]), flags=re.I).strip()
    question = re.search(r"^[^?\n]{1,240}\?", raw)
    first = short_ask(question.group(0) if question else raw)
    if first == items[0]:   # 할 일 말을 못 가렸으면 '무엇: 자세히' 의 앞머리나 첫 문장만
        head = re.split(r":\s", first, maxsplit=1)[0]
        first = head if 4 <= len(head) <= 40 else _SENTENCE_RE.split(first)[0]
    return first + (f" 외 {len(items) - 1}" if len(items) > 1 else "")
