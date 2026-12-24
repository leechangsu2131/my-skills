# 에이전트 작업 규칙 (CONTRIBUTING)

> 이 저장소를 고치는 모든 AI·사람이 따르는 기본 규칙입니다. 작업자(브랜치·PR)는 [docs/WORKER_GUIDE.md](docs/WORKER_GUIDE.md)도 봅니다.

---

## 디렉터리 구조

```
.agents/workflows/   → Antigravity 워크플로우 정의 (.md)
skills/_shared/      → 공통 로더 (skill_env.py / skill_env.js) — 비밀값·데이터 경로
skills/[name]/       → 스킬 하나 = 독립 폴더 (SKILL.md + ISSUES.md + 코드)
tools/               → build_catalog.py (CATALOG.md 생성·점검)
docs/                → 기획 문서, 플랜, 회고, templates/, knowhow/(여러 스킬 공용 노하우)
CATALOG.md           → 자동 생성 목록 (직접 수정 금지)
```

## 필수 규칙

- 새 스킬 추가 시 `skills/[name]/SKILL.md`와 `ISSUES.md` 필수 (양식: `docs/templates/`). 나이스처럼 노하우 정리본이 있는 화면을 다루면 만들기 전에 그것부터 읽는다(아래 "기록: 이슈 로그와 노하우")
- 스킬 정보를 바꾸면 해당 `SKILL.md`의 `metadata`를 고치고 `python tools/build_catalog.py` 실행
- 문제를 해결하거나 막히면 그 스킬의 `ISSUES.md`에 기록 (증상·원인·해결·관련 파일)
- 기록 파일은 `ISSUES.md`·`KNOWHOW.md` 로 통일한다(`troubleshooting.md`, `NEXT_STEPS.md` 등 새로 만들지 않음). 폴더 형식은 [README.md](README.md) "스킬 폴더 표준 형식"
- `SKILL.md` 는 쓸 때마다 통째로 읽히므로 자주 쓰는 것만 두고, 기능별 긴 설명은 `references/<주제>.md` 로 빼서 링크한다(본보기 `skills/util-chrome-profiles/SKILL.md`)

## 기록: 이슈 로그와 노하우

이슈 로그만 쌓으면 정작 필요할 때 찾지 못한다(같은 노하우가 여러 이슈·여러 스킬에 흩어지고, 해결된 항목은 아래로 가라앉는다). 또 `SKILL.md` 는 **쓰는 법**(실행 설명)이라, 고치는 사람의 요령을 거기 섞으면 둘 다 읽기 어렵다. 그래서 세 가지로 나눈다(교사 결정 2026-12-08, 스킬별 `KNOWHOW.md` 는 2026-12-09).

| | 쓰는 법 `SKILL.md` | 이슈 로그 `ISSUES.md` | 노하우 |
|---|---|---|---|
| 무엇 | 무엇을·언제·어떻게 쓰나 | 그날 무엇이 왜 안 됐고 어떻게 했나(경위, 일기) | 고칠 때·막혔을 때 무엇을 하나 — **간략한 규칙 + 자세히 볼 이슈 번호**(색인) |
| 누가 읽나 | 쓰는 사람·실행하는 AI(쓸 때마다 통째로 읽힘) | 그 문제를 더 자세히 알아야 할 때 | **고치는 사람이 일을 시작할 때** |
| 어디 | 그 스킬 | 그 스킬 | 아래 '노하우를 어디에' |
| 쓰는 법 | 기능이 바뀌면 고친다 | 덧붙인다 | 고쳐 쓴다 — 같은 내용은 한 줄로 합치고, 틀린 것은 지운다 |

**노하우를 어디에**
- 한 스킬, 몇 줄뿐 → 그 스킬 `SKILL.md` 맨 아래 `## 고칠 때` 절.
- 그 절이 **15줄쯤 넘으면** → 그 스킬 `KNOWHOW.md` 로 빼고 SKILL.md 에는 링크 한 줄. `SKILL.md` 는 쓸 때마다 통째로 읽히므로 고칠 때 요령이 길게 끼면 사용량만 들고 쓰는 법이 흐려진다. `KNOWHOW.md` 도 **60줄 안**(넘으면 `--check` 경고). 양식 `docs/templates/KNOWHOW.md`, 본보기 `skills/util-chrome-profiles/KNOWHOW.md`.
- **여러 스킬이 같이 쓰는 화면·도구**(나이스 등) → `docs/knowhow/<분야>.md`.
- 예전 `ISSUES.md` 맨 위 '🧭 작업 노하우' 절은 그 스킬을 고칠 때 위 자리로 옮긴다.

