# util-chrome-profiles 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.
> **작업자 제한 (교사 결정 2026-11-29)**: 이 스킬의 모든 작업은 **교사 PC 로컬 IDE/CLI(Claude Code·Antigravity·Codex·bizcoder, `--grade P`) 전용**이다. 클로드 웹 등 원격(`R`) 작업자는 잡거나 고치지 않는다.

## 🧭 작업 노하우
→ **[KNOWHOW.md](KNOWHOW.md)** 로 옮김(2026-12-09). 이 파일은 경위(일기)만, 다음에 쓸 요령은 그쪽에 고쳐 넣는다.

## 🔵 진행 중

> **12-20 문제 신고 묶음 정리**(`reports/` 16개, 12-19 13:20 ~ 12-20 04:12): 버그 156~160 은 여기, 기능 161~165 는 백로그, 나머지는 121·119 에 덧붙임. 13:20 묶음은 메모 없이 신고 창만 찍힘(단축키 첫 시험으로 봄).

> **12-22 오전 신고 3건**(09:48·09:51·10:07) + 선생님 '단축키 등 편의성 안 됨' → ISSUE-181 하나로(164·144·173·157 덧붙임).

> **12-22 문제 신고 묶음 정리**(`reports/` 14개, 12-20 12:00 ~ 12-21 06:43): 버그 171·172 는 총괄이 고침, 기능 173~175 는 Codex 에 맡김, 176~178 은 백로그, 16:36 '이어하기 7초'는 156 에, 12-21 06:43 '전원 나감'은 178 에.

### ISSUE-199: 세로줄 이름이 실제 하는 일과 다름 — 165 는 T159 를 하는데 '홈페이지 남은 작업', 189 가 T159 로 보임 (2026-12-23, 문제 신고 21:20)
- **상태**: 🔵 진행 중 — 구현·시험, 실제 확인 신호 기다림
- **선생님 말**: "165는 홈페이지 남은작업 이라고 되어있는데 t159를 하고 있고 189는 t159라고 적혀있는데 … 사용자가 헷갈리기 딱 좋다"
- **원인**: 이름을 마지막 답 끝부분에 나온 번호로 붙인다. 189 는 'T159 는 165 에게 맡기고' 라고 썼을 뿐이고, 닫힌 165 는 대화 제목만 썼다. 누가 맡았는지는 매니저가 이미 작업표에서 읽고 있었는데(`task_board.owners`) 세로줄이 안 씀.
- **고친 것**: ① 작업표에서 '진행'으로 잡은 번호를 세로줄 이름 맨 앞에(`task_board.current_task` → 카드 `task_now`). ② 다른 작업자가 맡은 번호로는 이름을 짓지 않음(`others_work_keys` — 카드·왼쪽 목록·대화 제목 자동 바꾸기 모두).
- **확인**: 실제 홈페이지 작업표로 165→T159, 166→T177, 189→T167.
- **확인 신호**: `확인 신호 — 세로줄 맡은 일: .+ (ISSUE-199)`

### ISSUE-198: 답이 끝나면 다음 계정으로 잇기 — "167 끝나면 163 검토해 줘" (2026-12-23, 선생님 부탁)
- **상태**: 🔵 진행 중 — 구현·시험, 실제 확인 신호 기다림
- **선생님 말**: "대답이 오는걸 인식한단 거지" · "워크플로우를 위해선 이게 잘되면 좋을듯" · "다음 계정 잇기 진행해줘"
- **쓰는 법**: 한 줄로 시키기(`Ctrl+Alt+N`)에 `167 끝나면 163 검토해 줘`. 뒤 계정을 빼면 그때 쉬는 같은 그룹 계정. 여러 단계는 줄을 나눠 건다. 작업반장은 `foreman.py after 167 --text "…" --go`(승인된 글만).
- **만든 것**: `chain.py`(규칙) + 매니저 `add_chain`·`_pump_chain`·`_fire_chain`. 세로줄 `⏳167→163 …` 줄을 누르면 뺀다. 앞 일의 대화 제목·MR 번호를 붙이고, **끝 보고는 같은 그룹일 때만** 붙인다(비공개 그룹 내용이 새지 않게).
- **정한 것**: '새 답'은 건 뒤 그 대화에서 답하는 것을 봤거나, 걸 때와 같은 대화의 답이 달라졌을 때만 — 예전에 끝난 다른 대화를 열어 본 것에 이어 가지 않게. 끝났다는 말이 있으면 20초, 없이 멈췄으면 60초 그대로일 때. 질문·사용량 끊김·일시 중지면 기다림. 24시간 지나면 '적어 둔 일'로. 기다리는 창은 '다 쓴 창 닫기'가 남긴다.
- **아직**: 'MR 이 올라오면 늘 저절로 검토' 같은 켜 두는 규칙은 건마다 승인이 없는 것이라 선생님 결정 뒤(ISSUE-162).
- **확인 신호**: `확인 신호 — 다음 계정으로 이음: .+ (ISSUE-198)`

### ISSUE-197: 세로줄에서 휴대폰 원격 켜기 — 켜 둔 동안만 절전 막기 (2026-12-23, 선생님 부탁)
- **상태**: 🔵 진행 중 — 구현·시험, 실제 확인 신호 기다림
- **선생님 말**: "절전은 있어야지 컴터도 쉬어야 되고 … 원격 필요할때마다 켜는게 낫지" · "그건 크롬프로필에 만들어놓자 내가 가장 연결해서 많이 쓰는거니"
- **만든 것**: `remote_mode.py` + 세로줄 맨 위 `📱 원격` 단추. 누르면 `claude remote-control` 을 최소화 창으로 켜고(이미 켜져 있으면 겹쳐 켜지 않음) 그 창이 살아 있는 동안 절전을 막는다. 다시 누르면 절전만 풀고 원격은 둔다(폰에서 하던 일이 안 끊기게). 완전히 끄기는 오른쪽 클릭.
- **정한 것**: 로그인 때 저절로 켜진 원격은 절전을 막지 않는다(안 그러면 PC 가 늘 안 잠). 켠 표시는 '프로세스 번호:켜진 시각'이라 매니저만 다시 켜지면 이어지고 재부팅하면 풀린다. 절전 막기는 시각 예약(068)과 함께 쓰므로 `_apply_awake` 한 곳에서 합친다.
- **확인**: 이 PC 에서 `launch()` 로 켜 15초 유지·서버 연결(443) 확인 뒤 끔. 시험 `test_remote_mode.py`. 폰 화면에서 보이는지는 선생님 확인.
- **확인 신호**: `확인 신호 — 원격 켬: 절전 막는 중 (ISSUE-197)`

### ISSUE-196: 세로줄에서 눌렀는데 확인 창이 뒤에 숨음 · 끝난 옛 대화가 열림 (2026-12-23, 문제 신고 20:02·20:03)
- **상태**: 🔵 진행 중 — ①② 구현·시험, 실제 확인 신호 기다림
- **선생님 말**: "띠(세로줄)에서 소진됬다 풀린 한개를 눌렀더니 반응을 안해서 보니 크롬프로필창에서 열려있고 … 이것뿐만 아니라 다른것들도 이럴 때가 많아서" · "169 소진됬다 이어서로 열었는데 열리는 대화가 이전의 대화네?"
- **원인**: ① 세로줄은 초점을 안 받는 창(`WindowDoesNotAcceptFocus`)이라, 거기서 부른 확인 창을 윈도우가 앞으로 내 주지 않는다. ② 그때 열린 창은 189(메모의 169 가 아님). 189 의 소진 기록은 '3D공작소 수정 요청' 하나뿐이었고 상태가 `done`(끝난 일) — 끝난 계정도 '이어서'에 들어가 옛 대화를 다시 연다(기록 20:02:32 '이어 갈 것 없음').
- **고친 것**: `side_bar.py` `DialogFronter` — 매니저의 확인 창이 다른 프로그램 뒤에서 열리면 세로줄 옆 맨 위로(새로 뜬 때 한 번, 키보드는 안 가져옴 — 치던 Enter 가 '예'로 눌리지 않게). 단축키로 부른 창도 같다. '소진됐다 풀린 N개'는 묻지 않고 바로 이어서 하고 여는 계정·대화 제목(끝난 대화면 그 표시)을 마우스 옆에 6초 보임(`resume_spent_from_band`).
- **끝난 계정**(선생님 "끝난 계정은 이을 필요가 없긴한데 새대화를 열기만 하면 되겄네"): 닫힌 계정은 그룹 프로젝트(없으면 새 채팅)만 열고 누르거나 보내지 않음(`open_fresh_chats`). 창이 이미 열려 있거나 '하나씩 이어서'면 대상에서 뺌. 끝났다는 말이 있을 때만 끝난 것으로 봄(`record_finished`) — 모르면 하던 대화로.
- **함께 찾은 것**: 사용량으로 **끊긴** 답이 '답 받음(done)'으로 적혀 저절로 이어서(187)에서도 빠졌다 — 그때 `done` 기록 9건 중 6건은 답 끝에 '일시 중지됨: … 제공됩니다' 같은 끊김 안내가 있었다. `close_state` 가 이제 '중단됨'으로 적는다(`cut_by_usage`, 답 맨 끝에 붙은 안내만). 옛 기록의 상태는 바꾸지 않음.
- **확인 신호**: `확인 신호 — 뒤에 뜬 확인 창을 앞으로: .+ (ISSUE-196)` · `확인 신호 — 띠에서 묻지 않고 이어서: .+ (ISSUE-196)` · `확인 신호 — 끝난 계정 새 대화로 열기: .+ (ISSUE-196)`.
- → 노하우: KNOWHOW.md §2 '세로줄에서 눌렀는데 반응이 없다'

### ISSUE-195: 작업반장이 명령으로 계정의 '다음 차례'에 일을 넣고 보고 빼기 (2026-12-23, 선생님 "작업반장이 잘시킬수 있도록 크롬프로필 기능 자동화 명령어 실행되도록")
- **상태**: 🔵 진행 중 — 구현·대역 시험 통과, 실제 매니저 확인 신호 기다림
- **선생님 말**: "작업반장이 잘시킬수 있도록 크롬프로필 기능 자동화 명령어 실행되도록"
- **고친 것**:
  - `dashboard.py`: `ACTIONS` 에 `line_up_add`(key·text, 빈 글·빈 key 400, 길이는 `MAX_REPLY` 한도)·`line_up_remove`(id, `TODO_ID` 꼴만) 추가. 기존 토큰·출처 검사 그대로.
  - `chrome_profiles.py`: `mode == "line_up"` 의 넣기 부분을 `_add_to_line_up` 으로 빼서 화면 갈래와 `handle_dashboard_actions` 의 `line_up_add` 가 함께 씀(저장·`_line_up_timer` 시작·띠 새로 고침까지 같음, 화면 쪽 동작·기록 글 그대로). 모르는 계정·메모 계정은 거절하고 `dashboard_note`·`automation_log` 에 까닭 기록. `line_up_remove` 는 기존 `line_up_remove` 재사용. `dashboard_card` 반환 dict 에 `"line_up": self.line_up_rows(key)` 포함(cfg 만 읽음, 파일·UIA 없음).
  - `foreman.py`: `cmd_next`(`next <작업자> [--text 글 | --file 경로 | --remove 번호] [--go]`) 추가. 글·옵션 없으면 조회, 있으면 미리보기만, `--go` 일 때만 `POST /api/action` 후 `/api/state` 다시 읽어 확인(안 들어갔으면 까닭 출력). 넣은 글은 매니저가 나중에 저절로 보내므로 승인된 글만 `--go` 라는 주의를 도움말·`references/commands.md` 에 적음.
  - `confirm_check.py`: 195 항목 추가(`since: 2026-12-23`).
- **시험**: `test_dashboard.py` · `test_line_up_command.py` · `test_line_up_send.py` · `test_foreman.py` (대역 시험).
- **작업자**: 코덱스 yi2131(앞부분만 하고 멈춤) → 안티그래비티 262a172(마무리) · **총괄 검토에서 고친 것**: 카드에 넣을 차례가 다른 함수에 들어가 있던 것, 넣고도 보내는 타이머를 안 켜던 것, 같은 일이 이미 있는데 '넣음 확인'이라 하던 것, 4000자 넘는 글이 말없이 잘리던 것.
- **확인 신호**: `확인 신호 — 명령으로 다음 차례 넣음: .+ (ISSUE-195)` — 실제로 넣어진 뒤에만 기록.
- → 노하우: 없음

### ISSUE-182: 작업표시줄 그룹 묶기가 이 PC 에서만 안 됨 — 설정이 PC마다였음 (2026-12-22, 선생님 "작업표시줄에 아이콘 모아보기가 이pc에서는 안되네")
- **상태**: ✅ 선생님 확인(12-22 "묶인다") — 이 PC 로그 14:00 `작업표시줄 묶음: 그룹 4 · Chrome 6 · 기타 3 · mode same` 부터 나옴
- **본 것**: 이 PC `automation.log` 에 `작업표시줄 묶음`(148 확인 신호) 줄이 한 번도 없음. 설정 `작업표시줄에서 그룹별로 묶기` 는 `QSettings("MySkills","ChromeProfilesTaskbarGroups")`(레지스트리, PC마다)이고 기본 끔 — 이 PC 레지스트리엔 그 키가 아예 없음. 다른 PC 에서만 켜 둔 것. 코드 잘못이 아니라 저장 위치 문제(126 에서 '이 PC 설정'으로 정했던 것).
- **고친 것**: 켬/끔·Edge 묶음 방식을 공유 `config.json` 의 `taskbar_group`·`taskbar_edge_mode` 로. 옛 레지스트리 값이 '켬'이면 처음 켤 때 공유 설정으로 옮김(끔·없음은 옮기지 않아 다른 PC 의 '켬'을 덮지 않음). 다른 PC 가 바꾸면 `apply_widget_settings` 로 체크·선택 상자가 따라가 즉시 묶기·되돌리기. `SETTING_KEYS` 에 넣어 바뀜이 `설정 바뀜` 로그에 남음. 레지스트리에도 계속 적어 옛 판 매니저와 어긋나지 않게.
- **이 PC 조치**: 이 PC 레지스트리 `enabled` 를 켬으로 — 새 판 매니저가 켜지면 공유 설정으로 옮겨 두 PC 가 함께 따름.
- **시험**: `test_issue182_taskbar_shared.py` 3개(공유 값 따르기·다른 PC 변경 받아들이기, 옛 '켬' 옮기기·화면 변경 저장, 아무 기록 없으면 끔이고 파일에 안 씀) + 기존 `test_taskbar_grouping_edge_modes_other_skips_and_restore`.
- **선생님 확인**: 매니저가 다시 켜진 뒤(자동) 작업표시줄에서 같은 그룹 Chrome 창이 그룹 아이콘 단추 하나로 묶이는지.
- → 노하우: KNOWHOW.md §5 — 작업표시줄 묶기 설정은 공유 config(`taskbar_group`)

### ISSUE-181: 12-22 오전 신고 3건 + '단축키 등 편의성이 안 됐다' — 안티그래비티 날짜 덮어쓰기·띠 순서·매니저 앞으로 키가 조용히 죽음·164 (2026-12-22, 선생님 "단축키등 편의성 부분이 이전에 해결이 안된것 같고 새로운 문제들 생겼다" · 신고 09:48:50 "홈페이지 그룹 내에서 먼저할 것을 내가 볼수 있게 아래위로 옮겨지면 세로줄에서" · 09:51:54 (메모 없음, 187 창) · 10:07:35 "안티그래비티 사용기록을 잘못갱신함, 덜쓴거라서 들어갔는데 날짜를 바꿈.")
- **상태**: 🟡 고침·시험 — 매니저 다시 켠 뒤 실제 확인 남음
- **본 것**:
  - ① 10:07 안티그래비티: 169 는 util-ai-delegate 가 읽은 `quota_left` 가 **59% 남음 · 12-26 06:10 다시 참** 인데 공유 설정 `quota_pauses.antigravity` 에 `2026-12-29T10:06`(⏸ 다 씀). 크롬에서 `antigravity.google/auth-success` 를 보면 '로그인 = 다 씀 시작'으로 보고 지금부터 7일을 적는 옛 짐작(12-12) — `delegate_tracked_agy_emails()` 에 169 가 없어(상태 `login`) 걸러지지 않았음.
  - ② 09:48 띠 순서: 그때 매니저(pid 7484, 코드 246cd6e0)에 이미 끌어 놓기(173)가 있었는데 log `띠 끌어 놓기` 0번 — 기능을 몰랐음. 띠 줄엔 오른쪽 클릭 메뉴도 없어 찾을 길이 없었음.
  - ③ 09:51 (메모 없음): 187 창 '일시 중지됨: 무료 사용량은 오후 1:00 이후 …' — log `소진 기록 187 … 13:00 풀림` 이 09:51:51, 신고 3초 전. 띠(3초 갱신)가 바뀌기 전 캡처라 ⏸ 가 안 보였던 것. 따로 고칠 것 없음.
  - ④ 단축키: 다른 프로세스에서 같은 조합을 잡아 보니 `RegisterHotKey` 20개는 모두 매니저가 쥐고 있음. 남은 건 `app_switch`(저수준 훅) — `confirm_check` 144 신호 **0번**. 오늘 'UI 멈춤' 108번, **1초 넘은 것 8번·최대 6.4초**. 저수준 훅은 건 스레드가 LowLevelHooksTimeout(약 1초) 안에 답 못 하면 Windows 가 알리지 않고 뗌 → 화면 스레드에 걸어 둔 훅이 첫 긴 멈춤에 죽었을 것. 164(일시 중지 닫기 단축키·도구 메뉴 단축키)는 손 안 댄 채였음.
  - ⑤ 10:08:56 `권한 요청 — 문구 못 읽음 (ISSUE-157)` 은 쿠키 띠('모든 쿠키 허용')였음 — 누르지 않은 건 맞는데 오류로 세어 157 판정을 흐림.
- **고친 것**:
  - ① `agy_login_pause_target(cur, left, now)` — 다 씀 표시가 살아 있으면 그대로, `quota_left` 의 다시 차는 날이 앞이면 남은 0% 일 때만 그 날로·남아 있으면 안 바꿈, 기록 없을 때만 7일 짐작. 적었으면 log `안티그래비티 로그인 감지 (ISSUE-181)`, 안 바꿨으면 같은 제목 '날짜 안 바꿈'(계정마다 한 번)·확인 신호 181.
  - ② 띠 줄 오른쪽 클릭 `▲ 위로·▼ 아래로·⤒ 맨 위로·⤓ 맨 아래로`(같은 그룹 안, 끝이면 흐림) + '줄을 끌어서 놓아도 옮겨집니다' — `SideBar.card_move_targets`·`_show_card_menu`, 기존 `move_profile_order` 길(173). 메뉴가 떠 있는 동안 3초 갱신이 줄을 다시 그려도 되게 키·대상을 메뉴 열 때 정함.
  - ④ 훅을 전용 스레드로(`_KeyboardHookThread`: 그 스레드에서 `SetWindowsHookExW`·`GetMessageW` 돌림, 끝낼 땐 `PostThreadMessageW(WM_QUIT)` → 그 스레드가 뗌) · 눌림은 `_HookBridge.fired` 신호로 화면 스레드에 · 떼인 것을 알 길이 없어 **2분마다 다시 걸기**(`HOOK_REFRESH_MS`). 164 는 아래 164 항목.
  - ⑤ '허용' 단추가 쿠키 단추뿐이면 진단 줄을 안 남김(157 덧).
  - `confirm_check.py`: 164·181 추가, 144 bad 에 '키 훅을 다시 걸지 못함'.
- **시험**: 새 `test_issue181_hotkeys.py` 9개(날짜 규칙 6경우·단축키 꼴/겹침·Alt 안내·단축키로 닫기(없으면 안내만)·작업 탭 단추·단축키 창 저장/거절·도구 메뉴 항목·훅이 다른 스레드에서 걸리고 그 스레드가 뗌·매니저 신호/2분 다시 걸기·띠 메뉴 대상/흐림/메뉴 중 갱신).
- **선생님 확인(한 번에)**: 매니저 다시 켜기 → ① 169 안티그래비티 칸 Alt+클릭으로 ⏸ 지우기(이미 잘못 적힌 값은 남아 있음) ② 띠 줄 오른쪽 클릭 '위로' ③ 한자+오른쪽 Shift+~ ④ `Ctrl+Alt+W` ⑤ 🛠 도구 → ⌨ 단축키 보기·바꾸기. 기록으로는 `python confirm_check.py --issue 144`·`164`·`173`.
- **20초마다 화면 굳음(같은 날 이어서, 선생님 "이거 참 큰문제네")**: 오늘 log — `scan_done` 20초마다 중앙 819ms·최대 6.4초(나머지 단계는 대개 0.1초 안). `on_texts` 에 단계별 시간(`_lap`)을 넣어 실제 매니저에서 5번 잼 → **'소진 문구' 780~900ms** · 답 갱신 110~370 · 이력 10~180. 범인은 `find_pause_line(text, hwnd)` 의 팝업 대체 탐색 `dialog_pause_text`(창마다 `FindFirst(Descendants, WindowControl)` UIA) — 따로 재 보니 Claude 창 9개에 **1076ms**(창당 25~478ms), 결과는 9개 모두 '없음'. 페이지 글 읽기는 229ms. → 소진 문구 찾기를 뒤 스레드(`TextScanner`, Claude 창만 팝업까지)로 옮기고 결과 `pause_line` 을 넘김, 화면 스레드는 그 값만 씀(손으로 읽기 `check_pending_windows` 는 옛 길). 시험 `test_on_texts_uses_scanner_pause_line_without_ui_search`. 확인: log `scan_done 단계` 가 거의 안 남거나 '소진 문구'가 안 보이면 성공.
- **고친 뒤 3분(10:48~)**: '소진 문구' 사라짐, `scan_done` 115~370ms(앞 0.8~1.3초). 한 번 3791ms(답 갱신 3157·이력 630). '답 갱신' 안 `remember_claude` 가 창마다 20초마다 **주소창 UIA `page_url(hwnd)`** 를 화면 스레드에서 다시 읽음(뒤 스레드가 이미 `result["url"]` 로 읽은 값) → 20초 읽기 처리 중엔 `_scan_urls_now[hwnd]` 를 쓰게 함(이동 직후에 부르는 다른 두 곳은 새 주소가 필요해 옛 길). 시험 `test_remember_claude_uses_scanned_url_without_uia`.
- **둘째 고침 뒤 5분(10:56~)**: '답 갱신' 110~170 → **1ms**. 남은 튐: '이력' 759ms(`note_history` 가 대화 목록이 바뀔 때마다 174KB 설정 `save()` — 한 처리에 창마다 여러 번) · 3495ms 한 번(11:07:24~26 '오래 답하는 중 → 앞으로 가져와 다시 읽기' 3개 겹침 — 창마다 15분에 한 번 일부러 하는 깨우기, 둠). → `on_texts` 동안 `save()` 를 모아(`_defer_save`·`_save_pending`) 끝에서 한 번만, 오래 걸리면 log `scan_done 단계 — 모아 저장 Nms`. 시험 `test_on_texts_coalesces_saves_into_one`.
- **셋째 고침 뒤 5분(11:26~)**: 느린 `scan_done` 7번·최대 **253ms**(앞: 20초마다 중앙 819ms·최대 6.4초). 남은 것은 '이력' 120~170ms(대화 목록 비교·`write_work_chats` 30초 묶음 쓰기)와 2분쯤마다 '모아 저장' ~300ms.
- **남은 것**: ① 설정 저장(~300ms)·`write_work_chats` 를 뒤 스레드로 — 저장 담당·OneDrive 충돌 규칙(066·153)을 지켜야 해 따로. ② 깨우기(`check_stalled_wake`)가 겹칠 때 수 초 — 드묾.
- → 노하우: KNOWHOW §5 단축키 줄(훅 전용 스레드·단축키 창), §2 일시 중지 줄, §5 트리 열 줄(안티그래비티 칸)

### ISSUE-180: 12-22 아침 신고 3건 — 이어서 중 빨간 점·시각 없는 소진 안내 못 잡음·앞 창 권한 허용 미룸 (2026-12-22, 신고 08:04:38 "182 소진된것 다시 눌렀는데 빨간색 표시 뜸" · 08:05:41 "창수 계정 소진되었는데 모름" · 08:06:36 "182 항상 허용 못누름")
- **상태**: 🟡 고침 — 실제 확인 남음
- **앞 고침**: `fix_context.py util-chrome-profiles SPENT_ROLE find_pause_line "쓰는 중이라 미룸" _resume_typing_queue` — 179(방금 합침, 새 코드 첫 실행이 이 신고), 157(ok 6 / bad 70, 마지막 실패가 이 08:06:36 '쓰는 중이라 미룸'), 081(빨간 점).
- **본 것**: ① 08:03:47 '소진된 것 모두 이어서'(179 새 코드) — 187 은 `열림 0초 · 읽힘 22초 · 누름/입력 23초 → 단추 누름`, 182 는 `읽힘 1초 · 누름/입력 155초 → 보냄 확인`. 182 는 단추 없어 입력 줄에 섰는데 선생님이 신고를 쓰는 동안 `TYPING_IDLE`(3초) 로 계속 미룸 — 그동안 이름 칸 빨간 점(SPENT_ROLE, '풀렸는데 아직 안 이어 감')이 남아 오류처럼 보임. ② 창수 창 `front.png`: '무료 사용량이 소진되어 일시 중지되었습니다. 계속하면 Claude가 멈춘 지점부터 이어서 진행합니다. [계속]' — automation.log 에 한 번도 없던 새 꼴. `find_pause_line`·`usage_pause.record` 가 풀림 시각을 요구해 지나침, 트리는 작업 대화(ISSUE-131) 기준 '질문으로 끝남'. ③ 182 `front.png`: 'Claude가 Google Docs에서 Update document content을(를) 사용하려고 합니다' — 문구는 읽음(`권한 요청 — 쓰는 중이라 미룸`), 그 창이 앞 창 + 30초 안 입력이라 미룸. 그 창은 매니저가 '다음'을 입력하려고 앞으로 가져온 창(08:06:22) — 스스로 막음.
- **결정**: 선생님 "1분 동안은 바로 입력하게 하고 세 건 다 고쳐".
- **고친 것**: ① `RESUME_FORCE_SEC=60` — `_start_resume_session` 때 `_resume_force_until`, `_resume_user_blocks()` 가 그 안이면 입력 중이어도 깨우기(`wake_and_continue`)·입력 줄(`_process_resume_typing_queue`)을 안 미룸. `is_resuming(key)` 면 SPENT_ROLE 을 `"resuming"` → 노란 점 + 툴팁 '⏳ 이어서 중'. ② `usage_pause.NO_TIME_SPENT`·`is_no_time_spent`(200자 안, 따옴표·백틱 있는 인용 제외) — `find_pause_line` 이 받아들이고 `record` 가 지금 시각 + `no_time` 으로 적어 바로 '풀림' → 소진 목록·모두 이어서. 알림은 '풀림 시각 안 나옴'. ③ `try_allow` — 앞 창이면 바로 누름(UIA Invoke 라 포커스·키 안 뺏음), 뒤 창만 3초 안 입력이면 미룸.
- **시험**: `test_continue_buttons.py::test_resume_force_minute_and_resuming_mark`, `test_usage_pause.py::test_no_time_spent_banner_recorded_as_lifted_now`, `test_permission_issue157.py::test_permission_foreground_window_not_deferred_by_recent_input`. 전체 497 passed / 6 failed(기존 4 + 다시 돌리면 통과하는 2).
- **확인 신호**: ① `소진 이어서 — <창>: … 누름/입력 N초`(N 이 사람이 PC 를 써도 1분 안) ② `소진 기록` 에 '소진되어 일시 중지' 계정 ③ `권한 요청 자동 허용` 이 '쓰는 중이라 미룸' 뒤 20초 안.
- **남은 것**: 권한 문구 '…Google Docs에서' 의 커넥터를 'Docs' 로만 읽음(`_PERM_KO` 가 한 낱말) — '모두 허용'에선 상관없고 '범위대로'로 바꾸면 고칠 것.
- → 노하우: KNOWHOW §2 소진 안 보임 줄·이어서 실패 줄·권한 요청 줄 (→ 180)

### ISSUE-179: '소진된 것 모두 이어서' 빠르고 확실하게 — 한꺼번에 열기·1초 확인·못 읽는 창 바로 깨우기 (2026-12-22, 선생님 "제일 긴요한게 소진된것 모두 이어서가 잘 작동하게 하는 것" · "현재도 대기시간이 체감시간 10초인데 이러면 못쓴다. 내가 누르고 말지.")
- **상태**: 🟡 구현 — 실제 창에서 확인 신호 기다림
- **본 것**: ① `automation.log` 12-20 17:09 · 22:10 · 12-21 06:46 거의 전 창이 `소진으로 연 창 이어서 못 함 (ISSUE-156) — 기한 지남`. ② `state/*.jsonl` 에서 새로 연 창이 `kind: unread` 로 7~14분 머무는데(`front: true` 포함) `_resume_chain_next` 는 창마다 90초만 기다리고 다음으로. ③ `wake_and_continue` 가 12-20 04:12 이후 한 번도 안 돎(`st.get("chat_url") and not reply.get("status") and key not in pending_woken` 조건 + `when_idle` 지연). ④ `check_pending_continue` 가 20초 스캔에서만 불려 최대 20초 늦게 누름. ⑤ `wake_and_continue` 안 `time.sleep(0.5) × 16` 이 UI 스레드를 최대 8초 막음. ⑥ 한 창씩 차례 사슬이 단추 누르기까지 묶어 느려짐.
- **고친 것**: ① `resume_accounts` 차례 사슬(`resume_chain`)을 없애고 `pc_limits` 안에서 한꺼번에 열며(넘치면 한 창이 끝날 때마다 `_resume_open_next`), 창마다 기한을 **창이 뜬 뒤부터 3분**(`_resume_opened_at` + `RESUME_WINDOW_TIMEOUT=180`)으로 둠. ② `resume_timer`(1초, 할 일 없으면 자동 중지)에서 `BackgroundCall` 스레드로 대화 주소·`read_messages` 를 바로 읽어 준비되면 즉시 `check_pending_continue(hwnd, now=True)`. ③ 못 읽는 창은 주소 유무와 관계없이 창이 뜬 뒤 2초부터 **5초 간격으로 기한까지** 깨워 읽음(`TYPING_IDLE` 3초 안 입력 중이면 건너뜀, 깨운 뒤 `keep_foreground`). `wake_and_continue` 의 8초 `time.sleep` 루프를 `QTimer` 0.5초 폴링(최대 16회) 비차단으로 바꿈. ④ 단추 누르기(UIA Invoke, ISSUE-167 규칙)는 바로 실행하고 단추가 없어 입력이 필요한 창만 `_resume_typing_queue` 에 한 번에 하나씩 세움(`run_group_mode`→`confirm_sent` 뒤 다음 창). 답 시작 확인은 `_resume_reply_watch` 로 1초 타이머에서 비차단 처리(`_wait_for_resume_reply` 제거). ⑤ `RENDER_FLAGS` 에 `--force-renderer-accessibility` 추가, `_has_render_flags` 가 기존 `CalculateNativeWinOcclusion` 과 새 옵션을 모두 인정. ⑥ 창마다 `소진 이어서 — <이름>: 열림 N초 · 읽힘 N초 · 누름/입력 N초 → 결과 (ISSUE-179)`, 끝날 때 `소진 이어서 끝 — 성공 a · 이어 갈 것 없음 b · 못 함 c · 전체 N초 (ISSUE-179)`, 성공마다 `confirm_signal(179, "소진 이어서 한 창 N초", cooldown=0)`. `confirm_check.py` 179 추가(ok 는 성공 줄만, bad 는 `기한 지남`·`실패`·`못 함`), 156 bad 에 `기한 지남` 추가. ⑦ 검토 중 보완: `_has_render_flags` 의 `--force-renderer-accessibility` 판정 누락 수정, `_resume_open_next` 의 `record=None` 항목 정리, `_run_resume_typing` 의 `답하는 중` 결과 오분류(`실패`→`이어 갈 것 없음`) 수정.
- **시험**: `test_continue_buttons.py`·`test_one_by_one.py`·`test_confirm_check.py`·`test_permission_issue157.py`·`test_chrome_profiles_ui.py`(집중 필터) 30 passed(세 창 한꺼번에 열기·`pc_limits` 2 제한·준비 순서 단추·입력 하나씩·답 시작 비차단·2초 뒤 깨우기/5초 재시도/입력 중 건너뜀·창 뜬 뒤 3분 기한·1초 타이머 자동 중지·시간 기록 줄·`confirm_check` 179/156 ok/bad·`RENDER_FLAGS`). `git diff` 에 새 `time.sleep`·`???` 0건.
- **확인 신호**: `확인 신호 — 소진 이어서 한 창 N초 · <창 이름> (ISSUE-179)`(같은 초에 여러 창이 끝나도 안 묻히게 창 이름 붙임 — 총괄) · `소진 이어서 — <이름>: ... → 단추 누름|보냄 확인 (ISSUE-179)`
- **총괄 검토**(12-22, Antigravity 262a187 작업): 새 `time.sleep` 0, 전체 시험 486 passed / 4 failed(기존 chatgpt_web 3·mark_done_menu 1). 입력 자체(`run_group_mode`)는 아직 UI 스레드 — 한 창씩이라 짧지만 멈춤 신고가 오면 여기부터. `fix_context.py util-chrome-profiles resume_tick` 로 버티는지 본다.
- → 노하우: KNOWHOW §2 이어서 실패 줄(→ 179)

### ISSUE-171: 권한 요청 자동 허용이 '문구 못 읽음'으로 60번 실패 — 새 꼴 'Claude가 ‘ gitlab ’의 List commits 도구를 사용하려고' (2026-12-22, 신고 12-20 12:21:24 "작업 맡긴후 다른 창을 보고 있을 때 권한 요청이 오면 … 모두 허용 상태이지만 허용을 못누른다")
- **상태**: 🟡 고침 — 실제로 눌린 줄 확인 남음
- **본 것**: automation.log `권한 요청 — 문구 못 읽음 (ISSUE-157)` 60번(자동 허용 122번). 읽은 글 `Claude가 ‘ gitlab ’의  List commits, 설명  도구를 사용하려고 합니다 항상 허용하도록 선택하신 이후 이 도구가 변경되어 다시 승인이 필요합니다.` — 커넥터가 둥근 따옴표 안, '에서' 대신 '의', '을(를)' 대신 '도구를'. 옛 `_PERM_KO` 만 알아 못 읽음. 다른 창을 보는 것과는 관계없음.
- **고침**: `_PERM_KO2` 를 먼저 찾음(`permission_prompt`). 로그의 60줄을 다시 읽히면 51줄이 (커넥터, 도구)로 읽힘, 남은 9줄은 쿠키 띠·설정 화면(누르면 안 되는 것)이라 그대로.
- **시험**: `test_permission_prompt_parsed_and_choice_follows_teacher_scope` 에 새 꼴 두 줄.
- **확인 신호**: `권한 요청 자동 허용` 아래 `gitlab · List commits → 항상 허용` 같은 줄(새 꼴 창에서).
- → 노하우: `KNOWHOW.md` §2 권한 요청 줄에 '새 꼴' 덧붙임

### ISSUE-172: 끝난 일을 '내 답 필요'로 — '이상한 곳이 있으면 알려 주세요'·'이제 뭘 할까요?' 를 질문으로 봄 (2026-12-22, 신고 12-20 18:20:38 "홈페이지 t145 끝남 작업미리보기에 답변필요라고 … 질문은 없고 완료인데" · 20:05:04 "다음할일 묻는 거에도 질문으로 생각하고 답변을 안하면 덜했다고 생각하는게 문제" · 20:00:50·20:03:32 옵시디언 T20)
- **상태**: 🟡 고침 — 작업 탭에서 실제로 끝남으로 가는지 확인 남음
- **본 것**: T145 답 끝 `운영 주소에서 이상한 곳이 있으면 알려 주세요.` 가 `_ASKS` 의 `알려 주세요` 에 걸림, 앞쪽 `승인 창이 뜨면 허용해 주세요` 도 낱말 `승인` 에 걸림. T50~62 답의 `이제 뭘 할까요?` 도 질문. T20 은 184 답 `T20으로 새로 할 일은 남아 있지 않습니다` 가 끝맺음 표지에 없었음. '완료로 적기'는 이미 `완료(선생님 확인 12-20 19:58)` 라 건너뛰었는데(automation.log) 화면에 알림이 없어 '변화 없음'으로 보임 → 175.
- **고침**: `_drop_soft_asks` — 조건 붙은 인사말(`_COURTESY_RE`: '…있으면/필요하면/궁금하면 … 알려/말씀해 주세요')과 다음 일 묻기(`_NEXT_TASK_RE`: '이제 뭘 할까요'·'더 시키실 일 있으면')를 빼고 질문을 찾음, `extract_ask_sentence` 도 그 문장은 안 고름 · `reply_finish_state` 는 다음 일 묻기를 `끝남 — 다음 일 물음` 으로 · `승인` 은 '승인해 주·승인 부탁·승인하시겠·승인 여부'만 · 끝맺음 표지 `남은 할 일 없음`·`합쳐졌`.
- **시험**: `test_reply_finish_state_examples` 에 T145·다음 일·T20·진짜 질문 두 개.
- **T20·T88(12-22 고침)**: state 기록 20:02:20 184 `chat_title: "T20 · T88"` — 새 질문의 답이 두 번호를 말해 `work_display_title` 이 둘 다 붙임. 작업표에서 끝난 번호는 다른 번호가 함께 있으면 뺌(`Manager.done_work_keys`, task_boards_ver 로 캐시). 시험 `test_reply_finish_state_examples` 끝 세 줄. 전체 483 passed / 원래 실패 4.
- → 노하우: 없음

### ISSUE-173: 오른쪽 띠에서 끌어다 놓아 작업자(프로필) 줄 순서 바꾸기 (2026-12-22, 신고 12-20 12:18:04 "세로줄 기능 추가 드래그엔 드랍으로 작업자 위치를 아래위로 변경가능하게")
- **상태**: 🟡 합침 — 실제 띠에서 끌어 보기 남음(확인 신호 `띠 끌어 놓기:`)
- **작업자**: Antigravity(262a183, 처음 판 뒤 총괄이 멈췄다가 `git diff` 이어 맡김) · **총괄 검토(12-22)**: 클릭이 '누를 때'→'뗄 때'로 바뀜(끌기와 구분, 괜찮음), `work_label` 키 인자 맞음, 전체 시험 478 passed / 원래 실패 4.
- **고친 것**: `chrome_profiles.py` `move_group_order` 바로 아래에 `move_profile_order(key, target_key, where)` 추가(같은 그룹 안·다른 그룹 이동 모두 기존 `after_drop()` 저장 길과 트리·미리보기·현황판·띠 갱신을 한 번에 탐, `automation_log` 에 `띠 끌어 놓기 — <이름> → <대상> 앞|뒤 (ISSUE-173)` 기록, 트리 순서가 실제로 바뀌었을 때만 `confirm_signal(173, "띠 끌어 놓기: <이름> 자리 바뀜")`). `side_bar.py` `CardRow`·`SideBar` 에 `QApplication.startDragDistance()` 이상 끌기 시 드래그 시작·드롭 위치 가는 선(`_drop_line`) 표시·놓을 때 `move_profile_order` 호출(짧은 클릭은 기존 창 앞으로 유지), 끄는 동안 `refresh()` 미루기·끝나면 한 번 실행 + 스크롤 유지(`singleShot(0)`+세대 번호, `refresh()` 에서 `rows.activate()` 전 새 줄 `show()` 로 끌어 놓기 직후 `maximum()=0` 되돌림 방지), 다른 그룹 줄 위에 놓으면 해당 그룹으로 이동(`move_profiles_to_group` 이 있으나 한 번만 저장하려고 `move_profile_order` 에서 `dst_parent` 이동 + `after_drop()` 호출).
- **시험**: `test_side_bar.py`(`test_sidebar_card_drag_reorders_and_short_click_activates`, `test_sidebar_card_drag_defers_refresh_until_drop`) + `test_chrome_profiles_ui.py`(`test_move_profile_order_updates_tree_order_config_and_logs`) 통과.
- **12-22 09:48 신고 '아래위로 옮겨지면'(ISSUE-181)**: 기능은 있었는데 몰라서 안 씀(끌어 놓기 log 0번) → 띠 줄 오른쪽 클릭 위로·아래로·맨 위로·맨 아래로 + '끌어서 놓아도 옮겨집니다' 안내.
- → 노하우: (총괄이 검토 뒤)

### ISSUE-174: 아래쪽 설정 줄을 마우스 휠로 왼쪽·오른쪽 (2026-12-22, 신고 12-20 14:17:18 "아래쪽 메뉴도 스크롤로 왼쪽 오른쪽으로 왔다갔다 기능 추가 아래쪽 설정 많은 곳도")
- **상태**: 🟡 합침 — 실제로 휠 굴려 보기·신고 단축키로 front.png 확인 남음
- **작업자**: Antigravity(262a183, 이어 맡김) · **총괄 검토(12-22)**: WheelGuard 가 막은 휠을 `_HScrollArea._scroll_wheel` 로 넘김·초점 있는 선택 상자는 값 바뀜 그대로, 신고는 입력 창 전에 앞 창·전체 화면 캡처, `notify(popup_seconds=)` 맞음. 전체 479 passed / 원래 실패 4 + 흔들림 1(`test_code_update_restarts_itself_when_stable_and_idle`, 따로 돌리면 통과).
- **고친 것**: `chrome_profiles.py` `_HScrollArea`(`_scroll_wheel`·`wheelEvent`·`_watch_tree`·`eventFilter`)에서 세로·가로·Shift+휠을 가로 스크롤로 바꾸고(가로 스크롤이 필요 없을 만큼 넓으면 부모로 넘김), `WheelGuard.eventFilter` 가 `_HScrollArea` 안에서 막은 휠을 가로 스크롤로 넘기게 해 `guard_wheel` 설치 순서와 무관하게 안쪽 선택 상자·숫자 칸 값이 바뀌지 않고 줄이 움직이게 함.
- **시험**: `test_hscroll_wheel.py` 3 passed(세로·가로·Shift+휠 가로 이동, `guard_wheel` 전후 순서 모두 콤보·스핀 값 유지+줄 이동, 넓을 때 실제 `windowHandle` 휠 경로로 부모 전파 및 콤보 값 유지).
- → 노하우: (총괄이 검토 뒤)

### ISSUE-175: 문제 신고 캡처에 지금 보던 창도 · '완료로 적기'가 건너뛰면 화면에 까닭 (2026-12-22, 신고 12-20 12:21:24 "신고할 때 캡쳐를 다른 창을 보고 있으면서 하면 그쪽창이 캡쳐되고 … 크롬프로필과 현재 보고 있는 창을 동시에" · 20:01:51 "t20 완료로 적기 눌렀는데 별변화는 없음")
- **상태**: 🟡 합침 — 실제로 휠 굴려 보기·신고 단축키로 front.png 확인 남음
- **작업자**: Antigravity(262a183, 이어 맡김) · **총괄 검토(12-22)**: WheelGuard 가 막은 휠을 `_HScrollArea._scroll_wheel` 로 넘김·초점 있는 선택 상자는 값 바뀜 그대로, 신고는 입력 창 전에 앞 창·전체 화면 캡처, `notify(popup_seconds=)` 맞음. 전체 479 passed / 원래 실패 4 + 흔들림 1(`test_code_update_restarts_itself_when_stable_and_idle`, 따로 돌리면 통과).
- **고친 것**: `chrome_profiles.py` ① `on_hotkey` 에서 `sync_windows` 전에 `make_problem_report` 로 바로 들어가고, `QInputDialog` 전에 `_capture_foreground_window`(`window_slots.foreground_window`·`window_slots.DWMWA_EXTENDED_FRAME_BOUNDS`·`capture_bits` 재사용, DWM 테두리 잘라냄)와 `_capture_all_screens` 를 실행해 매니저가 아닌 앞 창은 `front.png`·`README.txt` `앞 창: <제목> (front.png)` 로 저장하고 `front.png` 가 있을 때만 `confirm_signal(175, "신고 앞 창 캡처: <제목 앞 20자>")` 기록(최소화·화면 밖·캡처 실패면 `README.txt` 에 까닭). ② `_on_task_done_finished`·`_on_single_task_board` 에서 상태 표시줄·`notify` 에 바꿈(`✔ T20 완료로 적음`)·건너뜀(`T20 은 이미 완료 — 바꿀 것 없음`)·실패(`실패 — <까닭>`) 한 줄 표시, `automation_log("완료로 적기 (ISSUE-175)", …)`, 캐시·스크롤 유예 해제 후 `read_task_board`·`refresh_task_tabs` 즉시 갱신.
- **시험**: `test_problem_report.py` 8 passed(신규: 앞 창 캡처 순서·DWM 크롭·README·확인 신호 175·매니저/최소화/화면밖 건너뜀, 완료로 적기 건너뜀·바꿈·실패 상태 표시줄·알림·갱신·`task_boards_ver` 증가).
- → 노하우: (총괄이 검토 뒤)

### ISSUE-169: 투자 그룹 커넥터 자동 연결 — GitLab(구글 로그인)·Google Drive·Google Docs + 커넥터 권한 '항상 허용' (2026-12-20, 선생님 "크롬프로필 자동화 중 프로젝트 투자 그룹에 넣는 버전 해보고 싶다. 182 가지고 우선 녹화해보고 만들어보게")
- **상태**: 🟡 코드·대역 시험·182 실화면 읽기 확인 — 다음 미분류 계정으로 `setup <번호> --group 투자` 한 번에 실제 확인 남음(.env 투자 계정 필요)
- **한 것**: 182(Profile 35)를 `setup 182 --group 투자 --steps login,settings,project,group` → login·settings ⏭ · project ✔('투자' 프로젝트, 지침 첫 줄 `[claude-web-182]` 실화면 확인) · group ✔. 커넥터는 선생님이 손으로 하고 `screen_record.py` 로 기록(data_dir `util-chrome-profiles/recordings/182_invest_connect.jsonl`, 저장소 밖).
- **본 것(기록)**:
  - GitLab: 상세 [추가] → `gitlab 설정 완료하기` 창 [추가…] → `커스텀 커넥터 추가 2단계 중 1단계` [계속] → `… 2단계 중 2단계` [추가](창 안에 `추가 옵션`·`추가 헤더 추가`도) → `설정 완료하기` [연결] → `연결 중…` → 팝업 `gitlab.com/users/sign_in`(처음 제목 `잠시만 기다리십시오…` 봇 확인, 쿠키 `모든 쿠키 허용`). **구글 이메일을 사용자 이름 칸에 넣으면 안 됨**(선생님 두 번 실패) → `구글 구글` 단추 → 구글 `다른 계정 사용`·이메일·비밀번호 → `gitlab.com/oauth/authorize` `[검증되지 않은 동적 애플리케이션] 승인 Claude`. 화면 속 이름은 소문자 `gitlab`.
  - Google Drive(GitLab 과 다른 구글 계정): 연결 전 상세에 `추가`·`Google Drive`·`연결`·`로그인 필요` → **[연결]** → `다른 계정 사용` → 2단계 인증(`이 기기에서 다시 요청하지 않음`) → `signin/oauth/v3/consent` [계속] ×2 → `Google Drive에 연결되었습니다.`
  - Google Docs(Drive 와 같은 계정): 목록 `Claude에 Google Docs 추가` → 계정 고르기에 있는 계정 → [계속] ×2.
  - 권한: 권한 화면 그룹 단추 `<값>, 읽기 전용 도구: 모든 도구에 대한 권한`·`<값>, 쓰기/삭제 도구: …` → 누르면 `차단됨·승인 필요·항상 허용·사용자 지정` 메뉴(같은 GroupControl 부모 — 182 실화면). 도구 한 줄에도 라디오 3개가 있어 섞임. 182 지금: gitlab·Drive 읽기·쓰기 항상 허용, Docs 읽기 항상 허용·쓰기 승인 필요.
- **고친 것(`new_profile.py`)**: `GROUP_CONNECTORS['투자']` 에 `Google Docs` · `PLUGIN_DETAIL_URLS` 에 GitLab·Drive·Docs 주소 · `CONNECTOR_LOGIN_ALIAS`(Docs → Drive 계정) — `.env` 키 `UTIL_CHROME_PROFILES__LOGIN_INVEST_GITLAB_EMAIL/_PASSWORD`, `UTIL_CHROME_PROFILES__LOGIN_INVEST_GOOGLEDRIVE_EMAIL/_PASSWORD`(Docs 는 `…_GOOGLEDOCS_*` → `…_GOOGLEDRIVE_*` → `…_INVEST_*` 순) · `Claude에 <이름> 추가` 를 추가 단추로, 연결 판정 대소문자 무시 · `_window_ctrls`·`connector_setup_action`·`finish_connector_setup`(설정 창 4단계, 창이 없는 커넥터는 지나감) · `gitlab_google_button`·`gitlab_authorize_button`(그 주소에서만)·`gitlab_bot_screen`(30초 기다린 뒤 👀) · `step_connect` 상세 화면에서 [연결] 먼저 · `set_connector_permissions`(읽기·쓰기 그룹을 `CONNECTOR_PERMISSION_TARGET='항상 허용'`, 다시 읽어 확인) + `pick_group_permission_radio`(사용자 지정과 같은 부모 → 새로 생긴 라디오) — 연결 확인된 커넥터마다 `step_connect` 끝에서 부름(GitHub 그룹도).
- **확인 신호**: `확인 신호 — 커넥터 연결·권한 항상 허용: <커넥터> (ISSUE-169)` (권한을 다시 읽어 둘 다 항상 허용일 때만 출력).
- **시험**: `test_new_profile.py` 37 passed(ISSUE-169 8개: GitLab 구글 단추·승인 단추 주소 한정·봇 화면·커스텀 창 안 [추가]/창 밖 무시·연결 판정 실패 화면·권한 라디오 섞임·Docs 계정 별칭·dry-run). 182 실화면 읽기: 세 커넥터 연결됨 판정 ✔, Docs 쓰기 메뉴 열어 `pick_group_permission_radio` 가 그룹 메뉴 '항상 허용' 고름(Esc 로 닫아 값 안 바꿈). 전체 477 passed / 2 failed(원래 있던 `test_task_done…mark_done_menu…` · `test_read_bg_claude_tab_peek_and_restore` 는 main 에서도 실패 — 사용자 입력 중 감지).
- **경위**: Codex 에 맡겼으나 첫 계정이 도중 사용량 100%로 일부만, 이어 맡긴 두 계정도 막힘 → 남은 것(설정 창 단계·권한 라디오·봇 대기·시험·기록)은 총괄이 직접.
- **남은 것**: 상세 주소가 다른 계정에서도 같은지 · GitLab 봇 확인 실제 이름 · Docs 상세 화면 버튼(지금은 목록 `Claude에 Google Docs 추가` 로 감) · Docs 쓰기 권한을 항상 허용으로 할지 선생님 확인.
- → 노하우: `docs/knowhow/ui-automation.md` §0-6·§2-4 표 · `docs/knowhow/delegation.md` §2
- **관련 파일**: `new_profile.py`, `test_new_profile.py`

### ISSUE-167: '계속'·'다시 시도' 단추가 화면에 있는데 못 누르고 '다음'을 입력함 — 단추가 마지막 메시지 상자 안에 있음 · 문구 변형 (2026-12-20, 선생님 "다음을 타이핑 하네 … 계속이나 다시시도 문구가 조금씩 다른데 잘 눌러줬으면 좋겠네" · "다시시도나 계속 누를 수 있는 것들이 많은데 170이든 172든")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것(10:5x 열린 Claude 창 32개를 UIA 로 읽기만, 9개는 안 그려져 못 읽음)**: '계속'(Profile15=172·21·23)·'다시 시도'(Profile18=173·20)가 있는데 모두 `_near_last_y_range` 범위 밖. 172: 마지막 메시지 `36개 메시지 중 36번째` y 855~1198 **안에** 안내 `무료 사용량이 소진되어 일시 중지되었습니다. 계속하면 Claude가 멈춘 지점부터 이어서 진행합니다.`(y 1067~1124)와 단추, 범위는 (1138, 1288) = 마지막 메시지 아래 60px~입력칸. 173: `사용량 제한으로 중지되었습니다. 지금 다시 시도할 수 있습니다.` 가 30·32번째 메시지 안에 둘(옛 것 하나). 창수(Profile1): 단추 이름 자체가 `재시도: 사용량 제한에 도달했습니다. 오전 10:40에 초기화됩니다.` — 정확히 같은 이름만 누르는 `AUTO_CLICK_DEFAULT` 로는 못 누름. 그냥 `재시도` 는 답마다 있는 다시 생성 단추(56개) — 누르면 안 됨.
- **그래서**: 10:45 171·165 는 단추 대신 '다음' 입력(ISSUE-156 대체 길)으로 이어짐 — 일은 되지만 선생님은 단추를 원함.
- **고친 것**: 마지막 메시지 그룹 위부터 입력칸 위까지 찾아 가장 아래 단추를 누르고, 정확한 이름 또는 이름 뒤 콜론 설명만 맞춘다. `재시도:` 설명 이름은 포함하고 답의 일반 `재시도`는 제외한다. 이름에 든 오전·오후 초기화 시각 전에는 누르지 않는다.
- **시험**: `test_continue_buttons.py` 대역 시험에서 172 위치·마지막 메시지만 선택·일반 재시도 제외·이름 변형·10:39/10:41·자정 넘김을 확인. `confirm_check.py` 167은 실제 누름 성공 줄만 확인 신호로 셈.
- **총괄 검토(12-20)**: ① '재시도:' 콜론 꼴이 어떤 이름 목록으로 불러도 맞아 같은 `auto_click_once` 를 쓰는 권한 '항상 허용' 누르기에 섞일 수 있었음 → 이어서 목록(`다시 시도` 포함)일 때만. ② 모든 단추를 꺼내 이름을 읽게 바뀌어 20초마다 창마다 느려질 수 있었음 → 정확한 이름은 UIA 이름 조건(예전 방식), 콜론 변형은 정확한 것이 없을 때 마지막 메시지 요소(`_last_article`) 안만 훑음. ③ 관계없이 지워진 권한 주석 두 줄 되살림. 시험 `test_issue167_colon_variant_only_for_continue_names`.
→ 노하우: KNOWHOW §2 '이어서 실패' 줄(고친 뒤)

### ISSUE-156: '소진된 것 모두 이어서'에서 '계속'·'다시 시도'를 못 누름 — 모든 창이 '누를 단추 없음' (2026-12-20, 문제 신고 19:40:40 "계속 다시시도를 못 누른다" · 04:12:55 "소진된것 모두 이어서가 잘안되는데 하나 열고 계속 누른 후에 계속 여는 것은 어떤가 그리고 어떤 안정화된 신호를 잘 받으면 하나씩 더여는 것은 어떤가")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것(신고 묶음 log.txt)**: 12-19 19:35:33 여섯 창(163~168)·12-20 04:10:41 여섯 창(172·173·166·169·은정·직장) 모두 `소진으로 연 창 단추 — 누를 단추 없음(그대로 둠)`, `② 계속 일괄 진행 — 실패 <번호> — 누를 단추 없음(입력 안 함)`. 성공 줄은 한 번도 없음. 여섯 창을 한꺼번에 열고 약 1.5분 안에 단추를 찾음(04:12:11~29).
- **의심**: ① claude.ai 단추 이름이 바뀜(ISSUE-053·125 의 이름 목록) ② 창이 다 그려지기 전에 찾음(한꺼번에 열어 창 동기화 0.5~1.7초씩 걸림).
- **선생님 안**: 한 창씩 열고 → '계속'을 누르고 → 안정 신호(답이 시작됨 등)를 받은 뒤 다음 창 열기. ISSUE-120 '하나씩 이어서'와 합칠 수 있음.
- **고친 것**: 소진 계정을 여러 개 이어서 열 때 결과 하나(단추 누름·답 시작 확인·이어 갈 것 없음·실패·90초 기한 지남) 뒤에 다음 창을 연다. 끊긴 대화는 이 순차 경로와 ISSUE-120 에서만 단추가 없으면 그룹 말을 보내고, 20초 안에 스트리밍 또는 답 메시지 증가를 확인한다. 단추 없음 조사 기록·질문/끝난 대화 문구·`confirm_check.py` 판정을 고쳤다. 설정 파일은 변경하지 않았다.
- **시험**: `test_chrome_profiles_ui.py::test_paused_close_remembers_state_and_resumes_interrupted test_one_by_one.py::test_one_by_one_sequence_close_skip_and_menu test_continue_buttons.py test_permission_issue157.py test_confirm_check.py` → 21 passed. 전체 `python -m pytest -q` → 460 passed, 4 failed. 실패는 ChatGPT 이미지 시험 3개(Pillow `PIL` 미설치)와 `test_task_done.py::test_manager_task_tree_mark_done_menu_multi_section_and_click`(작업 메뉴 기대 불일치, 이 수정 범위 밖). 실제 Chrome 창은 열지 않음.
- **총괄 검토(12-20)**: Codex 판의 `_wait_for_resume_reply` 가 UI 스레드에서 최대 20초 `time.sleep` — 매니저가 멈춤(ISSUE-152 와 같은 종류) → 기다리는 동안 `processEvents(ExcludeUserInputEvents)` 로 화면·타이머를 살림. 보낸 글 기록은 `run_group_mode` 와 같은 `group_prompts[그룹].continue` 라 맞음.
- **12-22 정리(신고 12-20 16:36:39 "이어하기 눌렀는데 계속 누를 때까지 7초는 넘게 걸린듯")**: log 16:34:37 '소진된 것 모두 이어서'(닫힌 창 4개) → 16:35:27 '② 계속 일괄 진행 — 성공 168 '계속' 누름'. 닫힌 창을 다시 여는 시간이 대부분이고 누르기는 성공 — 확인 신호는 나왔음. 빨라야 하면 창이 그려지자마자(`render_note`) 누르기를 앞당길 것.
→ 노하우: 없음(고친 뒤 KNOWHOW §2 '소진된 것 모두 이어서' 줄에 덧붙일 것)

### ISSUE-157: 권한 요청 자동 허용이 안 눌림 — GitHub·GitLab·Supabase (2026-12-20, 문제 신고 19:57:01 "권한요청 허용도 자동 허용이 안눌림 깃허브나 깃랩 슈파베이스 등에서 많이 요청하는데 스스로 누른적 없는 것 같음")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것**: 설정은 `권한 요청: 모두 허용`(13:20 신고 화면). 그런데 신고 앞 30분 log.txt(657KB)에 `권한` 이 든 줄이 하나도 없음 → 권한 창을 아예 못 알아봄. KNOWHOW §2 '아무 줄도 없으면 문구가 다름'에 해당(→ 092·093·106).
- **고친 것**: 쓰는 중 미룸·단추 없음·예외 이름·문구 미해석(끝 600자에 요청 낱말과 허용 단추가 함께 있음)을 `automation.log` 에 창·도구/대화별 10분 간격으로 남긴다. 허용 판단·누르기 규칙은 바꾸지 않았다. 기록은 스레드 안전한 잠금 append 를 쓴다. `confirm_check.py` 에 자동 허용 성공·진단 판정을 더했다.
- **시험**: `test_permission_issue157.py test_confirm_check.py` 포함 집중 대역 시험 통과(위 ISSUE-156 시험 21 passed). 전체 `python -m pytest -q` → 460 passed, 4 failed. 실패는 ChatGPT 이미지 시험 3개(Pillow `PIL` 미설치)와 `test_task_done.py::test_manager_task_tree_mark_done_menu_multi_section_and_click`(작업 메뉴 기대 불일치, 이 수정 범위 밖). 실제 Chrome 창은 열지 않음.
→ 노하우: 없음

### ISSUE-158: 대화 제목 자동 바꾸기가 너무 잦고, 선생님이 바꾼 이름도 바꿈 (2026-12-20, 문제 신고 19:56:08 "내가 바꾼 이름도 대화명을 바꾸는데 어떨 때는 필요한데 굳이 싶을 때도 대화명을 바꾸더라.. 대화명 바꾸기는 10초 놀고 있을 때 정말 알아보기 어려울 때 하면 어떤가 이것도 선택가능하게 하던가 내가 바꾼 대화명 안바꾸기도 안되는 것 같다")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것**: 12-20 04:12:20 `자동 제목 변경 — 성공 169 → ISSUE-011`. 작업 번호만 남는 짧은 제목이라 오히려 알아보기 어려움(→ 130).
- **원하는 것**: ① 선생님이 손으로 바꾼 제목은 절대 안 바꿈(지금 안 지켜짐 — 버그) ② 바꾸는 때는 창이 10초쯤 쉬고 있고 제목이 정말 알아보기 어려울 때만 ③ 자동 바꾸기 켜기·끄기 선택.
- **고친 것**: 자동 제목을 기억하고 이전 기본 이름이 아닌 제목이 손으로 바뀌면 대화를 수동 제목으로 저장해 보호한다. 설정을 끔·알아보기 어려울 때만(기본)·늘 맞춤으로 바꾸고, 기본 모드에서는 번호가 없는 기본 이름이나 6자 이하 제목만 번호를 붙이며 ✅는 건드리지 않는다. 늘 맞춤은 이전 번호만 교체하고 설명을 유지한다. 자동 변경은 10초 유휴 뒤 시도한다.
- **시험**: `test_chrome_profiles_ui.py` 대역 시험에서 수동 이름 보호·기본 이름 예외·매니저 자동 이름·hard/always/off·옛 `auto_task_title=False`·10초 유휴를 확인.
- **총괄 검토(12-20)**: 한 번 읽은 제목 변화로 manual 이 되어 탭을 옮길 때 늦은 창 제목·빈 제목·✅ 차이로 잘못 지킬 수 있었음 → 빈·기본 제목 무시, ✅·띄어쓰기 무시 비교, **같은 새 제목을 두 번 연달아 볼 때만** manual(그사이 자동 제목도 안 건드림). 창 제목을 못 읽으면(앞 탭이 Claude 아님) hard 모드가 지금 이름을 모르는 채 'T145' 로 바꾸던 것 → 못 읽으면 안 바꿈. `\uXXXX` 로 쓴 한글을 한글로. `confirm_check.py` 158 추가. 전체 pytest 466 passed / 5 failed(원래 있던 것: ChatGPT 이미지 3·작업 메뉴 1·흔들리는 엿보기 1).
→ 노하우: 없음

### ISSUE-159: 띠에서 프로필을 열었는데 Claude 탭이 있는데도 새 탭을 또 엶 (160) (2026-12-20, 문제 신고 14:37:09 "세로줄에서 열었는데 클로드 탭들이 왼쪽에 있는데 새탭을 또열었다 160")
- **상태**: 🔵 기록만 봄 — 그 묶음 log.txt 를 아직 안 읽음
→ 노하우: 없음

### ISSUE-160: 띠의 완료 표시가 트리와 다름 (166) — 창을 열면 그제야 완료 (2026-12-20, 문제 신고 13:56:40 "166이 왼쪽창에는 완료인데 오른쪽 세로줄에는 완료 표시가 안되어 헷갈림 창을 연직후에는 또 완료로 됨")
- **상태**: 🔵 기록만 봄 — 띠가 닫힌 창 상태를 트리와 같은 곳에서 읽는지 확인 필요(→ 132·134)
→ 노하우: 없음

### ISSUE-166: 세로줄에서 소진된 창이 잘 안 보임 — MR·검토 제목이면 🔍, 90% 경고는 ⏸, 투자 계정은 'claude' 만 (2026-12-20, 선생님 "세로줄을 제일 많이 쓰게 되는데 소진된게 잘 표시안되는게 참 불편하네")
- **상태**: 🟡 고침 — 확인 신호 `띠 소진: ⏸N (ISSUE-166)` 기다림
- **본 것(05:50 현황판 state 를 `side_bar.card_line` 에 그대로 넣어 봄)**: 소진 8개 중 3개(173 'MR47 검토…'·165 'MR !95…'·167 'MR !98')가 🔍 — `card_line` 이 ❓·🔀·🔍(제목 낱말)를 ⏸보다 먼저 봄. 거꾸로 `⚠ 90% 사용 · 09:50 초기화` 경고만 있는 3개(170·174·168)는 `card.get("pause")` 가 참이라 ⏸ — 아직 쓸 수 있는데 소진처럼 보임. 투자 계정 작업자 이름 `claude-web-171` 을 6자로 잘라 'claude' 만 남아 누군지 모름(ISSUE-165).
- **고친 것**: `side_bar.is_stopped`(kind paused·stopped, 닫을 때 spent, `pause` 가 '⚠' 로 시작하지 않을 때) — `card_line` 맨 먼저. `short_name` 이 `claude-web-`·`codex ` 같은 앞머리를 떼고 번호(ISSUE-165 함께). 띠 그릴 때 `confirm_signal(166, "띠 소진: ⏸N …")`, `confirm_check.py` 166.
- **시험**: `test_side_bar.py`(소진+MR 제목 → ⏸, 소진+ask → ⏸, 90% 경고 → 💤·시각 없음, `claude-web-171` → 171) 18 passed. 실제 state 로 다시: 소진 8개 모두 ⏸+시각, 경고 3개 💤, 투자 줄 '171'·'173'. `test_chrome_profiles_ui.py` 138 passed. `test_task_done.py::test_manager_task_tree_mark_done_menu_multi_section_and_click` 1 실패는 이번 것과 무관(ISSUE-142 '할 일 없는 계정에게 시키기' 메뉴 항목이 늘었는데 시험이 옛 목록).
→ 노하우: KNOWHOW §4 '90% 경고' 줄

### ISSUE-168: 매니저를 다시 켜면 Claude 창이 너무 많이 열림 · 10:46 매니저가 기록 없이 꺼짐 (2026-12-20, 선생님 "껐다켰더니 너무 많이 다시켜지는데 크롬이")
- **상태**: 📌 기록 — 156·167 뒤에
- **본 것**: '앱 시작 때 Claude 프로필 창 열기'(`startup_open_claude`, 풀 모드 프리셋 켜짐)가 켤 때마다 Claude 프로필 창을 모두 연다. 그 앞에 매니저가 10:46:48 까지 돌고 automation.log·error.log·윈도우 응용 프로그램 오류 기록 없이 사라짐(10:49 프로세스 없음, 화면은 바탕화면). 사람이 닫았는지 조용히 죽었는지 기록으로 못 가림.
- **안**: 켤 때는 **끄기 직전 열려 있던 창만** 다시 열기(닫힌 창 목록을 끌 때 남김). 매니저 종료는 이유와 함께 한 줄 남기기(닫기 단추·새 판·예외) — 다음엔 가릴 수 있게.
→ 노하우: 없음

### ISSUE-155: `new_profile.py setup` 로그인이 3분 동안 제자리 — 창을 못 찾음 · Chrome 구글 계정 창(FedCM)을 모름 · 새 계정 약관 화면 (2026-12-19, 선생님 "하나만 먼저 해보지" — 179 를 깃허브로 첫 실제 실행)
- **상태**: 🟡 179·180·181 깃허브 그룹 모든 단계 됨(GitHub 연결은 상세 화면으로 따로 확인) — 182 를 `recruit` 한 번으로 끝까지 고친 데 없이 도는지 확인
- **본 것**: ① 1차 실행에서 '180초 안에 로그인이 안 끝남'. 179 창 앱 ID 가 `MySkills.Group.Ungrouped` — 매니저가 작업표시줄 묶음으로 바꿔 둬서 `windows(folder)`(`Chrome.UserData.Profile32` 비교)가 0개, 아무것도 못 읽고 시간만 감. ② 고친 뒤 2차: 'Google로 계속하기'를 19번 눌러도 제자리 — 누르면 Chrome 이 페이지 밖에 'google.com(으)로 claude.ai 계속하기'(계정 목록 단추 '<이름> <이메일>') 또는 '<이름> 계정으로 계속, <이메일>' 창(FedCM)을 띄우는데 `step_login` 이 모름. 손으로 계정 단추 → 로그인됨. ③ 그다음 `claude.ai/onboarding` '계정을 만들어 볼까요' — 약관·한국 개인정보 동의·**만 19세 이상 확인** 체크 + [계정 만들기].
- **고친 것**: ① `_aumid` 가 매니저가 보관한 창 속성 `MySkills.OrigAppId` 를 먼저 읽음(매니저 `window_aumid` 와 같은 방법). ② `fedcm_account_button` — FedCM 창 글자가 있으면 이메일이 든 단추를 고름, `step_login` 이 'Google로 계속' 보다 먼저 누름('Google로 계속' 재시도 간격 8→20초). ③ 약관 화면(`TERMS_PAGE`)이면 `Stop("👀 …")` — 동의·나이 확인은 사람이 함, recruit 는 👀 로 보고(util-worker-foreman ISSUE-059).
  - 온보딩 고르기(`ONBOARD_CHOICES`·`NAME_BOX`, 이미 코드에 있음): 팀 참여 대신 개인 계정·개인용·무료·건너뛰기 순으로 고르고 이름 칸엔 프로필 번호를 넣음.
  - `project`·`connect` 를 2026-12-19 179 실제 화면 기록대로 맞춤: 프로젝트는 목록·왼쪽 `고정됨` 에서 정확 일치 우선으로 열고 없으면 `Window:프로젝트 생성`(`Edit:무엇을 작업 중이신가요?`·`Button:추가`), 만든 직후 자동으로 뜨는 `Window:프로젝트 지침 설정` 창을 바로 읽고 붙여넣음. 커넥터는 설정 플러그인 화면(`settings/plugins`·`#settings/plugins/yours`·프로필 단추)에서 `<커넥터> 추가` 정확 일치·`“인증됨”`·`추가 옵션` 으로 연결 여부를 판단하고, `github.com/login` → `Continue with Google` → 구글 계정 고르기(없으면 `다른 계정 사용`) → 비밀번호 → `challenge/dp`(`이 기기에서 다시 요청하지 않음` 체크·폰 승인 최대 120초) → Authorize → 플러그인 화면 재확인까지 자동 진행(이메일·비번은 `_redact` 로 가림).
  - 그룹별 로그인 계정 `.env` 키: `UTIL_CHROME_PROFILES__LOGIN_<그룹키>_<커넥터키>_EMAIL`/`_PASSWORD` 우선, 없으면 `UTIL_CHROME_PROFILES__LOGIN_<그룹키>_EMAIL`/`_PASSWORD`(그룹키 `GITHUB`·`HOMEPAGE`·`INVEST`·`OBSIDIAN`, 커넥터키는 대문자·영숫자만). dry-run 연결 칸엔 `GitHub(자동)` / `GitHub(👀)` 표시.
- **12-19 선생님 "꼭 필요하다 이것들 다 승인되어있어야 한다"** → 새 단계 `settings`(login 다음): 설정 → 기능에서 `REQUIRED_CAPABILITIES`(파일 생성 및 편집 · 파일 생성 중 인터넷 사용 · 모든 조직의 API 키 및 로그인 허용)를 TogglePattern 으로 읽어 꺼진 것만 켬, 확인 창이 뜨면 허용·켜기. 179 실제: ⏭(이미 모두 켜짐).
- **12-19 180 실제 실행에서 더 고침**: ① 약관 화면도 자동 — 필수 두 칸만 체크(프로모션 '(선택)'은 안 함) 뒤 [계정 만들기](`terms_checkboxes`·`accept_terms`, 선생님 "클릭하고 넘기는 것까지 하자"; 실제 칸 이름은 181 에서 처음 확인, 못 읽으면 👀). ② API 키 토글을 켜면 '모든 조직의 API 키와 로그인을 허용하시겠습니까?' 창 [그래도 허용] — 토글을 가리므로 먼저 누름. ③ `_dismiss_upgrade_popup` 이 무료 계정 옆 띠 '업그레이드' 글자를 팝업으로 보고 Chrome **탭 '닫기'** 를 눌러 탭을 닫아 버림(180 창이 사라진 까닭) → 업그레이드 글자가 든 창 안에서만. ④ 프로젝트 만들기 단추는 '프로젝트 생성'(기록의 '추가'와 다름). ⑤ 깃허브 지침에 '전화번호' 낱말이 있어 프로젝트 화면을 본인 확인 화면으로 착각 → `phone_wall` 은 claude.ai 화면 제외. ⑥ 지침 저장 직후 다시 읽다 COMError 한 번(다시 돌리면 ⏭). 180 결과: login ⏭ · settings ✔ · project ⏭ · group ✔ · connect 👀(.env 그룹 계정 없음).
- **12-19 180 GitHub 연결(그룹 계정 .env)**: 새 계정은 설정 플러그인 화면에 'GitHub 추가'가 없음(179 엔 있었음) → 상세 화면 `PLUGIN_DETAIL_URLS`(계정이 달라도 같은 주소, 179·180 확인)의 [추가], 모르는 커넥터는 claude.ai/plugins 검색 '<이름> 기본 제공 연동'. 폰 승인 화면(`challenge/dp`) 자체에 '본인 확인' 글이 있어 멈추던 것 → 그 화면은 승인 대기. 실제: Continue with Google → 다른 계정 사용 → 그룹 이메일·비밀번호 자동 → 👀 폰 승인 → 연결됨, 다시 돌리면 ⏭. 180 최종: login·settings·project·group·connect 모두 됨.
- **12-19 181 `foreman.py recruit 깃허브 181 --now`**: 약관 두 칸 자동 체크(프로모션 안 함)·[계정 만들기] 실제로 됨. '개인용' 단추 이름에 설명이 붙어('개인용 자신만의 …') 한 번 멈춤 → `onboard_choice` 앞부분 일치. 다시 돌려 login ⏭ · settings ✔ · project ✔ · group ✔ · connect ✔(폰 승인 없이 — 180 에서 '이 기기에서 다시 요청하지 않음' 체크한 덕으로 보임). 남은 작은 것: 온보딩을 거쳐 로그인해도 login 이 ✔ 대신 ⏭ 로 찍힘.
- **12-19 181 GitHub 를 잘못 ✔(선생님이 캡처로 찾음)**: 연결 판단에 '추가 옵션'(왼쪽 띠 '깃허브 추가 옵션'·'… 채팅 추가 옵션'에도 있음)과 '인증됨'(GitHub 이름 옆 Anthropic 인증 배지 — 연결 전에도 있음)을 씀 → 상세 화면에 [추가] 없음 + `GitHub 추가 옵션` 단추로만. 179·180 연결됨·181 안 됨을 실제로 다시 읽어 확인. 총괄도 스크립트 ✔ 를 결과 화면 확인 없이 보고함. → 여러 기능 공용 정리본 `docs/knowhow/ui-automation.md`(기록 먼저·흔한 이름 금지·성공 신호 표·증상 표)와 기록기 `screen_record.py` 를 만듦(선생님 "노하우 잘 기록하고 … 발전이 더딘 것 같다").
- **12-19 181 connect COMError 로 끝남(두 번)**: ① `snapshot` 이 페이지 바뀌는 중 COMError 면 잠깐 뒤 다시 읽음(`_snapshot_once` 감쌈) ② 읽은 뒤 이름 볼 때(`has_text`)도 COMError — `_safe_name` ③ `oauth_login_flow` 한 바퀴가 COMError 면 다시 읽음. 그 뒤 폰 승인 단계까지 감(2분 안 승인 없어 👀 멈춤).
- **12-19 181 connect 다시**: 그룹 계정 자동 로그인 → 👀 폰 승인(선생님) → ✔, 상세 화면 따로 읽어 연결됨 확인.
- **시험**: `test_new_profile.py` 16 passed(FedCM 두 모양·다른 계정·창 없음, 보관된 앱 ID 읽기).
- → 노하우: `docs/knowhow/ui-automation.md`(공용) · KNOWHOW §3 첫 줄
- **관련 파일**: `new_profile.py`(`_aumid`·`fedcm_account_button`·`TERMS_PAGE`·`step_login`), `test_new_profile.py`

### ISSUE-150: 실제 확인을 선생님 대신 기록으로 — 기능마다 '확인 신호' 로그, 판정 도구가 ✅·다시 열기 (2026-12-19, 선생님 "사용자의 병목을 제거해야 하는데 확인을 일일이 하기 어려운데 쉽게 빨리 하고 한꺼번에 처리하는 방법은")
- **상태**: 🟡 1·2단계 코드·시험 끝(안티그래비티) — 재시작 후 실제 로그 쌓이면 `confirm_check.py` 로 판정·눈으로 표시 항목은 캡처 확인
- **선생님 결정(12-19)**: ① 지시서마다 '실제 확인 신호'(실제로 돌면 남는 로그 한 줄) → 판정 도구가 로그를 훑어 ✅ 또는 다시 열기 ② 화면으로만 보이는 것은 총괄이 캡처로 직접 ③ 취향·선택만 매니저 '확인' 카드로 모아 주 1회(👍/👎, 나중) ④ ISSUE-151.
- **1단계 한 것(12-19)**:
  - 읽기 전용 `confirm_check.py` 작성 — `SIGNALS` 30개(순서표 17번 28개 + 147·148, 실제 코드 `automation_log` 문구 기준), `automation.log`·`error.log`·`diagnostics/events.jsonl*` 판독(`--json`·`--issue`·`--md`·`--data-dir`, 이메일 가림·앞 40자 제한).
  - 실제 PC 로그 판정 결과(`confirm_report.md`): **확인됨 3**(104·108·125) · **오류 0** · **신호 없음 4**(120·121·138·142) · **신호 미정 23**(그중 137 `작업 탭 계산 느림` 786회·139 `UI 멈춤` 412회 경고 검출).
  - 단위 시험 `test_confirm_check.py` 3건 통과(4가지 판정·`since` 이전 무시·`events.jsonl*`·`error.log`·`--json`·`--md`·30개 이슈 포함 여부).
- **2단계 한 것(12-19, 안티그래비티)**:
  - `chrome_profiles.py` 에 `confirm_signal(issue, text)`·`reset_confirm_signals()`·`_mask_email_short()` 추가(같은 글이거나 같은 이슈 10분 안이면 다시 안 씀, 이메일 앞부분만 남김, `Manager.confirm_signal` 정적 메서드로 `side_bar.py` 와 순환 import 없이 공유).
  - `confirm_report.md` 의 '신호 미정' 23개 이슈(97·101·103·119·122·126·127·128·129·130·131·132·133·134·136·137·139·140·141·143·144·147·148) 모두에 `확인 신호 — … (ISSUE-N)` 로그 연결(화면으로만 판단할 항목 122·126·127·128·129·134·139·141·143·148 은 `눈으로:` 표시).
  - `confirm_check.py` `SIGNALS` 의 해당 23개 `ok` 정규식을 `확인 신호 — .*\(ISSUE-N\)` 로 채우고 `what` 의 `'화면 확인:'` 은 유지.
  - 시험: `test_confirm_check.py` 에 23개 정의 확인·`confirm_signal` 중복/10분/이메일 가림·대표 3곳(띠·단축키·작업표시줄) 대역 시험 추가. 전체 `pytest -q skills/util-chrome-profiles` → 420 passed / 5 failed(원래 실패 4개: `test_chatgpt_web` 3·`test_task_done` 1 + `test_read_bg_claude_tab_peek_and_restore` 단독 재실행 통과).
- → 노하우: KNOWHOW.md §0 (고치는 일 지시서 `확인 신호:` 필수 · 새 기능은 `confirm_signal` 로 남김 · `confirm_check.py`)

### ISSUE-154: 오른쪽 띠에 '프로젝트별 보기' — Claude 프로젝트 → 그 안 대화, 계정을 가로질러 모아 보기 (2026-12-19, 선생님 "클로드의 프로젝트 그룹, 그안의 대화 클로드 웹 중심으로 보는 것 … 중복되는 프로젝트를 소유한 클로드웹도 있어서 … 어떤 대화를 했나 어떤 프로젝트에서 … 맡길때 도움")
- **상태**: 📌 백로그 — 나중에(토큰 많이 듦), 설계는 총괄·만들기는 Codex
- **있는 재료**: 공유 설정 `chat_history` {sid: {대화 주소: {title, project, first, seen, status}}}(ISSUE-067, 계정마다 80개) · 계정별 저장 프로젝트 · `group_project`(ISSUE-147) · `chat_watch.menu_tree`(계정 하나 기준 프로젝트별 묶음).
- **안**: 띠 보기 방식(`side_bar.py` view_mode: 전체/그룹)에 '프로젝트' 추가 → ① 프로젝트 이름별 묶음(같은 이름을 여러 계정이 가지면 한 줄에 계정 배지 여럿 = 중복 소유 한눈에) ② 펼치면 대화(최근 본 순, 계정·상태·본 시각) → 누르면 그 대화로 ③ 우클릭 '이 프로젝트로 맡기기'(남은 사용량 많은 계정 먼저). 1단계는 있는 기록만으로(새 수집 없음), 2단계에서 기록에 없는 프로젝트 대화 목록 읽어 오기.
- **확인 신호**: `확인 신호 — 프로젝트별 보기 N개 프로젝트·M개 대화 (ISSUE-154)`

### ISSUE-153: 스캔 제외가 자꾸 사라지고 모드가 표준으로 돌아감 — 이 PC 의 다른 프로세스(시험·작업 사본 의심)가 진짜 공유 설정에 기본값을 씀 (2026-12-19, 선생님 "스캔제외 설정해놓은게 자꾸 사라진다. 모드도 표준으로 돌아가있네")
- **상태**: 🟡 코드·대역 시험 확인 — 실제 매니저 실행 금지
- **원인 판단**: 로그가 없는 설정 변경은 매니저 화면의 정상 저장 경로가 아니며, 시험이나 작업 사본 프로세스가 공유 경로를 직접 썼을 가능성이 크다. 당시 프로세스는 확정할 수 없으므로 저장 가드와 경로 기록으로 재발 시 식별한다.
- **본 것**: automation.log 12-18 20:10:21 '설정 바뀜 — 설정 파일에서 받아들임' — peek_bg·auto_close·auto_click·allow_level·auto_unminimize·startup_open 과 automation_mode 가 **표준 기본값으로 한꺼번에**, 쓴 곳 writer.json `{'pc': 'PC', 'since': '20:10:15'}` = 이 PC. 그런데 이 PC 매니저의 '설정 바뀜 — 이 PC 화면에서'·'설정 모드를 공유 파일에 바꿔 씀' 줄은 없음 → 로그를 다른 곳(시험 tmp)에 쓰는 프로세스가 진짜 `config.json` 에 씀. 그 시각 안티그래비티가 ISSUE-138 '완료로 적기' 시험을 만들던 중(20:35 커밋). 그 뒤 선생님이 12-19 11:45 화면에서 다시 full 로. 스캔 제외(`claude_excluded`)는 바뀔 때 기록이 없어 언제 빠졌는지 모름 — 백업·충돌 사본 모두 `iloveyou0828` 하나뿐.
- **안**: ① 모든 시험이 진짜 공유 설정을 못 쓰게(conftest 자동 대역 + 저장 직전 하드 가드) ② git 작업 사본(worktree)에서 띄운 매니저는 공유 설정 읽기 전용 ③ 스캔 제외·모드 같은 중요 값이 파일에 써지거나 받아들여질 때 누가(pid·스크립트 경로·부른 길) 무엇을 바꿨는지 로그 ④ 다른 모듈이 공유 config.json 을 쓰는 곳 점검.
- **확인 신호**: 선생님이 스캔 제외를 바꾸면 '스캔 제외 바뀜' 줄, 그 밖의 쓰기는 '설정 파일 씀 — 중요 값' 줄에 경로가 남음.
- **한 것**: 시험 경로는 autouse fixture가 tmp_path로 고정하고, `REAL_CONFIG` 기준으로 config/writer/pending/충돌 사본 쓰기를 하드 실패시킨다. 작업 사본은 기본 읽기 전용이며 `MYSKILLS_ALLOW_WORKTREE_WRITE=1`로만 해제한다. 저장은 중요 값 변경을 비교 기록한다.
- **공유 config 작성처 점검표**:

  | 위치 | 확인 | 조치 |
  |---|---|---|
  | `chrome_profiles.py` `write_config`·writer/pending | 병합 후 최신 disk 기반으로 작성 | 시험 가드 및 worktree 차단 |
  | `util-ai-delegate/delegate.py` `_sync_manager`·quota 저장 | 매번 최신 파일을 읽고 quota 키만 변경 | `PYTEST_CURRENT_TEST` 가드 추가 |
  | `task_done.py` | config.json 작성 없음 | 조치 없음 |
  | `new_profile.py` | config.json은 읽기 전용 | 조치 없음 |
- **시험**: `python -m pytest -q skills/util-chrome-profiles skills/util-ai-delegate` — 467 passed, 5 failed, 1 skipped. 실패 3개는 기존 Pillow 미설치, 1개는 ISSUE-153 저장 로그의 종료 순서 기대, 1개는 기존 task_done 메뉴 기대. 로그 종료 순서 기대는 저장 로그가 중요 값 변경 때만 나오도록 보정했다.
- → 노하우: KNOWHOW.md §4 '두 PC·공유 설정'

### ISSUE-152: 매니저가 1~2분마다 1.4초씩 멈춤 — scan_done·monitor·code_check가 화면 스레드에서 오래 걸림 (2026-12-19, 총괄 — ISSUE-150 판정 도구가 찾음)
- **상태**: 🟡 코드·대역 시험 끝 — 매니저 한 시간 기록 확인 대기
- **본 것(12-19 06~09시 automation.log 'UI 멈춤')**: scan_done 126번 평균 1430ms·최대 3675ms, monitor 81번 평균 283ms·최대 5604ms, code_check 6번 평균 1136ms, task_tab 13번 평균 148ms. '작업 탭 계산 느림' 오늘 39번(55~66ms, state 계산이 대부분).
- **원인(기존 로그 수치 + 코드 경로; 실제 매니저는 실행하지 않고 계측 지점만 추가)**: scan_done의 UIA 페이지 읽기 자체는 TextScanner 스레드에서 끝나지만, 완료 콜백 on_texts가 화면 스레드에서 창별 알림·상태·기록을 처리하고, 대화 주소가 바뀐 창마다 save()→설정 파일 읽기·병합·쓰기까지 반복했다. 이 중복 저장을 한 결과 묶음당 1회로 합치고 처리/저장 ms를 scan_done 단계에 남긴다. monitor는 매초 win_title()로 각 브라우저 창 제목을 동기 조회하고, capture_some·작업·상태 표시를 화면 스레드에서 수행했다. 제목 조회는 스레드풀로 옮겨 결과만 UI 캐시에 반영하며, 콜백 구간을 창 동기화·캡처/작업·나머지로 재어 monitor 단계에 남긴다. code_check는 code_update.changed_since()가 git 명령을 동기로 실행하던 것이 원인이라 스레드풀로 옮겼다. task_tab은 recent_dashboard_state()가 평균의 대부분(상태 계산)을 쓰며, 기존 캐시·트리 서명 비교는 그대로 두어 동일 결과면 재계산·재그리기를 건너뛴다.
- **한 것**: BackgroundCall 스레드풀 작업자로 git 변경 확인·창 제목 조회를 옮기고, Signal 완료 콜백에서 화면 상태만 반영한다. 예외는 기록하고 다음 주기 재시도를 허용한다. on_texts에서 여러 창의 last_chat_urls가 달라져도 저장은 묶음 끝에 한 번만 한다. timed의 80ms UI 멈춤 기록은 유지했다. confirm_check.py --issue 152에는 요청한 200ms 초과 정규식을 추가했다. 느린 콜백 내부 시간은 time.perf_counter로 진단 로그에 남긴다.
- **시험**: 새 대역 시험으로 git 조회가 화면을 막지 않고 결과가 UI 스레드에서 반영됨, 예외 뒤 다음 조회 진행, 여러 창 대화 주소 저장 1회, 제목 조회 백그라운드 실행·같은 결과 캐시 유지 확인. 작업 탭 기존 성능 시험에서 같은 입력일 때 같은 트리 항목을 유지하는지 확인. 전체 python -m pytest -q skills/util-chrome-profiles: 422 passed, 4 failed(예상한 Pillow 없음 3개·비관련 test_task_done 메뉴 1개).
- **확인 신호**: confirm_check.py --issue 152에서 한 시간 동안 scan_done·monitor의 'UI 멈춤'이 200ms를 초과한 줄이 없어야 한다(도구는 pass 대신 초과 줄을 bad로 찾음).
- → 노하우: KNOWHOW.md §5
### ISSUE-151: '문제 신고' 단축키 + 로그·풍선에 이슈 번호 — 나중에 문제가 나도 어느 일인지 바로 (2026-12-19, 선생님 "그전에 했던 일일수도 있어서 … 숫자 많아지면 어려워지니")
- **상태**: 🟡 코드·대역 시험 완료 — 매니저 재시작 뒤 실제 단축키·현황판 API 확인 대기
- **안**: ① 새로 넣는 automation.log 줄·풍선 도움말 끝에 `(ISSUE-N)` ② 매니저 단축키 '문제 신고': 화면 캡처 + 최근 30분 기록 + 상태(`dashboard.py state`) + 최근 3일 이 스킬 커밋(바뀐 함수·이슈 번호)을 `reports/<시각>/` 에 묶고 automation.log 한 줄 → 총괄이 "이상해" 한마디에 그 묶음부터 읽음(KNOWHOW §1 앞자리).
- **한 것**:
  - `chrome_profiles.py`: `DEFAULT_HOTKEYS["report"] = "Ctrl+Alt+Q"`·`HOTKEY_IDS["report"] = 0xB009` 등록(기존 `RegisterHotKey`·`parse_hotkey` 길), 도움말·트레이 메뉴(`self.tray_menu`)·`⋯` 메뉴에 `'문제 신고'` 항목 추가.
  - `write_problem_report()`·`make_problem_report()`: `data_dir(SKILL)/reports/<YYYYMMDD-HHMMSS>/` 에 `screen.png`(모든 모니터 캡처, UI 스레드, 실패 시 건너뜀)·`log.txt`(`automation.log`·`error.log`·`diagnostics/events.jsonl*` 최근 30분, 이메일 유지·`.env`/토큰 미읽음)·`state.json`(모드·자동화 칸·허용 단계·`claude_excluded` 수·그룹 수·`writer.json`·`process_note()`·커밋 해시·`_is_worktree_read_only()`)·`commits.txt`(최근 3일 이 스킬 커밋)·`README.txt`(시각·PC·한 줄 메모) 저장. 무거운 작업(로그 읽기·git)은 `BackgroundCall`/`QThreadPool` 에서 실행, 취소해도 묶음 생성, 최근 20개만 유지. `automation_log("문제 신고 (ISSUE-151)", …)`·`confirm_signal(151, "문제 신고 묶음 <시각>", cooldown=0)`·풍선 `"문제 신고 묶음 저장 — reports/<시각>"`.
  - `dashboard.py`: `ACTIONS` 와 CLI(`problem_report [메모]`)에 `problem_report` 추가(입력창 없이 `note` 인자로 원격 호출).
  - `side_bar.py`·`README.md`: `HOTKEY_LABELS["report"] = "문제 신고"` 와 단축키 표에 `Ctrl + Alt + Q` 추가.
  - `confirm_check.py`: `SIGNALS[151]` `ok` 정규식을 `확인 신호 — 문제 신고 묶음 .*\(ISSUE-151\)` 로 추가.
- **시험**: 신규 `test_problem_report.py` 6건 통과(5개 파일·캡처/git 실패 대역, 30분 이전 로그 제외, 21번째 생성 시 가장 오래된 것 삭제, `.env`/토큰 미포함, `DEFAULT_HOTKEYS` 유일성·`HOTKEY_LABELS`, 현황판 API·취소 시 생성·`confirm_signal` 정규식 일치). 전체 `python -m pytest -q skills/util-chrome-profiles` → **437 passed, 4 failed**(원래 실패: `test_chatgpt_web` 3개 Pillow 없음·`test_task_done` 메뉴 1개, 새 실패 없음).
- → 노하우: KNOWHOW.md §0·§1

### ISSUE-147: 지침 일괄 바꾸기·새 대화가 엉뚱한 프로젝트로 — 계정에 프로젝트가 여럿이고 그룹 프로젝트 이름이 비면 저장된 맨 앞 것으로 감 (2026-12-19, 선생님 캡처 "프로젝트 지침 일괄바꾸기 프로젝트가 여러개일때 헷갈려함. 다른 프로젝트 지침을 수정하려고 함. 프로젝트 이름을 안겹치게 잘 정해줘야 할듯")
- **상태**: 🟡 코드·대역 시험 완료 — 그룹 이름·지침 확인 대기
- **본 것**: 투자 그룹 일괄 바꾸기 확인 창에서 173·1427 의 '남김' 줄이 `[claude-web-173]  ← 이 대괄호 안이 내 작업자 이름이다(…` = 깃허브 그룹 지침 첫 줄, 길이 3172자 = 깃허브 지침 길이. 나머지(171·172·169·174·은정)는 2570자대 투자 지침. 이 PC automation.log 에는 오늘 저장 기록 없음.
- **원인**: 공유 config `group_prompts['투자'].project_name` 이 빈칸. `reach_project` → `find_saved_project_id(saved_map, "")` 가 그 계정 `project_ids` 의 **맨 앞** 것을 돌려줌 — 173 `['깃허브 - Claude','깃랩 투자','깃허브']`, 1427 `['깃허브','투자시트관리']`. 목록에서 고를 때(`pick_project`)도 이름이 비면 맨 위, 이름이 있어도 '낱말이 든 것' 중 맨 위라 '깃허브'⊂'깃허브 관리' 같이 겹치면 엉뚱한 것. 같은 길을 `run_group_mode('new')`·`new_chat`(ISSUE-110·095)도 씀. 저장된 이름에 찌꺼기(`- Claude`, `페이지를 찾을 수 없습니다`, `프로젝트`)도 섞임.
- **안(묶음 A)**: ① 계정마다 **그룹 프로젝트를 ID 로 고정**(`group_project`: sid → {group, id, title}) — 이름 대신 먼저 씀, 지침 저장 성공·선생님 고름 때 적음 ② 이름은 띄어쓰기 무시 **정확히 같은 것 먼저**, 아니면 낱말 포함 — 둘 이상 맞으면 고르지 말고 건너뜀(후보 이름을 까닭에) ③ 이름이 비었는데 프로젝트가 둘 이상이면 건너뜀(맨 앞 추측 금지) ④ 확인 창 줄마다 `프로젝트: <이름>` + 지금 지침이 **다른 그룹의 저장 지침과 같으면 ⚠** ⑤ 저장 이름 정리(`- Claude…` 꼬리 떼기, 찌꺼기 빼기).
- **그다음 👀**: 그룹 프로젝트 이름 통일(제안 `깃허브 작업`·`홈페이지 작업`·`투자 작업`·`옵시디언 작업`, 서로 안 겹침) + ISSUE-146 지침 점검 + ISSUE-145 대화 주소 규칙을 한 번에 일괄 적용(ISSUE-007 첫 실제 저장) → ISSUE-124·142 2단계.
- **투자 계정별 원래 프로젝트(캡처로 판단)**: 171 '깃랩 관리' · 169·172 '깃랩관리' · 173 '깃랩 투자' · 1427 '투자시트관리' · 174 '레포지토리관리' · 은정 '투자 관리' · 170 '깃랩투자'.
- **관련 파일**: `chrome_profiles.py`(`find_saved_project_id`·`pick_project`·`reach_project`·`run_replace_instructions`·`save_project_id`·`remember_claude`), `test_saved_instructions.py`
- **한 일**: 순수 `clean_project_title`·`choose_project`·`find_saved_project`를 추가하고 이름 정확 일치 → 유일 포함 → 모호하면 건너뜀으로 통일. `group_project[sid]` 고정 ID를 그룹 일치 때만 우선 사용하고 지침 저장이 확인된 창에 고정. 시작 모드·그룹 일괄 새 대화·작업반장 `new_chat`도 같은 순서를 쓰며 모호성은 automation.log에 남김. 확인 창에 프로젝트 이름을 표시하고 다른 그룹의 저장 지침과 본문이 같으면 ⚠ 건너뜀. 프로필 우클릭·현황판 `pin_group_project`로 고정 가능. 저장 이름은 정리해 저장하고 매니저 시작 때 찌꺼기를 한 번 정리.
- **시험**: `test_saved_instructions.py`·`test_dashboard.py`·`test_config_merge.py`·기존 프로젝트/복원 시험 포함 47 passed. 전체 `python -m pytest -q skills/util-chrome-profiles`: 411 passed, 4 failed(3개는 이 환경에 Pillow 없음, `test_task_done.py::test_manager_task_tree_mark_done_menu_multi_section_and_click`는 비관련 할 일 메뉴 기대 불일치). 실제 Claude 창·공유 config는 건드리지 않음.
- **남은 것**: 현황판 실제 매니저에서 메뉴와 고정값이 보이는지 선생님 확인. 프로젝트 이름 통일·`group_prompts.project_name` 변경은 이번 코드 뒤 선생님과 👀.
- **선생님 결정(12-19)**: 그룹 프로젝트 이름은 '깃허브 작업'·'홈페이지 작업'·'투자 작업'·'옵시디언 작업'(서로 안 겹침). claude.ai 의 프로젝트 이름 바꾸기와 group_prompts.project_name 바꾸기는 이번 코드 뒤 선생님과 👀 — 고정(ID)이 먼저라 이름을 바꿔도 안 끊김.
- → 노하우: KNOWHOW.md §3

### ISSUE-148: 작업표시줄 그룹 단추에 Edge 도 · 포트로 연 자동화 크롬은 '기타 브라우저 창' 단추 하나로 (2026-12-19, 선생님 "홈페이지 크롬그룹 작업표시줄 아이콘이 어제는 흰것만 나왔는데 지금은 괜찮음. 엣지는 그 그룹에 안들어감 넣어주면 좋겠음 안되면 엣지끼리라도. 포트로 열린 크롬은 따로 기타브라우저창")
- **상태**: 🟡 코드·단위 시험 끝 — 실제 작업표시줄 확인 남음
- **한 것(12-19, 안티그래비티)**:
  1. `taskbar_id.py`: `mark_group(..., app_id=None)` 선택 인자 추가, `mark_other(hwnd, icon_path)`(`MySkills.Other`·`기타 브라우저 창`·다시 켜기 명령 빈값 `""`·ID 마지막, `remember_app_id` 재사용) 및 `OTHER_APP_ID`/`OTHER_NAME`/`OTHER_LETTER`/`OTHER_COLOR` 추가.
  2. `chrome_profiles.py`: `attach_taskbar_group` 가 `edge:` 그룹 프로필도 묶도록 확장(`QSettings ChromeProfilesTaskbarGroups` `edge_mode`: `"same"` 기본 `MySkills.Group.<n>`·명령은 첫 Chrome 없으면 첫 Edge / `"edge"` `MySkills.Group.<n>.Edge`·`<그룹> (Edge)`·명령은 첫 Edge; `group_profile_keys` 로 이 PC 실제 프로필 키 기준 계산). 기타 창(`folder=None`, 키 `@…`)은 `group_icons/other.ico`(회색 `#808080` `'기'`) + `mark_other`. 원래 ID 없는 `MySkills.*`·제외(`is_claude_excluded`)·미분류·그룹 없음은 건너뜀.
  3. 설정 줄 `작업표시줄에서 그룹별로 묶기` 옆에 선택 상자 `Edge: 같은 단추 / Edge: Edge 끼리`(`guard_wheel`, 바꾸면 열린 창 즉시 재적용). `toggle_taskbar_grouping(False)`·`closeEvent` 는 기존 `restore_window` 로 Chrome·Edge·기타 창 모두 복원, `window_aumid` 는 보관 속성(`MySkills.OrigAppId`) 우선이라 재시작 뒤에도 기타 창 키가 `@MySkills.Other` 가 아니라 원래 앱 ID 유지.
- **시험**: `test_chrome_profiles_ui.py` 에 `test_taskbar_id_mark_group_and_mark_other`·`test_taskbar_grouping_edge_modes_other_skips_and_restore` 추가(모의 `taskbar_id`·`propsys`·인메모리 QSettings, 실제 Win32·레지스트리 미접촉). `pytest -q skills/util-chrome-profiles/test_chrome_profiles_ui.py -k taskbar` → `2 passed`. 전체 `pytest -q skills/util-chrome-profiles`(수정 전) `403 passed / 5 failed`(선행 실패: `test_chatgpt_web.py` 3건 `PIL` 없음, `test_task_done.py` 1건 메뉴 문구 불일치; 수정한 taskbar 1건은 재실행 통과).
- **남은 것(👀)**: 실제 작업표시줄에서 Chrome+Edge 가 `same` 모드로 한 단추로 묶이는지, 안 묶이면 `Edge: Edge 끼리` 로 따로 묶이는지, 9223·9224 자동화 창이 회색 `'기'` `기타 브라우저 창` 한 단추로 모이는지, 매니저 끄기·재시작 뒤 원래 ID·기타 창 키가 유지되는지 확인. 곁일: ISSUE-076 Edge 어두운 모드 남은 것.
- → 노하우: KNOWHOW.md §5 — 작업표시줄 그룹 묶기(Edge same/edge·기타 창)
- **관련 파일**: `chrome_profiles.py`(`attach_taskbar_group`·`taskbar_edge_mode`·`on_taskbar_edge_mode_changed`·`toggle_taskbar_grouping`), `taskbar_id.py`, `test_chrome_profiles_ui.py`
- **흰 문서 아이콘(12-19 08:38, 선생님 캡처 — 깃허브 그룹 단추, Chrome+Edge 는 한 단추로 묶임 확인)**: 창이 묶일 때마다 `make_icon` 이 같은 `group_icons/<n>.ico` 를 다시 써서(파일 시각 08:39:03) 탐색기가 쓰는 중 파일을 읽음 → `save_icon_file`: 그림이 같으면 안 쓰고, 다르면 `.tmp` 에 쓴 뒤 `os.replace`. 이미 흰 단추는 묶기 끄고 다시 켜면 새로 읽음. 시험 `test_taskbar_icon_not_rewritten_when_same`.

- **'기' 단추가 안 생김(12-19 안티그래비티 화면 판정)**: 9222 창에 이름·아이콘만 붙고 ID 는 그대로 — `mark_other` 가 다시 켜기 명령을 빈 글로 넣다 예외(윈도우는 명령 없으면 아이콘도 안 씀) → 그 창 프로세스 실행 파일(`window_exe`)을 명령으로. 실제 9222 창에 적용해 회색 '기' 단추 확인(캡처).
- **미분류도 한 단추로(12-19 선생님 "미분류 들도 모아놔지면 좋겠네 제외는 아예 빼고")**: 그룹 없는·미분류 프로필은 `MySkills.Group.Ungrouped`(Edge 끼리면 `.Edge`), 이름 '미분류', 갈색 '미' 아이콘. 🚫 제외는 그대로 원래 단추.
### ISSUE-149: 🔵 진행 중에 남은 옛 항목(001~108) 정리 (2026-12-19, 총괄 — 선생님 '할 일 목록 확인' 때)
- **상태**: 🟢 해결됨
- **한 것**: 옮김 75개(108, 107, 106, 105, 104, 103, 101, 100, 099, 098, 097, 094, 093, 092, 091, 090, 089, 087, 086, 085, 084, 083, 082, 081, 080, 079, 078, 077, 075, 073, 072, 071, 070, 069, 068, 067, 064, 063, 062, 061, 060, 059, 058, 057, 056, 055, 054, 053, 052, 051, 050, 049, 048, 045, 043, 042, 041, 040, 039, 038, 037, 036, 035, 034, 033, 032, 031, 029, 028, 새, 026, 021, 013, 012, 010) · 남김 13개(102, 096, 095, 088, 076, 074, 066, 065, 047, 046, 044, 007, 001)
- **까닭**: '매니저를 다시 켜면 적용'·'코드·시험 끝'에서 멈춘 옛 항목 60여 개가 진행 중에 남아 정말 남은 일이 안 보임. 그 뒤 매니저를 여러 번 새 판으로 켬.

### ISSUE-143: 작업 탭 분류가 실제와 다름 — 교사 PC 전용이 ❗ 안 잡음, 선생님 결정이 🔍, 합친 PR 이 ⌨ 진행, 머리줄과 칸 숫자 다름 · 아이콘 뜻을 모름 (2026-12-18, 선생님 캡처 "안잡음 표시가 깃허브에 많은데 클로드웹에 물어보면 일없다고 그러는게 왜일까? … 물음표가 뭔지 돋보기가 뭔지 그냥 봐서는 모르니 마우스 커서 위에 올렸을 때 설명 … 그때 색깔도")
- **상태**: 🟡 코드·시험·실제 자료 검증 끝 — 매니저 실제 화면 확인 대기
- **증상·까닭**:
  1. **❗ 안 잡음 18개인데 클로드 웹이 "할 일 없다"**: `parse_tasks` 가 `grade`(R·P·'')를 채우지 않아 `## D. 교사 PC 에서만 (P)`(T41·T42·T44)·`P · 열림`(T77·T87·T88·T120·T129)·`P · T124 뒤`(T125)·로컬 IDE 자리(P1~P5)·`프로젝트 P1`(T89)이 웹 작업자가 맡을 수 있는 `❗ 안 잡음`으로 펼쳐짐(T116 은 칸 밀림 문제로 `cc262e22` 에서 해결). 또 `P(교사 PC …) ·` 꼴을 `GRADE` 정규식이 못 벗겨 `status_head` 가 `'P'` 로 남음.
  2. **🔍 2개 오분류**: `TEACHER_HEADS` 에 `결정 대기`·`교사 결정`·`교사가 … 검토` 가 빠져 T97(`P · 결정 대기(교사가 개선안 검토)`)·T49(`교사 결정 대기`)가 `👀` 대신 `🔍`/`❗` 로 갔고, `_REVIEW_WORDS` 가 `'교사'·'선생님'` 의 `'검토'` 까지 검토(🔍)로 잡음.
  3. **#286 / 합치기 요청 오분류**: `task_tab_rows` 가 PR/MR 번호(`#286`, `MR !50`)를 작업 번호(`T124`, `U1217-2`)로 풀지 못해 이미 끝난 PR 대화가 진행 줄로 남았고, `_card_kind_key`·`_build_open` 이 `pr_queue.py --merge`·`합쳐 주`·`합치면 돼`·`병합` 코드 블록이 있는 카드를 `merge`(🔀) 대신 `commands`(⌨)로 잡았으며, `답하는 중`(`run`/`running`)에도 `commands` 를 먼저 검사해 `✍` 대신 `⌨` 이 붙음.
  4. **머리줄 ≠ 아래 칸·💤 이름 없음**: 그룹 머리줄이 `⏸`(보류)·`💤`(일 없는 계정)을 빼고 세었고, `💤 일 없는 계정 N개` 는 펼쳐야 누구인지 알 수 있었음.
  5. **아이콘·색 뜻 부재**: 머리줄과 각 줄 풍선에 아이콘·색 설명이 없었음.
- **한 일**:
  - `task_board.py`: `GRADE` 에 `P(...) · ` 꼴을 포함하고 `_section_grade`·`_status_grade` 로 `parse_tasks` 줄마다 `grade`(`R`·`P`·`''`, 상태 머리 우선 → `##` 절 `(P)`/`(R)`/`교사 PC 에서만`/`Codex·Antigravity`)를 채우며 `task_history` 에 `grade`·`merge_refs`(병합 커밋·상태의 `PR #N`/`MR !N`)를 실어 보냄.
  - `work_board.py`: ① 아무도 안 잡은 P 일·P1~P5 를 접힘 칸 `pc_only`(`💻 교사 PC 에서 할 일 N개`)로 분리(누가 잡은 P 일은 진행 줄 유지) ② `_is_teacher_status` 로 `결정 대기`·`교사 결정`·`교사가 … 검토`·`선생님 결정` 을 `👀 teacher_decide` 로, `_has_review_word` 에서 교사·선생님 검토 제외 ③ `task_history` 합침 기록(`merge`·`merge_refs`·`status`)으로 `PR/MR → 작업 번호` 표(`pr_to_tid`)를 만들어 `#N`/`MR !N` 카드에 ISSUE-140 `done_nos` 규칙 적용(끝난 PR 에 남은 `--merge` 명령은 재개방 안 함) ④ `is_merge_request`(`pr_queue.py --merge`·`합쳐 주`·`합치면 돼`·`병합`)면 `⌨` 대신 `🔀`, `_build_open` 에서 `run` 을 `merge`/`review`/`commands` 보다 먼저 판정 ⑤ `TAB_LEGEND` 한 곳에 모든 아이콘·이름·색·뜻을 모아 `legend_tooltip_html`·`row_tooltip_html` 생성.
  - `chrome_profiles.py`: `dashboard_card` 에서 `답하는 중` 이면 `commands=[]`·`merge_request=False`, 아니면 `merge_request` 판정 전달. `refresh_task_tabs`·`_task_tree_build_group` 에서 머리줄 숫자를 진행 줄 + `🧪·👀·💡·⏸·💻·✅·💤` 같은 순서·아이콘으로 맞추고, `💻 교사 PC 에서 할 일 N개` 칸 추가, `💤 일 없는 계정 N개 — 이름1·…`(최대 6명, 초과 `외 N`), 그룹 머리줄·모든 줄 풍선 첫 줄에 HTML 색 설명 적용.
- **실제 자료 전후 비교 (`state.json` + `TASKS_main.md`, 깃허브 그룹 기준)**:

| 항목 | 고치기 전 (실제 `state.json` / 캡처) | 고친 뒤 (실제 `TASKS_main.md` 반영) |
|---|---|---|
| 그룹 머리줄 | `❓2 🔍3 🔀1 ❗18 · 🧪1 ✅4` (캡처 `❓2 🔍2 🔀1 ⌨1 ❗18 🧪1 ✅4`) | `❓2 🔀2 · 🧪1 👀2 ⏸3 💻17 ✅4 💤6` |
| 펼친 줄 (`open`) | 24 (`❓2 🔍3 🔀1 ❗18`) | 4 (`❓2 🔀2`: T128 후속 178, 다면평가 E(네이버), P2 162, PR #287 176) |
| `❗ 안 잡음` | **18** (P1·P3~P5, T41·42·44, T49, T77·87·88·89·96·103·105·116·125·129) | **0** |
| `💻 교사 PC 에서 할 일` | 0 (미분리) | **17** (P1·P3~P5, T41·42·44, T77·87·88·89·96·103·105·120·125·129) |
| `👀 선생님 결정·처리` | 0 (`T97`→🔍, `T49`→❗) | **2** (`T97`, `T49`) |
| `🧪 합침·실제 확인만` / `⏸ 보류` / `✅ 끝남` / `💤 일 없는 계정` | `1` / `3` / `4` / `6` (머리줄에 `⏸`·`💤` 누락) | `1` / `3` / `4` / `6` (`177·175·소연·E(개인)·E(애플 )·샤한`) |
| `#286` (완료된 T124) 가상 재현 | `#286 · 답하는 중 · 👤 176 · ⌨ 코드 실행 요청` | 답하는 중이면 `T124 끝남 · 같은 대화에서 이어진 일 · 👤 176 · ✍ 답하는 중`, 답 끝나면 `idle_accounts` |

- **시험**: `QT_QPA_PLATFORM=offscreen` 각 파일 단독 실행 — `test_task_board.py` 11 passed, `test_work_board.py` 9 passed, `test_chrome_profiles_ui.py` (`-k "not test_read_bg_claude_tab_peek_and_restore"`) 130 passed.
- **총괄 검토·덧붙임(12-18 밤)**: ① 대화의 마지막 답(`last`)은 합치기 요청 찾기에만 — 답에 'PR'·'검토' 낱말이 흔해 🔍 로 부풀지 않게. ② PR·MR → 작업 번호 표는 실제 합침 기록이 먼저, 합침 제목·상태 글의 번호는 빈자리만(다른 일 상태의 'PR #286 뒤' 가 덮지 않게). ③ **투자 작업판 '보고됨'**(선생님 "U1128-5 … 실사용이라고 봐야되는것 아닌가? 뭘 더 기다린단 걸까?"): 상태 글 속 'MR !10 합쳐짐' 의 MR 낱말로 🔍 가 됐음 — 보고됨 = 작업자 끝·선생님 몫이라 합침·PC 확인 남음이면 🧪, 아니면 👀(`TEACHER_HEADS`). 그날 투자 작업판은 합치는 자리를 맡은 웹 작업자가 40줄을 완료로 정리(보고됨 84→44). 시험 `test_task_tab_rows_reported_rows_go_to_teacher_sections_and_last_reply_is_not_review`.
- **→ 노하우**: `KNOWHOW.md` §5 '작업 탭' 줄에 합침.
- **관련 파일**: `task_board.py`, `work_board.py`, `chrome_profiles.py`, `test_task_board.py`, `test_work_board.py`, `test_chrome_profiles_ui.py`

### ISSUE-144: 크롬 프로필 매니저 ↔ VS Code 오가는 단축키 (2026-12-18, 선생님 "크롬프로필과 vscode의 단축키도 있으면 좋겠다 … 오른쪽 컨트롤 시프트 ~ 과 컨트롤 시프트 탭은 어떤가")
- **상태**: 🟡 코드·시험 끝 — 선생님 실제 단축키 확인 대기
- **정한 것**:
  - **기본 단축키 `RCtrl+Shift+` (`오른쪽 Ctrl + Shift + ~`)** 하나로 오감. 매니저가 맨 앞이면 가장 최근에 쓴 VS Code(`Code.exe`, Z 순서 첫 번째, 최소화면 되살림) 창을 앞으로, 아니면 매니저를 앞으로(`showNormal`·`raise_`·`activateWindow`·`activate`).
  - **`Ctrl+Shift+Tab` 은 쓰지 않음**: Chrome·VS Code 모두 '이전 탭' 단축키라 전역으로 가로채면 두 프로그램에서 탭 이동이 막힘. 왼쪽 `Ctrl+Shift+\`` 도 VS Code '새 터미널' 단축키라 **오른쪽 Ctrl** 일 때만 가로챔.
  - 설정 `hotkeys["app_switch"]`(기본 `"RCtrl+Shift+\`"`): 빈 값이면 끔, `RCtrl` 이 아닌 일반 조합(예: `"Ctrl+Alt+Q"`)을 적으면 기존 `RegisterHotKey` 길로 등록.
- **한 일**:
  - `chrome_profiles.py`: `DEFAULT_HOTKEYS["app_switch"]`, `HOTKEY_IDS["app_switch"]`, `parse_hotkey` 백틱/물결(`VK_OEM_3`) 지원, 순수 판정 `is_app_switch_key(vk, rctrl, shift, alt)`·`is_rctrl_app_switch_hotkey`, 저수준 키보드 훅(`SetWindowsHookExW(WH_KEYBOARD_LL)` — `VK_OEM_3` 눌림 + `GetKeyState(VK_RCONTROL)` + Shift + Alt 안 눌림일 때만 1 반환으로 삼키고 `QTimer.singleShot(0, switch_app_focus)` 예약, 나머지 키는 즉시 `CallNextHookEx`, 끌 때·`closeEvent` 에 `UnhookWindowsHookEx`), `vscode_windows()`·`recent_vscode_window()`·`switch_app_focus()`(VS Code 없으면 상태 표시줄 안내)·`show_manager()` 구현.
  - `conftest.py`: `offscreen` 시험에서 실제 저수준 훅이 걸리지 않게 `_install_keyboard_hook`·`_uninstall_keyboard_hook` 자동 대역.
  - `side_bar.py`·`SKILL.md`: `HOTKEY_LABELS`·`hotkey_sheet_lines`(Alt 안내 표)와 단축키 표에 `오른쪽 Ctrl+Shift+\` — 매니저 ↔ VS Code` 추가.
- **시험**: `test_app_switch.py` 5 passed(`is_app_switch_key` 5경우, 훅 콜백 비대상 키 즉시 통과·삼킴, Z 순서 VS Code 선택·상태 표시줄 안내·매니저 보이기, 빈 값/`Ctrl+Alt+Q`/`UnhookWindowsHookEx`, `hotkey_sheet_lines`), `test_side_bar.py` 18 passed, `test_window_slots.py` 7 passed, `test_code_run.py` 10 passed(`offscreen`, 실제 훅·창 미실행).
- **12-18 밤 선생님: "키보드가 컨트롤과 한자가 같이 되어있는데 한자와 오른쪽 시프트와 ~ 이면"** → 기본값 `Hanja+RShift+`\``. 한자 키(`VK_HANJA`)는 누르자마자 뗌 신호가 같이 오는 키보드가 많아 '누르고 있음' 또는 '1초 안에 눌렀음'(`HANJA_RECENT_SEC`)을 누름으로 봄, 오른쪽 Ctrl(`VK_RCONTROL`)로 잡히는 키보드도 같은 키로. 오른쪽 Shift 는 `VK_RSHIFT`. 옛 값 `RCtrl+Shift+\`` 도 그대로 동작(`app_switch_spec`). 한자 키 자체는 삼키지 않음 — 한글 입력 중이면 한자 변환 창이 뜰 수 있음.
- **12-18 밤 선생님: "단축키 따로 어디 정리잘해다오"** → `README.md` 를 단축키 모음으로 새로 만듦(어디서든·매니저 안·바꾸기·안 쓰기로 한 키), SKILL.md 단축키 줄에서 링크.
- **12-18 밤 선생님: "단축키는 하나씩 해야지 좋은 것 같다. 한자시프트 물결 그거는 차라리 매니저만 하자."** → 오가기 대신 **매니저 앞으로만**(`switch_app_focus` = `show_manager`). VS Code 로 가는 키는 따로 정할 때(`recent_vscode_window` 남겨 둠). Alt 안내 표 '매니저 앞으로'.
- **총괄 검토(12-18)**: 훅 안에서 `GetKeyState` 는 다른 프로그램이 앞일 때 낡은 값을 줌 → `GetAsyncKeyState`. 누르고 있으면 자동 반복 keydown 으로 창이 번갈아 튐 → 뗄 때까지 한 번만(반복·keyup 삼킴). 시험 5·6단계 추가.
- **12-22 '키가 안 됨'(ISSUE-181)**: 확인 신호 0번 · 그날 화면 1초 넘는 멈춤 8번(최대 6.4초) — 훅을 화면 스레드에 걸어 Windows 가 조용히 뗐을 것. 훅을 전용 스레드(`_KeyboardHookThread`)로 옮기고 2분마다 다시 걸게 함. 공유 설정 값은 아직 옛 `RCtrl+Shift+\``(한자 키도 같은 키로 받아들임 — 그대로 둠).
- **→ 노하우**: `KNOWHOW.md` §5 단축키 줄에 합침.
- **관련 파일**: `chrome_profiles.py`, `side_bar.py`, `conftest.py`, `test_app_switch.py`, `SKILL.md`

### ISSUE-142: '작업' 탭에서 할 일 없는 계정에게 시키기 — 아무나·골라서, 없으면 미분류 계정을 준비해서 (2026-12-18, 선생님 "추후에 할일 별로 보기에서 우클릭해서 대기계정에게시키기-골라서 혹은 아무나 - 메뉴가 되고 그러면 같은 그룹의 할일 없는 계정에게 그 일을 시키면 좋겠다. 혹은 미분류된 계정에게 그그룹에 프로젝트 만들고 지침복붙해넣고 알맞은 커넥터 연결시키는 것까지 해서 자동화해서 시키는 것도 좋겠고")
- **상태**: 🟡 1단계 코드(12-18 밤, 안티그래비티) — 선생님 실제 확인 · 2단계(미분류 준비)는 ISSUE-124 실제 실행 뒤
- **12-19**: 2단계의 작업반장 쪽 길은 util-worker-foreman ISSUE-059 `recruit <그룹>`(미분류 고르기 → `new_profile.py setup` → 기록·👀 보고). 매니저 우클릭 '미분류 계정 준비해서 시키기'는 아직.
- **지금**: 작업 탭 '❗ 안 잡음' 줄 우클릭 `맡기기…`(`assign_task_row`→`assign_item`→`AssignDialog`)는 그 그룹의 **열린** claude 창(`assign_windows`)에만 맡김. 닫혀 있거나 일이 끝나 쉬는 계정은 고를 수 없고, '누가 비었나'는 사람이 판단.
- **안**
  1. 우클릭 `🙋 할 일 없는 계정에게 시키기 ▸ 아무나(추천: <이름>) / 골라서 ▸ <계정 목록>` — 같은 그룹에서 일시 중지·사용량 대기 아님, 답하는 중 아님, 지금 대화가 끝났거나(`recommend_action` new) 창이 닫힌 계정. 닫힌 계정은 열고 창이 뜨면 그 그룹 프로젝트 새 대화로 맡김(기존 `run_assign` 길).
  2. 그룹에 빈 계정이 없으면 `미분류 계정 준비해서 시키기…` — `new_profile.py setup <번호> --group <그룹>`(ISSUE-124: 로그인·프로젝트·지침·그룹 옮기기·커넥터 안내) 뒤 1번으로. 커넥터 OAuth 는 선생님 화면(👀).
- **1단계(12-18)**:
  - `Manager.idle_accounts(group, item_key, title)`: `group_profile_keys` 에서 메모·제외·일시 중지(`is_hard_pause`)·미래 사용량 대기(`pause_of`)·답하는 중/보낸 뒤 대기/일시 중지·질문으로 끝난 창(❓/`look`)을 빼고, 열린 끝남(`끝남 — 새 대화로`) > 창 닫힘(`창 닫힘 — 열어서`), 작업 번호·제목 낱말 최근 대화 경험 우선, 오래 쉰 순으로 정렬해 반환.
  - `on_task_tree_menu` · `assign_to_idle_account` · `_check_pending_idle_assign`: '❗ 안 잡음' 줄 우클릭에 `🙋 할 일 없는 계정에게 시키기` 하위 메뉴(`아무나 (추천: <이름> — <why>)`·구분선·후보별 메뉴, 후보 없으면 비활성 안내 줄)를 추가하고, 열린 계정은 그 `hwnd` 로 바로 `AssignDialog` 확인 창(`assign_item(..., target_hwnd=hwnd)`)을, 닫힌 계정은 `open_profiles([key])` 뒤 60초 타이머로 창이 뜨면 같은 확인 창을 띄우며(미리 같은 작업을 맡기는 중이면 '또 맡길까요?' 확인 유지), 끝내 안 뜨면 상태 표시줄·`automation_log("맡기기", …)` 에 `'창이 안 떠 못 맡김'` 기록.
  - 시험: `test_chrome_profiles_ui.py` 신규 2건(`test_idle_accounts_filter_and_sort`, `test_task_tab_idle_assign_menu_and_dispatch`) 포함 UI 시험 통과(`offscreen`, 대역 사용).
- → 노하우: `KNOWHOW.md` §5 '작업 탭' 줄에 합침(열린 끝남 > 닫힘·경험 낱말·오래 쉰 순 정렬, 닫힌 계정 60초 타이머 뒤 `AssignDialog`)
- **관련 파일**: `chrome_profiles.py`(`idle_accounts`·`assign_to_idle_account`·`_check_pending_idle_assign`·`assign_item`·`assign_task_row`·`on_task_tree_menu`), `test_chrome_profiles_ui.py`, `new_profile.py`(`setup`, 2단계 예정)

### ISSUE-141: 시킨 일을 다 끝낸 클로드 웹 계정을 알아보기 — 대화를 읽어 '끝남'으로, 대화 제목에도 (2026-12-18, 선생님 "시킨일을 다한 클로드 웹 계정을 잘 판별하면 (대화를 분석해서 대화제목에 완료를 붙인다던지...) 좋겠다")
- **상태**: 🟡 코드(12-19, 안티그래비티) — 선생님 실제 확인(12-19 11:13 판정 원인 반영)
- **12-19 원인 확인 (`look_report.md` · `automation.log` · `state/2026-12-19.jsonl` · 공유 `config.json` 읽기)**:
  - **169 · Edge · 개인 · Edge · 애플 학생**: `status="끝남"` 이지만 `kind_note="답이 끝남"`, `rec="continue"`(`→ 이어서 · ✅ 대기`) — `reply_finish_state` 가 `finished` 가 아니어서 원래 `✅` 를 붙일 대상이 아님. **샤한**: `kind_note="시킨 일 끝남 — PR 올림"`, `rec="new"`, 제목 끝 `✅` 정상.
  - **175**: `kind_note="시킨 일 끝남 — 더 시키신 작업 다 끝남"`, `rec="new"` 인데 제목(`T124 287 검토 내용 합치기`)에 `✅` 가 없음. 공유 `config.json` `auto_title_done[".../90c571aa-..."]` 에 이미 `"#289 · T124 · T128 ✅"` 가 남아 있었고, `automation.log` 11:21:04·11:33:13 에 `확인 신호 — 번호 변경 따라감: #289 · T124 · T128 (ISSUE-140)` 만 찍히고 `대화 제목 자동 변경(130)` 은 0건. 까닭: ① `schedule_auto_chat_title` 이 `when_idle`/`rename_chat_from_dashboard` 성공 **전에** `auto_title_done` 에 `✅` 를 먼저 저장해 유휴 대기 시간 초과·창 닫힘·재시작·실패 뒤에도 ② 다음 호출에서 실제 창 제목 대신 `prev_done` 을 믿고 조용히 return 해 영구 누락됨. ③ 자동 제목 실패·유휴 대기 포기 로그와 제목 `✅` 부착 순간의 `confirm_signal(141, …)` 가 없었음.
  - `'일 없는 계정'` 줄 미노출은 당시 오른쪽 탭이 `'미리보기'`(`'작업'` 탭 미표시)였기 때문.
- **12-19 고친 것**:
  - `schedule_auto_chat_title`: 성공 전 `auto_title_done` 선기록 제거(10분 `_auto_title_at` 쿨다운만 유지), 실제 창 제목 끝 `✅` 와 원하는 상태가 다르면(`done_mismatch`) `prev_done` 에 막히지 않고 재시도, 대화 바뀜 시 `automation_log` 기록.
  - `rename_chat_from_dashboard` · `when_idle`: 자동 제목 `✅` 부착 성공 순간 `confirm_signal(141, …, cooldown=0)` 와 `automation_log("자동 제목 변경", …)`(성공·실패), `when_idle` 창 닫힘·1분 사용 중 건너뜀 로그 추가.
- **한 일**:
  - `REPLY_FINISH_MARKERS` · `reply_finish_state`: 마지막 답 끝 600자에서 질문(`is_asking_reply` → `asking`, 최우선)·진행형(`midway`)·끝맺음(`finished` — '다 끝났'·'마쳤습니다'·'완료했'·'합쳤어요/합쳤습니다'·'PR #N 올림/올렸'·'MR !N 올림/합침/완료'·'[상태] … 다음: 없음'·'그만둠'·'더 시키실/시키신 일'·'새로 맡을 수 있는 일은 지금 없')·모름(`''`)을 판별.
  - `recommend_action` · `work_kind` · `dashboard_card`: 마지막 답이 `finished` 면 추천을 `("new", "✅ 시킨 일 끝남 — <까닭>")`, `work_kind` `kind_note` 를 `시킨 일 끝남 — <까닭>` 으로 맞추고 `/api/state` 카드에 `finished: true` · `finish_note` 추가(기존 필드 유지).
  - `work_board._card_kind_key` · `task_tab_rows`: `finished` 카드는 제목에 '검토'·'합치기'가 있어도 `done` 으로 잡아 '할 일 없는 계정'(`idle_accounts`)에 넣음.
  - `maybe_auto_task_title` · `schedule_auto_chat_title` · `mark_chat_active_for_title`: `finished` 대화는 기존 유휴 대기·10분 제한·`manual_title_chats` 보호 경로로 제목 끝에 ` ✅` 를 한 번 붙이고(이미 있으면 생략), 그 대화에 새 일을 보내거나 다음 답이 `finished` 가 아니면 다음 자동 제목 때 ` ✅` 를 뗌.
  - `side_bar.card_line` · 트리 작업 칸(`worker_column`): 끝난 계정은 아이콘 `✅` + 풍선 `끝남: <까닭>`(기존 `❓`·`⏸`·`✍` 등 우선).
- **시험**: `test_reply_finish_state_examples`·`test_recommend_action_card_tree_and_done_title`·`test_done_title_retries_when_stale_record_or_rename_failed`·`test_card_line_finished_icon_tooltip_and_priority`·`test_task_tab_rows_finished_review_card_goes_to_idle` 추가 및 UI·띠·현황판·작업판 시험 통과.
- **→ 노하우**: `KNOWHOW.md` §5 제목 자동 변경·끝맺음 줄에 합침.
- **관련 파일**: `chrome_profiles.py`, `work_board.py`, `side_bar.py`, `test_chrome_profiles_ui.py`, `test_side_bar.py`, `test_work_board.py`

### ISSUE-140: 같은 대화에서 다음 일로 넘어가도 작업 칸·제목이 첫 일에 머묾 · 무엇을 물었는지 안 보임 (2026-12-18, 선생님 "178과의 대화에서 클로드웹은 이렇게 답하는데 크롬프로필에는 이미지처럼 표시된다")
- **상태**: 🟡 코드·시험 끝 — 매니저·띠 실제 확인 대기
- **증상**: 깃허브 그룹 178 의 대화 제목이 처음 맡긴 `PR289 검토 · T128 GitHub 레포지토리 충돌 확인` 에 머물러 있고, 같은 대화에서 PR `#293` 검토·`#294` 올림·`ISSUE-017` 점검 뒤 질문으로 끝나도 띠·트리에는 여전히 `T128 · PR289 검토 … · 질문으로 끝남 · ❓ 답변 필요` 만 보여 지금 하는 일과 물은 내용을 알 수 없음.
- **까닭**: ISSUE-130 자동 제목이 `auto_title_done[url] = True` 로 한 대화에 한 번만 바꾸고 번호로 시작하면 건너뛰며, 작업 칸(`worker_column`)·카드(`dashboard_card`)·띠(`card_line`)도 창 제목을 그대로 표시하고 `kind == "ask"` 의 물음 문장을 뽑지 않았음.
- **한 일**:
  - `latest_work_refs` · `format_work_refs` · `work_display_title`: 마지막 답(`replies`) 끝부분에서 `PR #293`·`#294`·`MR !80`·`T129`·`ISSUE-017` 꼴 번호를 중복 없이 최대 3개 뽑아, 대화 제목 번호와 다르면 `worker_column`·`dashboard_card`·띠(`side_bar.card_line`)를 최근 번호 중심(`#293 검토 · #294 · ISSUE-017`)으로 바꾸고 풍선 도움말에 `처음 일: <원래 제목>` 을 남김(같으면 그대로, `_work_row_sigs` 자연 반영).
  - `maybe_auto_task_title` · `schedule_auto_chat_title` · `rename_chat_from_dashboard`: `auto_title_done` 에 마지막으로 붙인 번호 문자열을 저장(옛 `True` 값은 '번호 모름'으로 취급해 번호가 바뀌면 한 번 다시 붙임)하고, 번호가 달라지면 기존 유휴 대기(`when_idle`)·가려진 창 안전 경로로 다시 바꿈. `manual_title_chats` 는 절대 건드리지 않고 같은 대화는 `AUTO_TITLE_COOLDOWN`(10분)에 한 번까지.
  - `extract_ask_sentence`: `kind == "ask"`(`내 답 필요`)일 때 마지막 답 끝부분의 물음 문장 하나(80자)를 뽑아 트리·띠 풍선 도움말 둘째 줄 `물음: …` 과 `/api/state` 카드 새 필드 `ask_text`·현황판 카드에 표시(기존 카드 필드 유지).
- **시험**: `test_chrome_profiles_ui.py`(`test_latest_work_refs_and_ask_sentence`·`test_work_column_and_card_follow_latest_work_and_ask_text`·`test_auto_retitle_on_work_change_legacy_true_manual_and_cooldown`)·`test_side_bar.py`(`test_card_line_ask_text_and_first_title_tooltip`) 추가 및 기존 UI·띠·현황판 시험 통과.
- **→ 노하우**: `KNOWHOW.md` §5 제목 자동 변경 줄에 합침.
- **관련 파일**: `chrome_profiles.py`, `side_bar.py`, `dashboard.py`, `test_chrome_profiles_ui.py`, `test_side_bar.py`

### ISSUE-139: 메인 화면 — 창 수 칸이 안 보임·오른쪽 패널을 왼쪽으로 못 끎·메인 트리 스크롤 렉 (2026-12-18, 선생님 "크롬프로필 창 수가 표시가 안 되며, 작업 쪽 열이 있는 창이 왼쪽으로 더 가지질 않으며, 메인 쪽에서 스크롤할 때도 버벅인다.")
- **상태**: 🟡 코드·시험 끝 — 매니저 실제 확인 대기
- **원인(잰 수치)**:
  1. **창 수 칸**: `Tree` 1열('창') 기본 폭이 `34px` 이고 최소 폭 하한이 없어 숫자·헤더가 잘렸으며, `sync_windows` 가 프로필 행만 갱신하고 그룹(미분류·기타 브라우저 창 포함) 합계를 적지 않았음. `rebuild_tree` 뒤 `sync_windows` 가 변화 없음이면 1열이 비는 구멍도 있었음.
  2. **오른쪽 패널 폭**: 왼쪽 아래 설정 격자(`checks`, `1644px`)·설정 줄(`settings`, `726px`)·도움말(`help_text`, `864px`)·위 단추 두 줄(`buttons`, `546px`) 때문에 `left.minimumSizeHint().width()` 가 **1662px** 로 커서 가운데 나눔 막대를 왼쪽으로 끌 수 없었음.
  3. **메인 트리 스크롤 렉**: 큰 견본(프로필 40개·창 30개·그룹 6개) `cProfile` 기준 `monitor()` 1회 **20.57ms** (`refresh_work` 14.66ms, `update_pause_summary`→`paused_windows`→`sort_key` 5.06ms — `profile_items()` 1,550회·`QTreeWidgetItem.data()` 140,900회, 매초 모든 줄 `setText`/`setIcon`/`setToolTip`·`tray.setToolTip` 호출 + `ProfileNameDelegate._has_any_tag()` 셀 그리기마다 전체 트리 순회 + `CAPTURE_BUDGET = 0.15` 로 미리보기 탭이 꺼져 있어도 최대 150ms 캡처 + `attach_taskbar_group` 매초 COM 속성 설정). `sync_config_from_disk()` 는 5초마다 `check_writer()` 가 `config.json` SHA-1 을 매번 다시 읽음(**3.42ms**).
- **한 일**:
  - ① **창 수 칸**: `WINDOW_COL_MIN_WIDTH = 44` · `WINDOW_COL_DEFAULT_WIDTH = 48` 로 키우고, 5열 구성이 바뀌지 않아 `tree_columns.version = 2` 는 그대로 두어 사용자의 다른 열 순서·너비를 유지한 채 `restore_tree_columns()` 와 열 너비 조정 시 1열 최소 폭만 강제. `update_window_counts()` 로 창 목록 변경·그룹 이동·삭제·트리 재구축 때만 프로필과 그룹(미분류·기타 브라우저 창 포함)의 열린 창 합계를 갱신(0 이면 빈칸, 메모 계정은 `-` 유지, 변화 없으면 `setText` 미호출).
  - ② **왼쪽 패널 폭**: 위 단추 두 줄은 `_FlowLayout` 으로 좁을 때만 줄바꿈하고, `settings`+`checks` 는 가로 스크롤만 쓰는 `_HScrollArea`(원래 격자 모양·세로 높이를 그대로 유지해 화면 변화 최소)로 감싸며, `help_text` 에 `setWordWrap(True)` 를 켜 `left.minimumSizeHint().width()` 를 **1662px → 174px** 로 축소(약 400px 까지 줄이기 가능). 나눔 막대 위치는 `QSettings("MySkills", "ChromeProfilesManager")` `splitter_sizes` 로 저장·복원.
  - ③ **UI 멈춤 계측 및 최적화**: `Manager.timed(name, fn)` 으로 주요 타이머·작업자 완료 콜백(`monitor`·`config_sync`·`task_tab`·`scan_start`·`watch`·`spent_schedule`·`board_done` 등)을 감싸 **80ms** 초과 시 `automation_log("UI 멈춤", [f"{name} {ms:.1f}ms"])`(같은 이름은 1분 1회). `refresh_work` 에 틱 단위 창/제목 캐시(`_tick_cache`)와 행 서명(`_work_row_sigs`) 비교를 넣어 변화 없는 줄의 Qt 갱신을 건너뛰고, `Tree.has_any_tag()` 캐시, `paused_windows`/`reorder_thumbs` 의 `profile_order` 1회 계산, `attach_taskbar_group` 신규 창만 적용, 미리보기 탭 비활성 시 `capture_some` 은 감시 창만(`CAPTURE_BUDGET = 0.04`), `tray.setToolTip`·버튼·미리보기 줄 변경 시만 갱신, 메인 트리 휠 1.5초 유예(`_main_tree_scroll_at`), `sync_config_from_disk`·`check_writer` 는 `config.json`/`writer.json` 수정 시각(`mtime_ns`)·크기가 같으면 읽기·해시 생략.
- **전후 수치(큰 견본 40프로필·30창·6그룹)**: `monitor()` `cProfile` **20.57ms → 7.80ms**(실측 wall-clock **2.54ms**), `sync_config_from_disk()` **3.42ms → 0.55ms**, `left.minimumSizeHint().width()` **1662px → 174px**.
- **시험**: `test_chrome_profiles_ui.py` 신규 4건 + 기존 UI 시험 통과.
- → 노하우: `KNOWHOW.md` §5 줄에 합침
- **관련 파일**: `chrome_profiles.py`(`_FlowLayout`·`_HScrollArea`·`Tree.has_any_tag`·`timed`·`update_window_counts`·`restore_tree_columns`·`refresh_work`·`monitor`·`sync_config_from_disk`·`check_writer`), `test_chrome_profiles_ui.py`

### ISSUE-138: '작업' 탭에서 완료로 적기 — 저장소 작업표 그 줄만 바꿔 main 에 (2026-12-18, 선생님 "응 완료로 적기도")
- **상태**: 🟡 코드·시험 끝 — 매니저 실제 확인 대기
- **한 일**:
  - `task_done.py`: `mark_done_line(md, tid, stamp)` 로 `parse_tasks` 와 같은 머리줄 위치 탐색으로 해당 번호 줄의 '상태' 칸만 `완료(선생님 확인 MM-DD HH:MM)` 로 바꾼다(my-skills `P · 열림` 은 등급 유지, 옵시디언 상태 뒤 '작업자' 칸도 유지, 없거나 이미 끝난 상태면 `ValueError`). `mark_done(repo, tids, stamp, tasks_path, retries=3)` 은 `data_dir()` 아래 임시 detached worktree(`origin/main`)에서 해당 줄만 교체하고 한 커밋(`docs: … 완료 (선생님 확인, 크롬 프로필 매니저)`)으로 `origin/main` 에 push 한다.
  - `chrome_profiles.py`: `task_tree` 에 `ExtendedSelection`(기존 클릭·펼침 동작 유지)을 켜고, `on_task_tree_menu` 에서 저장소 연결 그룹의 T 번호·미완료 줄에 `✅ 완료로 적기…`(여러 줄 고르면 모두), 접힌 칸 줄(`🧪 합침·실제 확인만`·`👀 선생님 확인` 등)에 `✅ 이 칸 모두 완료로 적기…`(`MarkDoneSelectDialog` 모두 체크 상태로 열어 제외 가능)을 띄운다. 확인 창(저장소·번호·새 상태·"저장소 main 에 바로 올립니다") 뒤 `TaskDoneWorker` 스레드에서 실행하고, 끝나면 상태 표시줄·`Popup`·`automation_log("완료로 적기", ...)` 와 `read_task_board(group)` 으로 그 그룹 작업표만 즉시 다시 읽는다.
- **안전**: 선생님 작업 폴더(`repo`)의 현재 브랜치·미커밋·추적 안 된 파일은 건드리지 않음. 파일을 통째로 다시 쓰지 않고 대상 줄의 상태 칸만 바이트·CRLF/LF 그대로 교체. push 거절 시 `fetch` + `reset --hard origin/main` 뒤 최대 3회 재시도(그사이 이미 완료된 번호는 `skipped` 로 빼고 계속). 성공·실패 모두 `finally` 에서 `worktree remove --force` + `prune`.
- **시험**: `test_task_done.py` 6 passed (`mark_done_line` HomePage·my-skills 등급·옵시디언·예외, `mark_done` 바이트/CRLF/LF/작업폴더 무변경/원격 push 충돌·같은 줄 경합/실패 시 worktree 정리, offscreen 매니저 메뉴·다중선택·칸 체크목록·확인 창 거절·비동기 실행·즉시 다시 읽기·기존 클릭 유지).
- → 노하우: `KNOWHOW.md` §5 '작업 탭' 줄
- **관련 파일**: `task_done.py`, `chrome_profiles.py`(`TaskDoneWorker`·`MarkDoneSelectDialog`·`on_task_tree_menu`·`confirm_and_mark_done`·`read_task_board`), `test_task_done.py`

### ISSUE-137: 매니저 '작업' 탭을 완전히 작업 중심으로 — 안 잡은 일·끝낸 사람, 일 없는 계정은 한 줄로 (2026-12-18, 선생님 "크롬프로필 작업별로 보기를 그룹별로 한 것은 좋은데 여기는 완전 작업 우선으로 해야 하는데 미분류된 애들은 왜 프로필별로 보이는지.. 그리고 완전 작업 중심이어야 하는데 프로필이 잡은 작업만 보이는 것 같아서 아쉽네. 프로필이 안 잡았으면 안 잡았다고 뜨고, 완료되었으면 또 완료된 것들은 최근에 누가 완료되었는지 등")
- **상태**: 🟡 코드·시험 끝 — 선생님 실제 '작업' 탭 확인 대기
- **12-18 밤 T116 이 '❗ 안 잡음'**(선생님 캡처 — 깃허브 ❗18 중): 작업표 「R · 완료」인데 `task_board.parse_tasks` 가 '끝난 기준' 칸(`①~⑤, 전체 시험 통과`)을 상태로 읽음. 할 일 글 안의 `|` 로 칸이 하나 늘어 머리줄 '상태' 칸 번호가 밀림. 고침: 머리줄보다 칸이 많으면 늘어난 칸을 할 일 글에 붙여 오른쪽 칸을 맞춤. 시험 `test_parse_tasks_row_with_pipe_inside_text_reads_status_from_right`.
- **12-18 밤 끝난 일이 진행 줄로 남음**(선생님 "할일 목록에서 끝난 일인데 잘못 표시하는 것 같아서 … 할일목록을 잘 받아오기가 안된다는 뜻", 캡처 `T128 · PR289 검토 · … · 질문으로 끝남 · 178 · ❓ 답변 필요`): 작업표는 제대로 읽음(깃허브 완료 99, T128·T124 「완료」). 까닭은 `task_tab_rows` 의 카드 줄 — 대화 제목에서 뽑은 번호가 이미 끝났어도 ① 대화가 ❓ 질문으로 끝나면 그 번호로 진행 줄을 다시 열고 ② 제목 낱말 '검토'·'합치기'만으로 검토·합치기로 잡아(`_card_kind_key`) 끝난 처리(`idle`·`done` 만)를 비켜 감. 고침: 끝난 번호(`done_nos`)를 단 카드는 살아 있는 일(질문·명령·답하는 중)이 있을 때만 번호를 떼고 `T128 끝남 · 같은 대화에서 이어진 일` 줄로, 나머지는 할 일 없는 계정으로. 시험 `test_task_tab_rows_done_task_chat_does_not_reopen_row`. 그 대화가 지금 무슨 일인지(#293·#294)·무엇을 물었는지는 ISSUE-140.
- **까닭**: `refresh_task_tabs` 가 ① 맡김표 할 일(`state["todos"]`) 줄 뒤에 ② 그 할 일에 안 나온 **프로필 카드마다 한 줄**을 붙여 미분류 179~198·178 등이 모두 `181 · 💤 · 빈 창·닫힘` 으로 나열되고, 저장소 작업표(`TASKS`)에만 있어 아무도 안 잡은 일(`❗ 안 잡음`)과 최근 완료(`✅ 끝남`)가 빠졌다.
- **한 일**:
  - `work_board.task_tab_rows(group, todos, history, now)`: 작업표(`task_history`)·맡김표 할 일(`todos`)·카드를 같은 T 번호로 한 줄로 합치고(제목·상태는 작업표, 잡은 사람·소식·kind 는 맡김표/카드), T 번호 없는 할 일(`투자사고`·`MR50 검토 …`)도 포함한다. 아무도 안 잡은 일은 `who=""`·`❗ 안 잡음`, 정렬은 선생님 할 것(`❓·🔍·🔀·⌨·⏸`) → `✍ 답하는 중` → `❗ 안 잡음` → `🔒 잠김` → 나머지(같은 칸 안은 T 번호 순). 끝난 지 5일 안 일은 최근 순으로 `✅ 누가 · MM-DD HH:MM`(+ 5일 지난 `older_done` 개수), 일 없는 계정은 `idle_accounts` / `idle_cards` 로 분리.
  - `Manager.refresh_task_tabs`: 그룹 제목 요약(`홈페이지  ❓1 🔍1 ❗3 · ✅2`, 0 제외) + `open` 줄 + 기본 접힘 하위 줄 `✅ 끝남 (5일) n개`(끝에 `… 5일 지난 n개`)·`💤 일 없는 계정 n개`(클릭하면 기존 `side_bar_activate` 로 프로필 열기). 미분류·크롬프로필 미배정도 같은 규칙이며, `UserRole + 1` 키로 3초 새로고침에도 그룹·하위 줄 펼침·스크롤을 유지한다.
  - `Manager.on_task_tree_menu` · `assign_task_row`: `❗ 안 잡음` 줄 우클릭 → `맡기기…` 로 기존 `AssignDialog`(`assign_item`, ISSUE-048) 실행.
- **시험**: `test_work_board.py`(병합·안 잡은 일·정렬·5일 경계·합친 사람·일 없는 계정·T 번호 없는 할 일) + `test_chrome_profiles_ui.py`(offscreen `qapp` 으로 그룹 요약·하위 줄·미분류·펼침 유지·클릭·우클릭 맡기기).
- **2차(12-18 저녁)**:
  - **원인**: HomePage `docs/TASKS.md` 143개 상태가 `선생님` 56·`완료` 41·`제안` 30·`보류` 14·`진행` 2인데 `task_tab_rows` 가 `선생님`을 전부 ❓ `ask`, `제안`·`보류`·`대기`를 전부 `❗ 안 잡음`으로 펼쳤고(`❓58 … ❗33`), `refresh_task_tabs` 가 3초마다 트리를 통째로 비우고 ~150줄을 다시 그려 스크롤 렉이 생김.
  - **한 일**: ① `work_board.task_tab_rows` 에 `TEACHER_HEADS`·`PROPOSAL_HEADS`·`HOLD_HEADS` 와 `DONE_DAYS=3`·`DONE_MAX=10` 을 두고 `teacher`(날짜 최신→큰 번호, 카드 ❓ 등 활성 상태면 펼친 줄)·`proposal`(큰 번호 먼저)·`hold` 칸을 분리하고 `done` 은 3일·최대 10개 초과분을 `older_done` 으로 넘김(`task_board.status_head` 사용, `P · 열림` 유지). ② `Manager.refresh_task_tabs` 는 그룹 제목 요약을 `open · 👀n 💡n ✅n`(0 제외)로, 접힌 칸(`👀 선생님 확인 n개`·`💡 제안 n개`·`⏸ 보류 n개`·`✅ 끝남 n개` + `… 더 지난 n개`·`💤 일 없는 계정 n개`)으로 나누고, 그룹·줄 서명(hash)이 같으면 트리를 건드리지 않으며 바뀐 그룹만 `takeChildren` 교체(`setUpdatesEnabled(False)...True`), 휠·스크롤바 움직임 1.5초 안에는 건너뛰고 50ms 초과 시 `automation_log` 기록.
  - **시험**: `test_work_board.py`·`test_task_board.py`·`test_chrome_profiles_ui.py` 로 홈페이지 꼴 칸 분리·❓ `선생님` 펼친 줄·3일/10개 경계·`P · 열림`·서명 동일 시 미재생성·바뀐 그룹만 교체·휠 1.5초 건너뛰기·50ms 초과 로그 확인.
- **3차(12-18 밤)**:
  - **실제 기록·cProfile**: 선생님 PC `automation.log` 에 `작업 탭 계산 느림 414.6ms (그룹 6개, 갱신 0개)` 가 3초마다 144번 기록됨. 큰 견본(그룹 6개·작업 150개·카드 40개·할 일 30개·열린 창 20개) `cProfile`(10회) 결과 첫 호출 140.15ms, 변화 없음 평균 **196.76ms** — 상위 무거운 곳은 `work_board.task_tab_rows` 1.139s(`_find_card_for` 0.857s·`_extract_task_no` 0.770s, `known_ids` 마다 `re.search`+`re._compile`), `dashboard_state` 0.812s(`board_task_history` 0.609s → `task_board.task_history` 0.582s → `_tid_match` 0.391s, 73,500회 `re.search`+`re._compile`).
  - **한 일**: ① **선제 계측·최적화**: `refresh_task_tabs` 50ms 초과 로그에 단계별 ms(`state / history / rows / sig / tree`) 함께 기록. `work_board._extract_task_no`·`task_tab_rows` 와 `task_board.task_history` 가 모듈 수준 컴파일 정규식 + 카드/이력/일지 사전 색인(O(1) 조회)을 쓰게 바꾸고, `side_bar.py` 도 정규식 모듈 컴파일 + `todos_by_key` 사전 색인 적용. ② **판 번호·캐시**: `Manager.task_boards_ver`(읽기·연결 해제 시 +1) + 그룹별 카드·할 일·이력 요약으로 `board_task_history`·`task_tab_rows` 결과 캐시, `Manager.recent_dashboard_state(2.0초)` 를 `refresh_task_tabs` 와 `SideBar._read_state`(서버 꺼짐 시)가 함께 재사용. ③ **'선생님' 칸 나누기**: `work_board.merged_waiting_check`(상수 `MERGED_CHECK_WORDS`: `합침`·`합쳐`·`병합`·`main 직접`·`배포`, `합쳐야/주/달`·`병합/배포 전/예정/필요/요청` 등 미래형 제외, `합칠`·`합치기`는 False) 로 `teacher_check`(`🧪 합침·실제 확인만 n개`)와 `teacher_decide`(`👀 선생님 결정·처리 n개`) 분리, 그룹 제목 요약 `🧪n 👀n`, ❓ 카드 합침 일은 줄 끝에 `· 🧪 합침됨` 부착.
  - **전후 시간(큰 견본)**: 첫 생성 140.15ms → **14.98ms**(판 변경 재계산 평균 **11.83ms**), 변화 없음 196.76ms → **2.90ms**(state 만료·이력/줄 캐시) / **1.39ms**(state 캐시 히트).
  - **시험**: `test_work_board.py`·`test_task_board.py`·`test_side_bar.py`·`test_chrome_profiles_ui.py` 147 passed(단계별 ms 로그, 캐시 미호출·`task_boards_ver` 변경 재계산, 큰 견본 <100ms/<20ms 및 ≤1/5, `merged_waiting_check`, 칸 분리·`· 🧪 합침됨`, 띠 `recent_dashboard_state`).
- → 노하우: `KNOWHOW.md` §5 '작업 탭' 줄
- **관련 파일**: `work_board.py`(`task_tab_rows`·`merged_waiting_check`·`MERGED_CHECK_WORDS`), `task_board.py`(`task_history` 사전 색인), `side_bar.py`(`_read_state`·`group_summary`), `chrome_profiles.py`(`recent_dashboard_state`·`board_task_history`·`refresh_task_tabs`·`_task_tree_build_group`·`task_boards_ver`), `test_work_board.py`, `test_side_bar.py`, `test_chrome_profiles_ui.py`

### ISSUE-117: ChatGPT 262 학교 구글 계정 로그인·돌리기 — '다시 만나 반갑습니다' 창·구글 계정 고르기 (2026-12-17)
- **경위**: 선생님 결정(12-17) "262 로 시작하는 계정은 ChatGPT 다 될 것" — 메모 계정은 자동 로그인(IMAP)이 Nate 하나뿐이라 하루 약 3장에 묶였음. 9224 크롬에 구글 로그인(`accounts.google.com/AddSession` → `#identifierId` 가 **보인 뒤** `Input.insertText` → `다음` → 보이는 `input[name=Passwd]` → `다음` → `myaccount.google.com`, 비밀번호 중앙 .env `UTIL_AI_DELEGATE__GOOGLE_PW`)을 해 두면 `login --google --account <메일>` 이 들어감. 구글은 자동화 크롬을 막지 않았음.
- **증상**: 두 번째 계정부터 `NEED_LOGIN: Google 로 계속하기 단추를 찾지 못했습니다` / `NEED_LOGIN: Google 로그인 시간 초과`.
- **원인**: ① 앞 계정을 기억한 `다시 만나 반갑습니다 — 계속하려면 계정을 선택하세요` 창이 떠서 `Google 계정으로 계속` 단추가 안 보임 ② 구글 `계정을 선택하세요` 화면에서 바깥 `li` 를 눌러 안 넘어감 — 눌리는 칸은 `[data-identifier]`.
- **해결**: `_try_google_login` 이 12초 동안 `Google 계정으로 계속` 을 찾으며 그 사이 기억 카드가 요청 계정이면 그것, 아니면 `다른 계정으로 로그인`(`_pick_saved_or_other_account`), 구글 고르기는 `[data-identifier]` 값이 요청 메일과 같은 것만. 실측: 262a165(그림 4장 뒤 한도 `내일 AM 11:15`) → 262a166 로그인 완료.
- **알게 된 것**: 학교 계정은 무료라도 한 번에 4장쯤(약 20초/장) 만들고 한도 글이 `지금은 이미지 생성 한도를 모두 사용했습니다 … 내일 AM 11:15에까지` 로 다름(한도 규칙에 걸림).
- **남은 것**: 구글 로그인·`--accounts 262` 돌리기를 도구 안으로(지금은 총괄 scratchpad `google_signin.py`·`rotate_262.py`) — 브랜치 `fix/chatgpt-google-login` 지시문.
- → 노하우: KNOWHOW.md `웹 CDP 자동화` ChatGPT 그림 일괄 줄

### ISSUE-116: ChatGPT 웹 그림 한도 판별·견본 그림 오인·계정 전환 및 순환(chatgpt_web.py) (2026-12-17)
- **증상(12-16 `yi2131`, 무료 계정)**: 3장 생성 뒤 입력칸 아래에 `이미지 0장을 더 생성할 수 있습니다. 사용량이 재설정되는 오후 2:58까지 기다리거나 업그레이드해 더 많이 생성하세요.`가 떴으나 도구(`chatgpt_web.py`)가 한도로 알아보지 못하고 600초 대기 후 코드 `2`로 종료(`chatgpt-20261216-151636-failure.png`), 다른 시도는 `/images/` '인기' 모음의 꽃·벌 견본 그림(`97559 bytes, 1024x737`)을 4번 연속 저장(코드 `0`).
- **원인**:
  - 한도 정규식이 최신 한국어·영어 문구(`이미지 0장을 더 생성할 수 있습니다`·`사용량이 재설정되는`·`0 images remaining`·`limit resets`)를 못 잡았고, 반대로 `\blimit\b`·`한도`가 너무 넓어 지시문에 섞이면 오판할 위험이 있었으며, 대화가 시작되지 않아도 600초를 다 기다렸다.
  - 이미지 후보 필터가 `main`을 허용해 `/images/`의 `promptworks` 견본 카드를 잡았고 `/c/...` 전환 확인·이전 저장 중복 차단이 없었다.
  - 12-17 실측에서 ChatGPT `/images/`→`/c/...` 생성 결과 화면은 `[data-message-author-role="assistant"]`가 아니라 `BUTTON[data-testid="generated-image-preview"]`·`DIV[data-testid="generated-image-gallery"]`(`blob:` URL)를 쓰며, 로그아웃 후 재로그인 시 `"다시 만나 반갑습니다 / 다른 계정으로 로그인"` 모달이 뜬다.
- **한 것**:
  - 한도 판별: 한국어·영어 한도·재설정 시각 문구를 추가하고 넓은 `\blimit\b`·`한도`는 제거, 입력칸 둘레·알림 영역(`_COLLECT_NOTICE_JS`)과 지시문을 뺀 답글(`check_page_errors`)만 검사해 재설정 시각을 포함한 코드 `4`로 즉시 종료. 보내기 뒤 `START_TIMEOUT=30초` 안에 `/c/...`나 말풍선이 안 생기면 단축 종료.
  - 결과 그림 고르기: `/c/...` 주소 확인 + `assistant`·`generated-image-preview`·`generated-image-gallery` 안의 그림만 선택(`promptworks` 견본·`sidebar`·`explore`·`template` 제외) + `validate_downloaded_image`로 10KB 미만·256px 미만·이전 실행(`chatgpt-image-history.json`)과 같은 URL/SHA-256 차단.
  - 계정 전환·순환: `login --account`가 현재 계정과 다르면 `chatgpt.com`/`openai.com` 쿠키·스토리지를 지우고 재로그인(`다시 만나 반갑습니다` 모달·재전송·비밀번호 전환 대비). `image --accounts a,b,c|memo`로 한도 시 다음 계정으로 전환하며 `chatgpt-quota.json`에 재설정 시각을 저장해 그 전에는 건너뜀.
- **시험·실제 확인**:
  - `test_chatgpt_web.py`(15건) + `test_gemini_web.py`(6건) = 21 passed.
  - 12-17 아침 기준 `yi2131` 한도는 이미 풀려 있어 `yi2131` 재로그인(`18s`) 후 `dictionary.png`(`1,644,105 bytes, 1733x907 PNG`, 24.78초) 생성·눈으로 확인 완료.
  - 메모 계정 5개 중 `yi2131@nate.com`만 IMAP이 동작하고, `lee2131m@naver.com`·`makemusicals@naver.com`·`lee2131@gyo6.net`·`yi2131@hotmail.com`은 `util-ai-delegate` 규격대로 IMAP 미지원(웹메일 필요)이며 `lee2131m` 전환 시 `"비밀번호로 계속하기"` 쪽이 `auth.openai.com HTTP ERROR 500`으로 막혀 다른 계정 자동 전환 실측은 미완료.
- **이어서(12-17 11:00)**: 합친 뒤 일괄 9번이 모두 `코드 2 — 보내기 후 대화가 시작되지 않았습니다: Think Think` — 한도 글이 입력칸 상자 **여러 겹 바깥**(견본 그림 위)에 있어 `_COLLECT_NOTICE_JS` 가 못 읽음. 코드 2라 일괄이 멈추지 않고 그림마다 30초씩 헛돎(보내지는 않아 한도 낭비 없음). 고침: 입력칸 조상을 위로 20겹까지 올라가며(대화·큰 그림이 나오면 멈춤) 글과 이웃 글을 모음 + 시작 안 됨 판정 때 입력칸 뺀 본문 전체를 한 번 더 한도 규칙으로 → 코드 4. 실제 확인: yi2131 한도 상태에서 **3초, 보내기 전 코드 4**(`오후 2:58까지`). 시험 25 passed.
- **남은 것**: 비IMAP 메모 계정(네이버·교육넷·핫메일)용 9224 CDP 웹메일 코드 읽기 연동 여부 결정.
- → 노하우: KNOWHOW.md `웹 CDP 자동화` 줄

### ISSUE-115: ChatGPT 웹 CDP 그림 생성 — 9224 전용 프로필·메모 로그인·원본 PNG 받기 (2026-12-16)
- **경위**: AIEP 3학년 도구 24개 `og:image` 제작 첫 단계로 `chatgpt.com`에 그림 지시문을 보내 원본 PNG로 저장하는 `chatgpt_web.py`(`login`·`image`·`generate_image`) 작성.
- **알아낸 것·막힌 곳**:
  - **Chrome 9224 디버깅 포트 거부**: `util-ai-delegate` 하위 환경처럼 `USERPROFILE`이 다른 경로로 덮어써져 있으면 Chrome 136+이 `--user-data-dir`를 주어도 `DevTools remote debugging requires a non-default data directory`로 9224 포트를 열지 않았다. `_chrome_env()`에서 `HOMEDRIVE+HOMEPATH`로 `USERPROFILE`/`HOME`을 복원해 해결.
  - **비로그인 판별과 모달 구조**: `chatgpt.com`은 비로그인 상태에서도 `textarea#mobile-composer-prompt`가 떠 있고, 상단 `로그인` 단추를 누르면 페이지 내 모달(`input#mobile-auth-email`, `계속`)이 열린다. `generate_image` 첫 폴링에서 페이지 로딩 중(`about:blank`) `_session_info()` 실패를 비로그인으로 오판해 `readyState === "complete"` + `chatgpt.com` 확인 후 판별하게 고침.
  - **메모 계정 IMAP 메일 코드**: `yi2131@nate.com` 로그인 시 비밀번호 대신 `auth.openai.com/email-verification`(`받은 편지함을 확인하세요`)이 먼저 떴고, Nate IMAP은 `fetch(..., '(RFC822)')`에 크기 정보만 돌려주어 `(BODY.PEEK[])`로 받아 `mail_code.code_in`으로 추출함. 로그인 직후 프로세스 강제 종료 시 쿠키가 디스크에 안 남아 `Browser.close`로 정상 종료해 유지.
  - **그림 생성 경로·원본 저장**: 일반 채팅 대신 `chatgpt.com/images/`(`div[contenteditable=true][aria-label="새 이미지 설명"]`)에서 전송해 확실히 그림 생성으로 들어가며, 기존 템플릿 썸네일(`baseline_srcs`)과 `blur(` 필터·`stop-button` 진행 중 상태를 제외한 뒤 `fetch(src, {credentials:'include'})` → base64 → PNG 저장.
- **시험**: `test_chatgpt_web.py` 8건 + `test_gemini_web.py` 6건 = 14 passed. `yi2131@nate.com` 계정으로 실제 1장 생성 확인(`test-multiply.png`, 1,872,953 bytes, 1733×907 PNG, 32초).
- **남은 것**: 무료 계정 일일/시간당 그림 생성 한도 실측(이번은 1장만 시험해 미확인), 24개 일괄 생성 시 계정 순환 연동.
- → 노하우: KNOWHOW `웹 CDP 자동화` 줄

### ISSUE-114: Gemini 웹 CDP 판독 — 화면 조작 없이 그림·PDF 맡기기 (2026-12-16)
- **경위**: 학생 답안지 스캔(반·번호만, 이름 없음)을 여러 LLM 에 읽혀 맞춰 보기로 함(선생님 결정 12-16 — 답안 그림을 제미나이 웹에 올려도 됨, 저장소에는 안 넣음). Codex·Antigravity CLI 는 다른 일에 아끼고 제미나이 웹을 주력으로. 화면 조작(마우스·포커스·클립보드)은 다른 작업자를 막으므로 9223 판독 전용 크롬을 CDP 로 뒤에서 다룬다(9222 는 나이스용).
- **한 것**: `gemini_web.py` `login`·`ask`(+ `ask()` 함수). 학교 계정 CDP 자동 로그인 됨(로그인 뒤 그 크롬은 '조직 관리 프로필'이 됨). 파일은 `Page.setInterceptFileChooserDialog` + `userGesture` 클릭 → `DOM.setFileInputFiles`(운영체제 파일 창 안 뜸).
- **마무리 시험(2026-12-16, Antigravity)**: `262a160`(`u/0`) 시작 화면 복귀는 정책 차단이 아니라 첫 사용 동의(`Gemini와 채팅하기`→`Gemini 사용`→`확인`) 미완료였으며, 동의 뒤 `/u/0/app` 입력칸 유지를 확인했다. `gemini_web.py` 에 `업로드 및 도구` 인식·`userGesture=True` `input[type=file]` 클릭·`uploader-file-preview` 첨부 확인을 보완한 뒤 `ask --account 0` 실제 판독을 20.2초에 완료했다(CSV 2줄·25문항 온전, 다른 엔진 결과와 일치, OS 파일 창·창 전환 없음; 두 번째 계정 추가는 미진행).
- **여러 계정(2026-12-16, Antigravity 262a177 — 중간에 사용량 끝, 커밋 cf47da0c 까지)**: `login --account <메일앞부분>` 이 `google.env` 계정으로 `accounts.google.com/AddSession` 을 열어 다중 로그인을 더하고 첫 사용 동의까지 자동 처리. 계정↔순번 짝은 `%LOCALAPPDATA%\my-skills\chrome-gemini-accounts.json`(지금 262a160·161·162 = u/0·1·2). `ask --account` 는 메일앞부분이나 순번 둘 다 받음. 반 PDF 묶음 판독(classmanage-exam-grader ISSUE-003)에서 계정 3개로 4번 읽기 오류 0.
- **남은 일**: 계정 더 넣기(필요할 때 `login --account`), 계정별 하루 판독 한도 실측(60쪽 반 여러 개를 하루에 돌릴 때).
- → 노하우: KNOWHOW `웹 CDP 자동화` 줄

### ISSUE-111: claude.ai Skills 계정 복사(T129) — 브라우저에 붙을 길이 없어 조사 보류 (2026-12-15)
- **상태**: 🔵 대기 — 화면 조작 길로 다시 맡길 준비(집에서)
- **경위**: 선생님 "T129 지금 코덱스 한나에 맡겨" → Codex(앱 계정) `delegate.py run --full`. 1회차는 자기 claim_task 가지에 막힘(util-ai-delegate ISSUE-015), 2회차(141초)는 브라우저 접근 호스트가 unavailable 이고 열린 Chrome·Edge 창이 NEIS·교사 화면이라 손대지 않고 멈춤(옳은 판단). 맡길 수 있는 후보 계정은 `pick` 으로 찾음.
- **원인(총괄 확인)**: 작업자 프로필은 모두 크롬 **기본 사용자 폴더** 안의 `--profile-directory=Profile N` 이다. 크롬은 기본 폴더에 원격 디버깅(CDP)을 허락하지 않으므로, 로그인된 프로필에 붙어 Skills 화면의 내부 요청을 볼 길이 지금은 없다. 매니저의 창 조작은 UIA(+3초 입력 보호)뿐이다.
- **다음 길(둘 중 하나)**: ① NEIS 9222 처럼 **따로 사용자 폴더 + 디버깅 포트**로 크롬을 하나 띄워 원본 계정을 한 번만 로그인해 두고, 거기서 요청 관찰·내려받기·올리기(대상 계정마다 그 창에서 로그인 전환은 번거로움 — 계정별 폴더가 필요할 수 있음). ② UIA 로 Skills 메뉴·파일 대화상자를 누르기(요청 규격 없이 되지만 화면이 바뀌면 깨지기 쉬움). 요청 경로를 확인하기 전에는 API 를 추측해 부르거나 계정을 가정해 올리지 않는다.
- **결정(12-15 선생님)**: ② 화면 조작으로 간다 — "왼쪽 하단 자기 이름 설정 누르고 거기서 플러그인 누르고". 막힌 건 내부 요청 엿보기(CDP)뿐이고 버튼 누르기는 막히지 않는다. 지시문을 이 길로 고쳐 둠, 집에서 다시 맡김.
- **덧**: Codex 가 SKILL.md 에 아직 없는 `skill_sync.py` 사용법을 적었으나 총괄이 뺐다(없는 명령을 쓰는 법에 두지 않음).
- → 노하우: 없음(KNOWHOW 60줄 꽉 참 — 길을 정해 실제로 되면 그때 §3 한 줄로)

### ISSUE-110: 새 대화 맡기기가 엉뚱한 프로젝트로 — 학교 보고서 일이 '깃허브 관리'에 (2026-12-15, 선생님 "프로젝트 중에 보고서 작성 프로젝트로 보내야 한다, 특화된 프로젝트를 따로 만들었다")
- **증상**: 총괄이 Edge 네이버(yi2131@naver.com)에 다면평가 자료 작성을 `new_chat`+files 로 맡김 → 그 창 그룹(깃허브)의 '깃허브 관리' 프로젝트에 새 대화가 열림. 선생님은 학교 보고서 일을 위해 '보고서 작성' 프로젝트를 따로 만들어 둠.
- **원인**: `new_chat` 은 프로젝트를 고를 수 없고, 그룹 프로젝트나 그 계정이 일하던 프로젝트(ISSUE-095)로만 간다.
- **해결**: 현황판 `new_chat` 에 `project`(이름) 칸을 더했다. 매니저는 있으면 그 프로젝트로, 없으면 전처럼 간다. 프로젝트 id 는 공유 config `project_ids[계정]` 에 있다. 그날 건은 총괄이 `navigate`(프로젝트 주소)+`type_and_send(files=)` 로 다시 보냄. 잘못 간 대화(깃허브 관리)는 남아 있음. `test_dashboard.py` 에 칸 시험.
- **덧**: 처음 보낼 때 파일은 붙었는데 글이 안 들어감(automation.log 에 '파일 첨부' 줄 없음 = 첨부는 됨, 그 뒤 초점·보내기 확인에서 실패). 다시 넣으니 됨 — 원인 못 찾음, 또 나면 볼 것.
- → 노하우: KNOWHOW §3 '글 보내기' 줄

### ISSUE-109: 번호로 새 크롬 프로필 만들기 — 로그인·계정 사진·안티그래비티 등록을 한 명령으로 (2026-12-15, 선생님 "크롬프로필 제작 기능 추가 원함 기존의 관련 스킬을 활용하고 통합하여 177과 178로 제작하고 안티그래비티 등록도 연결지어 하고 아바타는 Downloads\profile_numbers에 있는 번호로")
- **상태**: 🟢 완료 — 177(Profile 31)·178(Profile 32) 만들고 사진·안티그래비티 등록까지 확인
- **한 일**: `new_profile.py` — 계정은 admin-google-profile-picture 의 `google.env`(별칭 '학생N'), 화면 누르기는 util-ai-delegate `login_clicker.py` 방식(UIA, 프로필 앱 ID 로 창 고르기, 비밀번호는 SetValue 만)을 가져와 고쳐 씀(공용 코드 안 만듦), 안티그래비티는 `delegate.py add agy` 를 부름. 177 은 화면을 하나씩 읽으며 손으로 진행해 흐름을 찾고, 178 은 스크립트 한 번으로 끝까지(프로필 단추 → Chrome에 로그인 → 이메일·비밀번호 → 관리 안내 계속 → 새 직장 프로필 확인 → 방문 기록 동기화 나중에 → 사진 → 등록).
- **시행착오**: ① 177 때 '이 프로필에서 계속 작업' 라디오를 골랐는데 Select 가 안 먹고 기본값(새 직장 프로필)으로 확인됨 → Profile 31 이 따로 생기고 시작용 Profile 30 이 빈 채 남음. 오히려 이름이 기존 160~176 과 같아(`262a177 (sc.gyo6.net)`) 이 길을 정식으로 삼고 시작용은 끝에 지우게 함. ② 177 은 로그인 뒤 사진을 바꿔 Chrome 아이콘이 기본 글자로 남음 → 177 창을 닫고 다시 여니 받아 옴. 스크립트는 사진 저장 뒤 그 프로필 창을 닫고, 안티그래비티 등록이 새로 열 때 받아 옴(178 은 바로 바뀜). ③ 시작용 지우기를 `chrome://profile-picker/` 명령줄로 열려 했으나 새 탭만 뜸(076 과 같음) → 프로필 단추 메뉴의 'Chrome 프로필 관리'로. 빈 시험 프로필(Profile 33)을 만들었다 지워 확인. ④ 단건 `add agy` 는 남은 %를 안 읽어 매니저 칸이 빔 → util-ai-delegate 에서 `add` 도 `add-all` 처럼 읽게 고침(`_fill_agy_limits`).
- **안전**: 로그인된 프로필·이름이 겹치는 프로필은 지우지 않음, 확인 창에 시작용 이름이 보일 때만 '삭제'. 이메일·비밀번호는 출력하지 않음. 전화번호·본인 확인·비밀번호 틀림이면 그 번호만 멈춤.
- **시험**: `test_new_profile.py`(계정 찾기·다음 폴더 번호·앱 ID) 5 passed, util-ai-delegate 35 passed.
- **179(12-18, 총괄)**: 선생님 "262a179부터 크롬프로필 만드는 것 시험하며 만들면서 그걸로 해보는 것" — 막힌 것 둘: ① `google.env` 에 '학생179' 줄이 없음(계정은 학교에 있음, 선생님 "262a179부터 있잖아") → `account()` 가 다른 학생 줄이 모두 '<앞글자>N@<도메인>'·비밀번호 하나면 같은 꼴로 끝에 더하게(`school_pattern`·`add_like_others`, 꼴이 안 맞으면 안 더하고 멈춤, 값은 출력 안 함, 시험 2개). ② 번호 그림이 178까지 → 선생님이 만든 `chrome_profile_160_200_dark_bg.zip`(밝은 배경 묶음도 있음)에서 179~200 만 사진 폴더에 더함(160~178 은 쓰는 중이라 그대로). 첫 실행을 선생님이 PC 를 쓰는 중에 돌려 창이 앞으로 오며 방해 → 멈추고 시작용 창 닫음, 선생님 "지금 해봐 안쓸게" 뒤 다시 돌려 **한 번에 성공**(Profile 34, 로그인·사진·안티그래비티 Starter Quota, 시작용 Profile 33 지움, 약 5분). 남은 것: 창을 앞으로 안 가져오고 읽는 길(가려진 창 그리기) — 그때까지는 선생님이 안 쓰실 때만.
- **179~198(12-18 저녁, 집 PC `pc`, 총괄)**: 선생님 "198번까지 만들 수 있는데 안티그래비티 시켜서 만들고 시작 설정" — 이 PC 엔 178까지만 있어(179 는 다른 PC 에서 만듦) 179~198 을 이 PC 에 만듦. 이 PC 엔 사진 폴더·번호 그림 묶음이 없어 기존 178 사진 꼴(색 바탕·흰 굵은 숫자, 256px)로 179~198 을 PowerShell System.Drawing 으로 그려 `다운로드\profile_numbers` 에 둠(179 는 계정 사진이 이미 있어 `--skip-photo`). 결과: **179~196·198 성공**(Profile 32~50, 사진·시작 페이지 claude.ai/new·안티그래비티 Starter Quota), **197 멈춤**(google.env 에 같은 꼴로 더한 비밀번호가 틀림 — 계정 비밀번호가 다른 듯, 잠김 막으려 다시 안 함). 고친 것 둘: ① 186 에서 `windows()` 가 창 목록을 읽는 사이 창이 닫혀 `COMError(-2147220991 '이벤트에서 가입자를 불러낼 수 없습니다')` 로 **전체 실행이 죽음** → 창마다 try 로 그 창만 건너뜀. ② 197 이 멈춘 뒤 시작용 창이 열린 채라 **198 이 남은 화면을 읽고 아무것도 안 누른 채 '비밀번호 틀림'으로 멈춤** → `make_one` 이 멈출 때 시작용 창을 닫음, 다시 돌리니 198 성공. 남은 것: 시작용 Profile 31('내 Chrome')을 매번 '못 지움'(179·186·198 모두) — 197 다시 할 때 쓰도록 둠. — **12-18 밤 선생님: 197 은 안 씀**(비밀번호가 다른 계정) — 다시 만들지 말 것.
- → 노하우: KNOWHOW §3 '새 프로필 만들기' 줄
- **관련 파일**: `new_profile.py`, `test_new_profile.py`, `SKILL.md`, `../util-ai-delegate/delegate.py`, `../admin-google-profile-picture/SKILL.md`

### ISSUE-102: 풀로 둔 모드가 새 판을 깔면 또 표준으로 — 사람 손이 아니면 모드를 파일에 안 씀 + 누가 썼는지 기록 (2026-12-14, 교사)
- **상태**: 🟡 막기·기록 넣음, 원인 프로세스는 다음에 또 생기면 log 로 확정 (12-19 정리: 남김 — 원인 프로세스 미확정(재발 시 log 로 확정))
- **증상(말 그대로)**: "어제 고친 걸로 모드가 풀에서 설정해두었다가 새판을 깔면 다시 표준으로 바뀌는 데 고쳤는데 또그러네"
- **본 것(이 PC automation.log)**: 08:47:21 '새 판 있음'(ISSUE-101 코드 고침) → **08:47:53 '설정 바뀜 — 설정 파일에서 받아들임'** 풀 → 표준(표준 프리셋 칸만), 쓴 곳 writer.json `{'pc': 'DESKTOP-75CHOPF', 'since': '08:47:41'}` → 08:48:21 새 판으로 다시 켬 → 켤 때 이미 표준 → 08:52 교사가 다시 풀.
- **좁힌 것**: 이 PC 매니저가 쓴 것이면 save() 가 '설정 바뀜 — 이 PC 화면에서' 를 남겼어야 하는데 없음, 담당을 넘겨받은 기록('설정 저장 담당 넘겨받음')도 없음 → 기록을 안 남기는 쓰기. 08:47 에 돌린 pytest 를 의심해 같은 명령(부분·전체·파일마다·가짜 설정 경로)으로 다시 돌렸지만 실제 설정·writer.json 은 안 바뀜 → **시험은 아님**. 다른 스킬 중 모드 칸을 쓰는 코드 없음(util-ai-delegate 는 quota 칸만). 그 시각 다른 에이전트 세션도 없었음. 어제 바뀐 것은 집 PC 라 이 PC 기록엔 없음.
- **한 것**:
  - `keep_mode_unless_touched`: 이 프로세스에서 사람이 모드·자동화 칸을 바꾸지 않았는데(`_mode_touched` — `on_mode_changed`·`on_mode_option_changed` 에서만 켜짐) 모드가 파일과 달라졌으면 파일 값으로 되돌리고 화면 칸도 맞춘다. log '설정 모드 바뀜 막음 — 사람이 안 바꿨는데 파일과 다름'.
  - 파일의 모드를 바꿔 쓸 때마다 log '설정 모드를 공유 파일에 바꿔 씀' + `pid·켠 때·인자·부른 길`(`process_note`). 다음에 또 바뀌면 이 줄로 어느 프로세스·어느 코드 길인지 바로 나온다. 옛 판(집 PC 가 안 받은 코드)이 쓴 것이면 이 줄이 없다 = 그 PC 를 의심.
- **시험**: `test_mode_not_pushed_to_file_unless_person_changed_it`. 전체 234 통과, 1 실패(`test_config_path…merges_local_only…`)는 원래부터.
- → 노하우: KNOWHOW §2 '설정 칸이 되돌아감' 줄

### ISSUE-096: 새 대화 맡기기 '프로젝트 입력칸에 못 넣음' — 입력칸을 8초까지 기다리고 까닭을 나눠 적음 (2026-12-12, 작업반장 바퀴 07시)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — 168 진짜 원인 미확정(재발 시 문구 주소 확인))
- **증상**: ISSUE-095 뒤 `new_chat` 4건 중 162·173·은정은 성공, 168 만 `맡기지 못함 — 프로젝트 입력칸에 못 넣음`(automation.log 06:58). 프로젝트 페이지까지는 갔는데 입력칸을 못 찾았는지 글을 못 넣었는지 한 문구라 모름.
- **해결**: `run_assign` 에서 입력칸이 없으면 0.5초마다 팝업 닫고 다시 찾기(8초까지). 못 찾으면 `프로젝트 입력칸을 못 찾음(주소)`, 찾았는데 실패면 `프로젝트 입력칸에 글을 못 넣음`.
- **아직 모름**: 168 의 진짜 원인(페이지 늦게 뜸 짐작). 다음에 또 나면 문구의 주소로 가린다.
- → 노하우: 없음
- **관련 파일**: `chrome_profiles.py`(run_assign).

### ISSUE-095: 작업반장 `new_chat` 이 세 그룹 모두에서 '프로젝트를 못 찾음' — 그 계정이 일하던 프로젝트로 (2026-12-12, 작업반장 바퀴 보고 12-12 06시)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — ISSUE-147 로 묶임)
- **증상**: `drafts <이름> --new` → `send` 가 160(옵시디언)·169·170(투자)에서 실패. 매니저가 그룹 프롬프트의 프로젝트 이름(옵시디언 `메모` 등) 하나로만 찾는데, 계정마다 실제 프로젝트 이름이 다름(`깃랩 볼트 수정`·`깃랩관리`·`깃랩투자`). 그래서 작업반장이 쉬는 작업자 10여 명에게 새 일을 못 맡기고 기존 대화로 이어 보냄.
- **해결**: `chat_watch.work_project` — 그룹 프로젝트 이름이 그 계정의 저장된 프로젝트(`project_ids`)에 있으면 그대로, 없으면 그 계정 마지막 대화(`last_chat_urls`)의 프로젝트 → 최근 본 대화의 프로젝트(`chat_history`) → 그래도 모르면 그룹 이름. 매니저 `assign_project_of` 가 `new_chat` 때 골라 `run_assign(project=)` 로 넘김(사람이 누르는 '맡기기'는 그대로).
- **시험**: `test_chat_watch.py::test_work_project_prefers_group_project_only_if_account_has_it`. (`test_config_path::test_existing_shared_config_merges_local_only_settings_and_keeps_local_copy` 는 바꾸기 전에도 실패 — 따로 볼 것)
- → 노하우: 없음(작업반장 쪽 '--new 실패 시 open 후 이어 보내기' 요령은 이제 대비책)
- **관련 파일**: `chat_watch.py`(work_project), `chrome_profiles.py`(new_chat 처리·assign_project_of·run_assign).

### ISSUE-088: 이어서 시키자마자 다시 소진되는 계정(1427) · 닫을 때 상태를 옛 읽기로 적음(171) (2026-12-10, 작업반장 실사용에서 — 교사 확인 대기)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — ② 171 옛 읽기 남음)
- **본 것**: 작업반장(util-worker-foreman ISSUE-003)을 돌린 Antigravity 가 창을 열어 읽고 찾음.
  - **1427**: 대화에 '계속'만 다섯 번, Claude 답이 없음. automation.log 에도 '계속' 누름 → 1~2분 뒤 다시 '소진 기록'이 며칠째 되풀이(예: 12-09 19:24:42 '계속' 누름 → 19:26 소진 기록 · 00:20 풀림). 5시간 한도가 아니라 더 긴 한도(주간 등)에 걸린 듯 — 매니저의 '풀림' 시각이 맞지 않아 '소진된 것 모두 이어서'가 매번 헛수고를 한다.
  - **171**: `closed_states` 는 '중단됨'(12-09 19:26 자동 닫기, `앞서 읽은 대화(지금은 안 그려짐)`)인데 열어 보니 분석을 끝내고 질문으로 끝나 있었음 — 가려진 창의 옛 읽기로 상태를 적은 것(ISSUE-082 의 남은 틈).
- **제안(교사 확인 대기)**: ① 이어서 시킨 뒤 몇 분 안에 다시 소진되는 일이 두 번 이어지면 그 계정은 일괄 이어서에서 빼고 '더 긴 한도 의심 — 사용량 화면 확인'으로 표시 ② 171 기록을 바로잡기(실제 상태로) — 자동 닫기 때 '앞서 읽은 대화(지금은 안 그려짐)'면 상태를 확신하지 말고 '모름' 쪽으로 적을지 검토.
- **교사 결정(12-11)**: ① 안 함 — "대화 컨텍스트가 길면 이렇게 된다, 며칠 계속 풀릴 때마다 대화하면 언젠가는 끝낸다". 더 긴 한도가 아니라 긴 대화가 무료 한도를 금방 쓰는 것, 일괄 이어서에서 빼지 않는다. 같이 확인: 무료 계정은 `claude.ai/settings/usage` 가 `/upgrade` 로 넘어감('사용량 설정은 Pro, Max, Ultra 플랜에서만') — 매니저가 사용량 화면을 읽는 기능은 못 만듦. ②(171 옛 읽기)는 남음.
- → 노하우: 작업반장 `KNOWHOW.md` §2('이어서 시켜도 1~2분 만에 다시 소진' 줄)
- **관련 파일**: `chrome_profiles.py`(resume_spent·spent_targets·note_spent·auto_close_paused·window_close_record).

### ISSUE-076: 모든 Chrome 프로필을 어두운 모드로 (2026-12-08, 교사 요청)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — Edge 어두운 모드·NameError 남음(ISSUE-148 곁일))
- **요청**: "크롬 프로필 테마들을 모두 다크테마로 자동화하고 싶다."
- **알아낸 것**
  - 모드는 프로필 `Preferences` 의 `browser.theme.color_scheme2`(0 기기·1 밝게·2 어둡게, 값 없으면 0). 프로필마다 다른 색(`user_color2`)은 어둡게로 바꿔도 그대로다.
  - **꺼진 프로필의 파일만 2로 고치면 켤 때 0으로 되돌아간다**(Profile 29 시험). 계정 동기화 설정이라 그런 것으로 본다. 거꾸로 화면에서 바꾸면 동기화로 다른 PC 의 같은 계정도 따라간다.
  - 명령줄로 `chrome://settings/appearance` 를 넘기면 Chrome 이 막고 빈 새 탭만 연다 → 주소창(`navigate`)으로 넣어야 한다.
  - 설정 > 디자인의 '모드' 칸은 UIA `ComboBoxControl(AutomationId="colorSchemeModeSelect")`. Expand → List → ListItem(' 밝게 ', ' 어둡게 ', ' 기기 ', 앞뒤 빈칸 있음) → `SelectionItemPattern.Select()` 로 키보드 없이 바뀌고 Preferences 에도 2로 남는다.
  - 이 PC 는 Windows 앱 모드가 '밝게'이고, 프로필 대부분이 '기기 따름'이다. Windows 를 어둡게 하면 Chrome 도 한 번에 어두워지지만 다른 앱까지 모두 바뀌어서 쓰지 않았다.
- **한 것**: ⚙ 설정 메뉴 '🌙 모든 Chrome 프로필 어둡게'. 고른 프로필이 있으면 그것만 하고, 이미 어두운 프로필은 건너뛴다. 프로필마다 `--new-window` 로 새 창을 하나 열고 설정 화면에서 '어둡게'를 고른 뒤 **그 창만** 닫는다(쓰던 탭은 그대로). 꺼져 있던 프로필이 지난 창을 되살렸으면 그것도 닫아 꺼진 채로 둔다. 다른 스레드에서 돌고(`DarkModeWorker`), 치는 중이면 최대 30초 기다리며, 클립보드는 되돌린다. 끝나면 3초 뒤 Preferences 를 다시 읽어 결과를 보여 준다. 못 바꾼 프로필은 메뉴를 한 번 더 누르면 남은 것만 다시 한다.
- **확인**: 꺼진 Profile 29·18 을 실제로 바꿈(값 2 유지, 연 창은 닫힘, 프로필 색 유지). 켜져 있는 프로필 전체 일괄은 교사가 메뉴로 실행.
- **남은 것**: Edge 프로필은 설정 화면이 달라 빠져 있다(Edge 2~3개, 필요하면 같은 방식으로 `edge://settings/appearance`). 새로 만든 프로필은 메뉴를 다시 누르면 된다(이미 어두운 프로필은 건너뜀).
- **곁에서 본 것(안 고침)**: '시작 페이지·테마 일괄 설정'의 '열린 창에 설정 탭 열기'가 정의되지 않은 `open_url_in_window` 를 불러 그 경로에서 NameError 가 난다. `chrome://` 주소는 명령줄로도 안 열리므로 고칠 때는 위 `navigate` 방식을 쓴다.
- **관련 파일**: `chrome_profiles.py`(`pref_color_scheme`·`dark_pending`·`select_dark_mode`·`make_profile_dark`·`DarkModeWorker`, `Manager.make_profiles_dark`·`report_dark`), `test_chrome_profiles_ui.py`
- → 노하우: 이 파일 '🧭 작업 노하우' 마지막 줄

### ISSUE-074: 모든 프로필에서 대화 찾기 — 낱말로 어느 프로필의 대화인지 (2026-12-08, 교사 요청)
- **상태**: 1단계(제목 찾기) 코드·시험 끝, **매니저를 다시 켜야 적용**. 2단계(본문 찾기)는 교사 결정 대기. (12-19 정리: 남김 — 2단계(본문 찾기) 교사 결정 대기)
- **요청**: "모든 대화를 다 받아서 저장해 놓고 있다가 어떤 단어가 들어간 내용을 검색하면 어느 크롬 프로필인지 찾기" — 어렵냐고 물음.
- **판단**: 대화 ↔ 프로필 짝은 이미 작업 기록(`chat_history`, ISSUE-067)에 있어 검색은 쉽다. 어려운 건 **본문을 빠짐없이 받는 것** — 매니저는 화면 근처 메시지만 읽고, 그 글은 일부러 파일에 안 남긴다. 그래서 1단계 = 이미 있는 제목으로 찾기, 2단계 = 본문(교사에게 세 길 제시: ① 매니저가 볼 때 쌓기 — 화면 근처만 ② claude.ai '데이터 내보내기' 파일 가져오기 — 빠짐없음, 계정마다 손으로 ③ 내부 주소 자동 받기 — 비공식이라 깨질 수 있음. 추천은 ②, 저장은 공유 config.json 이 아닌 따로 SQLite FTS5(trigram, 한국어 부분 낱말) — 학생 정보가 섞일 수 있어 위치를 교사가 정함).
- **해결(1단계)**: 🛠 도구 ▾ → ↪ 대화로 들어가기 → `🔎 모든 프로필에서 대화 찾기…` 또는 **Ctrl+F**. 적는 대로 걸러지고(낱말 모두 든 것, 띄어쓰기 무시, 제목·프로젝트·목록 이름), 표에 프로필·그룹·제목·프로젝트·마지막으로 본 때. 더블클릭·Enter = 그 프로필로 대화 열기(창 있으면 새 탭), 이 PC 에 없는 프로필은 '(다른 PC)' 로 보이고 주소 복사만. `chat_watch.search_chats`(작업 기록 + `account_chat_lists`, 같은 대화는 한 줄) · `ChatSearchDialog`.
- **알게 된 것**: 12-08 공유 설정의 작업 기록은 26개 계정·93개 대화, 계정당 많아야 10개 — 80개 한도(HISTORY_MAX)는 아직 안 참. 늘리면 공유 config.json 이 커지니(대화 하나 ≈220바이트) 찰 때 다시 본다. 검색에 안 나오는 대화는 매니저가 아직 못 본 것 — 그 프로필 창에서 왼쪽 목록이 보이면 쌓인다.
- **시험**: `test_chat_watch.py::test_search_chats_across_accounts`. 실제 설정으로 화면 없이 창을 띄워 93줄·걸러짐·열기 확인. 전체 200 통과, 3 실패는 ISSUE-073 때와 같은 기존 실패(이번 변경 전에도 실패 확인).
- **관련 파일**: `chat_watch.py`(search_chats), `chrome_profiles.py`(ChatSearchDialog·search_chats·Ctrl+F·automation_menu), `test_chat_watch.py`

### ISSUE-066: 공유 설정은 한 번에 한 PC 만 저장 — '쓰는 PC' 가 저장 담당 (2026-12-04, 교사 결정)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — pauses.json 담당 구분 남음)
- **배경**: ISSUE-065 의 근본 원인은 두 PC 매니저가 같은 config.json 을 동시에 저장한 것(12-04 06:23·06:35 두 PC 이름의 충돌 사본이 같은 시각). 교사: "애초에 원드라이브라는 하나의 기준만 쓰면 안 생길 문제는 아닌지" → OneDrive 는 PC 마다 복사본을 두고 나중에 맞추는 도구라 '저장하는 PC 가 하나'여야 하나의 기준이 된다. 교사 확인: **사람은 한 번에 한 PC 만 쓴다**.
- **해결**(`writer_lock.py`): 공유 폴더 `writer.json` = {저장 담당 PC, 맡은 시각, 담당이 마지막으로 저장한 config.json 지문}.
  - 담당이 아닌 PC 매니저는 config.json 을 읽기만 하고(다른 PC 변경은 계속 받아들임) 이 PC 에서 바꾼 것은 메모리에 둔다. 창 제목에 '설정 읽기만(저장 담당: …)'.
  - 이 PC 에서 1분 안에 사람 입력이 있으면 담당을 넘겨받는다. 단 앞 담당의 마지막 저장(지문)이 이 PC 에 내려온 뒤에 — 안 내려오면 최대 3분 기다리고 그래도 안 오면 넘겨받음(그 경우는 ISSUE-065 안전망이 받침). 넘겨받으면 들고 있던 변경을 합쳐 바로 저장.
  - writer.json 이 없으면(처음 켬·PC 한 대) 켜자마자 담당. 저장 직전마다 담당인지 다시 보고, 매니저를 끌 때도 넘겨받아 저장.
  - automation.log: '설정 저장 담당 넘겨받음'(A → B), '설정 저장 담당 넘김'.
- **남은 일**: 다른 PC(DESKTOP-75CHOPF)도 이 판을 받아야 효과 — 옛 판은 writer.json 을 모르고 계속 저장. `pauses.json`(usage_pause)은 아직 담당 구분 없이 저장.
- **시험**: `test_writer_lock.py`, `test_chrome_profiles_ui.py::test_only_writer_pc_saves_shared_config`.
- **관련 파일**: `writer_lock.py`, `chrome_profiles.py`(check_writer·write_config·adopt_config·sync_config_from_disk·closeEvent).

### ISSUE-065: 소진으로 닫은 게 훨씬 많은데 '풀린 2개'만 — OneDrive 충돌로 소진 기록이 사라짐 (2026-12-04, 교사 보고)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — pauses.json 충돌 남음)
- **보고(말 그대로)**: "소진되어서 중지한게 2개보다 훨씬 많을텐데 2개만 그게 가능하네?"
- **원인(확인)**: 12-04 '일시 중지 일괄 닫기'로 닫은 계정은 12개인데 공유 config.json 의 `closed_states` 에는 4개만 남음. 공유 폴더에 OneDrive 충돌 사본 25개(`config-pc-N.json`, `config-DESKTOP-75CHOPF-N.json`)와 `pauses-pc-4.json` — 두 PC 매니저가 같은 파일에 쓰다 부딪히면 OneDrive 가 **새 내용을 사본으로 빼고 옛 내용을 config.json 에 되돌림**. 3-way 병합은 되돌려진 파일에 없는 키를 '다른 PC 가 지움'으로 받아들여 소진 기록이 지워졌다(06:42 사본에만 1427·171·172 가 남아 있었음). 18:10 일시 중지 기록도 `pauses-pc-4.json` 으로 밀려나고 `pauses.json` 은 빈 채 — 닫을 때 적어 둔 풀리는 시각(closed_states.resume)으로 대기 표시는 맞았음.
- **복구**: automation.log·06:42 사본으로 8개 계정(166·직장·1427·172·171·174·167·173) 기록을 되살림(백업 `config.json.before-restore-closed-20261204.bak`). 기존 충돌 사본은 `충돌사본-보관-20261204/` 로 옮김(05:09 '열고 이어서'로 이미 연 계정의 옛 기록이 들어 있어 그대로 두면 되살아남).
- **해결(OneDrive 중심 유지 — 교사 결정: PC 를 번갈아 쓰므로 PC별 파일로 나누지 않음)**:
  - 소진 기록은 지우지 않고 다시 열면 `opened` 시각을 적는다(`mark_close_record_opened`, `live_close_record`). '열고 이어서'·다른 방법으로 다시 열어 읽음 둘 다.
  - 병합에서 `closed_states` 만 base 를 보지 않고 ours·disk 를 모아 계정마다 시각(at·opened 중 늦은 것)이 늦은 쪽을 고름(`config_merge.merge_closed_states`). 키가 빠진 쪽은 '모름' — 되돌려진 파일이 와도 켜진 매니저가 다시 채움. `opened` 표시는 14일 뒤 지움.
  - 5초 점검 때 충돌 사본 목록이 바뀌었으면 사본을 읽어 3일 안의 기록·표시를 합침(`absorb_conflict_copies`, `config_merge.absorb_conflict_closed`). 되살리면 automation.log '충돌 사본에서 소진 기록 되살림'.
- **남은 일**: 다른 PC(DESKTOP-75CHOPF)도 이 판으로 받아야 함. 충돌 자체는 ISSUE-066(저장은 한 PC 만)으로 막고, 이 항목은 넘겨받는 순간의 안전망으로 남김. `pauses.json` 충돌은 아직 그대로(열린 창은 20초 읽기로 다시 찾고, 닫은 창은 closed_states.resume 로 버팀).
- **시험**: `test_config_merge.py::test_closed_states_survive_onedrive_revert`·`test_old_opened_marks_dropped_and_old_copies_ignored`, `test_chrome_profiles_ui.py::test_conflict_copy_close_records_absorbed`, 이어서 열기 시험은 '다시 열림 표시'로 바꿈. (12-18 고침: `test_closed_states_survive_onedrive_revert` 가 `2026-12-04` 고정 시각을 써 14일(`CLOSED_KEEP_DAYS`)이 지난 12-18 에 만료 삭제로 `KeyError` 가 났음 — 코드는 맞고 시험 시각만 현재 기준 상대 시각으로 고침)
- **관련 파일**: `config_merge.py`, `chrome_profiles.py`(closed_state·mark_close_record_opened·drop_stale_close_record·resume_accounts·absorb_conflict_copies·sync_config_from_disk).

### ISSUE-047: 비정상 종료 뒤 '페이지를 복원하시겠습니까?' — 복구 자동 누르기 + 열고 최근 대화로 이어 가기 (2026-12-03, 교사 요청)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — 그냥 열기 시 최근 대화 이동 교사 선택 대기)
- **요청**: "실패한 애들은 새롭게 크롬 창 열었는데 이전에 잘못 종료돼 가지고 165 창처럼 크롬 첫 화면 + 복구 대기 떠 있는 상황인데 복구 자동으로 눌러 주면 좋겠네. 보통 이전 클로드가 뜨긴 할 텐데, 자동으로 해당 프로젝트 가장 최근 대화로 가면 좋긴 한데".
- **원인**: Chrome 이 제대로 안 꺼진 뒤(PC 재시작·강제 종료 — 매니저의 닫기는 WM_CLOSE 라 정상 종료) 프로필을 열면 '새 탭' + 작은 창 '페이지를 복원하시겠습니까? / Chrome이 제대로 종료되지 않았습니다 [복구][취소]'. `열고 최근 대화로`(ISSUE-045)는 새 창이 30초 안에 claude.ai 주소가 되길 기다리다 '새 탭' 이라 "준비되지 않아 건너뜀".
- **UI 구조(12-03 165 창에서 읽음)**: 작은 창은 브라우저 창에 딸린(GW_OWNER) 최상위 창 `Chrome_WidgetWin_1`, 창 제목이 `페이지를 복원하시겠습니까?`(영문 `Restore pages?`), 안에 `ButtonControl '복구'`(MdTextButton)·'취소'·'닫기'. → 창 제목만으로 싸게 찾고, 찾았을 때만 UIA.
- **해결**: `restore_bubbles()`(EnumWindows 제목) → `monitor` 마다(2초 간격) 프로필 창에 딸린 것이 있으면 **키보드·마우스를 3초 안 쓸 때** `click_restore`(복구 Invoke → `keep_foreground` 로 쓰던 창 되돌림), 작은 창마다 3번까지, 알림 '↺ … 복구를 눌렀습니다'. 공유 설정 `auto_restore: false` 면 안 누름(기본 켬). `열고 최근 대화로` 는 보이는 탭이 '새 탭'이어도 복원된 Claude 탭이 있으면 그 탭으로 바꿔(`switch_to_claude_tab` — 원래 있던 `select_claude_tab` 과 다른 것) 최근 대화로, 복구했는데 Claude 탭이 없으면 그 프로필에 프로젝트 주소를 새 탭으로 한 번 더 열고, 복원 창이 있으면 기다림을 30초 → 50초로.
- **확인**: 12-03 11:5x 실제로 7개 창(165 등)에 떠 있던 복원 창을 `click_restore` 로 눌러 모두 Claude 화면으로 돌아옴(대화 6·프로젝트 목록 1), 남은 복원 창 0. 시험 `test_restore_bubble.py`(프로필 창만·쉴 때만·3번까지·끄기, 복원 탭으로 들어가기·다시 열기 한 번).
- **남은 일**: 복구만 하고 '열고 최근 대화로' 가 아닌 그냥 열기에서는 되살아난 탭(대개 이전 대화) 그대로 둠 — 프로젝트 최근 대화로까지 자동으로 갈지는 교사 선택(지금은 현황판 [최근 대화로]·`열고 최근 대화로`).
- **관련 파일**: `chrome_profiles.py`(restore_bubbles·click_restore·switch_to_claude_tab·has_claude_tab·check_restore_bubbles·finish_project_start_mode).

### ISSUE-046: 어느 창에 무슨 일을 맡겼는지 헷갈림·중복 — 현황판에 저장소 작업표·맡김표 (2026-12-03, 교사 요청)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — ④ 기록 뒤처진 창 알리기 등 남음)
- **요청(말 그대로)**: "어떤 수행평가 제작을 맡겼는지 헷갈린다. 중복도 되는 것 같고 어떻게 개선하지? … 같은 깃랩 레포지토리를 공유하므로 작업을 시작할 때 어떤 곳에 나는 뭘 한다~ 적어 놓고 다른 작업자는 그걸 보고 안 하는 방법, 두 번째는 우리가 작업을 잘 나눠서 맡기는 방법, 대화를 알맞게 열어 주거나, 대화 내용을 잘 요약하여 현황판에 기록하거나…" → 홈페이지 그룹 창들을 같이 본 뒤 "그래도 현황판이 있었으면 한다. **요약을 안 하는 방향이 좋은 것 같다.** 맡기면서 채팅방 이름을 지정하는 것도 보완책이 되고… 프로젝트 안에 여러 대화 목록이 있는데 이것도 관리할 수 있게 되면 좋을 것 같다".
- **본 것(12-03 09:40)**: 첫 번째 방법(시작할 때 적기)은 홈페이지 저장소 `docs/TASKS.md` 로 이미 돌고 있었음(작업자가 T 번호를 잡고 커밋 제목 `[claude-web-167] T54 …`, 일지 `docs/worklog/claude-web-167-T54.md`). 헷갈린 까닭은 ① 대화마다 같은 zip(시험 7개 목록)을 받아 하나 끝나면 **자기 목록에서 다음 시험을 제안**(167 이 164 가 이미 T58 로 다시 만든 도덕 6단원 T53 을 "이어받을까요?") ② 교사는 "세 번째를 먼저"처럼 번호로 기억에 의지 ③ 현황판 카드에는 작업 번호가 없고 대화 제목도 대부분 비어 있음. 7개 중 수학 무게(`math-3-2-5-perf`)는 아무도 안 맡았고, 도덕 6단원은 T53·T58 두 번호가 열려 있었음.
- **방향(교사와 정함)**: 기록 원본은 **저장소 작업표 한 곳**, 현황판은 그것을 비춰 보이기만(대화 요약·Gemini 안 씀 — 두 곳에 적으면 다시 어긋나고 학생 정보 위험). 맡길 때 대화 이름을 정해 두기.
- **해결(1단계)**:
  - `task_board.py`(새): 그룹 저장소의 `TASKS.md` 표·커밋 제목·일지 파일로 번호 → 맡은 작업자. 소유는 상태 칸 `진행(이름 …)` > 커밋 제목 **맨 앞** 번호 묶음(`T55·T56`) > 일지 파일 이름. 제목 뒤쪽 번호('목록 연결은 T53 합친 뒤')는 소유로 안 침. 상태는 첫 낱말로만 판단('막힘(… 끝남)' 을 끝으로 오해 안 함), `완료` 가 끝.
  - 그룹 우클릭 `저장소 작업표 연결…`(이름만 적으면 my-skills 옆 폴더 — 모든 PC 같은 값, 공유 설정 `group_repos`), `맡김표 항목…`(한 줄에 하나, 예: 시험 id — `group_checklists`). 3분마다 `git fetch` 후 읽기만.
  - 현황판: 카드에 `📋 T59 수행평가 시험지 올리기 math-3-2-6-perf · 진행`(그 작업자가 맨 앞 주인인 안 끝난 일 2개), 그룹 맨 위 **맡김표**(항목 → 번호·상태·맡은 창·💬그 창의 대화 제목, 누르면 창 앞으로), '내가 할 일'에 `❗ 맡은 일 없음`·`⚠ 안 끝난 일이 둘 이상 T53(164)·T58(164)`. 작업자 이름표가 없으면 프로필 이름으로 끝나는 작업자(`…-163`)로 맞춤. `dashboard.py state` 에도 `맡김`·`📋` 줄.
  - 맡기는 쪽: `classmanage-semester-grading/scripts/assess_pack.py` 가 `00_현황.md` 에 '맡기기' 표(시험 id · 대화 이름 `수행평가 <시험id> <과목>` · 첫 메시지 "이 대화는 `<시험id>` 하나만, 시작 전 TASKS.md 확인")와 맡김표 항목 줄을 쓰고, 에이전트 지시문에 '대화 하나 = 시험 하나, 다음 시험 제안 금지, 이어받기는 교사가 시킬 때만'.
- **해결(2단계, 같은 날)** — 교사: "최근 대화를 북마클릿 같은 걸로 자동으로 읽어 오는 방식이 더 좋을 것 같다. 작업 현황에 기록 못 할 수도 있고, 프로젝트 지침도 그럼 기록하는 걸로 꼭 해야 해서…" → "꼭 시험 쪽으로만 한정하지 말고 하나의 기능을 넣는다 생각하고 그 기능을 시험에도 쓴다". 정한 것: **대화 = 누가 무엇을 하는지, 저장소 = 무엇이 끝났는지** 두 근거를 나란히(저장소는 작업자끼리 겹침을 피하는 곳이라 남김 — 현황판은 교사만 봄).
  - `item_links.py`(새, 일반 기능): 항목은 아무 글자(`키 = 별칭, 별칭`). 대화가 맡은 항목은 ① 대화 제목 ② 내 메시지(가장 최근에 항목이 나온 것) ③ Claude 답에서 가장 많이 나온 하나(동점이면 모름) — Claude 가 '다음은 ○○ 할까요' 처럼 지나가며 말한 항목은 맡은 것으로 안 침. 요약·AI 없이 글자만 찾음.
  - 매니저가 이미 20초마다 읽는 열린 대화 창에서 찾아 **대화 주소별로 기억**(이 PC `data_dir/chat_items.json`: 항목·근거·상태·제목·창 이름·시각만, 대화 글은 저장 안 함, 30일·300개) → 창을 닫아도 맡김표에 `(닫힘)` 으로 남음.
  - 맡김표 줄 = 💬 그 항목의 대화들(최근 3, 열린 창은 눌러서 앞으로) + 📋 저장소 일. 표시: ❗ 아무도 안 맡음(대화·작업표 모두 없음) / ⚠ 두 곳(48시간 안에 다른 창 대화 둘, 또는 안 끝난 번호 둘) / 📝 대화엔 있는데 작업표엔 없음(저장소 연결한 그룹만) / ✅ 작업표 완료. **저장소를 연결하지 않은 그룹도 맡김표만으로** 돈다.
  - 한계: 한 번도 화면에 띄우지 않은 대화, 한도(⏸)로 멈춘 창(한도 안내 창만 보여 글을 못 읽음 — 12-03 164)은 모름 → 필요하면 북마클릿·프로젝트 대화 목록(아래 ②).
- **남은 일(다음 후보)**: ① ~~맡김표의 ❗ 줄에서 바로 **[맡기기]**~~ → ISSUE-048 에서 함. — 빈 창 고르기 → 새 대화 → 첫 메시지 넣기(zip 첨부는 교사) → 대화 주소가 생기면 정한 이름으로 자동 rename ② 프로젝트 안 여러 대화 목록 관리 — 북마클릿(또는 계정별 대화 목록 가져오기 ISSUE-034)으로 프로젝트의 대화 목록 전체(제목·마지막 시각)를 받아 chat_items 에 더하기. 프로필마다 계정이 달라 창마다 눌러야 하고 claude.ai 내부 주소는 바뀔 수 있음, claude.ai 보안 설정상 현황판으로 바로 못 보낼 수 있음(파일로) ③ 교사 실화면 확인(매니저 다시 켜야 적용) ④ **기록이 뒤처진 창 알리기**(12-03 교사: "작업을 다 했는데 기록을 안 한 것 같다. 이런 경우도 있어서…") — 대화 답이 끝난 시각이 그 작업자의 마지막 커밋보다 한참 뒤면 '내가 할 일'에 `📝 기록 확인` + [기록 부탁] 단추(정해진 문장, 매니저 창 확인 뒤 보냄). 이번 164 는 실제로는 기록돼 있었고(T58 일지 10:10, Supabase 미등록 = 기록과 일치), 빠진 것은 다시 만든 뒤 **예전 번호(T53)를 닫지 않은 것** → 맡김표 ⚠ 가 잡는 경우. 한도 걸린(⏸) 창은 매니저가 대화를 안 읽고 화면에 한도 안내 창만 있어 `page_text` 로도 못 읽음.
- **시험**: `test_task_board.py`(파싱·소유·맡김표 표시·이름표), `test_item_links.py`(항목·별칭·제목>내 메시지>Claude 답·기억·표시), `test_board_cards.py`(카드·맡김표·할 일 줄·대화 기억). 이 PC 의 HomePage 로 손 확인: `python task_board.py ..\..\..\HomePage mor-3-2-6-perf math-3-2-5-perf` → 도덕 6단원 `dup`(T53·T58), 수학 무게 `none`.
- **참고**: `test_chrome_profiles_ui.py` 4개·`test_config_path.py` 1개는 이 변경 전부터 실패(3초 대기 실행 ISSUE-042 등 뒤로 시험이 안 따라옴) — 따로 고칠 일. 시험은 매니저와 같은 Python 3.11 + `QT_QPA_PLATFORM=offscreen` 으로.
- **관련 파일**: `task_board.py`, `item_links.py`, `chrome_profiles.py`(TaskBoardReader·board_card_extras·note_chat_items·그룹 메뉴), `dashboard.py`(맡김표·📋), `../classmanage-semester-grading/scripts/assess_pack.py`.

### ISSUE-044: 모니터 2개에서 일괄 닫기가 한쪽 모니터 창만 닫는 것 같음 (2026-12-03, 교사 보고)
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — 재현 못 함·재발 기록 대기)
- **증상**: 이 PC 는 모니터 2개, Windows 설정 '작업 표시줄 앱 표시 = 창이 열려 있는 작업 표시줄'. 일괄 닫기 때 한쪽 모니터 쪽만 닫히는 것 같다고 함.
- **조사**: 닫기는 작업 표시줄과 무관 — `chrome_windows()`(EnumWindows) 로 찾은 창에 `WM_CLOSE` 를 보낸다. 모니터로 거르는 코드 없음. 그때 이 PC 창 9개 모두 프로필로 제대로 인식됨(오른쪽 모니터 8개는 모두 '새 탭' + '페이지를 복원하시겠습니까?' 풍선 = 비정상 종료 뒤 다시 열린 창). 시험용 Chrome(별도 user-data-dir)을 오른쪽 모니터에 띄워 닫기 → 닫힘, 복원 풍선을 강제로 띄운 상태에서도 닫힘. **재현 못 함.** 남은 의심: 트리에서 그룹·프로필을 고른 상태라 '고른 프로필 창 닫기'만 됐거나, 작성 중 글 때문에 '사이트에서 나가시겠습니까?'가 떠 멈춘 창.
- **조치**: 일괄 닫기 4초 뒤 남은 창을 확인해 상태 표시줄에 `이름 [모니터 N] — '확인 창 제목'` 으로 알리고, 진단 기록(`diagnostics/events.jsonl`)에 `bulk_close_check`(보낸 창·남은 창의 모니터, 떠 있는 확인 창 제목)를 남긴다(`report_unclosed`, `monitor_of`, `owned_popup_titles`). 다시 일어나면 이 기록으로 원인을 가린다.
- **확인**: `test_report_unclosed_windows`. 실제 재발 기록 대기.

### ISSUE-007: 자동화 — claude.ai 프로젝트 지침 일괄 바꾸기 (2026-11-28, 교사 요청)
- **상태**: 🔵 진행 중 — 미리보기 모드는 시험 끝, **실제 저장은 아직 안 해 봄** (12-19 정리: 남김 — 164 재시도·실제 저장 확인 남음(ISSUE-147 과 이어짐))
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
- **상태**: 🔵 진행 중 (12-19 정리: 남김 — 실제 일괄 입력·Edge 탭 정리 등 미확인)
- **확인됨**: `--check` 로 프로필 20개와 열린 창 ↔ 프로필 짝이 맞음. 앱을 띄워 열린 창 9개 미리보기가 모두 찍힘(1초 캡처 약 0.3초 → 예산 0.15초로 줄여 돌아가며 찍게 함).
- **아직 안 해 본 것**: 열기(새 창 띄우기), 실제 Chrome 창에 일괄 입력(창 전환 + Ctrl+V + 특수 키), 타이머·변화 감시 알림, 실제 일괄 닫기. 일괄 입력이 Windows 포그라운드 제한에 막히는지가 가장 불확실하다.
- **작업 시간(2026-11-28)**: 5시간 지난 것처럼 꾸민 그룹 작업에서 알림 1번, 트리 칸 빨강, 실제 Ctrl+Alt+T 로 안내 창 확인. 아직: 실제 몇 시간 켜 두고 쓰기, Ctrl+Alt+S(Chrome 창 앞에서).
- **탭 정리(2026-11-28)**: 시험 창(Chrome 기본 프로필, 탭 6개)에서 왼쪽·오른쪽·다른 탭 닫기 확인. 아직 안 해 본 것: Edge 창(탭 단추 이름이 다를 수 있음 — `CLOSE_BUTTON_NAMES`, 못 찾으면 마지막 단추), 고정 탭·탭 그룹(접힌 그룹)이 있는 창, 영어 UI.
- **확인됨(2026-11-28)**: 그룹 드래그 후 config.json 저장(교사가 만든 그룹이 다시 켜도 유지), Edge 프로필·창 짝짓기, 특수 키 해석·전송(별도 시험 창에서 Enter·Ctrl+A·Backspace·Shift+Enter·화살표·Delete 순서대로 들어감).

## 📌 백로그

### ISSUE-194: 병합되면 기다리던 계정에 저절로 알리기 (2026-12-23, 선생님 "다른 작업자 검토, 병합, 일지고치기 이 세가지가 따로노는게 불편한데 … 병합처리 된게 있으면 바로 끝나면 병합처리 되었다고 그처리를 기다리는 애에게 보내주고")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **먼저 한 것**: 투자 안내서 §7 을 '검토한 사람이 합치기·기록까지'로(163). 흐름을 그룹마다 정하는 화면은 안 만듦 — 지침이 같아지면 정할 것이 없음.
- **고친 것**: `merge_watch.py` — 마지막 답에 'MR !n 을 올렸다·검토/합쳐 달라·기다린다'고 적고 멈춘 열린 창이 있을 때만 2분마다 그 번호를 GitLab 에서 읽음(공개 저장소라 로그인 없음). 그 답보다 **뒤에** 합쳐졌으면 '다음 차례'(186)에 한 번 넣음 — 답하는 중·물음·쓰던 글을 피하는 것은 186 규칙 그대로. 합친 계정 자신·번호만 말한 계정·질문으로 끝난 계정에는 안 보냄. 저장 담당 PC 에서만. 끄기: `⚙ 설정 → 병합되면 기다리던 계정에 저절로 알리기`.
- **못 하는 것**: 옵시디언(비공개, 한 사람이 끝까지라 필요 없음), 깃허브 그룹, 창이 닫힌 계정.
- **시험**: `test_merge_watch.py`. 시험은 실제 GitLab 에 묻지 않음(`conftest.py`).
- **확인 신호**: `확인 신호 — 병합 알림 넣음: .+ (ISSUE-194)`.
- → 노하우: 없음

### ISSUE-193: 띠 글자·폭을 PC 마다 · 창이 켜졌는지 표시 (2026-12-23, 선생님 "세로줄이 제일 나한테 유용한것 같은데 학교 pc는 글자가 작아서 내용이 잘 들어오는데 여기 pc는 글자 크게 했더니 내용이 잘 안보이네" · "그 창이 현재 켜져있는지 꺼져있는지도 보이면 좋겠고")
- **상태**: 🟡 구현 — 실제 띠에서 눈으로 확인 남음
- **본 것**: 집 PC 는 윈도우 글자 크기 150%(글자 13.5pt)인데 띠 폭은 240 고정이라 제목이 7자쯤만 보임. 줄의 최소 폭이 제목 전체 길이라 띠 밖으로 밀리기도 함.
- **고친 것**: `band_look` — 윈도우 글자가 큰 PC 는 띠 글자를 11pt 까지만, 폭은 320. 보통 PC(학교)는 그대로 9pt·240. `[그룹]` 단추 오른쪽 클릭 → 글자 크게/작게·폭 넓게/좁게·처음대로(PC 마다 따로 기억). 이름 앞 `●` 켜짐 / `○` 꺼짐(글자도 흐리게). '줄 일' 줄에서 날짜 괄호 뺌(풍선엔 그대로).
- **더함(12-23 저녁, "글자 설정도 크롬프로필에서")**: 같은 메뉴를 `⚙ 설정 → 세로줄 글자·폭 (이 PC)` 에도.
- **시험**: `test_side_bar.py` 새 시험 5개, 화면 없이 그려 두 크기 비교.
- **확인 신호**: `확인 신호 — 띠 모양: .+ (ISSUE-193)` — 글자·폭을 바꿨을 때.
- → 노하우: 없음

### ISSUE-188: 이미 이어서 끝난 대화에 '다음'을 또 보냄 — 다시 켤 때 '이어서 했음' 표시가 사라짐 (2026-12-23, 선생님 "182 방금 다음을 타이핑 하네 이어서가 잘 작동되나?")
- **상태**: 🟡 고침 — 실제 확인 남음
- **본 것**: 182 는 10:22:02 '계속' 단추로 이어져 10:23 에 답이 끝났다. 10:36:56 에 같은 대화를 '중단됨'으로 알고 '다음'을 또 보냈다. 그 사이 10:32:33 매니저가 새 판으로 다시 켜졌다.
- **원인**: 그때 이 PC 는 공유 설정 '읽기만'(다른 PC 가 담당)이라 '이어서 했음'(`opened`)이 `pending-<PC>.json` 에만 있었다. 다시 켠 매니저가 그 파일을 안 읽고, 첫 저장(10:33:00)이 덮어써서 사라졌다. 적어 둔 일·그룹 바꾸기도 같은 길로 사라질 수 있었다.
- **고친 것**: ① 켤 때 이 PC 의 pending 을 메모리에 이어받음(`_take_own_pending`) ② 글을 치기 전에, 닫은 뒤 새 답이 왔고 그 답이 끝남·물음이면 치지 않음(`_resume_already_settled`) — 닫을 때와 마지막 답이 같으면 정말 끊긴 것이라 그대로 보냄 ③ 코덱스 검토에서 확인한 것: 못 읽은 `send_queue.json` 을 지우지 않고 `send_queue.broken-….json` 으로 남김, 저장 실패를 띠에 보임 ④ 시험이 실제 키보드 사용·실제 `send_queue.json` 을 읽던 것을 `conftest.py` 에서 막음.
- **남은 것**(코덱스 검토): 매니저가 갑자기 꺼지면(정상 종료 아님) 보내기를 기다리던 새 일은 메모리에만 있어 사라진다 → 187 에서.
- **시험**: `test_restart_resume.py` 6개.
- → 노하우: KNOWHOW.md '이어서' 줄

### ISSUE-187: 풀리면 저절로 이어서 · 자리 비우기 · 매니저 꺼짐 되살리기 (2026-12-23, 선생님 "내가 볼 곳은 하나 … 자동 처리가 실패하면 내가 발견하기 전에" — 띠 하나 구조)
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **지시서**: `docs/plans/one-side-bar/ga5-cp187-auto-resume.md` · 구조와 까닭: `docs/reviews/workflow-2026-12-23.md` '정한 구조'
- **이번 조각에서 고친 것**: `main()` 에서 만든 매니저만 생존 표시를 기록하고, 직접 닫았을 때에만 사용자 종료 표시를 남긴다. 자동·단추 재시작과 윈도우 종료 요청은 사용자 종료로 치지 않는다. 표시 파일 쓰기 오류는 진단 로그만 남기고 창 종료를 계속한다. 맡기기 대기 글을 `state/assign_waiting.json` 에 내용 변경 때만 원자 저장하며, 다시 켤 때는 재전송하지 않고 원문 그대로 '적어 둔 일'로 옮긴다. 읽지 못하는 파일은 `.broken-시각` 이름으로 보존한다. `confirm_check.py` 에 확인 신호 3개를 등록했다.
- **시험**: `python -m pytest -q test_keep_alive.py test_keep_alive_manager.py test_auto_resume_manager.py test_auto_resume_slots.py test_confirm_check.py` → **60 passed**.
- **확인 신호**: `확인 신호 — 저절로 이어서: .+ (ISSUE-187)`, `확인 신호 — 끝난 창 닫아 자리 비움: .+ (ISSUE-187)`, `확인 신호 — 매니저 되살림 (ISSUE-187)` (`confirm_check.py --issue 187`, since `2026-12-23`).
- **남은 것**: 실제 신호 확인, 예약 작업은 PC 마다 등록(상태는 `docs/plans/one-side-bar/README.md` 표).
- **바꿈(12-23 저녁, 선생님 "매니저 안쓰고 싶을때도 있을텐데" · "갑자기꺼졌을 때는 켜두는 걸로" · "설정할수 있게도")**: ① PC 를 끄거나 다시 켠 것도 '직접 끔'으로 침 — 윈도우가 끄기를 알리는 그때 바로 적고(`windows_shutdown_started`), 못 적었으면 켠 뒤 지난 시간으로 앎 ② 설정 `갑자기 꺼지면 다시 켜기 (이 PC)`(`state/manager_keep_alive_setting.json`, 기본 켬) ③ 등록 명령이 '로그온할 때'라 등록한 날은 안 돌던 것 → 바로 5분마다.
- **총괄 검토에서 고친 것**(코덱스 3·5, 안티그래비티 4): ① 손뗌 기록에 지시서 보기 글(`187 T69`)이 그대로 박힘 ② 자리가 없으면 20초마다 '저절로 이어서' 를 헛되이 적음 → 자리만큼만 고른 뒤 적음 ③ 오류를 남기는 부름 꼴이 틀려 오류 때 또 오류 ④ '끝낸 것' 의 번호를 하던 일로 셈. ⑤ 되돌린 '적어 둔 일'에 덧붙임 문구까지 들어감 ⑥ 새 시험이 실제 `Unregister-ScheduledTask`(PC 깨우기)를 18번 동시에 띄움 — 전체 시험이 두 배로 느려져 드러남 → `conftest.py` 에서 막음.
- → 노하우: KNOWHOW.md §2 이어서 실패 줄(190 과 함께)

### ISSUE-192: 몇 번이 어느 폴더인지 — Ctrl+Alt 를 누르고 있으면 번호표 (2026-12-23, 선생님 "명령어 실행하려니 몇번인지 헷갈리네 컨트롤 알트 0같은거 누르면 … 뜨게 하거나 컨트롤 알트만 누르면 뭐누르면 뜰지 알게")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것**: 폴더 이름은 Alt 만 0.7초 눌렀을 때 뜨는 안내에만 있고, Ctrl 을 함께 누르면 '다른 키'로 보아 안 떴다.
- **고친 것**: `FolderSheet` — Ctrl+Alt 를 0.35초 누르고 있으면 마우스 옆에 번호 → 폴더 이름(크게, 이 PC 에 없으면 붉게)과 다른 Ctrl+Alt 단축키(작게). 번호를 누르거나 손을 떼면 사라짐. `Ctrl+Alt+0`(`shell_list`)은 6초 동안 띄움.
- **시험**: `test_shell_folders.py::test_ctrl_alt_hold_shows_numbers_and_zero_key`.
- **확인 신호**: `확인 신호 — Ctrl+Alt 번호표 띄움 (ISSUE-192)`.
- → 노하우: 없음

### ISSUE-191: 복사해 실행한 명령의 결과를 그 대화 입력칸에 · 누가 시켰는지 남기기 (2026-12-23, 선생님 "그냥 내가 알맞은거 복붙하고 … 문제는 그 결과가 테스트이면 좀 늦게 나오는데 그걸 받아서 원하는 곳에 알맞게 복붙하기를 잘해주면" · "이걸 누가 신청했는지 기억이 안난다. 코드블럭 해라 해놓고 소진되어 닫겼으면 찾기도 어렵다")
- **상태**: 🟡 구현 — `Ctrl+Alt+E` 로 실제 대화 입력칸에 들어감 확인(12-23 14:07, 165, 선생님 "165한테 갔다"). 끝나면 저절로 들어가는 것은 확인 기다림
- **방향**: 답이 "이걸 하고, 안 되면 이걸, 되면 이걸" 꼴이라 기계가 골라 실행하지 않는다(코드 블록 차례 실행은 안 만듦). 고르고 실행하는 것은 선생님, 매니저는 결과만 나른다. 176 의 `pair`·`p <명령>` 은 직접 쳐야 해서 그냥 복붙에는 안 맞음.
- **고친 것**: ① Claude 창에서 복사하면 글·대화 주소·계정·대화 이름을 기억(`_on_clipboard_copied`, 매니저가 넣은 글은 뺌). ② 15분 동안(도는 중이면 끝날 때까지) 1초마다 다른 스레드에서 명령 창 글을 읽어(`shell_result.read_terminals`, 설치 없음) 복사한 것과 똑같은 입력 뒤에 다음 프롬프트가 뜨면 끝. ③ 3초 손을 떼면 그 대화 입력칸 끝에 붙임 — 쓰던 글은 그대로, **보내지 않음**, 들어갔는지 칸을 다시 읽음. ④ 창이 닫혔으면 한 번 알리고 24시간 안에 그 대화가 다시 열리면 넣음(소진 이어서가 끝난 뒤). ⑤ `Ctrl+Alt+E`: 앞이 Claude 창이면 거기에, 명령 창이면 시킨 대화에(닫혔으면 열어서). 도는 중이면 끝나는 대로. 넣을 데가 없으면 클립보드에. ⑥ `🛠 도구 → 🖥 명령 창 결과 — 누가 시켰나` 최근 15개, 누르면 그 대화로. 기록은 이 PC `state/shell_results.json`(다시 켜도 이어 봄). ⑦ 긴 결과는 명령·**가운데 FAIL 줄**·끝을 남겨 3,500자쯤으로.
- **덧고침(12-23 14시, 선생님 "명령결과 모으기가 잘 구현되려나? 복사한것에서부터 잘 진행해야 … 결과가 나오면 자동으로 들어가야")**: 복사한 명령 **뒤에 손으로 친 것**(`cd e2e`, 고쳐 친 명령)도 10분 안이면 같은 대화 것으로 모음(`Tracker._follow_trail`, 다른 대화 것을 복사하면 끝). 출력 없는 `cd` 는 다음 결과 앞에 붙임. 치다 만 글은 30초만 기다림. 매니저가 꺼져 있을 때 복사한 것은 `Ctrl+Alt+E` 가 그 대화 마지막 답에 있는 명령까지 거슬러 모음(`_asked_together`). 저절로 넣기는 켜 둔 채로.
- **본 예**: `node site.test.js` 1,000줄 가운데 FAIL 4줄 — 앞뒤만 남기면 다 빠진다. 시킨 대화는 저장소 작업 일지와 state 기록으로 찾았고(165), 이미 답이 와 있었다.
- **한계**: 뒤로 간 탭·VS Code 안 터미널은 못 읽음. 복사한 것 없이 처음부터 손으로 친 명령은 저절로는 못 알아봄 → `Ctrl+Alt+E`. 명령 창이 관리자 권한이면 매니저도 관리자여야 읽힘(이 PC 는 둘 다 관리자).
- **덧고침(12-23 14:20)**: `Ctrl+Alt+E` 로 바로 넣은 결과가 '누가 시켰나' 목록에 안 남던 것.
- **시험**: `test_shell_result.py`. 실제 PowerShell 창(따로 연 것)에서 `ping` 한 줄·두 줄 묶음이 끝날 때 잡히는 것 확인. 첫 시도에선 창을 막 연 직후 넣은 명령을 한 번 못 잡았고(까닭 모름) 뒤의 두 번은 잡힘. 실패 → `cd` → 같은 명령 → 고친 명령 차례도 실제 창에서 모두 모임(800줄 → 3,400자, FAIL 남음).
- **확인 신호**: `확인 신호 — 명령 창 결과 넣음: .+ (ISSUE-191)`, 실패는 `명령 창 결과 넣기` 줄.
- → 노하우: KNOWHOW.md §3 claude.ai UIA 줄

### ISSUE-190: 다 쓴 창 한 번에 닫기 · 이어서 할 때 닫으면서 열기 (2026-12-23, 선생님 "일괄닫기가 한번에 있는거 모두 닫으면 좋겠고 일괄 이어서 할때 좀 스마트하게 열고 닫으면 … 안쓰는 것 몇개 알아서 닫아주고 열면서" · 신고 12-22 13:13:07 "창개수 한도에 걸릴 때는 이전에 답변 온것들 자동으로 닫으면서 여는 … 안느려지면 최대한 열어보던가")
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **본 것**: ① `Ctrl+Alt+W` 는 일시 중지 창만 닫음(12-22 11:25 에는 1개). ② 이어서 할 때 창 제한(이 PC 10)은 `launch_next` 가 열린 **모든** 창으로 세는데, 꽉 차면 10초마다 다시 볼 뿐 비우지 않음 → 5분 뒤 '기한 지남'. 12-22 13:12 '성공 2 · 못 함 11 · 전체 355초', 14:45 '못 함 2 · 300초' 가 이 꼴. 기한이 지나도 여는 줄에는 남아 뒤늦게 창만 뜸.
- **고친 것**: ① `close_spare_windows` — 일시 중지 + 답이 끝난 창을 한 번에(Enter 한 번). 질문·일하는 중·쓰던 글·못 읽은 창은 남기고 수를 보임. 단추 하나로 '일 그룹 창 모두'도. 개인(미분류) 창은 건드리지 않음. ② `_make_room_for_resume` — 단추로 이어서 하는 계정이 자리를 기다리면 그만큼 일시 중지 창 → 끝난 지 1분 넘은 창(오래된 순)을 닫고 바로 엶. ③ 비울 창이 없고 메모리를 80% 미만 쓰면 제한을 5개까지 넘겨 엶. ④ 줄 서 있는 동안은 기한을 세지 않음(최대 15분), 기한이 지나면 여는 줄에서도 뺌.
- **더함(12-23 저녁, 선생님 "작업 맡겨서 돌아가고 있는 애 외에는 닫기 같은게 있으면")**: 묻는 창에 `일하는 창만 남기고 n개 닫기`(질문하고 기다리는 창도 닫음). 일하는 중·보내는 중·다음 차례 있는 창, 쓰던 답이 있는 창, 상태를 못 읽은 창은 남김. 세로줄 맨 위 숫자 옆 `🧹` 로도 엶.
- **시험**: `test_spare_windows.py` 11개.
- **확인 신호**: `확인 신호 — 창 한 번에 닫음: .+ (ISSUE-190)` · 이어서 끝 줄의 '못 함' 수.
- → 노하우: KNOWHOW.md §2 이어서 실패 줄

### ISSUE-189: 명령 창(PowerShell) 폴더를 몇 개든·PC 마다 다른 경로 · 신고 글이 사라지던 것 (2026-12-23, 선생님 "단축키 설정관련해서 이슈 말했는데 반영 안된듯 열어줄 파워쉘폴더 n개로" · "여기 pc는 경로 다르니 고려하라고 그때 적었는데")
- **상태**: 🟡 구현 — 실제 확인 남음(이 PC 에서 `Ctrl+Alt+1`)
- **본 것**: 공유 설정 `shell_folders` 3곳이 모두 집 PC 주소(`C:/Users/<집 PC>/Documents/GitHub/…`)라 학교 PC 에선 단축키를 눌러도 '폴더 정하기' 창만 뜨고, 거기서 고르면 집 PC 주소가 지워짐. 칸은 3개로 고정. 선생님이 적은 글은 이 PC 의 신고·대화 기록에서 못 찾음 — 신고 창은 Esc·X 로 닫으면 **쓴 글을 버리고** '(비어 있음)'으로 저장했음(12-22 에 그런 신고 4건. 그중 하나였는지는 확인 못 함).
- **고친 것**: ① `resolve_shell_folder` — 이름만·`%USERPROFILE%`·다른 PC 사용자 폴더 주소를 이 PC 자리로 바꿔 찾음, 저장은 `portable_shell_folder`(이름만/`%USERPROFILE%`). 이 PC 에 없어 새로 고르면 앞 주소를 두고 `;` 로 덧붙임. ② `ShellFolderEditor` — 개수 제한 없이 더하기·빼기, 앞 아홉은 단축키(`Ctrl+Alt+1~9`, 정한 만큼만 잡음). `⌨ 단축키 보기·바꾸기` 창과 `명령 창 폴더 정하기…` 둘 다에. Alt 안내에는 폴더 이름으로. ③ 신고 창은 닫아도 쓴 글을 남기고, 쓰는 도중 꺼지면 다음 신고 창에 되살림(`_ask_report_note`).
- **시험**: `test_shell_folders.py` 8개.
- **확인 신호**: `짝 명령 창 열기` 줄(폴더 번호·이름).
- → 노하우: KNOWHOW.md §4 — 두 PC 가 같이 쓰는 설정에 폴더 주소를 그대로 적지 않는다

### ISSUE-186: 다음 일 줄 세우기 · 지시서를 띠에서 코덱스에 맡기기 (2026-12-23, 선생님 "내가 볼 곳은 하나 … 자동 처리가 실패하면 내가 발견하기 전에" — 띠 하나 구조)
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **지시서**: `docs/plans/one-side-bar/ga4-cp186-line-up.md` · 구조와 까닭: `docs/reviews/workflow-2026-12-23.md` '정한 구조'
- **고친 것 1부(줄 세우기)**: 일하는 계정에 시키면 '다음 차례로'(계정마다 3개, `line_up.py`). 답이 끝난 것을 20초 넘게 떨어져 두 번 읽고, 물음이 아니고, 선생님이 손을 3초 뗐을 때 지금 대화에 이어 보낸다(`_pump_line_up`). 띠 계정 줄 끝 `+2`, 오른쪽 클릭 → `차례 보기·빼기`.
- **고친 것 2부(지시서)**: 첫 줄 `<!-- 맡김: 대기 -->` 인 지시서를 '줄 일' 아래 2줄까지 보이고, 누르면 한 번 묻고 따로 도는 프로그램(`brief_run.py`)으로 맡긴다. 끝나면 `검토: …`, 누르면 총괄에게 붙일 문장 복사(`briefs.py`·`brief_rows.py`).
- **작업자**: 안티그래비티(1~4), 코덱스(5) · **총괄 검토에서 고친 것**: ① '두 번 읽음'이 같은 옛 값을 두 번 본 것일 수 있었음 → 창을 실제로 읽은 때(`seen`)로 셈, 90초 넘은 읽기는 안 믿음 ② 지시서 줄이 띠·매니저에 안 이어져 있었음 ③ 앞 일 확인이 우리 상태 줄(`- **상태**:`)을 못 읽어 늘 '들어감' ④ '하는 중'을 눌러도 또 맡겨짐 ⑤ 걸린 시간 늘 0분, 검토 문장에 원래 폴더 이름.
- **시험**: `test_line_up.py`·`test_line_up_send.py`·`test_briefs.py`·`test_brief_rows.py`(실제 띠 단추를 눌러 맡겨지는 것까지).
- **확인 신호**: `확인 신호 — 다음 차례 보냄: .+ \(ISSUE-186\)` · `확인 신호 — 지시서 끝남: .+ \(ISSUE-186\)` (`confirm_check.py --issue 186`, since `2026-12-23`).
- → 노하우: `docs/plans/one-side-bar/README.md` '해 보고 안 것'

### ISSUE-185: 한 줄로 일 지정하기 — 쓰고 Enter 두 번 (2026-12-23, 선생님 "내가 볼 곳은 하나 … 자동 처리가 실패하면 내가 발견하기 전에" — 띠 하나 구조)
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **지시서**: `docs/plans/one-side-bar/ga3-cp185-assign-line.md` · 구조와 까닭: `docs/reviews/workflow-2026-12-23.md` '정한 구조'
- **고친 것**: `assign_line.py`(순수 계획기 `plan` — 계정/같이/나중에/그룹 앞말·하던 대화 우선·전문/오래 쉼 점수·짐작 표시·쉬는 계정 없음), `item_links.py`(끝맺음 규칙 상수·`ASSIGN_MESSAGE` 대기 문구 제거), `answer_card.py`(답하기/일 주기 두 모양 공용 카드·0.3초 계획 갱신·Enter 두 번·`↑↓` 계정 바꾸기·보낼 글 고치기), `side_bar.py`(`+ 시킬 일`·보내는 중·`줄 일` 최대 3줄·`HOTKEY_LABELS["assign"]`), `chrome_profiles.py`(`assign_context`·`assign_line_send`·`_pump_assign_queue`·배경 5분 안 잡은 일 캐시·`open_assign_card`·닫힌 계정 2분 실패 시 `todo_items` 복귀·단축키 `assign` 기본 `Ctrl+Alt+N`), `confirm_check.py` 185, `README.md`, `references/windows.md`.
- **시험**: `test_assign_line.py`·`test_assign_send.py`·`test_answer_card.py`·`test_side_bar.py`·`test_confirm_check.py`·`test_issue181_hotkeys.py` 통과(새 시험 `test_assign_hotkey_no_conflict`, `test_issue_185_signal` 포함).
- **확인 신호**: `확인 신호 — 한 줄로 맡김: .+ \(ISSUE-185\)` (`confirm_check.py --issue 185`, since `2026-12-23`).
- **총괄 검토에서 고친 것**(작업자 안티그래비티): ① '하던 대화에 이어서'는 그 대화로 먼저 옮긴 뒤 보냄(창이 닫혀 있었거나 다른 대화를 보고 있으면 늘 실패하던 것, `_prepare_assign_window`) ② 답하는 중인 창은 건드리지 않고 30초마다 다시, 20분 넘으면 '적어 둔 일'로 ③ 매니저를 끄거나 다시 켤 때 아직 안 보낸 일은 '적어 둔 일'로 되돌림(`_flush_assign_to_todo`) ④ 실패 이름을 성공 기록과 같은 프로필 이름으로(`_failure_name`) — 성공해도 띠의 붉은 줄이 안 지워지던 것 ⑤ '적어 둔 일'로 되돌릴 때 300자에서 잘리던 것(`work_board.add_todo` 의 `full`).
- → 노하우: `docs/plans/one-side-bar/README.md` '해 보고 안 것'

### ISSUE-184: 띠에서 바로 답하기 — '답할 것' 줄과 답 카드 (2026-12-23, 선생님 "내가 볼 곳은 하나 … 자동 처리가 실패하면 내가 발견하기 전에" — 띠 하나 구조)
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **지시서**: `docs/plans/one-side-bar/ga2-cp184-answer-card.md` · 구조와 까닭: `docs/reviews/workflow-2026-12-23.md` '정한 구조'
- **고친 것**: `answer_card.py`(`AnswerCard`, 추천 문장·위험 낱말 확인·Enter/Shift+Enter/Esc·`답할 것 없음` 1초 자동 닫기), `send_queue.py`(`SendQueue`, 3초 유휴·작성 중 대기·60초 유지·20분 만료 글 보존·중복 방지·`skip_urls`), `side_bar.py`(`답할 것` 오래 기다린 순 최대 8줄+`… 외 n`, 대기 중 `↑`, `전체 계정` 접기·기억, 예전 할 일 6줄 없애고 `▶ 소진됐다 풀린 N개` 는 바로 `resume_spent` 호출, `HOTKEY_LABELS["answer"]`), `chrome_profiles.py`(답 카드 연결·`send_queue.json` 종료/자동 다시 켜기 저장 및 시작 시 읽고 삭제·90초 안에 같은 주소·`kind=='ask'` 확인 안 되면 `failed` 로 글 보존·단축키 `answer` 기본 `Ctrl+Alt+A`), `confirm_check.py` 184, `README.md`, `references/windows.md`.
- **시험**: `test_side_bar.py`·`test_send_queue.py`·`test_answer_card.py`·`test_confirm_check.py`·`test_issue181_hotkeys.py` 통과(새 시험 `test_answer_hotkey_no_conflict`, `test_queue_restored_only_if_still_asking`, `test_queue_restore_timeout_keeps_text` 포함).
- **총괄 검토에서 고친 것**(작업자 안티그래비티 262a188·192·195): ① '입력칸에 못 넣음'은 글이 이미 들어갔을 수 있어 다시 보내지 않음(두 번 가는 것 막기) ② 줄에 못 넣으면 카드가 쓴 글을 안 지움 ③ 대화 주소를 못 읽은 줄은 다른 물음의 카드 대신 창을 엶 ④ 보낸 물음은 60초 숨김. 줄에서 기다리는 사이 물음이 바뀌면 안 보냄.
- **확인 신호**: `확인 신호 — 띠에서 답 보냄: .+ \(ISSUE-184\)` (`confirm_check.py --issue 184`, since `2026-12-23`).
- → 노하우: `docs/plans/one-side-bar/README.md` '해 보고 안 것'

### ISSUE-183: 자동 처리가 실패하면 띠 맨 위에 · 하루 숫자 (2026-12-23, 선생님 "내가 볼 곳은 하나 … 자동 처리가 실패하면 내가 발견하기 전에" — 띠 하나 구조)
- **상태**: 🟡 구현 — 실제 확인 신호 기다림
- **지시서**: `docs/plans/one-side-bar/ga1-cp183-failure-line.md` · 구조와 까닭: `docs/reviews/workflow-2026-12-23.md` '정한 구조'
- **조각 1에서 한 것**(코덱스 lee2131, 총괄 검토): `failure_watch.py` — `automation_log` 를 지나는 이어서·답 보내기·맡기기·유휴 대기 실패를 이름별로 기억하고 성공하면 지움. 권한 허용은 `permission_failed` 로 계정 이름을 직접 받아 2번부터. 30분마다 `\my-skills\` 예약 작업 결과도 봄(`check_tasks`).
- **총괄이 고친 것**: 권한 2번 기준, 실패·성공 이름 맞추기(`TextScanner.window_names`), 대화 글 속 '허용' 거르기, 예약 작업 이름 한글(cp949 → UTF-8).
- **고친 것**: `failure_watch.py` 로 실패 모음, `side_bar.py` 에 숫자 줄(`일함·기다림·쉼`)·실패 줄(최대 3줄, 접으면 `!N`, 클릭으로 첫 계정 앞으로, 우클릭 `알았음`/`기록 모아 두기`), `state_log.py`·`chrome_profiles.py` 에 하루 숫자 `state/numbers.csv` 덧붙이기, `chrome_profiles.py` 에 새 실패 기능별 하루 1회 조용한 자동 묶음(`_auto_report_new_failures`, `make_problem_report(quiet=True)`, `-auto` 폴더 10개 별도 보관), `confirm_check.py` 183 추가, `references/windows.md` 설명 한 줄 추가.
- **시험**: `test_failure_watch.py`·`test_side_bar.py`·`test_state_log.py`·`test_confirm_check.py`·`test_problem_report.py` 통과(새 시험 `test_auto_report_once_per_day`, `test_auto_report_keeps_teacher_reports` 포함).
- **조각 2~4 총괄 검토에서 고친 것**(안티그래비티 262a182·193): 엣지 계정이 모두 `Edge` 하나로 뭉쳐 한 창의 성공이 다른 창의 실패를 지우던 것(`failure_watch.who`), 이름이 많으면 띠에서 잘리던 것(`외 n`), 주말에 꺼 두면 금요일 숫자가 빠지던 것(안 적힌 날 모두).
- **12-23 실제로 켜 보고 고친 것**: 다시 켤 때마다 같은 자동 묶음이 또 생김(하루 한 번 표시가 메모리에만) → `state/auto_report_days.json` · 끝난 한 번짜리 예약 작업(다음 실행 없음, 하루 지남)을 날마다 실패로 알림 → 뺌 · 시험이 실제 `reports` 폴더에 묶음 9개를 만들어 아침의 진짜 자동 묶음을 밀어냄(총괄 시험) → `conftest.py` 가 자료 폴더를 임시 폴더로.
- **확인 신호**: `확인 신호 — 실패 알림 띠에 뜸: .+ \(ISSUE-183\)`, `확인 신호 — 하루 숫자 적음: .+ \(ISSUE-183\)` (`confirm_check.py --issue 183`, since `2026-12-23`).
- → 노하우: `docs/plans/one-side-bar/README.md` '해 보고 안 것'

### ISSUE-176: 명령 창(cmd·PowerShell)을 크롬 프로필과 짝지어 — 자주 쓰는 폴더 3곳 단축키, 답이 끝나면 띠 알림·결과를 그 프로필 대화에 붙이기 (2026-12-22, 신고 12-20 12:00:34 "컨트롤 172 누르면 크롬프로필 172와 연결되어서 … 답변 나오면 알아서 오른쪽에 알림 … 복붙한 것과 답변나온 것 같이 다 복사해서 … 연결한 크롬프로필에 자동으로 복붙" · 14:13:48 "파워쉘 알림 프로필 설정해서 done 지정하는 식이면 어떤가")
- **상태**: 🟡 합침 — 실제 확인 남음: `python shell_pair.py install` 뒤 새 PowerShell 에서 `pair 172` → `p <명령>` (확인 신호 `명령 창 결과 보냄:`)
- **작업자**: Codex(hansoyeon080, 생각 수준 none→high 로 고친 뒤에도 1~2분씩 끊김, 한 번은 이름표 `?? ??`·`\uXXXX`) → Antigravity(262a187) 이어 마무리 · **총괄 검토(12-22)**: 넣기만은 `type_and_send(send=False)`, 대화 없음·답하는 중이면 1초마다 최대 5분, 확인 신호는 보내기 성공일 때만, 시험이 만든 `Microsoft/` 캐시 폴더 지움. 전체 484 passed / 원래 실패 4 + 흔들림 1.
- **고친 것**: `shell_pair.py`(전송·`profile-snippet`·PowerShell 5.1·7 `install`, 매니저 꺼짐 시 종료 코드 0), `dashboard.py`(`shell_done` 수신 및 코드 검증), `chrome_profiles.py`(`shell_done` 알림·짝 프로필 정확/포함 순 찾기·최대 5분 유예·`reply_from_dashboard(..., send=...)` 인자화·`confirm_sent` 성공 때만 `confirm_signal(176, ...)`·`명령 창 결과` 선택 상자·`Ctrl+Alt+1~3` 폴더 열기·`⚙ 설정 → 명령 창 폴더 정하기…`·트리 우클릭 `짝 명령 창 열기`), `side_bar.py`(`HOTKEY_LABELS`), `README.md`, `SKILL.md` 를 정리했다.
- **시험**: 집중 대역 시험 `test_shell_pair.py`(6) · `test_chrome_profiles_ui.py`(`shell_done`·`reply_from_dashboard`·설정/단축키/폴더 열기) · `test_side_bar.py` · `test_app_switch.py` · `test_problem_report.py` · `test_dashboard.py`(21, 첫 실행 1건 WinError 10053 재실행 통과) 총 67 passed. 실제 창·보내기 미실행.
- → 노하우: 없음

### ISSUE-177: 선생님이 일 시키는 방식을 모아 분석 — 누구에게 맡길지 조언·작업반장에게 전수 (2026-12-22, 신고 12-20 18:35:33 "내가 클로드에게 작업시키고 답변받고 로컬에서 테스트 시험 돌리고 지시하고 이 내용을 저장할수 있다면 분석해서 … 조언도 … 작업반장에게 전수 … 내 스타일을 참고해서 시킬수도")
- **상태**: 📌 백로그 — 재료는 이미 있음(`work_chats`·`task_history`·automation.log 보냄 줄·util-ai-delegate `runs/`). 다음: 하루 한 번 묶어 요약(Gemini CLI 무료)하는 '시키는 방식 일지' → util-worker-foreman 지시서에 '선생님 스타일' 절로.
- → 노하우: 없음

### ISSUE-178: '절전 안 했는데 전원 나감' — 실제는 전원 단추 절전 (2026-12-22, 신고 12-21 06:43:23 "절전모드 안했는데 전원 나갔다")
- **상태**: 🟢 해결됨(12-22 선생님 "응") — 이 PC(데스크톱, 덮개 없음) 전원 단추·절전 단추 동작을 AC·DC 모두 '아무것도 안 함'(PBUTTONACTION·SBUTTONACTION 0, `powercfg /qh` 로 확인). 다른 PC 는 따로.
- **되돌림**(12-22 선생님 "이제 전원 원래대로"): 두 단추 모두 AC·DC '절전'(1)으로 — 원래 전원 단추 값 1(이 대화 기록), 절전 단추는 바꾸기 전 값을 안 적어 Windows 기본 1. 확인은 `powercfg /qh SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION`(`/q` 는 숨은 설정이라 값이 안 나옴). 바꿀 땐 바꾸기 전 값을 먼저 적어 둘 것.
- **본 것**: 시스템 기록 Kernel-Power 42 `2026-12-20 23:21:50 The system is entering sleep. Sleep Reason: Button or Lid` → 06:41 깨어남. 꺼진 게 아니라 전원 단추(또는 키보드 절전 키)로 S3 절전. 막으려면 전원 단추 동작을 '아무것도 안 함'으로(`powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 0`).
- → 노하우: 없음

### ISSUE-161: 같은 일을 두 계정에 맡겼을 때 '손떼기' — 둘 다 풀려도 하나만 이어 가게 (2026-12-20, 문제 신고 19:39:20 "같은 일을 소진 때문에 다른 애한테도 맡긴 경우 나중에 동시에 둘다 풀리면 또 둘다 하므로 그럴 때 한 개는 이어서 안하게 하도록 손떼기 같은게 되면 좋겠네")
- **상태**: 📌 아직 안 함
- **원하는 것**: 소진으로 다른 계정에 다시 맡긴 일은 원래 계정에 '손뗌' 표시 → '소진된 것 모두 이어서'에서 빼기. 같은 작업 번호를 두 대화가 들고 있으면 알아봐서 묻기.
→ 노하우: 없음

### ISSUE-162: '알아서 시키기' — 쉬는 계정에 구조 파악·할 일 찾기, 다른 계정엔 거기 맞춰 맡기기, 한두 계정은 검토·합치기로 (2026-12-20, 문제 신고 19:39:20 "아주 작은 인공지능? 토큰 소모 저수준의 인공지능도 할수 있게 크롬프로필에서 쉽고 유용한 자동화가 많이 되면 좋겠다 … 최근 시킨 대화가 없는 애한테 수준 엑스트라로 올려서 구조파악후 할일 생각해보라고 하고 다른애한테는 거기에 맞춰서 맡기고 한두애는 남겨서 검토와 병합 시키고")
- **상태**: 📌 아직 안 함 — 142(할 일 없는 계정에 시키기)·작업반장(util-worker-foreman)과 겹치는 곳부터 정리
- **원하는 것**: 판단은 규칙(적은 토큰)으로, 무거운 생각은 쉬는 계정에 맡기기. 역할 나눔: 찾는 계정 → 하는 계정들 → 검토·합치는 계정 1~2.
→ 노하우: 없음

### ISSUE-163: 검토·합치기·완료로 적기가 그룹마다 달라 꼬임 — 투자는 합치는 자리가 '일지 행 고치기' (2026-12-20, 문제 신고 19:40:00 "검토와 병합이 달라서 힘들었는데 어떤 그룹은 (투자) 합치는 자리가 일지 행 고친다 이런게 있어서 검토 따로 병합 따로 적는것 따로 완전 꼬였다")
- **상태**: 🟡 지침은 맞춤(12-23) — 작업 탭에 단계 한 칸은 안 함(세로줄 하나로 모으는 중), 실제로 한 번에 끝나는지 지켜봄
- **세 지침을 맞대어 봄(12-23)**: 홈페이지(§9)·옵시디언('남의 MR 검토하고 병합하기')은 한 사람이 확인·합치기·기록까지 끝냄. **투자(§7·§2)만** 검토는 다른 작업자, 합치기는 누구나, 완료 표시·번호·보관 옮기기는 '합치는 자리(L2)' 한 명 — 손이 셋으로 나뉨. 선생님이 '본 사람이 끝까지'로 정하심(12-23) → 투자 `docs/WORKER_GUIDE.md`·`WORKER_START.md` 고쳐 올림(f0890af). 병합 알림은 194.
- **원하는 것**: 그룹마다 '검토 → 합치기 → 기록'이 어디서 무엇으로 끝나는지 한 표로 맞추고, 작업 탭에 지금 어느 단계인지 한 칸으로.
→ 노하우: 없음

### ISSUE-164: 단축키 더하기 — 일시 중지 일괄 닫기(작업 탭에도) · 도구 메뉴에 단축키 설정 (2026-12-20, 문제 신고 19:35:09 "일시중지 일괄닫기 단축키도 있으면 좋겠고 그게 작업탭에서도 보이면 좋겠고" · 14:44:03 "도구 설정에 단축키 메뉴가 있고 보이면 좋겠다")
- **상태**: 🟡 고침(12-22, 총괄 — ISSUE-181 묶음) — 실제 키·창 확인 남음(확인 신호 `일시 중지 닫기 단축키`·`단축키 창에서`)
- **고친 것**: ① `close_paused` = `Ctrl+Alt+W`(빈 키 확인함) — 닫을 게 없으면 매니저를 끌어오지 않고 마우스 옆 안내, 있으면 매니저를 앞으로 한 뒤 기존 `close_paused_windows`(닫기 전에 묻기). ② '작업' 탭 맨 위에도 `⏸ 일시 중지 일괄 닫기 (n)  Ctrl+Alt+W` 단추(`task_pause_close_button`, 미리보기 탭 단추와 함께 보이고 숨음). ③ `🛠 도구 ▾` 맨 위쪽 `⌨ 단축키 보기·바꾸기…` — 이름표·지금 값·기본값, 저장하면 `check_hotkeys`(꼴·겹침) 뒤 `unregister_hotkeys`→`register_hotkeys` 로 바로 다시 잡음(다시 켤 필요 없음), '기본값으로' 단추. Alt 안내·README 표에도.
→ 노하우: KNOWHOW §2 일시 중지 줄·§5 단축키 줄

### ISSUE-165: 띠 투자 그룹에서 'claude' 글자 빼기 — 특화 표시 때문에 프로필 번호가 안 보임 (2026-12-20, 문제 신고 18:43:25 "세로줄 투자에서 claude를 빼야겠다. 아니면 c 만 남기던가 특화표시를 했더니 몇번인지가 안보인다")
- **상태**: 🟡 ISSUE-166 에서 함께 고침(12-20) — `short_name` 이 `claude-web-` 앞머리를 떼고 번호. 원인은 특화 표시가 아니라 6자 자르기. 작은 일. 13:20 화면에도 띠 투자 줄이 `claude` 만 보이고 번호가 없음(→ 130·132)
→ 노하우: 없음

### ISSUE-145: 작업마다 그 일을 한 대화 주소(claude.ai/chat/ 뒤 대화 ID)를 남기고, 작업 탭에서 누르면 그 프로필의 그 대화로 (2026-12-18 밤, 선생님 "기록할 때 … 클로드웹 주소에 chat/뒤에 붙은 그걸 … 그것도 남기면 내가 작업에서 그걸 클릭했을 때 관련대화로 그크롬프로필로 넘어가는 기능도 추가되면좋겠고 … 아니면 크롬프로필이 하든 누가 하든 자동화하든 덜된 것 위주로 그 주소코드 받아와서 현황판에 붙이면 좋겠네")
- **상태**: 📌 아직 안 함 — 내일 이후
- **원하는 것**: ① 작업표(TASKS)·일지에 일을 한 대화 주소(`https://claude.ai/chat/<대화 ID>`)를 함께 적기 ② 작업 탭 줄을 누르면 그 대화를 **그 대화의 크롬 프로필**로 열기(창이 있으면 그 탭으로) ③ 작업자가 안 적어도, 매니저가 **안 끝난 일 위주로** 지금 열린 대화(`dashboard_card` 의 `chat_url`)와 작업 번호를 맞춰 현황판·작업 탭에 붙이기.
- **이미 있는 것(시작점)**: 카드에 `chat_url`(현재 탭 주소)·`sid`(프로필), `item_links.py` 맡김표(항목 ↔ 대화 — 제목·내 메시지·답에서 항목 찾기), `chat_items.json`(데이터 폴더). 줄 누르기는 지금 `key`·`hwnd`(창)로만 감.
- **할 일 후보**: (a) 매니저: 번호 ↔ 대화 ID 를 `chat_items.json` 같은 곳에 쌓아 두고(닫힌 뒤에도) 줄 풍선·클릭에 씀, 프로필은 그 대화를 본 `sid` (b) 지침: 작업자가 상태 칸·일지에 대화 주소를 적게 — my-skills `docs/WORKER_GUIDE.md`, 투자 저장소 `docs/WORKER_GUIDE.md`·작업판, 홈페이지·옵시디언 지침. 지침 쪽은 ISSUE-146 점검 때 같이.
- **조심**: 대화 ID 는 비밀값은 아니지만 공개 저장소(my-skills)에 적어도 되는지 한 번 확인(로그인 없이는 못 엶).
- → 노하우: 없음(아직 안 함)

### ISSUE-146: 작업 번호를 뜻이 보이게 + 그룹별 지침 전체 점검 (2026-12-18 밤, 선생님 "투자그룹은 일잡을 때 u와 날짜를 넣는 것 같은데 … 뭔일인지 코드에서 좀 알수 있는 형태로 저장하면 좋겠는데 T00비중조절 뭐 이렇게? 이것도 지침 바꿔야겠네 … 전체적으로 언제한번 지침들 점검을 해주는 것도 좋겠네")
- **상태**: 📌 아직 안 함 — 선생님과 같이 볼 일(👀 지침 문구는 선생님이 고름)
- **원하는 것**: ① 투자 작업판 번호 `U1128-5`(U+날짜+순번)는 무슨 일인지 안 보임 → 번호에 짧은 이름을 붙이는 규칙(예: `T00-비중조절`, 또는 번호는 두고 작업 탭에 제목 앞 몇 글자를 같이). 매니저 작업 탭·`task_board` 번호 정규식(`[A-Z]{1,2}\d+(-\d+)?`)이 새 모양을 읽는지 같이 고칠 것. ② 그룹별 프로젝트 지침·작업자 가이드를 한 번에 점검: 깃허브(my-skills `docs/WORKER_GUIDE.md`), 투자(`invest-sheet` `docs/WORKER_GUIDE.md` + 구글 문서 작업판 '쓰는 법' — 합치는 자리를 아무도 안 맡아 '보고됨' 84줄이 쌓였던 것도 여기서), 홈페이지, 옵시디언. 점검 거리: 대화 주소 남기기(ISSUE-145), 번호 이름, 완료 표시를 누가·언제(작업판 '보고됨' 정체), 옛 규칙 잔재(12-18 #286 에서 176 이 12-17 에 바뀐 '검토자 ≠ 합치는 사람 3시간' 을 아직 인용).
- → 노하우: 없음(아직 안 함)

> **2026-12-17~18 선생님 요구 묶음 — 할 일 순서표**(ISSUE-118~126 + 작업반장 `../util-worker-foreman/ISSUES.md` ISSUE-056·057). 순서·상태는 이 표에서 고쳐 쓴다.
> '어떻게' 칸 — **👀 함께**: 선생님과 화면을 보며(디자인·고르기·실제 창 확인), **🤖 맡김**: 총괄 지시서 → Codex, 끝에 선생님 확인만 (foreman ISSUE-057).
>
> | 순서 | 할 일 | 이슈 | 상태 | 어떻게 | 먼저 필요한 것 |
> |---|---|---|---|---|---|
> | ✔ | 검토한 사람이 바로 합치기 · `[쉬운 일]` 은 쓴 사람이 · `합치기: <이름>` 모아 합치기 | foreman 056 | 🟡 고침(87b380f5), 실사용 확인 | — | — |
> | ✔ | 위 변경(`pr_queue.py`·규칙 문서) 독립 검토 | foreman 056 | ✅ 검토·고침(12-18, 쉬운 일 우회 🔴3 막음) | reviewer 에이전트 | — |
> | ✔ | **이어서 때 글자 입력 없이 단추만** — 오류(12-18 `입력칸에 못 넣음`) | 125 | 🟡 합침(12-18, 안티그래비티 hansoyeon080) — 실제 중단 대화에서 확인 | 🤖 맡김 → 👀 실제 창 확인 | — |
> | ✔ | 계정별 역할·전문 주제 **제안 표** | 118 | 🟡 제안대로 적용(12-18, 선생님 "저대로 하고 추후에 좀더 생각") — 일 이름 꼴(`T홈123` 등)은 추후 | 👀 함께(고르기) | — |
> | ✔ | 창 자리 단축키 `Alt+Shift+1~8` | 122 | 🟡 합침(12-18, 안티그래비티 262a167) — 선생님 실제 키 확인 | 🤖 맡김 | — |
> | ✔ | 하나씩 이어서(안 쓰는 창 닫고, 답 오면 닫고 다음) | 120 | 🟡 합침(12-18, 안티그래비티 hansoyeon080→262a179) — 닫는 창은 Claude 작업 계정의 Claude 창만(❓·맨 앞 빼고), 실제 창 👀 확인 | 🤖 맡김 | 2번 ✔ |
> | ✔ | 작업표시줄에 크롬 프로필·스킬 실행기 단추 따로(한 번 더 고르기 없앰) | 127 | 🟡 코드 됨, 고정·Win+숫자 확인 | 👀 짧게 | — |
> | 6 | **오른쪽 세로 띠 = 크롬 프로필 전용 작업표시줄 + 관제 창**(그룹·프로필 줄, 아래 할 일) — 1단계 좁은 띠 | 126·123 | 🔵 결정됨(12-18) | 🤖 1단계 → 👀 모양 잡기 | — |
> | 6-1 | 미리보기 대신 한 줄: 누가 · 무슨 일 · 요청 종류(🔍 검토·🔀 합치기 · ⌨ 코드 실행 · ❓ 답변) | 128 | 🟡 띠에 1단계 | 👀 함께 | 6번 |
> | 6-3 | **대화 제목을 작업 중심으로**(`T129 …`·`MR80 …` 를 제목 앞에, 맡길 때·MR 올라올 때 저절로) + 띠·트리에서 **이름 칸 줄이고 대화 제목이 보이게**(엣지 긴 이름) | 130 | 🟡 코드 됨(12-18 07:46, 81618fa0 — 순서표만 늦게 고침) — 제목 자동 T·MR·PR·이름 6자 | 👀 실제 띠·제목 확인 | — |
> | 6-7 | **전원 관리** — 절전 설정·지금 무엇이 잠을 막는지 보이고 매니저에서 바로 바꾸기 | 133 | 🟡 2단계 코드(12-18 밤, 안티그래비티) — 관리자 작업 설치·잠 막는 것·무시 목록, 선생님 설치 단추·UAC 한 번 | 🤖 → 👀 | — |
> | 6-6 | 띠·트리 이름·멈춤 다듬기 — 엣지는 `E(한멜)` 꼴, 멈춘 것은 이름 옆에 작게 시각(`11시`)만 + 대화 칸에 **멈춘 대화 제목** | 132·134 | 🟡 고침(12-18 09:20) — 닫힌 계정도 작업 대화 제목, 띠는 매니저 모니터를 따라감(134) | 👀 확인 | — |
> | 6-4 | 🐞 **'지금 하는 대화'를 연 순서가 아니라 작업 활동으로** — 선생님이 확인차 옛 대화를 열면 그게 작업 중으로 보여 할 일을 놓침 + **PC 가 바뀌면 옛 대화로 남음** | 131 | 🟡 **다시 고침(12-18 오전)** — 마지막 메시지 시각으로 판정·띠/트리/현황판이 작업 대화 기준 — **선생님 실제 창 확인 대기** | 👀 확인 | — |
> | 6-5 | 아래 작업표시줄에서 **같은 그룹 크롬 창을 단추 하나로 묶기**(126 (가)) — 설정 칸으로 켜고 끔 | 126 | 🟡 코드 됨(12-18, PC 설정 칸 기본 끔) | 👀 설정 켜고 실제 작업표시줄 | — |
> | 6-2 | **매니저 화면 개편** — 오른쪽 미리보기 그림 → 그룹별 **작업 목록**(T129 누가 맡음·🔍 검토·🔀 합치기 필요 순서대로), 현황판을 매니저 안 탭으로, 트리 '작업자·저장소'+'작업·상태' 한 칸, '시작 URL' 칸 빼기 | 129 | 📌 | 🤖 1단계 → 👀 모양 | 9번 데이터(119)와 함께 |
> | 6-8 | '작업' 탭 작업 중심 | 137 | 🟡 코드 됨 | 🤖 → 👀 실제 탭 | — |
> | 7 | T·분야·번호 표시 + 역할·주제 꼬리표 | 118 | 📌 | 🤖 맡김 | 3번 · 꼴·약칭 |
> | 8 | 검토할 MR 을 '검토·합치기 전담' 계정에 먼저 · 👀 함께 일은 작업반장이 혼자 안 맡김 | foreman 056·057 | 🟡 합침(12-18 14:40, 안티그래비티 262a179 5분) — idle: 검토 곁일 → 🔍 전담, 대기 일 → 주제 맞는 계정, 👀 줄은 따로 · pick: 전문 +2·검토 +3 | 🤖 → 작업반장 실사용 | — |
> | 9 | 현황판 작업별 이력(5일·지나온 작업자·MR·선행 🔒) | 119 | 🟡 1단계 됨(12-18, 안티그래비티) — 파서·이력 표·5일·🔒 이동, 실제 화면 👀 확인 | 🤖 1단계 데이터·표 → 👀 화면 | — |
> | 10 | 관제 기능(검토·합치기·명령·단축키 이동) — 6번 띠 안에 | 123 | 📌 | 👀 함께(화면) | 6번 · 9번(같은 데이터) |
> | 11 | 코드 블록 단축키 실행 | 121 | 🟡 합침(12-18 오후, (나) — 179 사용량 끊겨 총괄 마무리, 기본 claude CLI) | 👀 실제 Ctrl+Alt+R | — |
> | 12 | 새 프로필 첫 설정(지침·커넥터·설정) | 124 | 📌 — 180~184 claude.ai 로그인은 자동으로(선생님 12-18, PC 비울 때 — 이 PC(프로필 36~40 있는 곳)에서만, 아직 안 함) | 👀 함께(로그인·허용 창) | 본보기 계정 · 설정 목록 |
> | 13 | **A 프로젝트 고르기** — 계정별 그룹 프로젝트 ID 고정·정확한 이름 먼저·겹치면 건너뜀·확인 창에 프로젝트 이름 → 👀 이름 통일+지침 점검(146·145) 일괄 적용 → 124·142 2단계 | 🟡 코드 합침(12-19 c93cbb87, Codex+총괄 검토) · 투자 8계정 고정함 — 다음 👀 이름 통일+지침 점검 | 📌 지시서(12-19) | 🤖 Codex → 👀 | C(위임 도구 110) 먼저 |
> | 14 | **B 작업표시줄** — Edge 도 그룹 단추(안 되면 Edge 끼리)·포트 크롬은 '기타 브라우저 창' | 🟡 합침(d969eec2·흰 아이콘 920504ff) — Edge 한 단추 묶임 확인, 아이콘 👀 | 📌 지시서(12-19) | 🤖 안티그래비티 → 👀 작업표시줄 | — |
> | 15 | **C Codex 집 PC 우선**(은정·네이버엣지) | ✅ 합침·실제 계정 고정(2bb65184) | 📌 지시서(12-19) | 🤖 안티그래비티 | — |
> | 16 | 옛 진행 중 항목 정리 | ✅ 합침(3ad8c13d) | 📌 | 🤖 안티그래비티 | — |
> | 17 | 👀 확인 몰아 하기(매니저 켜고 15분) — 137~144·136·134·132·131·130·129·128·126·127·125·122·121·120·119·108·104·103·101·097·133 | — | 📌 | 👀 함께 | — |
> | 18 | **확인을 기록으로** — 판정 도구·확인 신호 규칙 → 17번 👀 대기를 먼저 기록으로 판정 | 🟡 1·2단계 합침(e280a159·01ada264) — 23개 기능 확인 신호, 화면 판정(안티그래비티)으로 '기' 단추·141 고침 | 🔵 맡김(12-19) | 🤖 안티그래비티 | — |
> | 19 | '문제 신고' 단축키·로그에 이슈 번호 | 151 | 🔵 | 🤖 Codex | 18번 |
> | 20 | 띠 '프로젝트별 보기'(계정 가로질러 프로젝트→대화) | 154 | 📌 나중 | 🤖 Codex | — |
> | ✔ | 새 프로필 시작 페이지 claude.ai — 만들 때 저절로·빠진 것 채움·매니저 메뉴 | 135 | 🟢 됨(12-18) — 180~184 만듦 | 🤖 | — |

### ISSUE-136: 띠를 그룹별로 — 전체보기(스크롤)·그룹별보기(한 그룹만)·단축키·Alt 안내 (2026-12-18, 선생님 "그룹 접기·펼치기로 하되 전체보기/그룹별보기 선택해서… 스크롤로… 그룹별보기 선택 때는 선택된 그룹 외에는 무조건 접히게… 단축키로… 알트 눌렀을 때 단축키들이 좌악 뜨면 좋겠다")
- **상태**: 🟡 코드·시험 끝 — 선생님 실제 띠 확인 대기
- **원인**: 띠가 모든 그룹의 모든 카드를 세로 한 줄씩 그려 그룹·프로필이 많아지면(미분류 20개 등) 아래 그룹이 화면 밖으로 잘려 보이지 않았고, 전체보기/그룹별보기 전환·단축키 안내가 없었다.
- **한 일**:
  - `side_bar.py`: 보기 방식 `view_mode`(`"all"`/`"group"`)·`open_group` 을 `QSettings("MySkills","ChromeProfilesSideBar")` 에 저장. 맨 위 `전체`/`그룹`(접힌 폭 52px 은 `≡`/`▤`) 단추 추가(우클릭 'Alt 단축키 안내 켜기/끄기'). 카드 줄(`self.rows`)을 `QScrollArea` 안에 넣고 3초 `refresh()` 뒤 스크롤 위치를 세대 번호·`QTimer.singleShot(0)` 으로 복원(아래 '할 일'·'현황판 열기'는 스크롤 밖에 고정).
  - 그룹 제목을 누를 수 있는 `GroupHeader` 로 바꾸고 접힌 그룹은 `▸ 이름  n  아이콘개수` (`group_summary`) 표시, 그룹별보기에서는 `open_group` 하나만 카드를 그림(없으면 첫 그룹). `step_group`·`select_group`·`move_group`·`toggle_view_mode` 구현.
  - `HotkeySheet`·`AltHold`: 100ms `QTimer` 로 `GetAsyncKeyState` 를 읽어 Alt 만 0.7초 이상 눌리면(다른 키 동시 입력 시 미표시, 손 떼면 즉시 숨김, 띠 숨김 시에도 동작) 포커스 없이 단축키 안내(`hotkey_sheet_lines`, `slot_0~8` 묶음) 표시.
  - `chrome_profiles.py`: `DEFAULT_HOTKEYS`·`HOTKEY_IDS` 에 `sidebar_view`(`Ctrl+Alt+V`)·`sidebar_next`(`Ctrl+Alt+PageDown`)·`sidebar_prev`(`Ctrl+Alt+PageUp`) 추가, `on_hotkey` 에서 숨겨진 띠를 먼저 보인 뒤 동작.
- **시험**: `test_side_bar.py` 13 passed(화면 없이 `group_summary`, `step_group`, `AltHold`, `hotkey_sheet_lines`, `SideBar` 보기 전환·스크롤 복원·접힌 폭·`HotkeySheet`·`parse_hotkey("Ctrl+Alt+PageDown")`·`apply_cfg_defaults`·`on_hotkey`), 함께 돌린 결과 `124 passed, 1 failed`(`test_chrome_profiles_ui.py::test_read_bg_claude_tab_peek_and_restore` — `user_typing`, PC 사용 중 발생하는 기존 무관 실패).
- **그룹 순서(12-18)**:
  - **본 것**: ① `group_item()` 이 `~DRAG` 로 그룹 줄 드래그를 막아 두었으나 `save()`·`build_tree()`·`dashboard_state()` 는 모두 트리 맨 위 줄 순서대로 `cfg["groups"]` 를 읽고 쓴다. ② `미분류`(`UNGROUPED`)도 따로 두지 않고 `cfg["groups"]` 안에 일반 그룹과 똑같이 들어 있다. ③ `config_merge.merge_groups()` 는 `our_names == base_names` 비교에 리스트 순서가 포함돼 이 PC 에서 순서만 바꿔도 바뀐 순서를 유지한다(다른 PC 가 지운 그룹만 빼고 새 그룹은 뒤에 붙임).
  - **한 일**: `chrome_profiles.py` 에 순수 함수 `reorder(names, name, where)`·`Manager.move_group_order(name, where)` 추가(`other_group` 은 늘 맨 아래 유지, 트리·`cfg["groups"]`·미리보기·현황판·띠 함께 갱신, 기존 `save()`→`write_config()` 로 저장 담당/`pending` 규칙 유지, `adopt_config` 에서도 띠·현황판 갱신), 트리 그룹 오른쪽 클릭 `그룹 순서 ▸ 위로/아래로/맨 위로/맨 아래로` 추가(`미분류` 포함). `side_bar.py` `GroupHeader` 오른쪽 클릭 메뉴(위로/아래로/맨 위로/맨 아래로 → `move_group_order` + `refresh()`) 추가 — 전체보기·그룹별보기·`step_group` 모두 이 순서를 따름.
  - **시험**: `test_side_bar.py` + `test_config_merge.py` `29 passed`(새 시험 `test_group_reorder_only_keeps_new_order_and_other_pc_profile_additions`, `test_sidebar_group_header_menu_reorders_and_follows_order`), `test_chrome_profiles_ui.py` `113 passed, 1 failed`(새 시험 `test_reorder_group_names`, `test_move_group_order_updates_tree_config_dashboard_and_menu` 통과; 실패 1은 `test_read_bg_claude_tab_peek_and_restore` — `user_typing` 기존 무관 실패). `python tools/build_catalog.py --check` 통과.
- **그룹 열기·닫기 메뉴(12-18 밤)**:
  - **한 일**: `chrome_profiles.py` 에 `Manager.group_profile_keys(name)`(트리 순서로 이 PC 프로필 키만 반환, 다른 PC 회색 줄·메모 제외)을 추가하고, `side_bar.py` 에 공용 `add_group_window_actions(menu, manager, name)` 을 두어 띠 `GroupHeader` 오른쪽 클릭 메뉴 맨 위(접힘 상태 무관, 52px 접힌 폭 제외, `hasattr` 있는 항목만)와 매니저 트리 그룹 오른쪽 클릭(`tree_menu`)이 함께 `▶ 그룹 열기 (n개)`(`open_profiles`, 창 수 제한·간격 규칙 그대로)·`▶ 그룹 열고 최근 대화로 (n개)`(`open_and_enter_recent`)·`✕ 그룹 창 모두 닫기 (m개)`(`confirm_close(hwnds, f"'{name}' 그룹의 창")`)를 쓰게 통일(n·m=0이면 흐림, 띠는 아래에 구분선 + 순서 메뉴).
  - **시험**: `test_side_bar.py`(`test_sidebar_group_header_menu_open_recent_and_close` — 메뉴 순서·문구·흐림·접힌 헤더·52px 폭·일부 메서드만 있는 가짜 매니저) + `test_chrome_profiles_ui.py`(`test_group_profile_keys_and_tree_group_menu_open_close`) 돌려 `133 passed, 1 failed`(실패 1은 `test_read_bg_claude_tab_peek_and_restore` — `user_typing` 기존 무관 실패).
- → 노하우: KNOWHOW.md §5 '오른쪽 띠' 줄
- **관련 파일**: `side_bar.py`(`group_summary`·`step_group`·`hotkey_sheet_lines`·`AltHold`·`HotkeySheet`·`GroupHeader`·`SideBar`), `chrome_profiles.py`(`DEFAULT_HOTKEYS`·`HOTKEY_IDS`·`on_hotkey`), `test_side_bar.py`, `SKILL.md`.

### ISSUE-135: 새 프로필 시작 페이지를 claude.ai 로 — 만들 때 저절로 + 빠진 프로필 채우기 (2026-12-18, 선생님 "한 5개 만들어 놓고 그걸로 시작 페이지 설정까지 하자 클로드페이지로")
- **상태**: 🟢 됨(12-18 14:17) — 167·174·176·177·178·179 에 넣음 + 180~184 새로 만들며 함께(Profile 36~40, 로그인·사진·시작 페이지·안티그래비티 Starter, 5개 약 20분, 모두 성공)
- **알아낸 것**
  - '시작 시 설정'(`session.restore_on_startup=4`·`startup_urls`)은 **Secure Preferences** 에 있다(보호된 설정, `protection.macs.session` 에 해시). 그래서 `Preferences` 만 보면 모든 프로필이 비어 보이고, 매니저 `write_startup_preferences`(ISSUE-019)처럼 `Preferences` 에 써도 Chrome 이 무시·되돌린다 → **설정 화면으로만** 바꾼다.
  - 선생님이 손으로 대부분 claude.ai 로 맞춰 두셨고 167·174·176·177·178 만 비어 있었다(1427·160 은 '중단한 위치에서 계속'=1, 그대로 둠).
  - 화면: 명령줄 `chrome://settings/onStartup` 은 새 탭만 → 주소창 `EditControl '주소창 및 검색창'` SetValue + Enter. 라디오 `'특정 페이지 또는 페이지 모음 열기'` 는 `SelectionItem.Select`·`Invoke`·`DoDefaultAction` 이 **안 먹고 Click 만** 됨. `'새 페이지 추가'` 는 `HyperlinkControl`(Invoke 됨). 대화상자 `EditControl '사이트 URL'(input)` + `ButtonControl '추가'(actionButton)` — **칸에 포커스를 줘야** SetValue 뒤 '추가'가 켜짐. **대화상자가 뜨면 뒤 라디오가 접근성 목록에서 사라짐**(처음 판이 라디오를 기다리다 60초 멈춤).
- **한 것**: `new_profile.py` `set_startup(folder, url)` — 새 창 하나 열고 그 창에서만 하고 닫음(켜져 있던 창 그대로), 이미 있으면 건너뜀(`startup_urls` 가 Secure Preferences 를 읽음). 만들기 순서 사진 다음에 넣고(`--skip-startup`, `--startup-url`), 있는 프로필엔 `--startup-only`.
- **매니저 메뉴도 고침(12-18 오후)**: '🛠 → 시작 페이지 일괄 설정(claude.ai)…' — 효과 없던 `Preferences` 쓰기(`write_startup_preferences`)와 정의 안 된 `open_url_in_window`(NameError, ISSUE-076 곁에서 본 것)·테마 탭 칸을 빼고, 고른 프로필(없으면 Claude 작업 계정 `claude_sids` — 미배정·제외·엣지 빼고) 중 주소가 없는 폴더만(`startup_pending`) `new_profile.py --folder <폴더> --startup-url <주소>` 를 창 없이 띄움. 결과 `startup_pages.log`, automation.log 한 줄. 1427·160 처럼 '계속하기'인 계정도 고르면 특정 페이지로 바뀜.
- **180~184 쓰임(선생님 12-18)**: **안티그래비티 전용** — 매니저 그룹은 '미분류' 그대로(Claude 웹 작업자로 안 씀). claude.ai 로그인은 그래도 자동으로 해 둠(PC 비울 때, `new_profile.py` 에 단계 추가 예정).
- **관련 파일**: `new_profile.py`(`set_startup`·`startup_urls`·`--folder`), `chrome_profiles.py`(`startup_pending`·`StartupSettingsDialog`·`startup_scope`·`open_startup_settings`), `test_new_profile.py`, `test_chrome_profiles_ui.py`
- → 노하우: KNOWHOW.md §3 '새 프로필 만들기' 줄

### ISSUE-134: 띠가 다른 모니터로 넘어가 매니저를 옮겨도 그대로 · 띠에 작업(대화 제목)이 안 나옴 (2026-12-18 09:08, 선생님 캡처 "오른쪽 세로줄이 화살표 위에꺼 누르다가 다른 모니터로 넘어갔는데 크롬프로필이 왼쪽모니터에 있어도 계속 오른쪽에 남아있고 세로줄에는 작업이 안나온다")
- **상태**: 🟡 고침 — 선생님 실제 화면 확인 대기
- **원인**: ① `SideBar.place` 가 띠 **자신이 있는** 모니터(`self.screen()`)에 자리를 잡아, 접기·펴기(◀) 때 한 번 옆 모니터로 밀리면 거기 계속 남음. ② 띠 줄의 대화 칸은 열린 창 제목(`chat_title`)·상태 줄(`work.doing`)만 써서 **창이 닫힌 계정은 빈 칸**(캡처의 💤 줄 모두 `|` 뒤가 비었음). 엣지 이름 `Edge · 한멜` 은 6자로 잘려 `Edge ·`.
- **고침**: ① `target_screen()` = 매니저 창의 모니터. 3초 새로 고침마다 다르면 옛 모니터 AppBar 자리를 돌려주고(`ABM_REMOVE`) 새 모니터에 다시 잡음. ② `card_line` 대화 칸: 열린 창 제목 → 상태 줄 → 닫을 때 적은 제목(`closed.title`) → 기억한 작업 대화(`recent.title`, ISSUE-131 기록 제목까지). 멈춘 것은 멈춘 대화 제목 + 이름 옆 작은 `11시`/`11시반`(ISSUE-132), 전체 시각은 풍선 도움말. ③ 엣지는 `E(한멜)`·`E(lee)`(이메일 앞부분). 트리·작업 탭도 같은 `short_name`·`card_line` 을 써서 함께 바뀜.
- **시험**: `test_side_bar.py` 2개 더. 전체 301 중 실패 1 = `test_config_merge.py::test_closed_states_survive_onedrive_revert`(고치기 전부터, 무관).
- → 노하우: KNOWHOW §5 한 줄(띠 모니터)
- **관련 파일**: `side_bar.py`(`target_screen`·`place`·`short_name`·`resume_hour`·`card_line`), `chrome_profiles.py`(`card_recent` 제목)

### ISSUE-133: 매니저에서 PC 전원(절전) 관리 — 윈도우에서 절전을 켜 놨는데 안 잠드는 것 같음 (2026-12-18, 선생님 "지금 절전모드가 꺼져있는 것 같던데 크롬프로필이 전원관리도 되면 좋겠네 내가 윈도우에서 절전모드다 켜놨는데 전에 클로드코드로 꺼놔서인지 안켜지는듯 … 이것도 추후에")
- **상태**: 🟡 2단계 코드(12-18 밤, 안티그래비티) — 선생님이 설치 단추·UAC 한 번
- **본 것(12-18, 집 PC, 읽기만)**: 전원 설정은 살아 있음 — `powercfg /q` 절전(STANDBYIDLE) AC **60분**(0xe10)·DC 10분, 화면 끄기 AC 5분·DC 2분. `powercfg /requests`(무엇이 잠을 막는지)는 관리자 권한이 없어 빈 결과. 매니저에는 `keep_system_awake`(ISSUE-068 — 소진 계정 '시각 예약'을 기다리는 동안 `SetThreadExecutionState(ES_SYSTEM_REQUIRED)`)가 있으나 이 PC automation.log 에 '시각 예약 절전 막기' 줄이 없어 이번 원인은 아닌 듯. 다른 후보: 크롬 탭의 소리·영상, 켜 둔 서버·Codex/작업반장 실행, 예전에 Claude Code 가 바꾼 설정(`powercfg /requestsoverride`·최대 절전 끔 등).
- **안**
  1. 매니저 🛠 ▾ '전원' 칸: 지금 절전·화면 끄기 시간(AC/DC), **지금 잠을 막는 것 목록**(`powercfg /requests` — 관리자 권한이 필요하니 처음 한 번 '관리자로 실행' 작업 스케줄러 작업을 만들어 결과 파일만 읽음), 매니저 자신이 막는 중이면 그 까닭(시각 예약 n분 남음).
  2. 단추: 절전 시간 바꾸기(`powercfg /change standby-timeout-ac N`), 막는 프로그램 무시 목록(`/requestsoverride`) 보기·지우기, '오늘 밤만 깨어 있기'·'지금 잠들기'.
  3. 세로 띠 아래에 작은 표시(🌙 60분 · ☕ 막는 중: Chrome 소리).
- **1단계(12-18)**:
  - **한 일**: `power.py`(`parse_powercfg_q`·`read_power`·`parse_powercfg_requests`·`read_requests`·`standby_command`·`set_standby`·`format_minutes`) 추가, `chrome_profiles.py` `🛠 도구 ▾ → 💤 전원(절전) 관리…`(`PowerDialog`·`Manager.power_awake_status`·`Manager.manage_power`) 추가. 절전·화면 끄기·최대 절전 AC/DC 표('안 함' 표시), 매니저 절전 막기 상태(시각 예약 남은 분), `powercfg /requests` 목록/권한 안내, 확인 창 후 절전 시간 변경(`0=안 함`) 및 표 갱신.
  - **이 PC `powercfg /q` 출력 꼴(실측)**: 한국어 Windows(`ConsoleCP=65001`, 바이트 **UTF-8**, 다른 PC 는 `cp949` 가능 → UTF-8 먼저 후 `cp949` 폴백), `가능한 최소/최대/증가: 0x...`(6칸 들여쓰기) 뒤에 `현재 AC 전원 설정 색인: 0x00000e10`(4칸)·`현재 DC 전원 설정 색인: 0x00000258`(4칸). 현재 읽은 값: 절전 AC 60분·DC 10분, 화면 끄기 AC 5분·DC 2분, 최대 절전 AC·DC 안 함(0). `powercfg /requests` 는 비관리자 환경에서 종료 코드 1(UTF-8 stderr `이 명령에는 관리자 권한이 필요하며…`), 4건 조회 총 0.188초.
  - **시험**: `test_power.py` (`parse_powercfg_q` 한/영/타언어·0·오류, `read_power` UTF-8/cp949, `/requests` 혼합·빈·권한 오류, `standby_command`, `set_standby` 가짜 subprocess 0/1, `PowerDialog` offscreen 생성·변경·실패 경고·메뉴 항목).
- **2단계(12-18)**:
  - **한 일**: `power.py` 에 관리자 작업 `MySkills-PowerRequests`(트리거 없음, `RunLevel Highest`, 현재 사용자 Interactive) 설치·실행·삭제(`requests_task_installed`·`install_task_command`·`install_requests_task`·`uninstall_requests_task`·`run_requests_task`·`parse_requests_override`·`read_requests_override`) 추가. 작업 실행 시 `chcp 65001`+`OutputEncoding=UTF-8` 로 `powercfg /requests` 와 `/requestsoverride` 를 `TIMESTAMP:` 머리줄과 함께 `data_dir()/power_requests.txt`(UTF-8)에 저장하고, `run_requests_task` 는 `schtasks /run` 뒤 시각 머리줄이 새로워질 때까지(기본 10초) 기다려 읽는다. `PowerDialog` 에 `관리자 작업 설치…` 단추(안 됐을 때만 보임 → UAC 안내 확인 창 → `ShellExecuteW` `runas` 설치 → 바로 재조회), `무시 목록 (powercfg /requestsoverride)` 칸(보기만), 뒤 스레드·`Signal` 비동기 읽기(`_PowerRequestsReader`)를 붙임.
  - **안전**: 실행 명령은 외부 입력을 받지 않고 `data_dir()` 고정 경로만 제어문자 검사·따옴표 감싸기로 전달, 실제 작업 등록·`runas` 는 시험에서 부르지 않음(대역).
  - **시험**: `test_power.py` (`schtasks /query` 성공·실패·예외, 설치 명령 작업명·Highest·무트리거·경로 따옴표·제어문자 거부, `ShellExecuteW` `runas` 설치·UAC 취소·삭제 대역, 시각 머리줄 갱신·시간 초과·실패 즉시 반환, `parse_requests_override`, `PowerDialog` offscreen 설치 안 됨→단추/설치 후 즉시 목록·설치 됨→목록·무시 목록 표시).
- → 노하우: KNOWHOW.md `전원(power.py)` 줄
- **관련 파일**: `power.py`, `chrome_profiles.py`(`_PowerRequestsReader`·`PowerDialog`·`power_awake_status`·`manage_power`·`automation_menu`), `test_power.py`, `SKILL.md`, `side_bar.py`(3단계)

### ISSUE-132: 띠·트리에서 엣지는 'Edge'만 보여 누군지 모름 · 멈춘 것은 시각만 작게, 대화 칸엔 멈춘 대화 제목 (2026-12-18, 선생님 캡처 — 띠 `✅ Edge | 교육과정 협…`·`❓ Edge | 교사 다면평…`·`⏸ 163 | ⏸ 11:10까지…`)
- **상태**: 🟡 고침(12-18, ISSUE-134 와 함께) — 선생님 확인 대기
- **선생님 말씀**: "엣지의 경우 엣지의 뭔지 알 수 있으려면 다르게 표시해야 할 듯 E(한멜) 이런 형태가 나을 듯. 멈춘 것들 시간 표시도 되고 뭐 하다 멈췄는지도 보이면 좋겠음. 시간 표시는 살짝 이름 나오는 곳 옆에 분 필요 없이 시각 9시나 뭐 그 정도만 살짝, 어차피 정지 표시는 아이디 옆에 있으니 대화가 멈춘 것도 옆에 나오면 좋겠음."
- **원인**: `short_name` 이 엣지 프로필 이름 `Edge (…)` 의 괄호 앞만 써서 모두 'Edge'. 멈춘 카드는 대화 칸에 `⏸ 11:10까지 …`(kind_note)를 넣어 무슨 대화였는지가 밀려남.
- **안**
  1. 엣지 이름: `E(<짧은 이름>)` — 괄호 안은 엣지 프로필 이름·이메일 앞부분에서(예: `E(한멜)`), 이름 칸 6자 규칙 안에서. 크롬은 그대로(작업자 이름 → 번호).
  2. 멈춤: 이름 칸 옆에 작게 흐린 글씨로 **풀리는 시각의 '시'만**(`11시`, 30분 넘으면 `11시반` 정도 — 분 단위·'까지'·남은 분 없음). ⏸ 아이콘은 이미 줄 앞에 있음.
  3. 대화 칸: 멈춘 것도 **멈춘 대화 제목**(닫을 때 적은 `closed_state.title` 또는 작업 대화 `work_chat.title`, ISSUE-131) — 풀리는 시각 글은 풍선 도움말로.
  4. 띠·트리 '작업자 · 작업 · 상태'·작업 탭 모두 같은 규칙.
- → 노하우: 없음(아직 안 함)
- **관련 파일**: `side_bar.py`(`short_name`·`card_line`), `chrome_profiles.py`(트리 칸·작업 탭)

### ISSUE-131: 확인차 옛 대화를 열면 '지금 하는 대화'가 바뀌어 할 일을 놓침 + PC 가 바뀌면 옛 대화로 남음 (2026-12-18, 선생님 "확인차 크롬프로필 대화를 이것저것 열다보면 최근 대화가 바뀌게 되어 지금 크롬프로필에 이전 대화를 작업하고 있다고 착각하게 되어 내가 해야할일을 못보고 놓치는게 확인이 되니 … 클로드는 언제 만들었냐에 상관없이 내가 언제 열어봤냐를 기준으로 위에서 아래로 표시해주기 때문 … pc가 바뀔때도 작업하고 최신화된 내용이 안넘어가면 그전 기록으로 남아 있어서 또 지금 하고 있는 대화로 최신화 안되는 것도 있다")
- **상태**: 🟡 다시 고침(12-18) — 선생님 실제 창 확인 대기
- **총괄 검토(12-18)**: Codex 16분, 세 단계를 한 커밋으로. 고친 것: ① 작업 활동을 '글 수·총 길이 늘어남'으로 봐서 옛 대화를 열고 위로 굴려 앞 글이 더 읽혀도 활동으로 셈 → **마지막 글만** 비교(마지막 답이 길어짐·예전 마지막 글 뒤에 새 글) ② 작업 대화를 아직 모르는 계정은 모든 대화에 `👁 보는 중` → 모르면 안 붙임 ③ 그룹 묶기를 끌 때 앱 ID 만 되돌리고 Chrome 이 붙여 둔 다시 켜기 속성(고정 단추용)은 그룹 값으로 남음 → 원래 값도 창 속성에 보관했다 되돌림. 실제 창 시험: 묶음 `MySkills.Group.1` → 매니저는 원래 ID 로 읽음 → 풀면 ID·다시 켜기 속성 모두 원래대로. 남은 것(Codex 보고): 모든 자동 보내기 경로가 활동으로 연결되진 않음(답하는 중·새 글로 대부분 잡힘), 작업반장 `pick` 연결.
- **선생님 확인(12-18 08:10 무렵, 새 판 08:09 켜짐)**: "그대로라는 말은 계속 바뀐다는" — 옛 대화를 열면 여전히 '지금 하는 대화'가 바뀜. PC 를 바꿔야 해서 기록만.
- **총괄 첫 진단(같은 때, 기록만 봄)**: 이 PC 데이터 폴더·공유 폴더 어디에도 `work_chats.*.json` 이 아직 없음 → `work_chats_records` 가 비어 **모든 표시가 예전처럼 `last_chat_urls`(마지막으로 연 대화)로 되돌아감**. 고친 코드는 '작업 활동을 한 번 본 뒤'에만 효과가 있고, 그 전엔 옛 동작 그대로. 다음에 고칠 것:
  1. 작업 대화를 모를 때 `last_chat_urls` 로 되돌아가지 말 것 — 켤 때 이미 있는 기록에서 채움: automation.log 의 보냄·'계속'·맡기기 줄, `chat_history` 의 상태(답하는 중·끝남), 소진으로 닫을 때 적은 `closed_states` title·url, 작업 현황 `todo_items[].chats`. 그래도 없으면 '작업 대화 모름'(흐리게), 열린 대화는 `👁` 로만.
  2. `write_work_chats` 가 실제로 불리는지(30초 묶음·처음 쓰기) — 파일이 안 생긴 까닭(활동 판정이 한 번도 참이 안 됐는지, 쓰기 위치 `CONFIG.parent` 가 공유 폴더인지).
  3. 트리 '작업자 · 작업 · 상태'·띠·작업 탭·현황판 카드가 모두 작업 대화 우선 함수를 쓰는지 — 한 곳이라도 `recent_chats`(사이드바 목록 위쪽 = 연 순서)를 '지금 하는 일'로 쓰면 그대로 바뀜. 먼저 `python state_log.py --hours 1 --name <창>` 으로 어느 칸이 바뀌는지.
- **다시 고침(12-18 08:55~, 총괄 Claude Code, DESKTOP-75CHOPF)**: 진단 — 기록 파일은 생겼지만(`work_chats.PC.json` 08:21, 계정 1개뿐) ① 활동 판정이 '답하는 중을 마침 봄·매니저가 켜진 뒤 글이 늘어남'뿐이라 거의 안 잡힘(켤 때·PC 바꿀 때는 지문이 비어 늘어남을 못 봄), ② **띠·현황판 카드(`dashboard_card`)·트리 상태(`key_states`)는 작업 대화를 아예 안 쓰고 열린 창이 보는 대화의 제목·상태를 그대로 씀** — 작업 대화는 툴팁용 `card_recent`·`recent_chat_mark` 에만 쓰였음. 고침:
  1. 활동 시각을 화면의 **마지막 메시지 시각 글**('5분 전'·'1시간 전'·'어제'·'3일 전', `_WHEN`)로도 잡음 — 단위만큼 넉넉히 옛쪽으로(`1시간 전` = 2시간 전으로 셈, `work_chats.age_upper_minutes`). 다른 대화는 **지금 기록보다 늦을 때만** 바꾸고(`is_newer`), 같은 대화는 2분 넘게 늦을 때만 다시 씀. → 확인차 연 옛 대화는 시각이 이르므로 안 바뀌고, 켜자마자·다른 PC 에서도 첫 읽기부터 기록이 채워짐. 선생님이 옛 대화에 글을 보내면 그게 작업 대화가 됨(맞는 동작).
  2. `viewing_other(hwnd)`: 창이 작업 대화가 아닌 대화를 보면 카드·트리는 **작업 대화 제목 + chat_history 에 남은 마지막 상태**, 설명에 `👁 보는 중: …`. 그 창의 답 보내기·명령 단추는 끔(보는 대화에 잘못 보내지 않게), 카드 대화 주소는 작업 대화.
  3. 3분마다 다시 읽을 때 30초 묶음으로 아직 안 쓴 이 PC 기록을 잃지 않게 메모리 쪽과 합침(`merge_rows`).
  - 시험: `test_work_chats.py` 4개 더(시각 글 넉넉히·옛 대화는 안 바뀜·모를 땐 기록·안 쓴 기록 보존). 전체 299 중 `test_config_merge.py::test_closed_states_survive_onedrive_revert` 1개는 **고치기 전 코드에서도 실패**(이번 일과 무관, 남김), 포그라운드 타이밍 시험 1개는 따로 돌리면 통과. `test_board_cards` 의 가짜 객체에 `sid`·`work_chats_records` 를 더해 131 첫 판 뒤 깨져 있던 시험을 고침.
  - 남은 것: 선생님 실제 창 확인(옛 대화를 열어도 띠 제목이 그대로인지, 👁 표시), 작업반장 `pick`·`track` 연결, 화면에 시각 글이 안 읽히는 대화는 예전처럼 '답하는 중·새 글'로만 잡힘.
- **원인(코드로 확인)**
  1. **'마지막으로 연 대화' = 작업 대화로 봄**: `card_recent`·`recent_chat_mark` 가 공유 설정 `last_chat_urls[계정]`(그 계정 창이 **마지막으로 연** 대화)을 '지금 하는 일'로 보여 줌. claude.ai 사이드바 대화 목록(`recent_chats`, ISSUE-049)도 **연 순서**라 선생님이 확인하려고 옛 대화를 열면 맨 위로 올라옴 → 매니저·띠·현황판이 옛 대화를 작업 중으로 보여 주고, 진짜 작업 대화의 ❓·끝남을 놓침.
  2. **PC 사이**: `last_chat_urls`·`chat_history` 는 공유 설정이지만 공유 설정은 '쓰는 PC' 한 곳만 저장(ISSUE-066) → 다른 PC 에서 일한 대화가 안 넘어오거나, 늦게 저장된 옛 값이 덮음.
- **안**
  1. **작업 대화 = 마지막 '작업 활동'이 있던 대화**: 활동 = 답하는 중을 봄 · Claude 답 글이 늘어남 · 매니저/작업반장이 보냄(맡기기·계속·답 보내기·이어서). **열기만 한 것(새 글 없음)은 활동 아님.** 계정마다 `work_chat = {url, title, active_at, pc}` 로 따로 기억(`last_chat_urls` 는 '마지막으로 본 대화'로 남김).
  2. **표시**: 띠·트리 '작업자 · 작업 · 상태'·작업 탭·현황판은 작업 대화 기준. 지금 창이 다른 대화를 보고 있으면 옆에 흐리게 `👁 보는 중: …`(그 대화를 작업으로 바꾸려면 [이걸로 작업] 한 번). 사이드바 목록은 순서를 믿지 않고 우리가 적은 `active_at` 으로 정렬해 보여 줌.
  3. **PC 사이 넘기기**: 작업 대화 기록은 공유 폴더에 **PC 마다 자기 파일**(`work_chats.<PC 이름>.json`, 그 PC 만 씀 — 쓰는 PC 제한·OneDrive 충돌 없음) → 읽을 때 모든 PC 파일을 합쳐 계정마다 `active_at` 가 가장 늦은 것. 매니저를 켤 때·3분마다 다시 읽음.
  4. 작업반장 `pick`·`track`(util-worker-foreman)도 같은 작업 대화를 보게(대화 제목·연 순서 대신).
- **구현(2026-12-18)**: 창에서 답하는 중이거나 메시지 수·총 길이가 증가할 때 `work_chat` 을 갱신하고, 미리보기 우클릭으로 직접 지정 가능. 카드·작업 표시는 작업 대화를 우선한다. PC별 파일을 합쳐 늦은 기록을 택하며 손상 파일은 건너뛴다. 작업반장·현황판의 보는 중 표시와 매니저 발신 동작 연결은 남음.
- **시험**: `test_work_chats.py` 는 PC 파일 병합·손상 파일·변경 없는 쓰기·그룹 ID 지정 순서를 확인. 지정 UI 회귀 묶음과 새 시험 137개 통과(첫 실행의 포그라운드 타이밍·설정 동기화 세 시험은 재실행 시 통과). 실제 Chrome 작업표시줄은 확인 필요.
- → 노하우: 고치면 KNOWHOW §2 표 '지금 하는 대화가 엉뚱함' 줄
- **관련 파일**: `chrome_profiles.py`(`card_recent`·`recent_chat_mark`·`note_history`·`note_recent_chats`·`last_chat_urls`), `chat_watch.py`, `config_merge.py`·`config_path.py`(공유 폴더), `side_bar.py`, `../util-worker-foreman/handoff.py`

### ISSUE-130: 대화 제목을 작업 중심으로(T129·MR80 포함) + 이름이 길어 대화 제목이 안 보이는 것 (2026-12-18, 선생님 "채팅 제목도 작업위주로 바꾸면 보기 좋을것 같다. 오른쪽 세로줄에는 최근 작업한 대화가 뜨는데 이름이 길면 대화가 안뜨는게 아쉬워서 특히 엣지의 경우 이런건 이름칸을 줄이고 옆에 대화 목록 보이게 그리고 대화제목에는 mr80이나 t129같은 것도 포함되게")
- **상태**: 🟡 코드 완료 — 교사 실제 화면 확인 남음
- **지금**: `rename_chats_by_task`(🛠 메뉴 '작업 이름으로 대화 제목 바꾸기')가 있으나 **손으로** 부르고, 본문에서 `T19` 꼴만 찾는다(MR·PR 번호 없음). 맡김표 [맡기기]·작업반장 `drafts --new` 로 새 대화를 열어도 제목은 claude.ai 가 지은 것(예: '홈페이지 관리 이관 작업')이라 현황판·띠·트리에서 무슨 일인지 번호로 안 맞음.
- **안**
  1. **제목 꼴**: `T129 스킬 계정 복사` · 검토·합치기 대화는 `MR80 검토 · T123 자기소개` (분야 꼴은 ISSUE-118 이 정해지면 `T홈129`). 맨 앞이 번호라 좁은 칸에서도 번호는 보임.
  2. **저절로 붙이기**: (가) 맡김표·현황판 [맡기기]/[새 대화로 맡기기]·작업반장 맡김 글에 T 번호가 있으면 새 대화가 생기는 순간(`link_todo_chats`) 그 제목으로, (나) 대화 본문(작업자 답)에 `MR !80`·`PR #80`·`T129` 가 처음 나오면 20초 읽기 때 앞에 붙임 — 이미 번호로 시작하면 안 바꿈, 손으로 바꾼 제목(✎)은 건드리지 않음, 창이 가려져 있어도 되는 방식만(이름 바꾸기 안전장치 ISSUE-042 그대로), 한 대화에 한 번.
  3. **이름 칸 줄이기**: 띠 줄은 `[번호 아이콘] 짧은 이름(최대 6자 — 작업자 이름, 없으면 프로필 이름의 앞부분·이메일 앞부분) │ 대화 제목` 두 칸으로, 대화 제목이 남은 폭 전부(넘치면 끝을 …). 엣지처럼 프로필 이름이 긴 것('프로필 1 (lee…@…)')도 이름 칸은 고정 폭. 트리의 '작업자 · 작업 · 상태' 칸(ISSUE-129)도 같은 규칙 — 이름 칸은 좁게, 옆에 대화 제목.
  4. 대화 목록(최근 3개, ISSUE-049)도 번호가 앞에 오니 띠 풍선 도움말·트리 펼침에서 번호로 찾기 쉬움.
- → 노하우: KNOWHOW.md §5 — 제목 자동 변경은 유휴 대기·주소별 보호
- **구현·시험 기록**: 제목 자동화 설정 기본 켬. 맡김표 연결·20초 읽기에서 기존 이름 변경 안전 경로에 유휴 대기 후 연결하고, 이미 번호로 시작하거나 직접 ✎ 바꾼 주소는 건너뛴다. 제목 추출 T·MR·PR, 맡김표 제목, 한 번만, 수동 제목 보호, 이름 6자·최근 대화 말풍선 시험 추가.
- **관련 파일**: `chrome_profiles.py`(`rename_chats_by_task`·`extract_task_title`·`link_todo_chats`·`rename_chat_from_dashboard`), `side_bar.py`(`card_line`), `../util-worker-foreman/handoff.py`(`drafts --new`)

### ISSUE-129: 매니저 화면 개편 — 오른쪽은 그룹별 작업 목록, 현황판은 매니저 탭, 트리 칸 합치기·시작 URL 빼기 (2026-12-18, 선생님 "현황판은 다시 열어서 확인해야되니 잘안보게되니 크롬프로필 프로그램 새탭으로 하던지 … 작업자/저장소, 작업/상태를 통합해서 그 작업자가 무슨 작업을 하고 있고 상태가 뭔지 … 시작 url은 필요가 없을것 같다. 미리보기 또한 창의 크기가 너무 작아 글자가 어차피 안 읽히므로 오른쪽은 그룹별로 작업 중심으로 … t129는 누가 맡아서 하고 있고 혹은 검토나 병합이 필요하고 등을 순서대로 주욱 그룹별로")
- **상태**: 🟡 1–3단계 코드 완료 — 교사 실제 화면 확인 남음
- **1단계 한 일·시험·남은 것**: 트리에서 시작 URL 표시를 빼고 우클릭·시작 URL 설정은 유지. 작업자·저장소와 작업·상태를 한 칸으로 합쳤고 코덱스·안티그래비티 열 인덱스를 당김. 옛 열 설정은 새 기본 배치로 초기화. 트리 헤더·일괄 시작 URL·quota 인덱스 관련 시험 2개 통과. 남음: 오른쪽 작업·할 일 탭과 제목 기능.
- **2단계 한 일·시험·남은 것**: 오른쪽을 작업·할 일·미리보기 탭으로 나누고 작업/할 일 위젯은 `dashboard_state()` 자료만 사용. 작업 그룹 접기·스크롤을 유지하고 활성 탭에서만 3초 갱신. 작업자 창 활성화는 `side_bar_activate` 경로. 합성 카드 정렬·할 일 칸·클릭·비활성 타이머 시험 추가(1 passed). 남음: 제목 자동화와 가짜 상태 화면 캡처.
- **3단계 한 일·시험·남은 것**: `extract_task_title`을 하나로 합쳐 T/MR/PR 꼴을 추출. 맡김표 연결 및 20초 읽기는 `when_idle`→기존 이름 변경 길로 제목을 바꾸며 주소별 1회·사람 ✎ 수정 보호 설정을 둠. 공유 설정 체크 기본 켬. 띠·트리 이름 6자, 말풍선 최근 대화 3개. 제목·보호·맡김표 제목 시험 통과. 가짜 상태 작업/할 일 탭 그림을 작업 폴더 밖 임시 폴더에 저장해 확인. 전체 지정 시험 134 passed, 8 warnings (69.11초); 간헐 시험 `test_read_bg_claude_tab_peek_and_restore`는 이 실행에서 통과.
- **총괄 검토(12-18)**: Codex 가 세 단계를 단계별 커밋으로 끝냄(38분). 고친 것: 이번 일에 TASKS 의 엉뚱한 번호 T129(Skills 계정 복사)로 `task/T129-chrome-manager-1` 시작 가지를 원격에 올림 → 지움·그 일지 커밋 뺌(다른 작업자가 T129 를 '하는 중'으로 볼 뻔) / 작업 탭 이름이 6자로 안 줄고 `T123 · T123 …` 겹침 → `short_name`·번호 겹침 제거. 시험 133 passed(+가끔 실패 1).
- **지금**: 매니저 = 왼쪽 트리(칸: 그룹/프로필 · 창 · 작업·상태 · 시작 URL · 코덱스 · 안티그래비티 · 작업자·저장소) + 오른쪽 창 미리보기 그림. 현황판은 브라우저 탭(127.0.0.1:8765)이라 따로 열어야 해서 잘 안 보게 됨. 미리보기 그림은 너무 작아 글이 안 읽힘.
- **안**
  1. **오른쪽 = 그룹별 작업 목록**(미리보기 그림 대신, 그림은 탭 하나로 남기거나 마우스 올릴 때만): 그룹 제목 아래 **T 번호 순서**로 한 줄씩 — `T129 · 스킬 계정 복사 · 👤 176 맡음 · ✍ 진행` / `T123 · 자기소개 설문 · 🔀 합치기 필요(MR !45 검토 통과)` / `T140 · 3D 공작소 · 🔍 검토 필요`. 안 끝난 일 먼저(🔍·🔀·❓ 처럼 선생님·작업자 손이 필요한 것 위), 끝난 일은 5일 안만 흐리게(ISSUE-119 와 같은 규칙). 줄 클릭 = 그 작업자 창 앞으로 / 맡은 사람 없으면 [맡기기] / MR 은 주소 열기. 데이터는 이미 읽는 저장소 작업표(TASKS·일지·커밋)·맡김표·작업 현황(ISSUE-071) + MR/PR 상태(119).
  2. **현황판을 매니저 안 탭으로**: 오른쪽을 탭 `[작업] [할 일] [미리보기]` — '할 일' 탭이 지금 현황판의 '내가 할 일'·작업 상태 세 칸(⏸ ❓ ✅)을 Qt 로 그림(같은 `dashboard_state()`). 브라우저 현황판은 휴대폰·자세히 보기로 그대로. (PySide6 웹 엔진은 설치돼 있지 않음 — 넣으면 수백 MB라 Qt 로 직접 그림.)
  3. **트리 칸 합치기**: '작업자 · 저장소' + '작업·상태' → 한 칸 **'작업자 · 작업 · 상태'**(예: `소연 · T129 스킬 복사 · ✍ 답하는 중`, ⏸ 시각·❓ 는 색). 저장소 일지 줄은 풍선 도움말로.
  4. **'시작 URL' 칸 빼기**(기능은 오른쪽 클릭 메뉴에 그대로 — 지울 일 없음). 칸 순서·너비는 저장된 값이 있어도 새 판에서 한 번 맞춤.
- **띠(126)와 관계**: 띠는 늘 보이는 요약(프로필마다 한 줄, 할 일 6줄), 매니저 오른쪽은 작업 전체 목록. 같은 데이터·같은 아이콘·색.
- → 노하우: KNOWHOW.md §5 — 트리 열 배치 버전
- **관련 파일**: `chrome_profiles.py`(트리 헤더·`dashboard_state`·`task_rows`·미리보기 칸), `task_board.py`, `work_board.py`

### ISSUE-128: 미리보기 그림 대신 '누가 · 무슨 일 · 무슨 요청' 한 줄 (2026-12-18, 선생님 "크롬프로필 미리보기 대신에 간단하게 누가 무슨 작업하고 있고 검토/병합요청인지 코드실행요청인지 답변요청인지 뭐 그런 정보들이 내눈에 보기 쉽게")
- **상태**: 🟡 1단계 코드 됨 — 선생님 PC 화면 확인 남음
- **1단계 한 일·시험·남은 것**: `side_bar.py` 에 오른쪽 AppBar 띠, 프로필 상태 한 줄·할 일 6줄·접힘/펼침·Ctrl+Alt+B 를 연결. 순수 함수와 AppBar NEW→SETPOS→REMOVE·닫기 시험 추가. PySide6 화면·실제 Windows 최대화 창에서 자리 비움 및 포커스 미탈취 확인은 교사 PC 에서 남음. 검토/병합 요청은 카드·할 일의 글에서 찾고, 현황판 상태 데이터에 담기지 않은 경우 표시되지 않을 수 있음.
- **지금**: 매니저 오른쪽은 창 미리보기 그림(작게 줄어든 화면)이라 무슨 일인지·나한테 뭘 바라는지 글로 안 보인다. 그 정보(상태·마지막 답·명령 대기함·맡김표·저장소 작업표)는 현황판 `dashboard_state()` 에 이미 있다.
- **안**: 프로필마다 한 줄 카드 — `⑯ 소연 · T홈123 3D 공작소 고치기 · 🔍 검토 요청` 처럼 **[번호 사진] 작업자 · 일(대화 이름/T 번호) · 요청 종류 아이콘 + 짧은 글**.
  - 요청 종류(색으로 구분): 🔍 검토 / 🔀 합치기(MR·PR 이 검토 통과·합칠 것) · ⌨ 코드 실행(명령 대기함·답에 코드 블록) · ❓ 답변 필요(질문으로 끝남) · ⏸ 소진(풀리는 시각) · ✍ 답하는 중 · ✅ 끝남 · 💤 빈 창.
  - 줄 클릭 = 그 창 앞으로, 요청 아이콘 클릭 = 그 일 바로(답 칸 열기·명령 미리보기·MR 열기).
  - 같은 카드를 세로 띠(126)와 매니저 오른쪽(미리보기 그림 대신, 그림은 마우스 올릴 때만)에 쓴다.
- → 노하우: 없음(아직 안 함)
- **관련 파일**: `chrome_profiles.py`(`dashboard_card`·`recommend_action`·`card_commands`), `dashboard.py`

### ISSUE-127: 작업표시줄에서 크롬 프로필 매니저와 스킬 실행기가 한 'Python' 단추로 묶여 한 번 더 골라야 함 (2026-12-18, 선생님 "같은 파이썬 프로그램이라 한번클릭한후 골라줘야 한다 사람을 위해서는 이런 한번더 클릭까지 안할수 있는")
- **상태**: 🟡 코드 됨 — 선생님 PC 에서 단추가 따로 뜨는지·고정 확인
- **원인**: 둘 다 `pythonw` 로 돌아 윈도우가 같은 앱(pythonw.exe)으로 보고 작업표시줄 단추 하나에 묶음(캡처: Python 단추 위 '스킬 실행…'·'Chrome·Edge 프…' 두 미리보기).
- **해결**: `taskbar_id.py`(두 스킬에 각자 — 공용 코드 안 만듦) — QApplication 전에 `SetCurrentProcessExplicitAppUserModelID`(`MySkills.ChromeProfiles` / `MySkills.SkillLauncher`), 창을 띄운 뒤 창 속성에 다시 켜기 명령(`pythonw "<스크립트>"`)·이름·아이콘(데이터 폴더 `app_icon.ico`, 파란 C / 초록 S 둥근 네모)·앱 ID. → 단추가 따로, 아이콘도 따로, 오른쪽 클릭 '작업 표시줄에 고정'이 pythonw 가 아니라 그 앱으로 고정됨 → **고정한 순서대로 `Win+숫자`** 로 켜기·앞으로(윈도우 기본 단축키, 따로 만들 것 없음).
- **시험**: 시험 창에서 앱 ID·다시 켜기 명령을 다시 읽어 확인, `.ico` 저장 확인, `test_chrome_profiles_ui.py` 한 개(매니저 만들기) 통과. 켜진 매니저는 '새 판이면 저절로 다시 켜기'로 새 단추가 됨.
- **선생님 할 일(한 번)**: 두 단추를 오른쪽 클릭 → 작업 표시줄에 고정 → 원하는 자리로 끌기(예: 1·2번이면 Win+1·Win+2). 예전 Python 고정 단추는 고정 해제.
- → 노하우: KNOWHOW §0 '작업표시줄 단추 = 앱 ID' 줄
- **관련 파일**: `taskbar_id.py`, `chrome_profiles.py`(`main`·창 아이콘), `../util-bat-launcher/taskbar_id.py`·`launcher.py`

### ISSUE-126: 작업표시줄에서 크롬 창을 그룹별로 모으기 (2026-12-18, 선생님 "크롬프로필 작업표시줄 위에 그룹별로 크롬이 모여있으면 어떤가")
- **상태**: 🟡 오른쪽 띠 1단계 + Chrome 그룹 단추 코드 — 실제 화면 확인 남음
- **총괄 검토에서 고친 것(12-18)**: ① `nativeEvent` 가 `winId()` 만드는 중(appbar 전)에 불려 **실제 화면에서 띠를 만들자마자 예외** — 가짜 API 시험으론 안 잡힘 ② `setGeometry(*rect)` 에 (왼·위·오른·아래)를 넣어 폭이 화면 너비가 됨 ③ 설정 체크 칸이 화면 어디에도 안 붙음(매니저 줄에 넣음)·단축키가 체크 칸과 따로 놂 ④ 시험(offscreen)에서도 진짜 `SHAppBarMessage` 를 불러 바탕화면 자리를 잡고 3초마다 상태를 만들어 ui 시험이 10초→2분·하나 실패 → offscreen 이면 API 안 부르고 띠도 안 띄움, 타이머는 보일 때만 ⑤ `from chrome_profiles import ROLE`(스크립트로 돌면 12k 줄을 두 번 읽음) → `Manager.side_bar_icon` ⑥ 요청 아이콘을 줄 맨 앞으로(뒤에 두니 240px 에서 잘림). 실제 화면 시험: 작업 영역 2560→2320 으로 줄고 닫으면 2560 으로 돌아옴, 앞 창 포커스 그대로.
- **지금**: Chrome 은 프로필마다 작업표시줄 단추가 따로(프로필마다 앱 ID) — 20개 넘게 늘어서 어느 그룹 창인지 모른다. 매니저 그룹은 매니저 트리 안에만 있다.
- **안 두 길**
  - **(가) 작업표시줄 단추를 그룹으로 합치기**: 매니저가 열린 창마다 창 속성 앱 ID(`PKEY_AppUserModel_ID`, `SHGetPropertyStoreForWindow`)를 그룹 것(`myskills.group.<그룹>`)으로 바꾼다 → 윈도우가 같은 그룹 창을 단추 하나로 묶고, 올리면 그 그룹 창 미리보기가 줄지어 뜸. 아이콘은 그룹 그림(창 속성 `RelaunchIconResource`). 조심: Chrome 이 앱 ID 를 다시 쓰는지(창 새로 만들 때 다시 붙임), 작업표시줄 고정·점프 목록이 그룹 기준으로 바뀜, 한 단추 안에서 프로필 구별은 미리보기 제목으로.
  - **(나) 작업표시줄 바로 위 얇은 그룹 막대**: 매니저가 화면 아래 가장자리에 붙는 띠(AppBar — 다른 창이 그 자리를 피함)에 그룹마다 칸 → 칸에 그 그룹 프로필 단추(상태 색 ⏸❓✅), 누르면 앞으로. ISSUE-123 관제 창과 한 창으로 합칠 수도 있음.
  - **(다) 오른쪽 세로 작업표시줄을 크롬 프로필 전용으로**(선생님 12-18 덧붙임 "혹은 오른쪽에 세로로 있는 작업표시줄을 우리 크롬프로필용으로 만들던가"): 매니저가 화면 오른쪽 가장자리에 붙는 세로 띠(AppBar `SHAppBarMessage(ABM_NEW/ABM_SETPOS, ABE_RIGHT)` — 최대화한 창도 그 자리를 비워 둠, 가려지지 않음). 위에서 아래로 그룹 제목 → 그 그룹 프로필 단추(번호 사진 아이콘·상태 색 ⏸❓✅·답하는 중 표시), 누르면 앞으로·없으면 열기, 우클릭은 매니저 메뉴 그대로. 아래쪽에 할 일 몇 줄(❓·🔍 검토·🔀 합칠 것·⌨ 명령).
  - **(다)는 ISSUE-123 관제 창과 한 창으로 합치는 것이 자연스럽다** — 늘 보이는 자리를 화면에서 떼어 두므로 반투명·항상 위가 필요 없고 다른 창을 가리지 않음. 접으면 아이콘만 남는 좁은 폭(예: 48px) ↔ 펼친 폭(예: 260px). 윈도우 작업표시줄은 그대로 두고(아래), 크롬 창만 이 띠에서 고르는 방식. 창 자리 단축키(ISSUE-122)의 칸 계산은 띠를 뺀 작업 영역 기준이라 그대로 맞음.
- **(가)도 함께(선생님 12-18 "아래쪽 작업표시줄에 같은 그룹끼리 모으는 것은 쉬우면 좀 어디 끼워서 맡기면")** — 쉽지만 함정 하나: **매니저는 창의 앱 ID 로 어느 프로필 창인지 알아낸다**(`chrome_profiles.py` 머리 설명, `Chrome.UserData.Profile4` 꼴). 그룹 ID 로 바꾸면 매니저(다시 켠 판 포함)가 창을 못 알아봄. 그래서:
  1. 바꾸기 전 원래 앱 ID 를 그 창 속성에 남김(`SetPropW` 에 `GlobalAddAtom` 값 — 창이 살아 있는 동안 남아 매니저를 다시 켜도 읽힘). 앱 ID 를 읽는 함수(195줄 근처)는 이 속성을 먼저 봄.
  2. 그룹 ID `MySkills.Group.<그룹 순번>` + 다시 켜기 이름(그룹 이름)·아이콘(그룹 색 둥근 네모, ISSUE-127 `taskbar_id.make_icon` 재사용). 새로 뜬 창은 창 목록을 읽을 때 붙임(이미 붙인 창은 건너뜀).
  3. 설정 체크 `작업표시줄에서 그룹별로 묶기`(이 PC 설정). 끌 때·매니저가 끝날 때 원래 ID 로 되돌림(크롬 프로필 고정 단추가 다시 맞게). 그룹 없는 프로필·🚫 제외·자동화용 기타 창은 건드리지 않음.
  4. 조심: 크롬이 창 ID 를 다시 쓰는지(탭 끌어 새 창·전체 화면) 실제 화면에서 확인, 작업표시줄 '창 묶기 안 함' 설정이면 단추가 붙어서만 놓임.
- **선생님 결정(12-18)**: **(다) + 관제 창(123) 합치기** — "오른쪽 세로 띠에 관제 창까지 합쳐서 해보자". 띠의 줄 내용은 ISSUE-128.
- **옛 정할 것**: (가)/(나)/(다). 총괄 생각: **(다) + 관제 창(123) 합치기**가 요구를 한 번에 채움 — 처음엔 그룹·프로필 단추만 있는 좁은 띠(👀 함께 모양 잡기) → 할 일 줄 → 관제 기능 순.
- → 노하우: `KNOWHOW.md` §5 — AppBar 숨김·종료 때 자리 반환
- **관련 파일**: `chrome_profiles.py`, `side_bar.py`, `test_side_bar.py`
- **그룹 단추 구현(2026-12-18)**: PC 설정 체크(기본 끔), Chrome 그룹 프로필 창에만 그룹 ID·표시 이름·아이콘·첫 프로필 실행 명령을 붙인다. 원래 ID 는 창 atom 속성에 보관해 매니저 재실행 뒤에도 읽고, 끄거나 종료하면 ID 를 복원한다. Edge·제외·미분류는 건너뜀. 모의 Win32 API 순서 시험과 실제 Chrome 창 시험은 남음.

### ISSUE-125: 이어서 할 때 '다음'을 입력해 보내다 가끔 실패 — 글자 입력 없이 '계속'·'다시 시도'·'다음' 단추만 찾아 누르기 (2026-12-18, 선생님 "이어하기 할때 다음을 복사해서 치니 가끔 오류 발생. 다음이나 계속시도를 찾아서 클릭하기")
- **상태**: ✅ 구현 (2026-12-18) — 실제 Chrome 창 확인은 총괄·선생님 몫 → ✅ 실제 확인(12-19 기록 판정 `confirm_check.py`: 누를 단추 없음(입력 안 함) 3번, 12-19 06:27)
- **기록(12-18 automation.log)**: `② 계속 일괄 진행` 06:01 `성공 166 — '다음' 보냄`, 06:03:53 `성공 1427 — '다음' 보냄` · **`실패 164 — 입력칸에 못 넣음`**. 같은 시각 `소진으로 연 창 단추` 163·168 `누를 단추 없음(그대로 둠)`. 12-14 에도 '다음' 보냄이 여러 번. 오류 로그(error.log) 끝에는 `page_url` 의 UIA `COMError(-2147220991, '이벤트에서 가입자를 불러낼 수 없습니다.')` — 창을 읽는 중 끊기는 것도 섞여 있음.
- **원인(지금 판단)**: 중단된 대화(내 메시지로 끝남)는 단추가 없으면 `continue_interrupted(send=)` 가 클립보드로 '다음'(그룹 설정, 없으면 '다음')을 붙여 넣고 보냄(ISSUE-053·097). 붙여 넣기는 포커스·클립보드·입력칸 찾기에 기대 가끔 실패하거나 엉뚱하게 들어간다.
- **안**: 이어서는 **기본이 단추만** — 입력 방식은 설정에서 켤 때만.
  1. 먼저 조사: 중단·소진·오류 대화에서 화면 단추를 UIA 로 모아(이름·자동화 ID) 어떤 단추가 나오나 — '계속'·'다시 시도'·'Retry'·'Continue'·'다음'·답 아래 ↻ 아이콘(이름이 '다시 시도'/'Retry' 인 작은 단추) · 내 메시지의 '다시 보내기'.
  2. `auto_click_names` 에 찾은 이름을 더하고, 중단된 대화도 `auto_click_once` 로. 마지막 답 근처 단추만(대화 위쪽 옛 단추 누르지 않게).
  3. 단추가 없으면 입력하지 않고 '누를 단추 없음'으로 현황판 ❓ 칸·알림.
  4. ISSUE-120(하나씩 이어서)이 이 길을 그대로 씀.
- **구현(12-18, 안티그래비티)**: `AUTO_CLICK_DEFAULT` 를 `["계속", "다시 시도", "Retry", "Continue", "다음", "다시 보내기"]` 로 넓히고 `auto_click_once` 가 기본(`near_last=True`)에서 마지막 `article` 하단(아래 60px 이내 포함)·채팅 입력칸 위쪽 범위만 찾아 아래쪽 단추부터 Invoke 하도록 제한(위쪽 옛 단추·입력칸 아래·사이드바 제외). `continue_interrupted`·`run_group_mode("continue")` 는 단추가 없으면 기본(`continue_by_typing=False`)에서 입력하지 않고 `automation.log` 에 `'누를 단추 없음(입력 안 함)'`, 현황판 ❓ 할 일과 알림에 `'직접 이어서 필요'` 를 띄운다. 예전 글 입력 방식은 설정 칸 `continue_by_typing`(`guard_wheel` 적용, 자동 처리 묶음 및 ⚙ 설정 메뉴)을 켠 때만 동작.
- **시험 결과(12-18)**: `python -m pytest -q test_continue_buttons.py test_worker_tags.py` 9 passed, 전체 `python -m pytest -q` 302 passed / 3 failed(선행 실패 `test_closed_states_survive_onedrive_revert`, `test_writer_absorbs_pending_once_without_reverting_later_value`, `test_writer_absorbs_pending_group_change_into_file_and_memory`).
- → 노하우: KNOWHOW §2 표 '이어서 실패'
- **관련 파일**: `chrome_profiles.py`(`continue_interrupted`·`auto_click_once`·`AUTO_CLICK_DEFAULT`·`run_group_mode`·`dashboard_card`), `test_continue_buttons.py`, `test_worker_tags.py`

### ISSUE-124: 새 프로필 첫 설정 — 프로젝트 지침·커넥터 연결·기본 설정까지 (2026-12-17, 선생님 "크롬프로필 설정 처음 만들었을 때 설정들 - 프로젝트 지침, 연결, ...")
- **상태**: 🟡 1단계 코드(12-18 밤, 안티그래비티) — 실제 계정으로는 선생님과 처음 돌려 봄
- **1단계(12-18)**:
  - **한 일**: `new_profile.py setup <번호...> --group <그룹> [--dry-run] [--steps login,project,group,connect]` 구현.
    - `login`: `claude.ai` 열기 → 이미 로그인됐으면 `⏭`, 아니면 Google 로 계속 → `[data-identifier]`(`HyperlinkControl` 우선, ISSUE-117) 계정 고르기 → 동의·로그인 확인(전화번호·본인 확인은 멈춤, 이메일·비밀번호 출력 금지·마스킹).
    - `project`: 공유 `config.json` 의 `group_prompts[그룹]`(읽기만)에서 프로젝트 이름·지침을 읽어 없으면 만들고, `[claude-web-<번호>]` 첫 줄 규칙(ISSUE-007)으로 전체 선택·붙여넣기·저장·F5 새로 고침 뒤 재확인(이미 같으면 `⏭`, 그룹 지침 비어 있거나 재읽기 다르면 `✗`).
    - `group`: 켜진 매니저가 있으면 현황판 명령 큐(`dashboard.py` `move_group` 액션 + `chrome_profiles.py` `handle_dashboard_actions`, 새 프로필이면 `load_profiles()` 재조회 포함)로 그룹 이동(공유 `config.json` 직접 쓰기 금지), 꺼져 있으면 `👀 매니저를 켜고 다시`.
    - `connect`: `GROUP_CONNECTORS`(홈페이지 `GitLab·Supabase`, 투자 `GitLab·Google Drive`, 깃허브 `GitHub`, 옵시디언 `GitLab`, 모르는 그룹 빈 목록)에 따라 `claude.ai/settings/connectors` 를 열어 두고 `👀` 안내(창은 열어 둠, 모두 연결됨이 읽히면 `⏭`).
    - 끝에 번호별 `✔ / ✗(이유) / ⏭(이미 됨) / 👀(선생님 손)` 표 출력, 이미 된 단계는 건너뛰어 실패한 단계만 재실행 가능.
  - **안 된 것**: 실제 Chrome·매니저·계정으로 화면을 보며 처음 돌리기(OAuth·커넥터·새 프로젝트 생성 UIA 문구 실측 확인은 선생님과 함께 남은 일).
  - **시험**: `test_new_profile.py`(6건 추가)·`test_dashboard.py`(1건 추가)·`test_chrome_profiles_ui.py`(1건 추가) 대역 시험 통과.
  - **12-23 깃허브는 연결된 뒤에만 그룹 이동**: `ordered_setup_steps` 로 깃허브에서만 `connect` 뒤 `group` 순서로 정렬하고, 연결이 ✔·⏭ 이 아니면 그룹 이동을 ⏭ 로 남김(연결 결과 설명 포함). Stop·오류도 group 칸을 채움. 시험: `test_new_profile.py` (작업자: Codex lee2131 · 총괄 검토: 그룹 옮기기에서 멈추면 '연결 안 됨'·로그인 칸 ✗ 로 적히던 것을 `_mark_failed` 로 고침). 남은 것: 화면을 확인한 뒤 GitHub 저장소를 대화에 추가하는 자동화 여부를 정한다.
- **지금**: `new_profile.py`(ISSUE-109)는 구글 로그인·계정 사진·안티그래비티 등록까지. claude.ai 쪽(로그인·프로젝트·지침·커넥터·설정)은 손으로 한다.
- **안**: 만든 뒤 '첫 설정' 단계(따로도 돌림: `new_profile.py setup <번호>`)
  1. claude.ai 로그인(Google 로 계속 — 계정 고르기는 `[data-identifier]`, ISSUE-117 요령)
  2. 그룹 기본 프로젝트 만들기 + 지침 — **본보기 계정**(선생님이 고른 프로필 하나)의 프로젝트 이름·지침을 복사(지침 일괄 바꾸기의 '맨 위 이름 줄 유지' 재사용)
  3. 커넥터 연결(GitHub·Google Drive 등) — OAuth 창에서 계정 고르기·허용 단추까지
  4. 설정: 어두운 모드(ISSUE-076), 기능 켜기, Skills 올리기(T129·ISSUE-111 과 이어짐)
  5. 매니저 쪽: 그룹에 넣기, 작업자 이름, 특화 분야(ISSUE-118)
  - 끝나면 ✔/✗ 체크 표로 보고, 실패한 것만 다시.
- **정할 것**: 본보기 계정 하나, 기본으로 할 프로젝트·커넥터·설정 목록.
- **그룹마다 일하는 방식(선생님 12-18 저녁 — 미분류 179~198 을 그룹에 넣을 때 체크 목록의 바탕)**: 그룹에 넣는 것 = claude.ai 프로젝트·지침 + 그 그룹이 쓰는 곳에 **같은 계정**으로 연결까지.
  | 그룹 | 저장소·도구 | 일 흐름 | 새 계정에 해 줄 것 |
  |---|---|---|---|
  | 홈페이지 | GitLab, Supabase | 만드는 계정과 검토·합치는 계정이 따로, Supabase 에 함수 등록 | 프로젝트·지침, GitLab, Supabase |
  | 투자 | GitLab(invest-sheet), Google 시트·Drive·Docs | 구글 시트 고치기, Drive 에 '일 잡기' 파일(개인정보 보호), gdoc 쓰기, PC 프로그램이 Drive 에 생긴 파일을 읽어 시트에 넣거나 분석, 지침·투자 사고 체계는 Drive 에 | 프로젝트·지침, GitLab, Google Drive(시트·문서) |
  | 깃허브 | GitHub(my-skills) | PC 에서 돌리는 프로그램(스킬) 만드는 곳, 검토·합치기는 다른 계정이 따로 | 프로젝트·지침, GitHub |
  | 옵시디언 | GitLab(obsidian-vault) | 메모 기록, PC 의 Obsidian 으로 봄 | 프로젝트·지침, GitLab |
  - 공통: 검토·합치기 전담 계정(ISSUE-118 `worker_roles`)은 그룹마다 따로 둔다.
- → 노하우: KNOWHOW §3 '새 프로필 만들기' 줄
- **관련 파일**: `new_profile.py`, `dashboard.py`, `chrome_profiles.py`(지침 일괄 바꾸기·`handle_dashboard_actions`), `test_new_profile.py`, `test_dashboard.py`, `test_chrome_profiles_ui.py`

### ISSUE-123: 항상 위에 뜨는 반투명 관제 창 — 검토·합치기·칠 명령이 한눈에, 누르면 바로 그 창 (2026-12-17, 선생님 "크롬프로필이 계속 맨위에 떠있되 살짝 흐리게 보이면서 … 어디검토하고 어디 병합하고 무슨 명령어 쳐야하고 등등이 잘 보이게 … 해당하는 곳을 누르면 바로 열리고 단축키로 빨리빨리 옮겨가고")
- **상태**: 📌 백로그
- **지금**: 상황은 현황판(브라우저 탭)·매니저 창에만 있어 다른 창으로 일하면 안 보인다.
- **안**: 매니저에 '관제 창' — 작은 PySide 창, 테두리 없음, 항상 위, 투명도 약 70%(마우스 올리면 진하게, 선택하면 클릭이 뒤로 지나가는 유령 모드).
  - 줄(내가 할 일만 짧게): ❓ 답 필요 · 🔍 검토 대기 MR · 🔀 합칠 것 · ⌨ 칠 명령(명령 대기함·작업반장 '선생님 결정') · ⏸ 곧 풀림 · 🚧 막힘. 데이터는 현황판 `dashboard_state()` 그대로(새로 읽는 것 없음).
  - 줄 클릭 → 그 창 앞으로 / 그 대화 열기 / MR 주소 열기 / 명령은 클립보드.
  - 단축키 안: `Alt+Shift+Q` 보이기·숨기기, `Alt+Shift+N` 다음 할 일 창으로, `Alt+Shift+B` 방금 창으로 되돌아가기, `Ctrl+Alt+1~9` 관제 창 n번째 줄로.
  - ISSUE-122 칸 지도(1~8 칸에 무슨 창이 있는지)를 작게 함께.
- **정할 것**: 어느 모니터·모서리, 크기·투명도.
- → 노하우: 없음(아직 안 함)
- **관련 파일**: `chrome_profiles.py`(새 창·단축키), `dashboard.py`(상태 재사용)

### ISSUE-122: 창 자리 단축키 — 4×2 여덟 칸, Alt+Shift+1~8 로 맨 앞 창을 그 칸에 (2026-12-17, 선생님 "단축키 누르면 특정 창은 1/8분할해서 순서대로 1,2,3,4가 위에 밑에 5,6,7,8위치 … 알트시프트1 누르면 1 위치에 두고")
- **상태**: ✅ 구현(12-18, 안티그래비티) — 실제 창·단축키 동작은 총괄이 선생님과 확인
- **지금**: 창 배치 ▾ 8분할(4×2)은 고른 창들을 한꺼번에 차례로 놓는다. 창 하나를 원하는 칸으로 보내는 단축키는 없다.
- **구현**: `window_slots.py` 에 순수 칸 계산(`slot_rect`·`parse_grid`·`compensate_frame`)과 창 이동(`move_window_to_slot`·`move_foreground_to_slot`)을 분리해 `MonitorFromWindow`+`GetMonitorInfo` 의 `rcWork`(AppBar 제외)와 DWM 보이지 않는 테두리 보정(`arrange` 와 동일)을 적용했다. `chrome_profiles.py` 에는 `DEFAULT_HOTKEYS`/`HOTKEY_IDS`(`slot_0`=`Alt+Shift+0` 최대화/되돌리기, `slot_1`~`slot_8`=`Alt+Shift+1~8`), 공유 설정 `slot_grid`(기본 `"4x2"`, `"3x2"`·`"2x2"` 지원, 범위 밖 칸 무시), 등록 실패 시 `automation.log` + 상태 표시줄 안내를 연결했다.
- **시험**: `test_window_slots.py` 7건 통과(1·4·5·8 좌표, 3×2 에서 7·8 무시, 음수 좌표·상단 작업표시줄 모니터, DWM 보정·최대화 토글 대역, 단축키 실패 로그·`on_hotkey` 대역 — 실제 창·단축키 등록 미사용).
- → 노하우: `KNOWHOW.md` §5 창 자리 단축키(`window_slots.py`) 줄
- **관련 파일**: `window_slots.py`, `test_window_slots.py`, `chrome_profiles.py`(`DEFAULT_HOTKEYS`·`HOTKEY_IDS`·`register_hotkeys`·`on_hotkey`)

### ISSUE-121: 단축키로 답의 코드 블록 바로 실행 (2026-12-17, 선생님 "간단한 코드 실행은 단축키로 바로 알맞게 하면 좋겠네? 코드블럭을 제미나이 cli같은걸로 인식해서 바로")
- **상태**: 🟡 구현(12-18, 선생님 결정 (나) CLI 에 넘김) — 선생님 실제 단축키 확인
- **구현(12-18)**: 안티그래비티 262a179 가 `code_run.py`·매니저 연결·시험을 만들다 사용량이 끊겨(wip) 총괄이 마무리. `Ctrl+Alt+R`(`hotkeys.code_run`) → 맨 앞 Claude 창 마지막 답의 코드 블록(메시지 `code_blocks` → 글 속 ``` → UIA code/pre) 중 마지막 것 → 미리보기(Enter 실행·Esc 취소·위험 낱말 `rm -rf`·`Remove-Item -Recurse`·`format`·`push --force`·`reg delete`·`del /s`·`rmdir /s`·`git reset --hard`·`git clean` 이면 Enter 한 번 더) → 다른 스레드에서 CLI → 결과 창(끝 60줄) [대화에 붙여 보내기]. 실행 위치 = 그 창 그룹의 `group_repos`, 없으면 my-skills.
- **총괄 검토에서 고친 것**: ① 지시문(코드 포함)을 명령줄 인자로 넘기던 것을 **표준 입력으로** — `gemini`·`claude`(npm) 는 `.cmd` 라 cmd.exe 를 거쳐 여러 줄이 잘리고 `& | % "` 가 명령으로 읽힐 수 있음. 명령줄엔 `{prompt}` 자리에 영문 한 줄(`STDIN_HINT`)만. ② 기본 CLI 를 gemini → **Claude Code** — 이 PC gemini 는 로그인이 안 돼 'Opening authentication page… [Y/n]' 에서 2분 멈춤. `claude` 가 PATH 에 없어 VS Code 확장의 `claude.exe`(가장 새 판)를 찾음(`resolve_exe`). `claude -p {prompt} --allowedTools Bash,Read,Glob,Grep` — prompt 를 `--allowedTools` 뒤에 두면 도구 목록으로 읽혀 거부됨. 실제로 `print(6*7)` → 42·5줄 요약 7초. ③ 요약을 한국어로. ④ 매니저 시험이 그룹에 sid 를 넣고 트리를 안 다시 그려 실패 → 프로필 키 + `rebuild_tree()`.
- **시험**: `test_code_run.py` 10, 전체 329 passed.
- **지금**: 명령 대기함(ISSUE-054)은 마지막 답의 `python <파일>.py` 꼴만, 그룹 저장소 안 .py 만, 현황판 [실행…] → 확인 창. 여러 줄 코드 블록(파워셸·파이썬 조각)은 못 돌린다.
- **안**: 맨 앞 AI 창(Claude·ChatGPT·Gemini)에서 단축키(예: `Ctrl+Alt+R`) →
- **12-20 문제 신고 14:08:24 덧붙임**: "파워쉘? cmd도 많이 쓰니 단축키 있으면 좋겠다. 그때 복붙 직후에 복붙한것에서 결과나온것까지를 복사해올수 있는 단축키까지 있으면 금상첨화 … 실행 돌려주고 결과가 나오면 자동으로 결과까지 붙여 주면 … 여러 명령어 한꺼번에 받아서 실행하기도 하니 고려" → 코드 블록 실행에 ① PowerShell·cmd ② 결과를 그 대화 입력칸에 자동으로 붙이기 ③ 여러 블록 차례로 실행을 더함.
  1. 마지막 답의 코드 블록을 읽음(UIA 코드 요소, 여럿이면 마지막 것, 또는 고르는 작은 창). 언어 꼬리표(powershell·python·bash·bat)로 실행기를 정하고, 없으면 내용으로 짐작.
  2. '알맞게': 그 그룹 저장소 폴더에서, 파이썬은 그 저장소 venv. 미리보기 창에 코드·실행 위치·실행기 → **Enter 로 실행**(단축키 + Enter, 클릭 없음).
  3. 결과(끝 40줄·오류)를 그 대화에 붙여 보내기 선택.
  - '제미나이 CLI 처럼'의 두 길: **(가)** 매니저가 직접 실행 — 빠름. **(나)** 코드 블록을 Gemini CLI / Claude Code 비대화 모드(`gemini -p`, `claude -p`)에 "이 저장소에서 알맞게 실행하고 결과 요약"으로 넘김 — 경로 고치기·빠진 패키지까지 알아서 하지만 느리고 사용량이 든다.
- **안전**: 웹 글을 그대로 돌리므로 사람이 단축키를 누르고 미리보기를 본 뒤 Enter 하는 것을 확인으로 삼는다. 지우기·강제 푸시 낱말(`rm -rf`·`Remove-Item -Recurse`·`format`·`push --force`·`reg delete`)이 있으면 빨간 경고 + 한 번 더. 무인 반복 없음(ISSUE-013) 그대로.
- → 노하우: KNOWHOW.md §5 AppBar·창 자리 줄 끝(코드 블록 실행)
- **관련 파일**: `code_run.py`, `chrome_profiles.py`(`run_foreground_code_block`·`read_last_code_blocks`·`_on_code_run_done`), `test_code_run.py`

### ISSUE-120: '하나씩 이어서' 모드 — 단추만 누르고(타이핑 없음), 답이 오면 닫고 다음 (2026-12-17, 선생님 "계속이나 다시시도만 누르기 타이핑 하지 않기. 일괄이어서 할 때 안쓰는 창 닫고 계속이나 다시시도를 누르고 답변 오면 닫고 하면서 하나씩 보내는 모드")
- **상태**: ✅ 구현됨
- **구현(12-18, 안티그래비티 262a179 이어받음)**: 앞사람 WIP(`bdade44a`: `one_by_one_idle_windows`·`start_one_by_one`·`stop_one_by_one`·`step_one_by_one`·메뉴·현황판)를 이어받아 마무리. ① `start_one_by_one` 이 `step_one_by_one()` 호출 뒤 줄어든 `len(queue)` 를 반환하던 문제(`total` 저장·반환으로 수정) ② `check_pending_continue(..., now=False)` 가 `QTimer.singleShot(0, continue_interrupted)` 만 걸고 바로 도는 `step_one_by_one()` 이 아직 안 눌린 계정을 '단추 없음'으로 닫아 버리던 경합(`_continue_dispatched` 집합으로 대기) ③ `continue_by_typing=True` 여도 '하나씩 이어서' 활성 계정은 `run_group_mode(..., buttons_only=True)` 로 진행창·포그라운드 전환·타이핑 없이 단추만 누르게 보완 ④ `dashboard.py` 할 일 줄에 `하나씩 이어서` 단추 추가 ⑤ `test_one_by_one.py` 의 `QMenu.exec` 몽키패치가 PySide6 에서 안 먹어 실제 메뉴가 떠 멈추던 문제를 `FakeOpenMenu(QMenu)` 서브클래스 대역으로 고침.
- **시험**: `skills/util-chrome-profiles` 전체 `python -m pytest -q` → `318 passed` (`test_one_by_one.py` 3개 포함, 대역 시험; 실제 Chrome 창 조작 없음).
- → 노하우: `KNOWHOW.md` §2('하나씩 이어서'는 `continue_by_typing` 무시하고 단추만) · §5(`QMenu.exec` 는 `cp.QMenu` 서브클래스로 대역).
- **관련 파일**: `chrome_profiles.py`(`one_by_one_idle_windows`·`start_one_by_one`·`stop_one_by_one`·`step_one_by_one`·`continue_interrupted`·`run_group_mode`), `dashboard.py`, `test_one_by_one.py`

### ISSUE-119: 현황판 작업별 이력 — 안 끝난 일은 번호마다, 끝난 일은 5일 안만, 누가 해 왔고 지금 누가, 합치기·선행 연결 (2026-12-17, 선생님 "현황판에 task별로 완료된 것은 5일이내것만 완료안된것 숫자별로 누가 작업해왔고 지금누가 잡고 있고 ...병합이나 그런것도주욱.. 연결된 합치기와 선행작업이 필요한 것이 있으면 시각화도")
- **상태**: 🟡 1단계 됨(12-18, 안티그래비티)
- **1단계(12-18)**: `task_board.py` 에 `parse_merge_subject`·`lock_refs`·`task_history` 추가 및 `read_board` 에서 로컬 `git log --merges`·일지(`git grep`)·최근 완료일 수집(새 네트워크 호출 없음). `chrome_profiles.py` `Manager.board_task_history` 로 `dashboard_state()["task_history"]` 한 필드로 묶음(기존 필드 유지). `dashboard.py` '🗂 작업 현황' 절 안에 그룹별 접히는 '작업별 이력' 표 추가(안 끝난 일 숫자순 모두, 끝난 일 5일 안 + `끝난 일 n개 더(5일 지남)`, `🔒T번호` 흐림 표시 및 클릭 시 앞 일로 스크롤·강조). 시험: `test_task_board.py`(3개)·`test_dashboard.py`(1개)·`test_board_cards.py`(1개) 추가.
- **지금**: '🗂 작업 현황'(ISSUE-071)은 맡김표 항목 단위이고, 지나온 계정은 이 PC 매니저가 묶은 대화만 센다. 저장소 작업표(TASKS)·MR·합침 기록은 카드의 `📋` 한 줄뿐이다.
- **안**: 작업 현황을 **T 번호 기준**으로
- **12-20 문제 신고 19:42:22 덧붙임**: "작업에서 선후행이 있다면 그것도 표시가 잘되면 좋겠네 사용자가 뭐부터 해야할지 누구한테 먼저 가야할지 쉽게 알수 있게 작업에서 보여야겠다" → 선행 연결이 매니저 작업 탭에서 '먼저 할 것·먼저 갈 창'으로 바로 보여야 함(현황판만으로는 부족).
  1. 안 끝난 일은 번호 순서로 모두, 끝난 일은 5일 안 것만(나머지는 접기).
  2. 한 줄: 상태 · 지금 잡은 작업자 · 지나온 작업자 · 가지/MR 상태(열림·검토 대기·검토 끝·합침·충돌) · 마지막 소식. 지나온 작업자는 브랜치 `task/<번호>` 커밋 작성자·일지·합침 줄(`merge: task/S8-… (PR #277, 작성 claude-web-소연, codex, 검토 claude-web-176, 합침 claude-web-176)`) + 매니저가 묶은 대화.
  3. 연결: TASKS 의 `선행: T12`(또는 MR 설명의 `T12 뒤`)를 읽어 선행이 안 끝난 일은 🔒 흐리게, 누르면 앞뒤 일 줄을 강조. 같은 파일을 고치는 MR 끼리는 '같이 합칠 것' 묶음 표시. 화살표 그림은 2단계 — 먼저 표 안 들여쓰기·🔒 로.
- **데이터**: 이미 3분마다 읽는 저장소 TASKS·커밋 제목·일지 + `git log origin/main --merges`, MR 상태는 `GITLAB_TOKEN`·`gh` 가 있으면.
- **선생님 결정(12-18 오후)**: 선행은 **작업표 줄 글 안에 `🔒T129`** — 그 번호가 끝날 때까지 잠김으로 보임(칸 추가 안 함).
- → 노하우: `KNOWHOW.md` §4 (`task_history` 한 필드로 분리)
- **관련 파일**: `task_board.py`, `work_board.py`, `dashboard.py`, `chrome_profiles.py`(`task_rows`·`board_task_history`)

### ISSUE-118: 일 이름에 분야 붙이기(T·분야·번호) + 작업자(계정)마다 역할·전문 주제 (2026-12-17, 선생님 "일잡을 때 t (분야) (숫자) 이렇게 붙이면 보기 쉬울듯 , 사용자 가시성도 고려. 작업자를 특화시킬 분야 골라보기")
- **상태**: 📌 백로그 — 꼴과 분야 약칭을 정하면 시작
- **까닭**: T 번호는 저장소마다 따로 매긴다 — my-skills T129 와 HomePage T123 이 둘 다 'T1xx' 라 번호만으로는 어느 그룹 일인지 모른다. 현황판 카드 `📋 T59`, 대화 이름, 작업반장 글 모두 번호만 쓴다.
- **안**: 번호 자체는 그대로(TASKS·브랜치 `task/<번호>`·`claim_task.py` 안 건드림), **보여 줄 때만** 그룹 약칭을 붙인다: `T홈123` · `T투자12` · `T스킬129`. 그룹마다 짧은 이름(공유 설정 `group_short`, 기본은 그룹 이름 앞 두 글자). 맡길 때 대화 이름도 이 꼴로 → 대화 제목만 봐도 분야가 보임. 맡김표 찾기는 옛 꼴(T123)도 계속 알아봄.
- **작업자(클로드 계정)마다 특화 — 선생님 12-17 덧붙임 "어떤 작업자는 검토병합만 한다던지..어떤 작업자는 3d공작소 고치기 전문이라던지"**: 그룹(분야)보다 좁게, 계정 하나하나에 **맡는 역할**과 **전문 주제**를 둔다.
  - 역할: `검토·합치기 전담`(새 일은 안 받고 쌓인 PR·MR 만 검토하고 바로 합침 — util-worker-foreman ISSUE-056 과 짝) · `만들기`(기본) · `시험` 등.
  - 전문 주제: `3D 공작소 고치기`·`수행평가 HTML`·`투자시트 스크립트`처럼 그 계정이 대화·요령을 쌓은 일. 같은 주제 일은 그 계정에 먼저(대화 맥락·요령이 이어져 토큰이 덜 듦), 바쁘면 요령 파일을 붙여 다른 계정에(foreman ISSUE-053).
  - 자리: 공유 설정 `worker_roles[계정] = {role, topics:[…]}` 하나 — 매니저 트리·현황판 카드·관제 창(ISSUE-123)에 꼬리표(`🔍합침`·`🧊3D`), 작업반장 `pick`·`idle` 이 이것부터 본다(검토할 MR 이 있으면 전담 계정에, 주제 낱말이 맞으면 그 계정에).
  - 첫 값: 작업 기록(대화 제목·프로젝트·지나온 계정·합침 줄의 검토/합침 이름)에서 많이 한 주제·역할을 뽑아 제안 → 선생님이 고름.
- **정할 것**: 꼴(`T홈123` / `T-홈-123` / `홈T123`), 분야 약칭 목록, 검토·합치기 전담 계정과 주제 전문 계정(제안 표를 만들어 드림).
- **적용(12-18, 총괄)**: 계정별 최근 대화 제목으로 제안 표를 만들어 드림 → 선생님 "전문가 분류는 저대로 하고 추후에 좀더 생각해보자". 공유 설정 `worker_roles`(23계정, `{role, tag, topics}`)에 넣음(넣기 전 `config.json.before-worker-roles-20261218.bak`). 🔍합침 전담 = 홈페이지 163·투자 169·옵시디언 162·깃허브 176. 전문 — 홈 165·164 🧊3D, 166 🔐교실, 167 📚학습, 168 🚀배포 / 투자 1427 📈비중, 173·170 💹DCF, 172 🛡하방, 171 📋작업판, 174 🌐업종, a0105 🧠규칙 / 옵 160 📥인박스, 161 📖점검 / 깃 177 ⚔충돌, hansoyeon080 🧑‍🏫수업, tlsgks 🏫기물, 엣지 lee2131 📄보고서·yi2131 📄공문. 표시: 띠 줄 이름 옆 아이콘(`card_line` tag), 트리 '작업자' 칸 이름 옆 꼬리표, 풍선 도움말에 역할·전문. 고치려면 공유 설정 `worker_roles` 값만. 같은 커밋에 트리 '작업자' 칸 대화 제목도 작업 대화 기준(`viewing_other`, ISSUE-131 빠진 곳). **남은 것**: 일 이름 꼴(추후), 작업반장 `pick`·`idle` 이 `worker_roles` 를 먼저 보게(순서표 8번).
- → 노하우: 없음(아직 안 함)
- **관련 파일**: `task_board.py`, `item_links.py`, `chrome_profiles.py`, `../util-worker-foreman/handoff.py`(`pick`)

### ISSUE-030: 오케스트레이션 다음 단계 — 현황판·명령 대기함·디스코드 (2026-12-01, 교사와 정한 계획)
- **상태**: 📌 백로그 — 순서: ① 현황판 → ② 명령 대기함 → ③ 디스코드. 원칙은 ISSUE-013(사람이 보고 누르는 관제판, 무인 반복 없음).
- **① 첫 판 됨(2026-12-01, 교사 선택: 보기 + 간단 단추)**: 자동화 ▾ `현황판 열기` → `dashboard.py` 가 127.0.0.1 에만 작은 서버를 띄우고 기본 브라우저로 연다(포트 8765, 중앙 .env `UTIL_CHROME_PROFILES__DASHBOARD_PORT` 로 바꿈, 쓰는 중이면 빈 포트). 켤 때마다 새 열쇠(token)가 주소에 붙고, 열쇠·Host·Origin 이 맞지 않으면 거절. 매니저가 2초마다 `dashboard_state()`(그룹별 카드: 상태·마지막 답 200자·⏸·저장소 일지·추천 행동 / 맨 위 내가 할 일: ❓ 질문, 30분 안에 풀리는 ⏸, 다시 쓸 수 있게 된 계정)를 넘기고, 페이지는 3초마다 받아 그림. 단추: [창 앞으로]·[열기]·[추천 실행](매니저 창에서 한 번 더 확인 — `run_recommended`). 서버는 단추를 대기열에만 넣고 매니저가 화면 스레드에서 처리(`handle_dashboard_actions`). 시험 `test_dashboard.py`, `test_dashboard_state_cards_todo_and_actions`.
- **① 다음 판(2026-12-03 됨 — ISSUE-054)**: 카드에서 바로 답 보내기, '막힘' 표시(일지 기준), 🚫 제외 계정 창으로 열기. 남은 것: 실제 Chrome 화면에서 보기 다듬기.
- **② 명령 대기함 첫 판(2026-12-03 — ISSUE-054)**: 그룹 저장소 안 .py 만, 확인 뒤 실행, 결과 붙여 보내기. 남은 것: 실사용(투자시트 그룹에 invest-sheet 연결) 뒤 다듬기.
- **① 현황판(새 탭 전체 화면)**: 매니저가 이 PC 안에서만 열리는 작은 웹 페이지(http://localhost:포트, 밖으로 안 나감)를 띄워 Chrome 탭 하나에 전체 화면. 그룹별 칸에 작업자 카드(상태·마지막 답 요약·저장소 일지·⏸ 시각), 맨 위 '내가 할 일'(❓ 질문 → 카드에서 바로 답 보내기, 막힘, 실행 대기 명령, 곧 풀리는 ⏸ → 이어서), 추천 행동 실행 단추. 데이터는 매니저가 이미 가진 것(replies·repo_status·pauses·worker_names)을 JSON 으로 내주고 페이지가 몇 초마다 받아 그림.
- **② 명령 대기함(투자시트 그룹부터)**: 답글에서 코드 블록·'실행해 주세요' 명령을 골라 대기함 → 교사가 확인하고 [실행] → PC 에서 돌리고 출력(앞부분·오류)을 그 대화에 붙여 보냄. 자동 바로 실행은 안 함(웹 글을 그대로 실행하면 끼어든 명령 위험): 허용 목록(예: invest-sheet 저장소 scripts/*.py), 실행 전 클릭, dry-run 이 있으면 먼저. 허용 목록은 invest-sheet 저장소(`Documents\GitHub\invest-sheet`) 스크립트를 보고 정한다. 다른 길: PC 명령이 필요한 일은 웹 작업자 대신 Claude Code 에 맡기기.
- **③ 디스코드**: 알림은 웹후크(답 끝남·질문·승인 대기·⏸ 풀림), 명령 받기는 PC 의 봇이 교사 계정 메시지만(`!이어서 투자`, `!새로 홈페이지`, `!답 163 …`, `!실행 3`) — 정해 둔 매니저 동작만, 채팅 글을 PC 명령으로 실행하지 않음. util-discord-memo 스킬의 봇 연결 재사용. 비밀값(봇 토큰·웹후크)은 중앙 .env.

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

### ISSUE-170: Gemini 9223 계정 셋이 모두 로그아웃 — 자동 로그인이 '계정을 선택하세요'에서 120초 멈춤 (2026-12-21, 읽기 쑥쑥1 실제 반 답안지 판독 중)
- **상태**: 🟢 해결 (2026-12-21)
- **증상**: `llm_batch.py` 가 첫 묶음에서 세 계정 모두 "Gemini에 로그인되어 있지 않습니다." 로 멈춤(12-16 로그인 뒤 5일, 구글 세션 만료로 짐작). `gemini_web.py login --account 262a160` 은 "120초 안에 로그인이 끝나지 않았습니다." — 진단 그림은 계정 선택 화면에 세 계정이 '로그아웃됨'으로 떠 있음.
- **원인**: 계정 선택 화면의 계정 줄·'다른 계정 사용'이 `div[role=link]` 라서 `_click_text_button`(button·a·role=button 만 찾음)이 아무것도 못 누름.
- **해결/조치**: `login_account` 에서 입력 칸이 없는 accounts 화면이면 먼저 `[data-identifier="<메일>"]` 줄을 눌러 비밀번호 화면으로 감. 세 계정 다시 로그인 확인(u/0·1·2).
- **관련 파일**: `gemini_web.py`
- → 노하우: KNOWHOW.md '웹 CDP 자동화' 줄

### ISSUE-108: 복원 작은 창이 뜬 새 탭 창을 '로그인 안 됨'으로 오판 — 작업반장이 멀쩡한 164 를 건너뜀 (2026-12-15, 선생님 캡처)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저 새 판(저절로 다시 켜짐) 뒤 적용) → ✅ 실제 확인(12-19 기록 판정 `confirm_check.py`: 복구 1번, 12-18 18:32)
- **증상**: 작업반장 `send 164`(T122 새 대화) → `📌 164: 'T122 …' 맡기지 못함 — claude.ai 를 열지 못함(로그인이 안 된 프로필일 수 있음)`. 작업반장은 로그인 안 된 계정으로 보고 167(바로 소진)·168 에 다시 맡김, 보고에도 "164는 로그인되지 않은 프로필". 선생님 캡처: 164 창이 '새 탭' + "페이지를 복원하시겠습니까? Chrome이 제대로 종료되지 않았습니다 [복구][취소]". 선생님: 복구를 누르거나 claude.ai 로 가면 로그인돼 있다.
- **본 것**: automation.log `09:39:01 페이지 복원 작은 창 → 복구 164` — 작업반장 `open 164` 로 창이 뜬 지 1초 만에 눌렀고 성공으로 기록, 작은 창마다 3번 중 남은 횟수를 0으로 만들어 다시 안 누름. 10:30 에도 작은 창·탭 1개 그대로(30분 넘게). 그때 `click_restore` 를 다시 부르니 바로 닫히고 T120 대화 탭이 돌아옴 → **막 뜬 작은 창의 단추는 Chrome 이 무시(실수 누름 막기)하는데 UIA Invoke 는 성공으로 돌아옴**. 같은 창에서 작은 창이 있는 채 `navigate(claude.ai/projects)` 도 1.5초에 성공(로그인 돼 있음) → 10:04 실패는 주소창 조작이 한 번 안 된 것(3.7초, Enter 전에 멈춤)인데 문구가 '로그인'이었다.
- **해결**: ① `restore_due` — 작은 창이 뜬 뒤 `RESTORE_MIN_AGE`(2.5초) 지나서 누름, 누른 뒤 `RESTORE_VERIFY`(8초)에도 작은 창이 있으면 탭 수를 봐서 그대로면 다시(3번까지, log '…(앞서 누른 것이 안 먹어 다시)'), 늘었으면 안 누름(ISSUE-060 두 벌 막기 유지). ② `reach_project`(맡기기·대화 옮기기가 다 지나는 한 곳) 맨 앞 `settle_restore` — 그 창에 작은 창이 있으면 먼저 복구. ③ 주소를 넣지도 못했으면 1.5초 뒤 한 번 더, 그래도 안 되면 `not_reached_reason`: `claude.ai/login` 을 실제로 봤을 때만 '로그인이 필요함', 아니면 '주소창 조작 실패 … 로그인 문제 아님 · 글은 안 넣음, 잠시 뒤 다시'. ④ `run_assign` 이 입력칸 전에 멈춘 실패엔 '글은 안 넣음' 을 붙임 → 작업반장 `send` 가 다시 보낼 수 있음(작업반장 ISSUE-048).
- **안 고른 길**: 띄우기 전 Preferences `exit_type` 을 Normal 로·`--hide-crash-restore-bubble` — 둘 다 복구할 이전 탭(작업자의 지난 대화)을 버린다. 선생님이 12-03 '복구 자동으로 눌러 주면' 이라 한 것(ISSUE-047)과 어긋나고, 플래그는 브라우저 본체가 처음 켜질 때만 먹음.
- **시험**: `test_restore_bubble.py` — 막 뜬 작은 창은 기다림, 안 먹은 누름은 다시(3번), 탭이 늘면 안 누름, `reach_project` 가 먼저 복구하고 UI 실패를 '로그인'이라 안 함·로그인 화면이면 '로그인이 필요함'. 전체 243 passed, 실패 1(`test_config_path…merges_local_only…`) 원래부터.
- **남은 것**: 10:30 에 about:blank 창(현황판 카드 아님)에도 복원 작은 창이 남아 있었음 — 기타 창이라 손대지 않음.
- → 노하우: KNOWHOW §2 표 '새 탭 + 페이지를 복원하시겠습니까?' 줄
- **관련 파일**: `chrome_profiles.py`(`RESTORE_MIN_AGE`·`RESTORE_VERIFY`·`tab_count`·`not_reached_reason`·`restore_due`·`press_restore`·`settle_restore`·`reach_project`·`run_assign`), `test_restore_bubble.py`

### ISSUE-107: 파일은 다 붙었는데 '첨부 안 됨'으로 보고 글을 안 넣음 — claude.ai 가 붙인 파일 이름을 바꿈 (2026-12-15, 선생님 "사진까지 첨부하고 엔터는 못 누른 것 같다")
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(241 passed))
- **증상**: 안티그래비티(총괄이 맡김)가 Edge 한멜 대화에 증빙 8개를 `reply`+files 로 보냄 → 90초 뒤 automation.log '파일 첨부 실패 — 첨부 안 됨: (7개)', '현황판 답 보내기 실패 … 입력칸에 못 넣음'. 화면엔 칩 8개가 다 떠 있고 글·Enter 만 없음.
- **원인**: 칩 이름이 파일 이름과 다르다 — 사진은 `1797297606277_클래스툴_….jpg`(붙인 시각 숫자가 앞에), 괄호는 빠짐(`(화천…(첨부)…) 붙임3_(서식2)2026…` → `화천… 첨부 … 붙임3_서식22026…`). `attached_names` 는 `'<이름> 삭제'` 를 그대로만 찾았다(12-14 시험은 괄호 없는 PDF 라 통과).
- **해결**: 그대로 못 찾은 이름만 창을 한 번 훑어 칩 이름(`… 삭제`·`… 추가됨`)을 모아 `chip_matches` — 글자·숫자만 남겨 같거나, 앞에 숫자만 더 붙은 것. `test_attach_files.py` 에 이번 이름들. 241 passed(원래 실패 1 그대로). 그날 보낼 글은 총괄이 `dashboard.py reply`(파일 없이)로 넣어 보냄 — 입력칸의 칩은 남아 같이 감.
- → 노하우: KNOWHOW §3 '글 보내기' 줄

### ISSUE-106: '이 세션에 리포지토리를 추가하려고 합니다' 창에서 작업자가 멈춤 — 자동 허용이 못 알아봄 (2026-12-14, 176 T123)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(239 passed))
- **증상**: 176 이 T123 을 받자마자 '입력이 필요합니다'로 멈춤. 화면: `Claude가 이 세션에 리포지토리를 추가하려고 합니다 · Owner leechangsu2131 · Repo my-skills · Access push — 거부 / 한 번 허용`. 매니저는 '모두 허용'인데 안 누름.
- **원인**: ① 자동 허용은 '…에서 <도구>을(를) 사용하려고' 모양만 읽음(`permission_prompt`). ② 이 창엔 '항상 허용'이 없어 '모두 허용'(= 항상 허용 누르기)이어도 누를 단추가 없다.
- **해결**: `REPO_ADD` 모양을 읽어 (`repo-add`, `주인/저장소 접근`) — 선생님 저장소 주인(`REPO_OWNERS_OK`)이고 접근이 읽기·push 면 **한 번 허용**, 다른 주인·관리자 권한은 직접 확인. 단계가 '모두 허용'이어도 이 창은 한 번 허용 단추로. 그때는 총괄이 UIA 로 '한 번 허용' Invoke(내용 확인 뒤).
- **시험**: `test_attach_files.py::test_repo_add_prompt_allowed_once_only_for_teacher_repos`. 전체 239 passed · 실패 2(`test_config_path` 원래부터, `test_read_bg_claude_tab_peek_and_restore` 는 고치기 전에도 가끔 실패하는 흔들리는 시험 — 혼자 3번 중 1번 실패).
- → 노하우: KNOWHOW §2 표에 한 줄
- **관련 파일**: `chrome_profiles.py`(`REPO_ADD`·`permission_prompt`·`permission_choice`·`try_allow`), `test_attach_files.py`

### ISSUE-105: 작업자 대화에 파일(PDF) 첨부 — 파일 선택 창·컴퓨터 유스 없이 클립보드로 (2026-12-14, 교사 "ChatGPT 앱이 파일 선택 창을 열고 나보고 고르라 함 — 자동화 연구, 컴퓨터 유스 없이")
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·실사용 보완 완료)
- **증상**: ChatGPT 데스크톱(작업반장)이 검사지 PDF 3개를 작업자에게 맡기려다 claude.ai 첨부 단추 → Windows 파일 선택 창에서 막혀 선생님께 골라 달라고 함. 매니저도 '바로 보내기 끄면 입력칸에만 넣어 두기 — 파일은 직접 첨부'(ISSUE-048)뿐이었다.
- **원인**: 파일을 넣는 길이 파일 선택 창(사람·화면 조작)밖에 없다고 봄.
- **해결**: 탐색기 '복사'와 같은 **파일 목록(CF_HDROP)을 클립보드에 넣고 입력칸에 Ctrl+V** 하면 claude.ai 가 첨부한다 — 글을 넣는 방식(클립보드+Ctrl+V)과 같은 길. `set_clipboard_files` · `attach_files`(칩 `'<이름> 삭제'`·`'<이름> 추가됨'`이 다 뜰 때까지 90초) · `type_and_send(files=)`. 현황판 `reply`·`new_chat` 이 `files`(절대 경로, 10개까지)를 받고, 작업반장 초안에 `- 첨부: 경로; 경로` 줄.
- **시험**: Edge·네이버 창에서 실제로 — 작은 글 파일, 검사지 PDF 3개(5.7MB) 3.7초에 첨부 → `'<이름> 삭제'` 단추 Invoke 로 다시 지움. `test_attach_files.py`(요청 files 거르기·없는 파일), 작업반장 `test_handoff.py`(첨부 줄 읽기·없는 파일·상대 경로 막음). util-chrome-profiles 238 passed(원래 실패 1 그대로), 작업반장 60 passed.
- **첫 실제 사용에서 빠짐(12-14 14:44, 176 T123)**: 글만 가고 파일은 안 감 — 현황판 `dashboard.py` 가 요청에서 **아는 칸만 골라** 큐에 넣어 `files` 를 버렸다(매니저 쪽 `_req_files` 는 빈 목록). `dashboard._files`(있는 절대 경로만, 10개)로 `reply`·`new_chat` 에 넘김, `test_dashboard.py` 더함. 매니저 로그 '맡기기 … · 파일 N개' 가 없으면 파일이 안 간 것.
- **주의**: 선생님이 키보드·마우스를 쓰는 중이면 창을 앞으로 못 가져와 '입력칸에 초점을 못 줌' — 매니저는 `when_idle` 로 손 뗄 때를 기다리니 현황판 경로로 보낼 것(직접 스크립트로 부르지 말 것).
- → 노하우: KNOWHOW §3 '글 보내기' 줄에 합침, 작업반장 SKILL.md '초안 쓰는 기준'
- **관련 파일**: `chrome_profiles.py`, `test_attach_files.py`, `test_chrome_profiles_ui.py`(가짜 함수 인자), 작업반장 `foreman.py`·`test_handoff.py`

### ISSUE-104: 새 대화 맡기기가 '첫 메시지를 보냈습니다'인데 글만 입력칸에 남고 안 보내짐 (2026-12-14, 교사 캡처)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저 새 판 뒤 적용) → ✅ 실제 확인(12-19 기록 판정 `confirm_check.py`: 맡기기 성공 10번, 마지막 12-15 07:41)
- **증상**: 작업반장 `send 167`(새 대화로 맡기기, 글 약 1,600자) → automation.log '맡기기 성공'·현황판 '첫 메시지를 보냈습니다'. 교사 캡처: 167 창 프로젝트 페이지 입력칸에 글이 그대로, 보내기 단추(주황) 남음 — "일하지 않고 있다".
- **원인**: `type_and_send` 가 붙여넣고 0.6초 뒤 Enter 를 누르고 끝 — 보내졌는지 안 봄. 긴 글은 claude.ai 입력칸이 붙여넣기를 처리하는 동안 Enter 가 먹히지 않을 수 있음.
- **해결**: `confirm_sent` — Enter 뒤 1.5초, '메시지 보내기'(Edge·영문 'Send message') 단추가 아직 켜져 있으면 UIA Invoke 로 한 번 누르고(창을 앞으로 안 가져옴), 그래도 남으면 실패로 돌려 맡기기·답 보내기가 '못 보냄'으로 알린다. 이번 167 은 총괄이 같은 방법(단추 Invoke)으로 보냄.
- **시험**: `test_confirm_sent_presses_send_button_when_enter_did_not_send`. 전체 236 통과, 1 실패(`test_config_path…merges_local_only…`)는 원래부터.
- **같이 본 것**: 프로젝트 페이지 '최근 항목'에 대화마다 '15시간 전'·'그저께' 처럼 **마지막 활동 시각**이 보임 — 교사 기준(마지막 대화 5시간 안이면 쓰는 중) 판단에 쓸 수 있는 자리(현황판 카드의 `seen` 은 매니저가 본 시각이라 활동 시각이 아님).
- → 노하우: KNOWHOW §3 마지막 줄

### ISSUE-103: 창 수 제한이 하나씩 직접 여는 것까지 막음 — 제한은 일괄 열기만 (2026-12-14, 교사 결정)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저 새 판(저절로 다시 켜짐) 뒤 적용)
- **증상**: 총괄(Claude Code)이 작업반장 `send 167`(새 대화로 맡기기)을 했는데 '60초 안에 창이 안 떴습니다'가 세 번. automation.log 에 아무 줄도 없음.
- **원인**: 이 PC `pc_limits` 창 최대 6개(ISSUE-098)인데 매니저가 세는 창(`self.windows`, 교사가 쓰는 일반 브라우저 창 포함)이 7개 → `launch_next` 가 현황판 '열기'(한 계정)도 일괄과 똑같이 줄 세워 10초마다 기다림. 상태 줄 글만 잠깐 뜨고 기록이 없어 작업반장은 까닭을 모름. 세 번 누른 만큼 줄에 같은 계정이 세 번 서서, 창이 닫히면 같은 창이 여러 개 뜰 뻔함.
- **교사 결정(말 그대로)**: "일괄 여는 것만 제한을 두고 직접 하나씩 열때는 그 제한을 두지 말자"
- **해결**: `solo_launch`(하나씩 직접 연 프로필) — `open_profiles` 에 하나만 준 것(트리 열기·현황판 '열기'), `resume_accounts` 한 계정, `open_chat_url`(대화 하나)은 `launch_next` 가 창 수 제한 없이 먼저 띄운다. 여러 개 고르기·켤 때 열기·'소진된 것 모두 이어서'·'열고 최근 대화로'는 그대로 제한. 같은 프로필이 줄에 있거나 20초 안에 띄웠으면 다시 줄 세우지 않음(여러 번 눌러도 창 하나).
- **시험**: `test_single_open_ignores_window_limit_bulk_waits`. 전체 235 통과, 1 실패(`test_config_path…merges_local_only…`)는 원래부터.
- **같이 본 것 — 새 판으로 저절로 다시 켜기가 안 됨**: 12:09:30 '새 판 있음' 뒤 12:14 교사가 단추로 다시 켬(교사: "난 안 썼는데"). `restart_blocker` 가 '하던 일'(`busy_work` — `launch_queue` 가 비지 않음)을 냄: 창 수 제한에 막혀 줄 선 167 열기 3개가 빠지지 않아, 창이 닫히길 기다리는 줄 ↔ 줄이 비길 기다리는 다시 켜기가 서로 막음. 하나씩 열기는 이제 줄에 오래 안 남지만, **일괄 열기가 제한에 막혀 줄에 남아 있으면 같은 일이 생길 수 있음** — 다시 켜기를 미룬 까닭은 기록에 안 남아 안 보였음(다음에 고칠 것: 미룬 까닭이 5분 넘게 같으면 automation.log 에 한 줄).
- → 노하우: 없음 (ISSUE-098 쓰는 법이 바뀐 것뿐, SKILL.md 창 수 제한 줄에 반영)

### ISSUE-101: 아침 시작에 Claude 프로필 27개가 한꺼번에 떠 PC 가 느려짐 + 🐢 창 수 제한을 못 찾음 (2026-12-14, 교사)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저 새 판 뒤 적용·아침 시작 확인)
- **증상(말 그대로)**: "스킬 실행기 아침시작 눌렀더니 모든 크롬창이 켜져서 엄청 느려졌다. 모든 크롬프로필을 띄우라는 걸 원한건 아니었다. 그리고 크롬프로필에 여기 pc는 느려서 그룹 별 혹은 몇개씩만 띄워서 작업하는 것을 만들었던것 같은데 안보인다"
- **원인**: 아침 묶음(util-bat-launcher ISSUE-004)이 매니저를 켬 → 공유 설정이 '풀' 모드(ISSUE-099, 교사 선택)라 `startup_open_claude=True` → 켤 때 닫힌 Claude 프로필 27개를 모두 줄 세워 엶. ISSUE-098 의 '🐢 이 PC 창 수 제한'은 🛠 도구 ▾ → ⚙ 설정 안쪽에만 있었고, 이 PC(DESKTOP-75CHOPF, 램 16GB) 값은 아직 안 정해 제한 없음이었다.
- **해결**:
  - `pc_limits[PC].startup_open` — 켤 때 저절로 열 Claude 창 수를 **이 PC 만** 정한다(0 = 안 엶, n = 앞의 n개, -1/없음 = 공유 설정대로 모두). 공유 모드(풀)는 그대로라 다른 PC 동작은 안 바뀜.
  - 🐢 대화 상자에 세 번째 칸으로 넣고, **'열기 ▾' 메뉴 맨 아래**에 `🐢 이 PC: 창 최대 n개 · 간격 x초 · 켤 때 자동 열기 … — 바꾸기…` 로 지금 값을 보여 준다.
  - 이 PC 값: 창 최대 6개 · 간격 2초 · 켤 때 자동 열기 안 함 (설정 백업 `내 문서\my-skills-data\_backup\chrome-profiles-config-20261214-*.json`).
  - 그룹째 열기는 원래 있음: 트리에서 그룹 줄을 고르고 '열기 ▾ → 고른 프로필 열기'. 창 최대에 닿으면 나머지는 줄 서서 창이 닫히길 기다린다.
- **시험**: `test_startup_open_respects_this_pc_cap`. 전체 233 통과, 1 실패(`test_config_path…merges_local_only…`)는 원래부터.
- → 노하우: 없음 (SKILL.md 표에 쓰는 법)

### ISSUE-100: 설정 칸을 바꿔도 되돌아감 — 원인: 화면을 굴리다 선택 상자·숫자 칸 위를 지나면 휠로 값이 바뀌어 곧바로 저장 (2026-12-13, 교사 "이 부분은 저장이 안 되는 것 같은데? 오늘도 세 번 바꿨는데")
- **상태**: 🟢 해결됨(12-19 정리 — 원인 확정·수정·시험 완료)
- **증상**: 설정 줄(읽기·알림 / 자동 처리 / 창·미리보기 / 매니저 칸)을 오늘 세 번 바꿨는데 되돌아간다. 앞서 "설정이 저장되어도 새 판이 되면 바뀌는 것 같다"(같은 날).
- **본 것(원인 못 찾음)**: 07:37 공유 config.json 은 화면과 같았다(풀 모드). 저장 담당은 이 PC(`writer.json` pc=PC, 12-11 부터) — 읽기만 상태 아님. OneDrive 충돌 사본(`config-DESKTOP-75CHOPF-N`·`config-pc-N`)은 모두 12-11 이전. 오늘 다시 켬은 02:43(새 판)·07:36(단추) 두 번. 시험(pytest)은 진짜 config 를 안 건드림(전후 수정 시각 같음). 바깥에서 config 를 쓰는 것은 util-ai-delegate `_sync_manager` 뿐(읽고 곧바로 씀 — 그 몇 ms 사이 화면 저장이 끼면 되돌릴 수 있으나 세 번은 어려움). 켤 때 읽기 실패는 `config.broken-*` 로 남는데 없음.
- **한 것**: automation.log 에 남김 — '설정 바뀜 — 이 PC 화면에서'(save), '설정 바뀜 — 설정 파일에서 받아들임'(adopt, writer.json 같이), '설정 읽음 — 켤 때'(값 한 줄). 다음에 되돌아가면 이 세 줄을 시각순으로 보면 누가 언제 바꿨는지 나온다. 모드(ISSUE-099)를 풀·표준으로 두면 켤 때마다 그 값을 다시 적용하므로 '새 판에서 바뀜'은 모드 칸에 대해선 없어진다.
- **시험**: `python -m pytest -q skills/util-chrome-profiles` (231 passed, 1 failed — `test_config_path` 그룹 합치기는 원래 실패).
- **원인 확정(같은 날 07:5x, 교사 "또 바뀌어 있네")**: 07:43 새 판이 켤 때 읽은 값이 이미 표준(`설정 읽음 — 켤 때` automation_mode=standard). 07:37 백업과 견주니 **표준 모드 칸 값만** 바뀌어 있었다 = '모드' 선택 상자가 풀 → 표준으로 한 칸 내려간 것. Qt 선택 상자·숫자 칸은 초점이 없어도 마우스 휠로 값이 바뀐다(막기 없는 QComboBox 에 휠 한 칸 → '풀'이 '표준', 재현). 매니저 화면을 휠로 내리다 그 칸 위를 지나면 바뀌고 `currentIndexChanged → save` 로 곧바로 저장됨. 모드가 생기기 전 '세 번 바꿨는데 안 됨'도 같은 길(권한 요청 칸·변화 감시·타이머 숫자 칸)으로 본다 — 코덱스 막대 휠(ISSUE-099)과 같은 종류.
- **고침**: `WheelGuard`·`guard_wheel` — 모드·권한 요청 선택 상자, 변화 감시·타이머·작업 알림 숫자 칸은 눌러서 초점이 있을 때만 휠로 바뀐다(`StrongFocus`). 시험 `test_settings_combos_ignore_wheel_unless_focused`.
- → 노하우: `KNOWHOW.md` §2 '설정 칸이 되돌아감' (기존 줄에 합침)
- **관련 파일**: `chrome_profiles.py`(`SETTING_KEYS`·`setting_changes`·`save`·`adopt_config`·`Manager.__init__`), `test_chrome_profiles_ui.py`.

### ISSUE-099: 코덱스 휠은 Ctrl+휠로만 + 자동화 설정 모드(풀·표준·사용자 지정) (2026-12-13, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**:
  - "스크롤하다 보면 ChatGPT 사용량 열에서 값이 바뀌는 게 싫다."
  - "누를 게 많아졌는데 손쉽게 세 가지 모드 — 풀·사용자 지정·표준 — 를 만들면 좋겠고 나는 풀 모드 쓰겠다."
- **원인**:
  - `Tree.wheelEvent` 가 수정자 키 확인 없이 코덱스 막대 위 휠이면 무조건 `SCORE_ROLE` 을 바꿨다.
  - 자동화 관련 체크 칸(12개)과 권한 요청 단계(`allow_combo`)가 각각 따로 저장돼 한꺼번에 켜거나 끄기 번거로웠다.
- **해결**:
  - `Tree.wheelEvent` 에서 `Ctrl` 을 누른 채 막대 위에서 굴릴 때만 1씩 바꾸고, 그냥 휠은 언제나 `super().wheelEvent` 로 트리를 스크롤한다(풍선 도움말·`SKILL.md` 도 'Ctrl+휠은 1씩'으로 맞춤).
  - 설정 줄 맨 앞에 `모드: 풀` / `모드: 표준` / `모드: 사용자 지정` (`automation_mode`) 콤보 상자와 `MODE_PRESETS`·`preset_values`·`mode_of` 를 추가했다. 풀·표준 선택 시 `self.building` 으로 한꺼번에 칸을 바꾸고 저장은 한 번만 호출하며, 칸 하나를 손으로 바꾸면 `mode_of` 가 맞지 않을 때 저절로 `사용자 지정` 으로 바뀐다. 켤 때(`_sync_mode_on_load`·`apply_widget_settings`) `automation_mode` 가 풀·표준이면 프리셋 값을 칸에 적용한다. `auto_allow` 호환 저장과 `idle_sec`·`timer_min`·`filter`·`work_alert_hours` 독립성은 유지했다.
- **시험**: `test_codex_score_scrubber_drag_wheel_and_date`(그냥 휠 불변 · Ctrl+휠 1 증가), `test_mode_of_full_standard_custom`, `test_automation_mode_switch_save_and_startup_apply`.
- → 노하우: 없음
- **관련 파일**: `chrome_profiles.py`(`MODE_PRESETS`·`preset_values`·`mode_of`·`Tree.wheelEvent`·`Manager`), `test_chrome_profiles_ui.py`, `SKILL.md`.

### ISSUE-098: 이 PC 창 수 제한 — 램 적은 학교 PC 에서 '이어서' 때 창이 한꺼번에 뜨지 않게 (2026-12-13, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 학교 PC 값은 ISSUE-101 에서 정함)
- **요청(말 그대로)**: "학교 pc는 램이 안좋아서 이어서할 때 등 최대 n개 이상은 켜지 않거나 한번에 x개 정도만 켜면서 하는 기능이 있거나 하며 램이나 cpu사용에 무리가 안가게 하면 좋을 것 같다"
- **해결**: 🛠 도구 ▾ → ⚙ 설정 → '🐢 이 PC 창 수 제한'. 공유 설정 `pc_limits[PC 이름] = {max_windows, launch_gap}` — PC 마다 따로. `launch_next` 가 새 창을 띄우기 전 (열린 창 + 20초 안에 띄운 창) ≥ 최대면 띄우지 않고 10초마다 다시 본다(그동안 새 탭 요청은 먼저). 창 사이 간격도 이 값(기본 0.4초). 줄 서서 기다린 '이어서' 계정은 띄운 때부터 5분 기한을 다시 잰다.
- **시험**: `test_launch_respects_this_pc_window_limit_and_gap`. 전체 227 통과, 1 실패는 원래부터.

### ISSUE-097: 다시 연 창이 답을 다 썼는데 '다음'을 보냄 (2026-12-12, 교사 지적)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저를 다시 켜면 적용)
- **본 것(교사)**: "이 답변만 받았는데 중단되고 다음이라고 인식하고 크롬프로필이 다음이란 말을 쳤음." — 171 '투자 그룹 T2 작업 확인' 대화, 답 끝은 `[상태] … 다음: PC Claude Code에서 읽기 시험`.
- **기록**: 17:47 일시 중지 자동 닫기 때 대화를 못 읽어 `how: 읽은 대화 없음 → 앞 기록 이어받음`으로 `interrupted`. 19:35 '소진된 것 모두 이어서'로 열었더니 state_log `답하는 중`. 19:39 '② 계속 일괄 진행 — 성공 171 '다음' 보냄'.
- **원인**: `check_pending_continue` 가 `pending_send`(닫을 때 기록, 짐작일 수 있음)만 보고 보냈다. 다시 연 뒤 답을 쓰는 것을 봤다는 것은 일이 이어졌다는 뜻인데 그걸 무시했다.
- **해결**: 다시 연 뒤 `답하는 중`을 본 계정은 `pending_alive` 에 넣고, 답이 끝나면 말은 보내지 않고 '계속'·'다시 시도' 단추만 본다. 지금 화면이 내 메시지로 끝났으면(답 없음) 예전처럼 보낸다.
- **시험**: `test_reopened_chat_seen_answering_is_not_sent_next`. 전체 225 통과, 1 실패(`test_config_path…merges_local_only…`)는 원래부터.

### ISSUE-094: 현황판 동작 `new_chat` — 작업반장이 그 창 그룹 프로젝트에 새 대화로 일 맡기기 (2026-12-11, 작업반장 ISSUE-029)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **해결**: `dashboard.py` ACTIONS 에 `new_chat`(hwnd·글 필수, 제목 선택). 매니저는 손을 안 쓸 때(`when_idle`) 기존 `run_assign`(그룹 프롬프트의 프로젝트로 가서 입력칸에 첫 메시지 보냄, 대화 주소가 생기면 이름을 제목으로)을 부름. 결과는 현황판 처리 줄 '📌 …첫 메시지를 보냈습니다' / '맡기지 못함 — 까닭'.
- **시험**: `test_dashboard.py::test_new_chat_action_needs_window_and_text`.
- 같이 봄: `test_stale_manager_save_keeps_other_pc_group_moves` 가 전체로 돌릴 때 한 번 실패, 따로 세 번은 통과(변경 전 코드도 통과) — 가끔 실패.
- → 노하우: 없음
- **관련 파일**: `dashboard.py`(ACTIONS·new_chat 검사), `chrome_profiles.py`(handle_dashboard_actions).

### ISSUE-093: 권한 요청 — 체크 칸 대신 세 단계(모두 허용 · 범위대로 · 알림만) (2026-12-11, 교사 요청 "싹 다 허용하거나, 완전 허용·중간·모두 알림으로 나눠 위아래로 고르기 쉽게")
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **해결**: '자동 처리' 줄의 `권한 요청 자동 허용` 체크 칸을 위아래로 고르는 칸(`allow_combo`)으로. 설정 `allow_level`(all·scope·notify), `level_choice`: 모두 허용 → 무엇이든 '항상 허용'(교사 결정 12-11: "모두 허용은 앞으로도 묻지 말고 다 허용하라는 뜻" — 처음엔 범위 밖을 '한 번 허용'으로 짰다가 고침), 범위대로 → ISSUE-092 그대로, 알림만 → 안 누르고 (창, 도구)마다 한 번 알림.
- **옮김**: 옛 `auto_allow` 참 → 범위대로, 거짓·없음 → 알림만(전엔 꺼지면 알림도 없었음 — 이제 알림은 뜸). 저장할 때 `auto_allow`(알림만이 아니면 참)도 같이 적어 옛 판 매니저(다른 PC)는 범위대로 동작.
- **시험**: `test_allow_level_from_old_checkbox_and_choice_by_level`, `test_text_scanner_auto_allow_presses_in_scope_and_only_notifies_out_of_scope`(세 단계로 고침).
- → 노하우: `KNOWHOW.md` §2('권한 요청에서 멈춤' 줄 고침)
- **관련 파일**: `chrome_profiles.py`(ALLOW_LEVELS·allow_level_of·level_choice·TextScanner.try_allow·allow_combo·allow_level·apply_widget_settings·save·start_scan), 작업반장 `SKILL.md`.

### ISSUE-092: 커넥터 권한 요청 자동 허용 토글 (2026-12-11, 교사 요청 "권한요청 승인 기다리다 끝나버리는 경우가 종종")
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·한국어 실사용 확인(영어 문구 미확인))
- **증상**: 작업자 창이 'Claude가 gitlab에서 List merge requests을(를) 사용하려고 합니다 — 거부 / 항상 허용 / 한 번 허용'에서 멈춘 채 끝남(계정·도구마다 처음 한 번).
- **해결**: '자동 처리' 줄에 `권한 요청 자동 허용`(설정 `auto_allow`, 기본 꺼짐). 20초 감시에서 페이지 글로 (커넥터, 도구)를 읽어(`permission_prompt`) 범위대로(`permission_choice`, 작업반장 ISSUE-017 교사 결정): 첫 낱말이 읽기 도구(List·Get·Search …) → '항상 허용', GitLab·GitHub 쓰기 → '한 번 허용', 지우기·보내기·공유·배포·권한·키, 다른 서비스 쓰기, 못 읽은 도구 → 안 누르고 알림 한 번. 답을 쓰는 중에 뜨므로 `auto_click_once(skip_if_streaming=False)`. 사람이 그 창을 쓰는 중(앞 창 + 30초 안 입력)이면 미룸. automation.log '권한 요청 자동 허용'/'권한 요청 — 직접 확인'.
- **12-11 20시 실제로 봄**: 토글이 꺼져 있었고(기본), 켠 뒤에도 못 알아봄 — 실제 화면 글은 `Claude가 \ngitlab\n에서 \nList merge requests, 설명\n을(를) 사용하려고`(커넥터와 '에서' 사이 띄움 + 도구 이름 뒤 설명 풍선 이름표). `_PERM_KO` 고침 → 164·은정 '항상 허용', 173 Drive Create file '직접 확인'.
- **아직 모름**: 실제 문구는 12-10 한 번 본 한국어 줄뿐 — 영어 화면(`wants to use … from …`)·단추 이름은 짐작. 처음 실제로 뜰 때 log 와 `events.jsonl` `auto_allow_*` 로 확인할 것. 다른 저장소인지는 못 가림.
- **시험**: `test_permission_prompt_parsed_and_choice_follows_teacher_scope`, `test_text_scanner_auto_allow_presses_in_scope_and_only_notifies_out_of_scope`.
- → 노하우: `KNOWHOW.md` §2('권한 요청에서 멈춤' 줄)
- **관련 파일**: `chrome_profiles.py`(permission_prompt·permission_choice·TextScanner.try_allow·on_texts·allow_box), 작업반장 `SKILL.md`·ISSUE-017.

### ISSUE-091: 소진된 것 모두 이어서 — Chrome 이 꺼져 있으면 첫 프로필만 뜸 (2026-12-11, 교사 보고 "6개 프로필에서 안 한다")
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **본 것**: 12-11 00:39:41 '소진된 것 모두 이어서' 8개(171·163·172·164·165·166·174·Edge 개인). 창이 뜬 것은 171(첫 Chrome)·Edge 둘뿐(events.jsonl `target_count` 2), 나머지 6개는 00:44:42 '소진으로 연 창 이어서 못 함 — 기한 지남'. 그때 Chrome 창이 하나도 없었음(state_log 00:39:21 모두 닫힘). 12-10 07:44 때는 Chrome 창이 여럿 열려 있어 4개 모두 뜸.
- **원인**: `launch_next` 가 0.4초 간격으로 Popen — 꺼진 Chrome 이 첫 요청으로 켜지는 몇 초 동안 들어온 다른 프로필 요청을 Chrome 이 버림. Edge 는 다른 브라우저라 영향 없음.
- **해결**: 띄울 때 그 브라우저(exe 이름) 창이 없으면 첫 창이 뜰 때까지(최대 15초, `COLD_START_WAIT`) 같은 브라우저 것은 미루고 다른 브라우저 것은 먼저, 모두 미뤄지면 1초 뒤 다시(`browser_has_window`).
- 같이 본 것: 171·Edge 는 '다음'을 보냈으나 곧 다시 소진(05:40 풀림) — ISSUE-088 과 같은 증상, 따로.
- **시험**: `test_chrome_profiles_ui.py::test_launch_next_waits_for_cold_browser_first_window`.
- → 노하우: `KNOWHOW.md` §2('소진된 것 모두 이어서'에서 몇 개만 뜸)
- **관련 파일**: `chrome_profiles.py`(browser_has_window·launch_next).

### ISSUE-090: 그룹 저장소가 PC 마다 다른 폴더 — ';' 후보 (2026-12-10, 작업반장 옵시디언 그룹)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·적용 완료)
- **증상**: 옵시디언 그룹 작업표가 `못 읽음 — git 저장소가 아님: …\Documents\GitHub\leechangsu`. 이 PC 의 볼트는 `Documents\obsidian-vault`. 그룹 저장소는 공유 config 에 그룹마다 경로 하나라, 다른 PC 의 볼트 위치일 수 있는 값을 바꾸면 그 PC 가 깨짐.
- **해결**: `group_repo_path` 가 `;` 로 나눈 후보 중 이 PC 에 `.git` 이 있는 첫 후보를 씀(없으면 첫 후보). 연결 창 안내에 한 줄. 옵시디언 값은 `%USERPROFILE%\Documents\obsidian-vault;%USERPROFILE%\Documents\GitHub\leechangsu`.
- 시험: 이 PC 에서 `test_read_bg_claude_tab_peek_and_restore`(사람이 PC 를 쓰는 중이면 user_typing)·`test_existing_shared_config_merges_local_only_settings_and_keeps_local_copy` 가 고치기 전에도 실패 — 이번 변경과 무관, 따로 볼 것.
- → 노하우: 없음(연결 창 안내 문구에 있음)
- **관련 파일**: `chrome_profiles.py`(group_repo_path·edit_group_repo), `test_board_cards.py`.

### ISSUE-089: 현황판 그룹에 작업표 요약 — 작업반장이 그룹의 '다음 할 일'을 보게 (2026-12-10, 작업반장 ISSUE-004)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **까닭**: 작업반장이 끝난 작업자(170)에게 다음 일을 못 줌 — 투자 그룹 할 일 목록이 구글 문서라 중간 관리자가 못 읽었다. 매니저는 이미 그룹마다 TASKS(저장소·구글 문서)를 읽어 `task_boards` 에 들고 있었다.
- **해결**: `board_summary(group)` → 현황판 그룹에 `board`: `counts`(상태 첫 낱말별 개수), `open`(진행·MR중·막힘·검토·대기 차례로 20개: 번호·상태 40자·작업자·할 일 140자), 못 읽으면 `error`. 새로 읽지 않고 들고 있던 것만.
- **시험**: `test_board_cards.py::test_board_summary_for_foreman`.
- → 노하우: `KNOWHOW.md` §4(현황판 상태를 작업반장·군영이 읽음 — 이미 있는 줄에 board 더함)
- **관련 파일**: `chrome_profiles.py`(BOARD_OPEN_HEADS·board_summary·dashboard_state).

### ISSUE-087: '두 곳에서 맡음' 오탐 · 90% 경고를 '일시 중지 중'으로 추천 · 작업반장용 카드 정보 (2026-12-10, 작업반장 실사용에서)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **본 것**: 작업반장(util-worker-foreman ISSUE-002)을 돌린 Antigravity 가 짚음. ① '내가 할 일'의 `⚠ 홈페이지: mor-3-2-6-perf — 두 곳에서 맡음 T53(164)·T58(164)·💬164` — HomePage `TASKS.md` 에서 T53·T58·T62 상태는 모두 `선생님`(작업자는 끝냄, 선생님 확인 대기)이고 T53·T58 은 같은 164. ② 166 카드 추천이 `기다림 — ⏸ 사용량 일시 중지 중` 인데 실은 `⚠ 90% 사용` 경고 → 중간 관리자가 멈춘 것으로 보고 질문을 건너뜀.
- **원인**: ① `item_links.rows` 가 '완료'가 아닌 일이 둘 이상이면 겹침 — 확인 대기·보류·제안·대기도, 같은 작업자도 셈. ② `recommend_action` 이 완전 일시 중지를 거른 뒤 `pause_of`(경고도 시각이 있음)를 다시 '일시 중지 중'으로.
- **해결**: ① 겹침은 실제로 붙잡은 일(상태 첫 낱말이 `선생님`·`보류`·`제안`·`대기`가 아닌 것)의 작업자(없으면 번호)가 둘 이상이거나, 48시간 안 대화가 서로 다른 창에 있을 때만(`IDLE_HEADS`). ② 경고면 답 상태대로 추천하고 까닭 끝에 `⚠ 사용량 90% — 00:20 초기화, 큰 일은 그 뒤에`. ③ 현황판 카드에 `sid`·`recent`(마지막으로 연 대화: 주소·제목·프로젝트·상태·본 시각 — 닫힌 계정·다른 PC 것도), 그룹에 `repo`(group_repos) — 작업반장이 그룹별로 보게.
- **시험**: `test_item_links.py`(확인 대기 둘·같은 작업자는 겹침 아님, 진행·막힘 서로 다른 작업자는 겹침), `test_board_cards.py`(예전엔 이 오탐을 '맞음'으로 기대 — 고침), `test_worker_tags.py::test_recommend_actions`(경고·진짜 일시 중지). 전체 217 통과, 실패 1(원래부터 `test_config_path…keeps_local_copy`).
- → 노하우: `KNOWHOW.md` §2 표·§3
- **관련 파일**: `item_links.py`, `chrome_profiles.py`(recommend_action·card_recent·dashboard_card·dashboard_state).

### ISSUE-086: 단추 하나로 매니저 껐다 켜기 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "버튼을 눌렀을 때 자동으로 새로고침? 껐다켜기 되게 하면 좋겠다. 그런 버튼이 있으면 좋겠다"
- **전에는**: 새 판은 사람이 30초 손을 안 써야 저절로 다시 켜짐(ISSUE-084). 바로 켜려면 트레이에서 끄고 다시 실행.
- **해결**: 설정의 '매니저' 줄에 `🔄 다시 켜기` 단추(`restart_now`) → ISSUE-084 의 `auto_restart(manual=True)` 그대로(창 자리·최소화 유지, 켤 때 Claude 창 자동 열기 안 함). 새 판을 받으면 단추 글이 `🔄 새 판으로 다시 켜기`.
  - 막는 것: `code_update.broken_files`(문법 오류)면 안 켬 — 새 판이 못 떠 매니저가 사라지므로. 하던 일(`busy_work` — restart_blocker 와 같은 목록)이 있으면 '그래도 다시 켤까요?'.
  - 자동과 다른 점: 사람이 눌렀으니 끌 때 설정 저장 담당을 넘겨받음(`_auto_restarting` 안 켬, ISSUE-066 과 같음). `automation.log` '단추로 다시 켜기'.
- **시험**: `test_chrome_profiles_ui.py::test_restart_button_restarts_now_with_guards`. 88 통과.
- **관련 파일**: `chrome_profiles.py`(restart_button·busy_work·restart_now·auto_restart·check_code_update).
- → 노하우: `SKILL.md` 사용법 표 '🔄 다시 켜기 단추', `KNOWHOW.md` §0

### ISSUE-085: 설정 체크박스 묶어서 정렬 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·캡처 확인 완료)
- **요청(말 그대로)**: "체크박스 설정 정렬이 필요하다 첫줄에 너무 많고 유목화도 필요하다"
- **전에는**: 첫 줄 8개 · 둘째 줄 4개 · 셋째 줄 1개를 만든 순서대로 이어 붙임(`QHBoxLayout` 셋).
- **해결**: `QGridLayout` 네 줄, 줄마다 왼쪽에 회색 굵은 묶음 이름, 한 줄에 넷까지 칸 맞춤 — 읽기·알림(일시 중지 시각 찾기·답글 모으기·미니 팝업·백그라운드 탭 읽기) / 자동 처리(일시 중지 창 자동 닫기·'계속' 자동 클릭·Claude 탭 앞에 두기) / 창·미리보기(작은 창 최대화·최소화 창 펼치기·가려진 창 그리기·고른 것만 미리보기) / 매니저(시작 때 Claude 창 열기·새 판이면 다시 켜기). 체크박스 자체·설정 키는 그대로.
- **확인**: 화면 밖(offscreen, `QT_QPA_FONTDIR=C:/Windows/Fonts`)에서 매니저를 그려 캡처. `test_chrome_profiles_ui.py` 85 통과.
- **관련 파일**: `chrome_profiles.py`(Manager 설정 줄 배치).
- → 노하우: `SKILL.md` 사용법 표 '설정 체크 묶음', `KNOWHOW.md` §5 매니저 화면 모양(offscreen 글꼴)

### ISSUE-084: 새 판이면 매니저를 저절로 껐다 켜기 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(최초 1회 수동 재시작))
- **요청(말 그대로)**: "자꾸 껐다 켜려니 귀찮네 자동 껐다켜기 만들어줘"
- **전에는**: ISSUE-075 '새 판 있음 — 다시 켜 주세요' 알림만. 하던 일·메모리 상태가 끊길까 봐 저절로는 안 켰음.
- **해결**: `check_code_update`(1분마다) → `try_auto_restart` → `restart_blocker` 가 '' 일 때만 `auto_restart`.
  - 미루는 까닭: 꺼 둠 · 코드가 앞 차례(1분 전)와 다름(받는 중·고치는 중) · `code_update.broken_files`(문법 오류) · 사람이 `RESTART_IDLE`=30초 안에 씀 · 대화 상자·메뉴·진행 창 · `launch_queue`·`pending_continue`·`pending_send`·`pending_assign`·`pending_url`·`project_start_keys`. 앞의 셋 말고는 상태 표시줄에 '🔄 새 판으로 다시 켜기를 미룸 — 까닭'.
  - 다시 켜기: `sys.executable chrome_profiles.py --restarted --wait-pid <이 판> --window-state normal|max|min|hidden --geometry x,y,w,h` 를 떼어 띄우고(DETACHED), 이 판은 `closeEvent`(저장, 저절로 켤 때는 `check_writer` 넘겨받기 안 함) 뒤 `QApplication.quit`. 새 판 `main` 은 `code_update.wait_for_exit` 로 앞 판이 끝나길(최대 30초) 기다린 뒤 창 자리·상태를 맞추고 `WA_ShowWithoutActivating` 으로 앞으로 안 뺏음. `--restarted` 면 켤 때 Claude 창 자동 열기 안 함.
  - 체크 `새 판이면 저절로 다시 켜기`(공유 설정 `auto_restart`, 기본 켬).
- **망설인 것**: 다시 켜면 메모리에만 있던 20초 읽기 결과·자동 닫기 1분 기다림·최근 대화 목록이 처음부터 — 몇십 초 안에 다시 읽히므로 받아들임. 하던 일 중에는 미룸.
- **한계**: 지금 켜진 매니저는 이 기능이 없는 옛 판이라 **이번 한 번은 손으로** 다시 켜야 함. 새 판이 켜지다 실패하면(모듈 없음 등) 예전처럼 '시작하지 못했습니다' 창과 error.log.
- **시험**: `test_chrome_profiles_ui.py::test_code_update_restarts_itself_when_stable_and_idle`(바뀌는 중·문법 오류·사용 중·하던 일·꺼 둠이면 안 켬, 켜면 인자·담당 안 넘겨받음), `test_code_update.py::test_broken_files_and_restart_args`. `test_code_update_shows_new_version_note` 는 자동 켜기를 꺼서(진짜 매니저를 띄우지 않게). 전체 215 통과, 실패 2(원래부터).
- **관련 파일**: `chrome_profiles.py`(RESTART_IDLE·auto_restart_box·check_code_update·restart_blocker·try_auto_restart·auto_restart·closeEvent·main), `code_update.py`(broken_files·wait_for_exit·restart_args·arg_value).

### ISSUE-083: 소진이 아니어도 매니저에 최근 대화 이름 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "소진된 것이 아니더라도 최근대화가 보이면 도움이 될것 같다"
- **전에는**: '작업·상태' 칸의 대화 제목은 소진 기록이 있을 때만(ISSUE-081).
- **해결**: `recent_chat_mark` — 소진 표시가 없는 프로필 줄에 그 계정이 마지막으로 연 대화(`last_chat_urls`)의 제목을 대화 기록(`chat_history`)에서 찾아 `「제목」`(18자 넘으면 …), 기록에 제목이 없으면 열린 창 제목. 말풍선 `최근 대화: 제목 (프로젝트 …) · 12/09 10:20 봄`. 둘 다 공유 설정이라 닫힌 계정·다른 PC 에서 연 대화도 나옴. 메모 계정·그룹 줄은 빼고, 소진 표시가 있으면 그쪽 제목만(한 칸에 제목 둘 안 붙임). 실제 공유 설정에서 30계정 중 26계정에 제목이 있었음.
- **시험**: `test_chrome_profiles_ui.py::test_tree_shows_recent_chat_when_not_spent`. 전체 214 통과, 실패 1(원래부터 `test_config_path…keeps_local_copy`).
- **관련 파일**: `chrome_profiles.py`(recent_chat_mark·refresh_work), `SKILL.md` 표.

### ISSUE-082: 일시 중지 일괄 닫기·자동 닫기가 모두 '모름' · 163·172 는 늦게 닫힘 (2026-12-09, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·실창 읽기 확인 완료)
- **증상(말 그대로)**: "크롬프로필 일시중지 일괄닫기 그런데 왜 모름이 뜰까? 163과 172 자동으로 안닫아지고..."
- **본 것(기록)**: 10:26~10:35 자동 닫기한 166·171·172·1427·163·174 가 모두 '모름'. 공유 설정 `closed_states` 의 `how` 는 166·171·172·1427 '대화 비어 있음 → 앞 기록 이어받음', 163 '소진 감지'. 앞 기록(일시 중지를 본 순간의 `note_spent`)도 '모름'이라 끝까지 '모름'. 읽기만 해서 174 '정기작업' 창을 보니 article 10개(`130개 메시지 중 121번째`…)에 글 조각 0 — Chrome 은 RENDER_FLAGS 로 켜져 있었는데도 가려진 창의 메시지 글이 비어 있음. 같은 크기의 앞쪽 창(150개 메시지)은 잘 읽힘. 163·172 는 결국 닫힘(10:33:47·10:30:34) — 다른 창(10:28)보다 늦은 것은 자동 닫기의 '사람이 치는 중·앞 창은 미룸' 때문(10:30~10:33 진단 기록에 `user_typing` 92번, `target_window_foreground` 18번).
- **원인**: ① 20초 읽기가 안 그려진 창에서 '메시지 0개'를 읽으면 `update_reply` 가 앞서 읽은 대화를 덮어씀 → `note_spent`·`window_close_record` 가 빈 대화로 '모름'. ② 닫기 직전 다시 읽어도 가려진 채라 또 빈 것. ③ 닫은 뒤 확인 진단(`bulk_close_check`)은 필드가 `diagnostic_log` 허용 목록에 없어 이름만 남아, 몇 개가 남았는지 알 수 없었음.
- **해결**:
  - `read_messages` 가 글 없는 메시지 칸 수(`blank`)를 돌려주고, `unpainted_chat` = 메시지 0·답하는 중 아님·빈 칸 있음.
  - `update_reply`: 안 그려진 빈 읽기는 앞서 읽은 대화를 덮지 않고 '💤'(sleeping)로 둠.
  - `needs_close_wake`·`wake_for_close`: 닫을 창이 대화 창인데 '모름'이고 이어받을 앞 기록도 '모름'·없으면, 닫기 전에 그 창을 잠깐 앞으로 → 최대 8초 읽기 → 쓰던 창으로(ISSUE-056 깨우기와 같음). 창마다 한 번. 자동 닫기는 사람이 3초 안 쓸 때 한 차례에 하나만 깨우고 다음 차례에 닫음, '일시 중지 일괄 닫기'(사람이 누름)는 확인 창 전에 바로 하나씩. `automation.log` '닫기 전 깨워 읽기', 자동 닫기 줄에 `(어떻게 읽었나)`.
  - `bulk_close_check` 진단: `target_count`·`left_count`·`dialog_count`(숫자만, 허용 목록에 더함).
- **시험**: `test_chrome_profiles_ui.py::test_unpainted_window_keeps_last_read_and_is_woken_before_close`. 실제 창에서 새 `read_messages` 로 열린 Claude 창 9개를 읽어 잘못 '안 그려짐'으로 보는 것이 없음을 확인(앞서 못 읽던 174 창은 `blank` 9). 전체 시험 212 통과, 실패 2(원래부터: `test_read_bg_claude_tab_peek_and_restore` 는 사람이 치는 중이면 실패, `test_config_path…keeps_local_copy`).
- **노하우로 옮김**: `SKILL.md` '주의' 미리보기 줄(가려진 창은 글이 빌 수 있음)·'이 스킬을 고칠 때' 화면 구조 줄.
- **관련 파일**: `chrome_profiles.py`(read_messages·unpainted_chat·update_reply·auto_close_paused·close_paused_windows·needs_close_wake·wake_for_close·window_close_record·report_unclosed), `diagnostic_log.py`.

### ISSUE-081: 소진됐다 풀린 것 표시를 바로 지우지 말고, 어느 대화에서 멈췄는지 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "소진이 된것이 돌아온 경우 표시를 바로 지우지 말고...살짝 흐림처리? 혹은 색깔에 회색검정색음영?혹은 우측상단에 빨간 점표시? … 아 이게 그전에 00시에 소진됬다가 이제 풀린거구나? 하고 내가 알수 있으면" + "어느 대화이름에서 중지되었는지도 프로필 매니저에서 보이면 좋겠네"
- **전에는**: '작업·상태' 칸의 `⏸09:20` 은 pauses.json 기록이 풀리는 순간 지워져 흔적이 없었음.
- **해결**: 소진 기록(`closed_states`, ISSUE-077)으로 `spent_mark` — 멈춘 동안 `⏸09:20 「대화 제목」`, 풀린 뒤 이어 갈 때까지 청록 글 `↺04:34 소진→09:20 풀림 「대화 제목」` + 이름 칸 오른쪽 위 빨간 점(`SPENT_ROLE`, `ProfileNameDelegate`). 이어 가면('다시 열림') 사라짐. 말풍선에 멈출 때 상태.
- **고른 까닭**: 흐림은 닫힌 창(현황판 흐린 카드)과 헷갈리고, 회색은 '없음'처럼 보임 — 빨간 점은 '할 일 남음', 청록 글은 '풀림'으로 읽힘.
- **시험**: `test_tree_shows_spent_chat_then_lifted_mark_until_continued`.

### ISSUE-080: 코덱스 수치를 끌어서 바로 — 한 줄 스크러버 + 날짜 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "코덱스 수치를 0~100까지 적는 것을 쉽게 그걸 드래그해서 바로 적는 그 스크러버로 하고 그렇다고 두줄로 만들진 말고 한줄에서 왼쪽은 스크러버 오른쪽은 날짜 표시"
- **해결**: `CodexScoreDelegate` — 코덱스 칸 왼쪽 막대(칸 폭 절반, 40~64px)에 채움·숫자, 오른쪽 갱신 날짜. `Tree` 가 막대 위 누르기·끌기를 가로채 값(5 단위)을 바로 보이고, 놓으면 `on_codex_scrub` 가 저장(0.7초 모아서). 막대 위 휠 = 1씩. 여러 줄 고른 채 그중 하나를 끌면 모두. 막대 누르기는 선택·끌어 옮기기·날짜 칸 바로 고치기를 안 일으킴. 날짜 쪽 끌기(아래 칸으로 채우기)는 그대로. 칸 글은 날짜만(수치는 `SCORE_ROLE`).
- **시험**: `test_codex_score_scrubber_drag_wheel_and_date`(offscreen 에서 실제 마우스 누르기·끌기·놓기·휠).

### ISSUE-079: 일시 중지 창 자동 닫기 토글 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "일시 중지된것은 기록 저장후 자동으로 닫게하는 토글 기능도 있으면 좋겠다."
- **해결**: 체크 `일시 중지 창 자동 닫기`(공유 설정 `auto_close_paused`, 기본 끔) + 현황판 ⏸ 칸 머리 단추(`auto_close` 동작). `monitor` 마다 `auto_close_paused` — 일시 중지 창을 처음 본 때를 적고 `AUTO_CLOSE_AFTER`=60초 뒤, 사람이 3초 안 쓸 때, 앞 창이 아니고 일 그룹(`front_target` — 미분류 개인 창·메모·Claude 제외는 빼고)이며 이어서 기다리는 계정이 아니면 `window_close_record` → `remember_close_states` → `close_now`. `automation.log` '일시 중지 자동 닫기', 알림, 현황판 결과 줄.
- **망설인 것**: 바로 닫으면 잘려 끝난 답을 한 번 더 못 읽고 사람이 볼 틈이 없어 1분.
- **시험**: `test_auto_close_paused_windows_toggle`(꺼짐·1분 전·치는 중·앞 창·미분류는 안 닫음, 현황판 단추로 끔).

### ISSUE-078: 현황판 한눈에 — 명령 상자 세로로 길쭉·대화 제목 세 번·같은 계정 네 번 (2026-12-09, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·캡처 확인 완료)
- **요청(말 그대로)**: "코드블록 사용자가 복붙 실행 편하게 하기 위해 있는게 세로로 너무 길게나와서 수정해야할 것 같고 작업자별로 대화세개를 보여줘야 하는데 중복해서 보여주는 것 같고 … 일목요연하지 않은 것 같아서 시각화를 좀 잘해줘야할것 같다"
- **본 것(04:50 현황판 캡처)**: 페이지 약 7000px. ① 169 카드 '답에 있는 명령'이 한 줄에 두세 글자씩 세로로 1000px 넘게 — `.cmd` 가 가로 flex 라 옆의 긴 '실행 안 됨' 까닭이 폭을 다 먹음. 게다가 명령 셋(`python fetch_market_weights.py --selftest` `--spy` `--kospi`)이 하나로 붙어 있었음 — 인자 정규식이 다음 `python` 까지 인자로 삼킴. ② 카드마다 같은 대화가 💬 제목 · ▶ 지금 대화 · 최근 목록(같은 제목의 다른 대화)으로 세 번. ③ '내가 할 일' 30줄 — `▶ 다시 쓸 수 있어요` 21줄(지금 답하는 중·또 일시 중지된 계정까지)과 ❓ 6줄(아래 ❓ 칸과 같음), 그 아래 '작업에 안 묶인 열린 대화' 16줄도 같은 계정 — 한 계정이 네 곳에.
- **해결**:
  - 명령: 상자 하나에 한 명령(줄바꿈·4.6em 넘으면 스크롤), 오른쪽 **[복사]**(clipboard, 안 되면 prompt) · [실행…]. 까닭이 모두 같으면 위에 한 번만. `command_queue._CMD` 인자는 다음 `python|py` 낱말 앞에서 끝(`pyfoo` 같은 낱말은 인자).
  - 카드 대화: 💬 지금 대화 + 다른 최근 대화 2개(대화 화면이 아니면 3개) = 셋, 지금 대화·같은 제목은 한 번만.
  - 내가 할 일: ❓·▶ 다시 쓸 수 있어요는 한 줄에 이름 단추로 묶음(`bundle`/`who` — 누르면 그 창 앞으로, 닫힌 것은 흐림). '다시 쓸 수 있어요'에서 답하는 중·또 멈춘(⏸ 칸) 계정은 뺌, 한도가 풀린 뒤 답하는 것을 보면 `returned_handled` 에 넣어 치움(`note_returned_worked`).
  - '작업에 안 묶인 열린 대화'는 접힘(펼침 상태 유지). 브라우저 그리기 경고는 한 줄, 누르면 다 보임.
  - 결과: 같은 데이터로 페이지 약 4600px, '내가 할 일' 4줄.
- **시험**: `test_command_queue.py::test_glued_commands_split_at_next_python`, `test_chrome_profiles_ui.py::test_todo_returned_lines_bundle_and_skip_working_or_paused`, 페이지 스크립트 `node --check`. 화면은 켜진 매니저 상태(`/api/state`)를 받아 새 PAGE 로 띄워 헤드리스 Chrome 캡처로 확인. 전체 시험은 원래부터 실패 3개 그대로.
- **관련 파일**: `dashboard.py`(PAGE CSS·card·commands·tasks·renderInner), `command_queue.py`, `chrome_profiles.py`(dashboard_card todo·note_returned_worked).

### ISSUE-077: 소진된 것은 이 PC·저 PC, 어떻게 닫았든 놓치지 않고 버튼 하나로 이어서 (2026-12-09, 교사 보고·요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "크롬프로필 소진된것들 많은데 이어하기에 3개밖에 안뜨네?" → "어찌됐건 소진되었다는 건 다시 이어하기를 해야하는 상태이므로 그걸 한꺼번에 이pc든 저pc든 놓치지 않고 이어할수 있으면 좋겠다 버튼 하나로"
- **본 것(기록)**: 12-08 아침 이 PC 에서 '일시 중지 일괄 닫기'로 17개 닫음 → 08:43 저장 담당이 다른 PC(DESKTOP-75CHOPF)로 → 그 PC 가 11:11·16:16 '열고 이어서'로 열어 `opened` 가 적힘 → 그 뒤 다시 닫힐 때는 일괄 닫기가 아니라 기록이 안 생김(172·166 만 16:37 일괄 닫기). 12-09 03:52 이 PC 매니저가 켜지며 1분 동안 옛 메모리로 17개 '풀림 — 열고 이어서'를 보이다 03:53 공유 설정을 받아 3개만 남음. 현황판 '▶ 다시 쓸 수 있어요(일괄 열기로 이어서)' 20여 줄은 `returned_pauses` 의 지워지지 않는 옛 표시(지금 일하는 창까지)라 '소진 많음'으로 보였음.
- **원인**: ① 소진 기록이 '일시 중지 일괄 닫기' 때만 생김 — X·Chrome 끄기·PC 끄기·다른 PC 에서 닫으면 없음. ② '열고 이어서'가 창을 **여는 순간** `opened` 를 적음 — 실제로 이어 갔는지 모른 채 목록에서 빠짐. ③ 열린 창은 버튼 대상이 아님.
- **해결**:
  - 일시 중지 문구를 **처음 본 순간**(`record_pause` 뒤 진짜 일시 중지면) `note_spent` — 지금 읽은 대화로 기록(`how: 소진 감지`, 읽기는 새로 안 함). 살아 있는 기록이 있으면 풀리는 시각만 고침. `automation.log` '소진 기록'.
  - `resume_accounts` 는 `opened` 대신 `tried`(시도 시각). `opened` 는 이어 가기를 마쳤을 때만(`spent_handled`): 단추를 눌렀거나 '단추 없음'(더 할 것 없음), '계속' 말을 보냄. 보내기 실패·기한 지남은 남김. 사람이 직접 이어 가면 전처럼 `drop_stale_close_record`(답하는 중·답 바뀜).
  - `drop_stale_close_record`: 아직 대기 중이면 '일함'으로 안 보고, 같은 대화의 잘려 끝난 답을 `last` 로 고쳐 둠(풀린 뒤 '답 바뀜' 오인 막기).
  - `spent_open_targets`: 기록이 살아 있는데 이 PC 에 열린 창 → `continue_spent_open`(다른 대화면 `when_idle` 로 그 대화로 옮기고 `pending_url` — 그 대화가 뜨기 전엔 안 누름). `resume_spent` 가 닫힌 것·열린 것을 함께(이름 '소진된 것 모두 이어서', 현황판 '[한꺼번에 이어서 (n)]'), 시각 예약도 같은 수(`spent_count`).
  - 시도한 지 10분(`SPENT_RETRY_MIN`)은 목록에서 뺌 — 창이 뜨는 중·막 실패한 것을 거듭(시각 예약은 30초마다) 열지 않게. `config_merge.closed_stamp` 에 `tried` 도 넣어 두 PC 사이 늦은 쪽이 이김.
  - 어느 PC 에서 닫았든 기록은 공유 설정이라 두 PC 어디서 눌러도 같다. 한계: 다른 PC 에 그 계정 창이 열려 있어도 이 PC 는 '닫힘'으로 보고 여기서 연다.
- **망설인 것**: `returned_pauses`('다시 쓸 수 있어요' 줄)를 함께 목록에 넣는 것 — 지금 일하는 창(창수 개인 창 등)까지 들어 있어 그 창 대화를 옮겨 버릴 수 있어 뺌. 그 줄 정리는 따로.
- **시험**: `test_chrome_profiles_ui.py::test_spent_recorded_when_seen_and_resumed_open_or_closed`(본 순간 기록·대기 중 잘린 답·닫힌 것 열고 열린 것 그 자리·다른 대화면 기다림·누른 뒤 빠짐), `test_paused_close_remembers_state_and_resumes_interrupted`(열기만으론 안 빠짐·10분·보낸 것만 빠짐). 전체 시험에서 원래부터 실패 3개(`test_quota_pause_calc_and_tree_columns`·`test_memo_accounts_and_codex_quota`·`test_config_path…keeps_local_copy`), `test_read_bg_claude_tab_peek_and_restore` 는 사람이 치는 중이면 실패(실제 입력을 봄).
- **관련 파일**: `chrome_profiles.py`(note_spent·spent_handled·recently_tried·spent_targets·spent_open_targets·spent_count·continue_spent_open·resume_spent·resume_accounts·check_pending_continue·continue_interrupted·drop_stale_close_record), `config_merge.py`(closed_stamp), `dashboard.py`(단추 글).

### ISSUE-075: 예전 판 매니저가 나흘을 돌며 공유 설정 충돌 — '새 판 있음' 안내 (2026-12-08, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저를 다시 켜야 적용)
- **증상**: 교사 "지금 일시정지된게 많은데 잘 못 읽는 듯". 공유 설정 폴더에 OneDrive 충돌 사본이 다시 쌓임 — 12-07 21:42~12-08 08:28 사이 `config-DESKTOP-75CHOPF-*` 15개·`config-pc-*` 6개.
- **조사**: ① 13:14 열린 claude.ai 창 14개를 UIA 로 읽고 PrintWindow 그림과 대조 — 진짜 일시 중지는 1개(매니저가 맞게 읽음), 입력칸 위 회색 막대 2개는 '새해를 맞이하여 개인정보 보호 설정' 안내였음. 일시 중지 6개는 11:14~11:32 일괄 닫기로 닫혀 16:10 풀림으로 기록돼 있음 → 지금 읽기는 정상. ② 충돌 사본은 08:42 뒤로 하나도 없음.
- **원인**: DESKTOP-75CHOPF 에서 **12-04 이전에 켠 매니저가 12-08 08:42 까지 계속 돎**. 증거: 상태 기록 폴더(ISSUE-064, 12-04)가 12-08 08:42 에 처음 생김 · '설정 저장 담당 넘겨받음'(ISSUE-066) 기록도 08:42 이 처음 · 08:42:19 일괄 닫기의 소진 기록에 `pc` 칸(ISSUE-068, 12-05)이 없음(08:42:33 새 판이 켜지기 직전 예전 판이 닫음). 예전 판은 '한 PC 만 저장'을 몰라 다른 PC 와 번갈아 덮어씀 → 소진·일시 중지 기록이 사라졌다 되살아남(ISSUE-065 와 같은 꼴). 저장소를 받아도 켜 둔 매니저는 예전 코드 그대로 돈다는 것이 근본.
- **해결**: `code_update.py` — 켤 때 코드(.py, 시험 빼고) 시각을 기억(`CODE_AT_START`), 1분마다 비교해 새로 바뀐 파일이 있으면 창 제목에 `🔄 새 판 있음 — 다시 켜 주세요`, 상태 표시줄에 바뀐 파일, 알림·automation.log '새 판 있음'은 한 번만. 저절로 다시 켜지는 않음(하던 일·메모리 변경이 끊길 수 있어서). 창 제목은 `refresh_title()` 이 '읽기만(저장 담당)' 표시와 함께 짠다.
- **노하우**: 공유 설정이 이상하면 먼저 두 PC 매니저가 **최신 판인지**(창 제목 '새 판 있음', 작업 관리자의 pythonw 시작 시각) 본다. 충돌 사본의 시각 범위와 '설정 저장 담당' 기록·상태 기록 폴더 생성 시각을 맞춰 보면 예전 판이 언제까지 돌았는지 나온다.
- **시험**: `test_code_update.py`, `test_chrome_profiles_ui.py::test_code_update_shows_new_version_note`. 전체 201 통과, 4 실패 = 기존 3 + `test_read_bg_claude_tab_peek_and_restore`(시험 중 교사가 실제로 타이핑해 'user_typing' 으로 갈림 — 실제 입력 시각을 읽는 시험, 이번 변경과 무관).
- **관련 파일**: `code_update.py`, `chrome_profiles.py`(CODE_AT_START·check_code_update·refresh_title·check_writer·code_timer)

### ISSUE-073: 현황판 서버를 매니저와 함께 늘 켜 두기(탭은 안 엶) (2026-12-06, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저를 다시 켜야 적용)
- **증상**: 삼국지 군영에서 'Claude 열기(마지막 대화 이어서)'를 누르면 그 대화를 띄운 창이 있는데도 새 탭이 열림.
- **원인**: 군영은 매니저 현황판(`/api/state`·`/api/action` focus·goto)에 물어 열린 창을 찾는데, 현황판 서버는 '현황판 열기'를 눌러야만 켜졌다 — 매니저를 다시 켠 뒤(16:05) 아무도 안 눌러 꺼져 있었다. 맡기기·마지막 답·출진 연출(몇 초 단위)도 같은 까닭으로 늦거나 안 됨.
- **해결**: `start_dashboard_server()` — 서버만 켜고 상태를 넣음(탭 안 엶). 프로그램 시작 3초 뒤 저절로(`main` 의 `QTimer.singleShot`, 시험의 매니저는 `main` 을 안 거쳐 실제 `dashboard.json` 을 안 씀). '현황판 열기'는 이것을 부른 뒤 탭을 엶. 못 켜면 `automation.log` 에 남기고 매니저는 그대로.
- **시험**: 전체 199 통과, 3 실패는 ISSUE-072 때와 같은 기존 실패(이번 변경과 무관). 시험 뒤 실제 `dashboard.json` 이 생기지 않음을 확인.
- **관련 파일**: `chrome_profiles.py`(start_dashboard_server·open_dashboard·main)

### ISSUE-072: 작업 기록에 대화의 프로젝트 이름 남기기 (2026-12-06, 교사 요청 — 삼국지 군영 군단 묶기)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·시험 끝, 매니저를 다시 켜야 적용)
- **증상**: 계정별 작업 기록(`chat_history`, ISSUE-067)의 `project` 칸이 대부분 비어 있음 — 프로젝트 화면에서 본 목록만 프로젝트를 알고, 대화 화면에서는 '모름'으로 둠.
- **원인**: 대화 화면 머리글(예: `소설쓰기 / 합평 녹취 정리`)에 프로젝트 링크가 있고, 대화 화면 목록(`project_sidebar_chats`)도 그 프로젝트 사이드바만 읽는데, 그 프로젝트 이름을 기록에 넘기지 않았다.
- **해결**: `current_project(hwnd)` — 머리글(사이드바 밖) `/project/<uuid>` 링크 이름(읽기만, UIA). 20초 읽기(TextScanner)가 대화 주소가 바뀔 때만 읽어(`chat_projects` 저장) 결과 `project` 로 넘기고, `note_history(…, chat_project)` 가 지금 대화와 사이드바 목록 대화에 그 프로젝트를 적는다. 프로젝트 밖 대화는 비워 두고, 못 읽은 때(None)는 아는 값을 덮지 않음.
- **실화면 확인(읽기만)**: 열린 창 12개 — 소연 '합평 녹취 정리' → `소설쓰기`, 175 → `깃허브`, 173 → `깃랩 투자`, 172·169 → `깃랩관리`, 프로젝트 밖 대화 → ''. 같은 종류 일도 계정마다 프로젝트 이름이 다름(깃허브·깃허브 관리·깃랩관리…).
- **시험**: `test_note_history_records_chat_project`. 전체 199 통과, 3 실패(`test_quota_pause_calc_and_tree_columns`·`test_memo_accounts_and_codex_quota`·`test_config_path…merges_local_only…`)는 이번 변경 전 코드에서도 똑같이 실패(날짜·설정 병합 관련, 이번 일과 무관).
- **관련 파일**: `chrome_profiles.py`(current_project·TextScanner·note_history), `test_chrome_profiles_ui.py`

### ISSUE-071: 작업 기준 현황판 — 할 일 하나 = 작업 한 줄 (2026-12-06, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "그리고 작업 기준 현황판을 원하는 것 같다 나는". 교사 선택: **할 일 항목 = 작업**, 작업자별 표는 아래 **접기**.
- **까닭**: 계정은 소진되면 바뀌지만 일은 이어진다 — 오래 남는 단위는 작업.
- **해결**: 현황판 맨 위 '🗂 작업 현황' 표(ISSUE-069 할 일 목록을 바꿈). 줄마다 상태 표시(☐ 안 맡음 · ⋯ 맡기는 중 · ⏸❓✅▶ 지금 작업자 칸 · ✔ 끝) · 작업(그룹) · 지금 작업자(누르면 창 앞으로) · **지나온 계정**(173 → 171) · 마지막 소식 · 다음 · 막힘 · 언제 · 조작.
  - 작업에 대화 묶기: `todo_items[id].chats` [{sid, url, at}]. [지금 대화에] 맡기면 바로, [새 대화로 맡기기]는 `await` {hwnd, before} 로 두었다가 그 창 대화 주소가 바뀌면(스캔 note_history → link_todo_chats) 묶음.
  - 소식은 지금 작업자의 상태 줄이 **그 작업 대화에서 나온 것일 때만**(work_status 에 url 도 적음). 아니면 그 대화를 보고 있을 때 답 첫 문장(흐리게), 다른 대화를 하고 있으면 '다른 대화를 하는 중'.
  - **이어받기**: 맡긴 작업자가 ⏸ 이거나 창이 닫혔으면 [다른 창이 이어받기] — 보내는 글에 앞 작업자 상태(끝낸 것·다음·앞 대화 주소)를 붙이고 지나온 계정에 쌓임.
  - **작업에 안 묶인 열린 대화** 목록 → [작업으로 등록](그 대화 제목으로 진행 중 작업을 만들고 묶음). 작업자별 한 줄 표는 '👥 작업자별 한 줄' 접힌 칸.
- **시험**: `test_chrome_profiles_ui.py::test_task_board_links_chats_handoff_and_adopt`, `test_dashboard.py::test_todo_adopt_needs_claude_chat_url`, `test_work_board.py`.
- **관련 파일**: `work_board.py`(link_chat·task_of_url·trail), `chrome_profiles.py`(link_todo_chats·task_rows·unlinked_chats·assign_todo 이어받기·todo_adopt), `dashboard.py`(작업 현황 표).

### ISSUE-070: 소진으로 닫은 계정을 다른 일로 잠깐 켰다 끄면 소진 기록을 잊음 (2026-12-06, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "소진된 것 이어서가 잘 작동 안 하는 게 다른 할 거 있어서 다시 켰다가 내가 끄니 까먹는 것 같다".
- **원인**: ① `drop_stale_close_record` 가 닫은 지 3분 지난 계정 창에서 대화를 **읽기만 해도** 기록을 '다시 열림'으로 표시 → 사람이 X 로 닫으면 새 기록이 안 생겨 소진 목록·이어서·시각 예약에서 빠짐. ② 다시 연 창을 '일시 중지 일괄 닫기'로 또 닫으면, 그때 대화를 못 읽은 경우(`읽은 대화 없음`) 새 기록이 앞 기록(대화 주소·제목·중단됨)을 덮음 — 12-05 17:13 171 '모름'(제목 없음)이 17:00 '매매일지 정리'를 덮음.
- **해결**: ① '다시 열림'은 **일을 이어 간 표시가 있을 때만** — Claude 가 답하는 중이거나, 닫을 때 그 대화(같은 주소)의 마지막 답이 바뀜. 보기만·다른 대화만 보면 기록 그대로. ② 다시 닫을 때 상태 모름·마지막 답 없음이면 살아 있는 앞 기록의 상태·주소·제목·마지막 답을 이어받음(how 에 '앞 기록 이어받음').
- **시험**: `test_chrome_profiles_ui.py::test_stale_close_record_dropped_when_account_reopened_another_way`(보기만·다른 대화·새 답·답하는 중·다시 닫기 이어받기).
- **관련 파일**: `chrome_profiles.py`(drop_stale_close_record·remember_close_states).

### ISSUE-069: 현황판 작업판(작업자마다 한 줄) · 할 일 목록 (2026-12-06, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(ISSUE-071 로 이어짐))
- **요청(말 그대로)**: "할 일 목록을 띄워 주고 하면 좋겠다 내가 중구난방 시키지 않게. 각 작업자가 어떤 일을 하는지 사용자가 일목요연하게 볼 수 있으면 좋겠는데 … 지금은 내가 일일이 대화를 봐야 하는 것 같다". 교사 선택: 요약은 **작업자가 답 끝에 상태 줄**(Gemini 요약 아님), 할 일은 **현황판에 새 목록**.
- **해결**(`work_board.py` + 매니저 + 현황판 맨 위 '🗂 작업판'):
  - **상태 줄**: `[상태] 하는 일: … / 끝낸 것: … / 다음: … / 막힘: 없음` — 매니저가 답을 읽을 때 마지막 Claude 답의 마지막 [상태] 줄을 공유 설정 `work_status` {sid: {doing, done, next, blocked, at}} 에(바뀐 것만). 구분은 ` / `·` | `(주소 속 / 는 안 자름), '없음'·'…' 은 빈칸.
  - **작업판 표**: 열린·닫아 둔·상태 줄 있는 작업자마다 한 줄(작업자 · 칸 표시 ⏸❓✅▶ · 하는 일 · 끝낸 것 · 다음 · 막힘(빨강) · 언제). 상태 줄이 없으면 대화 제목 + 마지막 답 첫 문장을 **흐린 글씨**로. 이름 누르면 창 앞으로. [상태 묻기]/[↻] = 그 대화에 '[상태] 줄로 알려 주고 앞으로도 붙여 달라'를 보냄(기존 카드 답 보내기 길). [상태 줄 지침 복사] = 프로젝트 지침에 붙여 넣을 문장.
  - **할 일 목록**: 공유 설정 `todo_items` {id: {text, group, state, sid, made, assigned, finished}} (id 키 dict 라 두 PC 합치기 안전). ☐ 안 맡음 → ▶ 맡김(작업자 이름) → ✔ 끝. 안 맡은 일은 그룹의 맡길 만한 창(기존 맡기기 후보 — 답하는 중·⏸ 빼고 빈 창 먼저)을 골라 **[새 대화로 맡기기]**(그룹 프로젝트에 새 대화, 기존 run_assign) 또는 **[지금 대화에]**. 보낼 글 끝에 상태 줄 부탁이 붙음. 맡긴 작업자의 '끝낸 것'에 그 일(앞 12글자, 띄어쓰기·기호 무시)이 보이면 저절로 ✔. 끝난 일은 3일 보이고 14일 뒤 지움. 표는 바뀔 때만·고르는 중엔 다시 안 그림.
- **남은 일**: 작업자들이 상태 줄을 붙여야 효과가 큼 — 프로젝트 지침에 넣거나 [상태 묻기] 한 번. 실제 화면 확인은 교사 PC 에서.
- **시험**: `test_work_board.py`, `test_dashboard.py::test_todo_actions_validated`, `test_chrome_profiles_ui.py::test_work_board_status_line_and_todo_assign`.
- **관련 파일**: `work_board.py`, `chrome_profiles.py`(note_work_status·card_work·assign_todo·dashboard_state·handle_dashboard_actions), `dashboard.py`(작업판·할 일 칸, todo_* 동작).

### ISSUE-068: 소진 풀린 것 '열고 이어서' 시각 예약 (2026-12-05, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(최대 절전 깨우기는 실제 확인))
- **요청(말 그대로)**: "한 2시쯤 자동으로 이것 누르게 하고 싶은데" — '소진으로 닫은 것 열고 이어서'를 정한 시각에 저절로.
- **해결**: 현황판 '⏸ 멈춤' 칸 머리의 **⏰ 시각 예약**(또는 매니저 '열기' 메뉴 '⏰ 소진 풀린 것 시각 예약…')에 `14:00` 처럼 적음 → 공유 설정 `spent_schedule` {date, time}. 그 시각부터 **그날 안에** 풀리는 소진 계정을 30초마다 보고 `resume_spent(confirm=False)`(확인 창 없이 열고 이어서). 이미 지난 시각을 적으면 내일. 날짜가 지나면 저절로 없어짐. 같은 단추로 취소.
  - 두 PC 가 함께 열지 않게 **저장 담당 PC(지금 사람이 쓰는 PC, ISSUE-066)만** 연다. 사람이 키보드·마우스를 **1분 안에 썼으면** 손 뗄 때까지 미룸(창이 튀어나와 치던 글이 엉뚱한 창에 들어가지 않게 — 12-05 08:48 '이어서'가 입력 중이라 2분 늦게 시작한 것과 같은 이유).
  - 연 계정은 닫을 때 기록이 '다시 열림'이 되어 다시 안 엶. 실행은 automation.log '시각 예약 실행'.
  - **12-05 첫 예약이 안 됨 → 절전 막기**: 14:00 예약을 09:02 에 걸었는데 PC 가 09:22 '입력 없음' 절전(Kernel-Power 42 Reason 7) → 10:23 최대 절전 → 16:45 깨어남. 매니저도 같이 멈춰 14:00 에 아무것도 못 함. 이제 **예약이 있고 닫아 둔 소진 계정이 남아 있는 동안** 저장 담당 PC 는 `SetThreadExecutionState(ES_CONTINUOUS|ES_SYSTEM_REQUIRED)` 로 절전을 막음(화면은 꺼짐). 다 열었거나 예약을 취소·날짜가 지나면 풂. 현황판 단추에 '· PC 안 잠듦', 로그 '시각 예약 절전 막기'. 사람이 직접 절전·덮개 닫기·전원 끄기를 하면 못 막음.
  - **깨우기**(교사 요청 '절전을 깨우는 건 어렵지?' → '응'): 예약이 있으면 매니저가 켜진 PC 마다 Windows 작업 스케줄러에 `my-skills-chrome-profiles-wake` 작업(예약 **2분 전**, WakeToRun, 창 없는 `conhost --headless cmd /c exit`)을 등록하고, 예약을 취소·시각이 지나면 지움. 관리자 권한 필요 없음. 이 PC 는 '절전 모드 해제 타이머 허용'이 켜져 있고 S3·최대 절전 지원(최대 절전에서 깨는지는 메인보드 따라 — 실제 확인 필요). 타이머로 깬 PC 는 원래 2분쯤 뒤 다시 자는데 매니저 절전 막기가 붙잡음. 로그 '시각 예약 깨우기'. 사람이 직접 전원을 끈 경우는 못 깨움.
- **시험**: `test_chrome_profiles_ui.py::test_spent_schedule_opens_after_time_on_writer_pc`, `test_dashboard.py::test_spent_schedule_action_takes_hhmm_or_blank`.
- **관련 파일**: `chrome_profiles.py`(spent_schedule·set_spent_schedule·ask_spent_schedule·run_spent_schedule), `dashboard.py`(⏰ 단추·spent_schedule 동작).

### ISSUE-067: 현황판 우클릭 자동감시 · 계정별 작업 기록 · 북마크 (2026-12-04, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료, 실제 화면 확인 남음)
- **요청(말 그대로)**: "현황판에서 우클릭하고 자동감시 명령 누르면 프로젝트 목록과 프로젝트 없는 채팅 목록 주욱 나열되고 약간 윈도우 우클릭하면 눌러눌러 메뉴 더 열리고 실행하듯 … 특정 프로젝트의 대화 그렇게 고르면 자동감시 현황판에 감시해서 실행시키는 게 보이기도 하고" / "계정마다 북마크? 우선? 선호? 저장? 작업 같은 걸 넣어서 나중에 어떤 계정이 뭘 해왔는지 좀 더 잘 알면 좋긴 하겠네". 감시는 **끌 때까지 계속**(교사 결정).
- **해결**(`chat_watch.py` + 매니저 + 현황판):
  - **작업 기록**: 창을 읽을 때 본 대화(지금 대화 + 프로젝트 대화 목록 위쪽)를 공유 설정 `chat_history` {sid: {주소: {title, project, first, seen, status}}} 에 쌓음. 같은 대화는 30분에 한 번만 '본 시각' 고침, 계정마다 80개. 프로젝트 화면에서 본 목록만 프로젝트를 앎(대화 화면 사이드바는 어느 프로젝트인지 몰라 '프로젝트 없음·모름').
  - **현황판 카드 우클릭**(윈도우식 ▸ 펼침 메뉴): 👁 자동감시(▶ 지금 창의 대화 · ⭐ 북마크 · 📁 프로젝트별 · 💬 프로젝트 없음·모름 · ✖ 끄기) / ⭐ 북마크 넣기·빼기 / 📒 작업 기록(최근 본 대화 — 누르면 그 대화로 감) / ↻ 대화 목록 다시 읽기(열린 창).
  - **북마크**: 기존 '계정별 대화 목록'(account_chat_lists)의 '⭐ 북마크' 목록 — 매니저 '계정별 대화 목록 관리…'에서도 보임.
  - **자동감시**: 공유 설정 `watches` {sid: {url, title, since, fired, last}} 계정마다 대화 하나. 30초마다 풀린 계정을 봄(일시 중지 → returned_pauses, 소진으로 닫음 → closed_states.resume). 풀린 2분 뒤 한 번: 창이 열려 있으면 그 대화로 가서(아니면 그대로) '계속'·'다시 시도', 작업 중 멈췄으면 '계속' 말(기존 pending_continue). 창이 없으면 **닫은 PC 만**(closed_states 에 `pc` 를 적음), **사람이 1분 안에 그 PC 를 썼으면 다음 차례**로 미루고 감시 대화로 염. 결과는 현황판 맨 위 '👁 자동감시' 칸·카드 줄·automation.log('자동감시 켬·끔·실행').
- **남은 일**: Claude 전체 대화 목록을 서버에서 다 가져오지는 않음(매니저가 본 것만). 실제 창에서 펼침 메뉴·감시 실행 확인은 교사 PC 에서.
- **시험**: `test_chat_watch.py`, `test_dashboard.py::test_watch_actions_need_claude_chat_url`, `test_chrome_profiles_ui.py::test_watch_runs_after_lift_and_menu_state`·`test_dashboard_bookmark_and_unwatch`.
- **관련 파일**: `chat_watch.py`, `chrome_profiles.py`(note_history·watch_lift·run_watches·card_menu·set_watch·refresh_chat_lists·handle_dashboard_actions), `dashboard.py`(우클릭 메뉴·자동감시 칸).

### ISSUE-064: 상태 기록(말만 해도 기록 보고 파악) · 다 껐다 켜도 '가려진 창도 그리기'가 안 먹음 (2026-12-04, 교사 요청·보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "매번 내가 너에게 설명해서 캡쳐하고 하기보다 로그를 프로그램 실행에 무리안가게 잘 기록하게 해두어서 미리보기라던지...적어도 12시간이상? ...내가 말만해도 니가 로그나 저장된 것 보고 바로 파악할수 있는 그런 다양한 기록이 있으면 좋지 않을까" / "현재 창을 닫고 다시 띄우라길래 띄웠는데 변화가 없다 미리보기에서 안읽어온다. 그리고 … 다 껐다가 다시켰는데도 저런 게 또 나온다"
- **원인(확인)**: Chrome 본 프로세스가 **12-01 17:35 작업 표시줄로 켠 그대로** 계속 떠 있음(창을 다 닫아도 '백그라운드 앱 계속 실행'으로 남음), Edge 는 12-04 05:44 `--no-startup-window`(시작 부스트). 그래서 매니저가 새 창에 붙이는 RENDER_FLAGS 가 무시되고, 가려진 창(169·174·은정)은 미리보기·글 읽기가 멈춤.
- **해결 1 — 안내**: `browser_main_info()`(본 프로세스 설정 여부·켠 시각·켠 방법) → `render_note()`: '본체가 Chrome 12-01 17:35부터(작업 표시줄) 계속 떠 있어 창을 다 닫아도 안 바뀝니다 — 메뉴 ⋮ → 종료(Ctrl+Shift+Q)로 완전히 끈 뒤 매니저에서 여세요 · 설정 → 시스템 → 백그라운드 앱 끄기 · Edge 시작 부스트 끄기 · 탭을 되살리려면 먼저 "중단한 위치에서 계속하기"'. 매니저 상단 안내와 현황판 맨 위에 같은 글. 자동으로 Chrome 을 끄지는 않음(교사 탭을 잃을 수 있음).
- **다시 생김(12-23, 집 PC)**: 본체가 12-20 05:50 작업 표시줄 '창수 - Chrome' 으로 켜져 설정 없이 돎 → 가려진 174·182 가 '15분째 그대로'로 보임(진짜 멈춤인지 옛 화면인지 구별 안 됨). 선생님 "바로가기도 고쳐주고 … 이게 잘되면 좋을듯" → 이 PC 의 바로 가기 셋(작업 표시줄·빠른 실행·공용 바탕 화면) 인수 끝에 RENDER_FLAGS 를 붙임. 원본은 `data_dir/바로가기백업-20261223`. 시작 메뉴 바로 가기와 링크로 켜지는 크롬(ChromeHTML)은 관리자 권한이라 그대로. **PC 마다 따로** — 학교 PC 는 안 함. 크롬을 완전히 껐다 켜야 먹음(확인 남음: 매니저 위 'ⓘ Chrome 가 …' 안내가 사라짐).
- **함께 고침(12-23)**: `browser_main_info` 가 자동화 크롬(9222, `--user-data-dir`)을 평소 크롬으로 볼 수 있어 뺌(`_is_daily_browser_line`).
- **해결 2 — 상태 기록**(`state_log.py`): 1분마다 창별 상태(현황판 카드에서 이름·그룹·작업자·열림·상태·칸·칸 설명·대화 제목·⏸·막힘·추천 + 최소화·맨 앞)를 `data_dir/state/날짜.jsonl` 에 — 바뀐 창만, 10분마다 전부, 맨 위에 사람 입력 쉰 초·브라우저 그리기 설정. 10분마다 미리보기 모음 그림 `state/previews/날짜-시각.jpg`(창 이름·제목·상태 글 포함, JPEG 60). 기록 3일·그림 24시간 뒤 지움. 페이지 글은 안 적음. 읽기: `python state_log.py [--hours 12] [--name 173]`(창별 바뀐 때만), `--at 05:40`(그 무렵 전체 + 가까운 그림 경로). 실패해도 매니저는 그대로(diag `state_log_error`).
- **시험**: `test_state_log.py`(바뀐 것만·10분 전부·빠진 창·지우기·카드→줄), `test_chrome_profiles_ui.py::test_state_log_and_preview_grid`. 시험은 `conftest.py` 에서 기록 폴더를 tmp 로, 실제 브라우저 조회 안 함.
- **관련 파일**: `state_log.py`, `chrome_profiles.py`(browser_main_info·render_note·update_render_hint·log_state·save_preview_grid·monitor), `conftest.py`.

### ISSUE-063: '열고 최근 대화로' — 주소가 덧붙음 · 타이핑 중인데 창을 넘김 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "열고 최근대화로를 눌렀는데 아마 창이 열리면서 늦게 떠서 오류가 생긴것 같기도하고 지금 타이핑을 하고 있는데 넘어 가져서 마우스조작은 없어도 타이핑을 하고 있다면 안넘기는게 맞을 것 같다." — 171 주소창 `claude.ai/projectshttps://claude.ai/project/01a2…`.
- **원인**: ① `navigate` 가 Ctrl+L 뒤 주소창에 초점이 갔는지만 보고 붙여 넣음 — 막 뜬 창에서 '모두 고르기'가 풀려 원래 주소 뒤에 덧붙음. ② 일괄 작업은 창마다 사람이 쓰는 중인지 안 봄. 또 `user_idle_seconds` 가 매니저가 스스로 누른 키도 '사람 입력'으로 셈.
- **해결**: ① 주소창에서 Ctrl+A → 붙여넣기 → 주소창 글(`address_text`, ValuePattern)이 그 주소와 같은지 확인(`_addr`: 앞 'https://' 하나만 뗌 — `_bare` 는 가운데 '://' 뒤만 남겨 덧붙은 주소도 같다고 봤음) → 다르면 한 번 더, 그래도 다르면 Esc 로 지우고 그 창은 실패(Enter 안 누름). ② `_key_event` 가 우리 키 시각(`_INJECT`)을 적고, 누르기 전 사람의 마지막 입력을 따로 적어 `user_idle_seconds` 는 사람 입력만 셈. ③ `pump(dialog, 창 번호)`(모든 일괄 작업이 창마다 부름): 사람이 3초 안에 쓴 적 있으면 진행 창에 '키보드·마우스를 쓰는 중이라 기다립니다'를 띄우고 손 뗄 때까지 기다림('멈추기'로 그만둠).
- **시험**: `test_input_guard.py`(우리 키는 사람 입력 아님, 덧붙으면 다시·두 번이면 Esc, pump 기다림).
- **관련 파일**: `chrome_profiles.py`(_INJECT·_key_event·_note_user_input·user_idle_seconds·_addr·address_text·navigate·pump).

### ISSUE-062: 교사 화면에 '계정1·계정2' 알림이 뜸 — 시험용 매니저의 알림 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·해결 완료)
- **증상(말 그대로)**: "알림이 계정1, 계정2 이렇게 떠서 뭘말하는지 모르겠다." — '🔔 알림 2개 ▶ 계정1 — 06:05 이 됐습니다. 이제 다시 쓸 수 있어요.', 오른쪽 아래 '💬 계정1 · 끝남 다 했습니다.'
- **원인**: 실제 계정이 아님. 시험(`_make_manager`)이 가짜 프로필 '계정1·계정2'로 진짜 매니저를 만들고, 그 매니저가 진짜 트레이 알림·팝업·답글 미니 팝업을 띄움. 06:05~06:06 은 Claude Code 가 시험을 돌린 시각.
- **해결**: 폴더 공통 `conftest.py` 에서 `QT_QPA_PLATFORM=offscreen` — 시험은 화면 없는 Qt 로 돌아 알림·창이 교사 화면에 안 뜸(알림이 보이는지 확인하는 시험은 그대로 됨).
- **관련 파일**: `conftest.py`.

### ISSUE-061: 글을 보내고 한참 지났는데 '답하는 중'만 — 가려진 창은 끝난 답이 안 그려짐 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "미리보기를 잘 보라 내가 글을 쓰고 시간이 한참 지났다. 이럴 때는 보통 답이 다시 와있을텐데 그 결과를 안읽어오는 것 같다" → "원래 그대로라기보다 내가 들어가면 이렇게 나온다." → "새로고침이 아니라 내가 화면을 보면 나온다."
- **원인**: 읽기만 해서 보니 173(11시간 전 메시지, '정리 중 · 실행 중')·1427(12분 전 '동의 시작', 답 0자) 모두 페이지가 '응답 중'(응답 중지 단추). 그런데 교사가 창을 보면 끝난 답이 그려짐 — 다른 창에 가려진 창은 Chrome 이 화면(접근성 트리 포함)을 안 고쳐, 매니저는 옛 '응답 중' 화면을 계속 읽음. Chrome·Edge 가 `가려진 창도 그리기`(RENDER_FLAGS) 없이 켜져 있어서(ISSUE-056·058 과 같은 뿌리).
- **해결**: `check_stalled_wake`(20초 읽기 뒤 창마다): '답하는 중'이고 `chat_still_minutes` ≥ `STALL_MIN`(10분 — 5분 지켜본 뒤 화면의 마지막 메시지 시각도 씀, ISSUE-058)이면 손 안 쓸 때(`when_idle`) `wake_stalled`: 대화 주소일 때만 그 창을 잠깐 앞으로(`activate`) → 그려질 때까지 최대 4초 다시 읽기 → `update_reply` → 쓰던 창 `keep_foreground`. **새로고침은 안 함**(처음엔 툴바 새로고침으로 만들었다가 교사 말대로 뺌). 보여도 '답하는 중'이면 정말 도는 중 — 그대로 두고 오래되면 ⏸ '먹통'(ISSUE-055). 창마다 15분에 한 번. 결과: 현황판 결과 줄 `👁 …분째 '답하는 중' 그대로 → 앞으로 가져와 다시 읽음 / 보여도 그대로 — 정말 도는 중`, `automation.log`.
- **근본 대책**: Chrome·Edge 창을 모두 닫고 매니저에서 다시 열기(RENDER_FLAGS) — 그러면 가려진 창도 그려져 이런 깨우기가 필요 없음(현황판 맨 위 안내, ISSUE-058).
- **시험**: `test_stalled_answer_window_is_woken_and_reread`(5분 지켜본 뒤, 보여도 그대로면 그대로·새로고침 안 함, 15분 간격, 끝난 답이 보이면 '끝남', 쓰던 창으로 돌아옴).
- **관련 파일**: `chrome_profiles.py`(check_stalled_wake·wake_stalled·on_texts).

### ISSUE-060: '열고 최근 대화로'가 '앞선 창이 준비 중'으로 막힘 · 은정·1427 에 같은 대화 탭이 둘씩 쌓임 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "선택창 일괄열고 최근대화로 가기를 누르려고 하니 앞선 창이 준비중이라고 하며 안되었다. 고른창일괄열기를 하니 은정과 1427은 클로드 탭이 많이 쌓여있는 모습이 되었는데 왜그럴까"
- **원인 1 (확실)**: `launch_next` 는 대기열이 빈 채로 다시 불릴 때만 '열고 최근 대화로'·프로젝트 시작 마무리(`finish_project_start_mode`)를 예약했는데, 마지막 창을 띄운 뒤엔 자기를 다시 부르지 않음 → `project_start_keys` 가 남아 다음 '열고 최근 대화로'가 '준비 중'으로 막히고, 마무리는 다른 열기(`open_profiles` 가 끝에 `launch_next()`)를 할 때 뒤늦게 돎. 시험(`test_open_and_enter_recent…`)은 `project_start_keys = None` 을 손으로 비워 이 버그를 가렸음(ISSUE-045 부터).
- **원인 2 (가장 그럴듯함, 읽기만 해서 본 것)**: 1427(Profile 9) 탭 `작업 진행`×2·`상관계수 분석…`×2·지금 대화, 은정(Profile 8) `투자 폴더 정리 현황`×2 — 같은 대화가 정확히 두 벌. 매니저 쪽 대화 들어가기(`enter_project_chat`)는 지금 탭에서 주소만 바꿔 탭을 안 늘림. 남는 길은 Chrome '페이지를 복원하시겠습니까?' 작은 창 [복구] 자동 누르기(ISSUE-047): 작은 창이 2초 뒤에도 보이면 3번까지 다시 누름 → 첫 누름으로 이미 복원됐는데 작은 창이 늦게 닫히면 이전 탭이 한 벌 더 되살아남. 그때 복구 성공은 알림만 띄우고 로그를 안 남겨 확정은 못 함.
- **해결**: ① `launch_next` 가 마지막 창을 띄우면 바로 `schedule_project_start()`. 시험에서 손으로 비우던 줄 빼고 '마지막 창 뒤 비워짐'을 확인. ② 복구는 성공하면 그 작은 창은 다시 안 누르고, 같은 창은 60초 안에 다른 복구 작은 창도 안 누름. 복구 성공을 `automation.log` `페이지 복원 작은 창 → 복구` 로 남김(다음에 또 쌓이면 원인 확정). ③ 폴더 공통 `conftest.py` — 모든 시험이 실제 `automation.log` 에 안 씀(12-04 05:41·05:44 `계정1` 줄은 다른 시험 파일에서 남은 것).
- **이미 쌓인 탭**: 자동으로 닫지 않음(탭 닫기는 확인받는 원칙) — 교사가 직접 닫거나 `탭 정리 ▾`.
- **시험**: `test_open_and_enter_recent_uses_open_windows_and_launches_rest`(고침), `test_restore_bubble.py::test_restore_clicked_once_even_if_bubble_lingers`.
- **관련 파일**: `chrome_profiles.py`(launch_next·schedule_project_start·check_restore_bubbles), `test_chrome_profiles_ui.py`, `test_restore_bubble.py`, `conftest.py`.

### ISSUE-059: claude.ai '이 페이지는 최신 버전이 아닙니다' 안내 → 새로고침 자동으로 (2026-12-04, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 안내 뜰 때 단추 확인))
- **요청(말 그대로)**: "이런 게 떠있으면 새로고침해야함" — 화면: `이 페이지는 최신 버전이 아닙니다. 계속하려면 페이지를 새로고침하세요. [새로고침]`. 안 누르면 그 창은 보내기·이어서가 막힘.
- **해결**: 20초 읽기(TextScanner)에서 Claude 창 페이지 글에 그 문구(`STALE_PAGE_TEXTS`, 영어 'This page is out of date' 포함)가 있으면 — 키보드·마우스를 3초 안 쓸 때, 창마다 2분에 한 번 — `click_reload_banner`: 웹 페이지(Document) 안의 이름이 정확히 `새로고침`(Refresh·Reload)인 단추를 Invoke, 쓰던 창은 `keep_foreground`. 문구가 있을 때만 찾으므로 다른 새로고침 단추와 안 섞임. '계속·다시 시도 자동 클릭' 설정과 따로 늘 켬(안 누르면 아무 일도 못 함). 결과: 현황판 결과 줄 `🔄 …`, `automation.log` `최신 버전 아님 → 새로고침`, diag `stale_page_reload`.
- **망설인 것**: 새로고침하면 입력칸에 쓰던 글이 없어질 수 있음 → 손 안 쓸 때만. 가려져 못 읽는 창(ISSUE-056·058)은 문구도 못 봐서 안 눌림 — Chrome 을 매니저에서 다시 열면 해결.
- **시험**: `test_board_cards.py::test_stale_page_banner_detected`. 실제 단추 이름은 다음에 그 안내가 뜰 때 결과 줄로 확인.
- **관련 파일**: `chrome_profiles.py`(STALE_PAGE_TEXTS·is_stale_page·click_reload_banner·TextScanner.last_reload·on_texts).

### ISSUE-058: 소진으로 멈춘 직장·161 이 표시가 안 돼 다시 열게 됨 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **증상(말 그대로)**: "직장과 161은 소진되어서 멈춘것인데 표시가 안되서 다시 열게 되었다."
- **원인(읽기만 해서 확인, 05:38)**: ① **직장** — 어제 18:38쯤 보낸 '계속'의 답이 11시간째 'Get merge request 실행 중'에서 멈춤(응답 중지 단추 보임, 한도 문구 없음). 매니저는 '답하는 중'으로만 봄 — ISSUE-055 먹통 감지는 매니저를 켠 뒤 10분을 직접 세야 해서, 다시 켠 직후엔 안 보임. ② **161** — 05:09 다시 연 창이 가려져 Chrome 이 페이지를 안 그려 글을 못 읽음(ISSUE-056) → '오전 10:20까지 다 씀' 문구를 교사가 창을 앞으로 가져온 뒤(05:37)에야 잡음. 그동안 현황판엔 아무 칸에도 안 나옴. Chrome·Edge 가 `가려진 창도 그리기`(RENDER_FLAGS) 없이 켜져 있음.
- **해결**:
  - `ago_minutes`·`chat_still_minutes`: 화면에 적힌 마지막 메시지 시각('11시간 전'·'어제')도 먹통 판단에 씀 — 매니저가 5분 지켜봐 글이 안 바뀐 뒤에만(그 전엔 오래 도는 명령일 수 있음). 켠 지 5분이면 직장 같은 창이 ⏸ `660분째 그대로 — 토큰 아님…`.
  - 👁 **못 읽음**: Claude 창인데(대화 주소·제목) 글을 못 읽은 창은 카드 kind `unread` → 현황판 진행 중 줄 아래 `👁 못 읽음 · n (다른 창에 가려져 상태를 모름)` + 이름 단추(창 앞으로). `dashboard.py state` 에도.
  - 현황판 맨 위 빨간 안내: Chrome·Edge 가 '가려진 창도 그리기' 없이 켜졌으면(`update_render_hint` 가 10분마다 보는 값) '창을 모두 닫고 매니저에서 다시 열면 됩니다'.
- **시험**: `test_board_cards.py::test_message_age_counts_for_stall_after_two_minutes`, `test_stalled_streaming_window_moves_to_stopped` 에 unread·render_note.
- **관련 파일**: `chrome_profiles.py`(ago_minutes·chat_still_minutes·is_claude_window·dashboard_card·dashboard_state render_note·update_render_hint), `dashboard.py`(못 읽음 줄·안내·CLI).

### ISSUE-057: 소진 일괄 이어서는 대기시간이 돌아온 것만 (2026-12-04, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "그 소진된것 일괄이어서할 때 당연히 대기시간이 돌아온것만 열어야 맞을듯"
- **확인**: 05:09 에 연 9개는 모두 풀린 계정이었음(그때 pauses.json 에는 162 07:00 하나뿐, 162 는 안 열림). 다만 `spent_targets` 는 지금 일시 중지 기록(`pause_of`)만 봐서, 그 기록이 지워지거나 다른 PC 와 엇갈리면 닫을 때 적어 둔 풀리는 시각(`closed_states.resume`)이 남아 있어도 열 수 있었음.
- **해결**: `spent_waiting(key)` = 두 시각 중 늦은 것이 지금보다 뒤면 대기 중. `spent_targets`(현황판 [한꺼번에 열고 이어서]·⏸ 칸 단추·`열기 ▾ → 소진으로 닫은 것만`), 카드 [열고 이어서](`resume` — '아직 대기시간이 안 돌아와 HH:MM 풀림' 알림), `can_resume`, ⏸ 칸 풀리는 시각 글에 모두 씀.
- **덤**: 시험이 실제 데이터 폴더 `automation.log` 에 `계정1·계정2` 줄을 남기던 것(12-03 18:28·18:41, 12-04 05:14·05:19 줄) — 시험 공통 fixture 에서 `automation_log` 를 막음.
- **시험**: `test_spent_resume_waits_for_close_record_resume_time`.
- **관련 파일**: `chrome_profiles.py`(spent_waiting·spent_targets·dashboard_card·handle_dashboard_actions), `test_chrome_profiles_ui.py`.

### ISSUE-056: 소진으로 다시 연 창 대부분이 이어서 안 됨 — 가려진 새 창은 글을 못 읽음 (2026-12-04, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(매니저 다시 켠 뒤 실제 창 확인))
- **증상(말 그대로)**: "소진으로 닫은 것 열고 이어서가 작동안한 듯" — 05:09:03 9개(창수·160·171·164·168 중단됨, 163 답 받음, 161·165·173 모름)를 열었는데 `automation.log` 에는 창수 '계속' 누름, 173 '단추 없음' 둘뿐.
- **원인(읽기만 해서 확인)**: 9개 창은 모두 떴고 대화 주소도 잡혔는데(`chat_url`), 160·171 등은 UIA 에 웹 페이지(Document)가 아예 없음 → `read_messages`·`page_text` 가 None → 상태가 비어 `check_pending_continue` 가 '아직 읽기 전'으로 계속 기다리다 3분 기한에 조용히 취소(알림만, 로그 없음). Chrome·Edge 가 RENDER_FLAGS(`가려진 창도 그리기`) 없이 켜져 있어(`browser_render_status` = False) 다른 창에 가려진 새 창은 페이지를 안 그림. 화면에 보이던 173·창수만 됨.
- **해결**: `check_pending_continue` — 주소는 잡혔는데 글을 못 읽은 창은 계정마다 한 번 `when_idle` → `wake_and_continue`: 그 창을 잠깐 앞으로(`activate`) → 그려질 때까지 최대 8초 읽기 → `update_reply` → 앞에 있는 동안 바로 이어 가기(단추 누름·중단된 것은 '계속') → 쓰던 창 `keep_foreground`. 기한 3분 → 5분. 기한 지나 못 한 것·깨워 읽기 결과도 `automation.log` 에(`소진으로 연 창 깨워 읽기`, `소진으로 연 창 이어서 못 함`).
- **근본 대책(교사 할 일)**: Chrome 창을 모두 닫고 매니저에서 다시 열면 RENDER_FLAGS 가 먹어 가려진 창도 읽힘(매니저 상단 ⓘ 안내와 같음) — 그러면 깨우기가 필요 없음.
- **같이 본 것**: 이 PC 에 매니저가 두 개 떠 있었음(PID 21492 = 12-02 05:14 옛 판, PID 47320 = 12-03 19:03 현황판 판). 둘이 같은 창을 읽고 누르고 같은 설정 파일을 씀 → 옛 판은 닫기를 교사에게 권함.
- **시험**: `test_chrome_profiles_ui.py::test_reopened_window_hidden_behind_is_woken_then_continued`(깨워 읽고 이어 감·쓰던 창으로 돌아옴, 못 읽으면 한 번만). 실제 창은 매니저 다시 켠 뒤 교사.
- **관련 파일**: `chrome_profiles.py`(pending_woken·resume_accounts 기한·check_pending_continue·wake_and_continue·기한 지남 로그).

### ISSUE-055: 오래 '답하는 중'인 먹통 창을 ⏸ 칸으로 (2026-12-03, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 창 확인))
- **증상(말 그대로)**: "어떤건 끝났는지 꽤 되었는데 소진으로 안바뀌네" — 18:38 현황판에서 167·162 가 '✍ 진행 중'.
- **원인(읽기만 해서 확인)**: 토큰 소진이 아님. 두 창 모두 마지막이 내 메시지이고, 화면이 실제로 '응답 중'(스트리밍 메시지·`응답 중지` 단추 보임, 사용량 한도 문구 없음) — 167 은 '명령어 1개 실행하는 중' 19분째, 162 는 '이 세션을 재개하는 중' 9분째에서 멈춤(Claude 쪽 실행 먹통). 매니저는 화면대로 '답하는 중'으로만 봐서 끝없이 진행 중 칸에 있었음.
- **해결**: `read_messages` 가 쓰는 중인 메시지의 글 길이·끝(`stream_sig`)도 읽고, `update_reply` 가 (메시지 수·마지막 글·stream_sig·상태)가 그대로인 때부터 `still_since` 를 셈. `work_kind(still_min=)`: 답하는 중·보낸 뒤 대기인데 `STALL_MIN`=10분 그대로면 ⏸ 칸 `n분째 그대로 — 토큰 아님, 응답이 멈춘 듯('응답 중지' 뒤 다시 보내기)`. 정상으로 길게 쓰는 답은 글이 늘어 다시 셈. ⏸ 칸 이름을 `⏸ 멈춤 — 토큰 끝남·먹통` 으로.
- **망설인 것**: '응답 중지'를 자동으로 누르고 '계속'을 보내기 — 실제로 오래 도는 명령일 수 있어 사람이 보고 누르게 둠(무인 반복 없음 원칙).
- **시험**: `test_board_cards.py::test_work_kind_stalled_streaming_goes_to_stopped`, `test_chrome_profiles_ui.py::test_stalled_streaming_window_moves_to_stopped`. 실제 창은 매니저 다시 켠 뒤 10분 지나 확인.
- **관련 파일**: `chrome_profiles.py`(read_messages·update_reply·STALL_MIN·work_kind·dashboard_card), `dashboard.py`(칸 이름).

### ISSUE-054: 현황판 다음 판 — 제외 계정으로 열기 · 카드에서 답 보내기 · 일지 막힘 · 명령 대기함 (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 창 확인))
- **요청(말 그대로)**: "저것도 다해주면 좋고 현황판을 작업상태중 항상 제외를 하는 계정우선으로 열면 좋겠다." — '저것' = ISSUE-030 ① 다음 판(카드에서 바로 답 보내기·막힘 표시)·ISSUE-013 ③·ISSUE-030 ② 명령 대기함. '항상 제외' 계정 = 트리 작업 상태 칸이 `🚫 제외`(`claude_excluded`, 클로드 안 쓰는 프로필).
- **해결**:
  - **여는 곳**: `dashboard_profile()` — 🚫 제외 계정 중 창이 열린 것 먼저, 없으면 트리 순서. `launch_queue` 로 그 프로필 창에 새 탭(창이 없으면 새 창). 없으면 예전처럼 기본 브라우저. 상태 표시줄에 어느 프로필로 열었는지.
  - **답 보내기**: 카드(대화 창, 답하는 중 아님)에 글칸 + [보내기]·Ctrl+Enter. 서버는 `reply`(글 4000자, claude.ai 대화 주소 필수)를 대기열에만 → 매니저가 손 안 쓸 때(`when_idle`) `reply_from_dashboard`: `run_in_claude_tab` 으로 그 대화 탭에서, **지금 주소가 쓸 때 보던 대화와 같을 때만**, 팝업 닫고, 답하는 중이면 안 보냄, `find_input`→`type_and_send`, 클립보드 되돌림, 쓰던 창(현황판)으로 `keep_foreground`. 결과는 현황판 결과 줄·`automation.log`(글 길이만). 3초마다 다시 그려도 쓰던 글·커서 유지(drafts, 초점 되살림), 글칸을 눌러도 카드가 접히지 않음. CLI `dashboard.py reply`.
  - **막힘**: `repo_blocked(줄)` — 작업자 마지막 일지에 `막힘`(WORKER_GUIDE 낱말, `막힘 풀림`·`막힘 해결` 은 아님) → 카드 `🚧 일지 막힘 — 까닭`(빨강), '내가 할 일' `🚧 …`, 끝남·빈 창이면 ❓ 칸으로, `recommend_action` 은 'look'(계속을 보내도 못 풂 — 추천 실행에서 빠짐).
  - **명령 대기함**(`command_queue.py`): 마지막 Claude 답에서 `python|py <파일>.py 인자…` (화면 글이 줄바꿈 없이 이어 읽혀 낱말 단위 — 인자는 `[A-Za-z0-9_./\:@,+=-]` 만, 한글·`Copy` 등에서 끝, 최대 5개). 허용 = **그 그룹 `group_repos` 저장소(이 PC 의 git 폴더) 안의 .py**(상대 경로, `..`·절대 경로·숨은 폴더 안 됨). [실행…] → 매니저가 지금 답에 아직 있는 명령인지·허용인지 다시 보고 확인 창(스크립트에 `--dry-run` 글이 있으면 '붙여 먼저'가 기본) → 셸 없이 매니저 파이썬으로 저장소 폴더에서 5분 제한(스레드, 화면 안 멈춤) → 결과 창 [대화에 붙여 보내기](출력 끝 3000자, 답 보내기와 같은 길). `automation.log` 에 명령·종료 코드·출력 길이만.
- **망설인 것**: ① 명령 허용 목록을 invest-sheet `scripts/*.py` 로 못 박을지 → 그룹마다 이미 연결하는 저장소를 기준으로(투자 그룹에 invest-sheet 를 연결하면 그대로 됨, 다른 그룹도 씀). ② 따옴표 인자(`"삼성전자"`)는 못 잡음 — 화면 글에서 따옴표 끝을 믿을 수 없어 안 받음. ③ 무인 반복 없음 원칙(ISSUE-013) 그대로 — 답·명령 모두 사람이 누를 때만.
- **시험**: `test_command_queue.py`(이어 붙은 글에서 고르기·셸 기호·저장소 밖·숨은 폴더·실제 실행·결과 글), `test_dashboard.py::test_reply_and_run_cmd_actions_are_checked`, `test_chrome_profiles_ui.py::test_dashboard_reply_blocked_commands_and_excluded_profile`(막힘 카드·할 일·추천, 명령 ok/안 됨, 답 보냄·다른 대화면 안 보냄, 없는 명령은 확인 창도 안 띄움, 제외 계정 고르기), 페이지 `node --check`. 기존 `test_dashboard_state_cards_todo_and_actions` 가 실제 키보드 입력에 따라 실패하던 것 고정(`user_idle_seconds`). 원래부터 실패하던 4개(날짜·입력·설정 경로 의존 — 원래 판에서도 실패)는 그대로. **실제 창 확인은 매니저 다시 켠 뒤 교사**: 제외 계정 창에 현황판 탭이 뜨는지, 카드 답이 그 대화에 들어가는지, 명령 줄이 실제 답에서 잡히는지.
- **관련 파일**: `chrome_profiles.py`(open_dashboard·dashboard_profile·repo_blocked·recommend_action·dashboard_card·group_repo·card_commands·reply_from_dashboard·run_command_from_dashboard·handle_dashboard_actions), `dashboard.py`(reply·run_cmd 액션·답 칸·명령 줄·막힘 줄·CLI reply), `command_queue.py`.

### ISSUE-053: 소진으로 다시 연 창은 모두 '계속'·'다시 시도' 단추 누르기 (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 창 확인))
- **요청(말 그대로)**: "소진으로 연것 이어서하면 계속이나 다시시도 같은 것을 눌러주면 좋겠네"
- **전에는(ISSUE-039·052)**: 다시 열고 이어 가기는 닫을 때 `중단됨` 인 계정만 — `run_group_mode("continue")`(단추, 없으면 '계속' 말). 질문·끝남·모름으로 닫힌 것은 대화만 열고 그대로 둬서, 토큰이 끝나며 남은 '다시 시도' 단추가 있어도 안 눌렀음.
- **해결**: `resume_accounts(continue_interrupted=True)` 가 소진 기록이 있는 계정을 **모두** `pending_continue` 에 넣고, 중단됨만 `pending_send` 에도. 창이 뜨고 대화를 읽으면 —
  - 보낼 것(`pending_send` 이거나 다시 읽은 대화가 `close_state` = 중단됨, 즉 내 메시지로 끝나 답이 없음 — '모름'으로 닫혔던 것도 여기서 가려짐): 예전 그대로 단추, 없으면 '계속' 말.
  - 나머지(질문·끝남): **말은 안 보내고** `auto_click_once`('계속'·'다시 시도' 등 `auto_click_names`)만. Invoke 라 창을 앞으로 안 가져옴. 눌렀으면 알림, `automation.log` 에 `소진으로 연 창 단추`(누름/없음).
  - 기한 지남 알림 문구도 '계속'·'다시 시도' 로. 확인 창·도움말·현황판 [열고 이어서] 안내 문구 맞춤. `열기 ▾ → 대기 없는 계정 일괄 열기`의 '열고 중단된 n개는 이어서' 도 같은 경로라 함께 적용.
- **망설인 것**: 질문으로 끝난 대화에 '계속' 말을 보내면 Claude 가 교사 대신 답을 고를 수 있어 말은 중단된 것만 — 단추만 누름.
- **시험**: `test_paused_close_remembers_state_and_resumes_interrupted` 늘림(둘 다 pending, 말은 중단됨만, 끝남 창은 단추만·로그, 끝남 기록이어도 다시 읽으니 내 메시지로 끝나면 말까지). 실제 창은 매니저 다시 켠 뒤 교사 확인.
- **관련 파일**: `chrome_profiles.py`(pending_send·resume_accounts·check_pending_continue·continue_interrupted(send=)), `dashboard.py`(단추 안내).

### ISSUE-052: 소진으로 닫은 계정 기록 → 풀리면 한꺼번에 열고 이어서 (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료)
- **요청(말 그대로)**: "일시정지 일괄닫기로 주로 많이 닫는데 이때 잘 정보를 저장해두고 일시정지해서 닫은 것들은 소진된 것이므로 잘 기록해두었다가 나중에 시간이 되면 한번에 불러와서 계속 이어갈수 있게 하는 것도 좋겠다"
- **전에는(ISSUE-039)**: 닫을 때 상태(`closed_states`)는 남았지만 ① 다시 열기는 '열기 ▾ → 대기 없는 계정 일괄 열기' 뿐 — 일시 중지로 닫은 것이 아닌 **닫힌 프로필 전부**를 엶, ② 현황판 '열고 이어서'는 `중단됨` 만, 한 계정씩, ③ 다른 방법으로 다시 열어 일한 계정도 기록이 남아 나중에 옛 대화로 '계속'을 보낼 수 있었음.
- **해결**: `closed_states` = **소진 목록**으로 다룸(일시 중지 일괄 닫기만 적음).
  - 기록에 `resume`(풀리는 시각)·`group`·`how`(어떻게 읽었나 — ISSUE-050) 추가. 풀린 뒤 알림에 "닫아 둔 대화 '…' — 현황판 맨 위나 열기 ▾ 로 한꺼번에".
  - `spent_targets()`: 소진 기록이 있고 이 PC 에서 닫혀 있고 풀린 계정(중단됨 → 질문 → 끝남 → 모름 순). `resume_spent()`: 닫을 때 대화로 한꺼번에 열고, 중단됐던 것만 뜬 뒤 '계속' 한 번(ISSUE-039 흐름 그대로). 연 것은 목록에서 빠짐. `automation.log` 에 `소진으로 닫은 것 열고 이어서`.
  - 여는 곳 세 군데: 현황판 '내가 할 일' 맨 위 `▶ 소진으로 닫은 n개가 풀렸어요 — [한꺼번에 열고 이어서 (n)]`, ⏸ 칸 제목 옆 `[풀린 n개 한꺼번에 열고 이어서]`(현황판은 확인 없이 — 단추에 개수가 보임), 매니저 `열기 ▾ → ▶ 소진으로 닫은 것만 열고 이어서 (n개)`(확인 창).
  - 현황판 ⏸ 칸: 닫힌 소진 계정은 상태와 상관없이 모두 여기(`20:40 풀림 · 닫을 때 질문으로 끝남` / `풀림 — 열고 이어서 · 닫을 때 상태 모름`). ISSUE-050 에서 ❓·✅ 칸에 넣던 '닫을 때 질문·끝남'은 ⏸ 로 옮김. 카드마다 [열고 이어서]도 중단됨뿐 아니라 풀린 소진 계정 모두.
  - 지난 기록 지우기 `drop_stale_close_record`: 그 계정 창을 다른 방법으로 다시 열어 대화를 읽으면 지움(닫은 직후 도착한 읽기로 방금 기록을 지우지 않게 3분은 둠).
- **12-03 16시 실제 기록(읽기만)**: 15개 — 16:06·16:11 에 교사가 일시 중지 일괄 닫기를 썼는데 매니저가 옛 코드라 대부분 `모름`(ISSUE-050 의 닫기 직전 읽기 전). 08:47 의 제목 없는 `모름` 6개도 아직 남아 있음 → 다시 켜면 그 계정 창이 안 열려 있는 한 '풀림' 목록에 들어감. 지금 열려 있는 계정(163·165 등) 기록은 다시 켠 뒤 첫 읽기 때 지워짐.
- **시험**: `test_paused_close_remembers_state_and_resumes_interrupted`(기록 필드·⏸ 칸·현황판 resume_all → 둘 다 열고 '계속'은 중단됨만·목록 비움·로그), `test_stale_close_record_dropped_when_account_reopened_another_way`(일시 중지 중이면 안 엶·3분), `test_work_kind_splits_stopped_ask_done` 바뀐 칸.
- **관련 파일**: `chrome_profiles.py`(SPENT_NOTE·work_kind·window_close_record·spent_targets·resume_spent·drop_stale_close_record·check_pauses 알림·dashboard_state spent·open_menu), `dashboard.py`(resume_all 액션·할 일 단추·⏸ 칸 단추).

### ISSUE-051: Claude 탭을 자동으로 앞에 두기(기본 켬) (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 창 확인))
- **요청(말 그대로)**: "탭을 맨 앞으로 옮길수 있으면 좋은데 자동으로 기본으로" — ISSUE-050 에서 앞 탭이 Claude 가 아닌 창(165, 앞 탭 현황판)은 대화를 못 읽어 닫을 때 `모름` 이 된다고 보고한 뒤. '맨 앞' 은 그 창에서 **보이는 탭**으로 읽음(탭 줄 왼쪽 끝으로 자리 옮기기는 읽기에 도움이 안 되고 UIA 로 못 함).
- **해결**: 20초 읽기(TextScanner)에서 창마다 — 앞 탭이 Claude 가 아니고(주소를 읽은 다른 사이트) 그 창을 안 쓰는 동안 `FRONT_AFTER`=60초가 지나고, 최근 3초 입력이 없으면 → `bring_claude_tab_front`: 그 창의 첫 Claude 탭을 골라 **되돌리지 않음**(peek 와 다름), 쓰던 창은 `keep_foreground` 로 다시 앞으로. 바꾼 뒤 그 탭을 바로 읽음. 현황판 결과 줄 `⇥ 165: Claude 탭을 앞으로 — '…'`, diag `claude_tab_front`.
  - 빼는 것: 쓰는 창(앞 창 — 손 뗀 때부터 다시 셈), 현황판 등 이 PC 페이지(`127.0.0.1`·`localhost`, 주소창이 `http://` 를 떼도), 주소를 못 읽은 탭(새 탭 등), **미분류·기타 그룹 프로필**(창수처럼 평소 웹을 같이 쓰는 프로필 — 교사 개인 브라우징을 뺏지 않게), 메모·Claude 제외 프로필.
  - 설정 `Claude 탭 앞에 두기`(체크, 기본 켬, 공유 설정 `claude_tab_front`).
- **망설인 것**: 시간 문턱 — 바로 바꾸면 잠깐 다른 창으로 간 사이에 보던 탭(GitHub 등)이 사라짐 → 그 창을 안 쓰는 1분 뒤로. 실제 탭 바꾸기는 교사 창을 건드리므로 시험 때 실제로 돌리지 않음(가짜 시험만) — 매니저 다시 켠 뒤 교사 확인.
- **시험**: `test_front_due_waits_a_minute_of_not_using_and_skips_dashboard`, `test_text_scanner_brings_claude_tab_front_only_for_listed_windows`, 현황판 시험의 `front_target`.
- **관련 파일**: `chrome_profiles.py`(FRONT_AFTER·LOCAL_PAGE·bring_claude_tab_front·front_due·TextScanner front_hwnds/other_since·front_target·front_box·on_texts 결과 줄).

### ISSUE-050: 현황판 '작업 상태' 세 칸 — 토큰 끝나 멈춤 · 내 답 필요 · 끝남 (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 화면 확인))
- **요청(말 그대로)**: "토큰이 끝나 중지된 작업과 작업이 끝나고 나의 답변을 요청하거나 완료된 작업을 구분해서 볼수 있으면 좋겠네"
- **전에는**: 상태가 카드 배지(`일시 중지`·`내 답 필요`·`끝남`)와 '내가 할 일' 한 줄 목록에 섞여 있었음. 12-03 15:52 '내가 할 일'은 ❓ 질문 7줄 사이에 `▶ 다시 쓸 수 있어요(일괄 열기로 이어서)` 가 20줄 가까이 끼어 있어 한눈에 안 갈림.
- **해결**: `work_kind()` 가 카드마다 칸을 정함 → 현황판 '내가 할 일' 아래 세 칸 + 진행 중 한 줄.
  - ⏸ **토큰 끝나 멈춤**: 진짜 일시 중지(⚠ 사용량 경고는 아님) 중인 계정 — `18:30 풀림 · 작업 중 멈춤`(답하는 중이었거나 내 메시지에 답이 없음) / `멈추기 전 일은 끝남`. 풀린 뒤에도 닫을 때 중단됐던 계정(`열고 이어서` 단추), 열린 창인데 풀린 뒤 아직 이어서 안 시켰고 내 메시지에 답이 없는 창.
  - ❓ **내 답 필요**: 질문으로 끝난 창, 닫을 때 질문으로 끝난 계정.
  - ✅ **끝남**: 답이 끝나고 기다리는 창, 닫을 때 끝난 계정.
  - ✍ 진행 중(답하는 중·보낸 뒤 대기)은 아래 한 줄로 이름만. 빈 창·모름은 칸에 안 넣음.
  - 줄마다 [창 앞으로], 멈춘 닫힌 계정은 [열고 이어서]. `dashboard.py state` 맨 위에도 네 줄.
- **망설인 것**: '내가 할 일'의 `▶ 다시 쓸 수 있어요` 줄을 이미 다시 일하는 창(끝남·답하는 중)이면 빼려다 되돌림 — 토큰이 끝나며 답이 중간에 끊긴 창은 풀린 뒤 '끝남'으로 읽힐 수 있어 진짜 이어서 할 일을 숨길 수 있음. 같은 까닭으로 '풀린 뒤 멈춤'은 내 메시지에 답이 없는 경우만 잡음(답이 중간에 끊겨 Claude 글로 끝난 창은 ✅ 끝남으로 보일 수 있음 — 한계). 방금 보낸 메시지(보낸 뒤 대기)는 풀린 계정일 때만 멈춤으로.
- **시험**: `test_board_cards.py::test_work_kind_splits_stopped_ask_done`(13가지), `test_chrome_profiles_ui.py` 현황판 카드 kind, 페이지 `node --check`. 실제 화면 확인은 매니저를 다시 켠 뒤 교사.
- **12-03 16시 교사 "닫을 때 저장된 기록이 원드라이브에 있는 거 맞나?" → "응"(모름 줄이기)**: 닫을 때 상태(`closed_states`)는 공유 `config.json`, 일시 중지 시각은 같은 폴더 `pauses.json`(OneDrive `95. 개인\my-skills-data\util-chrome-profiles`) — 맞음. 그런데 15계정 중 12개가 `모름`(08:47 한꺼번에 닫은 6개는 제목도 없음) → 세 칸 어디에도 안 들어감. 까닭: 기록은 '일시 중지 일괄 닫기'에서만, 매니저가 20초마다 읽어 둔 대화(`replies`)만 썼음 — 켠 직후·읽기 전·보이는 탭이 claude 가 아니면 비어 있음. automation.log 엔 닫기를 안 적어 어느 PC·어떤 창이었는지 못 봄.
  - 고침: `window_close_record` 가 읽어 둔 대화가 없으면 **닫기 직전에 `read_messages` 로 한 번 읽음**(보이는 탭만, 탭은 안 바꿈). 기록에 `how`(20초 읽기 / 닫기 직전 읽기 / 읽은 대화 없음 / 대화 비어 있음). 닫을 때 `automation.log` 에 `일시 중지 일괄 닫기` — 창마다 상태·제목·how 한 줄.
  - 실제 창 17개 읽기만 확인: 대화 화면 창은 0.1~0.4초(긴 대화 1.1초)에 상태가 나옴. 프로젝트 페이지 창(소연·175, 메시지 0)·앞 탭이 claude 가 아닌 창(165, 앞 탭 현황판)은 여전히 `모름` — 뒤 탭 읽기(탭 바꾸기)는 안 함.
  - 시험: `test_paused_close_remembers_state_and_resumes_interrupted` 에 닫기 직전 읽기·모름·로그 줄.
  - 시행착오(또): Bash heredoc 파이썬에 `\u…` 가 든 경로를 넣었다가 유니코드 이스케이프 오류 — 역슬래시가 든 글은 Edit 도구로(ISSUE-048 과 같은 함정).
- **관련 파일**: `chrome_profiles.py`(KIND_ORDER·work_kind·dashboard_card kind·window_close_record how·닫기 로그), `dashboard.py`(kinds 칸·CSS·CLI state).

### ISSUE-049: 대화 이름 기준 관리 — 카드마다 프로젝트 대화 목록 위 3개 + [가기]·✎ (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·읽기 확인 완료(매니저 다시 켜야 적용))
- **요청(말 그대로)**: "대화명을 기준으로 관리하는 것도 좋을 것 같다. 대화이름을 다 고칠수 있게 되었으니. 프로젝트 내의 대화목록을 세개정도만 띄워두고 보여주고 관리하면 좋을 듯" (ISSUE-046 남은 일 ② 프로젝트 안 여러 대화 목록 관리).
- **본 것(12-03 실화면 UIA)**: 새 claude.ai 사이드바는 프로젝트가 목록 항목이고 그 안에 그 프로젝트 대화가 펼쳐짐 — `ListItem(프로젝트) > List > ListItem(대화) > Hyperlink`. 대화 화면 머리글(`페이지 도구` 툴바)에 지금 프로젝트 링크가 있음. 사이드바 대화 이름 끝에 `읽지 않은 응답` 이 붙는 것이 있음. 사이드바 전체(`include_navigation`)를 읽으면 다른 프로젝트·프로젝트 밖 대화·아티팩트(`?artifact…&frame_from=row`)가 섞임(169 창에서 엉뚱한 대화가 위에 옴) → 지금 프로젝트 항목 안만 읽게 바꿈. 창당 0.1~0.3초, 읽기만.
- **해결**:
  - `recent_chats(hwnd)`: 프로젝트 페이지면 가운데 대화 목록, 대화 화면이면 `project_sidebar_chats` — 머리글 프로젝트 링크의 uuid → 사이드바에서 같은 프로젝트 링크의 ListItem → 그 안의 대화 링크. `recent_chat_list` 가 주소 정리(`?from=row` 떼기)·중복 빼기·`읽지 않은 응답` → ●. 20초 읽기(TextScanner)에 붙임.
  - 매니저 `note_recent_chats`: 프로필별 위 5개를 메모리에 기억(창을 닫아도 매니저를 끄기 전까지 카드에 남음, 못 읽은 차례엔 전 목록 유지). 대화 **이름**에 맡김표 항목이 있으면 열어 보지 않은 대화도 `chat_items` 에 `how=목록 제목` 으로 묶음(직접 읽은 기록이 있으면 그쪽 우선) → 대화 이름 기준 관리.
  - 현황판 카드: 위 3개(`▶` 지금 대화, `●` 읽지 않은 답), 다른 대화에 **[가기]**(그 창을 그 대화로 — 손 안 쓸 때, 주소창 붙여넣기, 클립보드 되돌림)·**✎**(그 대화로 가서 이름 바꿈, 창은 그 대화에 남음). 지금 대화의 ✎·🪄 는 위 💬 줄 그대로. 서버는 `goto`·`rename` 의 주소를 `https://claude.ai/chat/<uuid>` 만 받음. `dashboard.py state` 에 카드마다 목록 줄(주소 포함), `goto <key> <hwnd> <주소>`, `rename <key> <hwnd> [주소] <제목>`.
- **한계**: 사이드바에서 그 프로젝트가 **접혀 있으면** 대화 화면에선 못 읽음(펼치지 않음) — 12-03 162·169 창. 그 창 사이드바에서 프로젝트를 한 번 펼치거나 프로젝트 페이지를 한 번 열면 그 뒤엔 기억된 목록이 남음. 사이드바엔 화면에 그려진 몇 개만 나옴(전체 목록 아님).
- **시험**: `test_board_cards.py`(목록 정리·읽지 않음·5개, 목록 제목으로 맡김표 묶기·직접 읽은 기록 우선), `test_dashboard.py`(goto 는 claude.ai 대화 주소만, rename 주소 검사), 페이지 `node --check`. 실제 창 6개에서 읽기만 확인(167·2131·소연·Edge 내 Chrome 은 프로젝트 대화 3~4개, 162·169 는 접혀 있어 빈 목록). [가기]·목록 ✎ 실제 누르기는 교사 확인(매니저 다시 켜야 적용).
- **12-03 15:50 교사 "대화목록이 그거 맞나? 아닌 것 같은데 … 왼쪽 사이드바의 서로 다른 대화들 중 위의 3개를 말했는데"(사이드바 '깃랩 관리' 프로젝트 아래 4개 스크린숏)**: 다시 읽어 보니 163 창은 스크린숏의 4개 그대로(`에이전트 프롬프트 실행`·`3D 공작소 신청자 관리 기능`·`작업 시작 절차 확인`·`GitLab 홈페이지 레포지토리 연결 확인`) — 만든 것이 교사가 말한 그 목록이 맞음. 어긋나 보인 까닭: ① 매니저를 아직 다시 켜지 않아 현황판엔 목록이 없었음(`dashboard.py state` 에 목록 줄 없음), ② 앞선 보고의 카드 예시를 실제로 읽은 것이 아니라 **여러 창 대화를 섞어 지어 냄**(164 실제는 `1 도덕 6단원 수행평가`·`웹제작 스킬 제안`) — 교훈: 보고 예시는 실제로 읽은 값으로. 덤으로 찾은 것: 답하는 중인 대화는 사이드바 제목 끝에 `실행 중` 이 붙음 → `읽지 않은 응답` 처럼 떼고 `running` → 카드에 `⏳`.
- **관련 파일**: `chrome_profiles.py`(recent_chat_list·recent_chats·project_sidebar_chats·TextScanner·note_recent_chats·dashboard_card recents·goto_chat_from_dashboard·open_chat_in_tab·rename_chat_from_dashboard(url)), `dashboard.py`(goto·주소 검사·카드 목록·CLI).

### ISSUE-048: 맡김표 ❗ 줄에서 바로 [맡기기] — 빈 창 → 새 대화 → 첫 메시지 → 대화 이름 (2026-12-03, ISSUE-046 남은 일 ①, 교사 선택)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·첫 실사용 확인(매니저 다시 켜야 적용))
- **요청**: ISSUE-046 남은 일 중 교사가 첫째로 고름("맡김표 [맡기기] 단추"). 아무도 안 맡은 항목을 보고 → 어느 창이 비었는지 찾고 → 새 대화 → 첫 메시지 → 나중에 ✎ 로 이름 바꾸기를 손으로 하던 것을 한 번에.
- **해결**:
  - 현황판 맡김표 `❗` 줄과 '내가 할 일' `❗` 줄에 **[맡기기]**(`assign` 액션: 그룹·항목만 보냄) → 매니저 창이 앞으로 와서 `AssignDialog`: 맡길 창(`item_links.assign_candidates` — 빈 창·일 하나 끝난 창 > 끝나고 기다리는 창 > 이미 다른 항목을 맡은 창 > 질문으로 끝난 창, 답하는 중·보낸 뒤 대기·⏸ 는 뺌), 대화 이름(틀 `{항목} {별칭}`), 첫 메시지(틀 — "이 대화는 `{항목}` 하나만… 이미 누가 맡았으면 알려 주세요… 다른 일을 제안하지 말고"), **바로 보내기** 체크(기본 끔 = 입력칸에 넣어 두기만, 그 창을 앞에 둠 → 교사가 zip 첨부 후 보냄). 틀 자리: `{항목}` `{별칭}` `{별칭들}` `{별칭괄호}`. '틀로 저장' 을 켜면 고친 글을 그 항목·별칭 자리로 되돌려 그룹 틀(공유 설정 `group_assign`)에, 바로 보내기 선택도 그룹마다 기억.
  - 실행 `run_assign`: `reach_project`(그룹 `시작 프롬프트`의 프로젝트 이름, 없으면 프로젝트 목록 맨 위) → `find_input` → `type_and_send(send=…)`(넣어 두기는 Enter 만 안 누름). 결과는 알림·현황판 결과 줄·`automation.log`.
  - 뒤따라 보기 `check_pending_assign`(20초 읽기마다): 그 창에 대화 주소가 생기면 그 대화를 `chat_items` 에 `how=맡기기` 로 그 항목에 묶고(글에서 못 찾아도 유지), **첫 답이 끝난 뒤(또는 90초 뒤)** 손 안 쓸 때 `rename_chat_from_dashboard` 로 이름 바꿈 — claude.ai 가 첫 답 뒤 제목을 스스로 짓기 때문에 먼저 바꾸면 덮일 수 있어서. 이름이 다르면 3번까지 다시, 바뀐 이름이 3분 그대로면 끝. 기다림: 넣어 두기 1시간·보냄 15분 안에 대화가 안 생기면 그만, 창이 다른 대화로 가면 그만.
  - 맡기는 중(주소 생기기 전)엔 맡김표 그 줄에 `⏳ 💬 창 '대화 이름' 첨부·보내기 기다림`, ❗ 는 사라짐. 같은 항목을 또 맡기려 하면 한 번 묻는다.
  - Claude Code 용 `python dashboard.py assign <그룹> <항목>` — 확인 창만 띄움(창 고르기·보내기는 사람이).
- **12-03 13시 교사 "현황판 맡김표? 없는데"**: 맡김표는 그룹에 항목이 있어야만 나오는데 공유 설정에 아무 그룹도 항목이 없었음(ISSUE-046 때 기능만 만들고 항목은 안 넣음). → 홈페이지 그룹에 수행평가 7개(`00_현황.md` 의 새로 만들기 시험 id + 과목 단원 별칭)와 저장소 `HomePage` 를 공유 설정에 넣음(바꾸기 전 `config.json.before-checklist.json`). 항목이 없는 그룹엔 현황판에 "맡김표 없음 — 그룹 오른쪽 클릭 → '맡김표 항목…'" 안내 줄. 넣은 직후 결과: ❗ math-3-2-5-perf(수학 무게) 하나, ⚠ mor-3-2-6-perf(T53·T58 둘 다 164).
- **첫 실사용(12-03 13:16)**: 교사가 수학 무게(math-3-2-5-perf)를 168 에 넣어 두기로 맡기고 직접 보냄 → 13:16:34 이름 바꿈, 13:17:01 한 번 더(claude.ai 가 첫 답 뒤 제목을 다시 지어 덮은 것을 다시 맞춤 — 예상한 대로).
- **다른 그룹도 현황판(12-03 교사: "이렇게 다른 프로젝트도 현황판을 만들어볼까?" → "저장소 연결만, 항목은 그때그때")**: 깃허브 → `my-skills`, 옵시디언 → `%USERPROFILE%\Documents\obsidian-vault` 를 공유 설정 `group_repos` 에. 투자는 작업판이 구글 문서(`TASKS_작업판.gdoc`)라 저장소로 못 읽어 연결 안 함(맡김표 항목을 넣으면 대화만으로는 됨). 작업표 읽기(`task_board.py`)를 다른 표에도 맞춤: 머리줄(`| 번호 | … | 상태 | 작업자 |`)로 상태·작업자 칸 자리를 찾음(옵시디언은 상태 뒤에 작업자 칸 — 예전엔 마지막 칸을 상태로 읽어 작업자 이름을 상태로 봤을 것), my-skills `등급·상태` 칸의 `P · ` 떼기, `병합` = 끝, 옵시디언 표 위치 `reports/작업관리/TASKS.md`·일지 `reports/작업관리/worklog/`, `진행 (1차: …)` 처럼 괄호 안이 이름이 아니면 주인으로 안 침(영문으로 시작하는 이름만).
- **구글 문서 작업표(12-03 교사: "구글 문서도 읽고 싶은데 방법 없을까?" / ".env에 구글 드라이브 문서 접근할 수 있는 api가 있지 싶은데")**: 드라이브 데스크톱의 `.gdoc` 파일은 문서 ID 만 든 바로가기라 직접 열면 OSError(내용 없음). 중앙 .env 의 서비스 계정(`GOOGLE_SERVICE_ACCOUNT_FILE`)으로 Drive API `files/<ID>/export?mimeType=text/markdown` 을 부르면 표가 마크다운으로 나옴 — 처음엔 404(문서가 그 계정에 공유 안 됨) → 교사 승인 받아 투자 `TASKS_작업판` 을 서비스 계정에 **뷰어**로 공유(드라이브 커넥터) → 읽힘(일 39개, 진행·보고됨 주인 170·172·1714·1427·은정). 그룹 저장소 칸에 문서 주소(또는 `gdoc:<ID>`)를 적으면 `read_gdoc_board`(읽은 글은 메모리에만), 투자 그룹에 연결함. 커밋·일지가 없으니 주인은 상태 칸 `진행(이름)`·`작업자` 칸으로만. 같이 고친 것: 번호 `U1203-1` 꼴도 인식, 마크다운 이스케이프(`\_`·`\[`) 풀기, 머리줄에 `상태` 칸이 없는 표(투자 '잠긴 일', my-skills 상시 일 S1~S8)는 할 일에서 뺌. 투자 작업판의 T2("Claude Code에서 구글 문서(.gdoc)를 읽는 방법")도 이 방법이 답 — 반영은 투자 쪽 작업자가.
- **시행착오**: Bash 의 python heredoc 으로 고칠 때 역슬래시가 반으로 줄어 정규식·`
` 이 깨짐(문자열 안에 실제 줄바꿈이 들어가 문법 오류) → 역슬래시가 든 줄은 Edit 도구나 `chr(92)` 로 고치고 py_compile 로 확인.
- **안 한 것·한계**: 대화 이름 바꾸기 확인은 창 제목으로만(사이드바 이름은 안 봄). '맡기는 중' 기억은 메모리에만(매니저를 다시 켜면 잊음 — 대화가 이미 시작됐으면 첫 메시지의 항목 글자로 맡김표에 잡힘). 실제 claude.ai 화면에서 넣어 두기·보내기·자동 이름 바꾸기는 아직 안 해 봄(교사 확인, 매니저 다시 켜야 적용).
- **시험**: `test_item_links.py`(틀 채우기·창 고르기 순서), `test_board_cards.py`(⏳ 표시·❗ 의 맡기기 정보, 주소 생기면 묶고 이름 바꾸기, 답하는 중엔 기다림·3번 넘으면 그만, 맡기기로 묶은 대화 유지), `test_dashboard.py`(assign 액션은 그룹·항목이 있어야), 페이지 스크립트 `node --check`. 전체 146 통과, 실패 5개는 이전부터(ISSUE-046 참고).
- **관련 파일**: `chrome_profiles.py`(AssignDialog·assign_windows·assign_item·run_assign·check_pending_assign·save_chat_items, type_and_send 의 send), `item_links.py`(fill·assign_candidates·ASSIGN_NAME/MESSAGE), `dashboard.py`(assign 액션·[맡기기] 단추·CLI).

### ISSUE-045: 일괄 열기 + 프로젝트 최근 대화 들어가기를 한 번에 (2026-12-03, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 화면 확인))
- **요청**: "일괄 열고 클로드 프로젝트 중 가장 최근 대화(왼쪽 사이드바 프로젝트의 맨 위) 열기가 한 번에 되는 기능".
- **있던 것의 한계**: '저장 프로젝트 최근 대화로 열기 + 탭 정리'(ISSUE-026 무렵)는 저장 프로젝트 ID 가 있는 프로필만, 늘 새 창, 다른 탭 닫기까지 함.
- **해결**: **열고 최근 대화로** — `열기 ▾`, 프로필 우클릭, 여러 개 고른 우클릭, 그룹 우클릭(`이 그룹 열고 최근 대화로`). 확인 한 번 → claude.ai 창이 이미 열린 프로필은 그 창, 없으면 새 창(저장 프로젝트 있으면 그 프로젝트, 없으면 `claude.ai/projects`) → 창이 준비되면(6초 뒤부터 2초마다, 최대 30초) `enter_project_chat("top", close_other_tabs=False, project_name="")` 로 모두 대화 목록 맨 위로. 프로젝트 페이지가 아니면 `reach_project` 가 저장 프로젝트 → 프로젝트 목록 맨 위(최근에 쓴 프로젝트)로 들어감. 탭은 닫지 않음. 기존 시작 모드와 마무리 함수(`finish_project_start_mode`)를 같이 씀(`project_start_opts`).
- **한계**: '최근 대화'는 프로젝트 대화 목록의 맨 위 = 그 프로젝트에서 가장 최근. 프로젝트 밖 대화(사이드바 '최근 항목'에만 있는 것)는 대상이 아님.
- **확인**: `test_open_and_enter_recent_uses_open_windows_and_launches_rest`(열린 창 재사용·새 창 주소·마무리 호출 인자). 실제 화면 확인은 교사.

### ISSUE-043: 로그인 이메일이 맞지 않는 Edge 프로필의 계정(이메일)을 바꿀 수 없음 (2026-12-03, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(매니저·다른 PC 다시 켜기 뒤 적용))
- **증상**: Edge 프로필 중 브라우저에 로그인된 이메일이 실제 쓰는 계정(Claude 등)과 다른 것이 있어 이메일을 바꾸려 했으나 메뉴가 없었다.
- **원인**: ISSUE-033 의 '계정 연결'은 로그인 안 한 프로필(sid == 폴더 키)에만 메뉴가 뜨고, `apply_links` 도 그런 프로필에만 연결을 붙였다. 로그인 이메일이 있으면 `Local State` 의 이메일이 그대로 sid 가 됐다.
- **1차(잘못 이해)**: 이 PC `profile_links.json` 에 적게 했더니 교사: "로컬마다 새로 설정하면 혼선. 이메일(Claude 계정) 기준 하나로 맞춰야" → 공유 설정으로 바꿈.
- **해결**: 계정 기준은 **Claude 계정 이메일 하나**. 로그인된 프로필 우클릭 → **Claude 계정(이메일) 바꾸기…** 는 OneDrive 공유 `config.json` 의 `account_links` `{브라우저 로그인 sid: Claude 이메일}` 에 적는다. 로그인 이메일은 어느 PC 에서나 같으므로 폴더 이름이 달라도 모든 PC 가 같은 계정으로 맞춰지고, 켜 둔 다른 PC 도 5초 안에 받아들인다(`adopt_config` 에서 다시 적용). 원래 로그인 sid 는 `own_sid` 에 남아 해제(또는 빈칸)하면 돌아간다. 트리 이름의 이메일 자리에 `🔗 Claude 이메일`, 툴팁에 로그인 이메일. 이 PC 다른 프로필이 이미 쓰는 계정이면 막는다.
- **'이 PC에 없음' 회색 행(같은 날 교사 보고)**: 다른 PC 계정 행은 우클릭해도 그룹 메뉴만 떠 이메일을 못 바꿨다. → 회색 행 우클릭 = **Claude 계정(이메일) 정하기…** / **공유 설정에서 이 항목 지우기…**. 로그인 이메일 행(`edge:acct:…`)은 공유 `account_links` 에 적고(이미 바꾼 행이면 원래 로그인 sid 를 찾아 고침) 공유본의 그 sid 를 새 sid 로 바꾼다(`rename_foreign_sid` — 그룹·시작 주소·작업·쿼터·태그 등). 폴더 이름만 남은 행(`계정 확인 필요`)은 연결 표 없이 sid 만 바꾼다. 새 sid 가 이 PC 프로필 계정이면 회색 행은 없어지고 이 PC 프로필 설정이 우선(예: 옛 `edge:애플` 행 → 이 PC 네이버 프로필로 합치기).
- **PC 마다 다른 Edge(MS) 계정 → 같은 Claude 계정**(교사 질문): `account_links` 는 Edge 로그인 계정마다 한 줄이라 여러 줄이 같은 Claude 이메일을 가리켜도 된다(N:1). 이 PC 프로필은 우클릭으로, 저 PC 의 Edge 는 회색 행 우클릭으로(또는 저 PC 에서 자기 프로필 우클릭으로) 같은 Claude 이메일을 적으면 두 PC 모두 그 계정 하나로 합쳐짐(`test_two_pcs_different_edge_logins_same_claude_account`). 어느 회색 행이 저 PC 의 그 Edge 인지는 행에 보이는 로그인 이메일로 구분. 백로그: claude.ai 화면에서 로그인한 Claude 이메일을 읽어 자동 연결.
- **로그인 안 한 프로필**은 PC 마다 폴더가 달라 공유할 기준이 없어 예전처럼 이 PC `profile_links.json` 에만(ISSUE-033). 모든 PC 에서 맞추려면 브라우저에 로그인하는 것을 권함.
- **확인**: `test_apply_links_shared_account_links_for_signed_in`, `test_change_claude_email_of_signed_in_profile_is_shared`(다른 폴더 이름 PC 에서 같은 계정·그룹), `test_other_pc_account_link_is_adopted` 통과. UI 시험 쿼터 2개 실패는 변경 전에도 같음. 실제 앱 확인은 교사(매니저 다시 켜야 적용, 다른 PC 도 pull 후 다시 켜야 함).
- **관련 파일**: `config_merge.py`(`apply_links`), `chrome_profiles.py`(`linked_account`, `ask_profile_link`, `relink_profile`, `adopt_config`, `profile_display_name`, 우클릭 메뉴)

### ISSUE-042: 다른 탭이 보이는 창도 — 손 안 대면(3초) 탭 바꿔 실행하고 되돌리기 + 이름 바꾸기 안전장치 (2026-12-02, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·실제 창 확인 완료)
- **증상**: 168 창에 현황판을 띄워 두어 그 창의 보이는 탭이 현황판 → 대화 이름 바꾸기·최근 대화로 들어가기가 '대화(/chat/) 창이 아님'으로 못 함. 교사: "다른 탭 열었을 때 내가 조작 없다면(3초 이상) 탭 바꿔서 실행하고 다시 돌려놓는 것도 기능으로".
- **해결**: `run_in_claude_tab(hwnd, fn, need)` — 보이는 탭이 need 주소(`claude.ai/chat/`, 들어가기는 `claude.ai`)가 아니면 그 창의 Claude 탭을 차례로 골라 맞는 탭에서 fn() → **원래 탭으로 되돌리고 쓰던 창을 다시 앞으로**(keep_foreground). 매니저 `when_idle()` 이 키보드·마우스를 `TYPING_IDLE`(3초) 안 쓸 때까지 1초마다 보고(최대 1분, 화면 안 멈춤) 실행 — 현황판 ✎·[최근 대화로]·`dashboard.py rename/enter` 에 적용. 결과 줄에 '3초 안 쓰면 시작' → 결과.
- **사고 날 뻔한 것(실제 화면 시험)**: 168 은 단추 낱말이 `<제목>, **채팅** 이름 바꾸기`(167 은 `세션`)라 못 찾고, 대신 `…에 대한 더 많은 옵션` 첫 것 = **프로젝트 '홈페이지' 메뉴(고정 해제·세부사항 수정·보관·삭제)**를 열어 둔 채 실패함(아무것도 누르지 않음, Esc 로 닫음). → `RENAME_BTN_RE` 로 `<제목>, … 이름 바꾸기` 모두 인식, 옵션 단추는 **지금 제목(이름 바꾸기 단추나 창 제목)과 맞을 때만**, 제목을 모르면 정확히 '옵션 더보기' 류만. 메뉴를 연 뒤 실패하면 Esc. 입력칸도 지금 제목이 든 칸에만(ISSUE-041).
- **확인**: `test_run_in_claude_tab_switches_and_restores`, `test_pick_rename_buttons_new_claude_labels`(채팅/세션, 프로젝트 메뉴 안 고름). 실제: 167·168 이름 바꾸기 성공, 168 은 현황판 탭 → 대화 탭 → 이름 바꿈 → 현황판 탭으로 복귀 확인.

### ISSUE-041: 자동화·일괄 입력 메뉴가 헷갈림 + 현황판 단추 결과가 안 보임 + 최근 대화로 들어가기 (2026-12-02, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·실제 확인 완료)
- **증상**: ① 교사 "자동화와 일괄 입력 메뉴가 헷갈린다" — '자동화 ▾' 에도 ① 새 채팅·② 계속·③ 추천대로·✨ 가 그대로 겹쳐 있었고 설정·지침·현황판이 한 줄로 섞여 있었음. ② Claude Code 가 `dashboard.py rename` 으로 대화 이름을 보냈으나(ok) 제목이 그대로 — 결과가 트레이 알림으로만 나가 확인할 길이 없었음. ③ 교사 "작업 프로젝트의 최신 대화로 들어가서 읽어 오면 좋겠다" — 일시 중지·새 창은 대화가 아니라 읽을 게 없음.
- **해결**: ① 툴바 '일괄 입력 ▾' → **💬 보내기 ▾**(글을 보내는 일만), '자동화 ▾' → **🛠 도구 ▾**(글을 안 보내는 일, 하위 메뉴 📊·↪·✎·📄·👷·⚙). 겹친 진행 항목은 💬 에만. ② 매니저 `dashboard_note()` 가 현황판 단추(rename·enter) 처리 결과를 메모리에 20개까지 남겨 state `log` 로 보냄 → 현황판 '내가 할 일' 아래 회색 줄, `dashboard.py state` 의 '처리:' 줄, `rename`/`enter` 명령은 결과를 20초까지 기다려 출력. ③ 현황판 액션 `enter`(카드 **[최근 대화로]**, `dashboard.py enter <key> <hwnd>`) → 그 창 하나만 `enter_project_chat("top", project_name="")`(다른 탭은 안 닫음). 들어가면 20초 읽기가 대화를 읽어 카드·`chat` 에 나온다.
- **원칙**: 사람이(또는 사람이 시킨 Claude Code 가) 누른 단추일 때만 창을 앞으로 가져옴 — 무인 자동 이동은 하지 않음(창 전환 원칙). 메시지 보내기는 여전히 매니저 창 확인.
- **확인**: `test_enter_action_is_queued`, 페이지 스크립트 `node --check`. 
- **이름 바꾸기 실패 원인(결과 줄로 바로 확인됨)**: `옵션(...) 단추를 찾지 못함` — 2026-12 claude.ai 가 단추 이름을 바꿈: 머리글에 **`<제목>, 세션 이름 바꾸기`** 단추가 생기고 옵션은 **`<제목>에 대한 더 많은 옵션`**(사이드바에도 같은 이름). `pick_rename_buttons()` 로 머리글 이름 바꾸기 단추(없으면 지금 제목과 맞는 마지막 옵션 단추)를 고르고, **지금 제목이 든 입력칸에만** 붙여 넣은 뒤(못 찾으면 Esc 하고 실패 — 예전엔 첫 입력칸에 넣어 채팅 입력칸에 쓰고 Enter 로 보낼 위험이 있었음) 단추 이름으로 바뀐 것까지 확인. 같은 `rename_claude_chat` 정의가 파일에 두 번 있던 것도 하나로(`test_pick_rename_buttons_new_claude_labels`).

### ISSUE-040: 현황판을 같은 PC 의 Claude Code 도 쓰기 — 주소 파일 + 작은 명령 (2026-12-02, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(ISSUE-073 으로 자동 시작))
- **증상**: 교사가 "현황판도 클로드 코드로 만든 건데 포트를 읽으면 되지 않나" — Claude Code 가 맡긴 대화(예: 수행평가 HTML 제작) 진행을 보고 대화 제목을 붙이려 했으나, 열쇠(`?t=`)가 매니저 메모리에만 있어 `/api/state` 가 403.
- **해결**: `DashboardServer(port, info_path=INFO_PATH)` 가 켤 때 `{url, port, token, pid, started}` 를 `%LOCALAPPDATA%\my-skills\util-chrome-profiles\dashboard.json`(이 PC 로컬, OneDrive 아님 — 열쇠가 다른 PC 로 퍼지지 않게)에 적고, 끌 때 자기 열쇠일 때만 지움. `python dashboard.py state`(카드: 이름·작업자·대화 제목·상태·key·hwnd) / `state --json` / `chat <hwnd>` / `rename <key> <hwnd> <제목>`(현황판 ✎ 와 같은 대기열 → 매니저가 claude.ai 제목까지 바꿈).
- **원칙**: 같은 Windows 사용자 프로그램만 읽는 곳 — 그 정도 프로그램은 원래 매니저 창도 다룰 수 있어 새 위험은 작음. 메시지 보내기(추천 실행)는 여전히 매니저 창 확인을 거침. 대화 내용에 학생 정보가 있을 수 있으니 Claude Code 는 읽은 내용을 저장소·메모리에 옮기지 않는다.
- **적용**: 매니저를 **다시 켠 뒤** `현황판 열기` 를 한 번 눌러야 파일이 생긴다(현황판 서버는 처음 열 때 켜짐).
- **확인**: `test_info_file_written_on_start_and_removed_on_stop`, `test_stop_keeps_info_file_of_another_manager`.

### ISSUE-039: 일시 중지 일괄 닫기 때 '답 받음/중단됨' 기억 → 풀리면 중단된 것만 바로 이어서 (2026-12-02, 교사 아이디어)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 화면 확인))
- **해결**: `⏸ 일시 중지된 창만 닫기` 직전에 창마다 `close_state`(답하는 중이었거나 내가 보낸 뒤 답이 없으면 **중단됨**, 질문으로 끝나면 **질문**, 아니면 **답 받음**, 못 읽었으면 **모름**)를 읽어 확인 창 이름 옆에 보여 주고, 닫으면 공유 설정 `closed_states[sid]`(상태·대화 주소·제목·마지막 답 120자·시각)에 적음(한 계정 창이 여럿이면 '중단됨' 우선). 풀린 뒤 `열기 ▾ → 대기 없는 계정 일괄 열기` 확인 창에 상태가 보이고(중단됨 먼저) **열고 중단된 N개는 이어서** / **열기만** 고름. 이어서를 고르면 닫을 때 대화 주소로 열고 `pending_continue` 에 3분 기한으로 적어 두었다가, 다시 뜬 창을 20초 읽기가 읽으면 `run_group_mode("continue", [창], quiet=True)`(그 대화에서 '계속'·'다시 시도' 단추, 없으면 그룹 '이어서 할 말' 또는 '다음')를 한 번 보내고 결과 알림. 기한이 지나면 알리고 치움. 현황판: 닫힌 카드에 '⏹ 닫을 때 …', 중단됨이고 일시 중지가 풀렸으면 [열고 이어서] 단추·내가 할 일 줄.
- **원칙**: 사람이 '열고 이어서'를 고른 계정에만 한 번 보냄(무인 반복 아님, ISSUE-013).
- **확인**: `test_close_state_classification`, `test_paused_close_remembers_state_and_resumes_interrupted`, 기존 열기 시험은 단추 이름('열기만')에 맞춤. 실제 화면 확인 필요.

### ISSUE-038: 현황판 카드를 누르면 최근 대화 전체 펼치기 (2026-12-01, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 화면 확인))
- **해결**: 열린 창 카드를 누르면 카드 안에 대화 칸이 펼쳐져 읽어 둔 최근 메시지 전체(나/Claude, 줄바꿈 그대로)를 보여 줌, 다시 누르면 접힘. 매니저는 2초마다 `dashboard_chats()`(20초 읽기로 이미 읽은 `replies`, 메모리에만)를 `DashboardServer.set_chats` 로 넘기고, 페이지는 펼친 카드만 `/api/chat?hwnd=` 로 받아 감(모든 카드 전문을 3초마다 보내지 않게). 3초마다 다시 그려도 펼침·읽던 위치 유지, 처음 펼치면 맨 아래(가장 최근), 맨 아래를 보고 있으면 새 답이 와도 따라감.
- **한계**: 매니저가 읽는 건 claude.ai 화면 아래쪽 메시지 몇 개라 대화 처음부터는 아님. 아주 긴 답이 다 읽히는지는 실제 화면 확인 필요.
- **확인**: `test_chat_endpoint_returns_one_window_conversation`, `test_dashboard_state_cards_todo_and_actions`(dashboard_chats), 페이지 스크립트 `node --check`.

### ISSUE-037: 대화를 읽고 요약한 제목 제안 — Google AI Studio 무료 키(Gemini flash) (2026-12-01, 교사 선택)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험·실제 호출 1회 확인 완료)
- **결정**: NotebookLM(공식 API 없음)·Gemini CLI(느림) 대신 Gemini REST API 를 표준 라이브러리로 직접 호출(`chat_summary.py`). 키·모델 순서는 util-notebooklm 과 같게(`UTIL_CHROME_PROFILES__GEMINI_API_KEY` → `GEMINI_API_KEY` → `GEMINI_API_KEY_FROM_VAULT_NOTE`, flash 계열, 404·429·5xx 면 다음 모델).
- **개인정보**: 무료 등급은 보낸 글을 구글이 서비스 개선에 쓸 수 있음 → 그룹 우클릭 `대화 요약 제목 허용 (Gemini로 보냄)` 을 켠 그룹만(기본 꺼짐, 켤 때 경고 확인, 공유 설정 `summary_groups`, 그룹 이름 바꾸면 따라감). 보내기 전 이메일·전화번호·주민번호 꼴 가림, 최근 메시지 6개·2000자까지만. 받은 제목은 제안만 — 사람이 확인하고 바꿈.
- **쓰는 곳**: 이름 바꾸기 입력 칸의 미리 채움(`suggest_chat_title`, 허용 안 됐거나 실패하면 지금 이름), 현황판 카드 🪄 → 뒤 스레드에서 받아 '🪄 제안: …' [적용]/[버리기](`request_title_suggestion`, `title_suggestions` 메모리에만).
- **확인**: `test_chat_summary.py`(가리기·줄이기·모델 넘기기·까닭), `test_summary_title_only_for_allowed_groups`. 개인정보 없는 가짜 대화로 실제 호출 1회 성공(2026-12-01, 첫 모델).
- **한계**: 매니저가 읽는 글은 화면 아래 최근 메시지 몇 개라 '최근 흐름' 기준 제목.

### ISSUE-036: 현황판 카드에 대화 제목 + 거기서 고치면 claude.ai 에도 (2026-12-01, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 화면 확인))
- **해결**: 카드에 '💬 대화 제목'(대화 창일 때만) + ✎ 단추. 대화 창인지는 20초 읽기(TextScanner)가 읽은 주소를 창 상태 `chat_url` 에 남겨 판단(현황판 갱신 때 주소창을 다시 읽지 않음), 제목은 창 제목에서(`chat_title_from_window`). ✎ → 새 이름 입력 → 서버 대기열 `rename`(빈칸 정리·120자까지) → 매니저가 `rename_chat_from_dashboard` = `rename_claude_chat`(그 창이 앞으로 나옴) + 계정별 대화 목록 이름 맞춤 + 결과 알림.
- **확인**: `test_rename_action_carries_cleaned_title`, `test_dashboard_state_cards_todo_and_actions`. 실제 화면 확인 필요.

### ISSUE-035: 지금 대화 이름을 내가 정한 이름으로 바꾸기 (2026-12-01, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(요약은 037·중복 정리는 041))
- **요청**: 대화 중인 채팅창 이름을 내가 지정한 것으로 바꾸기. 나중에는 대화를 읽고 요약한 내용 등으로.
- **해결**: 미리보기 우클릭 `지금 대화 이름 바꾸기…`(여러 창이면 `대화 이름 하나씩 바꾸기…`), 자동화 ▾ `지금 대화 이름 바꾸기(직접 적기)…`. claude.ai 대화(/chat/) 창마다 지금 이름을 미리 채운 입력 칸을 띄우고(취소 = 그 창 건너뜀), 기존 `rename_claude_chat`(옵션 … → 이름 바꾸기)으로 바꾼다. 계정별 대화 목록에 같은 대화가 있으면 그 이름도 맞춘다(`rename_saved_chat`). 창 제목에서 대화 이름 떼기는 `chat_title_from_window` 하나로.
- **남은 것**: 요약으로 이름 붙이기 — 입력 칸에 미리 넣는 말은 `Manager.suggest_chat_title(hwnd)` 한 곳에서 정한다. 대화 본문은 `read_messages(hwnd)`/`self.replies[hwnd]["chat"]` 로 읽을 수 있으니, 요약 방법(규칙 기반·다른 AI 호출 등)을 정하면 여기만 바꾸면 된다. `rename_claude_chat` 이 831줄·1267줄 두 번 정의돼 있음(뒤의 것이 쓰임) — 정리 필요.
- **확인**: `test_rename_current_chat_to_my_title`. 실제 claude.ai 화면 확인 필요(이름 바꾸기 메뉴 이름이 바뀌면 `RENAME_MENU_NAMES`).
- **관련 파일**: `chrome_profiles.py` (`rename_current_chats`, `suggest_chat_title`, `rename_saved_chat`, `chat_title_from_window`)

### ISSUE-034: 대화 이름으로 들어가기·대화 이름 읽기 + 알림 모아 띄우기 (2026-12-01, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(실제 Chrome 확인))
- **요청**: 지정한 채팅 대화 이름으로 바로 들어가거나 대화 이름을 읽어 오면 좋겠다. 알림이 한꺼번에 많이 뜰 때는 한 번만 모아서.
- **대화**: 트리 우클릭 → **대화로 들어가기**(계정별 대화 목록에 저장된 대화 + '대화 이름으로 찾아 들어가기…'). 대화 목록 창에 '고른 대화 열기'(더블클릭). 주소 없이 이름만 적은 대화는 그 계정의 열린 claude.ai 창에서 이름으로 찾는다(똑같은 이름 우선, 없으면 이름이 들어 있는 것) — 왼쪽 최근 항목·프로젝트 대화 목록·지금 보는 대화(창 제목). 찾은 주소는 목록에 붙여 다음엔 바로 연다. 못 찾으면 그 계정으로 `claude.ai/recents` 를 열어 줄지 묻는다. 여는 방식은 기존과 같음(열린 창이 있으면 새 탭, 없으면 새 창). '열린 창에서 대화 가져오기'도 프로젝트 페이지뿐 아니라 최근 항목·지금 대화까지 읽는다(`collect_project_chat_links(include_navigation=True)`, `Manager.read_open_chats`).
- **알림**: 트레이 알림·마우스 옆 팝업·삐 소리·답변 미니 팝업을 모두 `notify`/`notify_reply` 로 보내 1.5초 모았다가 띄운다. 1개면 예전 그대로, 여러 개면 '🔔 알림 N개'(최대 8줄 + 외 N개) 한 번, 소리도 한 번, 답변은 '💬 답변 N개' 목록(누르면 가장 최근 답변 창).
- **확인**: `test_many_notices_are_shown_once`, `test_open_chat_by_name_uses_saved_or_open_window_chats`, 기존 답변 팝업 시험은 모아 띄우기에 맞춤. 실제 Chrome 에서 왼쪽 최근 항목이 접혀 있을 때 읽히는지는 확인 필요.
- **관련 파일**: `chrome_profiles.py` (`notify`, `flush_notices`, `read_open_chats`, `find_chat_url`, `open_chat_by_title`, `ask_open_chat`, `AccountChatListsDialog.open_item`)

### ISSUE-033: 다른 PC 가 그룹 배치를 통째로 덮어씀 + 로그인 안 한 프로필 계정 연결 (2026-12-01, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 구현·시험 완료(다른 PC pull·다시 켜기 뒤 적용))
- **증상**: 이 PC 의 그룹 나눔(깃허브 9·홈페이지 6·옵시디언 2·투자 5)이 다른 PC 의 것으로 바뀌어 대부분 미분류가 됨. 이 PC 의 `config.json.local.bak`(11/30)으로 그룹 소속만 손으로 되돌림(복구 직전 공유본은 OneDrive 폴더 `config.json.before-restore-20261201-173044.bak`).
- **원인**: 계정 키(이메일 sid)는 문제없었다. 매니저는 켤 때 읽은 설정을 메모리에 들고 있다가 `save()` 때 파일 전체를 덮어써서, 오래 켜 둔 PC 가 저장(끌 때 포함)하면 다른 PC 의 변경이 사라졌다(마지막에 저장한 쪽이 이김). 로그인 안 한 프로필(Edge `Profile 1`, `애플` 등)은 폴더 이름으로 저장돼 PC 가 바뀌면 맞지 않았다(ISSUE-008 남은 것).
- **해결**: ① `config_merge.py` — 저장 직전 파일을 다시 읽어 3-way 병합(마지막으로 읽은 파일 `cfg_base` · 이 PC 값 · 지금 파일). 이 PC 가 안 바꾼 값은 파일 쪽을 따르고, 그룹은 계정마다 비교. 이 PC 에 새로 보여 미분류에 들어간 계정은 다른 PC 가 정한 그룹을 따른다. 5초마다 파일 시각을 보고 다른 PC 변경을 화면에 들임(`sync_config_from_disk`·`adopt_config`·`rebuild_tree`). 열 너비는 PC 마다 다를 수 있어 사용자가 바꿨을 때만 저장(두 PC 가 번갈아 쓰지 않게). ② 로그인 안 한 프로필에 ❓ 아이콘, 우클릭 '계정 연결…' 로 아이디를 받아 `edge:acct:아이디` sid 로 저장 → 공유본에서 그 아이디가 있던 그룹으로 옮김. 연결은 이 PC `profile_links.json`(로컬). 옛 폴더 이름으로 적힌 태그·프로젝트 ID 등은 새 이름으로 옮기되, 공유본에 새 이름 값이 있으면 그쪽 우선.
- **확인**: `test_config_merge.py`(병합 규칙·연결), `test_chrome_profiles_ui.py` 의 오래 켠 PC 저장·다른 PC 변경 받아들이기·계정 연결/해제 시험 통과. 남은 실패 4개(쿼터 표시 2·`test_config_path` 1·엿보기 1)는 변경 전 커밋에서도 같은 실패.
- **남은 것**: 다른 PC 들이 최신 코드를 pull 하고 매니저를 다시 켜야 적용됨(옛 코드가 켜져 있으면 여전히 통째로 덮어씀). 두 PC 동시 사용 실제 확인. Claude 화면에서 로그인 이메일 자동 인식은 화면에서 안정적으로 읽히는지 시험 뒤(백로그).
- **관련 파일**: `config_merge.py`, `chrome_profiles.py` (`write_config`, `sync_config_from_disk`, `adopt_config`, `rebuild_tree`, `needs_link`, `relink_profile`)

### ISSUE-032: 계정별 코덱스 수치와 대화 목록 (2026-12-01, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 로컬 코드 반영, 앱 재실행 후 실제 확인 필요)
- **코덱스 수치**: 계정 우클릭 메뉴에서 0~100 수치를 입력한다. 코덱스 열은 `수치 · MM/DD HH시` 순서로 보이며, 갱신 날짜가 지나면 날짜만 지우고 수치는 유지한다. 기존 Alt+클릭 일시 중지 날짜와 날짜 직접 수정은 유지한다. 계정 설정은 SID 기준으로 OneDrive `config.json`에 저장한다.
- **대화 목록**: 프로필·메모 계정마다 목록 이름과 대화 항목을 여러 개 저장한다. 항목은 직접 적거나, 그 계정의 열린 Claude 프로젝트 페이지에서 보이는 대화 제목·주소를 가져올 수 있다. UIA 읽기는 창·탭을 전환하지 않고 제목과 링크만 읽는다.
- **교사 PC 확인**: 계정 우클릭 → 코덱스 수치 입력 후 0, 100 및 날짜 병기 표시 확인. 대화 목록에서 목록 2개 생성·수동 대화 추가, 프로젝트 페이지에서 가져오기 후 저장·재실행해 항목 유지 확인.
- **관련 파일**: `chrome_profiles.py`, `SKILL.md`

### ISSUE-031: 다른 PC에 있는 계정의 그룹 배치도 트리에 표시 (2026-12-01, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 로컬 코드 반영, 앱 다시 열어 확인 필요)
- **관찰**: OneDrive 공유 `config.json`에는 6개 그룹·32개 계정 연결이 남아 있었지만, 새 PC에 프로필이 없는 계정은 트리에서 숨겨져 그룹 설정이 빠진 것처럼 보였다. 확인 시 `깃허브`에 이메일 계정 2개와 Edge의 예전 폴더 키 2개, `투자`에 이메일 계정 1개가 현재 PC 프로필 목록에 없었다. 예전 Edge 폴더 키는 이 PC 정보만으로 계정을 알아낼 수 없다.
- **수정**: 다른 PC 계정은 그룹 아래 회색 읽기 전용 행으로 보인다. 저장된 이메일 계정 ID는 이메일을 표시하고, `edge:Profile N` 같은 폴더 키는 `계정 확인 필요`를 표시한다. 행을 그룹 프로필처럼 선택·실행·저장하지 않으며, 기존 foreign 설정 보존 경로를 그대로 쓴다.
- **기준 정리(교사 요청)**: 그룹·계정 배치는 OneDrive 공유 `config.json`을 기준으로 한다. 공유본이 이미 있으면 이 PC의 오래된 `Documents` 설정을 다시 합쳐 그룹 배치를 섞지 않는다. 공유 설정에 계정이 있어도 이 PC에 해당 브라우저 프로필이 없으면 그룹에는 보이되 창 작업 대상은 아니다.
- **확인 필요**: 앱을 다시 열어 `깃허브` 2개와 `투자` 1개 이메일 행, Edge 계정 확인 필요 행이 나타나는지 본다. 예전 폴더 키 계정의 실제 이름은 이전 PC의 `Local State`가 있어야 안전하게 복원할 수 있다.
- **관련 파일**: `chrome_profiles.py`, `config_path.py`, `SKILL.md`

### ISSUE-029: 메인 탭 정리가 선택한 프로필에만 적용됨 (2026-11-30, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 로컬 수정 완료, 실제 앱 확인 필요)
- **원인**: 메인 `탭 정리 ▾`도 공통 대상 선택 함수를 써서 트리에서 프로필을 고르면 그 프로필의 창만 처리했다.
- **수정**: 메인 메뉴는 트리 선택과 관계없이 모든 열린 프로필 창을 대상으로 한다. 미리보기 오른쪽 클릭은 고른 창만 대상으로 한다. 사용 중인 맨 앞 창과 `모든 탭 보존` 프로필은 두 경우 모두 건너뛴다.
- **관련 파일**: `chrome_profiles.py`, `SKILL.md`

### ISSUE-028: 앱 시작 때 Claude 프로필 창을 모아 보기 (2026-11-30, 교사 아이디어)
- **상태**: 🟢 해결됨(12-19 정리 — 로컬 코드 준비, 실제 창 확인 필요)
- **필요**: 앱을 켤 때 Claude를 쓰는 프로필 창들을 한눈에 훑어보고 싶다. 매번 프로필을 하나씩 찾고 열 필요가 없도록 한다.
- **구현**: 설정 `앱 시작 때 Claude 프로필 창 열기`(기본 끔)를 추가했다. 켜면 다음 실행부터 Claude 사용 기록이 있는 닫힌 프로필을 순서대로 연다. 이미 열린 창, 사용량 대기 중인 프로필, 스캔 제외 계정, Claude 사용 기록이 없는 계정은 건너뛴다. 마지막 대화 URL이 있으면 그 주소를, 없으면 Claude 프로젝트 목록을 연다. 기존 창·탭은 건드리지 않는다.
- **주의**: 새 창을 여는 과정에서 Chrome 창이 앞으로 올 수 있음을 설정 설명에 적었다. 실제 창이 열리는지와 실행 중 다른 창으로 초점이 이동하는 정도는 교사 PC에서 확인한다.
- **관련 파일**: `chrome_profiles.py`, `SKILL.md`, `test_chrome_profiles_ui.py`

### ISSUE-새: 그룹·갱신 시각·다시 쓸 시각이 다른 PC에 보이지 않음 (2026-11-30, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 코드·단위 시험 완료, 다른 PC OneDrive 반영 확인)
- **원인**: 그룹·작업 시간·코덱스/안티그래비티 갱신은 `config.json`, 다시 쓸 시각은 `pauses.json`에 따로 저장됐다. 전자는 공유 경로로 바뀌었지만 후자는 PC별 데이터 폴더에 남아 있었음.
- **해결**: 두 파일 모두 현재 Windows 계정의 OneDrive 환경 변수 아래 `95. 개인\my-skills-data\util-chrome-profiles`를 기본으로 사용. 사용자 폴더명은 고정하지 않는다. 각 PC의 로컬 원본을 그대로 보존하고, 해당 PC에서 한 번만 공유 파일에 없는 항목을 합친다. 같은 항목이 다르면 공유 값 우선. 중앙 `.env`의 `MY_SKILLS_DATA_DIR` 설정과 OneDrive 미설치 PC의 로컬 경로는 유지.
- **확인**: `test_config_path.py`에서 최초 복사, 다른 PC 로컬 전용 항목 병합, 같은 그룹의 프로필 합치기, 충돌 시 공유 값 유지, 로컬 원본 보존, 한 번 병합 후 삭제한 항목이 되살아나지 않음, 사용자 지정·대체 경로를 확인.
- **관련 파일**: `config_path.py`, `chrome_profiles.py`, `usage_pause.py`, `SKILL.md`, `test_config_path.py`

### ISSUE-026: Claude 답글 완료 감지 누락 원인 확인이 어려움 (2026-11-30, 교사 보고)
- **상태**: 🟢 해결됨(12-19 정리 — 백그라운드 읽기·자동 클릭 복구, 실제 창 확인 예정)
- **관찰**: 설정 상자를 켜도 비활성 Claude 탭의 답글이 늦게 반영되고 `계속`·`다시 시도` 자동 클릭이 동작하지 않았다.
- **원인·수정**: 이전 안전 수정이 감시 루프에서 비활성 Claude 탭 읽기와 자동 클릭을 항상 건너뛰도록 고정하고 설정 상자도 비활성화했다. 설정 상자를 다시 켜고 저장한 값을 읽는다. 20초 스캔은 맨 앞 Chrome 창의 UIA 선택·클릭을 건너뛰며, 옵션을 켠 경우에만 뒤쪽 창의 비활성 Claude 탭을 잠시 선택해 읽고 원래 탭으로 돌아온다. 자동 클릭도 옵션을 켰을 때 뒤쪽 Claude 창에서만 실행한다. `LockSetForegroundWindow`가 백그라운드에서 항상 유효하지 않으므로 창 앞으로 복구하려고 `activate()`하지 않는다. 사용자가 읽는 중 대상 창을 앞으로 가져오면 탭 복원·추가 클릭을 건너뛴다.
- **추가**: `diagnostic_log.py`와 20초 스캔에 안전한 구조화 로그를 연결했다. 스캔 설정, 페이지 유형, 읽은 글자 수·메시지 수, 스트리밍 여부, 백그라운드 읽기 건너뜀·예외 이유, 상태 전환을 기록하며 페이지 내용·제목·URL·계정 정보는 저장하지 않는다. `자동화 ▾ → 진단 로그 폴더 열기`, 순환 512KB×4 파일.
- **실험**: 뒤쪽 Chrome 창에 일반 탭과 Claude 탭을 열고 두 옵션을 켠다. 앞 창에서 1~2분 작업하며 창 포커스와 탭이 유지되는지, 답글 상태 및 `계속`·`다시 시도`가 갱신되는지 확인한다. `background_tab_read`, `auto_click_skipped`·`auto_click_error`, `reply_status_change` 로그를 본다. 로그 전문은 저장소에 올리지 않는다.
- **관련 파일**: `diagnostic_log.py`, `chrome_profiles.py`, `test_diagnostic_log.py`

### ISSUE-021: claude.ai 대화 제목을 현재 작업 이름(예: T19)으로 자동·일괄 바꾸기 (2026-11-29, 교사 아이디어)
- **상태**: 🟢 해결됨(12-19 정리 — 1차 구현·시험 완료(UIA 이름 확인은 041·042))
- **바꾼 것**:
  - `ProjectIdsDialog`에 '열린 창에서 불러오기' 버튼 추가(`collect_project_links`, `scan_projects_from_windows`).
  - `자동화 ▾` → '현재 작업 이름(T19 등)으로 대화 제목 바꾸기…' 추가.
- **시험**: `test_chrome_profiles_ui.py::test_scan_projects_and_rename_task_title` 포함 14 passed.

### ISSUE-013: 오케스트레이션 1단계 — 작업자 이름표·저장소 현황 (2026-11-29, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 1·2·3단계 완료, 실제 창 확인 남음)
- **2단계(2026-11-30)**: recommend_action(창) = 화면 상태 + 작업자 일지(DONE_WORDS·12시간) → continue/new/look/wait. 트리 작업자 칸 끝 화살표, 그룹은 개수. run_recommended = 계획 한 번 확인 → run_group_mode(quiet=True) 로 continue·new 묶음 실행(다른 세션이 만든 일괄 진행을 그대로 씀, quiet 만 더함). 시험 test_worker_tags.py::test_recommend_actions.
- **원칙**: 매니저는 교사가 보고 누르는 관제판. 사람 없이 타이머로 메시지를 계속 보내는 무인 반복은 넣지 않는다(claude.ai 이용 약관의 자동 접속 금지·계정 정지 위험) — 무인 반복은 Claude Code·API 쪽.
- **한 것**: 칸은 논리 번호 6(WORKER_COL, 코덱스·안티그래비티 칸 번호 안 바꿈)·화면 위치만 '창' 뒤(header.moveSection). 이름 = 지침 첫 줄 [이름]: 프로젝트 페이지 글의 '지침' 줄 다음 줄(20초 읽기), 지침 바꾸기 1단계, '작업자 이름 읽어 오기'(reach_project→지침 열어 첫 줄→취소→go_back), 직접 입력. config 의 worker_names{sid: 이름}. 저장소 = RepoStatusReader 스레드가 work_status.py --md(약 40초) → '작업자 일지 마지막 줄' 파싱, 10분마다. 시험 test_worker_tags.py.

### ISSUE-012: 그룹 진행 — 이전 작업 이어서 / 새로 진행 (2026-11-28, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 보내기 직전까지 시험, 실제 보내기 확인 남음)
- **하는 일**: 이어서 = 목록 맨 위 프로젝트(reach_project force_list) → 프로젝트 대화 목록 맨 위(가장 최근) → 답하는 중이면 둠, 자동 누를 단추가 있으면 누름, 아니면 그룹 '이어서 보낼 말' + Enter. 새로 = 맨 위 프로젝트 페이지 입력칸에 그룹 시작 프롬프트 + Enter, /chat/ 로 넘어가면 성공. 그룹 프롬프트는 config 의 group_prompts(그룹 이름 기준). 입력칸 글은 Ctrl+A 로 바꿔 넣음(남은 초안 지움).
- **시험**: Profile 10 새 창에서 이어서 → 맨 위 프로젝트 최근 대화 입력칸에 '다음', 새로 → 프로젝트 페이지 입력칸에 그룹 시작 프롬프트(보내기만 대역).

### ISSUE-010: 답글 모아보기·대화 들어가기·자동 누르기·최대화 (2026-11-28, 교사 요청)
- **상태**: 🟢 해결됨(12-19 정리 — 시험 페이지·별도 창 확인, 실사용 확인 남음)
- **화면 구조(UIA, claude.ai 한국어)**: 메시지마다 role=article(이름 'N개 메시지 중 M번째'), 글 조각(TextControl)이 '입력 내용:'(나) / 'Claude 응답:'(Claude)로 시작, 끝에 'N분 전'. 쓰는 중이면 article 이름 '현재 스트리밍 중인 메시지' 와 단추 '응답 중지'. 화면 근처 몇 개만 보임(가상 목록). 같은 글이 조각으로 겹쳐 잡혀 띄어쓰기 정리 후 겹친 조각 빼기. 프로젝트 페이지 대화 목록은 /chat/ 링크, 사이드바는 navigation 영역이라 거기 든 링크는 뺌.
- **자동 누르기 안전**: 정확히 같은 이름만(답마다 있는 '재시도' 안 누름), 답 쓰는 중 안 누름, 창마다 2분에 한 번, 기본 끔, 누를 때마다 알림.
- **시험**: 실제 창 11개 읽기 1.5초·메시지 47개 겹침 0, 상태 단위 시험, 시험 페이지에서 '계속'만 눌리고 '재시도'는 안 눌림·2분 안 다시 안 누름, 새 채팅 창 → 최대화 → 프로젝트 → 맨 아래 대화 들어감.
- **남은 것**: '계속'·'다시 시도'가 실제로 뜨는 화면에서 이름이 맞는지(다르면 이름 설정에 더함), 내 답 필요 판단이 너무 많거나 적은지.

### ISSUE-113: 작업하다 한 번씩 다른 창으로 왔다갔다 — 뒤 탭 엿보기가 20초마다 (2026-12-16, 선생님 "크롬프로필 때문인지 작업하다 한번씩 다른 창으로 왔다갔다")
- **원인(진단 로그로 확인)**: 공유 설정에 `백그라운드 Claude 탭 읽기`·`자동 클릭`이 켜져 있음. 20초 읽기가 뒤쪽 창의 비활성 Claude 탭을 UIA `Select` 로 골라 읽고 원래 탭으로 되돌리는데, `Select` 순간 Chrome 이 그 창을 앞으로 가져오고 `keep_foreground` 가 되돌림 → 화면이 왔다갔다(ISSUE-014·015 와 같은 뿌리). 12-16 `background_tab_read` 8시 4·9시 7·10시 19번. 10:00~10:03 은 20초마다 같은 창 — 앞 탭이 내 PC 파일(file:// 수업 페이지), 뒤 탭은 **빈 '새 채팅'**(메시지 0)이라 읽을 것도 없는데 계속 골랐다. `Claude 탭 앞에 두기`는 일 그룹 창만이라 이 창엔 안 먹음.
- **선생님 말**: "켜고 싶은데 아니면 탭을 자동으로 맨 앞으로 옮겨주면 안되나", "내가 그 창에서 뭔가 확인하고 조작할 때에는 맨앞으로 두면 안되겠지만 그 조작이 끝났다면 클로드를 맨앞에 두면 될것 같은데".
- **해결**: ① `_read_bg_claude_tab(settled=…)` — 답이 끝났고(답하는 중 아님, 가려져 빈 읽기 아님, 누른 단추 없음) 읽은 탭은 창 → 대화 이름(`chat_title_from_window`, 탭 이름 끝 '메모리 사용량 …' 은 빠짐)으로 기억, 같은 이름이면 다시 고르지 않음(diag `reason=settled`). 기억은 그 창이 앞이거나 앞 탭이 Claude 일 때, 사람이 그 창을 쓸 때(`monitor` — 앞 창 + 3초 안 입력), 매니저가 `activate` 할 때(글 보내기 등) 지움(`_touched_windows`). ② `Claude 탭 앞에 두기` 대상을 뒤 탭 읽기를 켰으면 미분류 창까지 넓힘(메모 계정 빼고) — 그 창을 1분 안 쓰면 Claude 탭으로 한 번 바꿔 두고 되돌리지 않으니 엿볼 일이 없어짐. ③ 내 PC 파일(`file:`) 탭은 현황판처럼 안 바꿈 — 띄워 둔 수업 자료가 Claude 로 바뀌지 않게.
- **남는 것**: 엿보기·앞에 두기 모두 탭을 고르는 순간 한 번은 창이 깜빡인다(UIA 로는 피할 길 없음, 없애려면 CDP — ISSUES 백로그 '백그라운드 입력'). 이제는 창마다 대화가 바뀔 때 한 번꼴. file:// 창은 앞에 두기에서 빠지므로 엿보기로 한 번 읽고 끝.
- **시험**: `test_read_bg_claude_tab_skips_settled_tab_until_name_changes`, `test_start_scan_fronts_ungrouped_windows_when_peek_on`, `test_front_due_…`(file://). 259 통과(사람 입력에 흔들리는 `peek_and_restore` 는 따로 3번 통과). 시험은 꼭 `QT_QPA_PLATFORM=offscreen` — 빼고 돌렸다가 전체 시험이 멈춰 끔.
- **관련 파일**: `chrome_profiles.py`(`_touched_windows`·`activate`·`_read_bg_claude_tab`·`TextScanner.peek_settled`·`monitor`·`start_scan`·`LOCAL_PAGE`·`front_box` 설명), `test_chrome_profiles_ui.py`, `SKILL.md`, `KNOWHOW.md`.
→ 노하우: KNOWHOW.md §2 표·§3 첫 줄

### ISSUE-112: 학교 PC 를 켜 두고 오면 그날 기록이 안 넘어옴 — 읽기만 PC 변경을 pending-<PC>.json 으로 (2026-12-15, 교사 보고)
- **증상**: 학교 PC 매니저가 저장 담당이 아닌 채 하루 종일 돌아 그날 `closed_states`·`chat_history` 등 변경이 집 PC로 넘어오지 않았다. 저절로 다시 켜질 때는 `closeEvent` 가 담당을 넘겨받지 않아 메모리 변경도 사라졌다.
- **원인**: ISSUE-066 에서 읽기만 PC 변경을 메모리에만 들고 있었고, 자동 재시작은 담당 넘겨받기를 건너뛰었다.
- **본 것(12-15 집 PC 기록)**: 공유 `config.json` 에 학교 PC(`DESKTOP-75CHOPF`) 기록은 12-14 11:23 이 마지막, `writer.json` 은 12-14 16:48 부터 집 `PC`. 그런데 `pauses.json`(담당 구분 없음)은 17:10 학교에서 올라옴 → 학교 OneDrive 는 정상, 매니저가 '읽기만'으로 들고만 있었음. 학교 PC 가 왜 낮에 담당을 못 넘겨받았는지는 그 PC `automation.log`('설정 저장 담당 넘겨받음')로 확인할 것.
- **해결**: 읽기만 PC 는 `pending-<PC>.json` 에 (디스크 config, 병합 결과)를 통째로 적고, 저장 담당은 5초 점검에서 pending 목록이 바뀌었을 때만 읽어 `pending_applied` 시각으로 PC 별 한 번만 병합한다. 3일 넘은 남의 파일은 건너뛰고 남의 파일은 지우지 않는다(그 PC 만 씀). 같은 변경을 다시 저장해도 파일을 다시 쓰지 않는다.
- **총괄 검토에서 고친 것(Codex 첫 판)**: ① 담당이 pending 을 `self.cfg`(메모리 형식)에 섞고 `save()` → save 가 그룹·설정 칸을 화면에서 다시 만들어 합친 그룹 변경을 덮음 → 파일끼리 합쳐 config.json 에 쓰고 다음 점검이 다른 PC 변경처럼 받아들이게. ② 디스크를 못 읽은 순간 빈 base 로 전체 설정을 pending 에 적음 → 담당 설정을 통째로 덮을 수 있어 그때는 안 적음. ③ 담당을 넘겨받을 때 자기 pending 을 바로 지움 → 저절로 다시 켜진 프로세스는 메모리에 없으니 사라짐 → 합친 뒤(또는 이미 합쳐졌으면) 지움.
- **시험**: pending 경로 충돌 사본 제외·변경 경로 비교, 읽기 전용 저장·중복 방지·담당 병합·나중 값 보존·디스크 반영 시 지우기·저절로 다시 켜기 종료, 그룹 변경이 save 뒤에도 남음, 자기 남은 pending 합친 뒤 지움, 디스크 못 읽으면 안 적음. `test_config_path` 의 옛 기대(로컬 전용 항목 합침)는 main 에서도 실패하던 것 — 지금 규칙(공유본 우선, ISSUES '기준 정리')에 맞춤. 258 통과.
- **관련 파일**: `writer_lock.py`, `config_merge.py`, `chrome_profiles.py`, `test_writer_lock.py`, `test_config_merge.py`, `test_chrome_profiles_ui.py`.
→ 노하우: KNOWHOW.md §4


### ISSUE-015: 창 넘어감 다시 생김·엿보기가 실제로는 안 읽던 것 (2026-11-30)
- **원인**: 다른 세션이 idle·keep_foreground 를 빼고 '대상 창이 앞이면 건너뛰기' + LockSetForegroundWindow 로 바꿈. 시험해 보니 ① 엿보기·자동 누르기 뒤 뒤에 있던 창이 여전히 앞으로 넘어옴, ② 탭 Select 직후 그 창이 앞에 오니 '사용자가 가져왔다'로 보고 읽기를 건너뜀 → 엿보기가 창만 깜빡이고 읽지 못함, 원래 탭 복귀도 건너뜀.
- **해결**: 위 '창 전환 원칙'. Select 뒤 바로 keep_foreground, 사용자 사용은 그사이 입력(idle<0.6초)으로 판단, 누른 뒤에도 keep_foreground, 원래 탭 복귀 뒤 한 번 더. 시험: 시험 창 뒤에서 엿보기 읽음·'계속' 누름·앞 창 그대로·원래 탭 복귀.
- **함께**: 저장된 그룹 프로젝트 지침이 '이 그룹에 저장된 지침 적용'에서만 쓰이던 것 → 어디서 일괄 바꾸기를 열든 대상 창 그룹에 저장된 지침이 있으면 '그룹마다 저장된 프로젝트 지침 쓰기'(기본 켬)로 창마다 자기 그룹 지침·프로젝트 이름. 시험 test_saved_instructions.py.

### ISSUE-027: Claude 탭만 남기기·저장 프로젝트로 시작하는 일괄 열기 (2026-11-30, 교사 아이디어)
- **상태**: 🟢 구현·가짜 시험 완료. 실제 Chrome 확인은 [docs/TEACHER_TODO.md](../../docs/TEACHER_TODO.md) ISSUE-027.
- **해결**: 탭 정리에 `Claude 탭 외 모두 닫기`와 `프로젝트 최근 대화로 이동 후 다른 탭 닫기`를 추가. 프로필 열기 메뉴에서 저장 프로젝트의 최근 대화로 시작하는 모드를 고를 수 있다. 프로필별로 Codex·Antigravity 사용 불가(칸에 `×`)와 모든 탭 보존을 설정할 수 있다. 최근 대화는 프로젝트 목록 맨 위 항목으로 정의했다.
- **안전 확인**: 현재 포그라운드 창과 모든 탭 보존 프로필은 탭 정리에서 건너뛴다. 닫을 탭 수를 먼저 보여 주고, Claude 탭이나 탭 구성이 불확실하면 닫지 않는다.
- **확인**: 계정 기준 설정 저장, 서비스 `×` 표시, 탭 보존, 포그라운드 창 건너뛰기와 백그라운드 읽기 후 원래 탭 복귀를 가짜 UI 시험으로 확인했다. 실제 Chrome 사용 시험은 교사 확인 목록에 남겼다.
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
- **후속 교사 보고(2026-11-30)**: 이전 조치는 `LockSetForegroundWindow` 호출 실패 가능성과 `activate(prev_fg)` 가 만드는 창 순서 변경을 막지 못했다. 백그라운드 자동 감시에서 탭 선택·UIA 클릭 자체를 제거해 근본적으로 포커스에 손대지 않도록 수정했다. 이 후속 조치가 실제 Chrome 에서 확인될 때까지 ISSUE-026 실험 항목을 유지한다.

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
