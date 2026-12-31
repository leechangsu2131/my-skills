#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
나이스(NEIS) 결석신고서 접수/결재선 상신 자동화 스크립트
========================================================
결석신고서 결재라인: 교무(강동휘) -> 교감(김경영)

사용법:
  python neis_absence_report.py --dry-run
  python neis_absence_report.py --apply --confirm APPLY_NEIS
"""

import argparse
import io
import json
import sys
import time
from pathlib import Path

# CP949 터미널 깨짐 방지
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

REMOTE_PORT = 9222
TARGET_APP_ID = "edu/sa/eds/eaa/ae/eds_eaaae03_m01" # 결석신고서 메인 앱
DETAIL_POP_ID = "edu/sa/eds/eaa/ae/eds_eaaae03_p01" # 결석신고서 상세 팝업 앱

def attach(port=REMOTE_PORT):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    opts = Options()
    opts.add_experimental_option("debuggerAddress", f"localhost:{port}")
    driver = webdriver.Chrome(options=opts)
    print(f"[connect] {driver.title}")
    return driver

def find_neis_window(driver) -> str:
    for handle in driver.window_handles:
        try:
            driver.switch_to.window(handle)
            driver.switch_to.default_content()
            has_cpr = driver.execute_script("return typeof cpr !== 'undefined';")
            if has_cpr and "vpn" not in driver.current_url.lower():
                print(f"[window] NEIS 창 확보: {driver.title}")
                return handle
        except:
            pass
    raise RuntimeError("NEIS가 실행 중인 창을 찾을 수 없습니다.")

def js_wrap(body: str) -> str:
    find = f'cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(function(ai){{ return ai.app && ai.app.id === "{TARGET_APP_ID}"; }})'
    return f'return (function(){{ var inst = {find}; if (!inst) return {{error: "app not found"}}; {body} }})();'

def dismiss_confirm_alert(driver, action_name=""):
    js = """
    var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
    var target = null;
    instances.forEach(function(ai) {
        if (!ai || !ai.app) return;
        var aid = ai.app.id || "";
        if (aid === "app/cmn/confirm" || aid === "app/cmn/alert") {
            target = ai;
        }
    });
    if (!target) return {found: false};
    
    var msg = "";
    var btn = null;
    target.getContainer().getAllRecursiveChildren().forEach(function(ctrl) {
        var val = ctrl.value || ctrl.text || "";
        if (ctrl.type === "output" || ctrl.type === "htmlsnippet") {
            msg += " | " + val;
        }
        if (val === "확인" || val === "예" || ctrl.id === "btnOk" || ctrl.id === "btnConfirm") {
            btn = ctrl;
        }
    });
    if (btn) {
        btn.click();
        var appId = (target.app && target.app.id) ? target.app.id : "unknown";
        return {found: true, appId: appId, msg: msg, clicked: btn.id || btn.value};
    }
    var appId2 = (target.app && target.app.id) ? target.app.id : "unknown";
    return {found: true, appId: appId2, msg: msg, error: "btn not found"};
    """
    res = driver.execute_script(js)
    if res.get("found"):
        print(f"  [modal-{action_name}] 팝업 발견({res.get('appId')}): {res.get('msg')} -> 클릭: {res.get('clicked')}")
        time.sleep(1.5)
        return True
    return False

def clean_popups(driver, duration_sec=4.0):
    end = time.time() + duration_sec
    while time.time() < end:
        dismissed = dismiss_confirm_alert(driver, "clean")
        time.sleep(0.5 if dismissed else 0.3)

def activate_tab(driver, tab_name):
    print(f"[tab] '{tab_name}' 메뉴 검색 및 활성화 시작...")
    
    # 1) 검색창에 텍스트 입력 및 search 이벤트 발생
    js_search = """
    var inst = cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(function(ai) {
        return ai.app && ai.app.id === "app/com/main/Index";
    });
    if (!inst) return {error: "Index app not found"};
    
    var searchInput = inst.lookup("siFindMenu");
    if (!searchInput) return {error: "siFindMenu not found"};
    
    searchInput.value = "TARGET_NAME";
    if (typeof searchInput.dispatchEvent === 'function') {
        var event = new cpr.events.CUIEvent("search");
        searchInput.dispatchEvent(event);
        return {ok: true};
    }
    return {error: "dispatchEvent not supported"};
    """.replace("TARGET_NAME", tab_name)
    
    res = driver.execute_script(js_search)
    if res.get("error"):
        print(f"  [tab-오류] 검색창 제어 실패: {res['error']}")
        return False
        
    time.sleep(2.0)
    
    # 2) 검색 결과 메뉴 클릭
    js_click = """
    var all = document.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
        var el = all[i];
        var text = (el.innerText || el.textContent || "").trim();
        if (text === "TARGET_NAME" && (el.tagName === "SPAN" || el.tagName === "DIV" || el.tagName === "A")) {
            el.click();
            return {ok: true};
        }
    }
    return {error: "menu text TARGET_NAME not found"};
    """.replace("TARGET_NAME", tab_name)
    
    res_click = driver.execute_script(js_click)
    if res_click.get("error"):
        print(f"  [tab-오류] 메뉴 클릭 실패: {res_click['error']}")
        return False
        
    print(f"  [tab] '{tab_name}' 메뉴 전환 완료")
    time.sleep(3.0) # 탭 로딩 대기
    return True

# 1) 조회 및 스캔
def click_search(driver) -> bool:
    js = js_wrap("""
    // 결석시작일(dtAbeBgngYmd) 값을 20260501로 세팅 (조회 범위 확장)
    var dtInput = inst.lookup("dtAbeBgngYmd");
    if (dtInput) {
        dtInput.value = "20260501";
    }
    var btn = inst.lookup("btnSearch");
    if(!btn) return {error:"btnSearch not found"};
    btn.click();
    return {ok:true};
    """)
    res = driver.execute_script(js)
    if res.get("ok"):
        print("[search] 결석시작일 20260501 변경 및 조회 클릭 성공. 2초 대기...")
        time.sleep(2.0)
        return True
    return False

def scan_dataset(driver) -> list:
    js = js_wrap("""
    var ds = inst.lookup("dsStdntListForAbe");
    if (!ds) return {error: "dsStdntListForAbe not found"};
    var key_cols = ["stuFlnm","clsNo","eduActPrcsStsNm","atrzStsNm"];
    var rows = [];
    for (var r = 0; r < ds.getRowCount(); r++) {
        var row = {dsIndex: r};
        key_cols.forEach(function(c) { try { row[c] = ds.getValue(r, c); } catch(e) {} });
        rows.push(row);
    }
    return {rows: rows};
    """)
    res = driver.execute_script(js)
    if res.get("error"):
        print(f"[scan] 오류: {res['error']}")
        return []
    return res.get("rows", [])

# 2) 접수대기 상세 팝업 저장 처리
def click_student_name(driver, ds_index: int) -> bool:
    js = js_wrap("""
    var grid = inst.lookup("grdMain");
    var ds = inst.lookup("dsStdntListForAbe");
    if (!grid || !ds) return {error: "grid/ds not found"};
    
    var name = ds.getValue(INDEX_VAL, "stuFlnm");
    if (!name) return {error: "student name not found"};
    
    try {
        grid.selectRows([INDEX_VAL]);
        var gridEl = document.getElementById("uuid-" + grid.uuid);
        if (!gridEl) return {error: "grid DOM element not found"};
        
        var rowEl = gridEl.querySelector('[data-rowindex="INDEX_VAL"]');
        if (!rowEl) return {error: "row DOM not found"};
        
        var targetSpan = null;
        var candidates = rowEl.querySelectorAll('span, div, td, a');
        for (var i = 0; i < candidates.length; i++) {
            if (candidates[i].innerText.trim() === name) {
                targetSpan = candidates[i];
                break;
            }
        }
        if (!targetSpan) return {error: "span with text " + name + " not found"};
        
        targetSpan.click();
        return {ok: true, name: name};
    } catch(e) {
        return {error: e.message};
    }
    """).replace("INDEX_VAL", str(ds_index))
    res = driver.execute_script(js)
    if res.get("ok"):
        print("  -> 행 {i} ({name}) 클릭 성공".format(i=ds_index, name=res.get("name")))
        time.sleep(3.0)
        return True
    print("  -> 행 {i} 클릭 실패: {e}".format(i=ds_index, e=res.get("error")))
    return False

def process_detail_popup(driver, student_name: str) -> bool:
    # eds_eaaae03_p01 상세 팝업 (결석신고서)
    # 저장 버튼: btnUpdateSave, 닫기 버튼: btnCancel
    js_click = """
    var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
    var pop = instances.find(function(ai) {
        return ai && ai.app && ai.app.id === "edu/sa/eds/eaa/ae/eds_eaaae03_p01";
    });
    if (!pop) return false;
    
    // 접수 상태만 입력한다. 결석 구분은 화면에서 고른 값을 보존한다.
    if ("TARGET_BTN" === "btnUpdateSave") {
        var cmbAbeDclrScCd = pop.lookup("cmbAbeDclrScCd");
        var cmbEduActPrcsStsCd = pop.lookup("cmbEduActPrcsStsCd");
        if (!cmbAbeDclrScCd || !cmbAbeDclrScCd.value) return {error: "absence category is blank"};
        if (cmbEduActPrcsStsCd) {
            cmbEduActPrcsStsCd.value = "02"; // 접수
            cmbEduActPrcsStsCd.redraw();
            try {
                cmbEduActPrcsStsCd.dispatchEvent(new cpr.events.CValueChangeEvent("value-change", {newValue: "02"}));
            } catch(e) {}
        }
    }
    
    var btn = pop.lookup("TARGET_BTN");
    if (btn) {
        btn.click();
        return true;
    }
    return false;
    """
    
    print("  -> [저장] 클릭...")
    result = driver.execute_script(js_click.replace("TARGET_BTN", "btnUpdateSave"))
    if isinstance(result, dict) and result.get("error"):
        print(f"  [중단] {student_name}: 결석 구분이 비어 있어 접수하지 않습니다.")
        driver.execute_script(js_click.replace("TARGET_BTN", "btnCancel"))
        return False
    if result is not True:
        print(f"  [중단] {student_name}: 상세창이나 저장 단추를 확인하지 못해 접수하지 않았습니다.")
        return False
    time.sleep(1.5)
    clean_popups(driver, duration_sec=3.0)
    
    print("  -> [닫기] 클릭...")
    closed = driver.execute_script(js_click.replace("TARGET_BTN", "btnCancel"))
    time.sleep(1.5)
    return closed is True


def absence_category_display(category: dict) -> str:
    """검토표에 구분 이름을 표시하고, 알 수 없으면 코드를 그대로 드러낸다."""
    return str(category.get("label") or category.get("code") or "(빈칸)").strip()


def inspect_absence_category(driver) -> dict:
    """열린 상세창의 현재 선택을 읽고 저장하지 않은 채 닫는다."""
    result = driver.execute_script("""
    var pop = cpr.core.Platform.INSTANCE.getAllRunningAppInstances().find(function(ai) {
        return ai && ai.app && ai.app.id === "edu/sa/eds/eaa/ae/eds_eaaae03_p01";
    });
    if (!pop) return {error: "detail popup not found"};
    var combo = pop.lookup("cmbAbeDclrScCd");
    if (!combo) return {error: "absence category control not found"};
    var selected = combo.getSelectedItem ? combo.getSelectedItem() : null;
    var category = {
        code: combo.value || "",
        label: (selected && (selected.label || selected.text)) || combo.displayText || combo.text || ""
    };
    var close = pop.lookup("btnCancel");
    if (!close) return {error: "detail popup close control not found"};
    close.click();
    return category;
    """)
    if not isinstance(result, dict):
        return {"error": "absence category could not be read"}
    return result


def inspect_absence_categories(driver, rows: list[dict]) -> tuple[list[dict], list[str]]:
    """각 상세창을 열어 결석 구분만 읽고 저장 없이 닫는다."""
    inspected = []
    failures = []
    for row in rows:
        index = row.get("dsIndex")
        name = row.get("stuFlnm") or f"행 {index}"
        if not click_student_name(driver, index):
            failures.append(name)
            continue
        category = inspect_absence_category(driver)
        if category.get("error"):
            failures.append(name)
            continue
        inspected.append({**row, "absenceCategory": category})
    return inspected, failures


def print_absence_category_table(rows: list[dict]) -> None:
    print("\n=== 결석 구분 확인표 ===")
    print("학생 | 결석 구분")
    for row in rows:
        print(f"{row.get('stuFlnm')} | {absence_category_display(row['absenceCategory'])}")


# 3) 일괄 체크 및 승인요청
def check_rows_for_approval(driver, targets: list[dict]) -> int:
    js = js_wrap("""
    var grid = inst.lookup("grdMain");
    var ds = inst.lookup("dsStdntListForAbe");
    if (!grid || !ds) return {error: "grid/ds not found"};
    
    var gridEl = document.getElementById("uuid-" + grid.uuid);
    if (!gridEl) return {error: "grid DOM not found"};
    
    var checked = 0;
    // 모든 체크 해제
    for (var r = 0; r < ds.getRowCount(); r++) {
        ds.setValue(r, "chk", "0");
    }
    
    var targetIndices = TARGET_INDICES;
    targetIndices.forEach(function(r) {
        var rowEl = gridEl.querySelector('[data-rowindex="' + r + '"]');
        if (rowEl) {
            var chkBox = rowEl.querySelector('.cl-grid-checkbox, [role="checkbox"], input[type="checkbox"], .cl-checkbox');
            if (chkBox) {
                chkBox.click();
                checked++;
            }
        }
    });
    try { grid.redraw(); } catch(e) {}
    return {checked: checked};
    """.replace("TARGET_INDICES", str([t["dsIndex"] for t in targets])))
    
    res = driver.execute_script(js)
    if res.get("error"):
        print(f"[check] 오류: {res['error']}")
        return 0
    print(f"[check] '접수 + 미상신' {res.get('checked')}건 체크 완료")
    return res.get("checked", 0)

def click_approval_request(driver) -> bool:
    js = js_wrap('var btn = inst.lookup("btnUpdateCancel3"); if(!btn) return {error:"btnUpdateCancel3 not found"}; btn.click(); return {ok:true};')
    res = driver.execute_script(js)
    if res.get("ok"):
        print("[approval] 승인요청 버튼 클릭 성공. 3초 대기...")
        time.sleep(3.0)
        return True
    return False

# 4) 결재선 강동휘(교무) -> 김경영(교감) 순차 추가 및 상신
def handle_approval_popup(driver) -> bool:
    # 4-1) 컨펌 경고 수락
    dismiss_confirm_alert(driver, "승인요청컨펌")
    time.sleep(2.0)
    
    # 4-2) [결재자지정] 클릭
    print("  -> [결재자지정] 클릭...")
    js_click_select = """
    var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
    var drftApp = instances.find(function(ai) {
        return ai && ai.app && ai.app.id === "edu/cm/wam/woa/pm/wam_woapm07_p00";
    });
    if (!drftApp) return false;
    var btn = drftApp.lookup("btnSelectSancr");
    if (btn) { btn.click(); return true; }
    return false;
    """
    driver.execute_script(js_click_select)
    time.sleep(3.0)
    
    # 4-3) 결재자 추가 헬퍼
    def add_sancr(name: str) -> bool:
        print(f"  -> 결재자 '{name}' 더블클릭 추가...")
        js_add = """
        var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
        var pop = instances.find(function(ai) {
            return ai && ai.app && ai.app.id === "edu/cm/wam/woa/pm/wam_woapm07_p04";
        });
        if (!pop) return {error: "p04 app not found"};
        
        var dsMain = pop.lookup("dsMain");
        var grdUserListFrom = pop.lookup("grdUserListFrom");
        var btnAdd = pop.lookup("btn1");
        if (!dsMain || !grdUserListFrom || !btnAdd) return {error: "ds/grid/btn not found"};
        
        var targetRow = -1;
        for (var i = 0; i < dsMain.getRowCount(); i++) {
            if (dsMain.getValue(i, "userNm") === "TARGET_NAME") {
                targetRow = i;
                break;
            }
        }
        if (targetRow === -1) return {error: "TARGET_NAME not found in dsMain"};
        
        var gridEl = document.getElementById("uuid-" + grdUserListFrom.uuid);
        var rowEl = gridEl.querySelector('[data-rowindex="' + targetRow + '"]');
        var targetSpan = null;
        var candidates = rowEl.querySelectorAll('span, div, td, a');
        for (var i = 0; i < candidates.length; i++) {
            if (candidates[i].innerText.trim() === "TARGET_NAME") {
                targetSpan = candidates[i];
                break;
            }
        }
        if (!targetSpan) return {error: "span with text TARGET_NAME not found"};
        
        targetSpan.click();
        var dblEvent = new MouseEvent('dblclick', { bubbles: true, cancelable: true, view: window });
        targetSpan.dispatchEvent(dblEvent);
        
        grdUserListFrom.selectRows([targetRow]);
        btnAdd.click();
        return {ok: true};
        """.replace("TARGET_NAME", name)
        
        r = driver.execute_script(js_add)
        if r.get("error"):
            print(f"    [오류] '{name}' 추가 실패: {r['error']}")
            return False
        print(f"    '{name}' 추가 완수")
        time.sleep(1.5)
        return True

    if add_sancr("강동휘") and add_sancr("김경영"):
        # 4-4) 결재선 저장 (btn4 클릭)
        print("  -> 결재선 저장...")
        js_save = """
        var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
        var pop = instances.find(function(ai) {
            return ai && ai.app && ai.app.id === "edu/cm/wam/woa/pm/wam_woapm07_p04";
        });
        if (!pop) return false;
        var btnSave = pop.lookup("btn4");
        if (btnSave) { btnSave.click(); return true; }
        return false;
        """
        driver.execute_script(js_save)
        time.sleep(2.5)
        dismiss_confirm_alert(driver, "p04저장후")
        
        # 4-5) 최종 상신 클릭
        print("  -> 최종 [상신] 클릭...")
        js_drft = """
        var instances = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
        var drftApp = instances.find(function(ai) {
            return ai && ai.app && ai.app.id === "edu/cm/wam/woa/pm/wam_woapm07_p00";
        });
        if (!drftApp) return false;
        var btnDrft = drftApp.lookup("btnDrft");
        if (btnDrft) { btnDrft.click(); return true; }
        return false;
        """
        driver.execute_script(js_drft)
        time.sleep(3.0)
        
        # 최종 모달들 순차 수락
        print("  -> 최종 모달창 일괄 수락...")
        for i in range(5):
            if dismiss_confirm_alert(driver, f"상신완료-{i+1}"):
                time.sleep(1.5)
            else:
                time.sleep(1.0)
                
        print("  -> [성공] 상신 최종 승인 완료")
        return True
    return False

# 메인 실행
def run(args):
    driver = attach(args.port)
    handle = find_neis_window(driver)
    driver.switch_to.window(handle)
    
    # 탭 활성화
    if not activate_tab(driver, "결석신고서관리"):
        print("[오류] '결석신고서관리' 탭을 활성화할 수 없습니다.")
        return
        
    if not click_search(driver):
        print("[오류] 조회를 실행하지 못했습니다.")
        return
        
    rows = scan_dataset(driver)
    print(f"전체 {len(rows)}건 조회됨:")
    for r in rows:
        print(f"  - {r.get('clsNo')}번 {r.get('stuFlnm')} | 처리상태: {r.get('eduActPrcsStsNm')} | 상신상태: {r.get('atrzStsNm')}")
        
    # 대상 분류
    daegi = [r for r in rows if r.get("eduActPrcsStsNm") == "접수대기"]
    misangsin = [r for r in rows if r.get("eduActPrcsStsNm") == "접수" and r.get("atrzStsNm") == "미상신"]
    
    print(f"\n* 접수대기 (접수 필요): {len(daegi)}건")
    for r in daegi:
        print(f"  -> {r.get('stuFlnm')}")
    print(f"* 접수+미상신 (상신 필요): {len(misangsin)}건")
    for r in misangsin:
        print(f"  -> {r.get('stuFlnm')}")
        
    if args.dry_run:
        category_rows, failures = inspect_absence_categories(driver, daegi)
        print_absence_category_table(category_rows)
        for row in category_rows:
            if not row["absenceCategory"].get("code"):
                failures.append(row.get("stuFlnm") or f"행 {row.get('dsIndex')}")
        if failures:
            print("[확인 필요] 결석 구분을 읽지 못했거나 빈칸인 대상: " + ", ".join(failures))
        print("\n(Dry-run) 실제 조작 없이 종료합니다.")
        return
        
    if not args.apply or args.confirm != "APPLY_NEIS":
        print("\n실반영하려면 --apply --confirm APPLY_NEIS 옵션이 필요합니다.")
        return

    # 접수 전에 모든 상세창에서 현재 구분을 읽고 표로 보여 준다. 빈칸이나 읽기 실패가
    # 하나라도 있으면 어떤 학생도 접수하지 않는다.
    category_rows, failures = inspect_absence_categories(driver, daegi)
    print_absence_category_table(category_rows)
    if failures:
        print("[중단] 결석 구분을 읽지 못한 대상이 있어 아무도 접수하지 않았습니다: " + ", ".join(failures))
        return
    missing = [row for row in category_rows if not row["absenceCategory"].get("code")]
    if missing:
        names = ", ".join(row.get("stuFlnm") or f"행 {row.get('dsIndex')}" for row in missing)
        print(f"[중단] 결석 구분이 빈 대상이 있어 아무도 접수하지 않았습니다: {names}")
        return
        
    # Step 3: 접수대기 건 접수 처리
    if daegi:
        print("\n=== [STEP 3] 접수대기 건 접수 처리 ===")
        failed_students = []
        for r in category_rows:
            name = r.get("stuFlnm")
            idx = r.get("dsIndex")
            print(f"\n  --- {name} (행 {idx}) 처리 ---")
            if click_student_name(driver, idx):
                if not process_detail_popup(driver, name):
                    failed_students.append(name)
            else:
                print(f"  [오류] {name} 클릭 실패")
                failed_students.append(name)

        if failed_students:
            print("[중단] 상세 처리에 실패한 대상이 있어 상신하지 않았습니다: " + ", ".join(failed_students))
            return
                
        # 재조회
        click_search(driver)
        time.sleep(2.0)
        rows = scan_dataset(driver)
        misangsin = [r for r in rows if r.get("eduActPrcsStsNm") == "접수" and r.get("atrzStsNm") == "미상신"]
        
    # Step 4: 결재선 상신
    if misangsin:
        print("\n=== [STEP 4] 일괄 승인요청 및 교무/교감 결재선 상신 ===")
        checked = check_rows_for_approval(driver, misangsin)
        if checked > 0:
            if click_approval_request(driver):
                handle_approval_popup(driver)
    else:
        print("\n승인요청 및 상신할 건이 없습니다.")

def main():
    parser = argparse.ArgumentParser(description="결석신고서 자동 접수/상신")
    parser.add_argument("--port", type=int, default=REMOTE_PORT)
    parser.add_argument("--dry-run", action="store_true", help="조회만 수행")
    parser.add_argument("--apply", action="store_true", help="실반영 실행")
    parser.add_argument("--confirm", help="APPLY_NEIS 입력 필수")
    args = parser.parse_args()
    
    if not args.dry_run and not args.apply:
        print("--dry-run 또는 --apply 를 지정하세요.")
        return
    run(args)

if __name__ == "__main__":
    main()
