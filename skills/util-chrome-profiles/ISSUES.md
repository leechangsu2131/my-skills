# util-chrome-profiles 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.
> **작업자 제한 (교사 결정 2026-11-29)**: 이 스킬의 모든 작업은 **교사 PC 로컬 IDE/CLI(Claude Code·Antigravity·Codex·bizcoder, `--grade P`) 전용**이다. 클로드 웹 등 원격(`R`) 작업자는 잡거나 고치지 않는다.

## 🧭 작업 노하우
- UIA 로 탭을 닫을 때는 대상과 창별 개수를 먼저 보여 주고 확인받는다. 닫기 직전에 탭 목록을 다시 읽어 계획과 다르면 그 창은 건너뛴다.
- 프로젝트/대화로 이동하는 UI 자동화는 브라우저 창을 앞으로 가져올 수 있다. 사용자가 시작한 동작에서만 실행하고, 실행 중 키보드·마우스 사용을 안내한다. 향후 시작 시 자동으로 여러 Claude 프로필을 여는 기능은 선택 설정으로 두고 순서대로 열며, 일시 중지·프로젝트 미저장 프로필은 건너뛴다.
- 구현·가짜 시험이 끝난 항목은 `🟢 해결됨`으로 옮기고, 재사용할 안전 절차는 이 절에 남긴다. 교사 PC에서만 가능한 실사용 확인은 `docs/TEACHER_TODO.md`에 둔다.

## 🔵 진행 중

### ISSUE-새: 그룹·갱신 시각·다시 쓸 시각이 다른 PC에 보이지 않음 (2026-11-30, 교사 보고)
- **상태**: 🔵 코드·단위 시험 완료. 다른 PC 두 대에서 OneDrive 반영을 확인해야 마무리.
- **원인**: 그룹·작업 시간·코덱스/안티그래비티 갱신은 `config.json`, 다시 쓸 시각은 `pauses.json`에 따로 저장됐다. 전자는 공유 경로로 바뀌었지만 후자는 PC별 데이터 폴더에 남아 있었음.
- **해결**: 두 파일 모두 현재 Windows 계정의 OneDrive 환경 변수 아래 `95. 개인\my-skills-data\util-chrome-profiles`를 기본으로 사용. 사용자 폴더명은 고정하지 않는다. 각 PC의 로컬 원본을 그대로 보존하고, 해당 PC에서 한 번만 공유 파일에 없는 항목을 합친다. 같은 항목이 다르면 공유 값 우선. 중앙 `.env`의 `MY_SKILLS_DATA_DIR` 설정과 OneDrive 미설치 PC의 로컬 경로는 유지.
- **확인**: `test_config_path.py`에서 최초 복사, 다른 PC 로컬 전용 항목 병합, 같은 그룹의 프로필 합치기, 충돌 시 공유 값 유지, 로컬 원본 보존, 한 번 병합 후 삭제한 항목이 되살아나지 않음, 사용자 지정·대체 경로를 확인.
- **관련 파일**: `config_path.py`, `chrome_profiles.py`, `usage_pause.py`, `SKILL.md`, `test_config_path.py`

### ISSUE-026: Claude 답글 완료 감지 누락 원인 확인이 어려움 (2026-11-30, 교사 보고)
- **상태**: 🔵 범용 진단 로그 연결. 교사가 실제 탭에서 실험한 뒤 결과를 반영할 예정.
- **관찰**: `백그라운드 클로드 탭도 읽기`를 켰는데도 작업 완료 상태가 매니저에 늦게 반영되는 경우가 있음. 현재 선택된 Claude 탭은 직접 읽고, 비활성 Claude 탭 읽기는 `read_messages()` 결과가 없을 때만 시도한다. 대상 Chrome 창이 앞에 있으면 비활성 탭 읽기를 건너뛴다.
- **추가**: `diagnostic_log.py`와 20초 스캔에 안전한 구조화 로그를 연결했다. 스캔 설정, 페이지 유형, 읽은 글자 수·메시지 수, 스트리밍 여부, 백그라운드 읽기 건너뜀·예외 이유, 상태 전환을 기록하며 페이지 내용·제목·URL·계정 정보는 저장하지 않는다. `자동화 ▾ → 진단 로그 폴더 열기`, 순환 512KB×4 파일.
- **실험**: Claude 작업 탭 하나를 열고 답글 모으기를 켠 채 다른 작업 창을 사용한다. 1~2분 뒤 `active_page_scan`과 `reply_status_change`를 확인해 페이지가 완료 상태를 내보냈는지, 매니저가 읽었는지 구분한다. 로그 전문을 저장소에 올리지 않는다.
- **관련 파일**: `diagnostic_log.py`, `chrome_profiles.py`, `test_diagnostic_log.py`

### ISSUE-013: 오케스트레이션 1단계 — 작업자 이름표·저장소 현황 (2026-11-29, 교사 요청)
- **상태**: 🔵 진행 중 — 1·2단계 됨. 다음: ③ 답 필요·막힘 모아 한 화면에서 읽고 답 보내기.
- **2단계(2026-11-30)**: recommend_action(창) = 화면 상태 + 작업자 일지(DONE_WORDS·12시간) → continue/new/look/wait. 트리 작업자 칸 끝 화살표, 그룹은 개수. run_recommended = 계획 한 번 확인 → run_group_mode(quiet=True) 로 continue·new 묶음 실행(다른 세션이 만든 일괄 진행을 그대로 씀, quiet 만 더함). 시험 test_worker_tags.py::test_recommend_actions.
- **원칙**: 매니저는 교사가 보고 누르는 관제판. 사람 없이 타이머로 메시지를 계속 보내는 무인 반복은 넣지 않는다(claude.ai 이용 약관의 자동 접속 금지·계정 정지 위험) — 무인 반복은 Claude Code·API 쪽.
- **한 것**: 칸은 논리 번호 6(WORKER_COL, 코덱스·안티그래비티 칸 번호 안 바꿈)·화면 위치만 '창' 뒤(header.moveSection). 이름 = 지침 첫 줄 [이름]: 프로젝트 페이지 글의 '지침' 줄 다음 줄(20초 읽기), 지침 바꾸기 1단계, '작업자 이름 읽어 오기'(reach_project→지침 열어 첫 줄→취소→go_back), 직접 입력. config 의 worker_names{sid: 이름}. 저장소 = RepoStatusReader 스레드가 work_status.py --md(약 40초) → '작업자 일지 마지막 줄' 파싱, 10분마다. 시험 test_worker_tags.py.

