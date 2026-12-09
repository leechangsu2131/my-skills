---
name: util-worker-foreman
description: 작업반장(중간 관리자). 크롬 프로필 매니저가 읽어 둔 claude.ai 작업자들의 상태·긴 답을 한 장 브리핑으로 뽑고, 로컬 Codex·Antigravity 가 그것을 해석해 작업자별 답 초안을 쓰게 돕는다. 선생님이나 Claude Code 가 승인한 초안만 작업자 대화에 보낸다. "작업자들 답 정리", "중간 관리자", "작업반장", "작업자 브리핑", "답 초안", "승인한 답 보내기" 같은 요청에 쓴다.
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.1.0
  summary: 작업자들의 긴 답을 한 장 브리핑으로 뽑아 로컬 Codex·Antigravity 가 해석·답 초안을 쓰고, 승인된 초안만 크롬 프로필 매니저로 보낸다.
---

# 작업반장 (util-worker-foreman)

claude.ai 작업자들의 답은 길고 복잡하다. 이 스킬은 그것을 읽고 판단하는 일을 **토큰이 넉넉한 로컬 Codex·Antigravity(중간 관리자)** 에게 맡기고, 선생님과 Claude Code 는 정리된 초안만 보고 승인하게 한다. 창 읽기·보내기는 크롬 프로필 매니저(`util-chrome-profiles`)가 하고, 이 스킬은 현황판 HTTP 로만 그것을 쓴다.

| 층 | 누가 | 하는 일 |
|---|---|---|
| 작업자 | claude.ai 창들 | 맡은 일을 하고 답함 |
| 중간 관리자 | 로컬 Codex·Antigravity | 브리핑 읽기 → 필요한 대화만 전체로 → 저장소 확인 → 답 초안 + 까닭 |
| 상위 | 선생님 + Claude Code | 초안 승인(`[x]`) → 보내기, 방향 결정, 합치기 |

## 언제 쓰나
- 작업자가 많아 답을 다 읽기 벅찰 때, 질문으로 끝난 작업자에게 답을 줘야 할 때, 끝난 작업자에게 다음 일을 줄 때.
- 저장소 합치기·PR 검토는 여기서 하지 않는다 → `docs/ORCHESTRATION.md`(Claude Code).

## 준비
- **같은 PC 에서 크롬 프로필 매니저가 켜져 있어야** 한다(현황판 서버는 매니저와 함께 늘 켜짐). 현황판은 이 PC 안(127.0.0.1)에서만 열려 **클라우드 Codex 는 못 쓴다.**
- 추가 설치 없음(파이썬 표준 라이브러리).
- 브리핑·초안·보낸 기록은 대화 글(학생 정보가 섞일 수 있음)이라 저장소가 아니라 `내 문서\my-skills-data\util-worker-foreman\` 에: `briefs\날짜-시각.md`, `drafts.md`, `sent.log`.

## 사용법
```powershell
cd skills\util-worker-foreman
python foreman.py brief             # 작업자 브리핑: ❓ 답 필요 → ⏸ 멈춤 → ✅ 끝남 → 👁 못 읽음 → ⏳ 일하는 중 (쉬는 것은 한 줄, --all 이면 다)
python foreman.py chat 165          # 한 작업자의 대화 글(최근 6개, --last N)
python foreman.py drafts            # 살펴볼 작업자(❓⏸✅, 창 열림)마다 빈 초안 칸을 drafts.md 에 더함 — 있는 칸은 그대로
python foreman.py send --dry-run    # 승인된 것 중 보낼 수 있는지만 봄
python foreman.py send              # 승인 [x] 이고 '보냄' 줄이 없는 초안만 보냄
```

## 중간 관리자(Codex·Antigravity)의 순서
1. `python foreman.py brief` 를 읽는다. 맨 위 '매니저가 뽑은 내가 할 일'(⚠ 두 곳에서 같은 일 포함)도 본다.
2. 판단에 모자라면 그 작업자만 `python foreman.py chat <이름>`. 다 읽지 않는다.
3. 저장소 일이면 상태를 확인한다: 카드의 '저장소' 줄, 그 저장소의 `git log`·브랜치·PR. my-skills 면 `docs/TASKS.md`·`python tools/work_status.py --md`.
4. `python foreman.py drafts` → `drafts.md` 의 칸마다 `- 까닭:` 과 ```` ```글 ```` 안의 보낼 글을 쓴다. 보낼 것이 없으면 그 칸을 지운다.
5. 상위에 짧게 보고한다: "초안 n개 — 이름: 한 줄 요지, 선생님 판단 필요 m개". **승인 `[x]`·`send` 는 하지 않는다.**

