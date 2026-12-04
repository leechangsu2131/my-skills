---
name: admin-neis-bot
description: 나이스(NEIS) 교외체험학습·결석 서류 처리, 출장·복무·연수 등록, 학기별 오후 복무 날짜·시간 조회, 창체 기록 및 시간표 작업을 돕는다. 로그인된 Chrome(9222)에 연결해 조회하거나 화면 입력을 자동화한다.
metadata:
  category: 학교 행정
  status: 운영
  summary: NEIS 체험학습·결석 서류, 출장·복무·연수, 창체 기록, 시간표 작업을 돕고 학기별 오후 복무 날짜와 시간을 조회한다.
---

# admin-neis-bot

## 개요

학급 담임 교사의 나이스(NEIS) 행정 업무를 자동화하는 스킬입니다. 
학부모가 제출한 **교외체험학습신청서**, **교외체험학습보고서**, **결석신고서**를 일괄 조회하여 접수 처리하고, 각 항목의 결재 요건에 맞게 결재선을 자동 지정하여 기안 및 최종 상신을 완료합니다. 
또한 **출장신청**, **교원연수 이수실적 등록**, **자율·동아리·스포츠클럽 누가기록**, **41조 연수 상신**, **학급시간표 시수 최적화(편차 0 달성 및 DB 저장)** 등 반복 행정 업무를 완벽하게 자동화합니다.

> [!IMPORTANT]
> ### 🚨 작업 착수 전 필수 지침: `ing.md` 필독 및 오류수정 이력 확인
> 나이스(NEIS) 관련 모든 작업(출장, 근태, 결석, 연수, 시간표, 누가기록 등)을 시작하기 전, **반드시 [ing.md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/ing.md)를 먼저 읽고 과거에 겪었던 실패와 오류 수정 과정(트러블슈팅 이력)을 완벽히 숙지한 후 진행**해야 합니다.
> - **주요 실패/극복 사례**: 데이터셋 직접 수정 시 `ErrorCode: -1` 발생 원인과 해결책(하이브리드 UI 이벤트 주입), 그리드 체크박스 버퍼 미반영, 세션 격리(Session 0/1), 다중 출장자 동기화(`btnDdHr.click()`), 동명이인 검증 기준 등 실전 노하우가 집대성되어 있습니다.
> - **새로운 작업 완료 후**: 새로 발견한 예외 상황이나 실패를 극복한 해법이 있다면 즉시 `ing.md`에 새로운 날짜의 일지로 기록하여 지식을 누적 보존해야 합니다.
> - **[ISSUES.md](ISSUES.md)도 반드시 확인**: CDP 직접 연결, 탭 고정(`NEIS_TAB`), 메뉴 선택창 누적, 늦게 뜨는 확인창, **결재자지정(p04) 검증 순서** 등 2026-11-19 이후 문제·해결이 ISSUE-00N 형식으로 정리되어 있습니다. (`ing.md`가 없으면 ISSUES.md가 기준)

---

## 🧭 사용자 요청별 자동화 라우팅 및 표준 워크플로우 (Intent Dispatching Guide)

사용자가 자연어로 행정 업무를 요청할 때, 에이전트는 아래 지침에 따라 즉시 적합한 파이프라인을 가동합니다.

| 사용자 요청 키워드 / 의도 | 필요 입력 자료 | 실행 대상 스크립트 | 기본 실행 모드 |
|---|---|---|---|
| **"연수 이수 등록해줘"**<br>**"이수증 등록해줘"** | 이수증 PDF/이미지 (`C:\FBKR_SCAN\...`) | `neis_training_completion.py` | `--fill-only` (증빙첨부 전 안전 확인) |
| **"출장 신청해줘"**<br>**"출장 달아줘 / 상신해줘"** | 연수 공문(ODT/PDF) 또는 일정/장소 | `neis_business_trip.py` | `--fill-only` (검토 후 승인요청) |
| **"체험학습 신청서 접수"** | 없음 (나이스 조회) | `neis_experiential_learning.py` | `--apply --confirm APPLY_NEIS` |
| **"체험학습 보고서 상신"** | 없음 (나이스 조회) | `neis_experiential_report.py` | `--apply --confirm APPLY_NEIS` |
| **"결석신고서 처리"** | 없음 (나이스 조회) | `neis_absence_report.py` | `--apply --confirm APPLY_NEIS` |
| **"누가기록 등록"** (동아리/스포츠/자율) | 활동내용 텍스트/마크다운 초안 | `neis_club_*.py`, `neis_sports_club_writer.py`, `neis_jayul_*.py` | `--apply` |
| **"시간표 최적화"** (편차 0) | 연간 수업시수표 | `neis_collect_semester_timetable.py` → `neis_execute_save_final.py` | 분석 후 승인 시 DB 반영 |
| **"근무상황 신청해줘"**<br>**"조퇴/연가/외출/지각 신청"** | 신청 종류(조퇴 등), 시간, 사유 | `edu/ga/srv/mym/mm/srv_mymmm00_p00` (하이브리드 UI 제어) | 폼 입력 후 화면 확인 및 승인요청 |
| **"학기별 오후 복무 날짜 확인"**<br>**"출장·조퇴·육아시간 오후 기록 찾아줘"** | 조회 시작일·종료일 (학기 범위), 오후 기준 시각(기본 12:00) | `neis_afternoon_duty_dates.py` | 개인근무상황관리와 개인출장관리에서 읽기 전용 조회, 날짜·복무 종류·시간·결재 상태 표시 |
| **"나이스 로그인/상태 봐줘"** | Chrome 9222 포트 | `check_chrome.py`, `open_neis_sso.py` | 상태 진단 및 SSO 탭 복구 |
| **"학생선수 대회 참가 처리"**<br>**"학교장확인서 결재요청"**<br>**"출석인정결석 처리 공문"**<br>**"학생선수 등록"** | 대회 공문(`Downloads\공문`의 본문·붙임) | `neis_student_athlete.py` ([절차](references/student-athlete-workflow.md)) | `run`(공문→기안문→결재요청 체크까지, 실행 없음) → 사용자 확인 후 `request --apply`, `submit` |
| **"PAPS 마감/제출"**<br>**"건강체력평가 누락 확인"** | 없음 (나이스 조회) | [references/paps-submission-workflow.md](references/paps-submission-workflow.md) 절차 | 누락·마감 상태 조회까지만 자동, 마감·승인요청·제출은 사용자 확인 후 |
| **"학생 생년월일/보호자명 추출"**<br>**"3-2 학생 명단 추출"**<br>**"명렬표 다운로드"** | 다운로드 사유(예: "2027 학습지원 신청") | `export_student_roster.py` | 엑셀 다운로드(사유 팝업 자동 처리) 및 생년월일/보호자 CSV 자동 추출 |