### ISSUE-021: claude.ai 대화 제목을 현재 작업 이름(예: T19)으로 자동·일괄 바꾸기 (2026-11-29, 교사 아이디어)
- **상태**: 🔵 진행 중 — 1차 구현·단위/UI 시험 완료(`extract_task_title`, `rename_claude_chat`, `rename_chats_by_task`, `ProjectIdsDialog` '열린 창에서 불러오기'). **실제 `claude.ai/chat/` 창에서 옵션(`...`)→`이름 바꾸기` UIA 이름 확인 남음**
- **바꾼 것**:
  - `ProjectIdsDialog`에 '열린 창에서 불러오기' 버튼 추가(`collect_project_links`, `scan_projects_from_windows`).
  - `자동화 ▾` → '현재 작업 이름(T19 등)으로 대화 제목 바꾸기…' 추가.
- **시험**: `test_chrome_profiles_ui.py::test_scan_projects_and_rename_task_title` 포함 14 passed.

### ISSUE-012: 그룹 진행 — 이전 작업 이어서 / 새로 진행 (2026-11-28, 교사 요청)
- **상태**: 🔵 진행 중 — 보내기 직전까지 시험함(보내기는 대역), 실제 보내기는 교사가 처음 써 볼 때 확인
- **하는 일**: 이어서 = 목록 맨 위 프로젝트(reach_project force_list) → 프로젝트 대화 목록 맨 위(가장 최근) → 답하는 중이면 둠, 자동 누를 단추가 있으면 누름, 아니면 그룹 '이어서 보낼 말' + Enter. 새로 = 맨 위 프로젝트 페이지 입력칸에 그룹 시작 프롬프트 + Enter, /chat/ 로 넘어가면 성공. 그룹 프롬프트는 config 의 group_prompts(그룹 이름 기준). 입력칸 글은 Ctrl+A 로 바꿔 넣음(남은 초안 지움).
- **시험**: Profile 10 새 창에서 이어서 → 맨 위 프로젝트 최근 대화 입력칸에 '다음', 새로 → 프로젝트 페이지 입력칸에 그룹 시작 프롬프트(보내기만 대역).

### ISSUE-010: 답글 모아보기·대화 들어가기·자동 누르기·최대화 (2026-11-28, 교사 요청)
- **상태**: 🔵 진행 중 — 시험 페이지·별도 창으로 확인, 실사용 확인 남음
- **화면 구조(UIA, claude.ai 한국어)**: 메시지마다 role=article(이름 'N개 메시지 중 M번째'), 글 조각(TextControl)이 '입력 내용:'(나) / 'Claude 응답:'(Claude)로 시작, 끝에 'N분 전'. 쓰는 중이면 article 이름 '현재 스트리밍 중인 메시지' 와 단추 '응답 중지'. 화면 근처 몇 개만 보임(가상 목록). 같은 글이 조각으로 겹쳐 잡혀 띄어쓰기 정리 후 겹친 조각 빼기. 프로젝트 페이지 대화 목록은 /chat/ 링크, 사이드바는 navigation 영역이라 거기 든 링크는 뺌.
- **자동 누르기 안전**: 정확히 같은 이름만(답마다 있는 '재시도' 안 누름), 답 쓰는 중 안 누름, 창마다 2분에 한 번, 기본 끔, 누를 때마다 알림.
- **시험**: 실제 창 11개 읽기 1.5초·메시지 47개 겹침 0, 상태 단위 시험, 시험 페이지에서 '계속'만 눌리고 '재시도'는 안 눌림·2분 안 다시 안 누름, 새 채팅 창 → 최대화 → 프로젝트 → 맨 아래 대화 들어감.
- **남은 것**: '계속'·'다시 시도'가 실제로 뜨는 화면에서 이름이 맞는지(다르면 이름 설정에 더함), 내 답 필요 판단이 너무 많거나 적은지.

