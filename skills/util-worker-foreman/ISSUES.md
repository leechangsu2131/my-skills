# util-worker-foreman 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.
> 이 파일은 **일기**(경위)다. 다음에 바로 쓸 요령은 `SKILL.md` '## 고칠 때'(15줄 넘으면 `KNOWHOW.md`)로 옮긴다.

## 🔵 진행 중

### ISSUE-051: 바퀴를 끝내기 전에 일하는 작업자를 기다리고 끝난 답을 읽기 — 선생님 결정 '가' (2026-12-15)
- **까닭**: ISSUE-050 ④ — 12-15 바퀴가 `wait --max 1` 만 되풀이하다 10:43 에 끝나, 10:5x 에 나온 164 결과('접속 거부(403)로 시험 미실행')를 아무도 안 봄. 총괄이 가(끝내기 전에 기다리기)·나(풀리는 시각에 자동으로 다음 바퀴)를 여쭘 → 선생님 "가로".
- **고친 것**: `wait` 가 보냄(drafts '보냄' 시각)마다 기다린 시간을 `data_dir/wait_spent.json` 에 합쳐 적음(1분씩 여러 번도 합쳐짐, 새로 보내면 다시 셈). `chat <작업자>` 로 끝난 답을 읽으면 `wait_seen.json` 에 '본 것'(wait 가 끝남을 알린 것과 같게, 파일을 다시 읽어 써 서로 덮지 않음). `report --check` 가 지난 보고 뒤 보낸 작업자마다 ① 아직 일하는데 합쳐 30분(`WAIT_ROUND_MIN`)을 안 기다림 → '⚠ [기다림] … `wait <이름> --max <남은 분>`' ② 답을 끝냈는데 안 읽음 → '⚠ [결과 안 봄] … `chat <이름>`'. 사용량 대기로 멈춘 작업자는 안 잡음. SKILL.md 6-1 '합쳐 30분·결과를 안 보고 끝내지 않는다'.
- **확인**: 실제 기록으로 `report 홈페이지 --check`(10:39 보고) → '⚠ [결과 안 봄] 164' — 위 경우를 잡음.
- **시험**: `test_round_end_waits_for_working_and_reads_finished`. 91 passed.
- → 노하우: 없음(SKILL.md 6-1 이 쓰는 법, 점검 문구가 할 일을 알려 줌)
- **관련 파일**: `foreman.py`(`WAIT_ROUND_MIN`·`mark_seen`·`add_waited`·`round_followups`·`cmd_wait`·`cmd_chat`·`cmd_check`), `test_foreman.py`, `SKILL.md`

### ISSUE-050: 한 바퀴의 사용량 — 할 일을 남김(웹 작업자가 못 하는 시험을 둘에게 연달아 맡김, 풀린 계정이 목록에서 빠짐) (2026-12-15, 선생님 "억지로 쓰진 않되 쓸 건 써야 하는데 할 일을 좀 남긴 것 같다")
- **본 것(12-15 09:37~10:43 홈페이지)**: ① T102 MR !73 시험을 163(10:10)에 맡겼다가 "시험 공간을 못 받음" → 164(10:41)에 다시, 164 도 "접속 거부(403)로 시험 미실행" — claude.ai 웹 작업자는 GitLab 저장소를 받아 시험을 못 돌린다. 작업반장은 로컬에 그 가지 worktree(`homepage-foreman-T102`)까지 있었는데 직접 안 돌림. ② 거꾸로 선생님이 "작업자에게 맡겨 보라" 한 작품 판단은 `look` 5번으로 직접. ③ 큰 일(T122)을 받은 167 은 1분, 168 은 4분 만에 소진 — 받자마자 문서 여러 개를 읽게 하는 지시. ④ `wait --max 1` 로 1분씩만 기다리고 10:43 에 끝 — 164 결과(10:5x)는 다음 바퀴까지 아무도 안 봄. ⑤ 166 은 07:47 '닫을 때 작업 중 멈춤' 뒤 '풀림 — 열고 이어서'인데 `idle` 이 'stopped' 를 세지 않아 5시간이 지나도 노는 계정으로 안 나왔음.
- **고친 것**: ⑤ `idle_section` 이 사용량 대기(pause)가 없는 'stopped' 계정을 노는 계정으로(이름 뒤 '(풀림 — 멈춘 일이 끝났으면 새 대화, 아니면 이어서)'), `wait`·`report --check` 도 같은 목록을 씀. 5시간 기준(선생님 12-14)은 그대로 — 12-15 11시 166 은 07:41 T100 때문에 12:41 까지 뒤로. ① KNOWHOW §2 '403' 줄.
- **남은 것**: ④ 바퀴가 끝난 뒤 들어온 결과 → 선생님 '가'(끝내기 전에 기다리기) → ISSUE-051. 풀리는 시각에 자동으로 다음 바퀴(나)는 안 함.
- **시험**: `test_idle_lists_stopped_account_once_usage_is_back`. 90 passed.
- → 노하우: KNOWHOW §2 '접속 거부(403)' 줄
- **관련 파일**: `foreman.py`(`idle_section`), `test_foreman.py`, `KNOWHOW.md`

### ISSUE-049: 바퀴 끝 보고 점검이 맞는 질문을 못 알아봐 세 번 돎 · questions 가 질문 앞을 잘라 보임 (2026-12-15 10:27 홈페이지 바퀴, 총괄 점검)
- **본 것**: 바퀴 끝 3분(10:27~10:30)에 `report --check` 5번·`questions` 3번. 보고 '선생님 판단' 줄 `- T101 D-10: …` 를 drafts 칸 **이름**(167)으로만 대조해 '[선생님 판단] … 까닭이 선생님 판단이 아님' — 까닭은 이미 맞았는데 문구가 그렇게 말해, 작업반장이 drafts 에 `- 제목:` 줄을 더하고 foreman.py 코드를 읽은 뒤에야 보고 줄을 `- 167: …` 로 고쳐 통과. 같이 `questions` 는 '선생님 판단: T101 D-10 입장 기준' 을 첫 '-' 까지 떼어 `167 — 10 입장 기준` 으로 보임(정규식이 '—'·'-' 형만 생각, ':' 형은 SKILL.md 가 권하는 모양). 그 사이 PowerShell `| python -` 로 넘긴 스크립트가 한글 보고 경로를 깨뜨려 `FileNotFoundError` 한 번.
- **고친 것**: `check_report` — 줄 앞 낱말이 칸 이름이거나 '선생님 판단' 칸 까닭에 들어 있으면 맞음, 아니면 "보고 줄을 `- <작업자>: …` 로" 까지 알려 줌. `judge_question` — '선생님 판단', 괄호, 바로 뒤 구분(`:`·`—`·`- `)만 뗌(`questions`·`send` 작전판 기록 둘 다).
- **그대로 남은 것**: 보고 '도구 문제'에 "164 … claude.ai 로그인/대화창을 쓸 수 없어" — 총괄 메모(크롬 프로필 ISSUE-108)가 바퀴가 끝난 뒤 들어가 못 읽음 → 이 보고 '상위 답'에 다시 적음, 다음 바퀴 `inbox` 에 뜸.
- **시험**: `test_check_report_flags_deferred_work_and_unmoved_knowhow` 에 T101 모양·`judge_question` 세 모양. 89 passed.
- → 노하우: KNOWHOW §2 '선생님 판단' 줄 고쳐 씀, PowerShell 한글 경로 줄 더함
- **관련 파일**: `foreman.py`(`check_report`·`judge_question`·`cmd_questions`·`cmd_send`), `test_foreman.py`

### ISSUE-048: 12-15 홈페이지 바퀴 점검 — 화면 조작 실패를 '로그인 안 됨'으로 받아 다른 작업자로 돌림, 도움말이 실패로 찍힘 (2026-12-15, 총괄 점검)
- **선생님 지시 → 나눈 것**: 09:37 한 바퀴 → T102 를 「대기」로 올려 168(09:50 ✉). 09:52 "3D 작품 떠 있는 부분 … 그 학생 작품을 보고 판단하고 고치는 것도 작업자에게 맡겨 보라" → 작업반장이 `look` 으로 제출작을 직접 5번 열어 봄(한 번은 따로 부른 `look` 이 기본 예시를 내보내 임시 파일 정리) → T122 등록 → 164 실패(10:04) → 167(10:05, 1분 만에 소진, 12:40 풀림) → 168(10:25, 진행 확인). T102 MR !73 검토는 163(10:10). 선생님 요청부터 실제 착수까지 33분.
- **헛쓴 것**: ① 164 실패를 문구대로 '로그인 안 됨'으로 믿음 — 실제는 복원 작은 창이 뜬 새 탭 창의 주소창 조작 실패(크롬 프로필 ISSUE-108). ② 바로 다음 167 은 1분 만에 소진 — T122 대화가 167·168 두 곳에 생김(167 이 풀린 뒤 이어 가면 겹침). ③ 대화 크기 90%(입력 누적 1,780만)까지 같은 대화에서 감 — `send --dry-run` 을 초안 고치며 164·168 에 각 3번, `--help` 실패 2번, `report --check` 가 '[보냄] sent.log 에 없음'으로 2번 되돌림. ④ 작품 판단까지 작업자에게 맡기라 했는데 작업반장이 직접 화면을 많이 봄(익명화 화면을 첨부해 넘긴 것은 좋음).
- **고친 것**: 매니저가 입력칸 전에 멈춘 실패엔 '글은 안 넣음' → `send` 가 그 경우를 따로 알림("로그인 화면이라는 말이 없으면 로그인 문제 아님 — 1분 뒤 같은 초안으로 다시 send"), `_recently_sent` 가 그 기록은 보낸 것으로 안 셈(전엔 실패도 7일 중복 막기에 걸려 `--resend` 가 있어야 했음). `foreman.py --help`·`chat --help` 등 도움말은 종료 코드 0(전엔 1, `chat --help` 는 '--help' 를 작업자 이름으로 읽음).
- **시험**: `test_send_guards_quota_and_repeat` 에 '글은 안 넣음' 기록. 89 passed.
- → 노하우: KNOWHOW §2 표 '맡기지 못함 — … 글은 안 넣음' 줄
- **관련 파일**: `foreman.py`(`_recently_sent`·`cmd_send`·`main`), `test_foreman.py`

### ISSUE-047: Codex 앱 대화 읽기(codex_log.py)와 '이어 갈지 새 대화일지' (2026-12-15, 선생님)
- **까닭**: 선생님 "cli 말고 코덱스 앱을 읽고 판단할 수 있는 것도 좋겠다 … 사용자 바꾸면(예: 샤한으로 로그인) 그대로 이어 할 수 있으니. 어떨 때는 새 대화보다 이전 대화에서 이어 가는 게 나을 것 같기도." 총괄은 그동안 앱 대화를 못 찾았다 — 앱도 `~\.codex\sessions` 에 쓰고 목록은 `~\.codex\state_5.sqlite` threads 표(제목·rollout_path·tokens_used).
- **고친 것**: `codex_log.py` — 목록(끝난 모양 끝남/사용량 끊김/도는 중, 대화 크기 = 마지막 요청 입력 ÷ `model_context_window`, 입력 누적, 명령 수)·`show`(선생님 말·작업반장 명령과 실패·마지막 말·이어 갈지 한 줄). 읽기만, 대화 글은 화면에만. SKILL.md '한 바퀴 = 새 대화'(045)를 '끊기면 계정 바꿔 같은 대화에서 이어서, 크거나 날이 바뀌면 새 대화'로 고침.
- **본 것(12-15 07:31 바퀴)**: 10분·명령 39번 뒤 사용량 끊김(다음 22일). 입력 414만 중 401만은 캐시 — 남은 양이 원래 적었던 것(선생님: 읽기에 2% 남짓 씀). 무료 계정은 rollout 에 남은 % 가 없어 "한 바퀴가 다 씀"은 판단 못 함. 대화 크기 끝에 54%(14만/25.8만). `send` 가 164 감사 글을 046 으로 막음 확인. 166 에게 'T100 이어가기'를 맡겼는데 T100 은 총괄이 손으로 합치고(!66) TASKS 를 늦게 고쳐 생긴 헛일 → `finish --no-merge` 로 T100·T37 기록, `note` 로 알림. 손으로 합치지 말고 `finish` 로(합치고 바로 기록).
- **남은 것**: 앱 대화를 총괄이 이어 쓰기·계정 자동 바꾸기는 util-ai-delegate `continue` 로(선생님 12-15).

### ISSUE-046: 할 일 없는 글 전송과 쉬는 작업자 미점검 (2026-12-15)
- **왜**: 홈페이지 바퀴에서 쉬는 작업자 5명에게 새 일은 0건이었고, 읽기만 조사한 뒤 감사·확인 글만 전송했다. 작업자는 새 지시 없이도 대기하므로 이런 글은 사용량과 `wait` 시간을 낭비한다. 작전판에서 작업반장이 「제안」을 「대기」로 올려 맡길 수 있다.
- **고친 것**: `no_ask` 로 금지 지시만 담긴 문구를 제거하고 실제 요청이 없는 글을 판별한다. `check_send` 가 기본 전송을 막고, `report --check` 가 이번 바퀴 할 일 없는 글·읽기 전용 글 수와 새 일을 못 받은 작업자를 표시한다. 매니저를 못 읽으면 노는 작업자 점검을 건너뛴다고 알린다.
- **시험**: `no_ask`, `check_send`, `assigned_count`, `cmd_check` 를 가짜 기록·매니저 상태로 확인한다. `python -m pytest -q skills/util-worker-foreman`.
- **관련 파일**: `foreman.py`, `test_foreman.py`, `SKILL.md`, `KNOWHOW.md`.

## 🟢 해결됨

