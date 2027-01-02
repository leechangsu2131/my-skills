---
name: personal-storybook-reader
description: 구형 폰(또는 태블릿)을 '책 읽어 주는 기계'로 만드는 가족용 그림책 리더. 표지를 카메라에 비추면 우리 서재(그림책 카드 166권)에서 어느 책인지 알아보고, 가족 녹음이 있으면 그 목소리로, 없으면 AI 음성으로 그림책답게 읽어 준다. 네이버 클로바 램프를 대신한다. "클로바 대신", "책 읽어 주는 폰", "표지 보여주면 읽어줘", "그림책 녹음 틀어줘" 같은 요청에 쓴다.
metadata:
  category: 개인·생활
  status: 개발
  version: v0.2.0
  summary: 구형 폰 카메라로 그림책 표지를 알아보고 가족 녹음 또는 AI 음성으로 읽어 주는 가족용 리더(클로바 램프 대체).
---

# 📖 personal-storybook-reader

구형 폰을 아기용 '책 읽어 주는 기계'로 만든다. 네이버 클로바 램프가 하던 일을, 우리 집에 맞게 더 낫게 한다.

> **왜 램프를 고치지 않고 새로 만드나**, 전체 설계·오케스트레이션 계획은 [references/design.md](references/design.md). 처음 손대기 전에 그 문서부터 읽는다.
> 쓰는 책 데이터는 [`picture-book-library`](../picture-book-library/SKILL.md) 서재(그림책 카드 166권, 표지 164장, ISBN·학년·내용 포함)를 그대로 재활용한다.
> 받아 적기(`page_gaps.py`)나 말 알아듣기를 고치기 전에는 [전사 노하우](../../docs/knowhow/transcription.md) §0·참고 구현부터.

## 무엇을 개선하나 (램프의 한계 세 가지)
1. **표지만 보고 바로 못 읽음** → 표지 사진을 우리 서재 안에서만 맞춰(closed-set) 어느 책인지 알아본다.
2. **책의 어느 쪽인지 모름** → (뒷 단계) 펼친 쪽을 알아보거나 "다음"으로 넘긴다. 초기엔 책 단위.
3. **그림책답게 못 읽음** → 가족 녹음(가장 따뜻함) 또는 요즘 AI 음성(천천히·따뜻하게). 둘 다 지원한다.

## 언제 쓰나
- 아기에게 그림책을 읽어 주는 기계를 만들거나 고칠 때, 가족 녹음을 책에 연결할 때.
- **쓰지 않음**: 수업용 그림책 추천·카드 관리는 `picture-book-library`. MP3 잠자리동화 자막은 `personal-mp3-baby`.

## 선생님이 정한 것 (2026-12-26)
- 책 알아보기: **표지 사진 인식부터** (스티커 없이). QR/NFC 는 인식이 흔들릴 때의 보조.
- 목소리: **가족 녹음 + AI 음성 둘 다**. 녹음 있으면 녹음, 없으면 AI.
- 녹음 입구: 하루 기록처럼 **갤럭시 음성 녹음 → FolderSync → 드라이브 `녹음함`**. 이미 약 120권이 책 제목 이름으로 올라와 있다. **새 녹음 이름은 `그림책 <제목>`**(선생님 결정 2026-12-26) — 밤 받아쓰기에서 빠진다. 옛 녹음은 이름을 안 바꿔도 된다.

