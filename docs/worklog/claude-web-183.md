# claude-web-183 일지

- 2026-12-27 08:56 S8 (personal-daily-intake) 시작 (브랜치 task/S8-personal-daily-intake-diary)
- 2026-12-27 08:56 S8 (personal-daily-intake) PR 올림 — 교사 지시: 일기는 daily 에만(감정·민감 속성), Notion 일기 제거, 볼트 주소 갱신(collect.py 1줄 포함). 시험 104개(daily-intake+knowledge-inbox) 통과, 카탈로그 점검 통과
- 2026-12-28 13:39 묶음 수업창 계획 시작 (브랜치 docs/bundle-neis-panel) — 교사 지시: 플로팅 창 없애기를 만들지 말고 일만 나눠줌
- 2026-12-28 13:39 묶음 수업창 계획 PR 올림 — T279·T280·T281 세 일. 확인: 표 3줄을 도구가 읽음, 같은 파일 겹침 없음, 카탈로그 점검 통과. 코드는 안 고침
- 2026-12-28 13:45 묶음 수업창 계획 보완 — #327 검토 참고(팝업을 열면 배지가 지워짐)를 popup.js 에서 확인하고 T279 기준에 한 줄 더함. 코드는 안 고침
- 2026-12-29 10:18 S8 (classmanage-semester-grading) 시작 (브랜치 task/S8-classmanage-semester-grading-4)
- 2026-12-29 10:21 S8 (classmanage-semester-grading) PR 올림 — ISSUE-018 링크 없는 날 나이스 주소로 바로 열기(assign- 탭 제외, 안 열리면 닫음). 시험 42개·카탈로그·개인정보 점검 통과, 실제 나이스는 안 돌림. ISSUE-003 해결로 옮김. 남은 것은 모두 교사 PC 에서 화면 확인 필요(fix·자료반영 명령, 비고·마감, 스포츠클럽 활동 등록)
- 2026-12-29 10:27 S8 (personal-knowledge-inbox) 시작 (브랜치 task/S8-personal-knowledge-inbox)
- 2026-12-29 10:29 S8 (personal-knowledge-inbox) PR 올림 — ISSUE-012 ② 올리다 실패해 남은 0분 빈 노트 때문에 녹음이 '이미 올림'으로 빠지던 것 고침. 가짜 시험 3개 더해 77개·카탈로그·개인정보 점검 통과, 실제 클로바는 안 올려 봄
- 2027-01-01 20:52 T303 이어받음 (브랜치 task/T303-youtube-scenes, 앞 — claude-web-176: 2027-01-01 20:42 T303 진행 — PR #362 고침(총괄 A·B, 검토 1·2, 작성 시각). 시험: test_scenes 30)
- 2027-01-01 21:00 T303 PR 올림 — PR #362 마지막 고칠 것(진행자+차트가 얼굴 때문에 밀림): 얼굴 감점·미루기는 0.30 아래만, 그 때문에 1등이 바뀌면 「확인 필요」. 시험: test_scenes 38 통과(새 8개 중 7개는 고치기 전 실패), 스킬 전체 189 통과·3 실패(main 도 같은 3개), catalog 통과. 남은 참고 1~5 는 ISSUE-005. 합치지 않음
- 2027-01-01 21:08 T303 PR 올림 — 총괄 PC(OpenCV 4.13)에서만 2개 실패하던 시험 고침: 까닭은 putText 글자 모양(같은 PNG 점수는 같음), 두 시험 그림을 도형으로. 제품 코드 그대로. test_scenes 5.0.0 38 통과 · 4.13.0 38 통과. 합치지 않음
- 2027-01-01 21:13 T303 PR 올림 — main(T305·T307) 을 가지에 받아 ISSUES.md 충돌 해결(005·006 모두 유지). test_scenes 5.0.0 38 · 4.13.0 38 통과, 스킬 전체 214 통과·3 실패(앞의 같은 3개). PR 은 합치지 않음
- 2027-01-02 09:07 그림책(교사 지시: 고치며 읽기 5초 앞뒤·넘어감) 합칠 준비 (브랜치 feature/storybook-fix-skip-5s) — core PageMarks·Skip 시험 25개 통과, 카탈로그 점검 통과, 앱 빌드는 PR 자동 검사에서 / 다음: PR·TEACHER_TODO 줄
- 2027-01-02 09:08 그림책(교사 지시: 고치며 읽기 5초 앞뒤·넘어감) PR 올림 — #377, core PageMarks·Skip 시험 25개·카탈로그·개인정보 점검 통과, TEACHER_TODO 한 줄. 앱 빌드는 자동 검사, 노트9 에서는 안 봄
- 2027-01-02 17:51 S8 (personal-youtube-desk) 이어받음 (브랜치 task/S8-personal-youtube-desk, 앞 — claude-web-173: 2027-01-02 15:38 S8 (personal-youtube-desk) 시작 (브랜치 task/S8-personal-youtube-des)
- 2027-01-02 18:13 S8 (personal-youtube-desk) 진행 — ① 시각으로 찍은 폴더에 --all 을 돌리면 같은 슬라이드가 두 번 담기던 것·찍은 초가 같으면 다른 슬라이드가 빠지던 것 고침(ISSUE-005, test_scenes 64 통과) / 다음: 1시간 넘는 영상·--clip 확인, cards.py 기다릴 시간(내일 AM 꼴)
