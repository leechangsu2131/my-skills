# claude-web-176 일지

- 2026-12-03 15:42 S8 (teacherlesson-guide) 이어받음 (브랜치 task/S8-teacherlesson-guide-3, 앞 — claude-web-yi2131@naver: claude-web-yi2131@naver: 2026-12-03 04:38 S8(teacherlesson-guide) 그만둠 — 시험 99개 통)
- 2026-12-03 15:43 S8 (teacherlesson-guide) PR 올림 — auto_split 검증 실패 때 쪽 머리 차시 표시 규칙으로 대신(같은 검증 통과 시만). test_auto_split 87·splitter 57·mapper 42·guide_download 25 통과. 남음: 국어 모양 대체, 실제 지도서 확인
- 2026-12-05 07:47 S8 (admin-neis-bot) 시작 (브랜치 task/S8-admin-neis-bot-skill-issues)
- 2026-12-05 07:47 S8 (admin-neis-bot) PR 올림 — --hours-only·--tab-id(ISSUE-014), 승인요청 전 행 선택(ISSUE-009 ②). 가짜 시험 10 통과. 남음: 교사 PC 실제 확인, ISSUE-006·011(교사 PC), ISSUE-012
- 2026-12-13 08:19 S8 (util-ai-delegate) 시작 (브랜치 task/S8-util-ai-delegate)
- 2026-12-13 10:05 S8 (util-ai-delegate) 진행 — ISSUE-010 고침(실패 판정은 출력 끝 줄만, accounts --refresh 는 계정 한 줄씩 저장), 시험 26 통과·1 건너뜀 / 다음: PR
- 2026-12-13 10:05 S8 (util-ai-delegate) PR 올림 — PR #281, ISSUE-010. 확인: pytest 26 통과·1 건너뜀(가짜 실행). 남음: 교사 PC 에서 실제 막힘 문구 확인
- 2026-12-14 14:48 T123 시작 (브랜치 task/T123-ssukssuk-answer-sheets)
- 2026-12-14 14:49 T123 막힘 — 검사지 PDF 3개가 대화에 도착하지 않음(첨부 폴더 비어 있음). 한 것: 생성기 answer_sheets/build_sheets.py(가짜 시험 3개 통과, A4 1장 확인), README 헷갈림 정리. 필요한 것: PDF 3개 다시 첨부. 다음: 문항 표 → spec 3개 → 생성 → 인쇄 확인
- 2026-12-14 14:52 T123 PR 올림 — PDF 다시 받음. 답안지 3장(A4 각 1쪽)·spec·layout.json·README 문항 표. 시험 7개 통과, Chromium PDF 출력에서 칸 위치=layout.json 확인. 남음: 교사 PC 실제 인쇄·손글씨 스캔 확인, layout.json 읽는 채점기
- 2026-12-17 18:05 S8 (util-ai-delegate) PR 올림 — main 병합(교사 지시 '1번'): ISSUES·SKILL·시험·일지 충돌 해결(양쪽 모두 유지), 내 항목 ISSUE-010→017 로 번호 바꿈(main 에 다른 010 이 있음). 시험 37 통과·1 건너뜀, build_catalog --check 에 이 스킬 경고 없음. 합치지 않음