### ISSUE-007: 자동화 — claude.ai 프로젝트 지침 일괄 바꾸기 (2026-11-28, 교사 요청)
- **상태**: 🔵 진행 중 — 미리보기 모드는 시험 끝, **실제 저장은 아직 안 해 봄**
- **화면 구조(UIA, 한국어 UI)**: 프로젝트 페이지 단추 `지침 편집` → 대화상자 `프로젝트 지침 설정`(글칸 이름도 같음, ValuePattern 으로 읽힘) → 단추 `지침 저장` / `취소`. 주소는 첫 Edit(주소창) 값 `claude.ai/project/…`. 영어 UI 면 이름이 다르니 `INSTR_*` 상수에 더해야 함.
- **함정**: 편집 창에서 취소해도 쓴 글이 그 페이지(새로 고침 전까지)에 남는다 → 미리보기·실패 때 원래 글을 다시 붙여 넣고 취소. 같은 까닭으로 1단계 '읽기'도 그 페이지에 누가 써 두고 취소한 글이 있으면 그 글을 읽는다(새로 고친 페이지에서 쓰면 안전).
- **시험(2026-11-28)**: 별도 새 창(Profile 10 프로젝트)에서 미리보기 → 원래 글로 되돌림 확인, 새로 연 페이지의 저장된 지침 그대로(1019자).
- **프로젝트 페이지가 아니어도(2026-11-28)**: 사이드바 고정 프로젝트는 링크가 아닐 때가 있어(토글 단추만) 쓰지 않고, claude.ai/projects 목록의 링크 주소(UIA ValuePattern)로 고른다(가운데 목록 우선, 이름 낱말 또는 맨 위). 끝나면 Alt+← 로 돌아감. 시험: 새 채팅 페이지 창 → 목록 → '깃랩 볼트 수정' → 미리보기 → claude.ai/new 로 돌아옴, claude.ai 아닌 창 건너뜀, 저장된 지침 그대로.
- **첫 실사용 실패와 고침(2026-11-28)**: 창 4개가 프로젝트 목록(/projects)에 멈춤. 까닭: 막 앞으로 온 창에서 Ctrl+L 이 늦게 먹어 주소창 확인이 첫 번에 실패 → 중간에 그만두고 '뒤로' 횟수도 틀림. 그리고 '업그레이드하고 계속 채팅하기' 팝업이 페이지를 덮은 창. 고침: 주소창 들어가기 3번까지 다시 시도, Enter 를 누른 만큼 '뒤로' 횟수 기록, 프로젝트 이름은 띄어쓰기 무시('깃랩 관리'='깃랩관리'), 시작 전·프로젝트 페이지에서 팝업(role=dialog)을 Esc→닫기 단추로 닫고 안 닫히면 그 창 건너뜀. 시험: Profile 19 새 창에서 두 이름 모두 성공·원래 페이지로 돌아옴, 실제 업그레이드 팝업 Esc 로 닫힘.
- **붙여넣기 로딩 때문에 실패(2026-11-28, 교사 보고)**: 붙여 넣은 뒤 0.6초에 한 번만 확인해, 긴 글이 늦게 반영되면 실패로 봄. 또 편집 창이 막 열려 글이 덜 불러와진 채로 읽을 수 있었음. 고침: 글칸 초점이 정말 들어갔는지 확인 뒤 붙여넣기, 반영될 때까지 6초까지 여러 번 확인, 읽을 때 연달아 같은 값이 나올 때까지 기다림(read_field), 줄 끝 공백 차이 무시(same_text), 저장 뒤 닫힘 10초까지, 새로 고침은 옛 페이지가 사라진 뒤 새 페이지에서 읽음. 시험: 4천 자 지침 미리보기 성공·저장된 지침 그대로.
- **또 실패 — 업그레이드 팝업이 늦게 뜸(2026-11-28)**: 무료 메시지를 다 쓴 계정은 페이지가 뜬 뒤 잠시 있다가 '업그레이드하고 계속 채팅하기' 팝업이 뜨고, 이 팝업(aria-modal)이 뜨면 페이지 나머지가 UIA 에서 통째로 숨어 '지침 편집'·프로젝트 링크가 안 보임 → 시작 때 한 번 닫는 것으론 부족. 고침: 프로젝트 페이지 기다리기·목록 읽기·대화 목록 읽기·'지침 편집' 찾기 중 안 보이면 그때마다 팝업 닫기(먼저 '닫기'·'나중에' 단추, 남으면 Esc). 창별 결과를 데이터 폴더 `automation.log` 에 남김. 시험: 그 계정(Profile 16) 새 창에서 미리보기 성공·저장된 지침 그대로.
- **빈 새 탭 창 건너뜀(2026-11-28, 교사 보고)**: 162 등은 됐는데 163·165 창이 '새 탭'(주소 빈칸)이라 'claude.ai 창이 아님'으로 건너뜀. 고침: 빈 새 탭이면 그 자리에서 claude.ai/projects 를 열어 진행(끝나도 클로드에 둠), 다른 사이트면 5초까지 기다려 보고 그 프로필이 전에 claude.ai 를 쓴 적이 있을 때만(config 의 claude_sids, 답글 읽기·자동화 때 기억) 열고 끝나면 원래 페이지로. 한 번도 안 쓴 프로필(예: 구글용 Default)은 건너뜀. 시험: Profile 10 빈 새 탭 창에서 미리보기 성공.
- **첫 실제 저장(2026-11-28 18:28, 교사)**: 163·165·166·167·168 성공(저장 뒤 새로 고쳐 확인, 따로 읽어 보니 본문 같고 이름 줄은 각자 유지), 164 만 '1단계에서 읽은 것과 달라 건너뜀'(업그레이드 팝업이 잦던 계정). 고침: 다르면 팝업 닫고 1초 뒤 한 번 더 읽어 같으면 진행, 그래도 다르면 두 글자 수·처음 다른 줄 번호를 automation.log 에 남김.
- **남은 것**: 164 다시 해 보기, 실제 저장 → F5 뒤 다시 읽어 확인. 다음 자동화 후보: 순서(주소 이동·대기·문구 누르기·글칸 채우기)를 저장해 두고 여러 창에 돌리는 일반 레시피.

### ISSUE-001: 실제 사용 시험 (2026-11-27)
- **상태**: 🔵 진행 중
- **확인됨**: `--check` 로 프로필 20개와 열린 창 ↔ 프로필 짝이 맞음. 앱을 띄워 열린 창 9개 미리보기가 모두 찍힘(1초 캡처 약 0.3초 → 예산 0.15초로 줄여 돌아가며 찍게 함).
- **아직 안 해 본 것**: 열기(새 창 띄우기), 실제 Chrome 창에 일괄 입력(창 전환 + Ctrl+V + 특수 키), 타이머·변화 감시 알림, 실제 일괄 닫기. 일괄 입력이 Windows 포그라운드 제한에 막히는지가 가장 불확실하다.
- **작업 시간(2026-11-28)**: 5시간 지난 것처럼 꾸민 그룹 작업에서 알림 1번, 트리 칸 빨강, 실제 Ctrl+Alt+T 로 안내 창 확인. 아직: 실제 몇 시간 켜 두고 쓰기, Ctrl+Alt+S(Chrome 창 앞에서).
- **탭 정리(2026-11-28)**: 시험 창(Chrome 기본 프로필, 탭 6개)에서 왼쪽·오른쪽·다른 탭 닫기 확인. 아직 안 해 본 것: Edge 창(탭 단추 이름이 다를 수 있음 — `CLOSE_BUTTON_NAMES`, 못 찾으면 마지막 단추), 고정 탭·탭 그룹(접힌 그룹)이 있는 창, 영어 UI.
- **확인됨(2026-11-28)**: 그룹 드래그 후 config.json 저장(교사가 만든 그룹이 다시 켜도 유지), Edge 프로필·창 짝짓기, 특수 키 해석·전송(별도 시험 창에서 Enter·Ctrl+A·Backspace·Shift+Enter·화살표·Delete 순서대로 들어감).

## 📌 백로그

