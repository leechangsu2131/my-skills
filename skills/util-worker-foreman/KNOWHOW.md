# util-worker-foreman 노하우

> 작업반장(중간 관리자)과 고치는 사람이 일을 시작할 때 읽는다. 한 줄 = 규칙 + (→ 자세히 볼 이슈). 경위는 [ISSUES.md](ISSUES.md), 쓰는 법은 [SKILL.md](SKILL.md).
> CLI 작업자(Codex·Antigravity, `util-ai-delegate`)에게 고치는 일을 맡길 때 요령은 [`docs/knowhow/delegation.md`](../../docs/knowhow/delegation.md)(지시서 머리말·이어 맡기기·돌고 있는 작업자 안 멈추기). > 고쳐 쓴다(같은 것은 합치고 틀린 것은 지움). 60줄 안. **모든 그룹에 통하는 도구 요령만** — 한 저장소만의 요령은 그룹 요령에.
## 0. 배운 것을 어디에 (ISSUE-018)
| 무엇 | 어디 | 누가 고침 |
|---|---|---|
| 모든 그룹에 통하는 도구·환경 요령, 오류 문구 → 할 일 | 이 파일(저장소, 공개) | 작업반장·총괄 |
| 그 저장소에서 일할 때 요령(경로·파이썬·푸시·화면·작업자 다루기) | `python foreman.py knowhow <그룹>` → OneDrive `groups\knowhow\<그룹>.md`(brief 에 나옴) | 작업반장 |
| 방향·목표·스스로 정할 것·물을 것·결정 | 작전판 `groups\<그룹>.md` | 총괄(작업반장은 보고에 제안) |
| 그날 한 일·막힌 일(일기) | 바퀴 보고 `groups\reports\` | 작업반장 |
- 바퀴 끝 보고 '배운 것 → 옮긴 곳' 칸에 한 줄씩: 같은 바퀴에 그 자리를 **고쳐 쓰고**(덧붙이기만 하지 말 것) 어디로 옮겼는지. **명령이 실패했거나(exit 1) 다른 방법으로 돌아간 일, '도구 문제'에 적은 것이 있으면 '없음'이 아니다** — 다음 바퀴가 같은 데서 안 막히게 한 줄(12-11 세 그룹 모두 '없음'인데 볼트 경로·9222 꺼짐이 있었음, ISSUE-018). 요령이 틀렸으면 고친다. 학생 이름·노트 본문·투자 금액은 어느 자리에도 적지 않는다. 이 파일은 공개 저장소라 개인 투자·볼트 사정은 그룹 요령으로.

## 1. 막히면 — 기록 보는 순서
① 그 그룹 지난 바퀴 보고 `report <그룹> --last` 의 '도구 문제'·'상위 답' → ② `data_dir`(`내 문서\my-skills-data\util-worker-foreman\`): `briefs\`·`drafts.md`·`sent.log`·`looks\` → ③ 매니저 쪽이면 `util-chrome-profiles/KNOWHOW.md` §1(automation.log·state_log).

## 2. 증상 → 먼저 볼 것
| 화면 문구 / 증상 | 대개 까닭 → 할 것 |
|---|---|
| `⚠` 현황판에 못 붙음(ManagerOff) | 같은 PC 에 크롬 프로필 매니저가 꺼짐 — 켜고 다시 (→ 001) |
| brief 작업표 `못 읽음 — git 저장소가 아님` | 매니저 그룹 저장소 경로가 이 PC 와 다름 — `;` 로 후보 더하기(크롬 프로필 ISSUE-090) |
| Chrome 선택 창의 접근성 트리와 화면 캡처가 서로 다른 창을 가리킴 | 그 창에서 클릭·입력을 중단하고 창 목록을 다시 확인한다. 캡처에 관계없는 비공개 화면이 섞일 수 있음 (→ 투자 바퀴 보고 2026-12-13) |
| `send` 가 '선생님 판단' 칸을 안 보냄 · `report --check` '[선생님 판단] … 맞는 drafts 칸이 없음' | 정상 — `questions` 로 여쭙고 `judge --said "선생님 말"`. 보고 '선생님 판단' 줄은 `- <작업자>: …`(drafts 칸 이름)로 쓰면 바로 맞음 — 코드를 읽거나 drafts 를 고치며 돌지 말 것 (→ 012·015·049) |
| PowerShell `@'…'@ \| python -` 가 한글 경로를 `FileNotFoundError`(깨진 글자) | 파이썬이 표준 입력을 cp949 로 읽음 — 앞에 `$env:PYTHONUTF8='1'`, 또는 스크립트를 파일로 써서 실행 (→ 049) |
| `send` 가 '할 일 없는 글'로 거절 | 감사·확인만인 글 — 보내지 말고 칸을 지우거나 다음 일을 붙여 보냄 (→ 046) |
| 닫힌 계정 ❓ 가 '쉬는 중'으로 묻힘 | `kind_of` 가 `recent.status` 로 정함 (→ 007) |
| look 이 프로필 탭을 못 엶 · 새 chrome.exe 가 남음 · `9222 Chrome 이 꺼져 있고 켜지도 못했습니다` | Antigravity 셸은 **이미 켜진** 9222 Chrome 에 chrome.exe 로 창을 못 넘김 — 작업반장 탭을 닫지 말 것. 꺼진 9222 는 `look` 이 스스로 켬 — 그래도 안 되면 보고, '무엇이 안 됐나'를 좁게 (→ 011·020) |
| look 단추('문제 알리기') 막힘 · 아래 글 안 보임 · 사진 20초 넘음 | 금지어는 탭별(교사 탭만 '알리기' 막음), 학생 탭은 `--write`, 아래 글은 `--find 글자`, 사진은 JPEG 로 한 번 더 후 글·오류로 판단 (→ 014) |
| MR 미리보기 주소가 로그인에 막힘 · 교사 PC 에서 MR 합치기 401 | 교사 PC 는 `.env` `GITLAB_TOKEN`(api, 12-15)으로 `finish` 가 직접 합친다. 로그인 없이 조회한 `merge_status=unchecked` 는 판단 근거가 아니다. 기록 파일(TASKS·ISSUE_LOG)만 충돌하면 finish 가 풀고 합침. 작업자 합치기 부탁은 키가 없을 때만 (→ 043·045) |
| `git push` 가 30초 넘게 멈춤 | 로그인 창 대기 — 그 저장소 SSH 열쇠 별칭(그룹 요령), 새 열쇠·토큰은 만들지 말고 보고 (→ 011) |
| `agy` 계정별 셸에서 `drafts`·`sent.log` 경로 어긋남 또는 git `Host key verification failed` | `MY_SKILLS_DATA_DIR=C:\Users\lee21\Documents\my-skills-data`, `UTIL_WORKER_FOREMAN__PLANS_DIR=...\groups`, git 은 `HOME=C:\Users\lee21` 지정 |
| `저장소를 이 PC 에서 못 찾음(… 없음)` · `매니저 설정 파일을 못 찾음` | 저장소 등록이 아니라 자료 폴더 문제부터: 지금 쓰는 매니저 설정(`config.json`)은 OneDrive 에 있고 '내 문서' 것은 옛것이다. 나온 경로와 `MY_SKILLS_DATA_DIR`·`OneDrive` 값을 본다 (→ 063) |
| 끝난 일의 안 보낸 글이 남음 · `send` 가 '승인한 지 N시간 지남'·'언제 승인했는지 모름' | 그 일이 이미 끝났는지(합쳐진 가지)부터 본다. 끝났으면 `drafts --drop <번호>`, 아직이면 `send <이름>`(→ 065). `응답 멈춤` 재촉을 쓰기 전에 원격 가지·열린 MR 부터 — 이미 올려 둔 때가 있다 (→ 063) |
| 작업자 창에 '다음'·'계속'이 혼자 보내짐 | 매니저 '소진된 것 모두 이어서'가 중단됐던 창에 보냄(그룹 설정, 없으면 '다음') — 매니저 automation.log '② 계속 일괄 진행' (→ 021) |
| `send` 가 '결과 확인 못 함' · '보내지 못했습니다 — 입력칸에 못 넣음 · 글은 칸에 있음'(12-30 실제로는 갔음) | 매니저가 손 떼기를 최대 60초 기다린다. 기다림은 100초다. 보냈는지는 매니저 automation.log의 '현황판 답 보내기'로 확인한다. **다시 보내기 전에 채팅을 먼저 본다** — 확인을 못 했어도 실제로는 갔을 수 있다. sent.log 에 같은 글이 있으면(짧은 글 3시간·40자 넘는 글 7일) `--resend` 없이는 안 나간다 (→ 019·021·036·037); `/api/chat` 응답은 `who`·`text`·`full`과 글 안 시각(`foreman.message_time`)으로 읽고 `role`·`done`을 가정하지 않는다 (→ ISSUE-069). |
| '화면이 잠겨 있거나 화면 보호기가 켜져 있어' · 매니저 기록 '그 대화로 못 감 — 주소를 넣지 못함 · 0초' | 화면이 열려야 옮겨진다. 되풀이하지 말고 `scrnsave`·`LogonUI` 가 사라질 때까지 기다렸다가 `send` 한 번 (→ 077) |
| `send` 가 '맡기지 못함 — … 글은 안 넣음' | 그 작업자에게 아무것도 안 감. '로그인 화면'이라는 말이 없으면 **로그인 문제 아님**(새 탭·복원 작은 창·창을 앞으로 못 가져옴) — 다른 작업자로 돌리지 말고 1분 뒤 같은 초안으로 다시 `send`(sent.log 중복 막기에 안 걸림) (→ 048, 크롬 프로필 108) |
| `where` 가 실제와 다름(끝난 일이 남음·멈춘 일이 「검토」·0) | 일지의 `PR 올림` 을 믿지 말고 열린 PR 과 함께 본다. 닫은 PR 의 가지는 커밋 번호 말고 닫은 시각으로도. 「다음 한마디」가 가리키는 계정은 소진·검토 중인지 함께 본다. 못 읽은 것은 0 이 아니라 「모름」. 시험은 계산 함수만 말고 `test_where_repo.py`(git·깃허브까지)로, 고친 뒤 실제 출력을 가지·PR 과 한 줄씩 대조 (→ 078) |
| `report --check` 가 '[drafts] … 보냄 줄 없음' · '[보냄] sent.log 에 없음/실패' | drafts.md 를 통째로 다시 써 지운 것은 sent.log 시각으로 되살림(칸 안 줄만 고침). 보고 '보냄'은 실제 전송과 다름 — 채팅·sent.log 확인 후 보내거나 보고 수정 (→ 037·038) |
| `send`·`drafts` 옵션·중복·이어받기 | `--help` 는 읽기 전용, 오타 옵션은 실패 종료. 초안은 `drafts <이름> --subject … --text - --approve` 한 명령(끝에 `check_send` 판단 출력, `--text -` 는 UTF-8, `선생님 판단` 은 `--approve` 거절 → `judge`), **`drafts.md` 손편집 금지**. 결정 답 받을 작업자 사용량 대기(1시간 밖) → 쉬는 작업자에게 `drafts <이름> --new --new-why "이어받기: <원래> 사용량 대기" --text-file … --approve`(보내면 원래 칸에 `이어받음` 기록). `send`(`--dry-run`·`--judged`·`--resend`)는 작업자당 하나·결정 답 먼저·보고 전송 목록 기입 (→ 036·040·042·053·054) |
| 이어서 시켜도 1~2분 만에 다시 소진 | 대화가 길어 무료 한도를 금방 씀 — 정상, 풀릴 때마다 이어서 시키면 며칠 걸려도 끝남(교사 12-11). 무료 계정은 `settings/usage` 가 업그레이드 화면으로 넘어가 사용량을 볼 수 없음 — 보러 가지 말 것 (크롬 프로필 ISSUE-088) |
| `look --account` 로 claude.ai 를 엶 · 로그인 화면 | 9222 프로필은 웹페이지 대리 확인 전용(1427=홈페이지) — claude.ai 로그인은 매니저 쪽 크롬에만 있음, 9222 에서 claude.ai 를 열거나 로그인을 누르지 말 것 (12-11) |
| CI 작업이 로그 없이 몇 초 만에 실패 · curl `CRYPT_E_NO_REVOCATION_CHECK` | 선생님께 넘기기 전에 공개 API `…/pipelines/<id>/jobs` 의 `failure_reason` 부터. `ci_quota_exceeded` = 무료 CI 분 소진(코드 탓 아님) — 그룹 요령. curl 은 `--ssl-no-revoke` (→ 024) |
| look 이 404 `DEPLOYMENT_NOT_FOUND` | 주소를 짐작함 — 작전판·그룹 요령에 적힌 운영 주소만 (→ 024) |
| 일 맡길 계정 고르기 · `idle` 이 '사용량 남음'이라 했는데 새 대화 하나에 몇 분 만에 소진 | `pick <낱말>` — 선생님 기준(12-14) 마지막 활동 **5시간 안**은 뒤로(`idle` 도 뺌). 근거: automation.log 보냄·'계속'·'다시 시도', 새 대화 시각, 한도 다시 찬 시각(그 앞은 안 셈). 카드 `seen` 은 매니저가 *본* 시각이라 아님. 선생님이 손으로 친 대화는 못 잡음 — 프로젝트 페이지 '최근 항목'으로 (→ 043·044) · 점수가 같으면 48시간 안에 초기화되는 주간 잔량 많은 쪽, `주간 모름` 은 안 올림 (→ 080) |
| 큰 일을 맡기자 바로 소진 | 무료 계정 5시간 몫은 문서 몇 개 읽기로 끝남 — 지시에 읽을 문서는 하나만, 사진·PDF 는 줄여 붙이고(가로 1120) 원본 올리기는 이 PC 가, '작은 단계마다 가지에 저장·일지'를 넣고, 멈추면 **풀릴 때까지 예약해 두지 말고 바로** 같은 그룹의 쉬는 계정에 그 저장소 이어받기 규칙으로 넘김(교사 12-30 「이래되면 곤란한데 이제 11시인데」 — 단계를 나눠 두 계정에 동시에 맡기니 30분에 끝남). 끝 확인은 채팅 말고 `track`(가지·MR), 마무리는 `finish` — SKILL.md '한 건 맡기기' (→ 043·044) |
| 작업자가 '접속 거부(403)로 시험 미실행' · '시험 공간을 못 받음' | claude.ai 웹 작업자는 GitLab 저장소를 받아 시험을 못 돌린다(12-15 163·164 둘 다) — 가지·MR 의 시험 실행·확인은 작업반장이 로컬(임시 worktree)에서 직접(원칙 2), 다른 웹 작업자에게 다시 맡기지 말 것. 작업자에겐 코드 쓰기·고치기 (→ 050) |
| `drafts --new` 가 엉뚱한 프로젝트에 새 대화 | 매니저는 그 계정이 **마지막에 쓴 프로젝트**로 감(크롬 ISSUE-095) — 원하는 프로젝트의 대화로 먼저 옮긴 뒤(`open_card(card, url)` = goto) `drafts --new` (→ 043) |
| 승인 칸 하나만 보내기 · 보낼 자료가 4000자 넘음 | `send <이름>` 은 그 칸만(남의 승인 칸 섞지 않기). 머리말에 별명이 붙은 칸(`## 169 (claude-web-169)`)은 `send 169` 가 `보낼 것 없음` — `drafts --unsent` 제목 그대로 `send "169 (claude-web-169)"`. `drafts.md` 쓰기는 `update_drafts` 짧은 잠금·다시 읽기로 보호(→ 070). 보내는 중에 뒤 칸의 승인을 풀면 그 칸은 안 나감, 이미 차례가 온 칸은 늦음(→ 079). 매니저 글 한도 4000자 — 긴 자료는 그 저장소 파일(`docs/…_PLAN.md`)로 올리고 글엔 파일 이름만 (→ 043) |
| '첫 메시지를 보냈습니다'인데 안 움직임 · 한 계정 열기가 '60초 안에 창이 안 떴습니다' | 입력칸에 글만 남음(크롬 ISSUE-104 뒤로 매니저가 보내기 단추를 눌러 줌 — 옛 판이면 UIA 로 '메시지 보내기' Invoke). 창 안 뜸은 이 PC 창 수 제한(크롬 ISSUE-103 뒤로 하나씩 열기는 제한 없음) (→ 043) |
| 바퀴 시작 문서 통째 읽기·저장소 전체 `rg` 뒤 대화 크기 급증 | 그룹 `TASKS.md`·`WORKER_GUIDE.md`·`CONTRIBUTING.md`·`CLAUDE.md` 통째 읽기 금지 — 작업표는 brief, 한 줄은 `rg -n "^\| T101 \|"`, 안내서는 필요한 § 줄 범위만, 검색은 `rg -l` 로 좁히고 `-m 5`·`Select-Object -First 40` 으로 자름(출력이 쌓이면 요청마다 다시 읽어 사용량이 닳음, → 055) |
| `finish` 가 'TASKS … 상태가 「검토」가 아님 … 멈춤'(종료 코드는 0) | 총괄 시험이 끝났으면 main 의 그 줄을 「검토(…합치기: 작업반장)」로 바꾸고 다시. 한 번호를 여러 MR 로 나누면 합칠 때마다 「완료」가 되니 매번 되돌림. '합쳐짐' 줄까지 보고 끝난 것으로 친다 |
| 브라우저 시험이 모조리 시간 초과 | 이 PC 는 크롬 때문에 메모리가 빠듯함 — 여덟 개쯤 한꺼번에 돌리면 다 실패한다. 둘씩 돌리고, 실패를 코드 탓으로 적기 전에 하나만 따로 돌려 본다(12-30) |

