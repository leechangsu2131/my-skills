# util-chrome-profiles 노하우 — 고치는 사람용 요령집

> **이 스킬을 고치거나 문제를 볼 때 맨 먼저 읽는다.** 쓰는 법은 [SKILL.md](SKILL.md), 그날그날 경위는 [ISSUES.md](ISSUES.md).
> **고쳐 쓰는 문서다**: 덧붙이기만 하지 않는다. 같은 내용은 한 줄로 합치고, 틀린 것은 지운다.
> 한 줄 = **규칙 + 왜 + (출처 이슈)**. 화면·로그에 뜨는 문구는 그대로 적는다(그 문구로 찾게).

## 0. 시작 전에
- **로컬 PC 작업자 전용**: 교사 PC 로컬 IDE/CLI(Claude Code·Antigravity·Codex·bizcoder, `--grade P`)만 고친다. 클로드 웹(`R`)은 안 됨(`tools/claim_task.py` `LOCAL_ONLY_SKILLS`).
- **교사가 매니저를 켜 둔 채 쓴다.** 켜진 매니저는 20초마다 모든 Chrome·Edge 창을 읽는다 → 시험 페이지에 '…오후 12:10 이후 다시 제공' 같은 글을 띄우면 교사의 실제 `pauses.json` 에 적힌다. 시험 문구는 피하거나 끝나고 지운다.
- **교사 창은 건드리지 않는다**: 읽기만 하는 것(창 목록·이름·주소·UIA 글)은 교사 창에 해도 된다. 누르기·보내기 시험은 새 창(`chrome.exe --profile-directory=… --new-window <주소>`)에서 하고 닫는다.
- **코드 지도**: `chrome_profiles.py` 한 파일(1만 1천 줄 넘음) — 위쪽은 Windows·UIA 도우미 함수, 아래 `Manager` 클래스가 화면. 시각 읽기 `usage_pause.py`, 현황판 `dashboard.py`, 공유 설정 합치기 `config_merge.py`, 공유 경로 `config_path.py`, 새 판 감지 `code_update.py`, 상태 기록 `state_log.py`.
- **고친 뒤**: 켜진 매니저는 새 판을 받으면 사람이 30초 손을 안 쓸 때 저절로 다시 켜진다(ISSUE-084). 바로 보려면 설정 '매니저' 줄 `🔄 다시 켜기`(ISSUE-086).

## 1. 문제 보고를 받으면 — 캡처 부탁 전에 기록부터
교사 결정(2026-12-04): "매번 설명·캡처하기보다 말만 해도 기록을 보고 바로 파악". 아래 순서로 본다.
1. **새 판이 돌고 있나**: `git reflog --date=iso`(코드 받은 시각) ↔ 매니저 프로세스 켠 시각(`Get-CimInstance Win32_Process` 에서 CommandLine 에 `chrome_profiles` 가 든 python 의 `CreationDate`). 켠 시각이 앞서면 옛 판이다.
2. `python state_log.py --hours 12 --name <창이름>` 또는 `--at HH:MM` — 1분 단위 창별 상태, 10분마다 미리보기 모음 그림 경로.
3. 이 PC 데이터 폴더 `automation.log` — 자동 동작마다 제목 줄(예: '일시 중지 자동 닫기', '소진 기록', '소진된 것 모두 이어서', '단추로 다시 켜기').
4. 같은 폴더 `error.log`, `diagnostics/events.jsonl`(20초 읽기 결과). **진단 기록은 512KB×4 로 돌아 몇 시간 전 것은 이미 없다** — 오래된 일은 automation.log 로.
5. 매니저가 켜져 있으면 `python dashboard.py state`(사람용) / `state --json`(`spent`·`auto_close`·`render_note`·`todo` 등).
6. 매니저 화면 글 그대로: `C:\Python313\python.exe`(uiautomation 깔림)로 매니저 창(`Chrome·Edge 프로필 매니저`)의 TreeItem 이름을 읽는다 — '작업·상태' 칸의 `⏸00:20 「대화 제목」` 같은 표시가 그대로 나온다. 읽기만, 누르지 않는다.