- **총괄 보탬(12-15)**: 선생님 "무조건은 아니다" — 노는 작업자 경고는 보고에 「쉬게 둠: 이름 — 까닭」이 있는 사람은 뺌. `idle_section` 이 대기 없을 때 "그대로 둠" 이라 안내하던 것을 "적절한 제안을 대기로 올리거나 쉬게 둠 까닭" 으로 바꾸고, 올릴 만한 제안 3개를 보임(작전판 12-15: 작업반장이 화면·문서 제안을 대기로 올림, HomePage WORKER_GUIDE 5f76244). `no_ask` 에 해라·하자·진행해 따위 반말 지시도 넣음. 실제 07:10 보고 점검에서 07:15 글이 ⚠ 로 잡힘 확인.
### ISSUE-042: `drafts --help` 가 초안 파일을 수정함 (2026-12-13, ChatGPT 데스크톱 작업반장 바퀴)
- **증상**: `python foreman.py drafts --help` 를 확인하려고 했는데 옵션 처리 없이 `--help` 를 작업자 이름으로 넘겨 매니저 상태를 읽고 빈 초안 칸 여러 개를 추가함. 실제 전송은 없었고, 이번 바퀴에서 잘못 추가한 빈 칸은 제거함.
- **원인**: `cmd_drafts` 는 `--new` 와 `--group` 외 알 수 없는 옵션을 거르지 않았고, `--help` 도 일반 인자에서 제외할 뿐 도움말로 처리하지 않았음.
- **해결**: `-h`·`--help` 는 매니저·파일 조회 전에 사용법만 출력. 알 수 없는 옵션과 값 없는 `--group` 은 상태 조회·파일 쓰기 전에 실패 종료.
- **시험**: 가짜 경로·매니저 호출 금지 mock 으로 도움말·오타·그룹 값 누락이 파일을 만들지 않는지 확인하는 회귀 시험 추가.
- → 노하우: `KNOWHOW.md` §2 `drafts --help` 줄.
- **관련 파일**: `foreman.py`(`DRAFTS_USAGE`·`cmd_drafts`), `test_foreman.py`.

### ISSUE-040: `send --help` 가 승인 초안을 실제 전송함 (2026-12-13, ChatGPT 데스크톱 작업반장 바퀴)
- **증상**: 사용법을 확인하려고 `python foreman.py send --help` 를 실행했는데, `cmd_send` 가 `--help` 를 일반 옵션으로 제거하고 작업자 필터가 비었다고 판단해 승인된 초안을 실제 전송했다. 이 바퀴에는 답을 끝낸 172에게 완료된 MR !43 검토 요청이 중복 전송됨.
- **원인**: `cmd_send` 가 허용 옵션만 검사하지 않고, `--` 로 시작하는 모든 인자를 무시했다. 따라서 `--help`·오타도 무해한 옵션처럼 동작해 전체 승인 초안에 도달할 수 있었다.
- **해결**: `-h`·`--help` 는 drafts·매니저를 읽기 전에 전송 없이 사용법만 보여 주고, 알 수 없는 dash 옵션은 같은 지점에서 오류 종료. 허용 목록은 `--dry-run`, `--judged`, `--resend`.
- **시험**: 자동 시험은 아직 실행하지 않음. 변경 확인은 별도 요청 없이 가짜 상태 시험을 돌리지 않는 안전 규칙에 따랐다. `test_send_help_is_read_only` 및 `test_send_unknown_option_fails_closed` 형태의 가짜 상태 검사를 권장. 실제 `send` 는 사용하지 않음.
- → 노하우: `KNOWHOW.md` §2 에 `send` 옵션을 확인할 때 `--help` 는 도움말만 보이고 절대 발송하지 않아야 한다고 기록.
- **관련 파일**: `foreman.py`(`cmd_send`·`SEND_USAGE`), `KNOWHOW.md`.

## 🔵 진행 중

### ISSUE-045: GitLab 토큰으로 finish 직접 합치기 및 다음 바퀴 대화 초기화 (2026-12-15, 교사 요청)
- **원인**: 인증 없는 GitLab 조회는 `merge_status` 가 `unchecked` 인 채 남는다. 작업반장이 이를 보류로 판단해 MR 조회·웹 조작을 반복했고, 작업자에게 합치기를 부탁하는 왕복이 병목이었다. 작업 가지가 TASKS 표를 함께 고쳐 충돌도 반복됐다. 한 Codex 대화를 이틀 이어 쓰며 입력 2.3억 토큰을 썼다.
- **해결**: `.env` 의 `GITLAB_TOKEN`(api, 만료 2027-12-14)으로 `handoff.py` 가 GitLab MR 상태를 확인하고 직접 합친다. 키가 없으면 기존 작업자 경로. 다시 계산은 한 번만 부탁하고 그 뒤로는 그냥 읽는다(매번 부탁하면 429). 429 는 Retry-After 만큼 쉬고 세 번까지 다시. 충돌이 기록 파일뿐이면(`docs/TASKS.md` → main 판, `ISSUE_LOG.md`·`docs/worklog/` → 두 기록 모두) 가지에 최신 main 을 합쳐 풀고 강제 아닌 push 뒤 한 번만 다시(`fix_log_conflicts`). 다른 파일 충돌·CI 대기 등은 상태와 할 일을 안내하고 멈춘다. 한 바퀴는 새 대화에서(SKILL.md).
- **실제로 확인(12-15 총괄)**: 키로 다시 계산하자 홈페이지 MR 5개 중 4개가 `mergeable` — 이틀 보류는 신호 탓이었다. 선생님 지시로 !70·!66·!65 를 API 로 합쳤다. !69 는 !70 을 합치자 ISSUE_LOG.md 맨 위 기록끼리 충돌. 두 기록을 살려 가지에 올린 뒤 합쳤다(그때 429 한 번). 하나를 합치면 다음 MR 이 충돌로 바뀔 수 있으니 MR마다 다시 확인한다. 홈페이지 main 은 보호 가지 없음. `fix_log_conflicts` 는 가짜 원격 저장소로 실제 git 확인함.
- **남은 것**: !68(T108)은 !70 에 들어가 충돌 — 닫을지 선생님 판단. T99·T97·T100·T37 TASKS 상태는 아직 안 바꿈(다음 finish/바퀴).
- **시험**: 가짜 HTTP/API 및 monkeypatch 시험으로 키 헤더, 다시 계산 한 번, 429, 병합 요청, 기록 충돌 자동 풀기(한 번만), 다른 충돌·CI 중단, 토큰 없는 초안 경로, 키가 출력에 안 나옴을 확인.
- **관련 파일**: `handoff.py`, `test_handoff.py`, `SKILL.md`, `KNOWHOW.md`.

### ISSUE-044: 「한 건 맡기기」 자동화 — pick·track·finish — 요청 → 해 본 계정 찾기 → 맡기기 → 끝 확인 → 시험 → 합치기 → 배포 확인 (2026-12-14, 교사 "내가 요청하면 해 본 경험이 있는 클로드웹을 찾아서 시키고 머지까지 하고 확인하는 이런 거, 스킬로 자동화할 수 있나?")
- **까닭**: ISSUE-043(T120)에서 총괄이 이 흐름을 손으로 한 바퀴 돌았다. 새 스킬 대신 작업반장에 붙인다 — `send`·`wait`·`look`·`idle` 이 이미 있고 빈칸만 채우면 된다.
- **흐름과 나눔**(✅ 명령 / ⚠ 총괄 판단 / 🔶 반반):
  1. ✅ 해 본 계정 찾기 — 매니저 `chat_history`(대화 제목·프로젝트)를 낱말로 찾고 마지막 대화 5시간 안 계정은 뺌(ISSUE-043 2).
  2. ⚠ 일 정리 — 자료(지도서 등)를 읽어 저장소 정리 문서(`docs/…_PLAN.md`)와 TASKS 줄을 씀.
  3. ✅ 맡기기 — 정해진 글 틀: 읽을 문서 하나·작은 단계마다 가지에 저장·끝나면 MR·`[상태]` 한 줄. 4000자 안.
  4. ✅ 끝 확인 — 채팅 대신 **가지 커밋·MR 상태**를 공개 API 로 지켜봄(ISSUE-043 6, 채팅 감시가 끊김). 소진으로 멈추면 다음 계정에 이어받기로 넘김.
  5. 🔶 시험 — 공통 검사(가로 넘침·스크립트 오류·허브 링크·390px)는 자동, 정답 흐름은 총괄이 그 페이지에 맞게.
  6. ✅ 합치기 — 교사 PC 는 GitLab 로그인·키가 없음 → 커넥터 있는 작업자에게 sha 넣은 '합치기만' 글(ISSUE-043 6).
  7. ✅ 배포 확인·정리 — 운영 주소 파일 = main 파일 비교, `ci_quota_exceeded` 구분, TASKS 「선생님(⏳ 실기기)」·일지 「합침」.
- **만들 것**: `foreman.py pick <낱말>`(1), `foreman.py track <저장소> <T번호|MR>`(4), `foreman.py finish <MR>`(5 공통·6·7) + SKILL.md 「한 건 맡기기」 순서(총괄·작업반장 누구든 이 순서로).
- **못 하는 것**: 내용 판단(2, 5의 정답)은 총괄 몫. 총괄 세션이 꺼져 있으면 스스로 깨어나지 못함 — 요청은 Claude Code 창에서.
- **진행**: 선생님 "응"(12-14) → 만듦. `handoff.py`(pick·track·finish, foreman.py 가 부름) + `idle`/`wait` 이 5시간 안 활동 계정을 '놀고 있음'에서 뺌(ISSUE-043 할 일, 총괄 메모 12-14).
  - 실제 자료로: `pick 수행평가 html 페이지 홈페이지` → 맡길 수 있음 12 · 5시간 안 7(163·167·171 …) · 대기 4(164·한멜 …). 12-14 11:20 기준 시험값에서 164 는 08:54 '다시 시도' 때문에 '5시간 안'으로 나옴 — 그날 1분 만에 소진된 것을 미리 걸렀을 것.
  - `track 홈페이지 T120` → 가지는 합친 뒤 지워져 처음엔 못 끝냈음 → 제목 번호로 MR 찾기·TASKS 「선생님/완료」면 끝으로 고침 → 'MR !71 merged → 끝'.
  - `finish 홈페이지 71 --no-record` → 운영 파일 2개 = main, CI success. 공통 시험은 정상 페이지 통과·일부러 망가뜨린 페이지(가로 넘침 218px·스크립트 오류·허브 링크 없음) 모두 잡음.
  - 시험: `pytest skills/util-worker-foreman` 59 passed(test_handoff 10 — 5시간 판단·한도 다시 참·순위·원격 주소·TASKS 줄·합치기 글·idle 빼기·가짜 저장소에 record).
  - 두 번째 실제 요청(T123 쑥쑥1 OCR 답안지, 깃허브): `pick` → 176, 검사지 PDF 3개를 첨부해 맡김(크롬프로필 ISSUE-105·106 — 첨부가 대시보드에서 빠짐, 저장소 추가 허락 창) → 176 이 14:50 답·14:52 PR #285 → `track`(120초 간격)이 14:53 에야 알림, 선생님 "또 답 온 걸 모르네". 총괄 검토 뒤 gh 로 합침.
  - 고침: `track` 기본 40초(최소 20초), 깃허브는 이 PC 의 `gh auth token` 으로 물어 한도(로그인 없이 시간당 60번) 걱정 없음. `finish` 는 깃허브면 작업자 없이 `gh pr merge --match-head-commit` 으로 직접 합침. TASKS 상태를 바꿀 때 my-skills 의 'R · ' 같은 등급 머리는 남김(test_handoff 12 → 13).
  - 아직 실제로 안 돈 것: finish 의 '합치기만' 보내기 → 합쳐질 때까지 기다리기 → 기록 한 바퀴. 다음 실제 요청에서 확인.
- **모자란 것**: 선생님이 claude.ai 에서 손으로 친 대화는 매니저가 창을 그때 못 봤으면 활동으로 안 잡힘(프로젝트 페이지 '최근 항목'·대화 updated_at 을 매니저가 읽게 하면 메움 — 크롬 프로필 쪽 일).
- → 노하우: KNOWHOW §2 '일 맡길 계정 고르기'·'큰 일을 맡기자' 줄, SKILL.md '한 건 맡기기'

### ISSUE-043: 총괄이 한 건(홈페이지 T120 국어사전 연습 페이지)을 맡겨 보며 걸린 것 다섯 — 계정 고르기·프로젝트·소진·안 보내짐 (2026-12-14, 교사 "하나씩 작업하며 더 좋아지는 것 같다, 잘 남겨다오 작업반장이 이 기술을 쓸 수도")
- **한 일**: 선생님 요청 "지도서 PDF 로 홈페이지 사전 연습 html, 클로드 웹·ChatGPT 를 적절히". 총괄이 지도서 정리(`HomePage docs/DICTIONARY_PLAN.md`)·TASKS T120 을 올리고 claude.ai 작업자에게 맡김.
- **걸린 것과 한 것**:
  1. ChatGPT·Antigravity 위임(`util-ai-delegate`)이 둘 다 '모든 계정이 막힘' — 학교 PC 는 기본 계정만 등록(그 스킬 ISSUE-010). 지도서 정리는 총괄이 필요한 쪽만 골라 읽어 씀.
  2. 계정 고르기: 수행평가 HTML 해 본 계정은 매니저 `chat_history`(프로젝트·대화 제목)로 찾음 — Edge 한멜('깃랩 웹페이지 관리'). 그런데 한멜(아침에 한글 문서 일)과 이어받긴 164(`idle` 이 '놀고 있음'이라 함)가 새 대화 하나에 각각 5분·1분 만에 소진. 164 는 선생님이 시켜 둔 일이 있던 계정. → 선생님 기준: 마지막 대화 5시간 안이면 맡기지 않음. 활동 시각은 프로젝트 페이지 '최근 항목'에 보임(교사 캡처). **할 일**: `idle` 이 최근 5시간 활동 계정을 빼게(총괄 메모 12-14).
  3. `drafts --new` 는 계정이 마지막에 쓴 프로젝트로 감 → 원하는 프로젝트 대화로 먼저 goto.
  4. 매니저 글 한도 4000자 → 정리는 저장소 파일로, 지시는 짧게. `send <이름>` 로 내 칸만(168 승인 칸이 안 보낸 채 남아 있었음).
  5. 167 은 창 수 제한(크롬 ISSUE-103, 고침)으로 안 열리고, 열린 뒤엔 글만 입력칸에 남음(크롬 ISSUE-104, 고침) — 총괄이 UIA 로 보내기 단추를 눌러 시작.
  6. 167 이 MR !71 을 올리고 끝냈는데 총괄의 기다리기(Monitor)가 12:18 뒤로 소식이 없어 선생님이 먼저 알아챔. 총괄이 PC 에서 Playwright 로 6단계 60문제·390/820px 시험 통과 → 합치려니 교사 PC 에 GitLab API 키가 없고, 9222 Chrome·Aside 브라우저 둘 다 GitLab 로그아웃(API 401, Aside 에이전트는 크레딧 없음 402). 167 에게 sha 넣은 '합치기만' 짧은 글을 보내 합침.
- → 노하우: KNOWHOW §2 끝 다섯 줄 + 'MR 미리보기…' 줄(교사 PC 합치기 401)

