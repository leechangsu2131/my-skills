# 할 일 목록 (작업자 공용)

> 규칙은 [WORKER_GUIDE.md](WORKER_GUIDE.md). 등급: **R** 저장소 브랜치·PR 가능(Codex·Claude 웹·Antigravity 등) / **P** 교사 PC 에서만(Antigravity·bizcoder·로컬 Claude Code — 지도서·Supabase·크롬 로그인을 씀). 글만 쓰는 T 등급(ChatGPT 웹)은 2026-11-26 부터 맡기지 않는다(저장소를 못 바꿔 교사 손이 더 듦).
> 상태: `열림` · `진행 중(브랜치)` · `검토 대기` · `완료`. 상태는 합친 사람이 상태 칸만 고칩니다 — 합치면 `완료`, 교사 확인이 꼭 필요한 일(돈·발송·개인정보·서버·👀 모양 고르기)만 `교사 확인 대기`(교사 결정 2026-12-18, WORKER_GUIDE 4-1 '합친 뒤'). 그 밖의 칸은 고치지 않음.
> **할 일 칸은 이름으로 시작**: `**분야 하는일** — 설명`. 예: `**수업 비서 알림장 채우기** — …` ([WORKER_GUIDE](WORKER_GUIDE.md) 2번).
> 브랜치 이름: `task/<번호>-<짧은-설명>`. 같은 번호의 원격 브랜치가 있으면 이미 누가 하는 중입니다.
> **맡기는 기준(2026-11-26)**: 양이 많고 시험으로 확인되는 일(시험·문서·번역·버그 하나 고치기)은 작업자에게. 핵심 파일을 조금 고치는 일(진도 계산·잠금·서버 경로)과 교사 판단이 필요한 일은 **P(교사 PC 의 Claude Code)** — 검토 비용이 직접 하는 비용보다 커서.
> **공용 파일 주인**: `.github/workflows/check.yml` 은 한 번에 한 작업자만(브랜치 이름에 `ci`). 다른 작업자는 고칠 내용을 자기 PR 설명에 적는다.
> **일 받기(2026-11-27)**: 작업자는 번호를 고르지 않고 `python tools/claim_task.py --next --name <이름>` — 하던 일 → 멈춘 일 이어받기(2시간·`그만둠`) → 아래 순서의 '열림' 일. [WORKER_GUIDE 2-1](WORKER_GUIDE.md).
> 고르는 순서(claim_task.py --next): K I G H J E L M N O
> 마지막 정리: 2026-11-30

## ★ 지금 집중: 수업 비서 (교사 결정 2026-11-26)

교사가 매일 쓰는 것은 **수업 비서**다. 아래 묶음이 먼저다. 체크리스트 일이 떨어지면 `--next` 가 **S8**(열린 이슈가 있는 스킬 하나 — 묶음 먼저, 그다음 열린 이슈·최근 커밋 많은 스킬)을 준다(교사 결정 2026-11-28: 수업 비서만 고치니 일이 금방 떨어짐). 교사가 바라는 기능은 그 스킬 `ISSUES.md` 에 적으면 작업자에게 간다.

| 묶음 스킬 | 왜 |
|---|---|
| `teacherlesson-assistant` (수업 비서 본체, `sites/` 차시 자료 도우미 포함) | 매일 씀 |
| `util-notebooklm` | 🌙 수업 준비가 부름(`nlm.py`) |
| `teacherlesson-guide` | 지도서를 차시로 나눔(`auto_split.py`) |
| `teacherlesson-schedule` | 옛 진도 서버 — 수업 비서가 부르는 부분만 |
| `teacherlesson-from-neis` | 시간표 변경을 수업 비서에 보여 줄 때만(T84) |
| 저장소 공용 `tools/`·`docs/` | 작업자 협업 |

- 고르는 순서: **K(수업 비서 큰 일, 체크리스트) → I(수업 비서 다음 일) → G → H → J → E → S8(열린 이슈가 있는 스킬, `python tools/claim_task.py --skills` 로 순위)** → 그 밖의 상시 일(S). `claim_task.py --next` 가 이 순서로 고른다.
- **상시 일(S)은 고를 일이 정말 없을 때만** — 2026-11-27 저녁 S1 시험·S2 검토 브랜치가 20개 넘게 쌓였다. K 일이 있으면 K 가 먼저. D 와 P 등급 일은 교사 PC 작업자(Antigravity 등)만.
- 잡은 일(스킬) 밖에서 문제를 보면 고치지 말고 그 스킬 `ISSUES.md` 에 한 줄만 적는다(그러면 나중에 S8 로 누군가 고침). 묶음 밖 TASKS '열림' 일은 여전히 `보류`.

## ★ 큰 프로젝트 — Codex·Antigravity (교사 결정 2026-11-26)

Codex·Antigravity 는 토큰이 넉넉하고 교사와 길게 이야기하며 일한다 → 작은 T 번호 대신 **큰 개선 프로젝트**를 통째로 맡는다.
작은 T 번호 일은 Claude 웹 작업자 몫. 프로젝트가 흡수한 T 번호는 상태가 `프로젝트 P<n>` 이라 다른 작업자가 잡지 못한다(`claim_task.py` 가 막음).
일하는 법·합치는 법: [WORKER_GUIDE.md 2-2](WORKER_GUIDE.md). 막히면 교사 PC 의 Claude Code 가 돕는다.

| 프로젝트 | 맡은 이 | 목표 | 흡수한 일 | 주로 고치는 파일(이 프로젝트 영역) | 상태 |
|---|---|---|---|---|---|
| P1 | 로컬 IDE — Antigravity (ag-1) | 교실 도구·학생 명단: 타이머·발표자 뽑기·소음 측정, 명단에서 🙋 학생 고르기, 주간 정리 이름 가리기, **학생별 기록 모아보기(🙋 관찰·결석·상담 — 데이터 폴더에만, ISSUE-052 ⑥ 2026-11-28 추가)** | T70, T89 (+ T53 점검표) | 새 `web/tools.js`·`tests/test_tools.js`, 명단 읽기, `weekly_report.py` | 진행 중 — 교실 도구·점검표 합침(2026-11-26), 남은 것: 명단에서 🙋 이름 고르기·주간 정리 이름 가리기 |
| P2 | 로컬 IDE — Codex (교사와 함께) | 휴대폰(전화)에서 쓰는 기능·화면 개선 | — | 화면 배치·스타일(가능하면 새 `web/*.css`·`web/*.js`) | 진행 중 — 1차(휴대폰 화면 `web/mobile.css`) 합침 2026-11-26 |
| P3 | (비어 있음) | 차시 자료 바로 열기 완성: 이름 맞추기, 미술·사회 도우미 | T82, T87, T88 | `sites/` | 열림 |
| P4 | (비어 있음) | 진도 안정화: 따라잡기 뒤 뒤 차시 밀기, 쓰기 잠금, 2026-11-26 Codex 가 넣은 **교시 과목 바꾸기**(`supabase_schedule.replace_subject_period`) 가짜 시험 — 지금 시험 없음 | T79, T77 | `supabase_schedule.py`, `teacherlesson-schedule/server.py` | 열림 |
| P5 | (비어 있음) | 녹음·받아쓰기: 조각 재전송, 받아쓰기·수업 분석 연결, **🎤 음성 메모를 내 PC 받아쓰기로(구글 서버 안 거치게, ISSUE-053 ③ 2026-11-28 추가)** | T71(진행 중 브랜치 이어받기), T73 | `transcribe.py`, 녹음 부분 | 열림 — T71·T73 끝. 다음: 클로바노트 txt 를 받아 진도·지도서와 맞춘 수업 분석(교사 PC 의 OneDrive 수업분석 폴더에 임시 도구 있음) |

- **로컬 IDE(Codex·Antigravity)는 교사 PC 의 원래 `my-skills` 폴더에서 한 번에 하나**(교대). 받고 올리기는 `python tools/sync_work.py start/save/end`([WORKER_GUIDE 2-2](WORKER_GUIDE.md)). 클라우드 Codex·Claude 웹은 GitHub 에서 따로 일하므로 함께 돌아도 됨.
- **`web/index.html`·`assistant_server.py` 는 P1·P2 가 같이 건드린다** → 새 기능은 새 파일로, 큰 파일에는 불러오는 몇 줄만. 먼저 합쳐진 쪽 뒤에 다른 쪽이 바로 main 을 받아 맞춘다.

## K. 수업 비서 큰 일 — 체크리스트 (2026-11-27 채움, 할 수 있는 데까지 · 이어받기)

> 한 작업자가 끝까지 못 해도 된다. 체크리스트 한 칸 끝날 때마다 커밋·푸시·일지 `진행 — ①② 끝 / 다음: ③`. 토큰이 끊기면 다음 작업자가 `--next` 로 같은 브랜치를 이어받아 남은 칸부터 한다.
> 쓸 만한 중간(시험 통과)이면 일지 `합칠 준비` → PR 하고 계속. 전부 끝나면 `PR 올림`. `web/index.html`·`assistant_server.py` 는 P2(Codex)와 같이 쓰므로 **불러오는 몇 줄만**, 새 기능은 새 파일로.