## 준비 (개발 예정)
- 비밀값·설정: 중앙 `OneDrive\96. 인증\.env` 에 `PERSONAL_STORYBOOK_READER__KEY` 로. (AI 음성 API 키 등은 쓰게 될 때 넣는다.)
- 녹음·표지 지표·사진은 `내 문서\my-skills-data\personal-storybook-reader\` (`data_dir()`). **아기 사진·가족 녹음은 저장소에 커밋하지 않는다.**

## 노트9 앱 (2026-12-26~)
폰 혼자 다 한다(PC·인터넷 필요 없음). 구조·만들기·시험은 [references/app.md](references/app.md).
1. 앱 오른쪽 위 ⚙ 를 **왼쪽으로 밀고** [어른 화면] → [드라이브에서 녹음 가져오기] → ☰ → 드라이브 → `녹음함` → 파일 하나 꾹 → ⋮ → 모두 선택 → 열기. 책 녹음만 앱 안으로 복사된다. 새 책이 생기면 똑같이 하면 새것만 온다. (FolderSync 로 받아 둔 폴더가 있으면 [폰에 있는 폴더 쓰기])
2. 서점에서 찾은 표지는 미리 들어 있다. 없는 책은 눌러서 책을 네모 가운데에 두고 찍는다. 찍은 사진에 **귀퉁이 점 네 개**가 뜨고 바닥은 저절로 잘라 본다 → 선이 표지에 맞으면 [자르고 저장], 아니면 점을 끌어 맞춘다. 안 자른 사진은 [그대로 저장] 을 눌렀을 때만 남는다. 이미 바닥이 남은 표지는 책을 누르고 [다시 자르기]. 카메라는 뒤쪽이 기본([카메라 앞뒤 바꾸기]).
3. 앱을 켜 두고 표지를 보여 주면 읽는다. 화면을 누르면 쉬고, 또 누르면 이어 읽는다.
4. 표지 여러 권을 한꺼번에: 앱 아이콘을 길게 눌러 [여러 권 찍기](아기 화면을 거치지 않음), 또는 어른 화면의 [여러 권 한꺼번에 찍기] → 4~6권을 띄워 놓고 제목이 읽히게 위에서 찍는다. 원본 사진은 앱 안에 저장되고, 집 PC 에서 `sheets` 로 가져와 AI 가 표지를 나눈다. 이름은 폰이나 PC 에서 나중에 붙인다(`covers`·`name`).
5. 넘길 때 소리: 어른 화면에서 표지 있는 책을 눌러 [넘어감 표시하기] → 들으며 [넘어감]. 새 녹음은 녹음하면서 [넘어감].
   읽는 중에 ⚙ 를 왼쪽으로 밀고 [고치며 읽기]: [◀ 5초 뒤로]·[5초 앞으로 ▶]·[넘어감]·[방금 소리 아님]·[다른 책이에요]. 넘어가는 곳을 놓쳤으면 [◀ 5초 뒤로] 로 다시 듣고 그 순간 [넘어감]. 같은 자리의 [고치며 읽기 끄기] 를 누르거나 책이 끝나면 꺼진다. 잘못 고쳤으면 [넘어감 표시하기] 화면의 [고치기 전으로]. ⚙ 는 그냥 누르면 아무 일도 없다(아이 실수 막기).
6. 새 책은 어른 화면의 [새 책 녹음하기]: 이름 적기 → 녹음 → 쉬기·이어서 → 저장. 폰의 `Music/그림책녹음` 에도 한 벌 남는다.

새 앱 깔기(총괄이 함, 선생님은 누를 것 없음):
```powershell
C:\Python313\python.exe skills/personal-storybook-reader/phone.py link      # 처음 한 번, 폰을 껐다 켠 뒤: USB 로 꽂고
C:\Python313\python.exe skills/personal-storybook-reader/phone.py install   # 그 뒤로는 와이파이로 덮어 설치(표지·녹음 그대로)
C:\Python313\python.exe skills/personal-storybook-reader/phone.py log       # 앱 기록 보기
C:\Python313\python.exe skills/personal-storybook-reader/phone.py covers    # 이름을 기다리는 표지를 한 장(sheet.jpg)으로 가져오기
C:\Python313\python.exe skills/personal-storybook-reader/phone.py sheets    # 여러 권 원본 사진을 집 PC 로 가져오기
C:\Python313\python.exe skills/personal-storybook-reader/phone.py put      # AI 가 적은 표지를 잘라 번호표로 보기만 하기
C:\Python313\python.exe skills/personal-storybook-reader/phone.py put --send [사진]  # 넣음 예정 표지를 폰에 넣기
C:\Python313\python.exe skills/personal-storybook-reader/phone.py name <id> <제목>   # 이름 적어 주기(다음에 앱을 열면 등록)
```

## PC 에서 표지 찾기 (정확도 재기·시험용)
```powershell
C:\Python313\python.exe skills/personal-storybook-reader/reader.py books                          # 책 목록: 녹음·표지가 있는지
C:\Python313\python.exe skills/personal-storybook-reader/reader.py register "사진.jpg" --title 달님안녕   # 표지 등록
C:\Python313\python.exe skills/personal-storybook-reader/reader.py identify "사진.jpg"             # 어느 책인지 찾기(확실하지 않으면 모름)
C:\Python313\python.exe skills/personal-storybook-reader/reader.py check                          # 같은 표지가 두 책에 붙었는지
C:\Python313\python.exe skills/personal-storybook-reader/reader.py evaluate --seed 1              # 정확도 재기(약 1분 30초)
```

## 주의
- 아기가 쓰는 기계이므로 안전 먼저: 부푼 배터리 폰은 쓰지 않고, 충전기를 꽂은 채 아기 곁에 두지 않는다.
- 녹음·사진은 우리 집에서만 쓴다. 바깥 서비스(클라우드 TTS 등)에 가족 목소리·아기 사진을 올릴지는 쓰기 전에 선생님께 묻는다.

## 고칠 때
막힌 모습별 할 일·시험하는 법은 [그림책 리더 고칠 때](KNOWHOW.md) 부터. 경위·할 일은 [ISSUES.md](ISSUES.md).
