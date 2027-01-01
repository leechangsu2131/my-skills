# 여러 실행이 함께 쓰는 파일 — 모든 스킬 점검 (2027-01-02, 교사 "다른 스킬에도 같은 위험 있는지 살펴봐줘")

util-ai-delegate ISSUE-128(못 읽은 것을 빈 값으로 보고 저장해 내용이 지워짐)과 같은 모양을 찾았다. **고친 것은 아직 없다.** 고치는 법은 [함께 쓰는 파일 요령](../knowhow/shared-state-files.md).

**본 방법**: Codex 셋이 스킬을 나눠 읽음(읽기만) → 총괄이 저장소의 Python 에서 'JSON 읽기 실패를 받아 넘기는 곳' 169개를 프로그램으로 뽑아 빠진 곳을 채움 → 저장까지 이어지는 곳의 코드를 읽음 → 위 세 곳은 임시 폴더의 가짜 파일로 재현(프로세스 3개가 1.5초 동안 계속 저장, 5판). 일부러 겹치게 한 시험이라 실제로 얼마나 자주 나는지는 모른다.

## 고칠 곳 — 재현됨

| 파일 | 데이터 | 함께 쓰는 쪽 | 5판 중 원래 기록이 사라진 판 | 잃는 것 | 확인 |
|---|---|---|---|---|---|
| `skills/util-chrome-profiles/usage_pause.py` `load`→`record`·`--clear` | `pauses.json`(OneDrive, 두 PC) | 두 PC 의 매니저, OneDrive, 읽는 쪽은 작업반장 `handoff.py` | 5 (`PermissionError` 930번도) | 계정별 소진·풀리는 시각 모두 | ✅ 고침(1-2, ISSUE-296) |
| `skills/util-chrome-profiles/web_stop.py` `_read`→`_write` | `web-stops.json` | `ai_web.py`·`claude_web.py`·`comet_web.py` 가 따로 도는 프로그램. 점검 중에도 다른 대화가 씀 | 4 | '사람 확인'·계정 정지 멈춤 기록 → 멈춰야 할 사이트에 다시 보냄 | ✅ 고침(1-2, ISSUE-296) |
| `skills/util-worker-foreman/foreman.py` `_json_file`→`mark_seen`·`add_waited` | `wait_seen.json`·`wait_spent.json` | `wait` 가 도는 동안 다른 `chat`·`wait` | 5 | 읽은 표시·기다린 시간(잃는 것은 작음) | ✅ 고침(1-2, ISSUE-082) |

뒤의 둘은 바꿔 끼우지 않고 `write_text` 로 바로 써서, 쓰는 도중에 읽히면 반쪽 JSON 을 빈 값으로 본다.

## 같이 고치면 좋은 곳 — 코드로만 확인(재현 안 함)

| 파일 | 까닭 | 확인 |
|---|---|---|
| `skills/teacherlesson-assistant/attendance.py` `_read`→`add` | 서버 하나가 잠금을 잡고 쓰므로 겹칠 일은 드묾. 하지만 그날 파일을 못 읽으면 새 한 건만 남고 그날 출결 기록이 지워짐 | ✅ 고침(1-2, ISSUE-229) |
| `tools/env_watch.py` `load`→`watch` | 기록을 못 읽으면 '처음'으로 보고 지금 `.env` 를 기준으로 삼음. 그때 `.env` 가 옛 모양이면 알리지 못함 | ✅ 고침(1-2, docs/knowhow/env-file.md) |
| `skills/util-ai-delegate/direct_work_hook.py` | 도구를 한꺼번에 여럿 쓰면 훅도 동시에 돎. 잃는 것은 고친 줄 수 | ✅ 고침(1-2, ISSUE-131) |
| `skills/util-chrome-profiles/config_merge.py` `load_links`, `chatgpt_web.py` 한도·그림 기록 | 손으로 적은 프로필↔계정 연결, 계정별 한도 | ✅ 고침(1-2, ISSUE-296) |
| `skills/_shared/teacher_check.py` | 시험 결과. 다시 돌리면 나옴 | ✅ 고침(1-2, ISSUE-131) |

## 그대로 둬도 되는 곳

- 혼자 쓰고 잃는 것이 작음: `util-bat-launcher`, `util-notebooklm` 노트북 목록, `classmanage-exam-graderV2` 설정, `teacherlesson-schedule` 활동 기록, `sites/music_douclass`·`social_class`, `ment.py`, `personal-obsidansystem-main` 상태, 매니저의 `trial`·`pc_tidy`·`new_profile`·`kept_asks`·`merge_watch`.
- 이미 막아 둠: `weekly_usage.py`(못 읽으면 안 씀 — 본보기), `timetable.py` 바꾼 시간표, `day_cleanup.py`, `submissions.py`, 매니저 `config.json`, `personal-knowledge-inbox/collect.py`(못 읽으면 멈춤), `prepare_lessons.write_status`(다시 씀).
- 작업자가 '위험'이라 한 `prepare_status.json` 은 총괄이 내림: 늘 새로 쓰는 진행 표시라 지워질 내용이 없고, 최악은 수업 준비가 두 번 도는 것.

## 못 본 것
- 실제로 이 때문에 기록이 지워진 적이 있는지. 크롬 매니저 ISSUE-065(소진 기록이 사라짐)는 OneDrive 충돌 사본이 까닭으로 적혀 있고, 이 문제도 섞였는지는 모른다.
- `personal-youtube-gemini-kakao-automation`·체슬리 브리프의 '처리한 영상' 목록은 못 읽으면 빈 목록이 됨. 이 PC 예약에는 없고 다른 데서 도는지는 모른다.
- JS 는 낱말로만 훑음. invest·홈페이지 저장소는 범위 밖.
