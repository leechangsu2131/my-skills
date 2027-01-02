# 그림책 말 — "콩 틀어 줘" 로 책 고르기

- 부르는 말: 그림책 말, 말로 책 고르기
- 스킬: personal-storybook-reader
- 끝난 모습: 대기 화면을 누르고 책 이름을 말하면, 되물어 본 뒤 그 책을 튼다
- 설계: skills/personal-storybook-reader/references/voice.md

> **아직 만들지 않는다.** 선생님이 설계 10절(말 거는 법·폰 안에서만 알아듣기·다 읽은 뒤 누름)을 정하시면 `교사 결정 대기` 를 `열림` 으로 바꾼다.
> 시작 전에 설계(흐름·지킬 것·함수 이름)와 `skills/personal-storybook-reader/references/app.md` 를 읽는다.
> 그림책 묶음 T277 과 같은 파일(`MainActivity.kt` 등)을 고치므로 한 번에 하나씩.

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T291 | **그림책 말 알아듣기 재기** — PC 에서 Vosk·sherpa-onnx 를 우리 책 제목·응·아니로 견줌(설계 7절) | 새 `voice_measure.py`, `voice.md` | | 1순위·3순위 맞힘, 응·아니, 아무 말·소음은 모름, 걸린 시간, 크기 표를 설계에 적고 하나 고름. 3순위 안 90% 가 안 되면 멈추고 선생님께 | P · 교사 결정 대기 |
| T292 | **그림책 말에서 책 찾기** — 들은 말에서 책 0~3권, 별명 저장(설계 6·8절) | 새 `SpokenTitle.kt`, `SpokenTitleTest.kt`, `Nicknames.kt`, `NicknamesTest.kt` | | 가짜 책 시험: "콩", "콩 틀어 줘", '주세요'가 든 제목, 별명 먼저, 여러 권, 관계없는 말은 모름 | R · 교사 결정 대기 |
| T293 | **그림책 말 묻고 답하기** — 듣기·되묻기·응·아니·조용함, 고른 책 틀기(설계 4·8절) | 새 `VoiceAsk.kt`, `VoiceAskTest.kt`, `ReaderSession.kt`, `ReaderSessionTest.kt` | | 시험: 응·그림·제목 다시는 틂, 아니·조용함·헷갈린 말은 안 틂, 눈앞의 다른 책으로 안 바뀜 | R · 교사 결정 대기 |
| T294 | **그림책 말 어른 화면** — 켜기(처음엔 꺼짐)·마이크 허락·못 알아들은 말을 책에 잇기 | 새 `VoiceWordsActivity.kt`, `activity_voice_words.xml`, `strings_voice.xml`, `ParentActivity.kt`, `activity_parent.xml`, `AndroidManifest.xml` | T292 | 자동 검사 초록. 목록에서 책을 고르면 다음부터 그 말로 찾음, 지울 수 있음 | R · 교사 결정 대기 |
| T295 | **그림책 말 듣기 부품** — 고른 인식기로 마이크 듣기, 폰에 모델 넣는 명령(설계 7·8절) | 새 `Listener.kt`, `build.gradle.kts`, `phone.py` | T291 | CI 빌드 초록, 합친 manifest 에 INTERNET 이 있으면 빌드가 실패하는 검사, 모델이 없으면 기능이 숨음, 소리 파일을 안 남김 | R · 교사 결정 대기 |
| T296 | **그림책 말 아기 화면** — 누르면 듣고, 묻고, 틀기. 노트9 설치까지 | 새 `Asker.kt`, `MainActivity.kt`, `activity_main.xml`, `strings_voice.xml`, `AndroidManifest.xml` | T292, T293, T294, T295 | 노트9 에 덮어 설치(표지·녹음 그대로). "콩" → 되묻기 → "응" → 읽기. 다 읽고 30초 뒤 누르면 말 걸기. 듣는 중 표지를 보이면 표지가 이김 | P · 교사 결정 대기 |