| 번호 | 할 일(체크리스트) | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T98 | **지난 미완료 차시 알리기·가져오기**(teacherlesson-assistant ISSUE-043 — 어제 `planned` 로 남은 차시가 오늘 화면에서 사라짐). ① `supabase_schedule.py` 에 오늘 앞 날짜의 미완료(`planned`) 슬롯을 읽는 함수(읽기만, 가짜 클라이언트 시험) ② `assistant_server.py` `state()` 응답에 `overdue` 목록(과목·차시·원래 날짜·교시) ③ 화면: 오늘 교시 위에 "지난 미완료 N개" 알림 — 새 파일 `web/overdue.js`, 차시마다 [이 교시로 가져오기] 는 기존 `과목·차시 바꾸기`(`replace_subject_period`) 확인 창을 그대로 부름. **자동으로 DB 를 바꾸지 않음** ④ `tests/test_issue_repros.py` ISSUE-043 xfail 지우고 통과 ⑤ ISSUE-043 갱신 | `supabase_schedule.py`, `assistant_server.py`(`state` 몇 줄), 새 `web/overdue.js`, `web/index.html`(불러오기 몇 줄), 시험 | ①~⑤, 전체 시험 통과 | R · 완료 |
| T99 | **클로바노트용 MP3 내보내기**(ISSUE-039, 설계 [docs/plans/clova-export.md](../skills/teacherlesson-assistant/docs/plans/clova-export.md) 그대로). ① 새 `audio_export.py` — ffmpeg 찾기(없으면 설치 안내 문장)·변환 명령 만들기(MP3 64kbps 모노)·결과 파일 이름을 순수 함수로 ② `GET /api/recording-export/<날짜>/<파일>` — 원본은 그대로 두고 변환본을 데이터 폴더에 만들어 내려줌, 이미 있으면 재사용 ③ 녹음 목록에 `🎧 클로바노트용` 단추(새 `web/recording_export.js`) ④ 가짜 ffmpeg(subprocess mock) 시험: 없음·실패·성공·재사용·경로 탈출(`..`) 막기 ⑤ ISSUE-039 에 교사 PC 확인할 것(실제 50분 녹음 변환 시간·크기) | 새 `audio_export.py`·`web/recording_export.js`, `assistant_server.py`(경로 몇 줄), 시험 | ①~⑤, 전체 시험 통과 | R · 완료(2026-11-27 합침 — 교사 PC 에서 실제 녹음 변환 확인 남음, ISSUE-039) |
| T100 | **진도 서버 쓰기 경로 오류를 JSON 으로**(teacherlesson-schedule ISSUE-005 — `/api/catch-up` 밖의 쓰기 경로 6개가 `ScheduleError` 를 500 HTML 로 냄 → 수업 비서가 "알 수 없는 오류"). ① `tests/test_server_write_routes_schedule_error.py` 의 xfail 을 하나씩 통과시키기(오류 바꾸는 곳을 함수 하나로) ② 수업 비서 쪽이 그 JSON 오류 문장을 화면에 그대로 보여 주는지 확인(안 보이면 `assistant_server.py` 의 전달 부분만) ③ ISSUE-005 🟢. 잠금(T77)은 하지 않음 | `skills/teacherlesson-schedule/server.py`, 그 시험, (필요하면) `assistant_server.py` 전달 몇 줄 | xfail 0, 전체 시험 통과 | R · 완료(2026-11-27 합침) |
| T101 | **수업 흐름 점검 도구**(T40 의 도구 부분 — 🌙 준비가 만든 `flows/*.json` 이 이상한지 기계로 먼저 봄). ① 새 `flow_check.py` 순수 함수: 단계 분 합계 ≠ 40(±5)·빈 단계·음수/0분·같은 단계명 반복·옛 `do/say/tip` 과 새 단계별 안내(ISSUE-041) 섞임·차시 목표 없음 ② 지도서 구간 글(`notebooklm/<과목>/<단원>.md`)을 주면 흐름 낱말 중 구간에 없는 비율(다른 차시 내용 섞임 의심) ③ 명령줄: `python flow_check.py <flows 폴더> [--guide <md>]` → 표로 출력, 파일은 고치지 않음 ④ 가짜 흐름 10개 이상 시험 ⑤ SKILL.md 에 사용법 두 줄 | 새 `flow_check.py`, `tests/test_flow_check.py`, `SKILL.md` | ①~⑤ — 교사 PC 실제 실행은 T103 | R · 완료 |
| T104 | **빈 차시 번호 채워 보이기**(teacherlesson-assistant ISSUE-051 — 두 시간짜리 차시는 Supabase `lesson_number` 가 비어 화면에 '차시'만). ① `supabase_schedule.py` 에 순수 함수: 같은 과목·단원 차시를 `sort_order` 로 줄 세워 빈 번호를 순서로 채움(있는 번호와 어긋나면 있는 번호를 믿고 그 뒤부터 다시 셈), 같은 제목이 이어지면 `3~4` 범위와 '몇 번째 시간' ② `day_schedule`·`upcoming` 이 그 함수를 씀 — 단원 차시 목록은 한 번 읽어 재사용(요청 수 늘리지 않게) ③ 화면에 `3~4차시 (1/2)` 처럼 ④ 가짜 시험: 국어 4단원 모양(1,2,빈×4,7,빈×6,14) → 3~6·8~13 ⑤ **DB 는 고치지 않음** | `supabase_schedule.py`, `web/index.html`(표시 몇 줄), 시험 | ①~⑤, 전체 시험 통과 | R · 완료 |
| T105 | **교실 크롬 새 창 표시** — **교실 PC 새 Chrome 창 전면 표시 고치기**(ISSUE-002·042, T102 재현): NotebookLM·수업 사이트 요청은 성공 안내가 나와도 새 창이 창 목록·전면에 안 보임. ① 공용 Chrome 프로필로 실제 새 창이 생기는지 확인 ② `wait_for_new_window`가 못 찾는 원인 기록 ③ 필요하면 `debug_port` CDP `Page.bringToFront` 연결 ④ 모니터 1대면 남는 영역, 2대면 오른쪽 모니터 배치 실제 확인 ⑤ 가짜 user32·CDP 시험 | `assistant_server.py`, `test_assistant_server.py`, ISSUE-002·042 | NotebookLM·사이트 창이 실제로 보이고 배치됨, 시험 통과 | P · 열림 |
| T102 | **교실 PC 확인 묶음**(ISSUES 에 '교실 PC 확인 대기'로 쌓인 것 한 번에): ISSUE-042(☀ 오늘 준비·🌙 내일 준비·📞 검색·오른쪽 모니터), ISSUE-046(옛 사회 기록 분리 알림), ISSUE-048(녹음 목록·재생·내려받기), ISSUE-049(바로가기 실행 때 `py` 없음 오류), ISSUE-002(NotebookLM 새 창). 하나씩 실제로 눌러 보고 ISSUES 를 🟢 또는 '남은 것 — 무엇'으로. **진도·DB 는 바꾸지 않음**(보기만), 고칠 것이 나오면 K 에 새 일로 적어 PR 설명에 | ISSUES.md(상태만) | 다섯 개 모두 🟢 또는 남은 것 적힘 | P · 완료 |
| T103 | **수업 준비 미리 점검** — **다음 주 수업 미리 준비 + 점검**(T43·T40 실행 부분): 다음 주 날마다 `prepare_lessons.py --date` → 실패 차시 목록 → T101 `flow_check.py` 로 만든 흐름 점검 → `데이터 폴더/reports/flow_check_<날짜>.md`(저장소 밖). 흐름은 고치지 않고, 반복되는 실패 원인을 ISSUES 에 | (코드 안 고침) ISSUES.md | 보고 파일 + 실패 원인 ISSUES 기록 | P · 열림 |
| T106 | **💬 학생 대응 멘트 도우미**(ISSUE-052 ①, 참고: 쌤동네 '학생 대응 멘트 도우미'). 수업 중 아이가 한 말·행동 단추를 누르면 교육적으로 맞는 대답 2~3개를 띄운다. **AI 호출 없이** 문장 파일만(토큰 0 원칙). ① 새 `web/ment.json` — 상황 12개 이상(떠들기·"못 해요" 포기·거부·다툼·남 탓·고자질·자리 이탈·장난·울음·무시하기·늦게 옴·과제 안 함), 상황마다 대답 2~3개 + 바탕 원리 한 줄(나-전달법, 감정 읽기, 선택권 주기, 성장 마인드셋, 행동과 사람 나누기 등) ② 새 `web/ment.js` — 오른쪽 작은 칸 또는 접는 칸, 상황 단추 → 대답 크게, 📋 복사 ③ '이번 주 집중 하나' — 교사가 고친 행동 하나를 골라 두면 칸 맨 위에 늘 보임(localStorage) ④ 교사가 자기 대답을 덧붙이면 데이터 폴더 `ment_custom.json` 에(저장소 아님) ⑤ 누른 횟수만 날짜·상황별로 세서 주간 정리에 `상황별 몇 번`(이름 없음) ⑥ 시험: json 모양 검사·custom 합치기 | 새 `web/ment.json`·`web/ment.js`, `assistant_server.py`(custom 읽기·쓰기 경로 몇 줄), `web/index.html`(불러오기 몇 줄), 시험 | ①~⑥, 전체 시험 통과 — **문장 내용은 교사 검토**(PR 설명에 표로) — 검토 🔴(접은 멘트 칸이 🎯 수업 진행 '다음 단계' 단추를 가림, [docs/reviews/task-T106-work.md](reviews/task-T106-work.md)): 이어받는 사람은 `task/T106-work` 에서 고치고 main 받기(충돌은 양쪽 줄 남기기) | R · 완료 |
| T107 | **📅 오늘·이번 주 일정과 할 일 칸**(ISSUE-052 ②, 참고: 굿데이티처 캘린더·D-day·AI 알림·할 일). 일정DB 시트(`school-todo-kakao`, 카톡 아침 알림과 같은 시트)를 **읽어** 수업 비서 위쪽에 보여 준다. ① 새 `schedule_panel.py` 순수 함수: 일정DB 행 → 오늘 행사(학교·출장·공지), 이번 주 남은 일정, 기한 있는 할 일(구분 `개인`, ✔ 없는 것) `D-n` — 규칙은 `schooltodo/message.py` 와 같게(가능하면 그 함수를 불러 씀) ② `GET /api/agenda` — 시트는 `schooltodo.db.SheetsDb.from_env()` 로 읽고 10분 캐시, 실패하면 빈 목록과 이유 ③ 새 `web/agenda.js` — 위쪽 한 줄 요약("오늘 출장 1 · 할 일 D-1 2"), 누르면 펼침 ④ ➕ 빠른 할 일: 입력하면 시트의 '빠른입력' 탭에 한 줄(다음 sync 가 일정DB 로 옮김, `schooltodo/inbox.py` 규칙) — **확인 창 뒤에만 씀** ⑤ 쉬는 시간(교시 사이)에 다음 교시 과목 + 오늘 남은 할 일 수를 '지금 할 일' 카드 아래 한 줄로 ⑥ 가짜 시트 시험 | 새 `schedule_panel.py`·`web/agenda.js`, `assistant_server.py`(경로 몇 줄), `web/index.html`(불러오기 몇 줄), 시험 | ①~⑥, 전체 시험 통과 — 실제 시트 읽기는 교사 PC 에서 | R · 완료 |
| T108 | **✅ 제출 확인표**(ISSUE-052 ③, 참고: 굿데이티처 제출 확인표). 동의서·신청서·과제를 누가 냈는지 번호 칸을 눌러 체크. ① 새 `submissions.py` — 데이터 폴더 `submissions/<제목>.json`(번호→낸 날짜), 만들기·체크·안 낸 번호 목록 순수 함수 ② `GET/POST /api/submissions` ③ 새 `web/submissions.js` — 번호 칸 표(반 인원은 config, 이름은 데이터 폴더 명단 파일이 있으면 그 PC 화면에만), 안 낸 번호 복사 단추(알림장용) ④ 저장소·서버 밖으로 보내지 않음, 화면 출력·로그에 이름 없음 ⑤ 가짜 명단 시험 | 새 `submissions.py`·`web/submissions.js`, `assistant_server.py`(경로 몇 줄), 시험 | ①~⑤, 전체 시험 통과 | R · 완료 |
| T109 | **🍱 급식·날씨 작은 칸**(ISSUE-052 ④, 참고: 굿데이티처). ① 새 `school_info.py` — 급식: NEIS 교육정보 개방 포털 급식 API(중앙 `.env` 공용 키 `NEIS_SCHOOL_CODE`·`NEIS_OFFICE_CODE`·`NEIS_API_KEY` — 교사가 넣었고 급식 조회 됨, 2026-11-28), 날씨: 키 없는 open-meteo(좌표는 `.env`) — 하루 한 번 캐시 ② `GET /api/school-info` ③ 새 `web/school_info.js` — 위쪽 오른쪽에 "🍱 오늘 메뉴 · ☀ 12°" 한 줄, 알레르기 번호는 지움 ④ 인터넷이 없으면 조용히 숨김 ⑤ 가짜 응답 시험 | 새 `school_info.py`·`web/school_info.js`, `assistant_server.py`(경로 몇 줄), 시험 | ①~⑤, 전체 시험 통과 — 실제 조회는 교사 PC(키 있음) — 검토 🔴(중앙 `.env` 공용 이름·좌표를 못 읽어 날씨가 안 나옴, [docs/reviews/task-T109-school-info.md](reviews/task-T109-school-info.md)): 이어받는 사람은 `task/T109-school-info` 에서 고치고 main 받기(충돌은 양쪽 줄 남기기) | R · 완료 |
| T110 | **🌙 어두운 화면·칸 접기·숨기기**(ISSUE-052 ⑤, 참고: 굿데이티처 꾸미기). ① 새 `web/theme.css`·`web/layout.js` — 밝은/어두운 화면 단추, 칸(지금 할 일·사이트 목록·메모·새로 생기는 일정·멘트 칸)마다 접기·숨기기, 설정은 localStorage ② 수업 진행(🎯) 화면은 그대로 크게 ③ P2(휴대폰 화면 `mobile.css`)와 겹치지 않게 — 먼저 main 을 받고 `mobile.css` 규칙을 덮지 않는지 확인 | 새 `web/theme.css`·`web/layout.js`, `web/index.html`(불러오기 몇 줄) | 두 화면·접기·숨기기가 새로 고쳐도 유지, JS 시험 통과 | R · 완료 |
| T111 | **받아쓰기 고쳐 쓰기 사전**(ISSUE-053 ①, 참고: RamBot '자주 쓰는 말·고쳐 쓰기'). ① 데이터 폴더 `stt_words.json` — `자주 쓰는 말`(목록)·`고쳐 쓰기`(틀린 말→맞는 말). 학생 이름이 들어가므로 저장소에 넣지 않음, 저장소에는 `stt_words.example.json`(가짜 낱말) ② `transcribe.py` — faster-whisper 에 자주 쓰는 말을 힌트로(`initial_prompt`/`hotwords`, 길이 제한 지킴), 받아쓴 뒤 고쳐 쓰기 적용(낱말 경계만, 긴 것부터) ③ 수업 비서 화면 설정에 사전 고치는 칸(없으면 파일 직접) ④ 시험: 바꾸기 순서·겹침·경계, 힌트 길이 자르기 | `transcribe.py`, 새 `stt_words.example.json`, 시험 | ①~④, 전체 시험 통과 | R · 완료 |
| T112 | **수업 중 말로 명령**(ISSUE-053 ②, 참고: RamBot 명령 모드). 🎯 수업 진행 화면에서만, 단추로 켜고 끄며 **기본은 꺼짐**. ① 새 `web/voice_cmd.js` — 정해진 말만: "다음 단계"·"이전 단계"·"타이머 N분"·"좋았음"·"고칠점"·"별표"·"녹음 시작/멈춰"(비슷하게 들려도 알아듣게 낱말 표), 그 밖의 말은 버리고 글로 남기지 않음 ② 듣는 중 표시 색(명령 파랑), 알아들으면 말풍선 "다음 단계로!" ③ 브라우저 음성 인식은 소리가 구글로 간다는 안내를 켤 때 한 번 ④ 명령 해석은 순수 함수로 JS 시험 | 새 `web/voice_cmd.js`, `web/index.html`(불러오기 몇 줄), 시험 | ①~④, JS 시험 통과 | R · 완료 |
| T113 | **받아쓰기 사전 칸 다듬기**(teacherlesson-assistant, PR #192 검토 🟡 — [docs/reviews/task-PR192-195-stt-words-ui-check-setup.md](reviews/task-PR192-195-stt-words-ui-check-setup.md)). ① `🎙 받아쓰기 사전` 칸을 접었다 펴면 저장 안 한 글이 서버 값으로 덮여 사라짐 → 처음 한 번만 채우거나, 저장한 값이 바뀌었을 때만 채우기 ② `틀린 말 →`(오른쪽 비움)은 '지우기'로 저장됨 → 칸 안내 글에 "오른쪽을 비우면 그 말을 지워요" 한 줄 ③ README 의 `stt_words.json` 줄에서 "화면 편집 칸은 아직 없고" 문구 고치기(이제 칸 있음) | `web/stt_words.js`, `web/index.html`(안내 글 한 줄), `README.md` 한 줄, `tests/test_stt_words_ui.js` | ①~③, 펼침·접힘 시험 하나 추가, 전체 시험 통과 | R · 완료 |
| T114 | **일정 칸 서비스 계정 값을 서버 환경 변수에 남기지 않기**(teacherlesson-assistant, T107 검토 🟡 — [docs/reviews/task-T107-schedule-panel.md](reviews/task-T107-schedule-panel.md)). `schedule_panel.py` `sheet_settings`(옛 검토 글에는 `apply_settings`) 가 `GOOGLE_SERVICE_ACCOUNT_JSON` 등을 `os.environ` 에 올려, 서버가 띄우는 ffmpeg·Chrome 이 물려받음 → 먼저 `SheetsDb` 가 값을 직접 받을 수 있는지 보고, 되면 직접 넘기기, 안 되면 시트를 여는 동안만 넣고 바로 지우기. 다른 스킬(school-todo-kakao) 파일은 고치지 않음 | `schedule_panel.py`, `tests/test_schedule_panel.py` | 시트를 연 뒤 `os.environ` 에 그 값이 남지 않는다는 시험, 전체 시험 통과 | R · 완료 |
| T115 | **말로 명령·제출 확인표 작은 안전장치**(teacherlesson-assistant, PR #190·T108 검토 🟡 — [docs/reviews/task-PR190-voice-cmd.md](reviews/task-PR190-voice-cmd.md), [docs/reviews/task-T108-submissions-check.md](reviews/task-T108-submissions-check.md)). ① 말로 명령 "타이머 N분" 에 상한 60분(넘으면 무시하고 안내) ② 제출 확인표 `slug()` 가 윈도우 예약 이름(`con`·`nul`·`prn`·`aux`·`com1`~`lpt9`)을 거르기 ③ 제목 60자 제한·두 번째 저장(같은 파일 덮어쓰기, `os.replace`) 시험 ④ 점검표(checklist-manual)에 "명단 있는 PC 를 교실 큰 화면에 띄우면 이름이 보임" 한 줄 | `web/voice_cmd.js`, `submissions.py`, `tests/test_voice_cmd.js`, `tests/test_submissions.py`, `docs/checklist-manual.md` | ①~④, 전체 시험 통과 | R · 완료 |
| T116 | **하루 녹음 나누기 표**(teacherlesson-assistant ISSUE-055 ②, 교사 결정 2026-11-28 그대로 — 종소리는 안 씀, 시간표·수업 비서 기록만). 녹음 파일은 만들거나 자르지 않고 **어디서 자를지 표만**. ① 새 `day_split.py` 순수 함수: 입력 = 녹음 조각 목록(파일 이름·시작 시각·길이), config `periods`(교시 시작·끝), 그날 세션 메모의 '수업 시작'·'수업 마침' 시각 → 구간 목록 `[{종류: 수업 전·교시N·쉬는 시간·점심·방과 후, 시작, 끝, 근거: 기록|추정, 걸친 조각과 조각 안 초}]` ② 기록이 있는 교시는 기록이 먼저, 없으면 시간표 시각으로 '추정' ③ 행사·단축 수업 날: 데이터 폴더 `day_split/<날짜>.fix.json` 에 그날 교시 시각을 적으면 시간표 대신 씀 ④ `python day_split.py --date YYYY-MM-DD` → 데이터 폴더 `day_split/<날짜>.json`·`.md`(저장소 밖) ⑤ 시험: 두 조각에 걸친 교시, 기록 없는 교시, 시간표보다 늦게 끝난 수업, 녹음이 빈 시간, 고침 파일 | 새 `day_split.py`, `tests/test_day_split.py` | ①~⑤, 전체 시험 통과 | R · 완료 |
| T117 | **하루 녹음 상주 프로그램**(teacherlesson-assistant ISSUE-055 ①, 교사 결정: 교실 PC 마이크·다 녹음·파일은 PC 에만). 브라우저 탭 녹음은 탭을 닫거나 PC 가 잠들면 끊겨서 따로 둔다. ① 새 `day_recorder.py` — ffmpeg(`audio_export.py` 의 ffmpeg 찾기 재사용)로 마이크를 받아 30분 조각(64 kbps 모노)을 데이터 폴더 `day_audio/<날짜>/<시작 HHMMSS>.<확장자>` 에. 명령 만들기·조각 이름 ↔ 시작 시각·마이크 고르기(`ffmpeg -list_devices` dshow 출력 해석)는 순수 함수 ② `start`·`stop`·`status`(pid 파일로 두 번 켜지지 않게), 자정이 지나면 날짜 폴더 바꿈 ③ ffmpeg 가 끊기면 다시 켬(횟수 제한·로그) ④ README 에 켜는 법 한 줄, 점검표(checklist-manual)에 교사 PC 확인 줄 ⑤ 시험: 명령·이름·dshow 출력은 가짜 문자열, subprocess 는 mock | 새 `day_recorder.py`, `tests/test_day_recorder.py`, `README.md` 한 줄, `docs/checklist-manual.md` | ①~⑤, 전체 시험 통과 — 실제 마이크 녹음은 교사 PC 확인 | R · 완료 |
| T118 | **쉬는 시간 녹음 지울 후보(7일)**(teacherlesson-assistant ISSUE-055 ③, **T116 이 합쳐진 뒤** — T116 표를 씀). ① 새 `day_cleanup.py`: T116 표의 쉬는 시간·점심 구간 목록 → 7일 넘은 것 = 지울 후보(데이터 폴더 `day_split/keep.json` 의 보관 표시는 뺌). 받아쓴 글이 있으면 첫 줄을 요약으로 ② **스스로 지우지 않음** — `--delete` 를 줄 때만, 지울 목록을 먼저 보여 줌. 조각이 수업 구간과 같은 파일에 걸쳐 있으면 파일은 지우지 않고 그 구간만 '지움' 표시 ③ 화면: 접는 칸 `🗑 지울 녹음 후보`(새 `web/day_cleanup.js` — 목록·보관 단추·지우기 확인창), `assistant_server.py` 경로 몇 줄, `web/index.html` 불러오기 한 줄 ④ 시험 | 새 `day_cleanup.py`·`web/day_cleanup.js`, `assistant_server.py`·`web/index.html` 몇 줄, 시험 | ①~④, 전체 시험 통과 | R · 완료 — 2026-11-29 합침(PR #243, 후보 목록·보관·확인 뒤 지우기·화면). 교사 PC 확인은 docs/TEACHER_TODO.md |
| T119 | **방과 후 녹음 → 하루 기록 inbox**(teacherlesson-assistant ISSUE-055 ④, **T116 이 합쳐진 뒤**). ① 새 `day_to_intake.py`: T116 표의 '방과 후' 구간을 `transcribe.py` 로 받아씀(faster-whisper 가 없으면 설치 안내만) ② 받아쓴 글을 `personal-daily-intake` 데이터 폴더 `inbox/YYYY-MM-DD.md` 에 `## 방과 후 녹음` 절로 덧붙임 — 같은 날 파일이 있으면 그 뒤에, 같은 구간을 두 번 넣지 않게 표시. **그 스킬 코드는 고치지 않음**(그 뒤 plan → apply 흐름이 갈래를 나눔) ③ 시험: 받아쓰기는 가짜, 덧붙이기·두 번 안 넣기 | 새 `day_to_intake.py`, `tests/test_day_to_intake.py` | ①~③, 전체 시험 통과 | R · 완료(PR #247, claude-web-173) |
| T120 | **수업 비서 알림장 채우기** — **하이클래스 알림장 채우기까지**(teacherlesson-assistant ISSUE-008 ① — 처음 요청 1순위, 설계 [docs/plans/hiclass-notice.md](../skills/teacherlesson-assistant/docs/plans/hiclass-notice.md)). 교사 PC 에서 ① 하이클래스 알림장 쓰기 화면의 입력칸 모양을 확인해 설계 메모의 '확인 필요' 칸 채우기 ② Chrome 9222 연결로 제목·본문을 **채우기까지만**, 게시 단추는 교사가 누름(자동 게시 금지) ③ `/api/notice/fill` + 미리보기 ④ 시험은 가짜 CDP | 설계 메모, 새 `notice_fill.py`, `assistant_server.py` 몇 줄, 시험 | ①~④ — 실제 게시는 하지 않음 | P · 열림 |
| T121 | **영상 재생 구간 자동 표시**(teacherlesson-assistant ISSUE-055 '조심할 것' ①, 교사 결정 2026-11-28 — 손이 안 가는 쪽). PC 에서 영상을 틀면 스피커 소리가 마이크로 들어가 받아쓴 글에 영상 대사가 섞인다. 녹음은 멈추지 않고 그 구간만 표시해 받아쓰기에서 뺀다. ① 새 `speaker_level.py` — PC 스피커로 나가는 소리(WASAPI 루프백)의 **크기만** 1초마다 데이터 폴더 `day_audio/<날짜>/speaker_level.csv`(시각, dB) 에 적음. **소리 자체는 저장하지 않음**. 루프백 받는 방법(`soundcard` 의 include_loopback, `PyAudioWPatch` 등)은 고르고 이유를 README 에 한 줄, 패키지가 없으면 안내만 하고 끝남. T117 상주 녹음과 같이 켜지게 `start`·`stop`·`status` ② 순수 함수: 크기 기록 → '영상 재생' 구간(정한 크기 넘는 소리가 N초 넘게 이어짐, 짧은 끊김은 이어 붙임 — 값은 맨 위 상수) ③ T116 이 합쳐져 있으면 `day_split.py` 표의 구간에 `영상: [시작, 끝]` 을 붙이고, `transcribe.py` 가 그 구간을 받아쓰기에서 빼는 선택 인자(`--skip-video`). T116 이 아직이면 ③은 하지 말고 일지에 '다음: ③' ④ 시험: 가짜 크기 기록으로 구간 찾기(소리 없음·짧은 효과음·긴 영상·중간에 잠깐 멈춤), 루프백 장치는 mock | 새 `speaker_level.py`, `tests/test_speaker_level.py`, `README.md` 한 줄, `docs/checklist-manual.md`(교사 PC 확인 줄), ③은 `day_split.py`·`transcribe.py` 몇 줄 | ①②④ 시험 통과(③은 T116 뒤) — 실제 스피커 소리 크기 기록은 교사 PC 확인 | R · 완료 |
| T122 | **나이스 로그인 자동 연장·작동 표시**(teacherlesson-from-neis ISSUE-009, 교사 요청 2026-11-28). 자리를 비워도 나이스 로그인이 풀리지 않게. ① 새 `extension/session-keeper.js`(content.js 는 다른 작업자가 고치는 중이라 건드리지 않음 — manifest 의 content_scripts 에 파일 하나 더함): 화면의 남은 시간 글자를 읽어 **5분 이하**가 되면 '연장' 단추만 누름. 단추는 글자가 '연장'인 것(예: '로그인 연장')만, 못 찾거나 둘 이상이면 누르지 않고 표시만. **연장 단추 밖의 것은 아무것도 누르지 않음** ② 화면 구석 작은 표시(켜짐·멈춤·마지막 연장 시각), 누르면 끄고 켬(chrome.storage) ③ 남은 시간 읽기·단추 고르기는 순수 함수(`mm:ss`·`m분 s초` 모양) — 시험 `tests/session_keeper.test.js` 는 가짜 DOM(단추 없음·둘·글자 다름·시간 못 읽음) ④ K-에듀파인·업무포털은 주소(도메인)가 **확인 필요** — 교사 PC 에서 확인되기 전에는 manifest 에 넣지 말고 ISSUES 에 적기 ⑤ 점검표(교사 PC): 실제 나이스에서 남은 시간·연장 단추 모양 확인, 5분 전에 한 번만 누르는지 | 새 `extension/session-keeper.js`, `extension/manifest.json`(content_scripts 한 줄), 새 시험, `ISSUES.md` | ①~③ 시험 통과, ④⑤ 적힘 — 실제 나이스 확인은 교사 PC | R · 완료 |
| T123 | **쑥쑥검사 답안지 만들기** — **쑥쑥1 검사(읽기·셈하기·쓰기) OCR용 학생 답안지**(classmanage-exam-grader, 교사 요청 2026-12-14). 검사지 PDF 3개는 대화에 첨부로 받음(저장소에 안 올림). 안내: `skills/classmanage-exam-grader/docs/00-pm/2026-12-14-ssukssuk1-answer-sheet-brief.md` 하나만 읽으면 됨 — ① 문항 표(번호·답 모양, 문제 글 옮기지 않음) ② OCR 헷갈림 정리 ③ 답안지 3장(A4 인쇄 HTML, 맞춤 표시·번호 칸·한 칸 한 글자) ④ `layout.json` | 새 폴더 `skills/classmanage-exam-grader/answer_sheets/ssukssuk1/`(README·HTML 3·layout.json 3) | 세 답안지가 A4 한 장에 넘침 없이 인쇄 미리보기됨, README 에 문항 표·헷갈림 정리, 문제 글 없음 | R · 선생님(12-14 합침 PR #285 → a0834296, claude-web-176 · 총괄 검토: 문항 표 = PDF, A4 한 장씩, 시험 7 통과 · ⏳ 셈하기 8번을 >·< 고르기로 바꾼 것 괜찮은지, A4 100% 실제 인쇄) |

## A. 자동 시험 쓰기 (R) — 소스는 고치지 말고 `tests/` 만. 네트워크·비밀값·실제 사이트 없이 가짜(mock)로. 버그는 그 스킬 ISSUES.md 에 기록하고 시험은 xfail

| 번호 | 스킬 | 시험할 것 | 상태 |
|---|---|---|---|
| T01 | util-notebooklm | `nlm.py` split_text·page_refs·parse_pages·compact·write_source·gemini_ask 모델 바꾸기 | 완료(2026-11-25 합침) |
| T02 | teacherlesson-assistant | `prepare_lessons.py` parse_flow·parse_day·lesson_section, `build_units.py` group_lessons | 완료(2026-11-25 합침) |
| T03 | teacherlesson-guide | `auto_split.py` 검사·정규화 함수 | 완료(2026-11-25 합침) |
| T04 | teacherlesson-schedule | `server.py` 의 `/api/lessons`·`/api/catch-up` (Flask test client, schedule 함수는 가짜) | 완료(2026-11-25 합침) |
| T05 | classmanage-supabase-export | `parse_names`(JSON 배열·쉼표·공백), 학생별 나누기 | 완료(2026-11-25 합침) |
| T06 | personal-library-search | 순수 함수(검색어 정리·결과 파싱) | 완료(2026-11-25 합침) |
| T07 | util-storagemap | 순수 함수 | 완료(2026-11-25 합침) |
| T08 | util-pdf-translator | 쪽 나누기·글 정리 함수(번역 API 는 가짜) | 완료(2026-11-25 합침) |
| T09 | personal-obsidansystem-main | 노트 묶음·파일 이름 규칙 함수 | 완료(2026-11-25 합침) |
| T10 | personal-youtube-gemini-kakao-automation | 자막 정리·메시지 만들기 함수(카카오·Gemini 는 가짜) | 완료(2026-11-26 합침) |
| T11 | admin-gbetalk | 받은 쪽지 정리·파싱 함수(실제 발송 금지, 화면 조작 부분은 제외) | 완료(2026-11-26 합침) |
| T12 | personal-carrot | 순수 함수 | 완료(2026-11-25 합침) |
| T13 | workflow-hub-main / util-webtoguide / util-web-scraper | 순수 함수(각각 따로 브랜치) | 완료(2026-11-26 합침) — web-scraper 윈도우 경로·webtoguide 결과를 data_dir 로(각 PC output 백업 필요, ISSUE-004) |
| T14 | teacherlesson-workspace | `scripts/sync_semester2.py` 의 대조·변환 함수(Supabase 가짜) | 완료(2026-11-26 합침) |
| T15 | teacherlesson-from-neis | `extension/popup.js` 최상위 순수 함수(`normalizeApproverNames`·`sanitizeApprovalProfiles`·`buildApprovalBatches` 등) — Node `vm` 으로 파일을 불러오되 `document`·`chrome` 은 가짜. **NEIS 페이지에 주입되는 함수(`absence-workflow.js`, popup.js 의 `…OnNeis`) 안쪽 함수는 따로 불러올 수 없으니 대상에서 뺀다**(크롬 주입 구조상 통째로여야 함) | 완료(2026-11-26 합침) |

## B. 작은 기능·정리 코드 (R) — 각자 적힌 파일만

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |
|---|---|---|---|---|
| T20 | 학교 PC 점검 도구 | teacherlesson-assistant `check_setup.py`, `점검_PC.bat` | 가짜 시험 통과 | 완료(2026-11-25 합침, 시험 47개) |
| T21 | 수업 메모 슈파베이스 동기화 부품 | teacherlesson-assistant `memo_sync.py`, `sql/lesson_memos.sql` | 가짜 HTTP 시험 통과 | 완료(2026-11-25 합침, 시험 24개 — 서버 연결은 T49) |
| T22 | **개인정보 검사 도구**: 커밋 전에 바뀐 줄에서 전화번호·주민번호 모양·이메일·`sk-`/`AIza` 같은 키 모양·`C:\Users\<이름>` 을 찾아 경고 | 새 `tools/check_privacy.py` + 시험 | `git diff --staged` 를 읽어 경고, 가짜 예시 시험 | 완료(2026-11-25 합침) |
| T23 | **GitHub Actions**: PR 마다 `python tools/build_catalog.py --check` + 시험이 있는 스킬 pytest(비밀값 없이 도는 것만) + T22 | 새 `.github/workflows/check.yml` | PR 에서 초록불 | 완료(2026-11-25 합침) |
| T24 | `build_catalog.py --check` 강화: SKILL.md 없는 폴더·`generated_rows`/`tmp*`/`*.pdf` 같은 결과물이 추적되면 경고 | `tools/build_catalog.py` | 기존 통과 유지 + 새 경고 시험 | 완료(2026-11-25 합침) |
| T25 | classmanage-supabase-export: 결과 엑셀을 스킬 폴더가 아니라 `data_dir()` 에 저장, `verify=False` 없애기(학생 기록이 저장소 폴더에 생김) | `export.py` | 결과 경로 시험 | 완료(2026-11-26 합침) |
| T26 | util-notebooklm `gemini_ask` 에 모델별 대기 시간 인자(작은 글은 30~45초), 결과에 쓴 모델 돌려주기(전역 `LAST_MODEL` 대신) | `nlm.py` (+ 부르는 곳 `prepare_lessons.py`, `auto_split.py` 는 인자만) | 가짜 subprocess 시험 | 완료(2026-11-26 합침) |
| T27 | teacherlesson-schedule `/api/catch-up` 동시 요청 잠금(겹치면 수업배치 전체 다시 쓰기가 덮임) | `server.py` | 두 요청 동시 시험 | 완료(2026-11-26 합침) |
| T28 | teacherlesson-assistant `supabase_schedule.py` 진도 바꾸기 동시 요청 잠금 | `supabase_schedule.py` | 가짜 시험 | 완료(2026-11-26 합침) |
| T29 | 수업 비서 서버 `/favicon.ico` 404 → 작은 아이콘 | `assistant_server.py`, `web/` | 404 없음 | 완료(2026-11-26 합침) |
| T45 | **실패 중인 시험 4개 고치기**(teacherlesson-assistant ISSUE-030): `test_supabase_schedule.py` CatchUpTest 가 옛 동작(첫 예정 슬롯, `completed` 값)을 검사함. 2026-11-24 커밋 9d2591f 에서 '실제로 할 차시 고르기'가 **요청 날짜·교시 칸으로 옮기는** 동작으로 바뀜(ISSUE-029). 새 동작에 맞게 시험을 고치고, 고른 차시 **뒤 차시들이 차시 순서대로 남는지**(앞당겨진 칸과 겹치지 않는지) 시험을 더해 확인. 코드가 틀렸으면 고치지 말고 ISSUES 에 재현 시험과 함께 기록 | `test_supabase_schedule.py` | `pytest test_supabase_schedule.py` 모두 통과 또는 xfail+기록 | 완료(2026-11-25 합침) |
| T46 | 학교 PC 점검 도구 보완(검토 🟡): ① 점검 bat 는 `py -3.13`, 수업비서 bat 는 `python` 이라 다른 Python 을 볼 수 있음 → 둘 다 검사하고 다르면 ⚠, `check_setup.py` 의 'py -3.13 을 먼저 찾아요' 안내 바로잡기 ② 5180 포트가 열려 있으면 `http://127.0.0.1:5180/` 에 실제로 물어 수업 비서인지 확인 ③ config 의 port 가 숫자가 아니어도 멈추지 않게 ④ `schedule_backend` 가 supabase 가 아닐 땐 Supabase 키 없음을 ⚠ 로 | `check_setup.py`, `점검_PC.bat`, `tests/test_check_setup.py` | 시험 추가·통과 | 완료(2026-11-25 합침) |
| T47 | 메모 동기화 부품 보완(검토 🟡): ① 내려받은 메모에 서버 `memo_key` 를 그대로 저장해 중복 판정(지금은 `at` 없는 메모가 받을 때마다 늘어남) ② CLI 출력 utf-8 ③ README·SKILL.md 에 memo_sync 사용법 절 ④ (선택) 단계 기록 step·sys·adj 를 올리지 않는 설정 | `memo_sync.py`, `tests/test_memo_sync.py`, README·SKILL 의 memo_sync 절 | 중복 재현 시험 통과 | 완료(2026-11-26 합침) |
| T49 | **수업 비서 메모 동기화** — (교사 PC, Claude Code) 메모 동기화 연결: SQL 실행(진도와 같은 슈파베이스 프로젝트) → `save_session` 뒤 `push_session` 을 **백그라운드 스레드**로 → `실행_수업비서.bat` 에서 서버 켜기 **전에** `memo_sync.py pull --if-older 24` → 두 PC 에서 확인. **먼저 교사 결정**: 📝·🔧·🎤 같은 자유 글 메모에 학생 이름이 들어가면 그대로 슈파베이스에 올라감(🙋 학생 메모만 제외됨) | `assistant_server.py`, bat | 두 PC 메모 같음 | 교사 결정 대기 |
| T58 | 개인정보 검사 도구(`tools/check_privacy.py`) 다듬기(검토 🟡): ① 오탐 — 13자리 숫자(타임스탬프·견적번호·NEIS 코드)를 주민번호로, 영문자 붙은 숫자를 전화번호로, `setup-python@v5.1.0`·`lodash@4.17.21`·`git@github.com` 을 이메일로 잡음 — **이메일은 이제 괜찮으므로(2026-11-25 교사 결정) 이메일 검사는 뺀다** → 숫자 앞뒤 `[0-9A-Za-z]` 막기, 주민번호는 앞 6자리 날짜 확인 ② 미탐 — 노션 `ntn_`·`secret_`, 32자리 16진 DB ID, `GOCSPX-`, `/c/Users/<이름>`, `.env` 파일 자체 ③ `--stdin` 을 `sys.stdin.buffer` + `errors=replace` 로 ④ `--diff-args` 가 뒤 인자를 다 가져감, `++ ` 로 시작하는 추가 줄 빠짐. 다 되면 `.github/workflows/check.yml` 의 `--warn-only` 를 빼는 것을 PR 에 제안 | `tools/check_privacy.py`, `tests/test_check_privacy.py` | 오탐·미탐 예시 시험 통과 | 완료(2026-11-26 합침) — PR 차단 전환은 T78 뒤로 |
| T59 | 추적 중인 결과물 정리 목록(T24 경고 약 40건): exam-grader 임시 파일 42개, graderV2 PDF 2개(**학생 시험지일 수 있음**), record-trade 증권사 PDF 26개, youtube-kakao `tmp_*.vtt`, school-print `ParameterSetObject.pdf` → 스킬별로 무엇인지·지워도 되는지 표로(지우지 말 것, 교사 결정) | `docs/reviews/tracked-outputs.md` | 표 완성 | 완료(2026-11-26 합침) |

## C. 문서 정리 (R) — 정보는 빼지 말고 양식·쉬운 한국어로

| 번호 | 할 일 | 상태 |
|---|---|---|
| T30 | teacherlesson-assistant ISSUES 표준 양식·WORKLOG 겹침·SKILL/README 최신화 | 완료(2026-11-25 합침) |
| T31 | 영어 제목·문장이 섞인 SKILL.md/README.md 를 한국어로: admin-s2b-buyer, classmanage-iscream-evaluate, classmanage-student-classifier, classmanage-student-eval-generator, classmanage-student-photo-organizer, personal-record-trade (스킬마다 브랜치 따로 가능) | 완료(2026-11-26 합침) |
| T32 | teacherlesson-guide `splitter/README.md`(영어) → 한국어, 상위 SKILL.md 와 겹치는 부분 정리 | 완료(2026-11-26 합침) |
| T33 | 열린 항목이 많은 ISSUES.md 표준 양식으로: admin-neis-bot, school-todo-kakao, homepage-school-board, personal-video-note, teacherlesson-from-neis (스킬마다 따로) | 완료(2026-11-26 합침) |
| T34 | 스킬 58개 SKILL.md 앞머리 점검: description 이 "언제 쓰나"를 말하는지, summary 가 한두 문장인지, status 가 맞는지 → 고칠 목록을 `docs/reports/skill-meta-review.md` 로 (직접 고치지 말고 목록만) | 완료(2026-11-26 합침) |
| T35 | 코드가 없는 스킬(admin-buying-product, personal-attach-files, personal-free-parents-app, teacherlesson-aiep/classtool/courseware-builder 등) SKILL.md 가 실제 절차 문서로 충분한지 점검 목록 | 완료(2026-11-26 합침) |

## D. 교사 PC 에서만 (P) — Gemini CLI 작업자 등, 교사 PC 의 데이터를 씀

| 번호 | 할 일 | 상태 |
|---|---|---|
| T40 | **수업 준비 지도서 대조** — 🌙 자동 준비로 만든 `flows/*.json` 을 같은 차시 지도서 글(`notebooklm/<과목>/<단원>.md` 구간)과 대조 → 다른 차시 내용·지도서에 없는 내용·시간 합계 이상 목록(`데이터 폴더/reports/flow_check_<날짜>.md`). 흐름은 고치지 않음 | 보류 — K T101·T103 로 옮김(2026-11-27) |
| T41 | **수업 메모 출판사 특징** — 한 주 수업 메모(sessions)에서 출판사별로 반복되는 특징 후보 뽑기 → 교사가 골라 `publisher_notes.json` 에 | 열림 |
| T42 | **지도서 남은 단원 나누기** — `teacherlesson-guide/auto_split.py` 를 2학기 남은 단원마다 실행, 검사 실패 단원 목록 + 이유 | 열림 |
| T43 | **수업 준비 다음 주 실행** — 다음 주 수업을 `prepare_lessons.py --date` 로 하루씩 준비하고 실패 차시 목록(음악은 지도서 PDF 없음 알려진 문제) | 보류 — K T103 로 옮김(2026-11-27) |
| T44 | **미술 진도 대조표 만들기** — 미술 5·6교시 진도 확인: 슈파베이스 진도는 둘 다 '괴불주머니 만들기', 사이트는 5~6차시 '자개 무늬로 생활용품 꾸미기' → 대조표만 만들고 교사 확인 | 열림 |

## E. 문서 — 원래 T(글만) 등급이던 것. 이제 R 작업자가 저장소에 파일로 올린다(결과 파일 위치는 상태 칸)

| 번호 | 할 일 | 읽을 파일(원문 주소로) | 상태 |
|---|---|---|---|
| T50 | 수업 비서 **교사용 사용 설명서 한 장**(화면 순서대로: 날짜·교시 → 🌙 수업 준비 → 지금 할 일 → 메모 → 진도 조정). 그림 없이 쉬운 말 | teacherlesson-assistant `README.md`, `SKILL.md` | 완료(2026-11-26 합침) |
| T51 | **학교 PC 처음 설치 안내서**(Python·Node·Gemini CLI·크롬 로그인·OneDrive, 순서·확인 방법) | teacherlesson-assistant `README.md`, T20 결과 | 완료(2026-11-26 합침 — claude-web-173, `skills/teacherlesson-assistant/docs/INSTALL_SCHOOL_PC.md`) |
| T52 | 🌙 자동 준비 질문문(PROMPT) 개선안: 좋은 발문 기준(열린 질문·학생 경험 연결), 3학년 수준 말, 시간 배분 원칙을 넣은 새 문안 + 이유 | teacherlesson-assistant `prepare_lessons.py` 의 `PROMPT` | 완료(2026-11-26 합침 — claude-web-162, 개선안 `skills/teacherlesson-assistant/docs/plans/T52-prompt.md`) · 코드에 넣을지는 T97(교사 결정) |
| T53 | 수업 비서 **손으로 확인하는 점검표**(새 기능마다: 무엇을 누르면 무엇이 보여야 하는지) | teacherlesson-assistant `README.md`, `ISSUES.md` | 완료(2026-11-26 합침 — ag-1, `skills/teacherlesson-assistant/docs/checklist-manual.md`) |
| T54 | **발표 메모 기록 원칙** — 학생 발표 메모를 누가기록으로 모을 때의 **기록 문장 원칙**(사실 위주, 평가어 피하기, 개인정보) 초안 | classmanage-student-eval-generator `SKILL.md` | 보류(묶음 밖) |
| T55 | 저장소 전체 **용어 사전**: 진도표·수업배치·차시·흐름·단원 개관·슬롯·record_key/lesson_id 등 쉬운 설명 한 줄씩 | `README.md`, teacherlesson-* SKILL.md | 완료(2026-11-26 합침) |
| T56 | `docs/SECURITY_LESSONS_LEARNED.md` 를 읽고 **작업자용 개인정보 체크리스트** 1쪽 | 그 파일, `docs/WORKER_GUIDE.md` | 완료(2026-11-26 합침) |
| T57 | 스킬 하나를 골라 SKILL.md 를 **쉬운 한국어로 다시 쓴 안**(뜻은 그대로) — 스킬마다 따로 | 고른 스킬 `SKILL.md` | 완료 · ★ 묶음 스킬 모두 합침: teacherlesson-schedule·teacherlesson-guide·util-notebooklm(2026-11-26, 은정), teacherlesson-assistant·teacherlesson-from-neis(2026-11-27, claude-web-162, PR #97·#99) |

## F. 2026-11-26 채움 — 시험이 찾은 버그 고치기 (R) · 각 스킬 ISSUES 에 증상이 있고, 시험은 xfail 로 표시돼 있음

> 방법: 그 스킬의 xfail 시험을 하나 골라 **소스를 고쳐** 통과시키고 xfail 표시를 지운다. 고친 범위는 그 함수만. ISSUES 항목을 🟢 로.

| 번호 | 스킬 | 할 일 | 상태 |
|---|---|---|---|
| T60 | teacherlesson-workspace | `sync_semester2.safe_int(12.0)` 이 None → `int(float(...))` (ISSUE-T14) | 완료(2026-11-26 합침) |
| T61 | classmanage-supabase-export | xfail 4개(ISSUES 참고) | 완료(2026-11-26 합침) |
| T62 | personal-carrot | xfail 6개 | 완료(2026-11-26 합침) |
| T63 | personal-library-search | xfail 2개 | 완료(2026-11-26 합침) |
| T64 | util-pdf-translator | xfail 5개 | 완료(2026-11-26 합침) |
| T65 | personal-obsidansystem-main | xfail 4개 | 완료(2026-11-26 합침) |
| T66 | personal-youtube-gemini-kakao-automation | xfail 3개 | 완료(2026-11-26 합침) |
| T67 | util-notebooklm / teacherlesson-assistant / teacherlesson-guide | 루트 `tests/` 의 xfail 6개(T01~T03) | 완료(2026-11-26 합침) |
| T68 | teacherlesson-assistant | `prepare_lessons.parse_flow`: JSON null 을 "None" 글자로 저장(ISSUE-032), 설명 글의 중괄호에 걸림(ISSUE-031) | 완료(2026-11-26 합침) |
| T69 | util-storagemap / workflow-hub-main / teacherlesson-schedule | 남은 todo·xfail(각 ISSUES) | 완료(2026-11-26 합침) |

## G. 2026-11-26 채움 — 수업 비서 새 기능 (R, 비밀값 없이 만들 수 있는 것)

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |
|---|---|---|---|---|
| T70 | **교실 도구 묶음**: 타이머(분·초, 끝나면 화면 깜빡임), 발표자 뽑기(이번 반 번호 범위에서 무작위·중복 없이, 이름은 쓰지 않음), 소음 측정(마이크 크기 막대, 녹음·저장 안 함). 수업 비서 화면의 접는 칸 하나로 | `web/tools.js`(새), `web/index.html` 에는 칸 하나와 불러오기만 | 브라우저 없이 도는 순수 함수 시험(node) + 손 점검 순서를 README 에 | 완료(2026-11-26 합침 — ag-1, 브랜치 task/T89-classroom-tools-bundle) |
| T71 | **녹음 받아쓰기 뼈대**: `transcribe.py` — 데이터 폴더의 수업 녹음(webm)을 로컬 받아쓰기(faster-whisper 가 있으면, 없으면 안내)로 글로, `[mm:ss]` 메모와 시간 맞춰 붙이기. 분석: 교사 말 비율(받아쓰기 화자 구분이 없으면 '확인 필요'), 단계별 시간, 물음표 문장 수 | `transcribe.py`(새), 시험 | 가짜 받아쓰기 결과로 시간 맞추기·분석 시험 | 완료(2026-11-26 합침) |
| T72 | 시간이 모자랄 때 **뒤 단계를 한 번에 줄이는 단추** — 남은 단계의 분을 비례로 줄이되 '꼭 해야 함' 단계는 덜 줄임(ISSUE-009) | `web/index.html` 의 단계 시간 부분 | 줄이는 계산을 순수 함수로 빼서 시험 | 완료(2026-11-26 합침, claude-web-173) |
| T73 | 녹음 조각 하나가 저장에 실패하면 그 뒤 webm 이 재생 안 될 수 있음 → 조각 순번 확인·재전송(ISSUE-010) | `web/index.html`(녹음 부분), `assistant_server.py`(`save_audio`) | 순번 빠짐·재전송 시험 | 완료(2026-11-26 합침) |
| T74 | `실행_수업비서.bat` 이 `py -3.13` 과 `python` 을 섞어 씀 → `py -3.13` 하나로, 없으면 `python`(ISSUE-034) | `실행_수업비서.bat`, `점검_PC.bat` | `check_setup.py` 실행기 항목 ✅ | 완료(2026-11-26 합침 — Codex 의 같은 고침보다 이쪽을 씀) |
| T75 | `check_setup.py` — config.json 이 `{ }` 가 아니면 멈춤(ISSUE-035) | `check_setup.py`, 시험 | 시험 추가·통과 | 완료(2026-11-26 합침) |
| T76 | 수업 메모·🙋 학생 발표 메모를 **주간 정리 글**로: sessions 에서 과목·출판사별 고칠점·좋았음 모으기(학생 이름은 학생별 절로만, 바깥에 보내지 않음) → `데이터 폴더/reports/week-<날짜>.md`. 출판사 주의점 후보를 따로 표시 | `weekly_report.py`(새), 시험 | 가짜 sessions 로 시험 | 완료(2026-11-26 합침) |

## H. 2026-11-26 검토에서 나온 후속 일

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T77 | teacherlesson-schedule: 수업배치 전체를 다시 쓰는 쓰기 경로 7개(`/api/catch-up`·`done`·push·extend·pull·move·swap)를 잠금 하나로 감싸기(지금은 catch-up 만, ISSUE-004 한계) | `server.py`, 시험 | catch-up 과 push 동시 요청 시험 | P · 완료(2026-12-24, 안티그래비티 구현·총괄 검토 — 잠금은 그 서버 프로세스 안에서만) |
| T78 | `tools/check_privacy.py` 남은 것: ① 사용자 경로(`C:\Users\<이름>`)는 경고만, 종료 코드에서 빼기 + `…`·`...`·`xxx` 는 예시로 보기 ② 전화번호 가운데 묶음 첫 자리 `[1-9]`(NEIS 10자리 기관 코드 오탐) ③ 하이픈 없는 13자리 주민번호는 날짜 + 검증 숫자가 맞을 때만 ④ `.env` 를 `diff --git` 줄에서도 찾기, `secret_` 은 `secret_[A-Za-z0-9]{40,}` 로 좁히기. 다 되면 PR 설명에 check.yml `--warn-only` 빼기 제안(공용 파일이라 직접 고치지 말 것) | `tools/check_privacy.py`, `tests/test_check_privacy.py` | 오탐·미탐 시험 통과, 열린 브랜치 diff 에서 오탐 0 | R · 완료(2026-11-26 합침) |
| T79 | teacherlesson-assistant ISSUE-033 남은 점: 앞 차시로 따라잡아 마치면 원래 칸의 뒤 차시가 지난 날에 '예정'으로 남음. **교사 결정(2026-11-26): 뒤 차시들을 다음 칸으로 민다. 또는 따라잡기 확인 창에서 "뒤 차시를 다음 칸으로 밀까요?" 물어서 고르게** (기본은 밀기, 묻는 쪽이 쉬우면 그렇게) | `supabase_schedule.py`, `web/index.html`(확인 창), `test_supabase_schedule.py` | L1 따라잡기·완료 뒤 L2 가 다음 수업일에 나오는 시험 통과 | P · 완료 (2026-11-30 합침) |
| T80 | util-webtoguide: 결과가 늘 같은 `guide_output.md`·`images/` 에 저장돼 다음 글이 덮어씀 → 글마다 하위 폴더(`data_dir(..., "output", <글 번호>)`) | `webtoguide.py`, 시험 | 두 글 변환 시험에서 서로 안 덮음 | R · 완료(2026-11-26 합침) |
| T81 | `tools/merge_ready.py`: 이미 다른 판으로 main 에 들어간 브랜치를 '문서·시험만'으로 보고 다시 합치려 함(2026-11-26 `feature/pure-function-tests` — ISSUES 내용이 두 번 들어갈 뻔함). 바뀐 파일마다 브랜치가 더한 줄이 main 에 이미 거의 있으면, 또는 그 TASKS 번호가 이미 `완료`면 '건너뜀(다른 판으로 합쳐짐)'으로 | `tools/merge_ready.py`, 시험 | 가짜 저장소 시험 | R · 완료(2026-11-26 합침) |

## I. 수업 비서 다음 일 (2026-11-26 채움 — 묶음 스킬 ISSUES 에서)

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T82 | 차시 자료 도우미가 진도표 이름과 사이트 이름이 조금 달라도 찾게(teacherlesson-assistant ISSUE-005 셋째): 단원·차시 이름 맞추기를 **순수 함수 하나**로(공백·괄호·번호·'차시' 글자 정리 → 같음 → 포함 → 비슷함 순), 음악·사회 도우미가 같이 쓰게. 사이트를 여는 부분은 건드리지 않음 | `sites/` 아래 새 `title_match.py`, 두 도우미의 이름 찾는 부분, 시험 | 이름이 다른 예시 10개 이상 시험 통과, 기존 sites 시험 통과 | R · 완료(2026-11-27 합침 — 2차 검토·교사 결정 (나) 반영: 띄어쓰기·기호만 다르면 자동, 그 밖은 확인받고 열기) |
| T83 | `sites/` 시험을 CI 에서 돌 수 있게: `music_douclass/test_logic.py` 가 교사 PC 의 `Downloads\music.pdf` 를 읽어 시험 모으기부터 실패 → 파일이 없으면 건너뛰게(skip), 시험이 아닌 확인용 스크립트면 이름을 바꿈. 다 되면 PR 설명에 check.yml 의 teacherlesson-assistant target 에 `sites` 를 더하자고 제안(공용 파일이라 직접 고치지 말 것) | `sites/music_douclass/test_*.py` | 교사 PC 가 아닌 곳에서 `pytest sites` 통과 | R · 완료(2026-11-26 합침) — check.yml target 에 sites 더하기는 T94 |
| T84 | (설계 메모) 나이스 시간표 변경(보결·교체)을 수업 비서 교시 탭에 '변경됨'으로 보이기(ISSUE-008 둘째): `teacherlesson-from-neis` 확장이 읽는 주간학습안내 자료 모양을 코드에서 확인하고, 수업 비서로 넘기는 방법·비교 함수 이름·화면 표시 위치를 1~2쪽으로 | 새 `skills/teacherlesson-assistant/docs/plans/neis-timetable-change.md` | 파일 경로·함수 이름 수준 설계, 모르는 것은 '확인 필요' | R · 완료(2026-11-26 합침 — claude-web-소연) · 다음 T96 |
| T85 | (설계 메모) 하이클래스 알림장 자동 게시(ISSUE-008 첫째): `admin-hitalk-sender` 의 크롬 연결 방식을 읽고, 미리보기 → 교사 확인 → 게시 순서와 `/api/notice/post` 모양을 설계. **실제 게시 금지** | 새 `skills/teacherlesson-assistant/docs/plans/hiclass-notice.md` | 설계 메모 | R · 완료(2026-11-27 합침 — 설계 메모) |
| T86 | `assistant_server.py` 첫머리 설명을 지금 기본(Supabase 진도, config `schedule_backend`)에 맞게(ISSUE-023). 설명만, 코드는 그대로 | `assistant_server.py` 첫 설명 | 시험 통과 | R · 완료(2026-11-26 합침) |
| T87 | **미술 자료 열기 도우미** — 미술 아트앤컬쳐 차시 자료 도우미(ISSUE-006): 교사 PC 크롬 9233 세션으로 e-book 단원·활동 열기. 로그인 값은 코드에 넣지 않음. 진도는 고치지 않음(T44 대조표 먼저) | 새 `sites/art_artandculture/`, `assistant_server.py` 의 `SITE_HELPERS`, `config.example.json` | 교사 PC 에서 단추로 그날 미술 차시 e-book 이 열림 | P · 열림 |
| T88 | **사회 자료 바로 열기** — 사회(아이스크림) '📂 차시 자료 바로 열기'를 실제로 눌러 확인하고, Enter 기다림 없이 PPT 자동 열기·창 닫기(ISSUE-005 첫째·둘째) | `sites/social_class/` | 교사 PC 에서 단추 한 번으로 PPT 가 열림 | P · 열림 |
| T89 | **발표 메모 명단 고르기** — 🙋 학생 발표 메모를 **명단에서 이름 고르기**로(ISSUE-009 셋째), 같은 명단으로 주간 정리 글의 이름 가리기를 정확하게(ISSUE-038). **명단 위치(교사 결정 2026-11-26)**: 학교 OneDrive `%OneDriveCommercial%\95. 개인\my-skills-data\teacherlesson-assistant\학생명단.csv` (UTF-8, 열 `번호,이름`, 교사가 엑셀로 고침) — 집·학교 PC 가 같은 파일을 봄. 경로는 중앙 .env `TEACHERLESSON_ASSISTANT__ROSTER_FILE` 이 있으면 그것, 없으면 이 기본값. 파일이 없으면 지금처럼 직접 입력. **명단 내용은 저장소·시험·일지·Supabase 밖으로 보내지 않음**(시험은 `학생A`…로) | `web/index.html`, `assistant_server.py`(명단 주는 API), `weekly_report.py`, 시험 | 가짜 명단 시험 통과, 교사 PC 에서 🙋 메모에 이름 목록이 뜸 | 프로젝트 P1(ag-1) — 교실 도구는 합침, 명단에서 이름 고르기는 남음 |

## J. 2026-11-26 저녁 채움 — 합친 결과물(S5 점검·T57·T84)에서 나온 후속 일

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T90 | teacherlesson-guide ISSUE-32: 분할기 기본 결과 폴더 `output/`·`pdf_splits/` 의 지도서 PDF·`groups.json` 이 `.gitignore` 에 안 막힘(저작물 올라갈 위험) → 막기 | `skills/teacherlesson-guide/.gitignore`(또는 `splitter/.gitignore`) | `git check-ignore` 로 `splitter/output/x/pdf_splits/a.pdf` 가 막힘, ISSUE-32 🟢 | R · 완료 |
| T91 | teacherlesson-guide ISSUE-33: `map_general_guides_to_sheet.py` 가 Enter 두 번이면 그 과목 기존 진도표 행을 지우고 올림 → 두 질문의 기본값을 '올리지 않기'·'지우지 않기'로 | `mapper/map_general_guides_to_sheet.py`(`confirm_upload_action`), 시험 | 입력 없이 Enter 만 치면 아무것도 안 올리는 시험(가짜 input) | R · 완료 — 교사 결정(2026-11-26): 기본값을 '올리지 않기'로 |
| T92 | teacherlesson-schedule ISSUE-6: `auto_planner.py`·`schedule.py`·`server.py` 의 깨진 한글(`?쒗듃1` 등) 되살리기. **먼저** 휴업일 날짜 칸 찾기·기본 시트 이름 시험(가짜 시트)을 만들고 고칠 것. 실제 시트 날짜 칸 위치는 모르면 '확인 필요'로 ISSUES 에 | 세 파일의 깨진 글자, `tests/` | `SHEET_NAME` 없이 `tests.test_auto_planner` 통과, 날짜가 둘째 칸인 가짜 시트에서 휴업일을 읽음 | R · 완료(2026-11-27 합침 — 검토 🟢, 남은 깨진 글자 1곳은 ISSUE-6 남은 것) |
| T93 | teacherlesson-schedule ISSUE-7: `requirements.txt` 에 `PyMuPDF` 빠짐 → 넣고, check.yml 의 schedule 칸 `extra: PyMuPDF` 를 빼자고 PR 설명에 제안(공용 파일은 직접 고치지 말 것) | `skills/teacherlesson-schedule/requirements.txt` | 요구 파일만 설치한 새 가상환경에서 서버 시험이 모이고 통과 | R · 완료 |
| T94 | CI 가 `sites/` 시험도 돌게: check.yml 의 teacherlesson-assistant `target` 을 `tests sites test_assistant_server.py test_supabase_schedule.py` 로(S5 저녁 점검·T83 남은 것). `test_music_helper` 는 selenium 이 없어 건너뜀이면 됨. **공용 파일 — 브랜치 이름에 `ci`** | `.github/workflows/check.yml` | PR 에서 teacherlesson-assistant 칸 초록불, `sites` 시험이 결과에 보임 | R · 완료 |
| T95 | `sites/music_douclass/douclass_probe.py`·`scan_music_pdf_header.py` 의 `C:\Users\user\...` 하드코딩 경로 → 명령줄 인자(없으면 사용법 안내 후 끝)로. 지우지는 않음 | 그 두 파일 | 경로 없이 실행하면 안내 후 종료 코드 2, `--help` 동작, 저장소에 사용자 경로 0 | R · 완료 |
| T96 | **나이스 보결 반영 확인** — T84 설계 이어서: 교사 PC 에서 나이스 주간학습안내에 보결·교체가 실제로 반영되는지 확인(설계 메모의 '확인 필요') → 반영되면 비교 함수·화면 표시 구현 일을 TASKS 에 나눠 적기, 안 되면 다른 자료원 메모 | `skills/teacherlesson-assistant/docs/plans/neis-timetable-change.md` 의 '확인 필요' 칸 | 확인 결과가 메모에 적힘 + 다음 일 번호 | P · 열림 |
| T97 | **수업 준비 지시문 개선** — T52 개선안(`docs/plans/T52-prompt.md`)을 `prepare_lessons.py` 의 `PROMPT` 에 넣기 — 교사가 개선안을 읽고 넣을 부분을 고른 뒤. 넣은 뒤 한 차시 🌙 준비로 전후 비교 | `prepare_lessons.py` 의 `PROMPT` | 같은 차시 전후 결과를 교사가 확인 | P · 결정 대기(교사가 개선안 검토) |

## L. 2026-12-15 채움 — PC 환경 점검 (교사 결정 2026-12-15: 작업자에게)

> 배경: 2026-12-15 아침 교사 PC 가 30분 넘게 버벅임. 원인은 임시 파일이 아니라 ① `repos` 아래 안 쓰는 큰 외부 저장소(rhwp `.git` 19GB, 그중 실패한 repack 조각 `.tmp-*-pack-*` 약 8GB, opencv·Paddle 등) 를 VS Code·git 내려받기·Defender 가 아침마다 훑음 ② 늘어난 시작 프로그램(이미 지운 프로그램을 가리키는 항목 포함). 그날 손으로 정리함 — 이 일은 다음부터 한 달에 한 번 스스로 찾게 하는 것.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T124 | 새 스킬 `util-pc-checkup`(PC 점검): **보고만 하는** 점검 → `data_dir()/reports/pc_checkup_<날짜>.md` 표. ① 지정 폴더(기본 `%USERPROFILE%\.gemini\antigravity\scratch\repos`·`Documents\GitHub`, 인자로 바꿈) 아래 저장소별 크기·마지막 커밋/수정일·고친 파일·안 올린 커밋 유무, 90일 넘게 안 쓴 1GB 넘는 것 표시 ② `.git/objects/pack` 의 `.tmp-*`·`tmp_pack_*` 조각 크기 ③ 시작 프로그램(HKCU·HKLM `Run`, 시작 폴더, `StartupApproved` 켜짐/꺼짐) 목록 — 가리키는 실행 파일이 없는 항목, 지난 보고서 뒤 새로 생긴 항목 표시 ④ 드라이브 남은 공간 ⑤ 90일 넘게 안 쓴 `node_modules`·`.venv`. **자동으로 지우는 것은 `--clean` 줄 때 `%TEMP%` 의 7일 넘은 파일뿐**(기본은 미리보기). 저장소·시작 프로그램은 지우거나 끄지 않고 보고만(교사가 표에서 고르면 교사 PC Claude Code 가 처리). 실행 bat 하나(스킬 실행기에 보이게) | `skills/util-pc-checkup/`(SKILL.md·ISSUES.md·코드·`tests/`) | 가짜 폴더(tmp)·가짜 레지스트리 읽기 함수로 시험: 오래된 큰 저장소·tmp pack 조각·없는 실행 파일 가리키는 시작 항목이 보고서에 나옴, `--clean` 없이는 파일이 하나도 안 지워짐, `python tools/build_catalog.py --check` 통과. 레지스트리 읽기는 함수로 빼서 윈도우 아닌 CI 에서도 시험이 돎 | R · 완료(2026-12-18 합침 — PR #286) |
| T125 | **스킬 실행기 월간 실행** — T124 합친 뒤 교사 PC 에서 처음 실제 실행 → 보고서를 교사에게 보여 주고 고른 것 정리, 한 달에 한 번 돌릴 방법(스킬 실행기 '아침 묶음'에 월 1회 조건 등) 정하기 | — | 첫 보고서 + 교사가 고른 처리 결과가 util-pc-checkup ISSUES 에 | P · T124 뒤 |

## M. 2026-12-15 채움 — 학기말 성적처리: 행발을 학생에게 더 맞게 (선생님 아이디어 2026-12-15, `classmanage-semester-grading` ISSUE-012)

> 배경: 2학기 생활 기록이 적어 행발 2학기 문장이 수업 모습에 기울었다. 선생님: "나이스로 학생들의 1~2학년 행발기록을 보거나 혹시 학생들에게 설문을 받아 성격을 참고해서 기록을 좀 더 맞게 할 수 있을 것 같다." 두 자료는 **초안 쓸 때 참고만** — 지난 담임의 글이나 학생 말을 옮겨 쓰지 않는다(그 해 담임 관찰이 원칙).
> 자료 약속(두 일이 함께 지킴, 작업 폴더 = 스킬 `work_dir()`, 저장소에 넣지 않음): 지난 학년 행발 `참고/지난학년_행발.json` = `{"<반 번호>": [{"학년도": 2025, "학년": 2, "글": "…"}]}`. 학생 자기소개 설문 = HomePage 단원평가 제출 표(`unit_test_submissions`)의 시험 id `survey-3-2-self`(HomePage T123), `grading_answers.py fetch survey-3-2-self` 로 `채점/survey-3-2-self_답안.json`.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T126 | `collect.py` 가 위 두 자료가 작업 폴더에 있으면 `학생별/NN_이름.md` 에 `## 참고 — 지난 학년 행발`·`## 참고 — 학생 자기소개(설문)` 절을 붙임(없으면 조용히 건너뜀). `check.py` 는 행발 초안 한 문장이 지난 학년 글과 거의 같으면(낱말 겹침 등) '지난 학년 글 옮김?' 경고. 가짜 자료(이름 없는 예시 번호)로 시험 | `skills/classmanage-semester-grading/scripts/collect.py` `check.py` `tests/`(새로) `SKILL.md`(5단계 한 줄) `ISSUES.md`(ISSUE-012 진행) | 가짜 자료로 학생별 파일에 두 절이 생기고, 자료가 없으면 예전과 같은 결과, 옮김 경고 시험 통과. 실제 학생 자료·나이스 접속 없이 | R · 취소(선생님 12-15 "t126은 필요없는 기능 같다. 완전 다른데" — 지난 학년 행발은 지금 글과 전혀 달라 옮김 경고가 쓸모없음. 참고 자료 `참고/지난학년_행발.json` 은 행발 쓸 때 Claude 가 직접 읽음) |
| T127 | 나이스에서 반 학생들의 1·2학년 '행동특성 및 종합의견'을 **읽기만** 해서 위 `지난학년_행발.json` 으로 저장하는 `neis_grading.py` 명령(예: `read history`). 먼저 화면 찾기(학생부 조회 등, 담임 권한으로 지난 학년이 보이는 곳) — `docs/knowhow/neis.md` §0 부터. 출력·보고에는 열 이름·행 수만, 값은 작업 폴더 파일에만. 저장 단추는 누르지 않음 | `skills/classmanage-semester-grading/scripts/neis_grading.py` `SKILL.md`(나이스 화면 표 한 줄) `docs/knowhow/neis.md`(화면 카드) | 19명 중 몇 명의 몇 학년 글을 받았는지 숫자로 보고, 화면 앱 ID·데이터셋·칸 이름을 SKILL.md 표에 | P · 완료 12-15 — 선생님 [전체출력] → PDF로 저장 → Privacy-i 풀기, 총괄 `scripts/prev_behavior.py` 로 19명 × 1·2학년 글 → 작업 폴더 `참고/지난학년_행발.json`(AI 는 PDF 를 읽지 않음, 짜임은 한글을 '가'로 가려 확인). PDF 짜임 함정 셋(쪽 머리의 숫자 줄, 다음 쪽 칸 머리 되풀이, 학년 줄이 새 쪽에서 시작)은 스크립트 설명에. T126 이 이 파일을 학생별에 붙임 |

## N. 2026-12-15 채움 — 작업자 '잘하는 일' 스킬 나눠 쓰기 (선생님 아이디어 2026-12-15, `util-worker-foreman` ISSUE-053)

> 배경: 한 일을 잘하는 작업자가 바쁘면 그 요령(스킬)만 뽑아 다른 작업자에게 맡기고, 나중엔 스킬 목록에서 골라 맡기기. 선생님: 저장소에 두고 함께 쓰는 길과 claude.ai 설정 > 플러그인 > Skills 에 내려받아 올리는 길 "둘 다 일단 기능은 있으면 좋겠네".

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T128 | **저장소 길**: 그룹 저장소의 작업자 스킬 목록 — `foreman.py skills <그룹>` 이 그 저장소 `skills/*/SKILL.md` 앞머리(name·description)를 읽어 한 장으로 보여 주고(HomePage 에 이미 `skills/unit-test-html-builder-light` 등), `drafts --new` 칸에 `스킬:` 줄(예: `skills/unit-test-html-builder-light`)을 적으면 보낼 글 맨 앞에 "먼저 이 SKILL.md 를 읽고" 한 줄을 붙임. `finish` 끝에 그 일 요령을 스킬 파일에 덧붙이라는 안내 한 줄 | `skills/util-worker-foreman/foreman.py` `handoff.py` `test_foreman.py` `SKILL.md` | 가짜 저장소로 목록·글 앞 줄 시험 통과, 스킬 없는 그룹은 예전과 같음 | R · 완료(2026-12-17 합침 — PR #289, 교사 PC 에서 진짜 매니저 확인 남음) |
| T129 | **스킬 계정 간 옮기기** — **계정 길**: claude.ai 설정 > 플러그인 > Skills 의 스킬을 원본 계정에서 zip 으로 받아 다른 작업자 계정에 올리기(없으면 새로, 있으면 [새 버전 업로드]). 먼저 조사: 그 화면이 부르는 claude.ai 내부 요청(목록·다운로드·업로드)을 한 계정에서 개발자 도구로 보고, 클릭 자동화보다 그 요청을 각 프로필 로그인으로 부르는 길이 되는지. 계정 목록·그룹은 크롬 프로필 매니저 공유 config. 올리기는 계정마다 한 번에 하나, 결과 표(계정·스킬·버전) | `skills/util-chrome-profiles/`(새 `skill_sync.py`) `SKILL.md` `ISSUES.md` | 시험 계정 하나에 스킬 하나를 받아 올리고 그 계정 설정에 보임(선생님 눈 확인), 나머지 계정은 목록만 미리보기 | P(교사 PC 크롬 프로필) · 대기 — 12-15 1차 Codex 는 CDP 길이 막혀 멈춤(ISSUE-111). 선생님 결정: **화면 조작**(이름 → 설정 → 플러그인 → Skills → ⋯)으로. 고친 지시문 `내 문서\my-skills-data\util-ai-delegate\맡김_T129_지시문.md` 로 집에서 다시 맡김 |

## O. 2026-12-26 채움 — 그림책 리더 노트9 앱 (선생님 2026-12-26 "뼈대와 구조는 너가, 자잘한 건 다른 애들")

> 시작 전에 `skills/personal-storybook-reader/references/app.md`(구조·지킬 것)를 읽는다. 뼈대는 있음. 파일이 겹치지 않게 나눴으니 적힌 파일만 고친다. 안드로이드 도구가 없으면 `-PcoreOnly :core:test` 만 돌리고 PR 에 "앱 빌드는 자동 검사에서"라고 적는다.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T143 | **자동 검사**: `android/` 가 바뀐 PR·main 에서 `:core:test` 와 `:app:assembleDebug :app:lintDebug` 를 돌림. 비밀값 없이, 설치 파일은 어디에도 올리지 않음 | 새 `.github/workflows/storybook-android.yml`(다른 workflow 는 그대로) | PR 에서 실제로 돌아 초록, lint 의 NewApi 오류 0. `android/` 밖만 바뀌면 안 돎 | R · 완료(2026-12-26 합침 — PR #304) |
| T144 | **표지 찾기를 빠르게**: 책이 120권이면 폰에서 한 장에 몇 초 걸릴 수 있음. 표지마다 센 특징점 일부로 먼저 추려 위 몇 권만 지금 방식으로 끝까지 봄. **답은 지금과 같아야 함** | `android/core/…/CoverMatcher.kt`, `CoverMatcherTest.kt`, 새 `CoverSpeedTest.kt` | 가짜 표지 120권에서 전보다 3배 이상 빠름(앞뒤 숫자를 PR 에), 아는 책 60장·모르는 책 60장에서 추리기 전과 답이 같음, `MIN_*` 그대로 | R · 완료(2026-12-26 합침 — 가지에서 바로 합침, 속도는 2.1배) |
| T145 | **어른 화면 다듬기**: 표지 등록을 119권 잇달아 하기 쉽게 — 저장하면 목록으로 돌아가지 않고 '다음 책' 고르기(검색칸에 바로 글자), 등록한 표지 작은 그림, '책이 아님' 표시로 목록에서 빼기·되돌리기, 진행 막대(등록 N/전체) | `android/app/…/ParentActivity.kt`, `RegisterActivity.kt`, `activity_parent.xml`, `activity_register.xml`, 새 줄 배치 xml, `strings.xml`. 빼기 규칙은 `core/BookCatalog.kt` 에 | 앱 빌드 통과, 빼기 규칙 시험, 아기 화면(`MainActivity`)은 그대로 | R · 완료(2026-12-26 합침 — PR #306) |
| T146 | **어디까지 읽었나**: 다른 책을 봤다가 하루 안에 돌아오면 멈춘 곳 3초 앞부터, 끝까지 읽었거나 하루가 지났으면 처음부터 | 새 `android/core/…/ReadingPlaces.kt` 와 시험. 화면에 잇는 것은 총괄이 함(`MainActivity`·`Narrator` 는 고치지 않음) | 시험: 이어 읽기·다 읽음·하루 지남·녹음을 새로 바꿈(길이가 달라짐) | R · 완료(2026-12-26 합침 — PR #305, 화면에 잇기는 총괄) |
| T266 | **한 장에서 표지 여럿 찾기**: 바닥에 4~6권을 띄워 놓고 위에서 찍은 사진에서 표지마다 네 모서리를 찾고(`find`) 반듯하게 펴기(`cut`). 뼈대와 뜻은 파일에 있음(함수 이름·모양은 그대로) | `android/core/…/SheetSplitter.kt`, 새 `SheetSplitterTest.kt` | 가짜 사진(4032×3024, 도형 표지 4~6권, 기울기·원근·그림자·나뭇결 바닥·흰 표지·크기 다른 책) 30장에서 찾음 95% 이상, 책 아닌 조각 0. 두 권이 붙어 있으면 하나로 묶지 말고 버림. 잘라 낸 표지를 `CoverStore` 에 등록하면 그 책을 `identify` 가 맞힘 | R · 완료(2026-12-27 합침 — PR #311, 노트9 0.5.0) |
| T267 | **이름 붙이기를 기다리는 표지**: 자른 표지를 앱을 껐다 켜도 남게 두고, 폰에서 고르거나 집 PC 가 적어 준 이름으로 등록. 집 PC 도구 `phone.py covers`(기다리는 표지를 `data_dir()/pending` 으로 가져와 번호 붙인 한 장으로 모음)·`phone.py name <id> <제목>`(녹음 목록에 있는 제목만 받음) | `android/core/…/PendingCovers.kt`, 새 `PendingCoversTest.kt`, `phone.py`, 새 `tests/test_storybook_phone.py` | 시험: 껐다 켜도 남음, 흐린 것은 남김, 같은 사진 두 번, 옮기다 끊긴 `.title`, 목록에 없는 제목 거절. adb 는 가짜로. 앱 안 파일은 `run-as` 로 | R · 완료(2026-12-27 합침 — PR #310, 노트9 0.5.0) |
| T268 | **여러 권 한꺼번에 찍기 화면**: 어른 화면 단추 → 큰 사진 한 장(CameraX `ImageCapture`) → 찾은 표지에 네모 → 아닌 것은 눌러 빼기 → [담기] → 한 장씩 크게 보며 이름 고르기(`RegisterActivity` 의 '다음 책'과 같은 검색 목록)·[나중에]·[버리기]. 이미 등록된 책이면 그 이름을 보여 주고 빼 둠 | 새 `android/app/…/SheetActivity.kt`·`activity_sheet.xml`, `ParentActivity.kt`(단추·'이름 기다리는 표지 N장'), `activity_parent.xml`, `strings.xml`, `AndroidManifest.xml` | 자동 검사(앱 빌드·lint) 초록. 아기 화면·`RegisterActivity`·`CameraFeed` 는 그대로. 새 권한 없음. T266·T267 의 뼈대만 보고 만들고 그 파일은 고치지 않음 | R · 완료(2026-12-27 합침 — PR #309, 노트9 0.5.0) |
| T269 | **책장 넘기는 곳 미리 찾기**: 집 PC 에서 책 녹음의 조용한 틈과 '넘기면' 같은 말로 넘기는 곳 후보를 뽑음. 설계는 그 스킬 ISSUE-014 | 새 `skills/personal-storybook-reader/page_gaps.py`, 새 `tests/test_storybook_page_gaps.py` | '넘기면'이 들어간 책을 정답으로 삼아 맞힘·놓침·헛짚음 숫자, 녹음은 읽기만 하고 밖으로 안 보냄 | P · 완료(2026-12-27 — 조용한 틈으로는 못 맞힘, ISSUE-014) |
| T270 | **넘길 때 알려 주기**: 넘김 표시(시각 목록)를 간직하고, 읽다가 그 자리에서 짧은 소리. 들으며 큰 단추로 표시하는 화면, 새로 녹음할 때 [넘김] 단추. 설계는 그 스킬 ISSUE-014 | 새 `android/core/…/PageMarks.kt`·`PageMarksTest.kt`, 새 `android/app/…/MarkActivity.kt`·`activity_mark.xml`, `Narrator.kt`, `MainActivity.kt`, `RecordActivity.kt`, `activity_record.xml`, `AndroidManifest.xml`(화면 한 줄), 새 `values/strings_mark.xml` | 자동 검사 초록. 시험: 한 번만 울림, 멈췄다 이어도·3초 앞부터 다시 들어도 맞음, 녹음이 바뀌면 옛 표시를 안 씀, 직접 표시가 추정보다 먼저. `ParentActivity`·`strings.xml` 은 T268 이 고치는 중이라 건드리지 않음(잇기는 총괄) | R · 완료(2026-12-27 합침 — PR #312, 노트9 0.5.0) |

## P. 2027-01-01 채움 — 영상 중요 장면 자동 캡처

> 뜻과 쓰는 장면은 [intents/youtube-scenes.md](intents/youtube-scenes.md). 클로드 웹 작업자가 만들기부터 검토까지 하고, 진짜 영상으로 돌려 보는 것만 교사 PC 에서 한다.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T303 | **영상 장면 캡처**: AI 답을 통째로 받아 시각·설명을 뽑고, 시각마다 앞뒤를 훑어 그래프·표가 잘 나온 장면을 골라 이름 붙여 저장하고, 모아 보기 화면을 만든다(`yt.py scenes`) | 새 `skills/personal-youtube-desk/scenes.py`·`tests/test_scenes.py`, `yt.py`(명령 등록만), 그 스킬 `SKILL.md`·`ISSUES.md` | 쪽지 3번 표의 줄마다 시험이 있음. 시험은 코드로 만든 가짜 영상(얼굴 대신 단색·그래프 장면)으로 하고, 그래프가 말보다 6초 늦게 나와도 그래프를 고름. `shots` 의 기존 시험 그대로 통과 | R · 완료(2027-01-01 합침 — PR #362) |
| T309 | **영상 장면 캡처 고침 — 슬라이드와 발표자가 번갈아 나오는 영상**: 사람만 나온 장보다 슬라이드를 먼저 고르고, `03:10~04:10` 처럼 구간으로 준 곳은 끝까지 훑어 그 안의 서로 다른 슬라이드를 모두 남기고, 영상에 나온 슬라이드를 전부 모으는 `--all` 을 더한다 | `skills/personal-youtube-desk/scenes.py`·`tests/test_scenes.py`, `yt.py`(선택지만), 그 스킬 `SKILL.md`·`ISSUES.md`, `docs/intents/youtube-scenes.md` 6절 | 가짜 영상 시험: 무늬 옷 발표자와 슬라이드가 번갈아 나올 때 슬라이드가 1등, 구간 안 슬라이드 여러 장이 모두 나옴, `--all` 이 겹침 없이 모음, 진행자와 차트가 한 화면인 것·사람만 나온 것의 지금 시험 그대로 통과 | 완료(2027-01-02 합침 — PR #371) |
| T311 | **보고 확인·사전 질문** — 완료 보고 확인 한 줄, 큰 일 시작 전 정할 것 3개까지 | `SHARED_AGENTS`·`WORKER_GUIDE`·`delegation`·`CHIEF`·`INTENT`·`WORKER_START`·`review-merge` | 원래 글을 지우지 않고 더함, catalog·pytest 통과 | R · 완료(2027-01-02 합침 — PR #370) |
| T310 | **자주 고치는 도구 셋의 시험을 깃허브에서 저절로 돌리기**: `util-ai-delegate`·`util-worker-foreman`·`util-chrome-profiles` 시험을 `check.yml` 에 넣고(기존 칸 유지, 한 칸 10분 안), 시험용 가지에서 일부러 깨 빨간불을 확인 | `.github/workflows/check.yml`, `skills/util-worker-foreman/test_job_steps.py`(파이썬 경로·시각 계산), `skills/util-chrome-profiles/test_web_stop.py`(고정 시각), `docs/TASKS.md`, `skills/util-ai-delegate/ISSUES.md` | 세 칸 모두 10분 안에 초록, 일부러 깬 시험용 가지에서 세 칸 모두 빨간불, `build_catalog.py --check` 통과 | R · 완료(2027-01-02 합침 — PR #372) |

## Q. 2027-01-01 채움 — 클로드 웹 주간 사용량

> 까닭: 클로드 웹 사용량이 매주 다 쓰이지 못하고 사라진다. 곧 초기화되는데 많이 남은 계정부터 일을 주려면 계정마다 이번 주에 얼마나 썼고 언제 초기화되는지 알아야 한다(교사 2027-01-01, [CHIEF.md](CHIEF.md) '클로드 웹 먼저').

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T304 | **클로드 웹 주간 사용량 기록**: 매니저가 이미 읽는 화면 글에서 「주간 한도의 77%를 사용했습니다」와 주간 초기화 날짜를 계정마다 적고, `foreman.py pick` 이 곧 사라질 계정부터 추천 | 새 `skills/util-chrome-profiles/weekly_usage.py`·시험, `chrome_profiles.py`(읽은 글을 넘기는 한두 줄만), `skills/util-worker-foreman/handoff.py`·시험, 두 스킬 `ISSUES.md` | 읽은 값·추정·모름을 나눠 보이고, 모르는 계정을 '많이 남음'으로 보지 않음. 대화 속에 인용된 안내 문구는 안 적음. 5시간 안에 쓰신 계정·사용량 대기 계정을 뒤로 두는 지금 규칙은 그대로 | R · 완료(2027-01-01 합침 — PR #363, 진짜 주간 안내가 적히는지는 매니저 기록 ISSUE-292 로 확인) |

## R. 2027-01-01 채움 — 재생목록 영상마다 한 장 정리

> 까닭: 저장한 영상이 쌓이는데 다 못 본다. 대본을 제미나이 웹이 영상마다 한 장으로 정리하고, 옮긴 말은 프로그램이, 내용은 챗GPT 웹이 확인한다(교사 2027-01-01 「응 세 가지 모두 작업자에게 맡겨줘」). 시험 8편은 옮긴 말 82개가 모두 대본에 있었다.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T305 | **영상 한 장 정리 도구** `cards.py`: 대본 → 제미나이 웹 정리 → 대본과 견주기 → 챗GPT 웹으로 내용·근거 확인 → 정리본. 끊기면 이어서 | 새 `skills/personal-youtube-desk/cards.py`·`tests/test_cards.py`, `skills/util-chrome-profiles/gemini_web.py`(파일 추가 단추 기다리기만)·시험, 두 스킬 `ISSUES.md`, `SKILL.md` | 가짜 자료 시험: 펼친 JSON 읽기, 없는 인용·틀린 시각 잡기, 한도·사람 확인이면 멈추고 다음에 이어서, 이미 받은 것은 다시 안 물음 | P · 완료(2027-01-01 합침 — PR #364, 실제 2편·변형 6/6 통과) |
| T306 | **남은 영상 정리 돌리기**(투자·AI·코딩, 챗GPT 확인까지). T305 가 합쳐진 뒤 | 코드 안 고침, 결과는 `data_dir()`, 그 스킬 `ISSUES.md` | 영상마다 정리·견주기·확인 결과가 있고, 못 한 것은 까닭이 적힘 | P · 완료(2027-01-02 — 투자 74/74·AI·코딩 97/97 정리·1·2차 확인 완료, ISSUE-006) |
| T307 | **노트·지식관리 재생목록 노트북**: 주제 나누기 → 대본 → 올리기 → 묻기 | `skills/personal-youtube-desk/notebook.py`(주제 낱말)·시험, `ISSUES.md`, `docs/intents/youtube-notebooks.md` 8절 | 읽은 편수와 노트북 소스가 맞고, AI·코딩·투자 묶음은 그대로 | P · 완료(2027-01-01 합침 — PR #365) |
| T308 | **영상 정리 두 번째 확인**: 챗GPT 가 근거 앞뒤 600자만 보고 `근거가 모자람`·`틀림` 이라 한 항목을 대본 전체로 다시 묻기, 챗GPT 확인 안내면 바로 멈추기, 한도로 못 받은 영상 다시 받기 | `skills/personal-youtube-desk/cards.py`·`tests/test_cards.py`, `SKILL.md`, `ISSUES.md`(ISSUE-006) | 가짜 자료 시험: 새 근거 말이 대본에 있을 때만 `맞음` 으로 바뀜, 안내 글이면 한 번 만에 멈춤, 끊겨도 이어짐, 이미 받은 판정은 안 지워짐 | R · 완료(2027-01-02 합침 — PR #368, 변형 0/12·안 바꾼 6/6 통과) |
| T312 | **볼트 주간 점검 자동화**: 매주 일요일 밤 `daily/주간/YYYY-Www.md` 한 장을 만들어 임시 `git worktree` 로 `origin/main` 에 올리는 `vault_weekly.py` 작성 (점검은 프로그램, 1~3번만 Gemini + 근거 링크 검증) | 새 `skills/personal-obsidansystem-main/vault_weekly.py`·`tests/test_vault_weekly.py`, `SKILL.md`·`ISSUES.md`, `docs/intents/vault-weekly.md`, `docs/TASKS.md` | 가짜 볼트 시험(링크·주간 비교·첫 주·일기 없음·해 바뀜 `2026-W53`·늦게 돈 때·AI 실패·환각 제거·기존 파일 보존·worktree·예약 XML) 통과, 진짜 볼트 `--dry-run` 대조 | P · 완료(2027-01-02 합침 — PR #380, 검토 수정 반영) |

## R-2. 2027-01-02 채움 — 크롬 프로필 매니저 신고·실패 기록

> 까닭: 교사 2027-01-02 「크롬프로필 이슈종합 해결 개선 발전 클로드웹 적절히 위임시켜서」. 12-28 뒤의 신고와 실패 기록에서 골랐다. 사실·할 것·합격 기준은 [지시서](plans/chrome-manager-0102/README.md) 의 그 번호 절.

| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|
| T313 | **웹 읽기 허용 창 누르기**: 「이 웹사이트에서 항상 허용」 창에서 두 시간 멈춘 것, 권한 요청이 아닌데 센 것 빼기 (ISSUE-298) | `skills/util-chrome-profiles/` `chrome_profiles.py`(`try_allow` 둘레)·`stuck_watch.py`·시험·`ISSUES.md` | 지시서 T313 절 | R · 완료(2027-01-02 합침 — PR #390) |
| T314 | **클로드 웹에 묻는 도구 고침**: 늘 최대로 생각함, 중간 글을 답으로 저장, 프로젝트 밖에서 엶 (ISSUE-288·294) | `skills/util-chrome-profiles/` `claude_web.py`·시험·`ISSUES.md`, `chrome_profiles.py` 294 한 자리 | 지시서 T314 절 | R · 완료(2027-01-02 합침 — PR #389) |
| T315 | **끝난 대화는 그대로 열기 · 세로줄에서 일 멈추기** (ISSUE-299) | `skills/util-chrome-profiles/` `chrome_profiles.py`·`side_bar.py`·`done_elsewhere.py`·시험·문서 | 지시서 T315 절 | R · 완료(2027-01-02 합침 — PR #391) |
| T316 | **맡긴 일 어디까지 · 마무리 안 된 것 보기**: PR #343 이어받기 (작업반장 ISSUE-078) | `skills/util-worker-foreman/`, `tools/claim_task.py`·시험 | 지시서 T316 절 | R · 열림 |
| T317 | **이어서가 말없이 기다림 · 명령 묶음 마지막 줄과 결과 보내기** (ISSUE-300·301) | `skills/util-chrome-profiles/` | 지시서 T317 절 | P · 열림(이 PC 코덱스) |
| T318 | **확인 안 된 고침 54개 정리** | `skills/util-chrome-profiles/` `ISSUES.md` | 지시서 T318 절 | P · 대기(T313~T317 합친 뒤) |

## S. 상시 일 — 고를 일이 없을 때 (번호를 브랜치에 넣고, 대상 스킬은 `--skill` 로. S8 은 `--next` 가 스킬까지 골라 줌)

| 번호 | 할 일 | 등급 |
|---|---|---|
| S1 | **묶음 스킬에서 시험 없는 부분 하나 골라** 순수 함수 시험 쓰기(위 A 묶음 방식). 고른 스킬 이름을 브랜치에 넣기: `task/S1-<스킬>` | R |
| S2 | **다른 작업자 PR 검토**: 시험 돌려 보고, 개인정보·범위 밖 수정·버그를 `docs/reviews/<브랜치>.md` 에 적어 PR 로(그 브랜치는 고치지 않음) | R |
| S3 | **묶음 스킬 ISSUES.md 열린 항목 하나 골라 재현 시험 만들기**(고치지는 말고 xfail 로) | R |
| S4 | 묶음 스킬 하나 골라 SKILL.md·README 가 코드와 맞는지 확인, 틀린 설명만 고침 | R |
| S5 | `python tools/build_catalog.py --check`·전체 시험을 돌려 깨진 것을 `docs/reviews/health-<날짜>.md` 로 | R |
| S8 | **스킬 하나의 열린 이슈 고치기**(`--next` 가 고름: 묶음 먼저, 그다음 열린 이슈·최근 커밋 많은 스킬 — 브랜치 `task/S8-<스킬>`). 그 스킬 ISSUES 🔵·📌 가운데 실제 실행·교사 결정 없이 고칠 수 있는 것부터 — 고치고 가짜 시험 붙이고 🟢 로. 할 수 있는 데까지 여러 개, 하나마다 커밋·`진행` 줄. 교사 확인이 필요한 것은 건너뛰고 PR 설명에 | R |
| S7 | 묶음 스킬 ISSUES 📌 백로그 항목 하나를 골라 "어떻게 만들면 될지" 짧은 설계 메모(파일 경로·함수 이름 수준) → `docs/plans/` | R |

## 아이디어 모음 (선생님 2026-12-23) — 아직 일이 아님, 작업자는 잡지 않음

> 선생님이 모아 둔 생각을 그룹별로 적어 둔 곳. 시작하기로 한 것만 해당 스킬 `ISSUES.md` 나 그 그룹 저장소의 할 일로 옮기고 여기서 지운다. 👀 = 선생님과 함께, 🤖 = 맡겨도 됨.

**깃허브(my-skills)**
- 👀 답이 오면 다음 계정으로 저절로 잇기 — 건마다 거는 것은 됨(util-chrome-profiles ISSUE-198). 늘 켜 두는 규칙(예: MR 이 올라오면 쉬는 계정이 검토)은 선생님 결정 뒤, ISSUE-162 와 한 일
- 🤖 작업반장이 크롬 프로필 매니저 기능을 명령으로 부르기 — 일부 있음(현황판 명령 큐, `command_queue.py`). 무엇이 빠졌는지부터. 다음 차례에 넣기·보기·빼기는 됨(ISSUE-195 `foreman.py next`)
- 👀 GitHub 연결 → 저장소 물리기 → 잘 되면 깃허브 그룹으로, 안 되면 그대로 두기 — `new_profile.py setup --group 깃허브` 에 연결까지 있음(ISSUE-124·155). 저장소 물리기와 '됐을 때만 그룹 이동'이 남음
- 👀 그 밖의 계정 설정 바꾸기 자동화 — 어떤 설정인지 선생님께 여쭙기
- (원칙) 시험을 만든다 · 공용 노하우를 쌓는다 — 이미 규칙(CONTRIBUTING.md, `docs/knowhow/`)

**나이스(학교 PC)**
- 이수증 내려받기·출결 자동 등록 → `teacherlesson-from-neis` 확장 프로그램 ISSUE-016·017 로 옮김

**옵시디언**
- 👀 메모·생각을 GitLab 볼트에 저절로 정리 — personal-knowledge-inbox 와 겹치는 곳부터
- 👀 동아리용 강의 — 주제·대상 확인 필요

**투자**
- 백테스트 → 투자 저장소 `docs/logs/backtest-rule-candidates.md` 6절로 옮김(크롬 프로필 작업자가 함)
- 🤖 보고서 찾기 → 분석 → 점검 → 반영

**홈페이지**
- 👀 합치기 전 미리보기(Vercel) 주소 보기 — 지금은 Vercel 로그인에 막힘(util-worker-foreman `references/look.md`). 푸는 법·주소 규칙을 알아내면 홈페이지 `docs/knowledge/deploy-ci.md` 에
- 👀 다른 반 학생 돕기·안내 영상 — 3D 공작소 다른 반 쓰기(홈페이지 T142)에 이어서
- 👀 홈페이지에서 게이트웨이로 AI 와 대화 — 전주교대 게이트웨이는 PC 에서 됨(util-ai-delegate ISSUE-115). 홈페이지에서 쓰려면 서버에 키를 두어야 하고 학생이 써도 되는지 확인 필요
- 👀 PCB 를 만들어 기계 제작 — 참고 영상 https://youtu.be/8sxlNQaktuk (Codex 와 EasyEDA 로 PCB 대량생산)

## 원래 큰 계획 (교사 PC 의 Claude Code 가 함 — 참고)

- 학교 PC 공용: 글(md)·흐름·설정은 OneDrive, PDF 는 집 PC, 녹음은 PC 에만 (teacherlesson-assistant ISSUES "지금 상태와 남은 일" 0번)
- 🙋 학생 메모 → 학생 기록 표(슈파베이스) — 표 이름·명단 출처 확인 필요
- 미술 아트앤컬쳐 e-book 차시 자동 열기, 하이클래스 알림장 자동 게시, 나이스 시간표 변경 표시, 녹음 받아쓰기
