# 화면 안 뺏고 시키기 + 막히면 알리기 (ISSUE-202) — 이어서 할 곳 (2026-12-24 07:05, 집 PC)

선생님 말: "화면 안뺏고 시키면 좋겠는데" · "화면 안뺏으면 나는 모르는 문제 상황(새로운 타입의 화면으로 권한 요청…)을 잘 해결해야될듯" · "반중력이나 다른 쓸만한 애들도 써도 되고"

**이 일이 끝나 실제로 확인될 때까지 `foreman.py send` 등 크롬 창을 여는 방식으로 웹 작업자에게 맡기지 않는다.** 코덱스·안티그래비티(`delegate.py`)로만.

| 조각 | 일 | 상태 |
|---|---|---|
| 1 | 막힘 판정 규칙 `stuck_watch.py` | 됨. main |
| 2 | 시킨 일이 화면을 안 뺏게 [p2-quiet.md](p2-quiet.md) | **main 에 올림(12-24 07:03, `8c941481`)**. 총괄 검토에서 6가지 고침(ISSUES ISSUE-202). 실제 확인은 아직 |
| 3 | 막힌 창을 세로줄 맨 위에 [p3-stuck-wiring.md](p3-stuck-wiring.md) | 코덱스(262a169)에 맡김 12-24 07:04, 작업 폴더 `my-skills-wt-202` |

작업 폴더: `Documents\GitHub\my-skills-wt-202`(집 PC. 다른 PC 는 가지 `task/202-quiet-open` 을 받아 새 작업 폴더로)

## 이어서 하기
1. 조각 3 이 끝났으면 `git -C ../my-skills-wt-202 diff` 를 읽고 검토한다(커밋 안 된 채 있음). 모르는 단추를 누르는 코드가 없는지, 화면 스레드에서 UIA·파일 쓰기를 하지 않는지, 시험이 실제 함수를 부르는지.
2. 전체 시험은 `C:\Python313\python.exe` 로, 나눠서 동시에, `QT_QPA_PLATFORM=offscreen`. 속도 시험 둘(`test_monitor_skips_…`·`test_task_tab_cache_…`)은 동시에 돌리면 실패하니 따로 한 번 더.
3. `git rebase origin/main` → `git push origin HEAD:main` → `my-skills` 에서 `git pull --ff-only`.
4. **실제 확인(조각 2)**: 매니저가 새 판으로 다시 켜진 뒤(automation.log '새 판으로 저절로 다시 켜기' 07:03 뒤), 선생님이 손을 뗐을 때 닫힌 계정 하나에 작은 일을 시켜 본다 → `python confirm_check.py --issue 202`. 이것이 될 때까지 위의 '크롬 창을 여는 방식으로 맡기지 않는다'는 그대로.

## 같은 날 끝난 것 (모두 main)
- ISSUE-201 매니저 화면 멈춤(코덱스). 실제 확인 남음: 새 판으로 켜진 뒤 automation.log 'monitor 단계' 줄에 `현황판` 칸이 있으면 새 판이고, 그 뒤 `창 동기화` 200ms 넘는 줄이 없어야 한다. `confirm_check --issue 201` 은 날짜로만 세서 12-24 아침 옛 줄까지 bad 로 센다.
- T77 진도 쓰기 잠금(안티그래비티), PR #293·#294·#295, 수업 비서 신고·제안 뒷손질(단축키 `Ctrl+Alt+G`).
- 치울 것: 작업 폴더 `my-skills-wt-201`·`my-skills-wt-fb`(다 올림).

## 배운 것
- 시험 16개가 다 통과한 막힘 규칙이 실제 창 29개의 단추 이름에서는 거짓 막힘을 냈다('깃허브 연결 확인 추가 옵션'). 화면 글자로 판정하는 규칙은 **실제 창을 읽기만 해서 한 번 맞춰 본다**.
- 창이 앞에 오는 길은 셋이었다: 열기(`launch_next`), 보내기(`run_assign`), 90초 뒤 이름 바꾸기(`check_pending_assign`).
