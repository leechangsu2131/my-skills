"""영상 장면 캡처 — AI 답에서 시각을 뽑아 그래프·표가 나온 장면을 찍는다 (T303·T309, ISSUE-005).

`yt.py scenes <주소|id> (--from <글 파일> | --clip | 시각… | --all)` · `--keep "1,3-2b,5"`
부품은 cv2·numpy 만 쓴다. 영상 받기·폴더 찾기는 yt.py 것을 인자(yt)로 받아 쓴다.
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BEFORE_SEC = 5          # 물은 시각 몇 초 앞부터
AFTER_SEC = 25          # 몇 초 뒤까지
STEP_SEC = 1
MAX_CANDIDATES = 3      # 1등 + 다른 장면 둘
GRAPH_MIN = 0.16        # 이 점수 아래면 '그래프 없음'
STABLE_DIFF = 4.0       # 앞뒤 장과 평균 밝기 차가 이보다 크면 '바뀌는 중'
SAME_CHANGED = 0.08     # 달라진 화소 비율이 이 아래이고
SAME_EDGES = 0.30       # 어긋난 윤곽 비율이 이 아래면 같은 장면
SURE_MIN = 0.30         # 그래프지만 이 아래면 '확인 필요'
HOLD_SEC = 3            # 물은 시각 뒤 이만큼 더 떠 있는 장면을 '말과 함께·뒤에 나온 장면'으로 본다
LIVE_MAX = 0.30         # 글·선이 있는 칸 가운데 움직이는 칸이 이보다 많으면 사람 화면(한 장 또는 비슷한 장들의 가운데값)
SHOT_MIN = 4            # 이만큼 이어진 화면에서 절반 이상이 사람이면 모두 사람(짧게 뜬 슬라이드는 건드리지 않음)
NEAR_LIVE = 0.20        # 자주 되풀이되는 화면은 이보다만 움직여도 사람 화면
NEAR_DIFF = 12          # 작은 그림의 평균 차이가 이 아래면 '비슷한 장'
RETURNS = 8             # 비슷한 장이 RETURN_GAP 초 넘게 떨어져 이만큼 나오면 '자주 되풀이'
RETURN_GAP = 10
ZONE_SHARE = 0.25       # 슬라이드 장의 이만큼에서 움직이는 칸은 발표자 자리 — 같은 장을 견줄 때 뺀다
SCAN_SHORT = 180        # 이보다 짧은 영상은 작은 화질을 따로 안 받고 그대로 훑는다
MOVED_PIXELS = 0.02     # 한 칸에서 달라진 화소가 이보다 많으면 '움직이는 칸'
GRID = (12, 6)          # 움직임·같은 장을 볼 칸 수(가로, 세로)
SAME_BLOCKS = 0.08      # 안 움직이는 칸 가운데 어긋난 칸이 이 아래면 같은 슬라이드
GAP_MIN = 30            # --all: 이보다 길게 슬라이드가 없으면 「슬라이드 없음」으로 적는다
CROP = (0.06, 0.70)     # 점수를 볼 세로 범위 — 위 제목 띠와 아래 자막·속보 띠는 뺀다
SCORE_WIDTH = 960       # 점수를 잴 가로 크기(더 줄이면 작은 눈금 글자가 사라진다)

# ── ① 글에서 시각과 설명 뽑기 ─────────────────────────────────

_T = r"(?:\d{1,2}:[0-5]\d:[0-5]\d|\d{1,3}:[0-5]\d)"
TIME_RE = re.compile(
    rf"(?<![\d:])(?P<start>{_T})(?![\d:])"
    rf"(?:\s*(?:~|∼|〜|～|-|–|—|부터)\s*(?P<end>{_T})(?![\d:])(?:\s*까지)?)?"
)
CLOCK_BEFORE = re.compile(
    r"(?:오전|오후|새벽|아침|저녁|밤|낮|오늘|어제|내일"
    r"|(?:작성|전송|발송|저장|등록|수정|현재)\s*(?:시각|시간|일시)\s*[:：]?|\b[AaPp]\.?[Mm]\.?"
    r"|\d{4}\s*[-./]\s*\d{1,2}\s*[-./]\s*\d{1,2}\.?(?:\s*\([월화수목금토일]\))?"
    r"|\d{1,2}월\s*\d{1,2}일(?:\s*\([월화수목금토일]\))?"
    r"|(?<![가-힣])(?:총|전체|(?:영상\s*)?길이|분량|러닝\s*타임)\s*[:：]?)[\s,T]*$"   # 영상 길이
)
CLOCK_AFTER = re.compile(r"^\s*(?:[AaPp]\.?[Mm]\.?(?![A-Za-z])|KST\b)")
STARS = "★☆⭐"
PARTICLE_RE = re.compile(r"^(?:에서는|에서|에는|에도|에|부터|까지|쯤에|쯤|경에|경|부근의|부근에서|부근|지점의|지점|근처|무렵|의|:)(?=\s|$)")
LABEL_RE = re.compile(r"^(?:캡처\s*)?(?:시각|시간|타임\s*스탬프|타임|구간|위치|내용|화면|장면|설명|대상)\s*[:：]\s*")
ONLY_LABEL_RE = re.compile(r"(?:캡처\s*)?(?:시각|시간|타임\s*스탬프|타임|구간|위치)")
HEADER_CELLS = {"번호", "순번", "no", "no.", "#", "중요도", "추천", "별점"}


def _seconds(value: str) -> int:
    bits = [int(x) for x in value.split(":")]
    total = 0
    for bit in bits:
        total = total * 60 + bit
    return total


SKIP_RE = re.compile(  # 찍지 말라는 말만. '건너뛰면 생기는 문제' 같은 설명은 남긴다
    r"건너\s*뛰(?:셔|세요|시면|시길|어도|면\s*(?:됩|돼|됨|되))|(?:넘기|넘어가)셔도"
    r"|(?:캡처|찍)(?:할|하실|을|으실)?\s*(?:필요|것)[은는이가]?\s*없"
    r"|(?:찍|캡처하)지\s*(?:마|않(?:아도|으셔))"
)
SKIP_WORDS = re.compile(r"예고편?|광고|협찬|인트로|오프닝|부분|구간|화면|영상|입니다|이며|이라|과|와|및|은|는|[\s·,/()~\-]")


def _skip_desc(desc: str) -> bool:
    """'예고편과 광고' 처럼 설명이 예고편·광고뿐인 줄. '광고 매출 추이'는 남긴다."""
    return bool(re.search(r"예고편|광고", desc)) and not SKIP_WORDS.sub("", desc)


def _times(line: str) -> list[re.Match]:
    """영상 시각만. '오후 6:45', '2027-01-01 18:49' 같은 시계 시각은 뺀다."""
    found = []
    for m in TIME_RE.finditer(line):
        if CLOCK_BEFORE.search(line[: m.start()]) or CLOCK_AFTER.search(line[m.end():]):
            continue
        found.append(m)
    return found


def _plain(line: str) -> str:
    line = re.sub(r"\[([^\]]*)\]\((?:https?://)[^)]*\)", r"\1", line)  # 링크는 글자만
    line = re.sub(r"https?://\S+", " ", line)
    line = re.sub(r"<br\s*/?>", " ", line)
    return line.replace("**", "").replace("__", "").replace("`", "")


def _strip_marker(line: str) -> str:
    return re.sub(r"^\s*(?:>+\s*)?(?:#{1,6}\s*)?(?:(?:[-*+•·▪◦▶]|\d{1,3}[.)]|[①-⑳])\s+)?", "", line)


def _clean(text: str) -> str:
    text = re.sub(f"[{STARS}\ufe0f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    edge = " \t-–—:：,，;/|·•→=~.[]*"
    previous = None
    while previous != text:
        previous = text
        text = LABEL_RE.sub("", text.strip(edge))
        text = "" if ONLY_LABEL_RE.fullmatch(text) else text
        text = PARTICLE_RE.sub("", text).strip()
        text = re.sub(r"^(?:그리고|또는|또|및)\s+", "", text)
        text = re.sub(r"[\s,]+(?:그리고|또는|또|및)$", "", text)
        text = re.sub(r"\(\s*\)", "", text)
        if text[:1] == "(" and text[-1:] == ")" and text.count("(") == 1:
            text = text[1:-1]
        if text.count("(") != text.count(")"):
            text = text.strip("()")
    return text


def _paren_after(line: str, pos: int) -> str | None:
    """pos 바로 뒤의 '(…)' 안 글. 괄호 짝을 맞춰 읽는다."""
    m = re.match(r"\s*[(（]", line[pos:])
    if not m:
        return None
    start, depth = pos + m.end(), 1
    for i in range(start, len(line)):
        if line[i] in "(（":
            depth += 1
        elif line[i] in ")）":
            depth -= 1
            if depth == 0:
                return line[start:i]
    return line[start:]


def _end(m: re.Match) -> int | None:
    """구간의 끝 시각. 시각 하나거나 끝이 앞서면 None."""
    end = _seconds(m["end"]) if m["end"] else 0
    return end if end > _seconds(m["start"]) else None


def _line_items(line: str) -> list[dict]:
    line = _strip_marker(line)
    found = _times(line)
    items = []
    for i, m in enumerate(found):
        prev_end = found[i - 1].end() if i else 0
        next_start = found[i + 1].start() if i + 1 < len(found) else len(line)
        before = line[prev_end: m.start()]
        after = line[m.end(): next_start]
        # '투자 규모(19:49)' 처럼 시각만 괄호 안에 있으면 설명은 앞에 있다
        wrapped = bool(re.search(rf"[(（]\s*[{STARS}]?\s*$", before)) and bool(re.match(r"\s*[)）]", after))
        paren = None if wrapped else _paren_after(line, m.end())
        if i:  # 앞 시각의 설명 괄호는 건너뛴다
            previous_paren = _paren_after(line, prev_end)
            if previous_paren is not None and previous_paren in before:
                before = before.split(previous_paren, 1)[1].lstrip(")）")
        head = re.split(r"[,，;]|(?<=[.!?다요])\s", re.sub(r"[(（]\s*$", "", before.rstrip()))[-1]
        if wrapped:
            desc = _clean(head)
        elif paren is not None:
            desc = _clean(paren)
        else:
            tail = re.sub(r"^\s*[\])）】]", "", after)
            if i + 1 < len(found):
                cut = max(tail.rfind(c) for c in ",，;/")
                if cut >= 0:
                    tail = tail[:cut]
                tail = re.sub(r"[(（\[]\s*$", "", tail.rstrip())
            desc = _clean(tail) or _clean(head)
        around = before[-6:] + after[:6] if len(found) > 1 else line
        items.append({"seconds": _seconds(m["start"]), "end": _end(m), "desc": desc,
                      "star": any(c in around for c in STARS)})
    return items


def _row_items(cells: list[str]) -> list[dict]:
    """표 한 줄. 시각만 든 칸이 있으면 그 칸의 시각을 쓰고 설명은 다른 칸에서."""
    cells = [c.strip() for c in cells]

    def leftover(cell: str) -> str:
        for m in reversed(_times(cell)):
            cell = cell[: m.start()] + " " + cell[m.end():]
        return _clean(cell)

    time_cells = [i for i, c in enumerate(cells) if _times(c) and len(leftover(c)) <= 3]
    if not time_cells:
        time_cells = [i for i, c in enumerate(cells) if _times(c)][:1]
    if not time_cells:
        return []

    def useful(i: int) -> str:
        text = _clean(cells[i])
        if i in time_cells or text.casefold() in HEADER_CELLS or re.fullmatch(r"[\d\s.,]*|상|중|하|[-—]+", text):
            return ""
        return text

    first = time_cells[0]
    own = leftover(cells[first])
    order = list(range(first + 1, len(cells))) + list(range(first - 1, -1, -1))
    desc = own if len(own) > 3 else next((useful(i) for i in order if useful(i)), "")
    star = any(s in c for c in cells for s in STARS)
    return [{"seconds": _seconds(m["start"]), "end": _end(m), "desc": desc, "star": star}
            for i in time_cells for m in _times(cells[i])]


def parse_scene_text(text: str) -> list[dict]:
    """AI 답 전체 → [{seconds, end, desc, star}] (시각 순, 같은 시각은 하나, 설명은 긴 쪽).

    「건너뛰셔도」처럼 찍지 말라는 문장과 설명이 예고편·광고뿐인 시각은 뺀다.
    """
    lines = [_plain(x) for x in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    found: dict[int, dict] = {}
    for n, line in enumerate(lines):
        stripped = line.strip()
        if SKIP_RE.search(stripped):  # 표 줄은 통째로, 글은 그 문장만
            if "\t" in stripped or stripped.startswith("|"):
                continue
            line = " ".join(x for x in re.split(r"(?<=[.!?。])\s+", stripped) if not SKIP_RE.search(x))
            stripped = line.strip()
        if "\t" in stripped:
            items = _row_items(stripped.split("\t"))
        elif stripped.startswith("|"):
            items = _row_items(stripped.strip("|").split("|"))
        else:
            items = _line_items(line)
        if len(items) == 1 and not items[0]["desc"]:  # 시각 한 줄, 설명은 다음 줄
            following = next((x for x in lines[n + 1:] if x.strip()), "")
            if following and not _times(following) and not following.strip().startswith(("|", "#")):
                items[0]["desc"] = _clean(_strip_marker(following))
        for item in items:
            if _skip_desc(item["desc"]):
                continue
            old = found.get(item["seconds"])
            if old is None:
                found[item["seconds"]] = item
            else:
                old["star"] = old["star"] or item["star"]
                old["end"] = max(old["end"] or 0, item["end"] or 0) or None
                if len(item["desc"]) > len(old["desc"]):
                    old["desc"] = item["desc"]
    return [found[k] for k in sorted(found)]


def read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def read_clipboard() -> str:
    if os.name == "nt":
        command = ["powershell", "-NoProfile", "-Command",
                   "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"]
    elif sys.platform == "darwin":
        command = ["pbpaste"]
    else:
        command = ["xclip", "-selection", "clipboard", "-o"]
    result = subprocess.run(command, capture_output=True, timeout=30)
    if result.returncode:
        raise OSError("클립보드를 읽지 못함")
    return result.stdout.decode("utf-8-sig", errors="replace")


# ── ② 장면 고르기 ─────────────────────────────────────────────

def _score_area(frame):
    import cv2

    height = max(1, round(frame.shape[0] * SCORE_WIDTH / frame.shape[1]))
    small = cv2.resize(frame, (SCORE_WIDTH, height), interpolation=cv2.INTER_AREA)
    return small[int(height * CROP[0]): int(height * CROP[1])]


def frame_score(frame) -> float:
    """글·선·표가 많을수록 높다(0~1). 말하는 사람·자막·속보 띠만 있으면 낮다."""
    import cv2
    import numpy as np

    small = _score_area(frame)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 25, 60)  # 어두운 바탕의 흐린 눈금선도 잡히게 낮춘다

    # 글자처럼 작은 윤곽 덩어리. rows 는 글자가 셋 이상 있는 가로 구역 수(8칸 중)
    gradient = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    _, strong = cv2.threshold(gradient, 30, 255, cv2.THRESH_BINARY)
    count, _, stats, centers = cv2.connectedComponentsWithStats(strong, connectivity=8)
    strips = [0] * 8
    for (_x, _y, w, h, area), (_cx, cy) in zip(stats[1:count], centers[1:count]):
        if 8 <= h <= 54 and 3 <= w <= 135 and area >= 20:
            strips[min(int(cy * 8 / gray.shape[0]), 7)] += 1
    letters, rows = sum(strips), sum(n >= 3 for n in strips)
    text = min(letters / 40, 1.0)

    # 긴 가로·세로 선(축·눈금·표 칸)
    length = 0
    for size in ((SCORE_WIDTH // 8, 1), (1, small.shape[0] // 6)):
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, size)
        thick = cv2.dilate(edges, np.ones((2, 2), np.uint8))
        length += int(np.count_nonzero(cv2.morphologyEx(thick, cv2.MORPH_OPEN, kernel))) // 3
    lines = min(length / (SCORE_WIDTH * 5), 1.0)

    # 선은 글자가 함께 있을 때만 친다 — 액자 테두리·띠 선만 있는 화면을 거른다
    score = 0.5 * text + 0.5 * min(lines, max(letters - 4, 0) * 3 / 40)
    # 선 없이 글만 한두 줄이면 슬라이드가 아니라 제목·자막이다
    if lines < 0.2 and rows < 3:
        score *= 0.3

    # 그래프·표는 한 가지 바탕색이 넓다. 책장처럼 복잡한 촬영 배경은 선·윤곽이 많아도 그렇지 않다
    histogram = np.bincount(gray.ravel(), minlength=256)
    flat = float(np.convolve(histogram, np.ones(13), mode="same").max()) / gray.size
    score *= min(max((flat - 0.2) / 0.3, 0.35), 1.0)

    # 얼굴 감점은 그래프 점수가 모자란 화면에만 — 진행자+차트, 살색으로 읽히는 주황·베이지 차트를 살린다
    share = face_share(small)
    if share and score < SURE_MIN:
        score *= max(0.45, 1.0 - share * 3)
    return float(score)


def face_share(area_image) -> float:
    """둥근 살색 덩어리(얼굴)가 화면에서 차지하는 비율. 없으면 0."""
    import cv2
    import numpy as np

    ycrcb = cv2.cvtColor(area_image, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, (40, 135, 85), (250, 180, 130))
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(skin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return 0.0
    biggest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(biggest)
    _, _, w, h = cv2.boundingRect(biggest)
    share = area / float(skin.size)
    return share if 0.03 < share < 0.6 and area / float(w * h) < 0.86 else 0.0


def _thumb(frame):
    import cv2

    gray = cv2.cvtColor(cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(gray, (3, 3), 0)


def _same_scene(a, b) -> bool:
    import cv2
    import numpy as np

    changed = float(np.mean(cv2.absdiff(a, b) > 30))
    if changed >= SAME_CHANGED:
        return False
    ea, eb = cv2.Canny(a, 50, 140), cv2.Canny(b, 50, 140)
    total = np.count_nonzero(ea) + np.count_nonzero(eb)
    if total < 200:
        return True
    kernel = np.ones((3, 3), np.uint8)
    miss = np.count_nonzero((ea > 0) & (cv2.dilate(eb, kernel) == 0))
    miss += np.count_nonzero((eb > 0) & (cv2.dilate(ea, kernel) == 0))
    return miss / total < SAME_EDGES


def _features(frame) -> dict:
    """움직임·같은 장을 볼 작은 그림: 회색, 윤곽, 글·선이 있는 칸."""
    import cv2
    import numpy as np

    height = max(1, round(frame.shape[0] * 480 / frame.shape[1]))
    small = cv2.resize(frame, (480, height), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small[int(height * CROP[0]): int(height * CROP[1])], cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 25, 60)
    return {"gray": gray, "edges": edges, "content": _cells(edges > 0) > 0.01,
            "coarse": cv2.resize(gray, (48, 20), interpolation=cv2.INTER_AREA).astype(np.int16)}


def _cells(mask):
    """참/거짓 그림 → 칸마다 참의 비율."""
    import cv2
    import numpy as np

    return cv2.resize(mask.astype(np.float32), GRID, interpolation=cv2.INTER_AREA)


def _motion(a: dict, b: dict) -> tuple[float, object]:
    """(글·선이 있는 칸 가운데 움직인 칸의 비율, 움직인 칸)."""
    import cv2
    import numpy as np

    moved = _cells(cv2.absdiff(a["gray"], b["gray"]) > 20) > MOVED_PIXELS
    content = a["content"] | b["content"]
    total = int(np.count_nonzero(content))
    return (float(np.count_nonzero(moved & content)) / total if total >= 2 else 0.0), moved


def _live(feats: list[dict], i: int) -> tuple[float, object]:
    """앞뒤 장 가운데 덜 움직인 쪽 — 화면이 바뀌는 자리(컷)를 움직임으로 치지 않는다."""
    import numpy as np

    near = [_motion(feats[i], feats[j]) for j in (i - 1, i + 1) if 0 <= j < len(feats)]
    return min(near, key=lambda x: x[0]) if near else (0.0, np.zeros(GRID[::-1], bool))


def _differing(a: dict, b: dict, skip) -> tuple[int, int]:
    """skip(움직이는 칸)을 빼고 (윤곽이 어긋난 칸 수, 견준 칸 수)."""
    import cv2
    import numpy as np

    kernel = np.ones((3, 3), np.uint8)
    ea, eb = a["edges"] > 0, b["edges"] > 0
    miss = (ea & (cv2.dilate(b["edges"], kernel) == 0)) | (eb & (cv2.dilate(a["edges"], kernel) == 0))
    used = (a["content"] | b["content"]) & ~skip
    wrong = used & (_cells(miss) > 0.25 * np.maximum(_cells(ea | eb), 0.01))
    return int(np.count_nonzero(wrong)), int(np.count_nonzero(used))


def _same_slide(a: dict, b: dict, skip) -> bool:
    import numpy as np

    wrong, used = _differing(a, b, skip)
    if used < 4:
        return float(np.mean(np.abs(a["coarse"] - b["coarse"]))) < 6
    return wrong / used < SAME_BLOCKS


def _built_on(old: dict, new: dict, skip) -> bool:
    """old 의 글·선이 new 에 거의 다 남아 있으면 True(한 줄씩 나타나는 슬라이드)."""
    import cv2
    import numpy as np

    kernel = np.ones((3, 3), np.uint8)
    keep = cv2.resize((~skip).astype(np.uint8), old["edges"].shape[::-1], interpolation=cv2.INTER_NEAREST) > 0
    mine = (old["edges"] > 0) & keep
    total = np.count_nonzero(mine)
    return total > 100 and np.count_nonzero(mine & (cv2.dilate(new["edges"], kernel) == 0)) / total < 0.05


class Screens:
    """영상 전체의 장(작은 그림·움직임). 진짜 발표자는 앉아서 조금만 움직여 장 하나로는 안 갈리므로,
    비슷한 장들이 평소 얼마나 움직이고 얼마나 자주 다시 나오는지로 가른다.
    """

    def __init__(self, samples: list[dict]):
        import numpy as np

        self.samples = samples
        self.times = np.array([x["at"] for x in samples], float)
        self.live = np.array([x["live"] for x in samples], float)
        self.coarse = np.array([x["coarse"].ravel() for x in samples], np.int16)
        self._zone = None

    def around(self, coarse) -> tuple[float, int]:
        """비슷한 장들의 (움직임 가운데값, 떨어져 나온 횟수)."""
        import numpy as np

        if not len(self.times):
            return 0.0, 0
        near = np.abs(self.coarse - coarse.ravel()).mean(axis=1) < NEAR_DIFF
        if not near.any():
            return 0.0, 0
        visits = 1 + int(np.count_nonzero(np.diff(self.times[near]) > RETURN_GAP))
        return float(np.median(self.live[near])), visits

    def is_person(self, coarse, live: float) -> bool:
        if live > LIVE_MAX:
            return True
        usual, visits = self.around(coarse)
        return usual > LIVE_MAX or (visits >= RETURNS and usual > NEAR_LIVE)

    def flags(self, samples: list[dict]) -> list[bool]:
        """이어진 장마다 사람 화면인지. 같은 화면이 이어지는 동안 절반 이상이 사람이면 모두 사람
        (잠깐 가만히 있는 발표자). 몇 장만 사람이면 그대로 둬 슬라이드가 통째로 빠지지 않게 한다.
        """
        import numpy as np

        flags = [self.is_person(x["coarse"], x["live"]) for x in samples]
        start = 0
        for i in range(1, len(samples) + 1):
            if i < len(samples) and np.mean(np.abs(samples[i]["coarse"] - samples[i - 1]["coarse"])) < NEAR_DIFF:
                continue
            if i - start >= SHOT_MIN and sum(flags[start:i]) * 2 >= i - start:
                flags[start:i] = [True] * (i - start)
            start = i
        return flags

    @property
    def zone(self):
        """슬라이드 장들에서 자주 움직이는 칸 — 작은 발표자 자리."""
        import numpy as np

        if self._zone is None:
            moved = [x["moved"] for x in self.samples if not self.is_person(x["coarse"], x["live"])]
            zone = np.mean(moved, axis=0) > ZONE_SHARE if moved else np.zeros(GRID[::-1], bool)
            self._zone = zone if np.count_nonzero(zone) <= zone.size // 3 else np.zeros_like(zone)
        return self._zone


def _sampled(frames, keep_picture: bool = False):
    """(시각, 장면) 흐름 → 장마다 {at, edges, content, coarse, live, moved[, jpg]}.

    긴 영상을 담을 수 있게 윤곽은 비트로 접고 회색 그림은 버린다.
    """
    import cv2
    import numpy as np

    def finish(at, frame, feat, neighbours):
        live, moved = min((_motion(feat, other) for other in neighbours), key=lambda x: x[0],
                          default=(0.0, np.zeros(GRID[::-1], bool)))
        sample = {"at": at, "live": live, "moved": moved, "content": feat["content"], "coarse": feat["coarse"],
                  "shape": feat["edges"].shape, "bits": np.packbits(feat["edges"] > 0)}
        if keep_picture:
            sample["jpg"] = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 97])[1]
        return sample

    waiting, before = None, None
    for at, frame in frames:
        feat = _features(frame)
        if waiting:
            yield finish(*waiting, [f for f in (before, feat) if f is not None])
            before = waiting[2]
        waiting = (at, frame, feat)
    if waiting:
        yield finish(*waiting, [before] if before is not None else [])


def _unpack(sample: dict) -> dict:
    import numpy as np

    size = sample["shape"][0] * sample["shape"][1]
    edges = (np.unpackbits(sample["bits"], count=size).reshape(sample["shape"]) * 255).astype(np.uint8)
    return {"edges": edges, "content": sample["content"], "coarse": sample["coarse"]}


def scan_screens(frames) -> Screens:
    return Screens(list(_sampled(frames)))


def read_frames(cap, start: float, end: float | None = None, step: float = 1):
    """start~end 초를 step 간격으로 (시각, 장면). 한 번만 건너뛰고 차례로 읽는다."""
    import cv2

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    position, n = round(start * fps), 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, position)
    while True:
        at = start + n * step
        index, n = round(at * fps), n + 1
        if (end is not None and at > end) or (total and index >= total):
            return
        while position < index:
            if not cap.grab():
                return
            position += 1
        ok, frame = cap.read()
        position += 1
        if not ok or frame is None:
            return
        yield index / fps, frame


def find_slides(frames, screens: Screens | None = None, log: list | None = None):
    """(시각, 장면) 흐름에서 서로 다른 슬라이드를 모두.

    ([{at, frame, score}] 나온 순서, [(처음, 끝)] 슬라이드가 떠 있던 때). screens 는 영상 전체의
    본보기(없으면 이 흐름으로 만든다). 같은 슬라이드가 여러 번 나오면 가장 오래 떠 있던 때를 쓴다
    — 예고편에서 스친 장은 본편과 하나가 된다. log 를 주면 장마다 잰 값을 담는다.
    """
    import cv2
    import numpy as np

    samples = list(_sampled(frames, keep_picture=True))
    screens = screens or Screens(samples)
    zone = screens.zone
    runs, run = [], None

    def close():
        nonlocal run
        if run and run["count"] >= 2:
            run["frame"] = cv2.imdecode(run.pop("jpg"), cv2.IMREAD_COLOR)
            run["score"] = frame_score(run["frame"])
            if run["score"] >= GRAPH_MIN:
                runs.append(run)
        run = None

    for sample, person in zip(samples, screens.flags(samples)):
        if log is not None:
            usual, visits = screens.around(sample["coarse"])
            log.append((sample["at"], sample["live"], usual, visits, person))
        if person:
            close()
            continue
        at, moved, feat = sample["at"], sample["moved"], _unpack(sample)
        if run and _same_slide(run["feat"], feat, moved | run["moved"] | zone):
            if run["count"] == 1:  # 둘째 장이 대표(첫 장은 바뀐 직후일 수 있다)
                run.update(at=at, jpg=sample["jpg"], feat=feat)
            run["moved"] = run["moved"] | moved
            run["count"] += 1
            run["end"] = at
            continue
        close()
        run = {"at": at, "start": at, "end": at, "jpg": sample["jpg"], "feat": feat, "moved": moved, "count": 1}
    close()

    covered = [(r["start"], r["end"]) for r in runs]
    merged: list[dict] = []
    for r in runs:
        last = merged[-1] if merged else None
        if last and r["start"] - last["end"] <= 2.5 and _built_on(last["feat"], r["feat"], last["moved"] | r["moved"] | zone):
            r = {**r, "start": last["start"], "count": r["count"] + last["count"]}
            merged.pop()
        merged.append(r)
    slides: list[dict] = []
    for r in merged:
        n = next((n for n, s in enumerate(slides)
                  if _same_slide(s["feat"], r["feat"], s["moved"] | r["moved"] | zone)), None)
        if n is None:
            slides.append(r)
        elif r["count"] > slides[n]["count"]:
            slides[n] = r
    slides.sort(key=lambda s: s["at"])
    return [{"at": s["at"], "frame": s["frame"], "score": s["score"]} for s in slides], covered


def gaps_between(covered: list[tuple[float, float]], length: float) -> list[tuple[int, int]]:
    """슬라이드가 GAP_MIN 초 넘게 없는 때."""
    gaps, last = [], 0.0
    for start, end in sorted(covered) + [(length, length)]:
        if start - last >= GAP_MIN:
            gaps.append((int(last), int(start)))
        last = max(last, end)
    return gaps


def sample_window(cap, seconds: int) -> list[tuple[float, object]]:
    """seconds-5 ~ seconds+25 를 1초 간격으로. 처음 한 번만 건너뛰고 차례로 읽는다."""
    import cv2

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    wanted = []
    for at in range(max(0, seconds - BEFORE_SEC), seconds + AFTER_SEC + 1, STEP_SEC):
        index = round(at * fps)
        if total and index >= total:
            break
        wanted.append(index)
    if not wanted and total:  # 영상 끝에 걸친 시각
        wanted = [total - 1]
    samples, position = [], wanted[0] if wanted else 0
    if wanted:
        cap.set(cv2.CAP_PROP_POS_FRAMES, position)
    for index in wanted:
        while position < index:
            if not cap.grab():
                return samples
            position += 1
        ok, frame = cap.read()
        position += 1
        if not ok or frame is None:
            break
        samples.append((index / fps, frame))
    return samples


def choose_scenes(samples: list[tuple[float, object]], seconds: int, screens: Screens | None = None) -> list[dict]:
    """같은 장면끼리 묶어 [1등, 다른 장면, 다른 장면]. 각 항목 {at, frame, score, graph}."""
    import cv2
    import numpy as np

    if not samples:
        return []
    thumbs = [_thumb(frame) for _, frame in samples]
    diffs = [float(np.mean(cv2.absdiff(a, b))) for a, b in zip(thumbs, thumbs[1:])]
    shots = []
    for i, (at, frame) in enumerate(samples):
        near = ([diffs[i - 1]] if i else []) + ([diffs[i]] if i < len(diffs) else [])
        shots.append({"i": i, "at": at, "frame": frame, "thumb": thumbs[i], "score": frame_score(frame),
                      "stable": not near or min(near) < STABLE_DIFF})
    feats = [_features(frame) for _, frame in samples]
    for i, shot in enumerate(shots):
        live = _live(feats, i)[0]
        shot["person"] = screens.is_person(feats[i]["coarse"], live) if screens else live > LIVE_MAX
    stable = [s for s in shots if s["stable"]] or shots

    groups: list[list[dict]] = []
    for shot in stable:
        group = next((g for g in groups if _same_scene(g[0]["thumb"], shot["thumb"])), None)
        if group is None:
            groups.append([shot])
        else:
            group.append(shot)

    picks = []
    for group in groups:
        top = max(s["score"] for s in group)
        good = [s for s in group if s["score"] >= top * 0.95]
        best = good[len(good) // 2]  # 비슷하면 그 장면의 가운데 장
        distance = min(abs(s["at"] - seconds) for s in group)
        # 글·선이 많아도 계속 움직이는 화면은 사람이다(무늬 옷·얼굴 못 찾는 진행자)
        graph = top >= GRAPH_MIN and sum(s["person"] for s in group) * 2 <= len(group)
        face = graph and face_share(_score_area(best["frame"])) > 0
        picks.append({**best, "score": top, "graph": graph, "defer": face and top < SURE_MIN,
                      "check": graph and (face or top < SURE_MIN),
                      "first": group[0]["at"], "later": group[-1]["at"] >= seconds + HOLD_SEC,
                      "rank": top * (1 - 0.1 * min(distance / AFTER_SEC, 1.0))})
    ordered = _order(picks)
    # 얼굴 때문에 미뤄서 1등이 바뀌었으면 새 1등도 확인해 보게 한다
    if _order([{**p, "defer": False} for p in picks])[0]["i"] != ordered[0]["i"]:
        ordered[0]["check"] = True
    picks = ordered

    if not picks[0]["graph"]:  # 볼 것이 없으면 물은 시각의 장
        exact = min(shots, key=lambda s: abs(s["at"] - seconds))
        others = [p for p in picks if not _same_scene(p["thumb"], exact["thumb"])]
        picks = [{**exact, "graph": False, "check": False}] + others
    return [{k: p[k] for k in ("at", "frame", "score", "graph", "check")} for p in picks[:MAX_CANDIDATES]]


def _order(picks: list[dict]) -> list[dict]:
    """말할 때나 말한 뒤에 떠 있는 그래프·표·글이 먼저, 앞에 지나간 장면은 그다음.

    얼굴이 있고 점수가 SURE_MIN 아래인 화면만 다른 그래프보다 뒤. 뒤 장면끼리는 먼저 나온 것부터
    (단, SURE_MIN 아래이면서 가장 높은 점수의 절반도 안 되는 것은 밀린다).
    """
    graphs = [p for p in picks if p["graph"]]
    ordered = []
    for defer in (False, True):
        for later in (True, False):
            tier = [p for p in graphs if p["defer"] == defer and p["later"] == later]
            if not later:
                ordered += sorted(tier, key=lambda p: -p["rank"])
                continue
            floor = min(max((p["score"] for p in tier), default=0) * 0.5, SURE_MIN)
            ordered += sorted(tier, key=lambda p: (p["score"] < floor, p["first"]))
    return ordered + sorted((p for p in picks if not p["graph"]), key=lambda p: -p["rank"])


# ── ③ 영상 ───────────────────────────────────────────────────

def _video_size(path: Path) -> tuple[int, float]:
    """(세로 화소, 길이 초). 못 열면 (0, 0)."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return 0, 0.0
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        return int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), (frames / fps if fps else 0.0)
    finally:
        cap.release()