**쓰는 법**
- 노하우 한 줄 = **규칙 + (→ ISSUE-N)**. 왜·경위는 이슈에 이미 있으니 옮겨 적지 않는다. 화면·터미널의 **오류 문구는 그대로** 적는다 — 그 문구로 검색해 찾게. 맨 앞에 '증상 → 먼저 볼 것' 표가 있으면 가장 쓸모 있다.
- **새 이슈 항목마다 `→ 노하우: <옮긴 곳 §N>` 또는 `→ 노하우: 없음` 줄을 쓴다** — 옮길 게 있나 한 번은 판단하게(교사 결정 2026-12-09). 2026-12-10 이후 이슈에 이 줄이 없으면 `python tools/build_catalog.py --check` 가 경고한다. 노하우는 같은 커밋에서.
- **새 이슈 번호는 다른 대화가 커밋하지 않은 것까지 보고 정한다** — 원래 `my-skills` 폴더의 `ISSUES.md` 와 `git worktree list` 의 폴더들(교사 승인 2026-12-25).
- **비슷한 요구가 되풀이되면 뿌리를 고친다**: 이슈에 `- **종류**: <이름>` 줄을 달면 `python tools/fix_context.py <스킬> --kind <이름>` 이 몇 번째인지 알려 준다(`--kinds` 는 목록). 세 번째부터는 그 자리만 또 고치지 말고, 앞 고침들이 왜 이번 것을 못 막았는지 적고 구조를 바꾼다(교사 승인 2026-12-25).
- **일을 시작할 때 읽는 순서**: 그 스킬 `SKILL.md`(`## 고칠 때` 절) → `KNOWHOW.md`(있으면) → 해당 분야 `docs/knowhow/`(SKILL.md 맨 위에 적혀 있음) → `ISSUES.md` 는 **통째로 읽지 말고**(수백 KB 인 것도 있음) 노하우·`fix_context.py` 가 가리키는 번호와, 이번 일에 해당하는 열린 항목(🔵·📌)만 찾아 읽는다.
- **공용 코드는 만들지 않는다**(교사 결정 2026-12-08): 여러 스킬이 함께 부르는 나이스 도우미 같은 코드는 한 곳을 고치면 쓰는 스킬이 모두 함께 깨질 수 있다. 각 스킬이 스스로 만들되, 노하우 정리본의 **'참고 구현'**(이미 실제로 돌아간 파일·함수)을 읽고 필요한 만큼 가져와 고쳐 쓴다.
- **새 스킬을 만들 때**: [docs/knowhow/README.md](docs/knowhow/README.md) 표에서 다룰 화면·도구(나이스 등)의 정리본이 있는지 보고, 있으면 **만들기 전에** §0·참고 구현·화면 카드를 읽는다. 새 SKILL.md 맨 위에 그 정리본 안내 한 줄을 넣는다. 빠뜨리면 `python tools/build_catalog.py --check` 가 경고한다.
- 목록과 모양: [docs/knowhow/README.md](docs/knowhow/README.md)

## 비밀값·개인정보 규칙 (코드 작성 시 반드시)

