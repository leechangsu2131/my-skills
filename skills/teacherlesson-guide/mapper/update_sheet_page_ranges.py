"""이미 구글 시트에 있는 진도표 행의 pdf파일·시작페이지·끝페이지 칸만 바꾼다(ISSUE-001).

행을 붙이거나 지우지 않고 다른 칸(계획일·실행여부 등)은 건드리지 않는다. 기본은 미리보기(시트를 읽기만 함).

  python mapper/update_sheet_page_ranges.py --ranges "D:\\지도서\\…\\page_ranges.json" --subject 수학 --unit 6단원
  (행 번호와 '전 → 후' 를 확인한 뒤) … --apply

짝 맞추기는 apply_page_ranges.py 와 같다. 차시가 하나라도 안 맞으면 쓰지 않고 종료 코드 2(맞는 행만: --allow-partial).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from gspread.utils import rowcol_to_a1

from apply_page_ranges import apply_ranges
from sheet_uploader import core

PAGE_COLUMNS = ("pdf파일", "시작페이지", "끝페이지")
MATCH_COLUMNS = ("과목", "대단원", "차시")


# 첫 줄이 '수업배치' 머리글로 덮인 진도표(teacherlesson-schedule/schedule.py 의 CORRUPTED_PROGRESS_*)의 실제 열 순서.
COVERED_ORDER = ["수업내용", "과목", "대단원", "차시", "계획일", "실행여부", "pdf파일", "시작페이지", "끝페이지", "비고", "lesson_id"]
DATE_LIKE = re.compile(r"\d{4}\s*[-./]\s*\d{1,2}\s*[-./]\s*\d{1,2}")


def real_headers(values: list[list]) -> list[str]:
    """첫 줄 머리글. 덮인 모양이고 2행 값도 진도표 순서와 맞을 때만 앞 11칸을 실제 이름으로 바꾼다."""
    headers = [str(h).strip() for h in values[0]] if values else []
    if not (len(headers) >= 11 and headers[:4] == ["slot_date", "slot_period", "slot_order", "과목"]
            and headers[5:8] == ["status", "source", "memo"] and headers[10] == "lesson_id"):
        return headers
    sample = [str(v).strip() for v in values[1]] if len(values) > 1 else []
    sample += [""] * (11 - len(sample))
    if not (sample[1] and re.match(r"\d", sample[3]) and DATE_LIKE.match(sample[4]) and not DATE_LIKE.match(sample[0])):
        raise ValueError("첫 줄이 덮인 모양인데 2행 값이 진도표 열 순서와 달라 열을 정할 수 없습니다.")
    # 뒤 칸에 같은 이름이 있어도 실제 열은 앞 11칸이다(schedule.py 와 같음).
    return COVERED_ORDER + ["" if h in COVERED_ORDER else h for h in headers[11:]]


def read_rows(values: list[list]) -> tuple[list[dict], dict[str, int]]:
    """시트 값 → (행 사전 목록: n번째가 시트 n+2행, 필요한 머리글 → 열 번호)."""
    headers = real_headers(values)
    needed = MATCH_COLUMNS + PAGE_COLUMNS
    missing = [name for name in needed if name not in headers]
    if missing:
        raise ValueError(f"시트 첫 줄에 없는 머리글: {', '.join(missing)}")
    repeated = [name for name in needed if headers.count(name) > 1]
    if repeated:
        raise ValueError(f"시트 첫 줄에 두 번 있는 머리글: {', '.join(repeated)}")
    columns = {name: headers.index(name) + 1 for name in needed}
    rows = [{name: (line[col - 1] if col <= len(line) else "") for name, col in columns.items()}
            | {"수업내용": line[headers.index("수업내용")] if "수업내용" in headers[:len(line)] else ""}
            for line in values[1:]]
    return rows, columns


def plan_changes(values: list[list], ranges: list[dict], subject: str, unit: str) -> tuple[list[dict], dict]:
    """(바꿀 칸 목록, apply_ranges 결과). 값이 같은 칸은 뺀다. 결과의 행에는 '시트행' 번호가 붙는다."""
    rows, columns = read_rows(values)
    for number, row in enumerate(rows, start=2):
        row["시트행"] = number
    new_rows, result = apply_ranges(rows, ranges, subject, unit)
    filled = {row["시트행"] for row in result["filled"]}
    changes = []
    for old, new in zip(rows, new_rows):
        if new["시트행"] not in filled:
            continue
        for name in PAGE_COLUMNS:
            if str(old[name]).strip() != str(new[name]):
                changes.append({"row": new["시트행"], "column": name, "old": old[name], "new": new[name],
                                "cell": rowcol_to_a1(new["시트행"], columns[name])})
    return changes, result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="시트에 이미 있는 진도표 행의 쪽 범위 칸만 바꿉니다(기본은 미리보기).")
    parser.add_argument("--ranges", required=True, type=Path, help="auto_split.py 가 만든 page_ranges.json")
    parser.add_argument("--subject", required=True, help="행의 과목")
    parser.add_argument("--unit", required=True, help='행의 대단원(이름 그대로, 또는 "6단원")')
    parser.add_argument("--apply", action="store_true", help="구글 시트에 씀 (없으면 미리보기만)")
    parser.add_argument("--allow-partial", action="store_true", help="짝이 안 맞는 것이 있어도 맞는 행만 바꿈")
    args = parser.parse_args(argv)
    try:
        ranges = json.loads(args.ranges.read_text(encoding="utf-8-sig"))
        _sh, ws = core.get_sheet()
        changes, result = plan_changes(ws.get_all_values(), ranges, args.subject, args.unit)
    except Exception as exc:  # 파일·설정·접속·시트 모양 어느 것이든 쓰기 전에 멈춘다
        print(f"검토 필요: 읽거나 맞출 수 없습니다 — {type(exc).__name__}: {exc}")
        return 2

    print(f"[{args.subject}] {result['unit']}: 시트 {len(result['filled'])}행이 맞고, 바꿀 칸은 {len(changes)}개입니다.")
    for row in result["filled"]:
        mine = [c for c in changes if c["row"] == row["시트행"]]
        detail = ", ".join(f"{c['column']} '{c['old']}' → '{c['new']}'" for c in mine) or "바꿀 것 없음"
        print(f"  {row['시트행']}행 {row['차시']}차시 {row['수업내용']}: {detail}")
    for row in result["unmatched_rows"]:
        print(f"검토 필요: 쪽 범위가 없는 행 — {row['시트행']}행 {row['차시']}차시 {row['수업내용']}")
    if result["unused_lessons"]:
        print(f"검토 필요: 시트에 없는 차시 — {', '.join(map(str, result['unused_lessons']))}")
    partial = result["unmatched_rows"] or result["unused_lessons"]
    if not result["filled"] or (partial and not args.allow_partial):
        print("시트를 바꾸지 않았습니다. 차시 번호를 확인하세요.")
        return 2
    if not changes:
        print("이미 같은 값이라 바꿀 것이 없습니다.")
        return 0
    if not args.apply:
        print("미리보기입니다. 시트에 쓰려면 --apply 를 붙이세요.")
        return 0
    try:
        ws.batch_update([{"range": c["cell"], "values": [[c["new"]]]} for c in changes], value_input_option="RAW")
    except Exception as exc:
        print(f"검토 필요: 시트에 쓰지 못했습니다 — {type(exc).__name__}. 시트를 열어 확인하세요.")
        return 2
    print(f"구글 시트의 {len(changes)}칸을 바꿨습니다. 되돌리려면 위 '전' 값이나 시트 '버전 기록'을 씁니다.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    raise SystemExit(main())
