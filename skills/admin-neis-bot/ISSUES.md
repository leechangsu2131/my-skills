# admin-neis-bot 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다. 양식은 맨 아래 주석 참고.
> **나이스 노하우 정리본: [docs/knowhow/neis.md](../../docs/knowhow/neis.md)** — 이 파일은 경위(일기)다. 해결된 항목의 배울 점은 거기로 옮겼고, 항목에 `→ 노하우` 로 표시했다. 새로 알게 된 것은 같은 커밋에서 두 곳에 적는다.

## 🔵 진행 중

### ISSUE-011: 학생선수 대회 참가 처리 자동화(neis_student_athlete.py) — 실제 승인요청·상신 미검증 (2026-11-23)
- **상태**: 🔵 진행 중
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §1·§2·§4
- **검증됨(2026-11-23)**: `status`(출결관리 조회·캐시), `case`/`draft`(지난 검도대회 공문으로 실제 기안 10211과 같은 본문 생성), `request` 체크까지, `register` 저장 직전까지.
- **검증됨(2026-11-23 추가)**: `register --apply` 실제 저장 2명(태권도 개인운동선수, 세부종목 격파). 저장 뒤 '해당 자료를 저장하시겠습니까?' → 내용 없는 알림 → `status`로 등록 확인.
- **미검증**: `request --apply`(승인요청 → 기안창), `--sancr` 결재선 지정, `submit` 상신. 다음 실제 대회 때 사용자와 함께 한 단계씩 확인 후 여기 기록.
- **함정·해결**:
  1. 메뉴 텍스트에 숨은 접근성 문구(`체육 0단계 메뉴항목`, `학생선수관리 2단계`) → innerText 첫 줄에서 `\s*\d단계.*$` 제거 후 비교. `offsetParent`는 fixed 요소에서 null이라 `getClientRects()`로 가시성 판단.
  2. 등록 입력폼에서 체크박스·콤보에 `dispatchEvent`로 이벤트를 강제하면 종목 콤보 항목이 중복 추가돼 "The value of the item is duplicated" → 체크박스는 CDP 마우스 클릭, 콤보는 `selectItemByValue`.
  3. 학생찾기 팝업(`phe_pheam07_p02`)은 학년 콤보가 필수(기본 1학년) → 학년 모르면 1~6학년 순회.
  4. 입력폼 [돌아가기] 뒤 "변경사항이 반영되지 않았습니다. 계속 하시겠습니까?" 확인창이 늦게 뜸 → 반복 확인.
  6. 이전 실행이 남긴 결재요청 팝업이 화면을 가리면 MDI 탭 전환·체크박스 클릭이 안 됨(요소 rect 0) → `open_screen`이 내 팝업(pheam10_p00, pheam07_p02)을 먼저 닫음. 체크박스는 값이 바뀔 때까지 재클릭.
  7. 협회 공문이 스캔 PDF(글자 없음)면 `case`가 못 읽음 → 쪽 이미지를 보고 `--set contest= place= sender= docno= docdate= period=` + `--students` + `--days`로 채움. 태권도장 ‘출석인정 요청’ 공문이 붙임 뒤쪽에 학생 학년·반·이름으로 들어 있는 경우가 많음.
  8. JS가 undefined를 돌려주면 JSON에서 키가 빠짐 → 파이썬은 `dict.get`.
  5. 내가 연 NEIS 탭을 다른 세션(3-2 명렬표 작업)이 잡아 내 화면 인스턴스가 사라짐(ISSUE-004 재발) → 스크립트는 전용 탭 id를 `data_dir/student_athlete/tab.txt`에 고정, 없으면 `/json/new`로 새로 만듦. 세션 만료 시 업무포털 `a.menuBtn[id*="gbe.neis.go.kr/cmc_fcm"]`의 id(SSO URL)로 이동해 로그인.
- **관련 파일**: `neis_student_athlete.py`, `references/student-athlete-workflow.md`

## 📌 백로그

### ISSUE-014: 시수 편차 확인만 할 때 — 전용 탭에서 시수표 '편차' 줄만 읽기 (2026-12-03)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §7
- **배경**: 학기말 성적처리 전 '시수 편차 0' 확인. `neis_collect_semester_timetable.py` 는 Selenium 으로 **처음 찾은 cpr 창**에 붙고 학기·학년·반 콤보를 바꿔 [조회]하며 27주를 모두 돈다 → 같은 Chrome 에서 다른 세션이 나이스 작업 중이면 그 탭을 건드릴 수 있고, 확인만 하기엔 무겁다.
- **한 것**: 성적처리 스킬의 전용 탭(`classmanage-semester-grading/scripts/neis_grading.py` 의 `open_own_tab`)에서 메뉴 `AMELS40022`(학급시간표관리, `edu/sw/els/edc/tm/els_edctm00_m00`)를 `doOpenMenuToMdi` 로 열고 `btnSearch` 한 번 → `dsHcntList` 4행(`cn` = 기준시수 / **편차** / 입력시수…, 과목 열 `sbjtCd<orgaCd>_<sbjtCd>`)에서 '편차' 줄이 모두 0 인지 본다. 저장 없음, 몇 초.
- **할 일**: 수집 스크립트에 `--hours-only`(편차 줄만) + 특정 탭 지정(CDP 대상 id)을 넣거나, 위 방법을 작은 스크립트로.
- **진행(2026-12-05, S8 claude-web-176)**: `--hours-only`(조건 설정·[조회] 뒤 '편차' 줄만 읽음, 파일 안 만듦, 모두 0 이면 종료 코드 0·편차나 빈 칸이 있으면 2·줄을 못 찾으면 1)와 `--tab-id` 추가. 화면은 미리 열려 있어야 함. 가짜 시험만 — **교사 PC 에서 실제 화면 확인 필요**(`cn` 값이 '편차'인지, `--tab-id` 가 크롬 창 손잡이와 맞는지).

