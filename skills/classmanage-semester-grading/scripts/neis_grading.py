"""나이스 성적 화면 읽기·입력(9222 Chrome, CDP). 기본은 읽기와 미리보기이고 저장은 --apply --confirm APPLY_NEIS 일 때만.

  python neis_grading.py attendance [--apply --confirm APPLY_NEIS]   ★ 맨 먼저: 신청서(결석·체험학습) vs 일일출결 → 출결_대조.md
  python neis_grading.py status                         나이스 탭·열린 성적 화면·조회 조건
  python neis_grading.py open levels|comments|behavior|creative|report   전용 나이스 탭(업무포털 링크로 뒤에서 열림)에 화면 열기
  python neis_grading.py items [--subjects 국어 수학]    ★ 무엇을 평가해야 하는지: 과목·영역·성취기준·단계별 문장·입력 현황
  python neis_grading.py read levels|comments|behavior|creative [--subjects …]   지금 나이스 값 내려받기(백업·확인)
  python neis_grading.py levels   --in 단계배정표.md [--subjects …] [--apply --confirm APPLY_NEIS]
  python neis_grading.py comments --in 교과평어.md   [--subjects …] [--apply --confirm APPLY_NEIS]
  python neis_grading.py behavior --in 행동특성.md   [--apply --confirm APPLY_NEIS]
  python neis_grading.py creative --in 창체.md       [--apply --confirm APPLY_NEIS]
  python neis_grading.py bulk [--newline] [--apply --confirm APPLY_NEIS]   [교과학습발달상황] {일괄저장} — 학생별 '2학기'만 체크(평어를 다 넣은 뒤). --newline 은 1·2학기 글 사이를 줄바꿈으로
  python neis_grading.py cumulative [--in 누가기록.md [--show] [--apply --confirm APPLY_NEIS]]   행동특성 누가기록(학생마다 날짜별 줄 추가)

먼저 교사가 9222 Chrome(admin-neis-bot/launch_chrome.bat — 저장된 프로필 %LOCALAPPDATA%\\my-skills\\chrome-9222)에서 나이스에 로그인하고 해당 화면을 연다(메뉴 경로는 status 가 알려 줌).
스크립트는 그 화면이 떠 있는 탭에만 붙고, 다른 탭·다른 업무 창은 건드리지 않는다(같은 Chrome 에서 다른 나이스 일이 돌 수 있음).
입력 방식: 1학기(2026-06)에 성공한 eXBuilder 데이터셋 직접 입력(ds.setValue → grid.redraw → btnSave → 공통 확인창).
저장 전에는 반드시 지금 값을 <작업 폴더>/나이스_백업/ 에 받아 둔다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from common import (subject_in, clean_name, load_roster, neis_size, parse_blocks, resolve_term, setting, term_label, work_dir,
                    write_json)

PORT = int(setting("CDP_PORT", "9222"))
CDP = f"http://127.0.0.1:{PORT}"
CONFIRM = "APPLY_NEIS"

SCREENS = {
    "levels": {"app": "edu/sw/els/scr/es/els_scres00_m00", "title": "교과평가(성취기준별 평가)", "menu_id": "AMELS40108",
               "menu": "학급담임 > 성적 > 학생평가 > 교과평가 > [성취기준별 평가] 탭", "ds": "dsMain"},
    "comments": {"app": "edu/sw/els/scr/es/els_scres10_m00", "title": "학기말종합의견(교과 평어)", "menu_id": "AMELS40109",
                 "menu": "학급담임 > 성적 > 학생평가 > 학기말종합의견", "ds": "dsMain", "col": "gnrlzOpiCn"},
    "behavior": {"app": "edu/sw/els/sdl/bg/els_sdlbg00_m00", "title": "행동특성및종합의견", "menu_id": "AMELS40101",
                 "menu": "학급담임 > 학생생활 > 행동특성및종합의견 > 행동특성및종합의견", "ds": "dsScrgRec", "col": "gnrlzOpiCn"},
    "creative": {"app": "edu/sw/els/sdl/ce/els_sdlce06_m00", "title": "창의적체험활동(학생부자료기록)", "menu_id": "AMELS40093",
                 "menu": "학급담임 > 학생생활 > 창의적체험활동 > 학생부자료기록", "ds": "dsScrgRec", "col": "speclActSpablMteCn"},
}
MENU_SUBJECT_REPORT = "AMELS40110"  # 교과학습발달상황(els_scres20_m00) — 학기말종합의견 뒤 {일괄저장} 하는 화면
CREATIVE_CODES = {"20": "자율·자치활동 및 동아리활동", "14": "진로활동"}
NAME_COLS = ("stuFlnm", "stdntNm", "flnm")
NO_COLS = ("clsNo", "stuNo", "atnlcNo", "no")


def log(*a):
    print(*a, flush=True)


def norm_level(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


# ─────────────────────────── CDP ───────────────────────────
class Tab:
    def __init__(self, target: dict, probe: float | None = None):
        """probe 초 안에 답이 없으면 TimeoutError — 다른 세션 탭이 알림창(alert)에 막혀 있으면 CDP 가 답하지 않는다(2026-12-04)."""
        import websocket  # websocket-client
        self.id = target["id"]
        self.title = target.get("title", "")
        self.ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=probe or 120, suppress_origin=True)
        self.n = 0
        try:
            self.cmd("Emulation.setFocusEmulationEnabled", {"enabled": True})  # 창이 가려져도 나이스가 그리도록
            if probe:
                self.cmd("Runtime.evaluate", {"expression": "1", "returnByValue": True})
        except Exception:
            self.close()
            raise
        self.ws.settimeout(120)

    def cmd(self, method, params=None):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params or {}}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"CDP {method}: {m['error']}")
                return m.get("result", {})

    def js(self, body: str, timeout_ms=120000):
        expr = "(async()=>{" + HELPERS + body + "})()"
        r = self.cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True,
                                          "timeout": timeout_ms})
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError(str(d.get("exception", {}).get("description") or d.get("text"))[:400])
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


HELPERS = r"""
const P = () => cpr.core.Platform.INSTANCE;
const apps = () => P().getAllRunningAppInstances();
const appOf = id => apps().filter(a => a.app && a.app.id === id).pop();
const sleep = ms => new Promise(r => setTimeout(r, ms));
const colsOf = ds => { let c = ds.getColumnNames ? ds.getColumnNames() : []; if (!c.length && ds.getColCount) { for (let i = 0; i < ds.getColCount(); i++) c.push(ds.getColID(i)); } return c; };
const rowsOf = (ds, cols) => { const o = []; cols = cols || colsOf(ds); for (let i = 0; i < ds.getRowCount(); i++) { const r = {_i: i}; cols.forEach(c => r[c] = ds.getValue(i, c)); o.push(r); } return o; };
const kids = c => { try { return c.getAllRecursiveChildren ? c.getAllRecursiveChildren() : []; } catch (e) { return []; } };
// 공통 알림·확인창(app/cmn/alert|confirm): 글을 읽고 '확인/예' 를 누른다. 숨은 옛 인스턴스가 쌓여 있을 수 있어 모두 훑는다.
// 2026-12-03: 확인창은 뜬 뒤 1초쯤 글이 비어 있다 — 그때 '확인'을 누르면 저장되지 않는다. 그래서 글이 있을 때만 누른다(force 는 예외).
const dialogs = (click, force) => { const out = []; apps().forEach(a => { if (!a.app || !/app\/cmn\/(alert|confirm)/.test(a.app.id)) return;
  let msg = ''; const ks = kids(a.getContainer()); ks.forEach(c => { const v = (c.value ?? c.text ?? ''); if ((c.type === 'output' || c.type === 'textarea') && v) msg += String(v) + ' '; });
  out.push(a.app.id.split('/').pop() + ': ' + msg.trim().slice(0, 200));
  if (click && (msg.trim() || force)) ks.some(c => { const v = String(c.value || c.text || '').trim(); if (c.type === 'button' && (['확인','예','OK'].includes(v) || ['btnOk','btnConfirm','btnYes'].includes(c.id))) { c.click(); return true; } }); });
  return out; };
