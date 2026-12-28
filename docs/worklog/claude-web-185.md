# claude-web-185 일지

- 2026-12-26 16:06 S8 (teacher-3dprint) 시작 (브랜치 task/S8-teacher-3dprint-note9-button)
- 2026-12-26 16:07 S8 (teacher-3dprint) PR 올림 — 눌리는 작은 부품 설계 규칙·노트9 버튼 생성 코드, 메시 닫힘 검사·build_catalog --check 통과 (실물 출력 확인 전)
- 2026-12-28 08:02 T272 시작 (브랜치 task/T272-title-matcher)
- 2026-12-28 08:03 T272 PR 올림 — TitleMatcher(읽은 글자 → 녹음 제목), 시험 16개 통과(PC 에서 kotlinc 로, gradle 시험은 PR 자동 검사)
- 2026-12-28 08:04 T274 시작 (브랜치 task/T274-capture-gate)
- 2026-12-28 T274 PR 올림 — CaptureGate 와 시험 10개, 로컬 Kotlin 컴파일로 10/10 통과(Gradle `:core:test` 는 PR 자동 검사에서)
- 2026-12-28 08:06 T273 시작 (브랜치 task/T273-capture-inbox)
- 2026-12-28 T273 PR 올림 — CaptureInbox·CoverStore 자동 표지, 시험 12개. 로컬은 OpenCV 가 없어 사진 비교만 가짜로 바꿔 12/12 통과, 진짜 시험은 PR 자동 검사에서
- 2026-12-28 13:42 S8 (util-worker-foreman) 이어받음 (브랜치 task/S8-util-worker-foreman-3, 앞 — claude-web-178: 2026-12-25 10:50 S8 (util-worker-foreman) 그만둠 — 코드·문서는 손대지 않음. 교사 지시로 util-worke)
- 2026-12-28 13:55 S8 (util-worker-foreman) PR 올림 — ISSUE-070: send 가 그사이 적은 초안을 덮어쓰던 것·같은 글 다시 보내기가 말없이 끝나던 것. test_foreman 138 통과(새 4, 고치기 전 실패 확인), test_job_steps 3개는 고치기 전부터 실패. 실제 매니저 확인 남음