**폴더**: 이 PC 전용 `내 문서\my-skills-data\util-chrome-profiles\`(automation.log·error.log·diagnostics·state·chat_items.json·profile_links.json) / 두 PC 공유 `OneDrive\95. 개인\my-skills-data\util-chrome-profiles\`(config.json·pauses.json·writer.json). 현황판 주소 파일은 `%LOCALAPPDATA%\my-skills\util-chrome-profiles\dashboard.json`.

## 2. 증상 → 먼저 볼 것
| 교사가 하는 말 | 대개 까닭 | 볼 것 (출처) |
|---|---|---|
| "다른 PC 에서 만든 기능이 여기서 안 된다" | 매니저가 옛 판이거나, 기능이 조건부로만 보임(아래 두 줄) | 1번 순서 ①. 12-09 에는 새 판이었고 기능도 돌고 있었음 |
| "일시 중지 일괄 닫기가 안 된다/안 보인다" | 단추는 **열린 일시 중지 창이 있을 때만** 보임. `일시 중지 창 자동 닫기`(공유 설정, 한 PC 에서 켜면 둘 다)가 켜져 있으면 1분 뒤 저절로 닫혀 단추 볼 틈이 없음 | automation.log '일시 중지 자동 닫기' (079) |
| "전에 소진된 게 안 보인다" | 이어 가면(`closed_states` 의 `opened`) 표시가 지워지는 게 정상. 켠 직후 '소진된 것 모두 이어서'가 돌면 한꺼번에 사라짐 | automation.log '소진된 것 모두 이어서', `closed_states` 의 `tried`·`opened` (077·081) |
| 닫은 창 상태가 '모름' | 가려진 창이 안 그려져 메시지 글이 0 | automation.log '닫기 전 깨워 읽기', 자동 닫기 줄 끝 `(어떻게 읽었나)` (082) |
| 오래 '답하는 중' 그대로 | 가려진 창은 Chrome 이 화면을 안 고침 / 또는 진짜 먹통(응답 중지 단추·한도 문구 없음) | automation.log '오래 답하는 중 → 앞으로 가져와 다시 읽기' (055·061) |
| 미리보기·글 읽기가 멈춤 | 최소화(아예 안 그림) 또는 다른 프로그램에 가려짐 + 브라우저가 '가려진 창도 그리기' 없이 켜짐 | `dashboard.py state` 의 `render_note`(본체가 언제부터 떠 있나) (011·064) |
| 다른 PC 의 변경·소진 기록이 사라짐 | OneDrive 동시 쓰기 충돌 — 새 내용이 사본으로 빠지고 옛 내용이 되돌아옴 | 공유 폴더 `config-pc-N.json`·`config-DESKTOP-…-N.json` 사본, `writer.json` (033·065·066) |
| '열고 최근 대화로'가 '준비 중'으로 막힘 | `project_start_keys` 가 안 비워짐 | (060) |
| 손 안 댔는데 다른 창이 앞으로 옴 | UIA Select·Invoke 가 Chrome 창을 앞으로 가져옴 | 3절 창 전환 원칙 (014·015) |
| 교사 화면에 '계정1·계정2' 알림 | 시험이 가짜 프로필로 진짜 매니저를 띄워 알림이 뜸 | 시험은 offscreen (062) |
| `PermissionError: [WinError 5] 액세스가 거부되었습니다: '…config.json.tmp' -> '…config.json'` | OneDrive 가 그 순간 파일을 잡고 있음. 다음 저장에서 다시 됨 | error.log 에 가끔이면 두어도 됨 (12-09) |

## 3. 창·화면 읽기 (UIA)
- **창 전환 원칙(교사 결정 2026-11-30 — 바꾸지 말 것)**: 자동 감시(백그라운드 탭 엿보기·자동 누르기)는 PC 를 쓰는 중에도 돈다. 단 ① 최근 3초 안에 입력이 있으면 그 차례는 건너뛰고(`TYPING_IDLE`), ② 탭 Select·단추 Invoke 뒤에는 반드시 쓰던 창을 다시 앞으로(`keep_foreground`). Chrome 은 UIA 로 탭을 고르거나 단추를 누르면 창을 앞으로 가져오고 `LockSetForegroundWindow` 로도 안 막힌다. '대상 창이 앞에 있나'로 사람이 쓰는지 판단하면 안 됨 — 우리 Select 때문에 늘 앞이라 읽기가 늘 건너뛰어졌음 (014·015).
- `user_idle_seconds` 는 매니저가 스스로 누른 키도 사람 입력으로 센다 — 일괄 작업 중 '사람이 쓰는 중' 판단에 주의 (063).
- **창 ↔ 프로필 짝짓기**: 같은 User Data 의 프로필은 한 chrome.exe 프로세스를 함께 써서 프로세스로는 구분 못 함 (000).
- **안 그려지는 창**: 최소화된 창은 Chrome 이 아예 안 그림(PrintWindow 도 못 찍음). 다른 프로그램에 완전히 가려진 창은 가림 계산(`CalculateNativeWinOcclusion`)이 그리기를 멈춤 — Chrome 창끼리 가린 건 계속 그림 (011).
- **RENDER_FLAGS 는 브라우저 본체가 처음 켜질 때만 먹는다**: Chrome '닫혀도 백그라운드 앱 계속 실행', Edge '시작 부스트'(`--no-startup-window`)로 본체가 남아 있으면 창을 다 닫아도 안 바뀜. 완전히 끄고(Chrome Ctrl+Shift+Q, Edge … → 닫기) 매니저로 다시 열어야 함 (064).
- **RENDER_FLAGS 가 있어도 가려진 창은 메시지 글이 빌 수 있다**: article(`130개 메시지 중 121번째`)은 있고 그 안 Text 조각이 0 → `unpainted_chat`. 빈 읽기로 앞서 읽은 대화를 덮지 말고, 꼭 읽어야 하면(닫기 전) 잠깐 앞으로 가져와 읽고 되돌린다 (056·082).
- **claude.ai 화면 구조**(실제로 읽어 보고 짤 것): UIA 이름 `지침 편집`·`프로젝트 지침 설정`·`지침 저장`·`응답 중지`, 메시지 article '입력 내용:'/'Claude 응답:'. 업그레이드 팝업은 aria-modal 이라 뜨면 페이지 나머지가 숨는다.
- **주소 넣기**: Ctrl+L 뒤 초점만 보고 붙이면 막 뜬 창에서 '모두 고르기'가 풀려 원래 주소 뒤에 덧붙는다 — 주소창 글을 확인하고 넣는다 (063).
- **탭 닫기**: 대상과 창별 개수를 먼저 보여 주고 확인받는다. 닫기 직전 탭 목록을 다시 읽어 계획과 다르면 그 창은 건너뛴다.
- **Chrome 설정 바꾸기**: 꺼진 프로필의 `Preferences` 만 고치면 동기화 설정(테마 `color_scheme2` 등)은 켤 때 되돌아간다 → 설정 화면을 UIA 로. `chrome://` 주소는 명령줄로 안 열린다(빈 새 탭) → 새 창(`--new-window`)의 주소창(`navigate`)에 넣고 끝나면 그 창만 닫는다 (076).
- 비정상 종료 뒤 '페이지를 복원하시겠습니까?' 작은 창이 뜨면 새 창이 '새 탭'에 머문다 — 복구를 누르거나 기다림 기한을 둔다 (047).
- 창을 앞으로 가져오는 자동화(프로젝트·대화 이동)는 사람이 시작한 동작에서만, 그동안 키보드·마우스를 쓰지 말라고 안내한다.