### ISSUE-006: 작업 시간 기록 남기기 (2026-11-28)
- **상태**: 📌 백로그 — 기록·합계는 붙임(2026-11-28 S8): `work_log.py`(멈출 때 `work_log.csv` 한 줄, `python work_log.py [--days N]` 이름별·그룹별·날짜별 합계) + `stop_work` 에서 호출(실패해도 멈춤은 그대로), 시험 `test_work_log.py` 7개. **남은 것**: 합계 보는 창(지금은 명령 한 줄), 창이 앞에 있던 시간(활성 시간)만 세기, 그룹을 지울 때 끊기는 작업은 기록 안 됨, **실제 앱(Windows·PySide6)에서 멈춰 보고 csv 생기는지 확인 필요**(이 환경엔 PySide6·pywin32 가 없어 py_compile 만 함).
- 지금은 '지금 재는 시간'만 있다. 멈출 때 프로필·그룹·시작·끝·걸린 시간을 `data_dir()/work_log.csv` 에 한 줄씩 남기고, 하루·주별 합계를 보는 창을 붙이면 '이번 주 투자 작업 몇 시간' 같은 걸 볼 수 있다. 창이 실제로 앞에 있던 시간(활성 시간)만 세는 방식도 고를 수 있게.

### ISSUE-005: AI 웹 창 '사용량 일시 중지' 시각 적기 → 그 시각에 알림 (2026-11-28, 교사 요청)
- **상태**: 📌 백로그 — 1·2 는 앱에 붙임(2026-11-28), 3(그 시각에 글 넣기)만 남음
- **붙인 것(2026-11-28)**: `chrome_profiles.py` 가 20초마다 다른 스레드에서 열린 창 페이지 글을 UIA(TextPattern)로 읽고, 끝 30줄 안에서 `PAUSE_LINE`(일시 중지·다시 제공·usage limit·resets at …)과 시각이 함께 있는 줄을 찾아 `usage_pause.record(이름=프로필 키)`. 미리보기 `⏸ 12:10까지 (35분)`, 트리 '작업' 칸 `⏸12:10`, Ctrl+Alt+T 안내 창에 '다시 쓸 시각' 목록(손으로 적은 이름 포함). 시각이 되면 알림 후 지우고 그 줄을 `config.json` 의 `pause_done` 에 기억해, 안내가 페이지에 남아 있어도 내일 시각으로 다시 적지 않음. 시험: 시험 페이지(Chrome)에서 적기 → 다시 읽어도 한 번 → 시각 지남 알림 → 다시 읽어도 안 적음, 대화 위쪽 인용·일반 시각은 무시.
- **하고 싶은 것**: 작업자 창(Claude·ChatGPT·Gemini 웹)에 "일시 중지됨: 무료 사용량은 오후 12:10 이후 다시 제공됩니다. 그때 계속하세요." 같은 글이 뜨면, 그 시각을 적어 두고 그때까지 기다렸다가 알려 주기.
- **된 것**: `usage_pause.find_resume(문구)` — 오전/오후 시각, `12:10 PM`, `resets 3pm`, `14:20`, "2시간 30분 후", "in 3 hours" 를 읽음(지난 시각이면 내일). `record()` 가 데이터 폴더 `pauses.json` 에 {창 이름: 다시 쓸 시각} 을 적고, `python usage_pause.py --list` 가 "⏸ claude-web-3 11-28 12:10 (160분 남음) / ▶ 지금 가능" 을 보여 줌. 손으로 적을 때: `python usage_pause.py --text "<뜬 문구>" --name <작업자 이름>`.
- **남은 것** (ISSUE-004 의 UI 자동화 글 읽기와 같이):
  1. 감시 켠 창(또는 프로필 전체)의 글을 몇 분마다 UIA 로 읽어 `record(이름=프로필·창 이름)` — 찾은 글 전체는 남기지 않음(문구 앞 120자만, 학생 정보가 화면에 있을 수 있음)
  2. 미리보기 글에 `⏸ 12:10` 표시, 시각이 되면 트레이 알림·소리(타이머 알림과 같은 방식) 후 기록 지움
  3. (선택, 교사가 켤 때만) 그 시각에 그 창에 정해 둔 글(예: `계속{Enter}`)을 일괄 입력 방식으로 넣기 — 보내기가 되므로 기본은 꺼짐
- **관련 파일**: `usage_pause.py`, `test_usage_pause.py`, (붙일 곳) `chrome_profiles.py`

### ISSUE-004: 창에 특정 글자가 뜨면 알림 (2026-11-28)
- **상태**: 📌 백로그 — 기본은 됨(2026-11-28): 미리보기 오른쪽 클릭 → 글자 감시(쉼표로 여러 개, 20초마다, 새로 나타날 때 알림). UIA 로 본문 글이 잘 읽힘(창당 수십 ms). 남은 것: 정규식·'사라지면 알림'·설정 저장(지금은 창을 닫으면 사라짐), OCR 보조
- **하고 싶은 것**: 창(또는 고른 창들) 어딘가에 "접수 완료", "대기 0명", "오류" 같은 글자가 나타나면 트레이 알림·소리·빨간 표시. 반대로 "글자가 사라지면 알림"도.
- **방법 후보** (위가 우선):
  1. **UI 자동화(UIA)로 화면 글 읽기** — Chrome·Edge 는 접근성 트리로 웹 페이지 글을 내준다. `uiautomation`/`pywinauto` 로 창의 글을 모아 찾는다. OCR 보다 정확하고 가려진 창·작은 글씨도 되며, 원격 디버깅(CDP)이 막힌 기본 프로필에서도 된다. 먼저 이 PC 의 Chrome 창에서 UIA 로 본문 글이 나오는지, 창 20개를 몇 초 간격으로 읽을 때 부담이 얼마인지 시험.
  2. **OCR** — UIA 로 안 읽히는 곳(그림 속 글, 캔버스)용. Windows 내장 OCR(`Windows.Media.Ocr`, `winsdk` 패키지, 한국어 언어팩 필요)이 설치 없이 가볍다. 이미 찍는 캡처(`capture_bits`)를 그대로 쓴다.
