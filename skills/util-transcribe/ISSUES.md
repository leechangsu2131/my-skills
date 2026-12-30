# util-transcribe 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-001: 전사 기능을 한 스킬로 모으기 (2026-12-29)
- **상태**: 🟢 2단계 완료 — 클로바 구현과 자동 정리 경로를 이 스킬로 모았고, 수업 비서 경로는 다음 단계로 남겼다.
- **1단계 한 것**: `transcribe_file.py` 명령과 `transcribe(audio, out=None)` 함수, 해시→노트 ID 재시도 기록, 형식·길이 확인과 결과 점검을 추가했다. 2단계에서 클로바 구현을 이 스킬로 옮겼다.
- **실제 확인 (2026-12-29)**: 시험용 Windows 한국어 음성 WAV 17.28초. 클로바 전사 글 129자, 마지막 구간 끝 16.66초, 결과 통과. 첫 업로드까지 23.3초였고 같은 파일 재호출은 저장한 노트 ID로 이어받아 업로드하지 않음(확인용 재호출 10.2초). 실제 음성·전사문은 사용자 데이터 폴더에만 둠.
- **2단계 계획**:
  1. 완료: 클로바 구현을 `clova.py`로 옮겼다. inbox는 호환 모듈을 유지하고 `collect`의 올리기·가져오기는 `upload_only()`·`transcript_with_client()`를 쓴다. 매일 자동 실행은 기존 흐름을 유지한다.
  2. `skills/teacherlesson-assistant/transcribe.py` `run()` → `process_recording()` → `load_transcriber()`의 faster-whisper 전사 경로를 조사해 내 PC 전사를 이 스킬로 옮긴다. `audio_export.py`는 녹음 조각 합치기/변환 경로인지 함께 확인한다. 수업 기록·메모 맞추기는 기존 수업 비서에 남긴다.
  3. 완료: 업로드 대기 중 표시된 클로바 알림·거절 문구를 읽어 그대로 오류로 반환한다. 업로드 요청 뒤에도 결과 노트나 오류 알림을 확인한다.
- **이번 확인**: `.m4a`, `.mp3`, `.aac`, `.amr`, `.wav`, `.webm`을 받는다. 기존 결과 형식은 유지한다. webm 변환·해시 ledger·변환 중 빈 노트 이어받기·거절 문구 전달을 시험했다. 두 스킬 시험 101개 통과. 루트 `tests/`: 826 passed, 1 skipped. inbox 시험은 `skill_env.data_dir()`를 임시 폴더로 바꿔 사용자 데이터 ledger를 건드리지 않는다. 카탈로그 검사 종료 코드 0.
- **관련 파일**: `transcribe_file.py`, `clova.py`, `tests/test_transcribe_file.py`, `skills/personal-knowledge-inbox/collect.py`, `skills/personal-knowledge-inbox/clova.py`, `skills/teacherlesson-assistant/transcribe.py`
- → 노하우: `SKILL.md` 고칠 때

## 📌 백로그

_없음_

## 🟢 해결됨

_없음_
