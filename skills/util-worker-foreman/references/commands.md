# foreman.py 명령 전체

> [SKILL.md](../SKILL.md) 의 세부. 판단이 갈리면 SKILL.md '작업반장 원칙'이 먼저다. 바뀐 것은 여기를 고친다.

## 사용법
```powershell
python job_steps.py run <작업 폴더> [--dry-run] [--max 분]  # jobs.json 이어 실행, 저장소 증거 확인 뒤 검토 대기에서 멈춤(ISSUE-069)
python job_steps.py again <작업 폴더> <T번호> "글"             # 총괄 확인으로 멈춘 한 건을 같은 대화에 이어 시킴(뒤이어 run)
python job_steps.py status <작업 폴더>                      # T번호마다 한 줄(보냄·재지시·총괄 확인)
cd skills\util-worker-foreman
python foreman.py brief --group 투자  # 그 그룹만(여러 번 가능). 빼면 모든 그룹
python foreman.py brief             # 그룹별 브리핑: 그룹마다 저장소·칸 수, 열린 창은 자세히(❓→⏸→✅→👁→⏳), 닫힌 계정은 한 줄(멈춘 대화·최근 대화)
python foreman.py where             # 마무리 안 된 것만: 열린 PR(검토 없음·고칠 것·합치기만) · PR 없이 멈춘 가지 · 합쳐졌는데 TASKS 미완료. 줄마다 누가·무슨 일·다음 한마디. 열린 PR 줄에는 소진·풀림 시각과 검토 중(`[검토중:<이름>]`, 30분)도 붙고, 소진이면 다른 창에 이어받게 함 (git fetch·gh 로그인 필요, 매니저는 소진 시각에만)
python foreman.py where 그림책 [--json] # 그 묶음 어디까지: 진행·남음·다음 한마디 — 읽기 전용
python foreman.py chat 165          # 한 작업자의 대화 글(최근 6개, --last N) — 열린 창만
python foreman.py open 160          # 닫힌 계정을 열고 마지막 대화로 옮김(읽으려고, 글은 안 보냄). 사용량 대기 중이면 안 엶(--force)
python foreman.py open 160 https://claude.ai/chat/…   # 최근 대화 말고 그 대화로(열린 창도). 화면 조작(컴퓨터 유스)으로 옮기지 않는다(ISSUE-052)
python foreman.py plan 투자          # 그룹 작전판 보기(없으면 빈 틀) — brief 에도 그룹마다 함께 나옴
python foreman.py drafts --group 투자 # 살펴볼 열린 창(❓⏸✅)과 사용량 대기가 아닌 닫힌 계정(❓✅)마다 빈 초안 칸 — 있는 칸은 그대로
python foreman.py drafts 160 173    # 이름을 준 작업자 칸(닫힌 계정도 — 마지막 대화 주소로, send 가 열고 보냄)
python foreman.py drafts 168 --why "작전판 다음 일" --text - --approve  # 한 명령으로 칸 채우기·승인·보냄 확인(drafts.md 손편집 금지)
#   ⚠ 이름·--group 없이 `drafts` 만 부르면 모든 그룹에 빈 칸이 생긴다(1-2 에 23개). 보기만 할 때는 아래 --unsent
python foreman.py drafts --unsent    # 아직 안 보낸 칸 목록(번호·승인 여부) — 이름 없이 send 하기 전에 본다
python foreman.py drafts --drop 3 --why "T184 이미 끝남"   # 안 보낸 칸 하나 지우기(번호 또는 작업자). 지운 글은 drafts-dropped.md 에 남음
python foreman.py skills 홈페이지    # 그 그룹 저장소의 작업자 스킬 목록(skills/*/SKILL.md 의 name·description, sent.log 에서 써 본 작업자·마지막 날짜) — 맡길 일에 맞는 스킬 고르기
python foreman.py drafts 165 --new --skill skills/unit-test-html-builder-light --subject … --text - --approve   # 칸 '- 스킬:' 줄 — send 가 글 맨 앞에 "먼저 그 SKILL.md 를 읽고" 한 줄을 붙임(스킬 없으면 그대로)
python foreman.py send --dry-run    # 승인된 것 중 보낼 수 있는지만 봄
python foreman.py send              # 승인 [x] 이고 '보냄' 줄이 없는 초안만 보냄 — 승인한 지 3시간(선생님 결정 답은 24시간) 넘은 것은 이름을 불러야 나감(ISSUE-065)('선생님 판단' 칸은 막음). 닫힌 창은 매니저로 열고 그 대화로 옮겨 보냄(사용량 대기면 안 엶)
python foreman.py send --judged     # 선생님이 고른 '선생님 판단' 칸까지
python foreman.py next 165          # 그 계정의 남은 다음 차례 보기
python foreman.py next 165 --text "이어서 해 주세요"   # 넣을 대상·글 미리보기만(--file 경로 도 가능). 실제 넣기는 --go (선생님이 승인한 글만)
python foreman.py next 165 --remove 1 --go           # 남은 차례 번호 빼기(--go 없으면 미리보기만)
python foreman.py after 167 [--text "163 검토해 줘" | --remove 1] [--go]  # 167 의 다음 답이 끝나면 이어 맡길 일 보기·미리보기·걸기·빼기
python foreman.py idle [--group 투자]  # 놀고 있는 작업자(사용량 남았는데 쉼·이름 옆 역할 tag)와 맡길 만한 일(대기는 topics 일치 추천, 검토 곁일은 🔍 전담 먼저, 👀 함께 일은 맡기지 않고 따로 표시) — wait 끝에도 나옴
python foreman.py drafts 165 --new --subject "제목" --new-why "다른 일" --text - --approve  # 새 대화로 맡길 칸('대화: 새 채팅') — 한 명령으로 채우고 확인
python foreman.py wait               # 이번 바퀴에 보낸 작업자 중 하나라도 답을 끝내면 알림(최대 15분, --max) — 끝난 것만 다시 drafts→send→wait. 바퀴 끝 전 일하는 작업자는 합쳐 30분까지
python foreman.py look <주소> --teacher --click "안 낸 사람"   # 대리 확인 — references/look.md
python foreman.py report 홈페이지      # 바퀴 보고 양식(작전판 폴더 reports\) — 다음 brief 에 '남은 일'·'상위 답'이 나옴. --last 는 마지막 보고 보기, --answers 는 「답만」 바퀴(새 일 안 맡김)
python foreman.py report 홈페이지 --check  # 보고 점검(ISSUE-032): 미룬 일·체크리스트·옮겼다는 요령·판단 칸·지난 상위 답 — ⚠ 가 없을 때까지 고침
python foreman.py knowhow 홈페이지     # 그룹(저장소) 요령 — 작업반장이 고쳐 씀(없으면 빈 틀), brief 에 함께 나옴
python foreman.py inbox               # 총괄(Claude Code)이 남긴 안 읽은 메모 — 선생님께 답하기 전에 한 번, 다 하면 --done
python foreman.py recruit 깃허브 --dry-run  # 미분류 계정 후보 상위 5개와 첫 설정 단계표만 보기(실행·기록 없음)
python foreman.py recruit 깃허브     # 무입력 2분 뒤 미분류 계정 하나를 그룹으로 옮기고 첫 설정(지정 번호·--now·--steps 가능)
```

`send` 에 승인된 초안이 여러 개면 선생님 결정 답을 기존 대화에 먼저 보낸다. 같은 작업자의 새 대화 초안은 결정 답이 전송된 다음 `send` 에서 보낸다. `next` 로 넣은 글은 매니저가 나중에 저절로 보내므로 `send` 의 승인 규칙과 같이 선생님이 승인한 글만 `--go` 로 넣는다. `report <그룹>` 은 sent.log 에서 지난 보고 이후 해당 그룹에 보낸 글(작업자·대화·요약)을 '한 일'에 채운다(ISSUE-053).
