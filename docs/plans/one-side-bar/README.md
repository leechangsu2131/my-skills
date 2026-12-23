# 띠 하나 구조 — 이어서 할 곳 (2026-12-23)

구조와 까닭, 합격 기준: [workflow-2026-12-23.md](../../reviews/workflow-2026-12-23.md) '정한 구조'. 선생님이 볼 곳은 오른쪽 띠 하나이고, 새 화면은 만들지 않는다.

| 차례 | 일 | 이슈 | 상태 |
|---|---|---|---|
| ga0 | 작업자가 덜 묻게(안내문) | — | 합침 |
| ga1 | 실패를 띠 맨 위에 · 하루 숫자 | 183 | 합침(12-23). 매니저를 새 판으로 켠 뒤 확인 신호 기다림 |
| ga2 | 띠에서 바로 답하기 | 184 | 하는 중(12-23, 학교 PC) — 가지 `task/184-answer-card` |
| ga3 | 한 줄로 일 지정 | 185 | 조각 4개로 나눠 둠(ga3-parts). ga2 뒤 |
| ga4 | 다음 일 줄 세우기 · 지시서를 코덱스에 | 186 | 지시서만 |
| ga5 | 풀리면 저절로 이어서 · 매니저 되살리기 | 187 | 지시서만 |

모두 `chrome_profiles.py` 를 고치므로 **하나씩**. 합친 뒤 다음 것.

## 이어서 하기 (my-skills 폴더에서)
```powershell
git pull
git worktree add ../my-skills-wt-ga2 -b task/184-answer-card origin/main
python docs/plans/one-side-bar/run_parts.py ga2-parts ../my-skills-wt-ga2 --from 1
```
- `run_parts.py` 가 조각마다 코덱스에 맡기고 '끝 조건' 시험을 통과해야 다음으로 간다(못 넘으면 까닭을 붙여 4번까지). `--accounts 이름,이름` 으로 계정을, `--engine agy` 로 안티그래비티를, `--to` 로 어디까지를 고른다. pytest·PySide6 가 있는 파이썬으로 켠다(`.venv` 아님).
- 다 끝나면 총괄이 `git diff origin/main` 을 읽고 전체 시험을 돌린 뒤 합친다.

## 해 보고 안 것
- 안티그래비티(12-23)는 조각 하나를 3~4분에 한 번에 통과했다. 고치는 파일이 다른 조각은 worktree 를 나눠 함께 돌려도 된다.
- 맡기기 전에 `delegate.py accounts --refresh`. 그냥 `accounts` 의 남은 % 는 이 PC 가 마지막에 본 값이라, 100% 로 보이던 계정이 바로 막혔다(12-23).
- 코덱스(gpt-6-luna)는 큰 지시서를 한 번에 주면 1~2분 만에 일부만 하고 끝낸다. 조각 + 끝 조건 시험으로 나누면 한 조각을 4~5분에 끝냈다.
- **시험 통과만 믿지 않는다.** 조각 1은 시험 8개를 통과했지만 검토에서 셋이 나왔다: 권한 실패는 2번부터 띄우기가 빠짐, 실패(창 제목)와 성공(계정 이름)의 이름이 안 맞아 안 지워짐, 예약 작업 이름의 한글을 못 읽어 조용히 안 돎.
- 원래 실패하는 시험 4개: `test_chatgpt_web.py` 3개, `test_task_done.py::test_manager_task_tree_mark_done_menu_multi_section_and_click`.
