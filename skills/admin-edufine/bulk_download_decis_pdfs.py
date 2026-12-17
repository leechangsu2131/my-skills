"""
2026학년도 에듀파인(K-에듀파인) 품의 문서 지출결의서 PDF 일괄 무인 다운로드 및 세부 품목 정밀 대조 모듈
- 1품의 N결의(다중 분할 결의) 전수 순회 및 무인 자동 다운로드
- start_OZUtil.createViewer 런타임 후킹으로 파일 저장 대화상자 100% 무인 우회
- 다운로드된 PDF 2페이지 「물품명세서」 PyMuPDF 파싱 & 개별 품목 1:1 정밀 대조표 자동 생성
"""
import argparse
import asyncio
import csv
import json
import os
import re
import sys
import urllib.request
import fitz
import websockets

CDP_HTTP = "http://127.0.0.1:9222"
DOWNLOAD_DIR = r"C:\Users\user\Downloads\지출결의"
SUMMARY_CSV = os.path.join(DOWNLOAD_DIR, "2026학년도_지출결의_총괄대조표.csv")
DETAIL_CSV = os.path.join(DOWNLOAD_DIR, "2026학년도_품목별_실제지출결의_정밀대조표.csv")
PLAN_JSON = os.path.join(DOWNLOAD_DIR, "all_decis_plan.json")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def clean_filename(s):
    s = re.sub(r'[\\/*?:"<>|]', "", str(s))
    return s.strip().replace(" ", "_")

APP_GETTER = (
    "(window._pApplication || window._application || "
    "(typeof nexacro !== 'undefined' && nexacro.getApplication ? nexacro.getApplication() : null))"
)

def get_klef_ws():
    tabs = json.loads(urllib.request.urlopen(f"{CDP_HTTP}/json", timeout=3).read())
    for t in tabs:
        if t.get('type') == 'page' and 'klef' in t.get('url', ''):
            return t.get('webSocketDebuggerUrl')
    return None

async def ensure_pumui_frame(ws, next_id):
    """품의목록(A00FAA0104001002) 프레임이 열려 있는지 확인하고, 없으면 학교회계로 전환 후 연다."""
    state = await eval_js(ws, next_id(), f"""
    (function(){{
        try{{
            var app = {APP_GETTER};
            if(!app || !app.mainframe) return 'no_app';
            var sh = app.mainframe.MainVFrameSet.SubHFrameSet;
            var wf = sh.WorkVFrameSet.WorkFrame;
            for(var i=0; i<wf.all.length; i++){{
                if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{
                    var f = wf.all[i].form;
                    if(f && f.divWork && f.divWork.form && f.divWork.form.divAuth01 && f.divWork.form.divAuth01.form.btnExpdCnsulOutpt){{
                        return 'ready';
                    }}
                }}
            }}
            try{{
                var mf = sh.MainFrame;
                for(var k in mf){{ if(/^noticePopup/.test(k) && mf[k] && mf[k].destroy) mf[k].destroy(); }}
            }}catch(e){{}}
            var top = app.mainframe.MainVFrameSet.TopFrame;
            var cbo = top.form.cboJobList;
            if(cbo && cbo.value !== 'A00FA'){{
                cbo.set_value('A00FA');
                top.form.cboJobList_onitemchanged(cbo, new nexacro.ItemChangeEventInfo(cbo,'onitemchanged',0,0,0,'A00FA'));
                return 'switched';
            }}
            sh.LeftFrame.form.gfnOpenMenu('A00FAA0104001002');
            return 'opening';
        }}catch(e){{ return 'err:' + e.message; }}
    }})()
    """)
    if state == 'ready':
        return True
    if state in ('no_app', None) or str(state).startswith('err:'):
        print(f"오류: K-에듀파인 메인 앱이 준비되지 않았습니다 ({state}). 로그인 상태를 확인하세요.")
        return False
    if state == 'switched':
        await asyncio.sleep(3.5)
        await eval_js(ws, next_id(), f"""
        (function(){{
            try{{
                var app = {APP_GETTER};
                app.mainframe.MainVFrameSet.SubHFrameSet.LeftFrame.form.gfnOpenMenu('A00FAA0104001002');
            }}catch(e){{}}
        }})()
        """)
    for _ in range(15):
        await asyncio.sleep(1.0)
        ok = await eval_js(ws, next_id(), f"""
        (function(){{
            try{{
                var app = {APP_GETTER};
                var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                for(var i=0; i<wf.all.length; i++){{
                    if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{
                        var f = wf.all[i].form;
                        if(f && f.divWork && f.divWork.form && f.divWork.form.divAuth01 && f.divWork.form.divAuth01.form.btnExpdCnsulOutpt){{
                            return true;
                        }}
                    }}
                }}
            }}catch(e){{}}
            return false;
        }})()
        """)
        if ok:
            return True
    print("오류: 품의목록(A00FAA0104001002) 화면을 열지 못했습니다.")
    return False

async def cdp_call(ws, mid, method, params=None):
    cmd = {"id": mid, "method": method}
    if params:
        cmd["params"] = params
    await ws.send(json.dumps(cmd))
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=30)
        data = json.loads(raw)
        if data.get("id") == mid:
            return data

async def eval_js(ws, mid, expr, await_promise=False):
    params = {"expression": expr, "returnByValue": True}
    if await_promise:
        params["awaitPromise"] = True
    r = await cdp_call(ws, mid, "Runtime.evaluate", params)
    return r.get("result", {}).get("result", {}).get("value")

async def close_all_popups(ws, mid):
    await eval_js(ws, mid, """
    (function(){
        try{
            var popups = nexacro.getPopupFrames();
            for(var k in popups){
                if(k !== '_idArray' && k !== '_idxMap' && k !== 'length'){
                    try{ popups[k].form.close(); }catch(e){}
                }
            }
        }catch(e){}
    })()
    """)