### ISSUE-039: 같은 일의 다음 단계를 새 대화로 보냄 — 앞 대화에서 잇기 (2026-12-13, 교사 "174 를 새 대화에서 열었는데 기존 대화에서 하는 게 맞는 것 같다. 전에도 있었다, 고쳐야")
- **증상**: 174의 U1212-3 조사 보고 뒤 구현 단계를 새 대화로 열었다. 작업자가 앞 대화에서 다음 단계로 제안한 같은 일인데도 새 대화가 됨.
- **원인**: ISSUE-034 는 까닭이 있는지만 봤다. '별도 작업'이라는 표현만으로 새 대화 칸이 통과했고, 작업 번호가 같은지 비교하지 않았다.
- **해결**: 제목·보낼 글과 앞 대화 제목·마지막 답의 작업 번호를 비교해 겹치면 send 를 막고, 대화 길이 이유는 허용한다. `--new` 초안에도 앞 대화와 번호가 겹치면 경고를 넣는다.
- **시험**: `task_ids`, `same_task_new_chat`, `check_send` 검사와 util-worker-foreman 전체 pytest.
- → 노하우: 같은 작업 번호의 후속은 앞 대화에서 잇고, 대화 길이를 이유로 할 때만 새 대화를 허용한다.
- **관련 파일**: `foreman.py`, `test_foreman.py`, `SKILL.md`.

### ISSUE-038: `report --check` 가 보고 '보냄' 주장을 `sent.log` 와 대조하지 않던 문제 (2026-12-13)
- **증상**: 12-13 첫 ChatGPT 데스크톱 바퀴 점검 때 보고의 '보냄' 주장을 총괄이 손으로 sent.log 와 맞춰 봐야 했음 — 구조로 거르게.
- **원인**: `report <그룹> --check` 가 미룬 일·체크리스트·요령 이동과 drafts.md 보냄 줄 누락(`unmarked_sent`)만 보고, '## 한 일'의 `보냄:` 줄과 `sent.log` 의 실제 전송 성공 여부를 대조하지 않았다.
- **해결**: ① `sent_since(since)` 가 `sent.log` 에서 지난 보고 이후(없으면 최근 3시간) 블록의 작업자별 성공 여부(한 번이라도 `✉` 성공이고 '보내지 못했습니다'가 아니면 `True`)를 뽑는다. ② `check_sent_claims(text, sent)` 가 '한 일'의 `보냄:` 줄에서 괄호 앞 작업자 이름을 뽑아(`없음` 제외) `sent.log` 에 없거나 실패·확인 못 함만 있으면 `⚠ [보냄]` 경고를 낸다(보고에 없는 다른 그룹 작업자는 제외). ③ `cmd_check` 에서 `found` 앞쪽에 합친다.
- **시험**: `python -m pytest -q skills/util-worker-foreman` (39 passed). `test_check_sent_claims`(맞음·없음·실패)와 `test_sent_since_and_cmd_check`(`tmp_path/sent.log`·`cmd_check`)로 확인.
- → 노하우: `KNOWHOW.md` §2 표(기존 `report --check` 줄에 '[보냄] sent.log 에 없음/실패' 합침)
- **관련 파일**: `foreman.py`(`sent_since`·`check_sent_claims`·`cmd_check`), `test_foreman.py`(`test_check_sent_claims`·`test_sent_since_and_cmd_check`).

### ISSUE-037: drafts.md 의 '보냄' 줄이 지워져 같은 지시가 다시 나갈 뻔함 (2026-12-13, ChatGPT 데스크톱 작업반장 첫 바퀴 뒤 총괄 점검)
- **증상**: 투자 바퀴(04:55~04:58)에 170·171·169 에게 보낸 것이 `sent.log` 에는 '✉ 답을 보냈습니다'로 남았는데, drafts.md 에는 170 칸이 `승인: [x]` 인 채 `- 보냄:` 줄이 없고 171·169(b49bd…) 칸은 아예 없었다. 같은 바퀴 05:02·05:09 의 167 보냄 줄은 남아 있었다. 3시간(ISSUE-036 막이)이 지나면 다음 `send` 가 170 에게 같은 글을 또 보냈을 것이다.
- **원인**: `send` 는 보낼 때마다 drafts.md 에 보냄 줄을 쓴다. 그 뒤 작업반장이 파일을 손으로 고치면서 보내기 전에 읽어 둔 옛 내용으로 통째로 다시 쓴 것으로 보인다(대화는 총괄이 못 봄 — 추정).
- **해결**: ① `_recently_sent` 가 40자 넘는 글은 7일 동안 같은 작업자에게 다시 안 보낸다(짧은 '계속'은 3시간 그대로). ② `report --check` 가 '승인 [x]·보냄 줄 없음·sent.log 에 같은 글' 칸을 ⚠ 로 짚는다(`unmarked_sent`). ③ SKILL.md 순서 5 에 'drafts.md 는 칸 안 줄만, 보냄 줄 있는 칸은 안 지움'. 170 칸 보냄 줄은 sent.log 로 되살림.
- **시험**: `python -m pytest -q skills/util-worker-foreman` (37 passed). 실제 데이터에서 `report 투자 --check` 가 170 을 짚고, 되살린 뒤 통과.
- → 노하우: `KNOWHOW.md` §0 표('send 가 결과 확인 못 함' 줄 고침, '[drafts] 보냄 줄 없음' 줄 추가)
- **관련 파일**: `foreman.py`(`_recently_sent`·`unmarked_sent`·`cmd_check`), `test_foreman.py`(`test_send_guards_quota_and_repeat`), `SKILL.md`.

### ISSUE-036: 사용량 대기 중인 169에 같은 T2 지시가 15번 나감 (2026-12-12, 외출 반복 중 away-작업반장(안티그래비티), 교사 "169 클로드는 난리가 났는데?")
- **증상**: 투자 보고(17:19)에 "drafts.md 에 169 이력이 여러 개 있는 상태에서 이름으로 보내기해 같은 T2 지시가 15회 발송"이라고 적혀 있다. 169는 사용량 대기 중(21:50 풀림)이었다.
- **원인**: ① `check_send`는 **닫힌** 창만 사용량 대기(`open_blocker`)를 봤다. 열린 창이면 대기 중이어도 보냈다. ② 대기 중이라 답이 안 오면 결과가 '확인 못 함'이 된다. 그러면 '보냄' 표시를 일부러 안 남기는데(ISSUE-019), 그래서 다음 `send 169`가 같은 초안을 또 보냈다. ③ `send <이름>`은 그 이름의 승인된 초안을 **모두** 보냈다.
- **해결**: 열린 창이라도 사용량 대기면 보내지 않는다. 한 번의 `send`에서 작업자마다 하나만(맨 아래 초안) 보낸다. `sent.log`에 3시간 안에 같은 작업자·같은 글이 있으면 다시 보내지 않는다(정말 안 갔으면 `--resend`).
- **시험**: `python -m pytest -q skills/util-worker-foreman` (37 passed).
- **남은 일**: 21:50 이후 169 대화를 하나만 남기고 정리한다(중복 지시는 회수할 수 없음). 다음 바퀴 작업반장이 이 일을 받는다.
- → 노하우: `SKILL.md` '고칠 때'
- **관련 파일**: `foreman.py`(`check_send`·`cmd_send`·`_recently_sent`), `test_foreman.py`(`test_send_guards_quota_and_repeat`).

### ISSUE-035: 응답 멈춤(`kind=stopped`) 창이 잔여 `status`('보낸 뒤 대기'·'답하는 중') 때문에 `send`·`--new` 에 막히던 문제 (2026-12-12, 작업반장 수정)
- **증상**: `1427`('풀림 — 내 메시지에 답이 없어요', `status: 보낸 뒤 대기`, `can_reply: True`)에 '계속'을 보내려거나 `172`('14분째 그대로 — 응답이 멈춘 듯', `status: 답하는 중`, `can_reply: False`)를 `--new` 로 다시 맡기려 하면 `check_send()` 가 `지금 답하는 중 — 끝난 뒤에` 로 막음.
- **원인**: `foreman.py` `check_send()` 가 `kind_of(card) == "stopped"` 이고 `pause` 가 비어 있는(사용량 소진이 아닌) 경우를 구분하지 않고 `status in ("답하는 중", "보낸 뒤 대기")` 를 무조건 차단함.
- **해결**: `kind_of(card) == "stopped"` 이고 `not card.get("pause")` 인 경우, `NEW_CHAT` 이거나 `can_reply is not False` 면 `check_send()` 가 통과하도록 수정(`can_reply is False` 인 기존 대화 reply 는 기존대로 차단).
- **시험**: `python -m pytest -q` (36 passed).
- → 노하우: 없음(`check_send` 조건 보완)
- **관련 파일**: `foreman.py`(`check_send`), `test_foreman.py`(`test_stopped_card_allows_unblocked_send_and_new_chat`).

### ISSUE-034: 필요 없이 새 대화로 맡김 — 기본은 앞 대화에 잇기, 새 대화는 까닭이 있어야 보냄 (2026-12-12, 교사 "필요없이 새대화로 연게 많다, 구조를 고쳐야")
- **증상**: 12-12 아침 `--new` 5건 중 2건이 앞 대화에 넣을 일 — 162 06:51(그 대화에서 162가 제안한 후속 점검), 은정 07:36(질문이 나온 「투자관리시트 사고체계」가 아니라 새 대화로 선생님 결정 전달).
- **원인(구조)**: ① 워크플로·`idle` 안내·SKILL.md 가 놀고 있는 작업자 = `--new` 로 가르침(+ 총괄 메모가 '새 대화로 시험해 보라') ② 은정 질문이 '선생님 판단' drafts 칸이 아니어서 결정을 돌려보낼 칸이 없음 ③ 새 대화를 열지 따지는 단계가 없음.
- **해결**: `--new` 칸에 '새 대화인 까닭' 줄 — 비었거나 안내문 그대로면 `check_send` 가 막음. 까닭·근거에 '선생님 결정/판단'이 있으면 새 대화로 못 보냄(질문이 나온 대화에 `judge`). 워크플로 2·SKILL.md(원칙 3·5, 놀고 있는 계정, ✅ 기준)·`idle` 안내를 '기본은 앞 대화에 잇기, 다른 일일 때만 새 대화'로.
- **시험**: `test_new_chat_needs_reason`, `test_new_chat_draft_is_sent_as_new_chat_and_idle_lists_free_workers_with_tasks`(까닭 채움).
- **남은 것**: 작업자의 옛 대화(마지막 대화가 아닌)로 보내는 길은 없음 — 열린 창은 지금 보는 대화에만 보냄. 필요하면 다음에.
- → 노하우: 없음(규칙은 SKILL.md)

### ISSUE-033: 작업반장 원칙 7줄 — 규칙 목록 위에 '왜'를 두고 매 바퀴 brief 맨 위에 (2026-12-12, 교사 "체크도 좋은데 큰 방향성을 알게 — 사용자 판단이 병목이니 효율적으로 분배, 할 수 있는 건 최대한 다")
- **경위**: 규칙은 늘었는데 처음 보는 상황에선 소극적으로 판단(170 '보고만' 등). 살펴보니 SKILL.md 초안 기준에 "'응답이 멈춘 듯'이면 보고만"이라는 규칙이 있었음 — 작업반장은 규칙대로 한 것.
- **바꿈**: SKILL.md 맨 앞에 '작업반장 원칙'(병목은 선생님 · 할 수 있는 건 다 · 선생님께는 고르기만 · 답 기다리며 멈추지 않기 · 놀거나 멈춘 작업자는 낭비 · 애매하면 되돌릴 수 있나로 · 같은 문제 두 번 없이). 규칙은 원칙의 예, 어긋나면 원칙을 따르고 보고. `principles()` 가 그 절을 읽어 `brief` 맨 위에(원본은 SKILL.md 한 곳). '멈춘 듯 → 보고만' 규칙은 '계속' 한 줄 → 그래도면 `--new` 로. 워크플로 첫 줄도 원칙부터. 점검 ⚠ 에 원칙 번호.
- **시험**: `test_principles_come_from_skill_md`.
- → 노하우: 없음(원칙은 SKILL.md)

### ISSUE-032: `report <그룹> --check` — 총괄 메모로 짚던 것을 작업반장이 바퀴 끝에 스스로 거름 (2026-12-12, 교사 "구체적으로 시키면 하겠지만, 구조가 생각한 대로 움직이게 짜여야")
- **경위**: 12-12 07시 바퀴는 규칙(ISSUE-031)을 대체로 따랐지만 '170 응답 멈춤 — 보고만', 'P9 PC 실행 다음 바퀴'처럼 할 수 있는 일을 미뤘고, 그 전 바퀴는 '요령에 옮김'이라 적고 안 옮김. 매번 총괄이 메모로 짚어야 했음.
- **해결**: `check_report` — ① 안 읽은 총괄 메모 ② 남은 일·도구 문제에서 'PC 확인·보고만·응답 멈춤·다음 바퀴 확인' 류인데 까닭(막힘·사용량·일하는 중 등)이 없는 줄 ③ 체크리스트에 손으로만 되는 것이 아닌 줄 ④ '배운 것'에 knowhow·KNOWHOW 라 했는데 지난 보고 뒤 그 파일이 안 바뀜 ⑤ 배운 것 '없음'인데 도구 문제에 실패 ⑥ 선생님 판단에 적은 작업자의 drafts 칸 까닭이 '선생님 판단'이 아님(questions 에 안 나옴) ⑦ 지난 보고 '상위 답'을 늘어놓아 했는지 맞춰 보게. 보고 양식 안내·SKILL.md 9·워크플로 5 에 '⚠ 없을 때까지'.
- **시험**: `test_check_report_flags_deferred_work_and_unmoved_knowhow`. 12-12 07시 실제 보고 셋에 돌리면 총괄이 손으로 짚은 두 가지(P9·170)만 ⚠.
- → 노하우: 없음(쓰는 법은 SKILL.md 9)

### ISSUE-031: 선생님 체크리스트를 줄임 — 화면·PC 실행 확인은 작업반장이 직접 (2026-12-12, 교사 결정)
- **경위**: 12-12 06시 바퀴 보고에서 체크리스트에 '3D 공작소 확인', '투자 분위기 수집 명령 한 번 따라 해 보기'가 올라옴. 교사: "작업반장이 직접 열어서, 커맨드 창 열어서 직접 할 수 있으면 좋겠다."
- **바꿈**: `SKILL.md` 역할 절에 '확인은 체크리스트에 올리기 전에 직접 한다'(`look` 교사·학생 둘 다, PC 명령은 명령창에서 직접) 줄, 워크플로 3단계도 같이. 체크리스트에는 손으로만 되는 것(3D 실물 출력 등)·학생 화면 바꾸는 단추·막힌 것만.
- **PC 환경(총괄이 함)**: 시스템 Python 3.11 에 `websockets` 설치(보고서 '없어서 기본 python 사용' 해소). 9222 Chrome 에 1427(Profile 1) 창을 열어 둠 — `look --account 1427` 로 3D 공작소 학생 화면·도장 시작 확인됨. 안티그래비티는 이 창을 닫지 않는다(SKILL.md '대리 확인').
- → 노하우: 없음(규칙은 SKILL.md 역할 절)


