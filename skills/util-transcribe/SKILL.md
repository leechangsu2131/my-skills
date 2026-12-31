---
name: util-transcribe
description: 녹음 파일을 글로 전사한다. “녹음 전사해 줘”, “받아써 줘”, “이 녹음 글로 바꿔 줘”, “회의 녹음 파일”, “webm·m4a·mp3 를 글로” 요청에 사용한다. 요약·분류는 personal-knowledge-inbox 지식 자동 정리, 유튜브는 유튜브 창구, 자막 파일(SRT)은 personal-mp3-baby로 보낸다.
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.1.0
  summary: 녹음 파일을 클로바 노트로 받아써 UTF-8 글 파일로 저장한다.
---

# 녹음 전사

녹음 파일을 전사해 `[시:분:초] 말한 사람 번호: 말` 줄의 UTF-8 글 파일로 저장한다. 클로바 노트 동작은 `personal-knowledge-inbox/clova.py`를 불러 쓴다. 전사만 제공하며 요약·분류는 하지 않는다.

## 언제 쓰나

- “녹음 전사해 줘”, “받아써 줘”, “이 녹음 글로 바꿔 줘”, “회의 녹음 파일”, “webm·m4a·mp3 를 글로”처럼 녹음 파일 자체를 글로 만들 때.
- 요약·분류는 `personal-knowledge-inbox` 지식 자동 정리, 유튜브 영상은 유튜브 창구, 자막 파일(SRT)은 `personal-mp3-baby`를 쓴다.

## 준비