def get_video(yt, vid: str, folder: Path) -> Path | None:
    target = folder / "video" / f"{vid}.1080.mp4"
    if target.exists() and _video_size(target)[0]:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    print("영상을 받는 중(1080p 까지)…", flush=True)
    try:
        yt.yt_dlp("--compat-options", "no-certifi", "-f", "bv*[vcodec^=avc1][height<=1080]/bv*[height<=1080]",
                  "-o", str(target), "--", yt.video_url(vid), timeout=1800)
    except (subprocess.TimeoutExpired, OSError) as error:
        print(f"영상 받기 실패: {type(error).__name__}")
    if target.exists() and _video_size(target)[0]:
        return target
    have = [(_video_size(p)[0], p) for p in sorted(target.parent.glob(f"{vid}*.mp4"))]
    have = [x for x in have if x[0]]
    if not have:
        return None
    height, path = max(have, key=lambda x: x[0])
    print(f"1080p 영상을 받지 못해 이미 있는 {height}p 파일을 씁니다(작은 글씨가 흐릴 수 있음): {path.name}")
    return path


# ── ④ 저장 · 모아 보기 ────────────────────────────────────────

def clock(seconds: float) -> str:
    seconds = int(seconds)
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def item_key(item: dict) -> str:
    """고르는 번호. 한 구간의 둘째 장부터 '3-2'."""
    return f"{item['no']}-{item['sub']}" if item.get("sub", 1) > 1 else str(item["no"])


