# claude-web-185 일지

- 2026-12-26 16:06 S8 (teacher-3dprint) 시작 (브랜치 task/S8-teacher-3dprint-note9-button)
- 2026-12-26 16:07 S8 (teacher-3dprint) PR 올림 — 눌리는 작은 부품 설계 규칙·노트9 버튼 생성 코드, 메시 닫힘 검사·build_catalog --check 통과 (실물 출력 확인 전)
- 2026-12-28 08:02 T272 시작 (브랜치 task/T272-title-matcher)
- 2026-12-28 08:03 T272 PR 올림 — TitleMatcher(읽은 글자 → 녹음 제목), 시험 16개 통과(PC 에서 kotlinc 로, gradle 시험은 PR 자동 검사)
- 2026-12-28 08:04 T274 시작 (브랜치 task/T274-capture-gate)
- 2026-12-28 T274 PR 올림 — CaptureGate 와 시험 10개, 로컬 Kotlin 컴파일로 10/10 통과(Gradle `:core:test` 는 PR 자동 검사에서)
- 2026-12-28 08:06 T273 시작 (브랜치 task/T273-capture-inbox)
- 2026-12-28 T273 PR 올림 — CaptureInbox·CoverStore 자동 표지, 시험 12개. 로컬은 OpenCV 가 없어 사진 비교만 가짜로 바꿔 12/12 통과, 진짜 시험은 PR 자동 검사에서
- 2027-01-01 16:22 storybook-voice 묶음 계획 시작 (브랜치 docs/bundle-storybook-voice) — 앱 코드는 안 고침
- 2027-01-02 07:01 storybook-voice 묶음 PR 올림 — 말로 책 고르기 계획(설계 voice.md, T291~T296 모두 교사 결정 대기, ISSUE-021). 확인: claim_task 로 묶음 6줄 읽음(못 읽음 0, 6줄 다 막힘), tests/test_claim_task.py·test_build_catalog_check.py 72개 통과, build_catalog --check 통과, check_privacy 확인. 안 본 것: 인식기 실측·앱 빌드(코드 안 고침)
- 2027-01-02 17:53 T292 시작 (브랜치 task/T292-spoken-title) — 선생님이 대화에서 바로 만들라고 해 손으로 잡음(묶음 상태는 PR #386 에서 고침)
- 2027-01-02 17:56 T292 PR 올림 — 말에서 책 찾기(SpokenTitle)·배운 말 저장(SpokenWords). 확인: 로컬 Kotlin 2.0.21 컴파일로 SpokenTitleTest·SpokenWordsTest·TitleMatcherTest 37개 통과(일부러 틀린 시험은 실패로 잡힘). 안 본 것: 실제 음성, Gradle :core:test 는 PR 자동 검사. 다음: T293
- 2027-01-02 17:57 T293 시작 (브랜치 task/T293-voice-ask, T292 위에) — 손으로 잡음(PR #386 대기)
- 2027-01-02 17:58 T293 PR 올림 — 묻고 답하기(VoiceAsk)·말로 고른 책 틀기(ReaderSession.choose). 확인: 로컬 컴파일로 VoiceAskTest 11·ReaderSessionTest 12 포함 40개 통과, choose 의 '다른 책 모른 척'을 지우면 시험 1개 실패. 안 본 것: 실제 기기. 다음: T295
