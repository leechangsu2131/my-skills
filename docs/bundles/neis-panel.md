# 수업창 — 나이스 화면에 뜨는 '오늘의 수업' 창 없애기

- 부르는 말: 수업창, 나이스 수업창, 플로팅 창
- 스킬: teacherlesson-from-neis
- 끝난 모습: 나이스 화면에 창이 저절로 뜨지 않고, 확장 아이콘을 누르면 오늘 수업이 보이며, 자동 가져오기·접수·상신은 그대로
- 설계: 아래 '설계' 절

> 선생님 2026-12-28: "neis 오늘의 수업 스킬을 개편하고 싶다. 플로팅 창을 안띄우고 싶다" → 계획을 보고 "일을 나눠주기만 해줘". 시작 전에 아래 '지금'·'설계'와 그 스킬 `SKILL.md` 를 읽는다.

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T279 | **수업창 새 자리** — 팝업 맨 위에 오늘 수업과 마지막 가져오기 상태, 학생 현황 바로 열기 | `popup.html`, `popup.js`, `popup.css`, `viewer.js`, `popup.test.js`, `viewer.test.js` | | 가짜 시험: 오늘 수업이 교시순으로 보임, 자료가 없으면 안내 한 줄, 상태 값이 있으면 한 줄, `viewer.html#students` 가 학생 현황으로 열림, 가져오는 중에 팝업을 열어도 '…' 표시가 남음. 팝업 스크롤바는 하나(ISSUE-011). `node --test` 모두 통과 | R · 열림 |
| T280 | **수업창 없애기** — 화면의 창을 지우고 넘겨주는 일만 남김. 진행·실패는 아이콘 표시, 경고 2가지만 한 줄 알림 | `content.js`, `neis-reader.js`, `background.js`, `context_lost.test.js`, 새 `relay.test.js` | | 시험: 평소엔 화면에 아무것도 안 붙음, 수업 저장·주차 확인·reader-ready 는 그대로, 끊긴 탭에서 주차를 안 넘김(기존 검사 그대로), 접수·상신 배지를 안 덮음. `node --test` 모두 통과 | R · 열림 |
| T281 | **수업창 마무리** — 설명 문서·이슈·버전·선생님 확인 줄 | `manifest.json`, `SKILL.md`, `README.md`, `auto-sync.md`, `data-contract.md`, `student-status.md`, `ISSUES.md`, `CATALOG.md`, `TEACHER_TODO.md` | T279, T280 | 문서에 플로팅 창 설명이 남지 않음, 새 ISSUE(`→ 노하우:` 줄 포함), 버전 1.8.0, `build_catalog.py --check`·`node --test` 통과, 두 일의 상태 약속이 서로 맞음, TEACHER_TODO 에 👀 확인 줄 | R · 열림 |

## 지금 (2026-12-28 확인)

- `extension/content.js` 는 두 일을 같이 한다. ① 나이스 화면 오른쪽 아래의 창 ② `neis-reader.js`(화면 안 코드)와 `background.js` 사이의 중계: `lessons`→`AUTO_SYNC_LESSONS`, `week-cache-check`→`CHECK_WEEK_CACHE`→`week-cache-result`, `reader-ready`, `extension-lost`. **파일째 지우면 자동 저장이 멈춘다.**
- 창이 하던 일: 오늘 수업, 학생 현황 탭, `progress`·`blocked` 문구, '전체 보기'(`OPEN_VIEWER` — 쓰는 곳이 창뿐), 확장이 끊긴 옛 탭의 새로고침 안내, 원래 주차 복원 실패 알림(`important`).
- `neis-reader.js` 는 나머지 주를 가져올 때 나이스 화면의 주차를 대신 넘겼다가 되돌린다(최대 40주).
- 시험: 이 스킬 폴더에서 `node --test` 88개 모두 통과. `context_lost.test.js` 6개가 창의 `#status` 글자를 확인한다.
- `tools/fix_context.py`: 최근 14일에 같은 곳을 고친 기록 없음. 확인 안 된 고침은 ISSUE-014(오늘 신청 현황 표시) 하나.

## 설계 — 바꾼 뒤

- 평소에는 나이스 화면에 아무것도 붙이지 않는다. 켜기·끄기 설정은 만들지 않는다. 창 모양·끌기·위치 저장(`teacherlessonNeisPanelPosition`) 코드는 지운다.
- 한 줄 알림(닫기 단추)은 두 경우만: ① 원래 보던 주차로 못 돌아감(모르고 다른 주에 입력할 수 있음) ② 확장이 새로고침돼 이 탭에서 저장이 안 됨(ISSUE-004 안내 문구 유지).
- **상태 약속**(T280 이 쓰고 T279 가 읽음): `chrome.storage.local` 의 `teacherlessonNeisSyncStatus` = `{ state, message, updatedAt }`, `state` 는 `running` / `done` / `blocked` / `failed`. `content.js` 가 `background.js` 로 `SYNC_STATUS` 를 보낸다(NEIS 탭에서 온 것만 받음). `neis-reader.js` 의 안내에는 state 를 붙인다(문구로 짐작하지 않음).
- 아이콘 표시: `running` 은 `…`, `blocked`·`failed` 는 `!`, `done` 이면 지움. 접수·상신 배지(`showAbsenceBadge`)는 덮거나 지우지 않는다.
- 배지 지우기(#327 검토 참고, 코드 확인): 지금 `popup.js` `restoreLastAbsenceActionStatus` 는 팝업을 열 때 접수·상신이 처리 중이 아니면 배지를 지운다 — 새 '…'·'!' 도 같이 지워진다. T279 에서 `state` 가 `running` 이면 '…' 를 남긴다('!' 는 팝업의 상태 줄로 본 것이라 지워도 됨).
- 팝업: 맨 위에 오늘 수업(`teacherlessonNeisCache.records` 중 오늘 — 교시·과목·단원). 없으면 NEIS 주간학습안내를 조회하라는 한 줄. 학생 현황 자료가 있으면 '자세히 보기' → `viewer.html#students`.
- 바꾸지 않는 것: 확장 이름 `NEIS 오늘의 수업`과 저장 이름 `teacherlessonNeisCache`(`teacherlesson-assistant/term_replan.py` 가 이 둘로 읽음), 폴더 위치(`admin-gbetalk/quick_save.py`), manifest 에 `key` 를 넣지 않기(ISSUE-015), 왼쪽 아래 로그인 연장 표시(`session-keeper.js`), 자동 주차 가져오기, 접수·상신.
- 시험을 약하게 바꾸지 않는다. '끊긴 뒤 주차를 안 넘긴다' 검사는 그대로 두고 알림 자리만 새것을 본다. 없어지는 '전체 보기' 단추 시험 1개만 뺀다.
- 설명 문서·`ISSUES.md` 는 T281 한 곳에서만 고친다(충돌 막기).
- 실제 나이스 화면 확인은 선생님 PC 에서만: 확장 새로고침 → 나이스 탭 새로고침. 삭제 후 다시 설치하면 저장한 결재선이 지워지므로 새로고침만.

## 작업자가 정한 것 (선생님이 아직 따로 확답하지 않음 — 바꾸라 하시면 따름)

- 오늘 수업 자리는 팝업 맨 위.
- 화면 알림은 위의 경고 2가지만.
- 왼쪽 아래 로그인 연장 표시는 그대로.
- 창은 설정 없이 아예 뺌.
