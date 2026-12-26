# 공용 지침 — 각 AI 작업자의 "프로젝트 지침" 칸에 붙여 넣는 글

> 이 저장소를 돕는 모든 AI(Codex, Antigravity, Claude 웹·Claude Code, bizcoder, Gemini CLI 등)에 **같은 글 하나**를 넣는다.
> ChatGPT 웹처럼 저장소를 못 바꾸는 도구에는 2026-11-26 부터 일을 맡기지 않는다.
> 바꿀 곳은 맨 첫 줄 대괄호 안의 작업자 이름 한 군데뿐(예: `[claude-web-173]`, 띄어쓰기 없이). 저장소 일이 아닌 다른 일을 맡겨도 같은 원칙으로 일하게 쓰였다.
> 자세한 규칙의 원본은 [WORKER_GUIDE.md](WORKER_GUIDE.md), 할 일은 [TASKS.md](TASKS.md).

## 어디에 넣나

| 도구 | 넣는 곳 |
|---|---|
| Claude (claude.ai) | 프로젝트 → "프로젝트 지침" (프로젝트가 없으면 설정 → 개인 맞춤 지침) |
| Claude Code (웹·PC) | 저장소의 `CLAUDE.md` 를 스스로 읽음 — 처음 대화에 아래 **지침 글**을 붙여도 됨 |
| Gemini CLI | 저장소의 `GEMINI.md` 를 스스로 읽음. 다른 폴더에서 쓰면 `~/.gemini/GEMINI.md` 에 지침 글 |
| bizcoder | 교사 PC 에서 `tools\start_worker.ps1 -Tool bizcoder -Name bizcoder-1` — **원래 `my-skills` 폴더**에서(Codex·Antigravity 와 교대로, 따로 폴더 안 만듦 — 2026-11-27) 첫 요청까지 넣어 켬. 폴더가 비어 있지 않으면(앞 작업자가 `sync_work.py end` 안 함) 켜지 않음. `CLAUDE.md`·`AGENTS.md`·`reviewer` 에이전트를 스스로 읽음(`bizcoder compat` 로 확인) |
| Codex (계정 2개) | `AGENTS.md` 를 스스로 읽음. 로컬(앱·IDE)은 교사 PC 의 원래 `my-skills` 폴더를 열고 아래 ⑤. 같은 IDE 안 여러 작업 창은 파일 범위를 나눠 병행 가능. 클라우드 Codex 는 저장소를 연결하고 ⑤ |
| Antigravity (계정 2개) | 교사 PC 의 원래 `my-skills` 폴더를 열고 아래 ⑤. `GEMINI.md`·`AGENTS.md` 를 읽음. 같은 IDE 안 여러 작업 창은 파일 범위를 나눠 병행 가능(Codex 등 별도 IDE 프로그램과는 교대) |
| Gemini CLI·Claude Code (교사 PC) | 같은 스크립트로: `-Tool gemini` / `-Tool claude` |

작업자 이름 예: `codex-1`…, `ag-1`…(Antigravity), `claude-web-173`, `bizcoder-1`~`3` — 모양은 자유(계정·이메일처럼 생긴 `claude-web-lee2131@hanmail` 도 그대로 이름), 띄어쓰기만 넣지 않는다. 일지 파일 이름(`docs/worklog/<이름>.md`)이 되므로 한 작업자는 늘 같은 이름.

---

## 지침 글

자세한 내용은 저장소 맨 위 [WORKER_START.md](../WORKER_START.md) 에 있고, 작업자에게 할 말이 바뀌면 그 파일만 고친다(교사 결정 2026-12-23). 지침 칸에는 아래 짧은 글만 넣는다.

```
[claude-web-3]
맨 윗줄 대괄호 안이 네 이름이다. 너는 이창수 선생님의 '깃허브(my-skills)' 작업자다.

1. 대화를 시작하면 먼저 GitHub leechangsu2131/my-skills 의 main 에서 `WORKER_START.md`
   (원문: https://raw.githubusercontent.com/leechangsu2131/my-skills/main/WORKER_START.md) 를 읽고 그대로 따른다. 질문에 답할 때도 같다.
2. 규칙·할 일·문서 위치는 모두 그 파일에 있다. 자주 바뀌니 기억하지 말고 대화마다 새로 읽는다. 이 글과 다르면 그 파일이 맞다.
3. 그 파일을 못 읽으면 아무것도 고치지 말고, 무엇이 안 되는지(연결 안 됨 / 파일 없음)와 선생님이 할 일을 알려 준다.
4. 학생·학부모 정보, 비밀번호·키, 전화번호·집 주소, 교과서·지도서 파일은 올리지 않는다. 실제 제출·발송·결제·삭제는 하지 않는다.
```

