# claude-web-176 일지

- 2026-12-03 15:42 S8 (teacherlesson-guide) 이어받음 (브랜치 task/S8-teacherlesson-guide-3, 앞 — claude-web-yi2131@naver: claude-web-yi2131@naver: 2026-12-03 04:38 S8(teacherlesson-guide) 그만둠 — 시험 99개 통)
- 2026-12-03 15:43 S8 (teacherlesson-guide) PR 올림 — auto_split 검증 실패 때 쪽 머리 차시 표시 규칙으로 대신(같은 검증 통과 시만). test_auto_split 87·splitter 57·mapper 42·guide_download 25 통과. 남음: 국어 모양 대체, 실제 지도서 확인
- 2026-12-05 07:47 S8 (admin-neis-bot) 시작 (브랜치 task/S8-admin-neis-bot-skill-issues)
- 2026-12-05 07:47 S8 (admin-neis-bot) PR 올림 — --hours-only·--tab-id(ISSUE-014), 승인요청 전 행 선택(ISSUE-009 ②). 가짜 시험 10 통과. 남음: 교사 PC 실제 확인, ISSUE-006·011(교사 PC), ISSUE-012
- 2026-12-13 04:38 S8 (util-worker-foreman) 시작 (브랜치 task/S8-util-worker-foreman)
- 2026-12-13 04:40 S8 (util-worker-foreman) 진행 — ISSUE-037 고침(중복 보내기 방지: 여러 문단·짧은 글·옛 초안, 시험 격리), 시험 39 통과, build_catalog --check 통과 / 다음: PR
- 2026-12-13 04:40 S8 (util-worker-foreman) PR 올림 — ISSUE-037 중복 보내기 방지 고침. 확인: pytest 39 통과(가짜 상태), 실제 보내기 안 함. 남음: 교사 PC 에서 send --dry-run 확인
- 2026-12-13 07:55 S8 (util-worker-foreman) PR 올림 — main 병합(교사 지시): foreman.py 충돌 해결(main 의 3시간·7일 막이 유지 + 글 전체 비교·옛 초안 막이), 이슈 번호 037→039. 시험 41 통과, build_catalog --check 통과. 합치지 않음
- 2026-12-13 10:07 S8 (util-worker-foreman) PR 올림 — main 다시 병합: ISSUES 충돌 해결(main 의 039·040 유지, 내 항목 039→041). 합치지 않음
- 2026-12-14 14:48 T123 시작 (브랜치 task/T123-ssukssuk-answer-sheets)
- 2026-12-14 14:49 T123 막힘 — 검사지 PDF 3개가 대화에 도착하지 않음(첨부 폴더 비어 있음). 한 것: 생성기 answer_sheets/build_sheets.py(가짜 시험 3개 통과, A4 1장 확인), README 헷갈림 정리. 필요한 것: PDF 3개 다시 첨부. 다음: 문항 표 → spec 3개 → 생성 → 인쇄 확인
- 2026-12-14 14:52 T123 PR 올림 — PDF 다시 받음. 답안지 3장(A4 각 1쪽)·spec·layout.json·README 문항 표. 시험 7개 통과, Chromium PDF 출력에서 칸 위치=layout.json 확인. 남음: 교사 PC 실제 인쇄·손글씨 스캔 확인, layout.json 읽는 채점기
- 2026-12-17 17:58 S8 (util-worker-foreman) PR 올림 — main 다시 병합(교사 지시 '1번'): foreman.py 충돌 해결(내 쪽 글 전체 비교 + main 의 '글은 안 넣음' 예외 ISSUE-108 유지), 일지 충돌은 양쪽 줄 유지. 시험 104 통과. 합치지 않음
