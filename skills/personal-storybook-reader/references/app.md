# 노트9 앱 — 구조와 규칙

> `android/` 를 고치기 전에 읽는다. 뼈대는 총괄(교사 PC Claude Code)이 2026-12-26 에 만들었다. 왜 앱인지는 [design.md](design.md).

## 한눈에
폰 혼자 다 한다. PC·인터넷이 필요 없고, **인터넷 권한을 일부러 넣지 않았다**(가족 목소리·아이 모습이 폰 밖으로 나갈 길이 없음).

```
드라이브에서 고른 녹음 ─ 앱 안 recordings ─┐
폰 폴더(선택) ───────── Library ─ BookCatalog ─┤
뒤 카메라 ─ CameraFeed ─ CoverMatcher(등록한 표지) ─ ReaderSession ─ Narrator(녹음 재생)
                           어느 책?                  언제 읽고 멈출까?     소리
```

| 자리 | 파일 | 하는 일 |
|---|---|---|
| `core` (안드로이드를 모름, PC 에서 시험) | `BookCatalog.kt` | 녹음 파일 이름 → 책 목록. `reader.py` 와 같은 규칙 |
| | `RecordingImport.kt` | 고른 녹음과 앱 안 녹음을 비교하고 안전한 파일 이름을 만든다 |
| | `CoverMatcher.kt` | 표지 찾기. 문턱·순서는 `reader.py` 와 같음 |
| | `CoverStore.kt` | 폰에서 찍은 표지 저장. `replace` 는 [다시 자르기] 가 그 표지 사진만 바꿈 |
| | `RecordingSession.kt` | 새 녹음의 상태·화면 단추 규칙 |
| | `ReaderSession.kt` | 언제 틀고 멈출지. 시간과 결과만 받아 시험하기 쉬움 |
| | `SheetSplitter.kt`·`PendingCovers.kt`·`SheetPhotos.kt` | 사진에서 표지 여럿 찾기(후속 PC 작업) · 이름을 기다리는 표지(`files/pending`) · 원본 사진(`files/sheets`) 안전 저장 |
| | `CoverCutter.kt` | 한 권을 찍은 사진에서 뒤의 바닥을 잘라 냄. 못 찾으면 null(→ ISSUE-018) |
| | `CropQuad.kt`·`ShotLog.kt` | 귀퉁이 맞추기 규칙(`CropState`) · 찍은 원본과 귀퉁이를 `files/shots` 에 40장까지 |
| | `PageMarks.kt` | 넘어감 표시(`files/marks/*.tsv`, 모양은 ISSUE-014)와 한 번만 울리는 규칙, 넘어감 소리 |
| | `Skip.kt` | 고치며 읽기의 5초 앞뒤로(처음 앞·끝 1초 안으로는 안 감) |
| | `ReadingPlaces.kt` | 읽던 곳. 하루 안에 돌아오면 3초 앞부터 |
| `app` (폰 화면) | `MainActivity` | 아기 화면 |
| | `ParentActivity`·`RegisterActivity` | 어른 화면(⚙ 를 왼쪽으로 밀어 [어른 화면]) · 표지 찍기 |
| | `CoverShot` | 카메라 사진 한 장과 바닥 자르기·펴기 |
| | `CropDialog`·`CornerView` | 귀퉁이 점 넷을 맞추는 화면(돋보기). 표지 찍기·[다른 책이에요]·[다시 자르기]가 같이 씀 |
| | `SearchBox` | '책 이름 찾기' 칸: 화면 맨 위, 찾는 동안 단추·큰 사진 접기 |
| | `RecordActivity`·`SeedCovers` | 새 책 녹음 · 앱 시작 때 표지 미리 넣기(화면 밖 단일 작업) |
| | `SheetActivity`·`MarkActivity` | 여러 권 원본 사진 찍기·이름 붙이기 · 들으며 넘어감 표시 |
| | `CameraFeed`·`Narrator`·`Library` | 뒤 카메라 기본 · 소리 · `filesDir/recordings` 에 녹음 복사 · 폰 폴더 읽기 |
| | `activity_record.xml` | 녹음 상태·시간·단추 |

## 설치 파일에 표지 미리 넣기

서점 표지 파일은 저장소에 두지 않는다. 설치 파일을 만들 PC에 다음 폴더를 만들고 `<제목>.jpg` 파일을 넣는다.