async def inspect_columns(ws, next_id):
    """데이터셋 열 ID·행수·비어있지 않은 행수와 그리드 헤더 바인딩만 출력한다(값 출력 금지)."""
    if not await ensure_pumui_frame(ws, next_id):
        return False

    await eval_js(ws, next_id(), f"""
    (function(){{
        try{{
            var app = {APP_GETTER};
            var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
            var frame = null;
            for(var i=0; i<wf.all.length; i++){{
                if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
            }}
            if(!frame) return 'no_frame';
            var form = frame.form;
            var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
            var targetForm = btn.onclick._user_handlers[0].target;
            var sf = targetForm.divSearch.form || targetForm.divSearch;
            sf.calCnsulBeginDte.set_value('20260301');
            sf.calCnsulEndDte.set_value('20261231');
            targetForm.fnSearch();
            return 'searched';
        }}catch(e){{ return 'err:'+e.message; }}
    }})()
    """)
    await asyncio.sleep(3.5)

    inspect_js_lib = """
        function walkForm(rootForm, label) {
            var datasets = [];
            var grids = [];
            var seenObj = [];
            function hasSeen(o) {
                for (var i = 0; i < seenObj.length; i++) { if (seenObj[i] === o) return true; }
                seenObj.push(o);
                return false;
            }
            function visit(obj, path, depth) {
                if (!obj || typeof obj !== 'object' || depth > 4 || hasSeen(obj)) return;
                for (var k in obj) {
                    if (k === 'parent' || k === '_parent' || k === 'owner' || k === '_control_element') continue;
                    var v;
                    try { v = obj[k]; } catch(e) { continue; }
                    if (!v || typeof v !== 'object') continue;
                    if (typeof v.getColCount === 'function' && typeof v.getColID === 'function' && typeof v.getColumn === 'function') {
                        var cols = [];
                        var cc = v.getColCount();
                        var rc = v.rowcount || 0;
                        for (var c = 0; c < cc; c++) {
                            var cid = v.getColID(c);
                            var nonEmpty = 0;
                            for (var r = 0; r < rc; r++) {
                                var val = v.getColumn(r, cid);
                                if (val !== null && val !== undefined && String(val).trim() !== '') nonEmpty++;
                            }
                            cols.push({id: cid, nonEmpty: nonEmpty});
                        }
                        datasets.push({name: path + '.' + k, rowcount: rc, cols: cols});
                    } else if (typeof v.getCellCount === 'function' && typeof v.getBindDataset === 'function' && typeof v.getCellProperty === 'function') {
                        var bds = null;
                        try { bds = v.getBindDataset(); } catch(e) {}
                        var bdsName = bds ? (bds.name || bds.id || '') : '';
                        var gcols = [];
                        var hc = v.getCellCount('head');
                        var bc = v.getCellCount('body');
                        var n = Math.max(hc, bc);
                        for (var ci = 0; ci < n; ci++) {
                            var ht = ci < hc ? (v.getCellProperty('head', ci, 'text') || '') : '';
                            var bt = ci < bc ? (v.getCellProperty('body', ci, 'text') || '') : '';
                            gcols.push({idx: ci, head: String(ht), bind: String(bt)});
                        }
                        grids.push({name: path + '.' + k, binddataset: bdsName, cols: gcols});
                    } else if (v.form && typeof v.form === 'object') {
                        visit(v.form, path + '.' + k + '.form', depth + 1);
                    }
                }
            }
            visit(rootForm, label, 0);
            return {datasets: datasets, grids: grids};
        }
    """

    main_schema_raw = await eval_js(ws, next_id(), f"""
    (function(){{
        try{{
            {inspect_js_lib}
            var app = {APP_GETTER};
            var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
            var frame = null;
            for(var i=0; i<wf.all.length; i++){{
                if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
            }}
            var form = frame.form;
            var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
            var targetForm = btn.onclick._user_handlers[0].target;
            var out = walkForm(targetForm, 'targetForm');
            var ds = targetForm.dsMain;
            var samples = [];
            for(var i=0; i<ds.rowcount; i++){{
                if(ds.getColumn(i, 'sclExpdStsSeNm') === '원인행위' && ds.getColumn(i, 'sclCaatNo')){{
                    samples.push({{
                        isLee: ds.getColumn(i, 'cnsulManId') === 'lee2131',
                        no: ds.getColumn(i, 'sclCnsulNo') || '',
                        caat: ds.getColumn(i, 'sclCaatNo') || '',
                        doc: String(ds.getColumn(i, 'confmDocSn') || '')
                    }});
                }}
            }}
            samples.sort(function(a, b){{ return (b.isLee ? 1 : 0) - (a.isLee ? 1 : 0); }});
            var menus = [];
            try{{
                var lf = app.mainframe.MainVFrameSet.SubHFrameSet.LeftFrame.form;
                var mds = lf.dsMenu || app.gdsMenu;
                if(mds){{
                    for(var r=0; r<mds.rowcount; r++){{
                        var nm = String(mds.getColumn(r, 'menuNm') || mds.getColumn(r, 'MENU_NM') || '');
                        var id = String(mds.getColumn(r, 'menuId') || mds.getColumn(r, 'MENU_ID') || '');
                        if(/지출|실적|결의|품의/.test(nm)) menus.push({{id: id, nm: nm}});
                    }}
                }}
            }}catch(e){{}}
            return JSON.stringify({{schema: out, samples: samples.slice(0, 15), menus: menus}});
        }}catch(e){{ return JSON.stringify({{error: e.message}}); }}
    }})()
    """)
    main_info = json.loads(main_schema_raw)
    if main_info.get("error"):
        print(f"오류(품의목록 스키마 조회): {main_info['error']}")
        return False

    print("=== [품의목록] 데이터셋 열 목록 ===")
    for ds_info in main_info["schema"]["datasets"]:
        print(f"- {ds_info['name']} (rows={ds_info['rowcount']}, cols={len(ds_info['cols'])})")
        for c in ds_info["cols"]:
            print(f"    {c['id']} (nonEmpty={c['nonEmpty']})")
    print("=== [품의목록] 그리드 헤더-열 바인딩 ===")
    for g_info in main_info["schema"]["grids"]:
        print(f"- {g_info['name']} (bind={g_info['binddataset']})")
        for c in g_info["cols"]:
            print(f"    [{c['idx']}] head={c['head']} -> {c['bind']}")

    if main_info.get("menus"):
        print("\n=== [학교회계 관련 메뉴 목록] ===")
        for m in main_info["menus"]:
            print(f"    {m['id']} : {m['nm']}")

    samples = main_info.get("samples") or []
    if samples:
        pop_info = None
        for samp in samples:
            await close_all_popups(ws, next_id())
            await asyncio.sleep(0.3)
            await eval_js(ws, next_id(), f"""
            (function(){{
                try{{
                    var app = {APP_GETTER};
                    var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                    var frame = null;
                    for(var i=0; i<wf.all.length; i++){{
                        if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
                    }}
                    var form = frame.form;
                    var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
                    var targetForm = btn.onclick._user_handlers[0].target;
                    targetForm.dsPopParam.setColumn(0,"cddcSeCd","R10");
                    targetForm.dsPopParam.setColumn(0,"accnutSeCd","2");
                    targetForm.dsPopParam.setColumn(0,"accnutYr","2026");
                    targetForm.dsPopParam.setColumn(0,"instCd","R100006630");
                    targetForm.dsPopParam.setColumn(0,"searchSe","cnsul");
                    targetForm.dsPopParam.setColumn(0,"searchSe2","pacmOut");
                    targetForm.dsPopParam.setColumn(0,"searchNo",{json.dumps(samp['no'])});
                    targetForm.dsPopParam.setColumn(0,"sclCaatNo",{json.dumps(samp['caat'])});
                    targetForm.dsPopParam.setColumn(0,"sclPacmNo","");
                    targetForm.dsPopParam.setColumn(0,"confmDocSn",{json.dumps(samp['doc'])});
                    var oArg = {{paramDataset: targetForm.dsPopParam}};
                    var oOption = {{title: "지출진행상태", popuptype: "modal"}};
                    targetForm.gfnOpenPopup("FADMANGECLI003P01", "fadmangecli::FADMANGECLI003P01.xfdl", oArg, "fnPopupCallback", oOption);
                    return 'ok';
                }}catch(e){{ return 'err:'+e.message; }}
            }})()
            """)
            await asyncio.sleep(2.0)

            pop_schema_raw = await eval_js(ws, next_id(), f"""
            (function(){{
                try{{
                    {inspect_js_lib}
                    var pf = nexacro.getPopupFrames()["FADMANGECLI003P01"];
                    if(!pf || !pf.form) return JSON.stringify({{error: 'no_popup'}});
                    var decisRows = (pf.form.dsDecis && pf.form.dsDecis.rowcount) || 0;
                    return JSON.stringify({{decisRows: decisRows, schema: walkForm(pf.form, 'FADMANGECLI003P01')}});
                }}catch(e){{ return JSON.stringify({{error: e.message}}); }}
            }})()
            """)
            await close_all_popups(ws, next_id())
            pop_info = json.loads(pop_schema_raw)
            if not pop_info.get("error") and pop_info.get("decisRows", 0) > 0:
                break

        if not pop_info or pop_info.get("error"):
            print(f"오류(지출진행상태 스키마 조회): {pop_info.get('error') if pop_info else 'none'}")
        else:
            print("\n=== [지출진행상태 팝업] 데이터셋 열 목록 ===")
            for ds_info in pop_info["schema"]["datasets"]:
                print(f"- {ds_info['name']} (rows={ds_info['rowcount']}, cols={len(ds_info['cols'])})")
                for c in ds_info["cols"]:
                    print(f"    {c['id']} (nonEmpty={c['nonEmpty']})")
            print("=== [지출진행상태 팝업] 그리드 헤더-열 바인딩 ===")
            for g_info in pop_info["schema"]["grids"]:
                print(f"- {g_info['name']} (bind={g_info['binddataset']})")
                for c in g_info["cols"]:
                    print(f"    [{c['idx']}] head={c['head']} -> {c['bind']}")
    else:
        print("안내: 원인행위/원인행위번호가 있는 샘플 행을 찾지 못해 지출진행상태 팝업은 열지 않았습니다.")

    if samples:
        samp = samples[0]
        wrtg_schema_raw = await eval_js(ws, next_id(), f"""
        (async function(){{
            try{{
                var app = {APP_GETTER};
                var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                var frame = null;
                for(var i=0; i<wf.all.length; i++){{
                    if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
                }}
                var targetForm = frame.form.divWork.form.divAuth01.form.btnExpdCnsulOutpt.onclick._user_handlers[0].target;
                function mkDs(name, cols){{
                    var d = targetForm[name];
                    if(!d){{ d = new Dataset(name, targetForm); targetForm.addChild(name, d); }}
                    d.clear();
                    d.set_useclientlayout(false);
                    cols.forEach(function(c){{ d.addColumn(c, 'STRING', 256); }});
                    return d;
                }}
                var inDs = mkDs('_colInWrtg', ['cddcSeCd','accnutSeCd','instCd','accnutYr','sclCnsulNo','transactionType','menuId']);
                inDs.addRow();
                inDs.setColumn(0,'cddcSeCd','R10');
                inDs.setColumn(0,'accnutSeCd','2');
                inDs.setColumn(0,'accnutYr','2026');
                inDs.setColumn(0,'instCd','R100006630');
                inDs.setColumn(0,'sclCnsulNo',{json.dumps(samp['no'])});
                inDs.setColumn(0,'transactionType','L');
                inDs.setColumn(0,'menuId','FADMANGECLI001M01');
                var outC = mkDs('_colOutCnsul', []);
                var outB = mkDs('_colOutBgt', []);
                var outP = mkDs('_colOutPrdlst', []);
                await new Promise(function(resolve){{
                    targetForm._colWrtgCb = function(sid, errCd){{ delete targetForm._colWrtgCb; resolve(errCd); }};
                    targetForm.gfnTransaction('colWrtg', 'edu::fad/mang/excn/selectExpdCnsulWrtgList.do', 'dsInSrchParam=_colInWrtg', '_colOutCnsul=dsCnsulResult _colOutBgt=dsBgtDtlResult _colOutPrdlst=dsPrdlstDtlResult', '', '_colWrtgCb', true);
                }});
                function summarize(dsObj, label){{
                    var cols = [];
                    var cc = dsObj.getColCount();
                    var rc = dsObj.rowcount || 0;
                    for(var c=0; c<cc; c++){{
                        var cid = dsObj.getColID(c);
                        var ne = 0;
                        for(var r=0; r<rc; r++){{
                            var val = dsObj.getColumn(r, cid);
                            if(val !== null && val !== undefined && String(val).trim() !== '') ne++;
                        }}
                        cols.push({{id: cid, nonEmpty: ne}});
                    }}
                    return {{name: label, rowcount: rc, cols: cols}};
                }}
                return JSON.stringify({{datasets: [
                    summarize(outC, 'selectExpdCnsulWrtgList.dsCnsulResult'),
                    summarize(outB, 'selectExpdCnsulWrtgList.dsBgtDtlResult'),
                    summarize(outP, 'selectExpdCnsulWrtgList.dsPrdlstDtlResult')
                ]}});
            }}catch(e){{ return JSON.stringify({{error: e.message}}); }}
        }})()
        """, await_promise=True)
        wrtg_info = json.loads(wrtg_schema_raw)
        if not wrtg_info.get("error"):
            print("\n=== [품의상세(예산·품목)] 데이터셋 열 목록 ===")
            for ds_info in wrtg_info["datasets"]:
                print(f"- {ds_info['name']} (rows={ds_info['rowcount']}, cols={len(ds_info['cols'])})")
                for c in ds_info["cols"]:
                    print(f"    {c['id']} (nonEmpty={c['nonEmpty']})")
    return True

