---
name: admin-edufine
description: >
  경북교육청 에듀파인(K-에듀파인) 행정 업무 실전 자동화(RPA) 스킬.
  (1) [트랙 1] 학교회계 물품 구매 품의 자동화 (S2B 장바구니/목록 → 에듀파인 품의등록 & 품목 그리드 행추가/단가 입력)
  (2) [트랙 2] 전자결재 공문 기안 자동화 (수신공문 파싱 → 문서관리 기안기 팝업 호출 → 제목/웹한글 본문 자동 주입 및 클립보드 안전망)
  (3) 업무포털 K-에듀파인 결재대기 / 공람대기 문서 자동 수집 및 결재 창 열기
  (4) 통합 대시보드 웹 스튜디오 (Edufine Flow V5) 제공
  (6) 생산문서 공개 설정의 개인정보 노출 점검과 비공개 전환 지원
  (7) [트랙 7] 학급 자율 운영비 개산금정산 자동 입력 (에듀파인 개산금정산등록 화면 자동 진입 → 조회 → 행추가 → 영수증별 입력 → 저장/제출)
metadata:
  category: 학교 행정
  status: 운영
  summary: K-에듀파인 물품 품의, 공문 기안, 결재/공람 대기 문서 확인과 관련한 RPA 및 웹 대시보드를 제공한다.
---

# admin-edufine 스킬

경상북도 경주 화천초등학교 에듀파인 행정 업무를 실전 자동화(RPA)합니다.

