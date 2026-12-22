# personal-daily-intake 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-005: 제미나이 내보내기 북마클릿 — 실제 화면 확인 (2026-11-28)
- **상태**: 🔵 진행 중
- **된 것**: `gemini_bookmarklet.js` — 대화 화면의 `user-query`·`model-response` 요소에서 내가 쓴 말·답을 JSON 으로, 마지막 답의 코드 상자가 `--- date:` 로 시작하면 `하루기록-날짜.md` 로 내려받음. `intake.py` 가 다운로드 폴더에서 옮김(`collect_downloads`). 가짜 화면(node)으로 두 파일이 나오는 것 확인.
- **보강(2026-11-28 S8)**: 코드 상자 글 앞에 '복사' 같은 단추 글자가 섞여도 `--- date:` 부터만 정리본으로 씀(가짜 화면 node 시험 2개 `tests/test_intake.py`). 실제 화면에서 섞이는지는 아래 확인 필요.
- **확인 필요**: 실제 gemini.google.com 화면의 요소 이름(바뀌면 "Gemini 대화를 못 찾았어요" 알림), 코드 상자 글에 '복사' 같은 단추 글자가 섞이는지, 긴 대화에서 위쪽이 안 불러와진 경우, 다운로드 폴더를 옮긴 PC(`.env` `PERSONAL_DAILY_INTAKE__DOWNLOADS`).
- **많이 한꺼번에**: 지난 대화 전체는 Google 테이크아웃(내 활동 → Gemini 앱)으로 받는 길도 있음 — 필요하면 그 형식 읽기를 붙임.

### ISSUE-002: 실제 제미나이 정리본으로 첫 시험 (2026-11-27)
- **상태**: 🔵 진행 중
- **할 일**: 교사가 제미나이 스킬로 하루 이틀 말해 본 md 로 `plan` → `apply`. 갈래가 자주 틀리거나 `- 키: 값` 형식이 흔들리면 gem_prompt.md 를 고친다.
- **확인할 것**: 일정DB 시트 실제 쓰기(서비스 계정), Notion 독서 DB 새 행, 볼트 daily 노트가 Obsidian 에서 잘 보이는지.

## 📌 백로그

### ISSUE-007: Notion 일기·독서·업무일지 DB → 옵시디언 장기 이관 (2026-11-29)
- **상태**: 📌 백로그 — 교사 아이디어(하루 기록 2026-11-29)
- Notion은 해야 할 일·했던 일·개선점·생각 중심으로 관리하고, Notion `일기`·`독서 DB`·`업무일지`는 차츰 옵시디언 볼트 시스템으로 이관·통합(할 일·일정은 일정DB 시트 유지).

### ISSUE-006: 제미나이 북마클릿 파일명에 다운로드 날짜 대신 대화 날짜 사용 (2026-11-29)
- **상태**: 🟢 코드 해결(2026-11-30, S8) — **교사 몫 남음: 북마클릿을 다시 만들어 즐겨찾기에 갱신**(`python intake.py bookmarklet` → 클립보드 주소를 즐겨찾기 URL 칸에 붙여 넣기). 정리본에 `date:` 가 있으면 `gemini-<그 날짜>-<제목>.json` 과 `하루기록-<그 날짜>.md`, 없으면 이전처럼 오늘 날짜. 정리본 날짜가 없는 대화(첫 대화 날짜를 읽는 것)는 화면에서 날짜를 알 수 없어 하지 않음. 시험 2개(`test_bookmarklet_json_name_*`), 옛 코드에서는 실패 확인
- (원래 요청) `gemini_bookmarklet.js`가 `gemini-<날짜>-<제목>.json`을 저장할 때 현재는 다운로드 날짜(`now`)를 사용함. 정리본 `date:` 또는 첫 대화 날짜가 파일명에 들어가도록 개선(교사 개인 드라이브의 북마클릿 파일도 함께 갱신 안내).

### ISSUE-004: 제미나이 없이 PC 에서 말하기 → md (2026-11-28)
- **상태**: 📌 백로그
- 참고: 예람쌤 RamBot·RamNeis 사용 가이드(교사 개인 드라이브 `my-skills-개인자료\resource\guide-rambot.pdf`·`guide-ramneis.pdf`, 2026-11-28 읽음). 기능 생각만 가져오고 글·그림·코드는 베끼지 않는다.
- PC 마이크로 말하기 → 내 PC 받아쓰기(faster-whisper, 수업 비서 `transcribe.py` 와 같은 엔진, 고쳐 쓰기 사전 함께 — 수업 비서 ISSUE-053 ①) → Claude Code 또는 Gemini CLI 가 `gem_prompt.md` 지침대로 md → inbox. 제미나이 스킬이 없어져도 같은 흐름이 됨.

### ISSUE-003: 후보를 바로 반영하는 길 (2026-11-27)
- **상태**: 📌 백로그
- 수업 요령 → 과목 노트 '진행 방식', 학생 → 학생 기록 DB(이름 관계 찾기), 투자 → 투자시트 분위기 일지. 지금은 '후보'로 daily 에 남기고 교사가 고르면 손으로 한다.

## 🟢 해결됨