### 1. 연수 이수실적 등록 표준 워크플로우
1. **이수증 분석**: 제공된 이수증(PDF/이미지)에서 연수명, 이수시간, 연수기간, 연수기관, 직무연수구분, 이수번호를 PyMuPDF(`fitz`)로 추출.
2. **데이터 JSON 생성**: `skills/admin-neis-bot/data/<연수명>.json` 형식으로 정규화.
3. **나이스 세션 확인**: Chrome 9222 포트 연결 및 나이스 개인정보변경신청 > 연수 탭 확인 (`AMCMC50044`).
4. **자동 입력 (`--fill-only`)**:
   ```bash
   python skills/admin-neis-bot/neis_training_completion.py --fill-only --data skills/admin-neis-bot/data/<연수명>.json
   ```
5. **사용자 확인 및 완료**: 화면 캡처 제시, RAONKUpload를 통한 이수증 원본 파일 첨부 유도 후 사용자가 직접 [저장] 또는 `--apply` 실행.

### 2. 출장신청 표준 워크플로우
1. **공문서 / 일정 분석 및 사전 역추적**:
   - 공문 본문(ODT/PDF/HWPX) 및 첨부 대상자 명단(XLSX)에서 연수명, 출장일시(시작/종료), 출장지, 소속/성명 매칭, 이동수단 추출.
   - **출장시간/일정 모호성 해결 (역추적 기법)**: 행사가 복합 일정(예: 워크아웃 + 협의회)이어서 종료시간이나 통합 여부가 불명확할 경우, 공문을 뒤지는 대신 **일일근무상황조회(`srv_mymmm01_m00`)**에서 동일 행사에 참여한 다른 학년/교원의 앞선 출장 내역을 조회하여 출장지, 시작/종료시간(통합 여부) 패턴을 신속하게 역추적하여 결정한다.
2. **관내출장 다일 일정의 행 구조 (검증 기준)**:
   - 기간 행 구조를 날짜 수만 보고 자동 분리하지 않습니다. 2026-10-20 직접 입력된 관내출장(코드 `10`)은 `2026-11-07 08:40`부터 `2026-11-08 16:40`까지 **한 행**으로 전송되었고 서버가 `dsReturn`을 반환했습니다. 따라서 과거의 “코드 10은 반드시 날짜별로 분리해야 한다”는 기록은 이 사례에 적용되지 않으며 확정 규칙으로 사용하지 않습니다.
   - 사용자가 직접 입력해 성공한 폼의 기간 행 수, `일 반복` 상태, 출장자 행 구조를 그대로 따릅니다. 별도 일자별 출장일 때만 사용자가 확인한 기간별 행을 만듭니다.
   - 같은 직접 입력 성공 요청은 `eduDisciYn: N`, 출장목적 60자였고, 자동화 실패 요청은 `eduDisciYn: Y`, 출장목적 121자(UTF-8 231바이트) 및 기간 2행이었습니다. 여러 값이 함께 달라 단일 원인은 아직 확정되지 않았습니다. 교육훈련 체크와 긴 한글 목적문을 임의 추론·확장하지 말고 사용자 입력을 따릅니다.
   - 입력 컨트롤의 maxLength는 서버 DB의 문자/바이트 한도와 같다고 단정하지 않습니다. 출장목적은 필요한 공문 참조를 유지하며 간결하게 작성하고, 서버가 -1을 반환하면 요청 본문과 업무 로그를 확인합니다.
   - 출장종류 `출장(연수)`(40)와 국내출장(관내)(10)은 여비 처리 의미가 다르므로, 오류를 피하려고 임의로 서로 바꾸지 않습니다.
3. **출장목적 작성 표준 관례 (필수 규칙)**:
   - 교원 복무 상신 관례에 따라 **출장목적 뒤에 공문번호(일자)와 공문제목을 반드시 기재**합니다.
   - **표준 서식**: `<출장목적 및 핵심내용> <접수/시행공문번호(일자)> 「<공문제목>」`
   - **실제 적용 예시**:
     ```text
     2026 AIEDAP 마스터교원 신규연수(초등 1차) 참석 화천초등학교-9604(2026. 9. 17.) 「[참석] 교육부 「2026 AIEDAP 마스터교원 신규연수 초등 1차」 대상자 선정 결과 및 연수 일정 안내」
     ```
   - (참고: 나이스 출장목적 필드 `ipbBsrpCn`의 maxLength는 **150자**이므로, 공문제목이 너무 긴 경우 요점 위주로 150자 이내에 맞춤)
4. **일 반복 설정**:
   - `일 반복`을 주말/단발성이라는 이유만으로 켜거나 끄지 않습니다. 사용자가 직접 입력해 성공한 폼 상태를 기준으로 설정합니다. 이번 2026-10-20 성공 요청은 `ddRpatYn: Y`였습니다.
