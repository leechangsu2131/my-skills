---
name: util-ai-delegate
description: "총괄 Claude Code가 긴 읽기·초안·조사·반복 작업을 ChatGPT Codex CLI 또는 Antigravity CLI에 넘기고 싶을 때 사용한다. 이미 자동화된 것을 돌리는 일은 나이스·에듀파인·성적도 맡긴다. 어려운 설계·디버깅과 비밀값은 넘기지 않는다."
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.1.0
  summary: Codex와 Antigravity CLI 계정을 관리하고 사용량 제한이 생기면 다음 계정으로 작업을 이어 맡긴다.
---

# util-ai-delegate — 긴 작업을 다른 AI에 맡기기

긴 읽기, 초안, 조사, 반복 작업을 Codex CLI 또는 Antigravity CLI에 넘긴다. 먼저 Codex 계정을 쓰고, 사용량이 막히면 다음 계정으로 같은 프롬프트를 다시 보낸다.

## 언제 쓰나

- 총괄 Claude Code가 토큰을 아끼려고 긴 작업의 초안·요약·조사를 맡길 때
- 어려운 설계와 디버깅은 넘기지 않는다.
- **기준은 개인정보가 아니라 할 수 있느냐**(교사 12-25): 이미 자동화된 것을 돌리는 일은 나이스·에듀파인·성적도 Antigravity 에 맡기고, 안 되면 기록을 남겨 총괄이 나중에 본다. 새 구조를 만드는 일은 총괄이 한다. 상신·제출 같은 마지막 단추는 그대로 교사 확인 뒤.
- 비밀값(키·토큰·비밀번호)은 프롬프트에 적지 않는다.

## 준비

