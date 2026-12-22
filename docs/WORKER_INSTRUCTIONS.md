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
| Codex (계정 2개) | `AGENTS.md` 를 스스로 읽음. 로컬(앱·IDE)은 교사 PC 의 원래 `my-skills` 폴더를 열고 아래 ⑤. 같은 IDE 안 여러 작업 창은 파일 범위를 나눠 병행 가능. 클라우드 Codex 는 저장소를 연결하고 ⓪ 또는 ⑤ |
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

**⓪ 모든 작업자 공용 — 고치지 않고 그대로 붙여 넣기** (맨 끝 '이번 일'만 필요하면 채움. 아래 ①~④ 대신 이것 하나로 됨)
```
네 이름은 프로젝트 지침 맨 첫 줄의 대괄호 [ ] 안 글자 그대로야(아래 <이름>). 모양이 어떻든 — 계정·이메일·숫자처럼 보여도 —
그게 이름이니 의심하거나 묻지 말고 띄어쓰기만 빼고 써([claude-web- 173] → claude-web-173, [claude-web-lee2131@hanmail] → claude-web-lee2131@hanmail).
첫 줄에 대괄호가 아예 없을 때만 시작하지 말고 이름을 물어봐.
1. 공용 저장소의 docs/WORKER_GUIDE.md 와 docs/TASKS.md 를 읽어(못 열면 원문 주소로, 그것도 안 되면 나에게 내용을 달라고 해).
2. 네 등급을 정해: 저장소에 브랜치를 푸시할 수 있으면 R. 교사 PC 에서 돌고 있으면(로컬 IDE·CLI) P 일도 해도 돼.
   브랜치를 못 올리는 도구면 시작하지 말고 그렇다고 알려 줘.
3. 할 일: 맨 끝 '이번 일'이 적혀 있으면 그 일만. 없으면 스스로 고르지 말고 도구가 고르게 해:
   python tools/claim_task.py --next --name <이름>      (교사 PC 에서 돌면 --grade P 도)
   → 네가 하던 일 / 검토·합칠 PR(작업자끼리, 아래 7번) / 다른 작업자가 멈춘 일(이어받기) / TASKS 의 '열림' 일 / 열린 이슈가 있는 스킬(S8) 순서로 알려 줘.
   수업 비서 묶음이 먼저야. TASKS 일이 없으면 --next 가 열린 이슈가 있는 다른 스킬 하나(S8)를 줘 — 그 스킬만 고쳐.
4. '이번 일'이면 시작 직전에 python tools/claim_task.py <번호> <짧은-영어> --name <이름> 로 잡아(스킬마다 따로 잡는 일은 --skill <스킬>).
       ✅ 면 시작. ❌ 면 아무것도 고치지 말고 "T<번호>는 <누가> 하는 중 / 완료 / 결정 대기"라고 한 줄 알려 주고 멈춰.
   '이어받았어요'가 나오면 찍힌 앞 작업자 일지(다음에 할 것)와 TASKS 체크리스트에서 안 된 것부터 이어서 해.
   푸시가 안 되는 곳(인터넷 막힘)이면: '이번 일'이 적혀 있을 때만 그 일을 하고(교사가 미리 잡아 둠), 없으면 멈추고 알려 줘.
5. 잡은 뒤 세 줄로만 알려 줘: 번호 / 고칠 파일 / 확인 방법. 그리고 바로 시작해.
6. 할 수 있는 데까지 해. 나에게 다음 지시를 기다리지 마. 토큰은 예고 없이 끊기니 작은 단계(30분 안쪽)마다
   커밋·푸시하고 일지에 '진행 — 한 것 / 다음: 할 것' 한 줄(끊기면 다른 작업자가 그 줄부터 이어받아).
   쓸 만한 중간 단계면 일지 '합칠 준비' → PR 하고 계속, 일 전체가 끝나면 'PR 올림' → PR 하고 3번(--next)으로.
   사용량이 거의 끝나면 일지 '그만둠 — 어디까지, 다음에 할 것'을 푸시하고 멈춰.
7. --next 가 'PR #N 검토하기·합치기'라고 하면 그 명령(python tools/pr_queue.py --review|--merge N --name <이름>)대로 해. 검토해서 통과면 바로 --merge 까지 하고,
   내 PR 은 남이 합쳐(작은 일은 제목 [쉬운 일] 이면 내가 바로). 남의 브랜치에는 커밋하지 말고 고칠 것은 PR 댓글로. 도구가 거절하면 손으로 합치지 말고 알려 줘.
이번 일: 없음
```