## 4. 두 PC·공유 설정
- **설정은 계정 기준**(sid = 로그인 이메일). 로그인 안 한 프로필은 폴더 이름이라 PC 마다 다름 → `profile_links.json`(이 PC 전용)으로 계정에 잇는다 (008·033·043).
- **저장은 한 번에 한 PC**: `writer.json` 의 PC 만 공유 설정을 저장하고, 끄는 PC(사람이 앞에 있음)가 담당을 넘겨받는다. 저절로 다시 켤 때는 넘겨받지 않는다 (066·084).
- **파일 전체 덮어쓰기 금지**: 켤 때 읽은 설정을 들고 있다 통째로 쓰면 다른 PC 변경이 사라진다(마지막 저장이 이김) → 디스크 것과 합쳐서(`config_merge`) 쓴다 (033).
- **OneDrive 충돌**: 두 PC 가 같은 파일에 쓰다 부딪히면 새 내용이 `config-<PC>-N.json` 사본으로 빠지고 옛 내용이 되돌아온다 → 사본을 흡수(`absorb_conflict_copies`) (065).
- **옛 판이 오래 돌면** 새 규칙을 모른 채 공유 설정을 저장해 망가뜨린다(12-04~12-08 나흘) → 새 판 안내(075)·저절로 다시 켜기(084).
- **소진 기록 `closed_states`**: 공유 설정이라 어느 PC 에서 닫았든 같다. 일시 중지를 본 순간 기록(`note_spent`), `opened` 는 실제로 이어 간 뒤에만(단추 누름·'계속' 보냄) — 창을 여는 순간 적으면 이어 갔는지 모른 채 목록에서 빠짐 (077). 대화를 읽기만 해서 '다시 열림'으로 치면 안 됨 (070).
- 다시 쓸 시각(`pauses.json`)도 공유 폴더에 — PC 별 폴더에 두면 다른 PC 에 안 보임 (ISSUE-새, 11-30).

