# 유아가 쓰기 쉽게 — 보여 주면 저절로 잇고, 나중에 고치기

> 2026-12-27 계획(claude-web-185). 선생님 12-28 "해" — [docs/bundles/storybook.md](../../../docs/bundles/storybook.md)(T271~T277)로 나눠 만든다. 기록은 [ISSUES.md](../ISSUES.md) ISSUE-016.

## 1. 선생님 말씀
유아도 쓸 수 있게 더 편하게. 읽을 수 있는 것은 아무거나 찍어도 알아서 이어 주고, 이상하거나 모르고 찍었을 수 있으니 저장해 두었다가 나중에 고치거나 잇게.

- '읽을 수 있는 것' = **앱에 녹음이 있는 책**으로 봤다. 녹음 없는 글을 기계 목소리로 읽는 것은 뒤 단계(ISSUE-003).

## 2. 쓰는 모습
**아이** — 누를 것 없이 책을 보여 주기만 한다.
1. 아는 표지 → 지금처럼 바로 읽음.
2. 모르는 표지를 가만히 들고 있음 → '찰칵' → 저절로 저장 → 표지 글자를 읽어 녹음 제목과 견줌.
3. 확실함 → 바로 읽음(**확인 전** 표시). 확실하지 않음 → 짧은 소리·그림으로 "담아 둘게".

**어른** — ⚙ → [새로 들어온 것 N] 에서 사진마다:
[맞아요] · [다른 책] · [새로 녹음] · [PC 에 맡기기] · [버리기]. 이미 이은 표지도 언제든 다른 책으로 옮기거나 지운다.

## 3. 흐름
```
카메라 ─ 아는 표지? ─ 예 ─ 읽기
            │아니오
      CaptureGate(가만히 든 책인가, 읽는 중이 아닌가)
            │예
      저장(CaptureInbox) ─ 글자 읽기 ─ TitleMatcher(녹음 제목 안에서만)
                                   ├ 확실 ─ 자동 표지 추가 ─ 읽기
                                   └ 모름 ─ 어른이 나중에 / PC 에 맡기기(지금의 phone.py covers·name)
```

## 4. 지킬 것
- **잘못 잇는 것이 가장 나쁘다.** 제목이 거의 다 읽히고 2등과 차이가 뚜렷할 때만. 제목의 숫자(1·2권)는 똑같아야 함. 두 글자 이하 제목은 정확히 같을 때만.
- **자동으로 이은 표지는 따로 표시한다**(`covers/auto.txt`; `covers.tsv` 모양은 안 바꿈). 어른이 등록한 표지·미리 넣은 표지를 지우거나 앞서지 않는다. ⚠ 지금의 `CoverStore.add()` 는 같은 제목의 미리 넣은 표지를 지우므로 **자동 연결에 쓰면 안 된다.**
- **읽는 중에는 저장하지 않는다** — 책장을 넘긴 속쪽이 계속 찍힌다.
- **저장하는 사진은 책 부분만 잘라서**(`CoverShot.of(frame).cover` — 저절로 자른 것. null 이면 저절로 잇지 않고 어른에게, 어른은 `CropDialog` 로 귀퉁이를 맞춤). 바닥·이불 무늬까지 표지로 기억하면 다른 책을 그 책으로 읽을 수 있다. 글자는 저장소가 돌려준 사진을 읽어 잇는다(같은 책이면 처음 사진이 남음).
- 같은 책을 여러 번 들어도 한 장만. 정리 안 한 것은 100장까지, 넘으면 오래된 것부터 지움.
- 아이 얼굴·방이 찍힐 수 있다: 사진은 **앱 안에만**. PC(그리고 AI)로 가는 것은 어른이 [PC 에 맡기기]를 누른 것뿐.
- 인터넷 권한 없음은 그대로.

## 5. 아기 화면을 쉽게
- 글 대신 소리·큰 그림(아이는 글을 못 읽음). 단추는 늘리지 않음.
- ⚙ 는 **왼쪽으로 밀면** [고치며 읽기]·[어른 화면] 창, 그냥 누르면 아무 일 없음(선생님 12-29, → ISSUE-019. 12-28 의 '1초·3초 누르기' T278 을 바꿈).
- 화면을 연달아 두드려도 한 번만 받음.
- 앱 밖으로 못 나가게: 폰의 '앱 고정' 설정(코드 없이, 노트9 메뉴 위치는 확인 필요).
- 폰을 세우고 책 자리를 정해 주는 거치대가 있으면 흔들림이 줄어듦(3D 프린트, 따로).

