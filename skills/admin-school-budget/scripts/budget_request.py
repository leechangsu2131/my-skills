# -*- coding: utf-8 -*-
"""학교회계 본예산 요구서 준비 — 연수자료(지침) 정리 + 내 사업 요구서 초안.

원칙(교사 결정 2026-12-10): 올해 본예산만큼 그대로 잡고, 내년에 남으면 추경으로 줄인다.
그래서 지출내역은 뒤지지 않는다. 필요한 것은 '올해 본예산 편성 내역'(행정실이 추경 연수 때 준 엑셀) 하나.

사용 예:
    python budget_request.py rules  "<연수자료.hwp>" --year 2027 --kw 체육,운동,수영,스포츠,체력
    python budget_request.py draft  --prev "<본예산 편성 내역.xls>" --owner 홍길동 --year 2027 \
                                    [--latest "<마지막 추경 요구서.xls>"] [--add add.json]

rules : 한글 프로그램으로 hwp 를 글로 바꿔 사업별 블록(사업명·권장 대상·편성액 표·세부항목명·'반드시 편성')을 뽑는다.
        결과: data_dir/<연도>/지침_사업목록.csv, 지침_관심사업.md (--kw 가 든 사업의 원문 블록)
draft : 올해 본예산 편성 내역에서 사업담당자=owner 인 줄을 내년 요구서로 옮기고(산출식 그대로),
        마지막 추경 요구서로 '올해 어떻게 됐나'(감액·미집행·추경에만 있는 줄)를 확인할 점에 적는다.
        --add 로 새 사업(지침 신설 등)을 더한다. 결과: data_dir/<연도>/본예산요구서_초안_<owner>.xlsx + 확인할점.md
add.json 형식:
    [{"부서명": "", "세부사업명": "학생복지운영", "세부항목명": "체육복구입비지원", "원가통계비목명": "",
      "산출내역": "3학년 체육복비", "산출식": "100,000원*55명=", "확인": "지침 신설, 학생당 10만원"}]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

SKILL = "admin-school-budget"
COLS = ["부서명", "세부사업명", "세부항목명", "원가통계비목명", "산출내역", "산출식", "요구금액", "사업담당자",
        "전년산출식", "전년요구금액", "증감", "확인할 점"]


# ── 공통 ─────────────────────────────────────────────
def amount_of(formula: str) -> int | None:
    """'100,000원*2회 =' · ' 1,969,450원*1식= ' · '50000원*10종*4회=' → 곱. 숫자가 없으면 None."""
    if formula in (None, ""):
        return None
    try:  # 엑셀 숫자 칸('200000.0', '-30,550')은 그대로 — 소수점 0을 곱하면 0이 된다
        return int(float(str(formula).replace(",", "").strip()))
    except ValueError:
        pass
    s = str(formula).split("=")[0]
    nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", s)]
    if not nums:
        return None
    out = 1
    for n in nums:
        out *= n
    return out


def norm(s) -> str:
    return re.sub(r"\s+|\[[^\]]*\]", "", str(s or ""))


def read_table(path: Path, need=("세부사업명", "산출식")) -> list[dict]:
    """xls/xlsx 의 모든 시트에서 머리줄(need 가 다 있는 줄)을 찾아 그 아래 줄들을 dict 로."""
    rows: list[list] = []
    sheets: list[tuple[str, list[list]]] = []
    if path.suffix.lower() == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(path))
        for sh in wb.sheets():
            sheets.append((sh.name, [[c.value for c in sh.row(r)] for r in range(sh.nrows)]))
    else:
        import openpyxl
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        for ws in wb.worksheets:
            sheets.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True)]))
    out = []
    for name, rows in sheets:
        for i, r in enumerate(rows):
            cells = [str(c or "").strip() for c in r]
            if all(any(n in c for c in cells) for n in need):
                head = cells
                for r2 in rows[i + 1:]:
                    d = {h: (str(v).strip() if v is not None else "") for h, v in zip(head, r2) if h}
                    if d.get("세부사업명") or d.get("산출내역"):
                        d["_시트"] = name
                        out.append(d)
                break
    return out


def pick(d: dict, *keys) -> str:
    for k in keys:
        for h, v in d.items():
            if h.startswith(k) and v not in ("", None):
                return v
    return ""


# ── rules: 연수자료 hwp → 사업 목록 ──────────────────
def hwp_to_text(src: Path) -> str:
    if src.suffix.lower() == ".txt":
        return src.read_text(encoding="utf-8", errors="replace")
    # 한글 프로그램(COM)으로 글 저장. 보안 모듈이 등록돼 있으면 '접근 허용' 창 없이 된다.
    import win32com.client
    import winreg
    out = Path(tempfile.gettempdir()) / f"{SKILL}_hwp.txt"
    h = win32com.client.Dispatch("HWPFrame.HwpObject")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules") as k:
            h.RegisterModule("FilePathCheckDLL", winreg.EnumValue(k, 0)[0])
    except OSError:
        pass
    try:
        h.XHwpWindows.Item(0).Visible = False
        if not h.Open(str(src.resolve()), "", "forceopen:true"):
            raise SystemExit(f"한글에서 열지 못함: {src}")
        h.SaveAs(str(out), "TEXT", "")
    finally:
        h.Quit()
    raw = out.read_bytes()
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("cp949", errors="replace")


TRIPLE = re.compile(r"\(단위\)\s*([^,()]+?)\s*,\s*\(세부\)\s*([^,()]+?)\s*,\s*\(세부항목\)\s*([^\s,]+)")


def parse_rules(text: str) -> list[dict]:
    lines = [l.strip() for l in text.replace("&#8901;", "·").replace("&#10061;", "❍").replace("&#8728;", "∘").splitlines()]
    lines = [l for l in lines if l]
    starts = [i for i, l in enumerate(lines) if re.match(r"^가\.\s*사업개요", l)]
    out = []
    for k, i in enumerate(starts):
        end = starts[k + 1] - 2 if k + 1 < len(starts) else len(lines)
        title = lines[i - 1]
        no = lines[i - 2] if i >= 2 and re.fullmatch(r"\d{1,3}", lines[i - 2]) else ""
        body = lines[i:end]
        joined = " ".join(body)
        triples = ["(단위)%s > (세부)%s > (세부항목)%s" % t for t in TRIPLE.findall(joined)]
        must = [l for l in body if "반드시" in l]
        out.append({"번호": no, "사업명": re.sub(r"^신설\s*", "[신설] ", title), "세부항목명": " / ".join(dict.fromkeys(triples)),
                    "반드시": " / ".join(must), "_본문": body})
    return out


def cmd_rules(a):
    src = Path(a.src)
    text = hwp_to_text(src)
    rules = parse_rules(text)
    d = data_dir(SKILL, str(a.year))
    (d / "지침_원문.txt").write_text(text, encoding="utf-8")
    with open(d / "지침_사업목록.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["번호", "사업명", "세부항목명", "반드시"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rules)
    kws = [k for k in (a.kw or "").split(",") if k]
    md = [f"# {a.year} 본예산 지침 — 관심 사업 ({', '.join(kws) or '전체'})", "", f"원본: {src.name}", ""]
    hit = 0
    for r in rules:
        blob = r["사업명"] + " ".join(r["_본문"])
        if kws and not any(k in blob for k in kws):
            continue
        hit += 1
        md += [f"## {r['번호']}. {r['사업명']}", "", f"- 세부항목명: {r['세부항목명'] or '(본문 확인)'}"]
        if r["반드시"]:
            md.append(f"- 반드시: {r['반드시']}")
        md += ["", "```", *r["_본문"][:40], "```", ""]
    (d / "지침_관심사업.md").write_text("\n".join(md), encoding="utf-8")
    print(f"사업 {len(rules)}개, 관심 {hit}개 → {d}")


# ── draft: 내 사업 요구서 초안 ───────────────────────
def cmd_draft(a):
    prev = [r for r in read_table(Path(a.prev)) if a.owner in pick(r, "사업담당자")]
    if not prev:
        raise SystemExit(f"'{a.prev}' 에서 사업담당자 '{a.owner}' 줄을 찾지 못했습니다.")
    latest = [r for r in read_table(Path(a.latest)) if a.owner in pick(r, "사업담당자")] if a.latest else []

    def key(r):
        return norm(pick(r, "세부항목명")), norm(pick(r, "산출내역")), norm(pick(r, "원가통계비목명"))

    lat_by = {key(r): r for r in latest}
    used = set()
    rows, notes = [], []
    for r in prev:
        f = pick(r, "산출식")
        amt = amount_of(f) or 0
        chk = []
        lr = lat_by.get(key(r))
        if lr:
            used.add(key(r))
            gi = amount_of(pick(lr, "기정예산액")) or 0
            cu = amount_of(pick(lr, "추경예산액")) or 0
            memo = pick(lr, "산출식")
            if cu == 0 and "감액" in memo:
                chk.append(f"올해 미집행 전액 감액({gi:,}→0) — 원칙대로 올해만큼 유지, 내년에도 안 쓰면 추경 감액")
            elif gi and gi != amt:
                chk.append(f"올해 중 예산이 {amt:,}→{gi:,} 로 바뀜(추경)")
            if pick(lr, "부서명") and pick(lr, "부서명") != pick(r, "부서명"):
                chk.append(f"부서가 올해 중 '{pick(lr, '부서명')}' 로 바뀜 — 2027 업무분장 부서로")
        elif latest:
            chk.append("마지막 추경 요구서에 없음 = 그 추경에서 안 바뀐 줄(요구서엔 바뀌는 줄만 적음). 이전 추경에서 바뀌었을 수는 있음")
        if pick(r, "원가통계비목명") in ("비품구입비", "업무추진비", "도서구입비"):
            chk.append("경직성 비목 — 다른 비목과 섞지 말 것")
        rows.append({"부서명": pick(r, "부서명"), "세부사업명": pick(r, "세부사업명"), "세부항목명": pick(r, "세부항목명"),
                     "원가통계비목명": pick(r, "원가통계비목명"), "산출내역": pick(r, "산출내역").strip(), "산출식": f.strip(),
                     "요구금액": amt, "사업담당자": a.owner, "전년산출식": f.strip(), "전년요구금액": amt, "증감": 0,
                     "확인할 점": "; ".join(chk)})
    for r in latest:
        if key(r) not in used:
            notes.append(f"- 추경에만 있는 줄(본예산에 없던 것): {pick(r, '세부사업명')} / {pick(r, '산출내역')} "
                         f"기정 {amount_of(pick(r, '기정예산액')) or 0:,}원 — 성립전·교부금이면 본예산에서 빼고 내년에 교부되면 성립전으로")
    for x in json.loads(Path(a.add).read_text(encoding="utf-8")) if a.add else []:
        amt = amount_of(x.get("산출식", "")) or 0
        rows.append({**{c: "" for c in COLS}, **x, "요구금액": amt, "사업담당자": x.get("사업담당자", a.owner),
                     "전년요구금액": 0, "증감": amt, "확인할 점": x.get("확인", "새 사업")})

    d = data_dir(SKILL, str(a.year))
    xlsx = d / f"본예산요구서_초안_{a.owner}.xlsx"
    import openpyxl
    from openpyxl.styles import Alignment, Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "세출예산 요구서"
    ws.append([f"{a.year}학년도 학교회계 본예산 세출예산 요구서 (초안)"])
    ws.append(["(금액단위: 원)  원칙: 올해 본예산만큼, 남으면 추경 감액"])
    ws.append(COLS)
    for r in rows:
        ws.append([r.get(c, "") for c in COLS])
    tot = sum(int(r["요구금액"] or 0) for r in rows)
    ptot = sum(int(r["전년요구금액"] or 0) for r in rows)
    ws.append(["합계", "", "", "", "", "", tot, "", "", ptot, tot - ptot, ""])
    for c in ws[3]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=4):
        for c in row:
            if isinstance(c.value, int):
                c.number_format = "#,##0"
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for col, wdt in zip("ABCDEFGHIJKL", (10, 16, 16, 12, 24, 22, 12, 9, 22, 12, 10, 50)):
        ws.column_dimensions[col].width = wdt
    wb.save(xlsx)

    md = [f"# {a.year} 본예산 요구서 초안 — 확인할 점", "", f"- 바탕: {Path(a.prev).name} (사업담당자 {a.owner}, {len(prev)}줄)",
          f"- 마지막 추경: {Path(a.latest).name if a.latest else '없음'}", f"- 합계 {tot:,}원 (올해 본예산 {ptot:,}원, 증감 {tot - ptot:+,}원)", "", "## 줄별"]
    md += [f"- {r['세부사업명']} / {r['산출내역']} {int(r['요구금액'] or 0):,}원 — {r['확인할 점'] or '그대로'}" for r in rows]
    if notes:
        md += ["", "## 본예산에서 뺀 것", *notes]
    (d / f"확인할점_{a.owner}.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\n→ {xlsx}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rules"); r.add_argument("src"); r.add_argument("--year", type=int, required=True); r.add_argument("--kw", default="")
    d = sub.add_parser("draft"); d.add_argument("--prev", required=True); d.add_argument("--owner", required=True)
    d.add_argument("--year", type=int, required=True); d.add_argument("--latest"); d.add_argument("--add")
    a = ap.parse_args()
    {"rules": cmd_rules, "draft": cmd_draft}[a.cmd](a)


if __name__ == "__main__":
    main()