### ISSUE-029: 놀고 있는 계정에 새 대화로 일 맡기기 — `idle`, `drafts --new` (2026-12-11, 교사 요청 "한 대화 끝까지 이어 하고, 끝나면 새 채팅으로 또 맡기고, 사라지는 토큰이 없도록")
- **까닭**: 작업반장은 열린 대화에 답만 할 수 있었다 — 일이 끝난 작업자에게 새 일을 주려면 같은 긴 대화에 이어 써야 했고(사용량을 크게 먹음), 사용량이 남았는데 쉬는 계정은 아무도 챙기지 않았다.
- **해결**: 매니저 현황판 동작 `new_chat`(크롬 프로필 ISSUE-094, 그 창 그룹 프로젝트에 새 대화 + 첫 메시지 — 기존 `run_assign`). `drafts <이름> --new` 가 '대화: 새 채팅'·'제목:' 칸을 만들고 `send` 가 그 칸이면 `new_chat`(닫힌 창은 열기만, 결과 '첫 메시지를 보냈습니다'를 보냄으로). `idle`(그리고 `wait` 끝)이 작전판 있는 그룹의 놀고 있는 작업자(사용량 대기·일하는 중·질문 아님)와 작업표의 아무도 안 맡은 대기·검토를 보임. SKILL 순서 6-1·초안 기준 '✅'에 새 대화 원칙.
- **아직**: '끝까지/적당히' 고르기, 새 대화 인수인계 자동 붙이기(2단계). 실제 새 대화 보내기는 다음 바퀴에서 처음 — 프로젝트를 못 찾으면 매니저가 '맡기지 못함 — 까닭'을 남김.
- **시험**: `test_new_chat_draft_is_sent_as_new_chat_and_idle_lists_free_workers_with_tasks`.
- → 노하우: 없음(SKILL.md 순서 6-1·초안 기준)
- **관련 파일**: `foreman.py`(NEW_CHAT·draft_block·add_drafts·check_send·open_card goto·cmd_send·idle_section·cmd_idle·cmd_wait), `SKILL.md`, 크롬 프로필 `dashboard.py`·`chrome_profiles.py`.

### ISSUE-028: 한 바퀴 안에서 답이 오면 또 답함 — `wait` (2026-12-11, 교사 요청 "한 바퀴 돌 때 답변을 보고 또 답변을 써 주는 것도 되면 좋겠다")
- **까닭**: 바퀴가 `send` 로 끝나서, 보낸 작업자가 몇 분 뒤 답을 끝내도 다음 바퀴(선생님이 다시 부를 때)까지 놀았다.
- **해결**: `wait` — drafts.md '보냄' 시각으로 최근 3시간 안에 보낸 작업자를 골라, 20초마다 현황판을 보며 하나라도 바쁨(답하는 중·보낸 뒤 대기)이 끝나면 끝난 것·아직 일하는 것을 보이고 멈춤(최대 15분, `--max`). 보낸 직후엔 '끝남'으로 보일 수 있어 바쁜 걸 못 봤으면 90초는 기다림. 알린 작업자는 `data_dir/wait_seen.json` 에 (보낸 시각) 적어, 새로 보내기 전엔 다시 안 알림. SKILL 순서 6-1 되풀이, 전체 한 바퀴는 모든 그룹에 보낸 뒤 그룹 없이 `wait`.
- **시험**: `test_wait_returns_when_a_sent_worker_finishes_and_not_twice`, `test_wait_with_nothing_sent_says_finish_round`.
- → 노하우: 없음(SKILL.md 순서 6-1)
- **관련 파일**: `foreman.py`(is_busy·recent_sent·wait_targets·finished_line·cmd_wait, parse_drafts 'sent_at'), `SKILL.md`.

### ISSUE-027: 닫힌 작업자도 저절로 칸을 만들고 send 가 열어서 보냄 (2026-12-11, 교사 요청 "그룹 내에서 크롬 프로필 안 열린 작업자도 잘 열고 시키면 좋을텐데")
- **본 것**: 12-11 17시 전체 한 바퀴에서 홈페이지 165(닫힘 · 끝남 · 사용량 대기 아님)를 건너뜀. 지침 2번(ISSUE-021)은 '닫힌 ✅ 도 열어 다음 일'인데 도구가 따라오지 않았다 — `drafts --group` 은 닫힌 ❓ 만 칸을 만들고, `send` 는 닫힌 창을 'open 먼저'로 거절. 작업반장은 도구가 낸 칸만 처리한다.
- **해결**: `add_drafts` 가 사용량 대기(`open_blocker`)가 아닌 닫힌 ❓·✅ 도 칸을 만듦. `send` 는 닫힌 창이면 `open_card`(매니저 '열기' → 그 대화로) 뒤 다시 `check_send` 하고 보냄, 대기 중이면 열지 않음. `--dry-run` 은 '창을 열고 보낼 수 있음'. `open` 명령도 같은 `open_card` 를 씀.
- **시험**: `test_send_opens_closed_worker_then_sends_but_not_while_usage_waits`, 기존 칸 개수 시험 3개 고침.
- **검토(reviewer)로 더 고침**: 대화 주소 없는 칸은 창을 열기 전에 막음, 창은 열렸는데 그 대화로 못 옮기면 '초안 고치지 말고 open 뒤 다시 send'.
- **남은 걱정(못 봄)**: `recent` 는 공유 설정이라 다른 PC 가 지금 쓰는 계정일 수 있음 — 닫힌 ✅ 까지 저절로 열어 보내게 되며 그 PC 대화에 글이 들어갈 수 있다. 실제로 겹치면 `recent.seen` 이 최근인 것은 열지 않게.
- → 노하우: 없음(도구가 저절로 함 — SKILL.md 사용법·순서 2·5)
- **관련 파일**: `foreman.py`(add_drafts·check_send·open_card·cmd_open·cmd_send), `SKILL.md`(사용법·순서 2·5).

### ISSUE-026: 깃허브 첫 바퀴(ChatGPT 데스크톱) 점검 — 선생님 개인 대화에 답 초안, 총괄이 Codex 대화를 직접 읽음 (2026-12-11, 교사가 답을 복사해 옴)
- **까닭**: 깃허브 그룹 '소연'(Profile 5) 마지막 대화가 선생님 개인 소설 합평 정리였는데, 작업반장이 '선생님 판단' 초안을 만들어 여쭘. 보낼 글도 작업자에게 하는 말이 아니라 원고 쓴 사람에게 하는 말("제가 읽고 의견을 드리는…")이라 그대로 가면 대화가 꼬임. 그 계정은 선생님이 직접 쓰는 대화 — 작업반장이 낄 자리가 아님.
- **해결**: SKILL '중간 관리자의 순서' 2 에 "그룹 저장소 일이 아닌 대화는 초안·여쭙기 없이 건너뛰고 보고에 한 줄". 이번 소연 초안은 보내지 않음(상위 답).
- **곁들여**: 선생님이 "ChatGPT 데스크톱 답은 복사해야 하나" — 아님. Codex 대화는 `~\.codex\sessions\YYYY\MM\DD\rollout-*.jsonl` 에 평범한 JSON 으로 남아 총괄이 읽음(Antigravity 는 ISSUE-024 의 transcript.jsonl).
- **잘한 것**: `chat` 이 비어 있던 175·176 에는 짐작해서 보내지 않고 '읽기 실패'로 남김. 남은 틈: 선생님이 PC 를 쓰는 중이면 매니저가 3초 손 뗌을 기다리다 60초가 넘음 — 다음 바퀴에 한 명씩 다시.
- → 노하우: `KNOWHOW.md` §3(Codex 대화 위치), `SKILL.md` 순서 2 한 줄
- **관련 파일**: `SKILL.md`, `KNOWHOW.md`, 보고 `깃허브-20261211-1222`

### ISSUE-025: 깃허브(my-skills) 그룹 작전판 — 작업반장은 ChatGPT 데스크톱(계획), 따로 도는 그룹 (2026-12-11, 교사 요청)
- **배경**: 매니저에는 '깃허브' 그룹(claude.ai 7명, 저장소 my-skills)이 있었지만 작전판·요령이 없어 바퀴가 건너뜀. 선생님 말씀: 스킬이 많아 포괄적이어야, 수업 비서가 우선이나 다른 일도 필요, Claude Code 가 가장 많이 일하는 곳, 나눌 수 있으면 나눠 토큰 아끼기. 작업반장은 ChatGPT 데스크톱(계획, Antigravity 도 가능)이고 그 작업반장이 직접 하는 일도 많음.
- **정한 것(총괄)**: ① 작업반장은 TASKS 를 읽고 일을 고르지 않는다 — my-skills 는 `claim_task.py --next`·`work_status.py`·`pr_queue.py` 가 이미 나눔. 작업자 답은 대부분 "`--next`" 한 줄. ② 답할 때는 그 스킬 폴더만 읽음. ③ 반장 바퀴와 직접 작업은 대화를 나눔, 다른 작업반장의 전체 한 바퀴에서는 건너뜀(작전판 '담당'). ④ 직접 작업은 P 등급 — 막힌 S8 의 교사 PC 확인, `TEACHER_TODO.md` 중 기계로 볼 수 있는 것, 그다음 `--next`. 원래 폴더 브랜치는 안 바꾸고 자기 worktree.
- → 노하우: OneDrive 작전판·그룹 요령 `깃허브`, `SKILL.md` 중간 관리자 순서(ChatGPT 데스크톱 첫 말·따로 도는 그룹), `.agents/workflows/worker-foreman.md` 한 줄
- **관련 파일**: `SKILL.md`, `../../.agents/workflows/worker-foreman.md`

### ISSUE-024: 12-11 11시 바퀴 점검(총괄) — 선생님께 넘긴 일 중 작업반장이 할 수 있던 것 (2026-12-11, 교사 요청 "오늘 한 것 보고 검토 및 개선")
- **잘한 것**: 총괄 메모 읽고 `inbox --done`, 9222 자동 켜짐 보고에 한 줄, 닫힌 ✅(167·168·169)에도 다음 일, `chat` 이 비어도(168) 저장소 일지로 상태를 보고 보냄, '도구 문제' 칸을 채움.
- **고칠 것 1 — 체크리스트로 넘긴 것**: ① 홈페이지 "GitLab 파이프라인 실패 로그·CI 분 확인"을 선생님께 넘김. 저장소가 공개라 `curl --ssl-no-revoke "https://gitlab.com/api/v4/projects/<id>/pipelines/<pid>/jobs"` 한 번에 `failure_reason: ci_quota_exceeded`(무료 CI 분 소진, 12-09 23:41 부터)가 나옴. ② 투자 "병합 뒤 `fetch_sentiment.py` 실제 수집 확인"은 작업반장이 돌릴 PC 명령(SKILL '작업자가 부탁한 PC 명령').
- **고칠 것 2 — 주소 짐작**: `look https://changsu4231.vercel.app/…` → 404 `DEPLOYMENT_NOT_FOUND`. 운영 주소는 작전판 5번(`homepage-one-khaki-31.vercel.app`)에 있었음.
- **고칠 것 3 — 되묻기**: 선생님 "167은 어찌할까"에 선택지 두 개로 되물음(추천이 작전판 안). 선생님 한 번 더 답해야 했음.
- **고칠 것 4 — 볼트 경로**: 이 PC(DESKTOP-75CHOPF) 매니저 설정 `group_repos.옵시디언` 이 교사 PC 경로 하나뿐이라 작업표 '못 읽음'. 요령(ISSUE-090 `;` 후보)은 있었는데 설정에 안 넣음 → 총괄이 `…\GitHub\leechangsu;…\obsidian-vault` 로 고침.
- **곁들여**: 이 PC curl 은 `CRYPT_E_NO_REVOCATION_CHECK` 로 실패 → `--ssl-no-revoke`. Antigravity 대화의 명령·출력까지는 `brain\<id>\.system_generated\logs\transcript.jsonl`(평범한 JSON)이 더 쉬움.
- → 노하우: `KNOWHOW.md` §2(CI 실패·curl·404 세 줄)·§3(transcript.jsonl), `SKILL.md` 여쭙기·체크리스트 한 줄씩, OneDrive 그룹 요령 홈페이지(운영 주소·CI 분)
- **관련 파일**: `SKILL.md`, `KNOWHOW.md`, 보고 `홈페이지-20261211-1104`·`투자-20261211-1106`·`옵시디언-20261211-1107`

