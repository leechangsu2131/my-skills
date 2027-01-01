# 여러 실행이 함께 쓰는 파일(윈도우)

상태·설정 JSON 하나를 여러 프로그램·창·두 PC 가 함께 읽고 쓸 때의 요령. 혼자 쓰는 파일이면 필요 없다.

## 증상 → 먼저 볼 것

| 증상 | 까닭 · 할 일 |
|---|---|
| `PermissionError`(`[WinError 5]`·`[Errno 13]`)가 `os.replace`·`read_text` 에서 **가끔** | 윈도우는 남이 그 파일을 읽거나 바꿔 끼우는 순간 거절한다. 잠깐 쉬고 다시 → 아래 1 (→ util-ai-delegate ISSUE-128) |
| 목록·설정이 갑자기 비거나 기본값으로 돌아감 | 못 읽은 것을 `{}` 로 보고 그대로 저장했나 → 아래 2 |
| 방금 고친 값이 옛 값으로 돌아감 | 통째로 읽어 통째로 저장 → 아래 3. OneDrive 파일이면 충돌 사본도 → [크롬 매니저 공유 설정](../../skills/util-chrome-profiles/references/knowhow-shared-config.md) |
| 시험이 가끔만 실패 | 시험 탓으로 넘기거나 다시 돌려 통과시키지 말고 아래 '가리는 법'부터 |

## 쓰는 법

1. 임시 파일에 쓰고 `os.replace` 로 바꿔 끼우는 것만으로는 모자란다. 읽기와 바꿔 끼우기를 **둘 다** `PermissionError` 일 때 짧게(5~30ms, 제각각) 쉬고 다시 하게 감싼다. 끝(5초쯤)을 정해 둔다 (→ util-ai-delegate ISSUE-128).
2. `except OSError: 빈 값` 으로 쓰지 않는다. 빈 값은 파일이 **없을 때만**(`FileNotFoundError`). 못 읽었으면 오류로 멈춘다 — 빈 값으로 넘기면 다음 저장이 내용을 지운다 (→ util-ai-delegate ISSUE-128).
3. 저장 직전에 다시 읽어 **내가 바꾼 줄만** 넣는다 (→ util-ai-delegate ISSUE-005·017). 그래도 같은 순간에 겹치면 덮일 틈은 남는다. 그것도 안 되는 일이면 잠금 파일로 차례를 세운다(본보기 `delegate.py` `_one_start`).
4. `write_text` 를 여러 프로세스가 함께 부르면 고정 `.tmp` 이름이 서로 지워 `FileNotFoundError` 가 날 수 있다 → 호출마다 고유한 중간 경로를 주고 최종 경로로 원자 교체한다 (→ util-chrome-profiles ISSUE-294).
5. 깨진 JSON 은 여러 번 다시 읽은 뒤에도 모양이 안 돌아오면 `.broken-날짜-시각` 으로 보존하고 새로 시작한다. 사람 확인이 필요한 기록(출결)은 옮기지 않고 오류를 보여 준다. 잠금·보존에 실패하면 저장을 건너뛴다.
4. `write_text` 를 여러 프로세스가 함께 부르면 고정 `.tmp` 이름이 서로 지워 `FileNotFoundError` 가 날 수 있다 → 호출마다 고유한 중간 경로를 주고 최종 경로로 원자 교체한다 (→ util-chrome-profiles ISSUE-294).

## 가끔 실패하는 시험 — 내 수정 탓인지 가리는 법

1. 고치기 전 코드를 임시 폴더에 꺼내(`git archive HEAD <폴더>`) 그 시험만 같은 횟수(10번 넘게) 돌려 견준다. 전에도 실패하면 내 수정 탓이 아니다.
2. 도구 문제인지 본다: **임시 폴더의 가짜 파일**로 프로그램 4개가 몇 초 동안 함께 읽고 쓰게 해 예외와 빈 값으로 읽힌 횟수를 센다. 128 에서는 8초에 예외 1847·빈 목록 809 → 고친 뒤 0·0. **0 이 나오면 정말 저장했는지 저장 횟수부터** — 1-2 점검에서 가짜 문구를 못 알아들어 한 번도 안 쓰고 '사라짐 0'이 나왔다가, 문구를 고치니 5판 중 5판이었다.
3. 고정 시험은 우연에 맡기지 않는다: `os.replace`·`read_text` 가 처음 두 번 `PermissionError` 를 내는 대역을 쓴다. 고치기 전 코드에서 실패하는지 먼저 본다. 시계·`sleep` 도 대역으로(안 그러면 '끝내 잠김'을 흉내 내는 데 진짜로 5초가 걸린다).

## 참고 구현

- `skills/util-ai-delegate/delegate.py` `_when_unlocked`·`_state`·`_save`, 시험 `test_state_waits_when_file_is_briefly_locked`.
- 공용 코드로 묶지 않는다(교사 결정 2026-12-08) — 필요한 스킬이 가져가 고쳐 쓴다. 어느 스킬에 1·2 가 필요한지는 [2027-01-02 점검](../reviews/shared-files-0102.md). 못 읽으면 안 쓰는 본보기는 `skills/util-chrome-profiles/weekly_usage.py` `_read`·`record`.
