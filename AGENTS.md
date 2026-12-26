# AGENTS.md — AI 작업자 공용 규칙 (Codex·Antigravity·bizcoder 등 AGENTS.md 를 읽는 도구용)

이 저장소에서 일하는 모든 AI 작업자는 **[WORKER_START.md](WORKER_START.md)** 를 먼저 읽고 따릅니다. 자세한 공통 규칙은 [docs/WORKER_GUIDE.md](docs/WORKER_GUIDE.md) 에 있습니다.
각 AI 의 지침 칸에 넣는 글은 [docs/WORKER_INSTRUCTIONS.md](docs/WORKER_INSTRUCTIONS.md). 할 일 목록은 **[docs/TASKS.md](docs/TASKS.md)**, 기본 규칙 원본은 [CONTRIBUTING.md](CONTRIBUTING.md)·[CLAUDE.md](CLAUDE.md) 입니다.

요점:
- **수업 비서가 먼저**(docs/TASKS.md 맨 위 ★). TASKS 에 고를 일이 없으면 `claim_task.py --next` 가 열린 이슈가 있는 다른 스킬 하나(S8)를 준다 — 잡은 스킬만 고치고, 그 밖에서 본 문제는 그 스킬 `ISSUES.md` 에 한 줄(교사 결정 2026-11-28).
- 원칙: 기능·효율·노하우 쌓기가 먼저, 규칙은 최소. 막는 것은 학생·학부모 개인정보(단, 교사가 요청한 본인 개인 Google Drive·시트 업로드는 허용, Git 저장소 커밋은 금지), 누구든 전화번호·집 주소(저장소·공개 공간), 키·비밀번호, 저작물(지도서 PDF), 교사 확인 없는 실제 발송·제출·결제뿐(비서 일은 아래 마지막 줄).
- 일을 잡기 전, 그리고 교사에게 묻고 "해"라는 답을 받은 뒤 **실행 직전에 다시** `python tools/claim_task.py <번호> <짧은-영어> --name <내 이름>` 으로 확인하며 잡는다(❌ 면 하지 않고 교사에게 알림). 교사 PC 의 **같은 로컬 IDE 안 여러 작업 창은 담당 디렉터리·파일이 겹치지 않으면** 원래 `my-skills` 폴더에서 병행할 수 있다. 작업 범위를 먼저 나누고, 공용 문서·일지처럼 같은 파일은 한 작업 창만 고친다. 같은 체크아웃·브랜치를 공유하므로 다른 창이 편집 중일 때 브랜치 전환이나 `sync_work.py start` / `end` 를 하지 않는다. 다른 폴더의 미커밋 변경은 덮어쓰거나 함께 스테이징하지 않으면 작업을 막지 않는다. 커밋은 각자 바꾼 파일만 지정하고, `sync_work.py save` 는 다른 창이 커밋되지 않은 변경을 남기지 않았을 때 한다. 서로 다른 IDE 프로그램(Codex·Antigravity 등)은 계속 교대로 사용한다. 까만 창 CLI 작업자는 `tools/start_worker.ps1` 이 만든 `my-skills-<이름>` 폴더에서만 일한다. 푸시가 안 되는 곳(인터넷이 막힌 웹 Codex 등)이면 교사가 준 '이번 일'만 한다(교사 PC 가 미리 잡아 둠).
- `main` 에 바로 올리지 않고 브랜치 + PR(예외: 교사와 직접 스킬 하위 폴더 하나를 고칠 때 — `CONTRIBUTING.md` "커밋·푸시 방식"). `git add -A` 금지. 커밋 전 `python tools/build_catalog.py --check`.
- 스킬 하나를 고칠 때는 그 폴더의 `SKILL.md` → `KNOWHOW.md`(있으면) 부터. `ISSUES.md` 는 통째로 읽지 말고 노하우가 가리키는 번호와 열린 항목만. 나이스처럼 여러 스킬이 함께 다루는 화면은 `docs/knowhow/<분야>.md` 도. 배운 것은 이슈(경위)와 노하우(규칙 한두 줄)에 같은 커밋으로(`CONTRIBUTING.md` "기록: 이슈 로그와 노하우"). 문서는 쉬운 한국어.
- **작업반장(중간 관리자)을 맡으면**: claude.ai 작업자들의 답을 `skills/util-worker-foreman/SKILL.md`(원칙·역할)와 `references/round.md` '중간 관리자의 순서'대로 읽고, 작업자가 부탁한 PC 명령(읽기만 하는 것)을 돌리고, 작전판 안에서 스스로 판단한 답은 직접 승인·보낸다. 까닭이 '선생님 판단'인 칸만 선생님 몫(교사 결정 2026-12-10). 선생님이 그룹을 말하면 `--group <그룹>` 으로 그 그룹만. Antigravity 워크플로우 `.agents/workflows/worker-foreman.md`.
- **실제 실행**(NEIS·에듀파인 신청·상신·제출, 문자·메신저 발송, 구매·결제, 삭제): 작업자로 맡은 일(TASKS·브랜치·코드 고치기)에서는 하지 않는다(시험은 DRY_RUN·가짜). **교사 PC 에서 교사가 대화로 직접 시킨 비서 일**(예: "오늘 조퇴 상신해줘", "이 공문 처리해줘")은 **한다** — 그 스킬 `SKILL.md` 대로 끝까지 진행하고, 빠진 정보(시간·사유 등)는 묻고, 화면을 다 채운 뒤 되돌릴 수 없는 마지막 단추(승인요청·상신·발송·결제) **바로 전에만** 내용을 보여 주고 "누를까요?" 한 번 확인받아 누른다. 비서 일은 저장소를 고치지 않으므로 브랜치·`claim_task.py`·`sync_work.py` 가 필요 없다(교사 결정 2026-11-27).