### ISSUE-009: 볼트 넣기는 옵시디언 작업자에게, Notion·시트만 이 스킬이 (2026-12-22)
- **상태**: 🟢 코드 해결(2026-12-22) — 실제 녹음으로 자동 맡기기는 다음 하루 기록 녹음 때 확인
- **교사 말**: (1221 녹음 → 하루 기록 표를 보고) "옵시디언 관리하는 크롬에게 맡겨서 넣는게 맞지 싶다"
- **한 것(12-21 정리본, 손으로)**: 볼트 몫(daily/·10_NOTE/수업 새 노트·흡수 후보)은 `util-worker-foreman` 으로 옵시디언 그룹 184 에 새 대화(정리본 첨부, 새 파일만·기존 노트 안 고침·흡수는 승인 후보로) → 184 가 T95 로 끝냄(볼트 커밋 e4afa90). 볼트 밖 몫은 `plan` 결과의 `notion-*`·`idea` 만 이 PC 에서 넣음(Notion 업무일지 1행, ideas.json 1). 정리본은 `inbox/done` 으로.
- **교사 결정(12-22)**: 이 방식으로 굳힘. Notion 은 "올해까지는 노션 업무일지에 넣자" — 노션은 점차 안 씀.
- **해결**: `intake.route(md)` — `apply(skip={'vault'})`(볼트·daily 안 씀, 시트·Notion·아이디어만) → `handoff_vault`: `foreman.py pick 하루 기록 daily 볼트 --group 옵시디언` 의 '추천: N' → `drafts N --new --text-file handoff/<날짜>.txt --file <md> --approve` → `send N`('✉' 가 나와야 맡김). 못 맡기면 `apply` 로 볼트에 직접. 정리본은 `inbox/done`. `apply` 에 `NOTION_UNTIL = 2026-12-31`(그 뒤 Notion 갈래는 실패 아닌 'daily 에만'). `python intake.py route` 명령, `personal-knowledge-inbox` 하루기록 녹음이 자동으로 부름(`DAILY_ROUTE=0` 이면 안 부름). 시험 4개(test_route_*·test_notion_only_until_cutoff·test_handoff_vault_calls_foreman).
- 덤: 지식 모으기 시험에서 `intake.load_env` 가 실제 .env 를 올려 다른 시험에 `AUDIO_DIR` 이 새던 것 막음(시험 쪽 고침).
- → 노하우: SKILL.md ## 고칠 때

### ISSUE-008: 일정 시트에 못 넣었는데 daily '보낸 곳'에는 '새 행'으로 남음 (2026-12-13)
- **상태**: 🟢 해결 (2026-12-13, S8) — 가짜 시트로 재현·시험. 실제 시트에서 일어난 것을 본 것은 아님.
- **증상**: 시트 쓰기(`append`)가 실패하거나, 할 일 하나의 날짜가 없는 날(11월 31일)이면 시트에는 아무것도 안 들어가는데 화면과 daily 에 앞 항목이 '새 행'으로 남음. 다시 apply 해 들어가도 daily 는 '이미 넣은 기록'이라 그대로.
- **원인**: `apply` 가 `append` 전에 '새 행'을 적음. 날짜 하나의 오류가 일정 묶음 전체를 멈춤.
- **해결**: 실제로 넣은 뒤에만 '새 행'. 없는 날짜는 그 항목만 실패로 두고(`plan` 표에 '⚠ 없는 날짜') 나머지는 넣음. 같은 입력을 다시 apply 하면 빠졌던 줄만 '보낸 곳'에 더함. md 의 날짜를 고쳐 다시 apply 하면 입력이 달라진 것이라 '추가 기록'으로 덧붙음(전과 같음).
- → 노하우: 없음
- **관련 파일**: `intake.py`(`apply`·`write_daily`·`real_date`), `tests/test_intake.py`.

### ISSUE-001: Notion 업무일지·일기·습관기록 DB에 쓰기 (2026-11-27)
- **상태**: 🟢 해결 (2026-11-28) — 교사가 `book manage` 연결을 공유, `Notion.add_work`·`add_diary`·`add_habit` 붙임(가짜 API 시험). 실제 첫 넣기 결과는 ISSUE-002 에서 확인
- **증상**: 지금 중앙 .env 의 Notion 연결(`NOTION_TOKEN`)은 독서 DB·도서 신청 DB만, `NOTION_API_KEY` 는 수업실행·진도·학생 기록 DB만 보인다. 업무일지·일기·습관기록은 어느 쪽에도 공유돼 있지 않다.
- **필요한 것**: 교사가 Notion 에서 그 DB 페이지 → ··· → 연결 → **`book manage`**(`NOTION_TOKEN` 의 연결 이름) 추가. 확인은 `python intake.py notion`(2026-11-28 추가). 그 뒤 속성을 읽어 갈래별 쓰기를 붙인다.
- **함께 볼 것**: 수업 조각을 Notion 수업실행 `메모`(그날·과목 행)에 덧붙이기 — 기존 행을 고치는 일이라 표로 확인받는 방식으로. 진도는 이제 Supabase(teacherlesson-schedule)가 원본이라 수업실행이 아직 쓰이는지 먼저 확인.