- 네이버 로그인 상태의 전용 클로바 크롬이 필요하다. `clova.py`가 평소 쓰는 크롬 창 방식으로 연다.
- 파일 길이 측정에는 WAV 내장 처리를 쓰고 다른 형식은 기존 `audio_export.py`가 찾는 ffmpeg를 쓴다. ffmpeg가 WebM 길이를 `N/A`로 내면 PyAV 오디오 패킷 시각으로 잰다. 길이를 확인할 수 없으면 업로드 전에 멈춘다.
- 클로바 단일 파일 한도는 180분이다. 새 업로드는 `collect.clova_accounts()` 순서로 로그인·`remaining()` 잔여 시간을 확인해 충분한 첫 계정을 쓴다. 남은 시간이 모자라거나 로그인이 풀린 계정은 건너뛰고, 모두 쓸 수 없으면 계정별 까닭을 알린다.
- 클로바 화면의 업로드 입력 허용 형식은 2026-12-29 확인 기준 `.m4a`, `.mp3`, `.aac`, `.amr`, `.wav`다. `.webm`은 데이터 폴더 안에서 단일 채널 24kHz AAC m4a로 바꿔 올린다. 원본과 변환본 길이 차이가 2초를 넘으면 올리지 않는다. `.ogg`·`.flac` 등 직접 받지 않는 형식은 이유와 `python collect.py whisper` 안내를 내고 올리지 않는다. 파일별 180분 한도를 업로드 형식과 관계없이 확인한다. 저장된 노트가 있으면 변환을 건너뛴다. 전사 글을 받아 결과 파일을 쓴 뒤에는 `통과`·`확인 필요`와 관계없이 변환본을 지우고, 원본은 그대로 둔다.
- 결과와 해시→노트 ID·계정 번호 기록은 `내 문서\my-skills-data\util-transcribe\`에 저장한다. 예전처럼 노트 ID만 적힌 기록은 계정 프로필을 차례로 찾아 맞는 계정을 기록한다. 끝까지 찾지 못하면 새로 올리지 않고 멈춘다. 원본 옆에는 파일을 만들지 않는다.

## 사용법

```powershell
python transcribe_file.py <녹음>
python transcribe_file.py <녹음> --out <파일>
```

파이썬에서는 `transcribe(audio, out=None)`을 부른다. 반환값에는 `path`, `duration_seconds`, `last_seconds`, `characters`, `method`, `status`가 있다. 끝 시각이 녹음 길이보다 30초 넘게 짧으면 무음일 수 있어 `확인 필요`를 반환한다. 명령은 이 경우 종료 코드 2, 처리 실패는 0이 아닌 코드와 한 줄 까닭을 낸다.

같은 내용의 파일은 SHA-256으로 찾아 저장해 둔 노트 ID와 계정을 재사용한다. 자동 정리(inbox)와 이 스킬이 같은 기록을 써서 어느 쪽에서 먼저 올려도 다른 쪽이 이어 받는다. inbox는 `upload_only()`로 올리고 `transcript_with_client()`로 결과를 가져오므로 다음 실행으로 전사가 이어진다.

## 문서

- [ISSUES.md](ISSUES.md) — 진행 중 작업과 해결 기록
- 공용 전사 기준: [docs/knowhow/transcription.md](../../docs/knowhow/transcription.md)

## 고칠 때

  - 예약 작업에서 Clova를 열 때는 창 자르기에 기대지 말고 `--window-position=-32000,-32000` 과 작은 크기를 주며, CDP 백그라운드 렌더링을 켠다. 사람이 로그인할 때는 `reveal()` 에서 기본 화면 작업 영역으로 옮긴다 (→ ISSUE-002).
  - Chrome 복원 창이 부모를 화면 밖에 둔 뒤에도 보이면 `Default/Preferences` 의 `profile.exit_type` 이 `Crashed` 인지 확인한다. 전용 프로필이 닫혔을 때만 `Normal` 로 정리하고, 시작 중 소유 창도 옮긴다. `reveal()` 직전에는 창 감시를 멈춘다 (→ ISSUE-002).

- 시험에서 `No module named 'imageio_ffmpeg'` 로 4개가 실패 → 터미널의 `python` 이 ffmpeg 없는 다른 파이썬 → 예약 실행이 쓰는 `C:\Python313\python.exe` 로 돌린다(→ ISSUE-001).
- 전사 재시도는 파일명 대신 SHA-256→노트 ID·계정 번호 기록을 사용한다. 글자만 있는 옛 기록은 지원 계정 프로필에서 노트를 찾아 기록을 보강한다. 업로드 다음 동작보다 먼저 기록을 디스크에 쓴다.
- 화면의 기존 안내나 노트 이름에 '형식·오류·실패'가 있음 → 전체 화면 문구를 거절로 오인 → 파일 선택 전 줄을 저장해 선택 뒤 새 줄만 보고, 인식 요청 시작 뒤에는 알림을 무시한다(→ ISSUE-001).
- `.webm`은 데이터 폴더 안에서 m4a로 변환하고 원본 대비 길이 차가 2초 이내인지 확인한 다음 올린다. 파일 선택 전에 보이던 화면 문구를 기준으로 저장하고, 선택 뒤 새로 보인 거절 줄만 반환한다. `/recognition` 요청 시작 뒤에는 알림을 거절로 처리하지 않는다. 노트 목록은 검사하지 않는다. inbox의 원래 transcript 형식은 바꾸지 않는다.
- 클로바 파일 길이 한도는 180분, 잔여 변환 시간은 `Clova.remaining()`에서 읽는다(→ `personal-knowledge-inbox/ISSUES.md` ISSUE-013).
- `UnicodeDecodeError: 'cp949' codec can't decode byte ...` 또는 ffmpeg 결과의 stderr가 `None`이 됨 → `subprocess.run(text=True)`가 Windows 기본 cp949로 읽음 → 캡처 출력에 `encoding="utf-8", errors="replace"`를 지정한다(→ ISSUE-001).
- `'새 노트'를 눌렀지만 '파일 첨부'가 나타나지 않았어요` → `_click()`의 참은 입력 전송만 뜻하고 DOM 클릭은 0건, 새 기능 요청도 0건 → 단추 준비를 기다리고 클릭 뒤 DOM 이벤트·파일 첨부·주소·새 탭·요청을 확인해 기록한다. CDP 입력이 DOM 클릭으로 이어지지 않은 것은 확인했지만 정확한 까닭은 확인 전(→ ISSUE-001).
- 저장된 녹음의 상태가 `클로바 대기`인데 기록 계정이 현재 목록에 없음 → 대기 녹음은 계정 누락 검사를 건너뜀 → 계정 목록에 없다는 오류를 기록하고 다시 올리지 않는다(→ ISSUE-001).

- `클로바 노트 전용 크롬에 네이버 로그인이 필요해요: python collect.py clova-login` → `Clova`를 로그인 인자 없이 직접 열면 기존 인증을 못 씀 → `personal-knowledge-inbox.collect.open_clova()`를 통해 연다(→ ISSUE-001).
- inbox 시험이 실제 사용자 데이터 경로에 `notes_by_hash.json`을 만들거나 고침 → `skill_env.data_dir()`를 시험 임시 디렉터리로 바꾸고, 올리기와 가져오기를 잇는 통합 시험도 같은 임시 ledger를 쓰게 한다(→ ISSUE-001).
