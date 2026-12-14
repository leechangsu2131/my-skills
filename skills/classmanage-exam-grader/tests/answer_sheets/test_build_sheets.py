import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "answer_sheets"))
import build_sheets as bs  # noqa: E402

# 가짜 문항 — 실제 검사지와 관계없음
ITEMS = [
    {"no": "1", "type": "choice", "options": 5},
    {"no": "2", "type": "digits", "cells": 3},
    {"no": "3", "type": "chars", "cells": 15},
    {"no": "4", "type": "lines", "lines": 2},
    {"no": "5", "type": "box", "height_mm": 30},
]


def spec(items):
    return {"test_id": "fake", "title": "가짜 검사 답안지", "items": items}


def overlaps(a, b):
    return (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
            and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])


def test_cells_stay_on_page_without_overlap():
    layout = bs.build_layout(spec(ITEMS))
    boxes = list(layout["markers"])
    boxes += [c for cells in layout["fields"].values() for c in cells]
    boxes += [c for item in layout["items"] for c in item["cells"]]
    for i, a in enumerate(boxes):
        assert 0 <= a["x"] and a["x"] + a["w"] <= bs.PAGE_W
        assert 0 <= a["y"] and a["y"] + a["h"] <= bs.PAGE_H
        assert not any(overlaps(a, b) for b in boxes[i + 1:])
    assert [len(item["cells"]) for item in layout["items"]] == [5, 3, 15, 1, 1]


def test_overflow_and_bad_spec_raise():
    with pytest.raises(ValueError, match="한 장을 넘습니다"):
        bs.build_layout(spec([{"no": str(i), "type": "box", "height_mm": 60} for i in range(1, 6)]))
    with pytest.raises(ValueError, match="겹칩니다"):
        bs.build_layout(spec([ITEMS[0], ITEMS[0]]))
    with pytest.raises(ValueError, match="cells"):
        bs.build_layout(spec([{"no": "1", "type": "digits"}]))


def test_columns_fill_top_to_bottom():
    items = [{"no": str(i), "type": "choice", "options": 4} for i in range(1, 26)]
    areas = [i["area"] for i in bs.build_layout(dict(spec(items), columns=2))["items"]]
    assert areas[0]["x"] == areas[12]["x"] < areas[13]["x"]
    assert areas[0]["y"] == areas[13]["y"] < areas[1]["y"]


@pytest.mark.parametrize("name", ["reading", "math", "writing"])
def test_committed_sheets_match_spec(name):
    folder = Path(bs.__file__).parent / "ssukssuk1"
    data = json.loads((folder / f"{name}.spec.json").read_text(encoding="utf-8"))
    layout = bs.build_layout(data)
    assert [i["no"] for i in layout["items"]] == [str(n) for n in range(1, 26)]
    assert json.loads((folder / f"{name}.layout.json").read_text(encoding="utf-8")) == layout
    assert (folder / f"{name}.html").read_text(encoding="utf-8") == bs.render_html(layout)


def test_build_writes_html_and_layout(tmp_path):
    path = tmp_path / "fake.spec.json"
    path.write_text(json.dumps(spec(ITEMS), ensure_ascii=False), encoding="utf-8")
    html_path, layout_path = bs.build(path)
    assert html_path.name == "fake.html" and "size: A4 portrait" in html_path.read_text(encoding="utf-8")
    assert json.loads(layout_path.read_text(encoding="utf-8"))["items"][2]["read_by"] == "ocr"
