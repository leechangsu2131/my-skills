# util-notebooklm 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-006: 계정·제목을 확인하며 NotebookLM 에 소스 더하기 (2026-12-30)
- **상태**: 🔵 진행 중 (올리기·지우기·묻기 모두 실제로 됨. 인용 원문 미리보기 읽기는 남음)
- **증상**: 기존 `_find_target` 이 카드 전체 글과 제목을 견줘 홈 카드(`KB 리서치 2026-12`)를 못 찾았고, 못 찾으면 `--create` 없이 새 노트북을 만들었다. 파일 올리기가 실제 된 방식과 달랐고 `--check` 에 소스 4개가 고정되어 있었다.
- **해결/조치**: ① 홈 카드의 제목 칸(`.project-button-title`·`aria-labelledby` `-title`)만 견주고, 같은 제목이 둘 이상이거나 `--create` 없이 못 찾으면 홈 제목 목록을 알리며 멈추게 수정. ② `Page.setInterceptFileChooserDialog` + 백그라운드 탭 `Page.captureScreenshot`·0.5초 대기·좌표 재조회 + CDP 클릭(`Input.dispatchMouseEvent`) + `DOM.setFileInputFiles` 로 교체. ③ `--check` 는 `--expect-sources N`(없으면 개수만 알림)으로 변경. ④ 백그라운드 탭 제목 입력도 CDP 직접 입력(`captureScreenshot` 후 좌표 재조회·클릭·`insertText`·`Enter`)으로 변경하고, 실패 시 실제 `title`/`docTitle` 을 오류에 남기도록 보강. ⑤ `KNOWHOW.md` 의 반대로 적힌 줄과 `SKILL.md` 를 실제 동작대로 수정.
- **시험**: 단위 시험 8개 통과. 실제 시험(개인 계정, `notebook.google.com`, 포트 `9225`): ① `KB 리서치 2026-12` `--check --expect-sources 4` 통과(소스 4개, 공유 제한됨, 미변경). ② 새 노트북 `공개 보고서 2026-12`(`05b98204-5b7b-4868-bc93-303128d7f867`)에 `자본시장연구원.md`·`KDI.md` 차례로 업로드됨(홈 1개뿐, 소스 2개, 제목·공유 `제한됨` 유지, `--check --expect-sources 2` 통과). 다만 **두 업로드 모두 소스 읽힘 직후 `_ensure_title_after_upload` 안 `_set_title` 에서 멈춤**이 났고, 다시 열어 보니 서버 제목·`document.title` 은 `공개 보고서 2026-12` 로 유지돼 있었다(원인은 아직 미확인 — 실패 시 `title`/`docTitle` 을 찍도록 보강함). ③ `KDI.md` 재실행은 `같은 이름의 소스가 이미 있습니다: KDI.md` 로 멈춤. 사진: `공개보고서/노트북/01_home.png`·`02_sources.png`·`03_share.png`.
- **덧붙임(총괄)**: 올린 직후 제목 확인에서 잘못 멈추던 것은, 멈추기 전에 새로 읽어 맞으면 성공으로 치게 고침. 2026-12-30 실제로 파일 둘을 더해 `올림 완료`까지 확인. 답의 숫자는 맞아도 날짜는 틀릴 수 있어(넷 중 둘) 옮길 때 원문과 맞춘다.
- **관련 파일**: `nb_upload.py`, `test_nb_upload.py`, `KNOWHOW.md`, `SKILL.md`
- **총괄 검토 정정(2027-01-01)**: 앞 기록의 “교체 후 새 소스” 판정은 소스 개수가 1개인 것만 확인한 결과다. 본문은 대조하지 않았다.
- **이번 작업(2027-01-01)**: 앞 시도는 중앙 `.env`에 `UTIL_NOTEBOOKLM__ACCOUNT` 설정 한 줄이 없어 `upload`에서 멈췄다. 설정 뒤 `load_env()`가 이 값을 `ACCOUNT`로 펼치는 것을 실제 공통 로더와 가짜 `.env`로 시험했다. 업로더는 양쪽 이름을 읽고, 설정이 없으면 필요한 키 이름과 중앙 `.env` 위치를 안내한다. 지정 노트북 `--check`는 종료 0, 소스 1개, 공유 `제한됨`. 실제 카드의 `data-source-id`·`id`는 모두 비었다. 제목 클릭은 카드 선택만 하고 본문 미리보기는 열지 않았다. 파일 끝이 옛것인지 새것인지 확인하지 못해 `--replace`와 후속 업로드는 실행하지 않았다. 같은 이름이 둘 이상이면 반복 실행도 멈춰 보존하지만 ID 없는 중복 상태의 복구 경로는 아직 없다.
- **시험**: `test_nb_upload.py` 17 passed, 2 subtests passed. 전체 지정 pytest 209 passed, 5 subtests passed (35.08초). `build_catalog.py --check` 종료 코드 0, 기존 경고가 남았다.
- → 노하우: KNOWHOW.md §1