async def collect_pumui_and_decis(ws, next_id, summary_only=False):
    """품의목록 조회 후 이창수(lee2131)의 모든 지출결의(다중 결의 포함) 수집"""
    if not await ensure_pumui_frame(ws, next_id):
        return []
    print("▶ [1단계] 품의목록 조회 기간(20260301~20261231) 설정 및 검색...")
    await eval_js(ws, next_id(), f"""
    (function(){{
        try{{
            var app = {APP_GETTER};
            var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
            var frame = null;
            for(var i=0; i<wf.all.length; i++){{
                if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
            }}
            if(!frame) return 'no_pumui_frame';
            var form = frame.form;
            var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
            var targetForm = btn.onclick._user_handlers[0].target;
            
            var sf = targetForm.divSearch.form || targetForm.divSearch;
            sf.calCnsulBeginDte.set_value('20260301');
            sf.calCnsulEndDte.set_value('20261231');
            targetForm.fnSearch();
            return 'search_triggered';
        }}catch(e){{ return 'err:'+e.message; }}
    }})()
    """)
    await asyncio.sleep(3.5)

    items_raw = await eval_js(ws, next_id(), f"""
    (function(){{
        var app = {APP_GETTER};
        var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
        var frame = null;
        for(var i=0; i<wf.all.length; i++){{
            if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
        }}
        var form = frame.form;
        var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
        var targetForm = btn.onclick._user_handlers[0].target;
        var ds = targetForm.dsMain;
        
        var items = [];
        for(var i=0; i<ds.rowcount; i++){{
            if(ds.getColumn(i, 'cnsulManId') === 'lee2131'){{
                var sts = ds.getColumn(i, 'sclExpdStsSeNm');
                var cAmt = ds.getColumn(i, 'cnsulAmt');
                var caatAmt = ds.getColumn(i, 'sclCaatAmt');
                items.push({{
                    rowIdx: i,
                    seq: ds.getColumn(i, 'sclCnsulSeq'),
                    no: ds.getColumn(i, 'sclCnsulNo'),
                    caatNo: ds.getColumn(i, 'sclCaatNo') || '',
                    dte: ds.getColumn(i, 'cnsulDte'),
                    sj: ds.getColumn(i, 'sj'),
                    sts: sts,
                    cnsulAmt: typeof cAmt === 'object' ? (cAmt.hi || 0) : cAmt,
                    caatAmt: typeof caatAmt === 'object' ? (caatAmt.hi || 0) : caatAmt,
                    confmDocSn: ds.getColumn(i, 'confmDocSn')
                }});
            }}
        }}
        return JSON.stringify(items);
    }})()
    """)
    all_items = json.loads(items_raw)
    target_items = [it for it in all_items if it['sts'] == '원인행위' and it['caatNo']]
    print(f"  → 원인행위/결의 대상 품의 총 {len(target_items)}건 수집 완료")

    print("\n▶ [2단계] 각 품의별 지출결의(다중 분할결의) 및 예산 세부항목 전수 스캔...")
    decis_plan = []
    for it in target_items:
        await close_all_popups(ws, next_id())
        await asyncio.sleep(0.3)

        # 품의상세(예산·품목)에서 세부항목(detlIem) 조회 (읽기 전용 트랜잭션)
        wrtg_raw = await eval_js(ws, next_id(), f"""
        (async function(){{
            try{{
                var app = {APP_GETTER};
                var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                var frame = null;
                for(var i=0; i<wf.all.length; i++){{
                    if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
                }}
                var targetForm = frame.form.divWork.form.divAuth01.form.btnExpdCnsulOutpt.onclick._user_handlers[0].target;
                function mkDs(name, cols){{
                    var d = targetForm[name];
                    if(!d){{ d = new Dataset(name, targetForm); targetForm.addChild(name, d); }}
                    d.clear();
                    d.set_useclientlayout(false);
                    cols.forEach(function(c){{ d.addColumn(c, 'STRING', 256); }});
                    return d;
                }}
                var inDs = mkDs('_pumuiWrtgIn', ['cddcSeCd','accnutSeCd','instCd','accnutYr','sclCnsulNo','transactionType','menuId']);
                inDs.addRow();
                inDs.setColumn(0,'cddcSeCd','R10');
                inDs.setColumn(0,'accnutSeCd','2');
                inDs.setColumn(0,'accnutYr','2026');
                inDs.setColumn(0,'instCd','R100006630');
                inDs.setColumn(0,'sclCnsulNo',{json.dumps(it['no'])});
                inDs.setColumn(0,'transactionType','L');
                inDs.setColumn(0,'menuId','FADMANGECLI001M01');
                var outB = mkDs('_pumuiBgtOut', []);
                var outP = mkDs('_pumuiPrdlstOut', []);
                await new Promise(function(resolve){{
                    targetForm._pumuiWrtgCb = function(sid, errCd){{ delete targetForm._pumuiWrtgCb; resolve(errCd); }};
                    targetForm.gfnTransaction('pumuiWrtg', 'edu::fad/mang/excn/selectExpdCnsulWrtgList.do', 'dsInSrchParam=_pumuiWrtgIn', '_pumuiBgtOut=dsBgtDtlResult _pumuiPrdlstOut=dsPrdlstDtlResult', '', '_pumuiWrtgCb', true);
                }});
                var bgtDetails = [];
                for(var r=0; r<outB.rowcount; r++){{
                    bgtDetails.push({{
                        aebgtSn: String(outB.getColumn(r, 'aebgtSn') || ''),
                        detlIemCd: String(outB.getColumn(r, 'detlIemCd') || ''),
                        detlIem: String(outB.getColumn(r, 'detlIem') || '').trim()
                    }});
                }}
                var prdlstDetails = [];
                for(var r=0; r<outP.rowcount; r++){{
                    var eAmt = outP.getColumn(r, 'expectAmt');
                    prdlstDetails.push({{
                        aebgtSn: String(outP.getColumn(r, 'aebgtSn') || ''),
                        detlIemCd: String(outP.getColumn(r, 'detlIemCd') || ''),
                        prdlstCn: String(outP.getColumn(r, 'prdlstCn') || '').trim(),
                        expectAmt: typeof eAmt === 'object' ? (eAmt.hi || 0) : (Number(eAmt) || 0)
                    }});
                }}
                return JSON.stringify({{bgtDetails: bgtDetails, prdlstDetails: prdlstDetails}});
            }}catch(e){{ return JSON.stringify({{error: e.message, bgtDetails: [], prdlstDetails: []}}); }}
        }})()
        """, await_promise=True)
        wrtg_data = json.loads(wrtg_raw) if wrtg_raw else {}
        it['bgtDetails'] = wrtg_data.get('bgtDetails', [])
        it['prdlstDetails'] = wrtg_data.get('prdlstDetails', [])

        # 지출진행상태 팝업 열기
        await eval_js(ws, next_id(), f"""
        (function(){{
            try{{
                var app = {APP_GETTER};
                var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                var frame = null;
                for(var i=0; i<wf.all.length; i++){{
                    if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
                }}
                var form = frame.form;
                var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
                var targetForm = btn.onclick._user_handlers[0].target;
                
                targetForm.dsPopParam.setColumn(0,"cddcSeCd","R10");
                targetForm.dsPopParam.setColumn(0,"accnutSeCd","2");
                targetForm.dsPopParam.setColumn(0,"accnutYr","2026");
                targetForm.dsPopParam.setColumn(0,"instCd","R100006630");
                targetForm.dsPopParam.setColumn(0,"searchSe","cnsul");
                targetForm.dsPopParam.setColumn(0,"searchSe2","pacmOut");
                targetForm.dsPopParam.setColumn(0,"searchNo",{json.dumps(it['no'])});
                targetForm.dsPopParam.setColumn(0,"sclCaatNo",{json.dumps(it['caatNo'])});
                targetForm.dsPopParam.setColumn(0,"sclPacmNo","");
                targetForm.dsPopParam.setColumn(0,"confmDocSn",{json.dumps(str(it['confmDocSn']))});
                
                var oArg = {{paramDataset: targetForm.dsPopParam}};
                var oOption = {{title: "지출진행상태", popuptype: "modal"}};
                targetForm.gfnOpenPopup("FADMANGECLI003P01", "fadmangecli::FADMANGECLI003P01.xfdl", oArg, "fnPopupCallback", oOption);
                return 'ok';
            }}catch(e){{ return 'err:'+e.message; }}
        }})()
        """)
        await asyncio.sleep(1.8)

        p_data_raw = await eval_js(ws, next_id(), """
        (function(){
            try{
                var pf = nexacro.getPopupFrames()["FADMANGECLI003P01"];
                if(!pf || !pf.form) return JSON.stringify({count: 0, rows: []});
                var pForm = pf.form;
                var dsD = pForm.dsDecis;
                if(!dsD || dsD.rowcount === 0) return JSON.stringify({count: 0, rows: []});

                var dsCn = pForm.dsCnsul;
                var cnsulTy = '';
                if(dsCn && dsCn.rowcount > 0){
                    cnsulTy = String(dsCn.getColumn(0, 'sclExpdTyCdNm1') || dsCn.getColumn(0, 'sclExpdTyCdNm') || '').trim();
                }
                var dsCa = pForm.dsCaat;
                var caatTyByNo = {};
                var fallbackCaatTy = '';
                if(dsCa && dsCa.rowcount > 0){
                    for(var c=0; c<dsCa.rowcount; c++){
                        var cTy = String(dsCa.getColumn(c, 'sclExpdTyCdNm1') || dsCa.getColumn(c, 'sclExpdTyCdNm') || '').trim();
                        var cNo = String(dsCa.getColumn(c, 'sclCaatNo') || '').trim();
                        if(cTy && !fallbackCaatTy) fallbackCaatTy = cTy;
                        if(cNo && cTy) caatTyByNo[cNo] = cTy;
                    }
                }
                var defaultTy = cnsulTy || fallbackCaatTy;

                var rows = [];
                for(var i=0; i<dsD.rowcount; i++){
                    var amt = dsD.getColumn(i, 'decisAmt');
                    var caatNo = String(dsD.getColumn(i, 'sclCaatNo') || '').trim();
                    rows.push({
                        rowIdx: i,
                        sclExresNo: dsD.getColumn(i, 'sclExresNo'),
                        sclExresSeq: dsD.getColumn(i, 'sclExresSeq'),
                        decisDte: dsD.getColumn(i, 'decisDte'),
                        decisAmt: typeof amt === 'object' ? amt.hi : amt,
                        sclExpdStsSeNm: String(dsD.getColumn(i, 'sclExpdStsSeNm') || '').trim(),
                        workType: caatTyByNo[caatNo] || defaultTy,
                        sclCaatNo: dsD.getColumn(i, 'sclCaatNo'),
                        chgSn: dsD.getColumn(i, 'chgSn'),
                        confmDocSn: dsD.getColumn(i, 'confmDocSn'),
                        cddcSeCd: dsD.getColumn(i, 'cddcSeCd'),
                        accnutSeCd: dsD.getColumn(i, 'accnutSeCd'),
                        accnutYr: dsD.getColumn(i, 'accnutYr'),
                        instCd: dsD.getColumn(i, 'instCd')
                    });
                }
                return JSON.stringify({count: dsD.rowcount, workType: defaultTy, rows: rows});
            }catch(e){ return JSON.stringify({error: e.message}); }
        })()
        """)
        p_data = json.loads(p_data_raw)
        decis_rows = p_data.get('rows', [])
        it['workType'] = p_data.get('workType', '')
        tot_decis = sum(r['decisAmt'] for r in decis_rows)
        if summary_only:
            print(f"  [{it['seq']}] 결의 {len(decis_rows)}건")
        else:
            print(f"  [{it['seq']}] {it['sj'][:28]} | 품의:{it['cnsulAmt']:,}원 | 결의:{tot_decis:,}원 ({len(decis_rows)}건)")
        for dr in decis_rows:
            decis_plan.append({"pumui": it, "decis": dr})

    with open(PLAN_JSON, "w", encoding="utf-8") as f:
        json.dump(decis_plan, f, ensure_ascii=False, indent=2)
    print(f"  → 총 {len(decis_plan)}건의 전체 지출결의 플랜 생성 완료\n")
    return decis_plan

