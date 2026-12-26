# util-chrome-profiles 노하우
> 고치거나 문제를 볼 때 먼저 읽는다. 한 줄 = 규칙 + (→ 자세히 볼 이슈). 왜·경위는 [ISSUES.md](ISSUES.md) 그 번호에서 찾는다. 쓰는 법은 [SKILL.md](SKILL.md). 고쳐 쓴다(같은 것은 합치고 틀린 것은 지움). 60줄 안 — 한 주제가 길어지면 `references/knowhow-<주제>.md` 로 뺀다.
## 선생님이 원하는 모습 — 새 화면·알림을 만들기 전에 읽는다 (승인 12-25 → 231)
1. 누가 · 무엇을 했고 · 내가 할 일은 무엇인지, 이 순서로 짧게 — 답이나 기록을 그대로 붙이지 않는다. 일은 번호만 쓰지 말고 이름과 번호를 같이, 계정보다 그룹·일 중심으로 (→ 128·225·228·232)
2. 할 일은 그 자리에서 누르게, 없으면 없다고 (→ 184·229)
3. 시킨 일은 내 화면을 안 뺏게 (→ 202·209)
4. 여러 개는 한 번에, 자주 쓰면 단축키로 (→ 190·226)
5. 어느 PC에서나 같게, 글자 크기 같은 보기만 PC마다 (→ 182·193)
6. 안 된 것은 내가 찾기 전에 알려 주기 (→ 183·217)
## 0. 시작 전에
- 이슈에 `- **종류**:` 줄을 달고(이름은 `python tools/fix_context.py --kinds util-chrome-profiles`), 세 번째부터는 그 자리만 말고 뿌리를 고친다. **답 판정(끝남·물음·진행 중·새 일)을 고치면 `python reply_cases.py check`** — 전에 잘못 읽은 진짜 답을 모두 다시 돌린다. 새로 잘못 읽은 답은 고치기 전에 `add` 부터 (→ 231)
- 고치는 일 지시서엔 `확인 신호:`(실제로 돌면 남는 automation.log 한 줄) 필수 — 새 기능은 `confirm_signal(issue, text)`(같은 글·10분 거름)로 신호를 남기고 판정은 `confirm_check.py`, 선생님 👀 는 기록·총괄 캡처로 안 되는 것만 (→ 150). `ok` 정규식엔 **성공한 뒤에만 남는 줄만** — 실패 길 줄('누를 단추 없음')을 넣어 125 가 실제론 늘 실패인데 ✅ 였다 (→ 156). 새 `automation_log` 문구 끝에는 `(ISSUE-N)` (→ 151)
- 로컬 PC 작업자만 고친다(`claim_task.py` `LOCAL_ONLY_SKILLS`, 클로드 웹 안 됨). 교사가 매니저를 켜 둔 채 쓰므로 20초마다 모든 창을 읽는다 — 시험 페이지에 '…이후 다시 제공' 문구를 띄우지 말 것, 교사 창은 읽기만.
- 코드: `chrome_profiles.py`(위 도우미 함수, 아래 `Manager`) · `usage_pause`·`dashboard`·`config_merge`·`config_path`·`code_update`·`state_log`·`window_slots`.
- 고친 뒤 켜진 매니저는 30초 손 안 쓰면 새 판으로 다시 켜짐, 바로는 `🔄 다시 켜기` (→ ISSUE-084·086). 작업표시줄 단추 = 앱 ID: `taskbar_id.use_own_button()` 은 QApplication 전, `mark_window` 는 창 띄운 뒤(ID 를 마지막에). 빼면 스킬 실행기와 한 Python 단추로 묶임 (→ 127)
## 1. 문제 보고를 받으면 — 캡처 부탁 전에 기록부터 (교사 결정 12-04)
0. 신고 단축키를 눌렀으면 최신 `reports/<시각>/` 부터(보던 창은 `front.png`) — **신고는 선생님 말과 같은 무게**: 그 기능 log 를 신고 앞뒤 하루치 **성공·실패 수로 세고**(`confirm_check.py --issue N`+실패 문구), 한 줄 성공으로 '정상' 금지(16:36 '이어하기 7초'를 넘겼다가 '기한 지남' 줄줄이를 놓침) (→ 151·175·179).
1. 옛 판인가('다른 PC 에서 만든 기능이 안 된다'도 이것부터): `git reflog --date=iso` 코드 받은 시각 ↔ `chrome_profiles` python 프로세스 `CreationDate`. 2. `python state_log.py --hours 12 --name <창>` / `--at HH:MM`.
3. 이 PC 데이터 폴더 `automation.log`(제목 줄로 찾기, 느림·UI 멈춤 같은 시간 기록은 `timing.log` → 222) · `error.log` · `diagnostics/events.jsonl`(512KB×4라 몇 시간치만).
4. `python dashboard.py state [--json]` — `spent`·`auto_close`·`render_note`. 5. 매니저 트리 글은 `C:\Python313\python.exe` + uiautomation 으로 TreeItem 이름 읽기(읽기만).
- "돌리기 실패 봐줘"·현황에 🤖 줄이 뜨면: `python code_run.py failures` → 까닭을 고치고(자동화가 덜 된 것은 총괄이 그 스킬에서) `done <번호> 메모`. 학생 정보가 있을 수 있어 저장소로 옮기지 않음 (→ ISSUE-230).
- 폴더: 이 PC `내 문서\my-skills-data\util-chrome-profiles\`, 두 PC 공유 `OneDrive\95. 개인\my-skills-data\util-chrome-profiles\`(config·pauses·writer.json).
## 2. 증상 → 먼저 볼 것
| 교사가 하는 말 / 문구 | 대개 까닭 → 볼 것 |
|---|---|
| "세로줄에서 눌렀는데 반응이 없다" | 확인 창이 다른 창 뒤에 뜸 — log '뒤에 뜬 확인 창을 앞으로'가 없으면 `DialogFronter` 가 못 본 것(모달 아닌 창?) (→ 196). 한 PC 에서만 Ctrl+Alt 번호표·Alt 안내가 안 뜨면 `GetAsyncKeyState` 로 늘 눌린 키가 있나 잰다(한/영 0x15) (→ 214) |
| "일시 중지 일괄 닫기가 안 보인다" | 열린 일시 중지 창이 있을 때만 보임(미리보기·작업 탭 둘 다, 단축키 `Ctrl+Alt+W` → 164) + 자동 닫기(공유 설정)가 1분 뒤 닫음 → log '일시 중지 자동 닫기' (→ 079) |
| 작업자가 권한 요청('…을(를) 사용하려고 합니다' · '이 세션에 리포지토리를 추가하려고')에서 멈춤 | '자동 처리' 줄 `권한 요청:` 칸이 '알림만'인가(옛 체크 칸이 꺼져 있었으면 그리 옮겨짐), log '권한 요청' — '직접 확인'이면 범위 밖, 아무 줄도 없으면 문구가 다름(실제 글은 커넥터와 '에서' 사이가 띄고 도구 뒤에 ', 설명'; 12-20 새 꼴 `Claude가 ‘ gitlab ’의 … 도구를 사용하려고` — `_PERM_KO2`) (→ 092·093·171). log '쓰는 중이라 미룸'은 뒤 창이 3초 안 입력일 때만 — 앞 창은 Invoke 라 바로 누름(옛 '앞 창 30초' 규칙이 매니저가 입력하려고 앞으로 가져온 창을 막았음 → 180). 저장소 추가 창은 '항상 허용'이 없어 선생님 저장소만 한 번 허용(→ 106) · 자동 허용 줄이 안 남으면 log '권한 요청 — 쓰는 중이라 미룸·단추 못 찾음·오류·문구 못 읽음'(→ 157) |
| 이어서·소진이 이상함: '몇 개만 뜸' · '기한 지남' · '누를 단추 없음(입력 안 함)' · '직접 이어서 필요' · '전에 소진된 게 안 보인다' · 다 끝난 답 뒤에 '다음'이 감 | [references/knowhow-resume.md](references/knowhow-resume.md) — 사용량으로 끊긴 대화엔 단추가 원래 없다, 그냥 `재시도` 는 절대 안 누름, 입력은 줄 세워 하나씩, 닫을 때·다시 켤 때 기록부터 (→ 156·167·179·188·190·212) |
| 오래 '답하는 중' | 가려진 창 화면 안 고침 / 진짜 먹통 (→ 055·061). 다시 그리게 할 땐 **앞으로 꺼내지 말고 `quiet_view.read`** — 1픽셀만 남겨 맨 위로, 창마다 첫 번째는 `nudge` 가 있어야 그림. 창 순서·가림 같은 것은 대역 시험을 믿지 말고 `CreateDesktop` 숨은 바탕화면의 새 Chrome 으로 잰다 (→ 209) |
| '막힘 — 멈춤·시작 안 함'인데 그 창은 멀쩡함 | 가려진 창의 옛 화면을 읽은 것 — 신고 폴더 `window.png` 가 비었거나 시간 글이 멈췄나. 화면이 '그대로'인 것으로 판정하는 기능은 **판정 전에 `quiet_view` 로 다시 그려** 본다 (→ 217) |
| "코덱스·반중력 수치 맞나?" | 이 PC 도구 밖(앱·다른 PC)에서 썼거나 다시 찬 것은 새로 읽기 전엔 모른다 — 칸 풍선 도움말의 읽은 시각부터, 맞추려면 `python ../util-ai-delegate/delegate.py accounts --refresh`(1분, 사용량 안 듦) (→ util-ai-delegate ISSUE-118·121) |
| 원격을 켰는데 폰에 안 뜸 · 명령 결과가 대화에 안 옴 | 결과: 마지막 줄이 Enter 를 기다리나 — 도는 중과는 **커서 자리**로만 갈림(`shell_result.at_prompt` → 240). 원격: 명령 창이 폴더 신뢰·원격 허용을 묻고 기다리는지 — `python console_text.py <claude.exe 번호>` 로 읽음. 프로세스가 살아 있는 것은 연결된 것이 아님. 답은 선생님이 누름 (→ 216) |
| 닫은 창이 '모름' · 미리보기·글 읽기 멈춤 | 가려진 창 글 0 → log '닫기 전 깨워 읽기' (→ 082) · 최소화·가림 + 브라우저가 그리기 옵션 없이 켜짐 → `render_note` (→ 011·064) |
| 다른 PC 변경·소진 기록이 사라짐 · 설정 칸이 되돌아감 · `config.json` `PermissionError` | OneDrive 충돌 사본 `config-<PC>-N.json`, 옛 판이 오래 돎, 휠로 바뀐 칸 → [references/knowhow-shared-config.md](references/knowhow-shared-config.md) (→ 065·099·102·153·219) |
| 세로줄이 옛 상태·옛 이름을 보임 · '열고 최근 대화로'가 '준비 중' | **아직 안 읽은 동안** 무엇을 보이나부터 — 한 바퀴 40초, 먼저 읽히려면 `scanner.hurry`, 적어 둔 상태는 지금도 맞는지(풀린 소진 등) 따져 쓴다 (→ 243) · `project_start_keys` 안 비워짐 (→ 060) |
| 새 탭 + '페이지를 복원하시겠습니까?'가 남음 · 맡기기 실패를 '로그인 안 됨'으로 | 로그인 문제 아님 — 복구하거나 claude.ai 로 가면 됨. 막 뜬 작은 창의 '복구'는 Chrome 이 무시하는데 Invoke 는 성공(`RESTORE_MIN_AGE`·`RESTORE_VERIFY` 탭 수로 확인). 자동화는 `reach_project` 앞 `settle_restore`, '로그인'은 `claude.ai/login` 을 본 때만(`not_reached_reason`). exit_type 고치기·`--hide-crash-restore-bubble` 은 복구할 탭을 버려 안 씀 (→ 047·060·108). `프로젝트 입력칸에 글을 못 넣음` 이면 신고 묶음의 앞 창부터 — 보내는 몇 초 사이 선생님이 다른 창을 쓰신 것일 수 있다. 글 넣기 전에 멈춘 것은 저절로 다시 보냄(log `맡기기 다시 기다림`·`답 보내기 다시 기다림`) — 보내는 길을 새로 만들면 `retry=True` 로 부르고 `INTERRUPTED` 일 때만 다시 (→ 207) 같은 대화 탭이 자꾸 쌓이면 그 프로필이 '중단한 위치에서 계속하기'(`Secure Preferences` `session.restore_on_startup=1`)인지 — `new_profile.py --folder <폴더>` 로 시작 페이지를 바꿈 (→ 224) |
| 폰으로 깨웠는데 원격이 안 켜짐 · 자다가 엉뚱하게 켜짐 | log `원격: 깨어난 까닭 …` 줄부터. 이 PC 는 까닭에 '네트워크'가 안 적히고 '모름'이 흔해, 30초 손을 안 댔는지를 함께 본다(`phone_wake.py`) (→ 253) |
| '안 잠듦'인데 잠듦 | 매니저가 다시 켜진 시각 바로 뒤인가 — 끄고 켜는 틈 (→ 236·253) |
| 답이 왔는지 모르겠다 · 📩 가 안 사라짐 | '봤다'는 그 창이 두 번 연달아 앞이거나 답 카드로 열었을 때(`track_reply_seen`) (→ 250) |
| 손 안 댔는데 창이 앞으로 옴 · 한 번씩 다른 창으로 왔다갔다 | **매니저가 아닐 수도 있다** — diag 에 그 시각 `background_tab_read` 가 없으면 다른 대화·맡긴 작업자: 앞 창을 1분 적어 창 이름을 알아내고, 대화 기록에서 그 창 번호를 찾는다(12-26 은 공유기 맡긴 작업자와 듀엣 보내기). 매니저면 UIA Select·Invoke → 3절 첫 줄 (→ 014·015). diag `background_tab_read` 가 20초마다면 뒤 탭 엿보기 — `settled` 기억·Claude 탭 앞에 두기가 막는지 (→ 113) |
| `⚠ 그룹: 항목 — 두 곳에서 맡음` 이 이상함 | 실제로 붙잡은 일(상태가 선생님·보류·제안·대기 아님)의 작업자가 둘일 때만 떠야 함 — `python task_board.py <저장소> <항목>` 으로 상태 확인 (→ 087) |
## 3. 창·화면 읽기 (UIA)
- **먼저 공용 정리본 [`docs/knowhow/ui-automation.md`](../../docs/knowhow/ui-automation.md)** — 처음 보는 화면은 `screen_record.py` 로 선생님 한 번 기록 후 짜기, 흔한 이름('닫기'·'추가 옵션'·'인증됨') 페이지 전체 검색 금지, 성공 신호는 성공 뒤에만 생기는 것, ✔ 보고 전 결과 화면 따로 읽기 (→ 155).
- 답 끝 `[할 일]` 묶음이 있으면 그것이 판정의 답(`todo_route.form_left`, 형식은 저장소 `WORKER_START.md`), 늘 `full` 로 읽는다 (→ 246). 답 글은 두 가지: `text`(글 조각만 — 목록 내용·되풀이된 짧은 말이 빠짐, 끝남·물음 판정과 '답이 바뀌었나'용)와 `full`(목록 줄까지 온전, **사람에게 보일 때**). 명령 상자는 이름이 '…코드'인 Group. 끝에 붙는 시각·날짜·'한도의 N%를 사용했습니다'는 판정 전에 뗀다(`_CLOCK_END_RE`). '해줄 일: 없음'처럼 목록 안의 말은 `full` 로 본다. 선생님께 보일 할 일 한 줄은 `ask_line` 에서만 만든다 (→ ISSUE-225·228·229·233). 화면에 보일 답은 `shown_reply`(다시 켜기 직전 것 포함), **저절로 보내는 판단은 `self.replies`**(이번에 새로 읽은 것만) (→ 234). `when` 은 대개 빈칸, 말한 시각은 `text` 끝에만 있다(`group_now.said_at`) (→ 232).
- 끝난 계정인가는 떠 있는 대화만 보고 정하지 않는다 — 대화 목록 맨 위(`recent_tops`, 차례를 바꾸기 전 것)가 다르면 그쪽이 하던 일 (→ 229). 답을 못 읽었으면 작업표의 '완료'로(`board_done`, → 237), 그것도 모르면 '쉼'이 아니라 '아직 못 읽음' (→ 232). 답 끝의 '정해 주세요'가 선생님 일인지는 **누가 물었나(시킨 글)** 까지 보고 정한다. 총괄이 작업자에게 상담을 물을 땐 `상담이라` 라고 적고 답 끝을 `[상태] 상담 답변 완료` · `선생님 확인: 없음` 으로 맺게 한다 — 정할 것은 총괄이 모아 한 번에 여쭌다 (→ 239).
- 프로젝트 고르기: 고정 → 정확한 이름 → 하나만 포함, 모호하면 건너뜀 (→ ISSUE-147).
- **창 전환 원칙(교사 결정, 바꾸지 말 것)**: 3초 안 입력이면 건너뜀(`TYPING_IDLE`), Select·Invoke 뒤엔 쓰던 창을 다시 앞으로(`keep_foreground`). '대상 창이 앞인가'로 사람 사용을 판단하지 말 것 (→ 015). 뒤 탭 엿보기는 한 번 읽은 끝난 대화를 다시 고르지 않고(`peek_settled`, 그 창을 쓰거나 `activate` 하면 지움), 손 뗀 1분 뒤 Claude 탭을 앞에 두어 엿볼 일을 없앤다 (→ 113). `user_idle_seconds` 는 매니저가 누른 키를 빼고 셈 (→ 063).
- **시킨 일은 화면을 안 뺏는다**(방법 모음: [quiet-window.md](../../docs/knowhow/quiet-window.md)): 손을 20초(`QUIET_IDLE`) 뗐을 때만·최대 30분, 끝나면 쓰던 창으로. 직접 쓴 답·직접 누른 열기는 그대로 빠르게 앞에(3초) — 답 카드와 시킨 일이 같은 `send_queue` 줄을 쓰므로 `quiet_urls` 로 가른다. 창을 뒤에서 열기는 `open_profiles(quiet=True)`→`_watch_quiet_launch`(저절로 앞에 온 것과 사람이 고른 것은 `user_picked_window` 로 가름). 창을 여는 길을 새로 만들면 `quiet_launch` 에 넣을지 정한다 · 막힌 창 알림: 판정은 `stuck_watch` 에만, 단추는 **개수로 자르지 않는다**(앞쪽은 브라우저·왼쪽 목록), `page_url` 글엔 `https://` 가 없다, 보낸 뒤 읽은 상태(`read_at`)만 믿는다. `TextScanner` 한 바퀴는 창 30개에 60~88초(타이머 20초와 다름) — 빨리 알아야 하는 것은 그 창만 따로 읽는다(`StuckReader`) · 창 번호가 열쇠인 dict 는 `Signal(object)` 로 보낸다 — `Signal(dict)` 는 빈 `{}` 로 도착한다 (→ 202).
- 최소화 창은 안 그림, 다른 프로그램에 가려진 창은 그리기 멈춤 (→ 011). 그리기 옵션은 브라우저 본체가 처음 켜질 때만 먹음 — '백그라운드 앱 계속 실행'·'시작 부스트' 끄기 (→ 064). 옵션이 있어도 가려진 창은 메시지 글이 빌 수 있음(`unpainted_chat`) — 빈 읽기로 앞 기록을 덮지 말 것 (→ 056·082). 같은 User Data 프로필은 한 프로세스 — 프로세스로 창↔프로필 구분 못 함 (→ 000).
- claude.ai UIA: `응답 중지`·`지침 저장`·article `N개 메시지 중 M번째`, 업그레이드 팝업은 aria-modal (실제로 읽어 보고 짤 것). 긴 글(3,400자)을 붙이면 입력칸이 아니라 첨부 카드로 들어가 칸만 읽으면 실패로 보인다(→ 215). 명령 창 글은 `TermControl` 의 TextPattern 으로 설치 없이 읽힌다 — 접힌 줄은 이어져 오고 줄 끝은 빈칸으로 채워짐, 앞에 있는 탭만, 권한이 낮으면 못 읽음 (→ 191).
- 주소 넣기는 주소창 글을 확인하고 (Ctrl+L 뒤 '모두 고르기' 풀림, → 063). `chrome://` 는 명령줄로 안 열림, 꺼진 프로필 `Preferences` 고침은 동기화로 되돌아감 (→ 076).
- 탭 닫기는 대상·개수를 보여 주고 확인, 닫기 직전 다시 읽어 다르면 건너뜀. 글 보내기는 Enter 로 끝내지 말고 보내기 단추(`메시지 보내기`)가 남았나 확인 (`confirm_sent`, → 104). 파일 첨부는 파일 선택 창 말고 클립보드 파일 목록(CF_HDROP)+Ctrl+V, 칩 '<이름> 삭제' 로 확인 (`attach_files`, → 105) — claude.ai 가 이름을 바꾼다(괄호 빠짐, 사진 앞 숫자) → `chip_matches`(→ 107). 파일은 붙고 글이 안 들어갔으면 `reply` 를 파일 없이 다시 — 칩은 남아 같이 감. 새 대화는 `new_chat` 에 `project` 를 주면 그 프로젝트로(→ 110). 현황판 요청에 새 칸을 더하면 `dashboard.py` 에도 — 아는 칸만 넘긴다(→ 105).
- 새 프로필 만들기·첫 설정은 [references/knowhow-new-profile.md](references/knowhow-new-profile.md) — 창을 하나씩 앞으로 가져오므로 선생님이 PC 를 안 쓸 때만, 구글 로그인·커넥터·번호 그림 (→ 109·124·135·155)
- Gemini(9223)·ChatGPT(9224) 웹 자동화는 [references/knowhow-web-ai.md](references/knowhow-web-ai.md) — 로그인·첨부·그림 저장·하루 한도 (→ 114·115·116·117·170)
## 4. 두 PC·공유 설정
- 공유 설정 요령은 [references/knowhow-shared-config.md](references/knowhow-shared-config.md). 꼭 지킬 것: 못 읽은 것은 '비었음'이 아니라 '모름', 통째로 덮어쓰지 말고 `config_merge`, 폴더 주소를 그대로 적지 않기(`portable_shell_folder`), 새 선택 상자·숫자 칸은 `guard_wheel` (→ 033·100·189·219·220)
- 현황판 상태(`/api/state`)는 작업반장·군영이 읽는다 — 카드·그룹 필드(그룹 `board` 작업표 요약 포함, → 089) 이름을 바꾸면 `util-worker-foreman`·`personal-samguk-camp` 도. 새 묶음은 `task_history` 한 필드로 분리(→ 119). 90% 경고(`pause_of`)는 일시 중지가 아님(`is_hard_pause` 로 구분) (→ 087) — 띠 `side_bar.is_stopped` 도 같은 뜻, 띠 표시 고르기는 소진이 맨 먼저(제목 낱말로 🔍 에 숨지 않게) (→ 166). 띠 줄 끌어 놓기는 띠 순서를 따로 두지 않고 트리 줄을 옮김(`move_profile_order` → `after_drop`), 끄는 동안 3초 다시 그리기 미룸 (→ 173).
- 지금 하는 대화가 엉뚱함: 열기만 한 것은 작업 변경이 아님. 활동 시각 = 답하는 중·새 글이면 지금, 아니면 화면 마지막 메시지 시각('1시간 전'→넉넉히 2시간 전, `work_chats.last_activity`) — 기록보다 늦을 때만 바꿈(`is_newer`). 표시는 `viewing_other`(창이 다른 대화면 작업 대화 제목·상태 + 👁). PC별 JSON 합침 (→ 131).
## 5. 시험·확인
- **여럿이 나눠 고친 뒤엔 합친 것으로 전체를 돌린다**: 작업자는 자기 시험만 돌린다. 249~253 은 각자 통과했는데 합치니 일곱이 깨졌다(대역에 새 이름이 없음 4, 쓰기를 뒤 스레드로 옮김 3). 파일을 네 묶음으로 나눠 동시에 돌리면 3분 반 (→ 252). **대역은 진짜 꼴로**: 이름·모양이 진짜와 다르면 시험은 통과하고 진짜는 멈춘다(두 칸/세 칸 → 매 바퀴 멈춤 252, `185`/`185 (이메일)` → 늘 못 찾음 254, 입력칸이 지우는 ``` → 한 번도 안 보냄 256). 올리기 전 진짜 `Manager` 에 진짜 설정 사본을 넣어 한 번 돌린다
- 기다리느라 시험에서 `processEvents` 를 돌리면 매니저의 다른 일까지 끼어든다 → 끝난 일의 함수를 직접 불러 준다. 1초 아래 속도 시험은 평균 말고 가장 빠른 바퀴로 (→ 252)
- 대신 확인(`check_runner`)은 `main()` 에서만 켬 — 시험·`Manager()` 만 만들 때는 None. 시험 파일 약속·새로 만들기는 `skills/_shared/teacher_check.py` 머리글 (→ ISSUE-227). `Fatal Python error: Aborted` 로 죽으면 뒤 스레드의 청소부터 의심 — **청소(gc)는 화면 스레드에서만**(`main_gc.py`) (→ 235). 답의 '못 해 봤다' 문장을 반중력이 해 보는 것은 `trial.py` — 고르는 말·빼는 말은 진짜 답으로 `test_trial.py` 에 더한다 (→ 241). 이 PC 에서 이어받은 일은 `python handoff_pc.py list` 로 보고 diff·화면을 검토해 총괄이 올린 뒤 `done` (→ 242).
- `python -m pytest -q`(매니저는 `_make_manager`, 보내기·누르기·닫기·`Popen`·`quit`·`py_compile` 은 대역/문법 확인, `QMenu.exec` 는 `cp.QMenu` 서브클래스 대역). 가끔 실패: `test_read_bg_claude_tab_peek_and_restore`(치는 중이면). 시험은 다 통과했는데 `Fatal Python error: Aborted` 면 닫기만 한 창이 쌓인 것 — `conftest.py` 가 끝에 지움, 통과는 글이 아니라 **종료 코드**로(`| tail` 이 가린다) (→ 208). 교사 화면에 '계정1·계정2' 알림이 뜨면 시험이 진짜 매니저를 띄운 것 — offscreen (→ 062). 시험에 쓰는 답 글은 짐작하지 말고 실제로 읽은 것을 그대로. 새 판이 켜지면 `dashboard.py state --json` 을 막 켠 직후·다 읽은 뒤 두 번 본다 (→ 232).
- 느림·화면 멈춤, 트리·작업 탭·제목 자동 변경, 세로줄·작업표시줄·단축키·전원은 [references/knowhow-manager-ui.md](references/knowhow-manager-ui.md). 꼭 지킬 것: **화면 스레드에서 UIA·git·`time.sleep` 금지**(읽기는 `BackgroundCall`, 창을 꺼내 글 넣기는 `off_ui.run`·그 안의 화면 것은 `off_ui.on_ui`), 알림은 소리 없이(`notify`), 단축키를 바꾸면 `README.md` 표·`side_bar.HOTKEY_LABELS` 도, 모양은 offscreen `grab()` 으로 (→ 085·144·152·181·201·205·223·244)
