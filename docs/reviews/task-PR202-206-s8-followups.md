# 검토: PR #206(school-todo-kakao ISSUE-008 절반)·#202(NEIS 확장 끊김 처리) — S2, claude-web-yi2131@naver, 2026-11-29

판정: **둘 다 🟢 합쳐도 됨.** 둘 다 main 과 충돌 없음(`git merge-tree`), 고친 곳만 깨뜨려 보면 시험이 잡는다.

## #206 — `InboxSheet.append` 공개 함수 (school-todo-kakao ISSUE-008)
- **무엇**: 수업 비서 `schedule_panel.py` 가 `inbox._ws.append_row(...)` 를 직접 부르던 것을 `InboxSheet.append(line)` 한 줄로 바꿈. 시트에 보내는 호출은 **똑같다**(`value_input_option="RAW"`, `table_range="A1"`, 한 칸) — 동작 변화 없음.
- **확인**: 새 시험 `tests/test_inbox_append.py` 3개 통과. `RAW`→`USER_ENTERED`(수식이 되어버림), `A1`→`B1`, 한 칸→두 칸으로 각각 깨뜨리면 시험이 실패(2·1·1개) — 핵심 세 가지가 지켜진다. 수업 비서 `tests/test_schedule_panel.py` 34개 통과(가짜 입력함이 `append` 를 받는 형태로 이미 맞음).
- **참고(이 PR 탓 아님)**: `school-todo-kakao` 의 `schooltodo/test_core.py` 9개가 **main 에서도 똑같이** 실패한다(날짜에 따라 달라지는 시험 — 금요일·주 구간). 이 PR 로 늘거나 줄지 않음(실패 목록 동일). 따로 고칠 일: 시험이 `today` 를 고정하도록.
- **남은 것**: ISSUE-008 의 둘째 절반(설정 사전을 받는 `SheetsDb` 열기 함수)은 T114 로 환경변수를 잠깐 두는 방식이 이미 안전해져 급하지 않음.

## #202 — NEIS 확장: 확장을 다시 불러온 옛 탭에서 주차를 대신 넘기지 않기
- **무엇**: 확장만 다시 불러오고 NEIS 탭은 그대로면 저장은 실패하는데 화면 쪽 스크립트가 모든 등록 주차를 계속 조회하고, 진행 문구가 새로고침 안내를 덮었다. 이제 `content.js` 가 끊김을 알면 `neis-reader.js` 에 `extension-lost` 를 보내 주차 조회를 멈추고(이미 시작한 한 주까지만, `finally` 가 원래 주차로 복원) 안내 문구를 남긴다.
- **확인**: `node --test tests/context_lost.test.js` 5개 통과(정상 경로·옛 탭·처음 끊김·도중 끊김·"전체 보기"), 같은 폴더 `popup` 14개·`viewer` 11개도 통과. 고친 5곳(반복 중 `break`, 시작 직전 `return`, 알림 상태 저장, `postMessage` 보내기, 진행 문구 가드)을 하나씩 지우면 시험이 실패(1~3개)한다.
- **안전 면**: 이 변경은 NEIS 화면에서 **하는 일을 줄이는** 쪽(주차 조회를 멈춤)이다. 새로 누르거나 저장하는 동작은 없다.
- **교사 PC 에서 확인 필요**: ISSUE 의 "다음 단계 ①②" — 확장 새로고침 뒤 옛 NEIS 탭에서 조회하면 안내가 남고 주차가 안 넘어가는지, 탭을 새로고침하면 정상 동기화되는지. 가짜 화면 시험이라 진짜 NEIS 의 `postMessage` 타이밍은 확인 필요.
- **ISSUES 참고**: T122 항목 아래에 "자동 로그아웃 보호가 없어지므로 보안 지침 확인" 주의가 붙음 — 좋은 지적. T122 를 쓰기 전에 교사 결정 거리.

## 못 본 것
- #203(T113)은 같은 스킬 S2 를 다른 작업자가 잡고 있어 건드리지 않음.
