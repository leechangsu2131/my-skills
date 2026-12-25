# 찾는 말: 지도서 쪽 범위 채우기
"""🤖 대신 확인 — 가짜 행·쪽 범위 파일로 apply_page_ranges.py 를 실제 명령처럼 돌려 본다(임시 폴더, 시트 안 씀)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "mapper" / "apply_page_ranges.py"
results = []


def check(name, ok):
    results.append(ok)
    print(f"{'✔' if ok else '✘'} {name}")


with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    rows, ranges, out = tmp / "rows.json", tmp / "page_ranges.json", tmp / "rows_pages.json"
    rows.write_text(json.dumps([{"과목": "수학", "대단원": "6. 분수", "차시": "1"}], ensure_ascii=False), encoding="utf-8")
    ranges.write_text(json.dumps([{"from": 1, "to": 1, "pdf파일": "guide.pdf", "시작페이지": 4, "끝페이지": 7}],
                                 ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(TOOL), "--rows-json", str(rows), "--ranges", str(ranges),
           "--subject", "수학", "--unit", "6단원"]

    def run(*extra):
        return subprocess.run(cmd + list(extra), capture_output=True, timeout=60).returncode

    check("미리보기는 파일을 만들지 않음", run() == 0 and not out.exists())
    saved = run("--save") == 0 and out.exists() and json.loads(out.read_text(encoding="utf-8"))[0]
    check("저장하면 새 파일에 쪽 범위가 채워짐", bool(saved) and (saved["시작페이지"], saved["끝페이지"]) == (4, 7))
    out.unlink(missing_ok=True)
    rows.write_text(json.dumps([{"과목": "수학", "대단원": "6. 분수", "차시": "2"}], ensure_ascii=False), encoding="utf-8")
    check("차시가 안 맞으면 저장하지 않음", run("--save") == 2 and not out.exists())

print(f"통과 {sum(results)} / {len(results)}")
raise SystemExit(0 if all(results) else 1)