- **화면 생각**: 미리보기 오른쪽 클릭 → "글자 감시…" → 찾을 글(여러 개, 정규식 선택) + 나타날 때/사라질 때 + 확인 간격. 감시 중인 창은 미리보기 글에 "글자 감시: 접수 완료" 표시. 설정은 앱 ID(프로필) 기준으로 저장해 창을 다시 열어도 이어지게.
- **주의**: 찾은 글을 로그·파일로 남기지 않는다(학생 정보가 화면에 있을 수 있음). 알림에는 찾은 낱말만 보인다.

### ISSUE-003: 특정 이미지와 비슷한 화면이 뜨면 알림 (2026-11-28)
- **상태**: 📌 백로그
- **하고 싶은 것**: "이 버튼/이 팝업/이 화면이 뜨면 알려 줘". 예: 대기열 끝난 화면, 로그인 만료 창, 특정 아이콘.
- **방법 후보**:
  1. **본보기 이미지 고르기**: 미리보기 오른쪽 클릭 → "이 부분을 본보기로" → 창 큰 캡처 위에서 마우스로 네모를 그려 잘라 `data_dir()/templates/` 에 저장(파일로 가져오기도). 
  2. **찾기**: OpenCV `matchTemplate`(정규화 상관) 으로 창 캡처 안에서 찾고, 점수가 기준(기본 0.85, 조절 가능)을 넘으면 알림. 창 크기·배율이 달라질 수 있으니 몇 가지 배율로 찾는다. 위치를 아는 경우는 그 영역만 비교해 가볍게.
  3. **화면 전체가 비슷한지**: 지금 쓰는 32×32 흑백 서명을 본보기와 비교하는 간단한 방식도 둔다("이 화면과 거의 같아지면").
- **부담**: 캡처는 이미 1초마다 돌아가며 찍으니 그 그림을 다시 쓴다. 감시 켠 창만 원본 크기로 찍고, OpenCV(`opencv-python-headless`) 는 이 기능을 켤 때만 불러온다.
- **함께 할 것**: 알림을 한곳에 모으기 — 변화 없음·타이머·글자·이미지 알림을 같은 방식(트레이, 소리, 빨간 표시, 선택적으로 카톡/디스코드 메모 스킬로 보내기)으로.

### ISSUE-002: 다음에 붙일 만한 것 (2026-11-27)
- **상태**: 📌 백로그
- 실시간 미리보기: DWM 썸네일 API(`DwmRegisterThumbnail`)로 바꾸면 작업표시줄처럼 끊김 없고 캡처 부담도 없다.
- 실시간 동시 타이핑: 한 창에 치는 키를 전역 키보드 훅으로 다른 창에 복제.
- 백그라운드 입력: 프로필마다 별도 user-data-dir 을 쓰면 CDP 로 창 전환 없이 입력 가능. 단 Chrome 136+ 는 기본 User Data 에 원격 디버깅을 막으므로 기존 프로필 로그인은 새로 해야 한다.

## 🟢 해결됨

### ISSUE-027: Claude 탭만 남기기·저장 프로젝트로 시작하는 일괄 열기 (2026-11-30, 교사 아이디어)
- **상태**: 🟢 구현·가짜 시험 완료. 실제 Chrome 확인은 [docs/TEACHER_TODO.md](../../docs/TEACHER_TODO.md) ISSUE-027.
- **해결**: 탭 정리에 `Claude 탭 외 모두 닫기`와 `프로젝트 최근 대화로 이동 후 다른 탭 닫기`를 추가. 프로필 열기 메뉴에서 저장 프로젝트의 최근 대화로 시작하는 모드를 고를 수 있다. 최근 대화는 프로젝트 목록 맨 위 항목으로 정의했다.
- **확인**: Claude 탭 판별·유지, Claude 탭이 없을 때 닫지 않기, 선택 탭이 불확실할 때 건너뛰기를 가짜 UI 시험으로 확인. 실제 창 작업 중 포커스가 바뀔 수 있어 확인창에 안내한다.
- **관련 파일**: `chrome_profiles.py`, `SKILL.md`, `test_chrome_profiles_ui.py`

### ISSUE-025: 선택지 창에 이어서 실행·이미 열린 창 주소 재입력·새 창 열기 방지 (2026-11-30, 교사 보고)
- **증상**: ① `이어서 할 창만 골라 계속 진행`이 선택지를 고르라는 창에도 실행됨 ② 이미 `claude.ai/chat/` 또는 목표 프로젝트에 들어가 있는데도 주소창에 URL 을 다시 입력해 탭이 새로고침됨 ③ `ProjectIdsDialog.open_projects`에서 이미 열린 창에도 새 창(`--new-window`)을 띄움 ④ `소연 (hansoyeon080@gmail.com)` 처럼 `project_ids`가 수집되지 않았거나 그룹 미분류인 창은 `reach_project`가 목록 맨 위 프로젝트로 들어가 진행이 막힘.
- **원인**:
  - `reply_status`가 마지막 400자만 보고 `_ASKS`에 `'선택해 주세요'`, `'말씀해 주세요'`, `'번호로'`, `'사용자가 결정하거나 해줄 일:'` 패턴이 빠져 `'끝남'`으로 오인함.
  - `run_group_mode`에서 `mode='continue'`는 `mode='recommend'`와 달리 이미 `claude.ai/chat/`에 있어도 무조건 `reach_project` → `pick_project_chat` → `navigate`를 호출했고, `reach_project`도 이미 목표 `/project/<id>`에 있을 때 재이동을 건너뛰지 않았음.
  - `ProjectIdsDialog.open_projects`가 이미 열린 창 branch에서도 `launch_queue.append((key, url, True))`로 `new_window=True`를 넘김.
- **해결**:
  - `is_asking_reply()` 도입: 마지막 800자 검사, 선택지·결정 요청 패턴 확장 및 `사용자가 결정하거나 해줄 일:`(없음 제외) 감지.
  - `run_group_mode('continue')`: 이미 `claude.ai/chat/`에 있으면 프로젝트로 나갔다가 오지 않고 현재 채팅에서 바로 `auto_click_once` 또는 이어서 보낼 말 실행. `chat[0]`이 현재 URL과 같으면 `navigate` 생략.
  - `reach_project`: 이미 목표 `/project/<saved_pid>`에 있고 지침 편집 단추가 보이면 `navigate` 생략.
  - `ProjectIdsDialog.open_projects`: 이미 열린 창에는 현재 URL에 `pid`가 없을 때만 `new_window=False`(새 탭)로 열기.
