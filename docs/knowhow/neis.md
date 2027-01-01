# 나이스(NEIS) 자동화 노하우

> **나이스 화면을 만지는 모든 스킬이 함께 쓰는 정리본**이다(admin-neis-bot, classmanage-semester-grading, classmanage-evaluate-to-neis, teacherlesson-from-neis …).
> 이슈 로그(`ISSUES.md`)는 그날 무슨 일이 있었는지 적는 **일기**이고, 이 파일은 다음에 바로 쓰는 **매뉴얼**이다. 날짜 순서가 아니라 할 일 순서로 묶었다.
> - 일을 시작할 때: **§0 을 읽는다** → 하려는 일의 절(§1~§6)과 화면 카드(§7)를 본다.
> - 막혔을 때: 화면·터미널에 뜬 **오류 문구를 그대로 이 파일에서 검색**한다(§8 표).
> - **새 스킬·새 기능을 만들 때**: §0 → §9 참고 구현 → 다룰 화면의 §7 카드. 코드는 스킬 안에 스스로 만들고, 참고 구현에서 필요한 만큼 가져와 고친다(공용 코드는 만들지 않음 — 교사 결정 2026-12-08).
> - 각 줄 끝 `(출처)` 는 자세한 경위가 적힌 이슈다. `neis-bot#017` = `skills/admin-neis-bot/ISSUES.md` 의 ISSUE-017.
>
> 출처 약어: `neis-bot` = admin-neis-bot, `grading` = classmanage-semester-grading, `eval` = classmanage-evaluate-to-neis, `from-neis` = teacherlesson-from-neis, `진행기록` = `skills/classmanage-semester-grading/docs/2026-2_진행기록.md`

---

## §0. 시작 전 체크 (매번)

1. **같은 9222 Chrome 을 여러 세션이 함께 쓴다.** 내 전용 탭만 만지고, 남의 탭·팝업·알림은 누르거나 닫거나 새로고침하지 않는다. → §1
2. **연결마다 `Emulation.setFocusEmulationEnabled({enabled:true})`.** Chrome 이 다른 창에 가려지면 나이스가 화면을 안 그린다. → §1
3. **화면은 메뉴 ID 로 연다**(`doOpenMenuToMdi`). 좌표 클릭·메뉴 트리 클릭은 마지막 수단. → §2
4. **확인창은 글이 보인 뒤에 한 번만 누른다.** 연타 금지. → §5
5. **"저장됨"은 다시 [조회]해서 본 서버 값으로만 말한다.** → §4
6. 저장·접수·승인요청·상신은 **그 실행마다** 교사에게 먼저 묻는다(CLAUDE.md). 학생 정보는 필요한 열만 읽고, 이름은 출력하지 않는다.
7. **결석신고서 접수는 기존 결석 구분을 보존한다.** 접수 전에 학생별 구분을 읽어 보여 주고, 하나라도 빈칸이거나 읽을 수 없으면 접수를 멈춘다. 구분을 자동으로 기본값에 맞추지 않는다. 상세창에서 값을 읽고 접수 상태만 바꾸는 참고 흐름은 `skills/admin-neis-bot/neis_absence_report.py` 의 `inspect_absence_category`·`process_detail_popup`.

---

## §1. 접속과 전용 탭