async def download_all_decis(ws, next_id, decis_plan, summary_only=False):
    """모든 지출결의서 PDF 일괄 무인 다운로드 (OZ Viewer Hook)"""
    print("="*75)
    print(f"🚀 [3단계] 지출결의서 PDF {len(decis_plan)}건 무인 다운로드 진행...")
    print("="*75)

    by_pumui = {}
    for item in decis_plan:
        p_seq = item['pumui']['seq']
        if p_seq not in by_pumui:
            by_pumui[p_seq] = {"pumui": item['pumui'], "decisList": []}
        by_pumui[p_seq]["decisList"].append(item['decis'])

    skipped_existing = 0
    newly_downloaded = 0
    for p_seq, p_group in by_pumui.items():
        pumui = p_group['pumui']
        decis_list = p_group['decisList']

        needed = []
        for d in decis_list:
            clean_sj = clean_filename(pumui['sj'][:16])
            clean_exres = clean_filename(d['sclExresSeq'])
            target_filename = f"{d['decisDte']}_{pumui['seq']}_{clean_exres}_{clean_sj}_{d['decisAmt']}원.pdf"
            full_path = os.path.join(DOWNLOAD_DIR, target_filename)

            if os.path.exists(full_path) and os.path.getsize(full_path) > 10000:
                skipped_existing += 1
                d['target_file'] = target_filename
            else:
                d['target_file'] = target_filename
                needed.append(d)

        if not needed:
            continue

        await close_all_popups(ws, next_id())
        await asyncio.sleep(0.4)

        # 지출진행상태 팝업 열기
        await eval_js(ws, next_id(), f"""
        (function(){{
            try{{
                var app = {APP_GETTER};
                var wf = app.mainframe.MainVFrameSet.SubHFrameSet.WorkVFrameSet.WorkFrame;
                var frame = null;
                for(var i=0; i<wf.all.length; i++){{
                    if(wf.all[i].name.indexOf('A00FAA0104001002') >= 0){{ frame = wf.all[i]; break; }}
                }}
                var form = frame.form;
                var btn = form.divWork.form.divAuth01.form.btnExpdCnsulOutpt;
                var targetForm = btn.onclick._user_handlers[0].target;
                
                targetForm.dsPopParam.setColumn(0,"cddcSeCd","R10");
                targetForm.dsPopParam.setColumn(0,"accnutSeCd","2");
                targetForm.dsPopParam.setColumn(0,"accnutYr","2026");
                targetForm.dsPopParam.setColumn(0,"instCd","R100006630");
                targetForm.dsPopParam.setColumn(0,"searchSe","cnsul");
                targetForm.dsPopParam.setColumn(0,"searchSe2","pacmOut");
                targetForm.dsPopParam.setColumn(0,"searchNo",{json.dumps(pumui['no'])});
                targetForm.dsPopParam.setColumn(0,"sclCaatNo",{json.dumps(pumui['caatNo'] or '')});
                targetForm.dsPopParam.setColumn(0,"sclPacmNo","");
                targetForm.dsPopParam.setColumn(0,"confmDocSn",{json.dumps(str(pumui['confmDocSn']))});
                
                var oArg = {{paramDataset: targetForm.dsPopParam}};
                var oOption = {{title: "지출진행상태", popuptype: "modal"}};
                targetForm.gfnOpenPopup("FADMANGECLI003P01", "fadmangecli::FADMANGECLI003P01.xfdl", oArg, "fnPopupCallback", oOption);
                return 'ok';
            }}catch(e){{ return 'err:'+e.message; }}
        }})()
        """)
        await asyncio.sleep(2.2)

        for d in needed:
            row_idx = d['rowIdx']
            target_filename = d['target_file']
            full_file_path = os.path.join(DOWNLOAD_DIR, target_filename)

            # 리포트 팝업 모달 열기
            await eval_js(ws, next_id(), f"""
            (function(){{
                try{{
                    var pf = nexacro.getPopupFrames()["FADMANGECLI003P01"];
                    if(!pf || !pf.form) return 'no_popup';
                    var pForm = pf.form;
                    var nRow = {row_idx};
                    var displayname = "지출결의서 출력";
                    var exportFilename = "지출결의서 출력";
                    var reportFilePath = "/f/fad/mang/exre";
                    var reportFileName = "FADMANGEXRE008R01";
                    var odiFileName = "FADMANGEXRE008R01";
                    
                    pForm.dsOzParam.setColumn(0, "selngChitYn", "N");
                    pForm.dsOzParam.setColumn(0, "cddcSeCd", pForm.dsDecis.getColumn(nRow, "cddcSeCd"));
                    pForm.dsOzParam.setColumn(0, "accnutSeCd", pForm.dsDecis.getColumn(nRow, "accnutSeCd"));
                    pForm.dsOzParam.setColumn(0, "accnutYr", pForm.dsDecis.getColumn(nRow, "accnutYr"));
                    pForm.dsOzParam.setColumn(0, "instCd", pForm.dsDecis.getColumn(nRow, "instCd"));
                    pForm.dsOzParam.setColumn(0, "sclCaatNo", pForm.dsDecis.getColumn(nRow, "sclCaatNo"));
                    pForm.dsOzParam.setColumn(0, "sclExresNo", pForm.dsDecis.getColumn(nRow, "sclExresNo"));
                    pForm.dsOzParam.setColumn(0, "chgSn", pForm.dsDecis.getColumn(nRow, "chgSn"));
                    pForm.dsOzParam.setColumn(0, "confmDocSn", pForm.dsDecis.getColumn(nRow, "confmDocSn"));
                    pForm.dsOzParam.setColumn(0, "printerNm", pForm.gfnGetUserInfo("userNm"));
                    pForm.dsOzParam.setColumn(0, "sanctnRequstYn", "N");
                    
                    var arrParam = pForm.gfnMakeReportParam(pForm.dsOzParam);
                    var reportListInfo = {{
                        concatPageYn: "N",
                        showSubReportYn: "N",
                        barcodePrintYn: "Y",
                        barcodeInfo: {{barcodePaperOrientation: "V"}},
                        reportList: [{{
                            displayname: displayname,
                            exportFilename: exportFilename,
                            reportFilePath: reportFilePath,
                            reportFileName: reportFileName,
                            dataInfo: [{{odiFileName: odiFileName, csvParamName: "", csvData: ""}}],
                            param: arrParam
                        }}]
                    }};
                    
                    var oArg = {{reportListInfo: reportListInfo}};
                    var oOption = {{popuptype: "modal", title: displayname, width: 1000, height: 700, resize: true}};
                    pForm.gfnOpenPopup("reportPopupModal", "common::commonReport.xfdl", oArg, "fnPopupCallback", oOption);
                    return 'ok';
                }}catch(e){{ return 'err:'+e.message; }}
            }})()
            """)

            # 렌더링 대기
            for wait_i in range(12):
                await asyncio.sleep(1)
                v_pg = await eval_js(ws, next_id(), """
                (function(){
                    try{
                        var iframe = document.querySelector('iframe[src*="ozhviewer.jsp"]');
                        if(!iframe) return 'no';
                        var win = iframe.contentWindow;
                        if(!win.OZViewer) return 'no';
                        var p = win.OZViewer.GetInformation("TOTAL_PAGE");
                        return (p && p != '0') ? ('yes:' + p) : 'no';
                    }catch(e){ return 'no'; }
                })()
                """)
                if 'yes:' in str(v_pg):
                    break

            # 후킹 주입 및 _callSavePdf 호출
            await eval_js(ws, next_id(), f"""
            (function(){{
                try{{
                    var iframe = document.querySelector('iframe[src*="ozhviewer.jsp"]');
                    var win = iframe.contentWindow;
                    var util = win.start_OZUtil;
                    if(!util) return 'no_util';
                    
                    var targetPath = {json.dumps(DOWNLOAD_DIR)};
                    var targetFile = {json.dumps(target_filename)};
                    
                    var origCreate = util.createViewer;
                    util.createViewer = function(id, cb){{
                        try{{
                            util.setParameter("export.confirmsave", "false");
                            util.setParameter("export.mode", "silent");
                            util.setParameter("export.path", targetPath);
                            util.setParameter("export.filename", targetFile);
                        }}catch(e){{}}
                        return origCreate.apply(this, arguments);
                    }};
                    
                    win._callSavePdf();
                    return 'called';
                }}catch(e){{ return 'err:'+e.message; }}
            }})()
            """)

            # 파일 생성 대기
            saved = False
            for wf in range(15):
                await asyncio.sleep(1)
                if os.path.exists(full_file_path) and os.path.getsize(full_file_path) > 10000:
                    saved = True
                    sz = os.path.getsize(full_file_path) / 1024
                    if summary_only:
                        print(f"  ✅ 결의 {d['sclExresSeq']} 저장 성공 ({sz:.1f} KB)")
                    else:
                        print(f"  ✅ 결의 {d['sclExresSeq']} 저장 성공: {target_filename} ({sz:.1f} KB)")
                    newly_downloaded += 1
                    break

            if not saved:
                if summary_only:
                    print(f"  ⚠️ 결의 {d['sclExresSeq']} 저장 실패")
                else:
                    print(f"  ⚠️ 결의 {d['sclExresSeq']} 저장 실패: {target_filename}")

            # reportPopupModal 닫기
            await eval_js(ws, next_id(), """
            (function(){
                try{
                    var popups = nexacro.getPopupFrames();
                    if(popups["reportPopupModal"]){
                        popups["reportPopupModal"].form.close();
                    }
                }catch(e){}
            })()
            """)
            await asyncio.sleep(1.0)

        await close_all_popups(ws, next_id())

    total_downloaded = skipped_existing + newly_downloaded
    print(f"\n🎉 전체 {len(decis_plan)}건 중 기존 {skipped_existing}건 건너뜀, 새로 {newly_downloaded}건 저장 (합계 {total_downloaded}건)\n")
    return {"total": len(decis_plan), "skipped": skipped_existing, "newly_downloaded": newly_downloaded}

