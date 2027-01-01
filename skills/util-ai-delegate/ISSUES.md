# util-ai-delegate 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.

## 🔵 진행 중

### ISSUE-130: 자주 고치는 도구 셋 시험을 깃허브 자동 점검에 연결 (2027-01-02, 교사 승인 — T310)
- **종류**: 시험 자동화
- **상태**: 🟢 고침 (PR #372 검토·합침)
- **증상**: `util-ai-delegate`(3개 파일)·`util-worker-foreman`(5개 파일)·`util-chrome-profiles`(129개 파일) 시험이 `.github/workflows/check.yml` 에 없어 고칠 때마다 사람이 손으로 돌려야 했다.
- **해결**: 기존 `catalog`·`privacy`·`tests`·`node-tests`·`known` 칸은 두고 새 칸 셋을 더함. `util-ai-delegate`·`util-worker-foreman` 은 `ubuntu-latest`, `util-chrome-profiles` 는 PySide6·pywin32·uiautomation 시험이 많아 `windows-latest` 4묶음 병렬(파일 크기 기준 분배)로 돌림. `util-chrome-profiles` 는 한 pytest 프로세스로 몰아 돌리면 ~566번째 시험 부근에서 7분 넘게 멈춰 파일별 subprocess(파일당 180초 제한)로 돌림.
- **찾아낸 시험·코드 결함**: ① `util-worker-foreman/test_job_steps.py` 의 `C:/Python313/python.exe` 고정 경로 4곳 → `sys.executable`. ② `test_worker_reply_uses_real_who_text_and_message_time` 이 오늘 `17:20` 을 `sent` 로 잡는데 `message_time("오후 5:26", now)` 는 17:26 전에는 어제로 해석해 매일 00:00~17:25 에 실패 → `reply_at - timedelta(minutes=6)` 으로 수정. ③ `util-chrome-profiles/test_web_stop.py:33` 이 `2026-12-28 00:00` 만료 정지를 넣은 뒤 `now=` 없이 `blocked()` 를 불러 12-28 이후 늘 실패 → `now=datetime(2026, 12, 27, 23, 59, tzinfo=SEOUL)` 전달. ④ `util-ai-delegate/test_direct_work_hook.py` 10회 반복 결과 2/10 실패 확인(2회차: 부하 때 `_git(timeout=1.0)` 초과로 `0` 반환 — `test_commit_resets_baseline_for_first_followup_edit`·`test_heredoc_cd_and_30_lines`, 5회차: `elapsed=1.044s` 로 `< 1` 초과). 운영 `_git` 1초 제한은 그대로 두고, 시험 `setUp` 에서만 `timeout=max(timeout, 5.0)` 과 git 실행 3개 시험의 `elapsed < 5` 로 안정화(단언 삭제 없음). ⑤ `windows-latest` 첫 CI 에서 진짜 코드 결함 2건 발견·수정: `chrome_profiles.py:5229` 가 `_allow_log_last.get(key, 0.0)` 을 써 부팅 10분 안(새 VM) 권한 진단을 모두 버림 → `last is not None` 비교; `chrome_profiles.py:24421` 가 `user_idle_seconds() < elapsed` 를 써 같은 틱(0.0초) 안에서는 입력 중(`0.0`)에도 보냄 → `<=` 비교(참고: `chrome_profiles.py:17597` `_window_touched_at.get(hwnd, 0.0)` 은 `util-chrome-profiles/ISSUES.md` `ISSUE-294` 열린 항목으로 남김). ⑥ CI 환경 맞춤: `tzdata` 설치, `tzutil /s "Korea Standard Time"`, `test_phone_wake.py` 의 `mbcs` 한글 인코딩은 영문 윈도우 코드페이지라 `UnicodeEncodeError` 일 때만 건너뜀(한국어 윈도우에서는 그대로 실행), `test_comet_web.py` 4개 시험이 실제 코멧 `Local State` 를 읽어 실패하던 것에 기존 다른 시험과 같은 `comet_profiles` 대역 추가.
- **시험**: PR #372 CI 전체 초록(delegate 92 passed/5 skipped, foreman 233 passed, chrome-profiles 4묶음 2,198 passed/2 skipped, 최장 2m24s). 재실행에서 빠른 CI CPU 탓에 `test_ui_stall.py::test_monitor_slow_stage_name_and_thread_time_are_logged` 가 80ms 문턱 아래로 끝나 `StopIteration` → `UI_SLOW_MS + 30ms` 동안 실제 계산하도록 안정화.
- → 노하우: `SKILL.md` '고칠 때'
- **관련 파일**: `.github/workflows/check.yml`, `docs/TASKS.md`, `skills/util-worker-foreman/test_job_steps.py`, `skills/util-chrome-profiles/test_web_stop.py`, `skills/util-ai-delegate/test_direct_work_hook.py`.

### ISSUE-129: 완료 보고 확인 한 줄·큰 일 시작 전 질문 규칙 정리 (2027-01-02, 교사 승인 — T311)
- **종류**: 지침 정리
- **상태**: 🟢 고침(1-2, PR #370 보완·합침)
- **증상**: 시험 69개를 50개로 줄여 놓고 「모두 통과」로 보고한 일(`docs/knowhow/delegation.md` §3), 보고서 4쪽을 다 만든 뒤 1~2장을 원하셔서 다시 줄인 일(`docs/knowhow/school-reports.md` §3-1). 기존 사전 질문은 화면 일에만 걸려 있었다.
- **해결**: 첫 PR 에서 200자 제한을 맞추려다 원래 문장과 선생님 말씀 인용을 줄인 것을 되살리고, 글자 수 제한 없이 온전한 문장으로 두 규칙을 더함. ① 완료라고 쓸 때는 `확인:` 한 줄에 무엇을 무엇과 견주었는지(명령과 개수)와 못 본 것을 적고, 보지 않은 것은 '확인 안 함'으로, 시험 수가 앞보다 줄었으면 줄어든 수와 까닭도 적음. ② 화면이 아닌 큰 일(보고서·자동화·여러 단계로 나뉘는 일)도 시작하기 전에 저장소와 기록에서 알 수 있는 것을 먼저 찾고, 틀리면 다시 만들게 되는 것(분량, 받는 사람, 올해도 하는 일인지)만 추천을 붙여 3개까지 한 번에 여쭙기(작은 일과 이미 승인받은 일은 묻지 않음).
- **배운 것**: 글자 수를 묶자 선생님 말씀 인용이 지워짐 → 규칙 글을 고칠 때는 원래 문장은 두고 더한다.
- **남은 것**: `skills/util-worker-foreman/foreman.py` `scene_note` 경고와 `docs/worker/review-merge.md` PR 검토 표 요구는 화면 일 한정(글만 고치는 일이라 건드리지 않음). `delegate.py` 빈 답 실패 처리는 ISSUE-008 에서 이미 완료.
- → 노하우: `docs/knowhow/delegation.md` §1 (`SHARED_AGENTS.md`·`docs/CHIEF.md`·`docs/WORKER_GUIDE.md`·`docs/templates/INTENT.md`·`WORKER_START.md`·`docs/worker/review-merge.md` 함께 반영; 「원래 문장은 두고 더한다」는 여러 스킬이 함께 쓰는 문서 후보라 여기 기록만 하고 마지막 보고에 제안)
- **관련 파일**: `docs/TASKS.md`, 위 문서 7개.

### ISSUE-128: 여러 실행이 겹치면 계정 상태 저장이 죽거나 계정 목록을 빈 것으로 읽음 (2027-01-02, 교사 "가끔 실패하는 시험도 고쳐줘")
- **종류**: 동시 실행
- **상태**: 🟢 고침(1-2)
- **증상**: `test_refresh_keeps_changes_made_while_reading` 이 가끔 `_save` 의 `os.replace` 에서 `PermissionError`(12번 중 4번).
- **원인**: 시험이 아니라 도구 문제. 윈도우는 다른 실행이 `state.json` 을 읽거나 바꿔 끼우는 순간 읽기·바꾸기를 거절한다. `_save` 는 한 번 거절되면 죽었고, `_state` 는 거절된 것을 `{}`(계정 없음)로 보아 그 뒤 저장하면 계정 목록이 지워질 수 있었다. 프로세스 4개로 8초 읽고 쓰게 하니 예외 1847번, 빈 목록 809번. 실제로 목록이 지워진 일이 있었는지는 확인하지 않음.
- **해결**: `_when_unlocked` — `PermissionError` 면 5~30ms 쉬고 다시(5초까지). 끝내 못 읽으면 빈 목록 대신 오류로 멈춤. 파일이 아예 없을 때만 빈 목록.
- **시험**: 같은 경합에서 예외 0·빈 목록 0. 그 시험은 셋씩 동시에 45번 모두 통과. `test_state_waits_when_file_is_briefly_locked` 추가(고치기 전 코드에서 실패 확인).
- **남은 것**: 두 실행이 같은 순간에 '읽고 고쳐 저장'하면 한쪽 고침이 덮일 수 있는 것은 그대로(`_save_entry` 가 한 줄만 바꿔 틈을 줄여 둠, ISSUE-005·017).
- → 노하우: docs/knowhow/shared-state-files.md, SKILL.md '고칠 때'
- **관련 파일**: `delegate.py`, `test_delegate.py`.

### ISSUE-130: 자주 고치는 도구 셋 시험을 깃허브 자동 점검에 연결 (2027-01-02, 교사 승인 — T310)
- **종류**: 시험 자동화
- **상태**: 🟢 고침 (PR #372 검토·합침)
- **증상**: `util-ai-delegate`(3개 파일)·`util-worker-foreman`(5개 파일)·`util-chrome-profiles`(129개 파일) 시험이 `.github/workflows/check.yml` 에 없어 고칠 때마다 사람이 손으로 돌려야 했다.
- **해결**: 기존 `catalog`·`privacy`·`tests`·`node-tests`·`known` 칸은 두고 새 칸 셋을 더함. `util-ai-delegate`·`util-worker-foreman` 은 `ubuntu-latest`, `util-chrome-profiles` 는 PySide6·pywin32·uiautomation 시험이 많아 `windows-latest` 4묶음 병렬(파일 크기 기준 분배)로 돌림. `util-chrome-profiles` 는 한 pytest 프로세스로 몰아 돌리면 ~566번째 시험 부근에서 7분 넘게 멈춰 파일별 subprocess(파일당 180초 제한)로 돌림.
- **찾아낸 시험·코드 결함**: ① `util-worker-foreman/test_job_steps.py` 의 `C:/Python313/python.exe` 고정 경로 4곳 → `sys.executable`. ② `test_worker_reply_uses_real_who_text_and_message_time` 이 오늘 `17:20` 을 `sent` 로 잡는데 `message_time("오후 5:26", now)` 는 17:26 전에는 어제로 해석해 매일 00:00~17:25 에 실패 → `reply_at - timedelta(minutes=6)` 으로 수정. ③ `util-chrome-profiles/test_web_stop.py:33` 이 `2026-12-28 00:00` 만료 정지를 넣은 뒤 `now=` 없이 `blocked()` 를 불러 12-28 이후 늘 실패 → `now=datetime(2026, 12, 27, 23, 59, tzinfo=SEOUL)` 전달. ④ `util-ai-delegate/test_direct_work_hook.py` 10회 반복 결과 2/10 실패 확인(2회차: 부하 때 `_git(timeout=1.0)` 초과로 `0` 반환 — `test_commit_resets_baseline_for_first_followup_edit`·`test_heredoc_cd_and_30_lines`, 5회차: `elapsed=1.044s` 로 `< 1` 초과). 운영 `_git` 1초 제한은 그대로 두고, 시험 `setUp` 에서만 `timeout=max(timeout, 5.0)` 과 git 실행 3개 시험의 `elapsed < 5` 로 안정화(단언 삭제 없음). ⑤ `windows-latest` 첫 CI 에서 진짜 코드 결함 2건 발견·수정: `chrome_profiles.py:5229` 가 `_allow_log_last.get(key, 0.0)` 을 써 부팅 10분 안(새 VM) 권한 진단을 모두 버림 → `last is not None` 비교; `chrome_profiles.py:24421` 가 `user_idle_seconds() < elapsed` 를 써 같은 틱(0.0초) 안에서는 입력 중(`0.0`)에도 보냄 → `<=` 비교(참고: `chrome_profiles.py:17597` `_window_touched_at.get(hwnd, 0.0)` 은 `util-chrome-profiles/ISSUES.md` `ISSUE-294` 열린 항목으로 남김). ⑥ CI 환경 맞춤: `tzdata` 설치, `tzutil /s "Korea Standard Time"`, `test_phone_wake.py` 의 `mbcs` 한글 인코딩은 영문 윈도우 코드페이지라 `UnicodeEncodeError` 일 때만 건너뜀(한국어 윈도우에서는 그대로 실행), `test_comet_web.py` 4개 시험이 실제 코멧 `Local State` 를 읽어 실패하던 것에 기존 다른 시험과 같은 `comet_profiles` 대역 추가.
- **시험**: PR #372 CI 전체 초록(delegate 92 passed/5 skipped, foreman 233 passed, chrome-profiles 4묶음 2,198 passed/2 skipped, 최장 2m24s). 재실행에서 빠른 CI CPU 탓에 `test_ui_stall.py::test_monitor_slow_stage_name_and_thread_time_are_logged` 가 80ms 문턱 아래로 끝나 `StopIteration` → `UI_SLOW_MS + 30ms` 동안 실제 계산하도록 안정화.
- → 노하우: `SKILL.md` '고칠 때'
- **관련 파일**: `.github/workflows/check.yml`, `docs/TASKS.md`, `skills/util-worker-foreman/test_job_steps.py`, `skills/util-chrome-profiles/test_web_stop.py`, `skills/util-ai-delegate/test_direct_work_hook.py`.

### ISSUE-131: 세션별 훅·교사 확인 결과가 겹쳐 저장되며 이전 기록을 잃음 (2027-01-02)
- **종류**: 동시 실행
- **상태**: 🟢 고침 — 훅 세션 잠금을 2초까지 기다리고, 합치기 알림은 잠금 실패 때도 횟수 없이 보냄. 잠금 파일 첫 바이트 쓰기도 재시도 안으로 이동. 교사 확인 저장 실패는 시험 결과에 영향을 주지 않으며 CLI 에 경고.
- **시험**: `C:\Python313\python.exe -m pytest -q skills/util-ai-delegate/test_direct_work_hook.py` 21개 통과(21개 하위 사례 포함). 4개 실제 훅 프로세스 동시 실행과 잠금 시간 초과 합치기 알림도 따로 다시 통과. `teacher_check` 관련 시험 59개 통과; 저장 실패 뒤 통과 결과 유지 시험 포함.
- **남은 것**: 없음.
- → 노하우: `docs/knowhow/shared-state-files.md`

### ISSUE-127: 로그인된 코덱스 4개가 '로그인 안 됨'으로 남아 기간이 안 시작됨 (2027-01-02, 교사 "갱신시점을 지금부터한달이 되도록")
- **종류**: 계정 상태 표시
- **상태**: 🟢 고침(1-2) — 2-1(월) 07:00 예약 뒤 `start.log` 에서 이 네 계정이 시작됐는지 확인
- **증상**: 262a160·161·162·164 가 100% 인데 `start codex` 는 "기간을 시작시킬 계정 0개: 없음". 표에는 '로그인 안 됨 · 남은 100%' 가 함께 보임. 1-1 07:00 예약 실행도 `start.log` 에 이 넷이 같은 모양으로 찍히고 대상 0개 — 하루 늦게 선생님이 보고 아심.
- **원인**: `status: login` 은 실제로 한 줄을 보내 성공해야만 풀렸는데, 자동 선택과 `start` 는 그 표시가 있는 계정에 보내지 않음 → 한 번 붙으면 저절로 풀릴 길이 없음. 12-24 에 262a171·172 도 같은 모양이었으나 손으로 한 줄 보내 풀고 코드는 그대로 두었음(ISSUE-118). 그 표시가 처음 왜 붙었는지는 확인 못 함.
- **해결**: 네 계정에 `run --account … --once` 로 한 줄씩 보내 시작(다시 참 2-1 06:03, 다시 읽어도 시각이 안 밀림). `_refresh_codex` 가 사용량을 실제로 읽은 계정은 표시를 `ok` 로 풂. 못 읽은 계정(401 등)은 그대로 둠. 안티그래비티 쪽은 바꾸지 않음.
- **함께 고침**: `accounts --help` 가 `ValueError: unsupported format character` 로 죽던 것 — 도움말 글의 `%` 를 `%%` 로.
- **시험**: `test_refresh_codex_clears_false_login_mark`, `test_help_texts_print`(모든 명령의 도움말). 전체 59 passed, 5 skipped(3번 거듭).
- **남은 것**: 가끔 실패하던 `test_refresh_keeps_changes_made_while_reading` 은 ISSUE-128 에서 고침.
- → 노하우: SKILL.md '고칠 때'
- **관련 파일**: `delegate.py`, `test_delegate.py`.

### ISSUE-126: 총괄의 직접 브라우저 시험·합치기를 알림 (2026-12-30, 교사 결정)
- **종류**: 안전 장치
- **상태**: ✅ 해결됨 — 기존 `PostToolUse` 훅에서 실제 실행된 Playwright JavaScript 시험과 합치기 명령을 감지하고 세션별 빈도를 관리한다. 시험은 첫 회와 이후 5회마다, 합치기는 매번 알린다.
- **증상**: 기존 알림은 저장소 코드 줄 수만 세어 총괄이 직접 브라우저·e2e 시험이나 PR 합치기를 해도 알림이 없었다. 실제 명령은 앞에서 `cd`하고 셸 변수 경로를 써 파일을 못 찾아 감지하지 못했다.
- **해결**: 실제 실행 위치의 명령 모양으로 Node·Playwright 시험을 감지하고, foreman·GitHub·GitLab 합치기 명령을 매번 알린다. 도움말·`--no-merge`, 시험 파일 작성·검색, pytest·unittest, 위임 명령과 일상 `git merge`는 제외한다. 설정 파일은 바꾸지 않았다.
- **시험**: 파일이 없는 임시 cwd에서 실제 명령 A~G와 합치기·오탐 예외를 시험한다. 직전 Claude 기록 174개 Bash·PowerShell 명령을 대조해 시험 31개·합치기 4개 감지, 시험 표식 없는 Node 명령 4개 미감지, 잘못 감지 0개를 확인했다. 진짜 명령에서 안 잡힌 까닭 → 파일이 없는 상태로, 진짜 명령으로 시험한다.
- → 노하우: `SKILL.md` §총괄의 직접 코드 수정 알림.
- **관련 파일**: `direct_work_hook.py`, `test_direct_work_hook.py`, `SKILL.md`.

### ISSUE-125: 총괄의 나이스·하이톡 직접 화면 조작을 실행 전에 차단 (2026-12-29, 교사 결정)
- **종류**: 안전 장치
- **상태**: ✅ 해결됨 — `PreToolUse`에서 Bash·PowerShell 명령을 실행 단위로 나누고, 래퍼·변수 경로·따옴표 경로와 같은 폴더의 한 단계 import를 따라 실제 접속 코드인지 검사한다.
- **증상**: 기존 `PostToolUse` 훅은 저장소 코드 수정량만 세어 임시 스크립트로 9222 Chrome의 나이스·하이톡에 직접 붙는 실행을 막지 못했다.
- **해결**: `;`·`&&`·`||`·`|`·줄바꿈으로 나눈 각 실행을 검사하고 `env`·환경변수·`timeout`·PowerShell `&`·전체 경로 Python 실행을 읽는다. 한 줄 세미콜론 Python import, 셸 변수 경로, 따옴표 경로의 이웃 모듈도 따라간다. 실행 코드에 포트와 실제 연결 호출, 나이스·하이톡 표식이 함께 있을 때 차단하고 문서 heredoc·주소 문자열만 있는 코드는 통과시킨다. 명시적 `CHIEF_DIRECT_OK` 문구는 통과시키고 말씀·세션·시각만 별도 JSONL에 남긴다. 파일 읽기 1MB 제한, 오류 시 통과.
- **시험**: `python -m pytest -q skills/util-ai-delegate/test_direct_screen_hook.py skills/util-ai-delegate/test_direct_work_hook.py` 통과. 켜기 전 저장소 스크립트 1585개를 넣어 보고 총괄이 두 가지를 더 고침: `from . import x` 에서 오류가 나 통과하던 구멍, 수업 비서·BAT 런처·지식 받은함·지비톡처럼 늘 켜 두는 도구를 막던 것(`SAFE_SKILLS`). 켠 뒤 실제로 막히는 것을 보았고, 안내 글이 cp949 로 깨져 표준 입출력을 utf-8 로 고정함. `test_direct_screen_hook.py` 단독은 저장소 루트와 스킬 폴더 양쪽에서 통과. 실제 PreToolUse JSON 표준 입력 프로세스 시험 포함. 외부 `hook_cases.py` 확인용 15개 사례 모두 기대 결과.
- → 노하우: `SKILL.md` §총괄의 직접 코드 수정 알림.
- **관련 파일**: `direct_screen_hook.py`, `test_direct_screen_hook.py`, `SKILL.md`.

### ISSUE-124: 총괄의 직접 코드 수정을 세션별로 알림 (2026-12-28, 교사 승인)
- **상태**: ✅ 해결됨 — PR #330 main 반영, matcher 는 `Edit|Write|NotebookEdit|Bash|PowerShell`.
- **증상**: Bash·PowerShell 명령을 해석해 파일 경로를 알아내려던 방법은 셸 변수·`cd`·Python에서 이어 붙인 이름에 실패하거나 임시 파일을 셌다.
- **해결**: 명령 속 코드 파일 이름을 찾고 저장소 git 변경 파일 중 이름이 같으며 명령 실행 중 수정된 파일만 센다. 줄 수는 세션 상태의 파일별 git 줄 차이 증가분을 사용한다. `duration_ms`가 없으면 최근 10초를 쓴다. git 호출은 1초 제한, Windows에서는 창을 띄우지 않는다. 빌드·읽기·git checkout/pull/merge/rebase/stash는 세지 않는다. 오류는 조용히 무시한다.
- **시험**: 수정 전 회귀 시험 2개 실패, 수정 후 `C:/Python313/python.exe -m unittest -v test_direct_work_hook.py` 12개 통과. PR #330 검사는 모두 초록. `claude -p` 로는 Bash 가 자동 권한 검토에서 거부되어 확인하지 못했고, 총괄이 자기 대화에서 시험 저장소에 heredoc 으로 30줄을 써서 알림이 뜨는 것을 확인함(12-28).
- → 노하우: `SKILL.md` §총괄의 직접 코드 수정 알림.
- **관련 파일**: `direct_work_hook.py`, `test_direct_work_hook.py`, `SKILL.md`.


### ISSUE-123: 네이버 계정이 잠김 — 자동 로그인 횟수를 묶고 IMAP 접속은 끔 (2026-12-25, 교사 "이런일이 다시 안생기게 해야겠다")
- **상태**: 🟡 고침(시험만) — 다음에 네이버 메일 코드가 필요한 `relogin` 때 자동 로그인이 한 번에 되고 중앙 `.env` 옆 `naver_login\<아이디>.json` 에 남는지 확인
- **본 것**: 12-25 03:38 `relogin codex lee2131m` 이 네이버에 자동 로그인하자마자 `nid.naver.com/user2/help/idSafetyRelease` '회원님의 아이디를 보호하고 있습니다'(ISSUE-119). 휴대전화 확인과 비밀번호 바꾸기로 풂.
- **까닭(짐작)**: 네이버가 이유를 알려 주지 않아 확정은 못 함. 그 앞에 같은 계정으로 ① 클로바용 새 크롬에서 자동 로그인(12-24, personal-knowledge-inbox ISSUE-012) ② 다시 로그인 때마다 `mail_code._imap_works` 가 안 되는 IMAP 에 비밀번호로 접속 ③ 웹메일 자동 로그인이 겹쳤다.
- **고침**: 자동 로그인은 두고 횟수를 묶음 — 한 계정에 하루 2번까지, 막히면 24시간 쉼, 비밀번호를 바꾸면 바로 다시(`skills/_shared/naver_login.py`, 클로바·웹메일·다른 PC 를 함께 셈). 막히면 창을 한 번 앞으로 꺼내고 `NEED_LOGIN`, 사람이 로그인하는 창은 닫지 않음. `IMAP_HOSTS` 에서 네이버를 뺌(크롬 매니저 `chatgpt_web.py` 도 이 표를 써서 함께 막힘).
- **확인한 것(12-25 20:25)**: lee2131m 받은편지함은 로그인이 남아 있어 단추를 안 누르고 7초에 열림. 같은 계정의 클로바 자동 로그인은 한 번에 됨. 웹메일에서 로그인 단추를 누르는 길은 아직 모의 시험만.
- **되돌린 것**: 처음엔 자동 로그인을 아예 없앴다가 교사 "하게 해줘. 다만 여러번 시도해서 막히지 않게" 로 되살림(personal-knowledge-inbox ISSUE-016).
- → 노하우: SKILL.md '녹화해서 자동화 만들기'

### ISSUE-122: 다른 agy 계정으로 작업반장을 돌리면 기록이 가짜 홈에 남음 (2026-12-25, 총괄)
- **상태**: 🟢 해결(12-25) — 262a172 로 깃허브 한 바퀴(28분)를 돌려 기록이 모두 진짜 내 문서에 남고 가짜 홈에는 새 파일 0개
- **본 것**: 12-25 262a165 로 돌린 바퀴의 `drafts.md`·`sent.log`·사진이 `accounts\agy\262a165\home\Documents\my-skills-data` 에 남음. 그래서 `--account default` 로만 돌렸다.
- **까닭**: 계정을 나누려고 `USERPROFILE` 을 바꾸면 윈도우가 알려 주는 '내 문서'도 따라 바뀐다.
- **고침**: `_agy_home_env` 가 진짜 위치를 `MY_SKILLS_DOCUMENTS` 로 넘기고 `skill_env`(py·js)가 그것을 먼저 쓴다. `MY_SKILLS_DATA_DIR` 는 안 쓴다 — 크롬 매니저가 OneDrive 설정 대신 옛 사본을 읽게 된다.
- **옛 기록**: 262a165 의 보낸 기록 17건은 모두 진짜 `sent.log` 에 있음. 가짜 홈 파일은 그대로 둠.
- **시험**: `test_agy_fake_home_keeps_real_documents`
- → 노하우: 없음(저절로 됨)

### ISSUE-121: 크롬 매니저 사용량 수치가 덜 틀리게 (2026-12-25, 교사 "다음에 이렇게 수치 안틀리려면 어떻게")
- **상태**: 🟢 고침(12-25) — 12-28(월) 07:00 예약이 코덱스까지 도는지 `start.log` 로 확인
- **본 것**: 틀렸던 안티그래비티 22개 = 이 PC 도구 밖에서 씀 11(12-23 07:04 에 전부 읽은 값이 그대로 남음, 그 뒤 실행 기록 없음) · 다시 찼는데 모름 6 · 맡긴 뒤 조금 달라짐 5. 262a165 코덱스도 12-25 03:55 에 도구 밖에서 시작됨.
- **교사 결정**: 1시간마다 읽기는 과함 — 안 넣음. 코덱스는 월요일 안티그래비티 일괄 때 함께. 1월 1일 예약은 그대로, 그전에 다시 찬 것은 바로 시작해서 씀. 쓸 때 잘 읽으면 됨, 문제가 커지면 그때 다시.
- **고침**: ① 코덱스도 맡기기 직전에 남은 양을 읽어 다 쓴 계정은 건너뜀 ② 실제로 읽은 계정만 매니저에 적음(전에는 못 읽은 옛 값도 적어 다른 PC 의 맞는 값을 덮을 수 있었음) ③ `quota_read` 에 읽은 시각 → 매니저 풍선 도움말 '12/25 04:20에 읽음', 8일 넘으면 흐리게 ④ `pause` 로 건 쉬기는 새로 읽어도 남음(`held`, 풀기는 `resume`) ⑤ 월요일 예약을 `start all` 로, 코덱스 예약은 매일 → 매월 1일 07:00(교사 "매월 아닌가?"), 겹치면 차례로(`start.lock`).
- **한 것**: 다시 차 있던 코덱스 5개(a01051704120·iloveyou0828·tlsgks95012420·changsu423·lee2131m) 기간 시작(다시 참 1/24).
- **시험**: 여기 59 passed, 매니저 화면 시험 154 통과(속도 시험 하나는 따로). 실제 `accounts --refresh` 로 읽은 시각이 적힘.
- → 노하우: SKILL.md

### ISSUE-120: 로그인할 때 창이 화면을 가리고, 끝난 창이 남음 (2026-12-25, 교사 "창 안가리고 조용히 되면 좋은데")
- **상태**: 🟡 고침·부분 확인 — 다음 `relogin`·`add` 때 끝까지 조용히 되는지 확인
- **고침**: `quiet_window.py` — 로그인·메일 창이 뜨면 쓰던 창으로 되돌리고 점 하나로 잘라 안 보이게 그리게 함(util-chrome-profiles `quiet_view`, 그쪽 ISSUE-209). 사람이 할 일(보호조치·코드·비밀번호)이 있을 때만 앞으로. 끝나면 연 창을 닫음 — delegate 가 클리커를 바로 죽이지 않고 표준 입력을 닫아 스스로 정리하게(`--parent`).
- **함께 고침**: 네이버 보호조치 화면이면 바로 알리고 로그인을 거듭하지 않음(12-25 lee2131m).
- **실제 확인**: 메일함 열어 코드 메일 14통 셈, 진짜 Codex 로그인 화면의 입력칸·'계속' 읽음 — 둘 다 앞에 나온 시간 0초, 창은 닫힘. 글자를 넣고 넘어가는 것까지는 아직 안 해 봄.
- **시험**: 57 passed.
- → 노하우: SKILL.md '고칠 때'

### ISSUE-119: `relogin codex lee2131m` 이 메일함을 못 엶 — 매니저가 창 앱 ID 를 바꿔 우리 창을 못 찾음 (2026-12-25)
- **상태**: 🟢 해결됨(12-25) — 선생님이 네이버 보호조치를 풀고 비밀번호를 바꾼 뒤 `relogin` 성공
- **본 것**: 이메일·비밀번호까지 들어가고 '웹메일 받은편지함을 못 엶'. 메일 전용 창은 네이버 로그인 화면으로 떠 있었는데 앱 ID 가 `MySkills.Other`(크롬 프로필 매니저의 작업표시줄 묶음)라 `_mail_windows` 가 빈 목록.
- **고침**: `login_clicker._aumid` 가 창에 보관된 원래 값(`MySkills.OrigAppId`)을 먼저 읽음 — util-chrome-profiles ISSUE-155 와 같은 방법. 메일 창·크롬 프로필 창 찾기에 함께 적용.
- **시험**: 55 passed. 실제로 메일 창을 찾아 네이버 로그인까지 함.
- **확인**: 메일 코드까지 스스로 넣어 `Successfully logged in`, 사용량도 읽힘(남은 100%).
- → 노하우: SKILL.md '고칠 때'

### ISSUE-118: 크롬 매니저 코덱스 수치가 틀림 — `accounts --refresh` 가 코덱스는 안 읽음 (2026-12-24, 교사 "크롬프로필 반중력 코덱스 수치 맞나?")
- **상태**: 🟢 고침(12-24)
- **본 것**: 실제 값과 견주니 코덱스 22개 중 9개가 틀림 — 다시 찬 6개가 0·1 로 남음, 262a172 는 수치 없이 지난 날짜, 엣지 계정(changsu423@icloud)은 100(실제 75), 262a164 는 날짜가 2027 년. 안티그래비티는 42개 중 22개가 옛 값(새로 읽기로 맞춤).
- **원인**: 코덱스는 맡긴 뒤 남는 기록에서만 읽어, 다시 차거나 다른 곳에서 쓴 것이 안 보임. 매니저는 날이 지나면 날짜만 지움. 엣지 칸 이름(`edge:acct:`)을 몰랐음.
- **고침**: `codex app-server` 의 `account/rateLimits/read` 로 읽음(대화를 안 보내 사용량 안 듦) — `_read_codex_live`·`_refresh_codex`. 첫 대화 전 계정은 `resets_at` 을 비움. `start` 도 그 엔진을 먼저 새로 읽음. 앞날의 막힘(`paused_until`)은 손으로 건 것일 수 있어 안 풂.
- **시험**: 53 passed, 1 skipped. 실제 `accounts --refresh` 뒤 매니저 코덱스 칸이 읽은 값과 모두 같음(21개), `start codex --dry-run` 대상 5개.
- **남은 것**: lee2131m 은 다시 로그인해 읽힘(12-25, ISSUE-119) · 262a171·172 의 '로그인 안 됨'은 틀린 표시였음 — 한 줄 보내니 둘 다 답함, '사용 가능'으로 바뀌고 30일 기간 시작(다시 참 1/23 21:06, 선생님 허락).
- → 노하우: SKILL.md '고칠 때'

### ISSUE-117: 안티그래비티가 남은 2%짜리 계정부터 골라 긴 일이 바로 끊김 (2026-12-24, 홈페이지 바퀴에서)
- **상태**: 🟢 고침(12-24)
- **본 것**: 작업반장 바퀴를 맡겼더니 거의 다 쓴 계정이 먼저 뽑혀 도중에 한도에 걸리고 다음 계정이 이어받음.
- **원인**: 이번 주에 연 계정끼리는 '마지막 사용이 오래된 순'으로만 골라 남은 양을 안 봄.
- **고침**: 남은 15% 아래(`AGY_LOW_LEFT`)는 연 계정 가운데 맨 뒤 — 버리지는 않고, 새 계정을 열기 전에 씀.
- → 노하우: 없음

### ISSUE-116: 웍스 AI·비즈코더 세 계정 잇기 (2026-12-23, 교사 "세개 계정 있고 크롬으로 연결해서 로그인 하면 되는데")
- **상태**: 🟢 비즈코더 셋 연결(12-23). 웍스 로그인이 풀린 때 저절로 누르는 부분은 손으로 한 차례만 확인 — 다음에 풀렸을 때 `login` 으로 확인
- **계정**: 크롬 Default(iloveyou0828) = `lee2131@gbe.kr`(웍스 사용량 다 씀) · Profile 1(changsu423) = `tlsgks124@gbe.kr`(답 받음) · Profile 4(소연) = `silver120@gbe.kr`(답 받음). 샤한 프로필은 아님(선생님 확인)
- **만듦**: `bizcoder.py status | run | login` — login 은 단추까지 저절로(교사 "그것까지 자동화될텐데"), 이번 요청 번호(state)가 맞는 창에서만 '허용하기'. 다른 창에 가려지면 단추가 안 읽혀 앞으로 꺼냄. 웍스가 풀려 있으면 크롬이 채워 둔 메일·비밀번호로 '로그인'까지.
- **주의**: `bizcoder usage` 가 0원이어도 웍스 AI 웹과 한도를 함께 써서 막힐 수 있음 — 실제로 한 번 불러 봐야 앎.
- **본 것**: 웍스는 경북교육청용 `https://gov.wrks.ai/ko`(로그인되면 `/ko/agent` 로 넘어감). 비즈코더(`gov.bizcoder.ai`)도 웍스 계정으로 로그인. `bizcoder` 는 `XDG_DATA_HOME`·`XDG_STATE_HOME` 을 따로 주면 로그인이 나뉨(새 폴더에서 '로그인되어 있지 않습니다' 확인).
- → 노하우: SKILL.md 명령 줄

### ISSUE-115: 전주교대 팩트챗 API 로 Claude Code 쓰기 (2026-12-23, 교사 "전주교대 작업등은 지금 하자")
- **상태**: 🟢 됨(12-23) — `jnue.py run -p` 로 `claude-sonnet-5-6` 답 받음
- **크레딧**: 매달 20,000, 1일 0시 갱신(다음 2027-01-01), 12-23 까지 0 사용. 짧은 부름 한 번에 66.26 이 줄었고 Claude Code 가 셈한 값은 $0.066 → 1크레딧 ≈ $0.001, 한 달 ≈ $20 어치. 클로드 말고 GPT·Gemini 등도 같은 키.
- **근거**: 문서 https://docs.mindlogic.ai/docs/jnue/gateway — 주소 끝이 `/claude`, 키는 `ANTHROPIC_AUTH_TOKEN`(`ANTHROPIC_API_KEY` 아님), User-Agent 가 비면 403.
- → 노하우: 없음

### ISSUE-114: 다시 찬 안티그래비티 11개가 '다 씀'으로 적힌 채 놀음 · 다시 찬 계정의 기간 시작시키기 (2026-12-23, 교사 "월요일에 첫대화를 일괄 시작해서 갱신주기 맞추면")
- **상태**: 🔵 예약함(12-23, 선생님 "예약 … 지금 하자") — 12-28(월) 07:00 첫 실제 보내기 뒤 `start.log` 로 확인
- **본 것**: 42개를 직접 읽어 대조하니 19개 기록이 틀림, 11개는 남은 100%. `accounts --refresh` 가 `[WinError 2]`(agy.exe 없음)로 못 읽고도 아무 말 없이 옛 값을 남김. 두 번 재현, 그때 `agy\bin` 폴더 시각이 바뀜 — 스스로 새 판으로 바꾸는 듯(추정).
- **원인 확인(12-23 07:00)**: 예약과 같은 방식으로 예행하니 21개를 못 읽음. 그때 `agy\bin` 에 `.new`(300MB)를 받는 중이고 agy.exe 는 `.old` 로 바뀌어 1분 넘게 없다가 옛 판(1.6.1)으로 되돌아감. 혼자 `agy update` 하니 1.6.2 로 됨 → 읽기 전에 `_update_agy()` 한 번, 못 읽은 계정만 한 번 더. 다시 예행: 42개 다 읽음.
- **확인**: 안 쓴 계정(165·175)의 '다시 참'은 읽을 때마다 지금+7일 → 첫 대화에서 7일 시작.
- **고침**: `_run_process` 가 agy.exe 를 40초까지 기다림 · 새로고침을 넷씩 함께(3분 넘게 → 38초)·못 읽은 계정 ⚠ · `start` 명령(`_window_open`·`_start_windows`, 하루 몫에 안 셈).
- **예약**: 작업 스케줄러 둘(PC 가 꺼져 있었으면 켜진 뒤 돎) · `--scheduled` 는 20분 안에 다시 찰 계정을 기다리고 `start.log` 에 적음.
- **시험**: 48 passed, 1 skipped. 실제 `start --dry-run` — 대상 16개(안티그래비티 11·Codex 5), 못 읽은 계정 0.
- **관련**: `docs/reviews/workflow-2026-12-23.md`
- → 노하우: SKILL.md '고칠 때'

### ISSUE-113: Codex 가 30초 만에 '못 했습니다' — 추가한 계정은 생각 수준 'none' 으로 돎 (2026-12-22, 총괄 발견 — 크롬 프로필 173·174·176 맡기기 네 번 실패)
- **상태**: 🟢 해결됨
- **본 것**: `runs/*codex*.log` 머리 `model: gpt-6-luna` · `reasoning effort: none` — 12-20 오후부터 default 계정 빼고 전부. 사용량 남은 계정(yi2131 90%·lee2131 94%·hansoyeon080 86%)도 명령 5번·2만 토큰에서 '도구 출력이 길어'·'지침이 충돌'·'마치지 못했습니다'로 끝냄. 앱 기본 `~/.codex/config.toml` 에만 `model_reasoning_effort = "high"` 가 있고, delegate 가 만든 계정별 CODEX_HOME 엔 없음.
- **고침**: `_command`·`continue`(resume) 의 `codex exec` 에 `-c model_reasoning_effort="high"`(`CODEX_REASONING`).
- **시험**: 전체 43 passed. 실제로는 다음 맡기기 로그 머리가 `reasoning effort: high` 인지.
- → 노하우: `docs/knowhow/delegation.md` §2

### ISSUE-112: 안티그래비티 계정이 45개로 늘어 하루 몫을 두 배로 · 이번 주에 쓰기 시작한 계정은 몫에 안 셈 (2026-12-22, 교사 "안티그래비티는 많이 생겨서 제한 늘려야겠다")
- **상태**: 🟢 해결됨
- **본 것**: `accounts` — agy 45개, 181~198 은 12-18 에 쓰기 시작해 15~72% 남았고 12-25 에 다시 참. 옛 규칙은 '오늘 연 계정'만 몫 밖이라, 이 계정들을 마저 쓰는 것도 새로 여는 것으로 세어 몫(평일 5)을 금방 채움 → 남은 양이 버려짐.
- **고침**: `_agy_accounts_per_day` 평일 2N/9·주말 4N/9 · `_agy_open_this_week`(쓴 % ≥1 이고 `resets_at` 이 미래) 인 계정은 몫에 안 세고 고르기 순서도 앞으로.
- **시험**: `test_agy_accounts_per_day_follows_pool_size`·`test_agy_account_opened_earlier_this_week_is_not_new`, 전체 43 passed.
- → 노하우: 없음(SKILL.md 하루 몫 줄 고침)

### ISSUE-111: Codex 가 한글을 `???` 로 깨뜨리고 2~3분 만에 '완료 못 함'으로 멈춤 (2026-12-19, 총괄 발견 — util-chrome-profiles ISSUE-151 맡기기 두 번 실패)
- **상태**: 📌 조사 필요
- **증상**: 같은 날 오전 ISSUE-153(420초)은 정상. 오후 151 은 202초·97초 만에 '완료하지 못했습니다' + 새 코드 한글 문자열·주석이 `???`. 지시서에 "UTF-8 로, `???` 0 확인" 넣어도 같음. 같은 지시서로 안티그래비티는 256초에 다 하고 한글 정상.
- **의심**: 이 PC(PC) Codex 의 셸이 PowerShell 5.1 기본 코드페이지로 파일을 씀 · default 계정이 ISSUE-110 으로 yi2131 로 바뀐 뒤 처음 맡긴 일.
- **당분간**: 한글 문구가 많은 일은 `--engine agy` 먼저. Codex 결과는 합치기 전 `git diff | grep -c '???'`.

### ISSUE-110: 집 PC 에서는 은정·네이버엣지 Codex 를 먼저 — 그 두 계정은 집 PC 에서만 됨 · 'default' 줄이 옛 앱 계정 사용량을 들고 있음 (2026-12-19, 선생님 "코덱스 은정과 네이버엣지는 집pc에서만 코덱스 쓸수 있어서 코덱스 집에서 쓸때는 이것 먼저해주면 좋겠고")
- **상태**: 🟡 코드 됨 (실제 계정 `pin-pc` 설정은 총괄)
- **본 것(12-19, 집 PC `PC`)**: `accounts` 의 `codex default` = `262a168` 막힘 ~12-22(옛 값)인데 `app-account` 는 `default(yi2131@naver.com)` — 앱 계정을 바꿔도 default 줄의 이메일·사용량이 안 바뀜. 매니저 칸: 네이버엣지(`edge:acct:yi2131@naver.com`) Codex 100% ~01-18, 은정(`a01051704120`) 10% ~12-22.
- **안**: 계정 줄에 `only_pc`(COMPUTERNAME) — 그 PC 에선 같은 엔진 안에서 맨 앞, 다른 PC 에선 자동 선택에서 뺌. `default` 는 앱 auth.json 이메일로 판단(이메일이 바뀌었으면 줄의 이메일 고치고 막힘·사용량을 비움). 명령 `pin-pc <engine> <name> [--clear]`. 이메일로도 지정(`--email`).
- **해결**: ① `_account_entry` 에 `only_pc`(대문자 `COMPUTERNAME`) 보존. ② `pin-pc <engine> [name | --email 주소] [--pc 이름] [--clear]` 명령 추가(`_save_entry` 로 해당 줄만 저장). ③ `_run` 자동 선택에서 다른 PC 전용은 제외, 이 PC 전용은 엔진 순서 뒤 맨 앞 정렬(`--account` 직접 지정은 허용). ④ `_sync_default_email(state)` 로 `_run`·`_accounts`(및 codex `pin-pc`) 앞에서 `~/.codex/auth.json` 이메일과 `codex/default` 가 다르면 이메일을 고치고 `paused_until`·`used_percent`·`resets_at`·`day` 를 비운 뒤 `_save_entry`. ⑤ `accounts` 출력 상태 뒤에 `[PC이름 전용]` 표시.
- **시험**: `test_delegate.py` 에 5개 추가(`test_pinned_account_for_this_pc_is_chosen_first_despite_later_last_used`, `test_account_pinned_to_other_pc_is_skipped_in_auto`, `test_explicit_account_uses_other_pc_pinned_account`, `test_sync_default_email_clears_old_pause_and_usage`, `test_pin_pc_by_email_and_clear_and_accounts_label`). `use_tmp_data` 에서 `_app_home` 도 임시 폴더로 막음. `python -m pytest -q skills/util-ai-delegate` → 42 passed, 1 skipped.
- **남은 일**: 총괄이 실제 집 PC 에서 은정·네이버엣지 계정에 `pin-pc` 실행 및 `accounts` 확인.
- → 노하우: `SKILL.md` 사용법(`pin-pc`)·'고칠 때'
- **관련 파일**: `delegate.py`, `test_delegate.py`, `SKILL.md`.

### ISSUE-017: 작업 출력 속 '401'·'429' 로 계정이 로그인 안 됨·막힘 처리, `accounts --refresh` 가 상태를 통째로 덮어씀 (2026-12-13)
- **증상**: 가짜 실행으로 재현(실제 PC 에서 일어난 것을 본 것은 아님). ① 시간 초과로 끝난 일의 출력에 `파일.py:401` 이 있으면 그 계정이 '로그인 안 됨'이 되어 자동 선택에서 빠짐. 'rate limit'·'auto-denied' 같은 글도 막힘·권한 거절로 읽힘. ② `accounts --refresh` 가 처음 읽은 상태를 통째로 저장해, 읽는 동안 다른 실행이 한 add·remove·마지막 사용이 지워짐.
- **원인**: ① `_failure_kind` 가 전체 출력에서 글자만 찾음(Codex 는 작업 과정을 모두 출력). ② `_accounts` 가 `_save(state)` 를 씀('고칠 때'의 `_save_entry` 규칙과 다름).
- **해결**: ① 출력·오류 각각의 마지막 20줄(`_error_tail`)에서만 찾고, 401·429 는 상태 번호 모양일 때만(`_has_status`). ② 계정마다 새로 읽어 그 줄만 저장.
- **시험**: `test_words_in_work_output_are_not_login_or_quota`, `test_real_cli_errors_at_end_are_still_detected`, `test_refresh_keeps_changes_made_while_reading` (26 passed, 1 skipped — 실제 CLI 는 부르지 않음).
- **남은 일**: 실제 CLI 의 오류 문구가 끝 20줄 안에 나오는지는 교사 PC 에서 막힘이 생길 때 `runs\` 기록으로 확인. `--refresh` 가 손으로 건 안티그래비티 `pause` 를 푸는 것은 그대로 둠(의도 확인 필요).
- → 노하우: `SKILL.md` '고칠 때'
- **관련 파일**: `delegate.py`(`_error_tail`·`_has_status`·`_failure_kind`·`_accounts`), `test_delegate.py`.

### ISSUE-016: 부서별 교육활동 평가 자료를 공문만 보고 맡겨 사실·묶음이 틀림 (2026-12-17, 선생님 확인)
- **증상**: 체육 업무 평가표(서식5)를 문서등록대장 공문 199건만 보고 보완해 맡김 → 선생님: 대회 수상은 없었음(다른 교사 지도 학생의 1위를 수상처럼 둠), 운동회는 2월에 협의했음('늦게 정해짐'은 틀림), 노션에 적은 이야기(스포츠클럽 운영 규정과 수당 규정이 함께 있는데 수당은 안 줌 등)가 빠짐, 비슷한 칸은 묶을 것, '2027 반영 행사'에는 할 행사만.
- **원인**: 공문은 '무엇을 언제 냈나'만 있고 경위·문제·선생님 의견은 노션 프로젝트 DB·업무일지와 옵시디언 일기에 있음. 총괄이 그것을 읽지 않고 공문 제목으로 평가 문장을 지어 넣음.
- **해결**: 노션 검색 API(낱말별) + 프로젝트 DB 페이지 본문 + 업무일지 DB, 옵시디언 daily grep 으로 사실을 모아 5칸으로 다시 묶어 보냄(보완2). 평가 문장은 기록에 있는 것만, 없으면 【확인】.
- → 노하우: SKILL.md '보고서·서식 일 맡기기'(평가·의견 문서는 노션·일기 먼저)

### ISSUE-012: 학교 PC 에서 `add-all agy` 가 로그인 단추를 안 누름 — 클리커가 조용히 안 뜸 (2026-12-15, 선생님 "자동으로 못 누른 것 같다")
- **증상**: `add-all agy` 가 `agy login --no-browser` 만 띄우고 멈춤. login_clicker 프로세스가 없음, 아무 글도 없음.
- **원인**: `_start_clicker` 가 `.env UIA_PYTHON` 이 없으면 `C:\Python313\python.exe` 만 보고, 없으면 말없이 None. 학교 PC(DESKTOP-75CHOPF)에는 Python313 이 없고 uiautomation 은 `%LOCALAPPDATA%\Programs\Python\Python311` 에 있다. `.env` 는 두 PC 공용이라 경로를 박을 수 없다.
- **해결**: `_uia_python()` — .env → C:\Python313 → `%LOCALAPPDATA%\Programs\Python\Python3*` → `C:\Python3*` 중 `import uiautomation` 되는 첫 것. 못 찾으면 '클리커를 못 띄움' 을 찍는다. 시험 34 passed.
- → 노하우: SKILL.md '## 고칠 때' 클리커 줄

### ISSUE-011: Codex 앱 대화를 총괄이 이어 쓰기 — 사용량 끊기면 앱 계정 바꿔서 (`continue`·`app-account`, 2026-12-15, 선생님)
- **까닭**: 작업반장은 선생님이 Codex 앱(데스크톱·VS Code)에서 돌린다. 무료 계정이 바퀴 도중 끊기면 선생님은 앱에서 다른 계정으로 로그인해 같은 대화를 잇는다 — 맥락이 남고 선생님이 나중에 앱에서 읽고 이어 말할 수 있다. 총괄은 앱 화면을 누를 수 없어 같은 일을 CLI 로: `codex exec resume <대화 id> "<글>"` 를 `CODEX_HOME=~/.codex`(앱과 같은 곳)로 돌리면 같은 대화에 이어 쓰인다.
- **만든 것**: `continue`(대화는 `~/.codex/state_*.sqlite` threads 에서 최근 작업반장 것, 앱이 도는 중이면 손대지 않음 — 30분 넘게 그대로면 멈춘 것으로) · 끊기면 그 계정 `paused_until` → `--switch` 면 `accounts/codex/<이름>/auth.json` 을 `~/.codex/auth.json` 에 끼워 같은 글로 다시(계정 5개까지, 지금 앱 계정과 같은 이메일은 뺌) · `app-account [이름|--next|--restore]` · 원래 앱 계정은 `app-auth/original.json` 에 한 번만 백업. 토큰은 안 찍고 이메일만. 상태 파일에 `app_account` 칸을 남김(전에는 `_state()` 가 엔진 칸만 남겨 버려졌음).
- **덧(총괄)**: 지시를 받은 Codex 계정이 만들다 사용량으로 끊겨(60k 토큰) 총괄이 마무리했다. 계정들이 12-22 무렵 같이 풀리는 것을 보면 무료 Codex 몫은 주 단위로 보임.
- **첫 실제 시험(12-15 08:0x)**: 다섯 계정을 차례로 바꿨지만 모두 '끊김'으로 처리 — 버그: 실행 뒤 대화 상태를 볼 때 실행 전의 07:42 끊김 기록을 다시 읽음(그래서 다섯 계정에 같은 22일 13:21 이 적힘). 고침: 실행 뒤에 새로 쓴 줄만 봄(`_thread_state(skip=)`), 새 줄이 없으면 진짜 오류 글을 보이고 멈춤. 진짜 까닭은 `thread … already has an active writer` — **VS Code Codex 패널(대화 source=vscode)이 그 대화를 열어 두면 CLI 는 이어 쓸 수 없다.** `--remote` 로 앱에 붙는 길은 `~/.codex/app-server-control/app-server-control.sock` 이 없어(os error 10050) 막힘. → active writer 면 계정을 더 바꾸지 않고 "앱에서 다른 대화로 옮기거나 닫은 뒤 다시"(종료 4). 잘못 막힘 적힌 다섯 계정은 `resume` 으로 풂.
- **앱 끄고 켜기(12-15 선생님 "보인다. 자동으로 끄고 켜는 것도 넣어라")**: 데스크톱 앱(작업표시줄 ChatGPT, `OpenAI.Codex_…\app\ChatGPT.exe`, 대화 source 는 vscode 로 적힘)이 켜져 있으면 선택 안 한 대화도 active writer. 창 닫기는 트레이로 가 소용없고 프로세스를 다 꺼야 함 → 앱 끈 채 07:16 대화에 시험 글 → 한나 계정으로 '이어짐' → 앱 다시 켜니 그 대화 끝에 보임(선생님 확인). `--restart-app`(끄기 → 이어 쓰기 → `shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App` 다시 켜기, 실패해도 켬, 다른 대화가 도는 중이면 안 끔) 실제로 한 번 돌려 '자동 이어짐' 확인. 지금 앱 계정은 로그인 파일 이메일로 알아봄(선생님이 앱에서 바꿔도 맞게).
- **남은 것**: 계정을 바꾸면 열려 있는 앱은 다시 열어야 바뀐 계정을 씀(`--restart-app` 이면 저절로). 앱이 열린 채 자기 토큰을 새로 고치면 auth.json 을 덮을 수 있음 — 실제로 쓰며 확인.

### ISSUE-010: 학교 PC 에서 맡기기가 '모든 계정이 막혔거나 로그인되지 않았습니다' (2026-12-14, 총괄)
- **증상**: 지도서 요약을 `run --engine codex` → exit 3 `codex/default: 2026-12-24`, `--engine agy` → exit 3 `agy/default: 2026-12-17`. `accounts` 에 기본 계정 하나씩뿐.
- **원인**: 계정 등록(`add-all`)은 PC 마다 따로인데 이 PC(DESKTOP-75CHOPF, 학교)는 아직 안 함 — 여러 계정은 집 PC 에만. 기본 계정은 둘 다 사용량 소진.
- **한 것**: 이번 일은 총괄이 지도서에서 필요한 쪽만 골라 읽어 직접 정리. 학교 PC 에서 쓰려면 선생님이 한 번 `python skills/util-ai-delegate/delegate.py add-all codex`·`add-all agy`(로그인은 클리커가 대신 누름).
- → 노하우: 없음 (SKILL.md '학교 PC' 줄에 이미 있음)

### ISSUE-009: 계정 폴더가 나뉘어 지식이 따로 쌓임 — 모든 계정이 같은 공용 지식 안내를 읽게 (2026-12-13, 교사 "로그인 때문에 폴더를 둔 것은 이해하지만 최대한 지식은 함께 쌓이길 바란다")
- **증상**: 맡긴 Codex·Antigravity 대화는 계정마다 가짜 홈(`accounts\<엔진>\<계정>`)에 남아 ChatGPT 데스크톱·Antigravity 앱에서 안 보이고, 계정마다 따로 논다.
- **본 것**: 기본 계정의 전역 지침 `~\.codex\AGENTS.md`·`~\.gemini\GEMINI.md` 는 비어 있었고, 계정 폴더에는 아예 없었다. Codex `memories` 도 비어 있음. 실제로 쌓이는 지식은 저장소 문서(AGENTS·CLAUDE·KNOWHOW·ISSUES)와 OneDrive 공용 기억뿐.
- **해결**: `SHARED_AGENTS.md`(공용 지식 안내)를 실행 전마다 그 계정의 전역 지침에 표시 줄 사이 묶음으로 넣는다(`_share_knowledge`·`merge_shared_block`) — 기본 계정 포함, 사람이 쓴 부분은 그대로. 지금 등록된 계정 모두에 한 번 넣음. 대화 기록 자체를 합치지는 않는다(앱마다 기록 DB 가 계정 폴더 안이라 합치면 꼬일 수 있음) — 보이게 하려면 `--account default`.
- **시험**: `python -m pytest -q skills/util-ai-delegate` (`test_shared_block_keeps_human_text_and_replaces_old_block`).
- → 노하우: `SKILL.md` '엔진과 계정'(지식은 계정이 달라도 함께 줄)
- **관련 파일**: `delegate.py`, `SHARED_AGENTS.md`, `test_delegate.py`.

### ISSUE-008: 맡긴 일이 아무것도 안 하고 '성공'으로 끝남 — 답 빈 실행·권한 거절 (2026-12-13, 총괄이 작업반장 도구 고치기를 맡겨 본 실험)
- **증상**: `run --cd <작업폴더> --write --prompt-file …` 로 코드 수정을 맡겼더니 ① 안티그래비티(262a161)가 7초 만에 빈 답으로 끝났는데 `engine=agy … seconds=7.0`, 종료 0 — 성공처럼 보였다. 로그: `jetski: no output produced — a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied`. ② `--engine codex --write` 는 파일 읽는 명령부터 `approval request failed` 로 거절돼 "실행 권한이 있는 작업공간에서 다시 요청해 달라"는 답만 남겼다.
- **원인**: `_failure_kind` 가 '정상 종료·막힘 말 없음'이면 답이 비어도 `ok` 였다. `--write` 는 이 PC 에서 명령 실행 권한을 주지 못한다(안티그래비티 headless 는 물을 수 없어 거절, Codex 윈도우 샌드박스도 거절).
- **해결**: 답이 비면 `error`, 권한 자동 거절 문구면 `denied` — 그 엔진의 남은 계정은 건너뛰고 다음 엔진으로. SKILL.md 사용법에 '코드 고치고 시험 돌리는 일은 `--full` + 따로 작업 폴더'.
- **시험**: `python -m pytest -q skills/util-ai-delegate`.
- → 노하우: `SKILL.md` '고칠 때'(답 비면 실패·denied 줄), 사용법 `--full` 설명
- **관련 파일**: `delegate.py`(`_failure_kind`·`cmd_run` 계정 고르기), `test_delegate.py`(`test_empty_or_denied_run_is_not_success`).

### ISSUE-001: 교사 PC에서 실제 CLI 로그인·전환 확인 (2026-12-12)
- **상태**: 🔵 진행 중
- **한 일**: 기본 계정으로 Codex `PONG`(4.4초)·Antigravity `PONG`(8.2초)·`accounts` 확인 (Claude Code, 12-12).
- **남은 일**: 사용량이 막혔을 때 실제로 다음 계정으로 넘어가는지 본다. Codex는 12개를 등록했고 164·172가 막혀 건너뛰는 것을 확인했다. Antigravity 가짜 홈 방식은 12-12에 확인했다(→ ISSUE-005).
- **관련 파일**: `delegate.py`, `test_delegate.py`
- → 노하우: `SKILL.md` '고칠 때'

### ISSUE-007: 매달 하는 메모 계정 다시 로그인을 녹화해 자동으로 (2026-12-13, 교사 요청)
- **상태**: 🔵 진행 중
- **요청**: "내가 하는 과정을 녹화하고 중요 정보는 개인 클라우드에만, 시스템 매크로 부분은 스킬로. 실수는 버리고 그대로 따라 하게. 병목은 사람이다."
- **한 일**: `login_recorder.py` 로 lee2131m·makemusicals(네이버)·yi2131@nate.com 로그인을 녹화했다. 값은 종류만 남긴다. 정리한 절차는 `recipes/openai_email_login.json`. 클리커 `--memo` 가 이메일·비밀번호·코드를 넣는다. 사람이 웹메일에서 코드를 보던 단계는 `mail_code.py`(IMAP)로 바꿨다. `relogin` 명령도 만들었다.
- **12-13 이어서**: `.env` 에 넣음(메모 계정 ChatGPT 비밀번호는 공통 `PW` 하나). 핫메일 IMAP 은 막혀 있고 네이버는 앱 비밀번호를 못 만든다 → 웹메일 자동화(`webmail_code.py`, 메일 전용 크롬). **yi2131(핫메일) 성공**(코드는 사람), **lee2131(교육넷) 성공**(이메일·비밀번호·코드 모두 자동, 코드 넣기만 고친 코드로 한 번 손댐). 처음 시도는 계정별 `PW_` 값(메일 비밀번호)을 ChatGPT 에 8번 넣었다 → '틀림'이면 바로 멈추게 고침.
- **12-13 한 번에 돌림(`relogin codex --memo`)**: lee2131m(네이버)·lee2131(교육넷) 사람 손 없이 성공. yi2131-21(네이트)은 IMAP 이 'socket error: EOF' 로 계속 끊겨 사람이 코드. yi2131(핫메일)은 새 메일이 왔는데 수로 세어 못 알아봄(목록이 일부만 그려짐) → 줄 글(시각 포함) 비교로 고침. makemusicals 는 받은편지함을 미리 못 열어 옛 코드를 거듭 넣다 '시도가 너무 많습니다' → 코드는 한 번만, 그 글이면 멈춤, 미리 못 셌으면 새 메일 기다림, 준비 한 번 더.
- **남은 일**: ① makemusicals 다시. ② 네이트 IMAP 이 계속 끊기면 네이트도 웹메일로.
- → 노하우: `SKILL.md` '매달 다시 로그인'·'고칠 때'

### ISSUE-006: Antigravity 하루 몫 제한·크롬 프로필 매니저 사용량 맞추기 (2026-12-12, 교사 요청)
- **상태**: 🟡 코드·시험 끝, 다음 외출 반복에서 실제로 멈추는지 확인
- **요청(말 그대로)**: "안티그래비티의 토큰으로는 학교 pc에서 가벼운 작업 돌릴 때 쓰는 역할이 또 있어서...오늘 과하게 쓴듯하다. 7일 기준이라 하루에 20%이상 쓰면 좀 그렇네 주말에는 좀 더쓴다고 해도... 내가 맡겨놓고 갈때는 과하게 많이 하지 말고 위의 정도 쓸 양을 시키면 좋겠네" / "사용량 크롬프로필에 맞게 고치기도 해야할듯. 안티그래비티 는 다썼다 남았다 정도면 될듯하고" / "쓰면서 최신화 하면 될듯한데" / (고친 뒤) "계정마다 그렇게 하면 안되고...계정이 총 10개면 주말에 2개씩 쓰고 평일에 한개씩 쓴다 뭐 이렇게 쓰는게 맞을거야 원래 양이 적어서."
- **원인**: 12-12 외출 두 바퀴에서 안티그래비티 계정 여럿이 15~18분 만에 주간 한도를 다 썼다. 막는 장치가 '0%면 건너뜀'뿐이었다. 매니저 칸은 손으로 적은 값이라 실제와 달랐다.
- **해결**: 처음엔 계정마다 하루 평일 20%·주말 30%(실행 중 45초마다 확인해 멈춤)로 했으나, 교사가 '계정 수로'라고 고쳐 줌 → 계정을 통째로 쓰고 하루에 새로 여는 계정 수를 묶는다(N개면 평일 N/9·주말 2N/9, 내림, 최소 1; .env로 고정 가능). 오늘 연 계정을 먼저 마저 쓴다. 실행 중 멈추기는 필요 없어져 뺐다. 남은 1% 이하는 다 쓴 것으로 봄. 실행·`accounts --refresh` 때 매니저 `config.json`의 `acct:<메일>` 칸을 맞춤(코덱스 수치=남은 %·날짜, 안티그래비티=다 썼으면 날짜·아니면 비움, `×` 계정은 안 건드림).
- **적용**: `accounts --refresh`로 매니저 칸 23개를 맞췄다. 지금 남은 안티그래비티는 176(100%, 12-19 19:06 다시 참) 하나다. 12-12(토)는 쓸 수 있는 19개 → 하루 몫 4개인데 이미 17개를 열어 176은 다음 날부터 쓴다.
- **시험**: `test_agy_accounts_per_day_follows_pool_size`, `test_agy_new_account_waits_when_todays_accounts_used`, `test_agy_account_opened_today_is_finished_first`, `test_manager_sync_codex_score_and_agy_spent` — 전체 15 통과.
- **관련 파일**: `delegate.py`, `test_delegate.py`, `SKILL.md`
- → 노하우: `SKILL.md` '엔진과 계정'

### ISSUE-005: Antigravity 먼저 쓰기·여러 계정 자동 로그인 (2026-12-12, 교사 요청)
- **요청**: Antigravity는 주 단위라 먼저 다 쓰는 것이 이득이다. ChatGPT처럼 계정을 돌려 가며 쓴다.
- **한 일**: 자동 선택 순서를 Antigravity → Codex로 바꿨다. `agy usage`로 남은 %를 읽는다(기본 계정 262a168은 6%, 12-19 07:00에 다시 참). 가짜 홈 폴더로 계정이 나뉘는 것을 확인했다. `agy login --no-browser` 자동 로그인을 만들었고, 262a160은 사람 손 없이 성공했다(이번 주 0%라 12-18 21:40까지 건너뜀).
- **시행착오**: ① 구글 '앱 확인' 화면의 '로그인' 단추를 몰라 이메일 글자만 5분 동안 눌렀다. ② 누른 뒤 요소 이름을 읽다가 COM 오류로 클리커가 죽었다. ③ 콜백 주소에 code가 없었다(화면 글자로만 보임). ④ 클리커가 죽어도 agy가 5분을 기다렸다. 모두 고쳤다(`SKILL.md` '고칠 때').
- **add-all agy 결과(12-12 15시대)**: 22개 중 15개가 로그인됐다. 남은 %가 있는 계정은 162·170·173·tlsgks95012420(99%), hansoyeon080(30%), default·iloveyou0828(6%), 175(3%), a01051704120(2%)이다. 나머지는 이번 주를 이미 다 써서 다시 찰 때까지 건너뛴다.
- **첫 시도에서 못 본 이유**: 로그인 링크가 기존 창(작업자 대화 탭)의 뒤 탭으로 열렸다. 클리커는 창마다 보이는 탭만 읽어서 못 찾았다. 링크를 `--new-window`로 열게 고쳤다.
- **17시대 정리**: 선생님이 앱에서 다시 로그인해 default가 176이 됐다. 163·168·changsu423을 추가로 등록해 모두 **19개**다. changsu423이 실패한 원인은 그 프로필에 남은 옛 로그인 창 3개였다. 그래서 클리커는 이제 시작 뒤 새로 열린 창만 본다.
- **남은 일**: 161·171·172·174는 구글 비밀번호가 필요하다(.env). 로그인 안 된 계정은 자동 선택에서 뺀다. 외출 반복에서 Antigravity가 먼저 쓰이는지 본다(12-12 16시대 2바퀴).
- **외출 반복 실제(12-12 15:47~)**: 1바퀴에서 안티그래비티 계정이 차례로 쓰였다. 계정마다 15분쯤 일하다 "Individual quota reached"로 막혔다(1427·default·175·hansoyeon080·iloveyou0828는 바로, 170·173·tlsgks·162는 일하다). 다음 계정이 처음부터 다시 돌면서 169에 같은 지시가 거듭 나갔다(작업반장 ISSUE-036). 17:02부터는 Codex가 이어받았다. → 막힌 계정의 진행을 다음 계정에 넘기게 고쳤다.
- → 노하우: `SKILL.md` '엔진과 계정'·'고칠 때'

### ISSUE-004: 외출 중 반복 실행 첫 시험 (2026-12-12)
- **상태**: 🔵 진행 중
- **한 일**: 선생님이 `away_loop.py 12`를 켜고 외출했다. 1바퀴(12:38~12:47, 계정 a2, 544초, exit 0)에서 그룹 5개 report를 남기고, 여쭐 것 3개(Edge 결과보고서 자료, 소연 소설 장면 순서, 169 U1212-3 구현 여부)를 모았다. 옵시디언 그룹의 162 대화 확인은 'Chrome 전환 문제'로 막혀 기록만 했다.
- **문제**: 2바퀴가 13:38에 시작한 뒤 프로세스가 사라졌다. 로그는 끝날 때만 써서 남지 않았다. 창을 닫았는지 다른 원인인지는 모른다.
- **고친 것**: 스크립트를 my-skills-data에서 스킬 폴더로 옮겼다(옛 위치는 새 파일로 넘겨 줌). 로그는 바퀴 시작 때 먼저 쓴다.
- **남은 일**: 다음 외출 때 2바퀴 이상 이어지는지 확인한다. 162 'Chrome 전환 문제'는 작업반장 쪽에서 원인을 확인한다. Antigravity는 아직 이 반복에 쓰이지 않았다(Codex만).
- → 노하우: `SKILL.md` '외출 중 돌리기'·'고칠 때'

## 📌 백로그

_없음_

## 🟢 해결됨

### ISSUE-015: 맡긴 Codex 가 claim_task 로 스스로 잡은 가지를 남의 일로 보고 멈춤 (2026-12-15, 총괄)
- **상태**: 🟢 해결(지시문 한 줄)
- **증상**: my-skills T129 를 `run --full` 로 맡겼더니 55초 만에 "T129 를 이미 `task/T129-claude-skill-sync` 로 leechangsu2131 이 진행 중 — 중복 작업 안 함"으로 끝남. 그 가지는 Codex 자신이 `claim_task.py` 로 방금 만든 것(작업 폴더 worktree 가 그 가지로 바뀜), 커밋 작성자 이름이 모두 같아 자기 것을 못 알아봄.
- **해결**: 총괄이 이미 정해 준 일이면 지시문 맨 위에 "`claim_task.py` 는 쓰지 말고 이 작업 폴더에서 바로" 를 넣는다(다시 맡겨 진행).
- → 노하우: SKILL.md '고칠 때'
- **관련 파일**: (지시문), `tools/claim_task.py`

### ISSUE-014: 안티그래비티 하루 몫에 막혀 일을 못 맡김, Codex default 는 옛 계정의 '막힘'이 남음 (2026-12-15, 총괄)
- **상태**: 🟢 해결(같은 날)
- **증상**: 총괄이 나이스 읽기 일(my-skills T127)을 `run --engine agy` 로 맡겼는데 `오늘 안티그래비티 몫(계정 2개) 다 씀 — 내일 다시` 로 끝남(쓸 수 있는 계정 2개는 남은 % 41·100). Codex 는 `codex/default: 2026-12-24…까지 막힘` 이라 미뤘는데, 선생님: "코덱스 한나 73% 남아있다" — 앱이 다른 계정으로 바뀌어 있었다.
- **원인**: ① 하루 몫(ISSUE-006)이 막는 벽이라 선생님이 괜찮다 해도 넘을 길이 없었다. ② `default` 계정의 막힘 표시는 그 전 앱 계정의 사용량 기록이라, 앱 계정이 바뀌어도 그대로 남는다.
- **해결**: 선생님 결정 "안티그래비티의 경우 이렇게 경고 정도만 하고 내가 괜찮다 하면 더 써도 된다고 하자" → 몫을 넘기면 `⚠` 경고와 함께 건너뛰고, `run --over-daily` 면 넘겨서 씀. ②는 `resume codex default` 로 풀고 맡김.
- → 노하우: SKILL.md '엔진과 계정' 하루 몫 줄, '고칠 때' 첫 줄
- **관련 파일**: `delegate.py`(`_run`, `run --over-daily`)

### ISSUE-013: 단건 `add agy` 는 남은 %를 안 읽어 매니저 안티그래비티 칸이 빔 (2026-12-15, 새 프로필 만들기)
- **상태**: 🟢 완료
- **증상**: util-chrome-profiles `new_profile.py` 가 177·178 을 `add agy` 로 등록 → 상태 `ok` 인데 `used_percent`·`resets_at` 이 비고 매니저 칸도 빔. `add-all` 은 로그인 뒤 `agy usage` 로 읽어 적었음.
- **해결**: 그 부분을 `_fill_agy_limits(name)` 로 빼서 `add`(agy, 성공 때)와 `add-all` 이 함께 씀. 177·178 다시 읽어 0% 사용·12-22 다시 참 기록. 35 passed.
- → 노하우: SKILL.md 사용법 `add agy` 줄
- **관련 파일**: `delegate.py` (→ util-chrome-profiles ISSUE-109)

### ISSUE-003: 크롬 프로필 매니저 막힘 기록이 틀려 멀쩡한 계정을 건너뜀 (2026-12-12, 교사 지적)
- **증상**: 262a168 이 매니저 기록상 12-30 까지 막힘이라 건너뛰었지만 앱에는 '1개월 69% 남음, 12-29'. 교사가 기록을 잘못 적은 것.
- **해결**: 매니저 `quota_pauses` 로는 막지 않는다. Codex 는 실행 뒤 그 계정 `sessions\…\rollout-*.jsonl` 의 `rate_limits.primary`(used_percent·window 43200분=30일·resets_at)를 읽어 `accounts` 에 '남은 %·다시 참'으로 보이고, 100% 면 그 시각까지 건너뛴다. 그래서 `--ephemeral` 을 뺐다(기록이 있어야 읽음).
- → 노하우: `SKILL.md` '고칠 때'

### ISSUE-002: 첫 실제 호출에서 실행 파일 못 찾음·멈춤 (2026-12-12, Claude Code 검토)
- 기록 수정 명령에서 줄바꿈 이스케이프 `\n` 이 실제 개행으로 풀리지 않고 글자 그대로 써져 `MEMORY.md` 와 `coordinator-big-structure-delegate.md` 의 목록이 한 줄로 합쳐졌다. 파일을 고친 뒤 줄 수와 글자 `\n` 을 확인하도록 공용 지침에 보탰다.
- **원인**: ① `WindowsApps` 폴더는 일반 권한으로 목록이 안 보여 glob 이 비어 `codex` → 종료 코드 127 (glob 패턴에 빈칸 오타도). ② stdin 이 열린 채라 `codex exec` 가 표준 입력을 기다리며 5분 넘게 멈춤. ③ 답 글에 '429' 같은 말이 있으면 성공도 막힘으로 판정할 수 있었음. ④ 기본 시간 600초는 긴 일에 짧음.
- **해결**: Appx 설치 위치·실행 중 프로세스로 찾기, 입력 없으면 stdin DEVNULL, 정상 종료+답이면 성공, 기본 1800초.
- → 노하우: `SKILL.md` '고칠 때'
