# 그림책 — 유아가 쓰기 쉽게

- 부르는 말: 그림책, 책 읽어주기
- 스킬: personal-storybook-reader
- 끝난 모습: 처음 보는 책을 들면 저절로 읽고, 어른이 나중에 고칠 수 있다
- 설계: skills/personal-storybook-reader/references/toddler.md

> 선생님 2026-12-28 "해". 시작 전에 설계(쓰는 법·지킬 것·함수 이름)와 `skills/personal-storybook-reader/references/app.md` 를 읽는다.

> 12-29 선생님: ⚙ 는 누른 시간 대신 **왼쪽으로 밀어** 연다(ISSUE-019) — T276 의 "3초"와 T278 의 "1초"를 바꿈. 표지 저장은 모두 `CropDialog`(귀퉁이 맞추기, ISSUE-018)를 거친다. T277 은 `MainActivity` 를 고치므로 PR #340 이 합쳐진 뒤 시작.

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T271 | **그림책 글자 재기** — 폰에서 진짜 표지 글자를 읽을 수 있는지(설계 6절) | 새 `OcrMeasureTest.kt`(androidTest, 앱 화면은 안 고침), `build.gradle.kts`(필요한 의존성 줄) | | 진짜 표지 30장 이상을 1280×960 으로: 맞음·틀림·모름, 설치 파일이 늘어난 크기, 합친 manifest 에 INTERNET 없음을 ISSUE-016 에. 사진은 올리지 않음 | P · 열림 |
| T272 | **그림책 제목 맞추기** — 읽은 글자 줄에서 녹음 제목 하나 또는 모름(설계 4·7절) | 새 `TitleMatcher.kt`, `TitleMatcherTest.kt` | | 가짜 시험: 글자 한두 개 틀림·두 줄 제목·1권/2권·짧은 제목·관계없는 글(출판사·지은이)에서 잘못 잇기 0 | R · 열림 |
| T273 | **그림책 모아 두기** — 저장·같은 책 거르기·자동 표지 표시·되돌리기(설계 4·7절) | 새 `CaptureInbox.kt`, `CaptureInboxTest.kt`, `CoverStore.kt` | | 시험: 껐다 켜도 남음, 자동 표지가 어른·미리 넣은 표지를 안 지움, 고치면 옮겨짐, 100장 넘으면 오래된 것부터, 옛 `covers.tsv` 그대로 읽힘 | R · 열림 |
| T274 | **그림책 저장 때맞춤** — 모르는 책을 가만히 들었을 때 한 번만(설계 7절) | 새 `CaptureGate.kt`, `CaptureGateTest.kt` | | 시험: 흔들림·빈 바닥·읽는 중에는 안 찍음, 들고만 있으면 한 장, 치웠다 다시 들면 다시 | R · 열림 |
| T275 | **그림책 확인 화면** — 어른의 [새로 들어온 것](설계 2절) | 새 `ReviewActivity.kt`, `activity_review.xml`, `strings_review.xml`, `ParentActivity.kt`, `activity_parent.xml`, `AndroidManifest.xml`(화면 한 줄) | T273 | 자동 검사 초록. 맞아요·다른 책·새로 녹음·PC 에 맡기기(`pending`)·버리기. 저장·고치기는 `pendingWorker` 한 줄로 | R · 열림 |
| T276 | **그림책 아기 화면** — 소리·큰 그림 안내, ⚙ 3초 꾹, 연타 무시(설계 5절). ⚙ 1초 누르기는 '고치며 읽기'(ISSUE-014, T278) 몫 | `MainActivity.kt`, `activity_main.xml`, `strings_toddler.xml`, `Narrator.kt`, `ToddlerRules.kt`, `ToddlerRulesTest.kt` | | 자동 검사 초록, 글을 못 읽어도 소리·그림으로 지금 상태를 앎. 가상 폰 확인(⚙ 는 3초 전에는 어른 화면이 안 열림)은 T277 때 교사 PC 에서 | R · 열림 |
| T277 | **그림책 자동 잇기** — 카메라, 저장, 글자 읽기, 제목, 읽기 순서로 잇기 | `MainActivity.kt`, `ReaderSession.kt`, `build.gradle.kts`, `AndroidManifest.xml`, `storybook-android.yml`(INTERNET 검사) | T271, T272, T273, T274, T275, T276, T278 | 노트9 에 덮어 설치(표지·녹음 그대로), 처음 보는 책이 저절로 읽히고 [새로 들어온 것]에 '확인 전'으로 남음 | P · 열림 |
| T278 | **그림책 ⚙ 1초 누르기** — 읽는 중 '고치며 읽기'를 짧게 누르기에서 1초 누르기로(교사 결정 12-28, ISSUE-014) | `MainActivity.kt`, `activity_main.xml`, `ToddlerRules.kt`, `ToddlerRulesTest.kt`, 스킬 문서(`ISSUES.md`·`SKILL.md`·`KNOWHOW.md`·`references/`) | | 경계 시험(999·1000·2999·3000ms·취소)과 자동 검사 초록. 폰 확인은 T277 때 교사 PC | R · 열림 |
