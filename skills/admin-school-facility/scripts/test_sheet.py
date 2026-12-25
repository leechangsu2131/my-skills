#!/usr/bin/env python3
"""새로 만든 시트의 사진·자리 칸 시험. 실행: 스킬 폴더에서 python scripts/test_sheet.py
① 기존 열 순서가 그대로인지 ② build_sheet.py 와 Code.gs(setupPhotos)의 수식이 같은지 ③ 실제로 계산해 자리가 맞는지(LibreOffice 가 있을 때만)."""
import json, pathlib, shutil, subprocess, sys, tempfile
from openpyxl import load_workbook
root = pathlib.Path(__file__).resolve().parent.parent
bad = 0
def ck(name, ok, info=""):
    global bad
    print(("  OK  " if ok else "  FAIL ") + name, "" if ok else info); bad += 0 if ok else 1
with tempfile.TemporaryDirectory() as td:
    x = pathlib.Path(td) / "s.xlsx"
    subprocess.run([sys.executable, root / "scripts/build_sheet.py", "--config", root / "assets/config.example.json", "--out", x], check=True)
    wb = load_workbook(x); al, hs = wb["기물대장"], wb["이동수리이력"]
    heads = [c.value for c in al[1]]
    ck("기물대장 앞 15칸 순서 그대로", heads[:15] == ["관리번호", "품명", "분류", "규격", "수량", "취득일", "취득가(원)", "최초 보관 장소", "현재 위치(자동)", "담당자", "상태", "비고", "(목록용·자동)", "(점검목록·자동)", "(검색결과·자동)"], heads)
    ck("맨 뒤 5칸", heads[15:20] == ["최초 가구", "최초 칸", "사진", "현재 자리(자동)", "이동 줄(자동)"], heads)
    ck("이동수리이력 8·9번째 칸", [hs["H1"].value, hs["I1"].value] == ["이동 후 가구", "이동 후 칸"])
    js = json.loads(subprocess.run(["node", "scripts/test_photo.js", "--formulas"], cwd=root, check=True, capture_output=True, text=True).stdout)
    ck("수식이 Code.gs 와 같음", js == [[al.cell(r, 19).value, al.cell(r, 20).value] for r in (2, 3, 1000)], js[0])
    so = shutil.which("soffice")
    if not so: print("  -- LibreOffice 가 없어 계산 시험은 건너뜀")
    else:
        rows = [("P-0001", "콩주머니", "창고", "철제장 1", "2칸"), ("P-0002", "접시콘", "창고", "나무장", None), ("P-0003", "줄넘기", "창고", "나무장", "1칸"), ("P-0004", "현미경", "과학실", None, None), ("P-0005", "실로폰", "음악실", "장 1", "3칸")]
        for i, (a, n, room, f, s) in enumerate(rows, 3):
            for c, v in ((1, a), (2, n), (5, 1), (8, room), (11, "양호"), (16, f), (17, s)): al.cell(i, c, v)
        mv = [("P-0003", "강당", "무대 왼쪽", "1-2"), ("P-0005", "과학실", None, None), ("P-0003", "강당", "무대 오른쪽", None)]
        for i, (a, room, f, s) in enumerate(mv, 3):
            for c, v in ((2, a), (4, "이동"), (5, room), (8, f), (9, s)): hs.cell(i, c, v)
        wb["기물위치"]["M1"] = "철제장"; wb.save(x)
        subprocess.run([so, "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", pathlib.Path(td) / "o", x], check=True, capture_output=True, timeout=170)
        v = load_workbook(pathlib.Path(td) / "o" / "s.xlsx", data_only=True); a = v["기물대장"]
        got = [(a.cell(r, 9).value, a.cell(r, 19).value or "") for r in range(3, 8)]
        want = [("창고", "철제장 1 · 2칸"), ("창고", "나무장"), ("강당", "무대 오른쪽"), ("과학실", ""), ("과학실", "")]
        ck("계산한 현재 위치와 자리", got == want, got)
        ck("시트의 물품 찾기도 자리로 찾음", v["기물위치"]["M5"].value == "콩주머니" and v["기물위치"]["Q5"].value == "철제장 1 · 2칸", [c.value for c in v["기물위치"][5]])
        err = [f"{w.title}!{c.coordinate}" for w in v for r in w.iter_rows() for c in r if isinstance(c.value, str) and c.value.startswith("#")]
        ck("수식 오류 없음", not err, err[:5])
print("실패", bad); sys.exit(1 if bad else 0)
