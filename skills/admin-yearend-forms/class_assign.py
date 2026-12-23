# -*- coding: utf-8 -*-
"""다음 학년도 학급 편성 — 학교가 돌리는 엑셀 서식1(담임용 편성 자료)·서식2(새 반 명부)를 채운다.

학교 '학급 편성 계획'의 방법 그대로: 생년월일순으로 남·여를 따로 세우고 ㄹ자 순서(A→B→C→C→B→A→A…)로 새 반을 고른다.
쌍둥이·동명이인·학교폭력 관련·같은 아파트·특별한 지도가 필요한 학생 조정은 사람이 한다(이 도구는 기본 편성만).

  # 서식1: 우리 반 명단(나이스 명렬 CSV: 번호·학생성명·생년월일) + 성별(json: 이름→'1'남/'2'여 또는 '남'/'여')
  python class_assign.py form1 서식1.xlsx 결과.xlsx --roster 명단.csv --sex 성별.json \
      --grade 3 --cls 2 --teacher 이름 [--classes 3] [--start A] [--extra 특기·비고.json]
  # 서식2: 학년 담임들이 채운 서식1 여러 개 → 새 반(A, B, C …)마다 시트 하나
  python class_assign.py form2 서식2.xlsx 결과.xlsx 서식1_1반.xlsx 서식1_2반.xlsx ... --grade 4 [--notes 담임이_채운_서식2.xlsx ...]
  # 다 만든 서식2 가 서식1 들과 맞는지(빠짐·반 다름·생년월일·성별) 다시 대조
  python class_assign.py check 결과.xlsx 서식1_1반.xlsx 서식1_2반.xlsx ...

- 개인정보 서식이라 결과는 받은 서식 옆(로컬)에만 둔다. 화면에는 이름·생년월일을 찍지 않고 반별 인원만.
- --start: 반마다 ㄹ자를 다른 반부터 시작하면 학년 전체 인원이 고르게 된다(학년 담임끼리 정함).
- --extra: {"이름": {"특기": "...", "비고": "○○초 전출 예정", "반": "B"}} — '반'을 주면 그 학생은 손으로 정한 반(조정).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import string
import sys
from collections import Counter
from copy import copy

import openpyxl

FIRST_ROW, LAST_ROW = 5, 29          # 서식 번호 1~25 칸


def snake(n: int, classes: int, start: int = 0) -> list[int]:
    """ㄹ자 순서로 n명에게 반 번호(0부터). start 반부터 시작해 끝에서 되돌아온다."""
    cycle = list(range(classes)) + list(range(classes - 1, -1, -1))
    k = cycle.index(start)
    return [cycle[(k + i) % len(cycle)] for i in range(n)]


def yymmdd(s: str) -> int:
    d = re.sub(r"\D", "", s)
    if len(d) == 8:
        d = d[2:]
    if len(d) != 6:
        raise ValueError(f"생년월일 모양이 이상함: {len(d)}자리")
    return int(d)


def sex_of(v: str) -> str:
    v = str(v).strip()
    return {"1": "남", "2": "여", "3": "남", "4": "여"}.get(v, v)


def plan(students: list[dict], classes: int, start: int, extra: dict) -> list[dict]:
    """students: [{번호, 성명, 생년월일(YYMMDD int), 성별}] → 각자에 '반'(A, B …) 붙임."""
    letters = string.ascii_uppercase[:classes]
    for sx in ("남", "여"):
        # 학생은 모두 2000년대생이라 YYMMDD 크기순 = 먼저 태어난 학생부터
        group = sorted((s for s in students if s["성별"] == sx), key=lambda s: (s["생년월일"], s["번호"]))
        for s, c in zip(group, snake(len(group), classes, start)):
            s["반"] = letters[c]
    for s in students:
        e = extra.get(s["성명"], {})
        if e.get("반"):
            s["반"], s["손으로"] = e["반"], True
        s["특기"], s["비고"] = e.get("특기", ""), e.get("비고", "")
    return students


def read_roster(path: str, sex_path: str) -> list[dict]:
    sexes = json.load(open(sex_path, encoding="utf-8"))
    seen, out = set(), []
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        name = r["학생성명"].strip()
        if name in seen:                       # 명렬 CSV 에 같은 줄이 겹쳐 있을 때가 있다
            continue
        seen.add(name)
        if name not in sexes:
            sys.exit(f"성별 명단에 없는 학생이 있습니다(번호 {r['번호']}). 성별 json 을 다시 읽으세요.")
        out.append({"번호": int(r["번호"]), "성명": name, "생년월일": yymmdd(r["생년월일"]), "성별": sex_of(sexes[name])})
    missing = set(sexes) - seen
    if missing:
        sys.exit(f"명렬 CSV 에 없는 학생 {len(missing)}명 — 전입생일 수 있습니다. 명렬을 다시 받으세요.")
    return sorted(out, key=lambda s: s["번호"])


def clear_rows(ws, cols="BCDEFG"):
    for c in "ABCDEFG":                        # 첫 줄은 서식의 예시(홍길동)라 회색 기울임 → 둘째 줄 모양으로
        ws[f"{c}{FIRST_ROW}"]._style = copy(ws[f"{c}{FIRST_ROW + 1}"]._style)
    for r in range(FIRST_ROW, LAST_ROW + 1):
        for c in cols:
            ws[f"{c}{r}"].value = None


def fit_names(ws) -> None:
    """긴 이름(외국 이름 등)이 칸에서 잘리지 않게 '셀에 맞춤'."""
    for r in range(FIRST_ROW, LAST_ROW + 1):
        c = ws[f"B{r}"]
        if len(str(c.value or "")) > 5:
            al = copy(c.alignment)
            al.wrap_text, al.shrink_to_fit = False, True
            c.alignment = al


def cmd_form1(a) -> None:
    extra = json.load(open(a.extra, encoding="utf-8")) if a.extra else {}
    st = plan(read_roster(a.roster, a.sex), a.classes, string.ascii_uppercase.index(a.start), extra)
    if len(st) > LAST_ROW - FIRST_ROW + 1:
        sys.exit("서식 칸(25명)보다 학생이 많습니다.")
    wb = openpyxl.load_workbook(a.form)
    ws = wb.worksheets[0]
    ws["F3"].value = f"( {a.grade} )학년 ( {a.cls} )반  담임교사 ( {a.teacher} ) (서명, 인)"
    clear_rows(ws)
    for i, s in enumerate(st):
        r = FIRST_ROW + i
        ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = s["성명"], s["생년월일"], s["성별"], s["반"]
        ws[f"F{r}"], ws[f"G{r}"] = s["특기"] or None, s["비고"] or None
    fit_names(ws)
    wb.save(a.out)
    cnt = Counter((s["반"], s["성별"]) for s in st)
    for L in string.ascii_uppercase[:a.classes]:
        print(f"{L}반: 남 {cnt[(L, '남')]} · 여 {cnt[(L, '여')]}")
    print(f"손으로 정한 학생 {sum(1 for s in st if s.get('손으로'))}명 · 저장: {a.out}")


def read_form1(path: str) -> list[dict]:
    ws = openpyxl.load_workbook(path, data_only=True).worksheets[0]
    m = re.search(r"\(\s*(\d+)\s*\)\s*학년\s*\(\s*(\d+)\s*\)\s*반", str(ws["F3"].value or ""))
    if not m:
        sys.exit(f"{path}: 머리 칸에 '( )학년 ( )반'이 채워져 있지 않습니다.")
    old = f"{m.group(1)}-{m.group(2)}"
    rows = []
    for r in range(FIRST_ROW, LAST_ROW + 1):
        name = ws[f"B{r}"].value
        if not name or name == "홍길동":
            continue
        rows.append({"성명": str(name).strip(), "생년월일": ws[f"C{r}"].value, "성별": ws[f"D{r}"].value,
                     "반": str(ws[f"E{r}"].value or "").strip().upper(), "학반": old,
                     "특기": ws[f"F{r}"].value, "비고": ws[f"G{r}"].value})
    return rows


def read_form2(path: str) -> list[dict]:
    """채워진 서식2(새 반마다 시트 하나) → [{성명, 생년월일, 성별, 학반, 반, 특기, 비고}]."""
    out = []
    for ws in openpyxl.load_workbook(path, data_only=True).worksheets:
        m = re.search(r"학년\s*\(\s*([A-Z])\s*\)\s*반", str(ws["F3"].value or ""))
        if not m:
            continue
        for r in range(FIRST_ROW, LAST_ROW + 1):
            name = ws[f"B{r}"].value
            if name and name != "홍길동":
                out.append({"성명": str(name).strip(), "생년월일": ws[f"C{r}"].value, "성별": ws[f"D{r}"].value,
                            "학반": str(ws[f"E{r}"].value or "").strip(), "반": m.group(1),
                            "특기": ws[f"F{r}"].value, "비고": ws[f"G{r}"].value})
    return out


def key(s: dict) -> tuple:
    return s["학반"], re.sub(r"\s+", "", s["성명"])


def merge_notes(students: list[dict], noted: list[dict]) -> tuple[int, list[tuple]]:
    """담임이 서식2 에만 적은 특기사항·비고를 빈칸에 옮긴다. 반환: 옮긴 수, 새 반이 서로 다른 학생(서식1 기준으로 둠)."""
    by, moved, differ = {key(s): s for s in students}, 0, []
    for n in noted:
        s = by.get(key(n))
        if not s:
            continue
        for c in ("특기", "비고"):
            if n[c] and not s[c]:
                s[c], moved = n[c], moved + 1
        if n["반"] != s["반"]:
            differ.append((key(n), s["반"], n["반"]))
    return moved, differ


def compare(students: list[dict], made: list[dict]) -> list[str]:
    """서식1 모음과 만든 서식2 의 다른 점(빈 목록이면 똑같음)."""
    a, b, out = {key(s): s for s in students}, {key(s): s for s in made}, []
    if len(a) != len(students) or len(b) != len(made):
        out.append("같은 반에 같은 이름이 두 번 있음")
    out += [f"서식2 에 없음: {k}" for k in a.keys() - b.keys()] + [f"서식1 에 없음: {k}" for k in b.keys() - a.keys()]
    for k in a.keys() & b.keys():
        out += [f"{k} {c} 다름" for c in ("반", "생년월일", "성별") if str(a[k][c]).strip() != str(b[k][c]).strip()]
    return out


def same_given(students: list[dict]) -> int:
    """성만 다르고 이름이 같은 짝 수(계획서 '이름만 같은 경우도 고려'). 한글 세 글자 이름만 본다."""
    c = Counter(s["성명"][1:] for s in students if re.fullmatch(r"[가-힣]{3}", s["성명"]))
    return sum(1 for v in c.values() if v > 1)


def cmd_check(a) -> None:
    bad = compare([s for p in a.form1 for s in read_form1(p)], read_form2(a.form2))
    print("\n".join(bad) if bad else "서식1 과 서식2 가 모두 맞습니다.")
    if bad:
        sys.exit(1)


def cmd_form2(a) -> None:
    allst = [s for p in a.form1 for s in read_form1(p)]
    for p in a.notes or []:
        moved, differ = merge_notes(allst, read_form2(p))
        print(f"특기·비고 {moved}칸 옮김" + (f" · 새 반이 서식1 과 다른 학생 {len(differ)}명(서식1 대로 둠): "
              + ", ".join(f"{k[0]} {k[1]} 서식1={x}/서식2={y}" for k, x, y in differ) if differ else ""))
    nobody = [s for s in allst if not s["반"]]
    if nobody:
        sys.exit(f"새 반이 비어 있는 학생 {len(nobody)}명 — 서식1 E칸을 먼저 채우세요.")
    wb = openpyxl.load_workbook(a.form)
    base = wb.worksheets[0]
    letters = sorted({s["반"] for s in allst})
    for L in letters:
        ws = base if L == letters[0] else wb.copy_worksheet(base)
        ws.title = f"{a.grade}학년 {L}반"
        ws["F3"].value = f"{a.year}학년도 ( {a.grade} )학년 ( {L} )반  "
        clear_rows(ws, "ABCDEFG")
        mine = sorted((s for s in allst if s["반"] == L), key=lambda s: s["성명"])   # 가나다순
        if len(mine) > LAST_ROW - FIRST_ROW + 1:
            sys.exit(f"{L}반이 25명을 넘습니다.")
        for i, s in enumerate(mine):
            r = FIRST_ROW + i
            ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"] = i + 1, s["성명"], s["생년월일"], s["성별"]
            ws[f"E{r}"], ws[f"F{r}"], ws[f"G{r}"] = s["학반"], s["특기"], s["비고"]
        fit_names(ws)
        names = Counter(s["성명"] for s in mine)
        same = sum(1 for n, c in names.items() if c > 1)
        sx = Counter(s["성별"] for s in mine)
        print(f"{L}반: {len(mine)}명(남 {sx['남']} · 여 {sx['여']})" + (f" ⚠ 같은 이름 {same}쌍" if same else "")
              + (f" ⚠ 성만 다른 같은 이름 {same_given(mine)}쌍" if same_given(mine) else ""))
    wb.save(a.out)
    print(f"저장: {a.out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("form1")
    p1.add_argument("form"); p1.add_argument("out")
    p1.add_argument("--roster", required=True); p1.add_argument("--sex", required=True)
    p1.add_argument("--grade", required=True); p1.add_argument("--cls", required=True); p1.add_argument("--teacher", required=True)
    p1.add_argument("--classes", type=int, default=3); p1.add_argument("--start", default="A"); p1.add_argument("--extra")
    p2 = sub.add_parser("form2")
    p2.add_argument("form"); p2.add_argument("out"); p2.add_argument("form1", nargs="+")
    p2.add_argument("--grade", required=True); p2.add_argument("--year", default="2027"); p2.add_argument("--notes", nargs="+")
    p3 = sub.add_parser("check")
    p3.add_argument("form2"); p3.add_argument("form1", nargs="+")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    {"form1": cmd_form1, "form2": cmd_form2, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
