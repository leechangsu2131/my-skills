"""학생부 PDF(나이스 [학생부조회및출력] → [전체출력] → 'PDF로 저장')에서 학년별 '행동특성 및 종합의견'만 뽑는다.

AI 가 PDF 를 읽지 않게(토큰·개인정보) 글 자르기는 이 스크립트가 한다. 화면에는 학생 이름·글을 내지 않고 숫자만 낸다.

    python prev_behavior.py "<학생부.pdf>"                # → 작업 폴더 참고/지난학년_행발.json
    python prev_behavior.py "<학생부.pdf>" --structure    # 짜임만 보기: 한글은 '가', 숫자는 그대로(글 내용 없이 줄 모양 확인)
    python prev_behavior.py "<학생부.pdf>" --grades 1 2   # 뽑을 학년(기본 1 2 — 올해 학년 글은 나이스에서 따로 받음)

결과 모양(TASKS T126·T127 약속): {"<반 번호>": [{"학년도": 2025, "학년": 2, "글": "…"}]}
학교 PC 의 Privacy-i 는 개인정보가 든 파일을 저장하는 순간 `.pdf.pia` 로 암호화한다 — 선생님이 Privacy-i 에서 풀어야 읽힌다(이 스크립트는 암호화를 건드리지 않음).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_roster, work_dir, resolve_term  # noqa: E402

HEAD = "행동특성및종합의견"           # 공백을 지운 낱말로 찾는다
STUDENT_START = ("인적·학적사항", "인적사항", "학적사항")   # 다음 학생(또는 다음 절)의 시작 표시
SECTION_NO = re.compile(r"^\d{1,2}\.\s*\S")      # '6. 행동특성 및 종합의견' 같은 절 번호 줄
DATE = re.compile(r"^\d{4}\D{1,3}\d{1,2}\D{1,3}\d{1,2}\D{0,3}$")   # 2026년12월15일


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def mask(s: str) -> str:
    return re.sub(r"[가-힣]", "가", s)


def page_lines(pdf: Path) -> list[list[str]]:
    import fitz  # pymupdf
    head = pdf.read_bytes()[:5]
    if head != b"%PDF-":
        raise SystemExit(f"PDF 가 아닙니다(앞 5바이트 {head!r}). `.pia` 면 Privacy-i 로 암호화된 파일 — 선생님이 Privacy-i 에서 풀어 주셔야 합니다.")
    with fitz.open(pdf) as doc:
        return [[ln.rstrip() for ln in page.get_text("text").splitlines()] for page in doc]


def split_students(pages: list[list[str]]) -> list[tuple[str | None, list[str]]]:
    """학생마다 (반 번호, 줄 묶음). 2026-12 나이스 학생부 PDF 짜임:
    - 학생 첫 쪽 = 위 3줄 안에 '학교생활기록부' 제목(…(학교생활기록부II)).
    - 이어지는 쪽 = 머리 12줄쯤(출력 표시, 학교, '반' 2, '번호' N, 성명, 쪽 k / n, 출력 날짜 …) — 숫자 하나뿐인 줄이 섞여
      학년 칸으로 잘못 읽히므로 날짜 줄(2026년 12월 15일 꼴)까지 지운다. 반 번호는 이 머리의 '번호' 다음 줄."""
    students: list[tuple[str | None, list[str]]] = []
    for lines in pages:
        first = any("학교생활기록부" in squash(x) for x in lines[:3])
        if first or not students:
            students.append([None, list(lines)])
            continue
        cut = next((i for i, x in enumerate(lines[:16]) if DATE.match(squash(x))), None)
        if students[-1][0] is None:
            k = next((i for i, x in enumerate(lines[:12]) if x.strip() == "번호"), None)
            if k is not None and k + 1 < len(lines) and lines[k + 1].strip().isdigit():
                students[-1][0] = lines[k + 1].strip()
        body = lines[cut + 1:] if cut is not None else lines
        if body and len(squash(body[0])) <= 3 and not body[0].strip().isdigit():
            body = body[1:]            # 날짜 다음 짧은 낱말 한 줄(머리의 끝)
        students[-1][1].extend(body)
    return [(no, ls) for no, ls in students]


def behavior_rows(lines: list[str], repeat: set[str]) -> list[tuple[int, str]]:
    """'행동특성 및 종합의견' 절에서 (학년, 글). 학년 칸은 숫자 하나만 있는 줄로 본다."""
    idx = [i for i, ln in enumerate(lines) if HEAD in squash(ln)]
    # 글이 다음 쪽으로 넘어가면 그 쪽 위에 '행동특성 및 종합의견' 칸 머리가 한 번 더 나온다(2026-12: 8·12번) —
    # 바로 뒤(빈 줄 빼고 4줄 안)에 학년 숫자가 오는 **첫** 머리에서 시작한다(18번: 2학년 줄이 새 쪽 머리 뒤에서 시작 — 마지막 머리로 하면 1학년을 놓침).
    def grade_follows(i):
        nxt = [x.strip() for x in lines[i + 1:i + 8] if x.strip()][:4]
        return any(re.fullmatch(r"[1-6]", x) for x in nxt)
    idx = [i for i in idx if grade_follows(i)] or idx
    if not idx:
        return []
    start = idx[0] + 1
    rows: list[tuple[int, list[str]]] = []
    for ln in lines[start:]:
        s = ln.strip()
        if not s or (s in repeat and not re.fullmatch(r"[1-6]", s)):   # 학년 숫자 줄은 되풀이 줄이어도 남김
            continue
        if SECTION_NO.match(s) and HEAD not in squash(s):
            break                      # 다음 절
        if s in ("학년",) or squash(s) in ("학년", "행동특성및종합의견"):
            continue
        m = re.fullmatch(r"([1-6])", s)
        if m:
            rows.append((int(m.group(1)), []))
            continue
        if rows:
            rows[-1][1].append(s)
    return [(g, re.sub(r"\s+", " ", " ".join(t)).strip()) for g, t in rows if t]


def repeated_lines(pages: list[list[str]]) -> set[str]:
    """쪽마다 되풀이되는 머리·꼬리 줄(학교 이름·'증명 용도 불가'·쪽 번호 모양)을 빼려고 센다."""
    from collections import Counter
    c = Counter(ln.strip() for lines in pages for ln in set(lines) if ln.strip())
    n = len(pages)
    return {s for s, k in c.items() if n >= 4 and k >= n * 0.6}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--structure", action="store_true")
    ap.add_argument("--grades", nargs="*", type=int, default=[1, 2])
    ap.add_argument("--term")
    ap.add_argument("--year", type=int, help="올해 학년도(기본: 학기에서) — 학년도 = 올해 - (올해 학년 - 그 학년)")
    ap.add_argument("--this-grade", type=int, default=3)
    args = ap.parse_args()

    pages = page_lines(args.pdf)
    students = split_students(pages)
    repeat = repeated_lines(pages)
    if args.structure:
        print(f"쪽 {len(pages)}, 학생 묶음 {len(students)}, 되풀이 줄 {len(repeat)}")
        print("반 번호:", [no for no, _ in students])
        for k, (_no, lines) in enumerate(students[:2], 1):
            idx = [i for i, ln in enumerate(lines) if HEAD in squash(ln)]
            print(f"--- 묶음 {k}: 줄 {len(lines)}, '{HEAD}' 위치 {idx}")
            if idx:
                for ln in lines[idx[-1]: idx[-1] + 25]:
                    print("   ", mask(ln)[:80])
        return

    term = resolve_term(args.term)
    year = args.year or int(str(term).split("-")[0])
    roster = load_roster()
    if len(students) != len(roster):
        print(f"⚠ 학생 묶음 {len(students)}개 ≠ 명단 {len(roster)}명 — --structure 로 짜임을 보고 고치세요")
    out: dict[str, list[dict]] = {}
    for k, (no, lines) in enumerate(students):
        no = no or (str(roster[k]["no"]) if k < len(roster) else None)   # 머리에 번호가 없으면 출력 순서 = 번호 순서
        rows = [r for r in behavior_rows(lines, repeat) if r[0] in args.grades]
        if no and rows:
            out[str(int(no))] = [{"학년도": year - (args.this_grade - g), "학년": g, "글": t} for g, t in rows]
    dest = work_dir(term) / "참고" / "지난학년_행발.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    by_grade = {g: sum(any(r["학년"] == g for r in v) for v in out.values()) for g in args.grades}
    print(f"[완료] {dest} — 학생 {len(out)}/{len(roster)}명, 학년별 " + ", ".join(f"{g}학년 {n}명" for g, n in by_grade.items()))


if __name__ == "__main__":
    main()