### ISSUE-023: 두 PC 작업반장 간 drafts.md·sent.log 안전 공유 제안 (2026-12-11, 작업반장 제안 · 교사 요청 "가능하면 안전하게 공유")
- **배경**: 현재 `groups\`(작전판·그룹 요령·바퀴 보고)는 OneDrive(`95. 개인\my-skills-data\util-worker-foreman\groups\`)로 두 PC가 공유하지만, `내 문서\my-skills-data\util-worker-foreman\`의 `drafts.md`·`sent.log`·`briefs\`·`looks\`는 로컬 PC에만 남음. 특히 작전판 없는 그룹(`Edge · 개인`, `소연` 등)의 미결 `선생님 판단` 칸이나 진행 중 초안은 다른 PC로 옮기면 이어받기 어려움.
- **제안 (분리 공유안 — 총괄 검토·결정 필요)**:
  1. **`drafts.md`·`sent.log`만 OneDrive 공유**: `OneDrive\95. 개인\my-skills-data\util-worker-foreman\`(예: `plans_dir`의 부모 폴더 또는 중앙 `.env` `UTIL_WORKER_FOREMAN__SHARED_DATA_DIR`)로 옮겨, 두 PC에서 `questions`·`judge`·전송 이력을 그대로 이어받음.
  2. **`briefs\`·`looks\`는 로컬 유지**: 학생 화면 사진(`looks\`)과 전체 대화 발췌(`briefs\`)는 학생 이름·민감 정보가 섞일 수 있고 용량이 크므로 계속 로컬(`내 문서`)에 둠.
  3. **대안(구조 변경 없이)**: `drafts.md` 이동 없이, 작전판 없는 그룹의 미결 `선생님 판단`만 OneDrive `groups\미결_질문.md` 등에 요약해 두는 방식.
- **제약 및 주의사항**:
  - **동시 편집 충돌**: 두 PC에서 동시에 `drafts`·`send`·`judge`를 돌리면 OneDrive 충돌 복사본(`drafts-PC이름.md`)이 생길 수 있음 → 한 번에 한 PC에서만 실행.
  - **개인정보 분리**: `drafts.md`·`sent.log`에는 학생 실명·민감 원문을 적지 않는 기존 원칙 유지(개인 OneDrive `95. 개인`만 사용, 공개 Git 저장소에는 절대 넣지 않음).
  - **프로필·창 상태 차이**: 대화 URL(`claude.ai/chat/...`)은 두 PC에서 동일하나, 창 열림(`hwnd`)·프로필 키(`Profile N`)는 PC마다 다를 수 있어 `send` 전 `open` 또는 `find_card` 매칭 확인이 필요함.
- → 노하우: 없음(총괄 검토 후 구현 시 `SKILL.md` § 준비·`KNOWHOW.md` 갱신)
- **관련 파일**: `foreman.py`(`drafts_path`·`sent.log`), 중앙 `.env`, `SKILL.md`.

### ISSUE-022: 총괄 ↔ 작업반장 답을 선생님이 복사해 옮기지 않게 — agy_log · note/inbox (2026-12-11, 교사 요청 "서로서로 복붙해오고 복붙해주고가 되면 매우 편해질 것")
- **까닭**: 선생님이 Antigravity(작업반장) 답을 Claude Code 에, Claude Code 답을 Antigravity 에 손으로 붙여 넣고 있었다.
- **해결**: ① `agy_log.py` — Antigravity 가 남긴 대화 파일(SQLite + protobuf)을 읽기 전용으로 열어 선생님 말·작업반장 답(·`--tools` 명령)을 보임. 제목에 Foreman·작업반장이 든 최근 대화가 기본. ② `foreman.py note "…"`(총괄이 씀) → OneDrive `groups\총괄_메모.md`, `inbox [--done]`(작업반장이 읽음), 안 읽은 메모는 brief 맨 위. 작업반장은 바퀴 처음·선생님 답 쓰기 전에 `inbox`.
- **남은 틈**: Antigravity 는 말을 걸어야 움직이므로 선생님이 "총괄 메모 봐" 한마디는 해야 함. Antigravity 입력창에 직접 쳐 넣는 방식은 선생님 화면을 건드리고 깨지기 쉬워 안 함.
- **시험**: `test_upper_notes_unread_then_done`, `test_agy_log_reads_teacher_and_model_text_from_protobuf`(처음엔 글 먼저 읽기라 짧은 안쪽 묶음을 놓쳐 실패 → 묶음 먼저로 고침).
- **보내는 쪽이 넣어 주기(push) 시도 — 미완**(교사 "읽어오는 주체뿐 아니라 보내주는 주체까지 각자"):
  - 총괄 → 작업반장: `agy`(`%LOCALAPPDATA%\agy\bin\agy.exe`) `-p "…"` 는 exit 0 인데 빈 출력. `--log-file` 로 보니 `neither PlanModel nor RequestedModel specified. You must specify a valid model.` → `--model` 필요. `agy models` 는 `Please sign in to view available models. Launch the CLI without arguments to sign in.` — CLI 로그인 안 됨.
  - 더 큰 벽: `agy conversations list` 는 CLI 전용 대화 3개뿐, IDE 대화(87개, 작업반장 f136aef4…)는 없음 → **CLI 로는 열려 있는 Antigravity 창 대화에 넣을 수 없다.** 남은 길: Antigravity 데몬(`daemon/hub_1083.json`, 1083 포트·csrfToken)의 대화 보내기 API 를 찾기(미확인), 또는 CLI 로그인 후 작업반장을 CLI 대화로 따로 돌리기(창에는 안 보임).
  - 작업반장 → 총괄: VS Code 의 Claude Code 대화창에 넣을 방법 없음. Claude Code 가 켜져 있는 동안 `총괄_메모`·Antigravity db 변경을 지켜보다 깨는 방식(Monitor)만 가능.
  - 시험 중 생긴 CLI 대화 2b15542c·5edd5953(빈 시험)은 지워도 됨.
- → 노하우: `KNOWHOW.md` §3(총괄 ↔ 작업반장)
- **관련 파일**: `agy_log.py`, `foreman.py`(note·inbox·cmd_brief), `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-021: 12-11 바퀴 점검(총괄) — 닫힌 ✅ 건너뜀, '다음'은 누가, 보냄 확인 시간, 배운 것 계속 '없음' (2026-12-11, 교사가 대화 첨부)
- **닫힌 ✅ 건너뜀**: 홈페이지 167(MR 검토 담당)·168 이 닫혀 있다고 안 봄 — 선생님 "켜지진 않았는데 너가 보면 좋았을 텐데". → SKILL 순서 2 에 '닫힌 ✅·검토 담당도 남은 일이 있으면 연다'.
- **Edge · 개인 '다음'**: 작업반장이 보낸 게 아니라 매니저 '소진된 것 모두 이어서'(12-11 00:40:14 '② 계속 일괄 진행 — '다음' 보냄'). 작업반장은 "제가 안 했다"까지만 답함 — 누가 했는지는 매니저 automation.log 로 찾을 수 있다. → KNOWHOW §2.
- **보냄 확인 시간**: 매니저 `when_idle` 은 손 떼기를 최대 60초 기다리는데 `send` 도 60초만 기다려, 막 보낸 것을 '확인 못 함'으로 보고 ISSUE-019 대로 다시 보내면 두 번 갈 수 있음 → `send` 기다림 100초.
- **배운 것**: 07:42 세 보고 모두 '배운 것·도구 문제: 없음'인데 1427(Profile 3) 창이 없어 학생 화면 확인을 못 함, '보냄 확인 못 함' 재전송이 있었음. 총괄이 그룹 요령·KNOWHOW 에 대신 옮김. 다음 바퀴부터 지켜지는지 볼 것.
- → 노하우: `KNOWHOW.md` §2('다음'이 혼자 보내짐 · '결과 확인 못 함'), 홈페이지 그룹 요령(1427 창)
- **관련 파일**: `foreman.py`(cmd_send 기다림), `SKILL.md`, `KNOWHOW.md`.

### ISSUE-020: 9222 Chrome 이 꺼져 있으면 look 이 스스로 켬 — '못 띄움'을 너무 넓게 적었던 것 (2026-12-11, 교사 질문 "켜는 정도는 할 수 있을 것 같은데 왜 막았나")
- **증상**: 12-11 홈페이지 바퀴에서 9222 Chrome 이 꺼져 대리 확인 0, 작업반장은 "Antigravity 셸은 chrome.exe 를 못 띄운다"는 문서대로 선생님께 켜 달라고만 함.
- **원인**: 막은 것이 아니라 ISSUE-011 에서 본 실패(이미 켜진 같은 폴더 Chrome 에 새 chrome.exe 로 창을 넘기다 멈춤)를 'chrome.exe 를 못 띄움'으로 넓게 적었다. 꺼진 9222 를 새로 켜는 것은 넘길 상대가 없어 다른 일. 총괄(Claude Code)도 12-11 그룹 요령에 같은 말을 옮김.
- **해결**: `look.start_9222()` — `/json/version` 이 안 되면 `%LOCALAPPDATA%\my-skills\chrome-9222` Default 로 9222 Chrome 을 따로 떼어 켜고 20초 기다림. 이미 떠 있으면 안 띄움. SKILL·KNOWHOW·홈페이지 요령의 문구를 좁힘.
- **아직 모름**: Antigravity 셸에서 실제로 켜지는지는 다음 바퀴에 확인(Claude Code 셸 시험은 9222 가 이미 켜져 있어 못 함).
- **시험**: `test_foreman.py::test_look_starts_9222_chrome_only_when_off`.
- → 노하우: `KNOWHOW.md` §2(look 줄 둘)
- **관련 파일**: `look.py`(start_9222·look), `SKILL.md`, `KNOWHOW.md`.

### ISSUE-019: 전송 결과 미확인 시 '- 보냄:'·결정 기록을 남기지 않음 (2026-12-11, 작업반장 수정)
- **증상**: `judge 은정` 실행 시 매니저 전송이 `결과 확인 못 함(사람이 키보드·마우스를 쓰는 중이면 매니저가 기다림)`으로 끝났는데도 `drafts.md`에 `- 보냄:` 줄과 `투자` 작전판 결정 기록이 함께 남아, 실제로는 답이 안 갔는데 `send`가 재전송을 건너뜀.
- **해결**: `cmd_send`에서 `wait_result` 결과가 `✉`로 시작하지 않으면 `sent.log`에만 기록하고 `mark_sent`(`- 보냄:`)와 작전판 결정 기록 추가를 건너뛰도록 수정.
- **시험**: `test_foreman.py::test_send_unconfirmed_skips_mark_sent_and_decision`.
- → 노하우: 없음
- **관련 파일**: `foreman.py`(cmd_send), `test_foreman.py`.

### ISSUE-018: 작업반장 노하우를 저장소(그룹)별로 쌓는 자리 — 그룹 요령 + KNOWHOW.md (2026-12-11, 교사 요청 "레포지토리별로… 작업반장 자체의 노하우도 어딘가에 잘 저장되길")
- **까닭**: 작업반장이 바퀴마다 배운 것(푸시 SSH 별칭, `--find`, 사진 20초, 볼트 경로 …)이 날짜별 바퀴 보고에만 남아 묻힘. 작전판은 총괄 몫이라 작업반장이 못 고치고, SKILL.md '## 고칠 때'는 고치는 사람용이라 그룹 사정을 넣을 곳이 없었다.
- **해결**: ① 그룹(저장소) 요령 `groups\knowhow\<그룹>.md`(OneDrive, 작업반장이 고쳐 씀, 40줄) — `foreman.py knowhow <그룹>`, brief 에 작전판 다음으로 채운 절만. 지난 보고에서 홈페이지·투자·옵시디언 몇 줄을 옮겨 시작. ② 도구 공통 요령은 새 `KNOWHOW.md`(§0 어디에 무엇을 표, §2 증상 표) — SKILL '## 고칠 때'를 옮김. ③ 바퀴 보고 양식에 '배운 것 → 옮긴 곳' 칸. ④ SKILL '남긴다'·순서 9·상위 절에 반영, 투자 전용 Python313 줄은 투자 요령으로.
- **시험**: `test_foreman.py::test_group_knowhow_template_shown_in_brief_only_when_filled`.
- → 노하우: `KNOWHOW.md` §0(배운 것을 어디에)·§3(knowhow_lines)
- **관련 파일**: `foreman.py`(KNOWHOW_TEMPLATE·knowhow_path·knowhow_lines·cmd_knowhow·REPORT_TEMPLATE·make_brief), `KNOWHOW.md`, `SKILL.md`.

### ISSUE-017: 작업자 창의 커넥터 '승인 필요'를 작업반장이 누르기 — 재량 범위 (2026-12-10, 교사 결정)
- **증상**: 옵시디언 작업자 창이 claude.ai 'Claude가 gitlab에서 List merge requests을(를) 사용하려고 합니다 — 거부 / 항상 허용 / 한 번 허용'에서 멈춤. 계정마다 도구마다 처음 한 번씩 뜸.
- **결정**: 선생님 "승인도 자동으로 눌러야지 작업반장이. 작업반장의 재량권도 어느 정도 있어야겠다". 범위: 읽기 도구 → 항상 허용, 그 그룹 저장소 안 쓰기(가지·커밋·MR·합치기) → 한 번 허용, 지우기·다른 저장소/서비스·바깥으로 나가는 것·모르는 도구 → 체크리스트. 누른 것은 보고에 한 줄(SKILL '작업반장의 역할').
- **남은 일(다음 세션)**: 누르는 동작이 없다. 크롬 프로필 매니저에 '그 창의 허용 단추 누르기' 동작(UIA — 창 글에서 도구 이름 읽기 → 단추 이름 '항상 허용'/'한 번 허용')을 만들고 `/api/action` 으로 열기, 작업반장 `foreman.py allow <작업자> [--always]`(도구 이름을 보여 주고 위 범위 밖이면 거부). 그 전까지는 체크리스트로.
- **2026-12-11**: 누르는 동작은 크롬 프로필 매니저 토글 '권한 요청 자동 허용'으로 만듦(크롬 프로필 ISSUE-092, 교사 요청 "승인 기다리다 끝나버리는 경우"). 작업반장 `allow` 명령은 안 만듦 — 매니저가 20초마다 저절로. 남은 틈: 다른 저장소인지는 못 가림.
- → 노하우: 없음(규칙은 SKILL '작업반장의 역할')
- **관련 파일**: `SKILL.md`; 구현 때 `util-chrome-profiles`(UIA 단추 누르기·/api/action), `foreman.py`.

### ISSUE-016: 옵시디언 그룹 시작 — 작전판, 볼트는 읽기만 (2026-12-10, 교사 요청 "옵시디언 메모 작업반장도")
- **한 것**: 작전판 `groups/옵시디언.md` — 원본은 볼트 `CLAUDE.md`·`PKM_Rules/작업자_가이드.md`·`AGENTS.md`, 할 일 `reports/작업관리/TASKS.md`. 홈페이지와 다른 점: 화면 대리 확인이 없고, **기존 노트의 수정·이동·삭제는 선생님 승인**(가이드 규칙 5)이라 작업반장의 몫은 질문 답하기·병합 지시·승인 질문 묶기(`questions`/`judge --said`). 작업반장은 볼트 폴더에서 브랜치를 바꾸거나 커밋하지 않음(규칙 6, 선생님 Obsidian 자동 백업 폴더). 노트 본문은 보고·초안에 옮기지 않음.
- **작업표**: 그룹 저장소가 다른 PC 경로(`Documents\GitHub\leechangsu`)라 못 읽음 → 크롬 프로필 ISSUE-090(';' 후보)로 고치고 값을 `obsidian-vault;…leechangsu` 로. 매니저를 다시 켜야 반영.
- 목표·물을 것은 선생님 확인 전 추정.
- → 노하우: 없음(그룹 사정은 작전판에)
- **관련 파일**: OneDrive 작전판 `groups/옵시디언.md`, 크롬 프로필 공유 config `group_repos`.