5. **데이터 JSON 생성**: `skills/admin-neis-bot/data/<출장명>.json` 생성.
6. **나이스 출장 팝업 오픈**: 개인출장관리(`AMCMC40046`, `srv_mymmm03_m00`)에서 `btnAply` 클릭하여 `srv_mymmm03_p00` 팝업 호출.
7. **입력 방식 표준 (하이브리드 UI 이벤트 주입)**:
   - 내부 데이터셋 강제 덮어쓰기는 UI 바인딩 플래그 누락으로 `ErrorCode: -1`을 유발하므로 금지합니다.
   - 화면 UI 컴포넌트(`pop.lookup(id).value = val`)에 값을 설정하고 `cpr.events.CUIEvent("value-change")`를 디스패치한 후, 내장 **`btnDdHr.click()` (동일시간설정)**을 호출하여 폼과 그리드(`dsTgpr`)를 자연스럽게 동기화합니다.
8. **팀원 일괄 출장신청 (동행 출장자 추가) 워크플로우**:
   - **출장자 추가 다이얼로그 호출**: `pop.openDialog("edu/ga/srv/ser/bt/srv_serbt00_p02", ...)` 또는 화면의 `btnAddTgpr` 버튼 트리거.
   - **동명이인 검증 (필수)**: 대상자가 2명 이상 검색될 경우 성명뿐만 아니라 **직급(`jbgdNm`), 교원번호(`invlNo`), 계정 ID**를 대조하여 정확한 교원을 특정한다.
   - **다중 일괄 선택 및 반영**:
     ```javascript
     var grd = p02.lookup("grdMain");
     grd.clearAllCheck();
     [idx1, idx2, ...].forEach(idx => grd.setCheckRowIndex(idx, true));
     p02.lookup("btnAdd").click(); // 부모창 dsTgpr로 추가 후 자동 닫힘
     ```
   - **일괄 시간 동기화**: 팀원 추가 직후 반드시 부모 팝업의 `btnDdHr.click()`을 재호출하여, 추가된 모든 팀원의 기간 및 시작/종료시간을 대표자와 동일하게 동기화한다.
9. **출장자 기간 확인**: 날짜별 기간 행과 출장자 목록의 `bsrpSn`, 시작/종료 일시를 행마다 일치시킨다.
10. **교육훈련여부 매핑**: 데이터 JSON의 `is_training`을 나이스 `cbxEduDisciYn` / `dsBsrp.eduDisciYn`에 반영한다.
11. **화면 캡처 제시 및 검증**: 각 기간의 날짜/시간, 출장자 전원의 목록/시간 동기화 상태를 최종 점검하고 화면 캡처를 제시한다. 사용자가 최종 확인 후 [승인요청]을 클릭하도록 안내한다.

### 3. 개인근무상황(조퇴/연가/외출/지각) 신청 표준 워크플로우
1. **메뉴 호출**:
   - 복무 메뉴는 기본 좌측 교무 메뉴 트리(`dsAllMenu`) 대신 `dsBaseMenu`에 속해 있음.
   - `window.openMdiMenu("AMCMC40043")` 대신 **`idx.callAppMethod("doOpenMenuToMdi", ["AMCMC40043"])`**를 호출하여 `개인근무상황관리`(`srv_mymmm00_m00`)를 연다.
2. **신청 팝업 오픈**:
   - 메인 화면의 `btnAply` [신청] 버튼을 클릭하여 `srv_mymmm00_p00` 팝업을 호출한다.
3. **핵심 컨트롤 매핑 및 이벤트 주입**:
   - `dtiWorkYmdFrom` / `dtiWorkYmdTo`: 시작일자 / 종료일자 (YYYYMMDD)
   - `cmbWorkSittnLclfCd`: 대분류 (`W01`: 연가 등)
   - `cmbWorkSittnSclfCd`: 소분류 (`W0104`: 조퇴, `W0101`: 연가, `W0102`: 반일연가, `W0103`: 지각, `W0105`: 외출 등)
   - `cmbBgngH` / `cmbBgngM`: 시작시 / 시작분
   - `cmbEndH` / `cmbEndM`: 종료시 / 종료분
   - `ipbWorkSittnRsnCn`: 사유 (예: "도서관 방문")
   - `mse1`: 비상연락처 (중앙 .env 의 `NEIS_EMERGENCY_CONTACT`)
   - 각 컨트롤에 `cpr.events.CUIEvent("value-change")` 및 `selection-change`를 디스패치하여 나이스 비즈니스 로직(시간 합계 계산 `nbeWorkSittnHrTtl`)이 자동 실행되도록 한다.
4. **검증 및 사용자 확인**:
   - 합계 시간 및 일수(`nbeWorkSittnHrTtl`, `nbeWorkSittnDdTtl`) 자동 계산 결과 확인 후 화면 캡처 제시, 사용자가 직접 [승인요청]을 클릭하도록 안내한다.

### 3-1. 학기별 오후 복무 날짜·시간 조회 (읽기 전용)
1. 사용자가 말한 학기의 시작일·종료일을 확인한다. 날짜가 불분명하면 조회 전에 범위를 묻는다.
2. 나이스에 로그인한 Chrome(9222)을 열어 둔 상태에서 다음 명령을 실행한다. 스크립트가 **개인근무상황관리**와 **개인출장관리**에서 각각 조회한다.
   ```bash
   python skills/admin-neis-bot/neis_afternoon_duty_dates.py --start 2026-03-01 --end 2026-07-31
   ```
   - 오후 기준은 기본 12:00이다. 학교의 오후 시작이 다르면 `--afternoon-start 13:00`처럼 지정한다.