- **질의 답 대본 대조 보완(2027-01-01)**: 저장 답 10개를 읽기 전용으로 재채점했다. 묶음 md가 있으면 원본 자막 파일이 없어도 대조하고, 길잡이 URL 대신 `- 대본:`이 있는 실제 영상 섹션을 고른다. 번호가 붙은 답 항목·괄호 속 영상 제목·소제목 및 여러 답 시각을 함께 판정한다. 질문 JSON은 `이름`·`물음` 목록으로 일반화하고 대기 한도를 10분으로 늘렸다. 결과는 개인 데이터 `채점\견주기-다시\`에 기록했다.
- **최종 시험(2027-01-01)**: 지정 pytest 234 passed, 3 subtests passed (33.91초). `build_catalog.py --check` 종료 0, 기존 경고만. NotebookLM·Chrome은 열지 않았다.

- **이름 기반 삭제·실제 확인(2027-01-01)**: 카드 ID 대신 정확한 소스 이름이 하나일 때만 지우도록 했다. 한글 이름이 깨진 원인은 `nb_upload.py` 하위 프로세스의 기본 cp949 출력과 상위 `notebook.py`의 UTF-8 읽기 불일치였다. stdout·stderr를 UTF-8로 맞춘 뒤 환경변수 `PYTHONUTF8`·`PYTHONIOENCODING` 없이 실제 하위 `--check`가 한글 이름을 정상 전달했다. `유튜브 AI·코딩`에서 해시 이름 소스는 다시 올리지 않고 `하드웨어·로컬 AI.md`만 삭제했으며 나머지 묶음을 완료했다. 최종 11개 소스 이름이 `올림.json`과 모두 일치하고 공유는 `제한됨`; `status` 새 묶음 0, 재실행은 `올릴 새 묶음이 없습니다.`
- **최종 시험(2027-01-01)**: `C:\Python313\python.exe -m pytest skills/personal-youtube-desk/tests skills/util-notebooklm -q` — 216 passed, 3 subtests passed (33.70초). 카탈로그 검사 종료 0, 기존 경고만.
- **2단계 구현(2027-01-01)**: `nb_ask.py` 에 계정·노트북 확인, 대화별 새 질문, 질문 재확인, 답 진행 상태 확인, 한도/오류 차단, JSON·md 저장을 추가했다. 기존 대화를 지울 코드 경로는 없고 새 대화 단추가 없으면 보존 후 멈춘다. 개인 물음 JSON을 재생목록 명령으로 10개 펼쳐 묻고, 물음마다 따옴표 인용을 대본과 비교하도록 연결했다.
- **실제 질의 결과(2027-01-01)**: 10개 모두 답을 못 받았다. 화면에 기존 대화가 있고 새 대화 단추는 읽을 수 있는 버튼 목록에 없었다. 각 질문은 처음과 오류 재시도에서 단추를 못 찾아 멈췄다. 질문을 입력·전송하지 않았으며 기존 대화·소스는 보존했다.
- **시험**: ask UI 가짜 시험과 대본 인용 대조 시험, 지정 전체 시험 및 카탈로그 결과는 최종 기록에 적는다.
- **최종 확인(2027-01-01)**: 지정 pytest 221 passed, 3 subtests passed. `build_catalog.py --check` 종료 0(기존 경고만). 실제 NotebookLM 질의 0/10; 새 대화 단추 없음으로 멈췄고 기존 대화 보존.
- **이어받아 보완(2027-01-01)**: 실제 화면 DOM에서 `textarea.query-box-input`, `.from-user-container .message-text-content`, `.to-user-message-inner-content .message-text-content`, `button.citation-marker`와 인용 aria-label `2: 소스 이름`을 확인한 모양으로 시험을 갱신했다. 답 본문은 문단·목록 줄바꿈을 보존하고 인용은 `[2]`로 표시한다. 실제 NotebookLM 탭은 브라우저 인벤토리에 나타나지 않았고 CDP 확인도 응답하지 않아 추가 물음 7·11·12 및 틀 4개는 미실행. 이미 저장한 물음 1·2·6은 재질의하지 않았다.
- **이어받아 시험(2027-01-01)**: 지정 pytest 228 passed, 3 subtests passed; 카탈로그 검사 종료 0(기존 경고만). 답 원문은 건드리지 않았다.
- → 노하우: KNOWHOW.md §1
### ISSUE-003: 실제 NotebookLM 노트북으로 찾기 질문 시험 (2026-11-22)
- **상태**: 🔵 진행 중
- **할 일**: 수업 과목 노트북을 만들어 `nb add 수업-수학 <주소>` 로 등록하고, `nb open … --q` 질문으로 원문·쪽 인용이 잘 오는지, 북마클릿 md 가 `split` 으로 잘 잘리는지 확인

## 📌 백로그

### ISSUE-004: 수업 밖 쓰임새 넓히기 (2026-11-22)
- 공문·규정집(admin-edufine 처리 흐름), 투자 보고서(personal-invest-sheet, 비공개 저장소) 등에서 "통째로 읽기 전에 find" 를 쓰도록 각 스킬 문서에 한 줄 연결
- ~~여러 PDF 를 한 번에 찾기(`find` 에 파일 여러 개)~~ → 🟢 `find <pdf> [<pdf> ...] "찾을 내용"` (2026-11-28, S8: 차례로 찾고 파일마다 따로 저장·같은 이름이어도 덮어쓰지 않음, 하나가 실패해도 계속 후 요약·종료 코드 1, 한 개일 땐 예전과 같음. 시험 `FindManyTests` 7개, 소스를 되돌리면 실패 확인. 실제 Gemini 로는 아직 안 돌려 봄 — 교사 PC 에서 PDF 2개로 확인 필요). ~~답의 `[p.N]` 을 원문과 자동 대조하는 검사~~ → 🟢 `nlm.py verify <pdf> <답.md>` (2026-11-28, S8: 인용문을 쪽 원문과 글자만 남겨 비교, 다른 쪽에 있으면 실제 쪽을 알려 줌, 지어낸 인용은 종료 코드 1. 시험 `tests/test_verify.py`. 실제 PDF·Gemini 답으로는 아직 안 돌려 봄 → 교사 PC 에서 `find` 뒤에 한 번 돌려 보기)

### ISSUE-005: Gemini 무료 한도 (2026-11-22)
- 무료 키는 `gemini-3.1-pro` 한도 0, `gemini-2.5-flash` 는 새 사용자 사용 불가 → 기본 `gemini-3.8-flash`. 모델 이름이 바뀌면 `DEFAULT_MODEL` 을 고친다.

## 🟢 해결됨

### ISSUE-002: gemini.cmd 가 여러 줄 질문을 첫 줄만 넘김 (2026-11-22)
- **상태**: 🟢 해결 (2026-11-22)
- **증상**: `find` 의 답이 "찾을 내용을 입력해 주세요" — 질문 규칙이 전달되지 않음
- **원인**: 윈도우에서 `gemini.cmd` 는 cmd.exe 를 거치며 인자를 줄바꿈에서 자름(& % 따옴표도 위험)
- **해결/조치**: `node <npm>/node_modules/@google/gemini-cli/bundle/gemini.js` 를 직접 실행(`gemini_command`)
- **관련 파일**: `nlm.py`

### ISSUE-001: Gemini CLI 가 로그인 창을 띄우거나 이 PC 확장 글이 답에 섞임 (2026-11-22)
- **상태**: 🟢 해결 (2026-11-22)
- **증상**: 전역 설정이 `oauth-personal` 이라 키를 줘도 "Opening authentication page"; bkit 확장 안내문이 답에 섞임
- **해결/조치**: 작업 폴더에만 `.gemini/settings.json`(`gemini-api-key`)을 두고 `-e none` 으로 확장을 끔. 전역 설정은 그대로
- **관련 파일**: `nlm.py` (`gemini_find`)