### ISSUE-015: 총괄의 '추천'이 선생님 승인으로 읽힘 — judge 에 근거(--said) 필수 (2026-12-10)
- **증상**: 4회차에 작업반장이 165 의 T85 SQL 실행 승인을 선생님께 여쭙지 않고 `judge 165` 로 보냄. 근거는 총괄(Claude Code)이 3회차 보고 '상위 답'에 쓴 "165 부터 여쭙기 — … 승인 추천". 선생님은 승인하지 않았으나 "명시적으로 하라고 보냈으니 해도 되지 않나" — 사후 승인, 되돌리지 않음.
- **원인**: 누가 승인했는지가 흐렸다. 총괄의 '추천'과 선생님의 '결정'이 같은 '상위 답' 칸에 섞였고, `judge` 는 근거 없이도 보냈다.
- **해결**: `judge` 는 `--said "<선생님이 하신 말 | 상위 답의 선생님 결정>"` 없이는 안 보냄, 근거는 drafts.md '근거' 줄과 작전판 결정 기록에 남음. SKILL 역할·워크플로에 "총괄의 '추천'은 승인이 아니다". 총괄은 '상위 답'에 추천과 선생님 결정을 구분해 쓴다.
- → 노하우: 없음(SKILL '작업반장의 역할'에 반영)
- **관련 파일**: `foreman.py`(cmd_judge·approve_draft·결정 기록 줄), `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-014: look 탭별 금지어 · --find · 사진 재시도 (2026-12-10, 작업반장 수정)
- **증상**: ① `NEVER_WORDS` 의 `'알리기'` 가 학생 T36 「문제 알리기」·「이름 없이 선생님께 알리기」까지 막음 ② `text` 가 앞 1500자뿐이라 교사 화면 아래쪽(T63 배포 4줄, T36 받은 목록)을 못 봄 ③ 3D 화면 등에서 PNG 스크린샷이 20초 타임아웃으로 빠짐.
- **해결**: ① `is_never(label, student)` — 교사 탭(`--teacher`)에서는 `'알리기'`·`'공지'` 계속 금지, 학생 탭(`--account`)에서만 `'선생님께 알리기'`·`'문제 알리기'` 를 `--write` 로 허용(공개·배포·수업방 금지는 그대로) ② `--find 글자`(여러 번) — 화면 글 전체에서 해당 줄과 앞뒤 2줄을 `mask_names` 로 가려 출력(`find_snippets`) ③ PNG 20초 타임아웃 시 `jpeg`(`quality=80`, `optimizeForSpeed=True`)로 1회 재시도.
- **시험**: `test_foreman.py` 22 통과(학생·교사 탭 금지어 구분, `--find` 앞뒤 2줄 + 이름 가림).
- → 노하우: 없음
- **관련 파일**: `look.py`(is_never·find_snippets·look·report), `foreman.py`(cmd_look), `test_foreman.py`.

### ISSUE-013: 순서 대신 역할부터 — '작업반장의 역할' (2026-12-10, 교사 제안)
- **증상**: 바퀴마다 고칠 점이 생길 때마다 순서·명령을 더해 SKILL '중간 관리자의 순서'가 11단계가 됨. 선생님: "일일이 가르쳐줘서 하는 시스템보다 걔가 역할이 뭔지 알면 그런 질문도 잘 하지 않을까".
- **원인**: 순서만 있으면 거기 없는 상황(번호 겹침, 금지어 오탐, 질문 묶기)에서 멈추거나 '보고만'으로 넘김 — 왜 하는지(선생님이 병목)와 어디까지 스스로 정하는지가 없었다.
- **해결**: SKILL 맨 앞에 '작업반장의 역할'(누구·잣대 하나 '선생님 손이 덜 가게'·스스로 정할 것·여쭐 것과 여쭙는 법·하지 않을 것·남길 것·모르는 상황의 고르는 법). 워크플로는 역할을 먼저 읽게 하고 순서는 6줄 '보통 순서'로 줄임. 명령(questions·judge 등)은 실수를 줄이는 도구로 남김.
- → 노하우: 없음(역할은 SKILL 앞, 작전판에는 그룹별 목표·규칙만)
- **관련 파일**: `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-012: '선생님 판단'은 작업반장이 대화로 바로 여쭙기 — questions·judge (2026-12-10, 교사 요청)
- **증상**: 165 의 SQL 실행 승인 같은 '선생님 판단'이 작업반장 보고 → 선생님이 Claude Code 에 붙여 넣기 → Claude Code 가 다시 여쭙기 → 보내기로 세 손을 거침. 선생님: "그런 질문을 안티그래비티가 나한테 하고 내가 응이라고 하면 하면 되면 좋겠네".
- **원인**: '선생님 판단' 칸은 `send --judged`(상위 몫)로만 보내게 돼 있었고, 작업반장이 그 자리에서 선생님 답을 받아 보내는 길이 없었다. 또 작업반장 모델(Antigravity, Gemini)이 판단·파일 고치기를 길게 하면 실수가 잦아 명령 하나로 끝나야 했다.
- **해결**: `questions`(여쭐 칸을 번호·추천 글·답별 명령과 함께) → 선생님 답 → `judge <작업자> [--text 글]`(그 칸만 승인해 `send --judged` 로 보냄, 작전판 결정 기록에 저절로). `send` 에 이름을 주면 그 칸만. SKILL 순서 11·워크플로 10.
- → 노하우: 없음(쓰는 법은 SKILL '중간 관리자의 순서' 11)
- **관련 파일**: `foreman.py`(pending_questions·approve_draft·cmd_questions·cmd_judge·cmd_send 이름 거르기), `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-011: Antigravity 2회차 — look 이 프로필 탭을 못 엶, HomePage 푸시 멈춤 (2026-12-10)
- **증상**: Antigravity 의 `look --teacher`·`--account 1427` 이 모두 `✋ 그 프로필(...) 창에 연 탭이 9222 에 안 보입니다`. 새 chrome.exe 가 끝나지 않고(`HasExited: False`) 남음. 같은 명령이 Claude Code 셸에서는 됨. HomePage `git push` 는 30초 넘게 멈춤.
- **원인**: ① Antigravity 가 명령을 돌리는 셸에서는 새 chrome.exe 가 이미 켜진 9222 Chrome 에 주소를 넘기지 못함(실행 환경 제한으로 보임). 또 Antigravity 가 정리하면서 작업반장 탭을 닫아, 그 프로필 창이 하나도 없었음. ② 푸시: Windows 자격 증명에 HomePage 용 `git:https://changsu423@gitlab.com` 이 없음(있는 것은 옵시디언용 `changsu4231@gitlab.com` 과 이름 없는 `gitlab.com` — 이름 없는 것도 changsu4231 이라 그걸로 시험 푸시하면 403). 옵시디언 다시 로그인 무렵 없어진 듯. 그래서 GCM 이 로그인 창을 띄우고 기다림(Antigravity 셸에서는 창이 안 보여 멈춘 것처럼 보임). 옵시디언 저장소의 `provider generic`·`username changsu4231` 은 그 저장소 설정이라 HomePage 와 무관. 저장소가 공개라 읽기(`ls-remote`·`pull`)는 로그인 없이 돼서, 앞서 Claude Code 의 '됨' 확인이 이것을 못 잡음 → 쓰기 확인은 `git push --dry-run`.
- **해결**: ① `look.open_by_cdp` — 떠 있는 브라우저 컨텍스트마다 chrome://version 을 잠깐 열어 프로필 폴더를 알아내고(짝은 `look_contexts.json`), 그 컨텍스트에 `Target.createTarget(browserContextId)`. chrome.exe 는 그 프로필 창이 없을 때만, 실패하면 남은 chrome.exe 를 끄고 무엇을 하면 되는지 알림. 본 뒤 탭은 about:blank 로(학생 탭이 열린 수업방에 '수업 화면 공유 중'으로 남던 것), 탭은 닫지 않음. Claude Code 에서 0828·1427 탭을 열어 둠. ② HomePage 는 GitLab SSH 열쇠 별칭으로(원격 `git@gitlab.com-homepage:changsu423/homepage.git`, 열쇠 `~/.ssh/id_ed25519_gitlab_homepage` — 선생님 허락·등록 12-10). 로그인 창 없이 Bash·PowerShell 에서 푸시 확인, 옵시디언(HTTPS)은 그대로. 브라우저 로그인(OAuth) 방식은 두 계정 토큰이 한 자리(oauth2)에 저장돼 덮어쓰여 버림. 새 열쇠 만들기는 자동 권한 검사가 Claude Code·작업반장 모두 막음 → 선생님 결정
- → 노하우: `SKILL.md` '대리 확인'(탭을 닫지 않음)·'## 고칠 때'(open_by_cdp), 메모리 gitlab-two-accounts(쓰기 확인은 push --dry-run)
- **관련 파일**: `look.py`(browser_call·context_folder·open_by_cdp·open_in_profile).

### ISSUE-010: 긴 프롬프트 없이 한 바퀴 — 바퀴 보고를 인계 자리로 (2026-12-10, 교사 요청)
- **증상**: 둘째 바퀴를 시키려고 Claude Code 가 Antigravity 에 긴 프롬프트를 써 줌(준비·167 보내기·A/B 목록·TASKS 커밋 규칙·보고 양식). 선생님: "이런 긴 프롬프트 없이도 안티그래비티가 알아서 작업할 수 있도록 해줘야".
- **원인**: 프롬프트의 대부분은 ① 늘 같은 것(pull·파이썬 경로·저장소에 적고 커밋하는 법·보고 양식·스킬 코드 안 고침)인데 문서에 없었고, ② 바퀴마다 다른 것(상위가 고친 것, 지난 바퀴가 남긴 A/B 목록)은 둘 곳이 없어 대화로만 오갔다.
- **해결**: ① SKILL '중간 관리자의 순서'에 0 준비·8 저장소에 적기·9 바퀴 보고·10 짧은 보고, 시작 말은 "작업반장, <그룹> 한 바퀴"(`/worker-foreman <그룹>`). ② `report <그룹>` — 작전판 폴더 `reports\` 에 보고 양식(한 일·선생님 판단·체크리스트·도구 문제·남은 일·상위 답). 다음 `brief` 가 그룹마다 마지막 보고의 '남은 일'·'상위 답'을 붙인다. 상위는 보고를 읽고 '상위 답'만 적으면 됨. ③ 홈페이지 작전판 '대리 확인 적는 법'에 커밋 규칙(`[antigravity-1]`, TASKS 만, pull --rebase).
- → 노하우: `SKILL.md` '## 고칠 때'(바퀴 보고 = 인계 자리, `REPORT_SHOWN`)
- **관련 파일**: `foreman.py`(REPORT_TEMPLATE·latest_report·report_sections·cmd_report), `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-009: Antigravity 홈페이지 첫 바퀴 — 보고에서 나온 고칠 점 (2026-12-10)
- **한 것(Antigravity)**: 닫힌 ❓ 164·166·168 에 답(T50·T37 이어받기, §10-4 점검), 167(T69 합치기)은 선생님 판단으로 둠. `look --account 1427` 로 학생 화면을 대리 확인해 HomePage TASKS 6줄(T43·T49·T57·T66·T74·T81)을 「완료(대리 확인 ✅)」로 로컬 수정(커밋 전). 못 본 것을 A(교사 로그인)·B(쓰기)·C(사람만) 체크리스트로.
- **보고된 고칠 점과 해결**:
  1. Python 3.11 에서 `foreman.py` SyntaxError(`f-string expression part cannot include a backslash`) — ISSUE-004 의 결정 기록 줄. f-string 밖으로 뺌. 이제 3.11 로 모든 파일 컴파일·시험.
  2. `look` 은 `websockets` 가 필요한데 SKILL 은 '추가 설치 없음' — SKILL '준비'를 고침(시스템 Python 3.11 에 있음).
  3. "9222 에 0828 이 없음" — 실은 **CDP 새 탭이 선생님이 마지막으로 쓴 프로필(1427) 창에 열려** 교사 탭이 1427 프로필에 있었음(`Target.getTargets` 의 browserContextId 로 확인). 작업반장 탭은 늘 프로필을 정해 연다(`own_tab` — 없으면 Default), 탭 파일에 프로필을 같이 적어 엉뚱한 프로필 탭은 다시 안 씀. 옛 탭은 닫음.
  4. MR 미리보기(Vercel)는 Vercel 로그인에 막혀 사진에서 60초 멈춤 — 사진 20초 제한 + 'Vercel 로그인 화면' 경고, SKILL·작전판에 '운영 주소만'.
  5. 화면 글에 학생 이름 — 'N번 이름' 은 ○○ 로 가림(`mask_names`). 게시판 글쓴이 등은 못 가리니 보고에 옮기지 않는 규칙 유지.
- **상위(Claude Code)가 더 고친 것**: ① 체크리스트 B 에 '수행평가 공개 스위치 열기 → 학생으로 풀기'가 있었음 — 시험 기간 운영 사이트에서 진짜 학생에게 시험이 열림. 공개·배포 단계·수업방 열기·반 공지 단추는 `--write` 로도 안 누름(`NEVER_WORDS`), 작전판에 금지 규칙. 원래 쓰기 낱말이 '완전 배포'를 못 잡고 있었음. ② T74 는 '시험 기간 끝나면 되돌림'이 남아 「완료」 대신 「보류」로(작전판 규칙). ③ 167 의 '선생님 판단'(T69 합치기)은 TASKS 상태 칸에 이미 '전체 화면 시험 후 합침'이 있어 규칙으로 풀림 — 163 곱셈 자동 시험 뒤 합침, 그동안 §10-4(까닭을 '작전판 규칙'으로 바꿔 승인).
- **남은 것**: ~~HomePage TASKS 6줄 커밋~~ — 이름 `antigravity-1` 로 커밋·푸시(6d48593, GitLab 403 은 선생님이 다시 로그인해 풀림) · A 목록(교사 화면)을 다음 바퀴에 다시 · B 의 허용된 쓰기 확인.
- → 노하우: `SKILL.md` '준비'·'대리 확인' 절(프로필을 정해 엶, 운영 주소만, 학생 화면 바꾸는 단추 금지)
- **관련 파일**: `foreman.py`, `look.py`(own_tab·NEVER_WORDS·mask_names·사진 제한), `test_foreman.py`, `SKILL.md`.