def parse_all_pdfs_and_build_csv():
    """다운로드된 모든 지출결의서 PDF 2페이지 물품명세서를 파싱하여 정밀 대조표 생성"""
    print("="*75)
    print("📊 [4단계] PDF 물품명세서 정밀 파싱 및 2개 대조표 CSV 생성...")
    print("="*75)

    if not os.path.exists(PLAN_JSON):
        print(f"오류: {PLAN_JSON} 파일이 없습니다.")
        return

    with open(PLAN_JSON, "r", encoding="utf-8") as f:
        decis_plan = json.load(f)

    all_pdfs = [f for f in os.listdir(DOWNLOAD_DIR) if f.endswith('.pdf')]

    def parse_pdf(pdf_path):
        try:
            doc = fitz.open(pdf_path)
        except Exception:
            return {}

        text_p1 = doc[0].get_text() if len(doc) > 0 else ""
        creditor_match = re.search(r"채권자명\s*\(실거래처\)\s*([\s\S]*?)(?:부가세액|조달/기타수수료|사업자번호)", text_p1)
        creditor = creditor_match.group(1).strip().replace("\n", " ") if creditor_match else ""
        creditor = re.sub(r"\(화천초등학교\)", "", creditor).strip()

        title_match = re.search(r"건\s*명\s*([\s\S]*?)(?:적\s*요|채\s*권\s*자)", text_p1)
        subject = title_match.group(1).strip().replace("\n", " ") if title_match else ""

        items = []
        if len(doc) > 1:
            blocks = doc[1].get_text("blocks")
            blocks = sorted(blocks, key=lambda b: (b[1], b[0]))
            start_y, end_y = None, None
            for b in blocks:
                if "물 품 명 세 서" in b[4]:
                    start_y = b[3]
                elif "합  계" in b[4] and start_y is not None:
                    end_y = b[1]
                    break

            if start_y is not None:
                table_blocks = [b for b in blocks if b[1] >= start_y and (end_y is None or b[3] <= end_y + 10)]
                tokens = []
                for b in table_blocks:
                    for line in b[4].split('\n'):
                        l = line.strip()
                        if l and l != "물 품 명 세 서" and "합  계" not in l and "품명" not in l and "규격" not in l:
                            tokens.append(l)

                idx = 0
                while idx < len(tokens):
                    p_name = tokens[idx]
                    idx += 1
                    if idx >= len(tokens): break
                    spec = ""
                    if not re.match(r'^\d+$', tokens[idx]):
                        spec = tokens[idx]
                        idx += 1
                    if idx >= len(tokens): break
                    qty = 1
                    if re.match(r'^\d+$', tokens[idx]):
                        qty = int(tokens[idx])
                        idx += 1
                    if idx >= len(tokens): break
                    unit = tokens[idx]
                    idx += 1
                    if idx >= len(tokens): break
                    untprc = 0
                    if re.match(r'^\d{1,3}(,\d{3})*$', tokens[idx]):
                        untprc = int(tokens[idx].replace(',', ''))
                        idx += 1
                    if idx >= len(tokens): break
                    amt = 0
                    if re.match(r'^\d{1,3}(,\d{3})*$', tokens[idx]):
                        amt = int(tokens[idx].replace(',', ''))
                        idx += 1

                    if p_name and amt > 0:
                        items.append({
                            "prdlstNm": p_name,
                            "stndNm": spec,
                            "qty": qty,
                            "unitNm": unit,
                            "untprc": untprc if untprc > 0 else amt,
                            "amt": amt
                        })

        return {"creditor": creditor, "subject": subject, "items": items}

    def unique_detl_iems(pumui):
        seen = []
        for b in pumui.get("bgtDetails", []):
            val = str(b.get("detlIem", "")).strip()
            if val and val not in seen:
                seen.append(val)
        return seen

    def resolve_item_detl_iem(pumui, item_name="", item_amt=None):
        iems = unique_detl_iems(pumui)
        if len(iems) <= 1:
            return iems[0] if iems else ""

        bgt_list = pumui.get("bgtDetails", [])
        by_key = {(b.get("aebgtSn", ""), b.get("detlIemCd", "")): b.get("detlIem", "") for b in bgt_list if b.get("detlIem")}
        by_cd = {b.get("detlIemCd", ""): b.get("detlIem", "") for b in bgt_list if b.get("detlIem")}

        def norm_txt(s):
            return re.sub(r"\s+", "", str(s or "")).lower()

        target_nm = norm_txt(item_name)
        prdlst = pumui.get("prdlstDetails", [])
        if target_nm and prdlst:
            exact = [p_row for p_row in prdlst if norm_txt(p_row.get("prdlstCn")) == target_nm]
            candidates = exact or [
                p_row for p_row in prdlst
                if norm_txt(p_row.get("prdlstCn")) and (
                    target_nm in norm_txt(p_row.get("prdlstCn"))
                    or norm_txt(p_row.get("prdlstCn")) in target_nm
                )
            ]
            if len(candidates) > 1 and item_amt is not None:
                amt_matched = [c for c in candidates if int(c.get("expectAmt") or 0) == int(item_amt)]
                if amt_matched:
                    candidates = amt_matched
            matched_iems = []
            for c in candidates:
                val = by_key.get((c.get("aebgtSn", ""), c.get("detlIemCd", ""))) or by_cd.get(c.get("detlIemCd", ""), "")
                if val and val not in matched_iems:
                    matched_iems.append(val)
            if len(matched_iems) == 1:
                return matched_iems[0]
            if matched_iems:
                return " / ".join(matched_iems)

        return " / ".join(iems)

    summary_rows = []
    detail_rows = []

    for plan in decis_plan:
        p = plan['pumui']
        d = plan['decis']

        clean_seq = p['seq']
        clean_exres = d['sclExresSeq']
        amt_str = str(d['decisAmt'])

        matched_file = None
        target_f = d.get('target_file')
        if target_f and os.path.exists(os.path.join(DOWNLOAD_DIR, target_f)):
            matched_file = target_f
        if not matched_file:
            for f in all_pdfs:
                if clean_seq in f and clean_exres in f and amt_str in f:
                    matched_file = f
                    break
        if not matched_file:
            for f in all_pdfs:
                if clean_seq in f and amt_str in f and d['decisDte'] in f:
                    matched_file = f
                    break

        parsed = {}
        if matched_file:
            pdf_path = os.path.join(DOWNLOAD_DIR, matched_file)
            parsed = parse_pdf(pdf_path)

        creditor = parsed.get("creditor", "")
        items = parsed.get("items", [])
        work_type = d.get("workType") or p.get("workType", "")
        progress_sts = d.get("sclExpdStsSeNm", "")

        if items:
            item_iems = []
            for itm in items:
                resolved = resolve_item_detl_iem(p, itm['prdlstNm'], itm['amt'])
                if resolved and resolved not in item_iems:
                    item_iems.append(resolved)
            summary_detl_iem = " / ".join(item_iems) if item_iems else " / ".join(unique_detl_iems(p))
        else:
            summary_detl_iem = resolve_item_detl_iem(p, parsed.get("subject", p['sj']), d['decisAmt'])

        summary_rows.append({
            "순번": p['seq'],
            "품의일자": p['dte'],
            "업무유형": work_type,
            "진행상태": progress_sts,
            "세부항목": summary_detl_iem,
            "품의제목": p['sj'],
            "품의금액": p['cnsulAmt'],
            "결의일자": d['decisDte'],
            "결의번호": d['sclExresSeq'],
            "거래처": creditor,
            "지출결의금액": d['decisAmt'],
            "품목수": len(items),
            "PDF파일명": matched_file or "미저장"
        })

        if items:
            for itm in items:
                detail_rows.append({
                    "품의일자": p['dte'],
                    "품의번호": p['seq'],
                    "업무유형": work_type,
                    "진행상태": progress_sts,
                    "세부항목": resolve_item_detl_iem(p, itm['prdlstNm'], itm['amt']),
                    "품의제목": p['sj'],
                    "물품명": itm['prdlstNm'],
                    "규격": itm['stndNm'],
                    "결의수량": itm['qty'],
                    "단위": itm['unitNm'],
                    "결의단가": itm['untprc'],
                    "실제_지출결의금액": itm['amt'],
                    "결의일자": d['decisDte'],
                    "결의번호": d['sclExresSeq'],
                    "채권자(거래처)": creditor,
                    "결의서PDF": matched_file or ""
                })
        else:
            detail_rows.append({
                "품의일자": p['dte'],
                "품의번호": p['seq'],
                "업무유형": work_type,
                "진행상태": progress_sts,
                "세부항목": summary_detl_iem,
                "품의제목": p['sj'],
                "물품명": parsed.get("subject", p['sj']),
                "규격": "",
                "결의수량": 1,
                "단위": "식",
                "결의단가": d['decisAmt'],
                "실제_지출결의금액": d['decisAmt'],
                "결의일자": d['decisDte'],
                "결의번호": d['sclExresSeq'],
                "채권자(거래처)": creditor,
                "결의서PDF": matched_file or ""
            })

    summary_fields = ["순번", "품의일자", "업무유형", "진행상태", "세부항목", "품의제목", "품의금액", "결의일자", "결의번호", "거래처", "지출결의금액", "품목수", "PDF파일명"]
    detail_fields = ["품의일자", "품의번호", "업무유형", "진행상태", "세부항목", "품의제목", "물품명", "규격", "결의수량", "단위", "결의단가", "실제_지출결의금액", "결의일자", "결의번호", "채권자(거래처)", "결의서PDF"]

    with open(SUMMARY_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)
    print(f"  ✅ 총괄 대조표 저장 완료: {SUMMARY_CSV} (총 {len(summary_rows)}건 결의)")

    with open(DETAIL_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=detail_fields)
        writer.writeheader()
        if detail_rows:
            writer.writerows(detail_rows)
    print(f"  ✅ 품목별 정밀 대조표 저장 완료: {DETAIL_CSV} (총 {len(detail_rows)}개 품목)")

    check_csv_columns()

