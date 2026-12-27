> **교사 PC 총괄(Claude Code)이 직접 맡긴 일.** `AGENTS.md`·`docs/WORKER_GUIDE.md` 절차(claim_task·가지·PR)는 해당 없음 — 읽지 않는다. 커밋·푸시하지 않는다. 지금 폴더(git worktree)에서만 고친다. 파일은 UTF-8(BOM 없이), 한글을 `\uXXXX`·`???` 로 쓰지 않는다. `rg` 없음 — `git grep -n`. `chrome_profiles.py` 는 18,000줄이니 80줄씩만 읽는다.
> **끝 조건이 통과할 때까지 멈추지 않는다.** 진짜 매니저를 켜거나 실제 창·진짜 설정을 건드리지 않는다(대역 시험만). 관계없는 주석·문구는 그대로 둔다. 화면 스레드에서 `time.sleep` 으로 기다리지 않는다.
> 작업 자리: `skills/util-chrome-profiles/`

# ISSUE-202 조각 2 — 시킨 일이 선생님 화면을 뺏지 않게

## 선생님 말 (12-24)
"화면 안뺏고 시키면 좋겠는데" · (3분 뒤) "176 다시 창 가져갔음"

## 확인된 사실 (12-24 06:08~06:12, 작업반장 `foreman.py send` 로 176 에 새 대화 하나 맡김)
1. **열 때**: 현황판 `open` → `open_profiles` → `launch_next` 가 브라우저를 그냥 띄운다. 쓰던 창을 기억하지도 되돌리지도 않는다.
2. **보낼 때**: `run_assign` 은 `reach_project`·`type_and_send` 로 창을 앞에 두고 붙여넣은 뒤 **되돌리지 않는다**(`reply_from_dashboard` 는 `keep_foreground(previous)` 를 한다). 진행 창(`self.progress`)도 앞에 뜬다.
3. **보낸 뒤**: 답이 시작되고 90초 뒤 `check_pending_assign` 이 `rename_chat_from_dashboard` 로 대화 이름을 바꾸며 또 앞으로 온다. 이름이 안 맞으면 세 번까지. 이것이 06:12 의 두 번째다.
4. `when_idle` 은 3초(`TYPING_IDLE`)만 손을 떼도 시작하고, 60초 안에 틈이 없으면 **일을 버린다**(이틀 새 '유휴 대기 건너뜀' 8번).

## 원칙
- **사람이 그 자리에서 직접 누른 것**(매니저·세로줄·현황판에서 창 열기, 창 앞으로, ✎ 이름 바꾸기)은 지금 그대로 앞에 온다.
- **시킨 일의 뒤처리·자동으로 도는 것**은 조용히: 창을 뒤에서 열고, 꼭 앞이 필요한 순간은 손을 뗐을 때만 잠깐, 끝나면 반드시 쓰던 창으로.

## 고칠 것
### A. 조용히 열기
- `self.quiet_launch: set[str]` — 조용히 열 계정. `open_profiles(..., quiet=False)` 인자를 더해 넣는다. quiet 이면 이미 열린 창이 있어도 `activate` 하지 않는다.
- quiet 으로 여는 곳: 한 줄로 시키기(`assign_line_send`), 잇기(`_fire_chain` 이 창을 열 때), 저절로 이어서(`resume_spent(auto=True)`), 현황판 `open`·`open_chat` 요청에 `quiet` 가 참일 때. `dashboard.py` 가 `quiet` 를 받아 넘기게 하고 `../util-worker-foreman/foreman.py` 의 `open` 요청(939행 근처)과 그 밖의 여는 요청에 `"quiet": True` 를 붙인다.
- `launch_next` 에서 quiet 계정이면: 띄우기 직전의 앞 창과 그때의 창 목록을 기억 → `QTimer` 100ms 간격, 최대 20초로 **그 계정의 새 창**을 찾는다 → 보이면 `SetWindowPos(HWND_BOTTOM, SWP_NOMOVE|SWP_NOSIZE|SWP_NOACTIVATE)` 로 맨 뒤에 두고, 지금 앞 창이 바로 그 새 창일 때만 `keep_foreground(previous)`. 앞 창이 이미 다른 창이면(사람이 옮겨 감) 건드리지 않는다. 새 창이 뜬 뒤 1.5초 동안 다시 앞으로 오면 한 번 더 되돌린다.
- 한 번 되돌린 뒤 사람이 그 창을 눌러 앞에 두면 다시 뒤로 보내지 않는다.

