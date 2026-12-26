# 노트9 앱 — 구조와 규칙

> `android/` 를 고치기 전에 읽는다. 뼈대는 총괄(교사 PC Claude Code)이 2026-12-26 에 만들었다. 왜 앱인지는 [design.md](design.md).

## 한눈에
폰 혼자 다 한다. PC·인터넷이 필요 없고, **인터넷 권한을 일부러 넣지 않았다**(가족 목소리·아이 모습이 폰 밖으로 나갈 길이 없음).

```
녹음 폴더(파일 이름 = 책 제목) ─ Library ─ BookCatalog ─┐
앞 카메라 ─ CameraFeed ─ CoverMatcher(등록한 표지) ─ ReaderSession ─ Narrator(녹음 재생)
                           어느 책?                  언제 읽고 멈출까?     소리
```

| 자리 | 파일 | 하는 일 |
|---|---|---|
| `core` (안드로이드를 모름, PC 에서 시험) | `BookCatalog.kt` | 녹음 파일 이름 → 책 목록. `reader.py` 와 같은 규칙 |
| | `CoverMatcher.kt` | 표지 찾기. 문턱·순서는 `reader.py` 와 같음 |
| | `CoverStore.kt` | 폰에서 찍은 표지 저장 |
| | `ReaderSession.kt` | 언제 틀고 멈출지. 시간과 결과만 받아 시험하기 쉬움 |
| | `ReadingPlaces.kt` | 읽던 곳. 하루 안에 돌아오면 3초 앞부터 |
| `app` (폰 화면) | `MainActivity` | 아기 화면 |
| | `ParentActivity`·`RegisterActivity` | 어른 화면(⚙ 꾹 누르기) · 표지 찍기 |
| | `CameraFeed`·`Narrator`·`Library` | 카메라 · 소리 · 폰에 저장하는 것 |

## 지킬 것
- 판단하는 규칙은 `core` 에 넣고 시험을 붙인다. 화면 파일에는 그리기와 누르기만.
- 엉뚱한 책을 트는 것이 '모름'보다 나쁘다. `MIN_*` 문턱을 낮추지 않는다. 바꾸려면 `reader.py` 와 함께, `evaluate` 숫자를 붙여서.
- 인터넷 권한·분석 도구·광고·로그인을 넣지 않는다. 새 부품(의존성)은 까닭을 PR 에 적는다.
- 녹음 폴더는 읽기만 한다.
- 진짜 그림책 표지·가족 녹음·아이 사진을 저장소에 넣지 않는다(시험은 도형으로 그린 가짜 표지).
- 아기 화면에 글·단추를 늘리지 않는다. 설정은 어른 화면에.
- `minSdk 29`(노트9 = 안드로이드 10). 자바 새 함수는 폰에 없을 수 있다: `Stream.toList()` 는 안드로이드 14부터라 노트9 에서 멈춘다 → `collect(Collectors.toList())`. `core` 는 자바 8 함수만 쓰게 빌드가 막고(`-Xjdk-release=1.8` 을 풀지 않는다), `app` 은 `:app:lintDebug` 의 NewApi 가 본다. lint 는 `core` 의 것을 못 잡았다.

## 만들기·시험
JDK 17 이상. `android/` 에서:
```
./gradlew -PcoreOnly :core:test      # 안드로이드 도구 없이 됨
./gradlew :app:assembleDebug :app:lintDebug   # 안드로이드 SDK 필요(ANDROID_HOME)
```
웹 작업자(claude.ai)는 Gradle 내려받기가 막혀 둘 다 못 돌린다 → PR 을 올리면 자동 검사(`.github/workflows/storybook-android.yml`)가 대신 돌린다.

교사 PC 는 자바가 PATH 에 없다: `JAVA_HOME=C:/Program Files/Android/Android Studio/jbr`, `ANDROID_HOME=%LOCALAPPDATA%/Android/Sdk`. 끝나면 `./gradlew --stop` — 메모리를 2~3GB 잡고 있다.

설치 파일: `app/build/outputs/apk/debug/app-debug.apk`. 저장소에 넣지 않는다. 서명은 만든 PC 것이라 **다른 곳에서 만든 파일로는 덮어 설치가 안 된다** — 노트9 용은 늘 교사 집 PC 에서 만든다.

기록 보기: `adb logcat -s Storybook` — `준비: 책 N권, 표지 N장` · `봄: <제목|모름> · 일치 N · Nms` · `읽기: <제목> · 시작` · `표지 등록: <제목> · 됨`
