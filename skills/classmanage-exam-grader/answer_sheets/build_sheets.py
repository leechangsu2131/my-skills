"""문항 spec(JSON)으로 OCR용 A4 답안지 HTML 과 layout.json 을 만든다.

사용: python build_sheets.py ssukssuk1/reading.spec.json
  → 같은 폴더에 reading.html, reading.layout.json
좌표는 쪽 왼쪽 위가 (0, 0), 단위 mm. HTML 과 layout.json 은 같은 계산값을 쓴다.
한 장에 안 들어가면 줄이지 않고 오류를 낸다.
"""
import html
import json
import sys
from pathlib import Path

PAGE_W, PAGE_H = 210, 297
LEFT, RIGHT = 18, 192          # 문항을 놓는 가로 범위
TOP, BOTTOM = 52, 278          # 문항을 놓는 세로 범위
CELL, GAP = 12, 2.5            # 글자·숫자 한 칸, 칸 사이
BUBBLE, BUBBLE_GAP = 9, 5
LABEL_W = 14                   # 문항 번호 자리
ITEM_GAP_X, ITEM_GAP_Y = 8, 6
MARKER, MARKER_IN = 8, 7

READ_BY = {"choice": "mark", "digits": "ocr", "chars": "ocr", "lines": "human", "box": "human"}


def rect(x, y, w, h):
    return {"x": round(x, 2), "y": round(y, 2), "w": round(w, 2), "h": round(h, 2)}


def positive(item, key, default=None):
    value = item.get(key, default)
    if not isinstance(value, int) or value < 1:
        raise ValueError(f"{item.get('no')}번: {key} 는 1 이상의 정수여야 합니다")
    return value