```
<coverDir>/seed_covers/그림책 이름.jpg
```

Gradle 프로젝트 속성으로 폴더를 지정한다. 지정하지 않으면 표지 없이 만들어진다.

```powershell
./gradlew -PcoverDir="<내 문서>/my-skills-data/personal-storybook-reader/seed" :app:assembleDebug
```

앱은 설치 뒤 처음 열릴 때 표지를 백그라운드로 처리한다. 확인한 그림 id는 앱 내부 `seeded.txt`에 기록하므로 나중에 표지를 지워도 다음 실행 때 되살아나지 않는다. 개인 표지 폴더와 빌드 결과 APK는 저장소에 넣지 않는다.

## 앱에서 녹음하기

어른 화면의 `새 책 녹음하기`에서 책 이름을 적고 녹음한다. 녹음은 앱 `filesDir/recordings`와 공용 `Music/그림책녹음`에 저장된다. 앱 내부 저장이 기준이며 공용 폴더 복사가 실패해도 앱 녹음은 남는다.

## 지킬 것
- 판단하는 규칙은 `core` 에 넣고 시험을 붙인다. 화면 파일에는 그리기와 누르기만.
- 엉뚱한 책을 트는 것이 '모름'보다 나쁘다. `MIN_*` 문턱을 낮추지 않는다. 바꾸려면 `reader.py` 와 함께, `evaluate` 숫자를 붙여서.
- 인터넷 권한·분석 도구·광고·로그인을 넣지 않는다. 새 부품(의존성)은 까닭을 PR 에 적는다.
- 폰 폴더의 녹음은 읽기만 한다. 드라이브에서 고른 녹음은 앱 안 `recordings` 에 복사해 둔다.
- 진짜 그림책 표지·가족 녹음·아이 사진을 저장소에 넣지 않는다(시험은 도형으로 그린 가짜 표지).
- 드라이브 파일 고르기(→ ISSUE-009): '폴더 고르기'(`OpenDocumentTree`)에는 드라이브가 나오지 않는다 → 파일 여러 개 고르기로. 드라이브는 `.m4a` 를 `video/3gpp` 로 적어 두니 종류에 `video/*` 를 뺄 수 없다. 고른 주소 간직하기는 안드로이드 10 에서 128개까지라 바로 복사한다. 파일 날짜는 초 단위로 견준다(안드로이드 10 은 초까지만 돌려줄 수 있음).
- 목록이 바뀌는 동안 줄이 밀리지 않게 한다. 옆 책을 누르면 표지가 엉뚱한 이름으로 등록된다.
- 하던 녹음·가져오기가 끊기지 않게(→ ISSUE-011): `MainActivity` 를 `singleTask` 로 두지 않고, 겹쳐 뜬 첫 화면은 `isTaskRoot` 로 닫는다. 어두운 화면 전환은 `configChanges` 로 받는다. 녹음 중 홈 → 아이콘으로 돌아오기를 꼭 시험한다.
- 아이가 든 사진은 어디를 거쳐 등록해도 미리 넣은 표지를 지우지 않는다: `CoverStore.addKeepingSeeds`, 기다리는 표지는 `PendingCovers.add(…, fromChild = true)`(→ ISSUE-017).
- `CoverStore` 는 앱에 하나만(`Library.covers`). 둘이면 미리 넣기와 직접 찍기가 서로 지운다.
- 기다리는 표지는 `pendingWorker` 한 줄로만 만진다. 화면 스레드에서 `register`·`drop` 을 부르지 않는다(→ ISSUE-013).
- 여러 권 찍기의 JPEG 원본은 앱 안 `files/sheets` 에만 남긴다. 파일 이름에 `rotationDegrees` 를 적고, 집 PC 에서 그 값만 적용해 바로 세운다(→ ISSUE-013).
- 표지 찾기의 경계 문턱은 고정하지 않고 사진 가장자리(바닥) 잡음으로 나눈다. 가장 위험한 조각은 '흰 표지 안의 네모 그림'(→ ISSUE-013).
- PC 에서 폰의 파일 목록은 `exec-out run-as … sh -c "ls … | cat"` 로 받는다. 그냥 `ls` 는 노트9 에서 여러 칸으로 온다. 가짜 adb 시험만 믿지 말고 폰에서 한 번 돌린다(→ ISSUE-013).
- 앱 바로 가기는 자기 작업 묶음을 비우고 연다. 다른 `taskAffinity` 의 징검다리 화면으로 열어야 하던 녹음·가져오기가 남는다(→ ISSUE-015).
- 노트9 에 없는 이름: `removeLast()` 는 새 안드로이드의 자바 함수와 겹쳐 멈출 수 있다 → `removeAt(lastIndex)`.
- 아기 화면에 글·단추를 늘리지 않는다. 설정은 어른 화면에.
- 아기 화면의 ⚙ 는 그냥 누르거나 꾹 눌러서는 아무 일도 없어야 한다. **왼쪽으로 밀어야** [고치며 읽기]·[어른 화면] 창이 뜬다(`GearSwipe`, 선생님 12-29 — 누른 시간으로 가르는 방식은 버림, → ISSUE-019). 화면 읽어 주기(접근성)는 두 번 두드리기.
- 표지를 저장하는 새 길을 만들면 `CropDialog` 를 거친다. 저절로 자른 것이 없으면 [자르고 저장] 은 점을 옮기기 전에는 안 눌려야 한다(`CropState.canCut`). 안 자른 저장은 [그대로] 단추를 누른 것만(→ ISSUE-018).
- 글자를 치는 검색칸은 화면 **맨 위**에 둔다(`SearchBox`). 플로팅 키보드는 화면을 밀어 올리지 않는다(→ ISSUE-020).
- `files/shots` 원본에는 아이·방이 찍힐 수 있다. PC 로 가져오기(`phone.py shots`)는 선생님께 여쭌 뒤에만, 저장소에 넣지 않는다.
- `minSdk 29`(노트9 = 안드로이드 10). 자바 새 함수는 폰에 없을 수 있다: `Stream.toList()` 는 안드로이드 14부터라 노트9 에서 멈춘다 → `collect(Collectors.toList())`. `core` 는 자바 8 함수만 쓰게 빌드가 막고(`-Xjdk-release=1.8` 을 풀지 않는다), `app` 은 `:app:lintDebug` 의 NewApi 가 본다. lint 는 `core` 의 것을 못 잡았다.