3. 스크립트는 화면의 조회 동작만 사용해 학기 범위를 한 번에 조회한다. 본인 개인 복무 목록에는 조퇴·육아시간 등이, 개인출장 목록에는 출장 시간이 나온다. 결과에는 날짜, 종류, 시간, 결재 상태를 표시한다. 이름·사유·목적지·연락처 등은 읽거나 출력하지 않고, 파일 저장·신청·상신은 하지 않는다.
4. 시간 문자열을 해석할 수 없는 행은 누락하지 않고 `시간 판정 확인 필요`로 표시한다. 결재 상태도 함께 보여 주므로 진행 중·반려 등은 사용자가 구분할 수 있다.
5. 개인 복무·출장 화면이 여러 나이스 탭에 중복으로 열려 있으면 스크립트는 임의 선택하지 않고 멈춘다. 조회가 끝나면 화면의 앱 ID, 날짜 조건, 결과 필드와 시간 표기를 확인한다. 스크립트는 정상 조회 버튼 외의 버튼을 누르지 않는다.

### 4. 학생 명렬표 다운로드 및 생년월일/보호자명 추출 표준 워크플로우
1. **화면 호출**:
   - 명렬표 출력: `idx.callAppMethod("doOpenMenuToMdi", ["AMELS40038"])` (`edu/sw/els/srg/bm/els_srgbm02_m00`)
   - 학부모서비스 승인관리: `idx.callAppMethod("doOpenMenuToMdi", ["AMELS40004"])` (`edu/sw/els/sdl/pa/els_sdlpa00_m00`)
2. **명렬표 엑셀 다운로드 및 개인정보 사유 팝업(`privateCmtPop`) 자동 처리**:
   - 나이스에서 명렬표나 학생 정보 관련 엑셀 다운로드 버튼(`btn6` [엑셀내려받기] 등)을 클릭하면, eXBuilder6 플랫폼 레벨에서 **개인정보 포함 파일 다운로드 사유 입력 팝업(`app/cmn/privateCmtPop`)**이 필수 모달로 뜬다.
   - 사유 구분 콤보: `cmbReason` ("업무수행", "타 부서 제공", "타 기관 제공", "감사 및 평가", "기타" 중 선택)
   - 상세 사유 입력: `txaReason` (예: "2027 학습지원 신청")
   - 제출 버튼: `btnConfirm.click()` 호출하여 팝업 닫힘 및 파일 다운로드 트리거.
   - CDP 세션에 사전 `Page.setDownloadBehavior` (behavior="allow", downloadPath=...) 설정 필수.
3. **학생 생년월일 및 학부모(보호자) 명단 일괄 추출**:
   - 학부모서비스승인관리(`els_sdlpa00_m00`) [조회] 시 `dsStu`에 학급 전체 학생(번호 `clsNo`, 성명 `stuFlnm`, 생년월일 `stuBrdt`, 학생고유번호 `stuDtcNo`)이 로드됨.
   - 각 행을 `grdMain.selectRows([i])`로 선택하면 비동기 서브미션(`subNeisPlusSchpaAprv`, `swc_cmc_cm01_003.do`)을 통해 보호자 데이터셋(`dsSchpaAprv`)에 보호자명(`userNm`), 연락처(`mblTelno`), 승인상태(`aprvStsCdNm`)가 로드됨.
   - 브라우저 내부 비동기 루프로 전원 순회 수집 후 `Downloads\3학년2반_학생_생년월일_보호자명단.csv` (UTF-8-SIG)로 저장.
4. **원클릭 실행**:
   ```bash
   python skills/admin-neis-bot/export_student_roster.py --reason "2027 학습지원 신청"
   ```

**다일 출장 JSON 형식**: 하나의 연속 출장 구간은 시작일과 종료일이 다른 단일 구간으로 표현할 수 있다. 날짜별로 실제 구간을 나눠 신청해야 하는 경우에만 `periods` 배열에 여러 행을 둔다. 자동으로 하루씩 분리하지 않는다.
```json
{"trip_type":"10","start_date":"2026-11-07","start_hour":"08","start_minute":"40","end_date":"2026-11-08","end_hour":"16","end_minute":"40"}
```
예시의 날짜·시간은 성공한 직접 입력 사례이며 다른 출장에 그대로 복사하지 않는다. `neis_business_trip.py`는 단일 기간 JSON과 명시적인 `periods` 배열을 모두 지원한다. `dsTgpr` 각 행은 실제 화면에 생성된 출장자-기간 연결에 맞춘다.

---

## 📂 종합 프로젝트 파일 맵 및 관계 문서 구조

이 스킬을 구성하고 있는 주요 소스코드, 데이터 초안 및 트러블슈팅 문서의 전체적인 맵입니다. 향후 유지보수 시 이 맵을 기준으로 탐색하십시오.

