# util-transcribe 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-001: 전사 기능을 한 스킬로 모으기 (2026-12-29)
- **상태**: 🔵 진행 중 — 1단계 전용 전사 입구를 만들었고, 기존 자동 정리·수업 비서의 코드는 아직 그대로다.
- **1단계 한 것**: `transcribe_file.py` 명령과 `transcribe(audio, out=None)` 함수, 해시→노트 ID 재시도 기록, 형식·길이 확인과 결과 점검을 추가했다. 클로바 구현은 기존 `skills/personal-knowledge-inbox/clova.py`를 직접 불러 쓴다. 가짜 시험 11개 통과, `tools/build_catalog.py --check` 종료 코드 0.
- **실제 확인 (2026-12-29)**: 시험용 Windows 한국어 음성 WAV 17.28초. 클로바 전사 글 129자, 마지막 구간 끝 16.66초, 결과 통과. 첫 업로드까지 23.3초였고 같은 파일 재호출은 저장한 노트 ID로 이어받아 업로드하지 않음(확인용 재호출 10.2초). 실제 음성·전사문은 사용자 데이터 폴더에만 둠.
- **2단계 계획**:
  1. `skills/personal-knowledge-inbox/clova.py`의 구현을 이 스킬로 옮기고, `skills/personal-knowledge-inbox/collect.py` `prep()` → `_clova_account()` 안의 `c.upload()`·`c.transcript()` 호출을 이 스킬 함수로 바꾼다. 매일 21:00 자동 실행과 이어지는 드라이브 녹음 처리 때문에 별도 작업으로 한다.
  2. `skills/teacherlesson-assistant/transcribe.py` `run()` → `process_recording()` → `load_transcriber()`의 faster-whisper 전사 경로를 조사해 내 PC 전사를 이 스킬로 옮긴다. `audio_export.py`는 녹음 조각 합치기/변환 경로인지 함께 확인한다. 수업 기록·메모 맞추기는 기존 수업 비서에 남긴다.
  3. `skills/personal-knowledge-inbox/clova.py` `Clova.upload()`의 업로드 대기 중 클로바 거절 문구를 감지해 원인을 바로 반환한다. 이번에는 금지 지시대로 파일을 수정하지 않았다.
- **이번 확인**: `.m4a`, `.mp3`, `.aac`, `.amr`, `.wav`를 받으며 `.webm`은 거절한다. 계정 선택·기록 계정 이어받기·옛 기록 검색·기록 노트 재변환 생략·확인 필요 상태 변환본 삭제를 시험에 추가했다. pytest 19개 통과. ffmpeg 호출의 `text=True`가 Windows cp949로 stderr를 읽어 한글 파일명에서 `UnicodeDecodeError`를 내고 후속 정규식에 `None`을 넘긴 것이 앞 실패 원인이다. UTF-8과 `errors="replace"`를 지정했다. 실제 회의 재호출은 같은 명령으로 계정 2의 기존 노트를 찾아 업로드하지 않았고 51,221자 결과가 이전 `전사.txt`와 바이트 단위로 같았다. 길이 7306.86초, 마지막 인식 7251.85초, 상태 `확인 필요`. 남은 시간은 전후 모두 478.21666666666664분(2027-01-24 재충전). 회의 변환본은 원본 해시 앞부분과 파일명이 일치함을 확인했고 전사 완료 뒤 코드가 삭제했다. `recheck.txt`도 비교 후 삭제했다. `clova.py` 거절 문구 감지는 이번 범위에서 고치지 않았으며 2단계 3번으로 남긴다.
- **관련 파일**: `transcribe_file.py`, `tests/test_transcribe_file.py`, `skills/personal-knowledge-inbox/collect.py`, `skills/personal-knowledge-inbox/clova.py`, `skills/teacherlesson-assistant/transcribe.py`
- → 노하우: `SKILL.md` 고칠 때

## 📌 백로그

_없음_

## 🟢 해결됨

_없음_
