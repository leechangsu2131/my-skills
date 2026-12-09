---
description: 작업반장(중간 관리자) — claude.ai 작업자들의 답을 그룹별 브리핑으로 읽고 작업자별 답 초안을 쓴다(승인·보내기는 안 함)
---
# 작업반장 워크플로우

자세한 기준은 `skills/util-worker-foreman/SKILL.md` '중간 관리자의 순서'·'초안 쓰는 기준'. 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 한다.

1. `cd skills/util-worker-foreman` 후 `python foreman.py brief` — 그룹별 브리핑. 판단은 그룹 단위(그 그룹이 어디까지 왔고 다음은 무엇인가), 열렸는지 닫혔는지는 정보 하나.
2. 판단에 모자란 작업자만 `python foreman.py chat <이름>`. 닫힌 계정은 꼭 필요할 때만 `python foreman.py open <이름>` 뒤 `chat`(한 번에 하나).
3. 그룹 저장소(브리핑 그룹 머리)의 `docs/TASKS.md`·git 상태를 확인한다.
4. `python foreman.py drafts`(열린 창) 또는 `drafts <이름> …`(닫힌 계정 포함) → `내 문서\my-skills-data\util-worker-foreman\drafts.md` 의 칸마다 `- 까닭:` 과 ```` ```글 ```` 안의 보낼 글. 판단이 필요해도 추천안으로 글을 써 두고 까닭에 "선생님 판단 — 추천 A / 다른 안 B". 보낼 것이 없는 칸은 지운다.
5. 선생님에게 그룹별로 짧게 보고: "홈페이지 — 초안 2(요지), 선생님 판단 1(추천 A)".
6. **`- 승인: [x]` 를 치지 않고 `send` 를 하지 않는다.** 승인과 보내기는 선생님이나 Claude Code 가 한다.
