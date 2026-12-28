# teacherlesson-assistant 노하우

> 고치거나 문제를 볼 때 먼저 읽는다. 한 줄 = 규칙 + (→ 자세히 볼 이슈). 왜·경위는 [ISSUES.md](ISSUES.md) 그 번호에서. 쓰는 법은 [SKILL.md](SKILL.md), 코드 자리는 [README.md](README.md) '고칠 때 볼 곳'.
> 고쳐 쓴다(같은 것은 합치고 틀린 것은 지움). 60줄 안.

## 1. 막힌 모습 → 까닭 → 할 일
| 막힌 모습 | 까닭 | 할 일 |
|---|---|---|
| 고쳐서 올렸는데 화면에서 일부만 됨, 새 `.js` 가 404 | `web/` 은 요청마다 새로 읽지만 서버 코드는 켤 때 것 | `http://127.0.0.1:5180/api/version` 부터 본다. 보통은 60초 손을 안 쓰면 스스로 새 판이 된다. `self_update.supervise` 를 고친 날만 손으로 껐다 켠다 (→ 061) |
| 시험은 통과하는데 진짜 키보드로는 단축키가 안 먹음 | 윈도우는 두 번째 Shift 를 `repeat: true` 로 주고, 키보드에 따라 오른쪽 Shift 의 `code` 가 비거나 이상한 값·`location` 없음(`?`)으로 올 수 있음. 신호 0개 시험은 '안 열림'으로 통과해 버림 | 실제 창의 `getKeyDebug()` 를 CDP 로 읽으면 바로 앎. `ShiftUnknown`(`?`)도 한쪽처럼 다루고, `checks/shift_real_keys.py` 는 글자 키(`A`) 신호부터 확인(안 오면 종료 코드 2) (→ 063) |
| `QR 코드를 만들지 못했어요` · `ModuleNotFoundError` · 건너뛴 시험 | 그 PC 파이썬에 부품이 없어 **기능이 진짜로 안 되는 것** | '전부터 안 되던 시험'으로 넘기지 않는다. 데이터 폴더 `deps.log` 를 보고, 깐 뒤 눌러 본다 (→ 065) |
| 이 PC 에서는 켜지는데 다른 PC 에서는 안 켜짐 | 새로 `import` 한 부품이 이 PC 에만 있음(`psutil` 이 그럴 뻔) | `requirements.txt` 와 `deps.py` 의 `BROKEN` 에 적고 `checks/clean_python.py on`·`off` 로 텅 빈 파이썬에서 켜 본다 (→ 065) |
| `winget` 으로 깔았는데 켜 둔 수업 비서가 못 찾음 | 켜져 있던 프로그램은 옛 PATH 를 씀 | 데이터 폴더 `config.json` 에 전체 경로(`%LOCALAPPDATA%` 꼴은 못 읽음). 여러 PC 에서 쓸 것은 처음부터 파이썬 부품으로 (→ 065) |
| 크롬 점검이 `TimeoutError: timed out` | 시험 여러 개와 함께 돌려 3초 제한에 걸림 | 그것만 따로 한 번 더 |
| 시험이 가끔 `[WinError 10053]` | 가짜 서버가 보낸 내용을 안 읽고 답하고 끊음 | 가짜 서버가 `Content-Length` 만큼 읽은 뒤 답하게 (→ 065) |
| POSIX child 가 지정 PID 가 살아 있는데 일찍 끝남 | `getppid()` 는 실제 부모만 확인하고 `--parent-pid` 와 다를 수 있음 | 받은 PID 를 `os.kill(pid, 0)` 으로 감시 (→ ISSUE-066) |
| 월별·주간·하루 교시 수가 안 맞거나 차시 없는 과목이 빠짐 | 진도표에는 차시가 있는 교시만 있음(시간표와 진도는 따로) | 빈 교시는 `timetable.py` 한 곳에서만 채움. 화면마다 따로 채우지 말 것 (→ ISSUE-067) |
| 깨진 `changes.json` 을 빈 목록으로 읽은 뒤 저장해 옛 기록이 다 사라짐 | 화면 표시용 `load_changes()` 를 쓰기 경로에도 씀 | 쓰기·되돌리기 전에는 `load_changes_strict()` 로 읽고 실패하면 멈춤 (→ ISSUE-067) |

## 2. 새 상태를 만들 때 (빠뜨리면 선생님이 쓰던 것이 사라짐)
- 안 보낸 녹음·저장 못 한 글 → `web/update.js` 의 `suHardReason` 에 더한다. 안 그러면 새 판으로 바뀌며 사라진다 (→ 062)
- 저절로 바뀌거나 창이 닫히면 안 되는 일(녹음·단계 진행) → `suBusyReason` 과 서버의 `Updater.blocker` 에 더한다. 창은 하나만 남아서(`web/single.js`) 여기 없으면 옛 창이 그대로 닫힌다 (→ 061·064)
- 켜 둔 창을 다시 쓴다 → '켤 때 한 번'만 하는 일은 `update.js` 의 `onFocus` 에도 필요한지 본다. 밤새 켜 두면 어제 날짜가 남는다 (→ 064)

## 3. 화면·단축키
- 새 단축키는 `web/keys.js` 묶음에 `addShortcut('KeyX', 이름, 함수)` 로. `Ctrl`·`Alt` 조합은 만들지 않는다(크롬·PC 전역 단축키와 겹침, 교사 요청 2026-12-25).
- '실패해도 말이 없음'은 화면마다 고치지 말고 `post()` 한 곳에서 잡는다 (→ 062)
- 신고·제안은 `feedback.py`·`web/feedback.js` 쪽을 고친다. `assistant_server.py`·`index.html` 에는 잇는 줄만 둔다.
- 화면이 보내는 값은 `feedback.clean_client` 의 **허용 목록**만 받는다. 메모·이름이 섞이는 칸은 넣지 않는다 → 시험 `tests/test_feedback.py`.

## 4. 시험·확인 (하나씩)
`…_click` 은 저장소 맨 위에서 `C:\Python313\python.exe skills/_shared/teacher_check.py run <이름>`, `.py` 로 적은 것은 이 폴더에서 바로.

| 고친 것 | 돌릴 것 |
|---|---|
| 화면(교시·완료·저장 실패·복사) | `class_click` — 진도표에는 안 씀. 두 번 눌림은 이것만 잡았다 (→ 062) |
| 신고·제안 | `feedback_click` |
| 새 판으로 바뀌기 | `restart_click` |
| 켜기·창 하나만 | `single_click` |
| 단축키 | `checks/shift_real_keys.py` — 진짜 키를 누르니 선생님이 PC 를 안 쓰실 때 |
| 부품·켜는 길(`main`·`takeover`) | `checks/clean_python.py on`·`off` |
