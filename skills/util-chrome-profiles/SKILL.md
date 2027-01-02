---
name: util-chrome-profiles
description: 여러 Chrome·Edge 프로필을 한 창에서 관리하는 Windows 데스크톱 앱(PySide6). 번호 하나로 새 Chrome 프로필 만들기(학교 구글 계정 로그인·계정 사진을 번호 그림으로·안티그래비티 등록까지, `new_profile.py`). 프로필 그룹화·드래그 이동, 클릭으로 열기·일괄 닫기, 여러 창 같은 사이트로 이동, 다른 탭·오른쪽 탭 일괄 닫기, 프로필·그룹별 작업 시간 재기와 알림·단축키, AI 웹 '사용량 일시 중지' 시각 자동 적기·알림, claude.ai 프로젝트 지침 일괄 바꾸기(맨 위 이름 줄 유지), 답글 모아보기·답 끝남 알림, 프로젝트 대화로 들어가기, '계속'·'다시 시도' 자동 누르기, 창 최대화, 그룹별 이전 작업 이어서·새로 진행(그룹 프롬프트), 창 배치(최대화·최소화·바둑판 n분할), 글자 감시, 문구 찾아 누르기, 모든 프로필에서 대화 제목·본문 찾기(Ctrl+F), 모든 Chrome 프로필 어두운 모드로 바꾸기, 미리보기 드래그로 여러 창 골라 닫기, 기타 브라우저 창(자동화용 등) 관리, 시작 URL 일괄 지정, 열린 창 미리보기(작업표시줄 미리보기처럼), 여러 창 커서 위치에 같은 글 일괄 입력, 화면 변화 없음 감시·Ctrl+클릭 타이머 알림. '크롬 프로필 관리', '크롬 프로필 매니저', '프로필 여러 개 한꺼번에 열기', '크롬 창 미리보기', '여러 크롬 창에 같은 글 입력', '엣지 프로필 관리', '크롬 작업 시간', '작업한 지 얼마나 됐는지', '사용량 일시 중지 시간 적어 줘', '창에서 글자 찾아 클릭', '프로젝트 지침 일괄 변경', '작업자 지침 한꺼번에 바꾸기', '답글 모아 보기', '계속 자동으로 눌러 줘', '프로젝트 대화로 들어가기', '이 대화 어느 프로필이었지', '모든 프로필에서 대화 찾기', '크롬 프로필 다크 모드', '모든 프로필 어둡게', '크롬 프로필 만들어 줘', '177 프로필 추가', '새 프로필 안티그래비티 등록' 같은 요청에 쓴다.
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.1.0
  summary: Chrome·Edge 프로필을 그룹으로 묶어 클릭으로 열고, 열린 창을 미리보기로 보며 일괄 입력·변화 없음 감시·타이머 알림을 주는 Windows 앱. 로그인 상태는 그대로 유지된다.
---

# util-chrome-profiles — Chrome·Edge 프로필 매니저

Chrome·Edge 를 평소처럼 실행하고(로그인 유지) Windows API 로 창을 다루는 작은 데스크톱 앱이다.
창이 어느 프로필인지는 브라우저가 창마다 붙이는 작업표시줄 앱 ID 로 알아낸다
(Chrome 기본 `Chrome`, Profile 4 `Chrome.UserData.Profile4` / Edge 기본 `MSEdge`, Profile 1 `MSEdge.UserData.Profile1`).
Edge 프로필은 트리에 `Edge · 이름` 으로 보이고 Chrome 프로필과 똑같이 그룹·열기·닫기·입력이 된다. 그래서 매니저 밖에서 연 창,
매니저를 켜기 전부터 열려 있던 창도 프로필별로 잡힌다.

## 언제 쓰나
- Chrome 프로필이 많아 골라 열기·묶어 열기·창 찾기가 번거로울 때
- 여러 계정 창에 같은 글을 넣거나, 오래 걸리는 화면(대기열·업로드)을 지켜볼 때
- 쓰지 않음: 웹 페이지 자동 조작(→ `ego-browser`, `_shared/cdp_tab.py`), 학교 사이트 일괄 처리(각 업무 스킬)

