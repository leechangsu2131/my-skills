# -*- coding: utf-8 -*-
"""나이스 '나의메뉴 > 인사 > 인사기록 > 기본사항'(AMCMC50043)에서 교사 본인의 인사기록을 읽어
data_dir()/내정보.json 에 저장한다. 연말 서식(담임·업무 희망서, 인적사항 칸 등)을 채울 때 쓴다.

  python neis_me.py                 # 기준일 = 다음 해 3월 1일
  python neis_me.py --base 2027-03-01

- 9222 Chrome 의 로그인된 나이스 세션을 쓰고, 내 전용 탭(뒤에서 연 탭)만 만진다(docs/knowhow/neis.md §1).
- 읽기만 한다. 저장·신청 단추는 누르지 않는다.
- 주민번호·가족 이름은 읽지 않는다. 화면에는 어떤 칸을 채웠는지만 찍고 값은 찍지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import pathlib

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402
from cdp_tab import Tab  # noqa: E402

SKILL = "admin-yearend-forms"
MAIN_APP = "edu/ga/tps/hrd/mm/tps_hrdmm00_m00"
MENU_ID = "AMCMC50043"  # 나의메뉴 > 인사 > 인사기록 > 기본사항
# 탭 이름 → (임베디드 컨트롤 id, 읽을 열). 주민번호(userRrno·famRrno)·가족 이름(famFlnm)은 넣지 않는다.
TABS = {
    "개인신상": ("embPem", ["sxdsScNm", "tchBrdt", "invlMblTelno", "dmclRoadNmAddr", "dmclAddr", "vhcNo", "mrdTchYn", "emlAddr"]),
    "자격면허": ("embLse", ["issuYmd", "asortLsgByNm", "tchQlfIndctSbjtCdNm"]),
    "가족": ("embFam", ["famRelCdNm"]),
    "경력": ("embCarr", ["appoEnfcYmd", "appoEndYmd", "appoNm", "jbpsNm", "tchScNm", "instNm", "curOgdpInstNm"]),
    "연수": ("embTrai", ["traiBgngYmd", "traiEndYmd", "traiCrseNm", "traiHr", "traiScCdNm"]),
}
TRIP_MENU, TRIP_APP = "AMCMC40046", "edu/ga/srv/mym/mm/srv_mymmm03_m00"  # 나의메뉴 > 복무 > 개인출장관리
APPS = "cpr.core.Platform.INSTANCE.getAllRunningAppInstances()"


def log(msg: str) -> None:
    print(msg, flush=True)


def wait(fn, timeout=30, step=1.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def open_my(t: Tab, menu_id: str, app_id: str) -> None:
    """나의메뉴 화면 열기. 이미 열려 있으면 그대로(같은 화면이 두 번 쌓임)."""
    ready = wait(lambda: t.js(f"Boolean(window.cpr && {APPS}.some(a=>a.app&&a.app.id==='app/com/main/Index'))"), 60)
    if not ready:
        raise SystemExit("나이스 첫 화면이 뜨지 않았습니다 — 9222 Chrome 에서 나이스에 로그인돼 있는지 보세요.")
    if t.js(f"{APPS}.some(a=>a.app.id==='{app_id}')"):
        return
    # 나의메뉴 화면은 dsAllMenu 에 없어 doOpenMenuToMdi 로 안 열린다 → 나의메뉴(snavMyMn)의 item-click 처리기를 부른다.
    res = t.js(r"""(()=>{const idx=%s.find(a=>a.app.id==='app/com/main/Index');
      const c=idx.lookup('snavMyMn'); const it=c&&c.getItemByValue('%s'); if(!it) return 'no-item';
      const f=c._eventListenerList['item-click'][0]; (f.func||f.handler||f).call(c,{item:it,control:c}); return 'ok';})()""" % (APPS, menu_id))
    if res != "ok":
        raise SystemExit(f"나의메뉴에서 {menu_id} 를 찾지 못했습니다: {res}")
    if not wait(lambda: t.js(f"{APPS}.some(a=>a.app.id==='{app_id}')"), 30):
        raise SystemExit(f"{menu_id} 화면이 열리지 않았습니다.")
    time.sleep(3)


def open_screen(t: Tab) -> None:
    open_my(t, MENU_ID, MAIN_APP)


def read_tab(t: Tab, name: str, emb: str, cols: list[str]) -> list[dict]:
    t.js(r"""(()=>{const a=%s.find(a=>a.app.id==='%s'); const tf=a.lookup('tbMain');
      tf.setSelectedTabItem(tf.getTabItems().find(x=>x.text==='%s'));})()""" % (APPS, MAIN_APP, name))
    js = r"""(()=>{const a=%s.find(a=>a.app.id==='%s'); const e=a.lookup('%s');
      const s=e&&e.getEmbeddedAppInstance&&e.getEmbeddedAppInstance(); if(!s) return null;
      const ds=s.lookup('dsMain'); if(!ds) return null; const n=ds.getRowCount(); if(!n) return null;
      const out=[]; for(let i=0;i<n;i++){const r={}; for(const c of %s) r[c]=ds.getValue(i,c); out.push(r);} return out;})()""" % (
        APPS, MAIN_APP, emb, json.dumps(cols))
    rows = wait(lambda: t.js(js), 12, 1.0)
    if not rows:
        # 코드로 탭을 고르면 처음 조회가 안 나갈 때가 있다(연수 탭) → 탭 앱의 조회(sub*)를 한 번 더 보낸다.
        t.js(r"""(()=>{const a=%s.find(a=>a.app.id==='%s'); const s=a.lookup('%s').getEmbeddedAppInstance();
          const sub=s.getAllDataControls().find(d=>d.action&&/^sub(Search|List|Select)/.test(d.id)); if(sub) sub.send();})()""" % (APPS, MAIN_APP, emb))
        rows = wait(lambda: t.js(js), 12, 1.0)
    return rows or []


def school_year_range(base: dt.date) -> tuple[str, str]:
    """기준일 앞의 학년도(예 기준 2027-03-01 → 20260301~20270228)."""
    y = base.year - 1 if (base.month, base.day) <= (3, 1) else base.year
    return f"{y}0301", f"{y + 1}0228"


def training_summary(rows: list[dict], frm: str, to: str) -> dict:
    cur = sorted((r for r in rows if frm <= (r.get("traiBgngYmd") or "") <= to), key=lambda r: r["traiBgngYmd"])
    mins = sum(int(r.get("traiHr") or 0) for r in cur)   # traiHr 는 분
    return {"건수": len(cur), "시간": f"{mins // 60}시간 {mins % 60}분", "분": mins,
            "목록": [f"{r['traiBgngYmd']} {r.get('traiCrseNm') or ''} ({int(r.get('traiHr') or 0) // 60}시간 {int(r.get('traiHr') or 0) % 60}분)" for r in cur]}


def read_trips(t: Tab, frm: str, to: str) -> list[str]:
    """개인출장관리 목록(완결·결재 중만): '날짜 목적 | 장소'. 기간은 dmSearch 를 바꿔 조회."""
    open_my(t, TRIP_MENU, TRIP_APP)
    a = f"{APPS}.find(a=>a.app.id==='{TRIP_APP}')"
    t.js(f"(()=>{{const a={a}; const m=a.lookup('dmSearch'); m.setValue('bsrpBgngYmd','{frm}'); m.setValue('bsrpEndYmd','{to}');"
         f" a.lookup('dsBsrp').clear(); a.lookup('subList').send();}})()")
    js = f"""(()=>{{const ds={a}.lookup('dsBsrp'); const n=ds.getRowCount(); if(!n) return null; const o=[];
      for(let i=0;i<n;i++) o.push([ds.getValue(i,'bgngYmd'), ds.getValue(i,'bsrpCn'), ds.getValue(i,'dobtNm'), ds.getValue(i,'atrzStsNm')]); return o;}})()"""
    rows = wait(lambda: t.js(js), 15, 1.0) or []
    return [f"{d} {c} | {p}" for d, c, p, st in sorted(rows) if st not in ("상신취소", "임시저장", "반려")]


def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    last = (dt.date(y + (m + 1) // 12, (m + 1) % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m + 1, min(d.day, last))


def span(start: dt.date, last: dt.date) -> tuple[int, int]:
    """start~last(둘 다 포함)의 (개월, 남는 날)."""
    end = last + dt.timedelta(days=1)
    months = (end.year - start.year) * 12 + end.month - start.month
    if add_months(start, months) > end:
        months -= 1
    return months, (end - add_months(start, months)).days


def career_until(t: Tab, base: dt.date, today: dt.date | None = None) -> str | None:
    """경력 탭의 근무기간 합(오늘까지, 예 '11년 9월 16일')을 기준일 전날까지로 늘려 'N년 M월'."""
    s = t.js(r"""(()=>{const a=%s.find(a=>/tps_hrdhr07_t22$/.test(a.app.id)); if(!a) return null;
      const m=a.lookup('dmSearch'); return m? m.getValue('resultGigan'): null;})()""" % APPS)
    return extend_career(s, base, today or dt.date.today())


def extend_career(s: str | None, base: dt.date, today: dt.date) -> str | None:
    m = re.match(r"\s*(\d+)년\s*(\d+)월\s*(\d+)일", s or "")
    if not m:
        return None
    y, mo, d = map(int, m.groups())
    # 오늘까지 y년 mo월 d일이 되는 (휴직 등을 뺀) 가상의 시작일
    start = add_months(today + dt.timedelta(days=1), -(y * 12 + mo)) - dt.timedelta(days=d)
    months, _ = span(start, base - dt.timedelta(days=1))
    return f"{months // 12}년 {months % 12}월"


def short_qual(name: str) -> str:
    """'초등학교 정교사(1급)' → '초1정'."""
    m = re.match(r"(초등|중등|유치원|특수)\S*\s*(정|준)교사\((\d)급\)", name or "")
    return f"{m.group(1)[0]}{m.group(3)}{m.group(2)}" if m else (name or "")


def school_years(rows: list[dict]) -> dict[str, dict]:
    """경력 발령 줄을 학년도(3/1~2월 말)별로: 학교, 담임/전담, 보직교사 여부."""
    out: dict[str, dict] = {}
    for r in rows:
        s, e = r.get("appoEnfcYmd") or "", r.get("appoEndYmd") or ""
        if not s:
            continue
        sy = int(s[:4]) - (1 if int(s[4:6]) < 3 else 0)
        ey = (int(e[:4]) - (1 if int(e[4:6]) < 3 else 0)) if e else dt.date.today().year - (1 if dt.date.today().month < 3 else 0)
        for y in range(sy, ey + 1):
            rec = out.setdefault(str(y), {"학교": "", "구분": "", "보직교사": False, "휴직": ""})
            nm = r.get("appoNm") or ""
            if nm == "보직교사":
                rec["보직교사"] = True
            elif "휴직" in nm and "복직" not in nm:
                rec["휴직"] = re.sub(r"^\d+호:", "", nm)
            elif "전보" in nm or "공채" in nm:
                school = r.get("instNm") or ""
                if school.endswith("학교"):
                    rec["학교"] = school
            if (r.get("tchScNm") or "") and (not rec["구분"] or nm == "보직교사"):
                rec["구분"] = "전담" if "전담" in r["tchScNm"] else "담임"
    return dict(sorted(out.items()))


def main() -> None:
    ap = argparse.ArgumentParser()
    today = dt.date.today()
    ap.add_argument("--base", default=f"{today.year + (1 if today.month >= 3 else 0)}-03-01", help="나이·경력 기준일")
    a = ap.parse_args()
    base = dt.date.fromisoformat(a.base)

    t = Tab.open_or_new(data_dir(SKILL) / "neis_tab.txt", "https://gbe.neis.go.kr/jsp/main.jsp", "gbe.neis.go.kr")
    open_screen(t)
    head = t.js(r"""(()=>{const a=%s.find(a=>a.app.id==='%s'); const m=a.lookup('dmPbass');
      return {성명:m.getValue('invlFlnm'), 소속:m.getValue('dptGetNm'), 직위:m.getValue('jbpsNm'), 교원구분:m.getValue('tchScNm'),
              최초임용일:m.getValue('frstAppoYmd'), 현소속임용일:m.getValue('curOgdpInstAppoYmd')};})()""" % (APPS, MAIN_APP))
    raw = {name: read_tab(t, name, emb, cols) for name, (emb, cols) in TABS.items()}

    p = (raw["개인신상"] or [{}])[0]
    birth = p.get("tchBrdt") or ""
    me: dict = {"기준일": base.isoformat(), "읽은날": today.isoformat(), **{k: v or "" for k, v in head.items()}}
    me["성별"] = (p.get("sxdsScNm") or "").replace("성", "")
    if len(birth) == 8:
        b = dt.date(int(birth[:4]), int(birth[4:6]), int(birth[6:]))
        me["생년월일"] = b.strftime("%Y. %m. %d")
        me["만나이"] = str(base.year - b.year - ((base.month, base.day) < (b.month, b.day)))
    tel = re.sub(r"\D", "", p.get("invlMblTelno") or "")
    me["휴대전화"] = f"{tel[:3]}-{tel[3:-4]}-{tel[-4:]}" if len(tel) >= 10 else ""
    addr = p.get("dmclRoadNmAddr") or p.get("dmclAddr") or ""
    me["주소"] = addr
    parts = addr.split()
    me["생활근거지"] = " ".join([re.sub(r"(시|군)$", "", parts[1]), re.sub(r"(읍|면|동)$", "", parts[2])]) if len(parts) >= 3 else ""
    me["차량번호"] = p.get("vhcNo") or ""
    me["부부교사"] = p.get("mrdTchYn") or ""
    quals = sorted(raw["자격면허"], key=lambda r: r.get("issuYmd") or "", reverse=True)
    me["자격"] = short_qual(quals[0]["asortLsgByNm"]) if quals else ""
    me["자격목록"] = [f"{q.get('issuYmd','')} {q.get('asortLsgByNm','')}" for q in quals]
    me["가족관계"] = [r.get("famRelCdNm") or "" for r in raw["가족"]]
    me["교직총경력"] = career_until(t, base) or ""
    me["학년도별"] = school_years(raw["경력"])
    frm, to = school_year_range(base)
    me["연수_올해"] = training_summary(raw["연수"], frm, to)
    me["출장_올해"] = read_trips(t, frm, to)

    out = data_dir(SKILL) / "내정보.json"
    out.write_text(json.dumps(me, ensure_ascii=False, indent=1), encoding="utf-8")
    filled = [k for k, v in me.items() if v]
    empty = [k for k, v in me.items() if not v]
    log(f"[저장] {out}")
    log("채운 칸: " + ", ".join(filled))
    log("빈 칸(나이스에 없음 → 선생님께): " + (", ".join(empty) or "없음"))


if __name__ == "__main__":
    main()