def check_csv_columns():
    """생성된 두 CSV 의 행 수와 추가 열(업무유형·진행상태·세부항목) 비지 않은 행 수만 출력한다."""
    target_cols = ["업무유형", "진행상태", "세부항목"]
    for label, path in [("총괄대조표", SUMMARY_CSV), ("정밀대조표", DETAIL_CSV)]:
        if not os.path.exists(path):
            print(f"[{label}] 파일 없음: {path}")
            continue
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            rows = list(reader)
        counts = {c: sum(1 for r in rows if str(r.get(c, "")).strip()) for c in target_cols}
        has_cols = all(c in fieldnames for c in target_cols)
        print(f"[{label}] 총 {len(rows)}행 | 세 열 존재={has_cols} | " + ", ".join(f"{c}={counts[c]}행" for c in target_cols))

async def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="에듀파인 품의 문서 지출결의서 PDF 일괄 다운로드 및 대조표 생성")
    ap.add_argument("--columns", action="store_true", help="데이터셋 열 ID 와 그리드 헤더 바인딩만 출력하고 종료")
    ap.add_argument("--summary-only", action="store_true", help="로그에 금액·제목·거래처·품목 등 값을 출력하지 않음")
    ap.add_argument("--check-csv", action="store_true", help="CSV 파일의 행 수와 세 열 비지 않은 행 수만 출력하고 종료")
    args = ap.parse_args()

    if args.check_csv:
        check_csv_columns()
        return

    ws_url = get_klef_ws()
    if not ws_url:
        print("오류: 9222 포트에서 K-에듀파인 탭을 찾을 수 없습니다.")
        raise SystemExit(1)

    async with websockets.connect(ws_url, max_size=10*1024*1024) as ws:
        msg_id = 5000
        def next_id():
            nonlocal msg_id
            msg_id += 1
            return msg_id

        if args.columns:
            ok = await inspect_columns(ws, next_id)
            if not ok:
                raise SystemExit(1)
            return

        # 1~2단계: 품의 및 다중 지출결의 스캔
        decis_plan = await collect_pumui_and_decis(ws, next_id, summary_only=args.summary_only)
        if not decis_plan:
            print("안내: 수집된 지출결의가 없습니다.")
            return

        # 3단계: 전체 PDF 일괄 무인 다운로드
        await download_all_decis(ws, next_id, decis_plan, summary_only=args.summary_only)

        # 4단계: PDF 물품명세서 파싱 및 최종 CSV 생성
        parse_all_pdfs_and_build_csv()

if __name__ == '__main__':
    asyncio.run(main())