def size_of(item):
    """문항 하나가 차지하는 (너비, 높이)."""
    kind = item.get("type")
    full = RIGHT - LEFT
    if kind == "choice":
        n = positive(item, "options", 5)
        return LABEL_W + n * BUBBLE + (n - 1) * BUBBLE_GAP, 4 + BUBBLE
    if kind in ("digits", "chars"):
        n = positive(item, "cells")
        per_row = int((full - LABEL_W + GAP) // (CELL + GAP))
        rows = (n + per_row - 1) // per_row
        cols = min(n, per_row)
        return LABEL_W + cols * CELL + (cols - 1) * GAP, rows * CELL + (rows - 1) * GAP
    if kind == "lines":
        return full, positive(item, "lines", 1) * 14
    if kind == "box":
        return full, positive(item, "height_mm", 40)
    raise ValueError(f"{item.get('no')}번: 모르는 답 모양 {kind!r}")


def cells_of(item, x, y):
    kind = item["type"]
    x0 = x + LABEL_W
    if kind == "choice":
        return [dict(rect(x0 + i * (BUBBLE + BUBBLE_GAP), y + 4, BUBBLE, BUBBLE), value=i + 1)
                for i in range(item.get("options", 5))]
    if kind in ("digits", "chars"):
        per_row = int((RIGHT - LEFT - LABEL_W + GAP) // (CELL + GAP))
        return [rect(x0 + (i % per_row) * (CELL + GAP), y + (i // per_row) * (CELL + GAP), CELL, CELL)
                for i in range(item["cells"])]
    return [rect(x0, y, RIGHT - x0, size_of(item)[1])]


def build_layout(spec):
    numbers = [str(item.get("no", "")) for item in spec["items"]]
    if "" in numbers or len(set(numbers)) != len(numbers):
        raise ValueError("문항 번호(no)가 비었거나 겹칩니다")

    items, x, y, row_h = [], LEFT, TOP, 0
    for item in spec["items"]:
        w, h = size_of(item)
        if w > RIGHT - LEFT:
            raise ValueError(f"{item['no']}번: 한 줄에 안 들어갑니다")
        if x > LEFT and x + w > RIGHT:
            x, y, row_h = LEFT, y + row_h + ITEM_GAP_Y, 0
        if y + h > BOTTOM:
            raise ValueError(f"{item['no']}번부터 A4 한 장을 넘습니다")
        items.append({"no": str(item["no"]), "type": item["type"], "read_by": READ_BY[item["type"]],
                      "area": rect(x, y, w, h), "cells": cells_of(item, x, y)})
        x, row_h = x + w + ITEM_GAP_X, max(row_h, h)

    markers = [rect(mx, my, MARKER, MARKER)
               for my in (MARKER_IN, PAGE_H - MARKER_IN - MARKER)
               for mx in (MARKER_IN, PAGE_W - MARKER_IN - MARKER)]
    return {
        "test_id": spec["test_id"],
        "title": spec["title"],
        "page": {"width_mm": PAGE_W, "height_mm": PAGE_H},
        "markers": markers,
        "fields": {"class": [rect(132, 29, CELL, CELL)],
                   "number": [rect(162, 29, CELL, CELL), rect(162 + CELL + GAP, 29, CELL, CELL)]},
        "items": items,
    }


def div(cls, r, text=""):
    style = f"left:{r['x']}mm;top:{r['y']}mm;width:{r['w']}mm;height:{r['h']}mm"
    return f'<div class="{cls}" style="{style}">{html.escape(text)}</div>'


CSS = """
@page { size: A4 portrait; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: "Malgun Gothic", "Noto Sans CJK KR", sans-serif; color: #000;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { position: relative; width: 210mm; height: 297mm; overflow: hidden; }
.page div { position: absolute; }
.marker { background: #000; }
.cell, .box { border: 0.6mm solid #000; }
.bubble { border: 0.5mm solid #000; border-radius: 50%; }
.line { border-bottom: 0.5mm solid #000; }
.title { font-size: 6mm; font-weight: 700; white-space: nowrap; }
.label { font-size: 4.5mm; font-weight: 700; white-space: nowrap; }
.small { font-size: 3mm; text-align: center; white-space: nowrap; }
"""


def render_html(layout):
    out = [div("marker", m) for m in layout["markers"]]
    out.append(div("title", rect(18, 18, 174, 8), layout["title"]))
    out.append(div("label", rect(122, 32.5, 9, 6), "반"))
    out.append(div("label", rect(151, 32.5, 10, 6), "번호"))
    out += [div("cell", c) for cells in layout["fields"].values() for c in cells]
    out.append(div("small", rect(18, 43, 174, 4),
                   "한 칸에 하나씩, 칸 안에 크게 씁니다. 번호는 두 칸에 씁니다(3번 → 0 3). 동그라미는 진하게 칠합니다."))
    for item in layout["items"]:
        area = item["area"]
        label_y = area["y"] + (5.5 if item["type"] == "choice" else 3)
        out.append(div("label", rect(area["x"], label_y, LABEL_W - 1, 6), item["no"]))
        for c in item["cells"]:
            if item["type"] == "choice":
                out.append(div("small", rect(c["x"], c["y"] - 4, c["w"], 4), str(c["value"])))
                out.append(div("bubble", c))
            elif item["type"] == "lines":
                for i in range(int(c["h"] // 14)):
                    out.append(div("line", rect(c["x"], c["y"] + i * 14, c["w"], 12)))
            else:
                out.append(div("box" if item["type"] == "box" else "cell", c))
    body = "\n".join(out)
    return (f'<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
            f'<title>{html.escape(layout["title"])}</title>\n<style>{CSS}</style></head>\n'
            f'<body><div class="page">\n{body}\n</div></body></html>\n')


def build(spec_path):
    spec_path = Path(spec_path)
    layout = build_layout(json.loads(spec_path.read_text(encoding="utf-8")))
    stem = spec_path.name.removesuffix(".spec.json")
    html_path = spec_path.with_name(f"{stem}.html")
    layout_path = spec_path.with_name(f"{stem}.layout.json")
    html_path.write_text(render_html(layout), encoding="utf-8")
    layout_path.write_text(json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return html_path, layout_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for arg in sys.argv[1:]:
        for path in build(arg):
            print(path)