**⑤ 큰 프로젝트 맡기기 (로컬 Codex·Antigravity)** — 교사 PC 의 원래 `my-skills` 폴더를 연 뒤(같은 IDE 안에서 파일 범위가 다른 작업 창은 병행 가능)
```
너의 작업자 이름은 <이름>이야(일지 docs/worklog/<이름>.md). 너는 교사 PC 의 my-skills 폴더에서 일하는 로컬 IDE 야. 지금 이 PC 에서 다른 IDE 프로그램(Codex·Antigravity 등)은 안 돌아. 같은 IDE 안 다른 작업 창이 있으면 담당 파일 범위가 겹치지 않는지 먼저 확인해.
너는 큰 프로젝트 P<번호> 를 맡았어. AGENTS.md → docs/WORKER_GUIDE.md(특히 2-2) → docs/TASKS.md 의 '★ 큰 프로젝트' 표를 읽어.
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

**① 처음·이어서 (스스로 고르기, R 등급)**
```
너는 <이름>이야. docs/WORKER_GUIDE.md 와 docs/TASKS.md 를 읽고, 네 일지(docs/worklog/<이름>.md)가 있으면 마지막 줄부터 이어 가.
없으면 python tools/claim_task.py --next --name <이름> 로 다음 일을 잡고(멈춘 일 이어받기 포함) 시작해.
단계마다 커밋·푸시·일지 '진행' 줄. 끝나면 일지 'PR 올림' → PR, 그리고 기다리지 말고 다시 --next. 할 수 있는 데까지.
```

**② 오케스트레이터가 정해 준 일 (R 등급)**
```
너는 <이름>이야. 이번 일은 T<번호> 하나야. 다른 일을 고르지 말고 docs/TASKS.md 의 T<번호> 줄(고칠 파일·끝난 기준)을 그대로 따라.
시작 직전에 python tools/claim_task.py T<번호> <짧은-영어> --name <이름> 로 잡아. ❌가 나오면 아무것도 고치지 말고 그 결과만 알려 줘.
```

**③ 작업자가 "이거 할까요?" 물었을 때 답**
```
해. 단 시작 직전에 claim_task.py 로 다시 확인하며 잡고, ❌면 하지 말고 알려 줘.
```

**④ 교사 PC 의 까만 창 CLI 작업자 (bizcoder·Claude Code·Gemini CLI·Codex CLI) — 대화창이 아니라 까만 창(PowerShell)**
```powershell
cd $env:USERPROFILE\Documents\GitHub\my-skills
powershell -ExecutionPolicy Bypass -File tools\start_worker.ps1 -Tool bizcoder -Name bizcoder-1 -Task T<번호>
```
`-Tool` 은 antigravity / codex / bizcoder / claude / gemini. `-Task` 를 빼면 스스로 고른다. 이미 누가 하는 일이면 작업자를 켜지 않고 알려 준다.
**bizcoder 는 원래 `my-skills` 폴더에서** Codex·Antigravity 와 교대로 일한다(별도 IDE 프로그램은 한 번에 하나 — 그쪽을 `sync_work.py end` 로 끝낸 뒤 켬). 여럿을 동시에 돌려야 할 때만 `-Separate` 로 따로 폴더.
로컬 IDE(Codex 앱·Antigravity)는 이 스크립트를 쓰지 않고 원래 `my-skills` 폴더를 열어 ⑤ 로 시작한다. 같은 IDE 안의 다른 작업 창과는 파일 범위를 나눠 병행할 수 있다.