### ISSUE-012: RamNeis 에서 배울 것 — 열어 둔 탭 그대로, 한 번에 끝나는 일, 출결 대조 (2026-11-28)
- **상태**: 📌 백로그
- 참고: 예람쌤 RamBot·RamNeis 사용 가이드(교사 개인 드라이브 `my-skills-개인자료\resource\guide-rambot.pdf`·`guide-ramneis.pdf`, 2026-11-28 읽음). 기능 생각만 가져오고 글·그림·코드는 베끼지 않는다.
1. **열어 둔 탭 그대로 쓰기**: 새로 로그인하면 같은 계정이 두 번 접속돼 한쪽이 끊김 → 교사가 열어 둔 나이스 탭을 찾아 씀(ISSUE-004 와 같은 문제, 탭 고르는 규칙 정리)
2. **자주 하는 일은 명령 하나로**: 출장·조퇴·41조 연수를 AI 가 버튼마다 누르지 않고 스크립트 하나로 채우기→상신(`neis_business_trip.py` 를 그 모양으로, 조퇴·연가 추가). "채우기만" 이면 상신 전에 멈춤
3. **화면 글자 목록**: admin-edufine ISSUE-013 ① 과 같은 `cdp_tab.outline()` 을 나이스에도
4. **출결 대조**: 하이클래스·체험학습 신청서와 나이스 출결을 맞춰 보고 다른 날만 보여 주기(넣기는 교사 확인 뒤) — teacherlesson-from-neis 의 출결 조회와 이어짐
5. **할 수 있는 일 목록**: "할 수 있는 일 보여 줘" 에 이 스킬의 스크립트별 한 줄 목록을 답하게(SKILL.md 표)

### ISSUE-007: 학년별 측정현황(D80) 승인요청 필요 여부 미확인 (2026-11-19)
- **상태**: 📌 백로그
- **증상**: 측정마감 후 학년마다 "승인요청" 버튼이 생김. 통계(D81) 결재만 올렸음.
- **원인**: 학년별 측정현황(D80)에도 별도 승인요청이 필요한지는 아직 확인되지 않음.
- **해결/조치**: 학교 관례 확인 후 필요하면 통계와 같은 결재자지정 방식으로 상신.
- **관련 파일**: 확인 필요 (D80 화면을 다루는 스크립트 경로 미확인)


### ISSUE-008: K-에듀파인 공문 본문은 브라우저에서 읽을 수 없음 (2026-11-20)
- **상태**: 📌 백로그 (우회: 사용자 저장)
- **원인**: 본문 열기가 브라우저 안의 페이지가 아니라 Windows 네이티브 뷰어 실행으로 넘어가 CDP가 확인창·뷰어 내용을 읽지 못함.
- **증상**: 업무포털 → K-에듀파인(`klef.gbe.kr/keris_ui/main.do`)에서 문서 제목 클릭 시 `doCallClientAppExtra(HCLTAPP_VIEW, '<문서ID>', '0')` 호출 → Chrome 확인창 "WXSClient MFC 응용 프로그램을(를) 여시겠습니까?" → 네이티브 뷰어로 열림. CDP로는 확인창·뷰어 모두 접근 불가.
- **되는 것(읽기)**: 업무포털 '공람 N' 클릭 → 새 탭 `portal/link.do`(자동 제출이 멈추면 `#frmLink`를 `/keris_ui/main.do`로 submit) → 공지 팝업 여러 개('닫기' 좌표 클릭) → 문서관리 > 문서함 > **문서등록대장**에서 제목 검색(기본 1개월, 우리 학교 접수·생산 문서 전부). 통합검색은 타 학교 문서까지 섞임. 공람대기는 이미 공람한 문서가 안 나옴.
- **조치**: 사용자에게 저장을 부탁하지 말고(사용자 요청, 2026-11-20) 목록에서 문서 체크 → **디스크(저장) 아이콘**으로 직접 내려받아 `Downloads\공문`에서 읽는다. 저장 아이콘이 목록 엑셀인지 본문·첨부인지는 다음 사용 때 확인해 여기에 기록할 것. 안 되면 그때 사용자에게 저장 요청.
- **주의**: 저장된 첨부 중 확장자가 .xlsx/.hwpx인데 실제 내용은 텍스트 덤프(첫 바이트 `=== `)인 파일이 있었다. openpyxl이 BadZipFile을 내면 UTF-8 텍스트로 읽어 본다.
- **관련 파일**: 확인 필요 (네이티브 뷰어 호출을 처리하는 코드 경로 미확인)