- Codex CLI와 Antigravity CLI가 설치되어 있어야 한다. 기본 계정은 각 도구의 현재 로그인 상태를 사용한다.
- 계정 목록과 일시 중지 상태는 `내 문서\my-skills-data\util-ai-delegate\state.json`에 둔다. 추가 계정의 토큰 폴더도 이 데이터 폴더 아래 `accounts\<엔진>\<이름>`에만 둔다.
- 실행 로그는 `runs\`에 저장한다. 인증 파일이나 토큰 내용은 출력하거나 로그에 쓰지 않는다.
- 엔진 실행 파일은 중앙 `.env`의 `UTIL_AI_DELEGATE__CODEX_EXE`, `UTIL_AI_DELEGATE__AGY_EXE`로 지정할 수 있다.

## 사용법

저장소 루트에서 실행한다.

```powershell
python skills/util-ai-delegate/delegate.py run "검토할 자료를 요약해 줘"
python skills/util-ai-delegate/delegate.py run --engine codex --cd C:\작업폴더 --write "초안을 작성해 줘"
python skills/util-ai-delegate/delegate.py run --prompt-file 요청.md
python skills/util-ai-delegate/delegate.py run --full --once "이 명령을 돌려 줘: …"   # 실패해도 다른 계정이 또 돌리지 않음 — 매니저 답 카드 '▶ 대신 돌리기'가 씀
python skills/util-ai-delegate/delegate.py accounts [--refresh]   # --refresh: 안티그래비티·코덱스 남은 % 새로 읽기(1분쯤, 사용량 안 듦)
python skills/util-ai-delegate/delegate.py start [agy|codex] [--dry-run]   # 다시 찼는데 안 쓰는 계정에 한 줄을 보내 기간(안티그래비티 7일·Codex 30일)을 시작시킴(ISSUE-114)
# 위 start 는 윈도우 작업 스케줄러 \my-skills\ 에 예약됨(이 PC): '반중력 기간 시작' 월 07:00·12:00(코덱스도 함께), '코덱스 기간 시작' 매월 1일 07:00. 결과는 my-skills-data\util-ai-delegate\start.log
python skills/util-ai-delegate/jnue.py check | run     # 전주교대 팩트챗 키(.env jeonju_api)로 크레딧(매달 20,000 ≈ $20, 1일 갱신)·모델 보기 / Claude Code 열기, 예: `run --model claude-sonnet-5-6`(ISSUE-115)
python skills/util-ai-delegate/bizcoder.py status | run <계정> "…" | login <계정> <크롬 폴더>   # 비즈코더 계정 나눠 쓰기, 로그인은 30일마다. 한도는 웍스 AI 웹과 함께 씀(ISSUE-116)
python skills/util-ai-delegate/delegate.py add-all agy     # 크롬 프로필 중 매니저에서 x 안 된·미등록 계정을 차례로 로그인+시험
python skills/util-ai-delegate/delegate.py add-all codex
python skills/util-ai-delegate/delegate.py add codex a2 --email user@example.com
python skills/util-ai-delegate/delegate.py add agy 262a177 --email …   # 안티그래비티 하나 — add-all 처럼 남은 %·매니저 칸까지(12-15). 새 크롬 프로필부터면 util-chrome-profiles new_profile.py
python skills/util-ai-delegate/delegate.py pause codex a2 --hours 24
python skills/util-ai-delegate/delegate.py resume codex a2
python skills/util-ai-delegate/delegate.py pin-pc codex a2 [--pc 이름] [--clear]   # 또는 --email 주소 (이 PC 에선 맨 앞, 다른 PC 자동 선택 제외)
python skills/util-ai-delegate/delegate.py remove codex a2
```

총괄 Claude Code가 부르는 예:

```powershell
python skills/util-ai-delegate/delegate.py run --cd C:\경로\my-skills --write "긴 작업 지시"
```

`--full` 은 보호 장치 없이 돌린다(9222 Chrome 조작·공유기 설정·PC 명령이 필요한 일). **저장소 코드를 고치고 시험을 돌리는 일도 `--full`** — `--write` 만으로는 이 PC 에서 Codex 가 파일 읽는 명령부터 `approval request failed`, 안티그래비티는 명령 권한 자동 거절로 아무것도 못 한다(12-13). 그래서 따로 만든 작업 폴더(`git worktree`)에서 돌리고 커밋은 총괄이 검토 뒤에. `--write`를 생략하면 Codex는 읽기 전용으로 실행한다. 계정 추가(`add`·`add-all`) 때 로그인은 그 계정의 크롬 프로필 창에서 `login_clicker.py`가 대신 누른다. Codex와 Antigravity 모두 사람 손이 필요 없다(12-12 확인).

## Codex 앱 대화 이어 쓰기 — `continue` (ISSUE-011)
선생님이 Codex 앱에서 돌리던 대화(작업반장 바퀴 등)가 사용량으로 끊겼을 때, 앱의 **같은 대화**에 이어 쓴다. 선생님은 나중에 앱에서 그 대화를 읽고 이어 말할 수 있다.
```
python skills/util-ai-delegate/delegate.py continue --prompt "이어서" --switch --dry-run   # 고른 대화·상태·쓸 계정 순서만
python skills/util-ai-delegate/delegate.py continue --prompt "이어서" --switch --restart-app   # 앱 끄기 → (끊겼으면 다음 계정 끼우고) 이어 씀 → 앱 다시 켜기
python skills/util-ai-delegate/delegate.py continue --thread 2 --prompt-file 지시.md        # 다른 대화(목록 번호·id)
python skills/util-ai-delegate/delegate.py app-account [이름|--next|--restore]             # 앱 로그인 계정 보기·바꾸기·원래대로
```
- 앱이 그 대화를 **도는 중**이면 손대지 않는다(겹치면 대화가 깨짐).
- **Codex 앱이 켜져 있으면 앱 대화는 모두 앱이 붙잡고 있어(active writer) 밖에서 못 쓴다** — 창을 닫아도 트레이에 남음. `--restart-app` 이 앱을 완전히 끄고 이어 쓴 뒤 다시 켠다(실패해도 다시 켬). 앱에서 다른 대화가 도는 중이면 끄지 않고 멈춘다. 앱을 다시 열면 이어 쓴 내용이 그 대화에 보인다(12-15 선생님 확인).
- 계정을 바꾸면 열려 있는 Codex 앱은 다시 열어야 바뀐 계정을 쓴다. 원래 앱 계정은 `app-auth/original.json` 에 한 번만 백업 — `--restore` 로 되돌림.
- 대화 읽기·평가는 작업반장 `codex_log.py`.

## 외출 중 돌리기 (12-12 첫 시험)

```powershell
python skills/util-ai-delegate/away_loop.py 12   # 한 시간마다 작업반장 '전체 한 바퀴'를 12번
```

- 선생님이 직접 켠다. 창을 닫으면 멈춘다. 기록은 데이터 폴더 `away\`에 남고, 돌아오면 Claude Code에 "away 기록 정리해 줘"라고 하면 된다.
- 한 바퀴는 `run --full`로 Codex 계정을 돌려 가며 맡긴다. 여쭐 것은 drafts '선생님 판단'에 모인다. 배포·삭제·돈·학생 화면은 하지 않는다.
- 모든 계정이 막히면(exit 3) 한 시간 쉬고 다시 한다.
- Claude Code가 이것을 무인으로 켜거나 자기 권한 설정을 고치는 일은 자동 검사가 막는다. 그래서 `~/.claude/settings.json`의 `autoMode.allow`에 선생님이 직접 적어 두었다(12-12). 이 설정은 새 대화부터 적용된다.

## 엔진과 계정

- **일의 종류로 엔진을 고른다**(교사 결정 12-13): **고치는 일(`--write`) — 코드 고치고 시험하며 부리기 — 는 Codex 먼저**(월 단위로 넉넉). **가벼운 일·반복·이미 만든 것 실행(작업반장 바퀴·외출 반복 등, `--write` 없음)은 Antigravity 먼저**(주 단위라 그 주에 안 쓰면 버려짐, 12-12). 한 엔진의 계정이 다 막히면 다른 엔진으로 넘어간다.
- ChatGPT(Codex) 무료 계정은 월 단위로 넉넉해서 Antigravity가 다 막혔을 때 받는다.
- **메모 계정(📝, 구글 아닌 ChatGPT 계정)**: 구글 계정을 만들 필요 없다. `add-all codex` 가 크롬 프로필 매니저 `memo_accounts` 의 이메일도 차례로 하며, 로그인 링크를 **크롬 게스트 창**으로 연다(다른 로그인이 안 섞임). 이메일·비밀번호·메일 코드는 클리커(`--memo`)가 사람이 하던 순서대로 넣는다(아래 '매달 다시 로그인'). `.env` 에 값이 없으면 `NEED_…` 한 줄을 남기고 사람이 넣을 때까지 기다린다. 매니저 칸은 `memo:N` 키로 맞춘다(12-13).
- **학교 PC**: 로그인은 PC 마다 따로 — `git pull` 뒤 `add-all agy`·`add-all codex` 한 번(비밀번호는 OneDrive `.env` 공유). 하루 몫 세기는 PC 마다 따로라 외출 반복(away_loop)은 집 PC 에서만 돌린다.
- **ChatGPT 30일 창은 처음 쓰는 순간 시작한다**(기록의 `window_minutes` 43200, 12-13 확인: hansoyeon080 첫 'OK' 02:27 → 다시 참 1/12 02:27, 166 은 매니저 예상 1/08 → 실제 첫 사용 뒤 1/11). 한 번도 안 쓴 계정은 다시 차는 날이 계속 뒤로 밀리므로, 등록하자마자 한 줄 시험(`Reply with exactly: OK`)을 보내 창을 시작시킨다 — `add`/`add-all codex` 가 이미 한다(교사 12-13).
- 자동 선택 순서: `--write` 면 Codex → Antigravity, 아니면 Antigravity → Codex. 각 엔진 안에서는 마지막 사용이 오래된 계정부터 고른다. 동률이면 `default`가 먼저다.
- **역할 비유(교사 12-13)**: Claude Code = 비서(총괄 — 지시서·볼 곳 안내·검토), Codex = 부장(연구부장 — 고쳐 가며 부리는 일), Antigravity = 교무실무사(가벼운 일·반복·만든 것 실행), 크롬 프로필 Claude 웹 작업자 = 일용직 지식근로자(저장소 일 한 건씩, 작업반장이 나눠 줌). 맡은 쪽이 고친 것·시험·배움을 제자리에 기록한다.
- Antigravity 남은 %는 `agy usage`(계정별 가짜 홈에서 실행)로 읽는다. 실행할 때마다 갱신되고, `accounts --refresh`로 실행 없이도 다시 읽는다. 1% 이하면 다 쓴 것으로 보고 다시 찰 시각까지 건너뛴다.
- **Antigravity 하루 몫**(교사 결정 12-12): 계정 하나의 주간 양이 적어서 계정마다 나눠 쓰지 않는다. **계정을 통째로 쓰되 하루에 새로 여는 계정 수를 묶는다** — 쓸 수 있는 계정 N개면 평일 2N/9개·주말 4N/9개(내림, 최소 1 — 교사 12-22 "많이 생겨서 제한 늘려야겠다"로 두 배, 45개면 평일 10·주말 20). **이번 주에 이미 쓰기 시작한 계정**(쓴 % 가 있고 다시 차기 전)은 남은 몫이 버려지니 새로 여는 것으로 안 세고 먼저 마저 쓴다. 오늘 이미 연 계정을 먼저 마저 쓰고, 몫을 채우면 새 계정은 내일로 미루고 Codex로 넘어간다. **몫은 벽이 아니라 경고다**(교사 결정 12-15 "경고 정도만 하고 내가 괜찮다 하면 더 써도 된다"): 몫을 채우면 `⚠ … 다 씀 — 선생님께 여쭤 괜찮다 하시면 --over-daily` 를 띄우고 그 계정을 건너뛴다 → 선생님께 여쭙고, 괜찮다 하시면 `run … --over-daily`. 오늘 연 계정 = 오늘 돌렸거나 오늘 쓴 %가 있는 계정. `accounts` 첫 줄에 '연 계정 x개 / 하루 몫 y개'. 고정하려면 .env `UTIL_AI_DELEGATE__AGY_ACCOUNTS_PER_DAY` / `..._WEEKEND` (→ ISSUE-006·112).
- **크롬 프로필 매니저 칸은 쓸 때마다 맞춘다**(12-12): 실행·`accounts --refresh` 때 그 계정 이메일(`acct:<메일>`) 칸에 적는다. 코덱스 = 수치(남은 %) + 다시 차는 날짜, 안티그래비티 = 날짜 앞 작은 네모 아이콘 — 회색 ⏸ `MM/DD HH시`(다 씀) 또는 파랑 ▶ `MM/DD HH시`(남음, 날짜는 다시 차는 시각; 남은 %는 풍선 도움말; 다 씀은 `quota_pauses`, 남음은 새 키 `quota_left`). 매니저는 delegate 가 맞추는 안티그래비티 계정에 대해 '로그인 화면을 봤으니 다 씀' 짐작을 하지 않는다. `×`(사용 불가) 표시한 계정은 건드리지 않는다. 매니저는 바뀐 설정 파일을 다른 PC 변경처럼 합쳐 받아들인다.
- Codex 남은 사용량은 실행마다 남는 기록(`rate_limits`)에서, `accounts --refresh` 때는 앱 서버에 물어 읽는다(→ ISSUE-118) — `accounts` 에 '남은 %·다시 참'. 앱 표시와 같다. 크롬 프로필 매니저 `quota_pauses` 는 손으로 적어 틀릴 수 있어 막는 데 쓰지 않고, 거꾸로 이쪽 값으로 매니저를 맞춘다 (→ ISSUE-003, ISSUE-006).
- **매니저에는 방금 실제로 읽은 계정만 적는다**(`_sync_many`, 읽은 시각은 `quota_read`) — 두 PC 가 같은 설정을 써서 옛 값을 적으면 맞는 값을 덮는다. `pause` 로 건 쉬기는 새로 읽어도 남고 `resume` 으로 푼다. 새로 읽는 때: 맡기기 직전·직후, 월요일 07:00·12:00 예약(`start all`), 매월 1일 07:00(`start codex`). (→ ISSUE-121).
- **지식은 계정이 달라도 함께**(교사 12-13): 실행 전마다 그 계정의 전역 지침(Codex `<CODEX_HOME>\AGENTS.md`, Antigravity `<홈>\.gemini\GEMINI.md`, 기본 계정은 `~\.codex`·`~\.gemini`)에 [SHARED_AGENTS.md](SHARED_AGENTS.md) 묶음을 넣는다 — 저장소 문서·KNOWHOW·공용 기억을 읽고 배운 것은 제자리에 적으라는 안내. 묶음 밖에 사람이 쓴 지침은 그대로. 대화 기록은 계정 폴더마다 따로 남는다(`accounts\<엔진>\<계정>\…`, 결과는 `runs\`). 기본 계정(`--account default`)으로 돌리면 ChatGPT 데스크톱 Codex 쪽 기록 폴더(`~\.codex`)에 남는다 (→ ISSUE-009).
- 성공하면 최종 답과 마지막 줄의 엔진·계정·걸린 시간을 출력한다. 전체 CLI 출력은 데이터 폴더의 `runs`에 기록한다.
- Codex 프롬프트가 길면 설치된 CLI 도움말에서 표준 입력 지원을 확인한 뒤 stdin으로 보낸다.

## 매달 다시 로그인 (12-13, 녹화해서 만든 절차)

```powershell
python skills/util-ai-delegate/delegate.py relogin codex --memo      # 메모 계정 5개만
python skills/util-ai-delegate/delegate.py relogin codex              # default 빼고 전부
python skills/util-ai-delegate/delegate.py relogin codex yi2131-21    # 하나만
```

- 절차는 교사가 손으로 한 것을 녹화(`login_recorder.py`)해 실수를 뺀 것: `recipes/openai_email_login.json`. 이메일 → 계속 → 비밀번호 → 계속 → **메일 코드** → 계속 → `127.0.0.1:1455/success`.
- 사람이 웹메일을 열어 코드를 보던 단계는 `mail_code.py` 가 IMAP 으로 꺼낸다. 클리커가 시작한 뒤 온 OpenAI 메일의 6자리만 쓴다.
- 비밀값은 **OneDrive `96. 인증\.env` 에만**. 키는 이메일 전체를 대문자로 하고, 글자·숫자가 아닌 것은 `_` 로 바꾼다(`yi2131@nate.com` → `YI2131_NATE_COM`). 아이디만 쓰면 hotmail·nate 가 겹친다.
  - `UTIL_AI_DELEGATE__PW`: 메모 계정 ChatGPT 비밀번호(모두 같음, 12-13 교사)
  - `UTIL_AI_DELEGATE__MAILPW_<키>` 또는 `PW_<키>`: 그 메일함 비밀번호(웹메일·IMAP). 2단계 인증 네이버는 앱 비밀번호
  - `UTIL_AI_DELEGATE__MAIL_<키>`: 코드가 오는 메일함이 다를 때 그 주소. 이때 MAILPW 키는 그 주소로 만든다
- 코드 읽는 곳: **네이트는 IMAP**(`mail_code.py`). **교육넷·핫메일·네이버는 웹메일**(`webmail_code.py`). 핫메일은 IMAP 을 켜도 'Basic authentication is disabled', 네이버는 2단계 인증을 못 켜 앱 비밀번호가 없다(12-13). 클리커가 로그인 **시작 전에** 받은편지함을 열고 코드 메일 수를 세어 둔다(`prepare`). 늘면 맨 위가 새 메일이다.
- 웹메일은 **메일 전용 크롬**(`my-skills-data\util-ai-delegate\mail-browser`)에서 연다. 평소 크롬과 따로이고 로그인이 남는다. 네이버는 한 브라우저에 한 계정만 남아서 계정마다 `mailbrowser-<아이디>`. 처음 한 번은 사람이 로그인한다(로그인 상태 유지). 풀리면 `NEED_LOGIN` 을 남긴다. 교육넷은 녹화한 순서대로 스스로 다시 로그인한다: loginForm(아이디 입력·비밀번호 입력·로그인) → '다음에 변경' → 웹메일. 네이버도 '로그인 상태 유지'가 자주 풀려서(12-13) 아이디·비밀번호(.env `MAILPW_`/`PW_<키>`)로 다시 로그인한다. 계정이 잠기지 않게 한 계정에 하루 2번까지, 막히면 24시간 쉼, 비밀번호를 바꾸면 바로 다시(`skills/_shared/naver_login.py`, 클로바·웹메일·다른 PC 를 함께 셈). 못 하면 창을 앞으로 꺼내고 `NEED_LOGIN` (→ ISSUE-123). 핫메일 코드 메일은 '다른 전자 메일' 탭에 있고, 목록 글에 코드가 보인다.
- 새 절차를 녹화하려면 `python login_recorder.py <이름>` 을 켜고 손으로 한 번 한 뒤 Ctrl+C. 값은 종류(`{EMAIL}`·`{CODE}`·`{PASSWORD}`)만 남는다. 비밀번호 칸은 읽지도 않는다. 녹화본은 `my-skills-data\util-ai-delegate\recordings`.

## 녹화해서 자동화 만들기 (12-13 메모 계정 다시 로그인으로 해 본 순서)

사람이 손으로 하던 웹 절차를 자동으로 바꿀 때의 순서다. 설계가 서면 2~6번(고치고 시험하기)은 ChatGPT(Codex)에 맡기는 것도 방법이다 — Claude Code 는 한 번 제안하고 교사가 고른다. 맡겼다가 같은 데서 막히면 Claude Code 를 부른다.

1. **녹화**: `python login_recorder.py --email <주소> [--all]` 을 켜고 사람이 평소대로 한 번 한다(Ctrl+C 로 끝). 값은 종류(`{EMAIL}`·`{CODE}`·`{PASSWORD}`)만 남는다. 처음 보는 사이트면 `--all`.
2. **정리**: 녹화본의 `recipe` 로 페이지마다 '칸에 넣은 것 + 다음으로 넘긴 단추'만 남긴다. 재입력·잘못 누름은 버리고 `recipes/*.json` 에 표준 절차로 적는다.
3. **비밀값**: OneDrive `96. 인증\.env` 에만 넣는다. 키 이름은 주소 전체(대소문자 무관). 공통 값이 있으면 하나로(`PW`).
4. **사람이 하던 '확인' 단계를 대체**: 메일 코드 → IMAP(`mail_code.py`)이 되면 IMAP, 안 되면 웹메일(`webmail_code.py`, 로그인이 남는 전용 크롬). 화면 구조는 먼저 `uiautomation` 으로 훑어 칸 이름·목록 줄 이름을 확인하고 짠다.
5. **한 계정으로 시험** → 되면 **전체를 한 번에**(`relogin … --memo`). 실패하면 그 계정 기록은 되살린다.
6. **안전장치부터**: '틀림'·'시도가 너무 많습니다'면 바로 멈춤, 코드·비밀번호는 한 번만, 키보드 대신 SetValue(다른 창에 글자가 새지 않게).

이번에 걸린 것(다음에 처음부터 피할 것):
- 계정별 비밀번호가 ChatGPT 것인지 메일 것인지 헷갈려 틀린 값을 8번 넣었다 → `.env` 에 무엇의 비밀번호인지 키 이름으로 나눈다.
- 화면에 남은 **옛 창**의 글자를 보고 판단했다 → 시작 전 창은 기억해 두고 무시, 새 창(`--new-window`)으로 연다.
- 뒤에 있는 크롬 창은 내용이 안 그려진다 → 읽기 전에 앞으로.
- 새 메일을 '수'로 알아보면 일부만 그리는 목록(핫메일)에서 놓친다 → 받은 시각이 든 '줄 글'로 비교.
- 로그인 주소 뒤 `?url=…` 의 다른 주소를 그 화면으로 착각 → 호스트+경로만 본다.
- 네이버에 거듭 로그인하면 '회원님의 아이디를 보호하고 있습니다'로 잠길 수 있다 → 누르기 전에 `naver_login.blocked()`·`start()`. 안 되는 IMAP 접속은 되살리지 않는다. 보안 설정(해외 로그인 차단·IP 보안)은 누르지 않는다 (→ ISSUE-123).
- 네이버 '로그인 상태 유지'는 자주 풀린다, 핫메일 IMAP 은 막혀 있다, 네이트 IMAP 은 가끔 끊긴다.

ChatGPT 에 맡길 때 예(완료 기준·시험 방법을 꼭 적는다):

```powershell
python skills/util-ai-delegate/delegate.py run --engine codex --full --cd C:\Users\lee21\Documents\GitHub\my-skills --prompt-file 요청.md
```
`요청.md`: 고칠 파일, 지금 증상(로그 줄), 바라는 동작, 시험 명령(예: `relogin codex yi2131-21`), 끝나면 테스트 통과·커밋까지. 비밀값은 적지 않는다(.env 에서 읽게).

## 보고서·서식 일 맡기기 (12-15 AI 배움터 결과보고서)
**맡기기 전에 [docs/knowhow/school-reports.md](../../docs/knowhow/school-reports.md)** — 근거 찾는 곳·쓰는 법·한글 쪽수 확인·다른 보고서와 겹치는 것.
**어디에**: 한글 파일을 만들고 고치는 일은 Edge **한멜** '한글 문서 작성' 프로젝트 먼저(선생님 2026-12-31), 화면 캡처·쪽수 재기는 이 PC 작업자. 보고서 글을 쌓아 가며 쓰는 일은 Edge 네이버(yi2131@naver.com) 계정의 **'보고서 작성' 프로젝트**에 맡긴다. 이 계정에 hwpx 스킬이 있고, 선생님이 이 일을 위해 따로 만든 프로젝트다. 현황판 `new_chat` 에 `"project": "보고서 작성"` 과 files 를 준다(util-chrome-profiles ISSUE-110).
작업자(claude.ai 대화)가 서식을 채우면, 모르는 칸은 【 】로 남긴다. 지어내지 않게 한 것은 맞다. 다만 그 뒤에 이 순서를 이어야 선생님 몫이 준다.
1. **증빙·자료 붙이기**: 안티그래비티에 맡긴다(`run --engine agy --full`). 대화 읽기(`dashboard.py chat`) → 파일 찾기 → 현황판 `reply`+files 로 보낸다. 학생 이름·성적 파일은 빼게 한다.
2. **【 】 목록 → 찾을 곳 정하기**: 지출은 에듀파인(admin-edufine 트랙 8 CSV), 활동은 사진·업무기록, 일정은 공문에서 찾는다. 찾을 곳에 그 칸이 없으면 **봇에 칸을 더하는 일**을 작업자에게 맡긴다. 에듀파인 값은 작업자가 읽지 않게 하고, 열 이름·행 수만 보게 한다.
3. **채우기**: 총괄은 CSV 에서 필요한 줄만 읽어 대화에 `reply` 로 넣는다.
4. 그래도 남은 칸만 선생님께 한 번에 묶어 여쭙는다.
5. **완성 파일 받기**: 그 창(hwnd)에서 `uiautomation` 으로 `'<파일 이름> 다운로드'` 단추를 찾아 `GetInvokePattern().Invoke()` — 마우스 안 움직이고 다운로드 폴더에 받아진다(2026-12-24 Edge). 첫 DocumentControl 은 빈 것일 수 있어 창 전체를 훑는다. 현황판 `chat` 은 목록 글을 빼고 보여 주므로 결과는 받은 파일로 본다. 받은 뒤 `hwp_check.py`.
- **평가·의견 문서(협의회 자료·업무 평가·의견서)는 공문만 보고 맡기지 않는다**(12-17 선생님 "노션 일지 등과 연계해서 보내줘야 품질이 좋아질듯"). 맡기기 전에 ① 노션: 검색 API 를 업무 낱말(운동회·수영·대회 등)로 → 프로젝트 DB 페이지 본문, '2026 업무일지' 페이지 안 `업무일지` DB ② 옵시디언 `Documents\obsidian-vault\daily` 를 같은 낱말로 grep ③ 공문(문서등록대장)은 날짜·건수 확인용. 지시문에는 사실(날짜·경위)과 선생님 의견을 넣고 감정 표현은 뺀다. 표는 **비슷한 것을 한 칸으로 묶고**(대회 참가+수상 게시, 교구 관리+시설 사업), '내년에 반영할 행사' 칸에는 **실제로 할 행사·활동만**(운동회·생존수영 등), 방향·제안은 ◆ 칸에. 기록에 없는 평가 문장은 지어내지 말고 【확인】 (→ ISSUE-016).
- 지시문 끝에는 늘 보고 양식을 넣는다: 한 것 / 안 한 것·까닭 / 막힌 곳 / 다음에 더 쉽게 하려면.
- **안티그래비티 계정 하나의 주간 몫 ≈ 일 하나**(12-15): 증빙 붙이기에 99%, 봇 칸 더하기에 65%를 썼다. 지시문에 두 가지를 넣는다. ① '보내기·실행이 실패하면 다시 하지 말고 바로 멈춰 보고'(첫 일은 실패 뒤 10분 넘게 더 돌았다) ② '고칠 범위: 이 함수·이 파일만, 새 기능은 제안으로'(두 번째 일은 670줄을 고쳤다).

## 고칠 때

- **고치는 일을 맡기는 요령(지시서에 넣을 것·검토 체크)은 [docs/knowhow/delegation.md](../../docs/knowhow/delegation.md)** — 여기는 도구 자체를 고칠 때 요령.
- 실패 까닭(로그인·사용량·거절)은 **출력 끝 줄에서만** 찾는다 — 전체 출력에는 맡긴 일에서 읽은 코드 글이 섞인다. 상태 번호는 `401 Unauthorized`·`error 429` 모양만 (→ ISSUE-017).
- 총괄이 정해 준 일(TASKS 번호)을 맡길 때는 지시문 맨 위에 "`claim_task.py` 는 쓰지 말고 이 작업 폴더에서 바로" — 안 쓰면 Codex 가 스스로 잡은 가지를 남의 일로 보고 멈춘다 (→ ISSUE-015).
- 앱(ChatGPT 데스크톱) 계정을 바꾸면 `codex default` 의 '막힘 ~날짜'는 옛 계정 것이 남는다 — 앱 계정에 사용량이 있으면 `resume codex default` 뒤 `run --account default` (→ ISSUE-014).
- 계정 줄의 `only_pc` 는 대문자 `COMPUTERNAME` 으로 보존한다. 자동 선택에선 다른 PC 전용을 빼고 이 PC 전용을 같은 엔진 맨 앞에 두되, `--account` 로 직접 주면 쓴다. `_run`·`_accounts` 앞에서는 `_sync_default_email(state)` 로 Codex `default` 줄 이메일을 `~/.codex/auth.json` 에 맞추고, 바뀌었으면 옛 `paused_until`·`used_percent`·`resets_at`·`day` 를 비운다 (→ ISSUE-110).
- `agy.exe` 는 스스로 새 판으로 바꾸느라 사라진다 — 여럿을 함께 돌리기 전에 `_update_agy()` 로 혼자 먼저 바꾸고, `_run_process` 가 기다렸다 다시 하고, 못 읽은 계정은 `accounts --refresh` 끝에 ⚠ 로 나온다. '남은 0%·다시 참'이 지난 날짜면 옛 값 (→ ISSUE-114).
- 로그인·메일 창은 `quiet_window` 로 안 보이게 다룬다. 진짜 마우스 클릭 전에는 꼭 `reveal`(잘린 창은 그 자리의 다른 창이 눌린다), 읽기 전에는 `keep`(매니저가 처음 본 창의 모양을 되돌린다), 클리커는 `terminate` 대신 표준 입력을 닫아 끝낸다 (→ ISSUE-120).
- 창의 앱 ID 는 크롬 프로필 매니저가 `MySkills.*` 로 바꿔 둔다 — `login_clicker._aumid` 로만 읽는다(원래 값을 돌려줌) (→ ISSUE-119).
- 코덱스 지금 사용량은 `codex app-server` 의 `account/rateLimits/read` 로 읽는다(`_read_codex_live`). 첫 대화 전 계정은 '다시 참'이 늘 지금+30일로 나오므로 `resets_at` 을 비워 둔다 — 적으면 `start` 가 건너뛴다. 매니저 칸은 엣지에만 있는 계정이면 `edge:acct:<메일>` (→ ISSUE-118).
- '로그인 안 됨'인데 남은 %가 보이면 묵은 표시다 — `accounts --refresh` 가 사용량을 읽은 코덱스 계정은 표시를 푼다. 그래도 남으면 진짜로 풀린 것이니 `relogin` (→ ISSUE-127).
- CLI 호출은 `_run_process`로 모으고 시험에서는 이 함수를 흉내 내 실제 CLI를 부르지 않는다 (→ ISSUE-001).
- 입력이 없을 때 자식 프로세스의 stdin 은 꼭 닫는다(DEVNULL) — 열려 있으면 `codex exec` 가 표준 입력을 기다리며 멈춘다 (→ ISSUE-002).
- Codex 실행 파일은 `WindowsApps` 목록 보기로 못 찾는다(일반 권한 거부) — `Get-AppxPackage OpenAI.Codex` 설치 위치 → 실행 중 프로세스 순 (→ ISSUE-002).
- 정상 종료 + 답이 있으면 성공 — 답 글 안의 '429'·'rate limit' 으로 막힘 판정하지 않는다 (→ ISSUE-002).
- 정상 종료라도 **답이 비면 실패**. 안티그래비티 `no output produced — … headless mode cannot prompt … auto-denied` 는 `denied` 로 보고 그 엔진의 다른 계정은 건너뛴다(다 똑같이 막힘) (→ ISSUE-008).
- `default` = 지금 ChatGPT 데스크톱에 로그인된 계정(바뀔 수 있음). 같은 계정을 이름으로도 등록하면 남은 %가 둘에 똑같이 보인다.
- 계정 추가는 `add codex a2 --email 메일` — 기기 코드 로그인은 계정마다 ChatGPT 보안 설정을 켜야 해서 막히므로(12-12), 브라우저 로그인 링크를 그 이메일의 크롬 프로필(Local State)로 연다. 사람은 '계속'만. 로그인은 계정 폴더에 남아 밖에서 다시 할 일 없음.
- 로그인 자동 클릭(`login_clicker.py`): 창은 그 프로필의 AppUserModelID(`Chrome.UserData.ProfileN`, Default=`Chrome`)로 골라야 다른 프로필의 묵은 로그인 탭을 안 누른다. 클릭은 InvokePattern 먼저(백그라운드 창도 됨), 문서는 주소(ValuePattern)가 openai·google·1455 인 것. 구글 동의 화면은 이메일보다 '계속'을 먼저 본다. 비밀번호는 `.env` `UTIL_AI_DELEGATE__PW_<로컬파트>` 또는 `__GOOGLE_PW` 에서만, 출력·로그 금지. 전화번호 요구 → 종료 2 → 매니저에 x 표시 (→ ISSUE-001).
- Antigravity 계정 나누기: 등록 계정은 `accounts\agy\<이름>\home`을 `USERPROFILE`·`HOME`으로 삼고 `AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1`을 준다. 그 폴더에서는 '로그인 안 됨'으로 따로 보이는 것을 확인했다(12-12).
- Antigravity 로그인은 `agy login --no-browser`로 한다. 그냥 `agy login`은 아무 크롬 프로필에나 탭을 연다. 흐름: 링크를 그 계정 프로필에서 연다 → 구글 계정 고르기 → 구글 '앱 확인' 화면에서 **'로그인'** 단추 → `antigravity.google/oauth-callback` 화면. 이 화면은 주소창에서 code를 지우고 **화면 글자로 `4/0…` 코드**를 보여 준다. 클리커가 그 글자를 읽어 `CALLBACK <코드>`로 넘기면 delegate가 agy 표준 입력에 넣는다. 코드는 출력하지 않는다. 시작 전부터 열려 있던 탭의 옛 코드는 쓰지 않는다 (→ ISSUE-005).
- 클리커: 누른 뒤에는 페이지가 바뀌어 요소 이름을 못 읽는다. 그래서 이름은 **누르기 전에** 읽는다. COM 오류 `-2147220991`은 눌린 뒤에 나는 것이라 성공으로 본다. 같은 곳을 6번 거듭 누르면 모르는 화면으로 보고 종료 4로 끝낸다. 클리커가 0이 아닌 코드로 끝나면 로그인 대기도 바로 끊는다(전에는 agy가 5분을 기다렸다).
- 클리커는 uiautomation 이 든 Python 으로 돈다 — PC 마다 위치가 달라 `_uia_python()` 이 찾는다(.env `UIA_PYTHON` → C:\Python313 → `%LOCALAPPDATA%\Programs\Python\Python3*`). 로그인 창이 안 눌리면 출력에 '클리커를 못 띄움' 이 있나 먼저 본다 (→ ISSUE-012).
- 로그인 링크는 **새 창**(`--new-window`)으로 연다. 기존 창의 뒤 탭으로 열리면 클리커가 못 본다(UI 자동화는 창마다 보이는 탭만 읽음). 작업자 탭도 건드리지 않는다. 클리커는 화면이 바뀌는 중 COM 오류가 나도 죽지 않고 다음 번에 다시 본다. 로그인 안 된 계정(status login)은 자동 선택에서 뺀다 (→ ISSUE-005).
- 안티그래비티 `default`는 안티그래비티 앱(IDE)에 지금 로그인된 계정이다. 앱과 CLI가 같은 로그인을 쓴다. 앱에서 로그아웃했다가 다른 계정으로 로그인하면 default가 바뀐다(12-12: 168 → 176). 그러면 state의 default 이메일을 고치고, 원래 계정은 `add agy`로 따로 등록한다.
- `state.json` 읽기·바꿔 끼우기는 `_when_unlocked` 로 감싼다 — 윈도우는 다른 실행과 겹치는 순간 `PermissionError` 를 낸다. 못 읽은 것을 빈 목록으로 넘기지 않는다(다음 저장이 계정을 다 지운다) (→ ISSUE-128, [함께 쓰는 파일 요령](../../docs/knowhow/shared-state-files.md)).
- `test_direct_work_hook.py` 가 윈도우 부하 때 `0` 반환·시간 초과로 실패 → `direct_work_hook._git` 1초 제한 초과(10회 중 2회 재현) → 시험 `setUp` 에서만 `timeout=5.0`·`elapsed < 5` 로 두고 운영 1초 제한은 유지, 깃허브 자동 점검(`check.yml`)의 세 도구 칸으로 회귀를 본다 (→ ISSUE-130).
- 실행 결과는 `_save_entry`로 **그 계정 한 줄만** 새로 읽은 상태에 넣어 저장한다. 처음 읽은 상태를 통째로 저장하면 동시에 돌던 add·remove 결과를 지운다 (→ ISSUE-005).
- 계정이 **하다가** 사용량이 막히면 그때까지의 출력(끝 4000자)을 다음 계정 프롬프트에 붙여 이어서 하게 한다. 처음부터 다시 하면 작업반장이 같은 지시를 또 보낸다(12-12: 안티그래비티 6계정이 차례로 다시 돌아 169에 15번 발송). 안티그래비티 무료 계정은 '99% 남음'이어도 작업반장 한 바퀴를 15분쯤 돌면 그 주 사용량을 다 쓴다 — 큰 일은 계정 여럿을 거쳐 이어진다고 보고 맡긴다.
- 안티그래비티 로그인 끝에 `Select a plan … Enter plan number`가 **줄바꿈 없이** 뜬다 — 줄 단위로 읽으면 못 봐서 멈춘다. 콜백 코드 뒤에 `1`(무료 Starter Quota)을 미리 넣는다(12-12 161). 마지막 '코드 붙여넣기' 화면은 정상 단계라 로그인 뒤 닫아도 된다.
- 잇달아 로그인하면 새 창이 가려져 페이지가 안 그려지고(UIA 에 안 보임) 클리커가 180초 뒤 포기하는 일이 있다. 혼자 다시 하면 된다 — `add-all` 은 실패하면 한 번 더 한다. 포기할 때 클리커가 본 창·주소를 한 줄로 남긴다(12-12 172·174).
- 로그인 순서: **클리커를 먼저 띄운다** → 클리커가 그 프로필의 지금 창들을 기억하고 `READY`를 출력한다 → 그다음 링크를 새 창으로 연다. 클리커는 기억한 옛 창(남은 로그인 창·작업자 대화)은 건드리지 않는다. 옛 로그인 창을 누르면 다른 로그인의 코드가 나와 실패한다(12-12 changsu423, 옛 창 3개) (→ ISSUE-005).
- 반복 실행 로그는 바퀴 **시작 때 먼저** 한 줄 쓴다. 끝에만 쓰면 도중에 꺼진 바퀴가 흔적 없이 사라진다 (→ ISSUE-004).
- 웹메일 읽기: 뒤에 있는 창은 Chrome 이 내용을 안 그린다 → 읽기 전에 앞으로. 교육넷은 메일을 연 채면 목록이 없다 → 늘 '받은메일함'을 눌러 목록으로(새로고침 겸). 주소는 호스트+경로로만 본다. 로그인 주소 뒤 `?url=…mail.naver.com` 을 받은편지함으로 착각했다 (→ ISSUE-007).
- 메모 계정 클리커: 입력은 접근성 SetValue 만 쓴다(OpenAI 칸에 먹음). 키보드로 치면 사람이 쓰던 다른 창에 들어갈 수 있다. 화면에 '올바르지 않습니다'가 뜨면 **바로 멈춘다**(종료 5). 거듭 넣으면 계정이 잠길 수 있다(12-13 lee2131 8번). 실패한 relogin 은 옛 기록을 그대로 되살린다(폴더의 옛 로그인이 살아 있음). 키는 대소문자를 가리지 않는다. 구글 화면은 누르지 않는다. 녹화 정리(`recipe`)는 칸 값을 **칸이 있던 페이지**로 묶는다. 칸을 떠나는 순간엔 이미 다음 페이지라서다 (→ ISSUE-007).
- 계정 이름은 영문·숫자·`._-` 만(`a2`, `chatgpt3`). 크롬 프로필 매니저 막힘 시각과 맞추려면 `--email` 을 적는다.

## 총괄의 직접 코드 수정 알림

시험 명령은 기존 파일 내용만 보지 않고 Node 실행 경로의 `e2e`, test·spec·run_batch·matrix 이름, 같은 명령의 Playwright 설정도 확인한다. `npx playwright test`도 감지한다. 합치기는 `foreman.py finish`, `gh pr merge`, `glab mr merge`, GitLab API merge만 감지하며 `git merge`·`merge-tree`·`merge-base`와 도움말·`--no-merge`는 제외한다.

같은 `PostToolUse` 훅은 총괄이 직접 브라우저·e2e 시험을 실행하면 처음 한 번, 이후 다섯 번마다 한 번 알립니다. 실행 위치를 반영하고, Node 경로의 `e2e`, test·spec·run_batch·matrix 이름, 같은 명령의 Playwright 설정, 파일 내용의 Playwright 표식을 감지합니다. `npx playwright test`도 감지합니다. 시험 파일을 만들거나 이름을 검색하는 것만으로는 알리지 않습니다. 시험은 `delegate.py run --engine agy` 또는 `delegate.py run --engine codex`로 작업자에게 맡기세요. `foreman.py finish`, `gh pr merge`, `glab mr merge`, GitLab API merge는 매번 알립니다. 일상 `git merge`와 `merge-tree`·`merge-base`, `finish --help`, `--no-merge`는 제외합니다.

`~/.claude/settings.json`의 `PostToolUse` 훅이 코드 직접 수정량을 세어 총괄에게 알립니다. 선생님 화면이나 도구 실행은 막지 않습니다.
Edit·Write·NotebookEdit은 도구 입력의 파일과 내용으로 계산합니다. Bash·PowerShell은 명령 글에서 코드 파일 이름만 찾고, `cwd` 저장소와 명령에 적힌 `Documents/GitHub/<폴더>` 저장소의 git 변경 목록에서 이름이 같은 파일을 고릅니다. 명령 해석으로 경로를 만들지 않습니다. `PostToolUse`의 `duration_ms`로 시작 시각을 어림하고, 값이 없으면 최근 10초 안에 바뀐 파일만 봅니다. 파일별 git 줄 차이를 세션 상태에 저장해 다음 번에는 늘어난 만큼만 더합니다. 처음 발견한 파일은 명령 글 줄 수까지만 셉니다.
짧은 명령은 명령 글 줄 수까지만 세며, 한 명령 안에서 고치고 커밋까지 하면 0줄로 셉니다.
Bash·PowerShell 집계도 켜져 있습니다(12-28, matcher에 두 도구 이름이 있음). 끄려면 `PostToolUse` 아래 해당 등록을 지우면 됩니다.
집계 파일은 `my-skills-data/util-ai-delegate/direct_work/` 아래에 있고 7일 뒤 정리됩니다.

나이스·하이톡 화면에 직접 붙는 실행은 `PreToolUse` 훅으로 막습니다(학교 PC 는 2026-12-29 켬). Claude 설정에서 `PreToolUse` matcher 를 `Bash|PowerShell`로 두고 `direct_screen_hook.py`를 실행하세요. 선생님이 직접 하라고 하신 경우 명령에 `CHIEF_DIRECT_OK="선생님 말씀 그대로"`를 넣으면 통과하며, 말씀과 세션만 `screen_ok.jsonl`에 남습니다.

## 문서

- [ISSUES.md](ISSUES.md) — 확인이 남은 일
