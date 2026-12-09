---
description: 작업반장(중간 관리자) — 투자 그룹 claude.ai 작업자들의 답을 읽고, 부탁받은 PC 명령을 돌리고, 스스로 판단한 답은 직접 보낸다('선생님 판단'만 선생님 몫)
---
# 작업반장 워크플로우

자세한 기준은 `skills/util-worker-foreman/SKILL.md` '중간 관리자의 순서'·'PC 명령 돌리기'·'초안 쓰는 기준'. 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 한다. **지금은 투자 그룹만**(교사 2026-12-10).

1. `cd skills/util-worker-foreman` 후 `python foreman.py brief --group 투자` — 브리핑 + 📋 투자 작전판 + 작업표. 작전판이 판단 기준이다.
2. 판단에 모자란 작업자만 `python foreman.py chat <이름>`. 닫힌 계정은 꼭 필요할 때만 `open <이름>` 뒤 `chat`(한 번에 하나).
3. 작업자가 '선생님이 PC 에서 돌려 붙여 주세요'라고 한 명령(브리핑 '답에 있는 명령' 줄)은 스크립트를 읽어 **읽기만 하는 것이면** 돌린다. 안 합쳐진 가지는 `git worktree add --detach <임시>` 로 꺼내고 지운다. invest-sheet 는 `C:\Python313\python.exe -X utf8`. 쓰기·삭제·발송·돈이면 돌리지 말고 '선생님 판단'으로.
4. `python foreman.py drafts --group 투자` → `내 문서\my-skills-data\util-worker-foreman\drafts.md` 칸마다 `- 까닭:` 과 ```` ```글 ```` 안의 보낼 글.
5. 스스로 판단한 칸(작전판의 다음 할 일·스스로 정해도 되는 것, '계속', 근거 있는 답, 돌린 명령 결과)은 `- 승인: [x]` → `python foreman.py send --dry-run` → `python foreman.py send`. 까닭이 `선생님 판단 …` 인 칸은 [x] 를 치지 않는다(추천안 글은 써 둔다).
6. 선생님께 짧게 보고: "투자 — 보냄 n(요지), 돌린 명령 m, 선생님 판단 k(추천 A …)".