## 5. 시험·화면 확인
- 시험: `python -m pytest -q`(폴더 안). `conftest.py` 가 Qt 를 offscreen 으로, `automation_log`·상태 기록을 시험 폴더로 돌린다. 매니저는 `test_chrome_profiles_ui._make_manager(tmp_path, monkeypatch)` 로 만든다(설정·pauses 사본, 타이머 멈춤).
- **바깥에 영향 주는 동작은 대역으로**: 메시지 보내기(`type_and_send`)·자동 누르기(`auto_click_once`)·창 닫기(`close_window`)·`subprocess.Popen`(다시 켜기)·`QApplication.quit` 는 바꿔 끼워 기록만. 프로젝트 지침은 '미리보기만'. claude.ai 는 편집 창에서 취소해도 쓴 글이 남는다(되돌린 뒤 취소).
- **원래부터 가끔 실패하는 시험**: `test_read_bg_claude_tab_peek_and_restore`(사람이 치는 중이면 실제 입력을 봐서 실패), `test_config_path…keeps_local_copy`. 이 둘만 실패하면 내 탓이 아니다.
- **매니저 화면 모양**: 교사 창을 찍지 말고 `_make_manager` 로 만든 창을 `widget.grab().save(…)`. **`QT_QPA_FONTDIR=C:/Windows/Fonts` 를 안 주면 한글이 모두 네모**로 나온다 (085).
- **현황판 모양**: `dashboard.json` 주소를 헤드리스 Chrome(`--headless=new --user-data-dir=<임시 폴더> --window-size=1600,9000 --virtual-time-budget=5000 --screenshot=…`)으로 찍는다. 고친 PAGE 는 `/api/state` 를 받아 `DashboardServer(port=0)` 에 `set_state` 로 넣어 같은 방법으로 (078).
- 셸 here-doc 으로 파이썬을 고치면 역슬래시(`\n` 등)가 깨질 수 있다 → 고친 뒤 `python -m py_compile chrome_profiles.py`.
- 교사 PC 에서만 되는 실사용 확인은 `docs/TEACHER_TODO.md` 에 둔다.

## 6. 끝낼 때
- 기능이 바뀌면 `SKILL.md` 사용법 표, 경위는 `ISSUES.md`, 다음에도 쓸 요령은 **이 파일**(맞는 절에 고쳐 넣기) — 같은 커밋에서. 이슈 항목에는 `→ 노하우: KNOWHOW.md §N` 한 줄.
