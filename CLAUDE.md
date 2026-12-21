# my-skills — Claude 작업 지침

여러 사람이 함께 쓰는 스킬 보관소다. 아래 두 문서가 기본 규칙이며 Claude Code도 그대로 따른다.

@README.md
@CONTRIBUTING.md

## Claude 작업 시 덧붙이는 규칙
- `CONTRIBUTING.md`의 도구별 역할 표(Antigravity·Cursor·Codex)는 참고용이다. Claude Code는 기획·구현·검토를 모두 맡을 수 있다.
- **(임시, 2026-11-20~) 교사 PC 의 Claude Code 는 `main`에 바로 커밋·푸시한다.** 브랜치·PR은 만들지 않는다. **Claude Code 웹 등 다른 곳에서 작업자로 일하는 Claude 는 해당하지 않는다** — `docs/WORKER_GUIDE.md` 대로 `task/…` 브랜치 + PR. 나중에 PR 방식으로 돌아갈 예정이다(`CONTRIBUTING.md` "커밋·푸시 방식" 참고).
  - 커밋 전 `git diff --staged`로 **학생·학부모 개인정보, 누구든 전화번호·집 주소, 비밀값**이 없는지 확인한다(공개 저장소). 교사·교직원·작업자 이름, 이메일 주소, 학교 업무 정보는 막지 않는다 — 원칙은 기능·효율·노하우 쌓기, 규칙은 법적·금전적 위험이나 실제 피해가 있는 것만(교사 결정 2026-11-25).
  - 내가 고친 파일만 골라 `git add <파일>` 한다. 다른 세션·도구가 고치는 중인 파일은 함께 올리지 않는다(`git add -A` 금지).
  - 푸시 전 `git pull --rebase`로 원격 변경을 먼저 받는다. 다른 세션의 미커밋 파일 때문에 막히면 `git fetch` 후 뒤처졌을 때만 `--autostash`를 붙인다.
- 스킬 하나를 고칠 때는 그 폴더의 `SKILL.md`, `KNOWHOW.md`(있으면 — 고치는 사람용 요령집, 간략한 규칙 + 이슈 번호), `ISSUES.md`부터 읽는다. 다른 스킬 폴더는 필요할 때만 연다. **고치기 전엔 `python tools/fix_context.py <스킬> <함수·화면 문구·log 문구…>` 로 '앞 고침 경험'(같은 곳을 고친 최근 커밋·그 이슈 상태·실제로 버텼나)을 보고, 맡길 땐 그 출력을 지시서에 붙인다. 앞 고침이 실패 중(⚠)이면 '왜 안 버텼나'부터. 그 스킬 일을 시작할 때 `--stale <스킬>` 로 확인 안 된 고침을 먼저 본다**(교사 결정 2026-12-22 "직전에 비슷한 것 고친것 관련 보면서 경험이 이어지는 구조"). 나이스처럼 여러 스킬이 함께 다루는 화면은 `docs/knowhow/<분야>.md`(노하우 정리본)를 먼저 읽고, 막히면 오류 문구로 거기서 찾는다.
- **이슈는 일기, 노하우는 매뉴얼**(교사 결정 2026-12-08): 배운 것이 생기면 같은 커밋에서 이슈에 경위를, 노하우 파일에 한두 줄 규칙을 적는다. 한 스킬 요령은 몇 줄이면 그 `SKILL.md` `## 고칠 때`, 15줄 넘으면 `KNOWHOW.md`(60줄 안), 여러 스킬 공용은 `docs/knowhow/`. 새 이슈마다 `→ 노하우: <곳>` 또는 `→ 노하우: 없음`(2026-12-09)(`CONTRIBUTING.md` "기록: 이슈 로그와 노하우").
- `CATALOG.md`는 직접 고치지 않는다. 메타데이터를 고친 뒤 `python tools/build_catalog.py`, 마무리 전 `python tools/build_catalog.py --check`.
- 비밀값은 중앙 `.env`, 결과물·개인정보는 `data_dir()`(교사가 요청한 본인 개인 Google Drive·시트 업로드는 허용) — 코드·문서·커밋 메시지에 비밀값·학생 정보·전화번호를 쓰지 않는다.
- **다른 AI 작업자 관리(오케스트레이션)**: 작업자 브랜치·PR 검토·합치기, `docs/TASKS.md` 상태 정리, 빈 작업자에게 줄 프롬프트 만들기는 `docs/ORCHESTRATION.md` 절차대로 한다(집·학교 PC 공통). 검토 에이전트는 저장소의 `.claude/agents/reviewer.md`. 작업자 규칙은 `docs/WORKER_GUIDE.md`. Claude Code 는 `my-skills` 폴더에서 연다. 작업자에게 일을 주거나 P 일을 직접 하기 전에는 `python tools/claim_task.py <번호> --check`(로컬 CLI 작업자는 `start_worker.ps1 -Task <번호>`). **수업 비서 묶음이 먼저** 일을 만들고 나눠 준다 — TASKS 일이 떨어지면 `claim_task.py --next` 가 열린 이슈가 있는 다른 스킬(S8, 최근 커밋·이슈 많은 순)을 준다(교사 결정 2026-11-28)(docs/TASKS.md 맨 위 ★, ORCHESTRATION 0-0 — 같은 로컬 IDE 안 여러 작업 창은 파일 범위를 나눠 병행 가능, Codex·Antigravity 등 별도 IDE 는 교대, `tools/sync_work.py`, ChatGPT 웹은 맡기지 않음). 교사가 "현황", "작업자들 어때"라고 하면 `python tools/work_status.py --fetch --md` 로 시작하는 `docs/ORCHESTRATION.md` 0-1 순서를 돈다.
- NEIS·에듀파인·메신저 발송·구매처럼 **실제로 바깥에 영향을 주는 실행**(제출, 발송, 결제, 삭제)은 사용자에게 먼저 묻는다. 시험은 `DRY_RUN` 류 설정이 있으면 그것부터 쓴다.
