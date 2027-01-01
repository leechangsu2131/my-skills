# util-transcribe 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다.

## 🔵 진행 중

### ISSUE-002: 예약 작업의 전용 크롬 창이 화면을 가림 (2026-12-31)
- **상태**: 🟢 실제 화면 확인 완료 (2026-12-31).
- **원인**: 부모 창만 화면 밖에 놓였고, Chrome 복원 팝업은 소유 창이라 `quiet_window` 검색에서 빠졌다. 전용 프로필 `profile.exit_type`이 `Crashed`여서 팝업이 반복 생성됐다.
- **고침**: 전용 프로필이 닫힌 때만 `Crashed` 표식을 `Normal`로 정리한다. 시작 중 같은 프로세스의 소유 창을 화면 밖으로 옮기고, `reveal()`·닫기 때 감시를 중지한다.
- **시험**: 수정 뒤 `open_clova()` 3회 모두 노트 10개 읽음, 화면 안 새 창 0회·앞 창 변경 0회. `reveal()`은 `(570,271)–(1670,1121)`의 1100×850 보통 창으로 확인 후 즉시 닫음. 수정 전에는 소유 복원 팝업 3회(각 6.6~6.9초) 관찰.
- → 노하우: SKILL.md `고칠 때`

### ISSUE-001: 전사 기능을 한 스킬로 모으기 (2026-12-29)
- **상태**: 🟢 2단계 완료·보완 — 업로드 거절 오인, 이름만 같은 노트 기록, 계정 대기, 실패 노트 재시도를 고쳤다.
- **1단계 한 것**: `transcribe_file.py` 명령과 `transcribe(audio, out=None)` 함수, 해시→노트 ID 재시도 기록, 형식·길이 확인과 결과 점검을 추가했다. 2단계에서 클로바 구현을 이 스킬로 옮겼다.
- **실제 확인 (2026-12-29)**: 시험용 Windows 한국어 음성 WAV 17.28초. 클로바 전사 글 129자, 마지막 구간 끝 16.66초, 결과 통과. 첫 업로드까지 23.3초였고 같은 파일 재호출은 저장한 노트 ID로 이어받아 업로드하지 않음(확인용 재호출 10.2초). 실제 음성·전사문은 사용자 데이터 폴더에만 둠.
- **2단계 계획**:
  1. 완료: 클로바 구현을 `clova.py`로 옮겼다. inbox는 호환 모듈을 유지하고 `collect`의 올리기·가져오기는 `upload_only()`·`transcript_with_client()`를 쓴다. 매일 자동 실행은 기존 흐름을 유지한다.
  2. `skills/teacherlesson-assistant/transcribe.py` `run()` → `process_recording()` → `load_transcriber()`의 faster-whisper 전사 경로를 조사해 내 PC 전사를 이 스킬로 옮긴다. `audio_export.py`는 녹음 조각 합치기/변환 경로인지 함께 확인한다. 수업 기록·메모 맞추기는 기존 수업 비서에 남긴다.
  3. 완료: 업로드 대기 중 표시된 클로바 알림·거절 문구를 읽어 그대로 오류로 반환한다. 업로드 요청 뒤에도 결과 노트나 오류 알림을 확인한다.
- **이번 확인**: `.m4a`, `.mp3`, `.aac`, `.amr`, `.wav`, `.webm`을 받는다. 기존 결과 형식은 유지한다. webm 변환·해시 ledger·변환 중 빈 노트 이어받기·거절 문구 전달을 시험했다. 두 스킬 시험 101개 통과. 루트 `tests/`: 826 passed, 1 skipped. inbox 시험은 `skill_env.data_dir()`를 임시 폴더로 바꿔 사용자 데이터 ledger를 건드리지 않는다. 카탈로그 검사 종료 코드 0.
- **이번 보완**: 선택 전 보이던 줄과 노트 목록은 거절에서 제외하고, 새 거절 줄만 돌려준다. 인식 요청 뒤 알림은 무시한다. 이름으로 찾은 노트는 길이가 2초 안에서 맞을 때만 해시 기록한다. 업로드 기록은 같은 실행에서 다시 해시하지 않는다. 기록 계정 누락·로그인 실패 사유를 `error`에 남기고, FAIL 노트는 한 번만 다시 올린다. `.ogg`·`.flac` 거절에는 whisper 명령을 안내하고 길이 한도는 모든 업로드 형식에 적용한다.
- **시험**: 두 스킬 시험 107개 통과. 로컬 `tests/`는 25% 진행 뒤 10분 넘게 걸려 중단했고, PR 자동 `python -m pytest -q`는 성공. 카탈로그 종료 코드 0(기존 경고만). 실제 합성 음성은 기존 클로바 탭에서 작업공간을 확인하지 못해 로그인 시도 없이 보류했다.
- **12-30 이어서 확인**: `transcribe_file._collect_module()`에서 중앙 `.env`를 읽는 수정과 호출 시험을 마무리했다. 수정 전 확인한 전사 시험은 27개 통과, 새 시험 1개만 `NameError: name 'transcribe_file' is not defined`로 실패했다. 요청서에 적힌 길이·WebM 네 시험은 이 실행에서 통과했다. 시험용 계정 기록 이름 오류를 `tf`로 고쳤다. 대기 녹음도 기록 계정이 계정 목록에 없으면 이유를 남기고 건너뛰도록 했다.
- **클로바 화면 확인 (12-30)**: 계정 1 홈에서 `새 노트` 입력을 보냈지만 주소는 `/home`, 새 탭 0, `파일 첨부` 없음. 홈 노트 목록 조회는 200이었고, 누른 뒤 새 기능 요청은 0건, 실패 응답도 없었다. 대화상자도 없었다. DOM 캡처에서 `click` 이벤트 0건을 확인했다. 따라서 `_click()`의 참은 입력을 보냈다는 뜻이고 브라우저 입력이 DOM 클릭으로 전달되지 않은 것은 확인했다. 전달되지 않은 정확한 까닭은 아직 모른다. 계정 2도 새 화면으로 가지 않았다. 합성 음성 실제 업로드는 실패했다. main의 `personal-knowledge-inbox/clova.py`도 같은 `_click()`·`upload()` 흐름이므로 21:00 자동 실행도 막힐 가능성이 높다. 21:40 뒤 다시 확인한다.
- **시험**: util-transcribe·personal-knowledge-inbox 109개 통과(경고 1개: requests 의존성 버전 조합).
- **PR 자동 시험**: catalog·privacy·두 pytest 작업 및 나머지 작업은 통과. `tests (teacherlesson-assistant)`는 범위 밖 기존 실패 `test_available_subjects_includes_no_lesson_subjects` (`soc-3`/`soc-1`)로 실패했다.
- **PR matrix**: `tests (repo-root)`·catalog·privacy 통과. `teacherlesson-assistant`의 `tests/test_timetable_change.py::test_available_subjects_includes_no_lesson_subjects`는 `soc-3`/`soc-1` 불일치로 실패(이 작업 변경 파일 밖).
- **관련 파일**: `transcribe_file.py`, `clova.py`, `tests/test_transcribe_file.py`, `skills/personal-knowledge-inbox/collect.py`, `skills/personal-knowledge-inbox/clova.py`, `skills/teacherlesson-assistant/transcribe.py`
- → 노하우: `SKILL.md` 고칠 때

## 📌 백로그

_없음_

## 🟢 해결됨

_없음_