## 3. 고칠 때
- 매니저와는 `dashboard.json`(주소·열쇠) + `/api/state`·`/api/chat`·`/api/action reply` 로만 잇는다. 매니저 코드를 import 하지 않는다 (→ 001).
- 카드 필드(`kind`·`kind_note`·`work`·`last`·`rec_label`·`repo`·`pause`·`chat_url`·`can_reply`·`closed`·`recent`·`sid`·`role`)와 그룹 `repo`·`board` 는 크롬 프로필 `dashboard_card`·`dashboard_state`·`board_summary` 가 만든다 — 거기서 이름이 바뀌면 여기도. 작업반장은 TASKS 를 직접 읽지 않는다 (→ 001·002·004).
- 역할·스킬 추천·👀·확인 줄(`worker_roles`·`pick`·`skills`·`finish`): `idle` 은 `검토` 곁일 → 🔍(`검토·합치기`) 먼저(곁일 있으면 `대기` 추천서 뺌), `대기` 는 `topics` 일치 추천 + 표시 없는 줄이 `EYE_WORDS` 에 걸리면 👀 추정 꼬리(자동 제외 안 함), `👀` 줄은 맡기지 않고 따로 표시; `pick` 은 `topics` 낱말마다 +2·검토 낱말에 `검토·합치기` +3, 경험 1등이 ✅ 아니면 최선 계정 + '해 봤음' + `repo_skills` 일치 `--skill` 명령, 맨 아래 `EYE_WORDS` 안내; `skills` 는 `sent.log` 로 써 본 작업자; `outgoing_text` 는 `--new` 끝에만 `선생님 확인:` 요청(이미 있으면 생략); `finish` 는 MR 설명 `선생님 확인: <무언가>`(`없음` 제외)를 「완료」 끝에 `— 볼 것:` 60자, `drafts`·`sent.log` 로 스킬 유무별 요령 안내 (→ 053·056·057). · 주 담당 `topics` +2, 예비 `backup` +1(12-24). `pick <낱말> --group <그룹>` — **그룹을 낱말로 넣으면** 옛 대화 많은 계정이 주 담당을 앞지름. 역할표는 두세 주마다 실제 합침 기록과 견주고, 계정의 그룹을 옮기면 역할도 고치기 → util-chrome-profiles ISSUE-118
- 중간 관리자 권한(스스로 보냄, '선생님 판단'만 막음 — `check_send(judged)`), `--group` 은 고르기만 (→ 006).
- 닫힌 계정 열기·다른 대화로 옮기기는 매니저 `open` + `goto` 만 — `open <이름> <대화주소>`, `send` 는 열린 창이 다른 대화면 저절로 옮김. 브라우저 화면 조작(컴퓨터 유스)은 쓰지 않는다 (→ 052). `resume` 은 '계속'을 보내 버리니 쓰지 않는다 (→ 002). `drafts` 는 drafts.md 맨 위 안내문을 늘 새것으로 (→ 003).
- 총괄 ↔ 작업반장: `agy_log.py` 는 `~/.gemini/antigravity/conversations/<id>.db` 의 steps(14 선생님 (19,2) · 15 답 (20,1) · 시각 (5,1,1)) — 공개 형식이 아니라 Antigravity 가 바뀌면 `--raw` 로 칸을 다시 찾는다. 길이 칸은 안쪽 묶음 먼저 읽기(글 먼저면 짧은 묶음을 놓침). 거꾸로는 `note`/`inbox`(`총괄_메모.md`) (→ 022). 명령 출력까지 보려면 `brain\<id>\.system_generated\logs\transcript.jsonl`(평범한 JSON 한 줄씩: `type` USER_INPUT·PLANNER_RESPONSE(`tool_calls`)·GENERIC(출력)) (→ 024). Codex 앱(데스크톱·VS Code) 작업반장은 `codex_log.py`(목록 `state_5.sqlite` threads, 내용 `~\.codex\sessions\…\rollout-*.jsonl` 의 `item_completed`: UserMessage·AgentMessage·CommandExecution, `task_complete.error` 가 사용량 끊김; → 047) — 총괄은 둘 다 복사 없이 읽는다 (→ 025).
- `agy -p` 가 빈 출력이면 `--log-file` 부터: `neither PlanModel nor RequestedModel specified` → `--model`, `Please sign in` → `agy` 맨몸 실행으로 로그인. `agy` CLI 대화는 IDE 대화와 저장소가 따로라 IDE 창(작업반장)에 넣지 못함 (→ 022).
- 바퀴 사이 인계는 바퀴 보고(`REPORT_SHOWN` 절만 brief 에), 그룹 요령은 빈 절을 빼고 brief 에(`knowhow_lines`). 절 이름을 바꾸면 양식·brief 가 함께 (→ 010·018).
- `look` 은 `_shared/cdp_tab`(웹소켓 탭 하나) — Playwright `connect_over_cdp` 는 9222 Chrome 을 멈출 수 있어 안 씀(knowhow/neis.md §1). 화면 오류는 `addScriptToEvaluateOnNewDocument` 로 `window.__lookErr` 에. 9222 는 늘 별도 폴더(Chrome 136+). 프로필 고르기는 `open_by_cdp`(chrome://version 의 '프로필 경로'로 컨텍스트 짝 → `Target.createTarget` + `browserContextId`)가 먼저, `--profile-directory` 는 창이 없을 때만. 크롬을 직접 띄우는 곳은 `quiet_windows(pid_of)` 로 감싸 선생님 화면 뒤에서 (→ 008·011·062).
## 4. 시험·확인
- `python -m pytest -q` — 가짜 상태로만. 진짜 `send` 는 시험하지 않는다(실제 작업자에게 글이 감). 고친 뒤 이 폴더만 `git add` → `git pull --rebase` → 푸시, 메시지 맨 앞 `[작업반장]`(SKILL '중간 관리자의 순서' 0).