- 비밀값·설정은 중앙 `OneDrive\96. 인증\.env` 한 곳에만 둔다. 스킬 폴더에 `.env`를 만들지 않는다.
- **로그인 계정은 `.env` 맨 위 '계정 모음'에 한 번만**(`NAVER_2_ID`·`NAVER_2_PW`, 교사 결정 2026-12-24). 쓰는 쪽은 번호(`<스킬>__NAVER=1,2,3`)나 `옛이름=${NAVER_2_PW}` 로 가리킨다. 비밀번호가 같아도 사이트가 다른 계정이면 묶지 않는다. `${…}` 는 위쪽 줄만 가리킬 수 있다. `.env` 를 고칠 때는 직전에 다시 읽고 그 줄만 — 옛 내용으로 덮여 돌아간 적이 있다(→ `docs/knowhow/env-file.md`).
- 코드는 공통 로더로 읽는다. 키·비밀번호·전화번호를 코드나 문서에 직접 쓰지 않는다.
  ```python
  import sys, pathlib; sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
  from skill_env import load_env, data_dir
  load_env()                          # 중앙 .env → os.environ
  out = data_dir() / "result"         # 내 문서\my-skills-data\<스킬>\result
  ```
  Node: `require('../_shared/skill_env.js').loadEnv('<스킬>')`
- 한 스킬 전용 설정은 `스킬폴더명대문자__KEY` 로 적는다 (DRY_RUN, PORT 같은 흔한 이름이 다른 스킬로 새지 않게).
- 학생·학부모 이름·연락처·평어, 화면 덤프, 로그인 세션, 실행 결과물은 `data_dir()` 아래에만 저장한다(교사가 요청한 본인 개인 Google Drive·시트 업로드는 허용). 저장소에 커밋하지 않는다.
- `C:\Users\<이름>\...` 같은 절대 경로를 하드코딩하지 않는다 (`%OneDrive%`, `%USERPROFILE%`, `data_dir()` 사용).

## 커밋·푸시 방식

**현재 (임시, 2026-11-20~): 교사 PC 의 Claude Code 만 `main`에 바로 커밋·푸시**
- 교사 PC 의 Claude Code(오케스트레이터)는 브랜치·PR 없이 `main`에 바로 올린다.
- **다른 AI 작업자(웹 Claude, Gemini CLI, bizcoder, Codex 등)는 이 예외가 없다.** 반드시 `task/…` 브랜치 + PR 로 올린다([docs/WORKER_GUIDE.md](docs/WORKER_GUIDE.md)).
  - 예외(교사 결정 2026-12-03): 교사 PC 의 로컬 IDE(Codex 등)가 **교사와 직접 스킬 하위 폴더 하나를 고칠 때**는 원래 `my-skills` 폴더 main 에서 그 폴더만 `git add` → `git pull --rebase` → 푸시.
  - **원래 `my-skills` 폴더는 늘 main 으로 둔다.** 브랜치는 폴더 전체에 걸려서, 원래 폴더 브랜치를 바꾸면 같은 폴더의 다른 세션이 모르고 그 브랜치에 커밋한다. 브랜치·PR 이 필요한 일은 따로 폴더(`git worktree add`, `start_worker.ps1 -Separate`)에서 한다. 자세히: [docs/WORKER_INSTRUCTIONS.md](docs/WORKER_INSTRUCTIONS.md) '원래 my-skills 폴더는 늘 main'.
- 대신 커밋 전에 반드시
  1. `git diff --staged`로 학생·학부모 개인정보, 전화번호·집 주소, 비밀값이 없는지 확인한다. 저장소는 공개다(교사·교직원 이름, 이메일 주소, 학교 업무 정보는 막지 않음 — 2026-11-25 교사 결정).
  2. 내가 고친 파일만 `git add <파일>`로 고른다. 다른 도구·세션이 작업 중인 파일은 섞지 않는다(`git add -A` 금지).
  3. `python tools/build_catalog.py --check` 통과를 확인한다.
  4. 푸시 전 원격 변경을 받는다: `git pull --rebase` (다른 세션이 커밋 안 한 파일이 있어 막히면 `git fetch` 후 뒤처졌을 때만 `git pull --rebase --autostash`).

**나중에 (여럿이 쓰거나 작업이 커지면): PR 방식으로 복귀**
- `main` 직접 push 금지 → `feature/`·`fix/`·`refactor/`·`docs/` 브랜치에서 작업하고 PR로 머지, 머지 전 사람이 리뷰.
- 복귀할 때는 이 절과 `CLAUDE.md` '커밋' 절을 함께 고친다.

## 커밋 메시지 형식

```
feat: [스킬명] 새 기능 설명
fix: [스킬명] 버그 수정 설명
docs: 문서 업데이트 설명
refactor: 코드 정리 설명
```