## 6. 먼저 확인할 것 — 폰이 표지 글자를 읽을 수 있나 (T271)
- 후보: 구글 ML Kit 한국어 글자 읽기, **모델을 앱에 넣는 방식**(`com.google.mlkit:text-recognition-korean`). 구글 문서로는 CPU 종류마다 약 4MB 늘어남 → 지금 두 종류라 약 8MB(추정).
- ⚠ 이 부품은 인터넷 권한을 몰래 더하고 사용 통계를 보낸다. `AndroidManifest.xml` 에서 `INTERNET`·`ACCESS_NETWORK_STATE` 를 `tools:node="remove"` 로 빼고, 합친 manifest 를 검사한다. 빼도 글자 읽기는 된다는 다른 프로젝트 보고가 있음(우리 앱에서는 확인 필요).
- 그림 같은 표지 글씨를 얼마나 읽는지는 **모름**. ISSUE-013 에서 잘 틀릴 것 같아 넣지 않았는데 그때도 재 보지는 않았다. 이번에는 후보가 녹음 제목뿐이라 훨씬 유리할 것(추정).
- 재는 법: 진짜 표지 30장 이상, **아기 화면이 실제로 받는 크기(1280×960)** 로. 맞음·틀림·모름을 센다.
- 갈림길(제안): 틀림 0 이고 절반 이상 맞으면 넣는다. 못 미치면 글자 읽기 없이 만든다 — 모두 '모름'으로 담기고 어른·PC 가 이름을 붙인다. 저장·확인 화면은 어느 쪽이든 쓴다.

## 7. 나눠 만들 때의 약속 (이름·모양)
서로 기다리지 않게 먼저 정한다. 바꾸면 이 절도 같은 PR 에서.

```kotlin
// T272 core/TitleMatcher.kt — 안드로이드를 모름
object TitleMatcher {
    data class Line(val text: String, val height: Int)          // 읽은 줄과 글자 높이(큰 글자 = 제목일 가능성)
    fun match(lines: List<Line>, titles: List<String>): String? // 확실할 때만 제목, 아니면 null
}

// T273 core/CaptureInbox.kt
class CaptureInbox(dir: File, maxOpen: Int = 100) {
    enum class Status { UNKNOWN, AUTO }                          // 어른이 맞다고 하면 목록에서 빠지고 표지만 남음
    data class Item(val id: String, val atMs: Long, val status: Status, val title: String?, val readText: String, val photo: File)
    fun add(jpeg: ByteArray, atMs: Long, readText: String): Item // 같은 책이면 새로 만들지 않음
    fun list(): List<Item>                                       // 새것부터
    fun linkAuto(id: String, title: String, covers: CoverStore): Boolean
    fun confirm(id: String, title: String, covers: CoverStore): Boolean  // [맞아요]·[다른 책]
    fun drop(id: String, covers: CoverStore)                     // 자동 표지도 같이 지움
}
// CoverStore 에 더함: addAuto(title, jpeg), removeById(id), confirmAuto(id)

// T274 core/CaptureGate.kt
class CaptureGate {
    /** true 면 지금 한 장 저장. 읽는 중(busy)이면 늘 false, 한 번 저장한 뒤에는 책이 치워질 때까지 false. */
    fun onFrame(nowMs: Long, known: Boolean, features: Int, motion: Double, busy: Boolean): Boolean
}
```

## 8. 순서
```
T271 글자 재기(교사 PC) ─────────────┐
T272 제목 맞추기 ────────────────────┤
T273 모아 두기 ─ T275 확인 화면 ─────┼─ T277 잇기·설치(총괄)
T274 저장 때맞춤 ────────────────────┤
T276 아기 화면 쉽게 ─────────────────┘
```
- T272·T273·T274 는 파일이 달라 동시에 된다.
- ⚠ 예정된 '읽어 주면서 표시하고 고치기'(ISSUE-014·015, 0.5.2)도 `MainActivity` 를 고친다. **동시에 만들지 않는다**(먼저 시작한 쪽을 합친 뒤 다음). 처음 설계의 '⚙ 짧게 누르면 고치며 읽기'는 아이도 누를 수 있어 1초 누르기로 정했다(교사 결정 12-28, T278) → 12-29 왼쪽으로 밀기로 바꿈(ISSUE-019).
