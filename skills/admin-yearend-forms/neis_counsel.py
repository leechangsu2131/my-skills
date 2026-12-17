# -*- coding: utf-8 -*-
"""나이스 상담관리 > 상담현황(AMDCM30001)에 상담 기록을 등록한다 — 다면평가 증빙 '나이스 상담 기록'.

  python neis_counsel.py 상담등록.json            # 채워 보고 닫기만(저장 안 함) — 모든 칸이 맞게 들어가는지
  python neis_counsel.py 상담등록.json 0,3        # 몇 번째만
  python neis_counsel.py 상담등록.json --apply    # 저장(선생님께 20건 표를 보여 드리고 '응'을 받은 뒤에만)
  python neis_counsel.py --list                   # 그 학년도 서버에 있는 상담 기록(다시 조회)

상담등록.json (data_dir 에 둔다, 학생 이름 없이):
  [{"날짜":"2026-03-11","중분류":"96","소분류":"9604","인원":3,"성별":"9","매체":"01","분":20,"제목":"…","내용":"…"}, …]
  중분류: 78 개인상담(성별 남·여만) · 96 집단상담(혼성 가능) · 61 학부모상담 / 소분류는 SKILL.md
  성별 1 남 · 2 여 · 9 혼성 / 매체 01 면담 · 02 전화상담 · 03 사이버상담
- 고정: 일반상담(10) · Wee 아님(00) · 대분류 상담(80) · 초등학교 · 3학년(--grade) · 상담자 교사(08).
- 한 건씩: 저장 → "저장하시겠습니까?" 글이 보인 뒤 확인 → "저장이 완료되었습니다." 확인. 다른 알림이면 멈춘다.
- 이 화면은 학생 이름을 받지 않는다(인원·학년·성별만).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402
from cdp_tab import Tab  # noqa: E402

SKILL = "admin-yearend-forms"
MENU = "AMDCM30001"
M = "edu/sa/dcm/sch/dp/dcm_schdp01_m01"
P = "edu/sa/dcm/sch/dp/dcm_schdp01_p01"
APPS = "cpr.core.Platform.INSTANCE.getAllRunningAppInstances()"
A = lambda app: f"{APPS}.find(a=>a.app.id==='{app}')"  # noqa: E731


def wait(fn, timeout=30, step=1.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


class Counsel:
    def __init__(self, grade: str):
        self.grade = grade
        self.t = Tab.open_or_new(data_dir(SKILL) / "neis_tab.txt", "https://gbe.neis.go.kr/jsp/main.jsp", "gbe.neis.go.kr")
        self.t.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        if not wait(lambda: self.t.js(f"Boolean(window.cpr && {APPS}.some(a=>a.app&&a.app.id==='app/com/main/Index'))"), 60):
            raise SystemExit("나이스 첫 화면이 뜨지 않았습니다 — 업무포털에서 나이스에 로그인돼 있는지 보세요(neis.md §1).")
        if self.t.js(f"{APPS}.some(a=>a.app.id.startsWith('app/cmn/'))"):
            raise SystemExit("나이스에 확인창·알림창이 떠 있습니다 — 다른 일이 진행 중일 수 있어 멈춥니다(neis.md §5).")
        if not self.has(M):
            self.t.js(f"{A('app/com/main/Index')}.callAppMethod('doOpenMenuToMdi',['{MENU}'])")
            if not wait(lambda: self.has(M), 40):
                raise SystemExit("상담현황 화면이 열리지 않았습니다.")
            time.sleep(3)

    def has(self, app: str) -> bool:
        return bool(self.t.js(f"{APPS}.some(a=>a.app.id==='{app}')"))

    def combo(self, cid: str, v: str) -> None:
        self.t.js(f"{A(P)}.lookup('{cid}').selectItemByValue('{v}', true)")   # dispatchEvent 말고 이것(neis.md §4)
        time.sleep(0.6)
        got = self.t.js(f"{A(P)}.lookup('{cid}').value")
        if got != v:
            raise SystemExit(f"{cid} = {got!r} (넣으려던 값 {v}) — 개인상담(78)은 성별 혼성(9)이 없다 → 집단상담(96)")

    def fill(self, it: dict) -> dict:
        if not self.has(P):
            self.t.js(f"{A(M)}.lookup('btnInsert').click()")
            if not wait(lambda: self.has(P), 20):
                raise SystemExit("등록 창이 열리지 않았습니다.")
            time.sleep(2)
        for cid, v in [("rdbDscsnClfScCd", "10"), ("rdbWeeInstlScCd", "00"), ("cmbDscsnLclfCd", "80"),
                       ("cmbDscsnMclfCd", it["중분류"]), ("cmbDscsnScCd", it["소분류"]), ("cmbAyr", it["날짜"][:4] if it["날짜"][5:7] >= "03" else str(int(it["날짜"][:4]) - 1)),
                       ("cmbDscsnShlCrseScCd", "2"), ("cmbDscsnGrdScCd", self.grade), ("cmbDscsnSxdsScCd", it["성별"]),
                       ("cmbDscsnOgdpScCd", "08"), ("cmbDscsnMediaScCd", it["매체"])]:
            self.combo(cid, v)   # 순서 중요: 대분류 → 중분류 → 소분류가 차례로 걸러진다
        self.t.js(f"""(()=>{{const a={A(P)};
          a.lookup('ipbDscsnNmprCnt').value='{int(it['인원'])}';
          a.lookup('dtiDscsnYmd').value='{it['날짜'].replace('-', '')}';
          a.lookup('ipbDscsnTitlNm').value={json.dumps(it['제목'])};
          a.lookup('txaDscsnCn').value={json.dumps(it['내용'])};
          a.lookup('ipbDscsnH').value='0'; a.lookup('ipbDscsnM').value='{int(it['분'])}';}})()""")
        time.sleep(0.5)
        row = json.loads(self.t.js(f"JSON.stringify({A(P)}.lookup('dsDscsnPnsta').getRowData(0))"))
        return {k: str(row.get(k)) for k in ("dscsnMclfCd", "dscsnSclfCd", "dscsnSxdsScCd", "dscsnMediaScCd", "dscsnNmprCnt", "dscsnYmd", "dscsnM")}

    def dialog(self, kind: str) -> str | None:
        """kind 창(confirm/alert)의 글 — 글이 보일 때만(빈 글일 때 누르면 저장 요청이 안 감, neis.md §5)."""
        s = self.t.js(f"(()=>{{const a={A('app/cmn/' + kind)}; return a ? ((a.lookup('optMsg') && a.lookup('optMsg').value) || '') : ''}})()")
        return s.strip() or None

    def press(self, kind: str) -> None:
        self.t.js(f"""(()=>{{const a={A('app/cmn/' + kind)}; for(const b of ['btnConfirm','btnOk']){{const c=a&&a.lookup(b); if(c){{c.click(); return}}}}}})()""")

    def save(self) -> None:
        self.t.js(f"{A(P)}.lookup('btnSave').click()")
        q = wait(lambda: self.dialog("confirm"), 15, 0.5)
        if q != "저장하시겠습니까?":
            raise SystemExit(f"저장 확인창이 아닙니다: {q or self.dialog('alert')!r} — 멈춤")
        self.press("confirm")
        done = wait(lambda: self.dialog("alert"), 20, 0.5)
        if done != "저장이 완료되었습니다.":
            raise SystemExit(f"저장 완료 알림이 아닙니다: {done!r} — 멈춤")
        time.sleep(1)
        self.press("alert")
        time.sleep(2)

    def close(self) -> None:
        if self.has(P):
            self.t.js(f"{A(P)}.lookup('btnCancel').click()")
            time.sleep(1)

    def server_list(self) -> list[list]:
        """다시 [조회]한 서버 값(저장 확인은 이것으로만, neis.md §4)."""
        self.t.js(f"{A(M)}.lookup('dsDscsnPnsta').clear()")
        self.t.js(f"{A(M)}.lookup('btnSearch').click()")
        wait(lambda: self.t.js(f"{A(M)}.lookup('dsDscsnPnsta').getRowCount()"), 20)
        time.sleep(1)
        return json.loads(self.t.js(f"""JSON.stringify({A(M)}.lookup('dsDscsnPnsta').getRowDataRanged().map(r=>
          [r.dscsnYmd, r.dscsnMclfNm, r.dscsnSclfNm, r.dscsnNmprCnt, r.dscsnSxdsScNm, r.dscsnMediaScNm, r.dscsnTitlNm]))"""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("which", nargs="?", default="all", help="0,3 꼴(0부터) 또는 all")
    ap.add_argument("--apply", action="store_true", help="저장 — 선생님 확인을 받은 뒤에만")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--grade", default="3")
    a = ap.parse_args()
    c = Counsel(a.grade)
    if a.list or not a.file:
        rows = c.server_list()
        print(f"서버 상담 기록 {len(rows)}건")
        for r in sorted(rows):
            print(" ", r)
        return
    items = json.loads(pathlib.Path(a.file).read_text(encoding="utf-8"))
    idx = range(len(items)) if a.which == "all" else [int(x) for x in a.which.split(",")]
    for i in idx:
        it = items[i]
        got = c.fill(it)
        print(f"[{i + 1}] {it['날짜']} {it['제목']} → {got}")
        if a.apply:
            c.save()
            print("   저장 완료")
        c.close()
    if a.apply:
        print(f"다시 조회: 서버 상담 기록 {len(c.server_list())}건")


if __name__ == "__main__":
    main()
