"""auto_split.py 의 page_ranges.json 값을 만들어 둔 진도표 행 JSON 에 채운다(ISSUE-001).

구글 시트에는 올리지 않고, 입력 파일도 고치지 않는다. 기본은 미리보기이고 --save 를 붙이면 새 파일을 만든다.

  python mapper/apply_page_ranges.py --ranges "D:\\지도서\\…\\page_ranges.json" --subject 수학 --unit 6단원
  (확인 뒤) … --save          → mapper/generated_rows/latest_all_rows_pages.json
  (올리기)  python mapper/sheet_uploader/upload_generated_rows.py --rows-json <그 파일>

차시 번호가 하나라도 짝이 안 맞으면(진도표 차시가 쪽 범위에 없거나, 쪽 범위의 차시를 쓰는 행이 없으면)
저장하지 않고 종료 코드 2 로 끝난다. 맞는 행만이라도 채우려면 --allow-partial.
이미 있는 파일에는 덮어쓰지 않는다(종료 코드 2) — 앞서 채운 단원이 지워지지 않게.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ROWS_PATH = Path(__file__).resolve().parent / "generated_rows" / "latest_all_rows.json"
RANGE_RE = re.compile(r"(\d+)(?:\s*[~∼-]\s*(\d+))?")


def lesson_numbers(value) -> list[int]:
    """행의 차시 칸 → 차시 번호들. "3" "3~4" "3차시" "3(3~4)"(국어: 차시(묶음)). 못 읽으면 빈 목록."""
    text = str(value).strip()
    inner = re.fullmatch(r"\d+\s*\(([^()]*)\)", text)
    if inner:
        text = inner.group(1)
    match = RANGE_RE.fullmatch(text.replace("차시", "").strip())
    if not match:
        return []
    first, last = int(match.group(1)), int(match.group(2) or match.group(1))
    return list(range(first, last + 1)) if 1 <= first <= last else []


def _key(text) -> str:
    return re.sub(r"\s+", "", str(text))


def find_unit(rows: list[dict], subject: str, unit: str) -> str:
    """이 과목의 대단원 가운데 `unit` 하나를 고른다. 같은 글이 없으면 "6단원" → "6. …" 처럼 번호로, 하나일 때만."""
    units = list(dict.fromkeys(str(r.get("대단원", "")) for r in rows if _key(r.get("과목", "")) == _key(subject)))
    if not units:
        raise ValueError(f"행 파일에 '{subject}' 과목이 없습니다.")
    found = [name for name in units if _key(name) == _key(unit)]
    number = re.fullmatch(r"(\d+)(?:단원)?", _key(unit))
    if not found and number:
        found = [name for name in units if re.match(rf"{number.group(1)}(\.(?!\d)|단원)", _key(name))]
    if len(found) != 1:
        raise ValueError(f"대단원 '{unit}' 을 하나로 정할 수 없습니다. 있는 대단원: {', '.join(units)}")
    return found[0]


def _by_lesson(ranges: list[dict]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for entry in ranges:
        first, last = int(entry["from"]), int(entry.get("to", entry["from"]))
        start, end = int(entry["시작페이지"]), int(entry["끝페이지"])
        if not (1 <= first <= last and 1 <= start <= end and str(entry["pdf파일"]).strip()):
            raise ValueError(f"쪽 범위 항목이 올바르지 않습니다: {entry}")
        for number in range(first, last + 1):
            if number in out:
                raise ValueError(f"쪽 범위 파일에 {number}차시가 두 번 있습니다.")
            out[number] = entry
    return out


def apply_ranges(rows: list[dict], ranges: list[dict], subject: str, unit: str) -> tuple[list[dict], dict]:
    """(새 행 목록, 결과). 그 과목·대단원 행의 pdf파일·시작페이지·끝페이지만 바꾼 복사본."""
    unit_name = find_unit(rows, subject, unit)
    by_lesson = _by_lesson(ranges)
    filled, unmatched, used, out = [], [], set(), []
    for row in rows:
        new = dict(row)
        out.append(new)
        if _key(row.get("과목", "")) != _key(subject) or str(row.get("대단원", "")) != unit_name:
            continue
        numbers = lesson_numbers(row.get("차시", ""))
        entries = [by_lesson[n] for n in numbers if n in by_lesson]
        if not numbers or len(entries) != len(numbers) or len({e["pdf파일"] for e in entries}) != 1:
            unmatched.append(new)
            continue
        used.update(numbers)
        new["pdf파일"] = entries[0]["pdf파일"]
        new["시작페이지"] = min(int(e["시작페이지"]) for e in entries)
        new["끝페이지"] = max(int(e["끝페이지"]) for e in entries)
        filled.append(new)
    return out, {"unit": unit_name, "filled": filled, "unmatched_rows": unmatched,
                 "unused_lessons": sorted(set(by_lesson) - used)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="page_ranges.json 의 쪽 범위를 진도표 행 JSON 에 채웁니다(시트에는 안 올림).")
    parser.add_argument("--ranges", required=True, type=Path, help="auto_split.py 가 만든 page_ranges.json")
    parser.add_argument("--subject", required=True, help="행의 과목")
    parser.add_argument("--unit", required=True, help='행의 대단원(이름 그대로, 또는 "6단원")')
    parser.add_argument("--rows-json", type=Path, default=DEFAULT_ROWS_PATH, help="진도표 행 JSON")
    parser.add_argument("--out", type=Path, help="저장할 파일 (기본: <행 파일 이름>_pages.json)")
    parser.add_argument("--save", action="store_true", help="새 파일로 저장 (없으면 미리보기만)")
    parser.add_argument("--allow-partial", action="store_true", help="짝이 안 맞는 것이 있어도 맞는 행만 채워 저장")
    args = parser.parse_args(argv)
    out_path = args.out or args.rows_json.with_name(args.rows_json.stem + "_pages.json")
    if out_path.resolve() in (args.rows_json.resolve(), args.ranges.resolve()):
        parser.error("--out 은 입력 파일과 다른 이름이어야 합니다.")
    try:
        data = json.loads(args.rows_json.read_text(encoding="utf-8-sig"))
        rows = data["rows"] if isinstance(data, dict) else data
        ranges = json.loads(args.ranges.read_text(encoding="utf-8-sig"))
        new_rows, result = apply_ranges(rows, ranges, args.subject, args.unit)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"검토 필요: 읽거나 맞출 수 없습니다 — {exc}")
        return 2

    print(f"[{args.subject}] {result['unit']}: {len(result['filled'])}행에 쪽 범위를 채웁니다.")
    for row in result["filled"]:
        print(f"  {row.get('차시', '')}차시 p.{row['시작페이지']}~{row['끝페이지']}  {row.get('수업내용', '')}")
    for row in result["unmatched_rows"]:
        print(f"검토 필요: 쪽 범위가 없는 행 — {row.get('차시', '')}차시 {row.get('수업내용', '')}")
    if result["unused_lessons"]:
        print(f"검토 필요: 행에 없는 차시 — {', '.join(map(str, result['unused_lessons']))}")
    partial = result["unmatched_rows"] or result["unused_lessons"]
    if not result["filled"] or (partial and not args.allow_partial):
        print("저장하지 않았습니다. 차시 번호를 확인하세요.")
        return 2
    if not args.save:
        print("미리보기입니다. 저장하려면 --save 를 붙이세요.")
        return 0
    if out_path.exists():
        print(f"검토 필요: 이미 있는 파일이라 저장하지 않았습니다 — {out_path}")
        print("앞서 채운 단원에 이어 채우려면 --rows-json 에 그 파일을, --out 에 새 이름을 주세요.")
        return 2
    payload = {**data, "rows": new_rows} if isinstance(data, dict) else new_rows
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"저장: {out_path} (구글 시트에는 올리지 않았습니다)")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    raise SystemExit(main())
