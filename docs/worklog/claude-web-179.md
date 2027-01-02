# claude-web-179 일지

- 2026-12-22 11:40 feature/assistant-report-suggest 시작 (교사 요청: 수업 비서에 크롬프로필처럼 신고·제안)
- 2026-12-22 12:30 feature/assistant-report-suggest PR 올림 — feedback.py·web/feedback.js 새로 + 서버·index.html 몇 줄, 시험 33+6개 통과(전체 앞뒤 같음), 교사 PC 확인은 TEACHER_TODO 에 한 줄
- 2026-12-26 13:51 T144 시작 (브랜치 task/T144-fast-cover-match)
- 2026-12-26 14:05 T144 진행 — 추리기 구현, 가짜 표지 120권에서 답 같음(시험 도구는 우분투 OpenCV 4.6) / 다음: 시간 재기(OpenCV 4.9), PR
- 2026-12-26 14:54 T144 PR 올림 — (14:17 중간 커밋이 main 에 합쳐진 뒤 후속) 추릴 특징점 100→80, 속도 검사 강화, 옛 판 특징점 파일 시험. OpenCV 4.9 직접 빌드에서 3.2배, core 시험 32개 통과, 옛 코드와 답 같음
- 2026-12-27 05:47 T266 시작 (브랜치 task/T266-sheet-splitter)
- 2026-12-27 06:42 T266 진행 — SheetSplitter find·cut 구현 + 시험 5개, core 시험 45개 통과(kotlinc 2.0.21 + 우분투 OpenCV 4.6), 가짜 사진 30장 148/152·조각 0 / 다음: PR, 자동 검사(storybook-android) 확인
- 2026-12-27 06:48 T266 PR 올림 — PR #311(합치기: 총괄). 가짜 사진 30장 148/152·조각 0, storybook-android 통과. 진짜 사진·노트9 속도는 확인 필요
- 2026-12-26 06:00 docs/command-shortcut-tip PR 올림 — 교사 요청: WORKER_GUIDE 글쓰기 규칙에 '명령어를 줄 때 바로 실행하는 방법도' 한 줄(규칙 파일이라 교사 PC 가 합침)
- 2026-12-28 10:54 docs/bundle-storybook PR 올림 — PR #314 를 묶음 쪽지(docs/bundles/storybook.md, T271~T277)로 옮김, TASKS.md 는 안 고침, build_catalog --check 확인
- 2026-12-28 08:13 S8 (personal-storybook-reader) 시작 (브랜치 task/S8-personal-storybook-reader-fix-marks)
- 2026-12-28 08:16 task/S8-personal-storybook-reader-fix-marks 합칠 준비 — ISSUE-014 고치며 읽기 + ISSUE-015 바로 가기(0.5.2), core 넘김·세션 시험 27개 통과(kotlinc 2.0.21) / 다음: PR, storybook-android 자동 검사 확인
- 2026-12-28 08:25 task/S8-personal-storybook-reader-fix-marks PR 올림 — PR #320(0.5.2 고치며 읽기 + 바로 가기). core 시험 27개·storybook-android 자동 검사(빌드·lint) 통과, 가상 폰·노트9 는 확인 필요
- 2026-12-28 10:50 task/S8-personal-storybook-reader-fix-marks PR 올림 — #320 검토(claude-web-은정) 반영: main 합침(MainActivity 충돌), ⚙ 3초 전에 떼면 performClick. OpenCV 없는 시험 통과, 전체·앱 빌드는 자동 검사
- 2027-01-01 09:42 fix/foreman-send-unapproved 시작 — 교사 지시: send 가 도는 동안 승인을 푼 칸이 나가는 빈틈(닫은 #329 에서 확인)
- 2027-01-01 09:42 fix/foreman-send-unapproved PR 올림 — ISSUE-079: send 중에 승인을 푼 칸은 안 나감. 새 시험 1개(고치기 전 실패 확인), 실제 창 확인은 안 함
- 2027-01-02 18:09 T313 시작 (브랜치 task/T313-web-fetch-allow)
- 2027-01-02 18:25 T313 진행 — 고치기 전 실패하는 시험 test_web_fetch_298.py(14개 중 9 실패·5 통과) / 다음: try_allow·stuck_watch·failure_watch 고치기
