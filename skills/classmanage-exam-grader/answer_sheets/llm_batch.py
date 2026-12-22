"""반 답안지 PDF를 쪽 그림으로 나누고 여러 Gemini 웹 계정으로 두 번씩 나눠 판독한다."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from pathlib import Path
from typing import Callable, Iterable

import cv2
import fitz
import numpy as np

HERE = Path(__file__).resolve().parent
DEFAULT_LAYOUTS_DIR = HERE / "ssukssuk1"
_CHROME_PROFILES_DIR = HERE.parents[1] / "util-chrome-profiles"
if str(_CHROME_PROFILES_DIR) not in sys.path:
    sys.path.insert(0, str(_CHROME_PROFILES_DIR))

import gemini_web  # noqa: E402

CSV_COLUMNS = (
    ["쪽번호", "검사", "반", "번호첫칸", "번호둘째칸"]
    + [str(i) for i in range(1, 26)]
    + ["애매한것"]
)


def load_layouts(layouts_dir: Path = DEFAULT_LAYOUTS_DIR) -> list[dict]:
    """폴더 안 *.layout.json 을 읽어 목록으로 돌려준다."""
    paths = sorted(Path(layouts_dir).glob("*.layout.json"))
    if not paths:
        raise ValueError(f"layout.json 파일을 찾지 못했습니다: {layouts_dir}")
    return [json.loads(p.read_text(encoding="utf-8")) for p in paths]


def _format_no_ranges(numbers: list[str]) -> str:
    """연속된 문항 번호를 '1~25'처럼 줄여 쓴다."""
    if all(n.isdigit() for n in numbers):
        nums = [int(n) for n in numbers]
        if nums == list(range(nums[0], nums[-1] + 1)) and len(nums) > 2:
            return f"{nums[0]}~{nums[-1]}"
    return ", ".join(numbers)


def describe_layout_items(layout: dict) -> list[str]:
    """layout.json 의 문항 모양(choice 지수·보기, digits 칸수·허용문자 등)을 요약한다."""
    groups: list[tuple[tuple, list[str]]] = []
    index_by_key: dict[tuple, int] = {}
    for item in layout.get("items", []):
        itype = item.get("type", "")
        cells = item.get("cells") or []
        values = tuple(str(c.get("value", "")) for c in cells if "value" in c)
        allow = str(item.get("allow", ""))
        key = (itype, len(cells), values, allow)
        if key not in index_by_key:
            index_by_key[key] = len(groups)
            groups.append((key, []))
        groups[index_by_key[key]][1].append(str(item["no"]))

    lines: list[str] = []
    for (itype, count, values, allow), nos in groups:
        span = _format_no_ranges(nos)
        if itype == "choice":
            opts = "/".join(values) if values else "/".join(str(i) for i in range(1, count + 1))
            lines.append(f"  - {span}번: 동그라미 고르기 {count}지({opts})")
        elif itype == "digits":
            allow_desc = f", 허용 글자 `{allow}`" if allow else ""
            lines.append(f"  - {span}번: 숫자 쓰기 {count}칸(오른쪽 끝 맞춤·빈 칸 제외{allow_desc})")
        elif itype == "chars":
            lines.append(f"  - {span}번: 글자 쓰기 {count}칸")
        else:
            lines.append(f"  - {span}번: {itype}")
    return lines


def build_prompt_from_layouts(layouts: list[dict], page_numbers: list[int]) -> str:
    """layout.json 들을 바탕으로 Gemini 웹 판독 지시문을 만든다."""
    titles = [str(d.get("title") or d.get("test_id")) for d in layouts]
    lines = [
        "붙인 그림만 판독하라. 다른 파일을 읽거나 파일을 고치거나 만들지 마라.",
        "",
        f"첨부된 답안지 그림 {len(page_numbers)}장(쪽번호 {', '.join(str(n) for n in page_numbers)})을 쪽마다 판독하라.",
        "- 각 그림 맨 위 가운데에 인쇄된 'PAGE 숫자'의 숫자가 `쪽번호`다.",
        f"- 각 답안지 위쪽 제목이 `검사`다({' / '.join(titles)} 중 하나를 그대로 적는다).",
        "- 위쪽 '반' 칸(1칸)과 '번호' 칸(2칸: 번호첫칸, 번호둘째칸)에 손글씨 숫자가 있다.",
        "- 동그라미 문항은 번호/기호 아래 빈 동그라미를 칠한 곳을 고른다. 휘갈기거나 ✓ 만 하거나 칸 밖으로 삐친 것도 있다.",
        "- 숫자 쓰기 문항은 칸에 적힌 최종 수만 이어 적어 읽는다(예: 빈칸·빈칸·3·4 -> 34, 소수점이 있으면 3.5처럼 점 포함). 손글씨 1과 7, 0과 6을 헷갈리지 않게 주의한다.",
        "- 추측하지 말고, 표시/글씨가 없거나 둘 이상이거나 확실하지 않으면 답을 `?` 로 쓰고 `애매한것`에 `문항:까닭`을 적어라. 틀린 답을 맞다고 하는 것이 `?` 보다 훨씬 나쁘다.",
        "- 빈 칸(예: 번호 둘째 칸을 비운 경우)은 `빈칸`, 못 읽으면 `?` 로 적는다.",
        "",
        "검사별 문항 모양:",
    ]
    for layout in layouts:
        title = layout.get("title") or layout.get("test_id")
        lines.append(f"[{title}]")
        lines.extend(describe_layout_items(layout))

    header = ",".join(CSV_COLUMNS)
    lines.extend([
        "",
        f"출력은 아래 CSV(헤더 1줄 + 데이터 {len(page_numbers)}줄, 모두 {len(page_numbers) + 1}줄)만 코드 블록으로(설명 없이):",
        "```csv",
        header,
        f"<쪽번호>,<검사>,<반>,<번호첫칸>,<번호둘째칸>,<1~25번 답>,\"<문항번호:까닭; …>\"",
        "```",
    ])
    return "\n".join(lines) + "\n"


def _stamp_page_number(image: np.ndarray, page_no: int) -> np.ndarray:
    """그림 맨 위 여백 가운데(네 귀퉁이 표식과 제목 사이)에 쪽 번호를 인쇄한다."""
    out = image.copy()
    h, w = out.shape[:2]
    label = f"PAGE {page_no}"
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = max(0.8, w / 1600.0 * 1.1)
    thickness = max(2, round(scale * 2.2))
    (tw, th), baseline = cv2.getTextSize(label, font, scale, thickness)
    cx = (w - tw) // 2
    cy = max(th + 12, int(h * 0.038))
    pad = 8
    cv2.rectangle(out, (cx - pad, cy - th - pad), (cx + tw + pad, cy + baseline + pad), (255, 255, 255), -1)
    cv2.putText(out, label, (cx, cy), font, scale, (0, 0, 0), thickness, cv2.LINE_AA)
    return out


def split_pdf_to_pages(pdf_path: Path, pages_dir: Path, *, dpi: int = 200) -> list[dict]:
    """PDF 각 쪽을 200dpi PNG로 나누고 쪽 번호를 붙여 저장한다."""
    doc = fitz.open(pdf_path)
    if len(doc) == 0:
        raise ValueError(f"PDF에 쪽이 없습니다: {pdf_path}")
    pages_dir.mkdir(parents=True, exist_ok=True)
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    pages: list[dict] = []
    try:
        for idx, page in enumerate(doc, 1):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = cv2.imdecode(np.frombuffer(pix.tobytes("png"), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"{idx}쪽 이미지를 디코딩하지 못했습니다.")
            stamped = _stamp_page_number(img, idx)
            out_path = pages_dir / f"page_{idx:03d}.png"
            ok, buf = cv2.imencode(".png", stamped)
            if not ok:
                raise ValueError(f"{idx}쪽 PNG 인코딩에 실패했습니다.")
            out_path.write_bytes(buf.tobytes())
            pages.append({"page": idx, "image": out_path.name})
    finally:
        doc.close()
    return pages


def make_batches(pages: list[dict], per: int) -> list[dict]:
    """쪽 목록을 --per 개씩 묶음으로 나눈다."""
    if per < 1:
        raise ValueError("--per 는 1 이상이어야 합니다.")
    batches: list[dict] = []
    for i in range(0, len(pages), per):
        chunk = pages[i : i + per]
        batches.append({
            "batch_id": f"batch_{len(batches) + 1:03d}",
            "pages": [p["page"] for p in chunk],
            "images": [p["image"] for p in chunk],
        })
    return batches


def build_batch_pdf(image_paths: list[Path], out_pdf: Path) -> Path:
    """그림 여러 장을 한 묶음 PDF로 합친다(--per가 10 초과일 때 대비)."""
    doc = fitz.open()
    try:
        for img_path in image_paths:
            img_doc = fitz.open(img_path)
            try:
                rect = img_doc[0].rect
                page = doc.new_page(width=rect.width, height=rect.height)
                page.insert_image(rect, filename=str(img_path))
            finally:
                img_doc.close()
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out_pdf))
    finally:
        doc.close()
    return out_pdf


def _clean_cell(val: str) -> str:
    s = (val or "").strip()
    if s in ("빈 칸", "공백", "(빈칸)"):
        return "빈칸"
    return s


def parse_batch_csv(raw_text: str, expected_pages: Iterable[int]) -> list[dict[str, str]]:
    """Gemini 응답에서 CSV를 뽑아 검증하고 쪽별 dict 목록을 돌려준다."""
    csv_text = gemini_web.extract_csv_response(raw_text)
    # 제미나이가 답 끝에 붙이는 출처 표시 "```[cite: 1, 2]" 를 지운다(ISSUE-003 12-22)
    csv_text = re.sub(r"\[cite(?:_start|_end)?:?[^\]]*\]", "", csv_text)
    lines = [
        line for line in csv_text.replace("\r\n", "\n").split("\n")
        if line.strip() and not line.strip().startswith("```")
    ]
    header_idx = None
    for idx, line in enumerate(lines):
        if "쪽번호" in line and "번호첫칸" in line:
            header_idx = idx
            break
    if header_idx is None:
        raise ValueError("응답에서 CSV 헤더(쪽번호, ..., 번호첫칸)를 찾지 못했습니다.")

    reader = csv.reader(io.StringIO("\n".join(lines[header_idx:])))
    rows_raw = list(reader)
    if len(rows_raw) < 2:
        raise ValueError("CSV 데이터 줄이 없습니다.")

    expected_set = {int(p) for p in expected_pages}
    by_page: dict[int, dict[str, str]] = {}
    for row in rows_raw[1:]:
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < 30:
            raise ValueError(f"CSV 칸 수가 부족합니다({len(row)}칸): {row}")
        if len(row) > 31:
            row = row[:30] + [",".join(row[30:])]
        elif len(row) == 30:
            row = row + [""]
        record = {col: _clean_cell(val) for col, val in zip(CSV_COLUMNS, row)}
        page_str = record["쪽번호"]
        m_page = page_str.lstrip("pPpagePAGE .")
        if not m_page.isdigit():
            raise ValueError(f"쪽번호를 해석하지 못했습니다: {page_str!r}")
        pno = int(m_page)
        record["쪽번호"] = str(pno)
        if not record["번호첫칸"]:
            record["번호첫칸"] = "빈칸"
        if not record["번호둘째칸"]:
            record["번호둘째칸"] = "빈칸"
        by_page[pno] = record

    missing = sorted(expected_set - set(by_page))
    if missing:
        raise ValueError(f"응답에 빠진 쪽이 있습니다: {missing}")
    return [by_page[p] for p in sorted(expected_set)]


def write_parsed_csv(rows: list[dict[str, str]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _load_parsed_csv(path: Path, expected_pages: list[int]) -> list[dict[str, str]] | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        got = {int(r["쪽번호"]) for r in rows if str(r.get("쪽번호", "")).isdigit()}
        if set(expected_pages).issubset(got):
            return rows
    except (OSError, ValueError, KeyError):
        return None
    return None


def planned_accounts_for_batch(accounts: list[str], batch_index: int) -> tuple[str, str]:
    """묶음마다 서로 다른 두 계정을 돌아가며 배정한다."""
    if len(accounts) < 2:
        raise ValueError("서로 다른 두 계정이 따로 읽으려면 --accounts 에 최소 2개 계정이 필요합니다.")
    a = accounts[batch_index % len(accounts)]
    b = accounts[(batch_index + 1) % len(accounts)]
    return a, b


def _is_quota_or_account_error(msg: str) -> bool:
    low = msg.casefold()
    return any(k in low for k in ("한도", "limit", "로그인", "sign in", "오류", "찾지 못했", "업로드", "거부", "응답이 끝나지"))


def run_batch(
    pdf_path: Path,
    accounts: list[str],
    out_dir: Path,
    *,
    per: int = 5,
    dpi: int = 200,
    layouts_dir: Path = DEFAULT_LAYOUTS_DIR,
    ask_fn: Callable[[str, list[Path], str], str] | None = None,
    sleep_between: float = 1.0,
) -> dict:
    """반 PDF를 나눠 계정별 2회 판독을 실행하고 이미 끝난 묶음은 건너뛴다."""
    clean_accounts = []
    for a in accounts:
        s = a.strip()
        if s and s not in clean_accounts:
            clean_accounts.append(s)
    if len(clean_accounts) < 2:
        raise ValueError("서로 다른 두 계정이 따로 읽으려면 --accounts 에 최소 2개 계정이 필요합니다.")

    out_dir = Path(out_dir)
    pages_dir = out_dir / "pages"
    prompts_dir = out_dir / "prompts"
    responses_dir = out_dir / "responses"
    out_dir.mkdir(parents=True, exist_ok=True)
    prompts_dir.mkdir(parents=True, exist_ok=True)
    responses_dir.mkdir(parents=True, exist_ok=True)

    layouts = load_layouts(layouts_dir)
    manifest_path = out_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        pages = manifest["pages"]
        batches = manifest["batches"]
    else:
        pages = split_pdf_to_pages(Path(pdf_path), pages_dir, dpi=dpi)
        batches = make_batches(pages, per)
        manifest = {
            "source_pdf": str(Path(pdf_path).resolve()),
            "dpi": dpi,
            "per": per,
            "layouts_dir": str(Path(layouts_dir).resolve()),
            "pages": pages,
            "batches": batches,
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    state_path = out_dir / "batch_state.json"
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    else:
        state = {"batches": {}}

    ask_impl = ask_fn or gemini_web.ask
    disabled_accounts: set[str] = set()
    stats = {"batches_total": len(batches), "skipped_readings": 0, "completed_readings": 0, "errors": []}

    for b_idx, batch in enumerate(batches):
        bid = batch["batch_id"]
        page_nums = [int(p) for p in batch["pages"]]
        img_paths = [pages_dir / name for name in batch["images"]]
        if len(img_paths) > 10:
            bundle_pdf = out_dir / "bundles" / f"{bid}.pdf"
            if not bundle_pdf.is_file():
                build_batch_pdf(img_paths, bundle_pdf)
            send_files = [bundle_pdf]
        else:
            send_files = img_paths

        prompt = build_prompt_from_layouts(layouts, page_nums)
        (prompts_dir / f"{bid}.txt").write_text(prompt, encoding="utf-8")

        b_entry = state["batches"].setdefault(bid, {"pages": page_nums, "readings": []})
        # 이미 저장된 유효 응답을 검증해 유지(건너뛰기)
        valid_readings: list[dict] = []
        used_accounts: set[str] = set()
        for r in b_entry.get("readings", []):
            csv_rel = r.get("csv")
            acct = r.get("account", "")
            if csv_rel and acct and acct not in used_accounts:
                if _load_parsed_csv(out_dir / csv_rel, page_nums) is not None:
                    valid_readings.append(r)
                    used_accounts.add(acct)
        b_entry["readings"] = valid_readings

        if len(valid_readings) >= 2:
            stats["skipped_readings"] += 2
            continue
        if len(valid_readings) == 1:
            stats["skipped_readings"] += 1

        primary_pair = planned_accounts_for_batch(clean_accounts, b_idx)
        candidate_order = list(primary_pair) + [a for a in clean_accounts if a not in primary_pair]
        failed_this_batch: set[str] = set()

        while len(b_entry["readings"]) < 2:
            candidates = [
                a for a in candidate_order
                if a not in used_accounts and a not in disabled_accounts and a not in failed_this_batch
            ]
            if not candidates:
                state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                raise RuntimeError(
                    f"{bid} 판독에 쓸 수 있는 계정이 남지 않았습니다. "
                    f"(사용 불가: {sorted(disabled_accounts)}, 이번 묶음 실패: {sorted(failed_this_batch)}, 완료된 읽기: {stats['completed_readings']})"
                    + ("\n까닭:\n  " + "\n  ".join(stats["errors"][-len(failed_this_batch):]) if stats["errors"] else "")
                )
            acct = candidates[0]
            try:
                t0 = time.monotonic()
                raw = ask_impl(acct, send_files, prompt)
                parsed_rows = parse_batch_csv(raw, page_nums)
                elapsed = round(time.monotonic() - t0, 2)
                raw_path = responses_dir / f"{bid}__{acct}.txt"
                csv_path = responses_dir / f"{bid}__{acct}.csv"
                raw_path.write_text(raw.rstrip() + "\n", encoding="utf-8")
                write_parsed_csv(parsed_rows, csv_path)
                b_entry["readings"].append({
                    "account": acct,
                    "raw": str(raw_path.relative_to(out_dir)).replace("\\", "/"),
                    "csv": str(csv_path.relative_to(out_dir)).replace("\\", "/"),
                    "elapsed_sec": elapsed,
                })
                used_accounts.add(acct)
                stats["completed_readings"] += 1
                state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                if sleep_between > 0:
                    time.sleep(sleep_between)
            except Exception as exc:
                err_msg = f"{bid} ({acct}): {exc}"
                stats["errors"].append(err_msg)
                failed_this_batch.add(acct)
                if _is_quota_or_account_error(str(exc)):
                    disabled_accounts.add(acct)
                state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"manifest": manifest, "state": state, "stats": stats}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="반 답안지 PDF를 여러 Gemini 웹 계정으로 묶음 판독")
    parser.add_argument("pdf", type=Path, help="스캔된 반 답안지 PDF")
    parser.add_argument("--accounts", required=True, help="쉼표로 구분한 Gemini 계정 목록(2개 이상, 예: 262a160,262a161,262a162)")
    parser.add_argument("--out", required=True, type=Path, help="실행 결과 폴더(저장소 밖 데이터 폴더)")
    parser.add_argument("--per", type=int, default=5, help="묶음당 쪽 수(기본 5)")
    parser.add_argument("--dpi", type=int, default=200, help="PDF 분할 해상도 DPI(기본 200)")
    parser.add_argument("--layouts-dir", type=Path, default=DEFAULT_LAYOUTS_DIR, help="*.layout.json 폴더")
    parser.add_argument("--no-merge", action="store_true", help="판독 후 맞춰 보기(llm_merge)를 실행하지 않음")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    accounts = [x.strip() for x in args.accounts.split(",") if x.strip()]
    t0 = time.monotonic()
    res = run_batch(
        args.pdf,
        accounts,
        args.out,
        per=args.per,
        dpi=args.dpi,
        layouts_dir=args.layouts_dir,
    )
    elapsed = round(time.monotonic() - t0, 2)
    summary = {"elapsed_sec": elapsed, **res["stats"]}
    if not args.no_merge:
        try:
            import llm_merge  # noqa: E402
            summary["merge"] = llm_merge.merge_run(args.out, layouts_dir=args.layouts_dir)
        except ImportError:
            pass
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