- **관련 파일**: `chrome_profiles.py` (`is_asking_reply`, `reply_status`, `ProjectIdsDialog.open_projects`, `run_group_mode`, `reach_project`), `test_worker_tags.py`

### ISSUE-024: 일괄 입력 메뉴에 '이어서 할 창만 골라 계속 진행' 추가 (2026-11-30, 교사 요청)
- **해결**: `broadcast_menu()`에 `⚡ 이어서 할 창만 골라 계속 진행 (이어서 추천만)` 및 `✨ 추천 행동 실행 (이어서·새로만)` 추가. `run_recommended(..., only_actions=("continue",))` 로 `'continue'` 추천 창만 골라 실행.
- **관련 파일**: `chrome_profiles.py` (`broadcast_menu`, `run_recommended`), `test_worker_tags.py`

### ISSUE-023: 일괄 열기를 '일시정지 대기 없는 닫힌 계정 전체'로 단순화 (2026-11-30, 교사 보고)
- **증상**: `Edge - 네이버 공문서` (`edge:Profile 2`, Codex `12/25 16시` 할당량만 있고 Claude 일시정지는 없는 프로필) 나 `returned_handled` / `cutoff`에 걸린 계정(`167`, `170` 등)이 일괄 열기에서 누락됨.
- **원인**: 기존 `returned_targets()`가 `returned_pauses` / `pause_done` / `returned_handled` 추적 목록에만 의존해, 원래 Claude 일시정지 기록이 없었거나 이미 한 번 열었던 뒤 다시 사용 가능해진 계정을 걸러냄.
- **해결**: `returned_targets()`를 단순화해 로컬 프로필 전체 중 지금 닫혀 있고(`launch_queue` 포함 제외) Claude `pauses.json` 대기가 없거나 만료된 계정을 모두 대상으로 잡도록 변경. 메뉴 이름도 `▶ 대기 없는 계정 일괄 열기`로 정리.
- **관련 파일**: `chrome_profiles.py` (`returned_targets`, `open_menu`, `open_returned_accounts`), `test_chrome_profiles_ui.py`

### ISSUE-022: 프로젝트 ID 시작 URL 지정·일괄 열기 + Edge 제목 정리 + 모달 팝업 일시정지 감지 (2026-11-30, 교사 요청)
- **해결**:
  - `ProjectIdsDialog`에 `시작 URL로 지정` (`apply_to_start_url`)과 `일괄 열기` (`open_projects`) 버튼 추가.
  - `remember_claude` 제목 정리 정규식을 `re.sub(r'\s*[-—]\s*Claude.*$', ...)`로 개선해 Edge 접미사(`- Claude - 개인` 등) 깔끔하게 제거.
  - 모달 팝업('Claude Pro로 계속 채팅하기' 등)에도 초기화 시각이 적혀 있어 `dialog_pause_text(hwnd)` + `PAUSE_LINE` (`일시\s*멈춤`)로 UIA `WindowControl`에서 직접 읽어 자동 반영.
- **관련 파일**: `chrome_profiles.py`, `test_chrome_profiles_ui.py`

### ISSUE-014: 손대지 않았는데 다른 창이 앞으로 넘어옴 (2026-11-30, 교사 보고)
- **원인**: 20초마다 도는 두 자동 동작('백그라운드 클로드 탭도 읽기', ''계속'·'다시 시도' 자동으로 누르기')이 UIA `Select` / `Invoke` 시 Chrome 창을 앞으로 가져옴.
- **해결 과정**:
  1. 1차(96f72ef): 유휴 시간(`PEEK_IDLE=60s`, `CLICK_IDLE=10s`) 체크 후 복원 → 사용자가 멈춘 뒤에도 깜빡임 발생.
  2. 2차(006d87d → 7d39e5e): foreground 조건 체크 / 작업 후 맨 앞 유지 시도 → 사용자가 작업 중인 창을 바꿔버리는 문제 발생.
  3. 최종(ba4fe5a): `LockSetForegroundWindow(_LSFW_LOCK)`으로 포그라운드를 잠근 뒤 백그라운드 탭 선택·읽기·클릭을 수행하고, `Unlock` 후 `activate(prev_fg)`로 원래 작업 창을 복원(원래 탭으로 되돌리지는 않고 Claude 탭은 맨 위 유지).
- **관련 파일**: `chrome_profiles.py` (`read_bg_claude_tab`, `TextScanner._run`), `test_chrome_profiles_ui.py`

### ISSUE-019: chrome://settings/onStartup 시작 페이지 일괄 설정 + 프로필 테마·배경 연결 (2026-11-29, 교사 아이디어)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - `자동화 ▾` → `시작 페이지(onStartup)·테마 일괄 설정…`(`StartupSettingsDialog`, `open_startup_settings`) 추가.
  - 닫혀 있는 프로필은 `Preferences` JSON(`session.restore_on_startup=4`, `session.startup_urls`)에 직접 저장(`write_startup_preferences`)하고, 열린 창에는 `chrome://settings/onStartup` 및 선택 시 `chrome://settings/manageProfile`(테마·배경) 탭을 열어 주소 클립보드 복사 안내.
- **시험**: `test_chrome_profiles_ui.py::test_select_claude_tab_and_startup_prefs` 포함 11 passed.

### ISSUE-017: 열린 탭이 많을 때 클로드(claude.ai) 창·탭 기준으로 보기 (2026-11-29, 교사 아이디어)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - 1차(클로드 창 우선 스캔·활성화, 백그라운드 클로드 탭 말풍선 감지)에 이어 `select_claude_tab`과 `탭 정리 ▾` → `클로드 탭으로 전환 (열린 창)`(`switch_claude_tabs_bulk`) 추가.
- **시험**: `test_chrome_profiles_ui.py::test_select_claude_tab_and_startup_prefs` 포함 11 passed.

