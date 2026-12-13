---
name: util-bat-launcher
description: my-skills 저장소 곳곳의 .bat/.cmd 실행 파일을 한 창에 모아(분야 → 스킬 → 파일) 찾기·즐겨찾기·최근 실행과 함께 더블클릭으로 실행하는 Windows 앱. '스킬 실행기', 'bat 모아서 실행', '실행 파일 어디 있지', '바탕화면에서 스킬 실행', '아침에 켜는 것 한 번에' 같은 요청에 쓴다.
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.3.0
  summary: 저장소의 모든 bat·cmd 를 분야·스킬별로 모아 보여 주고 더블클릭으로 실행하는 실행기. 찾기, 즐겨찾기, 최근 실행, 실행 중인 것 보기·끄기, 아침 묶음 한꺼번에 켜기, 바탕화면 바로가기.
---

# util-bat-launcher — 스킬 실행기

스킬마다 흩어진 bat 파일을 찾아다니지 않도록, `skills/` 아래의 `.bat`·`.cmd` 를 실행할 때마다 새로 모아
한 창에 보여 준다. 실행은 탐색기에서 더블클릭한 것과 같다(그 bat 이 있는 폴더에서).

## 언제 쓰나
- 스킬 bat 을 자주 실행하는데 폴더를 매번 찾아가기 번거로울 때
- 쓰지 않음: bat 이 없는 스킬(Claude 에게 말로 시키는 스킬)은 목록에 나오지 않는다.

## 준비
- Windows, Python 3.10+, `pip install -r requirements.txt`(PySide6·pywin32·psutil — 실행.bat 이 없으면 알아서 설치)
- 즐겨찾기·최근 실행·아침 묶음은 `내 문서\my-skills-data\util-bat-launcher\config.json` 에 저장된다.

## 사용법
```powershell
.\실행.bat                      # 창 열기. 처음 한 번 '바탕화면 바로가기'를 눌러 두면 다음부터 바탕화면에서
python launcher.py --list       # 화면 없이 찾은 실행 파일과 설명만 출력
python launcher.py --running    # 화면 없이 지금 실행 중인 것만 출력
python launcher.py --morning-check  # 화면 없이 아침 묶음에서 켤 것·건너뛸 것만 출력
python launcher.py --make-shortcuts # 바탕화면 '스킬 실행기'·'아침 시작' 바로가기 만들기
```

| 하고 싶은 일 | 방법 |
|---|---|
| 실행 | 더블클릭 또는 Enter. 처음 실행하는 파일은 한 번 묻는다("내용 먼저 보기"로 메모장 확인 가능) |
| 찾기 | 위 칸에 낱말(여러 개면 모두 들어간 것만). 스킬 이름·파일 이름·설명·분야에서 찾는다 |
| 즐겨찾기 | 오른쪽 클릭 → 즐겨찾기 추가. 맨 위 '★ 즐겨찾기'에 모인다 |
| 최근 실행 | 실행한 것 8개가 '🕘 최근 실행'에 자동으로 모인다 |
| 실행 중인 것 보기·끄기 | 맨 위 '▶ 실행 중'(5초마다 새로): skills 아래 bat·파이썬·node 스크립트를 돌리는 프로세스(서버·매니저 등), bat 이 띄운 것은 그 아래에. 오른쪽 클릭 → 끄기(그 아래 프로세스까지, 먼저 묻는다) |
| 아침에 한 번에 켜기 | 바탕화면 **아침 시작**(또는 창 위 '🌅 아침 시작'). '🌅 아침 묶음'의 bat 을 차례로 켜고 실행기 창을 연다(이미 떠 있으면 그 창을 앞으로). **이미 켜진 것은 건너뜀** — 크롬 bat 은 `--remote-debugging-port` 포트가 열렸는지, 나머지는 그 bat 폴더에서 도는 프로세스가 있는지로 본다. 결과는 아래 상태 줄과 데이터 폴더 `morning_last.txt` |
| 아침 묶음 바꾸기 | 오른쪽 클릭 → 아침 묶음에 추가·빼기. 기본: 9222 크롬만(`admin-edufine/launch_chrome_only.bat`, 봇 서버 없이), 크롬 프로필 매니저, 수업 비서. 매니저가 켤 때 Claude 창을 몇 개 열지는 매니저 '열기 ▾ → 🐢 이 PC' 에서 PC 마다 정한다(util-chrome-profiles ISSUE-101) |
| 폴더 열기·내용 보기·경로 복사 | 오른쪽 클릭 |

- 설명 칸: 스킬 줄은 SKILL.md 의 summary, 파일 줄은 bat 안의 `title` → `rem`/`::` → `echo` 첫 설명.
  bat 맨 위에 `rem 한 줄 설명` 을 적어 두면 그대로 보인다.
- 빼는 폴더: `node_modules`, `.venv`, `venv`, `scratch`, `dist`, `build`, `__pycache__`, 점으로 시작하는 폴더, `_shared`.

## 주의
- 목록에는 프린터 설정 초기화, 크롬 강제 종료처럼 무언가를 바꾸는 bat 도 섞여 있다. 처음 쓰는 것은 오른쪽 클릭 → 내용 보기로 먼저 확인한다.

## 고칠 때
- 실행기 창이 이미 떠 있으면 `--morning` 은 묶음만 켜고 그 창을 앞으로 가져온다 — 창은 예전 코드 그대로이므로 코드를 고친 뒤엔 창을 껐다 켠다(→ ISSUE-004).
- 시험할 때 이 PC 의 `python` 은 다른 가상환경일 수 있다 — 실행기와 같은 `pythonw` 옆 `python.exe` 로(→ ISSUE-004).

## 문서
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