### 1. 트러블슈팅 및 작업 추적 문서 (필독 📝)
- **[ing.md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/ing.md)**: **[문제 저장 및 장애 대응 로그]** 크롬 디버깅 포트 충돌, 세션 격리(Session 0 to Session 1), 보안 프로그램 프로필(User Data) 락 및 EVPN 단절 등의 원인 분석과 우회 성공 프로세스를 기술한 상세 디버깅 기록지. 자율활동·스포츠클럽·학급시간표 편차 0 최적화 등 후속 작업의 이슈 & 해결도 이 파일에 추가 기록됨.
- **[task-jayul.md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/task-jayul.md)**: **[자율활동 누가기록 작업 체크리스트]** 데이터셋 구조, 컨트롤 ID, 전입생 정보, 작업 순서, 발견된 문제 & 해결 현황을 기록한 작업 추적 문서.
- **[semester-start-timetable-exploration.md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/semester-start-timetable-exploration.md)**: **[학기초 시간표 업무 탐색 및 최적화 기록]** `학급시간표관리` 앱 ID(`edu/sw/els/edc/tm/els_edctm00_m00`), 주요 컨트롤, 데이터셋 구조, 2학기 27개 전 주차 시수 편차 0 최적화 해법 및 저장 검증 문서.
- **[walkthrough.md](file:///C:/Users/user/.gemini/antigravity/brain/7f7c27a6-86a3-4c4d-9a53-93acfde9b71c/walkthrough.md)**: **[최종 수행 결과 리포트]** 누가기록 및 2학기 시간표 12개 전 과목 편차 0 실전 서버 저장 완료 내역 및 검증 증명서.

### 2. 데이터 초안 (Data Source)
- **[독서동아리_누가기록_초안 (1).md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/data/%EB%8F%85%EC%84%9C%EB%8F%99%EC%95%84%EB%A6%AC_%EB%88%84%EA%B0%80%EA%B8%B0%EB%A1%9D_%EC%B4%88%EC%95%88%20%281%29.md)**: 3학년 2반 독서동아리 18명 학생의 4개 회차별 누가기록 맞춤 내용 및 학생부용 종합 특기사항 한 문장 초안 텍스트.
- **[timetable_optimization_plan_final.json](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/timetable_optimization_plan_final.json)**: 2학기 전 과목 편차 0 달성을 위한 5, 18, 19, 20주차 60개 셀 최적화 교환 데이터셋.

### 3. 나이스 연동 자동화 스크립트 맵 (Scripts)
- **[neis_club_individual_playwright.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_club_individual_playwright.py)**: 동아리활동 18인 개별 누가기록 순차 주입 및 저장 스크립트.
- **[neis_club_opinion_writer.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_club_opinion_writer.py)**: 동아리활동 종합 특기사항 대입 및 서버 저장 스크립트.
- **[neis_sports_club_writer.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_sports_club_writer.py)**: 학교스포츠클럽(줄넘기) 18세션 일괄 등록 자동화.
- **[neis_jayul_record_writer.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_jayul_record_writer.py)**: 자율활동 누가기록 일괄 등록 스크립트.
- **[neis_collect_semester_timetable.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_collect_semester_timetable.py)**: `cell-click` 이벤트 직접 호출을 통해 1~27주차 전체 시간표 및 과목별 시수표(`dsHcntList`), 개설과목을 전수 수집하는 도구. 편차만 확인할 때는 `--hours-only`(탭을 정하려면 `--tab-id <CDP 대상 id>`).
- **[neis_execute_save_final.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/neis_execute_save_final.py)**: 플로팅 메뉴 핸들러를 통한 `mbIsModified = true` 활성화 및 타겟 주차별 시간표 저장/모달 자동 처리 마스터 실행기.
- **[export_student_roster.py](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-neis-bot/export_student_roster.py)**: [명렬표출력] 화면에서 엑셀 다운로드(개인정보 사유 팝업 자동 처리) 및 [학부모서비스승인관리] 화면 순회를 통한 학급 전원 생년월일/보호자명/연락처 CSV 자동 추출 도구.

### 4. NEIS 업무 데이터 연동 분석 기록

NEIS 화면에서 데이터를 읽는 방식과 응답 구조를 참고할 때는 아래 문서를 주제에 맞춰 확인합니다.

| 주제 | 문서 | 포함 내용 |
|---|---|---|
| 학생선수 대회 참가 처리 | [references/student-athlete-workflow.md](references/student-athlete-workflow.md) | 학생선수관리·출결관리·학교장확인서출력관리 앱 ID와 컨트롤, 결재요청 흐름, 출석인정결석 처리 기안 양식, 콤보·숨은 메뉴 문구 함정. |
| 복무 달력 확장 프로그램 | [references/duty-calendar-extension-analysis.md](references/duty-calendar-extension-analysis.md) | REA 정적 분석, `fetch`/XHR 관찰, `workYmd` 요청 템플릿 재사용, `dsMain` 필드·캐시, 다른 업무에 적용할 때의 제한과 설계 원칙. REA 원본 증거 파일 위치도 문서 안에 기록되어 있습니다. |
| 주간학습·오늘의 수업 | [references/weekly-learning-live-analysis.md](references/weekly-learning-live-analysis.md) | m00/m02 메뉴와 화면 차이, 실제 `/002`·`/003` 읽기 요청·응답 구조, 날짜·교시 정규화, 월 단위 주차 조회·날짜 필터링 실측, 미저장 상태 보존 기록. |

---

## 제공 기능 및 실행 방법

1. **교외체험학습신청서 자동화** (`neis_experiential_learning.py`)
   - **결재라인**: 교무(강동휘) -> 교감(김경영)
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_experiential_learning.py --apply --confirm APPLY_NEIS
     ```

2. **교외체험학습보고서 자동화** (`neis_experiential_report.py`)
   - **결재라인**: 교무(강동휘) 단독 상신 (교감 제외)
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_experiential_report.py --apply --confirm APPLY_NEIS
     ```

3. **결석신고서 자동화** (`neis_absence_report.py`)
   - **결재라인**: 교무(강동휘) -> 교감(김경영)
   - **특이사항**: 조회 기간을 1~2개월 이전 범위로 강제 확장하고, 상세 팝업에서 결석구분("질병결석") 및 접수상태("접수")를 선행 설정한 뒤 저장 및 승인요청을 수행합니다.
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_absence_report.py --apply --confirm APPLY_NEIS
     ```

4. **동아리활동 누가기록 복구 및 관리**
   - **주요 스크립트**:
     - `neis_club_delete_dups.py`: 특정 일자의 중복 등록 행을 `stuInvlNo` 기준으로 탐색하여 삭제 및 저장하는 스크립트.
     - `neis_club_volunteer_redo.py`: 나이스 시스템 고유의 체크박스 클릭 핸들러를 트리거하여 장소명(`(학교)화천초등학교`)과 최대이수시간을 자동으로 정합성 있게 입력하는 일괄 등록 스크립트.
     - `neis_club_verify_final.py`: 각 일자별 데이터셋 행 개수와 봉사활동 여부를 재조회하여 검증하는 모니터링 스크립트.

5. **학교스포츠클럽 누가기록 일괄 등록** (`neis_sports_club_writer.py`)
   - 줄넘기(3-2) 18세션(수요일 아침/점심 20분씩 → 9시간 분량)을 7/24 역산 기준으로 일괄 등록.
   - 결석/지각 학생 자동 필터링, `스포츠클럽활동내용.txt` 내용 순환 입력.
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_sports_club_writer.py --apply
     ```

6. **자율활동 누가기록 기존 데이터 삭제 및 개별 맞춤 기입** (`neis_jayul_delete_all.py`, `neis_jayul_individual_writer.py`)
   - **대상 화면**: 창의적체험활동 > 자율·자치활동(자율활동)관리 > 누가기록 탭 (앱 ID: `edu/sw/els/sdl/ce/els_sdlce00_m01`)
   - **Phase 1: 일괄 삭제**:
     ```bash
     python skills/admin-neis-bot/neis_jayul_delete_all.py --apply
     ```
   - **Phase 2: 개별 맞춤 기입**:
     ```bash
     python skills/admin-neis-bot/neis_jayul_individual_writer.py --apply
     ```

7. **방학 중 41조 연수 자동 상신 (Playwright CDP 모듈)**
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_article41_leave.py --apply --confirm APPLY_NEIS --navigate
     ```

8. **교원연수 이수실적 등록 (이수등록) 자동화** (`neis_training_completion.py`)
   - **대상 화면**: `edu/ga/tps/hrd/mm/tps_hrdmm01_p14` (개인정보변경신청 > 연수 탭 > 연수 변경신청 상세 팝업)
   - **기능**: 원격/집합 교육형태(`format_code`: B/C), 법정의무교육(`statutory_category`), 연수기관 직접입력(`btnEduInstCd`), 16개 폼 필드 및 `dsMain` 데이터셋 정밀 바인딩.
   - **안전 모드 (`--fill-only`)**: 저장 버튼을 누르지 않고 필드 채우기만 수행하여 증빙자료 첨부 전 최종 검토 가능.
   - **실행**:
     ```bash
     # 모의 실행 (드라이런)
     python skills/admin-neis-bot/neis_training_completion.py --dry-run --data skills/admin-neis-bot/data/cpr_training_2026.json

     # 폼 필드 자동 채우기만 수행 (검토 후 파일 직접 첨부 및 저장용)
     python skills/admin-neis-bot/neis_training_completion.py --fill-only --data skills/admin-neis-bot/data/cpr_training_2026.json

     # 실제 자동 주입 및 저장/연쇄 모달 확인 완결
     python skills/admin-neis-bot/neis_training_completion.py --apply --confirm APPLY_NEIS --data skills/admin-neis-bot/data/cpr_training_2026.json
     ```

9. **학기초 업무 메뉴 탐색 및 화면 구조 덤프** (`neis_semester_start_explorer.py`, `neis_click_control_dump.py`)
   - **실행**:
     ```bash
     python skills/admin-neis-bot/neis_semester_start_explorer.py
     ```

10. **학급시간표 시수 최적화 및 편차 0(ALL ZERO) 저장 자동화** (`neis_collect_semester_timetable.py`, `neis_execute_save_final.py`)
    - **대상 화면**: 교육과정 > 시간표관리 > 학급시간표관리 (앱 ID: `edu/sw/els/edc/tm/els_edctm00_m00`)
    - **특징**:
      - 27개 전체 주차의 시간표와 기준시수표(`dsHcntList`)를 전수 수집 (`grdWeek._eventListenerList['cell-click'][0]` 호출).
      - 추석 주간(5주차) 체육 9칸 집중 편성, 20주차(조정기 주간 23시간) 완충 편성 및 18~19주차 최소 맞교환으로 12개 전 과목 편차 0 달성.
      - 플로팅 폼 핸들러를 트리거하여 `mbIsModified = true` 활성화 후 `btnSave` 클릭 및 confirm/alert 연쇄 모달 자동 닫기로 실제 DB 저장 완료.
    - **실행 방법**:
      ```bash
      # 1. 2학기 27개 주차 전체 시간표 전수 수집
      python skills/admin-neis-bot/neis_collect_semester_timetable.py

      # 2. 5, 18, 19, 20주차 최적화 시간표 실제 DB 저장 및 모달 자동 처리
      python skills/admin-neis-bot/neis_execute_save_final.py
      ```

11. **교원 출장신청 자동화** (`neis_business_trip.py`)
    - **대상 화면**: 복무 > 개인출장관리 (MENU_ID: `AMCMC40046`, 앱 ID: `edu/ga/srv/mym/mm/srv_mymmm03_m00`)
    - **상세 팝업**: `edu/ga/srv/mym/mm/srv_mymmm03_p00` (출장신청 팝업)
    - **기능**:
      - 출장종류(관내: 10, 관외: 20, 국외: 30, 연수: 40) 자동 매핑.
      - 시작/종료 일시(`dti1`, `cmb10`, `cmb2`, `dti2`, `cmb3`, `cmb4`) 및 일수/시간 자동 계산.
      - 출장지(`ipbDobtNm`), 출장목적(`ipbBsrpCn`), 이동수단(`ipbMvmnMteCn`), 비상연락처(`mse1`) 정밀 주입.
      - 대상자 목록(`grdTgpr`) 행 선택(`setCheckRowIndex`) 후 [동일시간설정](`btnDdHr`) 자동 클릭으로 출장자 기간 정합성 보장.
      - 단일 명령으로 포털 SSO 세션 복구 및 탭 자동 생성 지원.
    - **실행 방법**:
      ```bash
      # 모의 검증 (Dry-run)
      python skills/admin-neis-bot/neis_business_trip.py --dry-run --data skills/admin-neis-bot/data/trip_aiedap_2026.json

      # 폼 필드 자동 채우기 및 스크린샷 캡처 (권장: 사용자가 화면 검토 후 승인요청 클릭)
      python skills/admin-neis-bot/neis_business_trip.py --fill-only --data skills/admin-neis-bot/data/trip_aiedap_2026.json

      # 승인요청 버튼까지 즉시 클릭 상신
      python skills/admin-neis-bot/neis_business_trip.py --apply --confirm APPLY_NEIS --data skills/admin-neis-bot/data/trip_aiedap_2026.json
      ```

---

## 사전 요건 및 웹 자동화 접속 철칙 (필독 ⚠️)

### 1. Chrome 원격 디버깅 실행 (실제 사용자 프로필 필수)
에듀파인/나이스 등 보안 프로그램 및 공동인증서가 탑재되는 국가 교육망 자동화는 임시 프로필을 사용하면 **보안 설치 루프**에 빠지게 됩니다. 반드시 **실제 사용자 기본 프로필** 또는 독립 디버깅 프로필(`C:\neis_chrome_profile`)을 사용하여 실행해야 합니다.
또한 기존 실행된 크롬 인스턴스 점유 및 Singleton 락으로 인해 디버깅 포트 활성화가 차단되는 것을 막기 위해, 다음 **파워쉘 전처리 명령어**를 실행한 뒤 크롬을 띄워야 합니다.

> [!IMPORTANT]
> **크롬 접속 및 런처 트러블슈팅 트라이아드 (핵심수칙)**:
> 1. **학교 내부망 접속**: EVPN 미사용 환경에서는 `https://gbe.neis.go.kr`로 직접 접속합니다.
> 2. **세션 격리 (Session Isolation)**: 터미널 백그라운드(`Session 0`)에서 띄운 Chrome은 사용자 데스크톱 화면에 보이지 않습니다. 반드시 바탕화면 배치 런처(`나이스_학교크롬.bat`)를 사용자가 **더블클릭**하여 사용자 데스크톱 세션(`Session 1`)에서 화면에 띄우도록 합니다.
> 3. **배치 파일 인코딩 (Pure ASCII)**: 윈도우 CMD(CP949)와 UTF-8 간 한글/따옴표 깨짐으로 인해 구문 에러가 나며 튕기는 것을 방지하기 위해, 바탕화면 배치 파일(`.bat`)은 **Pure ASCII (영문 고정)**로 작성해야 합니다.

**[권장] 마스터 크롬 런처 실행 스크립트 (바탕화면 배포용 - Pure ASCII)**:
```bat
@echo off
echo Closing existing Chrome processes...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter 'name = ''chrome.exe''' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak > nul

echo Preparing debugging profile directory...
if not exist "C:\neis_chrome_profile" mkdir "C:\neis_chrome_profile"
powershell -NoProfile -Command "Remove-Item -Path 'C:\neis_chrome_profile\SingletonLock' -Force -ErrorAction SilentlyContinue"

echo Launching Chrome with port 9222 on https://gbe.neis.go.kr ...
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir="C:\neis_chrome_profile" --no-first-run --no-default-browser-check --start-maximized "https://gbe.neis.go.kr"

pause
```

### 2. EVPN 인터넷 차단망 내 접속 설계 (Playwright + no_proxy)
- 가상사설망(EVPN) 연결 상태에서는 외부 통신망이 제한되므로 Selenium의 드라이버 업데이트 아웃바운드 핀이 락에 걸립니다.
- 따라서 원격 연결 시 **Playwright**의 다이렉트 소켓 접속(`connect_over_cdp`)을 기본으로 채택합니다.
- 에이전트 터미널(`Session 0`)과 사용자 화면 크롬(`Session 1`) 간의 세션 격리 오류(`ECONNREFUSED`) 및 IPv6 루프백 해석 오류(`::1`)를 피하기 위해, 코드 최상단에 **no_proxy 지정** 및 **IPv4 명시 고정**을 구현해야 합니다.

**[표준 파이썬 연결 스니펫]**:
```python
import os
# 가상 어댑터 필터 우회를 위한 로컬 루프백 프록시 강제 예외 처리
os.environ["no_proxy"] = "localhost,127.0.0.1"

# IPv6 ::1 주소 매핑 꼬임을 차단하기 위해 http://127.0.0.1:9222 로 직접 CDP 연결
browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

---

## eXBuilder6 플랫폼 자동화 노하우 (중요)

나이스 시스템은 eXBuilder6 플랫폼 기반이므로 표준 Selenium 제어와 다릅니다. 다음 가이드를 준수해야 에러 없이 자동화가 완료됩니다:

### 0. 복무 달력 확장 프로그램 분석을 다른 NEIS 업무에 적용
- 확장 프로그램 v1.6의 정적 분석과 재사용 가능한 설계 관점은 [references/duty-calendar-extension-analysis.md](references/duty-calendar-extension-analysis.md)를 참조합니다.
- 이 확장 프로그램은 일일근무상황조회 통신을 관찰해 요청 템플릿을 저장하고, 검색 날짜를 바꾼 요청으로 응답을 모아 달력에 표시합니다. 핵심 참고점은 업무 화면의 요청·응답 구조를 찾아 데이터로 활용하는 방법입니다. 다만 복무의 endpoint·필드·응답 형식이 시간표나 주간학습에도 같다고 가정하지 않습니다.
- 새 업무를 자동화할 때는 해당 화면의 실제 조회·입력 흐름을 관찰하여 화면, 요청, 응답, 검증 결과를 연결합니다. 로그인은 사용자가 완료한 NEIS 세션을 사용하고 자격 증명·쿠키·토큰은 추출하거나 저장하지 않습니다. 업무별 권한과 운영 정책을 지키고, 업무상 필요한 범위에서만 데이터를 처리합니다.
- eXBuilder 화면에 등록된 읽기 제출이 확인되면 먼저 현재 앱 인스턴스의 제출과 데이터맵을 활용합니다. `_AUTHDATA`·`_SWCDATA`는 브라우저 앱의 인증 문맥 안에 두고 로그·파일·외부 캐시에 복사하지 않습니다. 재조회 조건은 화면에서 확인한 필드만 사용합니다.
- 읽기 기능은 업무별 응답을 정규화해 다른 화면에서 재사용할 수 있게 설계합니다. 예: 일일근무상황조회는 복무 현황, 시간표와 주간학습은 날짜별 과목·차시·학습내용으로 변환하여 **오늘의 수업** 화면을 구성할 수 있습니다.
- 쓰기 기능은 읽기 요청을 임의로 변형해 추정하지 않습니다. 사용자가 수행하는 실제 입력 흐름의 요청·필수 필드·검증 응답을 별도로 확인하고, 기존 화면 검증과 승인 절차를 보존합니다. 미리보기와 사용자 확인, 저장 후 재조회 검증을 거치며 읽기 모듈과 쓰기 액션을 분리합니다.
- 이 저장소에는 학급시간표관리 화면의 탐색·주차별 수집·최적화 코드가 이미 있습니다. 이는 시간표 조정 기능의 기반이며, 교사가 오늘 수업할 내용을 읽어 표시하는 기능과는 별개입니다. 오늘의 수업 화면을 만들려면 시간표와 주간학습내용의 조회 구조 및 날짜·교시 매핑을 각 화면에서 확인해야 합니다.
- 주간학습의 실제 읽기 요청·응답과 요일별 데이터셋 계약은 [references/weekly-learning-live-analysis.md](references/weekly-learning-live-analysis.md)를 참조합니다. m00의 `/002`·`/003` 읽기는 실제 응답까지 확인했고, m02의 눈에 보이는 조회 버튼은 Crownix 보고서 흐름을 열었습니다. 월 단위 조회는 `dsWeekList`에서 대상 월과 겹치는 평일 주차를 조회한 뒤 `<day>AllTiYmd`로 날짜를 필터링합니다. 작성 화면의 `isModified()`가 true인 데이터셋이 있으면 조회·화면이동을 중단하고 원본 상태를 보존한 채 별도 탭에서 조사합니다.

### 1. 그리드 가상화 스크롤 한계 극복 (시간표 주차 선택 등)
- 화면에 보이지 않는 스크롤 하단 행(예: 19~27주차)은 DOM 요소가 생성되지 않아 일반 클릭이 불가합니다.
- **해결**: 그리드 컴포넌트의 내부 이벤트 핸들러(`grid._eventListenerList['cell-click'][0]`)를 대상 행 인덱스로 직접 `.call()` 하여 스크롤 가상화에 구애받지 않고 100% 데이터를 로드합니다:
  ```javascript
  const listeners = grid._eventListenerList && grid._eventListenerList["cell-click"];
  const handler = listeners && (listeners[0].func || listeners[0].handler || listeners[0]);
  handler.call(grid, {control: grid, rowIndex: targetRow, cellIndex: 0, target: grid}, targetRow);
  ```

### 2. 화면 클로저 `mbIsModified` 락 해제 및 실제 DB 저장
- 단순 데이터셋 `setValue()`만으로는 클로저 변수 `mbIsModified`가 `false`로 남아 `btnSave` 실행 시 "저장할 내역이 없습니다" 경고가 발생합니다.
- **해결**: 우클릭 핸들러(`onGrdWeekByClsByTiMousedown`)로 생성되는 플로팅 메뉴의 버튼 핸들러를 임시 실행하여 `mbIsModified = true`를 활성화한 뒤, 데이터셋 변경 및 `commit()`, `btnSave.click()`을 순차 실행합니다.

### 3. 컨펌/알림 모달 닫기
- 컨펌창/알림창은 Selenium Alert가 아닌 eXBuilder6 앱 인스턴스로 뜹니다.
- **해결**: 플랫폼 인스턴스를 순회하여 모달 앱(`app/cmn/confirm`, `app/cmn/alert`)의 확인/예 버튼(`btnConfirm`, `btnOk`)을 찾아 `.click()` 합니다:
  ```javascript
  var apps = cpr.core.Platform.INSTANCE.getAllRunningAppInstances();
  apps.forEach(function(ai) {
      if (ai && ai.app && /alert|confirm|cmn/i.test(ai.app.id)) {
          var btn = ai.lookup && (ai.lookup("btnConfirm") || ai.lookup("btnOk"));
          if (btn) btn.click();
      }
  });
  ```

### 4. 그리드 체크박스 제어
- 단순히 데이터셋의 `chk` 값을 `"1"` 로 변경하는 것만으로는 결재 버퍼에 등록되지 않습니다.
- **해결**: 그리드 DOM 요소 ID(`uuid-` 접두사 + `grid.uuid`)를 구하고, 각 행의 체크박스 요소를 직접 찾아 `.click()`을 전송하거나 `grdMain.setCheckRowIndex(rowIndex, true)` API를 사용합니다.

### 5. 봉사활동 실적 자동 연동 트리거
- 봉사활동실적입력 체크박스의 HTML DOM 요소를 구한 뒤 브라우저 고유의 `.click()` 이벤트를 쏘아주면 나이스 내부 이벤트 핸들러가 돌아가면서 장소(예: `(학교)화천초등학교`) 및 시간(`1시간`) 정보가 내부 규칙에 따라 자동으로 정확히 채워집니다.