## 준비
- Windows, Python 3.10+, `pip install -r requirements.txt` (PySide6-Essentials, pywin32, uiautomation)
- 설정 키(선택): 중앙 `.env` 의 `CHROME_USER_DATA_DIR`·`EDGE_USER_DATA_DIR` — 기본 `%LOCALAPPDATA%\Google\Chrome\User Data`, `%LOCALAPPDATA%\Microsoft\Edge\User Data`. 설치 안 된 브라우저는 건너뛴다.
- 설정은 계정 이메일 기준으로 OneDrive 에 저장돼 여러 PC 가 함께 쓴다. 저장 위치·계정 연결·PC 사이 충돌은 [references/settings.md](references/settings.md).

## 사용법
```powershell
# 실행 (콘솔 창 없이)
.\실행.bat
# 화면 없이 점검: 프로필 목록과 열린 창 ↔ 프로필 짝을 출력
python chrome_profiles.py --check
```

자주 쓰는 것: 더블클릭 = 프로필 열기(열려 있으면 앞으로), `Ctrl+F` = 모든 프로필에서 대화 찾기, `💬 보내기 ▾` = 여러 창에 글 넣기, `열기 ▾ → 소진된 것 모두 이어서` = 풀린 계정 한꺼번에 잇기, `🛠 도구 ▾ → 현황판 열기`. 단축키 전체는 [README.md](README.md).

- 풀리면 저절로 이어서: 설정에서 켜거나 끈다. 켜져 있으면 손을 뗐을 때 풀린 계정을 이어서 연다.
- 매니저 되살리기: 오류로 갑자기 꺼졌을 때만 5분 안팎에 다시 켠다. 직접 닫았거나 PC 를 껐다 켠 뒤에는 안 켠다. `🛠 도구 ▾ → ⚙ 설정 → 갑자기 꺼지면 다시 켜기 (이 PC)` 로 끈다. PC 마다 예약 작업을 한 번 등록해야 한다(명령은 `keep_alive.py` 맨 위).

**자세한 것은 아래에서 맞는 파일 하나만 연다**(통째로 다 읽지 않는다).

| 하려는 일 | 파일 |
|---|---|
| 프로필·그룹 열기, 탭 정리, 일괄 입력·닫기, 창 배치, 미리보기, 오른쪽 띠, 단축키, 글자 감시·타이머, 어두운 모드 | [references/windows.md](references/windows.md) |
| claude.ai 대화 찾기·이름 바꾸기, 지침 일괄 바꾸기, 답글 모아보기, 일시 중지·소진 뒤 이어서, 그룹 진행, 코드 블록 실행, 명령 창 결과를 대화에 | [references/claude-chats.md](references/claude-chats.md) |
| 작업·할 일 탭, 현황판(`dashboard.py`), 맡기기, 저장소 작업표, 작업 시간, 코덱스·안티그래비티 사용량 칸 | [references/work-board.md](references/work-board.md) |
| 설정 저장 위치·여러 PC, 자동화 모드, 새 판으로 다시 켜기, 창 수 제한, 절전, 상태 기록(`state_log.py`), 진단 로그·확인 판정(`confirm_check.py`) | [references/settings.md](references/settings.md) |
| 새 프로필 만들기·첫 설정(`new_profile.py`), Gemini 웹에 그림·PDF(`gemini_web.py`), ChatGPT 그림(`chatgpt_web.py`), 짝 명령 창(`shell_pair.py`), 대화에서 만든 파일 찾아 받기(`chat_files.py`) | [references/cli-tools.md](references/cli-tools.md) |
| 클로드 웹에 새 대화로 조용히 질문하고 답 저장 | `python claude_web.py ask --profile "Profile 1" --prompt-file 질문.md --out 답.md [--think max] [--project <프로젝트 주소나 ID>] [--timeout 3600] [--trial]` — 생각 설정은 그 창 그대로(`--think max` 를 적을 때만 '최대'), `--project` 면 그 프로젝트 안에 새 대화. `아직 끝나지 않음` 이면 저장한 글은 중간 글. `--trial` 은 넣고 지우기만 한 뒤 이 도구가 연 창을 닫음 |
| 코멧(퍼플렉시티)에 조용히 묻고 답·표·원문 주소 저장 | `python comet_web.py accounts --refresh` 로 목록 갱신 · `ask --prompt-file 질문.txt --out 답.md [--timeout 900] [--account <별명>]` (생략하면 오래 안 쓴 계정부터; 대상 프로필만 열고 끝나면 원래 계정으로 복귀) · `read --url <대화 주소> --out 답.md` 는 보낸 계정으로 다시 읽고, 기록이 없으면 현재 계정에서 확인. 사람이 쓰는 프로필은 건너뜀. 질문 파일은 UTF-8 로 저장. "화면을 읽을 수 없습니다"가 나오면 코멧 창을 모두 닫고 다시 |
| 총괄이 받아들인 웹 작업 끝내기 | `python dashboard.py work_done <그룹> <번호> [--only 1427,171] [--why 글] [--dry-run] [--undo] [--force]` — 사용량이 찬 계정도 먼저 기록. 작업반장 `foreman.py done` 도 같은 판정을 부른다([util-worker-foreman](../util-worker-foreman/SKILL.md)). |

