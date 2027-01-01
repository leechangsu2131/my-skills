"""UIA 로 유튜브 목록을 끝까지 누적해 읽는다."""
from __future__ import annotations

import re
import time


def playlist_total(texts: list[str]) -> int | None:
    for text in texts:
        match = re.fullmatch(r"동영상\s*([\d,]+)개", text.strip())
        if match:
            return int(match.group(1).replace(",", ""))
    return None


def playlist_hidden(texts: list[str]) -> int:
    for text in texts:
        match = re.search(r"사용할 수 없는 동영상\s*([\d,]+)개가 숨겨졌습니다", text.strip())
        if match:
            return int(match.group(1).replace(",", ""))
    return 0


def close_opened_window(hwnd: int, before: set[int], win32gui) -> bool:
    try:
        if win32gui.IsWindow(hwnd) and hwnd not in before:
            win32gui.PostMessage(hwnd, 0x0010, 0, 0)
            return True
    except Exception:
        return False
    return False


def read_all(window, hwnd: int, quiet_view, uia_fast, auto, get_id, playlist_total) -> tuple[list, list[str]]:
    # "모두 재생" 단추도 첫 영상 주소를 가진다. 이름까지 달라야 같은 줄로 보아 맨 위 영상을 잃지 않는다.
    links_seen: dict[tuple[str, str], tuple[str, str]] = {}
    texts: list[str] = []
    total: int | None = None
    for _ in range(500):
        controls = quiet_view.read(hwnd, lambda: list(uia_fast.read_controls(window)), lambda cs: bool(cs), seconds=4) or []
        page_texts = []
        for control in controls:
            name = control.Name.strip()
            if control.ControlTypeName == "HyperlinkControl":
                link = str(control.Element.GetCachedPropertyValue(uia_fast.VALUE) or "")
                vid = get_id(link)
                if vid:
                    links_seen.setdefault((vid, name), (link, name))
            elif control.ControlTypeName == "TextControl" and name:
                page_texts.append(name)
        for name in page_texts:
            if not texts or texts[-1] != name:
                texts.append(name)
            total = playlist_total([name]) or total
        if total is not None and len({vid for vid, _ in links_seen}) >= total:
            break
        moved = False
        for control in controls:
            try:
                pattern = control.GetPattern(auto.PatternId.Scroll)
                if pattern:
                    pattern.Scroll(0, 3)
                    moved = True
                    break
            except Exception:
                continue
        if not moved:
            break
        time.sleep(0.25)
    return list(links_seen.values()), texts
