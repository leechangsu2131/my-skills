# school-todo-kakao 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다. 양식은 맨 아래 주석 참고.

## 🔵 진행 중

### ISSUE-007: 챗봇으로 할 일 추가 (2026-11-28)
- **상태**: 🔵 진행 중
- **조치**: `추가 …`/`추가취소`(관리자만)를 챗봇에 추가. 날짜 규칙은 빠른입력과 같고 `tests/test_parse_parity.py`로 python과 63가지 표현이 같은지 확인. 실제 채널 경로로 추가→할일 표시→추가취소 확인, 날짜 칸이 텍스트로 저장됨 확인. 챗봇 v8.
- **남은 확인**: 쉬다 깨는 첫 요청이 6.2초로 카카오 5초 제한을 넘음(배포 직후 측정). 실제 사용에서 시간 초과가 자주 나면 깨워 두기(cron-job.org GET) 적용.
- **관련 파일**: `chatbot/kakao_chatbot.gs`, `chatbot/harness2.js`, `tests/test_parse_parity.py`

### ISSUE-006: 가족·친한 동료 '친구에게 보내기' 등록 간소화 (2026-11-20)
- **상태**: 🔵 진행 중
- **증상**: 받는 사람마다 앱 멤버 등록·카카오 로그인 동의·uuid 복사·GitHub Secret 수정이 필요해 번거로움.
- **원인**: 카카오 친구 메시지 정책상 받는 사람은 앱 멤버로 등록하고 동의(친구목록, 메시지 전송)해야 하는데, 그 뒤 uuid 를 손으로 Secret 에 넣는 방식이었음(`AGENTS.md` 12-2).
- **해결/조치**: 등록 링크(웹앱 `?join=`) + 챗봇이 동의 후 토큰 교환으로 앱 연결 + `받는사람` 탭 + 아침 실행이 uuid 자동 채움. 친구에게는 사람당 하루 한 통(개인 할 일 제외) + `자세히 보기` 읽기 전용 페이지(`?view=`, `공유링크` 탭). reviewer 검토 반영: 친구 단계 오류가 내 메시지를 막지 않게 분리, 같은 날 중복 발송 방지, 카카오ID 텍스트 저장. 시험: pytest 60, 챗봇 52 통과. 챗봇 v5 배포.
- **추가(2026-11-22)**: 웹앱 주소만 열면 등록 버튼 안내 화면(매일 / 주 1회 출장)이 뜨도록 변경(받는 사람이 주소를 고칠 필요 없음). 챗봇 시험 54개 통과. 2026-11-22 Apps Script에 새 버전으로 배포했고 안내 화면이 뜨는 것을 확인했다. 카카오 새 콘솔에서는 리다이렉트 URI·클라이언트 시크릿이 `앱 > 플랫폼 키 > REST API 키`, 웹 도메인이 `JavaScript 키 > JavaScript SDK 도메인`에 있다.
- **남은 일**: Apps Script `권한승인` 실행(외부 호출 권한), 카카오 앱에 리다이렉트 URI·Web 도메인(`https://script.google.com`) 등록·친구목록 동의항목 확인, 실제 한 명 등록해 아침 발송 확인. 알려진 한계는 `AGENTS.md` 12-2.
- **관련 파일**: `chatbot/kakao_chatbot.gs`, `schooltodo/recipients.py`, `schooltodo/cli.py`, `schooltodo/db.py`, `schooltodo/kakao.py`