### ISSUE-009: 출장신청(neis_business_trip.py) 실제 상신 시 함정 (2026-11-20)
- **상태**: 📌 백로그 (스크립트 반영 필요)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §4·§6
- **증상**: 출장신청 화면에서 메뉴 오류, 승인요청 무반응, 서버 거부, 기간 동기화 알림, 결재선 누락, 부재중 결재자 확인창의 예기치 않은 상신이 발생할 수 있음.
- **원인**: 아래 번호별 현상 중 메뉴 호출 오류·행 미선택·긴 목적문·기간 행 미선택·기본 결재선 부재는 확인됨. 부재중 확인창에서 취소 후 상신된 사례의 원인은 확인 필요.
- **해결/조치**: 아래 번호에 재현 조건과 확인된 우회 방법을 정리함.
- **반영(2026-12-05, S8)**: 2번 — `--apply` 의 승인요청 전에 `grdMain.selectRows([0])`, 선택이 안 되면 누르지 않고 종료 코드 1. 가짜 화면 시험만(실제 NEIS 미확인). 이전에는 조용히 아무 일도 없었을 수 있는 단추가 이제 실제로 눌림. 6번(부재중 결재자)은 아직 반영 안 됨 — `--apply` 전에 결재선·부재 여부를 눈으로 확인.
  1. `openMdiMenu("AMCMC40046")` 내부 오류(`voMainApp` 미정의 → hasAppMethod)로 스크립트 재확인 단계가 예외. 메뉴 자체는 열림 → 잠시 후 재실행하면 `popup_already_open`/btnAply 경로로 진행됨. 재실행 전 `srv_mymmm03_p00`이 하나만 떴는지 확인(btnAply 중복 클릭 주의, 팝업은 10~20초 늦게 뜸).
  2. 팝업 `btnAply`(승인요청)는 `grdMain.getSelectedRowIndex()`가 없으면 **조용히 return** → `grdMain.selectRows([0])` 후 클릭.
  3. 출장목적이 길면(115자, 공문번호+공문제목 포함) 서버가 "[안내] : 해당 업무 프로그램의 로그를 확인해주세요." 로 거부. **목적은 짧게**(사용자 지시, 예: "체력왕 선발대회 입상 상장 수령") → 통과. SKILL.md의 "공문번호·공문제목 필수 기재" 관례와 충돌하므로 짧은 목적을 기본으로.
  4. `btnDdHr`(동일시간설정)는 기간 행 체크가 없으면 "자료를 먼저 선택하여 주십시오" 알림. 단일 기간·단일 출장자면 생략 가능(출장자 시간은 스크립트가 이미 맞춤).
  5. 기안 창 결재선은 비어 있음(기본 결재선 없음) → 사용자에게 결재선 확인 후 p04로 추가(ISSUE-005).
  6. 상신 시 "부재중인 결재자 ○○○ 계속 진행하겠습니까?"에서 [취소]를 눌렀는데도 출장이 상신(진행)으로 등록됨(2026-11-20, 원인 미확인). 부재중 경고가 예상되면 **[상신] 누르기 전에** 결재자 목록의 부재중 여부를 확인하고 결재선을 조정할 것.
- **관련 파일**: `neis_business_trip.py`

## 🟢 해결됨

### ISSUE-23: 동아리 중복 삭제 파일이 날짜와 기록 내용을 확인하지 않음 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: 파일을 실행하면 고정된 세 번째 날짜의 같은 학생 두 번째 기록을 바로 삭제·저장했음.
- **원인**: 날짜를 행 번호로 골랐고 기록 내용 비교와 실행 확인을 하지 않았음.
- **해결/조치**: 활성 스킬 표에서 제거하고 `legacy/`의 문자열 보관본으로 옮겨 실행 불가능하게 했다. 날짜·내용 일치·APPLY_NEIS 조건을 갖춘 실제 대체 구현은 미확인.
- **관련 파일**: `legacy/neis_club_delete_dups.py`, `SKILL.md`, `tests/test_legacy_club_cleanup_is_inert.py`
- **종류**: 기록 삭제 안전성
- **노하우**: → 노하우: SKILL.md '고칠 때'

### ISSUE-22: 결석신고서 접수 때 구분을 덮거나 빈칸을 넘김 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: 결석신고서 접수 때 구분을 덮거나 빈칸을 넘김.
- **원인**: 저장 직전 구분 콤보에 01을 대입했고 빈 선택을 검사하지 않았음.
- **해결/조치**: dry-run 에서 상세창을 열어 저장 없이 학생별 구분 표를 보이고, apply 직전 다시 읽는다. 빈칸·읽기 실패가 있으면 접수를 시작하지 않는다. 상세창 처리 실패도 성공으로 치지 않고 실패 대상이 있으면 상신하지 않는다. 가짜 드라이버 시험 통과, 실제 나이스 화면은 미확인.
- **관련 파일**: `neis_absence_report.py, SKILL.md, docs/knowhow/neis.md`
- **종류**: 기록 정확성
- **노하우**: → 노하우: SKILL.md '고칠 때'


