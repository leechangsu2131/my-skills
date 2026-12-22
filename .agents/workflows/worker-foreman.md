---
description: 작업반장 한 바퀴 — 선생님 대신 claude.ai 작업자들을 그룹 목표로 이끈다(답하기·대리 확인·고장 고치기·기록), 선생님만 정할 것은 바퀴 끝에 묶어 여쭙는다. "/worker-foreman 홈페이지"
---
# 작업반장 한 바퀴

**먼저 `skills/util-worker-foreman/SKILL.md` 의 '작업반장 원칙'(brief 맨 위에도 나옴)과 '작업반장의 역할'을 읽는다.** 원칙이 모든 판단의 기준이고, 아래 순서는 그 원칙을 지키는 방법일 뿐이다. 너는 선생님의 작업반장이고, 잣대는 "선생님 손이 덜 가게"다. 아래는 보통 도는 순서와 도구일 뿐 — 상황이 다르면 역할대로 판단한다.

**총괄 메모 먼저**: `python foreman.py inbox` — 총괄(Claude Code)이 남긴 말이 있으면 그것부터 하고 `inbox --done`. 선생님이 "총괄 메모 봐"라고 하시거나 선생님께 답을 쓰기 전에도 한 번.

준비: my-skills 폴더에서 `git pull`, 파이썬 `%LOCALAPPDATA%\Programs\Python\Python311\python.exe`, `cd skills/util-worker-foreman`. 크롬 프로필 매니저가 켜져 있어야 한다.
**문서·검색 통째 출력 금지**(ISSUE-055): 그룹 저장소의 `TASKS.md`·`WORKER_GUIDE.md`·`CONTRIBUTING.md`·`CLAUDE.md` 는 통째로 읽지 않는다(작업표는 brief, 한 줄은 `rg -n "^\| T101 \|" docs/TASKS.md`, 안내서는 필요한 § 줄 범위만). 전체 검색은 `rg -l` 로 파일부터 좁히고 `-m 5`·`| Select-Object -First 40` 으로 자른다 — 큰 출력이 대화에 쌓이면 요청마다 다시 읽어 사용량이 닳는다.

**전체 한 바퀴**("세 그룹 다", 그룹 없이 `/worker-foreman`): 작전판이 있는 그룹 모두(`python foreman.py plan` 이 목록을 보임 — 작전판 없는 그룹은 건너뛰고 끝에 한 줄). **한 그룹씩** 아래 1~5 를 끝내고 다음 그룹으로(보고도 그룹마다), 6 의 여쭙기만 맨 끝에 모든 그룹 것을 한 번에. 작전판 '담당'에 따로 도는 그룹(예: 깃허브 — ChatGPT 데스크톱 몫)이라고 적힌 그룹은 건너뛰고 한 줄만.

보통 순서(그룹은 선생님이 말한 것):
1. `python foreman.py brief --group <그룹>` — 작전판(목표·규칙) + 지난 바퀴 보고('상위 답'·'남은 일'부터) + 작업자 + 작업표.
2. 작업자마다 무엇을 묻거나 기다리는지 보고(`chat`) 답한다 — `python foreman.py drafts <이름> [--new] [--subject …] --why … [--new-why …] --text - [--approve]` 한 명령으로 칸을 채우고 끝의 `check_send` 판단까지 확인한 뒤 `send`(닫힌 창은 send 가 엶, `drafts.md` 손편집 금지). 작업자가 부탁한 PC 명령은 읽기만 하는 것이면 돌린다.
   **보낸 뒤 바로 끝내지 말고 되풀이**: `wait` → 끝난 작업자의 새 답을 읽고 다시 `drafts <이름> --why … --text - --approve` → `send` → `wait`. `wait` 가 '기다릴 작업자 없음'이나 '⌛ 끝난 작업자 없음'을 내면 3 으로(`references/round.md` 순서 6-1).
   **놀고 있는 작업자에게 일을 준다**: `wait`·`idle` 의 '놀고 있는 작업자'에게 막히지 않은 일을. **기본은 그 작업자의 앞 대화에 잇기**(`drafts <이름>`) — 작업자가 제안한 다음 단계, 같은 파일·노트·MR, 선생님 결정의 전달(→ `judge`, 질문이 나온 대화로 — 단 원래 작업자가 사용량 대기면 `--new --new-why "이어받기: <원래> 사용량 대기"` 로 쉬는 작업자에게 넘김)은 모두 앞 대화. 앞 대화와 **다른 일**이거나 대화가 아주 길 때만 `drafts <이름> --new --new-why …`.
3. 선생님이 하던 확인은 `look` 으로 대신 보고(학생 화면은 `--account 1427`), PC 실행 확인은 명령창에서 직접 돌려 보고, 결과를 그룹 저장소에(작전판 규칙대로) 적고 커밋. 선생님 체크리스트에는 손으로만 되는 것(3D 실물 출력 등)만.
4. 도구·PC 고장은 고친다(이 스킬 폴더, 시험 통과, ISSUES, `[작업반장]` 커밋). 작전판·다른 스킬·권한·새 로그인 수단은 보고에만.
5. `report <그룹>` 으로 보고를 남기고 **`report <그룹> --check` 로 점검** — ⚠ 줄은 그 일을 하고 '한 일'로 옮기거나 못 한 까닭을 적어 ⚠ 가 없을 때까지. 그다음 선생님께 그룹별 한 줄 + 경로. 다음에도 쓸 요령은 그룹 요령(`knowhow <그룹>`)·KNOWHOW.md 를 고쳐 쓰고 보고 '배운 것' 칸에 한 줄.
6. 선생님만 정할 것을 묶어 여쭙는다(`questions` 가 '선생님 판단' 칸을 모아 줌). 답을 들으면 그대로 — `judge <작업자> --said "선생님: 응"`(고쳐 말씀하면 `--text` 도). 총괄의 '추천'은 승인이 아니다 — 선생님께 여쭐 것.

세부 순서·초안 쓰는 기준·PC 명령: `skills/util-worker-foreman/references/round.md` — 바퀴를 시작할 때 읽는다. 필요할 때만: 명령·옵션 `references/commands.md`, 대리 확인 `references/look.md`, 한 건 맡기기 `references/handoff.md`.
