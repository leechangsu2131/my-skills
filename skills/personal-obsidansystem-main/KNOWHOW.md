# personal-obsidansystem-main 고칠 때

- 추천표 흡수에서 원본과 같은 이름을 찾거나 대상명이 여러 개면 `ambiguous`로 원본을 남긴다 → `rglob` 첫 결과가 원본 자신이거나 임의의 동명 노트일 수 있음 → 후보에서 원본을 빼고 개수가 1이 아닐 때 중단한다 (ISSUE-010).
- YAML 이동 대상 파일이 이미 있으면 `MOVED_PY` 또는 `FileExistsError` → 기존 노트가 덮일 수 있음 → 백업 전에 `ERROR_DEST_EXISTS`로 끝낸다 (ISSUE-011).
- 이동 CLI가 실패했는데 결과가 `applied`이거나 링크가 그대로임 → 0 종료만으로 이동을 가정하거나 실패 때 원본 경로로 되돌림 → 목적지 파일을 덮지 않고 배타적으로 쓰고 다시 읽어 확인한 뒤 원본 삭제·링크 갱신, 실패면 원본 보존과 `move_failed` 반환 (ISSUE-012, ISSUE-014).
- 백업 복원에서 `투자_일지_20261231_120000.md.bak`가 선택됨 → 이름 접두어만 맞는 백업도 후보가 됨 → `<노트명>_YYYYMMDD_HHMMSS.md.bak` 형식만 고른다 (ISSUE-013).
- `vault_weekly.py` 의 `gemini_ask` 호출이 180초를 넘겨 멈춤 → `nlm.py` 는 4개 모델 체인을 돌며 모델마다 `model_timeout` 을 기다림 → 짧은 JSON 출력 호출은 `model_timeout=60` 으로 줄인다 (ISSUE-015).
- 코드 블록·주석 안 링크가 깨진 링크·외톨이 판정에 섞이거나 정규식이 여러 줄을 삼킴 → 정규식 `.*?` 대신 줄 단위 펜스 상태 기계로 `` ``` ``·`~~~`·`%%`·인라인 코드를 걷어낸다 (ISSUE-015).
- 지난주 주간 점검 장(`daily/주간/`)의 링크가 다음 주 외톨이·미연결 source 수를 줄임 → `LINK_SKIP_DIRS` 에 하위 경로 `daily/주간/` 이 빠짐 → `LINK_SKIP_PREFIXES = ("daily/주간/",)` 로 링크 색인에서 제외한다 (ISSUE-015).
- 미연결 `knowledge/sources` 가 실제보다 적게(0개) 나옴 → 동료 source 링크·바깥쪽 링크까지 연결로 셈 → `PKM_Rules/AGENTS.md` Lint 기준으로 `knowledge/concepts/`·`connections/`·`qa/`·정본 노트에서 들어오는 링크만 센다 (ISSUE-015).
- `pythonw` 예약 실행에서 git 로그인 창이 뜨거나 멈춤 → `GCM_INTERACTIVE`·`GIT_TERMINAL_PROMPT` 미지정 → `_run_quiet` env 에 `GIT_TERMINAL_PROMPT=0`·`GCM_INTERACTIVE=never` 를 둔다 (ISSUE-015).
- `git log --name-only` 의 한글 파일명이 팔진수(`\354...`)로 나와 날짜 매칭이 빠짐 → 기본 `core.quotepath=true` → `-c core.quotepath=false` 를 붙인다 (ISSUE-015).
- 임시 worktree `git commit` 이 `Author identity unknown` 으로 실패 → 볼트·전역 git 에 `user.name`/`user.email` 이 없음 → 값이 비면 `-c user.name=vault-weekly -c user.email=vault-weekly@local` 을 커밋 명령에만 붙인다 (ISSUE-015).
- 볼트 묶음을 NotebookLM 에 올린 뒤 다른 날짜 일기를 대표 일기 파일명으로 잘못 댐 → `md_merger.py` 가 대표 파일명을 묶음 이름으로 쓰고 `FILE_SEPARATOR` 를 안에 넣음 → 질문할 때 "묶음 파일 이름이 아니라 `FILE_SEPARATOR` 의 원래 노트 이름(경로)"을 적으라 하고, 답의 날짜·출처명은 원본과 대조한다 (→ ISSUE-016).
- `nb_upload.py` 가 돌려준 `https://notebook.google.com/...` 주소를 `nlm.py nb add` 가 거부함 → `nlm.py` 가 `https://notebooklm.google.com/` 접두어만 받음 → 등록 시 `notebooklm.google.com` 으로 바꿔 넣거나 같은 ID 로 확인한다 (→ ISSUE-016).
- `md_merger.py` `_merge_report.md` 의 원본 수 합계가 실제보다 큼 → 큰 묶음이 `part_01`·`part_02` 로 나뉠 때 파트마다 같은 원본 목록을 반복 기록함 → 고유 경로 set 으로 센다. 또 올리기 전 비밀번호·API 키 꼴을 값 없이 검사해 걸린 묶음은 빼고 올린다 (→ ISSUE-016).