### ISSUE-021: 마감·통계 결재가 끝난 뒤 온 전입생의 PAPS 기록 넣기 (2026-12-24)
- **상태**: 🟢 해결 — 마감취소 → 전입생자료 활용 → 빈 종목 입력 → 재마감까지 실제로 저장하고 재조회로 확인
- **증상**: 보건 쪽에서 "전입생 팝스 자료가 없다, 전 학교가 입력을 안 했다"고 연락. 전입생자료관리를 조회하니 전 학교 기록은 있었고, 우리 학교 자료로 활용하지 않은 상태였음.
- **막힌 것**: ① 입력마감이라 [전입생자료 활용] 버튼이 숨음 → 측정마감취소 → 입력마감취소 순서로 풂 ② 전 학교와 순발력 종목이 달라 한 칸이 빔 → 개인별평가입력에서 따로 입력 ③ 확인창 글을 너무 일찍 읽어 빈칸 → 다시 읽고 누름.
- **내 실수**: 마감을 풀기 전에 통계/제출 화면을 안 봐서, 최종제출일시가 빈칸인 것이 원래 그런지 마감을 풀어서인지 가리지 못함.
- → 노하우: [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §7
- → 절차: [references/paps-submission-workflow.md](references/paps-submission-workflow.md) "마감한 뒤에 전입생이 왔을 때"

### ISSUE-006: PAPS 통계 결재 완료 후 교육청 제출 남음 (2026-11-19)
- **상태**: 🟢 해결 (2026-12-29) — [제출] 실행, 다시 조회해 최종제출일시 확인
- **경과**: 12-24 에 최종제출일시가 빈칸인데 닫았다가 12-29 지역청에서 미제출 연락이 옴. 빈칸이 곧 미제출이었음 → `references/paps-submission-workflow.md` 의 '제출했는지는 최종제출일시로만'
- **증상**: 승인요청 상신 후 "상신(진행)", `btnSend.enabled=false` 라 [제출] 버튼이 숨겨짐.
- **원인**: 결재 완료 전에는 제출 불가(정상 동작). 결재가 끝나면 [제출] 이 보인다(2026-12-24 확인).
- **관련 파일**: `references/paps-submission-workflow.md`

### ISSUE-020: 학생 출결 기록을 신청현황과 혼동해 놓침 — 월별 출결부로 재확인 (2026-12-09)
- **상태**: 🟢 해결 — 2026년 2학기 월별 기록을 다시 대조함
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §3·§7
- **증상**: `결석자및개인별출결현황`의 집계 조회에서 확인할 학생 기록이 나오지 않아, 해당 학기 결석 등이 없다고 잘못 판단할 수 있었다. 이 화면은 날짜별 출결부가 아니며 조회 조건이 실제 화면에 반영됐는지도 따로 확인해야 한다.
- **원인**: 신청서 목록·집계 화면을 기록된 출결의 근거처럼 취급했다. 교외체험학습·결석 신청이 완결돼도 일일출결부에는 자동 반영되지 않고, 반대로 기록은 신청현황과 별개로 날짜 칸에 남는다.
- **해결/확인**: 2026년 8~12월을 `AMELS40057`의 `els_srgaa01_m02` 월별 출결부에서 다시 조회했다. 매달 `cmbMm`을 `MM` 두 자리로 선택하고 조회 전에 `dsSelectMonthAtted`와 `dmFinInfo.atteFinYn`의 이전 값을 비운 뒤, 결과 행·마감 정보가 채워지고 `dmSearch.ocrnMm`이 선택 월과 같을 때만 읽었다. 필요한 학생 행만 대조했으며 이름이나 개인별 날짜·기호 결과는 이슈 로그에 남기지 않는다.
- **다음에**: “기록된 현황” 요청에는 신청서·오늘 현황·집계 화면만 보고 없다고 답하지 않는다. 학년·반 확인 후 2학기 각 월 출결부의 날짜 칸을 확인하고, `♡`·`♥`·`▲`·`△`는 각각 질병·미인정·기타·출석인정 결석으로 해석한다. 출결부는 기호만 제공하므로 결석 세부 사유나 시각은 별도 기록 화면에서 확인해야 한다.
- **검토 뒤 보완(2026-12-13)**: 위 네 기호는 결석뿐이다. 지각·조퇴·결과의 칸 기호는 확인된 기록이 없어 다른 표시가 있는 칸도 알리고, 종류는 {비고등록} 팝업 `dsBigoRegd`(ISSUE-017 의 12-11 실제 입력에서 확인)로 읽는다. 출결 조회 목적으로 그 팝업을 읽어 본 것은 아직 없음(확인 필요).
- **Playwright 메모**: 이번 연결에서도 Python Playwright `connect_over_cdp`는 브라우저 WebSocket 연결 뒤 초기화 응답을 받지 못해 시간 초과했다. `/json/list`에서 각 NEIS 페이지를 분리해 8초 응답 시험을 한 뒤, 응답하는 기존 탭에 저장소의 `neis_grading.Tab` 방식으로 붙어 월 조회를 마쳤다. 멈춘 페이지는 닫거나 알림을 누르지 않았다.
- **관련 파일**: `skills/classmanage-semester-grading/scripts/neis_grading.py`(`Tab`, `att_month`), `skills/teacherlesson-from-neis/extension/popup.js`(`collectStudentStatusOnNeis`)

### ISSUE-019: 9222 실행 파일 정리 — 크롬을 모두 끄거나 다른 프로필을 쓰던 옛 파일 6개 지움 (2026-12-11, 교사 승인)
- **상태**: 🟢 해결 (2026-12-11)
- **증상**: 9222 가 나이스·에듀파인·작업반장 공용 크롬이 됐는데, 이 폴더에 9222 실행 파일이 8개. 일부는 `taskkill /f /im chrome.exe`(교사 크롬까지 모두 끔)·켤 때마다 프로필 삭제·`%TEMP%`(저장소 센스가 지움)·기본 `User Data`(크롬 136+ 원격 조종 막힘)·`%USERPROFILE%\neis_chrome_profile_9222`(다른 폴더 → 9222 두 개가 엉킴, admin-edufine ISSUE-014).
- **한 일**: 지움 — `launch_chrome.ps1`, `launch_chrome_clean_9222.bat`, `launch_chrome_via_edufine.bat`, `start_chrome_cmd.bat`, `launch_school_neis.bat`(9222 크롬을 찾아 끄고 다른 폴더로 켬), `launch_school_neis.ps1`. 남김 — `launch_chrome.bat`·`나이스_마스터크롬.bat`(둘 다 `chrome-9222`, EVPN·나이스 탭). 사이트 없이 켜기만은 `../admin-edufine/launch_chrome_only.bat`.
- **이어서(같은 날, 교사 "필요없다면 정리")**: 아무도 부르지 않던 9222·Edge 띄우기 `.py` 11개(`force_launch_9222.py`, `launch_master_chrome.py`, `launch_chrome_port_9999.py` 등)와 `../admin-edufine/launch_chrome_default.bat`(기본 프로필 — 크롬 136+ 막힘), `../admin-class-buy/scripts/launch_edufine_chrome.bat`(`%TEMP%` 프로필)도 지우고 안내는 `launch_chrome_only.bat` 으로. 옛 프로필 폴더(`%USERPROFILE%\neis_chrome_profile_9222`, `%TEMP%\neis_chrome_profile_9222`, 합쳐 약 700MB) 지움 — 쓰는 크롬이 없는 것을 확인하고.
- → 노하우: `docs/knowhow/neis.md` §1 '9222 프로필 폴더'
- **관련 파일**: `launch_chrome.bat`, `나이스_마스터크롬.bat`, `../admin-edufine/launch_chrome_only.bat`

### ISSUE-018: 학급시간표관리(`AMELS40022`) 주간 수업 맞바꾸기 — UDC 로딩 대기·행 선택·1교시 백업 (2026-12-08)
- **상태**: 🟢 해결 — 2026-12-08 16주차(12/9 수 2교시 ↔ 12/10 목 4교시) UI 반영 후 교사 저장, 재조회로 서버 반영 및 전 과목 편차 0 확인
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §3·§4·§7·§8
- **발견한 함정**:
  1. **화면 열린 직후 `[조회]`**: `btnSearch` 컨트롤이 생기자마자 클릭하면 학년도·학기·학년·반(`udcswcauth1~4`)이 채워지기 전이라 `dsWeekList` 가 0행으로 남음.
  2. **주차 선택 오류**: `dsWeekList` 가 0행이거나 `grdWeek.selectRows([wIdx])` 없이 `cell-click` 처리기(`onGrdWeekCellClick` → `doReSrch`)를 부르면 `TypeError: Cannot read properties of null (reading 'getValue')` 발생.
  3. **우클릭 플로팅 메뉴 부작용**: `mbIsModified = true` 를 켜려고 `(rowIndex: 0, cellIndex: 1)` 에 우클릭 플로팅 메뉴 첫 과목 버튼을 누를 때, 1교시 월(`monInfo`·`monOtpt`) 기존 값이 바뀔 수 있으므로 사전 백업·원복 필요.
  4. **권한 범위**: 담임 계정의 `dsSwcOrgClsCd` 에는 자기 반(`02`)만 있어 다른 반(`3-1`, `3-3`) 시간표는 수정 불가.
- **해결/조치**: 전용 배경 탭(`cdp_tab.py`)에서 조건 로딩 후 `btnSearch` → `dsWeekList` 채워짐 확인 → `grdWeek.selectRows([wIdx])` + `cell-click` → `dsWeekByClsByTi` 채워짐 확인 → `monInfo`/`monOtpt` 백업·복원 포함 `mbIsModified` 활성화 및 맞바꾸기 반영 → 교사 확인 후 저장·재조회 검증.
- **관련 파일**: `skills/admin-neis-bot/ISSUES.md`, `docs/knowhow/neis.md`

### ISSUE-017: 출결관리 화면 다루기 — 앞 달 자료, 신청서 화면 뒤 '자료권한 없음', 연속입력은 토글 (2026-12-07, classmanage-semester-grading 에서 확인)
- **상태**: 🟢 해결 — 읽기 + 입력(2026-12-07 연속입력 모드로 20칸 실제 입력, 칸마다 재조회 확인)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §3·§7
- **입력 확인됨**: `rdbAtteScCd.value='99'`, `rdbAllChk.value=<코드>` 를 코드로 바꾸고 `grd2` 의 cell-click 처리기를 `{control, rowIndex: 데이터셋 행, cellIndex: 날짜+2}` 로 부르면 저장 → 화면이 스스로 재조회해 그 칸에 기호가 뜬다. 끝나면 `rdbAtteScCd` 를 00 으로 되돌린다.
- **화면**: [학적]-[출결관리]-[출결관리] 메뉴 `AMELS40057` 를 열면 껍데기 `els_srgaa01_m00` 안에 일일출결관리 `els_srgaa01_m02` 가 함께 뜬다. 월 `cmbMm`(값 `08` 꼴) → `btnSelect`. 학생 `dsSelectMonthAtted`(`chgClsNo`, `chulgyul1~31` 기호 ♡♥▲△ 등, `totsubilsu` 수업일수, `magamIlsu` 마감일수), 월 마감 `dmFinInfo.atteFinYn`, 학사일정 `dsSelectmonthEventd`(`ddcDdScCd` 0=개학식처럼 수업하는 행사, 1=공휴일, 2=휴업일).
- **함정 1**: 이전 달 행이 남은 채 [조회]하면 '행이 있다'만 보고 읽으면 앞 달 값을 읽는다 → 데이터셋 `clear()`·`atteFinYn` 비우고 다시 채워질 때까지 기다린다. 화면 출력 칸(`optSubTitle`) 값을 직접 지우면 바인딩이 끊겨 다시 안 채워진다.
- **함정 2**: 결석신고서관리·교외체험학습신청서관리(`eds_eaaae0x_m01`)를 연 뒤 이미 열린 출결관리의 [조회]가 '자료권한이 존재하지 않습니다.[CM000]' → 출결관리 탭을 `Index.lookup('mdiCn').removeTabItem(item)` 로 닫고 다시 연다.
- **입력 방식(처리기 소스로 확인)**: `rdbAtteScCd` 00=일일출결(칸 클릭 → 팝업 p04), 99=연속입력(결석) — 종류 `rdbAllChk`(01 질병·02 미인정·03 기타·04 출석인정)를 고르고 날짜 칸을 누르면 **바로 저장, 다시 누르면 삭제**. 결재 상신 중·결재 완결·일마감·휴업일·학적 반영일 아닌 칸은 알림으로 막힌다. {비고등록} p05, {마감} p03.
- **나이스 동작**: 결석신고서·교외체험학습이 결재 완결돼도 일일출결에 자동으로 들어가지 않는다(2026-2 2학기 39건 중 1일만 표시).
- **{비고등록} p05 (2026-12-11 실제 입력)**: 그 달 결석·지각·조퇴·결과 날마다 한 줄(`dsBigoRegd`: `chgClsNo`, `atteYmd`, `atteScCd/Nm`, `atteRmkCn`=비고). `atteRmkCn` 을 데이터셋에 `setValue` → `btnSave` → 확인창 '해당자료를 저장하시겠습니까?' → '저장했습니다.' → 팝업이 스스로 재조회. 기타결석(03)은 비고가 비면 저장이 막힌다. **마감된 달은 `btnBigoReg` 가 꺼져 있다** → 비고를 먼저, 마감은 뒤에. 꺼진 버튼도 처리기를 직접 부르면 읽기는 된다.
- **함정 3 — 팝업이 '세션 종료'(CM-SYE-0029, ErrorCode -100)**: 로그인은 살아 있는데 p05 의 조회(`els_srg_aa01_009.do`)만 거부됨. 본 화면 조회에는 `_SWCDATA`(학교·반 권한)가 붙고 팝업 조회에는 없었다. `_SWCDATA` 는 udcSwcAuth 의 `doAuth` 가 등록하는 **전역 하나뿐인** before-submit 필터(`mfSwc`)가 붙이는데, 화면이 닫힐 때(unload) 그 필터를 지운다 → 신청서 화면을 열고 닫은 뒤(`attendance` 읽기)엔 팝업 요청에 `_SWCDATA` 가 빠진다. **신청서 화면을 닫은 뒤에는 출결관리를 `reopen_att` 로 새로 연 다음 팝업을 연다.**
- **{마감} p03**: 마감년월·기간(`ipbStDay`~`ipbEdDay`) + `btnAtteFin` → `subChkSaveDayAtted` 점검(교시만 체크된 학생 등 있으면 알림으로 멈춤) → 확인창 → `subSaveAtteFin` → 팝업 닫힘. p03 안에는 결재 상신 단계가 없다.
- **관련 파일**: `skills/classmanage-semester-grading/scripts/neis_grading.py`(`cmd_attendance`, `att_*`, `close_menu`)

### ISSUE-016: 다른 세션 탭이 알림창에 막히면 CDP 가 답하지 않음 + eXBuilder 버튼 처리기 읽기 (2026-12-04, classmanage-semester-grading 에서 확인)
- **상태**: 🟢 해결 (2026-12-04)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §1·§3
- **증상**: 같은 9222 Chrome 의 다른 세션 나이스 탭과 업무포털 탭에 붙으면 `Emulation.setFocusEmulationEnabled` 부터 답이 없다(120초 타임아웃). 알림창(alert)에 막힌 것으로 보인다. 탭 목록을 돌며 붙는 스크립트(`status`·`attach`)가 통째로 멈췄다.
- **해결**: 탭에 붙을 때 8초 시험(`Tab(target, probe=8)`)을 하고, 답이 없으면 건너뛴다(남의 탭이라 알림창도 닫지 않음). 업무포털 탭이 막혔으면 로그인된 나이스 탭의 주소만 빌려 `Target.createTarget(background)` 로 전용 탭을 연다(ISSUE-013 의 보완).
- **노하우 — 누르지 않고 화면 동작 알아내기**: eXBuilder 컨트롤의 `_eventListenerList.click`(그리드는 `['cell-click']`)에 처리기 함수가 들어 있다. `String(fn)` 으로 소스를 읽으면 어떤 팝업(`edu/.../..._p03` 등)을 여는지, 저장을 서버에서 하는지 화면 데이터셋에 붙이기만 하는지 알 수 있다. 그리드 셀 클릭은 그 처리기를 `{control: grid, cellIndex, rowIndex}` 로 직접 부르면 된다(좌표 클릭 불필요). 팝업의 opener 데이터셋도 그대로 바뀐다.
- **관련 파일**: `skills/classmanage-semester-grading/scripts/neis_grading.py`(`Tab`, `open_own_tab`, `cmd_prev`)

### ISSUE-015: 학기별 오후 복무 날짜·시간 모아보기 (2026-12-04)
- **상태**: 🟢 해결 (2026-12-04)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §7
- **요청**: 학기 범위를 지정해 나이스 복무 기록을 조회하고, 출장·조퇴·육아시간 등 오후 복무가 있었던 날짜와 시간을 확인하고 싶음.
- **해결**: `neis_afternoon_duty_dates.py`가 개인근무상황관리(`srv_mymmm00_m00`, `dsMain`)와 개인출장관리(`srv_mymmm03_m00`, `dsBsrp`)를 각각 조회해 날짜·종류·시간·결재 상태를 출력한다. 기본 오후 기준은 12:00이다. 이름·사유·목적지·연락처는 읽거나 출력하지 않으며, 저장·신청·상신은 하지 않는다.
- **실제 확인**: 로그인된 9222 Chrome에서 두 메뉴를 열고 학기 범위를 조회했다. 조퇴·육아시간·출장이 각각 시간과 결재 상태를 포함해 출력됐고, 취소·임시저장 건도 상태를 구분해 표시했다. 별도 육아시간 실적 화면은 날짜·누적 사용량만 제공하므로 정확한 시간은 개인근무상황 목록을 사용한다.
- **관련 파일**: `SKILL.md`, `neis_afternoon_duty_dates.py`

### ISSUE-013: 성적 화면을 메뉴 ID 로 열기 + 전용 탭 만들기 (2026-12-02, classmanage-semester-grading 에서 확인)
- **상태**: 🟢 해결 (2026-12-02)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §1·§2
- **내용**: 성적처리 스킬이 9222 Chrome 에 나이스 탭이 없을 때 다른 세션 탭을 건드리지 않고 화면을 띄우는 방법.
  1. 업무포털 탭에서 `a.menuBtn[id*="gbe.neis.go.kr/cmc_fcm"]` 의 `id` 가 나이스 SSO 주소 → 브라우저 CDP `Target.createTarget({url, background: true})` 로 **뒤에서** 새 탭(창을 가리지 않음). 탭 id 는 스킬 데이터 폴더에 저장해 다음에도 그 탭만 씀.
  2. Index 앱의 `callAppMethod("doOpenMenuToMdi", [메뉴ID])` 로 화면 열기(메뉴 클릭 좌표 불필요). `all_neis_menus.json` 에서 찾은 성적 메뉴 ID: 교과평가 `AMELS40108`(els_scres00_m00), 학기말종합의견 `AMELS40109`(scres10), 교과학습발달상황 `AMELS40110`(scres20), 행동특성및종합의견 `AMELS40101`(sdlbg00_m00), 창체 학생부자료기록 `AMELS40093`(sdlce06_m00).
  3. 연결마다 `Emulation.setFocusEmulationEnabled` — 창이 가려져도 화면이 그려짐.
  4. 조회 조건은 화면의 `dmSearch` 데이터맵에서 읽음(`ayr`·`sem`·`grd`·`clsCd` 등) — 학년도·학기·반을 입력 전에 확인할 수 있음.
- **관련 파일**: `skills/classmanage-semester-grading/scripts/neis_grading.py`(`open_own_tab`, `cmd_open`), `all_neis_menus.json`

### ISSUE-PRIVACY: 개인정보가 보이는 화면 캡처·답안지·연락처가 저장소에 있었음 (2026-11-27)
- **증상**: 공개 저장소의 화면 캡처·답안지 사진·코드에 학생·학부모 정보와 휴대전화 번호가 들어 있었음(이 스킬과 admin-hitalk-sender, classmanage-iscream-evaluate, classmanage-exam-graderV2, admin-gbetalk).
- **해결**: 파일 삭제, 이름은 학생A 식으로 바꿈, 번호 제거, `.gitignore` 에 같은 위치 추가. 교사 연락처(출장신청·연가 비상연락처)는 `.env` 에 두지 않고 구글 드라이브 개인 공간 `my-skills-개인자료/연락처.txt`(`휴대전화: 010-…`)에서 `contact_info.py` 로 읽음(교사 결정 2026-11-27: `.env` 에는 비밀값만). 파일이 없는 PC 는 예전 `.env` 키(`NEIS_EMERGENCY_CONTACT`)를 봄.
- **남은 일**: 예전 커밋에는 파일이 그대로 있음(기록 지우기는 교사 결정). 화면 캡처는 `data_dir()` 에 저장하도록 코드를 옮기는 것이 좋음.
- **관련 파일**: `neis_business_trip.py`, `apply_fresh_kwan_nae.py`, `contact_info.py`, `.gitignore`

### ISSUE-010: 3학년 2반 학생 생년월일 및 보호자명 자동 추출 봇 구축 (2026-11-23)
- **상태**: 🟢 해결됨 (2026-11-23)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §4·§7
- **증상/요구사항**: 3학년 2반 학생들의 생년월일 및 보호자 성명을 나이스에서 신속하게 일괄 수집하여 파일로 저장하고자 함. 엑셀 다운로드 시 개인정보 사유 입력 팝업("2027 학습지원 신청") 처리 포함.
- **해결/조치**:
  1. 나이스 명렬표출력(`AMELS40038`) 및 학부모서비스승인관리(`AMELS40004`) 화면 접근 자동화.
  2. 다운로드 사유 입력 팝업(`app/cmn/privateCmtPop`) 자동 감지: 사유 분류 "업무수행", 상세 사유 "2027 학습지원 신청" 자동 주입 및 [제출] 처리.
  3. 명렬표 엑셀 원본 파일(`학생명렬표.xlsx`)을 `Downloads\`에 정상 다운로드 완료.
  4. 학부모서비스승인관리 연동을 통해 3학년 2반 19명 전원의 번호, 학생성명, 생년월일, 보호자성명, 보호자연락처, 승인상태를 일괄 추출하여 `Downloads\3학년2반_학생_생년월일_보호자명단.csv` (UTF-8-SIG)로 저장 완료.
- **관련 파일**: `collect_all_parents.py`, `submit_download_reason.py`, `3학년2반_학생_생년월일_보호자명단.csv`



### ISSUE-005: 결재자지정(결재선) 추가가 모델·도구에 따라 실패 (2026-11-19)
- **상태**: 🟢 해결 (2026-11-19)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §6
- **증상**: 기안문서상신 창에서 결재자를 넣지 못하거나, 넣어도 구분(검토/결재)이 틀림. 이름 입력란(`ipbUserNm`)에 이름만 타이핑하고 끝나거나, 결재자지정 버튼이 '오늘의 수업' 확장 팝업에 가려 좌표 클릭이 빗나감. 상신 버튼 연타로 확인창이 겹침.
- **원인**: (1) 결재선은 기안창이 아니라 **별도 결재자지정 창(`wam_woapm07_p04`)** 에서 추가·저장해야 반영됨. (2) 구분은 추가 *전에* p04의 `rdbCn` 라디오로 정해야 함(추가 후 변경 아님). (3) 기안창·확인창이 5~10초 늦게 떠서 재클릭하면 중복 동작.
- **해결/조치** (검증된 순서):
  1. 승인요청 클릭 후 **기다림** → 기안창 `wam_woapm07_p00` 등장 확인(앱 목록 또는 스크린샷). 안 뜨면 그때 한 번만 재클릭.
  2. `p00.lookup("btnSelectSancr").click()` (좌표 클릭 대신 JS — 확장 팝업에 가려도 됨).
  3. p04 열림 대기 → `dsMain`에서 `userNm`으로 행 번호 찾기. 동명이인은 `jbpsNm`·`userId`로 구분. '비고'에 "부재중"이면 사용자에게 먼저 알림.
  4. 사람마다: `rdbCn` 라디오 클릭(2 결재 / 7 검토 / 4 협조 / 5 공람) → `grdUserListFrom.selectRows([row]); btn1.click()` → `grdUserListTo.dataSet`에서 `atrzScNm`·`atrzSeqSn` 확인.
  5. `btn4`(저장) → 기안창 결재선 표에 반영됐는지 스크린샷 확인 → [상신] **한 번** → 부재중 경고(있으면) [확인] → "기안문서상신을 하겠습니까?(결재자 수 N)" 확인 → "상신을 완료하였습니다".
  - 매 단계 스크린샷으로 확인창 유무를 보고 진행. 버튼 연타 금지.
- **관련 파일**: `references/paps-submission-workflow.md`, `neis_absence_report.py`(같은 p04 방식)

### ISSUE-004: 같은 9222 브라우저에 NEIS 탭이 둘이면 엉뚱한 탭을 조작 (2026-11-19)
- **상태**: 🟢 해결 (2026-11-19)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §1
- **증상**: 사용자가 NEIS 탭을 하나 더 열자 URL(`main.jsp`)로 탭을 고르던 스크립트가 새 탭을 잡음. 새 탭 초기화면을 보고 "MDI 탭이 다 닫혔다"고 오판·오보고.
- **해결/조치**: 작업 시작 시 `/json`에서 target id를 정해 환경변수(`NEIS_TAB`)로 고정. 사용자에게 작업 중 탭 추가를 피하거나 미리 알려 달라고 안내.

### ISSUE-003: 메뉴 프로그램 호출 시 "2개 이상의 메뉴가 선택 되었습니다" 선택창 누적 (2026-11-19)
- **상태**: 🟢 해결 (2026-11-19)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §2
- **증상**: `openMdiMenu(id)` / `doOpenMenuToMdi`를 여러 번 호출하자 선택창(학급담임/체육/PAPS 경로)이 쌓임. X를 반복 클릭하다 다른 요소가 눌릴 위험.
- **원인**: 같은 메뉴가 여러 권한 트리에 있음. 호출이 늦게 반영돼 재호출하면 큐에 쌓임.
- **해결/조치**: 메뉴는 상단 업무 메뉴 → 왼쪽 트리 클릭으로 연다. 이미 쌓였으면 X 대신 각 창의 "체육 > …" 항목을 하나씩 골라 소진(화면만 열림).

### ISSUE-002: 마감·확인창·완료 알림이 늦게 떠 다음 클릭을 막음 (2026-11-19)
- **상태**: 🟢 해결 (2026-11-19)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §5
- **증상**: PAPS 입력마감/측정마감에서 버튼 클릭 후 확인창이 5~10초 뒤 등장. 완료 알림도 늦게 떠서 다음 학년 조회·탭 전환 클릭이 무시됨. 체크박스 클릭이 재조회 중이면 반영 안 됨.
- **해결/조치**: 클릭 → 대기 → 스크린샷 확인 → 다음 동작. 다음 학년으로 넘어가기 전 늦게 뜬 알림을 반드시 닫고, 체크박스 선택 상태를 스크린샷으로 확인 후 마감 버튼.

### ISSUE-001: Playwright connect_over_cdp가 멈춤 (2026-11-19)
- **상태**: 🟢 해결 (2026-11-19)
- **노하우**: → [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §1
- **증상**: 확장 프로그램 대상이 많은 프로필에서 `connect_over_cdp`가 120초 넘게 응답 없음.
- **해결/조치**: `/json`에서 페이지 `webSocketDebuggerUrl`에 websocket-client로 직접 연결(`suppress_origin=True`), `Runtime.evaluate`(awaitPromise)·`Input.dispatchMouseEvent`·`Page.captureScreenshot` 사용. 60초 넘는 작업은 페이지 안에서 비동기로 돌리고 `window.__변수`에 결과를 저장해 폴링.
- **재확인(2026-12-09)**: Playwright가 브라우저 WebSocket에는 연결됐지만 초기화 응답 전 시간 초과했다. `/json/list`의 페이지별 WebSocket에 짧게 probe 하니 대시보드 페이지는 응답했고 다른 NEIS 페이지는 응답하지 않았다. 응답하는 기존 탭만 재사용해 읽기 전용 월 조회를 완료했다. 이슈-016처럼 무응답 탭의 알림을 임의로 닫거나 세션을 건드리지 않는다.

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
