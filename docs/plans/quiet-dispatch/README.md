# 화면 안 뺏고 시키기 + 막히면 알리기 (ISSUE-202) — 이어서 할 곳 (2026-12-24 07:05, 집 PC)

선생님 말: "화면 안뺏고 시키면 좋겠는데" · "화면 안뺏으면 나는 모르는 문제 상황(새로운 타입의 화면으로 권한 요청…)을 잘 해결해야될듯" · "반중력이나 다른 쓸만한 애들도 써도 되고"

**조용히 열기는 12-24 07:29 실제로 확인됨**(새 창이 앞에 0.34초, 보내기는 9.5초 뒤 쓰던 창으로) — 이제 `foreman.py send` 로 웹 작업자에게 맡겨도 된다. 선생님이 손을 20초 뗐을 때 나간다.

| 조각 | 일 | 상태 |
|---|---|---|
| 1 | 막힘 판정 규칙 `stuck_watch.py` | 됨. main |
| 2 | 시킨 일이 화면을 안 뺏게 [p2-quiet.md](p2-quiet.md) | **main 에 올림(12-24 07:03, `8c941481`)**. 총괄 검토에서 6가지 고침(ISSUES ISSUE-202). 실제 확인은 아직 |
| 3 | 막힌 창을 세로줄 맨 위에 [p3-stuck-wiring.md](p3-stuck-wiring.md) | **main 에 올림(12-24, `d6ce5ef5`)**. 총괄 검토에서 9가지 고침(ISSUES ISSUE-202). 실제 확인은 아직 |

작업 폴더: `Documents\GitHub\my-skills-wt-202`(집 PC. 다른 PC 는 가지 `task/202-quiet-open` 을 받아 새 작업 폴더로)

## 이어서 하기 — 막힘 알림 실제 확인만 남음 (12-24 07:55)
- 첫 확인(07:43)에서 알림이 **안 떴다**. 원인 둘을 고쳐 `d73f99a3` 로 main 에 올림(시킨 창만 20초마다 읽는 `StuckReader`, ISSUES ISSUE-202 마지막 줄). 고친 판으로는 아직 확인 못 함.
1. 매니저가 07:50 뒤에 다시 켜졌나 본다(automation.log '다시 켜기'). 안 켜졌으면 선생님께 '🔄 새 판으로 다시 켜기' 부탁.
2. 선생님이 손을 떼실 때: `my-skills` 폴더에서 `C:\Python313\python.exe "%USERPROFILE%\Documents\my-skills-data\util-chrome-profiles\live-tests\stuck_live2.py" 1798066140` 를 배경으로. 새 판과 손 뗌(20초)을 스스로 기다렸다가 3분쯤 돈다. 179 의 '창 열기 확인' 대화가 열려 있어야 한다. 앞 세션이 걸어 둔 것이 아직 돌고 있으면(python 프로세스 `stuck_live2.py`) 또 켜지 않는다.
   - 봐야 할 것: '막힘 알림: {…}' 이 뜸 · 세로줄 `🧱 179` · 창이 앞으로 안 옴(False) · 단추 눌린 횟수 0 · 치운 뒤 막힘 [].
3. 되면 ISSUES 에 실제 확인을 적고 작업 폴더 `my-skills-wt-202` 와 가지를 치운다. 안 되면 `reports/<시각>-stuck/`·`state/stuck_watch.json`·diagnostics `stuck_reader` 부터.

시험은 `C:\Python313\python.exe` 로 나눠서 동시에. 속도 시험 둘(`test_monitor_skips_…`·`test_task_tab_cache_…`)은 따로. 시험이 다 통과한 뒤 끝나면서 비정상 종료 코드가 가끔 나는 것은 원래 있던 것(main 도 같음).

## 같은 날 끝난 것 (모두 main)
- ISSUE-201 매니저 화면 멈춤(코덱스). 실제 확인 남음: 새 판으로 켜진 뒤 automation.log 'monitor 단계' 줄에 `현황판` 칸이 있으면 새 판이고, 그 뒤 `창 동기화` 200ms 넘는 줄이 없어야 한다. `confirm_check --issue 201` 은 날짜로만 세서 12-24 아침 옛 줄까지 bad 로 센다.
- T77 진도 쓰기 잠금(안티그래비티), PR #293·#294·#295, 수업 비서 신고·제안 뒷손질(단축키 `Ctrl+Alt+G`).
- 치울 것: 작업 폴더 `my-skills-wt-201`·`my-skills-wt-fb`(다 올림).

## 배운 것
- 시험 16개가 다 통과한 막힘 규칙이 실제 창 29개의 단추 이름에서는 거짓 막힘을 냈다('깃허브 연결 확인 추가 옵션'). 화면 글자로 판정하는 규칙은 **실제 창을 읽기만 해서 한 번 맞춰 본다**.
- 창이 앞에 오는 길은 셋이었다: 열기(`launch_next`), 보내기(`run_assign`), 90초 뒤 이름 바꾸기(`check_pending_assign`).