## 초안 쓰는 기준
- **❓ 질문으로 끝남**: 작업자가 낸 선택지 중 근거(교사 결정, TASKS, 저장소 규칙, 앞선 대화)가 있는 쪽으로 답한다. 근거가 없으면 글은 비우고 까닭에 `선생님 판단 필요 — 무엇을 정해야 하나` 를 적는다.
- **✅ 끝나고 기다림**: 상태 줄 '다음'이 있으면 그것을 이어 시킨다. 없으면 그 그룹의 할 일(TASKS·맡김표)에서 다음 하나. '합칠 준비'면 초안 대신 Claude Code 에 넘길 것으로 보고.
- **⏸ 멈춤**: 사용량이 풀리기 전에는 초안 없음. 풀린 것은 매니저 '소진된 것 모두 이어서'가 하니 초안 없음. '토큰 아님, 응답이 멈춘 듯'이면 보고만.
- **⚠ 같은 일을 두 곳에서**: 한쪽에 멈추고 다른 쪽에 넘기라는 초안 + 까닭.
- 글은 짧게, 한 번에 한 가지 지시, 작업자가 바로 움직일 수 있게. 끝에 `[상태] 하는 일 / 끝낸 것 / 다음 / 막힘` 한 줄을 붙여 달라는 요청은 유지한다(매니저가 그 줄을 읽음).
- 학생 이름·개인정보는 초안·보고에 옮겨 적지 않는다(필요하면 '그 학생').

## 상위(선생님·Claude Code)
- `drafts.md` 를 열어 보낼 칸에 `- 승인: [x]`, 고칠 곳은 고친다. → `python foreman.py send --dry-run` → `python foreman.py send`.
- 보낸 칸에는 `- 보냄: 시각 — 결과` 줄이 붙고 `sent.log` 에 남는다. 같은 칸은 다시 안 보낸다.

## 주의
- 보내기는 매니저가 **사람이 3초 키보드·마우스를 안 쓸 때** 그 창을 앞으로 가져와 넣는다. 보내는 동안 손을 떼 둔다.
- 초안을 쓴 뒤 그 작업자의 대화가 바뀌었거나(주소 다름) 답하는 중이면 안 보낸다 — brief 를 다시 보고 초안을 고친다.
- 무인 반복(정해진 시각마다 저절로 보내기)은 하지 않는다(크롬 프로필 ISSUE-013 원칙: 사람이 보고 누르는 관제판).

## 고칠 때
- 매니저와는 `dashboard.json`(주소·열쇠) + `/api/state`·`/api/chat`·`/api/action reply` 로만 잇는다. 매니저 코드를 import 하지 않는다 (→ ISSUE-001).
- 카드 필드(`kind`·`kind_note`·`work`·`last`·`rec_label`·`repo`·`pause`·`chat_url`·`can_reply`)는 크롬 프로필 `dashboard_card` 가 만든다 — 거기서 이름이 바뀌면 여기도 (→ ISSUE-001).
- 시험은 가짜 상태로만(`python -m pytest -q`). 진짜 `send` 는 시험하지 않는다 — 실제 작업자에게 글이 간다.

## 문서
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
- 창 읽기·보내기: [../util-chrome-profiles/SKILL.md](../util-chrome-profiles/SKILL.md)