const subjUdc = inst => { const u = inst.lookup('udcSbjt'); if (!u) return null; const e = u.getEmbeddedAppInstance(); return {u, e, cmb: e.lookup('cmbUdcAuth'), ds: e.lookup('dsAuth')}; };
"""


def targets():
    try:
        return json.loads(urllib.request.urlopen(f"{CDP}/json", timeout=5).read())
    except Exception:
        raise SystemExit(f"9222 Chrome 에 붙지 못했습니다({CDP}). admin-neis-bot/launch_chrome.bat(프로필 %LOCALAPPDATA%\\my-skills\\chrome-9222)로 Chrome 을 열고 나이스에 로그인해 주세요.")


def neis_pages():
    return [t for t in targets() if t.get("type") == "page" and "neis.go.kr" in t.get("url", "")]


NEIS_DIRECT = "https://gbe.neis.go.kr/cmc_fcm_lg01_000.do"  # 업무포털에 나이스 링크가 없을 때 바로 여는 주소(2026-12-28 확인)


def is_assign(url: str) -> bool:
    """`assign-gbe.neis.go.kr` 은 자체(관사·상훈) 전용 — 화면 이름은 같아도 성적 화면이 안 열린다(2026-12-28)."""
    return "//assign-" in url


def running_apps(tab: Tab) -> list[str]:
    try:
        return tab.js("return (window.cpr && cpr.core && cpr.core.Platform) ? apps().map(a => a.app && a.app.id).filter(Boolean) : [];") or []
    except Exception:
        return []


TAB_FILE = "neis_tab.txt"  # 이 스킬 전용 나이스 탭 id(데이터 폴더) — 다른 세션의 나이스 탭은 쓰지 않는다


def own_tab_id() -> str | None:
    from common import SKILL, data_dir
    f = data_dir(SKILL) / TAB_FILE
    tid = f.read_text().strip() if f.exists() else ""
    t = next((t for t in targets() if tid and t["id"] == tid), None)
    if t and is_assign(t.get("url", "")):
        return None
    if t and re.search(r"Logout|login|Login", t.get("url", "")):
        # 세션이 끝나 로그아웃 화면에 남은 전용 탭 — 다시 쓰면 '나이스가 열리지 않았습니다'(2026-12-10). 닫고 새로 연다.
        try:
            browser_cmd("Target.closeTarget", {"targetId": tid})
            log(f"[tab] 로그아웃된 전용 탭을 닫았습니다({tid[:8]})")
        except Exception:
            pass
        return None
    return tid if t else None


def browser_cmd(method, params):
    import websocket
    ver = json.loads(urllib.request.urlopen(f"{CDP}/json/version", timeout=5).read())
    ws = websocket.create_connection(ver["webSocketDebuggerUrl"], timeout=30, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": method, "params": params}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == 1:
                return m.get("result", m)
    finally:
        ws.close()


def open_own_tab() -> Tab:
    """전용 나이스 탭: 있으면 그대로, 없으면 업무포털의 나이스 링크로 뒤에서 새 탭을 연다(다른 탭을 가리지 않게 background).
    링크도 로그인된 나이스 탭도 없는데 업무포털 탭은 있으면(포털에 나이스 메뉴가 안 실린 날) 나이스 주소로 바로 연다."""
    from common import SKILL, data_dir
    tid = own_tab_id()
    direct = False
    if not tid:
        portal = next((t for t in targets() if t.get("type") == "page" and "eduptl.kr" in t.get("url", "")), None)
        url = None
        if portal:
            try:
                p = Tab(portal, probe=8)
                url = p.js("return (document.querySelector('a.menuBtn[id*=\"gbe.neis.go.kr/cmc_fcm\"]')||{}).id||null;")
                p.close()
            except Exception:
                log("[tab] 업무포털 탭이 응답하지 않음(알림창 등) — 건드리지 않고 다른 길로")
        if not url:
            # 업무포털이 첫 화면이 아니면 링크가 없다(2026-12-03) — 이미 로그인된 나이스 탭의 주소로 '새 탭'을 연다.
            # 그 탭은 다른 세션 것일 수 있으므로 주소만 빌리고 조작하지 않는다.
            other = next((t for t in neis_pages() if "/jsp/main.jsp" in t.get("url", "") and not is_assign(t["url"])), None)
            if other:
                url = other["url"]
                log("[tab] 업무포털 링크가 없어 로그인된 나이스 주소로 새 탭을 엽니다")
            elif portal:
                url, direct = NEIS_DIRECT, True
                log("[tab] 업무포털에 나이스 링크가 없어 나이스 주소로 바로 엽니다")
            else:
                raise SystemExit("업무포털 첫 화면의 나이스 링크도, 로그인된 나이스 탭도 없습니다. 9222 Chrome 에서 업무포털 첫 화면을 열어 주세요.")
        tid = browser_cmd("Target.createTarget", {"url": url, "background": True})["targetId"]
        (data_dir(SKILL) / TAB_FILE).write_text(tid)
        log(f"[tab] 전용 나이스 탭을 뒤에서 열었습니다({tid[:8]})")
    tab = Tab(next(t for t in targets() if t["id"] == tid))
    for _ in range(40):
        try:
            if tab.js("return Boolean(window.cpr && document.title !== '로그인' && apps().some(a => a.app && /Index/.test(a.app.id)));"):
                return tab
        except Exception:
            pass
        time.sleep(1.5)
    if direct:  # 바로 연 탭이 끝내 안 열리면 닫는다 — 남겨 두면 다음에도 그 죽은 탭만 다시 본다
        tab.close()
        try:
            browser_cmd("Target.closeTarget", {"targetId": tid})
        except Exception:
            pass
        (data_dir(SKILL) / TAB_FILE).unlink(missing_ok=True)
    raise SystemExit("나이스가 열리지 않았습니다(로그인·인증서 확인).")


def cmd_open(args, term):
    kind = args.kind
    tab = open_own_tab()
    app = SCREENS[kind]["app"] if kind != "report" else "edu/sw/els/scr/es/els_scres20_m00"
    menu = SCREENS[kind]["menu_id"] if kind != "report" else MENU_SUBJECT_REPORT
    if app not in running_apps(tab):
        tab.js(f"const idx = apps().find(a => a.app && /Index/.test(a.app.id)); idx.callAppMethod('doOpenMenuToMdi', [{json.dumps(menu)}]); return 1;")
        for _ in range(30):
            time.sleep(1)
            if app in running_apps(tab):
                break
        else:
            raise SystemExit(f"화면이 열리지 않았습니다 — 나이스에서 직접 여세요: {SCREENS.get(kind, {}).get('menu', '교과학습발달상황')}")
        time.sleep(2)
        tab.js("dialogs(true); return 1;")
    log(f"[열림] 전용 탭 {tab.id[:8]} — {SCREENS[kind]['title'] if kind != 'report' else '교과학습발달상황'}")
    if kind != "report":
        log(f"  조회 조건: {search_conditions(tab, kind)}")


def attach(kind: str) -> Tab:
    """그 화면이 떠 있는 나이스 탭에 붙는다. 전용 탭을 먼저 보고, NEIS_TAB 이 있으면 그 탭만 본다."""
    app = SCREENS[kind]["app"]
    pages = neis_pages()
    mine = own_tab_id()
    if mine:
        pages = sorted(pages, key=lambda t: t["id"] != mine)
    pinned = os.environ.get("NEIS_TAB") or setting("NEIS_TAB")
    if pinned:
        pages = [t for t in pages if t["id"] == pinned]
    for t in pages:
        try:
            tab = Tab(t, probe=8)
        except Exception:
            log(f"[tab] {t['id'][:8]} 응답 없음(알림창에 막힌 다른 세션 탭일 수 있음) — 건너뜀")
            continue
        if app in running_apps(tab):
            return tab
        tab.close()
    raise SystemExit(f"'{SCREENS[kind]['title']}' 화면이 열린 나이스 탭이 없습니다.\n"
                     f"  python neis_grading.py open {kind}   (전용 탭에 열기)  또는 나이스에서 직접: {SCREENS[kind]['menu']}")


def ensure_clean(tab: Tab, kind: str):
    ds = SCREENS[kind]["ds"]
    mod = tab.js(f"const i = appOf({json.dumps(SCREENS[kind]['app'])}); const d = i && i.lookup({json.dumps(ds)}); return d ? d.isModified() : false;")
    if mod:
        raise SystemExit("나이스 화면에 아직 저장하지 않은 고침이 있습니다. 화면에서 저장하거나 다시 [조회]한 뒤 실행해 주세요"
                         "(스크립트는 남의 고침을 지우지 않습니다).")


def search_conditions(tab: Tab, kind: str) -> dict:
    """조회 조건(학년도·학기·학년·반 등) — dm* 데이터맵 값을 그대로 보여 준다."""
    return tab.js(f"""const i = appOf({json.dumps(SCREENS[kind]['app'])}); const out = {{}};
      ['dmSearch','dmSrch','dmCond'].forEach(id => {{ const d = i.lookup(id); if (!d) return; try {{ (d.getColumnNames ? d.getColumnNames() : []).forEach(c => {{ const v = d.getValue(c); if (v !== '' && v != null) out[c] = v; }}); }} catch (e) {{}} }});
      const s = subjUdc(i); if (s) out['과목'] = s.u.getText();
      return out;""") or {}


def save(tab: Tab, kind: str, button="btnSave", wait=25, app_id=None, ds_id=None, refuse: str | None = None) -> list[str]:
    """저장 단추 → 확인창 '확인' → 완료 알림 '확인'. 데이터셋이 '고침 없음'이 되면 끝. 받은 메시지 목록을 돌려준다.
    SCREENS 에 없는 화면(교과학습발달상황 등)은 app_id·ds_id 로."""
    app = json.dumps(app_id or SCREENS[kind]["app"])
    ds = json.dumps(ds_id or SCREENS[kind]["ds"])
    tab.js(f"dialogs(true); appOf({app}).lookup({json.dumps(button)}).click(); return 1;")
    msgs, quiet, confirmed, empty_for = [], 0, False, 0
    for _ in range(wait):
        time.sleep(1)
        seen = tab.js("return dialogs(false);") or []
        texty = [m for m in seen if m.split(":", 1)[-1].strip()]
        if refuse and any(m.startswith("confirm") and re.search(refuse, m) for m in texty):
            # 경고 확인창(예: 누가기록 날짜가 그 학생 결석일 — '확인이 필요합니다 … 그래도 저장하시겠습니까?')은 누르지 않는다(2026-12-16)
            tab.js("""apps().forEach(a => { if (!a.app || !/app\\/cmn\\/confirm/.test(a.app.id)) return;
              kids(a.getContainer()).some(c => { const v = String(c.value || c.text || '').trim(); if (c.type === 'button' && ['취소','아니오','아니요'].includes(v)) { c.click(); return true; } }); }); return 1;""")
            time.sleep(1.5)
            raise RefusedSave(" | ".join(texty))
        if texty:  # 글이 채워진 창만 누른다(빈 확인창을 누르면 저장 안 됨 — 2026-12-03)
            tab.js("dialogs(true); return 1;")
            msgs += texty
            # 누가기록(btnSaveStu)은 확인창 없이 '저장되었습니다' 알림만 뜬다(2026-12-16) — 그 알림도 저장 끝으로 본다
            confirmed = confirmed or any(m.startswith("confirm") or "저장되었습니다" in m for m in texty)
            empty_for = 0
        elif seen and confirmed:  # 확인 뒤의 완료 알림 글이 끝내 비어 있으면 3초 뒤 닫는다
            empty_for += 1
            if empty_for >= 3:
                tab.js("dialogs(true, true); return 1;")
                msgs.append("alert: (글 없는 알림 닫음)")
                empty_for = 0
        modified = tab.js(f"const d = appOf({app}).lookup({ds}); return d.isModified();")
        quiet = quiet + 1 if (confirmed and not texty and not modified) else 0
        if quiet >= 2:
            break
    if not confirmed:
        msgs.append("(저장 확인창을 못 봄)")
    time.sleep(3)  # 서버 반영 여유 — 저장 직후 곧바로 다른 조회를 하지 않는다(1학기 교훈)
    return msgs


class RefusedSave(RuntimeError):
    """저장 중 경고 확인창이 떠서 '취소'를 누름."""


def backup(term: str, kind: str, data) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return write_json(work_dir(term, "나이스_백업") / f"{stamp}_{kind}.json", data)


def limit_bytes(kind: str) -> int:
    return int(setting(f"LIMIT_{kind.upper()}", setting("LIMIT_BYTES", "1500")))


# ─────────────────────────── 행동특성 누가기록 ───────────────────────────
# [행동특성및종합의견] 화면(AMELS40101, m00) 안 '누가기록' 탭 = 내장 화면 m01. 따로 메뉴가 없다(all_neis_menus.json 에 없음, 2026-12-16).
# 학생 목록 dsStu(grdStu) → 학생 줄을 고르면 그 학생 기록 dsGicRecStu(ghvrDevEnfcYmd 날짜 YYYYMMDD, ghvrDevCn 글).
# 넣기: btnAdd(행추가) → 빈 새 줄에 setValue → btnSaveStu(학생별 저장). 1학기 2026-07 Selenium 스크립트로 36건 넣은 방식(ISSUE-003).
CUM_APP = "edu/sw/els/sdl/bg/els_sdlbg00_m01"
CUM_LINE = re.compile(r"^\s*-?\s*\((\d{1,2})\s*/\s*(\d{1,2})\)\s*(.+?)\s*$")


def cum_open() -> Tab:
    tab = open_own_tab()
    open_menu(tab, SCREENS["behavior"]["menu_id"], SCREENS["behavior"]["app"])
    if CUM_APP not in running_apps(tab):
        tab.js(f"""const i = appOf({json.dumps(SCREENS['behavior']['app'])}); const tf = i.lookup('tabFolder');
          tf.setSelectedTabItem(tf.getTabItems().find(t => String(t.text).trim() === '누가기록')); return 1;""")
        for _ in range(20):
            time.sleep(1)
            if CUM_APP in running_apps(tab):
                break
        else:
            raise SystemExit("누가기록 탭이 열리지 않았습니다 — 나이스에서 [행동특성및종합의견] > '누가기록' 탭을 눌러 주세요.")
        time.sleep(2)
        tab.js("dialogs(true); return 1;")
    return tab


def cum_students(tab: Tab) -> list[dict]:
    rows = tab.js(f"""const m = appOf({json.dumps(CUM_APP)}); const s = m.lookup('dsStu');
      if (s.getRowCount() === 0) {{ m.lookup('btnSearch').click(); await sleep(3000); dialogs(true); }}
      return rowsOf(s, ['stuInvlNo', 'clsNo', 'stuFlnm']);""") or []
    return [{"k": r["_i"], "no": str(r["clsNo"]).strip(), "name": clean_name(str(r["stuFlnm"] or "")), "id": r["stuInvlNo"]} for r in rows]


def cum_rows(tab: Tab, stu: dict) -> list[dict]:
    """학생 줄을 골라 그 학생 기록을 읽는다. 다른 학생 기록이 남아 있으면(아직 안 바뀜) 기다린다."""
    return tab.js(f"""const m = appOf({json.dumps(CUM_APP)}); const d0 = m.lookup('dsGicRecStu');
      if (d0.isModified()) return {{err: '저장하지 않은 고침'}};
      m.lookup('grdStu').selectRows([{stu['k']}]);
      for (let t = 0; t < 20; t++) {{ await sleep(400); dialogs(true); const d = m.lookup('dsGicRecStu');
        const ids = rowsOf(d, ['stuInvlNo']).map(r => String(r.stuInvlNo));
        if (t >= 3 && ids.every(x => x === {json.dumps(str(stu['id']))})) break; }}
      return rowsOf(m.lookup('dsGicRecStu'), ['stuInvlNo', 'ghvrDevEnfcYmd', 'ghvrDevCn', 'regSn']);""", timeout_ms=60000)


def cum_read_all(tab: Tab) -> list[dict]:
    out = []
    for stu in cum_students(tab):
        rows = cum_rows(tab, stu)
        if isinstance(rows, dict):
            raise SystemExit(f"누가기록 화면에 {rows['err']}이 있습니다 — 화면에서 저장하거나 다시 [조회]해 주세요.")
        out.append({**{k: stu[k] for k in ("no", "name")},
                    "rows": [{"ymd": str(r["ghvrDevEnfcYmd"] or ""), "text": str(r["ghvrDevCn"] or "").strip()} for r in rows]})
    return out


def cum_targets(path: Path, term: str) -> tuple[dict, list[str]]:
    """초안 `**N. 이름** [확인]` 아래 `- (M/D) 글` 줄들. 학기 해(2학기 1·2월은 다음 해)를 붙여 YYYYMMDD."""
    year = int(term[:4])
    want, skipped = {}, []
    for b in parse_blocks(path.read_text(encoding="utf-8"), keep_lines=True):
        items = []
        for line in b["text"].splitlines():
            m = CUM_LINE.match(line)
            if m:
                mo, dd = int(m.group(1)), int(m.group(2))
                # 줄 끝 〔…〕 는 교사에게 보이는 출처 표시(예: 〔행발〕 = 기록에 없는 장면) — 나이스로 보내지 않는다(2026-12-16)
                text = re.sub(r"\s*〔[^〕]*〕\s*$", "", m.group(3)).strip()
                ymd = f"{year + (1 if mo < 3 else 0)}{mo:02d}{dd:02d}"
                if "⇒" in text:  # 이미 나이스에 있는 줄 고치기: `- (M/D) 옛 글 ⇒ [(M/D)] 새 글` (2026-12-16, 다른 학생 이름 빼기·결석일 날짜 바꾸기)
                    old, new = (x.strip() for x in text.split("⇒", 1))
                    nd = re.match(r"^\((\d{1,2})\s*/\s*(\d{1,2})\)\s*(.+)$", new)
                    new_ymd = f"{year + (1 if int(nd.group(1)) < 3 else 0)}{int(nd.group(1)):02d}{int(nd.group(2)):02d}" if nd else ymd
                    items.append({"ymd": new_ymd, "text": nd.group(3).strip() if nd else new, "old": old, "old_ymd": ymd})
                else:
                    items.append({"ymd": ymd, "text": text})
        if not items:
            continue
        if b.get("confirmed"):
            want[str(b["no"])] = {"name": b["name"], "items": items}
        else:
            skipped.append(f"{b['no']}번")
    return want, skipped


def cmd_cumulative(args, term):
    tab = cum_open()
    now = cum_read_all(tab)
    if not args.input:
        p = backup(term, "read_cumulative", now)
        L = [f"# 나이스 행동특성 누가기록 ({datetime.now():%Y-%m-%d %H:%M} 읽음)", ""]
        for s in now:
            L += [f"**{s['no']}. {s['name']}**"] + [f"- ({int(r['ymd'][4:6])}/{int(r['ymd'][6:])}) {r['text']}" for r in s["rows"]] + [""]
        p.with_suffix(".md").write_text("\n".join(L), encoding="utf-8")
        log(f"[읽음] {len(now)}명 · {sum(len(s['rows']) for s in now)}건 → {p.with_suffix('.md')}")
        return
    want, skipped = cum_targets(args.input, term)
    if skipped:
        log(f"[건너뜀] [확인] 없는 학생: {', '.join(skipped)}")
    plan = []
    for s in now:
        w = want.get(s["no"])
        if not w or (args.nos and s["no"] not in args.nos):
            continue
        if clean_name(w["name"]) != s["name"]:
            raise SystemExit(f"{s['no']}번 이름이 다릅니다(초안 {w['name']} / 나이스 {s['name']}) — 멈춤")
        have = {(r["ymd"], r["text"]) for r in s["rows"]}
        fixes = [i for i in w["items"] if i.get("old") and (i["ymd"], i["text"]) not in have]
        for i in fixes:
            if (i["old_ymd"], i["old"]) not in have:
                raise SystemExit(f"{s['no']}번 {i['ymd']} 고칠 옛 글이 나이스에 없습니다 — 글자 그대로 적었는지 확인(멈춤)")
        add = fixes + [i for i in w["items"] if not i.get("old") and (i["ymd"], i["text"]) not in have]
        for i in add:
            if i.get("old"):
                continue
            if any(r["ymd"] == i["ymd"] for r in s["rows"]):
                log(f"  ⚠ {s['no']}번 {i['ymd']} 같은 날 다른 글이 이미 있음 — 그래도 한 줄 더 넣음")
        if add:
            plan.append((s, add))
    log(f"[미리보기] 넣을 학생 {len(plan)}명 · {sum(len(a) for _, a in plan)}건 (이미 같은 글이 있는 줄은 건너뜀)")
    for s, add in plan:
        for i in add:
            log(f"  {s['no']:>2}번 {i['ymd']} {'고침' if i.get('old') else '추가'} ({len(i['text'])}자)" + (f" {i['text']}" if args.show else ""))
    if not args.apply or not plan:
        return
    backup(term, "cumulative", now)
    studs = {st["no"]: st for st in cum_students(tab)}
    bad = []
    for s, add in plan:
        st = studs[s["no"]]
        if isinstance(cum_rows(tab, st), dict):
            raise SystemExit("누가기록 화면에 저장하지 않은 고침이 있습니다 — 멈춤")
        for i in [i for i in add if i.get("old")]:
            ok = tab.js(f"""const m = appOf({json.dumps(CUM_APP)}); const d = m.lookup('dsGicRecStu'); let hit = -1;
              for (let k = 0; k < d.getRowCount(); k++) if (String(d.getValue(k, 'ghvrDevEnfcYmd')) === {json.dumps(i['old_ymd'])} && String(d.getValue(k, 'ghvrDevCn') || '').trim() === {json.dumps(i['old'], ensure_ascii=False)}) hit = k;
              if (hit < 0) return false; d.setValue(hit, 'ghvrDevEnfcYmd', {json.dumps(i['ymd'])}); d.setValue(hit, 'ghvrDevCn', {json.dumps(i['text'], ensure_ascii=False)}); m.lookup('grdGicRecStu').redraw(); return true;""")
            if not ok:
                tab.js(f"const m = appOf({json.dumps(CUM_APP)}); m.lookup('dsGicRecStu').revert(); m.lookup('grdGicRecStu').redraw(); return 1;")
                raise SystemExit(f"{s['no']}번 고칠 줄을 화면에서 못 찾아 되돌리고 멈춥니다.")
        for i in [i for i in add if not i.get("old")]:
            ok = tab.js(f"""const m = appOf({json.dumps(CUM_APP)}); const d = m.lookup('dsGicRecStu'); const n0 = d.getRowCount();
              m.lookup('btnAdd').click(); await sleep(600); dialogs(true);
              let r = -1; for (let k = d.getRowCount() - 1; k >= 0; k--) if (!String(d.getValue(k, 'ghvrDevCn') || '') && d.getRowState(k) === 2) {{ r = k; break; }}
              if (r < 0 || d.getRowCount() !== n0 + 1) return false;
              d.setValue(r, 'ghvrDevEnfcYmd', {json.dumps(i['ymd'])}); d.setValue(r, 'ghvrDevCn', {json.dumps(i['text'], ensure_ascii=False)});
              m.lookup('grdGicRecStu').redraw(); return true;""")
            if not ok:
                tab.js(f"const m = appOf({json.dumps(CUM_APP)}); m.lookup('dsGicRecStu').revert(); m.lookup('grdGicRecStu').redraw(); return 1;")
                raise SystemExit(f"{s['no']}번 행 추가가 예상과 달라 되돌리고 멈춥니다.")
        try:
            msgs = save(tab, "behavior", button="btnSaveStu", app_id=CUM_APP, ds_id="dsGicRecStu", refuse=r"확인이 필요|그래도 저장")
        except RefusedSave as e:
            tab.js(f"const m = appOf({json.dumps(CUM_APP)}); m.lookup('dsGicRecStu').revert(); m.lookup('grdGicRecStu').redraw(); return 1;")
            raise SystemExit(f"{s['no']}번 저장 중 나이스 경고 — 취소하고 되돌림(그 학생 줄은 안 들어감):\n  {e}\n  날짜를 그 학생이 출석한 날로 바꾼 뒤 다시 실행하세요.")
        after = cum_rows(tab, st)
        got = {(r["ghvrDevEnfcYmd"], str(r["ghvrDevCn"]).strip()) for r in (after if isinstance(after, list) else [])}
        miss = [i for i in add if (i["ymd"], i["text"]) not in got]
        log(f"  {s['no']:>2}번 {len(add) - len(miss)}/{len(add)} {'✅' if not miss else '❌'} {' | '.join(msgs)[:160]}")
        if miss:
            bad.append(s["no"])
    log("[끝] 다시 읽어 모두 확인 ✅" if not bad else f"[끝] 다시 읽었을 때 빠진 학생: {', '.join(bad)} ❌")


# ─────────────────────────── 과목 바꾸기 ───────────────────────────
def subjects_of(tab: Tab, kind: str) -> list[dict]:
    return tab.js(f"""const s = subjUdc(appOf({json.dumps(SCREENS[kind]['app'])})); if (!s) return [];
      return rowsOf(s.ds, ['nm','cd','osuCd']).map(r => ({{nm: r.nm, cd: r.cd, osu: r.osuCd}}));""") or []


def switch_subject(tab: Tab, kind: str, subj: dict) -> bool:
    app = json.dumps(SCREENS[kind]["app"])
    tab.js(f"const s = subjUdc(appOf({app})); s.cmb.selectItemByValue({json.dumps(subj['osu'])}, true); await sleep(2500); return 1;")
    now = tab.js(f"return subjUdc(appOf({app})).u.getText();")
    return str(now).strip() == str(subj["nm"]).strip()


def click_search(tab: Tab, kind: str, wait=3.0):
    if kind in ("comments", "behavior", "creative"):
        # 조회가 거절되면(세션 종료·자료권한 알림) 앞 과목 글이 표에 남는다 → 먼저 비워 0줄로 드러나게(2026-12-23 ISSUE-017)
        tab.js(f"appOf({json.dumps(SCREENS[kind]['app'])}).lookup({json.dumps(SCREENS[kind]['ds'])}).clear(); return 1;")
    tab.js(f"appOf({json.dumps(SCREENS[kind]['app'])}).lookup('btnSearch').click(); return 1;")
    time.sleep(wait)
    tab.js("dialogs(true); return 1;")


# ─────────────────────────── 성취기준별 평가 ───────────────────────────
LV = SCREENS["levels"]["app"]


def combo_items(tab: Tab, cid: str) -> list[dict]:
    return tab.js(f"const c = appOf({json.dumps(LV)}).lookup({json.dumps(cid)}); return c ? c.getItems().map(it => ({{label: it.label, value: it.value}})) : [];") or []


def select_combo(tab: Tab, cid: str, value: str, wait=1.8):
    tab.js(f"appOf({json.dumps(LV)}).lookup({json.dumps(cid)}).selectItemByValue({json.dumps(value)}, true); return 1;")
    time.sleep(wait)


def code_of(label: str) -> str:
    m = re.search(r"\[([^\]]+)\]", label or "")
    return m.group(1).strip() if m else ""


def read_standard(tab: Tab) -> dict:
    return tab.js(f"""const i = appOf({json.dumps(LV)});
      const ev = i.lookup('dsEvlCn'), m = i.lookup('dsMain'), sc = i.lookup('dsSccesCtr');
      const levels = ev ? rowsOf(ev, ['evlCtrCd','evlCtrNm','evlCtrCn']) : [];
      const rows = m ? rowsOf(m, colsOf(m).filter(c => /Flnm|Nm$|No$|evlCtr/.test(c))) : [];
      return {{levels, rows, std: sc ? rowsOf(sc) : []}};""") or {}


def walk_standards(tab: Tab, want_subjects=None):
    """과목 → 영역 → 성취기준을 차례로 골라 조회하고, 하나씩 (과목, 영역, 기준, 읽은 값) 을 내준다."""
    for subj in subjects_of(tab, "levels"):
        if want_subjects and subj["nm"] not in want_subjects:
            continue
        if not switch_subject(tab, "levels", subj):
            log(f"  [건너뜀] 과목 '{subj['nm']}' 로 바꾸지 못함")
            continue
        for realm in combo_items(tab, "cmbRelm01"):
            if not realm["value"]:
                continue
            select_combo(tab, "cmbRelm01", realm["value"])
            for std in combo_items(tab, "cmbSccesCtr"):
                if not std["value"]:
                    continue
                select_combo(tab, "cmbSccesCtr", std["value"], 1.2)
                click_search(tab, "levels")
                got = read_standard(tab)
                # 영역 콤보만 바뀌고 성취기준 목록은 앞 영역 것이 남는 일이 있다(2026-12-23) — 줄의 영역이 다르면 멈춘다
                if any(r.get("relmNm") and r["relmNm"] != realm["label"] for r in got.get("rows", [])):
                    raise SystemExit(f"화면이 엇갈림: 영역 '{realm['label']}' 인데 다른 영역의 줄이 나옴 — 교과평가 화면을 닫고 다시 여세요(저장 안 함).")
                yield subj, realm, std, got


def cmd_items(args, term):
    tab = attach("levels")
    ensure_clean(tab, "levels")
    cond = search_conditions(tab, "levels")
    log(f"[평가 항목] 조회 조건: {cond}")
    items = []
    for subj, realm, std, got in walk_standards(tab, args.subjects):
        rows = got.get("rows", [])
        filled = sum(1 for r in rows if str(r.get("evlCtrCd") or "").strip())
        levels = [{"code": str(l["evlCtrCd"]).strip(), "name": l["evlCtrNm"], "text": l["evlCtrCn"]}
                  for l in got.get("levels", []) if str(l.get("evlCtrCd")).strip() != "99"]
        items.append({"subject": subj["nm"], "area": realm["label"], "code": code_of(std["label"]), "standard": std["label"],
                      "levels": levels, "students": len(rows), "filled": filled, "std_rows": got.get("std", [])})
        log(f"  {subj['nm']} | {realm['label']} | {code_of(std['label']) or std['label'][:30]} — 단계 {len(levels)}개, 입력 {filled}/{len(rows)}")
    out = work_dir(term)
    write_json(out / "나이스_평가항목.json", {"term": term, "conditions": cond, "items": items})
    L = [f"# {term_label(term)} 나이스 평가 항목(성취기준별 평가 화면에서 읽음)", "", f"- 조회 조건: {cond}", ""]
    for subj in dict.fromkeys(i["subject"] for i in items):
        L += [f"## {subj}", ""]
        for i in (x for x in items if x["subject"] == subj):
            L += [f"### {i['standard']}", f"- 영역: {i['area']} · 입력 {i['filled']}/{i['students']}명"]
            L += [f"- **{l['name']}**: {l['text']}" for l in i["levels"]] + [""]
    (out / "나이스_평가항목.md").write_text("\n".join(L), encoding="utf-8")
    log(f"[완료] 항목 {len(items)}개 → {out / '나이스_평가항목.md'}")


def read_levels(tab, subjects=None) -> list[dict]:
    out = []
    for subj, realm, std, got in walk_standards(tab, subjects):
        for r in got.get("rows", []):
            name = clean_name(next((r[c] for c in NAME_COLS if r.get(c)), ""))
            out.append({"subject": subj["nm"], "area": realm["label"], "code": code_of(std["label"]),
                        "student": name, "level": norm_level(r.get("evlCtrNm"))})
    return out


def cmd_levels(args, term):
    from plan import parse_level_tables  # 단계배정표.md 읽기
    want = parse_level_tables(Path(args.input).read_text(encoding="utf-8"))
    if args.subjects:
        want = [w for w in want if w["subject"] in args.subjects]
    skipped = [w for w in want if w["level"] in ("", "확인필요", "미응시")]
    inferred = [w for w in want if w["inferred"] and w not in skipped]
    if not args.include_inferred:
        skipped += inferred  # (추정) 칸은 교사가 확인해 표시를 지우거나 --include-inferred 를 줄 때만
    want = [w for w in want if w not in skipped]
    by_key = {(w["subject"], w["code"], w["student"]): w for w in want}
    log(f"[성취수준] 입력할 칸 {len(want)}개, 건너뛸 칸 {len(skipped)}개(미응시·확인필요"
        + (f"·추정 {len(inferred)}개 — 넣으려면 --include-inferred" if inferred and not args.include_inferred else
           f", 추정 {len(inferred)}개는 넣음" if inferred else "") + ")")
    tab = attach("levels")
    ensure_clean(tab, "levels")
    log(f"  조회 조건: {search_conditions(tab, 'levels')}")
    subjects = sorted({w["subject"] for w in want})
    done, plan_rows, seen = [], [], set()
    for subj, realm, std, got in walk_standards(tab, subjects):
        code = code_of(std["label"])
        names = {norm_level(l["evlCtrNm"]): l for l in got.get("levels", [])}
        changes = []
        for r in got.get("rows", []):
            name = clean_name(next((r[c] for c in NAME_COLS if r.get(c)), ""))
            w = by_key.get((subj["nm"], code, name))
            if not w:
                continue
            seen.add((subj["nm"], code, name))
            lv = names.get(norm_level(w["level"]))
            if not lv:
                log(f"    ⚠ {code} {r.get('clsNo', '')}번: '{w['level']}' 단계가 이 성취기준에 없음({', '.join(names)})")
                continue
            if str(r.get("evlCtrCd") or "").strip() != str(lv["evlCtrCd"]).strip():
                changes.append({"i": r["_i"], "name": name, "cd": lv["evlCtrCd"], "nm": lv["evlCtrNm"], "cn": lv["evlCtrCn"],
                                "no": r.get("clsNo"), "from": norm_level(r.get("evlCtrNm")), "to": norm_level(lv["evlCtrNm"])})
        plan_rows.append((subj["nm"], code, len(changes)))
        if not changes:
            continue
        log(f"  {subj['nm']} {code}: 바꿀 학생 {len(changes)}명 — " + ", ".join(f"{c['no']}번 {c['from'] or '빈칸'}→{c['to']}" for c in changes))
        if not args.apply:
            continue
        backup(term, f"levels_{subj['nm']}_{code}", got)
        tab.js(f"""const i = appOf({json.dumps(LV)}), d = i.lookup('dsMain');
          {json.dumps(changes)}.forEach(c => {{ d.setValue(c.i, 'evlCtrCd', c.cd); d.setValue(c.i, 'evlCtrNm', c.nm); d.setValue(c.i, 'evlCtrCn', c.cn); }});
          i.lookup('grdMain').redraw(); return 1;""")
        msgs = save(tab, "levels")
        # 확인은 서버 값으로: 다시 [조회]해서 읽는다(화면 데이터셋만 보면 저장 안 돼도 ✅ 였음 — 2026-12-03)
        click_search(tab, "levels")
        after = {clean_name(next((r[c] for c in NAME_COLS if r.get(c)), "")): str(r.get("evlCtrCd") or "").strip()
                 for r in read_standard(tab).get("rows", [])}
        # 권한·오류 알림이 떴거나 고침이 남아 있으면 읽은 값은 서버 값이 아니라 화면 값이다(2026-12-23 거짓 ✅)
        dirty = tab.js(f"return appOf({json.dumps(LV)}).lookup('dsMain').isModified();")
        ok = (not dirty and not any(re.search(r"오류|실패|권한|없습니다|불가", m) for m in msgs)
              and all(after.get(c["name"]) == str(c["cd"]).strip() for c in changes))
        log(f"    저장 {'✅' if ok else '❌ 확인 필요'} {' / '.join(msgs)[:200]}")
        done.append((subj["nm"], code, len(changes), ok))
    missing = sorted({(w["subject"], w["code"]) for w in want if (w["subject"], w["code"], w["student"]) not in seen})
    if missing:
        log(f"[주의] 나이스에서 찾지 못한 항목(성취기준 코드·이름 확인): {missing}")
    total = sum(n for *_x, n in plan_rows)
    log(f"[{'입력' if args.apply else '미리보기'}] 바꿀 칸 {total}개" + ("" if args.apply else " — 저장하려면 --apply --confirm APPLY_NEIS"))


# ─────────────────────────── 글 화면(교과 평어·행발·창체) ───────────────────────────
def read_grid(tab: Tab, kind: str) -> list[dict]:
    sc = SCREENS[kind]
    return tab.js(f"""const d = appOf({json.dumps(sc['app'])}).lookup({json.dumps(sc['ds'])});
      return d ? rowsOf(d, colsOf(d).filter(c => /Flnm|Nm$|No$|actScCd|{sc['col']}/.test(c))) : [];""") or []


def row_name(r: dict) -> str:
    return clean_name(next((r[c] for c in NAME_COLS if r.get(c)), ""))


_ROSTER_NO: dict | None = None


def row_no(r: dict):
    """반 번호. 학기말종합의견(scres10) dsMain 에는 번호 칸이 없어(stuInvlNo 는 학생 고유 번호) 명단에서 이름으로 찾는다."""
    no = next((r[c] for c in NO_COLS if r.get(c) not in (None, "")), "")
    if no != "":
        return no
    global _ROSTER_NO
    if _ROSTER_NO is None:
        try:
            _ROSTER_NO = {s["name"]: s["no"] for s in load_roster()}
        except Exception:
            _ROSTER_NO = {}
    return _ROSTER_NO.get(row_name(r), "")


def text_targets(kind: str, path: Path, unconfirmed: list | None = None) -> dict:
    """md → {(과목 또는 영역코드, 이름): 글}. [확인] 표시가 없는 글은 빼고 unconfirmed 에 (key, 번호)를 모은다."""
    blocks = parse_blocks(path.read_text(encoding="utf-8"), keep_lines=(kind == "creative"))
    out = {}
    for b in blocks:
        if b.get("keep"):
            continue
        if not b.get("confirmed"):
            if unconfirmed is not None:
                unconfirmed.append((b["section"], b["no"]))
            continue
        where = b["path"] + " " + b["section"]
        if kind == "comments":
            key = subject_in(b["section"], b["path"], path.name)
        elif kind == "creative":
            key = "14" if "진로" in where else "20" if ("자율" in where or "동아리" in where) else None
        else:
            key = "" if ("행동" in where or "종합" in where or not where.strip()) else None
        if key is not None:
            out[(key, b["name"])] = b["text"]
    return out


def diff_grid(kind: str, rows: list[dict], targets: dict, key: str | None) -> tuple[list[dict], list[str]]:
    col = SCREENS[kind]["col"]
    changes, too_long = [], []
    for r in rows:
        name = row_name(r)
        k = r.get("actScCd") if kind == "creative" else key
        new = targets.get((str(k).strip() if k is not None else "", name))
        if new is None:
            continue
        if neis_size(new)[1] > limit_bytes(kind):
            too_long.append(f"{row_no(r)}번({neis_size(new)[0]}자/{neis_size(new)[1]}바이트)")
            continue
        if (r.get(col) or "").strip() != new.strip():
            changes.append({"i": r["_i"], "text": new, "no": row_no(r), "name": name, "old_len": len(r.get(col) or ""),
                            "new_len": len(new), "code": k})
    return changes, too_long


def apply_grid(tab: Tab, kind: str, changes: list[dict]) -> bool:
    sc = SCREENS[kind]
    tab.js(f"""const i = appOf({json.dumps(sc['app'])}), d = i.lookup({json.dumps(sc['ds'])});
      {json.dumps([{'i': c['i'], 't': c['text']} for c in changes], ensure_ascii=False)}.forEach(c => d.setValue(c.i, {json.dumps(sc['col'])}, c.t));
      const g = i.lookup('grdMain'); if (g) g.redraw(); return 1;""")
    msgs = save(tab, kind)
    # 확인은 서버 값으로(다시 [조회]) — 이름(+창체 영역)으로 맞춘다
    if tab.js(f"return Boolean(appOf({json.dumps(sc['app'])}).lookup('btnSearch'));"):
        click_search(tab, kind)
    same = lambda s: (s or "").replace("\r\n", "\n").strip()  # 나이스가 줄바꿈을 CRLF 로 돌려줄 수 있음
    after = {(row_name(r), str(r.get("actScCd") if kind == "creative" else "")): same(r.get(sc["col"]))
             for r in read_grid(tab, kind)}
    ok = all(after.get((c["name"], str(c["code"] if kind == "creative" else ""))) == same(c["text"]) for c in changes)
    bad = [m for m in msgs if re.search(r"오류|실패|초과|없습니다|않습니다|불가|세션이 종료", m)]
    log(f"    저장 {'✅' if ok and not bad else '❌ 확인 필요'} {' / '.join(msgs)[:300]}")
    return ok and not bad


def cmd_text(kind: str, args, term):
    pending: list = []
    targets = text_targets(kind, Path(args.input), pending)
    roster = {s["name"]: s["no"] for s in load_roster()}
    log(f"[{SCREENS[kind]['title']}] 확인한 글 {len(targets)}개 입력 대상"
        + (f", [확인] 표시가 없어 건너뛰는 글 {len(pending)}개(번호 {', '.join(str(n) for _s, n in pending[:20])}"
           f"{' …' if len(pending) > 20 else ''}) — `python check.py review` 로 확인표를 보고 [확인] 표시" if pending else ""))
    unknown = sorted({n for (_k, n) in targets if roster and n not in roster})
    if unknown:
        log(f"  ⚠ 명단에 없는 이름 {len(unknown)}개 — 파일의 이름을 확인해 주세요")
    tab = attach(kind)
    ensure_clean(tab, kind)
    log(f"  조회 조건: {search_conditions(tab, kind)}")
    groups = [(None, None)]
    if kind == "comments":
        subs = {k for (k, _n) in targets}
        groups = [(s, s["nm"]) for s in subjects_of(tab, kind) if s["nm"] in subs and (not args.subjects or s["nm"] in args.subjects)]
    total, all_ok = 0, True
    for subj, key in groups:
        if subj:
            if not switch_subject(tab, kind, subj):
                log(f"  [건너뜀] 과목 '{subj['nm']}' 로 바꾸지 못함")
                continue
            click_search(tab, kind)
        rows = read_grid(tab, kind)
        if not rows:
            click_search(tab, kind)
            rows = read_grid(tab, kind)
        changes, too_long = diff_grid(kind, rows, targets, key if kind == "comments" else "")
        label = key or SCREENS[kind]["title"]
        matched = {row_name(r) for r in rows}
        missing = sorted({n for (k, n) in targets if (kind != "comments" or k == key) and n not in matched})
        log(f"  {label}: 학생 {len(rows)}행, 바꿀 칸 {len(changes)}개" + (f", 너무 긴 글 {too_long}" if too_long else "")
            + (f", 나이스 명단에 없는 이름 {len(missing)}명" if missing else ""))
        for c in changes:
            code = f" [{CREATIVE_CODES.get(str(c['code']), c['code'])}]" if kind == "creative" else ""
            log(f"    {c['no']}번{code}: {c['old_len']}자 → {c['new_len']}자" + (f"  | {c['text'][:60]}…" if args.show else ""))
        total += len(changes)
        if args.apply and changes:
            backup(term, f"{kind}_{label}", rows)
            all_ok &= apply_grid(tab, kind, changes)
    log(f"[{'입력' if args.apply else '미리보기'}] 바꿀 칸 {total}개" + ("" if args.apply else " — 저장하려면 --apply --confirm APPLY_NEIS")
        + ("" if all_ok else " — ❌ 일부 저장 확인 실패: 나이스 화면을 확인해 주세요"))


# ─────────────────────────── 전입생 이전 학교 학기말종합의견 가져오기 ───────────────────────────
def set_sem(tab: Tab, kind: str, sem: str):
    """조회 조건 학기 바꾸기(udcSem 안 콤보). 과목 콤보 값(osuCd)이 학기마다 다르므로 바꾼 뒤 subjects_of 를 다시 읽는다."""
    tab.js(f"""const i = appOf({json.dumps(SCREENS[kind]['app'])});
      i.lookup('udcSem').getEmbeddedAppInstance().lookup('cmbUdcAuth').selectItemByValue({json.dumps(sem)}, true); await sleep(2500); return 1;""")


def cmd_prev(args, term):
    """학기말종합의견 화면에서 전입생 이름 칸 클릭 → 팝업 els_scres10_p03(이전학교 성적조회)의 학기말종합의견을 과목마다 가져와 저장.
    2026-12-04 실측: 팝업 [가져오기]는 (학교 선택형 관리 플래그 mvinShlSlctlHrMngYn 이 비어 있으면) 체크한 줄의 글을
    '지금 조회한 과목' 칸 뒤에 붙이기만 하고 저장은 본 화면 [저장]. 그래서 과목마다 그 과목 줄 하나만 체크한다.
    이미 글이 있는 칸은 건너뜀(두 번 붙지 않게). 확인은 다시 [조회]한 서버 값으로."""
    kind = "comments"
    app = SCREENS[kind]["app"]
    tab = attach(kind)
    ensure_clean(tab, kind)
    set_sem(tab, kind, args.sem)
    no = str(args.no)
    done, skipped, failed = [], [], []
    for subj in subjects_of(tab, kind):
        if args.subjects and subj["nm"] not in args.subjects:
            continue
        if not switch_subject(tab, kind, subj):
            failed.append(f"{subj['nm']}(과목 못 바꿈)")
            continue
        click_search(tab, kind)
        st = tab.js(f"""const i = appOf({json.dumps(app)}), d = i.lookup('dsMain');
          for (let r = 0; r < d.getRowCount(); r++) if (String(d.getValue(r, 'stdntInfo')) === {json.dumps(no)})
            return {{r, sc: d.getValue(r, 'schorFlctnScCd'), len: String(d.getValue(r, 'gnrlzOpiCn') || '').trim().length,
                     sbjtCd: i.lookup('dmSearch').getValue('sbjtCd')}};
          return null;""")
        if not st:
            failed.append(f"{subj['nm']}({no}번 줄 없음)")
            continue
        if st["len"]:
            skipped.append(f"{subj['nm']}(이미 {st['len']}자)")
            continue
        if st["sc"] not in ("04", "05"):
            failed.append(f"{subj['nm']}(전입 표시 아님 {st['sc']})")
            continue
        # 팝업 열기 — 그리드 cell-click 처리기(이름 칸 cellIndex 2)를 그대로 부른다
        got = tab.js(f"""const i = appOf({json.dumps(app)}), g = i.lookup('grdMain');
          g.selectRows([{st['r']}]); await sleep(400);
          const L = g._eventListenerList['cell-click']; const f = (Array.isArray(L) ? L : [L]).map(x => (x && (x.listener || x.handler || x.callback || x.fn)) || x)[0];
          f({{control: g, cellIndex: 2, rowIndex: {st['r']}}});
          let p = null; for (let k = 0; k < 20 && !(p = appOf('edu/sw/els/scr/es/els_scres10_p03')); k++) await sleep(500);
          if (!p) return {{err: '팝업 안 뜸'}};
          const o = p.lookup('dsMvinGnrlzOpin'); for (let k = 0; k < 20 && o.getRowCount() === 0; k++) await sleep(500);
          if (p.lookup('dmSearch').getValue('mvinShlSlctlHrMngYn') === 'Y') {{ p.lookup('btnCancel').click(); return {{err: '서버 저장형 가져오기(플래그 Y) — 이 스크립트는 아직 모름'}}; }}
          let hit = -1, text = '';
          for (let k = 0; k < o.getRowCount(); k++) {{
            const mine = o.getValue(k, 'sbjtCd') === {json.dumps(st['sbjtCd'])} && String(o.getValue(k, 'sem')) === {json.dumps(args.sem)} && String(o.getValue(k, 'ayr')) === i.lookup('dmSearch').getValue('ayr');
            o.setValue(k, 'chk', mine ? '1' : '0'); if (mine) {{ hit = k; text = String(o.getValue(k, 'gnrlzOpiCn') || ''); }} }}
          if (hit < 0) {{ p.lookup('btnCancel').click(); return {{err: '이전 학교 자료에 이 과목 없음', n: o.getRowCount()}}; }}
          p.lookup('btnCall').click(); await sleep(1500); dialogs(true);
          const d = i.lookup('dsMain'); const v = String(d.getValue({st['r']}, 'gnrlzOpiCn') || '');
          d.setValue({st['r']}, 'gnrlzOpiCn', v.trim()); g.redraw();  // 가져오기가 붙이는 끝 빈칸 정리
          return {{text: text.trim(), now: v.trim()}};""")
        if not got or got.get("err"):
            failed.append(f"{subj['nm']}({(got or {}).get('err', '실패')})")
            tab.js("dialogs(true); return 1;")
            continue
        if got["now"] != got["text"]:
            failed.append(f"{subj['nm']}(가져온 글이 다름 — 저장 안 함)")
            click_search(tab, kind)  # 저장 안 한 고침 버림(우리가 만든 것)
            continue
        if not args.apply:
            log(f"  {subj['nm']}: {no}번 빈칸 ← 이전 학교 글 {len(got['text'])}자 (미리보기 — 저장 안 함)")
            click_search(tab, kind)
            done.append(subj["nm"])
            continue
        backup(term, f"prev_{subj['nm']}_{no}", {"subject": subj["nm"], "no": no, "before": "", "len": len(got["text"])})
        msgs = save(tab, kind)
        click_search(tab, kind)
        after = tab.js(f"""const d = appOf({json.dumps(app)}).lookup('dsMain');
          for (let r = 0; r < d.getRowCount(); r++) if (String(d.getValue(r, 'stdntInfo')) === {json.dumps(no)}) return String(d.getValue(r, 'gnrlzOpiCn') || '');
          return null;""")
        ok = (after or "").replace("\r\n", "\n").strip() == got["text"]
        log(f"  {subj['nm']}: {len(got['text'])}자 저장 {'✅' if ok else '❌'} {' / '.join(msgs)[:160]}")
        (done if ok else failed).append(subj["nm"])
    set_sem(tab, kind, args.back_sem)  # 화면을 원래 학기로
    log(f"[{'가져오기' if args.apply else '미리보기'}] {no}번 {args.sem}학기 — 됨 {len(done)} {done}"
        + (f", 건너뜀 {skipped}" if skipped else "") + (f", 실패 {failed}" if failed else "")
        + ("" if args.apply else " — 저장하려면 --apply --confirm APPLY_NEIS"))


REPORT_APP = "edu/sw/els/scr/es/els_scres20_m00"


def report_student(tab: Tab, no: str) -> list[dict]:
    """교과학습발달상황: [조회] → 학생 목록에서 번호 칸(cellIndex 1) 클릭 처리기 → 그 학생의 학년별 과목 글(dsGnrlzOpinListByYear)."""
    return tab.js(f"""const i = appOf({json.dumps(REPORT_APP)}); const s = i.lookup('dsStdnt');
      if (s.getRowCount() === 0) {{ i.lookup('btnSearch').click(); await sleep(3500); dialogs(true); }}
      let r = -1; for (let k = 0; k < s.getRowCount(); k++) if (String(s.getValue(k, 'stdntCn')) === {json.dumps(no)}) r = k;
      if (r < 0) return null;
      const g = i.lookup('grdStdnt'); g.selectRows([r]); await sleep(300);
      const L = g._eventListenerList['cell-click']; const f = (Array.isArray(L) ? L : [L]).map(x => (x && (x.listener || x.handler || x.callback || x.fn)) || x)[0];
      f({{control: g, cellIndex: 1, rowIndex: r}}); await sleep(3500); dialogs(true);
      if (String(i.lookup('dmSearch').getValue('stdntCn')) !== {json.dumps(no)}) return null;
      return rowsOf(i.lookup('dsGnrlzOpinListByYear'), ['ayr','sem','grd','sbjtCd','sbjtNm','unyCurrRelmSn','gnrlzOpiCn']);""")


def cmd_prev_report(args, term):
    """교과학습발달상황 화면 → 학생 클릭 → [이전학교성적](팝업 els_scres20_p07) → 올해 학년 과목 줄만 체크 → [가져오기] → [저장].
    2026-12-04 실측: 가져오기는 체크한 과목 글을 같은 과목(sbjtCd·unyCurrRelmSn) 줄 뒤에 붙이기만 함('교과별기록' 탭에서만).
    빈 줄에만 넣는다. 학기말종합의견을 모두 넣은 뒤 {일괄저장}을 하면 이 화면이 1·2학기 글로 다시 만들어진다."""
    no = str(args.no)
    tab = open_own_tab()
    if REPORT_APP not in running_apps(tab):
        raise SystemExit("교과학습발달상황 화면이 없습니다 — python neis_grading.py open report")
    before = report_student(tab, no)
    if before is None:
        raise SystemExit(f"{no}번 학생을 찾지 못했습니다")
    filled = [r["sbjtNm"] for r in before if (r.get("gnrlzOpiCn") or "").strip()]
    if filled:
        raise SystemExit(f"{no}번에 이미 글이 있는 과목이 있어 멈춥니다(두 번 붙지 않게): {filled}")
    got = tab.js(f"""const i = appOf({json.dumps(REPORT_APP)});
      if (i.lookup('tab1').getSelectedTabItem().id !== 1) i.lookup('tab1').setSelectedTabItem(i.lookup('tab1').getTabItems()[0]);
      i.lookup('btnBfrScr').click();
      let p = null; for (let k = 0; k < 20 && !(p = appOf('edu/sw/els/scr/es/els_scres20_p07')); k++) await sleep(500);
      if (!p) return {{err: '팝업 안 뜸'}};
      const o = p.lookup('dsMvinGnrlzOpin'); for (let k = 0; k < 20 && o.getRowCount() === 0; k++) await sleep(500);
      if (p.lookup('dmSearch').getValue('mvinShlSlctlHrMngYn') === 'Y') {{ p.lookup('btnCancel').click(); return {{err: '서버 저장형 가져오기(플래그 Y) — 아직 모름'}}; }}
      const ayr = i.lookup('dmSearch').getValue('ayr'), g = p.lookup('grdMvinGnrlzOpinByYear'), want = {{}};
      for (let k = 0; k < o.getRowCount(); k++) {{
        const mine = String(o.getValue(k, 'ayr')) === String(ayr) && o.getValue(k, 'mvinSbjtCode') !== 'NONE';
        g.setCheckRowIndex(k, mine); if (mine) want[o.getValue(k, 'sbjtCd')] = String(o.getValue(k, 'gnrlzOpiCn') || ''); }}
      if (!Object.keys(want).length) {{ p.lookup('btnCancel').click(); return {{err: '올해 이전 학교 자료 없음'}}; }}
      p.lookup('btnCall').click(); await sleep(1500); const msgs = dialogs(false);
      const R = i.lookup('dsGnrlzOpinListByYear'), now = {{}};
      for (let k = 0; k < R.getRowCount(); k++) if (String(R.getValue(k, 'ayr')) === String(ayr)) now[R.getValue(k, 'sbjtCd')] = {{nm: R.getValue(k, 'sbjtNm'), t: String(R.getValue(k, 'gnrlzOpiCn') || '')}};
      return {{want, now, msgs, still: Boolean(appOf('edu/sw/els/scr/es/els_scres20_p07'))}};""")
    if not got or got.get("err"):
        raise SystemExit(f"가져오기 실패: {(got or {}).get('err')} {got}")
    ok, bad = [], []
    for cd, text in got["want"].items():
        n = got["now"].get(cd)
        (ok if n and n["t"].strip() == text.strip() else bad).append(n["nm"] if n else cd)
    log(f"  가져온 과목 {len(ok)}개 {ok}" + (f", 안 맞음 {bad}" if bad else "") + (f", 알림 {got['msgs']}" if got["msgs"] else ""))
    if bad or got.get("still") or not args.apply:
        report_student(tab, no)  # 저장 안 한 고침 버리기(다시 불러옴)
        log("[미리보기] 저장 안 함" + (" — 저장하려면 --apply --confirm APPLY_NEIS" if not bad else " — 안 맞는 과목이 있어 멈춤"))
        return
    backup(term, f"prev_report_{no}", before)
    msgs = save(tab, "report", app_id=REPORT_APP, ds_id="dsGnrlzOpinListByYear")
    after = report_student(tab, no) or []
    same = {r["sbjtCd"]: (r.get("gnrlzOpiCn") or "").replace("\r\n", "\n").strip() for r in after}
    good = all(same.get(cd) == t.strip() for cd, t in got["want"].items())
    log(f"  저장 {'✅' if good else '❌ 확인 필요'} {' / '.join(msgs)[:200]}")


BULK_APP = "edu/sw/els/scr/es/els_scres20_p05"
BULK_DS = "dsCurrLrnDevSittnByStu"
# 닫힌 팝업의 껍데기가 apps() 에 남아 lookup 이 undefined 를 줌(2026-12-18) → 단추가 살아 있는 인스턴스만
BULK_JS = f"const bulkApp = () => apps().filter(a => a.app && a.app.id === {json.dumps(BULK_APP)} && a.lookup('rdb1')).pop();\n"


def bulk_popup(tab: Tab) -> int:
    """교과학습발달상황 {일괄저장} 팝업(p05)을 열고 '학생별'로 [조회]. 줄 수를 돌려준다."""
    if REPORT_APP not in running_apps(tab):
        tab.js(BULK_JS + f"const idx = apps().find(a => a.app && /Index/.test(a.app.id)); idx.callAppMethod('doOpenMenuToMdi', [{json.dumps(MENU_SUBJECT_REPORT)}]); return 1;")
        for _ in range(30):
            time.sleep(1)
            if REPORT_APP in running_apps(tab):
                break
        else:
            raise SystemExit("교과학습발달상황 화면이 열리지 않았습니다 — python neis_grading.py open report")
        time.sleep(2)
    return tab.js(BULK_JS + f"""dialogs(true); const i = appOf({json.dumps(REPORT_APP)});
      let p = bulkApp();
      if (!p) {{ i.lookup('btnSearch').click(); await sleep(3500); dialogs(true);   // 먼저 [조회] — 안 하면 '작업 중 변경사항이 있습니다' 알림
        i.lookup('btnSaveAll').click(); for (let k = 0; k < 20 && !(p = bulkApp()); k++) await sleep(500); }}
      if (!p) return -1;
      const r = p.lookup('rdb1'); if (String(r.getSelectedIndices()) !== '0') {{ r.selectItem(0); await sleep(800); }}
      const d = p.lookup({json.dumps(BULK_DS)});
      if (d.isModified() || p.lookup('cbx1').checked || p.lookup('cbx2').checked) return -2;
      p.lookup('btn11').click(); for (let k = 0; k < 20; k++) {{ await sleep(500); if (d.getRowCount()) break; }}
      await sleep(800); dialogs(true); return d.getRowCount();""")


def bulk_rows(tab: Tab) -> list[dict]:
    return tab.js(BULK_JS + f"""const d = bulkApp().lookup({json.dumps(BULK_DS)});
      return rowsOf(d, ['stdntCd','sbjtNm','sbjtCd','gnrlzOpiCn1','gnrlzOpiCn2','gnrlzOpiCn']);""")


def bulk_plan(rows: list[dict], newline: bool = False) -> dict:
    """일괄저장 뒤 있어야 할 글을 줄마다 정한다(화면을 안 만지는 순수 함수).
    want: 줄 → 글, add: 2학기 글을 새로 붙일 줄, rebreak: 이미 붙은 글의 사이만 줄바꿈으로 바꿀 줄,
    merged: 이미 2학기 글이 있는 줄, twice: 2학기 글이 두 번 이상 든 줄, odd: 모양이 달라 줄바꿈으로 못 바꾸는 줄."""
    s = lambda v: str(v or "").replace("\r\n", "\n").strip()
    out = {"want": {}, "add": [], "rebreak": [], "merged": [], "twice": [], "odd": []}
    for i, r in enumerate(rows):
        now, first, second = s(r["gnrlzOpiCn"]), s(r["gnrlzOpiCn1"]), s(r["gnrlzOpiCn2"])
        out["want"][i] = now
        if not second:
            continue
        if second not in now:
            out["add"].append(i)
            out["want"][i] = f"{now}{chr(10) if newline else ' '}{second}".strip()
            continue
        out["merged"].append(i)
        if now.count(second) > (first.count(second) if first else 0) + 1:
            out["twice"].append(i)
        elif newline and first and now != f"{first}\n{second}":
            # 사이가 빈칸뿐인 '1학기 + 2학기'만 바꾼다. 학생부에서 따로 고친 글은 건드리지 않는다
            if now.startswith(first) and now.endswith(second) and not now[len(first):len(now) - len(second)].strip():
                out["rebreak"].append(i)
                out["want"][i] = f"{first}\n{second}"
            else:
                out["odd"].append(i)
    return out


def cmd_bulk(args, term):
    """[교과학습발달상황] {일괄저장} — 학생별 '2학기'만 체크(1학기는 1학기 말에 이미 일괄저장해 둠, 12-16 실측).
    체크하면 줄마다 지금 학생부 글 뒤에 ' ' + 2학기 글을 붙인다(2학기 글이 없는 줄도 빈칸이 붙어 → 원래대로 되돌림).
    [일괄저장]은 학생별 모드에서 글이 있는 모든 줄을 다시 쓴다. 이미 2학기 글이 들어간 줄이 있으면 체크는 겹치므로
    아직 안 붙은 줄만 같은 모양으로 직접 넣는다(늦게 들어온 전담 평어 등 — 다시 돌려도 겹치지 않음).
    --newline: 두 학기 글 사이를 줄바꿈으로. 이미 빈칸으로 붙은 줄도 사이만 바꾼다(체크 없이 글을 직접 넣어 겹치지 않음, 12-24 171줄 실측)."""
    tab = open_own_tab()
    n = bulk_popup(tab)
    if n == -1:
        raise SystemExit("{일괄저장} 팝업이 뜨지 않았습니다")
    if n == -2:
        raise SystemExit("팝업에 저장 안 한 고침·체크가 있습니다 — 팝업을 [닫기] 한 뒤 다시")
    before = bulk_rows(tab)
    s = lambda v: str(v or "").replace("\r\n", "\n").strip()
    plan_ = bulk_plan(before, args.newline)
    want, merged = plan_["want"], plan_["merged"]
    todo = sorted(plan_["add"] + plan_["rebreak"])
    names = lambda idx: ", ".join(f"{before[i]['sbjtNm']} {before[i]['stdntCd']}번" for i in idx)
    by_subj: dict = {}
    for r in before:
        e = by_subj.setdefault(r["sbjtNm"], [0, 0])
        e[0] += 1
        e[1] += bool(s(r["gnrlzOpiCn2"]))
    log(f"[일괄저장] 학생별 {len(before)}줄 — 2학기 글: " + ", ".join(f"{k} {v[1]}/{v[0]}" for k, v in by_subj.items()))
    empty2 = [f"{r['sbjtNm']} {r['stdntCd']}번" for r in before if not s(r["gnrlzOpiCn2"])]
    if empty2:
        log(f"  2학기 글 없음(1학기 글 그대로 둠): {', '.join(empty2)}")
    if plan_["twice"]:
        log(f"  ⚠ 2학기 글이 두 번 든 줄(그대로 둠 — 화면에서 고쳐 주세요): {names(plan_['twice'])}")
    if plan_["odd"]:
        log(f"  ⚠ '1학기 글 + 2학기 글' 모양이 아니라 줄바꿈으로 못 바꾼 줄(그대로 둠): {names(plan_['odd'])}")
    if args.newline:
        log(f"  줄바꿈으로 잇기: 새로 붙일 줄 {len(plan_['add'])}개, 사이만 바꿀 줄 {len(plan_['rebreak'])}개")
    if merged or args.newline:
        # 이미 붙은 줄이 있으면 '2학기' 전체 체크는 겹친다 → 고칠 줄만 직접 넣는다(2026-12-18 영어 1줄)
        if merged and not args.newline:
            log(f"  이미 2학기 글이 붙은 줄 {len(merged)}개는 그대로 — 안 붙은 줄만: {names(todo) or '없음'}")
        if not todo:
            tab.js(BULK_JS + "bulkApp().lookup('btnCancel').click(); return 1;")
            log("[끝] 고칠 줄 없음 — 팝업 닫음")
            return
        js = f"""const p = bulkApp(), d = p.lookup({json.dumps(BULK_DS)});
          const W ={json.dumps({str(i): want[i] for i in todo}, ensure_ascii=False)};
          Object.keys(W).forEach(k => d.setValue(Number(k), 'gnrlzOpiCn', W[k])); p.lookup('grdCurrLrnDevSittnByStu').redraw();"""
    else:
        js = f"""const p = bulkApp(), d = p.lookup({json.dumps(BULK_DS)});
          p.lookup('cbx2').checked = true; await sleep(1500);
          const keep = {json.dumps([i for i, r in enumerate(before) if not s(r['gnrlzOpiCn2'])])};
          keep.forEach(r => d.revertRow(r)); p.lookup('grdCurrLrnDevSittnByStu').redraw();"""
    got = tab.js(BULK_JS + js + """
      const out = []; for (let r = 0; r < d.getRowCount(); r++) out.push(String(d.getValue(r, 'gnrlzOpiCn') || ''));
      return {out, msgs: dialogs(false)};""")
    bad = [i for i, t in enumerate(got["out"]) if s(t) != want[i]]
    sizes = [neis_size(t) for t in got["out"]]
    big = max(sizes, key=lambda x: x[1]) if sizes else (0, 0)
    log(f"  넣은 뒤: 바뀌는 줄 {sum(1 for i, r in enumerate(before) if want[i] != s(r['gnrlzOpiCn']))}개, "
        f"가장 긴 글 {big[0]}자/{big[1]}바이트, 예상과 다른 줄 {len(bad)}개" + (f", 알림 {got['msgs']}" if got["msgs"] else ""))

    def undo():
        tab.js(BULK_JS + f"""const p = bulkApp(); if (!p) return 1; p.lookup('cbx2').checked = false; await sleep(1500);
          const d = p.lookup({json.dumps(BULK_DS)}); for (let r = 0; r < d.getRowCount(); r++) d.revertRow(r);
          dialogs(true); p.lookup('btnCancel').click(); await sleep(800); dialogs(true); return 1;""")
    if bad or not args.apply:
        undo()
        log("[미리보기] 저장 안 함 — 팝업 닫음" + (" (예상과 다른 줄이 있어 멈춤)" if bad else " — 저장하려면 --apply --confirm APPLY_NEIS"))
        return
    backup(term, "bulk_before", before)
    msgs = save(tab, "report", button="btnSubmit", wait=40, app_id=BULK_APP, ds_id=BULK_DS)
    tab.js(BULK_JS + f"""const p = bulkApp(); if (p) {{ p.lookup('cbx2').checked = false; await sleep(1000);
      const d = p.lookup({json.dumps(BULK_DS)}); for (let r = 0; r < d.getRowCount(); r++) d.revertRow(r); p.lookup('btnCancel').click(); await sleep(800); }} dialogs(true); return 1;""")
    if bulk_popup(tab) < 0:
        raise SystemExit("저장 뒤 팝업을 다시 열지 못했습니다 — 화면에서 확인해 주세요")
    after = bulk_rows(tab)
    tab.js(BULK_JS + f"bulkApp().lookup('btnCancel').click(); await sleep(800); dialogs(true); return 1;")
    key = lambda r: (str(r["stdntCd"]), r["sbjtCd"])
    want_k = {key(before[i]): t for i, t in want.items()}
    wrong = [f"{r['sbjtNm']} {r['stdntCd']}번" for r in after if s(r["gnrlzOpiCn"]) != want_k.get(key(r))]
    backup(term, "bulk_after", after)
    log(f"  저장 {'✅' if not wrong and len(after) == len(before) else '❌ 확인 필요'} {len(after)}줄, 다른 줄 {len(wrong)}개 {wrong[:10]} / {' / '.join(msgs)[:200]}")


def cmd_read(args, term):
    kind = args.kind
    tab = attach(kind)
    log(f"[읽기] {SCREENS[kind]['title']} — 조회 조건: {search_conditions(tab, kind)}")
    if kind == "levels":
        ensure_clean(tab, kind)
        data = read_levels(tab, args.subjects)
        p = backup(term, "read_levels", data)
        log(f"[완료] {len(data)}칸 → {p}")
        return
    col = SCREENS[kind]["col"]
    L = [f"# 나이스에서 읽은 {SCREENS[kind]['title']} ({datetime.now():%Y-%m-%d %H:%M})", ""]
    data = {}
    if kind == "comments":
        ensure_clean(tab, kind)
        for s in subjects_of(tab, kind):
            if args.subjects and s["nm"] not in args.subjects:
                continue
            if switch_subject(tab, kind, s):
                click_search(tab, kind)
                data[s["nm"]] = read_grid(tab, kind)
    else:
        data[""] = read_grid(tab, kind)
        if not data[""]:  # 메뉴로 막 연 화면은 [조회] 전이라 비어 있다(2026-12-03 행발) — 조회는 읽기만
            ensure_clean(tab, kind)
            click_search(tab, kind)
            data[""] = read_grid(tab, kind)
    for key, rows in data.items():
        if kind == "creative":
            for code, title in CREATIVE_CODES.items():
                L += [f"## {title}", ""] + [f"**{row_no(r)}. {row_name(r)}**\n{(r.get(col) or '').strip()}\n" for r in rows if str(r.get('actScCd')) == code]
        else:
            L += [f"## {key or SCREENS[kind]['title']}", ""] + [f"**{row_no(r)}. {row_name(r)}**\n{(r.get(col) or '').strip()}\n" for r in rows]
    p = backup(term, f"read_{kind}", data)
    md = p.with_suffix(".md")
    md.write_text("\n".join(L), encoding="utf-8")
    log(f"[완료] {sum(map(len, data.values()))}행 → {md}  (이 md 를 고쳐 그대로 --in 으로 다시 넣을 수 있음)")


# ─────────────────────────── 출결 (성적처리 전에 먼저 — 교사 2026-12-07) ───────────────────────────
# 결석신고서·교외체험학습이 '완결'되어도 나이스 일일출결에 저절로 들어가지 않는다(2026-2: 2학기 신청서 40건, 일일출결 표시 1일).
# 학생부 출결상황·생활통지표·종합일람표가 일일출결과 월 마감에서 나오므로 성적처리보다 먼저 맞춘다.
ATT_APP, ATT_MENU = "edu/sw/els/srg/aa/els_srgaa01_m02", "AMELS40057"  # [학적]-[출결관리]-[출결관리] 안의 일일출결관리
ATT_REQS = [("결석신고서", "AMEDS40531", "edu/sa/eds/eaa/ae/eds_eaaae03_m01", "abe"),
            ("교외체험학습", "AMEDS40501", "edu/sa/eds/eaa/ae/eds_eaaae01_m01", "experLrn"),
            ("지각조퇴결과신고서", "AMEDS40562", "edu/sa/eds/eaa/ae/eds_eaaae06_m01", "")]
# 나이스 위쪽 탭 이름(닫을 때). 신청서 화면(eds)을 연 뒤에는 이미 열린 출결관리 화면 [조회]가
# '자료권한이 존재하지 않습니다'로 막힌다(2026-12-07) → 신청서 화면은 읽고 바로 닫고, 출결관리는 닫았다가 새로 연다.
ATT_TAB_TITLES = {ATT_APP: "출결관리", "edu/sa/eds/eaa/ae/eds_eaaae03_m01": "결석신고서관리",
                  "edu/sa/eds/eaa/ae/eds_eaaae01_m01": "교외체험학습신청서관리", "edu/sa/eds/eaa/ae/eds_eaaae06_m01": "지각·조퇴·결과신고서관리"}
# 일일출결 [연속입력(결석)] 라디오 rdbAllChk 값과 화면 기호
ATT_CODE = {"질병결석": ("01", "♡"), "미인정결석": ("02", "♥"), "기타결석": ("03", "▲"), "인정결석": ("04", "△"), "출석인정결석": ("04", "△")}


def open_menu(tab: Tab, menu: str, app: str):
    if app in running_apps(tab):
        return
    tab.js(f"const idx = apps().find(a => a.app && /Index/.test(a.app.id)); idx.callAppMethod('doOpenMenuToMdi', [{json.dumps(menu)}]); return 1;")
    for _ in range(30):
        time.sleep(1)
        if app in running_apps(tab):
            time.sleep(2.5)
            tab.js("dialogs(true); return 1;")
            return
    raise SystemExit(f"화면이 열리지 않았습니다({app}).")


def close_menu(tab: Tab, app: str):
    """전용 탭 안의 나이스 화면 탭 하나를 닫는다(저장 안 한 고침이 없는 조회 화면만 부른다)."""
    title = ATT_TAB_TITLES[app]
    tab.js(f"""dialogs(true, true); const idx = apps().find(a => a.app && /Index/.test(a.app.id)); const mdi = idx.lookup('mdiCn');
      const it = mdi.getTabItems().find(t => String(t.text).trim() === {json.dumps(title)}); if (it) {{ mdi.removeTabItem(it); await sleep(1200); }} return 1;""")


def reopen_att(tab: Tab):
    close_menu(tab, ATT_APP)
    open_menu(tab, ATT_MENU, ATT_APP)


def att_month(tab: Tab, month: int) -> dict:
    """그 달을 골라 [조회]만 누르고 학생별 날짜 표시·수업일·마감 상태를 읽는다."""
    return tab.js(f"""const i = appOf({json.dumps(ATT_APP)}); const c = i.lookup('cmbMm');
      c.selectItemByValue({json.dumps(f'{month:02d}')}, true); await sleep(500);
      // 앞 달 자료가 남아 있으면 그것을 읽게 된다(2026-12-07) — 비우고, 부제목이 그 달이 될 때까지 기다린다
      // (부제목 칸 값을 직접 지우면 바인딩이 끊겨 다시 안 채워진다 — 데이터셋과 마감 여부 값만 비운다)
      i.lookup('dsSelectMonthAtted').clear(); i.lookup('dmFinInfo').setValue('atteFinYn', '');
      i.lookup('btnSelect').click();
      let okm = false;
      for (let k = 0; k < 60; k++) {{ await sleep(300); if (i.lookup('dsSelectMonthAtted').getRowCount() > 0 && i.lookup('dmFinInfo').getValue('atteFinYn')) {{ okm = true; break; }}
        const al = dialogs(false).filter(m => m.split(':').slice(1).join(':').trim()); if (al.length) {{ dialogs(true); throw new Error('출결 {month}월 조회 알림: ' + al.join(' / ')); }} }}
      if (!okm) throw new Error('출결 {month}월 조회가 끝나지 않음');
      await sleep(1000); dialogs(true);
      const d = i.lookup('dmFinInfo');
      return {{sel: c.value, mon: rowsOf(i.lookup('dsSelectMonthAtted')).map(r => {{ const o = {{no: r.chgClsNo, tot: r.totsubilsu, magam: r.magamIlsu, d: {{}}}};
                 for (let k = 1; k <= 31; k++) {{ const v = String(r['chulgyul' + k] || '').trim(); if (v) o.d[k] = v; }} return o; }}),
               ev: rowsOf(i.lookup('dsSelectmonthEventd')).map(e => [e.shfYmd, e.ddcDdScCd]),
               fin: {{atteFinYn: d.getValue('atteFinYn'), d18state: d.getValue('d18state'), sub: d.getValue('subTitTxt')}}}};""")


def att_requests(tab: Tab, start: str, end: str) -> list[dict]:
    """신청서 목록([조회]만). 이름·사유·보호자 칸은 읽지 않는다."""
    out = []
    for title, menu, app, key in ATT_REQS:
        open_menu(tab, menu, app)
        rows = tab.js(f"""const i = appOf({json.dumps(app)}); const ks = kids(i.getContainer());
          const ds = ks.filter(c => c.type === 'dateinput'); if (ds.length >= 2) {{ ds[0].value = {json.dumps(start)}; ds[1].value = {json.dumps(end)}; }}
          ks.find(c => c.type === 'button' && /^조회$/.test(String(c.value || c.text || '').trim())).click(); await sleep(4500); dialogs(true);
          const d = (i.getAllDataControls() || []).filter(x => x.getRowCount && /^dsStdntList/.test(x.id))[0]; if (!d) return [];
          const keep = ['clsNo','eduActPrcsStsNm','atrzStsNm','abeDclrScNm','experLrnScNm','abeBgngDt','abeEndDt','experLrnBgngDt','experLrnEndDt'];
          const extra = colsOf(d).filter(c => /ScNm$|BgngDt$|EndDt$|Ymd$/.test(c) && !keep.includes(c));
          return rowsOf(d, keep.concat(extra));""") or []
        close_menu(tab, app)
        for r in rows:
            b = next((r[k] for k in r if k.endswith(("BgngDt", "BgngYmd")) and r[k]), "")
            e = next((r[k] for k in r if k.endswith(("EndDt", "EndYmd")) and r[k]), b)
            typ = r.get("abeDclrScNm") or r.get("experLrnScNm") or next((r[k] for k in r if k.endswith("ScNm") and r[k]), "")
            if not b or str(b)[:8] < start or str(b)[:8] > end:
                continue
            out.append({"form": title, "no": int(r.get("clsNo") or 0), "type": typ, "begin": str(b)[:8], "end": str(e)[:8],
                        "proc": r.get("eduActPrcsStsNm", ""), "atrz": r.get("atrzStsNm", ""), "whole_day": bool(key)})
    return out


def att_compare(months: dict, reqs: list[dict], upto: str, include_pending: bool):
    from datetime import date, timedelta
    school, grid = set(), {}
    for (y, m), r in months.items():
        off = {int(d) for d, sc in r["ev"] if sc != "0"}  # 0 = 개학식 같은 수업하는 행사
        d = date(y, m, 1)
        while d.month == m:
            if d.weekday() != 6 and d.day not in off:
                school.add(d)
            d += timedelta(1)
        for s in r["mon"]:
            for k, v in s["d"].items():
                grid[(int(s["no"]), date(y, m, int(k)))] = v
    ymd = lambda s: date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    lim = ymd(upto)
    rows, todo, want = [], [], set()
    for q in sorted(reqs, key=lambda q: (q["no"], q["begin"])):
        code, sym = ATT_CODE.get(q["type"], ("04", "△")) if q["form"] != "결석신고서" else ATT_CODE.get(q["type"], ("", "?"))
        days = [ymd(q["begin"]) + timedelta(n) for n in range((ymd(q["end"]) - ymd(q["begin"])).days + 1)]
        days = [d for d in days if d in school]
        have = [grid.get((q["no"], d), "") for d in days]
        ok_atrz = q["atrz"] == "완결" or (include_pending and "반려" not in q["atrz"] and "취소" not in q["proc"])
        state = []
        for d, h in zip(days, have):
            want.add((q["no"], d))
            if h == sym:
                continue
            if not q["whole_day"] or not code:
                state.append("직접 확인")
            elif h:
                state.append(f"{d.month}/{d.day} 다른 표시 {h}")
            elif d > lim:
                state.append(f"{d.month}/{d.day} 아직(오늘 뒤)")
            elif not ok_atrz:
                state.append(f"{d.month}/{d.day} 결재 {q['atrz']}")
            else:
                todo.append({"no": q["no"], "date": d.isoformat(), "code": code, "sym": sym})
                state.append(f"{d.month}/{d.day} 넣을 것")
        rows.append({**q, "days": [d.isoformat() for d in days], "have": have, "sym": sym, "state": state})
    extra = [(no, d.isoformat(), v) for (no, d), v in grid.items() if (no, d) not in want]
    return rows, todo, extra


def att_report(term, months, rows, todo, extra) -> Path:
    L = [f"# {term_label(term)} 출결 대조 — 신청서 vs 나이스 일일출결 ({datetime.now():%Y-%m-%d %H:%M})", "",
         "> `python neis_grading.py attendance` 가 만든 표(읽기만). 번호만 적는다. ♡ 질병 ♥ 미인정 ▲ 기타 △ 출석인정(결석)", "",
         "## 월별 상태", "", "| 월 | 수업일 | 마감일수 | 월 마감 | 표시 있는 칸 |", "|---|---|---|---|---|"]
    for (y, m), r in sorted(months.items()):
        first = r["mon"][0] if r["mon"] else {}
        L.append(f"| {y}.{m:02d} | {first.get('tot', '-')} | {first.get('magam', '-')} | {'✅' if r['fin'].get('atteFinYn') == 'Y' else '❌'} | "
                 f"{sum(len(s['d']) for s in r['mon'])} |")
    L += ["", "## 신청서별", "", "| 번호 | 신청 | 종류 | 기간 | 결재 | 수업일 | 나이스 | 남은 것 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ds = ", ".join(f"{int(d[5:7])}/{int(d[8:])}" for d in r["days"])
        L.append(f"| {r['no']} | {r['form'][:2]} | {r['type']} | {r['begin'][4:6]}/{r['begin'][6:]}~{r['end'][4:6]}/{r['end'][6:]} | {r['atrz']} | "
                 f"{len(r['days'])}일 ({ds}) | {' '.join(h or '·' for h in r['have']) or '-'} | {'✅' if not r['state'] else '; '.join(r['state'])} |")
    L += ["", f"- **넣을 날: {len(todo)}일** (`attendance --apply` 가 빈 칸에만 넣음)",
          f"- 신청서 없이 나이스에만 있는 표시: {len(extra)}칸 " + ", ".join(f"{n}번 {d[5:]} {v}" for n, d, v in extra),
          "- 지각·조퇴·결과(교시 단위)와 신청서 없는 결석은 선생님이 화면에서. 넣은 뒤 {비고등록}(사유), 지난 달까지 {마감}."]
    p = work_dir(term) / "출결_대조.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


def att_months(term: str, upto: str) -> list[tuple[int, int]]:
    from common import term_range
    s, e = term_range(term)
    y, m = int(s[:4]), int(s[5:7])
    out = []
    while f"{y}{m:02d}" <= min(e.replace("-", "")[:6], upto[:6]):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def att_put(tab: Tab, month: int, items: list[dict]) -> list[str]:
    """[연속입력(결석)] 모드에서 날짜 칸을 누르면 바로 저장되고, 다시 누르면 지워진다(화면 안내).
    그래서 칸이 비어 있을 때만 그 칸의 클릭 처리기를 부르고, 화면이 다시 조회한 값으로 확인한다."""
    logs = []
    att_month(tab, month)
    tab.js(f"""const i = appOf({json.dumps(ATT_APP)}); i.lookup('rdbAtteScCd').value = '99'; await sleep(800); dialogs(true, true); return 1;""")
    try:
        for it in items:
            day = int(it["date"][8:])
            r = tab.js(f"""const i = appOf({json.dumps(ATT_APP)}); const ds = i.lookup('dsSelectMonthAtted'); const g = i.lookup('grd2');
              let row = -1; for (let k = 0; k < ds.getRowCount(); k++) if (String(ds.getValue(k, 'chgClsNo')) === {json.dumps(str(it['no']))}) row = k;
              if (row < 0) return 'no-row';
              const before = String(ds.getValue(row, 'chulgyul{day}') || '').trim(); if (before) return 'filled:' + before;
              i.lookup('rdbAllChk').value = {json.dumps(it['code'])};
              const h = g._eventListenerList['cell-click'][0]; (h.listener || h)({{control: g, rowIndex: row, cellIndex: {day + 2}}});
              // 저장 뒤 알림(완료·안내)은 닫고 계속 본다 — 판단은 다시 조회된 칸 기호로만
              const seen = [];
              for (let k = 0; k < 40; k++) {{ await sleep(400); const msg = dialogs(false).filter(m => m.split(':').slice(1).join(':').trim());
                 if (msg.length) {{ seen.push(...msg); dialogs(true); }}
                 let now = ''; for (let j = 0; j < ds.getRowCount(); j++) if (String(ds.getValue(j, 'chgClsNo')) === {json.dumps(str(it['no']))}) now = String(ds.getValue(j, 'chulgyul{day}') || '').trim();
                 if (now) {{ await sleep(600); dialogs(true); return 'now:' + now + (seen.length ? ' | ' + seen.join(' / ') : ''); }} }}
              return 'timeout' + (seen.length ? ' | ' + seen.join(' / ') : '');""")
            ok = str(r).split(" | ")[0] == f"now:{it['sym']}"
            logs.append(f"  {'✅' if ok else '❌'} {it['no']}번 {it['date'][5:]} {it['sym']} — {r}")
            log(logs[-1])
            if not ok and not str(r).startswith("filled"):
                break  # 예상 밖이면 멈춘다(토글 화면이라 계속 누르지 않음)
    finally:
        tab.js(f"""const i = appOf({json.dumps(ATT_APP)}); i.lookup('rdbAtteScCd').value = '00'; await sleep(500); dialogs(true, true); return 1;""")
    return logs


def cmd_attendance(args, term):
    from datetime import date
    upto = (args.upto or date.today().isoformat()).replace("-", "")
    tab = open_own_tab()
    for a in ATT_TAB_TITLES:
        if a != ATT_APP:
            close_menu(tab, a)
    reopen_att(tab)
    ms = att_months(term, upto)
    months = {(y, m): att_month(tab, m) for y, m in ms}
    reqs = att_requests(tab, f"{ms[0][0]}{ms[0][1]:02d}01", f"{ms[-1][0]}{ms[-1][1]:02d}31")
    rows, todo, extra = att_compare(months, reqs, upto, args.include_pending)
    backup(term, "read_attendance", {"months": {f"{y}-{m:02d}": v for (y, m), v in months.items()}, "requests": reqs, "todo": todo})
    p = att_report(term, months, rows, todo, extra)
    log(f"[출결] 월 마감 {sum(v['fin'].get('atteFinYn') == 'Y' for v in months.values())}/{len(months)}달, 신청서 {len(reqs)}건, "
        f"넣을 날 {len(todo)}일, 신청서 없는 표시 {len(extra)}칸 → {p}")
    if not args.apply or not todo:
        if todo:
            log("  넣으려면(교사 확인 뒤): python neis_grading.py attendance --apply --confirm APPLY_NEIS")
        return
    reopen_att(tab)
    by_month = defaultdict(list)
    for t in todo:
        by_month[int(t["date"][5:7])].append(t)
    logs = []
    for m, items in by_month.items():
        if months[next(k for k in months if k[1] == m)]["fin"].get("atteFinYn") == "Y":
            log(f"  {m}월은 마감됨 — 건너뜀(마감 취소는 선생님)")
            continue
        logs += att_put(tab, m, items)
    months = {(y, m): att_month(tab, m) for y, m in ms}
    rows, todo2, extra = att_compare(months, reqs, upto, args.include_pending)
    p = att_report(term, months, rows, todo2, extra)
    log(f"[다시 조회] 넣을 날 {len(todo)} → {len(todo2)}일 남음 → {p}")


def cmd_status(args, term):
    pages = neis_pages()
    log(f"[나이스 탭] {len(pages)}개")
    mine = own_tab_id()
    for t in pages:
        try:
            tab = Tab(t, probe=8)
        except Exception:
            log(f"  탭 {t['id'][:8]} — 응답 없음(알림창에 막혔거나 바쁨, 건드리지 않음)")
            continue
        ids = running_apps(tab)
        open_ = [k for k, v in SCREENS.items() if v["app"] in ids]
        log(f"  탭 {t['id'][:8]}{' (전용)' if t['id'] == mine else ''} — 성적 화면: {', '.join(SCREENS[k]['title'] for k in open_) or '없음'}")
        for k in open_:
            log(f"     · {SCREENS[k]['title']} 조회 조건: {search_conditions(tab, k)}")
        tab.close()
    log("\n[메뉴 경로]")
    for v in SCREENS.values():
        log(f"  {v['title']}: {v['menu']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--term")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    o = sub.add_parser("open", help="전용 나이스 탭에 성적 화면 열기(읽기·저장 없음)")
    o.add_argument("kind", choices=list(SCREENS) + ["report"])
    p = sub.add_parser("items")
    p.add_argument("--subjects", nargs="*")
    p = sub.add_parser("read")
    p.add_argument("kind", choices=list(SCREENS))
    p.add_argument("--subjects", nargs="*")
    for name in ("levels", "comments", "behavior", "creative"):
        p = sub.add_parser(name)
        p.add_argument("--in", dest="input", required=True, type=Path)
        p.add_argument("--subjects", nargs="*")
        p.add_argument("--show", action="store_true", help="미리보기에 글 앞부분도 보이기")
        if name == "levels":
            p.add_argument("--include-inferred", action="store_true", help="(추정) 칸도 넣기(기본은 건너뜀)")
        p.add_argument("--apply", action="store_true", help="실제로 저장")
        p.add_argument("--confirm", default="")
    p = sub.add_parser("prev", help="전입생 이전 학교 학기말종합의견 가져오기(학기말종합의견 화면, 빈 칸만)")
    p.add_argument("--no", required=True, help="학생 번호(반 번호)")
    p.add_argument("--sem", default="1", help="가져올 학기(기본 1)")
    p.add_argument("--back-sem", default="2", help="끝나고 화면을 돌려 둘 학기")
    p.add_argument("--subjects", nargs="*")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    p = sub.add_parser("prev-report", help="전입생 교과학습발달상황 [이전학교성적] 가져오기(올해 학년, 빈 줄만)")
    p.add_argument("--no", required=True)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    p = sub.add_parser("bulk", help="[교과학습발달상황] {일괄저장}: 학생별 '2학기'만 체크(학기말종합의견을 다 넣은 뒤)")
    p.add_argument("--newline", action="store_true", help="1·2학기 글 사이를 빈칸 대신 줄바꿈으로(이미 붙은 줄도 사이만 바꿈)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    p = sub.add_parser("cumulative", help="행동특성 누가기록: --in 없으면 읽기(백업), --in 초안\\누가기록.md 면 [확인] 학생의 새 줄 미리보기·저장")
    p.add_argument("--in", dest="input", type=Path)
    p.add_argument("--nos", nargs="*", help="이 번호 학생만(처음엔 한 명으로 저장을 확인)")
    p.add_argument("--show", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    p = sub.add_parser("attendance", help="★ 성적처리 전에 먼저: 결석신고서·체험학습 vs 일일출결 대조(출결_대조.md), --apply 면 빈 칸에만 넣음")
    p.add_argument("--upto", help="이 날짜까지만(기본 오늘, YYYY-MM-DD)")
    p.add_argument("--include-pending", action="store_true", help="결재 진행 중인 신청서 날도 넣기(기본은 완결만)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    args = ap.parse_args()
    if getattr(args, "apply", False) and args.confirm != CONFIRM:
        raise SystemExit(f"실제 저장은 --apply --confirm {CONFIRM} 를 함께 적어야 합니다(교사 확인 뒤).")
    term = resolve_term(args.term)
    try:
        import websocket  # noqa: F401
    except ImportError:
        raise SystemExit("먼저: python -m pip install websocket-client")
    {"status": cmd_status, "open": cmd_open, "items": cmd_items, "read": cmd_read, "levels": cmd_levels, "prev": cmd_prev,
     "prev-report": cmd_prev_report, "bulk": cmd_bulk, "attendance": cmd_attendance, "cumulative": cmd_cumulative}.get(
        args.cmd, lambda a, t: cmd_text(a.cmd, a, t))(args, term)


if __name__ == "__main__":
    main()