def _order_key(item: dict) -> tuple[int, int]:
    return item["no"], item.get("sub", 1)


def file_name(number: int, seconds: int, desc: str, letter: str = "", sub: int = 1) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", desc).strip(" .")[:30].strip(" .")
    part = f"-{sub}" if sub > 1 else ""
    stem = f"{number:02d}{part}{letter}_{clock(seconds).replace(':', '-')}"
    return f"{stem}_{safe}.jpg" if safe else f"{stem}.jpg"


def load_state(out: Path) -> dict:
    path = out / "장면.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": []}


def _atomic_write(path: Path, text: str) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def _chosen(item: dict) -> dict:
    return next(c for c in item["cands"] if c["letter"] == item["chosen"])


def mark(candidate: dict) -> str:
    if not candidate["graph"]:
        return "슬라이드 없음"
    return "확인 필요" if candidate.get("check") else ""


def _data_uri(path: Path) -> str:
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return ""
    if image.shape[1] > 960:
        image = cv2.resize(image, (960, round(image.shape[0] * 960 / image.shape[1])), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii") if ok else ""


PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>장면 고르기</title>
<style>
body{font-family:"Malgun Gothic",sans-serif;max-width:1000px;margin:0 auto;padding:16px;background:#fff;color:#222}
section{border:1px solid #ccc;border-radius:8px;padding:12px;margin:16px 0}
section.off .main{opacity:.25}
.main{width:100%;display:block}
.cands{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
.cands button{padding:2px;border:3px solid transparent;background:none;cursor:pointer}
.cands button[aria-pressed=true]{border-color:#1565c0}
.cands img{width:200px;display:block}
.head{display:flex;justify-content:space-between;gap:8px;align-items:center}
.none{color:#b00}
button{font-size:1rem;padding:6px 14px}
textarea{width:100%;height:3em;margin-top:8px}
</style></head><body>
<h1>__TITLE__</h1>
<p>아닌 것은 [빼기], 다른 장면이 나으면 작은 사진을 누른 뒤 맨 아래 [고른 대로 정리].</p>
__BODY__
<button type="button" id="make">고른 대로 정리</button>
<textarea id="command" readonly aria-label="정리 명령"></textarea>
<p id="said"></p>
<script>
const videoId = __VID__;
document.querySelectorAll("section").forEach(function (box) {
  box.querySelector(".drop").addEventListener("click", function () {
    const off = box.classList.toggle("off");
    this.textContent = off ? "다시 넣기" : "빼기";
  });
  box.querySelectorAll(".cands button").forEach(function (button) {
    button.addEventListener("click", function () {
      box.dataset.letter = button.dataset.letter;
      box.querySelector(".main").src = button.querySelector("img").src;
      box.querySelectorAll(".cands button").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b === button));
      });
    });
  });
});
document.getElementById("make").addEventListener("click", function () {
  const keep = [];
  document.querySelectorAll("section:not(.off)").forEach(function (box) {
    keep.push(box.dataset.no + (box.dataset.letter === "a" ? "" : box.dataset.letter));
  });
  const field = document.getElementById("command");
  const said = document.getElementById("said");
  if (!keep.length) { field.value = ""; said.textContent = "남길 사진이 하나도 없어요."; return; }
  field.value = 'yt.py scenes ' + videoId + ' --keep "' + keep.join(",") + '"';
  field.select();
  let copied = false;
  try { copied = document.execCommand("copy"); } catch (e) {}
  said.textContent = copied ? "명령을 복사했어요. Claude Code 에 붙여 넣으세요." : "위 칸의 명령을 직접 복사해 주세요.";
});
</script>
</body></html>
"""


def write_outputs(out: Path, vid: str, title: str, state: dict) -> None:
    """장면.json · 장면.md · 고르기.html 을 지금 상태대로 다시 쓴다."""
    items = sorted(state["items"], key=_order_key)
    gaps = ", ".join(f"{clock(a)}~{clock(b)}" for a, b in state.get("gaps", []))
    _atomic_write(out / "장면.json", json.dumps(state, ensure_ascii=False, indent=2))

    rows = ["# 장면", "", f"영상: {title} (https://youtu.be/{vid})", "",
            "| 번호 | ★ | 물은 시각 | 찍은 시각 | 설명 | 표시 | 파일 |", "|---|---|---|---|---|---|---|"]
    for item in items:
        if item["removed"]:
            continue
        shot = _chosen(item)
        cells = [item_key(item), "★" if item["star"] else "", clock(item["seconds"]), clock(shot["at"]),
                 item["desc"], mark(shot), item["file"]]
        rows.append("| " + " | ".join(c.replace("|", "／") for c in cells) + " |")
    if gaps:
        rows += ["", f"슬라이드 없음: {gaps}"]
    dropped = [item_key(i) for i in items if i["removed"]]
    if dropped:
        rows += ["", f"뺀 번호: {', '.join(dropped)} (사진은 `뺀것/` 에 있음)"]
    _atomic_write(out / "장면.md", "\n".join(rows) + "\n")

    body = [f'<p class="none">슬라이드 없음: {gaps}</p>'] if gaps else []
    for item in items:
        if item["removed"]:
            continue
        uris = {}
        for c in item["cands"]:
            path = out / "후보" / c["file"]
            if not path.exists() and c["letter"] == item["chosen"]:
                path = out / item["file"]  # 후보 사진이 지워졌으면 고른 사진으로
            if path.exists():
                uris[c["letter"]] = _data_uri(path)
        buttons = []
        for c in item["cands"]:
            letter = c["letter"]
            if letter not in uris:
                continue
            note = f" · {mark(c)}" if mark(c) else ""
            buttons.append(
                f'<button type="button" data-letter="{letter}" aria-pressed="{str(letter == item["chosen"]).lower()}">'
                f'<img src="{uris[letter]}" alt="후보 {letter}">{clock(c["at"])}{note}</button>')
        note = mark(_chosen(item))
        note = f' <span class="none">{note}</span>' if note else ""
        key = item_key(item)
        shown = clock(item["seconds"]) if item.get("sub", 1) == 1 else clock(_chosen(item)["at"])
        label = f'{key}. {"★ " if item["star"] else ""}{shown} {html.escape(item["desc"])}'
        body.append(
            f'<section data-no="{key}" data-letter="{item["chosen"]}">'
            f'<div class="head"><strong>{label}{note}</strong><button type="button" class="drop">빼기</button></div>'
            f'<img class="main" src="{uris.get(item["chosen"], "")}" alt="{key}번">'
            f'<div class="cands">{"".join(buttons)}</div></section>')
    values = {"__TITLE__": html.escape(title), "__BODY__": "\n".join(body), "__VID__": json.dumps(vid)}
    page = re.sub("__TITLE__|__BODY__|__VID__", lambda m: values[m.group(0)], PAGE)
    _atomic_write(out / "고르기.html", page)


def _set_aside(out: Path, name: str) -> None:
    source = out / name
    if not source.exists():
        return
    aside = out / "뺀것"
    aside.mkdir(exist_ok=True)
    target, n = aside / name, 2
    while target.exists():  # 지우거나 덮지 않는다
        target = aside / f"{Path(name).stem} ({n}).jpg"
        n += 1
    source.replace(target)


def parse_keep(value: str) -> dict[str, str]:
    keep = {}
    for token in filter(None, re.split(r"[,\s]+", value.strip())):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?([a-z]?)", token.lower())
        if not m:
            raise ValueError(f"알 수 없는 번호: {token}")
        keep[item_key({"no": int(m[1]), "sub": int(m[2] or 1)})] = m[3] or "a"
    if not keep:
        raise ValueError("남길 번호가 없음")
    return keep


def cmd_keep(yt, vid: str, value: str) -> int:
    folder = yt.find_existing_folder(vid)
    out = folder / "장면" if folder else None
    if out is None or not (out / "장면.json").exists():
        print("정리할 장면이 없어요. 먼저 scenes 로 사진을 만드세요.")
        return 1
    state = load_state(out)
    by_no = {item_key(item): item for item in sorted(state["items"], key=_order_key)}
    try:
        keep = parse_keep(value)
        for number, letter in keep.items():
            if number not in by_no or letter not in [c["letter"] for c in by_no[number]["cands"]]:
                raise ValueError(f"없는 번호: {number}{'' if letter == 'a' else letter}")
    except ValueError as error:
        print(f"{error} — 아무것도 바꾸지 않았어요.")
        return 1
    sources, missing = {}, []
    for number, letter in keep.items():  # 옮기기 전에 쓸 사진이 다 있는지 먼저 본다
        item = by_no[number]
        candidate = next(c for c in item["cands"] if c["letter"] == letter)
        places = [out / "후보" / candidate["file"]]
        if letter == item["chosen"]:
            places += [out / item["file"], out / "뺀것" / item["file"]]
        sources[number] = next((p for p in places if p.exists()), None)
        if sources[number] is None:
            missing.append(f"{number}{'' if letter == 'a' else letter}")
    if missing:
        print(f"후보 사진이 없어 바꿀 수 없어요: {', '.join(missing)} (장면/후보 폴더를 지웠는지 확인) — 아무것도 바꾸지 않았어요.")
        return 1
    for number, item in by_no.items():
        if number in keep:
            item["chosen"], item["removed"] = keep[number], False
            if sources[number] != out / item["file"]:
                shutil.copyfile(sources[number], out / item["file"])
        else:
            _set_aside(out, item["file"])
            item["removed"] = True
    info = _read_info(folder)
    write_outputs(out, vid, info.get("title") or vid, state)
    print(f"남긴 사진 {len(keep)}장, 뺀 사진 {len(by_no) - len(keep)}장(뺀것/ 에 있음)\n결과 경로: {out}")
    return 0


def _read_info(folder: Path) -> dict:
    path = folder / "info.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def cmd_scenes(yt, value: str, times: list[str], source: str | None = None, clip: bool = False,
               keep: str | None = None) -> int:
    vid = yt.get_id(value)
    if not vid:
        print("유튜브 영상 주소나 11자리 id가 필요해요.")
        return 1
    if keep is not None:
        return cmd_keep(yt, vid, keep)

    # 글부터 읽는다 — 시각이 없으면 아무것도 받지 않고 끝낸다
    try:
        if source:
            text = read_text_file(Path(source))
        elif clip:
            text = read_clipboard()
        else:
            text = "\n".join(times)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"글을 읽지 못했어요: {error}")
        return 1
    wanted = parse_scene_text(text)
    if not wanted:
        first = next((x.strip() for x in text.splitlines() if x.strip()), "(빈 글)")
        print(f"시각을 못 찾았어요. 받은 글 첫 줄: {first[:100]}")
        return 1

    folder = yt.ensure_folder(value)
    if folder is None:
        print("영상 정보를 받지 못해 폴더를 만들지 못했어요.")
        return 1
    info = _read_info(folder)

    def within(items: list[dict], length: float) -> list[dict]:
        if not length:
            return items
        over = [clock(x["seconds"]) for x in items if x["seconds"] >= length]
        if over:
            print(f"영상 길이({clock(length)})를 넘는 시각은 뺐어요: {', '.join(over)}")
        return [x for x in items if x["seconds"] < length]

    wanted = within(wanted, float(info.get("duration") or 0))
    if not wanted:
        return 1

    out = folder / "장면"
    state = load_state(out)
    old = _old_items(out, state)
    new = [x for x in wanted if x["seconds"] not in old]
    skipped = [item_key(i) for x in wanted for i in old.get(x["seconds"], []) if i["removed"]]
    if skipped:
        print(f"전에 뺀 번호는 되살리지 않아요: {', '.join(skipped)}")

    import cv2

    failed = []
    if new:
        video = get_video(yt, vid, folder)
        if video is None:
            print(f"영상을 받지 못했어요.\n결과 경로: {folder / 'video'}")
            return 1
        if not info.get("duration"):
            new = within(new, _video_size(video)[1])
        (out / "후보").mkdir(parents=True, exist_ok=True)
        number = max((item["no"] for item in state["items"]), default=0)
        cap = cv2.VideoCapture(str(video))
        try:
            screens = _screens_of(yt, vid, folder, video, out)
            for done, want in enumerate(new, 1):
                end = want.get("end")
                span = clock(want["seconds"]) + (f"~{clock(end)}" if end else "")
                print(f"{len(new)}곳 중 {done}곳: {span} {want['desc']}", flush=True)
                shots = []  # 대표마다 후보 묶음 하나
                if end:  # 구간: 끝까지 훑어 서로 다른 슬라이드를 모두
                    slides, _ = find_slides(read_frames(cap, want["seconds"], end), screens)
                    shots = [[{**x, "graph": True, "check": False}] for x in slides]
                if not shots:  # 시각 하나, 또는 구간에서 슬라이드를 못 찾음
                    samples = sample_window(cap, want["seconds"])
                    if end:  # 구간 밖의 슬라이드를 끌어오지 않는다
                        samples = [x for x in samples if want["seconds"] <= x[0] <= end]
                    picks = choose_scenes(samples, want["seconds"], screens)
                    shots = [picks] if picks else []
                if not shots:
                    failed.append(clock(want["seconds"]))
                    continue
                number += 1
                for part, picks in enumerate(shots, 1):
                    at = want["seconds"] if part == 1 else picks[0]["at"]
                    _add_item(yt, out, state, number, part, at, want, picks)
        finally:
            cap.release()

    return _finish(out, vid, info, state, failed)


def _old_items(out: Path, state: dict) -> dict[int, list[dict]]:
    """전에 만든 것을 물은 시각별로. 폴더에서 직접 지운 사진도 뺀 것으로 본다."""
    old: dict[int, list[dict]] = {}
    for item in state["items"]:
        if not item["removed"] and not (out / item["file"]).exists():
            item["removed"] = True
        old.setdefault(item["seconds"], []).append(item)
    return old


def _add_item(yt, out: Path, state: dict, number: int, part: int, at: float, want: dict, picks: list[dict]) -> None:
    cands = []
    for letter, pick in zip("abc", picks):
        name = file_name(number, at, "", letter, part)
        yt.write_jpg(out / "후보" / name, pick["frame"], 92)
        cands.append({"letter": letter, "file": name, "at": round(pick["at"], 1),
                      "graph": pick["graph"], "check": pick["check"]})
    item = {"no": number, "sub": part, "seconds": want["seconds"], "desc": want["desc"], "star": want["star"],
            "file": file_name(number, at, want["desc"], "", part), "chosen": "a", "removed": False, "cands": cands}
    shutil.copyfile(out / "후보" / cands[0]["file"], out / item["file"])
    state["items"].append(item)
    _atomic_write(out / "장면.json", json.dumps(state, ensure_ascii=False, indent=2))


def _finish(out: Path, vid: str, info: dict, state: dict, failed: list[str]) -> int:
    if not state["items"]:
        print("찍은 사진이 없어요.")
        return 1
    write_outputs(out, vid, info.get("title") or vid, state)
    live = sorted((item for item in state["items"] if not item["removed"]), key=_order_key)
    none = [item_key(item) for item in live if not _chosen(item)["graph"]]
    check = [item_key(item) for item in live if mark(_chosen(item)) == "확인 필요"]
    notes = [f"{label}: {', '.join(numbers)}번" for label, numbers in (("슬라이드 없음", none), ("확인 필요", check)) if numbers]
    print(f"사진 {len(live)}장" + (f" ({' · '.join(notes)})" if notes else ""))
    if state.get("gaps"):
        print("슬라이드 없음: " + ", ".join(f"{clock(a)}~{clock(b)}" for a, b in state["gaps"]))
    if failed:
        print(f"화면을 못 읽은 시각: {', '.join(failed)}")
    print(f"결과 경로: {out}\n고르기: {out / '고르기.html'}")
    return 1 if failed else 0


def _screens_of(yt, vid: str, folder: Path, video: Path, out: Path) -> Screens:
    """사람 화면을 알아보려고 영상 전체를 한 번 훑는다."""
    import cv2

    length = _video_size(video)[1]
    scan = video if length < SCAN_SHORT else get_scan_video(yt, vid, folder, video)
    print(f"발표자 화면을 알아보려고 영상 전체({clock(length)})를 먼저 훑는 중…", flush=True)
    cap = cv2.VideoCapture(str(scan))
    try:
        screens = scan_screens(read_frames(cap, 0))
    finally:
        cap.release()
    rows = []
    for x, person in zip(screens.samples, screens.flags(screens.samples)):
        usual, visits = screens.around(x["coarse"])
        rows.append((x["at"], x["live"], usual, visits, person))
    _write_measures(out, rows)
    return screens


def _write_measures(out: Path, rows: list) -> None:
    """잰 값(숫자만) — 잘못 갈랐을 때 기준을 맞추는 데 쓴다."""
    out.mkdir(parents=True, exist_ok=True)
    lines = ["초,움직임,비슷한장_움직임,나온횟수,사람"]
    lines += [f"{at:.0f},{live:.2f},{usual:.2f},{visits},{int(person)}" for at, live, usual, visits, person in rows]
    _atomic_write(out / "훑기.csv", "\n".join(lines) + "\n")


def get_scan_video(yt, vid: str, folder: Path, full: Path) -> Path:
    """훑을 때 쓸 훑을 작은 화질. 못 받으면 큰 것을 그대로 훑는다(느림)."""
    target = folder / "video" / f"{vid}.360.mp4"
    if not (target.exists() and _video_size(target)[0]):
        print("훑을 작은 화질을 받는 중(360p)…", flush=True)
        try:
            yt.yt_dlp("--compat-options", "no-certifi", "-f", "bv*[vcodec^=avc1][height<=360]/bv*[height<=360]",
                      "-o", str(target), "--", yt.video_url(vid), timeout=900)
        except (subprocess.TimeoutExpired, OSError) as error:
            print(f"작은 화질 받기 실패: {type(error).__name__}")
    if target.exists() and _video_size(target)[0]:
        return target
    print("작은 화질이 없어 큰 영상을 훑어요(몇 분 걸릴 수 있음).")
    return full


def cmd_all_slides(yt, value: str) -> int:
    """시각 없이 영상에 나온 서로 다른 슬라이드를 모두."""
    import cv2

    vid = yt.get_id(value)
    if not vid:
        print("유튜브 영상 주소나 11자리 id가 필요해요.")
        return 1
    folder = yt.ensure_folder(value)
    if folder is None:
        print("영상 정보를 받지 못해 폴더를 만들지 못했어요.")
        return 1
    video = get_video(yt, vid, folder)
    if video is None:
        print(f"영상을 받지 못했어요.\n결과 경로: {folder / 'video'}")
        return 1
    scan = get_scan_video(yt, vid, folder, video)
    length = _video_size(scan)[1]
    print(f"영상 전체({clock(length)})를 훑는 중…", flush=True)

    def with_progress(frames):
        shown = 0
        for at, frame in frames:
            if at - shown >= 300:
                shown = at
                print(f"{clock(at)} 까지 봄", flush=True)
            yield at, frame

    measures: list = []
    cap = cv2.VideoCapture(str(scan))
    try:
        slides, covered = find_slides(with_progress(read_frames(cap, 0)), log=measures)
    finally:
        cap.release()

    out = folder / "장면"
    _write_measures(out, measures)
    (out / "후보").mkdir(parents=True, exist_ok=True)
    state = load_state(out)
    old = _old_items(out, state)
    state["gaps"] = gaps_between(covered, length)
    skipped = [item_key(i) for x in slides for i in old.get(int(x["at"]), []) if i["removed"]]
    if skipped:
        print(f"전에 뺀 번호는 되살리지 않아요: {', '.join(skipped)}")
    number = max((item["no"] for item in state["items"]), default=0)
    failed = []
    cap = cv2.VideoCapture(str(video))
    try:
        for slide in slides:
            seconds = int(slide["at"])
            if seconds in old:
                continue
            frame = next((f for _, f in read_frames(cap, slide["at"], slide["at"])), None)
            if frame is None:
                failed.append(clock(seconds))
                continue
            number += 1
            want = {"seconds": seconds, "desc": "", "star": False}
            _add_item(yt, out, state, number, 1, seconds, want,
                      [{"at": slide["at"], "frame": frame, "graph": True, "check": False}])
    finally:
        cap.release()
    if not state["items"]:
        print(f"슬라이드 없음: 영상 전체({clock(length)})에서 슬라이드를 못 찾았어요.")
        return 1
    return _finish(out, vid, info=_read_info(folder), state=state, failed=failed)


# ── yt.py 에 붙는 자리 ────────────────────────────────────────

def register(sub) -> None:
    parser = sub.add_parser("scenes")
    parser.add_argument("value")
    parser.add_argument("times", nargs="*")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--from", dest="source")
    group.add_argument("--clip", action="store_true")
    group.add_argument("--keep")
    group.add_argument("--all", action="store_true", dest="everything")


def dashed(values: list[str]) -> list[str]:
    """'-' 로 시작하는 영상 id 가 옵션으로 읽히지 않게. scenes 는 '--' 를 끼우면 --keep 이 안 읽혀 주소로 바꾼다."""
    if values[0] == "scenes":
        return [values[0], "https://youtu.be/" + values[1], *values[2:]]
    return [values[0], "--", *values[1:]]


def run(yt, args) -> int:
    if args.everything:
        if args.times:
            print("--all 은 시각 없이 씁니다.")
            return 1
        return cmd_all_slides(yt, args.value)
    return cmd_scenes(yt, args.value, args.times, args.source, args.clip, args.keep)
