"""두 Gemini 웹 읽기 결과와 read_sheet.py(OMR) 결과를 맞춰 보고 확인필요.html을 만든다."""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
DEFAULT_LAYOUTS_DIR = HERE / "ssukssuk1"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import read_sheet  # noqa: E402


def _norm_title(text: str) -> str:
    return re.sub(r"\s+", "", (text or "")).casefold()


def short_test_name(layout: dict | None, fallback_title: str = "") -> str:
    """<검사>.csv 파일명에 쓸 짧은 검사 이름을 돌려준다."""
    if layout:
        tid = str(layout.get("test_id", ""))
        title = str(layout.get("title", ""))
        for key, label in (("reading", "읽기"), ("math", "셈하기"), ("writing", "쓰기")):
            if key in tid.casefold() or label in title:
                return label
        return re.sub(r'[\\/:*?"<>|]+', "_", title or tid) or "미분류"
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (fallback_title or "").strip())
    return cleaned or "미분류"


def build_layout_lookup(layouts_dir: Path = DEFAULT_LAYOUTS_DIR) -> dict[str, dict]:
    lookup: dict[str, dict] = {}
    for p in sorted(Path(layouts_dir).glob("*.layout.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for key in (d.get("title", ""), d.get("test_id", ""), p.stem.replace(".layout", "")):
            nk = _norm_title(key)
            if nk:
                lookup[nk] = d
        short = _norm_title(short_test_name(d))
        if short:
            lookup[short] = d
    return lookup


def resolve_layout(title1: str, title2: str, lookup: dict[str, dict]) -> tuple[dict | None, str, str]:
    """두 읽기의 검사 제목으로 layout.json 을 찾는다."""
    l1 = lookup.get(_norm_title(title1))
    l2 = lookup.get(_norm_title(title2))
    if l1 and l2 and l1.get("test_id") == l2.get("test_id"):
        return l1, "ok", ""
    if l1 and not l2:
        return l1, "확인 필요", f"검사 이름 불일치({title1} / {title2})"
    if l2 and not l1:
        return l2, "확인 필요", f"검사 이름 불일치({title1} / {title2})"
    if l1 and l2:
        return None, "확인 필요", f"서로 다른 검사로 판독({title1} / {title2})"
    return None, "확인 필요", f"알 수 없는 검사({title1} / {title2})"


def merge_number(f1: str, s1: str, f2: str, s2: str) -> tuple[str, str, str]:
    """번호 두 칸의 두 읽기를 맞춰 본다. '3 + 빈칸'은 3번으로 읽되 확인 필요."""
    if f1 != f2 or s1 != s2 or "?" in (f1, s1, f2, s2):
        guess = ""
        if f1 == f2 and f1.isdigit() and "빈칸" in (s1, s2):
            guess = str(int(f1))
        return (guess or "?"), "확인 필요", f"번호 읽기 불일치/모름 ({f1}+{s1} / {f2}+{s2})"

    f, s = f1, s1
    if f == "빈칸" and s == "빈칸":
        return "?", "확인 필요", "번호가 모두 빈칸"
    if f.isdigit() and s == "빈칸":
        return str(int(f)), "확인 필요", "번호 첫 칸만 씀(둘째 칸 빈칸)"
    if f == "빈칸" and s.isdigit():
        return str(int(s)), "확인 필요", "번호 둘째 칸만 씀(첫 칸 빈칸)"
    if f.isdigit() and s.isdigit():
        return str(int(f + s)), "ok", ""
    return f"{f}{s}", "확인 필요", "번호 형식 확인 필요"


def merge_class(c1: str, c2: str) -> tuple[str, str, str]:
    if c1 == c2 and c1 not in ("?", "", "빈칸"):
        return c1, "ok", ""
    return (c1 if c1 == c2 and c1 else "?"), "확인 필요", f"반 읽기 불일치/모름 ({c1} / {c2})"


def merge_item(
    v1: str,
    v2: str,
    *,
    omr_val: str | None = None,
    omr_why: str = "",
) -> tuple[str, str, str]:
    """단일 문항의 두 LLM 읽기와 OMR(선택)을 비교한다."""
    invalid = ("?", "", "빈칸")
    if v1 in invalid or v2 in invalid:
        return "?", "확인 필요", f"모름/빈칸 포함 ({v1} / {v2})"
    if v1 != v2:
        return "?", "확인 필요", f"두 읽기 불일치 ({v1} / {v2})"
    if omr_val is not None and omr_val != v1:
        return v1, "확인 필요", f"두 LLM 일치({v1})하나 OMR 다름({omr_val})"
    if omr_why == "두 곳 이상 표시가 비슷함":
        return v1, "확인 필요", f"두 LLM 일치({v1})하나 OMR 두 곳 표시 의심"
    return v1, "ok", ""


def _run_omr_for_page(img: np.ndarray, layout: dict) -> tuple[np.ndarray, float, dict[str, dict], str | None]:
    """쪽 이미지에 read_sheet.py 정렬과 mark 판별을 적용한다."""
    try:
        aligned, ppm = read_sheet.align_page(img, layout)
    except ValueError as exc:
        ppm = img.shape[1] / float(layout["page"]["width_mm"])
        return img, ppm, {}, str(exc)

    omr_by_no: dict[str, dict] = {}
    for item in layout.get("items", []):
        if item.get("read_by") != "mark":
            continue
        cells = item.get("cells", [])
        scores = [read_sheet.bubble_score(aligned, c, ppm) for c in cells]
        best_i, status, why = read_sheet.decide(scores)
        val = None
        if best_i is not None and 1 <= best_i <= len(cells):
            val = str(cells[best_i - 1].get("value", best_i))
        omr_by_no[str(item["no"])] = {
            "answer": val,
            "status": status,
            "why": why,
        }
    return aligned, ppm, omr_by_no, None


def _padded_rect(rect: dict, page: dict, *, left: float = 3, right: float = 3, top: float = 2, bottom: float = 2) -> dict:
    x = max(0.0, float(rect["x"]) - left)
    y = max(0.0, float(rect["y"]) - top)
    max_w = float(page["width_mm"]) - x
    max_h = float(page["height_mm"]) - y
    w = min(max_w, float(rect["w"]) + left + right)
    h = min(max_h, float(rect["h"]) + top + bottom)
    return {"x": x, "y": y, "w": w, "h": h}


def _crop_and_save(image: np.ndarray, rect: dict, ppm: float, out_path: Path) -> None:
    crop = read_sheet.crop_mm(image, rect, ppm)
    if crop.size == 0:
        crop = image[: min(120, image.shape[0]), :]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", crop)
    if ok:
        out_path.write_bytes(buf.tobytes())


def _rect_for_target(layout: dict | None, target: str) -> dict:
    page = (layout or {}).get("page") or {"width_mm": 210, "height_mm": 297}
    if not layout:
        return {"x": 15, "y": 15, "w": 180, "h": 30}
    if target == "반":
        rects = layout.get("fields", {}).get("class") or []
        if rects:
            return _padded_rect(rects[0], page, left=14, right=4, top=4, bottom=4)
    if target == "번호":
        rects = layout.get("fields", {}).get("number") or []
        if rects:
            x0 = min(float(r["x"]) for r in rects)
            y0 = min(float(r["y"]) for r in rects)
            x1 = max(float(r["x"]) + float(r["w"]) for r in rects)
            y1 = max(float(r["y"]) + float(r["h"]) for r in rects)
            return _padded_rect({"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}, page, left=16, right=4, top=4, bottom=4)
    for item in layout.get("items", []):
        if str(item["no"]) == target and "area" in item:
            return _padded_rect(item["area"], page, left=3, right=3, top=2, bottom=2)
    return {"x": 15, "y": 15, "w": 180, "h": 30}


def _read_csv_by_page(path: Path) -> dict[int, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return {int(r["쪽번호"]): r for r in rows if str(r.get("쪽번호", "")).isdigit()}


def _format_cell_display(val: str, status: str, r1: str, r2: str, omr_val: str | None) -> str:
    if status == "ok":
        return val
    if r1 != r2:
        return f"[확인] {r1}/{r2}"
    if omr_val is not None and omr_val != val:
        return f"[확인] {val}(OMR:{omr_val})"
    return f"[확인] {val}"


def _render_review_html(reviews: list[dict], out_path: Path) -> None:
    cards: list[str] = []
    for idx, rev in enumerate(reviews):
        img_tag = f'<img src="{html.escape(rev["crop"])}" alt="문항 그림">' if rev.get("crop") else "<span>그림 없음</span>"
        omr_txt = html.escape(rev["omr"]) if rev.get("omr") else "-"
        cards.append(
            f'<div class="card" data-page="{html.escape(str(rev["page"]))}" data-test="{html.escape(rev["test"])}" data-field="{html.escape(rev["field"])}">'
            f'<div class="meta"><strong>{html.escape(rev["test"])}</strong> · 쪽 {rev["page"]} · 반 {html.escape(rev["class"])} · 번호 {html.escape(rev["number"])} · <b>{html.escape(rev["field_label"])}</b></div>'
            f'<div class="why">{html.escape(rev["why"])}</div>'
            f'<div class="crop">{img_tag}</div>'
            f'<div class="vals">'
            f'<label><input type="radio" name="pick_{idx}" value="{html.escape(rev["r1"])}"> 읽기1({html.escape(rev["acct1"])}): <code>{html.escape(rev["r1"])}</code></label>'
            f'<label><input type="radio" name="pick_{idx}" value="{html.escape(rev["r2"])}"> 읽기2({html.escape(rev["acct2"])}): <code>{html.escape(rev["r2"])}</code></label>'
            f'<span>OMR: <code>{omr_txt}</code></span>'
            f'<label>직접 입력: <input type="text" class="manual" value="{html.escape(rev["suggested"])}" size="6"></label>'
            f'</div></div>'
        )

    body = "\n".join(cards) if cards else "<p>확인 필요한 칸이 없습니다.</p>"
    doc = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>답안지 확인 필요 목록 ({len(reviews)}건)</title>
<style>
body {{ font-family: "Malgun Gothic", sans-serif; margin: 20px; background: #f6f7f9; color: #111; }}
h1 {{ font-size: 20px; margin-bottom: 6px; }}
.summary {{ color: #444; margin-bottom: 16px; }}
.card {{ background: #fff; border: 1px solid #d5d8de; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; }}
.meta {{ font-size: 14px; margin-bottom: 4px; }}
.why {{ color: #b42318; font-size: 13px; margin-bottom: 8px; }}
.crop img {{ max-width: 100%; max-height: 110px; border: 1px solid #e2e4e9; background: #fff; }}
.vals {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-top: 8px; font-size: 13px; }}
code {{ background: #eef1f6; padding: 1px 5px; border-radius: 4px; }}
button {{ padding: 6px 12px; border-radius: 6px; border: 1px solid #2b6cb0; background: #2b6cb0; color: #fff; cursor: pointer; }}
#copied {{ margin-left: 8px; color: #1a7f37; font-size: 13px; }}
</style></head><body>
<h1>답안지 확인 필요 목록 ({len(reviews)}건)</h1>
<p class="summary">각 칸의 그림을 보고 읽기1·읽기2·OMR 가운데 맞는 값을 고르거나 직접 입력하세요.
<button type="button" onclick="copyPicks()">고른 값 CSV 복사</button><span id="copied"></span></p>
{body}
<script>
document.querySelectorAll('.card').forEach(card => {{
  const input = card.querySelector('.manual');
  card.querySelectorAll('input[type=radio]').forEach(r => {{
    r.addEventListener('change', () => {{ input.value = r.value; }});
  }});
}});
function copyPicks() {{
  const lines = ['검사,쪽,항목,확정값'];
  document.querySelectorAll('.card').forEach(c => {{
    const v = c.querySelector('.manual').value.trim();
    lines.push([c.dataset.test, c.dataset.page, c.dataset.field, v].join(','));
  }});
  navigator.clipboard?.writeText(lines.join('\\n')).then(() => {{
    document.getElementById('copied').textContent = '복사됨';
  }});
}}
</script></body></html>
"""
    out_path.write_text(doc, encoding="utf-8")


def merge_run(out_dir: Path, *, layouts_dir: Path = DEFAULT_LAYOUTS_DIR) -> dict:
    """실행 폴더의 두 Gemini 읽기 결과와 OMR 결과를 맞춰 보고 표·HTML을 저장한다."""
    out_dir = Path(out_dir)
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    state = json.loads((out_dir / "batch_state.json").read_text(encoding="utf-8"))
    lookup = build_layout_lookup(layouts_dir)
    pages_dir = out_dir / "pages"
    crops_dir = out_dir / "crops"

    by_page_image = {int(p["page"]): pages_dir / p["image"] for p in manifest["pages"]}
    per_test_rows: dict[str, list[dict[str, str]]] = {}
    per_test_omr_rows: dict[str, list[dict[str, str]]] = {}
    per_test_compare_rows: dict[str, list[dict[str, str]]] = {}
    reviews: list[dict] = []

    total_cells = 0
    matched_cells = 0
    llm_matched_cells = 0

    for batch in manifest["batches"]:
        bid = batch["batch_id"]
        readings = state["batches"].get(bid, {}).get("readings", [])
        if len(readings) < 2:
            raise ValueError(f"{bid} 에 두 계정의 읽기 결과가 모두 없습니다({len(readings)}개).")
        r1_info, r2_info = readings[0], readings[1]
        r1_rows = _read_csv_by_page(out_dir / r1_info["csv"])
        r2_rows = _read_csv_by_page(out_dir / r2_info["csv"])
        acct1, acct2 = r1_info["account"], r2_info["account"]

        for pno in batch["pages"]:
            pno = int(pno)
            row1 = r1_rows[pno]
            row2 = r2_rows[pno]
            layout, test_status, test_why = resolve_layout(row1["검사"], row2["검사"], lookup)
            test_key = short_test_name(layout, row1["검사"] or row2["검사"])

            img_path = by_page_image[pno]
            img = cv2.imdecode(np.frombuffer(img_path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"쪽 이미지를 읽지 못했습니다: {img_path}")

            if layout is not None:
                aligned, ppm, omr_by_no, omr_err = _run_omr_for_page(img, layout)
            else:
                aligned, ppm, omr_by_no, omr_err = img, img.shape[1] / 210.0, {}, test_why

            cls_val, cls_status, cls_why = merge_class(row1["반"], row2["반"])
            num_val, num_status, num_why = merge_number(
                row1["번호첫칸"], row1["번호둘째칸"], row2["번호첫칸"], row2["번호둘째칸"]
            )

            flagged_labels: list[str] = []
            page_summary_row: dict[str, str] = {"쪽": str(pno), "반": cls_val if cls_status == "ok" else _format_cell_display(cls_val, cls_status, row1["반"], row2["반"], None), "번호": num_val if num_status == "ok" else f"[확인] {num_val}"}
            omr_summary_row: dict[str, str] = {"쪽": str(pno), "반": "", "번호": "", "오류": omr_err or ""}

            def record_review(field_key: str, crop_tag: str, field_label: str, val1: str, val2: str, omr_text: str, suggested: str, why: str) -> None:
                crop_name = f"page_{pno:03d}_{crop_tag}.png"
                _crop_and_save(aligned, _rect_for_target(layout, field_key), ppm, crops_dir / crop_name)
                reviews.append({
                    "page": pno,
                    "test": test_key,
                    "class": cls_val,
                    "number": num_val,
                    "field": field_key,
                    "field_label": field_label,
                    "r1": val1,
                    "r2": val2,
                    "acct1": acct1,
                    "acct2": acct2,
                    "omr": omr_text,
                    "suggested": suggested,
                    "why": why,
                    "crop": f"crops/{crop_name}",
                })

            if test_status != "ok":
                flagged_labels.append("검사")
                record_review("검사", "test", "검사 이름", row1["검사"], row2["검사"], "", test_key, test_why)

            # 반·번호도 일치 여부 집계에 포함
            total_cells += 2
            if cls_status == "ok":
                matched_cells += 1
                llm_matched_cells += 1
            else:
                if row1["반"] == row2["반"] and row1["반"] not in ("?", "", "빈칸"):
                    llm_matched_cells += 1
                flagged_labels.append("반")
                record_review("반", "class", "반", row1["반"], row2["반"], "", cls_val, cls_why)

            if num_status == "ok":
                matched_cells += 1
                llm_matched_cells += 1
            else:
                if (row1["번호첫칸"], row1["번호둘째칸"]) == (row2["번호첫칸"], row2["번호둘째칸"]) and "?" not in (row1["번호첫칸"], row1["번호둘째칸"]):
                    llm_matched_cells += 1
                flagged_labels.append("번호")
                record_review(
                    "번호",
                    "number",
                    "번호",
                    f"{row1['번호첫칸']}+{row1['번호둘째칸']}",
                    f"{row2['번호첫칸']}+{row2['번호둘째칸']}",
                    "",
                    num_val,
                    num_why,
                )

            per_test_compare_rows.setdefault(test_key, [])
            for q in range(1, 26):
                q_str = str(q)
                v1 = row1[q_str]
                v2 = row2[q_str]
                omr_info = omr_by_no.get(q_str, {})
                omr_val = omr_info.get("answer")
                omr_why = omr_info.get("why", "")
                omr_summary_row[q_str] = omr_val if omr_val is not None else (omr_info.get("status", "") if omr_info else "")

                final_val, status, why = merge_item(v1, v2, omr_val=omr_val, omr_why=omr_why)
                total_cells += 1
                if v1 == v2 and v1 not in ("?", "", "빈칸"):
                    llm_matched_cells += 1
                if status == "ok":
                    matched_cells += 1
                else:
                    flagged_labels.append(f"{q_str}번")
                    record_review(q_str, f"q{q:02d}", f"{q_str}번", v1, v2, omr_val or "", final_val, why)

                page_summary_row[q_str] = _format_cell_display(final_val, status, v1, v2, omr_val)
                per_test_compare_rows[test_key].append({
                    "쪽": str(pno),
                    "문항": q_str,
                    "읽기1": v1,
                    "읽기1_계정": acct1,
                    "읽기2": v2,
                    "읽기2_계정": acct2,
                    "OMR": omr_val or "",
                    "최종": final_val,
                    "상태": status,
                    "까닭": why,
                })

            page_summary_row["확인필요"] = ", ".join(flagged_labels)
            per_test_rows.setdefault(test_key, []).append(page_summary_row)
            per_test_omr_rows.setdefault(test_key, []).append(omr_summary_row)

    main_fields = ["쪽", "반", "번호"] + [str(i) for i in range(1, 26)] + ["확인필요"]
    omr_fields = ["쪽", "반", "번호"] + [str(i) for i in range(1, 26)] + ["오류"]
    cmp_fields = ["쪽", "문항", "읽기1", "읽기1_계정", "읽기2", "읽기2_계정", "OMR", "최종", "상태", "까닭"]

    written_csvs: list[str] = []
    for test_key, rows in sorted(per_test_rows.items()):
        main_path = out_dir / f"{test_key}.csv"
        with main_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=main_fields)
            w.writeheader()
            w.writerows(rows)
        written_csvs.append(main_path.name)

        omr_path = out_dir / f"{test_key}_omr.csv"
        with omr_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=omr_fields)
            w.writeheader()
            w.writerows(per_test_omr_rows[test_key])

        cmp_path = out_dir / f"{test_key}_비교.csv"
        with cmp_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cmp_fields)
            w.writeheader()
            w.writerows(per_test_compare_rows[test_key])

    review_html = out_dir / "확인필요.html"
    _render_review_html(reviews, review_html)

    agreement_rate = round(matched_cells / max(total_cells, 1) * 100.0, 2)
    llm_agreement_rate = round(llm_matched_cells / max(total_cells, 1) * 100.0, 2)
    summary = {
        "pages": len(by_page_image),
        "total_cells": total_cells,
        "matched_cells": matched_cells,
        "llm_matched_cells": llm_matched_cells,
        "llm_agreement_rate": llm_agreement_rate,
        "agreement_rate": agreement_rate,
        "review_count": len(reviews),
        "csv_files": written_csvs,
        "review_html": review_html.name,
    }
    (out_dir / "merge_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="두 Gemini 읽기 결과와 OMR을 맞춰 보고 확인필요.html을 생성")
    parser.add_argument("run_dir", type=Path, help="llm_batch.py 실행 폴더")
    parser.add_argument("--layouts-dir", type=Path, default=DEFAULT_LAYOUTS_DIR, help="*.layout.json 폴더")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    summary = merge_run(args.run_dir, layouts_dir=args.layouts_dir)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
