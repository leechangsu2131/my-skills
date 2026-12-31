# my-skills — Claude 작업 지침

학교 행정·학생 기록·수업 준비·개인 생활을 돕는 스킬 보관소. 스킬 하나 = `skills/<스킬>/` 폴더 하나, 목록은 [CATALOG.md](CATALOG.md). Claude Code 는 `my-skills` 폴더에서 연다.

기본 규칙(기록 방법·비밀값·커밋)은 아래 문서이고 그대로 따른다. 새 스킬을 만들거나 폴더 형식이 궁금할 때만 [README.md](README.md)를 연다.

@CONTRIBUTING.md

## 스킬을 고칠 때
1. 읽는 순서는 `CONTRIBUTING.md` "일을 시작할 때 읽는 순서". 다른 스킬 폴더는 필요할 때만 연다.
2. 고치기 전에 `python tools/fix_context.py <스킬> <함수·화면 문구·log 문구…>` 로 같은 곳을 앞서 고친 경험(최근 커밋·이슈 상태·실제로 버텼나)을 본다. ⚠(앞 고침이 실패 중)이면 '왜 안 버텼나'부터, 같은 '종류'가 세 번째가 넘으면 그 자리만 말고 뿌리를 고친다. 그 스킬 일을 시작할 때 `--stale <스킬>` 로 확인 안 된 고침을 먼저 본다. 맡길 땐 이 출력을 지시서에 붙인다 — 경험이 이어지게(교사 결정 2026-12-22).

## 커밋
- 교사 PC 의 Claude Code 는 `main` 에 바로 커밋·푸시한다. 웹 등 다른 곳에서 작업자로 일하는 Claude 는 `docs/WORKER_GUIDE.md` 대로 `task/…` 브랜치 + PR. 순서는 `CONTRIBUTING.md` "커밋·푸시 방식".

## 바깥에 영향을 주는 실행
- 제출·상신·발송·결제·삭제는 되돌릴 수 없으므로 마지막 단추 바로 전에 사용자에게 묻는다(나이스·에듀파인·메신저·구매). 시험은 `DRY_RUN` 류 설정이 있으면 그것부터.
- 공문을 처리했으면 방법(이름·번호 없이)은 그 스킬 문서에, 우리 학교에서 한 일은 업무 폴더 `_업무기록\<연도> <업무> 처리기록.md` 에 적는다([절차](skills/admin-edufine/references/gongmun-handling-workflow.md)).

## 다른 AI 작업자 관리(오케스트레이션)
- 총괄이 할 일·맡길 일과 맡길 곳은 [docs/CHIEF.md](docs/CHIEF.md)가 원본이다(어느 폴더에서 열려도 읽히게 PC 마다 `~/.claude/CLAUDE.md` 가 불러옴, 교사 결정 2026-12-29).
- 총괄은 지시서에 목표·확인한 사실·볼 곳·합격 기준을 쓴다. 맡은 쪽이 고친 것·시험·배움을 제자리에 기록하고, 읽기만 맡은 쪽은 결과 폴더의 `6-배운것.md`에 저장소로 옮길 자리까지 적는다. 총괄은 코드·시험·기록을 점검하고, 틀린 기록은 다시 맡기며 짧으면 직접 고친다.
- 3D 모형·보고서·한글 문서처럼 잘하는 창이 정해진 일은 [docs/knowhow/specialists.md](docs/knowhow/specialists.md) 표를 먼저 보고 그 창에 맡기거나 이어 간다.
- 교사가 "현황", "작업자들 어때"라고 하면 `python tools/work_status.py --fetch --md` 로 시작하는 `docs/ORCHESTRATION.md` 0-1 순서를 돈다.
- 작업자 브랜치·PR 검토·합치기, `docs/TASKS.md` 상태 정리, 빈 작업자에게 줄 프롬프트는 `docs/ORCHESTRATION.md` 절차대로. 작업자 규칙은 `docs/WORKER_GUIDE.md`, 검토 에이전트는 `.claude/agents/reviewer.md`.
- 작업자에게 일을 주거나 P 일을 직접 하기 전에 `python tools/claim_task.py <번호> --check`(로컬 CLI 작업자는 `start_worker.ps1 -Task <번호>`). **수업 비서 묶음이 먼저**이고, TASKS 일이 떨어지면 `claim_task.py --next` 가 열린 이슈가 있는 다른 스킬(S8)을 준다. ChatGPT 웹에는 맡기지 않는다.