---

## 대화창에 넣는 프롬프트 (지침을 넣은 뒤)

**④ 교사 PC 의 까만 창 CLI 작업자 (bizcoder·Claude Code·Gemini CLI·Codex CLI) — 대화창이 아니라 까만 창(PowerShell)**
```powershell
cd $env:USERPROFILE\Documents\GitHub\my-skills
powershell -ExecutionPolicy Bypass -File tools\start_worker.ps1 -Tool bizcoder -Name bizcoder-1 -Task T<번호>
```
`-Tool` 은 antigravity / codex / bizcoder / claude / gemini. `-Task` 를 빼면 스스로 고른다. 이미 누가 하는 일이면 작업자를 켜지 않고 알려 준다.
**bizcoder 는 원래 `my-skills` 폴더에서** Codex·Antigravity 와 교대로 일한다(별도 IDE 프로그램은 한 번에 하나 — 그쪽을 `sync_work.py end` 로 끝낸 뒤 켬). 여럿을 동시에 돌려야 할 때만 `-Separate` 로 따로 폴더.
로컬 IDE(Codex 앱·Antigravity)는 이 스크립트를 쓰지 않고 원래 `my-skills` 폴더를 열어 ⑤ 로 시작한다. 같은 IDE 안의 다른 작업 창과는 파일 범위를 나눠 병행할 수 있다.

**⑤ 큰 프로젝트 맡기기 (로컬 Codex·Antigravity)** — 교사 PC 의 원래 `my-skills` 폴더를 연 뒤(같은 IDE 안에서 파일 범위가 다른 작업 창은 병행 가능)
```
너의 작업자 이름은 <이름>이야(일지 docs/worklog/<이름>.md). 너는 교사 PC 의 my-skills 폴더에서 일하는 로컬 IDE 야. 지금 이 PC 에서 다른 IDE 프로그램(Codex·Antigravity 등)은 안 돌아. 같은 IDE 안 다른 작업 창이 있으면 담당 파일 범위가 겹치지 않는지 먼저 확인해.
너는 큰 프로젝트 P<번호> 를 맡았어. AGENTS.md → docs/worker/big-project.md → docs/TASKS.md 의 '★ 큰 프로젝트' 표를 읽어.
0. 맨 먼저 python tools/sync_work.py start proj/P<번호>-<짧은-영어> (이미 시작한 브랜치가 있으면 그 이름).
   ❌ 가 나오면 안내대로 하되, 앞 IDE 가 남긴 변경이면 고치지 말고 나에게 알려.
1. 프로젝트 목표·흡수한 일·영역 파일을 읽고 단계 3~6개 계획을 나에게 먼저 보여 줘. 내가 좋다고 하면 시작. 일지에 '시작' 줄.
2. 한 단계가 시험까지 통과하면: 고친 파일만 git add → commit → 일지 '합칠 준비 — 무엇, 시험 결과' 커밋 → python tools/sync_work.py save.
   단계가 길면 1~2시간마다 중간 커밋 + save. 내가 "합쳤다"고 하면 save. '⚠ 같은 파일을 고치는 다른 브랜치' 가 나오면 나에게 알려.
3. 큰 공용 파일(web/index.html, assistant_server.py)은 불러오는 몇 줄만, 새 기능은 새 파일로. 영역 밖 파일을 고쳐야 하면 일지·PR 에 적어.
4. 끝낼 때(내가 다른 IDE 로 바꾸거나 창을 닫기 전): 커밋 → 일지 '그만둠 — 어디까지, 다음에 할 것' 커밋 → python tools/sync_work.py end.
   커밋 안 한 변경을 남기지 마.
5. 막히면 일지 '막힘 — 무엇, 해 본 것, 필요한 것' 을 커밋·save 하고 나에게 말해(교사 PC 의 Claude Code 가 도움). rebase·--force·main 직접 푸시 금지.
막는 것: 학생 개인정보(시험은 학생A, 교사가 요청한 본인 개인 Google Drive·시트 업로드는 허용), 전화번호·주소(저장소·공개 공간), 키·비밀번호, 지도서 PDF, 실제 제출·발송·결제·삭제. 모르는 건 '확인 필요'.
```
