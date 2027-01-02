# personal-obsidansystem-main 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다. 양식은 맨 아래 주석 참고.

## 🔵 진행 중

_없음_

## 📌 백로그

### ISSUE-005: 쉼표가 든 한 줄 값(제목 등)이 목록으로 읽힘 (2026-11-26)
- **상태**: 📌 백로그 (확인 필요 — 의도한 동작일 수 있음)
- **증상**: `title: "a, b"` 를 읽으면 `["a", "b"]` (값을 `[...]` 없이 적은 경우).
- **원인**: `read_frontmatter` 가 숫자로 시작하지 않는 쉼표 글을 목록으로 나눔.
- **해결/조치**: 미정(T65 범위 밖).
- **관련 파일**: `pkm_core.py`(`read_frontmatter`)

## 🟢 해결됨

### ISSUE-015: 볼트 주간 점검 자동화 도구(`vault_weekly.py`) 추가 (2027-01-02, T312)
- **상태**: 🟢 해결 (2027-01-02 검토·수정 후 PR #380 합침)
- **내용**: 매주 일요일 밤 `daily/주간/YYYY-Www.md` 한 장을 만들어 임시 `git worktree` 에서 `origin/main` 에 올리는 `vault_weekly.py` 를 만들었다.
  - 볼트 점검(깨진 링크·외톨이·Clippings 미반영·미연결 `knowledge/sources`·규칙 문서 옛 판 번호·`00_Inbox` 14일 초과)은 프로그램이 센다.
  - 1~3번만 `util-notebooklm/nlm.py` 의 `gemini_ask` 로 정리하되, 보내기 전 비밀값 가림(`scrub_secrets`), 돌아온 날짜·노트 링크 검증, `민감: true` 일기 표시 승계·3번 후보 제외·90일 재노출 금지를 적용했다.
  - `run --dry-run` 으로 진짜 볼트(2026-W53) 대조: 활성 388개, 외톨이 49개(코드 블록 안 링크 1건 제외 기준), 깨진 링크 5개(11곳), Clippings 미반영 2개, 미연결 source 6개(검토 수정 후), 옛 판 번호 2개, `00_Inbox` 2주 초과 2개.
  - 볼트는 `obsidian-git` 설정(`autoPullOnBoot: true`, `pullBeforePush: true`, `autoSaveInterval: 10`, `syncMethod: merge`)으로 새 파일을 받는다.
- **검토 수정(2027-01-02)**:
  1. `LINK_SKIP_PREFIXES = ("daily/주간/",)` 추가 — 지난주 점검 장 링크가 다음 주 외톨이·미연결 source 수를 바꾸지 않게 함. 깨진 링크 백틱 감싸기(`_inline_code`) 안전화.
  2. 미연결 `knowledge/sources` 를 `PKM_Rules/AGENTS.md` Lint 기준으로 변경(`concepts`/`connections`/`qa`/정본 노트에서 들어오는 링크만 인정, 실제 볼트 0→6개).
  3. `publish_to_vault` 에 최대 3회 재시도(재fetch → `exists_remote` 확인 → reset → 재커밋·push), 예약 XML 에 `<RestartOnFailure>`(PT30M×3), `main()` 실패 시 로그 기록 후 종료 코드 1 반환. 상태(`state.json`·스냅샷)는 `pushed` 뒤에만 저장 확인.
  4. `_run_quiet` 에 `GIT_TERMINAL_PROMPT=0`·`GCM_INTERACTIVE=never` 추가(`pythonw` 무창 실행 시 로그인 창 멈춤 방지).
  5. 2주차 변화 있을 때 항목별 변경 먼저 + 마지막 `나머지(전체):` 한 줄 요약.
  6. 안 쓰는 인자(`include_empty_target`), PyYAML 수동 폴백, `_keys_for` 제거 및 `git_first_added_dates` 4회→1회 통합(`-c core.quotepath=false` 로 한글 경로 수정).
  7. 진짜 볼트 첫 실행에서 `Author identity unknown` 발견 → `git config` 에 `user.name`/`user.email` 이 없으면 커밋 명령에만 `-c user.name=vault-weekly -c user.email=vault-weekly@local` 부여(볼트 설정 불변).
- **겪은 일**: `gemini_ask` 의 기본 대기 `model_timeout=180` 초는 첫 모델이 느릴 때 4개 모델 체인으로 길어져 60초로 줄였다(51초 완료). 코드 블록 제거를 정규식 대신 줄 단위 상태 기계로 처리해 옵시디언과 같게 맞췄다.
- **시험**: `tests/test_vault_weekly.py` 검토 회귀 시험 8개 추가 포함 `tests/` 전체 통과(가짜 볼트).
- **관련 파일**: `vault_weekly.py`, `tests/test_vault_weekly.py`, `SKILL.md`, `docs/intents/vault-weekly.md`, `docs/TASKS.md`
- **종류**: 주간 점검
→ 노하우: KNOWHOW.md §5~11

### ISSUE-016: 볼트 전체 제미나이 노트북 올리기·검색 시험 (2027-01-02)
- **상태**: 🟢 해결 (2027-01-02)
- **증상/배경**: 볼트 전체 검색을 낱말 검색이 아닌 NotebookLM 에 맡기기 위해 `md_merger.py` 세 번(볼트 `--target 30`, `daily` `--target 8`, `knowledge` `--target 3`, `--flatten-output --inject-path-frontmatter`)으로 45개 묶음(1,080개 노트)을 만들고, `util-notebooklm` 의 `nb_upload.py`·`nb_ask.py` 로 올리기·시험·등록까지 마침.
- **해결/조치**:
  - 올리기 전 검사에서 1개 묶음(18개 노트 포함) 안에 비밀번호 꼴(`비밀번호:` 뒤 4자리 숫자 값)이 걸려 처음에는 44개 소스(1,062개 노트)를 올렸고, 이어서 그 1개 노트만 뺀 나머지 17개를 경로 표시 그대로 한 파일로 다시 묶어 재검사(검출 0건) 뒤 추가 업로드했다. 최종 45개 소스(1,079개 노트, 제외 1개), 공유 `제한됨`, `--check --expect-sources 45` 통과, `nlm.py nb add` 등록 완료.
  - 일곱 물음 시험(제목 낱말 피한 회의 근거, 수업·학급 다른 말, 일기 전용, 이론+사례, 볼트에 없음, 추가 17개 묶음 전용) 결과: 맞음 6, 일부 1(재시험 포함, 인용 원문 대조 모두 일치).
  - **겪은 일**: ① `md_merger.py` 의 일기 묶음 파일명이 대표 일기 날짜라서 NotebookLM 이 묶음 안의 다른 날짜 일기를 그 묶음 파일명으로 혼동함(`FILE_SEPARATOR` 는 들어 있음). ② `nb_upload.py` 응답 주소는 `notebook.google.com` 인데 `nlm.py nb add` 는 `https://notebooklm.google.com/` 접두어만 받음. ③ 분할된 큰 묶음은 `_merge_report.md` 에 같은 원본 목록이 파트 수만큼 반복 적혀 단순 합계(992)가 실제 고유 수(648)보다 크게 보임. ④ `md_merger.py` 가 매번 유사도로 다시 묶고 대표 파일명을 써서 SHA-256 매니페스트 없이는 바뀐 묶음만 갈아 끼우기 어렵다(제안만 남김, 도구는 그대로).
- **관련 파일**: `SKILL.md`, `KNOWHOW.md`, `docs/plans/groups-next/README.md`
- **종류**: 운영·검증
→ 노하우: KNOWHOW.md (볼트 묶음 노트북 질의·주소 접두어·리포트 집계·비밀값 검사)

### ISSUE-010: 같은 이름 노트를 흡수할 때 원본을 삭제하는 문제 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: `00_Inbox/compound.md` 흡수 결과는 `absorbed`인데 대상 노트에 inbox 본문이 없고 원본이 삭제됨. 이름 같은 대상이 둘이어도 첫 항목으로 진행함.
- **원인**: 후보에서 원본을 빼지 않고 `candidates[0]`을 바로 선택함.
- **해결/조치**: 원본을 후보에서 제외하고 후보가 두 개 이상이면 `ambiguous`로 멈춤. 가짜 볼트 시험은 수정 전 실패, 수정 후 통과.
- **관련 파일**: `apply_gemini_recommendations.py`, `tests/test_regressions_duet.py`
- **종류**: 파일 보존
- **노하우 줄**: KNOWHOW.md 첫째 줄
→ 노하우: KNOWHOW.md §1

### ISSUE-011: YAML 배치 이동이 같은 이름 파일을 덮어씀 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: 대상 폴더에 파일이 이미 있어도 이동 뒤 기존 내용이 교체됨.
- **원인**: `dest.write_text` 전에 대상 파일 존재 여부를 확인하지 않음.
- **해결/조치**: 대상이 있으면 `ERROR_DEST_EXISTS`로 중단. 임시 볼트에서 기존 내용 보존을 수정 전 실패·수정 후 통과로 확인.
- **관련 파일**: `pkm_batch_apply.py`, `tests/test_regressions_duet.py`
- **종류**: 파일 보존
- **노하우 줄**: KNOWHOW.md 둘째 줄
→ 노하우: KNOWHOW.md §2

### ISSUE-012: Obsidian CLI 실패 뒤 추천을 반영 완료로 기록 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: Obsidian CLI가 없는 환경에서 추천 상태는 `applied`인데 노트 파일에는 속성이 기록되지 않음.
- **원인**: 속성·링크 CLI 호출의 종료 결과를 확인하지 않고 완료 처리함.
- **해결/조치**: CLI와 무관하게 추천 내용을 파일에 기록하도록 바꿈. 이동 결과를 완료로 볼 수 있는 문제는 ISSUE-014에서 별도로 해결.
- **관련 파일**: `apply_gemini_recommendations.py`, `SKILL.md`, `docs/Gemini_추천표_적용.md`, `tests/test_regressions_duet.py`
- **종류**: 기록 상태
- **노하우 줄**: KNOWHOW.md 셋째 줄
→ 노하우: KNOWHOW.md §3

### ISSUE-014: 노트 이동 실패를 반영 완료로 기록 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: 이동 명령이 실패하거나 0으로 끝나도 이동되지 않으면 원래 위치에 기록한 뒤 `applied`를 반환하고, 링크 이동도 생략됨.
- **원인**: 명령 실패 때 목적지를 원본으로 되돌려 파일 이동 자체를 포기했으며, 기록 성공만으로 전체 추천을 완료 처리함.
- **해결/조치**: CLI 이동을 확인하지 못하면 새 경로를 덮어쓰지 않고 파일로 만들고 다시 읽어 검증한 다음 원본을 제거하고 링크를 고친다. 쓰기 실패 때 원본을 두고 `move_failed`를 반환하며, 이 상태는 처리 기록에 넣지 않는다. 명령 없음·0 반환 미이동·쓰기 오류를 가짜 볼트 시험으로 확인.
- **관련 파일**: `apply_gemini_recommendations.py`, `tests/test_regressions_duet.py`
- **종류**: 파일 보존
- **노하우 줄**: KNOWHOW.md 셋째 줄
→ 노하우: KNOWHOW.md §3

### ISSUE-013: 백업 복원이 접두어가 같은 다른 노트를 선택 (2027-01-01)
- **상태**: 🟢 해결 (2027-01-01)
- **증상**: `invest.md` 복원에서 `invest_log_...md.bak` 내용이 선택됨.
- **원인**: `invest_*` 패턴이 접두어만 같은 노트까지 포함함.
- **해결/조치**: 정확한 날짜·시각 접미사만 후보로 필터링. 임시 백업 폴더에서 기존 실패 사례 수정 전 실패·수정 후 통과.
- **관련 파일**: `pkm_core.py`, `tests/test_regressions_duet.py`
- **종류**: 백업 복원
- **노하우 줄**: KNOWHOW.md 넷째 줄
→ 노하우: KNOWHOW.md §4

### ISSUE-009: 인박스 정리와 노트북 올리기 준비에서 배운 것 (2026-12-25)
- **상태**: 🟢 해결 (2026-12-25)
- **증상**: ① 12-29 평가회 발언 준비에 12-14 회의 녹음 요약 두 개가 빠져 있었다. 제목에 '평가회'가 없어 상황 이름으로 찾을 때 안 걸림. ② 총괄이 "일기도 모두 노트북에 들어간다"고 말씀드렸으나 `md_merger.py` 가 `daily`·`knowledge` 를 기본으로 빼고 있었다.
- **해결/조치**: ① 인박스 10개를 옮기며 발견해 자료에 표로 더함(볼트 T148). ② 세 번 나눠 묶는 시험을 해 45개 파일에 일기 401개 본문이 모두 든 것을 확인하고 이어하기 문서의 명령을 고침. 도구는 그대로.
- **관련 파일**: `SKILL.md`, `md_merger.py`, `docs/plans/groups-next/README.md`
- → 노하우: `SKILL.md` 'Claude 행동 지침'

### ISSUE-008: 원드라이브 이론 정리본을 볼트 생각 노트와 잇기 (2026-12-25, 선생님 "우리 옵시디언 지식 사고시스템과 연동이 되면 좋겠구먼" → "아주 마음에 든다")
- **상태**: 🟢 해결 (2026-12-25)
- **증상**: 논문과 정리본은 클라우드와 웹 프로젝트에만 있고, 볼트 허브 노트의 이론은 "AI 일반 지식, 확인 필요"로 적혀 있었다.
- **해결/조치**: 정리본 10개를 `knowledge/sources` 에 넣고(볼트 T147·T149) 허브 노트의 이론 다섯 줄을 쪽수 있는 문장으로 바꾸거나 더함. 먼저 하나만 해서 보여 드린 뒤 나머지를 함.
- **겪은 일**: ① 작업 도중 선생님이 원본 폴더를 새 이름으로 옮기셔서, 적어 둔 경로로 받았으면 옛 자리에 새 폴더가 생길 뻔함 → 쓰기 직전에 폴더가 거기 있는지 다시 봄. ② 작업 번호가 합치기 직전에 또 겹침 → 두 줄 다 남기고 내 번호만 바꿈. ③ 정리본 하나(`조직공정성_정리`)는 그 프로젝트 대화 9개에 없음.
- **관련 파일**: `SKILL.md`, `util-chrome-profiles/chat_files.py`(웹 대화 파일 받기, 그쪽 ISSUE-245)
- → 노하우: `SKILL.md` 'Claude 행동 지침'

### ISSUE-007: 회의 발언 준비와 하루 생각 엮기에서 배운 것 (2026-12-25)
- **상태**: 🟢 해결 (2026-12-25)
- **증상**: ① 웹 작업자가 만든 평가회 발언 초안이 수업 돌아보기뿐이었다. 선생님이 사흘 전 말하고 싶다고 한 주제와 초안이 노트에 있었는데 못 봄. 총괄도 첫 판에서 같은 날 새 노트와 듀엣 문서를 빠뜨려 다시 보탬. ② 하루 기록이 조각으로 나뉘어 뒤죽박죽으로 보임. ③ 작업 번호가 다른 대화와 두 번 겹칠 뻔함. ④ SKILL.md 에 "볼트에는 git이 없다"는 옛 안내가 남음.
- **해결/조치**: ① 상황 이름으로 볼트를 검색하고 듀엣 문서를 합쳐 안 다섯 개로 정리(볼트 T138, 인용 18개 원문 대조). ② 원문을 순서대로 읽으니 한 줄기라, 자리 다섯 개짜리 허브 노트로 엮음(볼트 T141, 단상 이동 T143). 권력거리를 선생님 식으로 쓰신 뜻은 공손성 이론에 가까웠다(선생님이 먼저 짚으심, T144). ③ 올리기 직전에 번호를 다시 확인. ④ 안내를 고침.
- **관련 파일**: `SKILL.md`, 볼트 `WORKER_START.md`
- → 노하우: `SKILL.md` 'Claude 행동 지침'

### ISSUE-006: 볼트 `40_자료/`(자료카드)를 묶음·분류에서 빼기 (2026-12-24)
- **상태**: 🟢 해결 (2026-12-24)
- **증상**: 볼트에 그림책 자료카드가 들어오면 NotebookLM 묶음과 노트 분류에 지식 노트와 섞임.
- **해결/조치**: 네 도구의 제외 폴더 목록에 `40_자료` 추가. 까닭과 규칙은 볼트 `40_자료/자료 index.md`.
- **관련 파일**: `md_merger.py`, `pkm_core.py`, `pkm_batch_apply.py`, `rehome_notes_by_path.py`

### ISSUE-004: 폴더 이름이 'Vault ' 로 시작하면 첫 폴더가 경로에서 사라짐 (2026-11-25)
- **상태**: 🟢 해결 (2026-11-26)
- **증상**: 노트의 `path` 속성이 `Vault Notes / x` 이면 `x` 폴더로 읽힘(`Vault Notes` 가 빠짐). `Vault Notes / x / y` 는 `x/y`. 그대로 `move_note_to_path_prop` 에 쓰이면 노트가 엉뚱한 폴더로 옮겨질 수 있음
- **원인**: `parse_note_folder_path_value` 가 `Vault ` 로 시작하고 `/` 가 있는 글을 '볼트 루트 / …' 표시로 보고 첫 마디를 무조건 버림. 실제 폴더 이름이 `Vault ` 로 시작하는 볼트가 있는지는 확인 필요(추정: 드묾)
- **해결/조치**: 'Vault 루트' 같은 정해진 표시만 볼트 루트로 봄. `Vault Notes` 는 실제 폴더 이름으로 읽음.
- **관련 파일**: `pkm_core.py`(`parse_note_folder_path_value`), `tests/test_pkm_core.py`

### ISSUE-003: 값에 큰따옴표가 있으면 속성을 고칠 때마다 역슬래시가 늘어남 (2026-11-25)
- **상태**: 🟢 해결 (2026-11-26)
- **증상**: 제목처럼 `say "hi"` 가 든 노트에서 다른 속성(예: domain)을 한 번 고칠 때마다 제목의 `\` 가 불어남(한 번 쓰면 `\"`, 이어서 `\\"`, …). 한 번만 써도 다시 읽으면 `say \"hi\"` 로 읽힘
- **원인**: `format_yaml_value` 는 `"` 를 `\"` 로 바꿔 쓰지만, 읽는 쪽 `parse_yaml_value` 는 따옴표만 벗기고 `\"` 를 되돌리지 않음. 그래서 읽은 값에 역슬래시가 남은 채 다시 쓰면서 계속 겹침
- **해결/조치**: 큰따옴표 값을 읽을 때 `\"`·`\\` 를 되돌리고, 쓸 때 둘 다 이스케이프. **이미 쌓인 역슬래시는 자동으로 지워지지 않음**(더 늘지는 않음).
- **관련 파일**: `pkm_core.py`(`format_yaml_value`, `parse_yaml_value`, `read_frontmatter`, `write_frontmatter`), `tests/test_pkm_core.py`

### ISSUE-002: 목록 속성의 항목에 쉼표가 있으면 여러 항목으로 쪼개짐 (2026-11-25)
- **상태**: 🟢 해결 (2026-11-26)
- **증상**: `topic: ["a, b", "c"]` 를 쓰고 다시 읽으면 `["a", "b", "c"]` 가 됨(항목이 3개로 바뀜). 속성을 한 번 고치면 그대로 파일에 저장됨
- **원인**: `format_yaml_value` 가 목록 항목을 따옴표 없이 `[a, b, c]` 로 이어 쓰고, 읽는 쪽이 쉼표로 나눔
- **해결/조치**: 쉼표·큰따옴표가 든 목록 항목은 따옴표로 감싸 쓰고, 읽을 때 따옴표 안의 쉼표는 나누지 않음.
- **관련 파일**: `pkm_core.py`(`format_yaml_value`, `parse_yaml_value`, `read_frontmatter`), `tests/test_pkm_core.py`

### ISSUE-001: 저장소 밖 obsidansystem 파이프라인을 스킬로 이관 (2026-11-20)
- **상태**: 🟢 해결 (2026-11-20)
- **증상**: 볼트 묶음·NotebookLM 분석·추천표 반영 도구가 `GitHub\obsidansystem`(별도 저장소)에만 있었고, 스킬 폴더의 `pkm_*.py`는 그보다 오래된 판이었다.
- **원인**: 스킬 보관소 정리(2026-11-18) 때 GUI 부분만 옮겨 왔다.
- **해결/조치**: `orchestrator.py`, `md_merger.py`, `notebooklm_*.py`, `apply_gemini_recommendations.py`, `pkm_batch_apply.py`, `rehome_notes_by_path.py`와 최신 `pkm_*.py`를 복사했다. 하드코딩 경로·볼트 이름을 없애고(볼트 이름은 폴더 이름에서, 경로는 중앙 `.env`의 `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT`), 묶음·상태 파일은 `data_dir()`로 옮겼다. 기존 `.pkm_batch_state.json`도 `data_dir()`로 복사했다. 노트 내용이 든 `response*`, `spec_*.yaml`, `dist/`, 일회성 `make_spec_*.py`, `fix_links.py`, 외부 `mindvault-master`는 옮기지 않았다(원래 폴더에 남아 있음).
- **관련 파일**: 위 스크립트, `docs/`, `SKILL.md`

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
