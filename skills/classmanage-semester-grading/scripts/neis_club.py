"""동아리(봉사)·학교스포츠클럽 나이스 처리 — 학기말에 담임이 넣는 창체 곁가지 일.

  python neis_club.py read                                   동아리 부서배정·동아리 날 누가기록(봉사)·스포츠클럽 활동/참가자·창체 스포츠클럽 칸 읽기(백업)
  python neis_club.py read-ce [--kinds 자율 진로] [--inspect]  자율·자치 / 진로활동 누가기록 날짜별 읽기 — 학기별 0건 학생(학교 규정: 자율·동아리 학기당 1회, 진로 연 1회)
  python neis_club.py assign --nos 19 [--apply --confirm APPLY_NEIS]           학생을 우리 반 동아리 부서에 배정(학급담임 [부서배정])
  python neis_club.py volunteer --date 2027-01-04 --hours 1 --text "봉사활동 소양교육" [--apply …]
                                                             동아리 누가기록 {일괄등록} + 봉사활동실적입력(동아리담임 화면)
  python neis_club.py sports-member --club "줄넘기(3-2)" --nos 18 [--apply …]   클럽 회원 추가(늦게 전입한 학생 — 활동 참가자로 넣기 전에)
  python neis_club.py sports-add --nos 18 [--apply …]        학교스포츠클럽 활동마다 참가자 추가(그날 결석이면 건너뜀)
  python neis_club.py sports-import --nos 1-18 [--apply …]   창체 {스포츠클럽정보가져오기}(체크한 학생만 — 전입생 이전 학교 글을 지키려면 빼기)

규칙: --apply 없이 부르면 바꿀 것만 보여 준다. 저장 전 백업(작업 폴더 나이스_백업/), 저장 뒤 다시 읽어 확인.
화면·함정: docs/knowhow/neis.md §7 화면 카드(동아리활동관리·봉사활동실적관리·학교스포츠클럽활동내역관리), ISSUE-003.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import neis_grading as g
from common import resolve_term

M02 = "edu/sw/els/sdl/ce/els_sdlce01_m02"   # 학급담임 동아리활동관리 > 부서배정(단계 단추 m00 안)
M00 = "edu/sw/els/sdl/ce/els_sdlce01_m00"
M04 = "edu/sw/els/sdl/ce/els_sdlce01_m04"   # 동아리담임 동아리활동관리(탭: 출석관리·학생부자료기록·누가기록·활동내역)
M07 = "edu/sw/els/sdl/ce/els_sdlce01_m07"   # m04 '누가기록' 탭 내장 화면
P11 = "edu/sw/els/sdl/ce/els_sdlce00_p11"   # 누가기록 {일괄등록} 팝업
SPORTS = "edu/sa/phe/phe/sm/phe_phesm02_m00"  # 학교스포츠클럽활동내역관리
MEMBERS = "edu/sa/phe/phe/sm/phe_phesm01_m00"  # 학교스포츠클럽관리(클럽·회원)
SPORTS_P00 = "edu/sa/phe/phe/sm/phe_phesm02_p00"  # 활동 1건 고치기 팝업(참가자 추가·저장)
CREATIVE = "edu/sw/els/sdl/ce/els_sdlce06_m00"  # 창체 학생부자료기록 — btnGetSportsClubInfo
CONFIRM = "APPLY_NEIS"

# 같은 메뉴 번호가 권한 트리 두 곳에 있으면 '2개 이상의 메뉴가 선택 되었습니다' 선택창이 뜬다 — 경로 글로 고른다(knowhow/neis.md §2)
MENUS = {
    "assign": ("AMELS40086", M00, "학급담임"),
    "club": ("AMELS40210", M04, "동아리담임"),
    "sports": ("AMPHE40017", SPORTS, "스포츠클럽 >"),
    "members": ("AMPHE40016", MEMBERS, "스포츠클럽 >"),
    "creative": ("AMELS40093", CREATIVE, None),
    "ce_자율": ("AMELS40085", "edu/sw/els/sdl/ce/els_sdlce00_m00", "학급담임"),   # 자율·자치활동관리 — '누가기록' 탭 = 내장 els_sdlce00_m01
    "ce_진로": ("AMELS40090", "edu/sw/els/sdl/ce/els_sdlce04_m00", "학급담임"),   # 진로활동관리
}

JS_FN = r"""
const handler = (c, ev) => { const L = (c._eventListenerList || {})[ev] || []; const f = (Array.isArray(L) ? L : Object.values(L))[0]; return typeof f === 'function' ? f : (f && (f.listener || f.handler || f.fn)); };
const popup = re => apps().find(a => a.app && re.test(a.app.id));
"""


def log(*a):
    print(*a, flush=True)


def js(tab, body):
    return tab.js(JS_FN + body)


def open_screen(tab, key):
    menu, app, path = MENUS[key]
    if app in g.running_apps(tab):
        return
    js(tab, f"""const idx = apps().find(a => a.app && /Index/.test(a.app.id)); idx.callAppMethod('doOpenMenuToMdi', [{json.dumps(menu)}]); return 1;""")
    for _ in range(30):
        time.sleep(1)
        if app in g.running_apps(tab):
            time.sleep(2.5)
            tab.js("dialogs(true); return 1;")
            return
        if path:
            # 선택창은 숨은 옛 인스턴스가 남아 있을 수 있다(2026-12-16) — 모든 선택창에서 경로가 맞는 것을 고르고, 나머지는 닫는다
            picked = js(tab, f"""const ps = apps().filter(a => a.app && /MenuSelectPopup/.test(a.app.id)); if (!ps.length) return 0; let done = -1;
              for (const p of ps) {{ const ks = []; const walk = c => {{ try {{ ks.push(c); (c.getChildren ? c.getChildren() : []).forEach(walk); }} catch (e) {{}} }}; walk(p.getContainer());
                const btns = ks.filter(c => c.type === 'button' && String(c.text || '').trim()); const paths = ks.filter(c => c.type === 'output' && / > /.test(String(c.value || c.text || '')));
                const i = paths.findIndex(o => String(o.value || o.text).trim().startsWith({json.dumps(path)}) && String(o.value || o.text).trim().endsWith(String(btns[paths.indexOf(o)] && btns[paths.indexOf(o)].text || '').trim()));
                if (i >= 0 && done < 0) {{ btns[i].click(); done = 1; }} else {{ const x = ks.find(c => c.id === 'btnClose'); if (x) x.click(); }} await sleep(300); }}
              return done;""")
            if picked == -1:
                raise SystemExit(f"메뉴 선택창에서 '{path}' 경로를 못 찾음")
    raise SystemExit(f"화면이 열리지 않았습니다({app}).")


def confirm_flow(tab, click_js: str, wait=30, refuse: str | None = None) -> list[str]:
    """단추를 누르고(click_js), 글이 있는 확인·알림창만 '확인' — 확인 뒤 알림까지 보고 조용해지면 끝."""
    js(tab, "dialogs(true); " + click_js + " return 1;")
    msgs, confirmed, quiet = [], False, 0
    for _ in range(wait):
        time.sleep(1)
        texty = [m for m in (tab.js("return dialogs(false);") or []) if m.split(":", 1)[-1].strip()]
        if refuse and any(__import__("re").search(refuse, m) for m in texty):
            js(tab, """apps().forEach(a => { if (!a.app || !/app\\/cmn\\/(confirm|alert)/.test(a.app.id)) return;
              kids(a.getContainer()).some(c => { const v = String(c.value || c.text || '').trim(); if (c.type === 'button' && ['취소','아니오','아니요','확인'].includes(v)) { c.click(); return true; } }); }); return 1;""")
            raise SystemExit("멈춤(경고 창): " + " | ".join(texty))
        if texty:
            tab.js("dialogs(true); return 1;")
            msgs += texty
            confirmed = confirmed or any(m.startswith("confirm") for m in texty)
            quiet = 0
        else:
            quiet += 1
            if confirmed and quiet >= 3:
                break
    time.sleep(2)
    return msgs


def parse_nos(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def need_apply(args) -> bool:
    if not args.apply:
        log("  (미리보기 — 넣으려면 --apply --confirm APPLY_NEIS, 선생님 확인 뒤)")
        return False
    if args.confirm != CONFIRM:
        raise SystemExit("--confirm APPLY_NEIS 가 필요합니다.")
    return True


# ─────────────────────────── 읽기 ───────────────────────────
def read_assign(tab):
    open_screen(tab, "assign")
    js(tab, f"""const a = appOf({json.dumps(M00)}); const b = a.lookup('btnStep02'); if (b) b.click(); await sleep(3000); dialogs(true); return 1;""")
    return js(tab, f"""const b = appOf({json.dumps(M02)}); const st = b.lookup('dsStu'), dup = b.lookup('dsStuDptDup'), dpt = b.lookup('dsDpt');
      const dptOf = {{}}; for (let i = 0; i < dup.getRowCount(); i++) (dptOf[dup.getValue(i, 'stuInvlNo')] = dptOf[dup.getValue(i, 'stuInvlNo')] || []).push(dup.getValue(i, 'clubActDptCd'));
      const names = {{}}; for (let i = 0; i < dpt.getRowCount(); i++) names[dpt.getValue(i, 'clubActDptCd')] = dpt.getValue(i, 'clubActDptNm');
      const stu = []; for (let i = 0; i < st.getRowCount(); i++) stu.push({{no: +st.getValue(i, 'clsNo'), depts: (dptOf[st.getValue(i, 'stuInvlNo')] || []).map(c => names[c] || c)}});
      return {{students: stu, depts: Object.values(names)}};""")


def m07_ready(tab):
    open_screen(tab, "club")
    return js(tab, f"""const a = appOf({json.dumps(M04)}); const tf = a.lookup('tabs'); const t = tf.getTabItems().find(t => String(t.text) === '누가기록');
      if (tf.getSelectedTabItem() !== t) {{ tf.setSelectedTabItem(t); await sleep(4500); dialogs(true); }}
      return !!appOf({json.dumps(M07)});""")


def read_club_days(tab):
    """동아리 날(시간표상)마다 학생별 누가기록 — 내용·이수시간·봉사 여부. selectRows(…, true) 라야 학생 표가 온다."""
    m07_ready(tab)
    return js(tab, f"""const b = appOf({json.dumps(M07)}); const d = b.lookup('dsActYmd'), gr = b.lookup('grdActYmd'), s = b.lookup('dsGicRec'); const out = [];
      for (let i = 0; i < d.getRowCount(); i++) {{ gr.selectRows([i], true); await sleep(3500); dialogs(true);
        const recs = []; for (let k = 0; k < s.getRowCount(); k++) {{ const t = String(s.getValue(k, 'speclActSpablMteCn') || ''); if (t || +s.getValue(k, 'comptHr')) recs.push({{no: +s.getValue(k, 'clsNo'), text: t, hr: +s.getValue(k, 'comptHr'), serv: s.getValue(k, 'servActYn'), abs: s.getValue(k, 'atteScNm') || ''}}); }}
        out.push({{ymd: d.getValue(i, 'actYmd'), hours: +d.getValue(i, 'comptHr'), students: s.getRowCount(), recs}}); }}
      return out;""")


def sports_select(tab, club: str | None):
    open_screen(tab, "sports")
    return js(tab, f"""const b = appOf({json.dumps(SPORTS)}); const d = b.lookup('dsList'); const want = {json.dumps(club)};
      const clubs = []; for (let k = 0; k < d.getRowCount(); k++) clubs.push({{nm: d.getValue(k, 'pheSscNm'), n: +d.getValue(k, 'cntTotal'), teacherId: d.getValue(k, 'invlNo')}});
      if (!want) return {{clubs}};
      const i = clubs.findIndex(c => c.nm === want); if (i < 0) return {{clubs, err: 'no club'}};
      const gr = b.lookup('grdClubList'); gr.selectRows([i]); handler(gr, 'cell-click').call(gr, {{control: gr, cellIndex: 1, rowIndex: i}});  // selectRows 로는 활동이 안 옴(knowhow §7)
      await sleep(4000); dialogs(true);
      const s = b.lookup('dsActList'); const acts = []; for (let k = 0; k < s.getRowCount(); k++) acts.push({{i: k, dt: s.getValue(k, 'partiDt'), text: s.getValue(k, 'pheActCn'), n: +s.getValue(k, 'atndStuCnt')}});
      return {{clubs, acts}};""")


def sports_open_act(tab, i: int):
    """활동 i 의 고치기 팝업(p00)을 열고 참가자 번호를 돌려준다(이름·주민번호는 읽지 않음)."""
    return js(tab, f"""const b = appOf({json.dumps(SPORTS)}); const gr = b.lookup('grdActList'); gr.selectRows([{i}]);
      handler(gr, 'cell-click').call(gr, {{control: gr, cellIndex: 4, rowIndex: {i}}}); await sleep(4500); dialogs(true);
      const p = popup(/phe_phesm02_p00/); if (!p) return null; const d = p.lookup('dsPartiStdntList');
      const nos = []; for (let k = 0; k < d.getRowCount(); k++) nos.push(+d.getValue(k, 'stuClsNo'));
      return {{nos, minutes: p.lookup('ipbActMm').value, dt: p.lookup('dtiCal').value}};""")


def sports_close_act(tab):
    js(tab, """const p = popup(/phe_phesm02_p00/); if (p) { p.lookup('btnCancel').click(); await sleep(1500); dialogs(true); } return 1;""")


def read_creative_sports(tab):
    """창체 학생부자료기록에서 '방과후 스포츠클럽'(actScCd 15) 칸 — 번호와 글 유무만."""
    g.open_menu(tab, "AMELS40093", CREATIVE)
    rows = g.read_grid(tab, "creative")
    return [{"no": int(g.row_no(r)), "has": bool(str(r.get("speclActSpablMteCn") or "").strip())} for r in rows if str(r.get("actScCd")) == "15"]


def cmd_read(args, term):
    tab = g.open_own_tab()
    data = {"assign": read_assign(tab), "club_days": read_club_days(tab)}
    sp = sports_select(tab, args.club)
    data["sports"] = sp
    p = g.backup(term, "read_club", data)
    a = data["assign"]
    log(f"[부서배정] 부서 없는 학생: {[s['no'] for s in a['students'] if not s['depts']]}")
    for d in data["club_days"]:
        kinds = {}
        for r in d["recs"]:
            kinds.setdefault((r["text"][:30], r["hr"], r["serv"]), []).append(r["no"])
        log(f"[동아리 {d['ymd']} {d['hours']}시간, {d['students']}명] " + ("비어 있음" if not kinds else
            " / ".join(f"'{t}' {h}시간 봉사{s} {len(n)}명" for (t, h, s), n in kinds.items())))
    if args.club:
        log(f"[스포츠클럽 {args.club}] 활동 {len(sp.get('acts') or [])}회")
    log(f"→ 백업 {p}")


# ─────────────────────── 자율·진로 누가기록 읽기 ───────────────────────
def ce_cumulative_app(tab, kind: str) -> dict:
    """자율·자치/진로 활동관리 화면을 열고 '누가기록' 탭(내장 화면)으로 — 날짜 목록 dsActYmd 가 있는 앱 id 를 돌려준다."""
    key = f"ce_{kind}"
    open_screen(tab, key)
    main = MENUS[key][1]
    prefix = main.rsplit("_", 1)[0]
    return js(tab, f"""const main = {json.dumps(main)}, a = appOf(main); if (!a) return {{err: 'no main'}};
      const ks = kids(a.getContainer()); const tfs = ks.filter(c => c.getTabItems);
      const tf = tfs.find(c => c.getTabItems().some(t => String(t.text).trim() === '누가기록'));
      if (!tf) return {{err: 'no 누가기록 tab', tabs: tfs.map(c => c.getTabItems().map(t => String(t.text))), btns: ks.filter(c => c.type === 'button').map(c => c.id + ':' + String(c.text || c.value || '').trim()).slice(0, 40)}};
      const t = tf.getTabItems().find(t => String(t.text).trim() === '누가기록');
      if (tf.getSelectedTabItem() !== t) {{ tf.setSelectedTabItem(t); await sleep(4500); dialogs(true); }}
      const sub = apps().filter(x => x.app && x.app.id !== main && x.app.id.startsWith({json.dumps(prefix)}) && x.lookup('dsActYmd'));
      return {{ids: sub.map(x => x.app.id)}};""")


def read_ce_days(tab, kind: str, inspect=False):
    """날짜마다 학생 누가기록 — 번호와 글 유무·글 앞부분만(이름은 읽지 않음)."""
    info = ce_cumulative_app(tab, kind)
    if info.get("err") or not info.get("ids"):
        raise SystemExit(f"[{kind}] 누가기록 화면을 못 찾음: {info}")
    app = info["ids"][-1]
    if inspect:
        return js(tab, f"""const b = appOf({json.dumps(app)}); const d = b.lookup('dsActYmd'); const ks = kids(b.getContainer());
          return {{app: {json.dumps(app)}, cols: colsOf(d), rows: rowsOf(d).slice(0, 5), n: d.getRowCount(),
                  combos: ks.filter(c => c.type === 'combobox').map(c => c.id + '=' + (c.getSelectionFirst() ? c.getSelectionFirst().label : '')),
                  btns: ks.filter(c => c.type === 'button').map(c => c.id + ':' + String(c.text || c.value || '').trim())}};""")
    ymds = js(tab, f"""const d = appOf({json.dumps(app)}).lookup('dsActYmd'); return [...Array(d.getRowCount()).keys()].map(i => d.getValue(i, 'actYmd'));""")
    out = []
    # 날짜마다 따로 부른다 — 한 번에 86일을 돌리면 CDP 응답 시간을 넘긴다(2026-12-17). 학생 표의 speclActYmd 가 그 날짜가 될 때까지 기다림.
    for i, ymd in enumerate(ymds):
        r = js(tab, f"""const b = appOf({json.dumps(app)}); const gr = b.lookup('grdActYmd'), gm = b.lookup('grdMain');
          gr.selectRows([{i}], true); let s;
          for (let w = 0; w < 40; w++) {{ await sleep(250); s = gm.dataSet || gm._dataSet; if (s && s.getRowCount() && s.getValue(0, 'speclActYmd') === {json.dumps(ymd)}) break; }}
          dialogs(true); const recs = [];
          for (let k = 0; k < s.getRowCount(); k++) {{ const t = String(s.getValue(k, 'speclActSpablMteCn') || '').trim(); if (t) recs.push({{no: +s.getValue(k, 'clsNo') || (k + 1), text: t.slice(0, 40)}}); }}
          return {{ymd: {json.dumps(ymd)}, got: s.getRowCount() ? s.getValue(0, 'speclActYmd') : '', students: s.getRowCount(), recs}};""")
        if r["got"] != ymd:
            log(f"  ⚠ {ymd}: 학생 표가 그 날짜로 안 바뀜({r['got']}) — 건너뜀")
        out.append(r)
    return {"app": app, "days": out}


WEEKLY = "edu/sw/els/edc/tm/els_edctm06_m00"   # 주간학습안내작성 — 읽기 방식은 teacherlesson-from-neis/extension/neis-reader.js
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat"]


def cmd_read_weekly(args, term):
    """주간학습안내에서 학기 주마다 창체(자율·진로·동아리) 교시의 단원·학습내용 — 누가기록 근거(읽기만, 저장 안 함)."""
    tab = g.open_own_tab()
    g.open_menu(tab, "AMELS40031", WEEKLY)
    for _ in range(20):
        if WEEKLY in g.running_apps(tab):
            break
        time.sleep(1)
    time.sleep(3)
    tab.js("dialogs(true); return 1;")
    weeks = js(tab, f"""const a = appOf({json.dumps(WEEKLY)}); const d = a.lookup('dsWeekList'); const o = [];
      for (let i = 0; i < d.getRowCount(); i++) o.push({{i, cnt: d.getValue(i, 'weekCnt'), b: d.getValue(i, 'weekBgngYmd'), e: d.getValue(i, 'weekEndYmd')}}); return o;""")
    lo, hi = args.since.replace("-", ""), args.until.replace("-", "")
    weeks = [w for w in weeks if w["e"] >= lo and w["b"] <= hi]
    log(f"[주간학습] {len(weeks)}주 읽기")
    out, pat = [], args.subjects
    for w in weeks:
        r = js(tab, f"""const a = appOf({json.dumps(WEEKLY)}); const s = a.lookup('dmSearch'), c = a.lookup('cmbWeek'), sub = a.lookup('subSelectWikInfo'), L = a.lookup('dsWikLrn');
          if (L.isModified && L.isModified()) return {{err: '수업내용에 저장 안 한 고침이 있음'}};
          c.selectItem({w['i']}, true); s.setValue('weekCnt', {json.dumps(w['cnt'])}); s.setValue('weekBgngYmd', {json.dumps(w['b'])}); s.setValue('weekEndYmd', {json.dumps(w['e'])});
          await sub.send(); await sleep(400); dialogs(true);
          const days = {json.dumps(DAYS)}, re = new RegExp({json.dumps(pat)}), o = [];
          for (let k = 0; k < L.getRowCount(); k++) for (const d of days) {{ const sj = String(L.getValue(k, d + 'EtbSbjtNm') || ''); if (!re.test(sj)) continue;
            o.push({{ymd: L.getValue(k, d + 'AllTiYmd'), pir: String(L.getValue(k, 'pirNm') || L.getValue(k, 'pir') || ''), sbjt: sj, unit: String(L.getValue(k, d + 'WikLrnUitNm') || ''), cn: String(L.getValue(k, d + 'WikLrnCn') || '')}}); }}
          return {{rows: o}};""")
        if r.get("err"):
            raise SystemExit(r["err"] + " — 멈춤")
        out += r["rows"]
    out.sort(key=lambda x: (x["ymd"], x["pir"]))
    p = g.write_json(g.work_dir(term, "참고") / "주간학습_창체.json", out)
    for x in out:
        log(f"  {x['ymd']} {x['pir']} {x['sbjt']} | {x['unit'][:30]} | {x['cn'][:50]}")
    log(f"→ {p} ({len(out)}교시)")


def parse_ce_draft(path, term: str) -> tuple[list[dict], list[int]]:
    """`**번호. 이름** [확인]` + `- (M/D) 한 문장` → [{no, name, ymd, text}], 확인 안 된 번호들. '## 교사 참고' 아래는 읽지 않음."""
    import re
    from pathlib import Path
    y0 = int(term.split("-")[0])
    sem = term.split("-")[1]
    out, unconfirmed, cur = [], [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if re.match(r"##\s*(교사 참고|작성 기준|메모|요약)", line):
            cur = None
            continue
        m = re.match(r"\*\*(\d+)\.\s*(\S+?)\*\*(.*)", line)
        if m:
            cur = {"no": int(m.group(1)), "name": m.group(2), "ok": "[확인]" in m.group(3)}
            if not cur["ok"]:
                unconfirmed.append(cur["no"])
            continue
        m = re.match(r"-\s*\((\d{1,2})/(\d{1,2})\)\s*(.+)", line)
        if m and cur:
            mo, d = int(m.group(1)), int(m.group(2))
            yr = y0 + 1 if (sem == "2" and mo <= 2) else y0
            out.append({"no": cur["no"], "name": cur["name"], "ok": cur["ok"], "ymd": f"{yr}{mo:02d}{d:02d}", "text": m.group(3).strip()})
    return out, unconfirmed


def cmd_ce_write(args, term):
    """자율·진로 누가기록 넣기 — 날짜마다 그 학생 줄의 글 칸만. 결석·이미 글 있음·이름 다름이면 그 줄은 넣지 않음."""
    items, unconfirmed = parse_ce_draft(args.input, term)
    log(f"[{args.kind} 누가기록] 글 {len(items)}줄, 확인 전 학생 {unconfirmed or '없음'} — 미리보기는 모두, 저장은 [확인] 학생만")
    if args.nos:
        keep = parse_nos(args.nos)
        items = [x for x in items if x["no"] in keep]
    if not items:
        return
    tab = g.open_own_tab()
    info = ce_cumulative_app(tab, args.kind)
    app = info["ids"][-1]
    ymds = js(tab, f"""const d = appOf({json.dumps(app)}).lookup('dsActYmd'); return [...Array(d.getRowCount()).keys()].map(i => d.getValue(i, 'actYmd'));""")
    bad = [x for x in items if x["ymd"] not in ymds]
    if bad:
        raise SystemExit(f"그 활동 날(시간표)이 아님: {[(x['no'], x['ymd']) for x in bad]}")
    by_day: dict[str, list[dict]] = {}
    for x in items:
        by_day.setdefault(x["ymd"], []).append(x)

    def select(ymd):
        i = ymds.index(ymd)
        return js(tab, f"""const b = appOf({json.dumps(app)}); const gr = b.lookup('grdActYmd'), gm = b.lookup('grdMain'); gr.selectRows([{i}], true); let s;
          for (let w = 0; w < 40; w++) {{ await sleep(250); s = gm.dataSet || gm._dataSet; if (s && s.getRowCount() && s.getValue(0, 'speclActYmd') === {json.dumps(ymd)}) break; }}
          dialogs(true); return s.getValue(0, 'speclActYmd');""")

    def rows_state(ymd, want):
        return js(tab, f"""const s = appOf({json.dumps(app)}).lookup('grdMain').dataSet; const want = {json.dumps([{'no': x['no'], 'name': x['name']} for x in want], ensure_ascii=False)}; const o = [];
          for (const w of want) {{ let k = -1; for (let r = 0; r < s.getRowCount(); r++) if (+s.getValue(r, 'clsNo') === w.no) k = r;
            if (k < 0) {{ o.push({{no: w.no, k}}); continue; }}
            o.push({{no: w.no, k, nameOk: String(s.getValue(k, 'stuFlnm') || '').replace(/\\(.*\\)/, '').trim() === w.name, absent: +s.getValue(k, 'atteAbeHr') >= +s.getValue(k, 'atteComptHr') && +s.getValue(k, 'atteComptHr') > 0,
                    abeHr: +s.getValue(k, 'atteAbeHr'), atte: String(s.getValue(k, 'atteScNm') || ''), text: String(s.getValue(k, 'speclActSpablMteCn') || ''), hr: +s.getValue(k, 'comptHr')}}); }}
          return o;""")

    plan = []
    for ymd, want in sorted(by_day.items()):
        if select(ymd) != ymd:
            raise SystemExit(f"{ymd}: 학생 표가 그 날짜로 안 바뀜 — 멈춤")
        st = {r["no"]: r for r in rows_state(ymd, want)}
        for x in want:
            r = st[x["no"]]
            why = ("명단에 없음" if r["k"] < 0 else "이름 다름" if not r["nameOk"] else f"결석({r['atte'] or r['abeHr']})" if r["absent"]
                   else "이미 같은 글" if r["text"].strip() == x["text"] else "이미 다른 글 있음" if r["text"].strip() else "")
            why = why or ("" if x["ok"] else "확인 전")
            plan.append({**x, "skip": why, "hr": r.get("hr")})
            log(f"  {ymd} {x['no']}번 {'→ 넣음' if not why else '✗ ' + why} ({len(x['text'])}자)")
    todo = [p for p in plan if not p["skip"]]
    log(f"[미리보기] 넣을 줄 {len(todo)}, 건너뜀 {len(plan) - len(todo)}")
    if not todo or not need_apply(args):
        return
    g.backup(term, f"ce_write_{args.kind}", plan)
    for ymd in sorted({p["ymd"] for p in todo}):
        day = [p for p in todo if p["ymd"] == ymd]
        if select(ymd) != ymd:
            raise SystemExit(f"{ymd}: 학생 표가 그 날짜로 안 바뀜 — 멈춤")
        r = js(tab, f"""const gm = appOf({json.dumps(app)}).lookup('grdMain'), s = gm.dataSet; const put = {json.dumps({p['no']: p['text'] for p in day}, ensure_ascii=False)}; let n = 0;
          for (let k = 0; k < s.getRowCount(); k++) {{ const t = put[String(+s.getValue(k, 'clsNo'))]; if (t === undefined) continue; if (String(s.getValue(k, 'speclActSpablMteCn') || '').trim()) return {{err: '이미 글 있음 ' + s.getValue(k, 'clsNo')}}; s.setValue(k, 'speclActSpablMteCn', t); n++; }}
          gm.redraw(); return {{n}};""")
        if r.get("err") or r["n"] != len(day):
            raise SystemExit(f"{ymd}: 값 넣기 실패 {r} — 저장하지 않음(화면에서 [조회]로 되돌려 주세요)")
        msgs = confirm_flow(tab, f"appOf({json.dumps(app)}).lookup('btnSave').click();", refuse=r"확인이 필요|그래도")
        select(ymd)
        st = {x["no"]: x for x in rows_state(ymd, day)}
        ok = [p["no"] for p in day if st[p["no"]]["text"].strip() == p["text"]]
        log(f"  {ymd} {'✅' if len(ok) == len(day) else '❌'} {ok} | " + " | ".join(m[:60] for m in msgs))
        if len(ok) != len(day):
            raise SystemExit("다시 읽은 글이 다름 — 멈춤")


def cmd_read_ce(args, term):
    """학교 학업성적관리규정(2026-12-17 연구부 안내): 자율자치·동아리 학기당 1회 이상, 진로 연 1회 이상 누가기록."""
    tab = g.open_own_tab()
    data = {}
    for kind in args.kinds:
        r = read_ce_days(tab, kind, args.inspect)
        data[kind] = r
        if args.inspect:
            log(f"[{kind}] {json.dumps(r, ensure_ascii=False)[:1500]}")
            continue
        per = {}
        for d in r["days"]:
            sem = 1 if "0301" <= d["ymd"][4:] <= "0731" else 2
            for x in d["recs"]:
                per.setdefault(x["no"], [0, 0])[sem - 1] += 1
        filled = [d for d in r["days"] if d["recs"]]
        n = max((d["students"] for d in r["days"]), default=0)
        log(f"[{kind} 누가기록] 날짜 {len(r['days'])}개 중 기록 있는 날 {len(filled)}개, 학생 {n}명")
        for d in filled:
            kinds_ = {}
            for x in d["recs"]:
                kinds_.setdefault(x["text"][:25], []).append(x["no"])
            log(f"  {d['ymd']}: " + " / ".join(f"'{t}…' {len(v)}명" for t, v in kinds_.items()))
        log(f"  1학기 0건 학생 {[k for k in range(1, n + 1) if per.get(k, [0, 0])[0] == 0]}, 2학기 0건 학생 {[k for k in range(1, n + 1) if per.get(k, [0, 0])[1] == 0]}")
    if not args.inspect:
        log(f"→ 백업 {g.backup(term, 'read_ce', data)}")


# ─────────────────────────── 부서배정 ───────────────────────────
def cmd_assign(args, term):
    tab = g.open_own_tab()
    before = read_assign(tab)
    nos = parse_nos(args.nos)
    dept = args.dept or next((n for n in before["depts"] if any(n in s["depts"] for s in before["students"])), None)
    todo = [s["no"] for s in before["students"] if s["no"] in nos and dept not in s["depts"]]
    log(f"[부서배정] {dept} ← {todo or '없음(이미 배정됨)'}")
    if not todo or not need_apply(args):
        return
    g.backup(term, "club_assign", before)
    js(tab, f"""const b = appOf({json.dumps(M02)}); const gs = b.lookup('grdStu'), gd = b.lookup('grdDpt'), st = b.lookup('dsStu'), dp = b.lookup('dsDpt');
      gs.clearAllCheck(); gd.clearAllCheck();
      for (let i = 0; i < st.getRowCount(); i++) if ({json.dumps(todo)}.includes(+st.getValue(i, 'clsNo'))) gs.setCheckRowIndex(i, true);
      for (let i = 0; i < dp.getRowCount(); i++) if (dp.getValue(i, 'clubActDptNm') === {json.dumps(dept)}) gd.setCheckRowIndex(i, true);
      return [gs.getCheckRowIndices().length, gd.getCheckRowIndices().length];""")
    msgs = confirm_flow(tab, f"appOf({json.dumps(M02)}).lookup('btnSave').click();")
    log("  " + " | ".join(msgs))
    after = read_assign(tab)
    ok = all(dept in s["depts"] for s in after["students"] if s["no"] in todo)
    log(f"[다시 조회] {'✅' if ok else '❌'} " + ", ".join(f"{s['no']}번 {s['depts']}" for s in after["students"] if s["no"] in todo))


# ─────────────────────────── 동아리 봉사 일괄등록 ───────────────────────────
def cmd_volunteer(args, term):
    tab = g.open_own_tab()
    days = read_club_days(tab)
    ymd = args.date.replace("-", "")
    day = next((d for d in days if d["ymd"] == ymd), None)
    if not day:
        raise SystemExit(f"{args.date} 는 동아리 날(시간표)이 아님: {[d['ymd'] for d in days]}")
    already = [r["no"] for r in day["recs"] if r["text"] == args.text]
    log(f"[봉사 일괄등록] {ymd}({day['hours']}시간 중 {args.hours}시간) '{args.text}' 봉사활동실적입력 — 학생 {day['students']}명"
        + (f", 이미 있음 {already}" if already else ""))
    if already or not need_apply(args):
        return
    g.backup(term, "club_volunteer", days)
    js(tab, f"""appOf({json.dumps(M07)}).lookup('btnBndeSave').click(); await sleep(5000); dialogs(true); return 1;""")
    r = js(tab, f"""const p = popup(/els_sdlce00_p11/); if (!p) return {{err: 'no popup'}};
      const d = p.lookup('dsActYmd'); let i = -1; for (let k = 0; k < d.getRowCount(); k++) if (d.getValue(k, 'actYmd') === {json.dumps(ymd)}) i = k;
      p.lookup('grdActYmd').selectRows([i], true); await sleep(3500); dialogs(true);
      const s = p.lookup('dsGicRec'), gm = p.lookup('grdMain');
      p.lookup('cbxServActYn').checked = true; await sleep(1000);
      const gh = p.lookup('gicComptHr'); gh.value = {json.dumps(str(args.hours))}; await sleep(800);
      p.lookup('dmSearch').setValue('speclActSpablMteCn', {json.dumps(args.text)}); p.lookup('gicSpeclActSpablMteCn').value = {json.dumps(args.text)}; await sleep(500);
      const abs = [];
      for (let k = 0; k < s.getRowCount(); k++) {{ if (+s.getValue(k, 'atteAbeHr') >= +s.getValue(k, 'atteComptHr')) {{ abs.push(+s.getValue(k, 'clsNo')); continue; }}
        if (+s.getValue(k, 'comptHr') !== {args.hours}) s.setValue(k, 'comptHr', {args.hours}); gm.setCheckRowIndex(k, true); }}
      gm.redraw && gm.redraw();
      return {{i, n: s.getRowCount(), checked: gm.getCheckRowIndices().length, abs, hrs: [...Array(s.getRowCount()).keys()].map(k => +s.getValue(k, 'comptHr')),
              place: p.lookup('ipbPlaceMngtInstNm').value, text: p.lookup('dmSearch').getValue('speclActSpablMteCn'), serv: p.lookup('dmSearch').getValue('servActYn')}};""")
    log(f"  팝업: {r}")
    if r.get("err") or r["i"] < 0 or r["serv"] != "Y" or r["text"] != args.text or any(h != args.hours for h in r["hrs"]):
        js(tab, "const p = popup(/els_sdlce00_p11/); if (p) p.lookup('btnCancel').click(); return 1;")
        raise SystemExit("팝업 값이 기대와 달라 저장하지 않고 닫음")
    msgs = confirm_flow(tab, "popup(/els_sdlce00_p11/).lookup('btnSave').click();")
    log("  " + " | ".join(msgs))
    js(tab, "await sleep(1500); const p = popup(/els_sdlce00_p11/); if (p) p.lookup('btnCancel').click(); await sleep(1500); dialogs(true); return 1;")
    after = next(d for d in read_club_days(tab) if d["ymd"] == ymd)
    got = [x["no"] for x in after["recs"] if x["text"] == args.text and x["hr"] == args.hours and x["serv"] == "Y"]
    log(f"[다시 조회] {'✅' if len(got) == r['checked'] else '❌'} {len(got)}/{r['checked']}명 '{args.text}' {args.hours}시간 봉사Y (결석 빠짐 {r['abs']})")


# ─────────────────────────── 학교스포츠클럽 참가자 추가 ───────────────────────────
def absent_days(tab, nos):
    """1·2학기 출결에서 그 학생들의 결석(질병·미인정·기타) 날짜 YYYYMMDD."""
    g.reopen_att(tab)
    out = {n: set() for n in nos}
    for m in [3, 4, 5, 6, 7, 8, 9, 10, 11, 12]:
        r = g.att_month(tab, m)
        y = 2026 if m >= 3 else 2027
        for s in r["mon"]:
            if int(s["no"]) in out:
                for day, v in s["d"].items():
                    if v in "♡♥▲":
                        out[int(s["no"])].add(f"{y}{m:02d}{int(day):02d}")
    return out


def cmd_sports_add(args, term):
    tab = g.open_own_tab()
    nos = parse_nos(args.nos)
    absd = absent_days(tab, nos)
    sp = sports_select(tab, args.club)
    if sp.get("err"):
        raise SystemExit(f"클럽 '{args.club}' 없음: {[c['nm'] for c in sp['clubs']]}")
    plan = []
    for a in sp["acts"]:
        ymd = a["dt"].replace(".", "")[:8]
        add = [n for n in nos if ymd not in absd[n]]
        plan.append((a, add, [n for n in nos if ymd in absd[n]]))
    log(f"[스포츠클럽 {args.club}] 활동 {len(plan)}회 — 추가할 학생 {nos}, 결석으로 빼는 날: "
        + (", ".join(f"{a['dt'][:10]} {s}" for a, _, s in plan if s) or "없음"))
    if not need_apply(args):
        return
    g.backup(term, "sports_add", {"club": args.club, "acts": sp["acts"]})
    done = 0
    for a, add, _ in plan:
        sp = sports_select(tab, args.club)
        act = next(x for x in sp["acts"] if x["dt"] == a["dt"])
        info = sports_open_act(tab, act["i"])
        if info is None:
            raise SystemExit("활동 팝업이 열리지 않음")
        need = [n for n in add if n not in info["nos"]]
        if not need:
            sports_close_act(tab)
            continue
        r = js(tab, f"""const p = popup(/phe_phesm02_p00/); p.lookup('btnStdntPop').click(); await sleep(4500); dialogs(true);
          const q = apps().filter(a => a.app && /phe_phesm02_p0[1-9]|phe_phesm0\\d_p\\d\\d/.test(a.app.id) && a !== p).pop(); if (!q) return {{err: 'no student popup'}};
          const ds = (q.getAllDataControls() || []).filter(d => d.getRowCount && d.getRowCount() > 0 && colsOf(d).some(c => /ClsNo|clsNo/.test(c)));
          const d = ds[0]; if (!d) return {{err: 'no list', app: q.app.id}}; const col = colsOf(d).find(c => /stuClsNo|clsNo/.test(c));
          const grid = kids(q.getContainer()).find(c => c.type === 'grid' && c.dataSet === d); let hit = 0;
          for (let k = 0; k < d.getRowCount(); k++) if ({json.dumps(need)}.includes(+d.getValue(k, col)) && String(d.getValue(k, 'clsCd') || '02').padStart(2, '0') === '02') {{ grid.setCheckRowIndex(k, true); hit++; }}
          const btns = kids(q.getContainer()).filter(c => c.type === 'button').map(c => c.id + ':' + String(c.text || '').trim());
          return {{app: q.app.id, hit, btns, n: d.getRowCount()}};""")
        log(f"  {a['dt']} 참가자 팝업: {r}")
        if r.get("err") or r["hit"] != len(need):
            raise SystemExit("참가자 고르기 팝업이 기대와 다름 — 멈춤(저장 안 함). 화면을 살펴 고칠 것")
        js(tab, f"""const q = appOf({json.dumps(r['app'])}); const b = kids(q.getContainer()).find(c => c.type === 'button' && /선택|추가|확인|적용/.test(String(c.text || ''))); b.click(); await sleep(2500); dialogs(true); return 1;""")
        # 새 참가자 줄은 활동내용·시간(분)이 비어 있어 저장 때 '참가자 리스트의 활동내용, 시간을 기입해주세요.' — 기존 참가자 줄 값으로 채운다(2026-12-16)
        chk = js(tab, """const p = popup(/phe_phesm02_p00/); const d = p.lookup('dsPartiStdntList'); let src = -1;
          for (let k = 0; k < d.getRowCount(); k++) if (String(d.getValue(k, 'pheActCn') || '').trim() && String(d.getValue(k, 'pheActMNmvl') || '').trim()) { src = k; break; }
          if (src < 0) return {err: 'no source row'};
          const cn = d.getValue(src, 'pheActCn'), mm = d.getValue(src, 'pheActMNmvl');
          for (let k = 0; k < d.getRowCount(); k++) { if (!String(d.getValue(k, 'pheActCn') || '').trim()) d.setValue(k, 'pheActCn', cn); if (!String(d.getValue(k, 'pheActMNmvl') || '').trim()) d.setValue(k, 'pheActMNmvl', mm); }
          const gr = kids(p.getContainer()).find(c => c.type === 'grid' && c.dataSet === d); if (gr && gr.redraw) gr.redraw();
          const nos = [], vals = new Set(); for (let k = 0; k < d.getRowCount(); k++) { nos.push(+d.getValue(k, 'stuClsNo')); vals.add(d.getValue(k, 'pheActCn') + '/' + d.getValue(k, 'pheActMNmvl')); }
          return {nos, vals: [...vals]};""")
        if chk.get("err") or not all(n in chk["nos"] for n in need) or len(chk["vals"]) != 1:
            sports_close_act(tab)
            raise SystemExit(f"참가자 목록이 기대와 다름: {chk}")
        msgs = confirm_flow(tab, "popup(/phe_phesm02_p00/).lookup('btnUpd').click();")
        log(f"    {chk['vals'][0]} — " + " | ".join(msgs))
        sports_close_act(tab)
        if not any(m.startswith("confirm") for m in msgs):
            raise SystemExit("저장 확인창이 뜨지 않음(저장 안 됨) — 위 알림을 보고 고칠 것")
        done += 1
        if args.one:
            break
    sp = sports_select(tab, args.club)
    log(f"[다시 조회] 활동 {len(sp['acts'])}회 참가 인원: " + ", ".join(f"{x['dt'][5:10]}{x['dt'][10:]}={x['n']}" for x in sp["acts"]) + f" (고친 활동 {done})")


# ─────────────────────────── 학교스포츠클럽 회원 추가 ───────────────────────────
# 활동의 '참가자 추가'(p02)는 클럽 회원만 보여 준다 → 늦게 전입한 학생은 먼저 [학교스포츠클럽관리] 클럽 이름 칸(cellIndex 3) → p00
# '학생 추가'(btnStuPop → 초등 p05: 학년·반 [조회] → 체크 → [구성원추가]) → p00 [저장] (2026-12-16)
def members_open(tab, club):
    open_screen(tab, "members")
    return js(tab, f"""const b = appOf({json.dumps(MEMBERS)}); const d = b.lookup('dsList'); let i = -1; for (let k = 0; k < d.getRowCount(); k++) if (d.getValue(k, 'pheSscNm') === {json.dumps(club)}) i = k;
      if (i < 0) return {{err: 'no club'}}; const gr = b.lookup('grdList'); gr.selectRows([i]); handler(gr, 'cell-click').call(gr, {{control: gr, cellIndex: 3, rowIndex: i}}); await sleep(5000); dialogs(true);
      const p = popup(/phe_phesm01_p00/); if (!p) return {{err: 'no popup'}}; const s = p.lookup('dsList');
      return {{nos: [...Array(s.getRowCount()).keys()].map(k => +s.getValue(k, 'stuClsNo')), cls: [...Array(s.getRowCount()).keys()].map(k => s.getValue(k, 'clsCd'))}};""")


def members_close(tab):
    js(tab, """for (const re of [/phe_phesm01_p05/, /phe_phesm01_p00/]) { const p = popup(re); if (p) { p.lookup('btnCancel').click(); await sleep(1500); dialogs(true); } } return 1;""")


def cmd_sports_member(args, term):
    tab = g.open_own_tab()
    nos = parse_nos(args.nos)
    m = members_open(tab, args.club)
    if m.get("err"):
        raise SystemExit(m["err"])
    grd, cls = args.grade, args.cls
    need = [n for n in nos if n not in m["nos"]]
    log(f"[스포츠클럽 회원 {args.club}] 지금 {len(m['nos'])}명, 더할 학생 {need or '없음'}")
    if not need or not need_apply(args):
        members_close(tab)
        return
    g.backup(term, "sports_member", m)
    r = js(tab, f"""const p = popup(/phe_phesm01_p00/); p.lookup('btnStuPop').click(); await sleep(4500); dialogs(true);
      const q = apps().filter(a => a.app && /phe_phesm01_p0[3-6]/.test(a.app.id)).pop(); if (!q) return {{err: 'no student popup'}};
      q.lookup('cmbGrd').selectItemByValue({json.dumps(grd)}, true); await sleep(1200); q.lookup('cmbClsCd').selectItemByValue({json.dumps(cls)}, true); await sleep(800);
      q.lookup('btnSearch').click(); await sleep(3500); dialogs(true);
      const d = q.lookup('dsStuList'), gr = q.lookup('grdStuList'); gr.clearAllCheck(); let hit = 0;
      for (let k = 0; k < d.getRowCount(); k++) if (String(d.getValue(k, 'clsCd')).padStart(2, '0') === {json.dumps(cls)} && {json.dumps(need)}.includes(+d.getValue(k, 'clsNo'))) {{ gr.setCheckRowIndex(k, true); hit++; }}
      if (hit !== {len(need)}) return {{err: 'hit ' + hit, n: d.getRowCount()}};
      q.lookup('btnAdd').click(); await sleep(2500); dialogs(true);
      const s = p.lookup('dsList'); return {{n: d.getRowCount(), hit, after: [...Array(s.getRowCount()).keys()].map(k => +s.getValue(k, 'stuClsNo'))}};""")
    log(f"  학생 추가 팝업: {r}")
    if r.get("err") or not all(n in r["after"] for n in need):
        members_close(tab)
        raise SystemExit("회원 목록에 안 들어감 — 저장하지 않고 닫음")
    msgs = confirm_flow(tab, "popup(/phe_phesm01_p00/).lookup('btnSave').click();")
    log("  " + " | ".join(msgs))
    members_close(tab)
    m2 = members_open(tab, args.club)
    members_close(tab)
    log(f"[다시 조회] {'✅' if all(n in m2['nos'] for n in need) else '❌'} 회원 {len(m2['nos'])}명")


# ─────────────────────────── 창체 스포츠클럽정보가져오기 ───────────────────────────
def cmd_sports_import(args, term):
    tab = g.open_own_tab()
    nos = parse_nos(args.nos)
    before = read_creative_sports(tab)
    log(f"[창체 스포츠클럽 칸] 글 있음 {[r['no'] for r in before if r['has']]}, 가져올 학생 {nos}")
    if not need_apply(args):
        return
    g.backup(term, "creative_sports_import", g.read_grid(tab, "creative"))
    # 이 화면은 그리드 체크가 아니라 데이터의 'chk' 칸을 본다(findAllRow("chk == 'true'")) — 학생마다 한 줄(영역 15)만 표시(2026-12-16)
    r = js(tab, f"""const b = appOf({json.dumps(CREATIVE)}); const gm = b.lookup('grdMain'); const d = gm.dataSet; dialogs(true); let hit = 0;
      for (let i = 0; i < d.getRowCount(); i++) if ({json.dumps(nos)}.includes(+d.getValue(i, 'clsNo')) && String(d.getValue(i, 'actScCd')) === '15') {{ d.setValue(i, 'chk', 'true'); hit++; }}
      gm.redraw(); return {{hit, n: d.getRowCount()}};""")
    log(f"  체크 {r}")
    if r["hit"] != len(nos):
        raise SystemExit("체크한 학생 수가 다름 — 멈춤")
    js(tab, f"appOf({json.dumps(CREATIVE)}).lookup('btnGetSportsClubInfo').click(); await sleep(5000); return 1;")
    pop = js(tab, """const p = popup(/els_sdlce02_p00/); if (!p) return null; const n = p.lookup('opNoticeInfo'); const s = p.lookup('dsStuSdlSc');
      return {notice: String(n && n.value || ''), stu: s.getRowCount(), nos: [...Array(s.getRowCount()).keys()].map(k => +s.getValue(k, 'clsNo'))};""")
    log(f"  가져오기 팝업: {pop}")
    if not pop or sorted(pop["nos"]) != sorted(nos):
        js(tab, "const p = popup(/els_sdlce02_p00/); if (p) p.lookup('btnClose').click(); return 1;")
        raise SystemExit("팝업 학생이 기대와 다름 — 닫음")
    if args.inspect:
        js(tab, "const p = popup(/els_sdlce02_p00/); if (p) p.lookup('btnClose').click(); return 1;")
        return
    msgs = confirm_flow(tab, "popup(/els_sdlce02_p00/).lookup('btnCancel').click();")  # id 는 btnCancel 이지만 글은 [가져오기]
    log("  " + " | ".join(msgs))
    js(tab, "const p = popup(/els_sdlce02_p00/); if (p) { p.lookup('btnClose').click(); await sleep(1000); } return 1;")
    after = read_creative_sports(tab)
    got = [x["no"] for x in after if x["has"]]
    kept = [x["no"] for x in before if x["has"] and x["no"] not in nos]
    log(f"[다시 조회] {'✅' if all(n in got for n in nos) and all(n in got for n in kept) else '❌'} 글 있음 {got} (건드리지 않은 학생 {kept})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--term")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read"); p.add_argument("--club")
    p = sub.add_parser("read-ce"); p.add_argument("--kinds", nargs="+", default=["자율", "진로"], choices=["자율", "진로"]); p.add_argument("--inspect", action="store_true")
    p = sub.add_parser("ce-write"); p.add_argument("--kind", required=True, choices=["자율", "진로"]); p.add_argument("--in", dest="input", required=True); p.add_argument("--nos")
    p = sub.add_parser("read-weekly"); p.add_argument("--since", default="2026-08-01"); p.add_argument("--until", default="2027-02-28"); p.add_argument("--subjects", default="자율|진로|동아리|창체")
    p = sub.add_parser("assign"); p.add_argument("--nos", required=True); p.add_argument("--dept")
    p = sub.add_parser("volunteer"); p.add_argument("--date", required=True); p.add_argument("--hours", type=int, default=1); p.add_argument("--text", required=True)
    p = sub.add_parser("sports-add"); p.add_argument("--nos", required=True); p.add_argument("--club", required=True); p.add_argument("--one", action="store_true", help="활동 하나만 고치고 멈춤(처음 확인용)")
    p = sub.add_parser("sports-member"); p.add_argument("--nos", required=True); p.add_argument("--club", required=True); p.add_argument("--grade", default="3"); p.add_argument("--cls", default="02")
    p = sub.add_parser("sports-import"); p.add_argument("--nos", required=True); p.add_argument("--inspect", action="store_true")
    for p in sub.choices.values():
        p.add_argument("--apply", action="store_true"); p.add_argument("--confirm")
    args = ap.parse_args()
    term = resolve_term(args.term)
    {"read": cmd_read, "read-ce": cmd_read_ce, "read-weekly": cmd_read_weekly, "ce-write": cmd_ce_write, "assign": cmd_assign, "volunteer": cmd_volunteer, "sports-add": cmd_sports_add, "sports-member": cmd_sports_member,
     "sports-import": cmd_sports_import}[args.cmd](args, term)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
