# 그림책 말 — 책 이름을 말하면 되묻고 틀기

- 부르는 말: 그림책 말, 말로 책 고르기
- 스킬: personal-storybook-reader
- 끝난 모습: 앱을 켜고 책 이름을 말하면 "○○ 틀어 줄까요?" 하고 묻고, "응" 하면 읽는다. ⚙ 창에서 바로 듣기·눌러서 말하기·끄기를 고른다
- 설계: skills/personal-storybook-reader/references/voice.md

> 선생님 결정(2027-01-02): 기본은 누르지 않고 바로 듣기, 폰 안에서만, 제목부터("넘겨"는 다음), 누가 말했는지·점점 배우기는 차례대로(ISSUE-022).
> 시작 전에 설계(흐름·지킬 것·함수 이름)와 `skills/personal-storybook-reader/references/app.md` 를 읽는다.
> 만들 때 챙길 것 3가지는 storybook `ISSUES.md` ISSUE-021 에 있다. 그림책 묶음 T277 과 같은 파일(`MainActivity.kt` 등)을 고치므로 main 을 받아 이어서.

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T291 | **그림책 말 노트9 설치하고 재기** — 덮어 설치, 모델 넣기, 우리 책 제목·가족 녹음으로 재기(설계 8-2) | 새 `voice_measure.py`, `voice.md` | T296 | 표지·녹음 그대로 설치. 맞힘·응·아니·아무 말은 모름·말 끝에서 결과까지 시간을 설계에 적고 모델 하나 고름 | P · 열림 |
| T292 | **그림책 말에서 책 찾기·배우기** — 들은 말에서 책 0~3권, 응·아니, 배운 말 저장(설계 5·7·9절) | 새 `SpokenTitle.kt`, `SpokenTitleTest.kt`, `SpokenWords.kt`, `SpokenWordsTest.kt` | | 가짜 책 시험: "콩", "콩 틀어 줘", '주세요'가 든 제목, 두 번 확인해야 배움, 3권까지, 아무 말은 모름, 바로 듣기는 더 엄격 | R · 열림 |
| T293 | **그림책 말 묻고 답하기** — 듣기·되묻기·응·아니·조용함, 고른 책 틀기(설계 4·9절) | 새 `VoiceAsk.kt`, `VoiceAskTest.kt`, `ReaderSession.kt`, `ReaderSessionTest.kt` | | 시험: 응·그림·제목 다시는 틂, 아니·조용함·딴 말은 안 틂, 아니 뒤 30초는 다시 안 물음, 눈앞의 다른 책으로 안 바뀜, 표지 없는 후보가 섞이면 한 권씩 | R · 열림 |
| T294 | **그림책 말 어른 화면** — 마이크 허락, 못 알아들은 말·배운 말 보기·잇기·지우기(설계 3·5절) | 새 `VoiceWordsActivity.kt`, `activity_voice_words.xml`, `strings_voice.xml`, `ParentActivity.kt`, `activity_parent.xml`, `AndroidManifest.xml` | T292 | 자동 검사 초록. 목록에서 책을 고르면 다음부터 그 말로 찾음, 지울 수 있음 | R · 열림 |
| T295 | **그림책 말 듣기 부품** — sherpa-onnx 로 마이크 듣기, 폰에 모델 넣는 명령(설계 8·9절) | 새 `Listener.kt`, `build.gradle.kts`, `settings.gradle.kts`, `phone.py` | | 자동 검사 초록, 합친 manifest 에 INTERNET 이 있으면 빌드 실패, 모델이 없으면 기능이 숨음, 소리 파일을 안 남김 | R · 열림 |
| T296 | **그림책 말 아기 화면** — 바로 듣기·눌러서·끄기, 되묻고 틀고 배우기(설계 4·6절) | 새 `Asker.kt`, `MainActivity.kt`, `activity_main.xml`, `dialog_gear.xml`, `strings_voice.xml`, `AndroidManifest.xml` | T292, T293, T294, T295 | 자동 검사 초록. 바로 듣기가 기본, 읽는 중·앱 소리 중에는 안 들음, 듣는 중 귀 그림, 다 읽은 책이 앞에 있어도 말 걸기가 안 끊김, 허락·모델이 없으면 지금과 같음 | R · 열림 |