> [!IMPORTANT]
> ### 🚨 작업 착수 전 필수 지침: `ISSUES.md` 필독 및 오류수정 이력 확인
> 에듀파인(K-에듀파인) 관련 모든 작업(물품 구매 품의, 전자결재 공문 기안, 공문 검색 및 열람, 결재대기/공람대기 처리, 생산문서 개인정보 점검 등)을 시작하기 전, **반드시 [ISSUES.md](file:///C:/Users/user/.gemini/antigravity/scratch/repos/my-skills/skills/admin-edufine/ing.md)를 먼저 읽고 과거에 겪었던 실패와 오류 수정 과정(트러블슈팅 이력)을 완벽히 숙지한 후 진행**해야 합니다.
> - **주요 실패/극복 사례**: 넥사크로 유령 노드(`x=-4999`) 회피, 상단 업무구분 콤보박스(`cboJobList`) 강제 전환, 넥사크로 직결 메뉴 오픈(`LeftFrame.gfnOpenMenu`), 전면 공지 팝업 메모리 파괴(`noticePopup0.destroy()`), 크롬 9222 포트 일상 프로필 디버깅, 포털 내 Cross-Origin iframe 탐색 시 Playwright `frame_locator` 필수 적용, WXSClient 네이티브 다이얼로그 프로토콜 허용 등 실전 노하우가 집대성되어 있습니다.
> - **새로운 작업 완료 후**: 새로 발견한 예외 상황이나 실패를 극복한 해법이 있다면 즉시 `ISSUES.md`에 새로운 날짜의 일지로 기록하여 지식을 누적 보존해야 합니다.

> [!NOTE]
> ### 공문 받아서 처리할 때
> 공문 찾기 → 요구사항 정리 → 처리 → **기록 두 갈래**(방법은 이 저장소, 우리 학교 처리 내역은 업무 폴더 `_업무기록\`) 순서를 따른다. 절차와 기록 양식은 [`references/gongmun-handling-workflow.md`](references/gongmun-handling-workflow.md).

---

## 🛠 주요 기능 목록

### [트랙 1-A] 품의 작성·저장 CLI — `edufine_poomui_cdp.py` (2026-11-25, 권장)
사람이 쓰는 에듀파인 탭은 두고, 9222 Chrome 에 내 탭을 백그라운드로 하나 열어 넥사크로 객체를 직접 다룬다.
```bash
python edufine_poomui_cdp.py budgets                      # 산출내역별 현액·잔액 (읽기만)
python edufine_poomui_cdp.py list --from 20260101 --kw 키워드   # 지난 품의 + 개요 → 관련 문서번호 찾기
python edufine_poomui_cdp.py fill plan.json               # 품의등록 화면에 채우기만
python edufine_poomui_cdp.py fill plan.json --save        # 저장 → 품의번호 (결재요청 창은 취소)
python edufine_poomui_cdp.py append <품의번호> add.json --save   # 저장한 품의(품의등록 창에 열린 것)에 품목 더하기
```
- plan.json: 제목·개요·예산(산출내역 이름 목록)·품목(예산 순번, 품명, 규격, 수량, 단위, 단가, S2B 물품번호, 비고). 형식은 파일 맨 위 설명.
- 한 품의에 예산 여러 개를 쓸 수 있다(품목마다 예산 지정). 예산별 요구액이 잔액을 넘으면 저장 전에 멈춘다.
- S2B 쪽(검색·견적서·연계 엑셀)은 `admin-s2b-buyer/s2b_cdp.py`. 전체 순서는 그 SKILL.md "물품 구입 요청을 받았을 때".
- 개요 양식: `1. 관련: <학교>-<번호>(YYYY. M. D.)` → `2. ...구입하고자 합니다.` → 가. 산출내역(○○ 외 n종, 품의명세서 참조) 나. 용도 다. 구매방법 라. 소요예산(금액+한글) [마. 재원별 내역] → `붙임  지출(지급)품의서 1부.  끝.`
- [결재요청]은 사용자가 화면을 보고 누른다.
- 물품 구입 전체 안내서(예산→S2B→품의, 저장한 품의 고치기 함정 포함): [`../admin-s2b-buyer/references/purchase-playbook.md`](../admin-s2b-buyer/references/purchase-playbook.md)

### [트랙 1] S2B 장바구니 엑셀 다운로드 & 학교회계 품의등록 원스톱 자동화 (고도화 🌟)
S2B(학교장터) 장바구니에 담긴 물품을 감지하여 **S2B 공식 에듀파인 연계 엑셀(`내용, 규격, 수량, 예상단가, 물품번호`)을 자동 다운로드**하고, K-에듀파인 학교회계 품의등록 화면으로 직결하여 제목/개요 자동 입력 및 엑셀 업로드를 지원합니다.
- **통합 실행 모듈**: [`s2b_to_edufine_flow.py`](s2b_to_edufine_flow.py)
  ```bash
  python s2b_to_edufine_flow.py
  ```
- **주요 구성 모듈**:
  - [`s2b_to_edufine_flow.py`](s2b_to_edufine_flow.py) : S2B 엑셀 무인 다운로드 + K-에듀파인 품의 탭 호출 + 제목/개요 주입 + 클립보드 적재 원스톱 총괄
  - [`s2b_cart_scraper.py`](s2b_cart_scraper.py) : S2B 장바구니 품목 데이터 추출
  - [`playwright_edufine.py`](playwright_edufine.py) : 품목 그리드 좌표 기반 직접 행추가 RPA
- **실전 4단계 워크플로우**:
  1. **S2B 엑셀 자동 추출**: S2B 견적서 접수함에서 `forwardName=estimateEdufine`, `f_sep=1`을 백그라운드 호출하여 Downloads 폴더에 `S2B_에듀파인연계_양식1.xls` 다운로드
  2. **비품 / 소모품 자동 판정**: 단가 50만 원 이상 & 내용연수 1년 이상 물품(예: 넷볼 골대 650,000원)은 자동으로 개요에 `비품 (정수/교구대장 등재 대상)`으로 명시
  3. **에듀파인 폼 필드 자동 주입**: K-에듀파인 [학교회계 > 품의등록(`winId_A00FAA0104001001_411`)] 탭을 호출하고 제목(`edtCnsulSj`)과 개요(`txtareaCnsulSumrCn`)를 1초 만에 자동 주입
  4. **원클릭 품목 등록**: 교사가 에듀파인에서 `[예산선택]`으로 본교 체육 세부사업을 지정한 후, 품목내역 그리드의 `[파일 ⇧]` 버튼을 눌러 다운로드된 엑셀 파일을 선택하면 품목 전체가 자동 완성! (또는 `Ctrl+V` 클립보드 안전망 지원)

### [트랙 2] 전자결재 공문 기안 봇 (신규 완성)
수신한 공문(ODT / HWPX)을 분석하거나 기안할 내용을 바탕으로, 전자결재 기안기 화면을 열고 제목 및 규격 본문(`1. 관련... 2. ... 끝.`)을 자동 주입합니다.
- **실행 모듈**: [`playwright_gongmun_draft.py`](playwright_gongmun_draft.py)
- **작동 경로**: `[업무관리]` 시스템 확인 $\rightarrow$ `문서관리` $\rightarrow$ `기안` 메뉴 클릭 $\rightarrow$ 공용기안문 호출 $\rightarrow$ 기안문 작성 팝업 감지 $\rightarrow$ 제목 입력 $\rightarrow$ 웹한글 본문 영역에 클립보드 주입
- **이중 안전망 (Fallback)**: 자동 실행 시 클립보드에 본문이 우선 복사되며, 스튜디오 화면에 `[📋 본문 복사]` 버튼이 상시 노출되어 브라우저 렉 발생 시에도 0.1초 만에 `Ctrl+V`로 직접 상신 가능

### [트랙 3] 에듀파인 공문 검색 & 문서번호 연계 품의/기안 봇
기안할 내용이나 품의에 필요한 교부/선정 공문이 필요할 때, 키워드를 입력하면 에듀파인 `문서등록대장`에서 해당 공문을 자동 검색하여 **생산/접수문서번호 및 메타데이터를 추출**하고, 원하는 **품의등록 또는 기안문 탭을 즉시 호출**합니다.
- **실행 모듈**: [`playwright_gongmun_search.py`](playwright_gongmun_search.py)
- **작동 경로**: 포털 자동 진입 $\rightarrow$ 공지사항 팝업 메모리 파괴(`destroy`) $\rightarrow$ 넥사크로 직결 메뉴 호출(`LeftFrame.gfnOpenMenu('A00AAB0107001')`) $\rightarrow$ 기간 및 키워드 조회 $\rightarrow$ 문서번호(접수/시행/생산) 추출 $\rightarrow$ 필요 시 학교회계 품의등록(`A00FAA0104001001`) 즉시 호출
- **역할 분담**: 사용자가 "문서번호 따서 품의 탭 열어줘"라고 요청하면, 봇이 관련 공문 번호를 발굴하여 요약 제시하고 해당 품의 탭을 화면에 바로 준비해 주는 스마트 업무 비서 역할 수행

### [기능 4] 결재대기 / 공람대기 자동화 봇
업무포털(gbe.eduptl.kr) K-에듀파인 전자결재 현황 위젯에서 결재대기 / 공람대기 문서를 수집하고 결재 처리를 지원합니다.
- **실행 모듈**: [`edufine_auto_approve.py`](edufine_auto_approve.py)

### [기능 5] Edufine Flow V5 (통합 대시보드 웹 스튜디오)
브라우저(`http://localhost:5030`)에서 공문 드래그앤드롭, 실시간 파싱, 기안문 생성, 트랙1/2/3 원클릭 실행을 총괄 제어하는 웹 인터페이스입니다.
- **백엔드**: [`app.py`](app.py) (Flask)
- **프론트엔드**: [`templates/index.html`](templates/index.html)

### [기능 6] 생산문서 개인정보 노출 점검
요청된 연도의 생산문서 중 공개 문서를 찾아 제목, 본문, 붙임파일을 확인하고 개인정보 등 비공개 대상 정보가 확인된 문서를 사용자 요청 범위에 따라 비공개로 전환하도록 지원합니다. 완료 후 문서번호만 정리해 행정실 담당자에게 보낼 쪽지를 준비하거나, 사용자가 발송을 요청한 경우 쪽지 발송을 진행합니다.
- 점검 범위, 판정 기준, 변경 후 확인 및 쪽지 작성은 [`references/privacy-review.md`](references/privacy-review.md)를 따릅니다.
- 문서 내용이나 개인정보를 쪽지에 복사하거나 불필요하게 저장하지 않습니다.

### [트랙 7] 학급 자율 운영비 개산금정산 봇 (신규)
담임교사가 개인 신용카드로 집행한 학급 자율 운영비(개산급)를 영수증별로 에듀파인에 자동 입력합니다.
- **실행 모듈**: [playwright_gaisan_jungsan.py](playwright_gaisan_jungsan.py)
- **API 엔드포인트**: POST /api/gaisan-jungsan
- **UI**: 대시보드 💰 [트랙 7] 개산금정산 탭
- **작동 경로**: [학교회계] 전환 → 사업담당 > 개산금정산등록 (gfnOpenMenu 직결) → 시작일자 조회 → 행추가 반복 → 사용일자/업체명/금액/증빙구분/사용내역 순차 입력 → 저장 → (옵션) 정산서 제출

#### 개산금정산 집행 규정 요약
| 항목 | 내용 |
|---|---|
| 지원기준 | 학생 1인당 20,000원 현금 지급(계좌이체) |
| 집행 방법 | 개산급 지급 **이후** 집행, 담임교사 개인 신용카드 원칙 |
| 정산 기한 | 집행 완료 후 **5일 이내** 정산서 + 증빙서 출납원 제출 |
| 1회 집행 한도 | 전체의 50% 이하 (초과 시 학교장 승인) |
| 증빙구분 | 신용카드→전산자료, 현금영수증, 세금계산서, 간이영수증 |
| 에듀파인 경로 | 사업관리 > 사업담당 > 개산금정산등록 |



### [트랙 8] 품의 문서 지출결의서 PDF 일괄 무인 다운로드 및 세부 품목 대조 봇 (완성 🏆)
교사가 품의한 에듀파인 문서에서 실제 집행된 공식 지출결의서 PDF를 무인 자동 다운로드하고, 다중 분할결의(1품의 N결의)를 전수 추적하여 개별 물품별 실제 결의단가/수량/결의금액/차액 정밀 대조표를 일괄 추출합니다.
- **실행 모듈**: [`bulk_download_decis_pdfs.py`](bulk_download_decis_pdfs.py)
- **저장 위치**: `C:\Users\user\Downloads\지출결의\`
- **핵심 역량**:
  1. **다중 분할결의(1품의 N결의) 100% 완전 지원**:
     - 자투리공간 2,000만 원 예산(조달청 G2B 농구골대, S2B 축구골대·지주대, 지마켓, 소모품 등 총 5건 결의), 수영교육(3건 결의), 육상대회(3건 결의) 등 1개 품의가 여러 계약으로 쪼개져 결의된 경우에도 `dsDecis`를 전수 순회하여 단 1건도 누락 없이 모든 지출결의서 PDF를 저장.
  2. **OZ ExeViewer 파일 저장 대화상자 완전 무인화**:
     - `win.start_OZUtil.createViewer` 런타임 후킹으로 `export.confirmsave = "false"`, `export.mode = "silent"`, `export.path`, `export.filename` 주입 $\rightarrow$ Windows 저장 팝업 없이 백그라운드 무인 PDF 저장.
  3. **PDF 2페이지 「물품명세서」 PyMuPDF 정밀 파싱 & 1:1 대조**:
     - 단순 품의 총액 비교가 아니라, 각 지출결의서 2페이지의 `물 품 명 세 서` 테이블에서 `품명, 규격, 수량, 단위, 단가, 결의금액`을 자동 추출하여 품의 당시 품목과 1:1 매칭.
- **산출물**:
  1. 각 결의별 공식 지출결의서 PDF (`[결의일자]_[품의순번]_[결의번호]_[품의제목]_[결의금액].pdf`, 이미 받은 PDF 는 건너뜀)
  2. `2026학년도_지출결의_총괄대조표.csv` (순번/품의일자/업무유형/진행상태/세부항목/품의제목/품의금액/결의일자/결의번호/거래처/지출결의금액/품목수/PDF파일명)
  3. `2026학년도_품목별_실제지출결의_정밀대조표.csv` (품의일자/품의번호/업무유형/진행상태/세부항목/품의제목/물품명/규격/결의수량/단위/결의단가/실제_지출결의금액/결의일자/결의번호/채권자(거래처)/결의서PDF)
- **실행 방법**:
  ```bash
  python bulk_download_decis_pdfs.py                  # 전체 수집·다운로드·CSV 생성
  python bulk_download_decis_pdfs.py --summary-only   # 값 출력 없이 진행·행수만 요약
  python bulk_download_decis_pdfs.py --columns        # 데이터셋 열 ID·비지 않은 행수만 조회
  python bulk_download_decis_pdfs.py --check-csv      # 생성된 CSV 행 수·세 열 채움 건수 확인
  ```


---

## 🚀 빠른 실행 방법

### 1단계. 9222 공용 크롬 켜기
```bash
launch_chrome_only.bat
```
*(사이트는 열지 않음. 이미 켜져 있으면 그냥 끝. 프로필 `%LOCALAPPDATA%\my-skills\chrome-9222` 에 로그인이 남는다 — 처음 한 번 업무포털 로그인)*

### 2단계. 스튜디오 웹 실행
```bash
run_studio.bat
```
또는 `edufine` 저장소 루트의 `스마트_공문기안_스튜디오_실행.bat` 실행.
브라우저에서 `http://localhost:5030` 접속 후 작업 진행.

---

## 📂 핵심 소스 파일 구조

| 파일명 | 역할 |
|---|---|
| [`parse_gongmun.py`](parse_gongmun.py) | ODT / HWPX / TXT 공문 파싱 및 에듀파인 표준 기안문 자동 조립 모듈 |
| [`playwright_gongmun_search.py`](playwright_gongmun_search.py) | **[트랙 3]** 에듀파인 수신공문 초고속 검색 및 전용 뷰어(WXSClient) 새창 열람 스크립트 |
| [`playwright_gongmun_draft.py`](playwright_gongmun_draft.py) | **[트랙 2]** 전자결재 공문 기안기 팝업 호출 및 제목/본문 자동 주입 스크립트 |
| [`playwright_edufine.py`](playwright_edufine.py) | **[트랙 1]** 학교회계 품의등록 및 품목 그리드 행추가/단가 입력 RPA |
| [`edufine_auto_approve.py`](edufine_auto_approve.py) | 결재대기 / 공람대기 문서 목록 자동 수집 및 결재창 열기 |
| [`app.py`](app.py) | Edufine Flow V5 백엔드 서버 (파싱 API, 비동기 RPA 큐, SSE 스트림) |
| [`templates/index.html`](templates/index.html) | Edufine Flow V5 프론트엔드 대시보드 (드롭존, 기안문 편집기, 트랙1/2/3 검색 버튼) |
| [`launch_chrome_only.bat`](launch_chrome_only.bat) | 9222 공용 크롬만 켜기(사이트 안 엶·봇 서버 없이, 이미 켜져 있으면 그 창을 앞으로 — `focus_chrome_9222.ps1`) — 나이스·에듀파인·작업반장 공용, 스킬 실행기 아침 묶음이 씀 |
| [`run_studio.bat`](run_studio.bat) | 스튜디오 웹 서버 및 브라우저 기동 배치 |
| [`ISSUES.md`](ISSUES.md) | **[필독]** 에듀파인 자동화 개발/오류수정 일지 및 실전 극복 수칙 누적 문서 |
| [`ISSUES.md`](ISSUES.md) | 넥사크로17 좌표 타격, 유령 노드, 프레임 우회 등 기술적 트러블슈팅 백서 |

---

## ⚠️ 핵심 보안 및 안전 정책

1. **공동인증서 비밀번호 하드코딩 금지**: 사용자가 직접 브라우저에서 로그인 수행.
2. **최종 결재/상신 버튼 자동 클릭 금지**: 제목과 본문, 품목 입력까지만 봇이 진행하며, 결재선 지정과 최종 상신 버튼은 사람이 직접 눈으로 확인하고 클릭.
3. **이중 안전망 보장**: 브라우저 원격 조작 중 예기치 못한 지연이나 팝업 오류가 생겨도, 클립보드에 완성된 기안 본문이 항시 준비되어 있어 수동 `Ctrl+V` 즉각 대응 가능.
4. **개인정보 점검은 최소 수집**: 점검 중 발견한 개인정보 원문을 채팅, 로그, 파일, 쪽지에 재현하지 말고 문서번호와 최소한의 판정 사유만 기록합니다. OCR/검색 결과만으로 확정하지 말고 원문 위치를 직접 확인합니다.
5. **문서 상태 변경 및 쪽지 발송**: 사용자 요청 범위 안에서만 실행합니다. 비공개 저장 후 해당 문서가 비공개 상태인지 다시 확인합니다. 수신자가 확실하지 않거나 비공개 설정 항목의 의미/근거가 불명확하면 임의 선택하지 말고 확인이 필요한 건으로 남깁니다. 쪽지는 지정된 담당자와 문서번호를 재확인하고 발송합니다.

## 고칠 때
- 저장한 품의에 품목을 더할 때 `fill` 을 다시 쓰지 않는다(예산 선택부터 새로 함) → `append <품의번호>`. 열린 품의번호·같은 품목·예산 행이 안 맞으면 바꾸지 않고 멈춘다. 저장 뒤 `list --kw` 로 금액 확인 (→ ISSUE-018).
- `ModuleNotFoundError: No module named 'websockets'` → PATH 첫 `python` 이 다른 venv. 시스템 Python311 로 실행(`docs/knowhow/neis.md` '실행할 파이썬').
- 에듀파인이 `install.html`(보안 프로그램 설치 안내)로 가면 먼저 `button.mian_btn` 클릭. 다시 튕기면(`LocalNetworkAccessPermissionDenied`) 재설치 말고 `python allow_device_apps.py` — klef.gbe.kr 의 '기기에 있는 앱'(loopback-network) 하나만 허용(교사가 허락한 예외, 다른 사이트·권한으로 넓히지 않음). 프로필이 PC 마다 따로라 PC 마다 한 번 (→ ISSUE-015).
