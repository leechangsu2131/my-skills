# admin-school-facility 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-003: 교육물품을 사진으로 찍어 두고 어디 있는지 검색 (2026-12-25)
- **상태**: 🔵 진행 중 — 코드·가짜 시트·가짜 드라이브·폰 크기 미리보기 시험 완료, 실제 Apps Script 확인 남음
- **하고 싶은 것**: 학교 교육물품이 많으니 사진을 찍어 두고 어디 두었는지 검색으로 안다(교사 요청). 비슷한 것이 있으면 합친다.
- **정한 것**: 새로 만들지 않고 여기에 더함 — 대장·현재 위치 수식·초성 검색·대여가 이미 있고 사진과 방 안의 자리만 없었다. `util-storagemap`은 가정용 단독 앱(접근 코드·대여 없음)이라 자리 구조(가구 → 칸)만 참고.
- **한 일**: `Code.gs`에 `setupPhotos`(이미 쓰는 시트에 칸 더하기), `addItemPhoto`·`undoAddItem`·`updateItem`·`moveItem`, `getItemPhotos`·`getItemPhoto`; `Index.html`에 '물건 찾기'(`?mode=items`)·'물건 넣기'; `build_sheet.py`에 P~T열과 이동수리이력 H·I열; `make_preview.py --start items`. 시험 `test_photo.js`, `test_sheet.py` 추가.
- **남은 일**: 실제 시트 사본에서 `setupPhotos` 실행과 드라이브 권한 승인, 폰 카메라로 몇 장 넣어 속도 확인, 이름 채우기를 Duet에서 한 번 해 보기.
- **관련 파일**: `references/photo-location.md`, `assets/apps_script/Code.gs`, `assets/apps_script/Index.html`, `scripts/build_sheet.py`, `scripts/make_preview.py`, `scripts/test_photo.js`, `scripts/test_sheet.py`
- → 노하우: `references/photo-location.md` '고칠 때'

### ISSUE-002: 반납 알림 · 대여 통계 추가 (2026-11-28)
- **상태**: 🔵 진행 중 — 코드·가짜 시트 시험 완료, 실제 배포·메일 트리거 확인 남음
- **하고 싶은 것**: 대여 기능에 ① 반납 예정일 전날 알림 ② 관리자용 대여 통계를 붙인다(claude.ai 세션 요청 "그것도 좋네").
- **한 일**: `Code.gs`에 `dueSoon`(웹앱 배너), `sendDueReminders`(설정 L열 이메일 + 매일 트리거), `adminStats`; `Index.html`에 알림 배너·관리자 '📊 통계'; `build_sheet.py`에 설정 L열 이메일·`대여통계` 시트; `make_preview.py` 모의 서버. 시험 test_server 65·test_chatbot 68·test_router 36 통과, `대여통계` 수식은 샘플 대여 기록으로 확인.
- **남은 일**: 실제 Apps Script에서 배너·통계 화면 확인, `sendDueReminders` 트리거를 사용자가 직접 걸고 메일 1통 시험 발송(발송은 사용자 확인 후), 카톡 챗봇에도 '반납 알림' 말머리가 필요한지 결정.
- **주의**: 이메일은 개인정보라 시트에만 둔다(설정 JSON·저장소 금지). 반납 알림 배너는 PIN 없이 이름만으로 조회한다는 점을 사용자에게 알렸다.
- **관련 파일**: `assets/apps_script/Code.gs`, `assets/apps_script/Index.html`, `scripts/build_sheet.py`, `scripts/make_preview.py`, `scripts/test_server.js`

### ISSUE-001: 카카오톡 챗봇으로 기물 대여·반납·공간 예약 (2026-11-20)
- **상태**: 🔵 진행 중 — 코드·가짜 시트 시험 완료, 실제 설치·카카오 연결 확인 남음
- **하고 싶은 것**: school-todo-kakao 챗봇에서 `대여 빔프로젝터`, `반납 빔프로젝터`, `내 대여`, `강당 내일 3교시` 같은 말로 이 스킬의 시트(기물대장·대여·사용신청)를 다룬다.
- **설계 초안**: 시트는 일정DB와 별개(시설 관리 시트). 시설 Code.gs에 `doPost`(카카오 스킬 응답)를 추가해 기존 `requestLoan`/`returnLoan` 규칙을 그대로 재사용하고, 기존 Cloudflare 중계기가 말머리(대여·반납·예약…)를 보고 시설 웹앱으로 넘긴다. 카톡 사용자 ↔ 신청자 명단 연결은 `챗봇아이디` 열로 하고, 챗봇 경로에서는 PIN 대신 이 연결로 본인을 확인한다.
- **관련 파일**: `assets/apps_script/Code.gs`, `scripts/test_server.js`, `../school-todo-kakao/chatbot/`
- **진행 (2026-11-20)**: 채널은 스쿨투두 것을 같이 쓰기로 결정. `Chatbot.gs`(doPost), 처리 함수 분리(`...As_`), 말머리로 나누는 중계기 `assets/kakao/cloudflare_router.js` 작성. 시험 test_server 49·test_chatbot 47·test_router 24 통과. 본인 확인은 `시설등록 이름 PIN` 또는 관리자가 `챗봇연결` 탭에 적기.
- **검토 반영 (2026-11-20)**: reviewer 지적 7건 수정 — 띄어 쓴 날짜(다음 주 수요일) 오인, 최근 지난 날짜가 조용히 내년으로 저장, 카톡 등록의 PIN 대입·웹앱 잠금 방해·명단 노출(→ 카톡 계정별 시도 제한, 실패 문구 통일, PIN 바뀌면 연결 해제), 2/30 같은 없는 날짜, 예약만 20초 잠금 대기(→ `submitRequestAs_`), 중계기가 "시설점검 완료" 같은 일정 완료를 가로챔, `대여 X 내일`이 오늘부터로 잡힘. 시험 test_server 49·test_chatbot 68·test_router 36 통과.
- **남은 일**: 시설 시트에 Chatbot.gs 추가·배포, 중계기 교체(FACILITY_URL/KEY), 실제 카톡에서 응답 시간 확인.


## 📌 백로그

_없음_

## 🟢 해결됨

### ISSUE-004: 기한이 지난 미반납 기물 재대여 허용 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: 승인된 대여의 반납일이 지났는데 반납 처리를 안 하면 남은 수량 계산에서 빠져 다시 대여할 수 있고 물품 상세에도 대여 목록이 안 보임.
- **원인**: 예약 수량과 물품 목록이 신청 날짜 겹침·반납 예정일이 오늘 이후인지로만 승인 대여를 골랐음.
- **해결/조치**: 오늘보다 지난 승인 대여를 반납 처리 전까지 점유로 계산하고 물품 상세에 `기한 지남`으로 보임. 가짜 시트에서 재대여 거절·상세 목록 표시를 수정 전 실패·수정 후 통과로 확인.
- **관련 파일**: `assets/apps_script/Code.gs`, `assets/apps_script/Index.html`, `scripts/test_server.js`, `SKILL.md`
- **종류**: 대여 수량 계산
- **노하우 줄**: KNOWHOW.md 첫째 줄
→ 노하우: KNOWHOW.md §1

_없음_

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