### B. 손을 뗐을 때만
- `when_idle` 에 `max_wait=60`(초)과 `on_giveup=None` 인자를 더한다. 기본값의 동작·문구는 그대로.
- 시킨 일(현황판 `new_chat`·`assign`, `_pump_assign_queue`, 보내기 줄 `send_queue` 의 `IDLE_SECONDS`)은 `QUIET_IDLE = 20` 초 손을 뗐을 때 시작하고 30분까지 기다린다. 못 하면 글을 버리지 않고 지금 있는 길(할 일로 되돌리기·실패 알림)로.
- 세로줄 답 카드에서 선생님이 **직접 써서 보내는 답**은 지금처럼 빠르게(3초) 둔다 — 두 줄이 같은 상수를 쓰면 나눈다.

### C. 보낼 때
- `run_assign` 이 시작할 때 앞 창을 기억하고 `finally` 에서 `keep_foreground(previous)`. 넣기만 하고 선생님이 보내야 하는 경우(`send=False`)는 지금처럼 앞에 둔다.
- 시킨 일이면 진행 창을 만들지 않고 현황판 줄만 남긴다. `progress` 를 받는 함수가 None 을 받는지 확인하고 `self.pump(None, …)` 이 안 깨지게.

### D. 이름 바꾸기
- `check_pending_assign` 의 이름 바꾸기는 60초 이상 손을 뗐을 때만, 10분 안에 틈이 없으면 **조용히 그만둔다**(항목 묶기 `chat_items` 는 이미 됐으니 실패가 아님). 다시 하기는 세 번 → 한 번 더까지만.
- 이름을 바꾼 뒤에도 쓰던 창으로 되돌린다(`run_in_claude_tab` 이 이미 그 탭이면 되돌리지 않는 길이 있는지 확인).

### E. 숫자
- 자동으로 앞에 온 것마다 되돌린 뒤 한 줄: `automation_log("화면 앞 (ISSUE-202)", ["<열기|보내기|이름> <계정> N.N초"])`. 계정은 메일 없는 이름.
- `confirm_check.py` 201 아래에 202: ok = `확인 신호 — 조용히 엶: .+ \(ISSUE-202\)`(새 창을 뒤에 두고 쓰던 창이 앞인 것을 **확인한 뒤에만** `confirm_signal(202, …)`), bad = `화면 앞 \(ISSUE-202\)\s+\S+ .+ ([3-9]|\d{2,})\.\d초` 를 옆 항목 모양에 맞춰.

### F. 기록
- `ISSUES.md` 진행 중 맨 위에 ISSUE-202(선생님 말·본 것·원인·고친 것·시험·확인 신호·`→ 노하우: KNOWHOW.md §3`). 맡은 쪽이 경위와 노하우를 직접 적고 총괄이 점검한다.

## 시험 `test_quiet_open.py` (이 이름 그대로, 창 함수는 대역)
`test_quiet_launch_goes_behind_and_returns_front`, `test_user_moved_to_other_window_is_left_alone`, `test_user_click_open_still_comes_front`, `test_quiet_open_does_not_activate_existing_window`, `test_foreman_open_is_quiet`, `test_dashboard_click_open_is_not_quiet`, `test_run_assign_returns_to_previous_window`, `test_run_assign_returns_even_on_error`, `test_insert_only_stays_front`, `test_when_idle_long_wait_keeps_text`, `test_when_idle_default_unchanged`, `test_rename_waits_for_long_idle_and_gives_up_quietly`, `test_answer_card_reply_still_fast`, `test_quiet_window_never_shows_up`

## 끝 조건
`python -m pytest -q test_quiet_open.py test_send_queue.py` 와 `python -m pytest -q test_chrome_profiles_ui.py -k "assign or launch or rename or idle or open"` 통과(없는 파일은 빼고), `../util-worker-foreman` 의 `python -m pytest -q test_foreman.py` 에 새 실패 없음. 위 이름이 모두 있음. 끝에 바꾼 함수와 못 한 것.
