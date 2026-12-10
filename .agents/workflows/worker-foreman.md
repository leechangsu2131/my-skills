---
description: 작업반장(중간 관리자) — claude.ai 작업자들의 답을 그룹별로 읽고, 부탁받은 PC 명령을 돌리고, 스스로 판단한 답은 직접 보낸다('선생님 판단'만 선생님 몫)
---
# 작업반장 워크플로우

자세한 기준은 `skills/util-worker-foreman/SKILL.md` '중간 관리자의 순서'·'PC 명령 돌리기'·'초안 쓰는 기준'. 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 한다. 선생님이 그룹을 말하면(예: "투자") 아래 명령에 `--group <그룹>` 을 붙여 그 그룹만 본다. 말이 없으면 모든 그룹.

1. `cd skills/util-worker-foreman` 후 `python foreman.py brief [--group <그룹>]` — 그룹별 브리핑 + 📋 작전판 + 작업표. 작전판이 있으면 그것이 판단 기준이다.
2. 판단에 모자란 작업자만 `python foreman.py chat <이름>`. 닫힌 계정은 꼭 필요할 때만 `open <이름>` 뒤 `chat`(한 번에 하나). 닫힌 ❓(마지막 대화가 '내 답 필요')는 답하려면 읽어야 하니 연다 — 한 명씩 열고·읽고·보내고 다음.
3. 작업자가 '선생님이 PC 에서 돌려 붙여 주세요'라고 한 명령(브리핑 '답에 있는 명령' 줄)은 스크립트를 읽어 **읽기만 하는 것이면** 돌린다. 안 합쳐진 가지는 `git worktree add --detach <임시>` 로 꺼내고 지운다. invest-sheet 는 `C:\Python313\python.exe -X utf8`. 쓰기·삭제·발송·돈이면 돌리지 말고 '선생님 판단'으로.
4. `python foreman.py drafts [--group <그룹>]` → `내 문서\my-skills-data\util-worker-foreman\drafts.md` 칸마다 `- 까닭:` 과 ```` ```글 ```` 안의 보낼 글.
5. 스스로 판단한 칸(작전판의 다음 할 일·스스로 정해도 되는 것, '계속', 근거 있는 답, 돌린 명령 결과)은 `- 승인: [x]` → `python foreman.py send --dry-run` → `python foreman.py send`. 까닭이 `선생님 판단 …` 인 칸은 [x] 를 치지 않는다(추천안 글은 써 둔다).
6. 선생님 확인을 기다리는 일(실기기 확인 ⏳)은 `python foreman.py look <Vercel 주소> [--teacher] [--click 글자]` 로 대신 확인하고 작전판 규칙대로 적는다. 사람만 할 수 있는 것만 묶어 여쭌다.
7. 선생님께 그룹별로 짧게 보고: "투자 — 보냄 n(요지), 돌린 명령 m, 선생님 판단 k(추천 A …)".