### ISSUE-002: 챗봇·카카오 실제 연결 확인 (2026-11-20)
- **상태**: 🔵 진행 중
- **증상**: 오픈빌더 봇 테스트에서 `[THRUST] skill exec error`. Apps Script 웹앱 주소로 `curl.exe -i -X POST` 하면 첫 줄이 `HTTP/1.1 302 Found`.
- **원인(가설, 미확정)**: Apps Script 웹앱은 POST 응답을 다른 주소로 302 이동시키는데 카카오 스킬 호출은 이동을 따라가지 못한다.
- **해결/조치**: 2026-11-20 중계기 `chatbot/cloudflare_worker.js`(시험 `test_worker.mjs` 10개 통과)를 추가했다. 다음 순서로 확인한다. ① `curl.exe -i -L`로 Apps Script 자체 응답 확인 ② 워커 배포 후 스킬 URL을 워커 주소로 교체 ③ 봇 테스트 `할일`. 자세한 단계는 `AGENTS.md` 5-B, 6절.
- **진행(2026-11-20)**: 302를 따라가면(`curl -L`, `-X POST` 없이) Apps Script가 정상 JSON을 2~3초에 돌려줌 → 가설 확인. 워커 `school-relay`(workers.dev) 배포, 직접 호출 시험 통과(GET 200, 잘못된 키 403, `내아이디`·`할일` 200, 2.9~3.6초). 오픈빌더 스킬 URL을 워커 주소로 교체한 뒤 스킬 테스트·봇 테스트에서 정상 응답("아직 등록되지 않은 사용자예요") 확인 → `skill exec error` 해결. 운영 채널(검색 비허용이라 URL/QR로 추가) 연결·배포 후 휴대폰 카카오톡에서 정상 응답 확인. 챗봇 v2.1(미등록 사용자에게 아이디 안내)을 clasp로 배포, 교사 관리자 등록 후 `할일`·`오늘` 정상(3.2~3.4초). 주의: 윈도우 `curl.exe`에 한글을 `-d`로 직접 넣으면 cp949로 깨지므로 UTF-8 파일(`--data-binary @파일`)로 시험한다.
- **남은 확인**: 실제 카카오 경유 시 5초 안에 응답하는지(직접 호출 3.6초로 여유가 적음), 사용자별 `user.id`, 친구 메시지·`friends` 명령 실제 호출
- **관련 파일**: `chatbot/`, `schooltodo/kakao.py`

## 📌 백로그