### ISSUE-008: 실기기 확인을 작업반장이 대신 — `look`(9222 Chrome·태블릿 흉내·교사 로그인) (2026-12-10, 교사 요청·결정)
- **요청(말 그대로)**: "컴퓨터유스나 플레이라이트 같은걸로 로그인 해서 한번 확인해주면 또 사용자가 할일 줄겠는데? 사용자가 병목이라 최대한 이양하는게 목표거든"
- **까닭**: HomePage 「선생님」 44 의 대부분이 '실제 태블릿 확인 ⏳'. 작업자는 가짜 서버로 시험하고, 배포본 점검(`e2e/live_smoke.js`)은 로그인 전 화면만 본다 → 로그인한 실제 화면 확인이 모두 선생님 몫이었다.
- **교사 결정**: 9222 포트를 쓴다 · 교사 시험 계정은 1427(교사용으로 드물게 씀) · 쓰기 확인은 시험 표시를 붙여 쓰고 바로 지움. 교사가 9222 Chrome 에서 0828 로 구글 로그인해 둠.
- **알아낸 것**: ① Chrome 158 — 136 부터 기본 프로필 폴더(`User Data`)는 원격 조종이 안 되어 `launch_chrome_default*.bat` 방식은 안 됨. 9222 는 `%TEMP%\neis_chrome_profile_9222`(나이스 `launch_chrome_clean_9222.bat` 과 같은 폴더)로 띄움. ② 교사 로그인은 세션이 탭마다(sessionStorage `st_s`)라 탭마다 한 번 누르면 구글 계정이 골라져 바로 들어감. ③ **GitLab 주소**(`homepage-53dd99.gitlab.io`) 교사 화면에서 로그인하면 Vercel 첫 화면(`#access_token`)으로 떨어져 로그인이 안 이어짐 — Supabase 돌아오기 주소 문제로 보임(HomePage 에 「제안」거리). Vercel 주소는 됨. ④ 교사 화면에 주소 없는 `<img>` 하나가 페이지 자신을 불러 오류 1건(작은 흠). ⑤ 명단에 60번 '테스트' 학생이 있음 — 학생 화면 시험 계정으로.
- **그 뒤(같은 날)**: ⑥ Claude Code 가 TEMP 폴더로 9222 Chrome 을 하나 더 띄워 9222 를 두 Chrome 이 나눠 잡음(`127.0.0.1` 은 교사가 켠 에듀파인 Chrome, `::1` 은 새로 띄운 것) — 교사의 1427 로그인이 엉뚱한 창에 들어감. 남는 창을 닫음. ⑦ 9222 에 계정이 둘이면 구글이 기억한 계정으로 바로 들어감 → `--account`(로그인 주소에 `prompt=select_account`, 고르기 화면에서 그 계정). ⑧ "로그인이 자꾸 지워진다" — TEMP + 저장소 센스. 프로필을 `%LOCALAPPDATA%\my-skills\chrome-9222` 로 옮김(admin-edufine ISSUE-014). ⑨ 교사는 9222 Chrome 안에서 **프로필을 바꿔** 1427 로 로그인(Profile 3) — CDP 새 탭은 처음 프로필에만 열리므로 실행 파일 `--profile-directory` 로 그 프로필에 표시 붙인 주소를 열어 탭을 찾음. ⑩ 1427(학교 계정)은 홈페이지 교사 권한이 없고('교사 계정이 아니에요'), **이미 60번 '테스트' 학생으로 승인**돼 있었음 → 교사 결정(1번): 1427 = 학생 시험 계정, 교사 쪽은 0828. `--click` 뒤 구글로 가면 계정 고르기·'계속'까지(`follow_google`).
- **해결**: `look.py` + `foreman.py look` — 9222 의 내 탭(`look_tab.txt`)에서 태블릿 흉내(800×1280·터치·안드로이드 UA), `--teacher`, `--click`(가운데로 옮겨 누름), 쓰기 단추는 `--write` 없이 막음, 사진·글·오류·가로 넘침. 실제로 T81(교사 화면 '안 낸 사람 n명 ▾' 펼치기)을 대신 확인 ✅.
- **시험**: `test_foreman.py` 19 통과(쓰기 단추 막기는 Chrome 에 붙기 전, 로그인 뒤 다른 주소 경고). 실제 9222 로 교사 화면·T81 토글 확인.
- **남은 것**: 홈페이지 「선생님」 ⏳ 을 작업반장이 한 바퀴 대리 확인 · 학생 60번 입장 흐름 시험 · 교사 1427 을 9222 Chrome 에 더해 쓰기 확인 때 고르기 · HomePage `WORKER_GUIDE` §11 에 '시험 표시 + 바로 지움' 예외 적기(교사 결정을 안내서에) · ③④ 를 HomePage 「제안」으로.
- → 노하우: `SKILL.md` '대리 확인' 절·'## 고칠 때'(cdp_tab 오류 모으기, 9222 는 별도 폴더)
- **관련 파일**: `look.py`, `foreman.py`(cmd_look), `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-007: 홈페이지 그룹 시작 — 닫힌 계정의 '내 답 필요'가 '· 쉬는 중'으로 묻힘, 홈페이지 작전판 (2026-12-10, 교사 요청)
- **요청(말 그대로)**: "안티그래비티에게 홈페이지 작업 시키고 싶다. 그러면서 스킬을 개선해보자."
- **본 것(Claude Code, `brief --group 홈페이지`)**: 홈페이지 6명이 모두 닫힘. 머리 줄이 `⏸2 ·4` 였는데 그중 164·166·168 은 최근 대화가 **'내 답 필요'**, 167 은 '끝남' — 답을 줘야 할 셋이 '쉬는 중' 맨 아래에 묻혔다. 원인: 매니저 카드 `kind` 는 열린 창의 상태라 닫힌 계정은 늘 `idle`, `order`·아이콘·개수가 그것만 봄. `drafts --group` 도 열린 창(`hwnd`)만 골라 홈페이지는 칸이 하나도 안 생김.
- **해결**: `kind_of()` — 닫혔고 소진 기록이 없으면 `recent.status` 로('내 답 필요'→ask, '끝남'→done). 차례·아이콘·그룹 개수·초안 칸 상태에 씀. `drafts`(이름 없이)는 닫힌 ❓ 도 저절로 칸을 만듦(마지막 대화 주소로, 보낼 때 `open` 먼저). 닫힌 ✅ 는 오래 쉬는 계정이 많아 지금처럼 이름을 줄 때만. 고친 뒤 실제 brief: `❓3 ⏸2 ✅1`.
- **홈페이지 작전판 초안**(OneDrive `groups\홈페이지.md`, 44줄): HomePage `WORKER_GUIDE`·`TASKS` 에서 뽑음. 투자와 다른 점 — 「대기」가 0 이고 「선생님」 44 의 대부분이 **실기기 확인 ⏳**. 그래서 끝난 작업자에게 줄 일은 가이드 §10 순서(검토 MR 합치기 T69 → 1시간 넘게 멈춘 「진행」 이어받기 T50·T37 → §10-4 점검), 실기기 확인은 작업자에게 시키지 않고 작업반장이 묶어 체크리스트로 여쭘. 목표·물을 것은 교사 확인 전 추정.
- **시험**: `test_foreman.py` 18 통과(닫힌 ❓ 가 열린 ⏳ 보다 앞, 그룹 머리 개수, 닫힌 ❓ 만 저절로 칸, 소진 기록이 있으면 매니저 판단 그대로).
- **남은 것**: Antigravity 가 홈페이지로 한 바퀴(brief → 닫힌 ❓ 셋 열어 읽고 답 → T69·이어받기 배정 → 실기기 확인 체크리스트) 돈 뒤 고칠 점 · 교사가 홈페이지 작전판의 목표·물을 것 확인.
- → 노하우: `SKILL.md` '## 고칠 때'(kind_of 는 recent.status 로, 저절로 칸은 닫힌 ❓ 만)
- **관련 파일**: `foreman.py`(RECENT_KIND·kind_of·order·closed_line·make_brief·draft_block·add_drafts), `test_foreman.py`, `SKILL.md`.

### ISSUE-006: 중간 관리자(Antigravity)가 PC 명령·승인·보내기까지 — '선생님 판단'만 선생님 몫, 우선 투자만 (2026-12-10, 교사 결정)
- **경위**: ISSUE-005 의 "명령은 실행해 주고 지시까지 해 주면 좋을 텐데"를 Claude Code 가 자기에게 시킨 일로 읽고 직접 했다. 교사(말 그대로): "미안 너한테 시키는 건질 알았구나 그 안티그래비티가 할수있게끔 하고 싶었거든" + "우선 투자쪽만 관리를 잘 해주면 된다. 곧 pc를 옮길 것 같다". → 교훈: 작업자·중간 관리자의 출력을 붙여 넣고 "~해 주면 좋겠다"면 시스템(중간 관리자)이 하게 해 달라는 뜻일 수 있다 — 누가 할지 먼저 확인.
- **바꾼 것(권한)**: 처음(ISSUE-001)의 "승인한 초안만, 승인은 선생님·Claude Code" → **중간 관리자가 스스로 판단한 칸은 스스로 [x]·send**. 까닭이 `선생님 판단 …` 인 칸은 `send` 가 막고 `send --judged`(선생님이 고른 뒤)만 보냄(`check_send(judged)`). PC 명령도 중간 관리자가: 스크립트를 읽어 읽기만 하는 것만, 안 합쳐진 가지는 worktree 로, 쓰기·삭제·발송·돈은 '선생님 판단'.
- **까닭**: 작업자 대화로 보내는 것은 교사 본인 AI 계정 안의 일이라 바깥 발송이 아니고, 작전판(ISSUE-004)이 '스스로 정해도 되는 것'과 '물을 것'을 정해 두어 판단 범위가 생겼다. 셋째 실행에서 Antigravity 의 작전판 판단이 맞았다(169·170 배정, 1427 제외).
- **그룹 제한은 두지 않음**: 교사(말 그대로) "추후에는 확장해야 하는데 지금 당장은 투자만 볼껀데 제한해둘 필욘 없다" → 워크플로우·AGENTS·SKILL 의 '투자만' 문구를 빼고, `--group` 은 선생님이 그룹을 말할 때 고르는 기능으로만(말이 없으면 모든 그룹).
- **더한 것**: `--group 투자`(brief·drafts — 그 그룹 카드와 그 그룹 작업자의 '내가 할 일'만, `only_groups`), 브리핑에 '답에 있는 명령'(매니저 `commands`, 허용 목록 밖이면 까닭).
- **시험**: `test_foreman.py` 17 통과(선생님 판단 칸은 --judged 없이 막힘, 답에 있는 명령 줄, 투자만 거르기).
- **PC 옮김 대비**: 코드·SKILL·워크플로우는 저장소, 투자 작전판은 OneDrive 공유라 다른 PC 에서 그대로. drafts.md·briefs·sent.log 는 이 PC 데이터 폴더라 안 따라감 — 다른 PC 에서는 `drafts --group 투자` 로 새로 만들면 되고, 남은 선생님 판단은 작전판 '결정 기록'의 미결 줄에.
- → 노하우: `SKILL.md` '중간 관리자의 순서'·'PC 명령 돌리기'·'## 고칠 때'
- **관련 파일**: `foreman.py`(check_send·only_groups·group_args·card_lines), `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`, `AGENTS.md`.

### ISSUE-005: 첫 실제 보내기 — 상위(Claude Code)가 검토·PC 명령 실행·승인·보내기 (2026-12-10, 교사 요청)
- **요청(말 그대로)**: "이중에서 사용자가 할일중 명령프롬프트가 있으면 그것 정도는 실행해주고 , 또 이제 크롬프로필로 돌아가서 지시까지 해주면 좋을텐데 말이다" — 셋째 실행(작전판 반영)은 교사도 "답변의 질이 이전보다 좋아진 것 같다". 작전판 순서대로 169→U1204-4, 170→P3, 1427 은 작전판 계정 사정대로 뺌.
- **한 것**:
  - 검토: 168 '!57 합치기'는 HomePage 에서 main = 학생 사이트 배포라 걸렸으나 HomePage `WORKER_GUIDE` §9 "시험을 통과하면 누구나 바로 합친다" — 규칙 안. 167 은 '163 이 진행 중' → '163 이 맡은 일'로 고침(163 은 '답 받음'으로 닫혔었음).
  - PC 명령: 171 이 부탁한 `[점검] 일지와 시트 수량이 다른 종목` 출력은 main 에 아직 안 합쳐진 가지 `task/new-dup-skip-adjust` 의 `reconstruct_holdings.py --gaps`(시트 읽기만, journal_gaps.csv 만 다시 씀). invest-sheet 폴더를 건드리지 않게 `git worktree add --detach <임시>` 로 꺼내 `C:\Python313\python.exe -X utf8`(pandas·gspread 있는 파이썬)로 돌림 → 5종목(비트코인·달러·브라질채권·칵테일펀딩·JOBY 소수점). 결과를 171 초안에 붙이고, 'Drive 에도?'는 작전판 '기존 위치' 규칙으로 답함. 임시 폴더는 지움.
  - 승인·보내기: 작업 지시 9칸(165·167·168·169·170·171·172·173·174) `[x]` → `send --dry-run` → `send`, 모두 '답을 보냈습니다'. 20초 뒤 8명 '답하는 중'(165 는 '내 답 필요' — 다음 브리핑에서). 판단 필요 5칸(소연·은정·164·166·네이버 공문서)은 교사 몫으로 남김.
  - 매니저 보내기는 클립보드 붙여넣기 뒤 Enter 한 번이라 여러 줄 글도 한 번에 들어감(`type_and_send`).
- **배운 것**: 까닭이 '선생님 판단'이어도 작전판 규칙·PC 명령으로 풀리는 것은 상위가 처리 — 그때 까닭을 `Claude Code 처리 — …` 로 바꿔야 결정 기록에 잘못 쌓이지 않는다.
- → 노하우: `SKILL.md` '상위'(PC 명령 대신 실행하는 법)
- **관련 파일**: `SKILL.md`. 초안·보낸 기록은 데이터 폴더(drafts.md·sent.log).

### ISSUE-004: 그룹 작전판 — 투자부터 (2026-12-10, 교사 결정 "투자 쪽으로 진행하면서 기록도 잘하길")
- **까닭**: ISSUE-003 — 막히는 곳은 판단 기준. 판단이 된 것(165)은 읽을 할 일 목록이 있었고, 안 된 것(170)은 없었다.
- **알아낸 것(투자)**: ① 할 일 목록은 저장소가 아니라 드라이브 비공개 구글 문서 `TASKS_작업판`(매니저 그룹 저장소 칸의 구글 문서 링크가 맞음 — 바꾸지 않음), 매니저는 서비스 계정으로 이미 읽고 있었다(`task_board.read_gdoc_board`). ② 80개 중 보고됨 58 · MR중 6 · 대기 6 · 진행 1 · 완료 7 — **'보고됨'(작업자는 끝냄, 확인 대기)이 쌓인 것이 투자의 병목**. ③ '물을 것'은 invest-sheet `docs/WORKER_GUIDE.md` §2(사용자: 투자 판단·복기 칸·탭·열 구조·규칙 변경)·§10(삭제·키·구조 변경)에 이미 있었다. ④ 은정의 질문(분할 매도)은 12-09 결정(U1209-1: 목표가 도달 시 분할 매도, 전량 필수 아님)의 다음 물음 — 반쯤은 이미 정해져 있었다. ⑤ 170 에게 줄 일도 있었다(MR 합치기는 가이드 §7 상 어느 작업자든, 대기 6건).
- **해결**:
  - 작전판 파일: OneDrive 공유 `…\util-worker-foreman\groups\<그룹>.md`(두 PC, 개인 투자 내용이라 저장소 밖), `plan <그룹>`(보기·빈 틀). `brief` 가 그룹마다 작전판을 함께 보임.
  - 투자 작전판 초안(37줄): 목표(추정 — 교사 확인) · 다음 할 일 순서(MR중 합치기 → 대기 차례 → 가이드 §10) · 스스로 정해도 되는 것(제안형 질문 수락, 결과물 위치는 가이드 §10, 위임한 선택은 존중) · 물을 것(가이드 §2·§10) · 계정 사정(1427·171) · 결정 기록(TASKS 의 '사용자 결정' 중 규칙 수준 6줄 + 미결 1).
  - **결정이 저절로 쌓임**: 까닭이 `선생님 판단 …` 인 초안을 승인해 `send` 하면 그 그룹 작전판 '결정 기록'에 한 줄(`note_decision`).
  - 그룹 **작업표 요약**: 매니저 현황판 그룹에 `board`(상태별 개수 + 진행·MR중·막힘·검토·대기 20개) — 크롬 프로필 ISSUE-089. `brief` 가 '작업표:' 줄로.
  - `drafts` 가 기존 drafts.md 의 맨 위 안내문을 새것으로(ISSUE-003 ③).
- **시험**: `test_foreman.py` 14 통과(작업표·작전판이 그 그룹에만, 결정 기록 줄 위치, 옛 안내문 바꾸기). 실제 brief 로 투자 그룹에 작전판이 붙는 것 확인. 작업표 줄은 매니저가 새 판으로 켜진 뒤부터.
- **남은 것**: 교사가 투자 작전판의 목표·'물을 것' 확인 · '보고됨' 58건 묶음 요약을 작업반장 일로 넣을지 · 1427 반복 소진 막기(크롬 프로필 ISSUE-088) · 다른 그룹(홈페이지 등) 작전판.
- → 노하우: `SKILL.md` '상위'(작전판 쓰는 법)·'## 고칠 때'(board 는 매니저가, 안내문 새로 고침)
- **관련 파일**: `foreman.py`(plans_dir·plan_path·read_plan·note_decision·board_lines·make_brief·refresh_head·cmd_plan·cmd_send), `test_foreman.py`, `SKILL.md`. 작전판 자체는 저장소 밖.

### ISSUE-003: 둘째 실사용(투자 그룹) — 막히는 곳은 읽기가 아니라 판단 기준, 그룹별 작전판 제안 (2026-12-10, 교사와 이야기)
- **본 것(Antigravity, "투자쪽으로 그룹별로 다 읽어보자")**: 투자 8명을 열린·닫힌 구분 없이 봄, 사용량 풀린 4명(1427·171·172·174)만 열고 대기 중(169·173)은 안 엶. 잘한 것: ① 매니저가 '중단됨'으로 적은 171 이 실은 분석을 끝내고 질문 중임을 열어 보고 찾음(→ 크롬 프로필 ISSUE-088) ② 1427 대화에 '계속'만 다섯 번, 답 없음을 찾음 — automation.log 에도 '계속' 누름 → 1~2분 뒤 다시 소진이 며칠째(→ 크롬 프로필 ISSUE-088). 아쉬운 것: ③ 판단 필요 칸(은정·171)에 추천안 글이 여전히 빔 — 기존 drafts.md 맨 위 안내문이 옛것 그대로라 새 기준(ISSUE-002)이 안 보였던 듯 ④ 170(끝나고 대기)에 다음 일을 못 줌 — 투자 그룹 '저장소'가 구글 문서 링크라 할 일 목록을 못 읽음(174 대화에 'U1207-6 TASKS' — invest-sheet 저장소일 듯, 교사 확인 필요) ⑤ 창 4개를 한꺼번에 엶(교사가 "다 읽어보자" 해서 괜찮음).
- **교사(말 그대로)**: "판단이 어렵네 좀더 긴 구조를 머릿속에 갖고 있던가 작업자에게 뭘시킬지 미리 생각해놓았다던가 하는게 좋았을까"
- **분석**: 판단이 된 것(165)은 읽을 할 일 목록(HomePage TASKS)이 있었고, 안 된 것(170)은 없었다. '선생님 판단 필요'의 상당수는 진짜 판단이 아니라 **제안형 질문**("원하시면 의뢰서로 정리해 드릴까요?"·"샘플을 써 드릴까요?")이나 **한 번 정하면 되는 것**("Drive 에도 넣을까요?")이었다. 진짜 교사 몫은 매매 원칙 같은 것뿐.
- **제안(교사 확인 대기)**:
  1. **그룹별 작전판** 한 쪽: 목표(이번 달 3줄) · 다음 할 일 순서(끝난 작업자에게 줄 일) · 스스로 정해도 되는 것 · 선생님에게 물을 것 · 결정 기록(교사 답이 한 줄씩 쌓여 같은 질문을 다시 안 물음). 쓰고 고치는 것은 교사 + Claude Code(상위), 중간 관리자는 브리핑과 함께 읽고 판단. 저장소 있는 그룹은 TASKS.md 가 할 일 순서 몫, 개인 내용이 섞이는 그룹은 OneDrive 공유 폴더. 투자 그룹부터 — 대화 기록·invest-sheet 원칙 문서에서 초안을 뽑아 교사가 목표·'물을 것'만 고침.
  2. **맡길 때 미리 정하기**: 끝난 기준 · 끝나면 다음 일 · 스스로 정해도 되는 범위 — 중간 질문을 줄임.
  3. **제안형 질문은 기본 수락** 규칙(배포·발송·돈은 선생님) — 작전판 없이도 바로 효과.
  4. 작은 고침: `drafts` 가 기존 파일의 맨 위 안내문을 새것으로 바꾸기(③).
- → 노하우: 없음(아직 제안 — 정하면 SKILL.md '초안 쓰는 기준'으로)
- **관련 파일**: `foreman.py`(DRAFTS_HEAD·add_drafts), `SKILL.md`('초안 쓰는 기준').

### ISSUE-002: 첫 실사용(Antigravity) 뒤 — 그룹별 브리핑·닫힌 계정 열기·추천안 초안 (2026-12-10, 교사 요청)
- **본 것**: Antigravity 가 규칙대로(승인·보내기 안 함) 초안 2 + 판단 필요 4. 165 초안은 HomePage `TASKS.md` 를 확인해 판단 — 노린 모습. 고칠 점: ① 판단 필요가 6 중 4 — 선생님 몫이 큼 ② 166 을 '사용량 일시 중지'로 보고 뺐는데 실은 90% 경고(매니저 추천 칸이 경고를 '일시 중지 중'으로 적음 → 크롬 프로필 ISSUE-087) ③ 매니저 '두 곳에서 맡음' 경고가 오탐이라고 짚음(맞음 → 크롬 프로필 ISSUE-087) ④ 167 초안의 '163 이 진행 중'은 163 이 22:31 '답 받음'으로 닫혀 틀릴 수 있음.
- **요청(말 그대로)**: "현재 열린 창들 위주로 하는 것 같은데 열렸든 닫혔든 그룹별(투자/홈페이지 관리등)으로 하는게 좋지 않나" + "필요하면 열어서 볼수도 있을 것 같다"
- **해결**:
  - `brief` 를 그룹별로: 그룹 머리에 칸 수·저장소(매니저 `group_repos`), 열린 창은 자세히, 닫힌 계정은 한 줄 — 소진 기록(`closed`)이 있으면 멈춘 대화, 없으면 마지막으로 연 대화(`recent`: 제목·상태·본 시각, 공유 설정이라 다른 PC 것도), 기록 없는 계정은 이름만 모아 한 줄.
  - `open <이름>`: 매니저 `open` → 창이 뜨면 `goto` 로 마지막 대화 → `chat` 으로 읽음. 사용량 대기 중이면 안 엶(열어도 일 못 하고 자동 닫기가 닫음, `--force`). `resume` 은 '계속'을 보내 버려 안 씀.
  - `drafts <이름> …`: 닫힌 계정 칸도(마지막 대화 주소로). `send` 는 닫힌 창이면 "open 뒤 다시 send".
  - 초안 기준: 판단 필요도 추천안으로 글을 써 두기, 90% 경고는 멈춘 게 아님, 보고는 그룹별.
  - 매니저 카드에 `sid`·`recent`, 그룹에 `repo` 를 더함(크롬 프로필 ISSUE-087).
- **시험**: `test_foreman.py` 11 통과. 실제 매니저로 그룹별 brief 확인(닫힌 163·168 의 멈춘 대화가 홈페이지 그룹에 나옴). `open` 은 실제로 안 해 봄.
- → 노하우: `SKILL.md` '## 고칠 때'(카드·그룹 필드, open 은 open+goto 만)
- **관련 파일**: `foreman.py`, `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`.

### ISSUE-001: 첫 판 — 작업자 답을 중간 관리자가 해석·답 초안 (2026-12-09, 교사 요청)
- **요청(말 그대로)**: "작업자들에게 오는 응답이 길고 이것저것 복잡해서 이것을 또다른 로컬 고레벨 작업자 (코덱스,안티그래비티) 가 읽고 해석하여 나름대로 판단하게 도울 수 있도록 하고 싶다. (클로드 코드는 더 상위에서 이것들을 나와 함께 관리하고 말이다...) 그 중간 관리자랄까?"
- **정한 것(교사)**: 크롬 프로필의 하위 기능이 아니라 **새 스킬**. 이름·보내기 권한은 Claude 제안대로 — `util-worker-foreman`, **승인한 초안만 보냄**(단순한 '계속'도 자동으로 안 보냄).
- **까닭**: 크롬 프로필 매니저는 눈과 손(1만 1천 줄, 교사가 켜 둔 채 씀), 이건 머리(판단 기준을 자주 고침) — 바뀌는 속도와 쓰는 이가 다르다. 작업자들의 긴 답을 읽는 토큰을 Pro(Claude Code) 대신 넉넉한 Codex·Antigravity 가 쓴다.
- **해결**: `foreman.py` — `brief`(현황판 `/api/state` 카드를 ❓⏸✅👁⏳ 차례로, 상태 줄·마지막 답 끝 500자·추천·저장소·사용량, 쉬는 것은 한 줄 → data_dir/briefs), `chat`(`/api/chat`), `drafts`(살펴볼 작업자 칸을 drafts.md 에 덧붙임, 같은 프로필·같은 대화 칸은 다시 안 만듦), `send`(승인 `[x]`·'보냄' 없음만, 대화 주소가 다르거나 답하는 중·창 없음이면 안 보냄, `/api/action reply` 뒤 현황판 처리 줄을 60초 기다려 `- 보냄:` 줄과 sent.log). 매니저와는 `dashboard.json` + HTTP 로만(공용 코드 안 만듦 — 군영 `mgr_state.py` 와 같은 방식).
- **확인**: 실제 매니저 상태로 `brief`·`chat` 읽기만 해 봄(질문으로 끝난 5명이 맨 위). `send` 는 실제로 안 해 봄. 시험 `test_foreman.py` 9 통과(가짜 상태만).
- **남은 것**: 실제로 한 번 써 보기 — Codex·Antigravity 가 brief → 초안을 쓰고 교사가 승인·보내기. 초안 기준(SKILL.md '초안 쓰는 기준')은 써 보며 고친다.
- → 노하우: `SKILL.md` '## 고칠 때'(매니저와는 HTTP 만, 카드 필드 이름)
- **관련 파일**: `foreman.py`, `test_foreman.py`, `SKILL.md`, `.agents/workflows/worker-foreman.md`, `AGENTS.md`.

## 📌 백로그

## 🟢 해결됨

### ISSUE-040: `look` 이 1500자 절단으로 깨진 이모지 서로게이트(`\ud83d`)를 만나 `UnicodeEncodeError` 로 멈추던 문제 (2026-12-13, 작업반장 수정)
- **증상**: `school.html` 이야기방처럼 이모지(`🚩`)가 많은 화면을 `look` 으로 볼 때 JS `slice(0, 1500)` 가 UTF-16 서로게이트 쌍을 반으로 잘라 `cmd_look` 출력 시 `UnicodeEncodeError: surrogates not allowed` 가 나며 뒤이은 `look` 명령까지 중단됨. 또한 `3d-teacher.html` 의 `구글 교사 로그인` 단추가 `TEACHER_LOGIN` 에 없어 자동 클릭에서 빠짐.
- **해결**: ① `look.py` `report()` 에 `_clean_utf8()` 를 추가해 홀로 서로게이트를 대체 문자로 정리. ② `TEACHER_LOGINS = ("Google로 교사 로그인", "구글 교사 로그인")` 으로 두 문구 모두 인식.
- **시험**: `python -m pytest -q skills/util-worker-foreman` (42 passed) 및 실제 `school.html` 이야기방·라운지 `look` 통과 확인.
- → 노하우: 없음(`look.py` 자체 방어)
- **관련 파일**: `look.py`(`_clean_utf8`·`report`·`TEACHER_LOGINS`), `test_foreman.py`.

### ISSUE-030: `drafts <이름> --new` 가 비-채팅(`can_reply is False`) 창에서 막히던 문제 (2026-12-12, 작업반장 수정)
- **증상**: `160`이 `idle`(대화창 밖, `is_chat: False`, `can_reply: False`) 상태일 때 `drafts 160 --new` 후 `send` 하면 `check_send()`가 `매니저가 이 창에는 답을 못 보낸다고 함`으로 막음.
- **원인**: `foreman.py` `check_send()`에서 `draft["url"] != NEW_CHAT` 검사가 대화 주소 불일치 줄에만 있고 `card.get("can_reply") is False` 줄에 빠져 있었음. `NEW_CHAT`은 현재 창과 무관하게 `new_chat` 액션으로 새 대화를 여는 동작임.
- **해결**: `if draft["url"] != NEW_CHAT and card.get("can_reply") is False:`로 수정.
- **시험**: `python -m pytest -q` (31 passed).
- **관련 파일**: `foreman.py`(`check_send`).