### ISSUE-014: 계정(프로필)별 claude.ai 프로젝트 ID 기억·관리 (2026-11-29, 교사 아이디어)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - `config.json`에 `project_ids[sid][프로젝트이름] = uuid` 저장: 목록에서 프로젝트를 고르거나(`reach_project`) `claude.ai/project/<uuid>` 창을 읽을 때(`remember_claude`) 자동 기억.
  - 지침 바꾸기·대화 들어가기(`reach_project`) 시 기억된 프로젝트 ID가 있으면 `https://claude.ai/project/<uuid>`로 직행(실패 시 무효 ID 정리 후 목록 폴백).
  - `자동화 ▾` → `기억한 프로젝트 ID 관리…`(`ProjectIdsDialog`)에서 프로필별 프로젝트 ID 목록 조회·선택 삭제·초기화 지원.
- **시험**: `test_chrome_profiles_ui.py::test_project_id_memory_and_dialog` 포함 10 passed.

### ISSUE-015: 읽어 온 답변을 사용자에게 살짝 띄워 주기 (2026-11-29, 교사 아이디어)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - `ReplyToast` 미니 팝업 위젯 추가(포커스를 빼앗지 않고 화면 오른쪽 아래에 새 답변 요약 표시, 클릭 시 해당 창 앞으로, `📌` 고정 및 `✕` 닫기, 8초 자동 숨김).
  - `새 답글 미니 팝업` 체크(기본 켬) 및 `update_reply`에서 답 완료·새 답글 도착 시 `ReplyToast.show_reply` 호출.
- **시험**: `test_chrome_profiles_ui.py::test_reply_toast_popup_and_click` 포함 9 passed.

### ISSUE-016: 답변이 끝났는데도 '✍ 진행 중'으로 뜨는 문제 (2026-11-29, 교사 보고)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - `read_messages`, `auto_click_once`, `is_streaming`에서 `응답 중지` 감지를 화면에 보이고 활성화된 `ButtonControl`로 한정(`_has_visible_button`, 한국어·영어 지원)해 본문 글자나 숨겨진 DOM 요소 오탐을 제거.
  - `detect_streaming` 추가: `메시지 보내기`(`Send message`) 단추가 보이면 잔존 `현재 스트리밍 중인 메시지` 요소(`IsOffscreen` 포함)가 있어도 답변 완료로 판별.
- **시험**: `test_chrome_profiles_ui.py::test_detect_streaming_logic` 포함 8 passed.

### ISSUE-018: 90% 사용 경고와 완전 일시 중지 구분 (2026-11-29, 교사 의견)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  - `usage_pause.py`에 `classify_usage()`·`is_warn_entry()` 추가: 100% 미만 사용량 경고(`90%` 등)는 `kind="warn"`, `pct`로 기록.
  - `chrome_profiles.py`에서 `⚠90% HH:MM`으로 `⏸ HH:MM`과 구분 표시, `paused_windows()`(`⏸ 일시 중지 일괄 닫기` / `일시 중지된 창만 닫기`)와 `reply_status(paused=...)`에서 90% 경고는 제외(10% 계속 사용 가능).
- **시험**: `test_usage_pause.py::test_classify_90_percent_warning`, `test_chrome_profiles_ui.py::test_90_percent_warning_excluded_from_paused_close` 통과.

### ISSUE-020: 트리 코덱스·안티그래비티 열 추가 + 다 씀/갱신일 표시 + 클로드 창·탭 우선 읽기 (2026-11-29, 교사 요청)
- **상태**: 🟢 해결됨
- **바꾼 것**:
  1. 트리 `시작 URL` 열 폭을 줄이고(115px) 오른쪽에 `코덱스`·`안티그래비티` 두 열 추가.
  2. 다 씀 표시 시 `⏸ MM/DD` 형식으로 표시(코덱스 = 1개월 뒤, 안티그래비티 = 1주일 뒤 갱신), 툴팁에 남은 일/시간 안내, `config.json`(`quota_pauses`) 저장·다른 PC 계정 보존(`foreign`), 갱신일 도래 시 자동 제거·알림.
  3. `Ctrl`/`Shift+클릭` 다중 선택은 그대로 두고, 해당 칸 **Alt+클릭**(선택된 여러 프로필 일괄 토글) · **더블클릭** · 트리 오른쪽 클릭 메뉴로 토글/해제 지원.
  4. 여러 창이 열려 있으면 `Claude` 창을 우선 스캔(`start_scan`)·활성화(`open_profiles`)하고, 다른 탭이 앞이면 백그라운드 `Claude` 탭을 감지해 트리 말풍선에 표시.
- **시험**: `test_chrome_profiles_ui.py` 6 passed (`test_prioritize_claude_hwnds_and_bg_tab`, `test_quota_pause_calc_and_tree_columns` 포함).

### ISSUE-013: 사용량 일시 중지 일괄 닫기·트리 우클릭 닫기·사이트 이동 기본값 (2026-11-28, 교사 요청)
- **해결**:
  - 오른쪽 미리보기 위 버튼 줄(`thumb_bar`)에 `⏸ 일시 중지 일괄 닫기 (n)` 단추 추가(일시 중지된 열린 창이 있을 때만 보임, 확인 후 일괄 닫기).
  - 트리에서 여러 프로필·그룹을 고르고 우클릭했을 때 `고른 프로필 N개 열기`·`고른 프로필 창 닫기 (M개)` 메뉴 추가(단일 프로필·그룹 우클릭에도 창 닫기 추가).
  - 사이트 이동(`GotoDialog`) 기본 URL 을 `https://claude.ai/projects` 로 지정(최근 주소가 비어 있으면 기본 채움, 최근 주소 목록에도 유지).
- **관련 파일**: `chrome_profiles.py`, `test_chrome_profiles_ui.py`