- **전용 탭을 만들고 그 탭만 쓴다.** 업무포털 탭의 `a.menuBtn[id*="gbe.neis.go.kr/cmc_fcm"]` 의 `id` 가 나이스 SSO 주소다 → 브라우저 CDP `Target.createTarget({url, background: true})` 로 **뒤에서** 새 탭을 연다(창을 가리지 않음). 탭 id 는 스킬 `data_dir()` 파일에 저장해 다음에도 그 탭만 쓴다. 다시 로그인하면 같은 계정이 두 번 접속돼 한쪽이 끊기니, 이미 로그인된 세션을 쓴다. (neis-bot#004·#013, neis-bot#011-5)
  - 업무포털 탭이 막혔거나 첫 화면이 아니면 **로그인된 나이스 탭의 주소만 빌려** 새 전용 탭을 연다(그 탭 자체는 건드리지 않음). (neis-bot#016, 진행기록 12-03)
  - 빌릴 탭도 없고 업무포털 탭은 있으면 `https://gbe.neis.go.kr/cmc_fcm_lg01_000.do` 를 바로 연다. `assign-…` 주소(자체 관사·상훈)는 빌리지 않는다. 바로 연 탭이 끝내 안 열리면 닫는다(남기면 다음에도 그 탭만 본다). (semester-grading#018)
  - 구현 예: `skills/classmanage-semester-grading/scripts/neis_grading.py` 의 `open_own_tab`·`own_tab_id`, `skills/admin-neis-bot/neis_student_athlete.py`(`data_dir/student_athlete/tab.txt`).
- **붙을 때 8초 안에 답하는지 시험하고, 답이 없으면 건너뛴다.** 다른 세션 탭이 알림창(alert)에 막혀 있으면 CDP 가 아예 답하지 않아(120초 타임아웃) 탭 목록을 도는 스크립트가 통째로 멈춘다. 남의 탭이므로 알림창도 닫지 않는다. → `neis_grading.py` 의 `Tab(target, probe=8)`. (neis-bot#016)
- **탭이 얼었을 때**: 오래 안 쓴 탭은 `Runtime.evaluate` 가 시간 초과, `Page.captureScreenshot` 이 `-32603 Internal error` → `Page.setWebLifecycleState({state:"active"})` 로 창 전환·새로고침 없이 깨운다. 깨운 뒤 `app/cmn/alert` 에 「세션이 종료되었습니다」가 있으면 로그인부터다. (서류점검 T287, 2026-12-29 한 번 확인)
- **가려진 창**: Chrome 이 VS Code 등에 가려지면 모든 탭이 `document.visibilityState === "hidden"` → 나이스가 새 MDI 화면·그리드·상세창을 그리지 않고, 5분이 지나면 타이머가 1분 단위로 느려진다. NEIS 탭 연결마다 `Emulation.setFocusEmulationEnabled({enabled:true})` 를 켜고 끝날 때까지 연결을 유지한다. (from-neis#005, 기억 neis-cdp-hidden-window)
  - **하지 말 것**: 새 창을 따로 띄우기(`newWindow`), `Page.bringToFront`. 가려진 채 만든 창은 나이스 초기화가 실패하고(`isOpenMenuId` TypeError), Windows 는 창을 앞으로 가져오는 것을 막는다. 교사 요구: "9222 열린 세션에서 바로 되어야 한다."
- **연결 방식**: Playwright `connect_over_cdp` 는 확장 대상이 많은 프로필에서 120초 넘게 멈춘다 → `/json` 의 페이지 `webSocketDebuggerUrl` 에 웹소켓으로 직접 붙는다(`skills/_shared/cdp_tab.py` 또는 `neis_grading.py` 의 `Tab`). 60초 넘는 작업은 페이지 안에서 비동기로 돌리고 `window.__변수` 에 결과를 남겨 폴링한다. (neis-bot#001)
- **확장 프로그램 재로드**는 다른 탭의 콘텐츠 스크립트까지 끊는다(`Extension context invalidated`). 꼭 필요할 때만 하고, 한 뒤에는 NEIS 탭을 새로고침한다. (from-neis#004)
  - **화면을 안 뺏고 하는 법**(2026-12-30 확인): 확장 서비스 워커에 CDP 로 붙어 실행 잠금이 없는지 보고 `setTimeout(() => chrome.runtime.reload(), 50)` → 새 워커에서 코드·결재선 확인. 삭제 후 다시 설치하면 결재선이 지워진다. NEIS 탭은 팝업과 저장 안 한 자료가 없는지 본 뒤 `Page.reload` → 표시가 `지켜보는 중` 이면 됨. 로그인은 그대로였다.
- **세션은 1시간.** 읽고 한참 뒤 저장하려 하면 로그아웃돼 `Inspected target navigated or closed` 로 멈춘다 → **먼저 화면 열기(`open`)를 다시 부른다** — 로그아웃 탭을 닫고 업무포털 링크로 새로 열어, 업무포털 세션이 살아 있으면 재로그인 없이 이어진다(2026-12-17). 그래도 안 열리면 교사에게 재로그인 부탁. (grading#007, grading#009)
- **9222 프로필 폴더는 `%LOCALAPPDATA%\my-skills\chrome-9222` 하나**(켜기: `skills/admin-edufine/launch_chrome_only.bat` — 사이트를 열지 않고, 이미 떠 있으면 그 창을 앞으로 꺼냄(창이 없으면 새 창 — edufine#017), 다른 폴더 Chrome 이 9222 를 잡고 있으면 멈춤. 나이스까지 열려면 `admin-neis-bot/launch_chrome.bat`(EVPN·나이스 탭). 9222 는 나이스·에듀파인·작업반장 공용이라 `admin-edufine/launch_chrome.bat`(에듀파인 + 봇 서버까지 켬)을 켜는 용도로 쓰지 않는다, 12-11 교사 "에듀파인 안 쓸 때도 열린다"). PC 마다 따로라 그 PC 에서 처음 켜면 빈 폴더 — 한 번 로그인하면 그다음부터 남는다(12-11). `%TEMP%` 는 저장소 센스가 지워 로그인이 사라지고, Chrome 136+ 는 기본 `User Data` 폴더의 원격 조종을 막는다. 같은 9222 를 두 Chrome 이 켜면 하나는 `127.0.0.1`, 하나는 `::1` 을 잡아 엉뚱한 창에 붙는다 — 켜기 전에 `/json/version` 으로 이미 떠 있는지 본다. 크롬을 모두 끄거나 다른 폴더를 쓰던 옛 실행 파일은 지웠다(neis-bot#019). (edufine#014, worker-foreman#008)
- **실행할 파이썬**: PATH 의 첫 `python` 이 다른 저장소 venv 일 수 있다('websocket-client 설치' 로 멈춤) → 시스템 Python(`%LOCALAPPDATA%\Programs\Python\Python311\python.exe`). (진행기록 12-03)

## §2. 화면 열기

- **메뉴 ID 로 연다**: Index 앱의 `callAppMethod("doOpenMenuToMdi", [메뉴ID])`. 메뉴 ID 는 §7 표, 없으면 `skills/admin-neis-bot/all_neis_menus.json`(id·name·page 322개)에서 찾는다. (neis-bot#013)
- **한 번 부르고 열릴 때까지 기다린다.** 같은 메뉴가 여러 권한 트리에 있으면 "2개 이상의 메뉴가 선택 되었습니다" 선택창이 뜨고, 다시 부르면 쌓인다. 쌓였으면 X 를 연타하지 말고 각 창의 항목('체육 > …')을 하나씩 골라 없앤다. (neis-bot#003)
- `openMdiMenu(id)` 는 내부에서 `voMainApp` 미정의 오류를 내도 메뉴는 열린다 → 잠시 뒤 화면이 떴는지 다시 확인. 팝업은 10~20초 늦게 뜰 수 있으니 중복 클릭 주의. (neis-bot#009-1)
- **숨은 MDI 탭 뒤의 화면**은 그리드 DOM 크기가 0이라 셀을 못 찾는다 → 앱 인스턴스가 있어도 먼저 그 MDI 를 활성화한다. (from-neis#002)
- **한 화면을 열면 같은 탭의 다른 화면이 닫힐 수 있다**(교과학습발달상황을 열자 학기말종합의견이 닫힘) → 명령마다 필요한 화면을 먼저 연다. (진행기록 12-04)
- **화면 닫기**: `Index.lookup('mdiCn').removeTabItem(item)`. (neis-bot#017)
- **나의메뉴 화면**(복무·인사기록·급여·연말정산 등 `AMCMC…`)은 `dsAllMenu` 에 없어 `doOpenMenuToMdi` 를 불러도 **아무 일도 안 일어난다**(오류도 없음) → Index 의 `snavMyMn`(나의메뉴 트리)에서 `getItemByValue(메뉴ID)` 로 항목을 찾아 그 `item-click` 처리기를 `{item, control}` 로 부른다(안에서 `doOpenNoMenu(CALL_PAGE, MENU_NM)`). 나의메뉴 전체 목록은 `snavMyMn.getItems()`. (yearend#001)
- 메뉴 글자에는 숨은 접근성 문구(`체육 0단계 메뉴항목`)가 붙어 있다 → 첫 줄에서 `\s*\d단계.*$` 를 지우고 비교. fixed 요소는 `offsetParent` 가 null 이니 보이는지는 `getClientRects()` 로. (neis-bot#011-1)

## §3. 화면 읽기

- **조회 조건은 화면의 `dmSearch` 데이터맵**에 있다(`ayr` 학년도·`sem` 학기·`grd`·`clsCd`·`osuCd` 과목 등). 입력 전에 학년도·학기·반이 맞는지 여기서 확인한다. (neis-bot#013, grading#001)
- **메뉴만 연 화면은 [조회] 전이라 0행**이다(창체처럼 열자마자 조회되는 화면도 있음) → 비어 있으면 `btnSearch` 를 누르고 다시 읽는다. 결재자지정 창(`p04`)의 `dsMain` 도 조회 전에는 0행. (진행기록 12-03, from-neis#003)
- **앞 자료가 남아 있다.** [조회] 뒤 '행이 있다'만 보고 읽으면 앞 달·앞 조건의 값을 읽는다 → 조회 전에 데이터셋 `clear()`(필요하면 마감 여부 같은 데이터맵 값도) 비우고, 다시 채워질 때까지 기다린다. **화면 출력 칸의 값을 직접 바꾸면 바인딩이 끊겨** 다시 안 채워진다 — 데이터맵 값만 비운다. (neis-bot#017)
- **학생의 실제 출결 기록은 신청 목록이나 집계로 확인하지 않는다.** 교외체험학습·결석 신청이 완결돼도 출결부 입력은 별도다. [학적]-[출결관리]-[출결관리]의 월별 출결부에서 학년·반을 확인하고 달마다 조회한다. 조회 전 `dsSelectMonthAtted.clear()`와 `dmFinInfo.atteFinYn` 초기화를 하고, 결과가 채워진 뒤 선택 월(`cmbMm`)과 `dmSearch.ocrnMm`이 일치하는지 확인한다. 학생 이름·날짜 칸만 필요한 범위에서 읽고, 신청현황을 기록현황으로 대신하지 않는다. (neis-bot#017·#020)
- **누르지 않고 화면 동작 알아내기**: eXBuilder 컨트롤의 `_eventListenerList.click`(그리드는 `['cell-click']`)에 처리기 함수가 있다. `String(fn)` 으로 소스를 읽으면 어떤 팝업(`…_p03` 등)을 여는지, 서버에 저장하는지 화면 데이터셋에만 붙이는지 알 수 있다. 새 화면을 조사할 때 가장 먼저 쓸 방법. (neis-bot#016)
- **스크롤 아래 행(가상 스크롤)**은 DOM 이 없어 클릭할 수 없다 → 그리드 처리기를 직접 부른다:
  ```javascript
  const listeners = grid._eventListenerList && grid._eventListenerList["cell-click"];
  const handler = listeners && (listeners[0].func || listeners[0].handler || listeners[0]);
  handler.call(grid, {control: grid, rowIndex: targetRow, cellIndex: 0, target: grid}, targetRow);
  ```
  팝업의 opener 데이터셋도 클릭했을 때와 똑같이 바뀐다. (admin-neis-bot SKILL.md 옛 노하우 1, neis-bot#016)
- **요청·응답을 관찰해 데이터로 쓰는 방법**(복무 달력 확장 분석, 주간학습 읽기): `skills/admin-neis-bot/references/duty-calendar-extension-analysis.md`, `…/weekly-learning-live-analysis.md`. 읽기 요청을 고쳐서 쓰기 요청을 추정하지 않는다.
- **개인정보**: 필요한 열만 **이름으로 골라** 읽는다. 열 이름 끝(`Nm`)으로 고르면 보호자 이름(`tgidNm`)·체험 장소(`experLrnPlaceNm`)가 섞여 터미널에 나온다. (진행기록 12-07)
- 나이스를 오래 켜 두면 `performance` 리소스 기록(기본 250개)이 가득 차 새 조회 응답이 안 잡힌다("조회 응답을 확인하지 못했습니다") → 조회 전에 `performance.setResourceTimingBufferSize(5000)`·`clearResourceTimings()`. (from-neis#005)
- JS 가 `undefined` 를 돌려주면 JSON 에서 키가 빠진다 → 파이썬은 `dict.get`. (neis-bot#011-8)

## §4. 입력과 저장

- **저장 확인은 다시 [조회]한 서버 값으로만.** 화면 데이터셋이 '고침 없음'(`isModified() === false`)이 된 것은 저장의 증거가 아니다(2026-12-03 '저장 ✅' 이라 보고했는데 서버엔 빈칸이었음). 완료 알림이 뜬 뒤 몇 초 기다렸다가 재조회한다 — 1학기에는 저장 처리 중에 재조회·되돌리기를 해서 값이 날아간 적이 있다. (grading#006, eval#002)
- **저장 전 원래 값 백업, 미리보기는 데이터셋을 바꾸지 않게**(1학기 dry-run 이 데이터셋을 바꿔 apply 때 '변경 0건'이 됐음), 화면에 **남이 저장 안 한 고침**이 있으면 멈춘다. (eval#002)
- **데이터셋 `setValue()` 만으로는 저장되지 않는 화면**이 있다: 화면 안쪽 변수 `mbIsModified` 가 false 로 남아 [저장] 때 "저장할 내역이 없습니다" → 사용자가 고칠 때 타는 처리기(예: 시간표의 우클릭 플로팅 메뉴 버튼)를 한 번 실행해 고침 표시를 켠 뒤 데이터셋 변경 → `commit()` → `btnSave.click()`. (admin-neis-bot SKILL.md 옛 노하우 2)
- **셀 클릭으로 저장되는 화면**(출결 연속입력 등)은 그 처리기를 `{control, rowIndex: 데이터셋 행, cellIndex}` 로 부르면 실제 클릭과 같다. 화면이 스스로 재조회하니 칸 기호로 확인한다. (neis-bot#017)
- **체크박스**: 데이터셋 `chk` 를 `"1"` 로 바꾸기만 하면 결재 대상에 안 잡힌다 → `grdMain.setCheckRowIndex(row, true)` 를 쓰거나 체크박스 DOM 을 클릭한다(그리드 DOM id = `uuid-` + `grid.uuid`). 봉사활동 체크박스처럼 DOM `.click()` 이어야 장소·시간이 자동으로 채워지는 경우도 있다. (admin-neis-bot SKILL.md 옛 노하우 4·5)
- **`dispatchEvent` 로 이벤트를 억지로 만들지 않는다**: 콤보 항목이 중복 추가돼 "The value of the item is duplicated" → 체크박스는 CDP 마우스 클릭, 콤보는 `selectItemByValue(값, true)`. 값이 바뀔 때까지 다시 클릭. (neis-bot#011-2·6, eval#002)
- **[저장] 먼저, [접수]는 그다음**(체험학습 신청서). 저장 없이 접수하면 "저장 후 접수 하시기 바랍니다." 알림만 뜬다. (from-neis#005)
- **입력값이 길면 서버가 거부**한다: 출장목적 115자 → "[안내] : 해당 업무 프로그램의 로그를 확인해주세요." → 짧게(공문번호·제목은 빼고). (neis-bot#009-3)
- 개인정보 다운로드(엑셀)에는 사유 팝업 `app/cmn/privateCmtPop` 이 뜬다(분류 '업무수행' + 상세 사유). (neis-bot#010)

## §5. 확인창·알림창

- 확인·알림은 브라우저 alert 가 아니라 eXBuilder 앱이다: `app/cmn/confirm`(`optMsg`, `btnConfirm`/`btnCancel`), `app/cmn/alert`(`btnOk`/`btnConfirm`). 찾을 때는 `cpr.core.Platform.INSTANCE.getAllRunningAppInstances()` 를 돈다. (admin-neis-bot SKILL.md 옛 노하우 3)
- **늦게 뜨고, 늦게 등록된다.** 화면에 5~10초 뒤 뜨고, 뜬 뒤에도 몇 초 늦게 앱 목록에 잡힌다 → 화면의 `.cl-dialog-header` 상자도 함께 감시. 기다리는 동안 다음 클릭을 하지 않는다. (neis-bot#002, from-neis#003)
- **`optMsg` 가 비어 있는 약 1초 동안 '확인'을 누르면 아무 일도 안 일어난다**(저장 요청이 안 감). 글이 보인 뒤에만 누른다. 끝내 글이 없는 완료 알림만 3초 뒤 닫는다. → `neis_grading.py` 의 `HELPERS.dialogs(click, force)`·`save()`. (grading#006, eval#003)
- **알림 문구로 성공·실패를 가린다**: "바랍니다/하십시오/후 접수" 가 든 알림은 실패다. (from-neis#005)
- 기안창도 **내용이 채워지기 전에 먼저 잡힌다** → 결재문서명·기안자 행이 채워진 뒤 버튼을 누르고, 안 열리면 10초 뒤 한 번만 다시. (from-neis#003)
- 나이스가 저장 뒤 **상세창을 스스로 닫는다** → 닫힌 앱에 `lookup` 하면 `Cannot read properties of null (reading 'lookup')`. 닫혔으면 건너뛴다. (from-neis#003)
- 다른 업무(다른 세션의 출장신청 등) 창·알림이 떠 있으면 시작·접수·승인요청 전에 멈춘다. (from-neis#003, 기억 neis-parallel-sessions)
- 로그인 뒤 공지 팝업은 정확히 '1주일 보지 않기' 단추가 하나일 때만 누른다(확장 `initial-notice-dismisser.js`). (from-neis#013)

## §6. 결재선·상신 (승인요청부터 상신까지)

검증된 순서 (neis-bot#005, from-neis#003):
1. 목록에서 대상 행을 **선택**(`grdMain.selectRows([행])`)한 뒤 [승인요청]. 선택이 없으면 `btnAply` 는 **조용히 아무것도 안 한다**. (neis-bot#009-2)
2. "승인요청 하시겠습니까?" 확인 → **기다림** → 기안창 `wam_woapm07_p00`. 안 뜨면 그때 한 번만 다시.
3. `p00.lookup("btnSelectSancr").click()`(JS 로 — 확장 팝업에 가려도 됨) → 결재자지정 창 `wam_woapm07_p04`.
4. 사람마다: 이름을 `userNm` 에 넣고 `btnSearch`(조회 전 `dsMain` 0행) → 동명이인은 `jbpsNm`·`userId` 로 구분 → **구분 `rdbCn` 을 먼저**(2 결재 / 7 검토 / 4 협조 / 5 공람) → `grdUserListFrom.selectRows([row]); btn1.click()` **한 번** → `grdUserListTo` 에서 `atrzScNm`·`atrzSeqSn` 확인. 안 보이면 읽기만 다시 하고 추가 버튼·더블클릭을 반복하지 않는다(중복 추가). (from-neis#006)
5. `btn4`(저장) → 기안창 결재선 표에 반영됐는지 확인 → [상신] **한 번** → (부재중 경고) → "기안문서상신을 하겠습니까?(결재자 수 N)" → "상신을 완료하였습니다".

- 기안창 첫 행(`atrzScNm=기안`, `atrzSeqSn=0`)은 기안자다. 결재자 목록에 넣지 않는다. (from-neis#003)
- **기본 결재선은 없다**(출장 등) → 결재선은 교사에게 확인. (neis-bot#009-5)
- **부재중**: `p04` 목록의 `workSittnExpr`/비고에 '부재중'. 경고창에서 [취소]를 눌렀는데도 상신된 사례가 있다(원인 미확인) → **[상신] 전에** 부재중을 확인하고 교사에게 알린다. (neis-bot#009-6)
- `btnDdHr`(동일시간설정)는 기간 행 체크가 없으면 "자료를 먼저 선택하여 주십시오". 단일 기간·단일 출장자면 생략. (neis-bot#009-4)
- 상신 뒤 회수·기결문서취소·접수취소는 서로 다른 기능이다 → from-neis#010.

## §7. 화면 카드

| 화면 | 메뉴 ID | 화면 ID(page) | 핵심 | 자세히 |
|---|---|---|---|---|
| 출결관리(일일출결) | `AMELS40057` | `els_srgaa01_m00` 안 `m02` | 기록 확인은 월 `cmbMm`(`08` 꼴)마다 `btnSelect`; 조회 전 데이터셋·마감값 초기화 후 결과 월(`dmSearch.ocrnMm`) 일치 확인. 학생 데이터셋 `dsSelectMonthAtted` 날짜 칸 `chulgyul1~31`: `♡` 질병·`♥` 미인정·`▲` 기타·`△` 출석인정 결석. **지각·조퇴·결과 칸 기호는 확인 필요** — 네 기호만 찾아 '없음'이라 하지 말고 다른 표시가 있는 칸도 모두 알린다. 종류는 그 달 {비고등록} 팝업(`btnBigoReg`, p05) `dsBigoRegd` 의 `atteYmd`·`atteScNm` 으로 읽는다(읽기만, `btnSave` 누르지 않음. 마감 달·'세션 종료'는 neis-bot#017). 마감 `dmFinInfo.atteFinYn`, 학사일정 `dsSelectmonthEventd`(`ddcDdScCd` 0=수업하는 행사·1=공휴일·2=휴업일). 연속입력 `rdbAtteScCd=99`+`rdbAllChk`(01 질병·02 미인정·03 기타·04 출석인정) → 칸 누르면 바로 저장, 다시 누르면 삭제. 끝나면 00 으로. **결재 완결된 신청서도 출결부에 자동으로 안 들어간다**(담임이 넣음) | neis-bot#017·#020, grading#007 |
| 출결 {마감} 팝업 | 출결관리 `btnAtteFin` | `els_srgaa01_p03` | 끝 날짜 `ipbEdDay` 가 이번 달이면 **오늘**로 나온다 → 말일까지 월마감하려면 말일을 적는다(아직 안 지난 날도 됨, 2026-12-23). `dmSearch.finEdDay` 가 바뀌었는지 본 뒤 누름. 순서는 결석 → 비고 → 마감 | neis-bot#017 |
| 지각·조퇴·결과 입력 팝업 | 출결관리 날짜 칸(`rdbAtteScCd=00`) | `els_srgaa01_p04` | 마감된 달은 '일마감 되었습니다.' 로 안 열림 → {마감취소} `btnAtteFinCancel`(p03, 달 전체, 표시·비고는 그대로 남음) 먼저. 종류 `rdGb11` 지각(11 질병＃·12 미인정X·13 기타≠·14 인정◁), `rdGb21` 조퇴(21 질병＠·22 미인정◎·23 기타∽·24 인정▷), `rdGb31` 결과(31☆·32◇·33=·34▽) — `value` 넣고 `item-click` 처리기 호출. 교시 `grd1` cell-click(2=조회, 3~=교시, 15=종례): 지각은 조회~누른 칸, 조퇴는 누른 칸~종례가 `/`. **한 칸도 없으면 저장 안 됨**. 사유는 비워도 됨(기타결석만 필수). `btnSubmit` → '해당자료를 저장하시겠습니까?' → '저장했습니다.' 월 표의 조퇴 기호는 전각 `＠` | 성적처리#016 |
| 출결특기사항등록 | `AMELS40191` | `els_srgaa01_m03` | [조회] → `dsSelectClsAtteSpabl`: 수업일수 `itrtDdCnt`, 결석 누계 `gyulsukIlsu`(마감된 달 + **전입 전 학교 결석**), 글 `spablMteRmkCn`(1500 까지). 저장: 데이터셋에 `setValue` → `grd3` `setCheckRowIndex` 로 그 학생만 체크 → `btnSave` → '해당 자료를 저장하시겠습니까?' → '저장했습니다.'(2026-12-23 확인). 결석 0일 학생의 '개근'은 비워 두어도 자료반영 때 일람표·학생부에 자동. [출결현황및통계] `AMELS40058` 의 종류별 일수는 우리 학교 것만이고 전적교 수업일은 `bfrItrtDds` | 성적처리#016 |
| 학생부조회및출력 | `AMELS40218` | `els_slrcm00_m05` | [조회] → `dsStu` → `grdStu` `clearAllCheck()`·`setCheckRowIndex(i,true)` 로 한 명 → {개별출력} `btnPrintScrgP` → 확인창 '선택한 학생(들)을 출력 하시겠습니까?'(종이 인쇄 아님, 뷰어만 뜸) → '양면/단면' 알림 [확인] → 6초쯤 뒤 뷰어 iframe. 글은 캔버스라 못 읽음 → `#m2soft-crownix-canvas` `toDataURL()` 로 쪽 전체 그림을 얻어 **필요한 표만 잘라 본다**(1쪽에 주민번호·주소·사진, 본 뒤 지움). **전 학교 결석의 종류(질병·미인정·기타)는 여기서만 확인됨** — 반영된 날까지의 숫자이고 날짜·사유는 없음. 선생님 허락 뒤에만 | 성적처리#016 |
| 결석신고서관리 | `AMEDS40531` | `eds_eaaae03_m01` | 상세 저장 `/eds_eaa_ae03_003.do`. 결재 진행·완료면 편집 잠김. 첨부는 RAONK 업로더 iframe(파일 수·선택 수를 맞춰 본 뒤 받기) | from-neis#003·#007·#010 |
| 교외체험학습 신청서관리 | `AMEDS40501` | `eds_eaaae01_m01`, 상세 `p01` | `dsStdntListForAply`, ID `ousExperLrnAplyId`. [저장]→[접수] (`btnUpdate`). 전일인데 교시가 빈 줄은 `99`. 신청 내용은 **목록**의 `experLrnCn` 에 이미 있음(상세 안 열어도 됨). 2026-12-30 실제 한 건에서 `접수취소 / 상신취소` 뒤 교시 `99` 보정 → 저장 → 접수 → 승인요청 → 상신이 되어 목록이 `02`/`1`(상신 진행)으로 바뀌었다. 이 확장으로 처리한 것은 아니다. 그 한 건에서 기존 신청 내용이 바뀌었고 새 신청은 생기지 않았다. `mdfrId === schpaDtcNo` 는 학부모 수정 단서지만 접수취소 직후 값은 확인하지 못해 추정이다. 상신 성공은 이름이 아니라 결재상태 코드 `1`·`4`로 다시 확인한다. ⚠ `fileRefrnId` 는 붙임이 있어도 비어 있어 붙임 유무로 못 씀(보고서·결석신고 목록도) | from-neis#005·#018·#019 |
| 교외체험학습 보고서관리 | `AMEDS40511` | `eds_eaaae02_m01`, 상세 `p01` | `dsStdntListForRlt`, ID `ousExperLrnRltId`(신청서 ID 와 같을 수 있음 → `종류:ID` 로 구분). [저장] 없음 | from-neis#005 |
| 교과평가(성취기준별) | `AMELS40108` | `els_scres00_m00` | 단계 코드 `1 `·`2 `·`3 `(뒤에 빈칸) | grading SKILL.md '나이스 화면 정보' |
| 학기말종합의견 | `AMELS40109` | `els_scres10_m00` | 과목 전환 `cmbUdcAuth.selectItemByValue(값, true)`. 전입생 이전 학교 글 = 이름 칸(cellIndex 2) → `p03`(가져오기는 붙이기만, 저장은 본 화면). '조회/가져오기'(`p04`)는 관찰 기록 참조라 다른 것. [예시문조회](`btnExamp` → `p01`, 범위 `rdbExampRefScope` 01 개인별·02 학교별·03 둘 다)는 **교사·학교가 등록한 예시문**만 나옴 — 중앙 문장 모음이 아니다(2026-12-08 화천초 0개). 나이스가 주는 예시 문장은 성취기준별 평가의 단계 문장([교과평가일괄복사] `btnCopyAll`) | eval#002·#004, grading#008 |
| 교과학습발달상황 | `AMELS40110` | `els_scres20_m00` | 번호 칸 → [이전학교성적] (`p07`), '교과별기록' 탭에서만. 학기말에 {일괄저장}(`btnSaveAll` → 팝업 `p05`: 학생별/과목별, [조회] → `dsCurrLrnDevSittnByStu` 1학기 `gnrlzOpiCn1`·2학기 `gnrlzOpiCn2`·지금 학생부 `gnrlzOpiCn`, 체크 `cbx1`·`cbx2`, `btnSubmit`). **체크한 학기 글을 지금 학생부 글 뒤에 덧붙인다** — 1학기 일괄저장을 이미 했으면 2학기에는 '2학기'만 체크(연수물대로 1·2 둘 다 체크하면 1+1+2 로 겹침). 다시 할 때도 이미 1+2 인 과목은 빼고(과목별). [일괄저장](학생별)은 **글이 있는 모든 줄**을 UPDATED 로 보낸다. 체크 상자는 `cbx2.checked = true` 로 처리기가 돌고, 2학기 글이 없는 줄에도 끝에 빈칸이 붙으니 그 줄은 `revertRow`. **두 학기 글 사이 줄바꿈**은 팝업의 '줄바꿈' `cbxLineChgYn`(먼저 켜고 `cbx2`, 구분 문자 `\n`; 2026 기재요령은 '할 수 있다'라 학년이 맞추면 됨). 이미 합친 뒤에 켜고 다시 저장하면 2학기 글이 겹치니, `gnrlzOpiCn` 을 `1학기 + \n + 2학기` 로 바꿔 넣고 `btnSubmit` → 다시 읽어 대조(2026-12-24, 171줄) — `bulk --newline` 이 이렇게 한다. 닫힌 팝업 껍데기가 `getAllRunningAppInstances()` 에 남아 `lookup` 이 undefined → 단추가 살아 있는 인스턴스만 고른다. 참고 구현 `classmanage-semester-grading/scripts/neis_grading.py` `cmd_bulk` | eval#004, grading#004 | eval#004, grading#004 |
| 행동특성및종합의견 | `AMELS40101` | `els_sdlbg00_m00` (누가기록 `m01`) | 누가기록은 따로 메뉴가 없다 — m00 의 `tabFolder` '누가기록' 탭을 고르면 내장 화면 m01 이 뜸. 학생 `dsStu`(`grdStu.selectRows`)→ 기록 `dsGicRecStu`(`ghvrDevEnfcYmd`·`ghvrDevCn`), 행 추가 `btnAdd`+`btnSaveStu`(확인창 없이 '저장되었습니다' 알림만). **날짜가 그 학생 결석일이면 '확인이 필요합니다 … 그래도 저장하시겠습니까?' 확인창** — 자동 '확인'으로 넘기지 말 것. `neis_grading.py cumulative` | grading#003 |
| 동아리활동관리(봉사 일괄등록) | `AMELS40086`(선택창: 학급담임 m00 / 동아리담임 `AMELS40210`) | 학급담임 `els_sdlce01_m00`(단계 단추 부서만들기·부서배정 `m02`·동아리활동관리 — 마지막은 꺼져 있음), 동아리담임 `els_sdlce01_m04` | 누가기록·일괄등록은 **동아리담임 m04** 의 `tabs` '누가기록' → 내장 `m07`: 날짜 `dsActYmd`(시간표상 동아리 날)·`grdActYmd.selectRows([i], true)`(두 번째 인자 true 라야 학생 `dsGicRec` 가 불러와짐), 내용 `speclActSpablMteCn`, 봉사 여부 `servActYn`, `btnBndeSave` 일괄등록. 부서 배정은 m02 `dsStuDptDup`(전입생 빠지기 쉬움) | grading#003 |
| 자율·자치활동관리 / 진로활동관리 (누가기록) | `AMELS40085` / `AMELS40090` | `els_sdlce00_m00` / `els_sdlce04_m00`, '누가기록' 탭 = 내장 `els_sdlce00_m01` / `els_sdlce04_m01` | 날짜 `dsActYmd`(시간표상 그 활동 날, 한 해 전체 — `rmkCn` 교시), 학생 `grdMain.dataSet`(`clsNo`·`speclActYmd`·`speclActSpablMteCn`·출결 `atteAbeHr`/`atteComptHr`, 글 줄도 `comptHr` 0). `grdActYmd.selectRows([i], true)` 뒤 학생 표의 `speclActYmd` 가 그 날짜가 될 때까지 기다린다. **날짜 수십 개를 한 번의 evaluate 로 돌리면 CDP 응답 시간을 넘기고, 브라우저 안 반복은 계속 돌아 다음 실행과 엇갈린다** — 날짜마다 따로 부른다 | grading#014 |
| 봉사활동실적관리 | `AMELS40089` | `els_sdlce03_m00` | 첫 학생 실적 `dsNanumStu`(`bgngYmd`·`actCn`·`actHr`·동아리명), 동아리 봉사 날 `dsActYmdClubActDpt` | grading#003 |
| 학교스포츠클럽활동내역관리 | `AMPHE40017`(체육/스포츠클럽 두 트리 → 선택창) | `phe_phesm02_m00` | 클럽 `dsList`(`pheSscNm`·인원 `cntTotal`), 클럽 고르기는 `grdClubList` 의 `cell-click` 처리기를 `cellIndex: 1` 로 직접 불러야 활동 `dsActList`(`partiDt`·`pheActCn`·`atndStuCnt`)가 옴(`selectRows(…, true)` 로는 안 옴). 창체 반영은 [창의적체험활동(학생부자료기록)] `els_sdlce06_m00` `btnGetSportsClubInfo` — 학생은 데이터 `chk` 칸('true')으로 고르고, 팝업 `els_sdlce02_p00` 의 [가져오기](id `btnCancel`)가 바로 저장, 클럽명만 들어가고 시간은 비는 것이 정상(2026 기재요령: 활동시간 삭제). 활동 [등록]은 `p01` — `dtiCal` 은 날짜+시각(`YYYYMMDDHHmm`), 활동명 필수. 학생별 분 합계는 [학교스포츠클럽특기사항관리] `AMPHE40019` `phe_phesm04_m00` `dsClubMemberList.pheActMNmvl`. 활동 '참가자 추가'(`p02`)는 클럽 회원만 보임 → [학교스포츠클럽관리] `phe_phesm01_m00` 클럽 이름 칸(cellIndex 3) → `p00` 학생 추가(`p05`)가 먼저. 그리드 체크는 `setCheckRowIndex(i, true)`·`clearAllCheck()` | grading#013 |
| 창체 학생부자료기록 | `AMELS40093` | `els_sdlce06_m00` | 영역 코드 20·14(+21·15·22) | grading#001 |
| 학급시간표관리 | `AMELS40022` | `els_edctm00_m00` | 시수표 `dsHcntList` '편차' 줄. UDC(`dsSwcOrgClsCd`) 로딩 뒤 `btnSearch`→`grdWeek.selectRows`+`cell-click`. `mbIsModified` 용 우클릭 시 1교시 월 백업·원복(§4). 담임은 자기 반만 수정 가능 | neis-bot#014·#018, `skills/admin-neis-bot/semester-start-timetable-exploration.md` |
| 주간학습안내 작성·조회 | `AMELS40031`·`AMELS40032` | `els_edctm06_m00`·`m02` | 작성 화면에 저장 안 한 고침(`isModified()`)이 있으면 조회·이동하지 않는다. 주 바꿔 읽기: `cmbWeek.selectItem(i, true)` + `dmSearch` 의 `weekCnt`·`weekBgngYmd`·`weekEndYmd` → `subSelectWikInfo.send()` → `dsWikLrn`(교시 줄 × 요일 칸 `<요일>EtbSbjtNm`·`WikLrnUitNm`·`WikLrnCn`) — 창체 누가기록의 '그날 한 활동' 근거(grading `neis_club.py read-weekly`) | `references/weekly-learning-live-analysis.md` |
| 학생부 자료반영 | `AMELS40215` | `els_slrcm00_m02` | [조회] `btnSearch` → 학생 `dsStu`, **항목별 마지막 반영일 `dsRflDate`**(`itemNm`·`mdfcnDt`: 학년반이력·인적·학적사항·출결상황·창의적체험활동·교과학습발달상황·행동특성및종합의견) — 학기말에 07-24 처럼 지난 학기 날짜면 아직 반영 안 한 것. [전체반영] `btnStuDataRflA`·[개인별반영] `btnStuDataRflP` 는 **학생부에 씀**(교사 허락 뒤). 마감 상태 `dmScrgDdlnInfo.scrgClsDdlnYn` | grading#015 |
| 학생부 자료검증(+맞춤법검사) | `AMELS40216` | `els_slrcm00_m03` | `tab1` 탭 '자료검증'·'맞춤법검사'. [조회] → 항목 `dsVrfcItm`(`vrifyIemScNm`·`detaCeckScCnt` '미검증'/결과·`lastInspYmd`, 9항목: 재학·인적·학적·출결·학폭·봉사·창체·교과·행발). 단추 [전체검증] `btnAllVrfc`·[항목별검증] `btnVrfc`·[전체오류내역조회] `btnSearchAllErrr`(→ `dsVrfcErrList` `errMsg`·`errRsnCn`)·[맞춤법검사] `btn7`(대상 `dsVrfcItm2`: 창체·성취수준및특기사항·행발 — **한 항목씩 `grdVrfcItm2.selectRows([i])`**, 체크로는 '맞춤법항목을 선택해 주세요.'; 학생 `grdStu` 는 맞춤법 탭에서 [조회]해야 참) → 안내 알림 → `subOrgHtmlText` → 검사 창 `edu/sw/swc/slr/cm/swc_slrcm00_m00` 에 결과(`dsSpellMain` 지적 `OrgStr`·`HelpContent`, 대치어 `dsSpellSubList`, 원문 조각 `dsOrg` `nErrorIdx` — '<  학년도 학년  N번 … >' 머리로 학생 구분 — **한 조각에 머리줄이 여럿 들 수 있어 마지막 것**을 씀, 첫 것을 쓰면 번호가 앞 학생으로 밀림). 끝 알림 없음, 두 번째부터 같은 창 데이터가 바뀜(교과 4만 자 ≈ 100초). 학생부 1+2학기 글 전체를 본다·[마감] `btnDdln`. 조회 전 데이터셋엔 빈 줄 7개가 들어 있으니 값으로 판단 | grading#015 |
| 학생부조회및출력 | — (학급담임 > 학생부 > 학교생활기록부 > 학교생활기록부) | `els_slrcm00_m05` | 학생 `dsStu`(19행, 글 칸 없음). 학생 고르기는 **체크** `grdStu.setCheckRowIndex(i, true)`(행 선택만이면 '학생을 먼저 선택해 주십시오'). [개별출력] `btnPrintScrgP`·[전체출력] `btnPrintScrgA` → 확인창 → 알림 → 화면 안 뷰어가 아니라 **Crownix 가 PDF 를 만들어 Chrome 인쇄 미리보기(`chrome://print/`)를 바로 띄움**. 지난 학년 글은 이 PDF 에만 있음 | grading#012 |
| 개인출장관리 | `AMCMC40046` | `srv_mymmm03_m00`, 팝업 `p00` | 목적은 짧게, 행 선택 뒤 승인요청. **목록 읽기**: 처음엔 이번 달만 → `dmSearch` `bsrpBgngYmd`·`bsrpEndYmd`(YYYYMMDD) 바꾸고 `subList.send()` → `dsBsrp`(`bgngYmd`·`bsrpCn` 목적·`dobtNm` 장소·`atrzStsNm`, 상신취소·임시저장도 섞여 나옴) | neis-bot#009, admin-neis-bot SKILL.md 2, yearend#002 |
| 개인근무상황관리 | — | `srv_mymmm00_m00`(신청 `p00`) | `dsMain`. 일일근무상황조회 `srv_mymmm01_m00` 로 다른 교원 출장 패턴 역추적 | neis-bot#015, `references/duty-calendar-extension-analysis.md` |
| 개인정보변경신청 > 연수 | `AMCMC50044` | — | 연수 이수실적 등록 | admin-neis-bot SKILL.md 1 |
| 상담관리 > 상담현황(등록) | `AMDCM30001` | `dcm_schdp01_m01`(`dsDscsnPnsta`), [등록] `btnInsert` → 창 `p01` | 학생 이름 없는 통계형 — 콤보 `rdbDscsnClfScCd`(10 일반상담)·`rdbWeeInstlScCd`(00)·`cmbDscsnLclfCd`(80)→`cmbDscsnMclfCd`(78 개인·96 집단·61 학부모)→`cmbDscsnScCd` 차례로 `selectItemByValue(v,true)`, 인원·`dtiDscsnYmd`·제목·`txaDscsnCn`·`ipbDscsnH/M`(0분이면 거부)·`cmbDscsnOgdpScCd`(08 교사)·`cmbDscsnMediaScCd`(01 면담·02 전화). **개인상담은 성별 혼성 없음**. `btnSave` → "저장하시겠습니까?" → "저장이 완료되었습니다." 담임 상담 원본은 슈파베이스 학급 기록. 참고 구현 `admin-yearend-forms/neis_counsel.py` | yearend#003·#004 |
| 인사기록 > 기본사항(인사기록카드, 읽기) | `AMCMC50043` | `tps_hrdmm00_m00`, 탭 임베디드 `tps_hrdhr00_t01`(개인신상)·`t10`(자격면허)·`hr07_t05`(가족)·`hr07_t22`(경력) | 나의메뉴라 `snavMyMn` 처리기로 연다(§2). 머리 `dmPbass`(성명·직위·최초임용일). 탭 23개는 `tbMain.setSelectedTabItem` 뒤 몇 초 지나야 탭 앱 `dsMain` 이 찬다. 교직 경력 합은 경력 탭 `dmSearch.resultGigan`('N년 M월 D일', 오늘까지·휴직 반영). 주민번호 열(`userRrno`·`famRrno`)은 읽지 않는다. **연수 탭**(`hr07_t14`, `traiHr` 는 분)은 코드로 탭을 고르면 0행으로 남을 때가 있다 → 탭 앱의 `subSearch.send()` | yearend#001·#002 |
| 종합일람표 | `AMELS40122` (학급담임 > 학생부 > 생활통지표 > 종합일람표) | `els_slrap01_m00` | 용지 `rdbPaper`(1=A4, 2=A3) → `dmSearch` 의 `ayr`·`grd`·`clsCd` 가 찬 뒤 `btnSearch`(빠르면 '학년도은(는) 필수 입력입니다.') → 보이는 iframe 안 crownix 뷰어(쪽수 `.crownix-toolbar-pagenum-current` 옆). 저장은 `#crownix-toolbar-save > button` 을 CDP 마우스로 눌러 목록을 펼친 뒤 `#crownix-toolbar-hwpx > button`(HWP 단추는 숨김·꺼짐이라 눌러도 아무 일 없음). `Page.setDownloadBehavior` 로 폴더 지정, 사유 팝업 없음, 이름은 `download-….hwpx`. 첫 쪽 학반 칸은 `<hp:t>3학년  2반</hp:t>` 의 첫 번째 것. 받은 hwpx 는 A4 로 조회해도 **쪽이 A3 가로**라 A4 에 줄여 뽑아야 함: 한글로 PDF 저장 → 프린터 DEVMODE 를 A4·가로·단면으로 두고 쪽을 종이에 맞춰 그림(2026-12-28, 42쪽) | 진행기록 12-23 |
| 명렬표출력 / 학부모서비스승인관리 | `AMELS40038` / `AMELS40004` | `els_srgbm02_m00` / `els_sdlpa00_m00` | 다운로드 사유 팝업 `privateCmtPop`. 조회 조건 `dmSearch`(`grd`·`clsCd`), 반 목록 `dsSwcOrgAuthClsCd` — **담임 권한은 자기 반 1행뿐**이라 다른 반 명렬은 못 받는다(조건을 바꿔 우회하지 않는다). 다른 반 이름·성별은 그 반 담임 자료나 학년 공용 서식(지필답안 양식 등)에서(2026-12-22 학급 편성) | neis-bot#010 |
| 학생선수관리·출결·학교장확인서 | — | — | 학생찾기 팝업 `phe_pheam07_p02` 는 학년 콤보 필수 | `references/student-athlete-workflow.md`, neis-bot#011 |
| PAPS 입력누락·입력마감·측정마감·통계/제출 | `AMPAP40008`·`40011`·`40012`·`40031` | `pap_els…` | 결재 완료 전엔 [제출] 숨김(정상) | `references/paps-submission-workflow.md`, neis-bot#006·#007 |
| PAPS 전입생자료관리·개인별평가입력 | `AMPAP40009`·`40006` | `pap_elsmr05_m00`·`pap_elsmr03_m00` | 입력마감이면 [전입생자료 활용] 숨김(조회는 됨). 풀 때는 측정마감취소 → 입력마감취소, 풀기 전에 통계/제출 화면부터 적어 둠 | `references/paps-submission-workflow.md`, neis-bot#021 |

(`references/` 는 `skills/admin-neis-bot/references/`)

## §8. 증상 → 처방 (오류 문구 그대로 검색)

| 보이는 것 | 원인 | 처방 | 절 |
|---|---|---|---|
| `업무포털 첫 화면의 나이스 링크도, 로그인된 나이스 탭도 없습니다` / 나이스가 열렸는데 메뉴가 관사·연수관리대장뿐이고 `dsAllMenu` 가 0줄 | 업무포털에 나이스 메뉴가 안 실림(포털의 '나이스 통신이 원활하지 않아' 안내) / `assign-gbe.neis.go.kr` 은 **자체(관사, 상훈)** 전용이라 진짜 나이스가 아님 | 업무포털이 로그인돼 있으면 `https://gbe.neis.go.kr/cmc_fcm_lg01_000.do` 를 `Target.createTarget`(뒤에서)으로 바로 연다 → `dsAllMenu` 가 300개쯤인지 확인(2026-12-28, 322개). 업무포털 첫 화면을 새 탭으로 열면 로그인 화면으로 감. `neis_grading.py`·`neis_club.py` 는 2026-12-29 부터 저절로 함(가짜 시험만) | §1 |
| 출력 뷰어(크로닉스) 저장 단추에 CDP 마우스를 보내도 이벤트가 하나도 안 옴(덮개 없음, 단추 켜짐) | 원인 모름(2026-12-23, 같은 날 오전에는 됐음) | 뷰어 iframe 안에서 `pointerdown`·`mousedown`·`pointerup`·`mouseup`·`click` 을 그 단추에 차례로 보냄 → 목록이 열리고 `#crownix-toolbar-hwpx > button` 도 같은 방법으로 저장됨 | §7 |
| K-에듀파인(Nexacro) 연장 단추(`.btn_TF_Continue`)에 `el.click()` 을 보내도 무반응(`눌렀는데 안 늘어남`) | Nexacro `BODY#mainframe` 에 `click` 리스너가 없고 `mousedown` → (`window`) `mouseup` 만 처리(`isTrusted` 검사 없음) | 버튼 가운데 좌표로 `mousedown`(button 0, buttons 1) → `mouseup`(button 0, buttons 0) 을 `bubbles: true` 로 보냄(from-neis#009 v1.7.9) | §8 |
| `장시간 서비스를 이용하지 않아 세션이 종료되었습니다`(CM-SYE-0029)인데 다른 화면은 되고 전용 탭도 로그인 상태 / 같은 까닭의 `자료권한이 존재하지 않습니다`(CM000) | 로그인 문제가 아닐 수 있다. 다른 화면을 닫을 때 전역 권한 필터(`_SWCDATA`)가 지워짐 | 알림을 닫고 **그 화면 탭을 닫았다가 새로 연다**(2026-12-23 학생부조회및출력에서도 그대로 풀림). 새로 열어도 나오면 그때 재로그인 (neis-bot#017 함정 3, 성적처리#016) **이때는 조회·저장이 모두 거절된 것** — 표에 앞 글이 남아 저장된 것처럼 보이니, 조회 전에 데이터셋을 비우고 새로 연 화면에서 다시 읽어 확인(grading#017) | §2 |
| `자료권한이 존재하지 않습니다.[CM000]` | 결석신고서·체험학습 화면(eds)을 연 뒤 이미 열린 출결관리의 권한이 바뀜 | 신청서 화면은 읽고 닫고, 출결관리 탭을 닫았다 다시 연다 | §2, §7 |
| 다시 로그인했는데 `나이스가 열리지 않았습니다(로그인·인증서 확인).` | 전용 탭이 `executeNeisLogout.do` 로그아웃 화면에 남아 그 탭을 다시 씀 | 로그아웃 주소인 전용 탭은 닫고 업무포털 링크로 새로 연다(classmanage-semester-grading ISSUE-009) | §1 |
| 학생부 [개별출력] 뒤 `chrome://print/` 창이 뜸(인쇄 미리보기) | 학생부조회및출력은 PDF 를 만들어 바로 인쇄 미리보기로 보냄 | 인쇄 안 할 거면 그 창 안 `cr-button.cancel-button`(shadow DOM 안)을 눌러 닫는다 — `/json/close/<id>` 로는 안 닫힘. 자동으로 [인쇄]는 절대 누르지 않는다(기본 대상이 실제 프린터일 수 있음) | §7 |
| 나이스에서 PDF 로 저장한 학생부가 `….pdf.pia` 가 되고 앞 바이트가 `%PDF-` 가 아님 | 학교 PC 의 개인정보 보호 프로그램 **Privacy-i**(`C:\Program Files (x86)\Privacy-i\`, `.pia` = `PIEncrypt.exe`)가 개인정보가 든 파일을 저장 즉시 암호화 | 우회하지 않는다 — 선생님이 Privacy-i 로 풀고, 쓴 뒤 원본은 지운다 | §7 |
| `[안내] : 자료권한이 존재하지 않습니다.` (교과평가 저장·조회) | 영역 콤보와 성취기준 목록이 엇갈림(앞 영역 것이 남음) — 저장 안 됨 | 고침 되돌리고 화면을 닫았다 새로 연 뒤, 줄의 `relmNm`·`sccesCtrCn` 이 고른 것과 같은지 보고 저장 | §4 |
| CDP 마우스 클릭이 아무 일도 안 함(단추는 켜져 있음) | 주인 화면이 닫힌 알림·확인창이 남아 `.cl-overlay` 가 덮음 — 실행 중인 앱만 훑으면 안 보임 | `elementFromPoint` 로 덮개 확인 → 저장 안 한 고침이 없는지 보고 `.cl-dialog.modal-msg` 의 단추로 닫음 | §5 |
| `저장할 내역이 없습니다` | 데이터셋만 바꿔 `mbIsModified` 가 false | 고침 처리기를 먼저 태움 | §4 |
| '저장 ✅' 인데 재조회하면 빈칸 | 확인창 `optMsg` 가 빈 1초 사이에 '확인' | 글이 보인 뒤 누름, 확인은 재조회 값 | §5, §4 |
| `2개 이상의 메뉴가 선택 되었습니다` | 메뉴 열기를 여러 번 부름 | 한 번 부르고 기다림, 쌓인 창은 항목을 골라 없앰 | §2 |
| `The value of the item is duplicated` | `dispatchEvent` 로 이벤트 강제 | CDP 마우스 클릭, `selectItemByValue` | §4 |
| `[안내] : 해당 업무 프로그램의 로그를 확인해주세요.` | 입력값이 너무 김(출장목적 115자) | 짧게 | §4 |
| `저장 후 접수 하시기 바랍니다.` | 체험학습 신청서를 저장 없이 접수 | [저장] 먼저 | §4 |
| `반일은 교시 선택이 필요합니다.` | 전일인데 교시가 빈 신청서 | 전일 줄만 교시 `99`, 반일이면 멈춤 | §7 |
| `자료를 먼저 선택하여 주십시오` | `btnDdHr` 전에 기간 행 체크 안 함 | 행 체크, 단일 기간이면 생략 | §6 |
| [승인요청] 눌러도 아무 반응 없음 | 그리드 선택 행 없음 | `selectRows([0])` 후 클릭 | §6 |
| `변경사항이 반영되지 않았습니다. 계속 하시겠습니까?` (늦게 뜸) | 입력폼 [돌아가기] | 반복 확인 | §5 |
| `작업내용이 저장되지 않았습니다. 종료하시겠습니까?` | 결재자지정 창을 저장 없이 닫음 | 의도한 것이면 확인 | §6 |
| `부재중인 결재자 … 계속 진행하겠습니까?` | 결재자 부재 | 상신 **전에** 교사에게 알림([취소]해도 상신된 사례) | §6 |
| `Inspected target navigated or closed` | 나이스 로그아웃(세션 1시간) | 화면 열기(`open`) 다시 → 업무포털 링크로 새 탭(재로그인 없이 될 때 많음), 안 되면 교사 재로그인 | §1 |
| `isOpenMenuId` TypeError | 가려진 채 만든 창 | 새 창 말고 9222 세션 탭 + focus emulation | §1 |
| `Emulation.setFocusEmulationEnabled` 에서 120초 멈춤 | 남의 탭이 알림창에 막힘 | 8초 시험 후 건너뜀 | §1 |
| `connect_over_cdp` 120초 넘게 멈춤 | 확장 대상 많은 프로필 | 웹소켓 직접 연결 | §1 |
| `Cannot read properties of null (reading 'lookup')` | 나이스가 상세창을 스스로 닫음 | 닫힌 창은 건너뜀 | §5 |
| `Extension context invalidated` | 확장 재로드 뒤 옛 탭 | NEIS 탭 새로고침 | §1 |
| 'websocket-client 설치' 로 멈춤 | 다른 venv 의 python | 시스템 Python | §1 |
| `조회 응답을 확인하지 못했습니다` | 리소스 타이밍 버퍼 가득 | 버퍼 늘리고 비움 | §3 |
| 읽은 값이 앞 달·앞 조건 값(예: 마감 5/5) | 데이터셋에 앞 자료가 남음 | 비우고 다시 채워질 때까지 기다림 | §3 |
| `read` 결과 0행 | [조회] 전 화면 | `btnSearch` 후 다시 읽기 | §3 |
| 상세 화면을 못 엶 / 그리드 셀 못 찾음 | 숨은 MDI 탭(크기 0) 또는 가상 스크롤 | MDI 활성화 / 처리기 직접 호출 | §2, §3 |
| 첨부 받기에서 `선택한 파일이 없습니다` | 다른 상세창의 RAONK iframe 을 고름 | 상세창 하나만, 파일 수·선택 수 대조 | §7 |
| 결재 끝난 결석·체험학습이 출결에 없음 | 나이스는 자동으로 안 넣음 | 담임이 일일출결에 입력(`neis_grading.py attendance`) | §7 |
| 오늘 결석이 '해당 학생 없음' | 나이스에 아직 입력 안 됨 | '입력된 기록 없음' 으로 해석 | from-neis#014 |
| 결재자 추가했는데 안 보임 | 표시가 늦음 | 읽기만 다시, 추가 반복 금지(중복) | §6 |
| `grdWeek` `cell-click` 시 `Cannot read properties of null (reading 'getValue')` | `dsWeekList` 0행 또는 `selectRows` 없이 `doReSrch` 호출 | UDC 로딩 뒤 `btnSearch`→`dsWeekList` 확인→`selectRows([wIdx])` | §7 |

---

## §9. 참고 구현 (실제로 돌아간 코드 — 읽고 가져와 고쳐 쓰기)

공용 코드로 묶지 않는다. 한 곳을 고치면 그것을 부르는 스킬이 모두 함께 깨질 수 있기 때문이다(교사 결정 2026-12-08). 새로 만들 때 아래 파일을 **읽고**, 필요한 부분을 내 스킬로 가져와 내 화면에 맞게 고친다. 가져온 곳은 내 코드 주석에 한 줄 적어 둔다(나중에 원본이 고쳐지면 비교할 수 있게).

| 하고 싶은 일 | 참고할 파일 · 함수 | 확인된 때 |
|---|---|---|
| 전용 탭 열기·탭 id 저장·8초 시험·focus emulation | `skills/classmanage-semester-grading/scripts/neis_grading.py` — `Tab`, `own_tab_id`, `open_own_tab` | 2026-12 실사용 |
| 메뉴 ID 로 화면 열기·닫기 | 같은 파일 — `open_menu`, `close_menu` | 2026-12 실사용 |
| 확인창은 글이 보인 뒤 누르기, 저장 뒤 재조회 확인 | 같은 파일 — `HELPERS` 의 `dialogs`, `save`, `apply_grid` | 2026-12-03 이후 |
| 셀 클릭 처리기 직접 부르기(출결 연속입력), 앞 자료 비우고 읽기 | 같은 파일 — `att_month`, `att_put`, `reopen_att` | 2026-12-07·08 실사용 |
| 팝업 가져오기 → 본 화면 저장 → 재조회(전입생 이전 학교 자료) | 같은 파일 — `cmd_prev`, `cmd_prev_report` | 2026-12-04 실사용 |
| 결재자지정(p04)·승인요청·상신 (확장 프로그램 JS) | `skills/teacherlesson-from-neis/extension/absence-workflow.js` | v1.5.9~ 실사용 |
| 결재자지정(p04) (파이썬) | `skills/admin-neis-bot/neis_absence_report.py` | 2026-11 |
| 출장신청 채우기·승인요청 | `skills/admin-neis-bot/neis_business_trip.py` (§6·neis-bot#009 함정 먼저) | 2026-11 |
| 전용 탭 id 파일 고정, 스캔 공문 수동 값 | `skills/admin-neis-bot/neis_student_athlete.py` | 2026-11-23 |
| 가상 스크롤 그리드 전부 읽기 | `skills/admin-neis-bot/neis_collect_semester_timetable.py` (Selenium — 탭 고르기는 위 `Tab` 방식으로 바꿔 쓸 것, neis-bot#014) | 2학기 초 시간표 작업(`semester-start-timetable-exploration.md`) |
| 개인정보 다운로드 사유 팝업 | `skills/admin-neis-bot/submit_download_reason.py`, `export_student_roster.py` | 2026-11-23 |
| 읽기 전용 조회 두 화면 모아 보기 | `skills/admin-neis-bot/neis_afternoon_duty_dates.py` | 2026-12-04 |
| 나의메뉴 화면 열기·인사기록 탭 읽기(읽기 전용) | `skills/admin-yearend-forms/neis_me.py` — `open_screen`, `read_tab`, `career_until` | 2026-12-16 실사용 |
| 나이스 밖 일반 사이트의 내 탭 하나 다루기 | `skills/_shared/cdp_tab.py`(이미 있는 범용 도우미 — 나이스 전용 동작은 넣지 않는다) | — |

참고 구현이 바뀌거나 더 나은 예가 생기면 이 표를 고친다.

## §10. 이 파일을 고치는 법

- 나이스에서 **새로 알게 된 것**(화면 동작, 함정, 메뉴 ID, 오류 문구)은 그 스킬 `ISSUES.md` 에 경위를 적고, **같은 커밋에서 이 파일의 해당 절에 한두 줄로** 옮긴다. 이슈 항목에는 `→ 노하우: docs/knowhow/neis.md §N` 을 남긴다.
- 덧붙이기보다 **고쳐 쓰기**: 같은 내용이 이미 있으면 그 줄을 다듬는다. 틀린 것으로 밝혀지면 지운다(경위는 이슈에 남아 있음).
- 한 줄 = **규칙 + 왜 + (출처)**. 오류 문구는 그대로 적고 §8 표에도 한 줄 넣는다.
- 화면을 처음 다뤘으면 §7 표에 한 줄(메뉴 ID·화면 ID·핵심·자세히).
- 학생·학부모 이름, 전화번호, 사유 내용은 쓰지 않는다(공개 저장소).
- 새 스크립트가 실제 나이스에서 잘 돌았으면 §9 참고 구현 표에 한 줄(하고 싶은 일 · 파일·함수 · 확인된 때).