### ISSUE-008: 수업 비서가 일정 시트를 쓰는 곳에 공개 함수가 필요함 (2026-11-28)
- **상태**: 📌 백로그 — `teacherlesson-assistant/schedule_panel.py`(PR #183)가 `inbox._ws.append_row` 를 직접 부르고, `SheetsDb.from_env` 에 설정을 주려고 환경변수를 잠깐 바꾼다. `InboxSheet` 에 한 줄 덧붙이기 함수와, 설정 값 사전을 받는 열기 함수를 두면 둘 다 없앨 수 있다. **절반 됨(2026-11-28 S8)**: `InboxSheet.append(line)` 추가(시험 `tests/test_inbox_append.py` 3개), `schedule_panel.py` 는 이제 `_ws` 를 안 건드림. **거의 됨(2026-12-13 S8 claude-web-샤한)**: `SheetsDb.from_settings(설정 사전, env_dir=None)` 추가 — 환경변수를 읽지도 쓰지도 않고 사전만 본다(`GOOGLE_SERVICE_ACCOUNT_JSON`·`_FILE`, `DB_SHEET_ID`, `DB_TAB`, `INBOX_TAB`; 상대 키 파일은 env_dir 에서 먼저 찾음). `from_env()` 는 그것을 `os.environ` 으로 부르며 `INBOX_TAB` 을 `inbox()` 부를 때 읽는 예전 동작 그대로. 시험 `tests/test_db_from_settings.py` 14개(가짜 gspread, 변이 7개 모두 잡음), school-todo-kakao 78 통과, 수업 비서 `test_schedule_panel` 34·지비톡 `test_quick_save` 28·`personal-daily-intake` 17 통과. **남은 것**: 수업 비서 `schedule_panel.py` 가 `sheet_settings`(환경변수 잠깐 바꾸기) 대신 이 함수를 쓰게 바꾸기 — 다른 스킬이라 여기서는 안 함(teacherlesson-assistant ISSUES 에 한 줄). 그러면 이 항목을 🟢 로 옮긴다.

### ISSUE-003: 할 일을 안 한 사람에게만 이메일 알림 (2026-11-20)
- **상태**: 📌 백로그
- **증상**: 담당자가 일을 안 해도 알려 줄 방법이 없음. 챗봇이 먼저 말을 거는 Event API 는 건당 15원이라 쓰지 않기로 했음(`AGENTS.md` 2절 1번).
- **원인**: 아직 만들지 않음(미구현, `AGENTS.md` 5-D).
- **해결/조치(계획)**: Apps Script `MailApp`으로 `담당` 가운데 완료기록에 없는 사람에게만 보낸다(무료). 일일 발송 한도를 확인한다(확인 필요). 이어서 아침 카톡에 `완료 3/5` 같은 현황 요약을 넣는다(`AGENTS.md` 5-E).
- **관련 파일**: `chatbot/kakao_chatbot.gs`(메일 발송을 넣을 곳으로 추정), `schooltodo/message.py`(현황 요약을 넣을 곳으로 추정)

### ISSUE-004: 남아 있는 중복 파일 정리 (2026-11-20)
- **상태**: 🟢 해결 (2026-11-29, S8) — 두 파일을 지움. `schooltodo/test_core.py` 는 `tests/test_core.py` 보다 옛 사본(고정 자료 폴더도 없고 날짜에 걸려 `.` 로 돌리면 9개 실패, 시험 이름도 하나만 빼고 모두 새 쪽에 있으며 그 하나(금요일 다음 주 일정)는 `test_week_section_on_friday_shows_weekend_and_next_week` 로 바뀜). 루트 `message.py` 는 불러오는 곳이 없고 `schooltodo/message.py` 의 옛 판. 지운 뒤 `tests/` 64개 통과, 되살리려면 git 기록(`git show bf3258b:<경로>`)
- **증상**: 루트의 `message.py`와 `schooltodo/test_core.py`가 남아 있었음. 실제 코드는 `schooltodo/message.py`, 시험은 `tests/test_core.py`. 직접 비교해 보니(2026-11-26) 두 쌍 모두 내용이 다르고(`message.py` 는 169줄 대 213줄), 루트 `message.py` 를 불러오는 코드는 없음(`cli.py` 는 `.message` 를 부름).
- **원인**: 옛 구조에서 남은 사본으로 추정(확인 필요).
- **해결/조치**: 하지 않음. 확인 후 삭제한다.
- **관련 파일**: `skills/school-todo-kakao/message.py`, `skills/school-todo-kakao/schooltodo/test_core.py`

## 🟢 해결됨

### ISSUE-005: 윈도우에서 `morning --dry-run`이 이모지 때문에 멈춤 (2026-11-20)
- **상태**: 🟢 해결 (2026-11-20)
- **증상**: `UnicodeEncodeError: 'cp949' codec can't encode character '\U0001f4c5'`
- **원인**: 윈도우 콘솔 기본 문자 코드(cp949)는 이모지를 출력하지 못한다.
- **해결/조치**: `cli.py`의 `main()`에서 표준 출력을 UTF-8로 바꿨다(GitHub Actions에는 영향 없음).
- **관련 파일**: `schooltodo/cli.py`

### ISSUE-001: Claude 대화 인수인계본 반영 (2026-11-20)
- **상태**: 🟢 해결 (2026-11-20)
- **내용**: 주말 메시지, `TASK_DAY`·`TASK_IMMINENT_DAYS` 설정, 카카오 챗봇 v2(`chatbot/`)를 반영했다. 규칙과 배경은 `AGENTS.md`에 있다.
- **검증**: 앞 대화에서 돌리지 못한 pytest 전체를 실행해 46개가 통과했고, 챗봇 시험도 38개가 통과했다.
- **관련 파일**: `schooltodo/cli.py`, `schooltodo/message.py`, `tests/test_core.py`, `.github/workflows/morning.yml`, `chatbot/`

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
