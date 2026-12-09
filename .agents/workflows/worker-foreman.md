---
description: 작업반장(중간 관리자) — claude.ai 작업자들의 답을 브리핑으로 읽고 작업자별 답 초안을 쓴다(승인·보내기는 안 함)
---
# 작업반장 워크플로우

자세한 기준은 `skills/util-worker-foreman/SKILL.md` '중간 관리자의 순서'·'초안 쓰는 기준'. 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 한다.

1. `cd skills/util-worker-foreman` 후 `python foreman.py brief` — 작업자 브리핑을 읽는다.
2. 판단에 모자란 작업자만 `python foreman.py chat <이름>`.
3. 저장소 일이면 카드의 '저장소' 줄과 그 저장소의 git 상태·`docs/TASKS.md` 를 확인한다.
4. `python foreman.py drafts` → `내 문서\my-skills-data\util-worker-foreman\drafts.md` 의 칸마다 `- 까닭:` 과 ```` ```글 ```` 안의 보낼 글을 쓴다. 보낼 것이 없는 칸은 지운다. 근거가 없는 질문은 글을 비우고 까닭에 "선생님 판단 필요 — …".
5. 선생님에게 짧게 보고: "초안 n개 — 이름: 요지, 선생님 판단 필요 m개".
6. **`- 승인: [x]` 를 치지 않고 `send` 를 하지 않는다.** 승인과 보내기는 선생님이나 Claude Code 가 한다.
