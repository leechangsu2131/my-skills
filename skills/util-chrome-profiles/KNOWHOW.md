# util-chrome-profiles 노하우
> 고치거나 문제를 볼 때 먼저 읽는다. 한 줄 = 규칙 + (→ 자세히 볼 이슈). 왜·경위는 [ISSUES.md](ISSUES.md) 그 번호에서 찾는다. 쓰는 법은 [SKILL.md](SKILL.md).
> 고쳐 쓴다(같은 것은 합치고 틀린 것은 지움). 60줄 안.
## 0. 시작 전에
- 로컬 PC 작업자만 고친다(`claim_task.py` `LOCAL_ONLY_SKILLS`). 클로드 웹 안 됨.
- 교사가 매니저를 켜 둔 채 쓴다 — 20초마다 모든 창을 읽으니 시험 페이지에 '…이후 다시 제공' 문구를 띄우지 말 것, 교사 창은 읽기만.
- 코드: `chrome_profiles.py`(위 도우미 함수, 아래 `Manager`) · `usage_pause`·`dashboard`·`config_merge`·`config_path`·`code_update`·`state_log`·`window_slots`.
- 고친 뒤 켜진 매니저는 30초 손 안 쓰면 새 판으로 다시 켜짐, 바로는 `🔄 다시 켜기` (→ ISSUE-084·086). 작업표시줄 단추 = 앱 ID: `taskbar_id.use_own_button()` 은 QApplication 전, `mark_window` 는 창 띄운 뒤(ID 를 마지막에). 빼면 스킬 실행기와 한 Python 단추로 묶임 (→ 127)
## 웹 CDP 자동화 (Gemini 9223 · ChatGPT 9224, 2026-12-16)
- Gemini: Chrome 136+ 자동화는 `%LOCALAPPDATA%\my-skills\chrome-gemini`·9223 포트, `/json/new` 는 PUT. `/u/N/app` 이 `/u/N/` 으로 튕기면 첫 동의(`Gemini와 채팅하기`→`Gemini 사용`→`확인`) 미완료. 첨부는 `+`(`업로드 및 도구`) 뒤 `userGesture=True` 로 `input[type=file].click()` 해야 `Page.fileChooserOpened` 발생(`gem-menu-item` 만으로는 안 뜸) → `DOM.setFileInputFiles`. 그림 첨부는 `uploader-file-preview`·`첨부파일 삭제` 개수로 확인(화면·포커스 조작 금지). 계정 더하기는 `AddSession` 다중 로그인 → `/u/N/app`, 짝은 `chrome-gemini-accounts.json`(같은 폴더). 처음 판독이 1초 만에 '계정 없음'이면 그 venv 에 `websocket-client` 가 있는지부터. (→ 114)
- ChatGPT(`chatgpt_web.py`): `%LOCALAPPDATA%\my-skills\chrome-chatgpt`·9224 포트. `USERPROFILE`이 덮어써지면 Chrome 136+이 디버깅 포트를 거부하므로 `HOMEDRIVE+HOMEPATH`로 복원해 띄움. `chatgpt.com`은 비로그인에도 입력칸이 떠 `/api/auth/session`·로그인 단추로 판별(`about:blank` 로딩 중 오판 금지), Nate IMAP은 `(BODY.PEEK[])`로 코드 수신, 로그인 후 `Browser.close`로 쿠키 저장. 그림은 `/images/`(`새 이미지 설명`)에서 기준선 `img`·`blur(`·`stop-button` 제외 후 `fetch(..., {credentials:'include'})`로 원본 저장. (→ 115)
- ChatGPT 그림 일괄: **무료 계정은 하루 약 3장**. 한도 글(`이미지 0장을 더 생성할 수 있습니다`·`사용량이 재설정되는`·`0 images remaining`·`limit resets`)은 지시문 오판을 막으려 입력칸 둘레·알림 영역에서만 찾아 코드 4, `/c/…` 대화가 안 생기면 30초 안에 끝. `/images/` 에 깔린 **견본 그림(꽃·벌, `promptworks`)** 을 결과로 잡던 함정 → `/c/…` 전환 뒤 `assistant`·`generated-image-preview`·`generated-image-gallery` 안 그림만 + `chatgpt-image-history.json` 같은 바이트 차단. 정상 결과 1.5~1.9MB·약 1734×907·30초대. `--accounts a,b|memo` 순환·재설정 시각 `chatgpt-quota.json`, 계정 전환은 `chatgpt.com`/`openai.com` 쿠키 지우고 재로그인(`다시 만나 반갑습니다` 모달). 메모 계정 중 IMAP 되는 것은 Nate 하나(네이버·교육넷·핫메일은 웹메일 필요). 출력은 `PYTHONIOENCODING=utf-8`. 작업자가 사용량이 다 돼 끊기면 **커밋 안 된 변경이 worktree 에 남음** → 다음 지시문 첫 줄 "`git diff` 부터 읽고 이어서", 단계마다 커밋. **262 학교 구글 계정**: 9224 에 구글 먼저 로그인 → `login --google --account <메일>`(기억 창은 `다른 계정으로 로그인`, 구글 고르기는 `[data-identifier]`), 계정당 약 4장. (→ 115·116·117)
## 1. 문제 보고를 받으면 — 캡처 부탁 전에 기록부터 (교사 결정 12-04)
1. 옛 판인가: `git reflog --date=iso` 코드 받은 시각 ↔ `chrome_profiles` python 프로세스 `CreationDate`.
2. `python state_log.py --hours 12 --name <창>` / `--at HH:MM`.
3. 이 PC 데이터 폴더 `automation.log`(제목 줄로 찾기) · `error.log` · `diagnostics/events.jsonl`(512KB×4라 몇 시간치만).
4. `python dashboard.py state [--json]` — `spent`·`auto_close`·`render_note`.
5. 매니저 트리 글은 `C:\Python313\python.exe` + uiautomation 으로 TreeItem 이름 읽기(읽기만).
- 폴더: 이 PC `내 문서\my-skills-data\util-chrome-profiles\`, 두 PC 공유 `OneDrive\95. 개인\my-skills-data\util-chrome-profiles\`(config·pauses·writer.json).
## 2. 증상 → 먼저 볼 것
| 교사가 하는 말 / 문구 | 대개 까닭 → 볼 것 |
|---|---|
| "다른 PC 에서 만든 기능이 안 된다" | 옛 판인지 1-①. 아니면 아래 두 줄 (12-09 진단) |
| "일시 중지 일괄 닫기가 안 보인다" | 열린 일시 중지 창이 있을 때만 보임 + 자동 닫기(공유 설정)가 1분 뒤 닫음 → log '일시 중지 자동 닫기' (→ 079) |
| "전에 소진된 게 안 보인다" | 이어 가면 지워지는 게 정상 → log '소진된 것 모두 이어서', `closed_states` `opened` (→ 077·081) |
| 작업자가 권한 요청('…을(를) 사용하려고 합니다' · '이 세션에 리포지토리를 추가하려고')에서 멈춤 | '자동 처리' 줄 `권한 요청:` 칸이 '알림만'인가(옛 체크 칸이 꺼져 있었으면 그리 옮겨짐), log '권한 요청' — '직접 확인'이면 범위 밖, 아무 줄도 없으면 문구가 다름(실제 글은 커넥터와 '에서' 사이가 띄고 도구 뒤에 ', 설명') (→ 092·093) 저장소 추가 창은 '항상 허용'이 없어 선생님 저장소만 한 번 허용(→ 106) |
| '소진된 것 모두 이어서'인데 몇 개만 뜸 · '이어서 못 함 — 기한 지남' | 그때 브라우저가 꺼져 있었나(state_log 모두 닫힘) — 켜지는 중 요청은 버려짐, 첫 창 기다림 (→ 091) |
| 닫은 창이 '모름' | 가려진 창 글 0 → log '닫기 전 깨워 읽기' (→ 082) |
| 오래 '답하는 중' | 가려진 창 화면 안 고침 / 진짜 먹통 (→ 055·061) |
| 미리보기·글 읽기 멈춤 | 최소화·가림 + 브라우저가 그리기 옵션 없이 켜짐 → `render_note` (→ 011·064) |
| 다른 PC 변경·소진 기록이 사라짐 · 설정 칸이 되돌아감 · `config.json` `PermissionError` | OneDrive 충돌 사본 `config-<PC>-N.json` (`config.json.tmp` 잠깐 잠금은 가끔이면 둠). 설정 칸은 log '설정 바뀜 — 이 PC 화면에서'·'— 설정 파일에서 받아들임'(쓴 곳)·'설정 읽음 — 켤 때' 를 시각순으로. **선택 상자·숫자 칸을 새로 만들면 `guard_wheel`** — 안 하면 화면을 굴리다 휠로 바뀌어 저장됨. 모드는 사람이 그 프로세스 화면에서 바꿨을 때만 파일에 써짐(`keep_mode_unless_touched`) — 또 바뀌면 log '설정 모드를 공유 파일에 바꿔 씀'·'설정 모드 바뀜 막음' 의 pid·부른 길 (→ 033·065·066·099·100·102) |
| '열고 최근 대화로'가 '준비 중' | `project_start_keys` 안 비워짐 (→ 060) |
| 새 탭 + '페이지를 복원하시겠습니까?'가 남음 · 맡기기 실패를 '로그인 안 됨'으로 | 로그인 문제 아님 — 복구하거나 claude.ai 로 가면 됨. 막 뜬 작은 창의 '복구'는 Chrome 이 무시하는데 Invoke 는 성공(`RESTORE_MIN_AGE`·`RESTORE_VERIFY` 탭 수로 확인). 자동화는 `reach_project` 앞 `settle_restore`, '로그인'은 `claude.ai/login` 을 본 때만(`not_reached_reason`). exit_type 고치기·`--hide-crash-restore-bubble` 은 복구할 탭을 버려 안 씀 (→ 047·060·108) |
| 손 안 댔는데 창이 앞으로 옴 · 한 번씩 다른 창으로 왔다갔다 | UIA Select·Invoke → 3절 첫 줄 (→ 014·015). diag `background_tab_read` 가 20초마다면 뒤 탭 엿보기 — `settled` 기억·Claude 탭 앞에 두기가 막는지 (→ 113) |
| 교사 화면에 '계정1·계정2' 알림 | 시험이 진짜 매니저를 띄움 — offscreen 으로 (→ 062) |
| `⚠ 그룹: 항목 — 두 곳에서 맡음` 이 이상함 | 실제로 붙잡은 일(상태가 선생님·보류·제안·대기 아님)의 작업자가 둘일 때만 떠야 함 — `python task_board.py <저장소> <항목>` 으로 상태 확인 (→ 087) |
| 다 끝난 답 뒤에 '다음'이 감 | log '② 계속 일괄 진행 — '다음' 보냄' 앞의 '소진된 것 모두 이어서' 기록이 `interrupted` 인데 `how` 가 '읽은 대화 없음 → 앞 기록 이어받음'(짐작)인가, state_log 에 다시 연 뒤 '답하는 중'이 있었나 — 있으면 안 보내야 함 (→ 097) |
| 이어서 실패('누를 단추 없음(입력 안 함)') · '직접 이어서 필요' | 기본은 마지막 메시지 아래·입력칸 위 단추만 Invoke(위쪽 옛 단추 제외), 없으면 입력 안 함 → log '누를 단추 없음(입력 안 함)'·현황판 ❓. 글 입력은 설정 칸 `continue_by_typing` 을 켤 때만('하나씩 이어서'는 늘 단추만) (→ 125·120) |
## 3. 창·화면 읽기 (UIA)
- **창 전환 원칙(교사 결정, 바꾸지 말 것)**: 3초 안 입력이면 건너뜀(`TYPING_IDLE`), Select·Invoke 뒤엔 쓰던 창을 다시 앞으로(`keep_foreground`). '대상 창이 앞인가'로 사람 사용을 판단하지 말 것 (→ 015). 뒤 탭 엿보기는 한 번 읽은 끝난 대화를 다시 고르지 않고(`peek_settled`, 그 창을 쓰거나 `activate` 하면 지움), 손 뗀 1분 뒤 Claude 탭을 앞에 두어 엿볼 일을 없앤다 (→ 113). `user_idle_seconds` 는 매니저가 누른 키를 빼고 셈 (→ 063).
- 같은 User Data 프로필은 한 프로세스 — 프로세스로 창↔프로필 구분 못 함 (→ 000).
- 최소화 창은 안 그림, 다른 프로그램에 가려진 창은 그리기 멈춤 (→ 011). 그리기 옵션은 브라우저 본체가 처음 켜질 때만 먹음 — '백그라운드 앱 계속 실행'·'시작 부스트' 끄기 (→ 064).
- 그리기 옵션이 있어도 가려진 창은 메시지 글이 빌 수 있음(`unpainted_chat`) — 빈 읽기로 앞 기록을 덮지 말 것 (→ 056·082).
- claude.ai UIA: `응답 중지`·`지침 저장`·article `N개 메시지 중 M번째`, 업그레이드 팝업은 aria-modal (실제로 읽어 보고 짤 것).
- 주소 넣기는 주소창 글을 확인하고 (Ctrl+L 뒤 '모두 고르기' 풀림, → 063). `chrome://` 는 명령줄로 안 열림, 꺼진 프로필 `Preferences` 고침은 동기화로 되돌아감 (→ 076).
- 탭 닫기는 대상·개수를 보여 주고 확인, 닫기 직전 다시 읽어 다르면 건너뜀. 글 보내기는 Enter 로 끝내지 말고 보내기 단추(`메시지 보내기`)가 남았나 확인 (`confirm_sent`, → 104). 파일 첨부는 파일 선택 창 말고 클립보드 파일 목록(CF_HDROP)+Ctrl+V, 칩 '<이름> 삭제' 로 확인 (`attach_files`, → 105) — claude.ai 가 이름을 바꾼다(괄호 빠짐, 사진 앞 숫자) → `chip_matches`(→ 107). 파일은 붙고 글이 안 들어갔으면 `reply` 를 파일 없이 다시 — 칩은 남아 같이 감. 새 대화는 `new_chat` 에 `project` 를 주면 그 프로젝트로(→ 110). 현황판 요청에 새 칸을 더하면 `dashboard.py` 에도 — 아는 칸만 넘긴다(→ 105).
- **새 프로필 만들기(`new_profile.py`)**: 학교 계정은 빈 프로필에서 'Chrome에 로그인' → '관리됩니다·계속' → '기존 데이터 처리'에서 기본값 **새 직장 프로필** → 확인 = 따로 프로필이 생김(시작용은 빈 채로 남아 지움). '이 프로필에서 계속'은 이름이 '사용자 이름 1' 로 남아 기존과 달라 안 씀. 사진은 로그인 뒤 바꾸면 그 프로필을 껐다 켤 때 아이콘이 바뀜. `chrome://profile-picker` 는 명령줄로 안 열려 프로필 단추 → 'Chrome 프로필 관리', 카드 '<이름>의 작업 메뉴 더보기' → 삭제 → 확인 창 이름 보고 삭제. 파일 열기 창의 열기 단추는 나눔 단추라 칸에서 Enter. `google.env` 에 '학생N' 줄이 없으면 다른 학생 줄이 한 꼴·한 비밀번호일 때만 같은 꼴로 더함. 번호 그림은 선생님이 만든 묶음(160~200)에서 없는 번호만 사진 폴더에. **창을 하나씩 앞으로 가져오며 읽으니 선생님이 PC 를 안 쓸 때만** 돌림(5분쯤) (→ 109). 시작 페이지는 Secure Preferences 라 파일 말고 설정 화면(라디오는 Click 만, 대화상자 뜨면 라디오 숨음), 있는 프로필은 `--startup-only` (→ 135). 여러 번호를 이어 돌릴 때: UIA 읽기는 창마다 COMError 를 건너뛰고, 한 번호가 멈추면 시작용 창을 닫아야 다음 번호가 남은 화면(비밀번호 틀림)을 안 읽음. 번호 그림이 없는 PC 는 178 꼴(색 바탕·흰 굵은 숫자)로 그려 씀 (→ 109 '179~198'). 첫 설정(`setup`): 구글 계정 고르기는 `HyperlinkControl`(`data-identifier`) 우선(→ 117), 매니저 그룹 이동은 켜졌을 때만 현황판 `move_group` 큐(공유 설정 직접 쓰기 금지), 커넥터는 열어 두고 👀·창 유지(→ 124)
## 4. 두 PC·공유 설정
- 계정(이메일 sid) 기준, 로그인 안 한 프로필은 `profile_links.json` (→ 008·033·043).
- 현황판 상태(`/api/state`)는 작업반장·군영이 읽는다 — 카드·그룹 필드(그룹 `board` 작업표 요약 포함, → 089) 이름을 바꾸면 `util-worker-foreman`·`personal-samguk-camp` 도. 새 묶음은 `task_history` 한 필드로 분리(→ 119). 90% 경고(`pause_of`)는 일시 중지가 아님(`is_hard_pause` 로 구분) (→ 087).
- 저장은 `writer.json` 의 PC 만, 끄는 PC 가 넘겨받음(저절로 다시 켤 땐 안 받음) (→ 066·084).
- 지금 하는 대화가 엉뚱함: 열기만 한 것은 작업 변경이 아님. 활동 시각 = 답하는 중·새 글이면 지금, 아니면 화면 마지막 메시지 시각('1시간 전'→넉넉히 2시간 전, `work_chats.last_activity`) — 기록보다 늦을 때만 바꿈(`is_newer`). 표시는 `viewing_other`(창이 다른 대화면 작업 대화 제목·상태 + 👁). PC별 JSON 합침 (→ 131).
- 읽기만 PC 변경은 `pending-<PC>.json`(그 PC 만 씀) → 담당이 `pending_applied` 로 한 번만 합침 (→ 112).
- 통째로 덮어쓰지 말고 `config_merge` 로 합쳐 씀, 충돌 사본은 흡수 (→ 033·065). 옛 판이 오래 돌면 공유 설정을 망침 (→ 075).
- `closed_states` 의 `opened` 는 실제로 이어 간 뒤에만, 읽기만으로 '다시 열림' 금지 (→ 070·077).
## 5. 시험·확인
- `python -m pytest -q`(매니저는 `_make_manager`, 보내기·누르기·닫기·`Popen`·`quit`·`py_compile` 은 대역/문법 확인, `QMenu.exec` 는 `cp.QMenu` 서브클래스 대역). 가끔 실패: `test_read_bg_claude_tab_peek_and_restore`(치는 중이면).
- 매니저 모양: offscreen `grab()`, `QT_QPA_FONTDIR=C:/Windows/Fonts` 없으면 한글이 네모 (→ 085). 현황판 모양: 헤드리스 Chrome 캡처 (→ 078). 트리 열 번호는 `WORK_COL`/`WORKER_COL`·`QUOTA_SERVICES`, 열 구성 변경은 `tree_columns.version`을 올려 옛 폭·순서를 초기화 (→ 129). 창 칸(`WINDOW_COL`)은 최소 폭 44·그룹 합계(`update_window_counts`), 왼쪽 판은 `_FlowLayout`+`_HScrollArea` 로 최소 폭을 줄이고 `splitter_sizes` 저장, 콜백이 80ms 넘으면 `timed` 가 log 'UI 멈춤', `monitor`·`sync_config` 는 캐시·바뀐 줄만 갱신·트리 휠 1.5초 유예 (→ 139). 제목 자동 변경은 `when_idle`→`rename_chat_from_dashboard` 경로와 대화 주소별 `auto_title_done`(마지막 번호 저장·옛 `True`=모름·10분 재시도 제한)/`manual_title_chats` 보호를 쓰고, `latest_work_refs`·`work_display_title`·`extract_ask_sentence`·`reply_finish_state` 로 작업 칸·띠(`card_line`)·`/api/state` `ask_text`·`finished`/`finish_note`·풍선 `물음:`/`끝남:`/`처음 일:` 이 최근 일·끝맺음을 따르고 `finished` 는 추천 `new`·제목 끝 ` ✅`(새 일 뒤 뗌)·작업 탭 `idle_accounts`(`_card_kind_key` 에서 검토 낱말보다 먼저)로 간다 (→ 130·140·141). 오른쪽 띠는 매니저 창 모니터를 따라감(`SideBar.target_screen`, 옮길 땐 ABM_REMOVE 먼저) (→ 134), 3초 다시 그리기 뒤 스크롤은 레이아웃 반영 뒤(`singleShot(0)`+세대 번호) 되돌리고 `QScreen` 래퍼 무효화에 대비해 `.geometry()` 검사, 그룹 순서는 `cfg["groups"]`·트리 순서(`미분류` 포함, `move_group_order` 한 곳)로 저장·병합하고 그룹 열기·닫기 메뉴는 `add_group_window_actions`·`group_profile_keys` 를 띠와 트리가 함께 씀 (→ 136). 작업 탭은 `work_board.task_tab_rows` 로 작업표·할 일을 T 번호(+ `task_history` 합침 기록 `PR/MR→T` 표)로 합쳐 `🧪 합침·실제 확인만`·`👀 선생님 결정·처리`(결정 대기·교사 결정·교사 검토 포함, `_REVIEW_WORDS` 에서 교사/선생님 검토 제외)·`💡 제안`·`⏸ 보류`·`💻 교사 PC 에서 할 일`(미배정 `P`·`P1~P5`, `parse_tasks` `grade` 우선순위=상태 머리→`##` 절 제목)·`✅ 끝남(3일/10개)`·`💤 일 없는 계정 — 이름…`(최대 6+`외 N`) 을 기본 접힘 칸으로 나누어 머리줄 요약과 1:1 로 맞추고(`TAB_LEGEND` HTML 색 풍선), `run` 중엔 ⌨·🔀 비표시·합치기 요청(`pr_queue.py --merge`·`합쳐 주`·`합치면 돼`·`병합`)은 ⌨ 대신 🔀, 캐시·서명 비교·바뀐 그룹만 교체·휠 1.5초 유예·`done_nos` 로 끝난 일 재개방 방지 (→ 137·143), `❗ 안 잡음` 우클릭 '할 일 없는 계정에게 시키기'(`idle_accounts`)는 일시 중지·질문·답하는 중을 빼고 끝남>닫힘 순으로 골라 60초 타이머 뒤 `AssignDialog` 를 띄움 (→ 142). 완료로 적기(`task_done.py`)는 `data_dir()` 아래 임시 detached worktree(`origin/main`)에서 대상 줄 상태 칸만 고쳐 push(거절 시 `reset --hard` 재시도·끝나면 정리)한다 (→ 138).
- 오른쪽 AppBar 는 `ABM_NEW` 뒤 `ABM_QUERYPOS`/`ABM_SETPOS`, 숨김·종료·매니저 모니터 이동(`SideBar.target_screen`) 때 `ABM_REMOVE` (→ 126·134). 창 자리 단축키(`window_slots.py`): `MonitorFromWindow`+`GetMonitorInfo` `rcWork` 와 DWM 테두리 보정으로 맨 앞 창을 `slot_grid`(기본 4x2) 칸에 배치, 겹침은 `automation.log`·`hotkeys` 로 변경 (→ 122). 코드 블록 실행(`code_run.py`): 지시문은 **표준 입력으로**(npm `.cmd` 는 cmd.exe 를 거쳐 여러 줄·`& | %` 가 깨지거나 명령이 됨), 기본 `claude -p {prompt} --allowedTools …`(prompt 를 도구 목록 뒤에 두면 도구로 읽힘), 이 PC gemini 는 로그인 안 돼 인증 창을 기다리며 멈춤 (→ 121).
- 전원(`power.py`): `powercfg /q` 는 줄 끝 `0x`·들여쓰기·AC/DC 표지로 읽고 UTF-8·cp949 순으로 푼다. `/requests`·`/requestsoverride` 는 비관리자에서 코드 1 → UAC `runas` 로 트리거 없는 관리자 작업 `MySkills-PowerRequests`(`Highest`·현재 사용자, `chcp 65001`+`OutputEncoding=UTF-8`, 경로 따옴표)를 한 번 등록하고 `schtasks /run` 뒤 `power_requests.txt` 시각 머리줄로 갱신을 확인(UI 뒤 스레드) (→ 133).
