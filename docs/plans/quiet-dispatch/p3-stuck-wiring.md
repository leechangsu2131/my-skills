> **교사 PC 총괄(Claude Code)이 직접 맡긴 일.** `AGENTS.md`·`docs/WORKER_GUIDE.md` 절차(claim_task·가지·PR)는 해당 없음 — 읽지 않는다. 커밋·푸시하지 않는다. 지금 폴더(git worktree)에서만 고친다. 파일은 UTF-8(BOM 없이), 한글을 `\uXXXX`·`???` 로 쓰지 않는다. `rg` 없음 — `git grep -n`. `chrome_profiles.py` 는 18,000줄이니 80줄씩만 읽는다.
> **끝 조건이 통과할 때까지 멈추지 않는다.** 진짜 매니저를 켜거나 실제 창·진짜 설정을 건드리지 않는다(대역 시험만). 관계없는 주석·문구는 그대로 둔다. 화면 스레드에서 `time.sleep` 으로 기다리지 않는다.
> 작업 자리: `skills/util-chrome-profiles/`

# ISSUE-202 조각 3 — 뒤에서 막힌 창을 알아채 세로줄 맨 위에

## 선생님 말 (12-24)
"화면 안뺏으면 나는 모르는 문제 상황 (새로운 타입의 화면으로 권한 요청을 한다던지...)을 잘 해결해야될듯"

## 이미 있는 것
- `stuck_watch.py`(조각 1): `Snapshot`·`Watch.update`·`signature`·`SeenKinds`. 판정은 여기서만 한다. 먼저 읽는다.
- `failure_watch.py`: 세로줄 맨 위 붉은 줄(`side_bar._refresh_failure_rows`)에 올라가는 실패 모음.
- `capture_bits(hwnd)`: 가려진 창도 찍는 PrintWindow. `TextScanner` 가 20초마다 창 글을 읽고 `try_allow` 가 아는 권한 창을 누른다. `_permission_allow_buttons` 는 '허용' 단추만 읽는다.
- 자동 신고(`_auto_report_new_failures`)는 **맨 앞 창**만 찍고 기능마다 하루 한 번이라, 뒤에서 막힌 창의 모습이 안 남는다.

## 고칠 것
1. **지켜볼 창**: 매니저가 글을 보낸 창(맡기기·답 보내기·잇기·저절로 이어서가 '성공' 한 때)마다 `Watch` 하나. 창이 끝나거나(`done`) 3시간이 지나면 뺀다. 사람이 직접 쓰는 창은 지켜보지 않는다.
2. **읽기**: 이미 도는 읽기 스레드의 결과를 쓴다. 단추 이름은 지켜보는 창만, 그 스레드에서 읽는다(최대 30개, 화면 스레드에서 UIA 금지). 아는 권한 창이면 `known_prompt=True`.
3. **막히면**: ① `failure_watch` 에 기능 `막힘` 으로 — 글은 `why`, 이름은 계정. 나아지거나 끝나면 저절로 지운다. ② `reports/<시각>-stuck/` 에 **그 창**의 `window.png`(`capture_bits`)와 `info.json`(종류·단추·sig·호스트와 경로 첫 마디·상태. 대화 본문은 넣지 않음). 같은 sig 는 `SeenKinds` 로 7일에 한 번, 그래도 세로줄 줄은 매번. ③ `automation_log("막힘 — <종류> (ISSUE-202)", ["<계정> — <why> | 단추: …"])`, 같은 창·같은 sig 는 10분에 한 번. ④ 새 유형이면 알림(`notify`) 한 번 — 창은 앞으로 가져오지 않는다.
   - 파일 쓰기와 캡처는 화면 스레드 밖에서. 최근 20개만 남기는 지금 규칙에 `-stuck` 도 들어가게.
4. **누르지 않는다**: 모르는 단추를 매니저가 누르는 코드를 만들지 않는다. 세로줄의 막힘 줄을 선생님이 누르면 그 창을 앞으로(직접 누른 것이니 앞에 와도 됨). 오른쪽 클릭 메뉴 '알았음' 은 그대로.
5. **작업반장·총괄도 보게**: `dashboard_state()` 에 `stuck: [{key, name, kind, why, buttons, since, report}]`. `../util-worker-foreman/foreman.py` 의 `brief` 맨 위와 `wait` 결과에 `🧱 막힘` 줄, `wait` 는 지켜보던 작업자가 막히면 바로 끝나 알린다.
6. **잘못 세는 것**: `try_allow` 의 '문구 못 읽음' 이 커넥터 설정 화면(글에 `항상 허용 승인 필요 차단됨`)을 38번 셌다 — 그 화면이면 세지 않는다.
7. 매니저가 다시 켜져도 지켜보기가 이어지게 `state/stuck_watch.json`(계정·보낸 시각·대화 주소)과 `SeenKinds` 를 저장·복원. 깨진 파일이면 빈 것으로 시작하고 매니저는 그대로 뜬다.
8. `ISSUES.md` ISSUE-202 에 조각 3 을 덧붙이고 `confirm_check.py` 202 의 ok 에 `막힘 — .+ \(ISSUE-202\)` 를 더한다.

## 시험 `test_stuck_wiring.py` (이 이름 그대로)
`test_sent_window_is_watched`, `test_user_window_is_not_watched`, `test_unknown_dialog_goes_to_side_bar`, `test_unknown_button_is_never_pressed`, `test_known_permission_not_reported`, `test_report_has_that_window_not_front`, `test_report_has_no_chat_body`, `test_recovered_window_clears_line`, `test_same_kind_one_report`, `test_connector_settings_not_counted`, `test_click_brings_window_front`, `test_foreman_brief_and_wait_show_stuck`, `test_restart_keeps_watching`, `test_broken_state_file`

## 끝 조건
`python -m pytest -q test_stuck_wiring.py test_stuck_watch.py test_failure_watch.py test_quiet_open.py` 와 `../util-worker-foreman` 의 `python -m pytest -q test_foreman.py` 에 새 실패 없음. 위 이름이 모두 있음. 끝에 바꾼 함수와 못 한 것.