## 만들기·시험
JDK 17 이상. `android/` 에서:
```
./gradlew -PcoreOnly :core:test      # 안드로이드 도구 없이 됨
./gradlew :app:assembleDebug :app:lintDebug   # 안드로이드 SDK 필요(ANDROID_HOME)
```
웹 작업자(claude.ai)는 Gradle 이 플러그인을 못 받아 둘 다 못 돌린다 → PR 을 올리면 자동 검사(`.github/workflows/storybook-android.yml`)가 대신 돌린다.
PR 전에 `core` 시험만 먼저 보려면 kotlinc 로 바로 돌린다(123개 약 7분, 2026-12-28 확인):
- `apt-get install libopencv-java junit5`, kotlinc 는 JetBrains/kotlin GitHub 릴리스.
- `nu.pattern.OpenCV.loadLocally()` 자리를 `System.loadLibrary(Core.NATIVE_LIBRARY_NAME)` 를 부르는 가짜 `object` 로 함께 컴파일하고, 실행에 `-Djava.library.path=/usr/lib/jni`.
- `LC_ALL=C.UTF-8` 이 없으면 한글 파일 이름 시험이 `InvalidPathException` 으로 실패한다.

교사 PC 는 자바가 PATH 에 없다: `JAVA_HOME=C:/Program Files/Android/Android Studio/jbr`, `ANDROID_HOME=%LOCALAPPDATA%/Android/Sdk`. 끝나면 `./gradlew --stop` — 메모리를 2~3GB 잡고 있다.

설치 파일: `app/build/outputs/apk/debug/app-debug.apk`. 저장소에 넣지 않는다. 서명은 만든 PC 것이라 **다른 곳에서 만든 파일로는 덮어 설치가 안 된다** — 노트9 용은 늘 교사 집 PC 에서 만든다.

기록 보기: `adb logcat -s Storybook` — `준비: 책 N권, 표지 N장` · `봄: <제목|모름> · 일치 N · Nms` · `읽기: <제목> · 시작` · `배경 자르기: 찾음|못 찾음 · Nms` · `표지 등록: <제목> · 됨|흐림 · 배경 자름|손으로 맞춤|네모 그대로` · `표지 다시 자름: <제목> · 됨|흐림`