## 주의
- 여러 창에 차례로 하는 일(일괄 입력·사이트 이동·지침 바꾸기)은 진행 창이 뜨고 '멈추기'로 언제든 멈출 수 있다. 오류는 `error.log`(데이터 폴더)에 남는다.
- 프로젝트 지침 바꾸기는 작업자 계정의 claude.ai 설정을 실제로 바꾼다. 처음엔 "미리보기만"으로, 그다음 한 창만 골라 저장해 본다. claude.ai 는 편집 창에서 취소해도 쓴 글이 그 페이지에 남아 있다가 다음 저장에 들어갈 수 있어, 미리보기·실패 때는 원래 글로 되돌린 뒤 취소한다.
- 일괄 입력은 창을 하나씩 앞으로 가져와 Ctrl+V 한다. 그동안 마우스·키보드를 쓰지 않는다.
  앞으로 못 가져온 창은 엉뚱한 곳에 붙지 않게 건너뛰고 상태 표시줄에 알린다. 클립보드는 끝나면 되돌린다.
- `{Enter}` 를 넣으면 여러 창에서 한꺼번에 보내기·제출이 될 수 있어, 보내기 전에 순서를 보여 주고 한 번 더 묻는다.
- 넣는 도중 다른 창이 앞으로 오면(마우스를 건드리는 등) 그 창은 그 자리에서 멈추고 상태 표시줄에 알린다.
- 미리보기가 멈추거나 대화 글이 비어 읽히면 [references/windows.md](references/windows.md) 맨 아래.

## 고칠 때
- **먼저 [KNOWHOW.md](KNOWHOW.md)** — 시작 전 주의(교사가 매니저를 켜 둔 채 씀), 문제 보고를 받으면 기록 보는 순서, 증상 → 먼저 볼 것 표, 맨 위 '선생님이 원하는 모습' 여섯 줄, UIA·두 PC·시험 요령이 모여 있다. 긴 주제(이어서·소진, 공유 설정, 매니저 화면, 새 프로필, 웹 AI)는 `references/knowhow-*.md`.
- 바뀐 기능은 위 `references/` 의 맞는 파일, 경위는 `ISSUES.md`, 다음에도 쓸 요령은 `KNOWHOW.md` 에 — 같은 커밋에서. 이 파일은 길게 늘리지 않는다.

## 문서
- [KNOWHOW.md](KNOWHOW.md) — 고치는 사람용 요령집(증상 → 먼저 볼 것, 기록 보는 순서, UIA·두 PC·시험 요령)
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일(크다 — 번호로 찾아 그 항목만)