### ISSUE-011: 미리보기가 그 창을 봐야만 바뀌는 것처럼 보임 (2026-11-28)
- **원인**: 창 12개 중 11개가 최소화 — 최소화된 창은 Chrome 이 그리지 않아 PrintWindow 가 못 찍음. 또 다른 프로그램 창에 완전히 가려진 창은 Chrome 의 가림 계산(CalculateNativeWinOcclusion)이 그리기를 멈춤(Chrome 창끼리 가린 건 계속 그림).
- **해결**: 최소화 표시·'최소화된 창 펼치기'(SW_SHOWNOACTIVATE + HWND_BOTTOM, 앞 창 안 바뀜)·자동 펼쳐 두기(기본 끔). 프로필 열 때 RENDER_FLAGS 붙임(기본 켬), 지금 켜진 본 프로세스 명령줄(WMI)에 없으면 안내 — 브라우저를 다시 켜야 적용. 임시 user-data-dir Chrome 으로 비교: 옵션 없음 → 맨 뒤 창 그림 변화 0, 있음 → 계속 바뀜.
- **관련 파일**: `chrome_profiles.py` (`restore_behind`, `RENDER_FLAGS`, `browser_render_status`, `update_minimized`, `update_render_hint`)

### ISSUE-009: 독립 검토(reviewer) 반영 (2026-11-28)
- **고침**: H1 지침 바꾸기 2단계에서 주소·지금 지침이 1단계와 같은지 다시 확인(다르면 건너뜀) · H2 문구 누르기 마지막 마우스 클릭은 창이 맨 앞이고 누를 자리가 그 창 안·가려지지 않았을 때만 · M1 대화상자 사이 닫힌 창(label KeyError), 클립보드는 try/finally 로 늘 되돌림 · M2 Ctrl+A·Ctrl+V 바로 전마다 맨 앞 창 확인 · M3 문구 찾기는 웹 페이지(Document) 안에서만(탭 '닫기' 단추 안 잡힘) · M4 pauses.json 은 파일이 바뀌면 다시 읽고 바꾸기 직전 다시 읽음, 원자적 쓰기 · M5 config.json 원자적 쓰기, 깨진 파일은 config.broken-시각.json 으로 남기고 경고 · M6 계정 기준 파일(id_version 2)의 폴더 키는 이 PC 에서도 로그인 안 한 프로필일 때만 받음 · M7 일괄 입력·사이트 이동·지침 바꾸기에 진행 창과 '멈추기'(응답 없음 방지) · M8 사이트 이동 '지금 탭'은 Ctrl+L 뒤 초점이 주소창일 때만(앱 창은 건너뜀) · L1 같은 이름 그룹으로 바꾸기 막음 · L2 지운 그룹 작업 시간도 지움 · L4 UIA 를 화면 스레드에서 먼저 만듦 · L5 @AutomationLog.txt 안 만듦 · L6 pythonw 오류를 error.log·상태 표시줄에 · L7 building 플래그 try/finally · L8 탭 정리는 닫기 직전 다시 읽어 확인 창과 같을 때만 · L9 일괄 입력 글을 설정 파일에 저장하지 않음 · L10 alert_min 없는 예전 설정. launcher: 처음 실행하는 bat 은 한 번 확인(내용 먼저 보기), 실행 실패 알림, 목록 위치 유지.
- **안 고침(알고 있음)**: L3 앱을 켰을 때 이미 지난 시각의 안내는 내일 시각으로 적힘(usage_pause 규칙). 두 PC 를 동시에 켜 두고 같은 설정 파일을 쓰면 마지막에 저장한 쪽이 이김.
- **시험**: 설정 왕복·다른 PC 흉내, 일시 중지 감지·알림·문구 누르기, 주소창 확인(페이지 칸이면 건너뜀)·닫힌 창 섞기, 지침 미리보기 뒤 저장된 지침 그대로(1019자).

### ISSUE-008: 다른 PC 에서 같은 설정 쓰기 — 계정 기준 저장 (2026-11-28)
- **증상**: 설정(그룹·시작 URL·작업 시간·다시 쓸 시각)이 'Profile 4' 같은 폴더 이름으로 저장돼, PC 가 바뀌면 다른 계정에 붙거나(설정 파일을 함께 쓸 때) 한쪽 저장이 다른 PC 프로필을 지웠다.
- **해결**: 프로필마다 저장용 이름 `sid` = `acct:이메일`(Edge `edge:acct:이메일`, 로그인 안 했으면 폴더 키). 화면 안에서는 여전히 폴더 키를 쓰고, 읽을 때 `cfg_from_file`·쓸 때 `cfg_to_file` 에서만 바꾼다. 이 PC 에 없는 계정 설정은 `self.foreign` 에 두었다 그대로 다시 적는다(그룹 이름 바꾸기·삭제도 따라감). 예전 폴더 이름 설정은 처음 켤 때 자동으로 옮김(`id_version: 2`). `pauses.json`·`pause_done` 도 sid.
- **시험**: 설정 사본으로 옮기기 → 다시 켜도 트리 같음, 다른 PC 계정 끼워 넣기 → 화면엔 안 보이고 저장 때 남음·이름 바꾸기/삭제 따라감, Profile 4↔5 폴더를 바꾼 '다른 PC' 흉내에서도 그룹이 계정을 따라감.
- **남은 것**: 로그인 안 한 프로필(예: Edge 애플 학생·네이버 공문서)은 PC 가 다르면 맞지 않을 수 있음.
- **관련 파일**: `chrome_profiles.py` (`load_profiles` sid, `Manager.sid/local_key/cfg_from_file/cfg_to_file`)

### ISSUE-000: 창 ↔ 프로필 짝짓기 방식 (2026-11-27)
- **증상**: 처음 설계(다른 AI 답변)는 "실행 직후 새로 생긴 창 = 이 프로필"로 짝지어, 매니저를 다시 켜면 열린 창을 못 잡고 동시에 창을 열면 짝이 틀릴 수 있었다.
- **원인**: 같은 User Data 의 프로필은 한 chrome.exe 프로세스를 함께 써서 프로세스로는 구분이 안 된다.
- **해결**: Chrome 이 창마다 붙이는 AppUserModelID(`SHGetPropertyStoreForWindow` → `PKEY_AppUserModel_ID`)로 짝짓는다. 기본 프로필 `Chrome`, 나머지 `Chrome.UserData.<폴더명에서 영문·숫자·점만>`.
- **관련 파일**: `chrome_profiles.py` (`aumid_table`, `window_aumid`)
