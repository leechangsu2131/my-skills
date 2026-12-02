"""학교 평가계획(과정중심 평가 계획) 읽기 — 무엇을·언제·어떻게 평가했는지의 원본.

  python eval_plan.py "<…과정중심 평가 계획 (제출).hwpx|.docx>" [--term 2026-2]

표 칸을 문서 순서대로 읽어, [성취기준 코드] 칸을 만날 때마다 항목 하나를 만든다:
  시기 · 성취기준 · 단원명(평가영역) · 평가 요소 · 수업·평가 방법 · 단계별 평가 기준(매우 잘함/잘함/노력 요함 …)
과목은 성취기준 코드로 정한다(4국→국어, 4수→수학 …). hwp(옛 형식)는 한글에서 hwpx 로 저장해 쓴다. pdf 는 줄이 끊겨 쓰지 않는다.
결과: <작업 폴더>/<학기>/학교_평가계획.json · 학교_평가계획.md — plan.py init 이 나이스 항목과 함께 쓴다.
"""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

from common import resolve_term, term_label, work_dir, write_json

CODE_SUBJECT = {"국": "국어", "수": "수학", "사": "사회", "과": "과학", "도": "도덕", "음": "음악", "미": "미술",
                "체": "체육", "영": "영어", "실": "실과", "바": "바른 생활", "슬": "슬기로운 생활", "즐": "즐거운 생활"}
CODE = re.compile(r"^\s*\[\s*(\d)([가-힣])(\d{2}-\d{2})\s*\]\s*(.*)$", re.S)
LEVEL = re.compile(r"^(매우\s*잘함|잘함|보통|노력\s*요함|미흡|우수|상|중|하)$")
WHEN = re.compile(r"^\d{1,2}\s*월")


def cells_hwpx(path: Path) -> list[str]:
    out = []
    with zipfile.ZipFile(path) as z:
        for n in sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n)):
            xml = z.read(n).decode("utf-8", "replace")
            for tc in re.findall(r"<hp:tc\b.*?</hp:subList>", xml, flags=re.S):
                paras = re.findall(r"<hp:p\b.*?</hp:p>", tc, flags=re.S) or [tc]
                text = " ".join("".join(re.findall(r"<hp:t(?:\s[^>]*)?>(.*?)</hp:t>", p, flags=re.S)) for p in paras)
                out.append(clean(text))
    return out


def cells_docx(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    out = []
    for tc in re.findall(r"<w:tc\b.*?</w:tc>", xml, flags=re.S):
        paras = re.findall(r"<w:p\b.*?</w:p>", tc, flags=re.S) or [tc]
        out.append(clean(" ".join("".join(re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, flags=re.S)) for p in paras)))
    return out


def clean(t: str) -> str:
    t = re.sub(r"<[^>]+>", "", t).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", t).strip()


def parse_cells(cells: list[str]) -> list[dict]:
    items, cur = [], None
    for i, c in enumerate(cells):
        m = CODE.match(c)
        if m:
            if cur:
                items.append(cur)
            when = next((cells[j] for j in range(i - 1, max(i - 3, -1), -1) if WHEN.match(cells[j] or "")), "")
            code = f"{m.group(1)}{m.group(2)}{m.group(3)}"
            cur = {"subject": CODE_SUBJECT.get(m.group(2), m.group(2)), "code": code, "when": when,
                   "standard": f"[{code}] {m.group(4).strip()}", "unit": "", "area": "", "element": "", "method": "",
                   "criteria": [], "_n": 0}
            continue
        if not cur or not c or cur.get("_done"):
            continue
        if LEVEL.match(c):
            name = re.sub(r"\s+", "", c)
            if any(x["name"] == name for x in cur["criteria"]):  # 같은 단계가 또 나오면 다른 표 — 이 항목은 끝
                cur["_done"] = True
                continue
            cur["criteria"].append({"name": name, "text": ""})
            continue
        if cur["criteria"] and not cur["criteria"][-1]["text"]:
            cur["criteria"][-1]["text"] = c
            continue
        if cur["criteria"]:  # 기준 다음에 오는 칸은 다음 항목의 시기 등 — 무시
            continue
        n = cur["_n"]
        if n == 0:
            m2 = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", c)
            cur["unit"], cur["area"] = (m2.group(1).strip(), m2.group(2).strip()) if m2 else (c, "")
        elif n == 1:
            cur["element"] = c
        elif n == 2:
            cur["method"] = c
        cur["_n"] += 1
    if cur:
        items.append(cur)
    merged: dict[str, dict] = {}
    for it in items:  # 뒤쪽 '교과역량' 표는 같은 성취기준에 역량만 덧붙인다
        if it["unit"] == "교과역량":
            if it["code"] in merged:
                merged[it["code"]]["competency"] = it["element"]
            continue
        merged.setdefault(it["code"], it)
    items = list(merged.values())
    for it in items:
        it.pop("_n", None)
        it.pop("_done", None)
        it.setdefault("competency", "")
        u = re.match(r"^\s*(\d+)\s*[.]", it["unit"])
        it["unit_no"] = int(u.group(1)) if u else None
    return items


def read_plan(path: Path) -> list[dict]:
    ext = path.suffix.lower()
    if ext == ".hwpx":
        return parse_cells(cells_hwpx(path))
    if ext == ".docx":
        return parse_cells(cells_docx(path))
    raise SystemExit("hwpx 또는 docx 로 주세요(hwp 는 한글에서 '다른 이름으로 저장 → hwpx', pdf 는 줄이 끊겨 못 읽음).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--term")
    args = ap.parse_args()
    term = resolve_term(args.term)
    items = read_plan(args.file)
    if not items:
        raise SystemExit("성취기준 코드([4국03-03] 같은 칸)를 하나도 찾지 못했습니다.")
    out = work_dir(term)
    write_json(out / "학교_평가계획.json", {"term": term, "source": args.file.name, "items": items})
    L = [f"# {term_label(term)} 학교 평가계획(읽은 것)", "", f"- 원본: {args.file.name}", ""]
    for subj in dict.fromkeys(i["subject"] for i in items):
        L += [f"## {subj}", ""]
        for i in (x for x in items if x["subject"] == subj):
            L += [f"### {i['standard']}", f"- 시기: {i['when']} · 단원: {i['unit']} ({i['area']})", f"- 평가 요소: {i['element']}",
                  f"- 방법: {i['method']}", f"- 교과역량: {i['competency']}"] + [f"- **{c['name']}**: {c['text']}" for c in i["criteria"]] + [""]
    (out / "학교_평가계획.md").write_text("\n".join(L), encoding="utf-8")
    bad = [i["code"] for i in items if len(i["criteria"]) < 2 or not i["element"]]
    print(f"[평가계획] 항목 {len(items)}개 — " + ", ".join(f"{s} {sum(1 for i in items if i['subject'] == s)}"
                                                    for s in dict.fromkeys(i["subject"] for i in items)))
    if bad:
        print(f"  ⚠ 평가 기준·요소를 다 못 읽은 항목: {bad} — 학교_평가계획.md 를 확인해 주세요")
    print(f"[완료] {out / '학교_평가계획.md'}")


if __name__ == "__main__":
    main()
